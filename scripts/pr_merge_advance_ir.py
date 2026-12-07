#!/usr/bin/env python3
"""PR 合併後自動推進 AgentOS Canonical IR（P2 閉環自動化）。

將 PR 合併事件（PR 編號、標題、Merge Commit SHA）直接接入既有
``scripts.advance_ir_cli.advance_ir``，具備冪等防重入保護，杜絕
「PR 已合併但 Canonical IR 停滯在舊世代」的跨對話掉鏈問題。
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any, Iterable

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.advance_ir_cli import advance_ir, inspect_ir  # noqa: E402


def _utc_compact() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _utc_date() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _already_recorded(current_ir: dict[str, Any], pr_number: int, short_sha: str) -> bool:
    """檢查現行 IR 是否已記錄相同 PR 或 Merge SHA（冪等防重入）。"""
    marker_pr = f"PR #{pr_number}"
    ir_id = str(current_ir.get("ir_id") or "")
    if short_sha and ir_id.endswith(f"_{short_sha}"):
        return True
    # 若 inspect_ir 有回傳或可由 next_action 判斷，也做檢查
    next_action = str(current_ir.get("next_action") or "")
    if marker_pr in next_action and short_sha in next_action:
        return True
    return False


def advance_ir_on_pr_merge(
    *,
    pr_number: int,
    pr_title: str,
    merge_sha: str,
    project_id: str = "agentos-core",
    next_action: str | None = None,
    data_root: Path | None = None,
    governance_path: Path | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    short_sha = merge_sha.strip()[:8]
    if not short_sha:
        raise ValueError("merge_sha 不可為空")

    current = inspect_ir(
        project_id,
        data_root=data_root,
        governance_path=governance_path,
    )

    if _already_recorded(current, pr_number, short_sha):
        return {
            "schema": "agentos.pr-merge-ir-advance/v1",
            "status": "SKIPPED_ALREADY_RECORDED",
            "project_id": project_id,
            "pr_number": pr_number,
            "merge_sha": short_sha,
            "current_ir_id": current.get("ir_id"),
        }

    ts = _utc_compact()
    prefix = "core" if project_id == "agentos-core" else project_id
    new_index_id = f"idx-{prefix}-{ts}-{short_sha}"
    new_ir_id = f"ir_{ts}_{short_sha}"
    decision_line = f"PR #{pr_number} ({short_sha}) 合併：{pr_title}"
    evidence_entry = {
        "date": _utc_date(),
        "kind": "pr-merge-auto-advance",
        "verdict": "PASS",
        "pr_number": pr_number,
        "merge_sha": merge_sha.strip(),
        "summary": decision_line,
    }

    if dry_run:
        return {
            "schema": "agentos.pr-merge-ir-advance/v1",
            "status": "DRY_RUN",
            "project_id": project_id,
            "expected_index_id": current.get("index_id"),
            "expected_ir_id": current.get("ir_id"),
            "new_index_id": new_index_id,
            "new_ir_id": new_ir_id,
            "decision_append": decision_line,
        }

    result = advance_ir(
        project_id=project_id,
        new_index_id=new_index_id,
        new_ir_id=new_ir_id,
        goal=str(current.get("goal") or ""),
        next_action=next_action if next_action is not None else str(current.get("next_action") or ""),
        expected_index_id=str(current.get("index_id") or ""),
        expected_ir_id=str(current.get("ir_id") or ""),
        decisions_append=[decision_line],
        evidence=[evidence_entry],
        activate=True,
        activation_reason=f"PR #{pr_number} ({short_sha}) merged auto-advance",
        data_root=data_root,
        governance_path=governance_path,
    )
    return {
        "schema": "agentos.pr-merge-ir-advance/v1",
        "status": "ADVANCED",
        "project_id": project_id,
        "pr_number": pr_number,
        "merge_sha": short_sha,
        "new_index_id": new_index_id,
        "new_ir_id": new_ir_id,
        "result": result,
    }


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="PR 合併後自動推進 AgentOS Canonical IR。"
    )
    parser.add_argument("--pr-number", type=int, required=True, help="已合併之 PR 編號。")
    parser.add_argument("--pr-title", required=True, help="PR 標題。")
    parser.add_argument("--merge-sha", required=True, help="合併至主幹之 Commit SHA。")
    parser.add_argument("--project-id", default="agentos-core", help="目標專案 ID。")
    parser.add_argument("--next-action", default=None, help="選填：覆寫推進後之 next_action。")
    parser.add_argument("--data-root", default=None, help="選填：覆寫 AGENT_DATA_ROOT 路徑。")
    parser.add_argument("--dry-run", action="store_true", help="僅預覽推進內容，不實際寫入。")
    args = parser.parse_args(list(argv) if argv is not None else None)

    out = advance_ir_on_pr_merge(
        pr_number=args.pr_number,
        pr_title=args.pr_title,
        merge_sha=args.merge_sha,
        project_id=args.project_id,
        next_action=args.next_action,
        data_root=Path(args.data_root) if args.data_root else None,
        dry_run=args.dry_run,
    )
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
