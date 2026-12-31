"""Read-only MCP-facing AgentOS helpers."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .chatgpt_web_node import bootstrap_chatgpt_web
from .control_plane_client import ControlPlaneClient, ControlPlaneHTTPError


def _read_one_active_continuation(project_id: str) -> dict[str, Any] | None:
    data_root = Path(os.environ.get("AGENT_DATA_ROOT", "/home/ubuntu/agent-data"))
    sel_path = data_root / "runtime" / "active-continuation.json"
    if not sel_path.is_file():
        return None
    try:
        selector = json.loads(sel_path.read_text(encoding="utf-8"))
        if str(selector.get("project_id") or "") != project_id:
            return None
        proj_dir = data_root / "projects" / project_id
        latest = json.loads((proj_dir / "continuity" / "latest.json").read_text(encoding="utf-8"))
        head = json.loads((proj_dir / "execution-head.json").read_text(encoding="utf-8"))
        ir = latest.get("canonical_ir") if isinstance(latest.get("canonical_ir"), dict) else {}
        return {
            "source": "ONE_ACTIVE_CONTINUATION",
            "selector": selector,
            "execution_head": head,
            "canonical_ir": {
                "schema_version": ir.get("schema_version"),
                "index_id": ir.get("index_id"),
                "ir_id": ir.get("ir_id"),
                "parent_ir_id": ir.get("parent_ir_id"),
                "goal": ir.get("goal"),
                "next_action": (ir.get("continuation") or {}).get("next_action") or latest.get("recommended_action"),
                "pending_tasks": ir.get("pending_tasks") or [],
                "decisions": (ir.get("decisions") or [])[-3:],
                "evidence": (ir.get("evidence") or [])[-2:],
            },
            "credential_exposed": False,
        }
    except Exception:
        return None


def resolve_active_project(client: ControlPlaneClient, *, hint: str | None = None) -> dict[str, Any]:
    """Resolve the authoritative active readable project from ONE."""

    return client.resolve_active_project(hint=hint)


def resume_project(
    client: ControlPlaneClient,
    project_id: str,
    *,
    runtime_id: str = "chatgpt-web",
    principal_id: str | None = None,
    transport: str = "mcp",
) -> dict[str, Any]:
    """Return the authoritative account-scoped AgentOS bootstrap packet.
    
    If ONE Canonical IR active continuation exists for this project, it overrides
    stale legacy control-plane task states to ensure zero-lag continuation parity.
    """

    res = bootstrap_chatgpt_web(
        client,
        project_id,
        runtime_id=runtime_id,
        principal_id=principal_id,
        transport=transport,
    ).to_dict()

    one_active = _read_one_active_continuation(project_id)
    if one_active is not None and isinstance(one_active.get("canonical_ir"), dict):
        ir = one_active["canonical_ir"]
        res["current_ir_id"] = ir.get("ir_id")
        res["current_source"] = "one_canonical_ir"
        res["recommended_action"] = ir.get("next_action") or "continue"
        if not isinstance(res.get("execution_context"), dict):
            res["execution_context"] = {}
        res["execution_context"]["current_ir"] = ir
        res["execution_context"]["active_goal"] = ir.get("goal")
        res["one_active_continuation"] = one_active

    return res


def get_project_state(client: ControlPlaneClient, project_id: str) -> dict[str, Any]:
    raw_state = dict(client.get_project_state(project_id))
    one_active = _read_one_active_continuation(project_id)
    if one_active is not None:
        return {"one_active_continuation": one_active, **raw_state}
    return raw_state


def get_task(client: ControlPlaneClient, task_id: str) -> dict[str, Any]:
    try:
        return client.get_task(task_id)
    except ControlPlaneHTTPError as exc:
        if exc.status == 404:
            return {
                "found": False,
                "status": "not_found",
                "task_id": task_id,
                "error": exc.payload.get("error", "not_found"),
                "http_status": 404,
            }
        raise


def advance_ir(
    client: ControlPlaneClient,
    project_id: str,
    *,
    observed_index_id: str,
    observed_ir_id: str,
    next_action: str | None = None,
    goal: str | None = None,
    pending_tasks: list[str] | None = None,
    decisions_append: list[str] | None = None,
    evidence: list[dict[str, Any]] | None = None,
    reason: str | None = None,
    actor: str = "chatgpt-web",
) -> dict[str, Any]:
    """Advance ONE canonical IR with an observed-generation fence and return a receipt."""
    payload: dict[str, Any] = {
        "project_id": project_id,
        "observed_index_id": observed_index_id,
        "observed_ir_id": observed_ir_id,
        "actor": actor,
    }
    if next_action is not None:
        payload["next_action"] = next_action
    if goal is not None:
        payload["goal"] = goal
    if pending_tasks is not None:
        payload["pending_tasks"] = pending_tasks
    if decisions_append is not None:
        payload["decisions_append"] = decisions_append
    if evidence is not None:
        payload["evidence"] = evidence
    if reason is not None:
        payload["reason"] = reason
    return client._request("POST", "/v1/ir/advance", payload)
