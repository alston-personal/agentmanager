import json
import tempfile
import unittest
from pathlib import Path

from scripts.mio_morning_image_draft_user import (
    generate_morning_image_draft,
    select_approved_image,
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

    def test_select_approved_image_matches_keywords_and_exists(self) -> None:
        asset = select_approved_image("今天去公園散步看夕陽")
        self.assertEqual(asset["image_path"], "personas/mio/approved/assets/mio-evening-park-20260920.png")
        self.assertTrue(asset["image_alt_text"])

        fallback = select_approved_image("完全沒有對應關鍵字的測試文字")
        self.assertEqual(fallback["image_path"], "personas/mio/approved/assets/mio-friday-window-20260925.jpg")

    def test_generate_morning_image_draft_creates_paired_txt_and_json(self) -> None:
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
                            "title": "週二晨讀：花蓮獨立書店散步",
                            "persona_reflection": "看到獨立書店的故事，覺得放慢節奏也是一種創作養分。",
                        },
                        "raw_sources": [
                            {"title": "前進花蓮獨立書店", "link": "https://example.com/1"}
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
            txt_file = Path(res["txt_path"])
            json_file = Path(res["json_path"])
            self.assertTrue(txt_file.is_file())
            self.assertTrue(json_file.is_file())

            spec = json.loads(json_file.read_text(encoding="utf-8"))
            self.assertIn("image_path", spec)
            self.assertIn("image_alt_text", spec)
            post_body = txt_file.read_text(encoding="utf-8")
            self.assertIn("前進花蓮獨立書店", post_body)
            self.assertIn("放慢節奏", post_body)


if __name__ == "__main__":
    unittest.main()
