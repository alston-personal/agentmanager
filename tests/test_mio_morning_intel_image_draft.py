import json
import tempfile
import unittest
from pathlib import Path

from scripts.mio_morning_image_draft_user import (
    MIN_REAL_IMAGE_BYTES,
    build_image_generation_prompt,
    detect_season,
    generate_morning_image_draft,
    resolve_visual_state,
)
from scripts.threads_intel_crawler import discover_morning_reading_candidates


class TestMioMorningIntelImageDraft(unittest.TestCase):
    def test_discover_morning_reading_candidates_extracts_external_items(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mr_path = Path(tmp) / "morning_reading.json"
            mr_path.write_text(
                json.dumps(
                    {
                        "subscription_id": "mio_lifestyle",
                        "generated_at": "2026-12-08 08:00:09",
                        "synthesized": {
                            "persona_reflection": "今天看到花蓮獨立書店的介紹，好想找個週末慢慢散步去看看。"
                        },
                        "raw_sources": [
                            {
                                "title": "前進花蓮獨立書店 - 自由藝文網",
                                "link": "https://example.com/hualien-bookstore",
                                "source": "自由藝文網",
                            },
                            {
                                "title": "台北公園傍晚散步地圖",
                                "link": "https://example.com/taipei-park",
                                "source": "生活誌",
                            },
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            items = discover_morning_reading_candidates(morning_reading_path=mr_path, max_results=2)
            self.assertEqual(len(items), 2)
            self.assertEqual(items[0]["source"], "morning_reading_rss")
            self.assertFalse(items[0]["reply_allowed"])
            self.assertTrue(items[0]["post_inspiration"])
            self.assertTrue(items[0]["id"].startswith("mr-"))
            self.assertIn("花蓮獨立書店", items[0]["title"])

    def test_build_image_generation_prompt_derives_scene_from_post_text(self) -> None:
        bundle = build_image_generation_prompt("今天晨讀看到花蓮獨立書店和台北咖啡節的分享。")
        self.assertIn("independent bookstore", bundle["generation_prompt"])
        self.assertIn("pour-over coffee", bundle["generation_prompt"])
        self.assertIn("獨立書店", bundle["image_alt_text"])

    def test_generate_morning_image_draft_fail_closed_without_generated_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            mr_path = tmp_path / "morning_reading.json"
            out_dir = tmp_path / "drafts"
            mr_path.write_text(
                json.dumps(
                    {
                        "subscription_id": "mio_lifestyle",
                        "generated_at": "2026-12-08 08:00:09",
                        "synthesized": {
                            "persona_reflection": "看到獨立書店的故事，覺得放慢節奏也是一種創作養分。",
                        },
                        "raw_sources": [
                            {"title": "前進花蓮獨立書店 - 自由藝文網", "link": "https://example.com/1"}
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            res = generate_morning_image_draft(
                morning_reading_path=mr_path,
                output_dir=out_dir,
                dry_run=False,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["status"], "pending_image_generation")
            self.assertIsNone(res["image_path"])

            spec = json.loads(Path(res["json_path"]).read_text(encoding="utf-8"))
            self.assertEqual(spec["status"], "pending_image_generation")
            self.assertIn("image_generation_request", spec)

            # Now attach a freshly generated high-res image (>= 100 KB)
            fresh_img = out_dir / "mio-post-20261208-morning-intel-image-v1.png"
            fresh_img.write_bytes(b"\x89PNG" + b"\x00" * MIN_REAL_IMAGE_BYTES)
            res2 = generate_morning_image_draft(
                morning_reading_path=mr_path,
                output_dir=out_dir,
                dry_run=False,
            )
            self.assertEqual(res2["status"], "ready_for_review")
            self.assertEqual(res2["image_path"], str(fresh_img))

    def test_resolve_visual_state_applies_season_hair_body_and_wardrobe(self) -> None:
        self.assertEqual(detect_season(12), "winter")
        self.assertEqual(detect_season(7), "summer")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            vs_path = tmp_path / "visual_state.json"
            cat_path = tmp_path / "catalog.json"
            vs_path.write_text(
                json.dumps(
                    {
                        "temporal_state": {
                            "hairstyle": {"length": "medium", "style": "low ponytail", "color": "deep brown"},
                            "body_condition": {"build": "slim natural", "recent_trend": "toned"},
                            "accessories": ["thin metal glasses"],
                            "mood_expression": "gentle smile",
                        }
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            cat_path.write_text(
                json.dumps(
                    {
                        "items": [
                            {
                                "id": "mio-winter-coat-01",
                                "name": "oatmeal wool coat over cream turtleneck",
                                "seasons": ["winter"],
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            vs = resolve_visual_state(month=12, visual_state_path=vs_path, wardrobe_catalog_path=cat_path)
            self.assertEqual(vs["season"], "winter")
            self.assertEqual(vs["wardrobe_item_id"], "mio-winter-coat-01")
            self.assertIn("low ponytail", vs["hairstyle"])
            self.assertTrue(vs["require_reference_image_conditioning"])

            bundle = build_image_generation_prompt("今天去獨立書店散步", visual_state=vs)
            self.assertIn("oatmeal wool coat", bundle["generation_prompt"])
            self.assertIn("thin metal glasses", bundle["generation_prompt"])
            self.assertIn("Reference-conditioned", bundle["generation_prompt"])

    def test_gemini_web_image_gen_instruction_and_missing_ref_fail_closed(self) -> None:
        from scripts.mio_gemini_web_image_gen import (
            build_reference_conditioned_instruction,
            generate_image_via_gemini_web,
        )

        inst = build_reference_conditioned_instruction("Cozy winter bookstore scene.")
        self.assertIn("attached reference portrait", inst)
        self.assertIn("right eye", inst)
        self.assertIn("Cozy winter bookstore scene.", inst)

        res = generate_image_via_gemini_web(
            prompt="test",
            reference_image=Path("/nonexistent/ref.jpg"),
            output_path=Path("/tmp/out.png"),
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "REFERENCE_IMAGE_MISSING")


if __name__ == "__main__":
    unittest.main()
