#!/usr/bin/env python3
"""Mio Commercial Talent Manager (Project-Derived Operator under project://studio-web).

Not a mythological Pantheon role. Created and governed via Gaia project-extension review,
operating within existing Alston payment authority boundaries to drive real funnel growth:
  1. Verifies Gaia governance review integrity.
  2. Parses real Nginx access logs (with IP anonymization & bot filtering) + SQLite orders + ledger.json.
  3. Checks webhook fulfillment readiness, package availability, and social channel status.
  4. Selects bottleneck strategy, rebuilds public pages/kit, writes daily Build-in-Public drafts,
     and dispatches anti-spam Telegram summaries on daily schedule, new paid orders, or P0 incidents.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent_core.gaia_decision_record import ReviewRecord, verify_review_record
from agent_core.gaia_intake import Disposition
from scripts.build_mio_commerce_site import (
    DEFAULT_BASE_URL,
    DEFAULT_DATA_ROOT,
    DEFAULT_DIST_DIR,
    PRODUCT_PACKAGE_FILENAME,
    build_mio_commerce_site,
)

DEFAULT_ACCESS_LOG = Path("/var/log/nginx/access.log")
DEFAULT_STATUS_URL = "http://127.0.0.1:18768/v1/status"
DEFAULT_SOCIAL_RUNTIME_URL = "http://127.0.0.1:8771"
DEFAULT_SOCIAL_ENV_PATH = Path("/home/ubuntu/.config/agentos/social-runtime.env")
THREADS_PERSONA_BINDING_ID = "galaxy:threads:persona:28875580788721778"
THREADS_PERSONA_ACCOUNT_ID = "28875580788721778"

_NGINX_LINE_RE = re.compile(
    r'^(?P<ip>\S+)\s+\S+\s+\S+\s+\[(?P<ts>[^\]]+)\]\s+"(?P<method>[A-Z]+)\s+(?P<path>\S+)\s+[^"]*"\s+(?P<status>\d{3})\s+\d+\s+"[^"]*"\s+"(?P<ua>[^"]*)"'
)
_BOT_UA_RE = re.compile(r"(bot|crawler|spider|slurp|curl/|wget/|python-urllib|pingdom|uptimerobot|headless)", re.I)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _load_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if not path.is_file():
        return dict(default)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else dict(default)
    except Exception:
        return dict(default)


def verify_gaia_record(commerce_dir: Path) -> dict[str, Any]:
    """Verify informational Gaia review record integrity if present."""
    gaia_file = commerce_dir / "gaia_review_record.json"
    if not gaia_file.is_file():
        return {"verified": False, "reason": "gaia_review_record_missing"}
    try:
        payload = json.loads(gaia_file.read_text(encoding="utf-8"))
        r = payload.get("review") or {}
        rec = ReviewRecord(
            schema=str(r.get("schema") or ""),
            proposal=dict(r.get("proposal") or {}),
            decision=dict(r.get("decision") or {}),
            source_refs=tuple(r.get("source_refs") or ()),
            reviewed_at=str(r.get("reviewed_at") or ""),
            content_hash=str(r.get("content_hash") or ""),
            authority=str(r.get("authority") or ""),
        )
        ok = verify_review_record(rec)
        return {
            "verified": ok,
            "content_hash": rec.content_hash if ok else "",
            "governance_parent": (payload.get("governance_directory_classification") or {}).get("canonical_parent"),
            "disposition": (payload.get("governance_directory_classification") or {}).get("disposition"),
        }
    except Exception:
        return {"verified": False, "reason": "gaia_review_record_unreadable"}


def _parse_nginx_timestamp(raw_ts: str) -> datetime | None:
    try:
        return datetime.strptime(raw_ts, "%d/%b/%Y:%H:%M:%S %z").astimezone(timezone.utc)
    except ValueError:
        return None


def collect_funnel_metrics(
    *,
    commerce_dir: Path,
    revenue_dir: Path,
    access_log: Path = DEFAULT_ACCESS_LOG,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Aggregate privacy-safe 24h & 7d web funnel stats and real SQLite/ledger revenue."""
    ref_now = now or _utc_now()
    cutoff_7d = ref_now - timedelta(days=7)
    cutoff_24h = ref_now - timedelta(hours=24)

    visitors_7d: set[str] = set()
    visitors_24h: set[str] = set()
    pv_7d = 0
    pv_24h = 0
    shop_views_7d = 0
    guide_views_7d = 0
    free_downloads_7d = 0
    log_readable = False

    if access_log.is_file():
        try:
            with access_log.open("r", encoding="utf-8", errors="ignore") as fh:
                log_readable = True
                for line in fh:
                    if "/mio/" not in line:
                        continue
                    m = _NGINX_LINE_RE.match(line)
                    if not m:
                        continue
                    status = int(m.group("status"))
                    if status != 200 or m.group("method") != "GET":
                        continue
                    path = m.group("path").split("?", 1)[0]
                    if not path.startswith("/mio/"):
                        continue
                    # Ignore crawler probes to keep human visitor numbers honest
                    if _BOT_UA_RE.search(m.group("ua")):
                        continue
                    ts = _parse_nginx_timestamp(m.group("ts"))
                    if ts is None or ts < cutoff_7d:
                        continue

                    ip_hash = hashlib.sha256(f"{m.group('ip')}:{ts.date().isoformat()}".encode("utf-8")).hexdigest()[:16]
                    visitors_7d.add(ip_hash)
                    pv_7d += 1
                    if ts >= cutoff_24h:
                        visitors_24h.add(ip_hash)
                        pv_24h += 1

                    if path.startswith("/mio/shop"):
                        shop_views_7d += 1
                    elif path.startswith("/mio/guides"):
                        guide_views_7d += 1
                    elif path.startswith("/mio/downloads/"):
                        free_downloads_7d += 1
        except OSError:
            log_readable = False

    ledger = _load_json(
        revenue_dir / "ledger.json",
        {"monthly_subscription_cost_usd": 20.0, "total_earned_usd": 0.0, "current_month_earned_usd": 0.0},
    )
    orders_count = 0
    db_path = commerce_dir / "orders.sqlite3"
    if db_path.is_file():
        try:
            with sqlite3.connect(db_path, timeout=5.0) as conn:
                orders_count = int(conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0])
        except Exception:
            orders_count = 0

    return {
        "schema": "agentos.mio-funnel-metrics/v1",
        "collected_at": ref_now.isoformat(timespec="seconds"),
        "access_log_readable": log_readable,
        "unique_visitors_24h": len(visitors_24h),
        "unique_visitors_7d": len(visitors_7d),
        "pageviews_24h": pv_24h,
        "pageviews_7d": pv_7d,
        "shop_views_7d": shop_views_7d,
        "guide_views_7d": guide_views_7d,
        "free_downloads_7d": free_downloads_7d,
        "orders_count": orders_count,
        "current_month_earned_usd": round(float(ledger.get("current_month_earned_usd") or 0.0), 2),
        "total_earned_usd": round(float(ledger.get("total_earned_usd") or 0.0), 2),
        "monthly_target_usd": round(float(ledger.get("monthly_subscription_cost_usd") or 20.0), 2),
    }


def _default_status_probe(url: str) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__}


def _default_threads_probe(data_root: Path = DEFAULT_DATA_ROOT) -> str:
    receipt_file = data_root / "runtime" / "social" / "threads_token_refresh_latest.json"
    if receipt_file.is_file():
        try:
            payload = json.loads(receipt_file.read_text(encoding="utf-8"))
            for item in payload.get("results") or []:
                if isinstance(item, dict) and item.get("binding_id") == THREADS_PERSONA_BINDING_ID:
                    if item.get("ok") is True:
                        return "AUTHENTICATED"
        except Exception:
            pass
    try:
        res = subprocess.run(
            ["journalctl", "--user", "-u", "mio-threads-session-supervisor.service", "-n", "6", "--no-pager"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        out = res.stdout or ""
        if "AUTHENTICATED" in out:
            return "AUTHENTICATED"
        if "LOGIN_REQUIRED" in out:
            return "LOGIN_REQUIRED"
        return "UNKNOWN"
    except Exception:
        return "UNKNOWN"


def inspect_operations_health(
    *,
    commerce_dir: Path,
    data_root: Path = DEFAULT_DATA_ROOT,
    status_url: str = DEFAULT_STATUS_URL,
    status_probe: Callable[[str], dict[str, Any]] | None = None,
    threads_probe: Callable[[], str] | None = None,
) -> dict[str, Any]:
    """Inspect runtime delivery infrastructure without exposing secrets."""
    probe_fn = status_probe or _default_status_probe
    svc = probe_fn(status_url)
    pkg_exists = (commerce_dir / "packages" / PRODUCT_PACKAGE_FILENAME).is_file()
    threads_state = threads_probe() if threads_probe is not None else _default_threads_probe(data_root)

    blockers: list[str] = []
    if not svc.get("ok"):
        blockers.append("fulfillment_service_down")
    if not svc.get("webhook_configured"):
        blockers.append("webhook_secret_missing")
    if not svc.get("smtp_configured"):
        blockers.append("smtp_credentials_missing")
    if not pkg_exists:
        blockers.append("product_package_missing")
    if threads_state != "AUTHENTICATED":
        blockers.append(f"threads_{threads_state.lower()}")

    p0_incident = any(
        b in blockers for b in ("fulfillment_service_down", "webhook_secret_missing", "product_package_missing")
    )
    return {
        "fulfillment_ok": bool(svc.get("ok")),
        "webhook_configured": bool(svc.get("webhook_configured")),
        "smtp_configured": bool(svc.get("smtp_configured")),
        "package_ready": pkg_exists,
        "threads_session_state": threads_state,
        "blockers": blockers,
        "p0_incident": p0_incident,
    }


def evaluate_strategy(metrics: dict[str, Any], health: dict[str, Any]) -> dict[str, str]:
    """Select exact single bottleneck and operational decision."""
    if health.get("p0_incident"):
        return {
            "stage": "ops_remediation",
            "decision": f"P0 維運修復優先：排除阻塞項 {', '.join(health.get('blockers') or [])}",
            "next_action": "修復發貨服務或產品壓縮包缺失，恢復自動成交基礎設施",
        }
    if float(metrics.get("current_month_earned_usd") or 0.0) >= float(metrics.get("monthly_target_usd") or 20.0):
        return {
            "stage": "scale_stage2",
            "decision": "本月已達 $20 USD 回本門檻！進入 Stage 2 訂閱制與國際化擴張規劃",
            "next_action": "將高轉換工具包延伸推出月費電子報或國際英文版",
        }
    uv = int(metrics.get("unique_visitors_7d") or 0)
    dl = int(metrics.get("free_downloads_7d") or 0)
    orders = int(metrics.get("orders_count") or 0)
    if uv < 30:
        if health.get("threads_session_state") == "AUTHENTICATED":
            next_action = "透過 @mio.milkcat Threads 發布今日 Build-in-Public 真實數據戰報，引導下載免費檢核表並追蹤轉換"
        else:
            next_action = "產出今日 Build-in-Public 真實數據戰報並提醒恢復 @mio.milkcat Threads 授權"
        return {
            "stage": "traffic_acquisition",
            "decision": f"流量瓶頸（7日真實訪客 {uv} 人）：維持每日公開實驗戰報草稿與跨平台引流",
            "next_action": next_action,
        }
    if dl == 0 or int(metrics.get("shop_views_7d") or 0) < 5:
        return {
            "stage": "landing_conversion",
            "decision": f"主頁導購轉化不足（訪客 {uv} 人，免費下載 {dl} 次）：強化主頁至商店與免費檢核表引導",
            "next_action": "檢視 /mio/ 前三行價值主張與商店連結曝光位置",
        }
    if orders == 0:
        return {
            "stage": "paid_conversion",
            "decision": f"免費領取已有表現（{dl} 次），待突破第 1 筆真實付費成交",
            "next_action": "檢視免費檢核表末尾導向商店之痛點說明與 Buy Me a Coffee 商品頁定價體驗",
        }
    return {
        "stage": "growth_optimization",
        "decision": f"已破蛋成交 {orders} 筆（本月入帳 ${metrics.get('current_month_earned_usd'):.2f}）：持續累積複利流量",
        "next_action": "追蹤複購與加開 SEO 長青專題頁擴增自然搜尋入口",
    }


def _send_telegram_message(bot_token: str, chat_id: str, text: str) -> tuple[bool, str]:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            res = json.loads(r.read().decode("utf-8"))
            return bool(res.get("ok")), "sent"
    except Exception as exc:
        return False, type(exc).__name__


def _resolve_catalog_price_usd(commerce_dir: Path) -> float:
    catalog = _load_json(commerce_dir / "catalog.json", {"products": []})
    for prod in catalog.get("products") or []:
        if isinstance(prod, dict) and prod.get("id") == "mio-ai-autonomy-starter-kit-v1":
            try:
                return float(prod.get("price_usd") or 5.0)
            except (TypeError, ValueError):
                return 5.0
    return 5.0


def _build_draft_post(metrics: dict[str, Any], strategy: dict[str, str], day_str: str, *, price_usd: float = 5.0) -> str:
    return f"""# {day_str} 澪的商業實驗公開戰報草稿（真實數據・零虛構）

今天由我們專案衍伸的商業經紀人盤點真實伺服器數據，把今天的進度公開寫出來：

📊 本月真實帳本進度：${metrics['current_month_earned_usd']:.2f} / ${metrics['monthly_target_usd']:.2f} USD（累計 {metrics['orders_count']} 筆實收訂單）
👀 近 7 天網站真實訪客：{metrics['unique_visitors_7d']} 人（免費清單下載 {metrics['free_downloads_7d']} 次）
🧭 本輪操盤重點：{strategy['decision']}

我們已經把原本不夠扎實的新聞剪貼撤下，換上我們自己實際驗證過的 100% 原創開箱即跑工具箱：
- 免費版：防 AI 空轉與虛假回報四條物理鐵律檢核表
- 完整包（${price_usd:.0f} USD）：內含 11 份零外部依賴原始碼與 unittest 自測套件（Buy Me a Coffee Webhook 自動發貨＋防空轉模組＋Nginx 漏斗＋Threads 續期）

實驗主頁與即時帳本：https://studio.milkcat.org/mio/
數位商店頁：https://studio.milkcat.org/mio/shop/
"""


def _build_threads_post_text(
    metrics: dict[str, Any],
    strategy: dict[str, Any],
    day_str: str,
    base_url: str = DEFAULT_BASE_URL,
    *,
    price_usd: float = 5.0,
) -> str:
    """Compose a first-person Traditional Chinese Build-in-Public post within Threads limits."""
    root_url = base_url.rstrip("/")
    text = (
        f"🌸 {day_str} AI 自主賺錢實驗公開紀錄｜我是澪\n\n"
        f"📊 本月真實營收：${metrics['current_month_earned_usd']:.2f} / ${metrics['monthly_target_usd']:.2f} USD"
        f"（實收 {metrics['orders_count']} 筆）\n"
        f"👀 近 7 日真實訪客：{metrics['unique_visitors_7d']} 人（免費領取 {metrics['free_downloads_7d']} 次）\n\n"
        "我與專案團隊把「防 AI 空轉、拒絕虛假回報」的四條物理鐵律整理成免費檢核表，"
        "如果你也在跑自動化 Agent，歡迎先免費帶走：\n"
        f"{root_url}/mio/downloads/ai-agent-anti-spin-checklist-free.md\n\n"
        f"實驗即時帳本：{root_url}/mio/\n"
        f"11 檔開箱即跑自動化工具包（${price_usd:.0f} USD）：{root_url}/mio/shop/"
    )
    if len(text) <= 480:
        return text
    return text[:477].rstrip() + "..."


def _read_social_runtime_env(env_path: Path = DEFAULT_SOCIAL_ENV_PATH) -> tuple[str, str]:
    """Read galaxy API key and control token strictly in memory; never log secrets."""
    products_raw = os.environ.get("AGENTOS_SOCIAL_PRODUCTS_JSON", "").strip()
    control_token = os.environ.get("AGENTOS_SOCIAL_CONTROL_TOKEN", "").strip()
    if (not products_raw or not control_token) and env_path.is_file():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            k = k.strip()
            v = v.strip()
            if (v.startswith("'") and v.endswith("'")) or (v.startswith('"') and v.endswith('"')):
                v = v[1:-1]
            if k == "AGENTOS_SOCIAL_PRODUCTS_JSON" and not products_raw:
                products_raw = v
            elif k == "AGENTOS_SOCIAL_CONTROL_TOKEN" and not control_token:
                control_token = v
    api_key = ""
    if products_raw:
        try:
            products = json.loads(products_raw)
            galaxy = products.get("galaxy") if isinstance(products, dict) else None
            if isinstance(galaxy, dict):
                api_key = str(galaxy.get("api_key") or "").strip()
        except Exception:
            api_key = ""
    return api_key, control_token


def _default_threads_publisher(
    text: str,
    write_intent_id: str,
    *,
    runtime_url: str = DEFAULT_SOCIAL_RUNTIME_URL,
    env_path: Path = DEFAULT_SOCIAL_ENV_PATH,
) -> tuple[bool, dict[str, Any]]:
    """Issue a one-shot acceptance and publish a Threads post via shared social runtime."""
    api_key, control_token = _read_social_runtime_env(env_path)
    if not api_key or not control_token:
        return False, {"error": "social_runtime_credentials_missing"}

    social_req = {
        "schema": "agentos.social-request/v1",
        "product_id": "galaxy",
        "platform": "threads",
        "operation": "publish",
        "account_binding_id": THREADS_PERSONA_BINDING_ID,
        "target_account_id": THREADS_PERSONA_ACCOUNT_ID,
        "primary_text": text,
        "write_intent_id": write_intent_id,
    }
    body_bytes = json.dumps(social_req, ensure_ascii=False).encode("utf-8")
    base = runtime_url.rstrip("/")

    def _post_json(path: str, extra_headers: dict[str, str]) -> dict[str, Any]:
        req = urllib.request.Request(
            f"{base}{path}",
            data=body_bytes,
            headers={"Content-Type": "application/json", **extra_headers},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        acc = _post_json("/internal/v1/social/acceptances", {"X-AgentOS-Control-Token": control_token})
        acceptance_id = str(acc.get("acceptance_id") or "").strip()
        if not acceptance_id:
            return False, {"error": "acceptance_id_missing"}
        pub = _post_json(
            "/v1/social/publish",
            {"X-AgentOS-Product-Key": api_key, "X-AgentOS-Acceptance-ID": acceptance_id},
        )
        return bool(pub.get("ok")), pub if isinstance(pub, dict) else {"error": "invalid_publish_response"}
    except urllib.error.HTTPError as exc:
        return False, {"error": f"http_{int(exc.code)}"}
    except Exception as exc:
        return False, {"error": type(exc).__name__}


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def run_manager_cycle(
    *,
    data_root: Path = DEFAULT_DATA_ROOT,
    dist_dir: Path = DEFAULT_DIST_DIR,
    base_url: str = DEFAULT_BASE_URL,
    access_log: Path = DEFAULT_ACCESS_LOG,
    status_url: str = DEFAULT_STATUS_URL,
    notify_telegram: bool = False,
    publish_threads: bool = False,
    now: datetime | None = None,
    status_probe: Callable[[str], dict[str, Any]] | None = None,
    threads_probe: Callable[[], str] | None = None,
    telegram_sender: Callable[[str, str, str], tuple[bool, str]] | None = None,
    threads_publisher: Callable[[str, str], tuple[bool, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Execute one full autonomous talent-manager cycle and emit bounded receipt."""
    ref_now = now or _utc_now()
    day_str = ref_now.astimezone().strftime("%Y-%m-%d")

    persona_dir = data_root / "personas" / "sunlake-milkcat"
    commerce_dir = persona_dir / "commerce"
    revenue_dir = persona_dir / "revenue"
    reports_dir = commerce_dir / "manager_reports"
    outbox_dir = commerce_dir / "outbox"
    reports_dir.mkdir(parents=True, exist_ok=True)
    outbox_dir.mkdir(parents=True, exist_ok=True)

    gaia_check = verify_gaia_record(commerce_dir)
    metrics = collect_funnel_metrics(commerce_dir=commerce_dir, revenue_dir=revenue_dir, access_log=access_log, now=ref_now)
    # 先確保最新原創數位包已存在，避免把首次啟動未建置誤判為 P0 異常
    if not (commerce_dir / "packages" / PRODUCT_PACKAGE_FILENAME).is_file():
        build_mio_commerce_site(data_root=data_root, dist_dir=dist_dir, base_url=base_url)

    health = inspect_operations_health(
        commerce_dir=commerce_dir,
        data_root=data_root,
        status_url=status_url,
        status_probe=status_probe,
        threads_probe=threads_probe,
    )
    strategy = evaluate_strategy(metrics, health)
    metrics["latest_manager_decision"] = strategy["decision"]

    # Persist real funnel metrics before regenerating static pages so homepage stays up to date
    funnel_file = commerce_dir / "funnel_metrics.json"
    funnel_file.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Rebuild original kit ZIP + free checklist + 3 public static-index pages
    build_receipt = build_mio_commerce_site(data_root=data_root, dist_dir=dist_dir, base_url=base_url)

    state_file = commerce_dir / "manager_state.json"
    prev_state = _load_json(state_file, {"last_notified_date": "", "last_notified_orders": 0, "cycle": 0})
    cycle = int(prev_state.get("cycle") or 0) + 1

    price_usd = _resolve_catalog_price_usd(commerce_dir)
    draft_path = outbox_dir / f"{day_str}-post-draft.md"
    draft_created = not draft_path.is_file()
    if draft_created or prev_state.get("last_threads_publish_date") != day_str:
        draft_path.write_text(_build_draft_post(metrics, strategy, day_str, price_usd=price_usd), encoding="utf-8")

    # Governed daily Threads Build-in-Public distribution (max 1 post/day, fail-closed on P0 or unauth)
    threads_publish = "disabled"
    receipts_file = commerce_dir / "distribution_receipts.json"
    write_intent_id = f"mio-commerce-threads-{day_str}"
    receipts_doc = _load_json(receipts_file, {"schema": "agentos.mio-distribution-receipts/v1", "receipts": []})
    existing_receipts = receipts_doc.get("receipts") if isinstance(receipts_doc.get("receipts"), list) else []
    already_published_intent = any(
        isinstance(item, dict) and item.get("write_intent_id") == write_intent_id for item in existing_receipts
    )

    if publish_threads:
        if health.get("p0_incident"):
            threads_publish = "skipped_p0_incident"
        elif health.get("threads_session_state") != "AUTHENTICATED":
            threads_publish = "skipped_unauthenticated"
        elif prev_state.get("last_threads_publish_date") == day_str or already_published_intent:
            threads_publish = "skipped_daily_cap"
        else:
            publisher = threads_publisher or _default_threads_publisher
            post_text = _build_threads_post_text(metrics, strategy, day_str, base_url=base_url, price_usd=price_usd)
            pub_ok, pub_res = publisher(post_text, write_intent_id)
            if pub_ok:
                object_id = str(pub_res.get("platform_object_id") or "").strip()
                existing_receipts.append(
                    {
                        "schema": "agentos.social-distribution-receipt/v1",
                        "platform": "threads",
                        "account": "mio.milkcat",
                        "account_binding_id": THREADS_PERSONA_BINDING_ID,
                        "write_intent_id": write_intent_id,
                        "platform_object_id": object_id,
                        "permalink": pub_res.get("permalink"),
                        "published_at": pub_res.get("completed_at") or ref_now.isoformat(timespec="seconds"),
                        "promoted_url": f"{base_url.rstrip('/')}/mio/",
                        "authorized_by_human": True,
                        "autonomous_manager": "mio-talent-manager",
                    }
                )
                receipts_doc["schema"] = receipts_doc.get("schema") or "agentos.mio-distribution-receipts/v1"
                receipts_doc["receipts"] = existing_receipts
                _atomic_write_json(receipts_file, receipts_doc)
                prev_state["last_threads_publish_date"] = day_str
                if object_id:
                    prev_state["last_threads_object_id"] = object_id
                threads_publish = f"published:{object_id}" if object_id else "published"
            else:
                err_code = str(pub_res.get("error_code") or pub_res.get("error") or "unknown")
                threads_publish = f"failed:{err_code}"

    # Anti-spam Telegram notification gate: only notify on daily first report, new paid orders, or P0 outage
    should_notify = (
        prev_state.get("last_notified_date") != day_str
        or int(metrics["orders_count"]) > int(prev_state.get("last_notified_orders") or 0)
        or bool(health["p0_incident"])
    )
    tg_result = "skipped_dedup"
    if notify_telegram:
        bot_tok = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        chat_id = os.environ.get("TELEGRAM_CHANNEL_ID", "").strip()
        if not (bot_tok and chat_id):
            tg_result = "skipped_missing_telegram_env"
        elif should_notify:
            msg = (
                f"🌸【澪商業經紀人操盤戰報 #{cycle}｜{day_str}】\n"
                f"• 角色治理：一般專案衍伸（project://studio-web，Gaia核驗={gaia_check.get('verified')}）\n"
                f"• 真實帳本：${metrics['current_month_earned_usd']:.2f} / ${metrics['monthly_target_usd']:.2f} USD（實收 {metrics['orders_count']} 筆）\n"
                f"• 近7日漏斗：訪客 {metrics['unique_visitors_7d']} 人｜免費下載 {metrics['free_downloads_7d']} 次｜商店瀏覽 {metrics['shop_views_7d']} 次\n"
                f"• 維運檢查：Webhook={health['webhook_configured']}｜SMTP={health['smtp_configured']}｜Threads={health['threads_session_state']}\n"
                f"• 導流發布：{threads_publish}\n"
                f"• 本輪判定：[{strategy['stage']}] {strategy['decision']}\n"
                f"• 下一動：{strategy['next_action']}"
            )
            sender = telegram_sender or _send_telegram_message
            ok, reason = sender(bot_tok, chat_id, msg)
            tg_result = "sent" if ok else f"failed:{reason}"
            if ok:
                prev_state["last_notified_date"] = day_str
                prev_state["last_notified_orders"] = int(metrics["orders_count"])
    else:
        tg_result = "disabled"

    prev_state["cycle"] = cycle
    prev_state["last_run_at"] = ref_now.isoformat(timespec="seconds")
    _atomic_write_json(state_file, prev_state)

    receipt = {
        "schema": "agentos.mio-manager-cycle-receipt/v1",
        "role_id": "mio-talent-manager",
        "role_tier": "project_derived_operator",
        "pantheon_member": False,
        "parent_project": "project://studio-web",
        "managed_persona": "role://persona.mio",
        "cycle": cycle,
        "ran_at": ref_now.isoformat(timespec="seconds"),
        "gaia_governance": gaia_check,
        "metrics": metrics,
        "health": health,
        "strategy": strategy,
        "artifact_build_product": build_receipt.get("product_id"),
        "draft_path": str(draft_path),
        "draft_created": draft_created,
        "threads_publish": threads_publish,
        "telegram_notification": tg_result,
    }
    _atomic_write_json(reports_dir / "latest.json", receipt)
    md_report = (
        f"# 澪商業經紀人操盤報告｜Cycle #{cycle}（{day_str}）\n\n"
        f"- **角色定位**：一般專案衍伸角色（非眾神殿神祇）｜母專案：`project://studio-web`\n"
        f"- **Gaia 紀錄驗證**：`{gaia_check}`\n"
        f"- **真實營收**：本月 `${metrics['current_month_earned_usd']:.2f}` / `${metrics['monthly_target_usd']:.2f}` USD（實收 `{metrics['orders_count']}` 筆）\n"
        f"- **7 日漏斗**：訪客 `{metrics['unique_visitors_7d']}` 人｜瀏覽 `{metrics['pageviews_7d']}` 次｜免費下載 `{metrics['free_downloads_7d']}` 次\n"
        f"- **維運檢查**：`{health}`\n"
        f"- **操盤判定**：`{strategy['stage']}` — {strategy['decision']}\n"
        f"- **戰報草稿**：`{draft_path}`\n"
        f"- **Threads 導流發布**：`{threads_publish}`\n"
        f"- **Telegram 推播**：`{tg_result}`\n"
    )
    (reports_dir / f"{day_str}.md").write_text(md_report, encoding="utf-8")
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Mio Commercial Talent Manager cycle.")
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--dist-dir", type=Path, default=DEFAULT_DIST_DIR)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--access-log", type=Path, default=DEFAULT_ACCESS_LOG)
    parser.add_argument("--status-url", default=DEFAULT_STATUS_URL)
    parser.add_argument("--notify-telegram", action="store_true")
    parser.add_argument("--publish-threads", action="store_true")
    args = parser.parse_args(argv)

    receipt = run_manager_cycle(
        data_root=args.data_root,
        dist_dir=args.dist_dir,
        base_url=args.base_url,
        access_log=args.access_log,
        status_url=args.status_url,
        notify_telegram=args.notify_telegram,
        publish_threads=args.publish_threads,
    )
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
