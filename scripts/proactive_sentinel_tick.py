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


def collect_guard_events(repo_root: Path = REPO_ROOT) -> list[ProactiveEvent]:
    events: list[ProactiveEvent] = []
    events.extend(probe_ir_selector_consistency())
    events.extend(probe_deploy_parity(repo_root))
    events.extend(probe_unmerged_branches(repo_root))
    return events


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run one proactive sentinel tick across existing AgentOS guards."
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview routing decisions without writing state.")
    parser.add_argument("--json", action="store_true", help="Print full JSON receipt.")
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
