"""Project-scoped read model for Distributed AgentOS continuity."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .active_continuation import resolve_active_continuation
from .distributed_control_plane import DistributedControlPlane


ACTIVE_TASK_STATES = {"submitted", "leased", "running"}
PROJECT_STATE_SCAN_LIMIT = 100


def _try_active_continuation(
    project_id: str,
    *,
    data_root: str | Path | None = None,
) -> dict[str, Any] | None:
    """Return authoritative ONE_ACTIVE_CONTINUATION payload if it matches project_id."""
    try:
        active = resolve_active_continuation(data_root=data_root)
    except (FileNotFoundError, ValueError, KeyError, OSError):
        return None
    selector = active.get("selector") if isinstance(active.get("selector"), dict) else {}
    if str(selector.get("project_id") or "").strip() != project_id:
        return None
    resolution = active.get("resolution") if isinstance(active.get("resolution"), dict) else {}
    continuation = resolution.get("continuation") if isinstance(resolution.get("continuation"), dict) else {}
    canonical_ir = continuation.get("canonical_ir") if isinstance(continuation.get("canonical_ir"), dict) else None
    if not canonical_ir:
        return None
    return {
        "selector": selector,
        "canonical_ir": canonical_ir,
        "execution_head": resolution.get("execution_head") if isinstance(resolution.get("execution_head"), dict) else None,
    }


def read_project_state(
    store: DistributedControlPlane,
    project_id: str,
    *,
    data_root: str | Path | None = None,
) -> dict[str, Any]:
    """Return the latest durable Distributed AgentOS task and resumable Canonical IR.

    When ONE_ACTIVE_CONTINUATION resolves cleanly for ``project_id``, it is the
    authoritative source for ``currentIR``, ``currentSource``, ``freshness``, and
    ``recommendedAction``; historical SQLite ``tasks`` rows remain visible under
    ``latestTask`` but never overwrite the active generation.
    """
    project_id = str(project_id or "").strip()
    if not project_id:
        raise ValueError("project_id is required")

    with store._connect() as connection:
        rows = connection.execute(
            """
            SELECT * FROM tasks
            WHERE project_id=?
            ORDER BY updated_at DESC, created_at DESC, task_id DESC
            LIMIT ?
            """,
            (project_id, PROJECT_STATE_SCAN_LIMIT),
        ).fetchall()

    selected_task = None
    input_ir = None
    ignored = 0
    for row in rows:
        task = store._task_from_row(row)
        try:
            candidate_ir = store._ir_from_task(task)
        except ValueError:
            ignored += 1
            continue
        selected_task = task
        input_ir = candidate_ir
        break

    # Authoritative ONE_ACTIVE_CONTINUATION takes precedence over stale task ledger rows.
    active = _try_active_continuation(project_id, data_root=data_root)
    if active is not None:
        return {
            "projectId": project_id,
            "latestTask": selected_task,
            "currentIR": active["canonical_ir"],
            "currentSource": "one_active_continuation",
            "freshness": "authoritative",
            "recommendedAction": "continue",
            "activeSelector": active["selector"],
            "executionHead": active["execution_head"],
            "ignoredNonDistributedTasks": ignored,
        }

    if selected_task is None or input_ir is None:
        return {
            "projectId": project_id,
            "latestTask": None,
            "currentIR": None,
            "currentSource": None,
            "freshness": "none",
            "recommendedAction": "start",
            "ignoredNonDistributedTasks": ignored,
        }

    continuation = store.load_continuation_ir(selected_task["taskId"])
    if continuation is not None:
        current_ir = continuation
        current_source = "task_continuation"
    else:
        current_ir = input_ir
        current_source = "task_input"

    status = selected_task["status"]
    if status in ACTIVE_TASK_STATES:
        action = "wait"
    elif status == "succeeded":
        action = "continue"
    elif status in {"failed", "cancelled", "expired"}:
        action = "retry_or_continue"
    else:
        action = "continue"

    return {
        "projectId": project_id,
        "latestTask": selected_task,
        "currentIR": current_ir.to_dict(),
        "currentSource": current_source,
        "freshness": "ledger_fallback",
        "recommendedAction": action,
        "ignoredNonDistributedTasks": ignored,
    }
