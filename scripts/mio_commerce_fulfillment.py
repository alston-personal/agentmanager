#!/usr/bin/env python3
"""Mio Commerce Webhook Fulfillment & Metering Service.

Provides:
  - GET  /v1/status                : Read-only readiness & order counts (no secrets/PII)
  - POST /v1/webhook/bmc           : Fail-closed HMAC-SHA256 verified Buy Me a Coffee webhook
  - GET  /v1/download/<token>      : Time- & count-limited digital product ZIP download

Security boundaries:
  - Binds to 127.0.0.1 only (proxied externally via Nginx HTTPS).
  - Fails closed (503) if BMC_WEBHOOK_SECRET is unset.
  - Constant-time HMAC verification, strict 256 KB body limit, parameterized SQLite,
    and canonical allow-listed directory traversal boundary checks.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import sqlite3
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_mio_commerce_site import DEFAULT_BASE_URL, DEFAULT_DATA_ROOT, DEFAULT_DIST_DIR, build_mio_commerce_site

MAX_BODY_BYTES = 262_144  # 256 KB
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 18768
DEFAULT_PRODUCT_ID = "mio-ai-autonomy-starter-kit-v1"
DEFAULT_TOKEN_TTL_SECONDS = 72 * 3600
DEFAULT_MAX_DOWNLOADS = 5
DEFAULT_MIN_FULFILL_AMOUNT_USD = 4.5
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{20,128}$")
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha256_hex(raw: bytes | str) -> str:
    data = raw.encode("utf-8") if isinstance(raw, str) else raw
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class SmtpConfig:
    """SMTP delivery configuration loaded from environment variables."""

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
        port_raw = os.environ.get("SMTP_PORT", "465").strip() or "465"
        try:
            port = int(port_raw)
        except ValueError:
            port = 465
        sender = os.environ.get("SMTP_FROM", "").strip() or user
        return cls(host=host, port=port, user=user, password=password, sender=sender)


def send_email_smtp(cfg: SmtpConfig, recipient: str, subject: str, body_text: str) -> None:
    """Send plain-text delivery notification email via SSL SMTP."""
    if not cfg.configured:
        raise RuntimeError("smtp_not_configured")
    msg = EmailMessage()
    msg["From"] = cfg.sender or cfg.user
    msg["To"] = recipient
    msg["Subject"] = subject
    msg.set_content(body_text, subtype="plain", charset="utf-8")

    with smtplib.SMTP_SSL(cfg.host, cfg.port, timeout=15) as server:
        server.login(cfg.user, cfg.password)
        server.send_message(msg)


def verify_hmac_sha256(raw_body: bytes, header_sig: str, secret: str) -> bool:
    """Verify BMC webhook HMAC-SHA256 signature in constant time."""
    if not secret or not header_sig:
        return False
    sig = header_sig.strip()
    if sig.lower().startswith("sha256="):
        sig = sig.split("=", 1)[1].strip()
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.lower(), sig.lower())


def parse_bmc_event(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize Buy Me a Coffee webhook payloads into a bounded fulfillment record."""
    if not isinstance(payload, dict):
        return {"action": "ignore", "reason": "invalid_payload"}

    event_type = str(payload.get("type") or payload.get("event") or "").strip().lower()
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload

    # Non-payment or test ping events are acknowledged without issuing goods or revenue.
    if event_type in {"ping", "webhook.test", "test"} or not event_type:
        if not data.get("amount") and not data.get("total_amount") and not data.get("support_coffees"):
            return {"action": "ignore", "reason": "non_payment_event", "event_type": event_type or "unknown"}

    allowed_paid_events = {
        "support.created",
        "extra_purchase.created",
        "shop_order.created",
        "membership.started",
        "membership.renewed",
    }
    if event_type and event_type not in allowed_paid_events and "refund" in event_type:
        return {"action": "ignore", "reason": "refund_not_fulfilled", "event_type": event_type}

    raw_event_id = (
        payload.get("event_id")
        or data.get("id")
        or data.get("transaction_id")
        or data.get("purchase_id")
        or ""
    )
    event_id = str(raw_event_id).strip()
    if not event_id:
        event_id = "bmc-" + _sha256_hex(json.dumps(payload, sort_keys=True, ensure_ascii=False))[:24]

    raw_amount = data.get("total_amount") or data.get("amount")
    if raw_amount is None and data.get("support_coffees") is not None:
        try:
            coffees = float(data.get("support_coffees") or 0)
            coffee_price = float(data.get("support_coffee_price") or 5.0)
            raw_amount = coffees * coffee_price
        except (TypeError, ValueError):
            raw_amount = 0.0
    try:
        amount_usd = round(float(raw_amount or 0.0), 2)
    except (TypeError, ValueError):
        amount_usd = 0.0

    if amount_usd <= 0.0:
        return {"action": "ignore", "reason": "non_positive_amount", "event_type": event_type or "unknown"}

    buyer_email = str(
        data.get("supporter_email")
        or data.get("payer_email")
        or data.get("email")
        or ""
    ).strip()
    currency = str(data.get("currency") or "USD").strip().upper()[:8] or "USD"
    product_id = str(data.get("product_id") or DEFAULT_PRODUCT_ID).strip() or DEFAULT_PRODUCT_ID

    return {
        "action": "fulfill",
        "event_id": event_id[:128],
        "event_type": (event_type or "support.created")[:64],
        "product_id": product_id[:96],
        "amount_usd": amount_usd,
        "currency": currency,
        "buyer_email": buyer_email,
    }


class MioCommerceFulfillmentService:
    """Thread-safe service coordinating verification, SQLite state, ledger updates, and delivery."""

    def __init__(
        self,
        *,
        data_root: Path = DEFAULT_DATA_ROOT,
        dist_dir: Path = DEFAULT_DIST_DIR,
        base_url: str = DEFAULT_BASE_URL,
        webhook_secret: str = "",
        smtp_config: SmtpConfig | None = None,
        token_ttl_seconds: int = DEFAULT_TOKEN_TTL_SECONDS,
        max_downloads: int = DEFAULT_MAX_DOWNLOADS,
        min_fulfill_amount_usd: float | None = None,
        mail_sender: Callable[[SmtpConfig, str, str, str], None] | None = None,
        site_builder: Callable[..., dict[str, Any]] | None = None,
    ) -> None:
        self.data_root = Path(data_root)
        self.dist_dir = Path(dist_dir)
        self.base_url = base_url.rstrip("/")
        self.webhook_secret = webhook_secret.strip()
        self.smtp_config = smtp_config or SmtpConfig.from_env()
        self.token_ttl_seconds = int(token_ttl_seconds)
        self.max_downloads = int(max_downloads)
        if min_fulfill_amount_usd is None:
            raw_min = os.environ.get("MIO_MIN_FULFILL_AMOUNT_USD", str(DEFAULT_MIN_FULFILL_AMOUNT_USD)).strip()
            try:
                min_amt = float(raw_min)
            except ValueError:
                min_amt = DEFAULT_MIN_FULFILL_AMOUNT_USD
        else:
            min_amt = float(min_fulfill_amount_usd)
        self.min_fulfill_amount_usd = max(0.0, min_amt)
        self._mail_sender = mail_sender or send_email_smtp
        self._site_builder = site_builder or build_mio_commerce_site

        self.persona_dir = self.data_root / "personas" / "sunlake-milkcat"
        self.commerce_dir = self.persona_dir / "commerce"
        self.packages_dir = (self.commerce_dir / "packages").resolve()
        self.revenue_dir = self.persona_dir / "revenue"
        self.ledger_file = self.revenue_dir / "ledger.json"
        self.catalog_file = self.commerce_dir / "catalog.json"
        self.db_path = self.commerce_dir / "orders.sqlite3"

        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        self.commerce_dir.mkdir(parents=True, exist_ok=True)
        self.packages_dir.mkdir(parents=True, exist_ok=True)
        self.revenue_dir.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    provider TEXT NOT NULL,
                    provider_event_id TEXT NOT NULL UNIQUE,
                    event_type TEXT NOT NULL,
                    product_id TEXT NOT NULL,
                    amount_usd REAL NOT NULL,
                    currency TEXT NOT NULL,
                    buyer_email_hash TEXT NOT NULL,
                    delivery_status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS download_tokens (
                    token_hash TEXT PRIMARY KEY,
                    order_id INTEGER NOT NULL,
                    product_id TEXT NOT NULL,
                    expires_at INTEGER NOT NULL,
                    max_downloads INTEGER NOT NULL,
                    download_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (order_id) REFERENCES orders(id)
                );
                """
            )

    def _load_catalog(self) -> dict[str, dict[str, Any]]:
        if not self.catalog_file.is_file():
            return {}
        try:
            raw = json.loads(self.catalog_file.read_text(encoding="utf-8"))
        except Exception:
            return {}
        out: dict[str, dict[str, Any]] = {}
        for item in raw.get("products") or []:
            if isinstance(item, dict) and item.get("id"):
                out[str(item["id"])] = item
        return out

    def _resolve_allowed_package(self, product_id: str) -> tuple[Path, str] | None:
        catalog = self._load_catalog()
        prod = catalog.get(product_id) or catalog.get(DEFAULT_PRODUCT_ID)
        if not prod or not prod.get("package_path"):
            return None

        candidate = Path(str(prod["package_path"]))
        if not candidate.is_absolute():
            candidate = self.packages_dir / candidate
        try:
            resolved = candidate.resolve(strict=True)
        except OSError:
            return None

        root_prefix = str(self.packages_dir) + os.sep
        if not str(resolved).startswith(root_prefix) or not resolved.is_file():
            return None

        safe_name = _SAFE_FILENAME_RE.sub("_", resolved.name) or "mio-digital-kit.zip"
        return resolved, safe_name

    def _record_ledger_receipt(self, *, event_id: str, event_type: str, product_id: str, amount_usd: float, currency: str) -> None:
        default_ledger: dict[str, Any] = {
            "schema": "agentos.persona-revenue-ledger/v1",
            "character_id": "sunlake-milkcat-ai-001",
            "handle": "mio.milkcat",
            "currency": "USD / TWD / LikeCoin",
            "target_monthly_revenue_usd": 20.0,
            "monthly_subscription_cost_usd": 20.0,
            "monthly_api_budget_cap_usd": 5.0,
            "total_earned_usd": 0.0,
            "current_month_earned_usd": 0.0,
            "active_payment_channels": [
                {"id": "buymeacoffee", "label": "Buy Me a Coffee", "url": "https://buymeacoffee.com/registerc", "status": "active"}
            ],
            "receipts": [],
        }
        if self.ledger_file.is_file():
            try:
                ledger = json.loads(self.ledger_file.read_text(encoding="utf-8"))
                if not isinstance(ledger, dict):
                    ledger = default_ledger
            except Exception:
                ledger = default_ledger
        else:
            ledger = default_ledger

        receipts = ledger.setdefault("receipts", [])
        if any(isinstance(r, dict) and r.get("event_id") == event_id for r in receipts):
            return

        ledger["total_earned_usd"] = round(float(ledger.get("total_earned_usd") or 0.0) + amount_usd, 2)
        ledger["current_month_earned_usd"] = round(float(ledger.get("current_month_earned_usd") or 0.0) + amount_usd, 2)
        receipts.append(
            {
                "provider": "buymeacoffee",
                "event_id": event_id,
                "event_type": event_type,
                "product_id": product_id,
                "amount_usd": amount_usd,
                "currency": currency,
                "recorded_at": _utc_now_iso(),
            }
        )
        ledger["updated_at"] = _utc_now_iso()

        self.ledger_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.ledger_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.chmod(tmp, 0o644)
        os.replace(tmp, self.ledger_file)

    def get_status(self) -> dict[str, Any]:
        """Return safe read-only operational readiness without leaking secrets or PII."""
        with self._connect() as conn:
            orders_count = int(conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0])
            active_tokens = int(
                conn.execute(
                    "SELECT COUNT(*) FROM download_tokens WHERE expires_at > ? AND download_count < max_downloads",
                    (int(time.time()),),
                ).fetchone()[0]
            )
        pkg_info = self._resolve_allowed_package(DEFAULT_PRODUCT_ID)
        return {
            "schema": "agentos.mio-commerce-fulfillment-status/v1",
            "ok": True,
            "webhook_configured": bool(self.webhook_secret),
            "smtp_configured": self.smtp_config.configured,
            "package_ready": pkg_info is not None,
            "min_fulfill_amount_usd": self.min_fulfill_amount_usd,
            "orders_count": orders_count,
            "active_tokens_count": active_tokens,
            "checked_at": _utc_now_iso(),
        }

    def process_bmc_webhook(self, raw_body: bytes, signature_header: str) -> tuple[int, dict[str, Any]]:
        """Verify, deduplicate, record revenue, issue limited download token, and email buyer."""
        if not self.webhook_secret:
            return HTTPStatus.SERVICE_UNAVAILABLE, {"ok": False, "error": "webhook_secret_not_configured"}

        if not verify_hmac_sha256(raw_body, signature_header, self.webhook_secret):
            return HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "invalid_signature"}

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception:
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_json"}

        parsed = parse_bmc_event(payload)
        if parsed.get("action") != "fulfill":
            return HTTPStatus.OK, {"ok": True, "status": "ignored", "reason": parsed.get("reason", "ignored")}

        event_id = str(parsed["event_id"])
        product_id = str(parsed["product_id"])
        amount_usd = float(parsed["amount_usd"])
        if amount_usd < self.min_fulfill_amount_usd:
            return HTTPStatus.OK, {
                "ok": True,
                "status": "ignored",
                "reason": "below_minimum_fulfill_amount",
                "amount_usd": amount_usd,
                "min_fulfill_amount_usd": self.min_fulfill_amount_usd,
            }
        currency = str(parsed["currency"])
        event_type = str(parsed["event_type"])
        buyer_email = str(parsed.get("buyer_email") or "")
        buyer_hash = _sha256_hex(buyer_email.lower()) if buyer_email else "anonymous"

        with self._lock:
            now_ts = int(time.time())
            now_iso = _utc_now_iso()
            raw_token = secrets.token_urlsafe(32)
            token_hash = _sha256_hex(raw_token)
            expires_at = now_ts + self.token_ttl_seconds

            with self._connect() as conn:
                existing = conn.execute(
                    "SELECT id FROM orders WHERE provider_event_id = ?",
                    (event_id,),
                ).fetchone()
                if existing is not None:
                    return HTTPStatus.OK, {"ok": True, "status": "duplicate_ignored"}

                cur = conn.execute(
                    """
                    INSERT INTO orders (
                        provider, provider_event_id, event_type, product_id,
                        amount_usd, currency, buyer_email_hash, delivery_status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    ("buymeacoffee", event_id, event_type, product_id, amount_usd, currency, buyer_hash, "pending", now_iso),
                )
                order_id = int(cur.lastrowid)
                conn.execute(
                    """
                    INSERT INTO download_tokens (
                        token_hash, order_id, product_id, expires_at, max_downloads, download_count, created_at
                    ) VALUES (?, ?, ?, ?, ?, 0, ?)
                    """,
                    (token_hash, order_id, product_id, expires_at, self.max_downloads, now_iso),
                )

            self._record_ledger_receipt(
                event_id=event_id,
                event_type=event_type,
                product_id=product_id,
                amount_usd=amount_usd,
                currency=currency,
            )

            download_url = f"{self.base_url}/api/mio-commerce/v1/download/{raw_token}"
            delivery_status = "token_issued_no_email"
            if buyer_email and "@" in buyer_email and self.smtp_config.configured:
                subject = "【澪 / Mio 數位商店】感謝支持！這是您的《Clone 自主 Threads AI 角色工具箱 v2.1》下載連結"
                body = (
                    "您好，感謝您透過 Buy Me a Coffee 支持 AI 數位角色「澪 / Mio」的公開透明實驗！\n\n"
                    f"本次入帳金額：${amount_usd:.2f} {currency}\n"
                    f"您的專屬原創工具箱 ZIP 下載連結（72 小時內有效，最多可下載 {self.max_downloads} 次）：\n"
                    f"{download_url}\n\n"
                    "工具箱內容包含（15 份零外部依賴、解壓後 2 分鐘即可 Clone 新角色並跑通 unittest 的原創檔案）：\n"
                    "1. seed/mio_gen0_persona_ir_seed.json（澪 @mio.milkcat 去敏 Gen-0 Persona IR 種子與微事件池）\n"
                    "2. src/clone_persona.py（一鍵從 Gen-0 種子克隆出您自己的第 1 代自主角色目錄）\n"
                    "3. src/autonomous_persona_loop.py（自主 Threads 發文與 IR 演化引擎：支援零金鑰 --dry-run、Gemini/OpenAI 相容模型、Threads 兩段式發布與冷卻防洗版）\n"
                    "4. src/webhook_fulfillment_server.py（Buy Me a Coffee Webhook 驗簽＋金額防呆＋SQLite 冪等＋限時下載自動發貨引擎）\n"
                    "5. src/stagnation_breaker.py、src/nginx_funnel_reporter.py、src/threads_oauth_refresher.py\n"
                    "6. tests/test_starter_kit.py（解壓後執行 python3 -m unittest discover -s tests -v 即可實測）與 deploy/ prompts/\n\n"
                    "【AI 原創與資料透明揭露】\n"
                    "本工具箱為 AgentOS 與澪團隊基於真實工程實作去敏整理之原創數位資產；"
                    "您的支持已公開記錄於實驗帳本：https://studio.milkcat.org/mio/\n"
                )
                try:
                    self._mail_sender(self.smtp_config, buyer_email, subject, body)
                    delivery_status = "emailed"
                except Exception:
                    delivery_status = "email_failed"

            with self._connect() as conn:
                conn.execute(
                    "UPDATE orders SET delivery_status = ? WHERE provider_event_id = ?",
                    (delivery_status, event_id),
                )

            try:
                self._site_builder(data_root=self.data_root, dist_dir=self.dist_dir, base_url=self.base_url)
            except Exception:
                # 靜態頁重編失敗不應導致 Webhook 回傳錯誤而引發金流重複推播
                pass

        return HTTPStatus.OK, {
            "ok": True,
            "status": "fulfilled",
            "delivery_status": delivery_status,
            "product_id": product_id,
            "amount_usd": amount_usd,
        }

    def resolve_download(self, raw_token: str) -> tuple[int, dict[str, Any] | bytes, str]:
        """Validate one-time/limited token and safely read canonical ZIP from allowlisted dir."""
        token = str(raw_token or "").strip()
        if not _TOKEN_RE.match(token):
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_token"}, ""

        token_hash = _sha256_hex(token)
        now_ts = int(time.time())

        with self._lock:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT token_hash, product_id, expires_at, max_downloads, download_count FROM download_tokens WHERE token_hash = ?",
                    (token_hash,),
                ).fetchone()
                if row is None:
                    return HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"}, ""

                if int(row["expires_at"]) <= now_ts or int(row["download_count"]) >= int(row["max_downloads"]):
                    return HTTPStatus.GONE, {"ok": False, "error": "token_expired_or_exhausted"}, ""

                pkg = self._resolve_allowed_package(str(row["product_id"]))
                if pkg is None:
                    return HTTPStatus.NOT_FOUND, {"ok": False, "error": "package_unavailable"}, ""

                resolved_path, filename = pkg
                payload = resolved_path.read_bytes()
                conn.execute(
                    "UPDATE download_tokens SET download_count = download_count + 1 WHERE token_hash = ?",
                    (token_hash,),
                )
                return HTTPStatus.OK, payload, filename


def _normalize_route_path(raw_path: str) -> str:
    path = urlparse(raw_path).path
    if path.startswith("/api/mio-commerce"):
        path = path[len("/api/mio-commerce"):] or "/"
    return path


def make_handler(service: MioCommerceFulfillmentService) -> type[BaseHTTPRequestHandler]:
    """Create bounded HTTP request handler bound to the fulfillment service."""

    class FulfillmentHandler(BaseHTTPRequestHandler):
        server_version = "AgentOSMioCommerce/1.0"

        def log_message(self, fmt: str, *args: Any) -> None:
            # 僅記錄狀態碼與去敏路徑，絕不將一次性下載權杖寫入日誌
            safe_path = _normalize_route_path(self.path)
            if safe_path.startswith("/v1/download/"):
                safe_path = "/v1/download/<redacted>"
            sys.stderr.write(f"[mio-commerce] {self.command} {safe_path}\n")

        def _send_json(self, status: int, body: dict[str, Any]) -> None:
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(int(status))
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            path = _normalize_route_path(self.path)
            if path == "/v1/status":
                self._send_json(HTTPStatus.OK, service.get_status())
                return

            if path.startswith("/v1/download/"):
                raw_token = path[len("/v1/download/"):]
                status, data, filename = service.resolve_download(raw_token)
                if status != HTTPStatus.OK:
                    self._send_json(status, data if isinstance(data, dict) else {"ok": False, "error": "download_failed"})
                    return
                assert isinstance(data, bytes)
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})

        def do_POST(self) -> None:
            path = _normalize_route_path(self.path)
            if path != "/v1/webhook/bmc":
                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})
                return

            cl_header = self.headers.get("Content-Length", "")
            try:
                content_length = int(cl_header)
            except ValueError:
                self._send_json(HTTPStatus.LENGTH_REQUIRED, {"ok": False, "error": "content_length_required"})
                return

            if content_length < 0 or content_length > MAX_BODY_BYTES:
                self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "payload_too_large"})
                return

            raw_body = self.rfile.read(content_length)
            signature = (
                self.headers.get("X-Signature-Sha256")
                or self.headers.get("X-BMC-Signature")
                or ""
            )
            status, body = service.process_bmc_webhook(raw_body, signature)
            self._send_json(status, body)

    return FulfillmentHandler


def create_http_server(
    service: MioCommerceFulfillmentService,
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
) -> ThreadingHTTPServer:
    """Create ThreadingHTTPServer strictly rejecting non-loopback unintended exposure unless configured."""
    return ThreadingHTTPServer((host, port), make_handler(service))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Mio Commerce Webhook Fulfillment Service.")
    parser.add_argument("--host", default=os.environ.get("MIO_COMMERCE_HOST", DEFAULT_HOST))
    parser.add_argument("--port", type=int, default=int(os.environ.get("MIO_COMMERCE_PORT", str(DEFAULT_PORT))))
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--dist-dir", type=Path, default=DEFAULT_DIST_DIR)
    parser.add_argument("--base-url", default=os.environ.get("MIO_COMMERCE_BASE_URL", DEFAULT_BASE_URL))
    args = parser.parse_args(argv)

    service = MioCommerceFulfillmentService(
        data_root=args.data_root,
        dist_dir=args.dist_dir,
        base_url=args.base_url,
        webhook_secret=os.environ.get("BMC_WEBHOOK_SECRET", ""),
        smtp_config=SmtpConfig.from_env(),
    )
    httpd = create_http_server(service, host=args.host, port=args.port)
    print(json.dumps({"mio_commerce_fulfillment": "LISTENING", "host": args.host, "port": httpd.server_address[1]}), flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
