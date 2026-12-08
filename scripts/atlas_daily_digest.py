#!/usr/bin/env python3
"""Atlas Daily Digest — Proactive system health, governance, and conversation summary.

Collects:
1. Failed user systemd services & live public site HTTP health
2. Oversized log files (>1 GB) in $AGENT_DATA_ROOT/logs
3. Role PDCA / Zeus Writer / YouTube AI Manager operational status
4. Open PRs awaiting human approval & Canonical IR pending tasks
5. Recent Antigravity conversations with clickable conversation://<id> links

Usage:
    python3 scripts/atlas_daily_digest.py --markdown
    python3 scripts/atlas_daily_digest.py --json
    python3 scripts/atlas_daily_digest.py --notify-telegram
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any
from urllib.error import URLError
from urllib.request import Request, urlopen


DEFAULT_PUBLIC_URLS = (
    "https://agentos.milkcat.org/health",
    "https://agentos.milkcat.org/join",
    "https://studio.milkcat.org/",
)
LARGE_LOG_BYTES = 1024 * 1024 * 1024  # 1 GB


def _data_root() -> Path:
    env = os.environ.get("AGENT_DATA_ROOT", "").strip()
    return Path(env).expanduser() if env else (Path.home() / "agent-data")


def _run_cmd(cmd: list[str], *, timeout: int = 10) -> tuple[int, str]:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
        return proc.returncode, (proc.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def collect_failed_services() -> list[str]:
    code, out = _run_cmd(["systemctl", "--user", "list-units", "--state=failed", "--no-legend", "--plain"])
    if code != 0 or not out:
        return []
    services: list[str] = []
    for line in out.splitlines():
        parts = line.split()
        if parts:
            services.append(parts[0])
    return services


def collect_public_sites(urls: tuple[str, ...] = DEFAULT_PUBLIC_URLS) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for url in urls:
        req = Request(url, headers={"User-Agent": "AtlasDailyDigest/1.0"}, method="GET")
        try:
            with urlopen(req, timeout=5) as resp:
                status = int(getattr(resp, "status", 200))
                results.append({"url": url, "status": status, "ok": 200 <= status < 400})
        except URLError as exc:
            code = getattr(exc, "code", None)
            results.append({"url": url, "status": int(code) if code else 0, "ok": False})
    return results


def collect_large_logs(data_root: Path | None = None, *, threshold_bytes: int = LARGE_LOG_BYTES) -> list[dict[str, Any]]:
    logs_dir = (data_root or _data_root()) / "logs"
    if not logs_dir.is_dir():
        return []
    large: list[dict[str, Any]] = []
    for item in logs_dir.iterdir():
        if item.is_file():
            try:
                size = item.stat().st_size
            except OSError:
                continue
            if size >= threshold_bytes:
                large.append({"name": item.name, "size_gb": round(size / (1024**3), 2)})
    return sorted(large, key=lambda x: x["size_gb"], reverse=True)


def collect_open_prs(repo_dir: Path | None = None, *, limit: int = 15) -> list[dict[str, Any]]:
    cmd = ["gh", "pr", "list", "--state", "open", "--limit", str(limit), "--json", "number,title,updatedAt,isDraft"]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(repo_dir) if repo_dir else None,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if proc.returncode != 0 or not proc.stdout.strip():
            return []
        data = json.loads(proc.stdout)
        return data if isinstance(data, list) else []
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return []


def collect_canonical_ir_summary(data_root: Path | None = None) -> dict[str, Any]:
    root = data_root or _data_root()
    latest = root / "projects" / "agentos-core" / "continuity" / "latest.json"
    if not latest.is_file():
        return {"project_id": "agentos-core", "pending_count": 0, "pending_tasks": [], "next_action": ""}
    try:
        payload = json.loads(latest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"project_id": "agentos-core", "pending_count": 0, "pending_tasks": [], "next_action": ""}
    pending = payload.get("pending_tasks") or []
    return {
        "project_id": str(payload.get("project_id") or "agentos-core"),
        "ir_id": str(payload.get("ir_id") or ""),
        "pending_count": len(pending),
        "pending_tasks": [str(item) for item in pending[:5]],
        "next_action": str(payload.get("next_action") or ""),
    }


def collect_zeus_status(data_root: Path | None = None) -> dict[str, Any]:
    log_path = (data_root or _data_root()) / "projects" / "zeus-writer" / "logs" / "gatekeeper_tick.log"
    if not log_path.is_file():
        return {"decision": "UNKNOWN", "reason": "gatekeeper_tick.log not found"}
    try:
        text = log_path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return {"decision": "UNKNOWN", "reason": "unreadable"}
    decision_match = re.findall(r'"decision":\s*"([^"]+)"', text)
    reason_match = re.findall(r'"reason":\s*"([^"]+)"', text)
    return {
        "decision": decision_match[-1] if decision_match else "UNKNOWN",
        "reason": reason_match[-1] if reason_match else "",
    }


def collect_recent_conversations(
    brain_root: Path | None = None,
    *,
    days: int = 7,
    limit: int = 8,
) -> list[dict[str, Any]]:
    root = brain_root or (Path.home() / ".gemini" / "antigravity" / "brain")
    if not root.is_dir():
        return []
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    items: list[dict[str, Any]] = []
    candidates = sorted(
        (d for d in root.iterdir() if d.is_dir()),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for d in candidates:
        if len(items) >= limit:
            break
        mtime = datetime.fromtimestamp(d.stat().st_mtime, tz=timezone.utc)
        if mtime < cutoff:
            break
        transcript = d / ".system_generated" / "logs" / "transcript.jsonl"
        if not transcript.is_file():
            continue
        try:
            raw = transcript.read_text(encoding="utf-8", errors="ignore")[:30000]
        except OSError:
            continue
        match = re.search(r"<USER_REQUEST>\\n(.*?)\\n</USER_REQUEST>", raw)
        title = match.group(1).replace("\\n", " ").strip()[:80] if match else d.name
        items.append(
            {
                "conversation_id": d.name,
                "title": title,
                "updated_at": mtime.strftime("%Y-%m-%d %H:%M UTC"),
                "link": f"conversation://{d.name}",
            }
        )
    return items


def build_digest(
    *,
    data_root: Path | None = None,
    brain_root: Path | None = None,
    repo_dir: Path | None = None,
    check_network: bool = True,
) -> dict[str, Any]:
    root = data_root or _data_root()
    failed = collect_failed_services()
    sites = collect_public_sites() if check_network else []
    large_logs = collect_large_logs(root)
    open_prs = collect_open_prs(repo_dir)
    ir_summary = collect_canonical_ir_summary(root)
    zeus = collect_zeus_status(root)
    conversations = collect_recent_conversations(brain_root)
    has_alert = bool(failed or large_logs or any(not s["ok"] for s in sites) or open_prs)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "has_alert": has_alert,
        "failed_services": failed,
        "public_sites": sites,
        "large_logs": large_logs,
        "zeus_writer": zeus,
        "open_prs": open_prs,
        "canonical_ir": ir_summary,
        "recent_conversations": conversations,
    }


def render_markdown(digest: dict[str, Any]) -> str:
    lines: list[str] = [f"# Atlas 每日系統簡報 ({digest['generated_at']})"]
    if not digest.get("has_alert"):
        lines.append("\n✅ 全系統正常：無失敗服務、公開站點皆 200、無待核准 PR。")
    else:
        lines.append("\n⚠️ 偵測到以下需關注項目：")

    failed = digest.get("failed_services") or []
    if failed:
        lines.append("\n## 1. 失敗服務 (Failed systemd units)")
        for svc in failed:
            lines.append(f"- `{svc}`")

    bad_sites = [s for s in (digest.get("public_sites") or []) if not s.get("ok")]
    if bad_sites:
        lines.append("\n## 2. 公開站點異常")
        for s in bad_sites:
            lines.append(f"- {s['url']} -> HTTP {s['status']}")

    large_logs = digest.get("large_logs") or []
    if large_logs:
        lines.append("\n## 3. 超大日誌檔 (>1 GB)")
        for item in large_logs:
            lines.append(f"- `{item['name']}`: {item['size_gb']} GB")

    zeus = digest.get("zeus_writer") or {}
    if zeus.get("decision") and zeus.get("decision") != "UNKNOWN":
        lines.append(f"\n## 4. Zeus Writer 排程\n- 決策：`{zeus['decision']}`（{zeus.get('reason', '')}）")

    prs = digest.get("open_prs") or []
    if prs:
        lines.append(f"\n## 5. 待處理 Open PR ({len(prs)} 個)")
        for pr in prs[:10]:
            draft = " [Draft]" if pr.get("isDraft") else ""
            lines.append(f"- `#{pr['number']}`{draft} {pr['title']}")

    ir = digest.get("canonical_ir") or {}
    if ir.get("pending_count"):
        lines.append(f"\n## 6. Canonical IR 待辦 ({ir['pending_count']} 條)")
        if ir.get("next_action"):
            lines.append(f"- **Next Action**: {ir['next_action']}")
        for task in ir.get("pending_tasks") or []:
            lines.append(f"- {task}")

    convs = digest.get("recent_conversations") or []
    if convs:
        lines.append("\n## 7. 最近 7 天 Antigravity 對話")
        for c in convs:
            lines.append(f"- [{c['title']}]({c['link']}) ({c['updated_at']})")

    return "\n".join(lines) + "\n"


def send_telegram(text: str) -> bool:
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return False
    payload = json.dumps({"chat_id": chat_id, "text": text[:4000]}).encode("utf-8")
    req = Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=10) as resp:
            return 200 <= int(getattr(resp, "status", 200)) < 300
    except URLError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Atlas Daily Digest generator")
    parser.add_argument("--json", action="store_true", help="Output JSON")
    parser.add_argument("--markdown", action="store_true", help="Output Markdown (default)")
    parser.add_argument("--no-network", action="store_true", help="Skip live HTTP probes")
    parser.add_argument("--notify-telegram", action="store_true", help="Send digest to Telegram")
    args = parser.parse_args()

    digest = build_digest(check_network=not args.no_network)
    if args.json:
        print(json.dumps(digest, ensure_ascii=False, indent=2))
    else:
        md = render_markdown(digest)
        print(md)
        if args.notify_telegram:
            sent = send_telegram(md)
            if not sent:
                print("atlas_daily_digest: telegram_skipped_or_failed", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
