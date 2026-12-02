"""Tests for Mio commerce hub generator, SEO static index receipts, and product ZIP."""
from __future__ import annotations

import json
import re
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.build_mio_commerce_site import build_mio_commerce_site, parse_lifestyle_reports


class MioCommerceSiteTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.data_root = self.root / "agent-data"
        self.dist_dir = self.root / "dist"

        self.reports_dir = self.data_root / "projects" / "trend-digest" / "reports" / "mio_lifestyle"
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        (self.data_root / "personas" / "sunlake-milkcat" / "revenue").mkdir(parents=True, exist_ok=True)
        (self.data_root / "personas" / "sunlake-milkcat" / "commerce").mkdir(parents=True, exist_ok=True)

        # 建立既有 activity 檔案，確認建置不會誤刪既有路徑
        self.existing_activity = self.dist_dir / "mio" / "activity" / "existing.json"
        self.existing_activity.parent.mkdir(parents=True, exist_ok=True)
        self.existing_activity.write_text('{"preserved": true}\n', encoding="utf-8")

        (self.data_root / "personas" / "sunlake-milkcat" / "revenue" / "ledger.json").write_text(
            json.dumps(
                {
                    "schema": "agentos.persona-revenue-ledger/v1",
                    "monthly_subscription_cost_usd": 20.0,
                    "monthly_api_budget_cap_usd": 5.0,
                    "total_earned_usd": 0.0,
                    "current_month_earned_usd": 0.0,
                    "active_payment_channels": [
                        {"id": "buymeacoffee", "url": "https://buymeacoffee.com/registerc"}
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        (self.data_root / "personas" / "sunlake-milkcat" / "commerce" / "catalog.json").write_text(
            json.dumps(
                {
                    "schema": "agentos.mio-commerce-catalog/v1",
                    "products": [
                        {"id": "mio-kit-tw-slow-living-v1", "price_usd": 5.0, "price_twd": 150}
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        # 寫入包含重複與 HTTP Error 雜訊的範例報告
        (self.reports_dir / "20261201_0800.md").write_text(
            """# 🌅 晨光美學
> **生成時間**：2026-12-01 08:00:27 | **目標視角**：`sunlake-milkcat`

**1. [澎湖沿菊書店與海風閱讀提案](https://example.org/book-1)**
- 在地歷史空間轉化為島嶼慢讀座標。

**2. [花蓮彼心書店山海選書](https://example.org/book-2)**
- 結合地方風土敘事的獨立書店。
""",
            encoding="utf-8",
        )
        (self.reports_dir / "20261202_0800.md").write_text(
            """# 🌅 晨讀速遞
> **生成時間**：2026-12-02 08:00:08 | **目標視角**：`sunlake-milkcat`

**1. 查詢「城市散步」熱門動態探索**
- 自動檢索時發生暫態提示: HTTP Error 429: Too Many Requests

**2. [澎湖沿菊書店與海風閱讀提案](https://example.org/book-1)**
- 重複測試條目應被去重。

**3. [九九峰雪墨空間手沖美學](https://example.org/coffee-1)**
- 日系建築與單品手沖的靜謐體驗。
""",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_parse_filters_noise_and_deduplicates(self) -> None:
        entries = parse_lifestyle_reports(self.reports_dir)
        urls = [e.url for e in entries]
        self.assertEqual(len(entries), 3)
        self.assertIn("https://example.org/book-1", urls)
        self.assertIn("https://example.org/book-2", urls)
        self.assertIn("https://example.org/coffee-1", urls)

    def test_build_renders_static_index_and_product_zip(self) -> None:
        receipt = build_mio_commerce_site(
            data_root=self.data_root,
            dist_dir=self.dist_dir,
            base_url="https://studio.milkcat.org",
        )

        self.assertEqual(receipt["capability_id"], "web.static-index.render")
        self.assertEqual(len(receipt["pages"]), 3)
        for page_receipt in receipt["pages"]:
            self.assertEqual(page_receipt["schema"], "agentos.web-static-index-receipt/v1")
            self.assertEqual(page_receipt["capability_id"], "web.static-index.render")
            self.assertEqual(page_receipt["robots"], "index,follow")

        # 驗證既有 activity 檔案完全保留
        self.assertTrue(self.existing_activity.is_file())

        # 驗證三個公開頁面在無 JS 環境下即可讀取完整語意資訊與收款連結
        expected_pages = [
            (self.dist_dir / "mio" / "index.html", "https://studio.milkcat.org/mio/"),
            (self.dist_dir / "mio" / "shop" / "index.html", "https://studio.milkcat.org/mio/shop/"),
            (
                self.dist_dir / "mio" / "guides" / "taiwan-slow-living-2026" / "index.html",
                "https://studio.milkcat.org/mio/guides/taiwan-slow-living-2026/",
            ),
        ]
        for html_path, canonical in expected_pages:
            html_text = html_path.read_text(encoding="utf-8")
            self.assertIn("<title>", html_text)
            self.assertEqual(len(re.findall(r"<h1>.*?</h1>", html_text, flags=re.S)), 1)
            self.assertIn(f'<link rel="canonical" href="{canonical}">', html_text)
            self.assertIn('<meta name="robots" content="index,follow">', html_text)
            self.assertIn("https://buymeacoffee.com/registerc", html_text)

        home_html = (self.dist_dir / "mio" / "index.html").read_text(encoding="utf-8")
        self.assertIn("$0.00 / $20.00 USD", home_html)
        self.assertIn("AI 數位角色", home_html)

        # 驗證 ZIP 商品包結構與 CSV BOM
        zip_path = Path(receipt["product_package"]["path"])
        self.assertTrue(zip_path.is_file())
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = set(zf.namelist())
            self.assertEqual(
                names,
                {
                    "01_台灣慢讀與風格空間資料庫_Notion可匯入.csv",
                    "02_2026台灣慢活與在地美學完整指南.md",
                    "03_個人慢讀與知識整理_Notion模板結構.md",
                    "README_上架文案_BuyMeACoffee與Portaly.md",
                },
            )
            csv_raw = zf.read("01_台灣慢讀與風格空間資料庫_Notion可匯入.csv")
            self.assertTrue(csv_raw.startswith(b"\xef\xbb\xbf"))
            self.assertIn("澎湖沿菊書店與海風閱讀提案", csv_raw.decode("utf-8-sig"))


if __name__ == "__main__":
    unittest.main()
