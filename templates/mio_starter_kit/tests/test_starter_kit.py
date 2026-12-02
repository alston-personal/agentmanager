"""買家解壓後即可直接執行的端對端驗測套件（零外部依賴）。

執行指令：
  python3 -m unittest discover -s tests -v
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile

KIT_ROOT = Path(__file__).resolve().parents[1]
if str(KIT_ROOT) not in sys.path:
    sys.path.insert(0, str(KIT_ROOT))

from src.nginx_funnel_reporter import collect_funnel_metrics, dispatch_daily_briefing
from src.stagnation_breaker import ArtifactReceipt, ProducerContract, StagnationBreaker, TruthProvenanceGuard
from src.threads_oauth_refresher import ThreadsTokenError, refresh_all_threads_tokens
from src.webhook_fulfillment_server import FulfillmentApp, SmtpConfig, create_server


def _sign(raw: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()


class StarterKitEndToEndTests(unittest.TestCase):
    def test_webhook_fulfillment_security_amount_guard_and_download(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pkg = root / "packages" / "demo-kit.zip"
            pkg.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(pkg, "w") as zf:
                zf.writestr("hello.txt", "starter-kit-ok")
            expected_bytes = pkg.read_bytes()

            emails: list[dict[str, str]] = []
            secret = "kit-webhook-secret-demo"
            app = FulfillmentApp(
                db_path=root / "orders.sqlite3",
                package_path=pkg,
                ledger_path=root / "ledger.json",
                secret=secret,
                base_url="https://example.org/api/commerce/v1",
                smtp_config=SmtpConfig(user="bot@example.org", password="pw"),
                min_fulfill_amount_usd=4.5,
                max_downloads=2,
                mail_sender=lambda cfg, to, subj, body: emails.append({"to": to, "body": body}),
            )
            httpd = create_server(app, host="127.0.0.1", port=0)
            port = httpd.server_address[1]
            t = threading.Thread(target=httpd.serve_forever, daemon=True)
            t.start()
            try:
                def call(method: str, path: str, body: bytes | None = None, headers: dict[str, str] | None = None):
                    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=body, headers=headers or {}, method=method)
                    try:
                        with urllib.request.urlopen(req, timeout=5) as r:
                            return r.status, r.read()
                    except urllib.error.HTTPError as e:
                        return e.code, e.read()

                # 1. 無效簽章必須回傳 401
                bad_raw = json.dumps({"type": "support.created", "data": {"id": "e0", "amount": 5}}).encode("utf-8")
                c1, _ = call("POST", "/v1/webhook/bmc", bad_raw, {"X-Signature-Sha256": "invalid"})
                self.assertEqual(c1, 401)

                # 2. $1 小額贊助低於門檻，必須忽略且不發信
                small_raw = json.dumps({"type": "support.created", "data": {"id": "e1", "amount": 1.0, "supporter_email": "fan@example.org"}}).encode("utf-8")
                c2, b2 = call("POST", "/v1/webhook/bmc", small_raw, {"X-Signature-Sha256": _sign(small_raw, secret)})
                self.assertEqual(c2, 200)
                self.assertEqual(json.loads(b2)["reason"], "below_minimum_fulfill_amount")
                self.assertEqual(len(emails), 0)

                # 3. $5 合法結帳，自動發信＋更新帳本＋重放冪等
                paid_raw = json.dumps({"type": "extra_purchase.created", "data": {"id": "e2", "amount": 5.0, "supporter_email": "buyer@example.org"}}).encode("utf-8")
                sig = _sign(paid_raw, secret)
                c3, b3 = call("POST", "/v1/webhook/bmc", paid_raw, {"X-Signature-Sha256": sig})
                self.assertEqual(c3, 200)
                self.assertEqual(json.loads(b3)["delivery_status"], "emailed")
                self.assertEqual(len(emails), 1)

                c3_dup, b3_dup = call("POST", "/v1/webhook/bmc", paid_raw, {"X-Signature-Sha256": sig})
                self.assertEqual(c3_dup, 200)
                self.assertEqual(json.loads(b3_dup)["status"], "duplicate_ignored")
                self.assertEqual(len(emails), 1)

                # 4. 下載 2 次成功，第 3 次回傳 410 Gone
                m = re.search(r"/download/([A-Za-z0-9_-]+)", emails[0]["body"])
                self.assertIsNotNone(m)
                tok = m.group(1)
                for _ in range(2):
                    dc, db = call("GET", f"/api/commerce/v1/download/{tok}")
                    self.assertEqual(dc, 200)
                    self.assertEqual(db, expected_bytes)
                dc_over, _ = call("GET", f"/api/commerce/v1/download/{tok}")
                self.assertEqual(dc_over, 410)
            finally:
                httpd.shutdown()
                httpd.server_close()
                t.join(timeout=2)

    def test_stagnation_breaker_and_truth_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            contract = ProducerContract(role_id="worker-a", mode="producer")
            rejected = contract.validate_cycle(artifacts=[], claimed_summary="系統一切正常")
            self.assertFalse(rejected["accepted"])

            artifact_file = root / "output.md"
            artifact_file.write_text("# deliverable\n", encoding="utf-8")
            accepted = contract.validate_cycle(
                artifacts=[ArtifactReceipt.from_file(artifact_file)],
                claimed_summary="產出規格完成",
            )
            self.assertTrue(accepted["accepted"])

            breaker = StagnationBreaker(root / "breaker.json", threshold=3)
            self.assertEqual(breaker.record_cycle(produced_artifacts=[])["status"], "WARN_EMPTY_CYCLE")
            self.assertEqual(breaker.record_cycle(produced_artifacts=[])["status"], "WARN_EMPTY_CYCLE")
            self.assertEqual(breaker.record_cycle(produced_artifacts=[])["status"], "TRIPPED_FROZEN")
            self.assertTrue(breaker.record_cycle(produced_artifacts=[ArtifactReceipt.from_file(artifact_file)])["frozen"])

            ledger = root / "ledger.json"
            ledger.write_text(json.dumps({"receipts": [{"amount_usd": 5.0}]}), encoding="utf-8")
            self.assertFalse(TruthProvenanceGuard.verify_revenue_claim(claimed_usd=20.0, ledger_path=ledger)["ok"])
            self.assertTrue(TruthProvenanceGuard.verify_revenue_claim(claimed_usd=5.0, ledger_path=ledger)["ok"])

    def test_nginx_funnel_reporter_and_telegram_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            log_file = root / "access.log"
            log_file.write_text(
                "\n".join(
                    [
                        '203.0.113.5 - - [02/Dec/2026:01:00:00 +0000] "GET /mio/ HTTP/1.1" 200 1024 "-" "Mozilla/5.0"',
                        '203.0.113.5 - - [02/Dec/2026:01:05:00 +0000] "GET /mio/shop/ HTTP/1.1" 200 1024 "-" "Mozilla/5.0"',
                        '203.0.113.6 - - [02/Dec/2026:01:10:00 +0000] "GET /mio/downloads/free.md HTTP/1.1" 200 512 "-" "Mozilla/5.0"',
                        '198.51.100.2 - - [02/Dec/2026:01:12:00 +0000] "GET /mio/ HTTP/1.1" 200 1024 "-" "Googlebot/2.1"',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            now = datetime(2026, 12, 2, 2, 0, tzinfo=timezone.utc)
            metrics = collect_funnel_metrics(access_log=log_file, now=now)
            self.assertEqual(metrics["unique_visitors_7d"], 2)
            self.assertEqual(metrics["shop_views_7d"], 1)
            self.assertEqual(metrics["free_downloads_7d"], 1)

            sent: list[str] = []
            state = root / "tg_state.json"
            old_tok = os.environ.get("TELEGRAM_BOT_TOKEN")
            old_chat = os.environ.get("TELEGRAM_CHANNEL_ID")
            os.environ["TELEGRAM_BOT_TOKEN"] = "demo-tok"
            os.environ["TELEGRAM_CHANNEL_ID"] = "demo-chat"
            try:
                self.assertEqual(
                    dispatch_daily_briefing(metrics=metrics, orders_count=0, earned_usd=0.0, state_path=state, now=now, sender=lambda t, c, m: sent.append(m) or True),
                    "sent",
                )
                self.assertEqual(
                    dispatch_daily_briefing(metrics=metrics, orders_count=0, earned_usd=0.0, state_path=state, now=now, sender=lambda t, c, m: sent.append(m) or True),
                    "skipped_dedup",
                )
                self.assertEqual(len(sent), 1)
            finally:
                if old_tok is None:
                    os.environ.pop("TELEGRAM_BOT_TOKEN", None)
                else:
                    os.environ["TELEGRAM_BOT_TOKEN"] = old_tok
                if old_chat is None:
                    os.environ.pop("TELEGRAM_CHANNEL_ID", None)
                else:
                    os.environ["TELEGRAM_CHANNEL_ID"] = old_chat

    def test_threads_refresher_updates_0600_and_never_clobbers_on_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cred = root / "credentials.json"
            receipt = root / "receipt.json"
            cred.write_text(
                json.dumps(
                    {
                        "bindings": {
                            "acc:threads:persona:123": {
                                "platform": "threads",
                                "provider_account_id": "123",
                                "username": "mio.milkcat",
                                "access_token": "OLD_SECRET",
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            os.chmod(cred, 0o600)

            rc_err, _ = refresh_all_threads_tokens(
                credential_path=cred,
                receipt_path=receipt,
                fetcher=lambda url, **kw: (_ for _ in ()).throw(ThreadsTokenError("http_400")),
            )
            self.assertEqual(rc_err, 1)
            self.assertEqual(json.loads(cred.read_text())["bindings"]["acc:threads:persona:123"]["access_token"], "OLD_SECRET")

            def ok_fetcher(url: str, *, headers=None):
                if "/refresh_access_token" in url:
                    return {"access_token": "NEW_SECRET"}
                return {"id": "123", "username": "mio.milkcat"}

            rc_ok, rec_ok = refresh_all_threads_tokens(credential_path=cred, receipt_path=receipt, fetcher=ok_fetcher)
            self.assertEqual(rc_ok, 0)
            self.assertEqual(json.loads(cred.read_text())["bindings"]["acc:threads:persona:123"]["access_token"], "NEW_SECRET")
            self.assertEqual(stat.S_IMODE(cred.stat().st_mode), 0o600)
            self.assertNotIn("NEW_SECRET", receipt.read_text())


if __name__ == "__main__":
    unittest.main()
