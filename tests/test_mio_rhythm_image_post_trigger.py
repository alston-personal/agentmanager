import unittest
from datetime import datetime, timedelta, timezone

from scripts.mio_rhythm_image_post_trigger import evaluate_rhythm_trigger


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


if __name__ == "__main__":
    unittest.main()
