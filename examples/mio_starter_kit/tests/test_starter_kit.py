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
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock
import urllib.error
import urllib.request
import zipfile

KIT_ROOT = Path(__file__).resolve().parents[1]
if str(KIT_ROOT) not in sys.path:
    sys.path.insert(0, str(KIT_ROOT))

from src.autonomous_persona_loop import resolve_threads_token, run_persona_cycle
from src.init_threads_token import init_threads_credential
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

    def test_real_clone_persona_dry_run_publish_ir_evolution_and_cooldown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clone_dir = root / "lan_persona"
            # 1. 真實透過 CLI 指令從 Mio Gen-0 種子 Clone 出第 1 代角色
            proc = subprocess.run(
                [
                    sys.executable,
                    "src/clone_persona.py",
                    "--name",
                    "小嵐",
                    "--handle",
                    "lan.ai.demo",
                    "--mission",
                    "紀錄獨立開發與閱讀實驗",
                    "--interests",
                    "獨立開發,閱讀筆記,手沖咖啡",
                    "--output-dir",
                    str(clone_dir),
                ],
                cwd=KIT_ROOT,
                capture_output=True,
                text=True,
                check=True,
            )
            clone_receipt = json.loads(proc.stdout)
            self.assertTrue(clone_receipt["ok"])
            self.assertEqual(clone_receipt["generation"], 1)
            self.assertEqual(clone_receipt["parent_ir_id"], "mio-ir-gen0-seed-v1")

            core = json.loads((clone_dir / "character_core.json").read_text(encoding="utf-8"))
            self.assertEqual(core["lineage"]["parent_character_id"], "sunlake-milkcat-ai-001")
            self.assertEqual(core["lineage"]["generation"], 1)

            ir_v1 = json.loads((clone_dir / "ir" / "current.json").read_text(encoding="utf-8"))
            self.assertEqual(ir_v1["revision"], 1)
            self.assertEqual(ir_v1["parent_ir_id"], "mio-ir-gen0-seed-v1")

            # 2. 不需任何 API Key 直接以 CLI --dry-run 產生第一篇貼文草稿（隔離外部 LLM 環境變數以確保離線可重現）
            clean_env = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "OPENAI_API_KEY")}
            dry_proc = subprocess.run(
                [
                    sys.executable,
                    "src/autonomous_persona_loop.py",
                    "--persona-dir",
                    str(clone_dir),
                    "--dry-run",
                ],
                cwd=KIT_ROOT,
                env=clean_env,
                capture_output=True,
                text=True,
                check=True,
            )
            dry_res = json.loads(dry_proc.stdout)
            self.assertEqual(dry_res["status"], "DRY_RUN_DRAFTED")
            self.assertEqual(dry_res["generation"], 1)
            self.assertEqual(dry_res["generator"], "offline_seed_composer")
            self.assertTrue(Path(dry_res["draft_path"]).is_file())
            self.assertIn("小嵐", dry_res["post_text"])
            self.assertLessEqual(len(dry_res["post_text"]), 480)

            # 3. 執行發布模式並驗證 IR 版本從 1 推進至 2（保留 parent_ir_id）
            now = datetime(2026, 12, 2, 8, 0, tzinfo=timezone.utc)
            with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "OPENAI_API_KEY": ""}, clear=False):
                pub_res = run_persona_cycle(
                    persona_dir=clone_dir,
                    dry_run=False,
                    publish_threads=True,
                    now=now,
                    publisher=lambda txt: {"ok": True, "platform_object_id": "threads-clone-obj-1"},
                )
            self.assertEqual(pub_res["status"], "PUBLISHED")
            self.assertEqual(pub_res["revision"], 2)
            self.assertEqual(pub_res["parent_ir_id"], ir_v1["ir_id"])

            ir_v2 = json.loads((clone_dir / "ir" / "current.json").read_text(encoding="utf-8"))
            self.assertEqual(ir_v2["revision"], 2)
            self.assertEqual(ir_v2["parent_ir_id"], ir_v1["ir_id"])
            self.assertTrue((clone_dir / "ir" / "history" / f"{ir_v2['ir_id']}.json").is_file())

            # 4. 緊接著再跑一輪必須遭到發文冷卻時間攔截（防洗版）
            cooldown_res = run_persona_cycle(
                persona_dir=clone_dir,
                dry_run=False,
                publish_threads=True,
                min_gap_minutes=240,
                now=datetime(2026, 12, 2, 8, 10, tzinfo=timezone.utc),
                publisher=lambda txt: {"ok": True, "platform_object_id": "should-not-publish"},
            )
            self.assertEqual(cooldown_res["status"], "DEFER")
            self.assertEqual(cooldown_res["reason"], "minimum_post_gap")

    def test_init_token_refresh_and_autonomous_loop_credential_bridge(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clone_dir = root / "lan_persona"
            subprocess.run(
                [
                    sys.executable,
                    "src/clone_persona.py",
                    "--name",
                    "小嵐",
                    "--handle",
                    "lan.ai.demo",
                    "--mission",
                    "紀錄獨立開發實驗",
                    "--output-dir",
                    str(clone_dir),
                ],
                cwd=KIT_ROOT,
                capture_output=True,
                text=True,
                check=True,
            )
            cred_path = clone_dir / "credentials.json"
            receipt_path = clone_dir / "refresh_latest.json"

            # 1. init_threads_token 寫入初始 TOKEN V1
            init_rec = init_threads_credential(
                credential_path=cred_path,
                access_token="TOK_V1_INIT",
                fetcher=lambda tok: {"id": "777888", "username": "lan.ai.demo"},
            )
            self.assertTrue(init_rec["ok"])
            self.assertEqual(stat.S_IMODE(cred_path.stat().st_mode), 0o600)
            self.assertNotIn("TOK_V1_INIT", json.dumps(init_rec))

            # 2. threads_oauth_refresher 續期為 TOK_V2
            def ok_refresh_fetcher(url: str, *, headers=None):
                if "/refresh_access_token" in url:
                    return {"access_token": "TOK_V2_REFRESHED"}
                return {"id": "777888", "username": "lan.ai.demo"}

            rc, _ = refresh_all_threads_tokens(
                credential_path=cred_path,
                receipt_path=receipt_path,
                fetcher=ok_refresh_fetcher,
            )
            self.assertEqual(rc, 0)

            # 3. autonomous_persona_loop 即使有舊環境變數也優先讀到 credentials.json 中的 TOK_V2_REFRESHED
            with mock.patch.dict(
                os.environ,
                {"THREADS_ACCESS_TOKEN": "OLD_ENV_SHOULD_NOT_WIN", "GEMINI_API_KEY": "", "OPENAI_API_KEY": ""},
                clear=False,
            ):
                resolved_tok, source = resolve_threads_token(clone_dir, handle="lan.ai.demo")
                self.assertEqual(resolved_tok, "TOK_V2_REFRESHED")
                self.assertEqual(source, "credentials_json")

                seen_tokens: list[str] = []

                def fake_graph_api(text: str, *, access_token: str | None = None) -> dict:
                    seen_tokens.append(str(access_token or ""))
                    return {"ok": True, "platform_object_id": "threads-bridge-obj-1"}

                with mock.patch("src.autonomous_persona_loop.publish_threads_graph_api", side_effect=fake_graph_api):
                    res = run_persona_cycle(
                        persona_dir=clone_dir,
                        dry_run=False,
                        publish_threads=True,
                        now=datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc),
                    )
                self.assertEqual(res["status"], "PUBLISHED")
                self.assertEqual(seen_tokens, ["TOK_V2_REFRESHED"])


if __name__ == "__main__":
    unittest.main()
