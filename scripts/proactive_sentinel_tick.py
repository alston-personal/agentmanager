#!/usr/bin/env python3
"""Single-tick proactive sentinel that bridges existing AgentOS guards to ProactiveEventRouter.

Phase 1 (Scheme B MVP) integrates three authoritative guards:
1. Canonical IR Selector consistency (agentos_node.antigravity_one_hook.build_injection)
2. Deploy Parity Guard (scripts/deploy_parity_guard.py)
3. Unmerged Branch Guard (scripts/unmerged_branch_guard.py)
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.proactive_event_router import (  # noqa: E402
    DEFAULT_COOLDOWN_SECONDS,
    ProactiveEvent,
    ProactiveEventRouter,
)


def probe_ir_selector_consistency() -> list[ProactiveEvent]:
    """Verify PreInvocation Canonical IR hydration succeeds without stale selector mismatch."""
    try:
        from agentos_node.antigravity_one_hook import build_injection

        build_injection({})
        return []
    except Exception as exc:
        detail = f"{type(exc).__name__}: {exc}"
        return [
            ProactiveEvent(
                source_guard="antigravity_one_hook",
                event_type="ir_selector_stale",
                severity="critical",
                dedupe_key="ir_selector_stale:agentos-core",
                summary=f"ONE Canonical IR hydration failed: {detail}",
                recommended_action=(
                    "對齊 active-continuation.json 與 projects/agentos-core/execution-head.json，"
                    "並重新驗證 build_injection({})。"
                ),
                evidence_ref="agentos_node/antigravity_one_hook.py",
                target_role="system.atlas",
                metadata={"error": detail},
            )
        ]


def probe_deploy_parity(repo_root: Path = REPO_ROOT) -> list[ProactiveEvent]:
    """Run scripts/deploy_parity_guard.py and emit a Tier 3 event on drift."""
    script = repo_root / "scripts" / "deploy_parity_guard.py"
    if not script.is_file():
        return []
    proc = subprocess.run(
        [sys.executable, str(script), "--json"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if proc.returncode == 0:
        return []
    snippet = (proc.stdout or proc.stderr or "").strip()[:400]
    return [
        ProactiveEvent(
            source_guard="deploy_parity_guard",
            event_type="deploy_parity_drift",
            severity="critical",
            dedupe_key="deploy_parity_drift:online_nodes",
            summary="偵測到線上節點部署 SHA 與 origin/main 不一致或節點版本未知。",
            recommended_action="檢查 deploy_parity_guard.py 報告並安排對應節點更新部署。",
            evidence_ref="scripts/deploy_parity_guard.py",
            target_role="system.atlas",
            metadata={"returncode": proc.returncode, "output_snippet": snippet},
        )
    ]


def probe_unmerged_branches(repo_root: Path = REPO_ROOT) -> list[ProactiveEvent]:
    """Run scripts/unmerged_branch_guard.py and emit a Tier 2 event on stale branches."""
    script = repo_root / "scripts" / "unmerged_branch_guard.py"
    if not script.is_file():
        return []
    proc = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if proc.returncode == 0:
        return []
    snippet = (proc.stdout or proc.stderr or "").strip()[:400]
    return [
        ProactiveEvent(
            source_guard="unmerged_branch_guard",
            event_type="unmerged_branch_stale",
            severity="warn",
            dedupe_key="unmerged_branch_stale:agentmanager",
            summary="偵測到未合併或久置分支需要收斂審查。",
            recommended_action="檢視未合併分支清單，決定建立 PR、合併或清理過期分支。",
            evidence_ref="scripts/unmerged_branch_guard.py",
            target_role="system.atlas",
            metadata={"returncode": proc.returncode, "output_snippet": snippet},
        )
    ]


def probe_failed_systemd_services() -> list[ProactiveEvent]:
    """Detect failed user systemd services (ignoring not-found ghost units)."""
    try:
        proc = subprocess.run(
            ["systemctl", "--user", "--failed", "--no-legend", "--plain"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except Exception:
        return []
    if proc.returncode != 0 or not proc.stdout.strip():
        return []

    failed_units: list[str] = []
    for line in proc.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[1] != "not-found":
            failed_units.append(parts[0])
    if not failed_units:
        return []

    joined = ", ".join(failed_units[:5])
    return [
        ProactiveEvent(
            source_guard="systemd_user_failed",
            event_type="service_degraded",
            severity="warn",
            dedupe_key=f"service_degraded:{','.join(sorted(failed_units))}",
            summary=f"偵測到 {len(failed_units)} 個 Oracle user systemd 服務異常：{joined}",
            recommended_action="執行 `systemctl --user status <unit>` 與 `journalctl --user -u <unit> -n 30` 排查並修復。",
            evidence_ref="systemctl --user --failed",
            target_role="system.atlas",
            metadata={"failed_units": failed_units},
        )
    ]


def notify_telegram_escalations(receipt: dict[str, Any], *, dry_run: bool = False) -> dict[str, Any]:
    """Send a concise Telegram alert for newly routed Tier-3 human escalations."""
    escalations = [
        d for d in receipt.get("decisions", [])
        if d.get("tier") == "tier3_human_escalation"
        and d.get("action") in {"escalated_to_human_inbox", "would_escalate_to_human"}
    ]
    if not escalations:
        return {"sent": False, "reason": "no_tier3_escalations", "count": 0}
    if dry_run:
        return {"sent": False, "reason": "dry_run", "count": len(escalations)}

    from agent_core.env_store import get_env_many

    env = get_env_many(["TELEGRAM_BOT_TOKEN", "TELEGRAM_CHANNEL_ID"])
    token = (env.get("TELEGRAM_BOT_TOKEN") or "").strip()
    chat_id = (env.get("TELEGRAM_CHANNEL_ID") or "").strip()
    if not token or not chat_id:
        return {"sent": False, "reason": "missing_telegram_credentials", "count": len(escalations)}

    lines = [f"🚨 AgentOS 主動哨兵告警（{len(escalations)} 項需拍板）"]
    for item in escalations[:5]:
        lines.append(f"• [{item.get('source_guard')}] {item.get('dedupe_key')}")
        lines.append(f"  建議：{item.get('recommended_action')}")
    text = "\n".join(lines)

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return {"sent": resp.status == 200, "status": resp.status, "count": len(escalations)}
    except Exception as exc:
        return {"sent": False, "reason": f"{type(exc).__name__}: {exc}", "count": len(escalations)}


def collect_guard_events(repo_root: Path = REPO_ROOT) -> list[ProactiveEvent]:
    events: list[ProactiveEvent] = []
    events.extend(probe_ir_selector_consistency())
    events.extend(probe_deploy_parity(repo_root))
    events.extend(probe_unmerged_branches(repo_root))
    events.extend(probe_failed_systemd_services())
    return events


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run one proactive sentinel tick across existing AgentOS guards."
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview routing decisions without writing state.")
    parser.add_argument("--json", action="store_true", help="Print full JSON receipt.")
    parser.add_argument(
        "--notify-telegram",
        action="store_true",
        help="Push newly routed Tier-3 human escalations to Oracle Telegram channel.",
    )
    parser.add_argument(
        "--cooldown-seconds",
        type=int,
        default=DEFAULT_COOLDOWN_SECONDS,
        help="Anti-spam cooldown window per dedupe_key in seconds.",
    )
    args = parser.parse_args(argv)

    events = collect_guard_events(REPO_ROOT)
    router = ProactiveEventRouter(cooldown_seconds=args.cooldown_seconds)
    receipt = router.route(events, dry_run=args.dry_run)
    if args.notify_telegram:
        receipt["telegram_notification"] = notify_telegram_escalations(receipt, dry_run=args.dry_run)

    if args.json:
        print(json.dumps(receipt, ensure_ascii=False, indent=2))
    else:
        counts = receipt["counts"]
        print(
            f"Proactive Sentinel Tick ({'DRY-RUN' if args.dry_run else 'LIVE'}): "
            f"total={counts['total']} routed={counts['routed']} "
            f"suppressed={counts['suppressed_cooldown']} "
            f"tier1={counts['tier1_auto_remediate']} "
            f"tier2={counts['tier2_role_dispatch']} "
            f"tier3={counts['tier3_human_escalation']}"
        )
        for item in receipt["decisions"]:
            print(f"  - [{item['tier']}] {item['dedupe_key']} -> {item['action']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
