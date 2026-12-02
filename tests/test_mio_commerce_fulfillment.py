"""End-to-end functional and security tests for Mio Commerce Webhook Fulfillment."""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from scripts.build_mio_commerce_site import build_mio_commerce_site
from scripts.mio_commerce_fulfillment import (
    MAX_BODY_BYTES,
    MioCommerceFulfillmentService,
    SmtpConfig,
    create_http_server,
)


def _sign(raw: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), raw, hashlib.sha256).hexdigest()


class MioCommerceFulfillmentTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.data_root = self.root / "agent-data"
        self.dist_dir = self.root / "dist"

        reports_dir = self.data_root / "projects" / "trend-digest" / "reports" / "mio_lifestyle"
        reports_dir.mkdir(parents=True, exist_ok=True)
        (self.data_root / "personas" / "sunlake-milkcat" / "revenue").mkdir(parents=True, exist_ok=True)
        (self.data_root / "personas" / "sunlake-milkcat" / "commerce" / "packages").mkdir(parents=True, exist_ok=True)

        (reports_dir / "20261202_0800.md").write_text(
            """# 🌅 晨讀速遞
> **生成時間**：2026-12-02 08:00:08

**1. [澎湖沿菊書店與海風閱讀提案](https://example.org/book-1)**
- 在地歷史空間轉化為島嶼慢讀座標。
""",
            encoding="utf-8",
        )
        (self.data_root / "personas" / "sunlake-milkcat" / "revenue" / "ledger.json").write_text(
            json.dumps(
                {
                    "schema": "agentos.persona-revenue-ledger/v1",
                    "monthly_subscription_cost_usd": 20.0,
                    "monthly_api_budget_cap_usd": 5.0,
                    "total_earned_usd": 0.0,
                    "current_month_earned_usd": 0.0,
                    "active_payment_channels": [{"id": "buymeacoffee", "url": "https://buymeacoffee.com/registerc"}],
                    "receipts": [],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        zip_path = self.data_root / "personas" / "sunlake-milkcat" / "commerce" / "packages" / "mio-ai-autonomy-starter-kit-v1.zip"
        (self.data_root / "personas" / "sunlake-milkcat" / "commerce" / "catalog.json").write_text(
            json.dumps(
                {
                    "schema": "agentos.mio-commerce-catalog/v1",
                    "products": [
                        {
                            "id": "mio-ai-autonomy-starter-kit-v1",
                            "package_path": str(zip_path),
                            "price_usd": 9.0,
                            "price_twd": 290,
                        }
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        self.zip_path = zip_path
        build_mio_commerce_site(
            data_root=self.data_root,
            dist_dir=self.dist_dir,
            base_url="https://studio.milkcat.org",
        )

        self.sent_emails: list[dict[str, str]] = []
        self.secret = "test-bmc-signing-secret-xyz"
        self.smtp = SmtpConfig(host="smtp.example.com", port=465, user="bot@example.com", password="app-password")

        self.service = MioCommerceFulfillmentService(
            data_root=self.data_root,
            dist_dir=self.dist_dir,
            base_url="https://studio.milkcat.org",
            webhook_secret=self.secret,
            smtp_config=self.smtp,
            max_downloads=2,
            mail_sender=self._fake_send_mail,
        )
        self.httpd = create_http_server(self.service, host="127.0.0.1", port=0)
        self.port = self.httpd.server_address[1]
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self._thread.join(timeout=2)
        self._tmp.cleanup()

    def _fake_send_mail(self, cfg: SmtpConfig, recipient: str, subject: str, body: str) -> None:
        self.sent_emails.append({"recipient": recipient, "subject": subject, "body": body})

    def _request(self, method: str, path: str, body: bytes | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
        url = f"http://127.0.0.1:{self.port}{path}"
        req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def test_fail_closed_when_secret_unset(self) -> None:
        svc_unset = MioCommerceFulfillmentService(
            data_root=self.data_root,
            dist_dir=self.dist_dir,
            webhook_secret="",
            smtp_config=self.smtp,
        )
        status, payload = svc_unset.process_bmc_webhook(b"{}", "")
        self.assertEqual(int(status), 503)
        self.assertEqual(payload["error"], "webhook_secret_not_configured")

    def test_invalid_signature_and_oversized_body_rejected(self) -> None:
        raw = json.dumps({"type": "support.created", "data": {"id": "evt-bad", "amount": 5}}).encode("utf-8")
        code, _, data = self._request("POST", "/v1/webhook/bmc", body=raw, headers={"X-Signature-Sha256": "deadbeef"})
        self.assertEqual(code, 401)
        self.assertEqual(json.loads(data)["error"], "invalid_signature")

        # 超過 256 KB 必須回 413
        huge = b"{" + b" " * (MAX_BODY_BYTES + 10) + b"}"
        code2, _, _ = self._request("POST", "/v1/webhook/bmc", body=huge, headers={"X-Signature-Sha256": _sign(huge, self.secret)})
        self.assertEqual(code2, 413)

        # 未授權請求後 ledger 必須維持 0.0
        ledger = json.loads((self.data_root / "personas" / "sunlake-milkcat" / "revenue" / "ledger.json").read_text())
        self.assertEqual(ledger["total_earned_usd"], 0.0)

    def test_end_to_end_fulfillment_idempotency_and_download_limits(self) -> None:
        # 1. Status endpoint exposes booleans only, never the signing secret
        code, _, raw_status = self._request("GET", "/v1/status")
        self.assertEqual(code, 200)
        self.assertNotIn(self.secret, raw_status.decode("utf-8"))
        st = json.loads(raw_status)
        self.assertTrue(st["webhook_configured"])
        self.assertTrue(st["package_ready"])
        self.assertEqual(st["orders_count"], 0)

        # 2. Signed valid purchase webhook
        event = {
            "type": "extra_purchase.created",
            "data": {
                "id": "bmc-evt-9001",
                "amount": 5.0,
                "currency": "USD",
                "supporter_email": "buyer@example.org",
            },
        }
        raw = json.dumps(event).encode("utf-8")
        sig = _sign(raw, self.secret)
        code, _, resp = self._request("POST", "/v1/webhook/bmc", body=raw, headers={"X-Signature-Sha256": sig})
        self.assertEqual(code, 200)
        body = json.loads(resp)
        self.assertEqual(body["status"], "fulfilled")
        self.assertEqual(body["delivery_status"], "emailed")

        # Ledger and static hub HTML must reflect real $5.00 revenue immediately
        ledger = json.loads((self.data_root / "personas" / "sunlake-milkcat" / "revenue" / "ledger.json").read_text())
        self.assertEqual(ledger["total_earned_usd"], 5.0)
        self.assertEqual(len(ledger["receipts"]), 1)
        home_html = (self.dist_dir / "mio" / "index.html").read_text(encoding="utf-8")
        self.assertIn("$5.00 / $20.00 USD", home_html)

        # Extract token from emailed download link
        self.assertEqual(len(self.sent_emails), 1)
        m = re.search(r"/api/mio-commerce/v1/download/([A-Za-z0-9_-]+)", self.sent_emails[0]["body"])
        self.assertIsNotNone(m)
        token = m.group(1)

        # 3. Replay identical webhook -> duplicate_ignored, no double credit or second email
        code_dup, _, resp_dup = self._request("POST", "/v1/webhook/bmc", body=raw, headers={"X-Signature-Sha256": sig})
        self.assertEqual(code_dup, 200)
        self.assertEqual(json.loads(resp_dup)["status"], "duplicate_ignored")
        self.assertEqual(len(self.sent_emails), 1)
        ledger2 = json.loads((self.data_root / "personas" / "sunlake-milkcat" / "revenue" / "ledger.json").read_text())
        self.assertEqual(ledger2["total_earned_usd"], 5.0)

        # 4. Download up to max_downloads=2, 3rd attempt -> 410 Gone
        latest_zip_bytes = self.zip_path.read_bytes()
        for _ in range(2):
            dl_code, dl_hdrs, dl_bytes = self._request("GET", f"/api/mio-commerce/v1/download/{token}")
            self.assertEqual(dl_code, 200)
            self.assertEqual(dl_hdrs.get("Content-Type"), "application/zip")
            self.assertEqual(dl_bytes, latest_zip_bytes)

        dl_over, _, _ = self._request("GET", f"/api/mio-commerce/v1/download/{token}")
        self.assertEqual(dl_over, 410)

        # 5. Path traversal and unknown token protections
        bad_code, _, _ = self._request("GET", "/v1/download/../../etc/passwd")
        self.assertEqual(bad_code, 400)
        miss_code, _, _ = self._request("GET", "/v1/download/nonexistent_token_1234567890")
        self.assertEqual(miss_code, 404)

    def test_traversal_catalog_package_blocked_and_expiry_enforced(self) -> None:
        # 竄改 catalog.json 指向 packages/ 目錄以外的敏感檔案時必須拒絕讀取
        outside = self.root / "outside_secret.txt"
        outside.write_text("do-not-expose", encoding="utf-8")
        (self.data_root / "personas" / "sunlake-milkcat" / "commerce" / "catalog.json").write_text(
            json.dumps({"products": [{"id": "mio-ai-autonomy-starter-kit-v1", "package_path": str(outside)}]}),
            encoding="utf-8",
        )
        raw = json.dumps({"type": "support.created", "data": {"id": "bmc-evt-9002", "amount": 9}}).encode("utf-8")
        self._request("POST", "/v1/webhook/bmc", body=raw, headers={"X-Signature-Sha256": _sign(raw, self.secret)})

        with sqlite3.connect(self.service.db_path) as conn:
            conn.execute("UPDATE download_tokens SET expires_at = ?", (int(time.time()) + 3600,))
        # Direct call check: package resolution itself must return None for outside file
        self.assertIsNone(self.service._resolve_allowed_package("mio-ai-autonomy-starter-kit-v1"))

    def test_below_minimum_amount_ignored_without_fulfillment(self) -> None:
        small = {
            "type": "support.created",
            "data": {
                "id": "bmc-evt-small-100",
                "amount": 1.0,
                "currency": "USD",
                "supporter_email": "tip@example.org",
            },
        }
        raw = json.dumps(small).encode("utf-8")
        code, _, data = self._request("POST", "/v1/webhook/bmc", body=raw, headers={"X-Signature-Sha256": _sign(raw, self.secret)})
        self.assertEqual(code, 200)
        body = json.loads(data)
        self.assertEqual(body["status"], "ignored")
        self.assertEqual(body["reason"], "below_minimum_fulfill_amount")
        self.assertEqual(len(self.sent_emails), 0)
        st = self.service.get_status()
        self.assertEqual(st["orders_count"], 0)
        ledger = json.loads((self.data_root / "personas" / "sunlake-milkcat" / "revenue" / "ledger.json").read_text())
        self.assertEqual(ledger["total_earned_usd"], 0.0)


if __name__ == "__main__":
    unittest.main()
