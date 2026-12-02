"""Tests for Mio commercial hub generator, SEO static index receipts, and original starter kit ZIP."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.build_mio_commerce_site import (
    PRODUCT_PACKAGE_FILENAME,
    build_mio_commerce_site,
    parse_lifestyle_reports,
)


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
                        {"id": "mio-ai-autonomy-starter-kit-v1", "price_usd": 5.0, "price_twd": 160}
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        # 相容輔助解析器測試用報告
        (self.reports_dir / "20261202_0800.md").write_text(
            """# 🌅 晨讀速遞
> **生成時間**：2026-12-02 08:00:08

**1. 查詢「城市散步」熱門動態探索**
- HTTP Error 429

**2. [澎湖沿菊書店與海風閱讀提案](https://example.org/book-1)**
- 在地歷史空間轉化為島嶼慢讀座標。
""",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_parse_filters_noise_and_deduplicates(self) -> None:
        entries = parse_lifestyle_reports(self.reports_dir)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].url, "https://example.org/book-1")

    def test_build_renders_static_index_and_original_kit_zip(self) -> None:
        receipt = build_mio_commerce_site(
            data_root=self.data_root,
            dist_dir=self.dist_dir,
            base_url="https://studio.milkcat.org",
        )

        self.assertEqual(receipt["capability_id"], "web.static-index.render")
        self.assertEqual(receipt["product_id"], "mio-ai-autonomy-starter-kit-v1")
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
                self.dist_dir / "mio" / "guides" / "ai-agent-passive-income-blueprint-2026" / "index.html",
                "https://studio.milkcat.org/mio/guides/ai-agent-passive-income-blueprint-2026/",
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
        self.assertIn("$5 USD / NT$160", home_html)

        # 驗證原創工具箱 v2.2 ZIP 內含全部 17 份檔案，且買家解壓縮後執行 unittest 100% 通過
        self.assertEqual(receipt["product_package"]["files_count"], 17)
        zip_path = Path(receipt["product_package"]["path"])
        self.assertEqual(zip_path.name, PRODUCT_PACKAGE_FILENAME)
        self.assertTrue(zip_path.is_file())
        expected_arcnames = {
            "README.md",
            "THREADS_SETUP_GUIDE.md",
            "deploy/.env.example",
            "deploy/nginx-commerce.conf",
            "deploy/systemd-fulfillment.service",
            "deploy/systemd-persona-loop.timer",
            "deploy/systemd-token-refresh.timer",
            "prompts/anti_spin_pdca_system_rules.md",
            "seed/mio_gen0_persona_ir_seed.json",
            "src/autonomous_persona_loop.py",
            "src/clone_persona.py",
            "src/init_threads_token.py",
            "src/nginx_funnel_reporter.py",
            "src/stagnation_breaker.py",
            "src/threads_oauth_refresher.py",
            "src/webhook_fulfillment_server.py",
            "tests/test_starter_kit.py",
        }
        extract_dir = self.root / "buyer_unzipped"
        with zipfile.ZipFile(zip_path, "r") as zf:
            self.assertEqual(set(zf.namelist()), expected_arcnames)
            zf.extractall(extract_dir)

        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd=extract_dir,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("OK", proc.stderr + proc.stdout)

    def test_catalog_checkout_url_overrides_channel_fallback(self) -> None:
        direct_shop_url = "https://buymeacoffee.com/registerc/e/605161"
        (self.data_root / "personas" / "sunlake-milkcat" / "commerce" / "catalog.json").write_text(
            json.dumps(
                {
                    "schema": "agentos.mio-commerce-catalog/v1",
                    "products": [
                        {
                            "id": "mio-ai-autonomy-starter-kit-v1",
                            "price_usd": 5.0,
                            "price_twd": 160,
                            "checkout_url": direct_shop_url,
                        }
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        build_mio_commerce_site(
            data_root=self.data_root,
            dist_dir=self.dist_dir,
            base_url="https://studio.milkcat.org",
        )

        for html_path in (
            self.dist_dir / "mio" / "index.html",
            self.dist_dir / "mio" / "shop" / "index.html",
            self.dist_dir / "mio" / "guides" / "ai-agent-passive-income-blueprint-2026" / "index.html",
        ):
            self.assertIn(direct_shop_url, html_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
