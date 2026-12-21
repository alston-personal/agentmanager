import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scripts.mio_iftv_video_bridge import create_mio_video_post_draft, inspect_iftv_video_engine
from scripts.mio_rhythm_image_post_trigger import (
    MIN_REAL_IMAGE_BYTES,
    evaluate_rhythm_trigger,
    find_approved_draft_for_publish,
    find_pending_image_draft,
)


class TestMioRhythmImagePostTrigger(unittest.TestCase):
    def test_blocks_when_asleep(self) -> None:
        # 03:00 Asia/Taipei == 19:00 UTC previous day
        now_utc = datetime(2026, 12, 8, 19, 0, tzinfo=timezone.utc)
        res = evaluate_rhythm_trigger({"energy": 100.0}, now_utc=now_utc, last_draft_utc=None, roll_value=0.01)
        self.assertFalse(res["should_trigger"])
        self.assertEqual(res["reason"], "outside_awake_hours")

    def test_blocks_when_low_energy(self) -> None:
        # 14:00 Asia/Taipei == 06:00 UTC
        now_utc = datetime(2026, 12, 9, 6, 0, tzinfo=timezone.utc)
        res = evaluate_rhythm_trigger({"energy": 10.0}, now_utc=now_utc, last_draft_utc=None, roll_value=0.01)
        self.assertFalse(res["should_trigger"])
        self.assertEqual(res["reason"], "insufficient_energy")

    def test_blocks_during_cooldown(self) -> None:
        now_utc = datetime(2026, 12, 9, 6, 0, tzinfo=timezone.utc)
        last = now_utc - timedelta(hours=5)
        res = evaluate_rhythm_trigger({"energy": 90.0}, now_utc=now_utc, last_draft_utc=last, roll_value=0.01)
        self.assertFalse(res["should_trigger"])
        self.assertEqual(res["reason"], "cooldown_active")

    def test_triggers_organically_when_awake_energetic_and_in_mood(self) -> None:
        now_utc = datetime(2026, 12, 9, 6, 0, tzinfo=timezone.utc)
        last = now_utc - timedelta(hours=24)
        res = evaluate_rhythm_trigger(
            {"energy": 85.0, "events_today": ["walk"]},
            now_utc=now_utc,
            last_draft_utc=last,
            roll_value=0.2,
        )
        self.assertTrue(res["should_trigger"])
        self.assertEqual(res["reason"], "rhythm_and_mood_ready")

    def test_find_approved_draft_for_publish_only_returns_approved(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            img = d / "mio-post-20261209-v1.png"
            img.write_bytes(b"\x89PNG" + b"\x00" * MIN_REAL_IMAGE_BYTES)
            (d / "mio-post-20261209-v1.txt").write_text("hello", encoding="utf-8")
            j = d / "mio-post-20261209-v1.json"
            j.write_text(json.dumps({"status": "ready_for_review", "image_path": str(img)}), encoding="utf-8")
            self.assertIsNone(find_approved_draft_for_publish(d))

            j.write_text(json.dumps({"status": "approved_for_rhythm_publish", "image_path": str(img)}), encoding="utf-8")
            self.assertEqual(find_approved_draft_for_publish(d), j)

    def test_find_pending_image_draft_detects_null_image_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            j = d / "mio-post-20261221-morning-intel-image-v1.json"
            j.write_text(
                json.dumps(
                    {
                        "status": "pending_image_generation",
                        "image_path": None,
                        "image_generation_request": {"generation_prompt": "test prompt"},
                    }
                ),
                encoding="utf-8",
            )
            self.assertEqual(find_pending_image_draft(d), j)

            img = d / "mio-post-20261221-morning-intel-image-v1.png"
            img.write_bytes(b"\x89PNG" + b"\x00" * MIN_REAL_IMAGE_BYTES)
            j.write_text(
                json.dumps(
                    {
                        "status": "ready_for_review",
                        "image_path": str(img),
                        "image_generation_request": {"generation_prompt": "test prompt"},
                    }
                ),
                encoding="utf-8",
            )
            self.assertIsNone(find_pending_image_draft(d))

    def test_iftv_video_bridge_inspect_and_dry_run_draft(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_iftv = Path(tmp) / "if-tv-station"
            (fake_iftv / "src/lib").mkdir(parents=True)
            (fake_iftv / "src/lib/google_flow_provider.py").write_text("# stub", encoding="utf-8")
            eng = inspect_iftv_video_engine(fake_iftv)
            self.assertTrue(eng["google_flow_provider_ready"])

            out_dir = Path(tmp) / "drafts"
            res = create_mio_video_post_draft(
                post_text="今天拍了一小段書店窗邊的午後光影。",
                scene_prompt="Cinematic 5s clip of warm afternoon sunlight in a cozy Taipei bookstore.",
                output_dir=out_dir,
                iftv_root=fake_iftv,
                dry_run=False,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["status"], "pending_video_generation")
            self.assertTrue(Path(res["json_path"]).is_file())


if __name__ == "__main__":
    unittest.main()
