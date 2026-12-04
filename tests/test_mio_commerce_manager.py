"""Tests for Mio Commercial Talent Manager (project-derived, Gaia-reviewed)."""
from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from agent_core.gaia_decision_record import issue_review_record
from agent_core.gaia_intake import Decision, Disposition, Proposal
from scripts.mio_commerce_manager import (
    collect_funnel_metrics,
    evaluate_strategy,
    run_manager_cycle,
    verify_gaia_record,
)


class MioCommerceManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.data_root = self.root / "agent-data"
        self.dist_dir = self.root / "dist"
        self.commerce_dir = self.data_root / "personas" / "sunlake-milkcat" / "commerce"
        self.revenue_dir = self.data_root / "personas" / "sunlake-milkcat" / "revenue"
        self.commerce_dir.mkdir(parents=True, exist_ok=True)
        self.revenue_dir.mkdir(parents=True, exist_ok=True)

        (self.revenue_dir / "ledger.json").write_text(
            json.dumps(
                {
                    "schema": "agentos.persona-revenue-ledger/v1",
                    "monthly_subscription_cost_usd": 20.0,
                    "monthly_api_budget_cap_usd": 5.0,
                    "total_earned_usd": 0.0,
                    "current_month_earned_usd": 0.0,
                    "active_payment_channels": [{"id": "buymeacoffee", "url": "https://buymeacoffee.com/registerc"}],
                    "receipts": [],
                }
            ),
            encoding="utf-8",
        )
        (self.commerce_dir / "catalog.json").write_text(
            json.dumps(
                {
                    "schema": "agentos.mio-commerce-catalog/v1",
                    "products": [{"id": "mio-ai-autonomy-starter-kit-v1", "price_usd": 9.0, "price_twd": 290}],
                }
            ),
            encoding="utf-8",
        )

        # 建立合法簽章之 Gaia Review Record
        prop = Proposal(
            title="Mio Commercial Talent Manager (Project-Derived Operator)",
            kind="project",
            related_asset_ids=("project://studio-web",),
        )
        dec = Decision(Disposition.EXTEND_PROJECT, "project://studio-web", ("existing_project:project://studio-web",))
        rec = issue_review_record(prop, dec, source_refs=("unit:test",), reviewed_at="2026-12-02T00:00:00+00:00")
        (self.commerce_dir / "gaia_review_record.json").write_text(
            json.dumps(
                {
                    "review": {
                        "schema": rec.schema,
                        "proposal": rec.proposal,
                        "decision": rec.decision,
                        "source_refs": list(rec.source_refs),
                        "reviewed_at": rec.reviewed_at,
                        "content_hash": rec.content_hash,
                        "authority": rec.authority,
                    },
                    "governance_directory_classification": {
                        "disposition": "EXTEND_PROJECT",
                        "canonical_parent": "project://studio-web",
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        # 建立模擬 Nginx access log (包含真人、404 與應排除的 bot)
        self.access_log = self.root / "access.log"
        self.access_log.write_text(
            "\n".join(
                [
                    '203.0.113.10 - - [02/Dec/2026:01:00:00 +0000] "GET /mio/ HTTP/1.1" 200 4500 "-" "Mozilla/5.0"',
                    '203.0.113.10 - - [02/Dec/2026:01:05:00 +0000] "GET /mio/shop/ HTTP/1.1" 200 3600 "-" "Mozilla/5.0"',
                    '203.0.113.11 - - [02/Dec/2026:02:00:00 +0000] "GET /mio/downloads/ai-agent-anti-spin-checklist-free.md HTTP/1.1" 200 1800 "-" "Mozilla/5.0"',
                    '198.51.100.2 - - [02/Dec/2026:02:10:00 +0000] "GET /mio/ HTTP/1.1" 200 4500 "-" "Googlebot/2.1 (+http://www.google.com/bot.html)"',
                    '203.0.113.99 - - [02/Dec/2026:02:15:00 +0000] "GET /mio/notfound HTTP/1.1" 404 120 "-" "Mozilla/5.0"',
                ]
            )
            + "\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_gaia_record_integrity_and_funnel_parsing(self) -> None:
        gaia = verify_gaia_record(self.commerce_dir)
        self.assertTrue(gaia["verified"])
        self.assertEqual(gaia["governance_parent"], "project://studio-web")

        now = datetime(2026, 12, 2, 3, 0, tzinfo=timezone.utc)
        metrics = collect_funnel_metrics(
            commerce_dir=self.commerce_dir,
            revenue_dir=self.revenue_dir,
            access_log=self.access_log,
            now=now,
        )
        self.assertTrue(metrics["access_log_readable"])
        self.assertEqual(metrics["unique_visitors_7d"], 2)  # 203.0.113.10 & .11 (bot 與 404 排除)
        self.assertEqual(metrics["pageviews_7d"], 3)
        self.assertEqual(metrics["shop_views_7d"], 1)
        self.assertEqual(metrics["free_downloads_7d"], 1)

    def test_strategy_decision_matrix(self) -> None:
        self.assertEqual(
            evaluate_strategy({"unique_visitors_7d": 50}, {"p0_incident": True, "blockers": ["webhook_secret_missing"]})["stage"],
            "ops_remediation",
        )
        self.assertEqual(
            evaluate_strategy({"unique_visitors_7d": 5, "free_downloads_7d": 0, "orders_count": 0}, {"p0_incident": False})["stage"],
            "traffic_acquisition",
        )
        self.assertEqual(
            evaluate_strategy({"unique_visitors_7d": 40, "free_downloads_7d": 3, "shop_views_7d": 10, "orders_count": 0}, {"p0_incident": False})["stage"],
            "paid_conversion",
        )
        self.assertEqual(
            evaluate_strategy({"current_month_earned_usd": 27.0, "monthly_target_usd": 20.0}, {"p0_incident": False})["stage"],
            "scale_stage2",
        )

    def test_manager_cycle_outputs_and_telegram_dedup(self) -> None:
        sent_tg: list[str] = []

        def fake_tg(tok: str, chat: str, msg: str) -> tuple[bool, str]:
            sent_tg.append(msg)
            return True, "sent"

        now = datetime(2026, 12, 2, 3, 0, tzinfo=timezone.utc)
        env_patch = {"TELEGRAM_BOT_TOKEN": "dummy-bot-tok", "TELEGRAM_CHANNEL_ID": "dummy-chat-id"}
        with patch.dict(os.environ, env_patch, clear=False):
            r1 = run_manager_cycle(
                data_root=self.data_root,
                dist_dir=self.dist_dir,
                access_log=self.access_log,
                notify_telegram=True,
                now=now,
                status_probe=lambda _: {"ok": True, "webhook_configured": True, "smtp_configured": True},
                threads_probe=lambda: "LOGIN_REQUIRED",
                telegram_sender=fake_tg,
            )
            self.assertFalse(r1["pantheon_member"])
            self.assertEqual(r1["role_tier"], "project_derived_operator")
            self.assertEqual(r1["parent_project"], "project://studio-web")
            self.assertTrue(r1["gaia_governance"]["verified"])
            self.assertTrue(r1["draft_created"])
            self.assertEqual(r1["telegram_notification"], "sent")
            self.assertEqual(len(sent_tg), 1)
            self.assertTrue(Path(r1["draft_path"]).is_file())
            self.assertIn("近 7 日真實不重複訪客 2 人", (self.dist_dir / "mio" / "index.html").read_text(encoding="utf-8"))

            # 同日第二次執行不得重複寄送 Telegram (防洗版去重)
            r2 = run_manager_cycle(
                data_root=self.data_root,
                dist_dir=self.dist_dir,
                access_log=self.access_log,
                notify_telegram=True,
                now=now,
                status_probe=lambda _: {"ok": True, "webhook_configured": True, "smtp_configured": True},
                threads_probe=lambda: "LOGIN_REQUIRED",
                telegram_sender=fake_tg,
            )
            self.assertEqual(r2["telegram_notification"], "skipped_dedup")
            self.assertEqual(len(sent_tg), 1)

            # 一旦出現新成交訂單，立即破格寄送戰報通知
            with sqlite3.connect(self.commerce_dir / "orders.sqlite3") as conn:
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS orders (id INTEGER PRIMARY KEY, provider TEXT, provider_event_id TEXT, event_type TEXT, product_id TEXT, amount_usd REAL, currency TEXT, buyer_email_hash TEXT, delivery_status TEXT, created_at TEXT)"
                )
                conn.execute(
                    "INSERT INTO orders (provider, provider_event_id, event_type, product_id, amount_usd, currency, buyer_email_hash, delivery_status, created_at) VALUES ('buymeacoffee', 'evt-1', 'extra_purchase.created', 'mio-ai-autonomy-starter-kit-v1', 9.0, 'USD', 'abc', 'emailed', '2026-12-02T03:05:00Z')"
                )
            r3 = run_manager_cycle(
                data_root=self.data_root,
                dist_dir=self.dist_dir,
                access_log=self.access_log,
                notify_telegram=True,
                now=now,
                status_probe=lambda _: {"ok": True, "webhook_configured": True, "smtp_configured": True},
                threads_probe=lambda: "AUTHENTICATED",
                telegram_sender=fake_tg,
            )
            self.assertEqual(r3["telegram_notification"], "sent")
            self.assertEqual(len(sent_tg), 2)

    def test_official_threads_receipt_probe_and_daily_capped_distribution(self) -> None:
        receipt_dir = self.data_root / "runtime" / "social"
        receipt_dir.mkdir(parents=True, exist_ok=True)
        (receipt_dir / "threads_token_refresh_latest.json").write_text(
            json.dumps(
                {
                    "schema": "agentos.threads-token-refresh-receipt/v1",
                    "ok": True,
                    "results": [
                        {
                            "binding_id": "galaxy:threads:persona:28875580788721778",
                            "ok": True,
                            "status": "verified",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        # Preserve an existing IG cross-promotion receipt in distribution_receipts.json
        (self.commerce_dir / "distribution_receipts.json").write_text(
            json.dumps(
                {
                    "schema": "agentos.mio-distribution-receipts/v1",
                    "receipts": [
                        {
                            "schema": "agentos.social-distribution-receipt/v1",
                            "platform": "instagram",
                            "account": "oursong_alstonhuang",
                            "media_id": "ig-123",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

        published_posts: list[tuple[str, str]] = []

        def fake_pub(text: str, write_intent_id: str) -> tuple[bool, dict]:
            published_posts.append((text, write_intent_id))
            return True, {
                "ok": True,
                "platform_object_id": "threads-obj-999",
                "completed_at": "2026-12-02T05:30:00Z",
            }

        now = datetime(2026, 12, 2, 5, 30, tzinfo=timezone.utc)
        r1 = run_manager_cycle(
            data_root=self.data_root,
            dist_dir=self.dist_dir,
            access_log=self.access_log,
            publish_threads=True,
            now=now,
            status_probe=lambda _: {"ok": True, "webhook_configured": True, "smtp_configured": True},
            threads_publisher=fake_pub,
        )
        self.assertEqual(r1["health"]["threads_session_state"], "AUTHENTICATED")
        self.assertEqual(r1["health"]["blockers"], [])
        self.assertEqual(r1["threads_publish"], "published:threads-obj-999")
        self.assertEqual(len(published_posts), 1)
        self.assertLessEqual(len(published_posts[0][0]), 500)
        self.assertIn("四條物理鐵律整理成免費檢核表", published_posts[0][0])

        saved_receipts = json.loads((self.commerce_dir / "distribution_receipts.json").read_text(encoding="utf-8"))
        self.assertEqual(len(saved_receipts["receipts"]), 2)
        self.assertEqual(saved_receipts["receipts"][0]["media_id"], "ig-123")
        self.assertEqual(saved_receipts["receipts"][1]["platform"], "threads")
        self.assertEqual(saved_receipts["receipts"][1]["platform_object_id"], "threads-obj-999")

        # Same-day second invocation must skip via daily cap (zero duplicate posts)
        r2 = run_manager_cycle(
            data_root=self.data_root,
            dist_dir=self.dist_dir,
            access_log=self.access_log,
            publish_threads=True,
            now=now,
            status_probe=lambda _: {"ok": True, "webhook_configured": True, "smtp_configured": True},
            threads_publisher=fake_pub,
        )
        self.assertEqual(r2["threads_publish"], "skipped_daily_cap")
        self.assertEqual(len(published_posts), 1)

    def test_threads_distribution_fail_closed_on_p0_or_unauth(self) -> None:
        called: list[str] = []

        def fake_pub(text: str, write_intent_id: str) -> tuple[bool, dict]:
            called.append(write_intent_id)
            return True, {"ok": True, "platform_object_id": "should-not-happen"}

        now = datetime(2026, 12, 2, 5, 30, tzinfo=timezone.utc)
        r_p0 = run_manager_cycle(
            data_root=self.data_root,
            dist_dir=self.dist_dir,
            access_log=self.access_log,
            publish_threads=True,
            now=now,
            status_probe=lambda _: {"ok": False, "webhook_configured": True, "smtp_configured": True},
            threads_probe=lambda: "AUTHENTICATED",
            threads_publisher=fake_pub,
        )
        self.assertEqual(r_p0["threads_publish"], "skipped_p0_incident")

        r_unauth = run_manager_cycle(
            data_root=self.data_root,
            dist_dir=self.dist_dir,
            access_log=self.access_log,
            publish_threads=True,
            now=now,
            status_probe=lambda _: {"ok": True, "webhook_configured": True, "smtp_configured": True},
            threads_probe=lambda: "LOGIN_REQUIRED",
            threads_publisher=fake_pub,
        )
        self.assertEqual(r_unauth["threads_publish"], "skipped_unauthenticated")
        self.assertEqual(called, [])


if __name__ == "__main__":
    unittest.main()
