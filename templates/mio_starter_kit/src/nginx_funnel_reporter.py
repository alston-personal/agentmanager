#!/usr/bin/env python3
"""Nginx Access Log 隱私去識別化漏斗統計與防洗版 Telegram 日報工具。"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any, Callable
import urllib.parse
import urllib.request

_NGINX_LINE_RE = re.compile(
    r'^(?P<ip>\S+)\s+\S+\s+\S+\s+\[(?P<ts>[^\]]+)\]\s+"(?P<method>[A-Z]+)\s+(?P<path>\S+)\s+[^"]*"\s+(?P<status>\d{3})\s+\d+\s+"[^"]*"\s+"(?P<ua>[^"]*)"'
)
_BOT_UA_RE = re.compile(r"(bot|crawler|spider|slurp|curl/|wget/|python-urllib|pingdom|uptimerobot|headless)", re.I)


def parse_nginx_ts(raw_ts: str) -> datetime | None:
    try:
        return datetime.strptime(raw_ts, "%d/%b/%Y:%H:%M:%S %z").astimezone(timezone.utc)
    except ValueError:
        return None


def collect_funnel_metrics(
    *,
    access_log: Path,
    route_prefix: str = "/mio/",
    download_prefix: str = "/mio/downloads/",
    shop_prefix: str = "/mio/shop",
    now: datetime | None = None,
) -> dict[str, Any]:
    """掃描 Nginx 日誌，產出不存明文 IP、已濾除爬蟲之真實 24h／7d 漏斗指標。"""
    ref_now = now or datetime.now(timezone.utc)
    cutoff_7d = ref_now - timedelta(days=7)
    cutoff_24h = ref_now - timedelta(hours=24)

    visitors_7d: set[str] = set()
    visitors_24h: set[str] = set()
    pv_7d = 0
    pv_24h = 0
    shop_views_7d = 0
    free_downloads_7d = 0

    if access_log.is_file():
        with access_log.open("r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                if route_prefix not in line:
                    continue
                m = _NGINX_LINE_RE.match(line)
                if not m or int(m.group("status")) != 200 or m.group("method") != "GET":
                    continue
                path = m.group("path").split("?", 1)[0]
                if not path.startswith(route_prefix) or _BOT_UA_RE.search(m.group("ua")):
                    continue
                ts = parse_nginx_ts(m.group("ts"))
                if ts is None or ts < cutoff_7d:
                    continue
                # 以當日為鹽值將 IP 雜湊，兼顧不重複訪客去重與隱私保護
                ip_hash = hashlib.sha256(f"{m.group('ip')}:{ts.date().isoformat()}".encode("utf-8")).hexdigest()[:16]
                visitors_7d.add(ip_hash)
                pv_7d += 1
                if ts >= cutoff_24h:
                    visitors_24h.add(ip_hash)
                    pv_24h += 1
                if path.startswith(shop_prefix):
                    shop_views_7d += 1
                elif path.startswith(download_prefix):
                    free_downloads_7d += 1

    return {
        "collected_at": ref_now.isoformat(timespec="seconds"),
        "unique_visitors_24h": len(visitors_24h),
        "unique_visitors_7d": len(visitors_7d),
        "pageviews_24h": pv_24h,
        "pageviews_7d": pv_7d,
        "shop_views_7d": shop_views_7d,
        "free_downloads_7d": free_downloads_7d,
    }


def _send_telegram(bot_token: str, chat_id: str, text: str) -> bool:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        return bool(res.get("ok"))


def dispatch_daily_briefing(
    *,
    metrics: dict[str, Any],
    orders_count: int,
    earned_usd: float,
    state_path: Path,
    now: datetime | None = None,
    sender: Callable[[str, str, str], bool] = _send_telegram,
) -> str:
    """每日最多發送 1 次常規戰報；唯有新增真實訂單時才即時破格推播。"""
    ref_now = now or datetime.now(timezone.utc)
    day_str = ref_now.astimezone().strftime("%Y-%m-%d")
    state: dict[str, Any] = {"last_notified_date": "", "last_notified_orders": 0}
    if state_path.is_file():
        state = json.loads(state_path.read_text(encoding="utf-8"))

    should_send = state.get("last_notified_date") != day_str or orders_count > int(state.get("last_notified_orders") or 0)
    if not should_send:
        return "skipped_dedup"

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHANNEL_ID", "").strip()
    if not (bot_token and chat_id):
        return "skipped_missing_env"

    text = (
        f"📊【商業漏斗戰報｜{day_str}】\n"
        f"• 實收訂單：{orders_count} 筆（累計 ${earned_usd:.2f} USD）\n"
        f"• 7 日真實訪客：{metrics['unique_visitors_7d']} 人｜商店瀏覽：{metrics['shop_views_7d']} 次｜免費領取：{metrics['free_downloads_7d']} 次"
    )
    if not sender(bot_token, chat_id, text):
        return "send_failed"

    state["last_notified_date"] = day_str
    state["last_notified_orders"] = orders_count
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = state_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(state_path)
    return "sent"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Privacy-preserving Nginx funnel reporter.")
    parser.add_argument("--access-log", type=Path, default=Path("/var/log/nginx/access.log"))
    parser.add_argument("--route-prefix", default="/mio/")
    args = parser.parse_args(argv)
    print(json.dumps(collect_funnel_metrics(access_log=args.access_log, route_prefix=args.route_prefix), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
