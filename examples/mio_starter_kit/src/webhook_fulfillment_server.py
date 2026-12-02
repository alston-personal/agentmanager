#!/usr/bin/env python3
"""純 Python 標準函式庫版 Buy Me a Coffee Webhook 自動發貨單檔引擎。

核心防線：
  1. Fail-Closed HMAC-SHA256 驗簽（未設密鑰回傳 503，簽章無效回傳 401）。
  2. 請求大小上限（256 KB 回傳 413）與最低發貨金額門檻（避免 $1 打賞誤發高價數位包）。
  3. SQLite 參數化查詢與 provider_event_id 冪等鎖定，Webhook 重試不重複記帳與寄信。
  4. 72 小時／最多 N 次下載之 SHA-256 權杖，日誌嚴格遮罩權杖並防止路徑穿越。
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
import hashlib
import hmac
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import secrets
import smtplib
import sqlite3
import sys
import threading
import time
from typing import Any, Callable
from urllib.parse import urlparse

MAX_BODY_BYTES = 262_144
DEFAULT_TTL_HOURS = 72
DEFAULT_MAX_DOWNLOADS = 5
DEFAULT_MIN_FULFILL_AMOUNT_USD = 4.5
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{20,128}$")


def sha256_hex(data: bytes | str) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def verify_hmac_sha256(raw_body: bytes, header_sig: str, secret: str) -> bool:
    """以常數時間比對驗證 Webhook HMAC-SHA256 簽章。"""
    if not secret or not header_sig:
        return False
    sig = header_sig.strip()
    if sig.lower().startswith("sha256="):
        sig = sig.split("=", 1)[1].strip()
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.lower(), sig.lower())


@dataclass(frozen=True)
class SmtpConfig:
    host: str = "smtp.gmail.com"
    port: int = 465
    user: str = ""
    password: str = ""
    sender: str = ""

    @property
    def configured(self) -> bool:
        return bool(self.host and self.port > 0 and self.user and self.password)

    @classmethod
    def from_env(cls) -> "SmtpConfig":
        user = os.environ.get("SMTP_USER", "").strip()
        password = os.environ.get("SMTP_PASS", "").strip()
        host = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com"
        try:
            port = int(os.environ.get("SMTP_PORT", "465").strip() or "465")
        except ValueError:
            port = 465
        sender = os.environ.get("SMTP_FROM", "").strip() or user
        return cls(host=host, port=port, user=user, password=password, sender=sender)


def send_email_smtp(cfg: SmtpConfig, recipient: str, subject: str, body: str) -> None:
    if not cfg.configured:
        raise RuntimeError("smtp_not_configured")
    msg = EmailMessage()
    msg["From"] = cfg.sender or cfg.user
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body, subtype="plain", charset="utf-8")
    with smtplib.SMTP_SSL(cfg.host, cfg.port, timeout=15) as server:
        server.login(cfg.user, cfg.password)
        server.send_message(msg)


def normalize_bmc_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """解析 Buy Me a Coffee Webhook JSON，過濾測試事件與無效金額。"""
    if not isinstance(payload, dict):
        return {"action": "ignore", "reason": "invalid_payload"}
    event_type = str(payload.get("type") or payload.get("event") or "").strip().lower()
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload

    if "refund" in event_type:
        return {"action": "ignore", "reason": "refund_not_fulfilled", "event_type": event_type}

    raw_amount = data.get("total_amount") or data.get("amount")
    if raw_amount is None and data.get("support_coffees") is not None:
        try:
            raw_amount = float(data.get("support_coffees") or 0) * float(data.get("support_coffee_price") or 5.0)
        except (TypeError, ValueError):
            raw_amount = 0.0
    try:
        amount = round(float(raw_amount or 0.0), 2)
    except (TypeError, ValueError):
        amount = 0.0

    if event_type in {"ping", "webhook.test", "test"} and amount <= 0.0:
        return {"action": "ignore", "reason": "non_payment_event", "event_type": event_type}
    if amount <= 0.0:
        return {"action": "ignore", "reason": "non_positive_amount", "event_type": event_type or "unknown"}

    raw_id = payload.get("event_id") or data.get("id") or data.get("transaction_id") or data.get("purchase_id") or ""
    event_id = str(raw_id).strip() or f"bmc-{sha256_hex(json.dumps(payload, sort_keys=True))[:24]}"
    currency = str(data.get("currency") or "USD").strip().upper()[:8] or "USD"
    buyer_email = str(data.get("supporter_email") or data.get("payer_email") or data.get("email") or "").strip()
    return {
        "action": "fulfill",
        "event_id": event_id[:128],
        "event_type": (event_type or "support.created")[:64],
        "amount": amount,
        "currency": currency,
        "buyer_email": buyer_email[:254],
    }


class FulfillmentApp:
    def __init__(
        self,
        *,
        db_path: Path,
        package_path: Path,
        ledger_path: Path,
        secret: str,
        base_url: str,
        smtp_config: SmtpConfig | None = None,
        min_fulfill_amount_usd: float = DEFAULT_MIN_FULFILL_AMOUNT_USD,
        ttl_hours: int = DEFAULT_TTL_HOURS,
        max_downloads: int = DEFAULT_MAX_DOWNLOADS,
        mail_sender: Callable[[SmtpConfig, str, str, str], None] = send_email_smtp,
    ) -> None:
        self.db_path = Path(db_path)
        self.package_path = Path(package_path).resolve()
        self.packages_root = self.package_path.parent.resolve()
        self.ledger_path = Path(ledger_path)
        self.secret = secret.strip()
        self.base_url = base_url.rstrip("/")
        self.smtp_config = smtp_config or SmtpConfig.from_env()
        self.min_fulfill_amount_usd = max(0.0, float(min_fulfill_amount_usd))
        self.ttl_hours = max(1, int(ttl_hours))
        self.max_downloads = max(1, int(max_downloads))
        self.mail_sender = mail_sender
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    event_type TEXT NOT NULL,
                    amount REAL NOT NULL,
                    currency TEXT NOT NULL,
                    buyer_email_hash TEXT NOT NULL,
                    delivery_status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS download_tokens (
                    token_hash TEXT PRIMARY KEY,
                    order_id INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    max_downloads INTEGER NOT NULL,
                    download_count INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (order_id) REFERENCES orders(id)
                );
                """
            )

    def _resolve_package(self) -> Path | None:
        try:
            resolved = self.package_path.resolve()
            resolved.relative_to(self.packages_root)
        except Exception:
            return None
        return resolved if resolved.is_file() else None

    def _append_ledger(self, event_id: str, amount: float, currency: str) -> None:
        ledger: dict[str, Any] = {"schema": "agentos.persona-revenue-ledger/v1", "total_earned_usd": 0.0, "receipts": []}
        if self.ledger_path.is_file():
            try:
                loaded = json.loads(self.ledger_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    ledger = loaded
            except Exception:
                pass
        receipts = ledger.setdefault("receipts", [])
        if any(isinstance(r, dict) and r.get("event_id") == event_id for r in receipts):
            return
        ledger["total_earned_usd"] = round(float(ledger.get("total_earned_usd") or 0.0) + amount, 2)
        receipts.append(
            {
                "event_id": event_id,
                "amount_usd": amount,
                "currency": currency,
                "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
        )
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.ledger_path.with_suffix(self.ledger_path.suffix + ".tmp")
        tmp.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.ledger_path)

    def status_snapshot(self) -> dict[str, Any]:
        with self._connect() as conn:
            orders_count = int(conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0])
        return {
            "ok": True,
            "webhook_configured": bool(self.secret),
            "smtp_configured": self.smtp_config.configured,
            "package_ready": self._resolve_package() is not None,
            "min_fulfill_amount_usd": self.min_fulfill_amount_usd,
            "orders_count": orders_count,
        }

    def handle_webhook(self, raw_body: bytes, sig: str) -> tuple[int, dict[str, Any]]:
        if not self.secret:
            return HTTPStatus.SERVICE_UNAVAILABLE, {"ok": False, "error": "webhook_secret_not_configured"}
        if len(raw_body) > MAX_BODY_BYTES:
            return HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "payload_too_large"}
        if not verify_hmac_sha256(raw_body, sig, self.secret):
            return HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "invalid_signature"}
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception:
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_json"}

        norm = normalize_bmc_payload(payload)
        if norm["action"] == "ignore":
            return HTTPStatus.OK, {"ok": True, "status": "ignored", "reason": norm["reason"]}
        if norm["amount"] < self.min_fulfill_amount_usd:
            return HTTPStatus.OK, {
                "ok": True,
                "status": "ignored",
                "reason": "below_minimum_fulfill_amount",
                "amount": norm["amount"],
                "min_fulfill_amount_usd": self.min_fulfill_amount_usd,
            }

        event_id = norm["event_id"]
        buyer_email = norm["buyer_email"]
        email_hash = sha256_hex(buyer_email.lower())[:16] if buyer_email else "no-email"

        with self._lock:
            with self._connect() as conn:
                if conn.execute("SELECT 1 FROM orders WHERE event_id = ?", (event_id,)).fetchone():
                    return HTTPStatus.OK, {"ok": True, "status": "duplicate_ignored", "event_id": event_id}

                now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
                raw_token = secrets.token_urlsafe(32)
                token_hash = sha256_hex(raw_token)
                download_url = f"{self.base_url}/download/{raw_token}"

                delivery_status = "token_issued_no_email"
                if buyer_email and "@" in buyer_email and self.smtp_config.configured:
                    try:
                        self.mail_sender(
                            self.smtp_config,
                            buyer_email,
                            "您的數位實戰工具包下載連結已就緒",
                            f"感謝支持（${norm['amount']:.2f} {norm['currency']}）！\n\n"
                            f"下載連結（{self.ttl_hours} 小時／{self.max_downloads} 次有效）：\n{download_url}\n",
                        )
                        delivery_status = "emailed"
                    except Exception:
                        delivery_status = "email_failed_token_active"

                cur = conn.execute(
                    "INSERT INTO orders (event_id, event_type, amount, currency, buyer_email_hash, delivery_status, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (event_id, norm["event_type"], norm["amount"], norm["currency"], email_hash, delivery_status, now_iso),
                )
                conn.execute(
                    "INSERT INTO download_tokens (token_hash, order_id, expires_at, max_downloads) VALUES (?, ?, ?, ?)",
                    (token_hash, int(cur.lastrowid), int(time.time()) + self.ttl_hours * 3600, self.max_downloads),
                )
            self._append_ledger(event_id, norm["amount"], norm["currency"])

        return HTTPStatus.OK, {
            "ok": True,
            "status": "fulfilled",
            "event_id": event_id,
            "delivery_status": delivery_status,
        }

    def handle_download(self, raw_token: str) -> tuple[int, bytes | dict[str, Any], str]:
        if not _TOKEN_RE.match(raw_token):
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_token"}, ""
        token_hash = sha256_hex(raw_token)
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT expires_at, max_downloads, download_count FROM download_tokens WHERE token_hash = ?",
                (token_hash,),
            ).fetchone()
            if row is None:
                return HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"}, ""
            if int(row["expires_at"]) <= int(time.time()) or int(row["download_count"]) >= int(row["max_downloads"]):
                return HTTPStatus.GONE, {"ok": False, "error": "expired_or_exhausted"}, ""
            pkg = self._resolve_package()
            if pkg is None:
                return HTTPStatus.NOT_FOUND, {"ok": False, "error": "package_missing"}, ""
            data = pkg.read_bytes()
            conn.execute("UPDATE download_tokens SET download_count = download_count + 1 WHERE token_hash = ?", (token_hash,))
            return HTTPStatus.OK, data, pkg.name


def create_server(app: FulfillmentApp, host: str = "127.0.0.1", port: int = 18800) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _json(self, code: int, body: dict[str, Any]) -> None:
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(int(code))
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format: str, *args: Any) -> None:
            # 嚴禁把下載一次性權杖記進伺服器日誌
            safe_args = tuple(re.sub(r"(/download/)[A-Za-z0-9_-]+", r"\1<redacted>", str(a)) for a in args)
            sys.stderr.write(f"[commerce] {self.address_string()} {format % safe_args}\n")

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path.endswith("/status"):
                self._json(HTTPStatus.OK, app.status_snapshot())
                return
            if "/download/" in path:
                raw_token = path.split("/download/", 1)[1]
                code, res, name = app.handle_download(raw_token)
                if code != HTTPStatus.OK:
                    self._json(code, res if isinstance(res, dict) else {"ok": False})
                    return
                assert isinstance(res, bytes)
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="{name}"')
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(res)))
                self.end_headers()
                self.wfile.write(res)
                return
            self._json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})

        def do_POST(self) -> None:
            try:
                length = int(self.headers.get("Content-Length") or -1)
            except ValueError:
                length = -1
            if length < 0 or length > MAX_BODY_BYTES:
                self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "payload_too_large"})
                return
            sig = self.headers.get("X-Signature-Sha256") or self.headers.get("X-BMC-Signature") or ""
            code, body = app.handle_webhook(self.rfile.read(length), sig)
            self._json(code, body)

    return ThreadingHTTPServer((host, port), Handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Standalone Buy Me a Coffee webhook fulfillment server.")
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "18800")))
    parser.add_argument("--db-path", type=Path, default=Path(os.environ.get("DB_PATH", "./orders.sqlite3")))
    parser.add_argument("--package-path", type=Path, default=Path(os.environ.get("PACKAGE_PATH", "./product.zip")))
    parser.add_argument("--ledger-path", type=Path, default=Path(os.environ.get("LEDGER_PATH", "./ledger.json")))
    args = parser.parse_args(argv)

    min_amt = float(os.environ.get("MIN_FULFILL_AMOUNT_USD", str(DEFAULT_MIN_FULFILL_AMOUNT_USD)))
    app = FulfillmentApp(
        db_path=args.db_path,
        package_path=args.package_path,
        ledger_path=args.ledger_path,
        secret=os.environ.get("WEBHOOK_SECRET", ""),
        base_url=os.environ.get("PUBLIC_BASE_URL", f"http://{args.host}:{args.port}"),
        min_fulfill_amount_usd=min_amt,
    )
    server = create_server(app, host=args.host, port=args.port)
    print(f"Fulfillment server listening on http://{args.host}:{args.port} (min_amount=${min_amt:.2f})")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
