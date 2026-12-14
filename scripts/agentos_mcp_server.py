#!/usr/bin/env python3
"""Remote read-only AgentOS MCP server for an account-scoped ChatGPT node.

This is the preferred cross-device transport. ChatGPT connects to the remote MCP
server; the server attaches to ONE and restores canonical state. No device,
browser profile, or conversation id participates in durable node identity.

The MCP process MUST use a scoped AgentOS client token, never the ONE root bearer.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_SCRIPTS_DIR = str(Path(__file__).resolve().parent)
_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
sys.path[:] = [_REPO_ROOT, *(p for p in sys.path if p not in (_SCRIPTS_DIR, _REPO_ROOT))]

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from agentos_node.control_plane_client import ControlPlaneClient
from agentos_node.mcp_read_tools import advance_ir, get_project_state, get_task, resolve_active_project, resume_project


CONTROL_PLANE_URL = os.environ.get("AGENTOS_CONTROL_PLANE_URL", "").strip()
CHATGPT_CLIENT_TOKEN = os.environ.get("AGENTOS_CHATGPT_CLIENT_TOKEN", "").strip()
RUNTIME_ID = os.environ.get("AGENTOS_CHATGPT_RUNTIME_ID", "chatgpt-web").strip() or "chatgpt-web"
PRINCIPAL_ID = os.environ.get("AGENTOS_CHATGPT_PRINCIPAL_ID", "").strip() or None
MCP_HOST = os.environ.get("AGENTOS_MCP_HOST", "127.0.0.1").strip() or "127.0.0.1"
MCP_PORT = int(os.environ.get("AGENTOS_MCP_PORT", "8000"))
MCP_PATH = os.environ.get("AGENTOS_MCP_PATH", "/mcp").strip() or "/mcp"

if not CONTROL_PLANE_URL:
    raise RuntimeError("AGENTOS_CONTROL_PLANE_URL is required")
if not CHATGPT_CLIENT_TOKEN:
    raise RuntimeError("AGENTOS_CHATGPT_CLIENT_TOKEN is required; do not use the ONE root token")

client = ControlPlaneClient(CONTROL_PLANE_URL, token=CHATGPT_CLIENT_TOKEN)
mcp = MCPServer(
    "LeopardCat AgentOS",
    instructions=(
        "AgentOS is authoritative for existing work. For continuation requests, "
        "first call agentos_resolve_active when the project id is not already known, "
        "then call agentos_resume before using conversational memory. This ChatGPT "
        "node is account-scoped and must behave identically across devices."
    ),
)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def agentos_resolve_active(hint: str = "") -> dict:
    """Resolve which existing AgentOS project should be resumed.

    Use this before agentos_resume when the user says continue/resume/繼續 and the
    current conversation does not already contain an authoritative project id.
    The result is derived from ONE's canonical task ledger and is filtered by this
    app principal's project scope. Pass a short user hint such as '3D layoutlib'
    when available; pass an empty string for bare continuation intent.
    """

    return resolve_active_project(client, hint=hint or None)


@mcp.tool()
def agentos_resume(project_id: str) -> dict:
    """Restore an existing AgentOS project before answering continuation intent."""
    return resume_project(
        client,
        project_id,
        runtime_id=RUNTIME_ID,
        principal_id=PRINCIPAL_ID,
    )


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def agentos_project_state(project_id: str) -> dict:
    """Read current durable AgentOS state and authoritative ONE active continuation for a known project."""
    return get_project_state(client, project_id)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=True))
def agentos_task(task_id: str) -> dict:
    """Read one AgentOS task and status by id."""
    return get_task(client, task_id)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False))
def agentos_advance_ir(
    project_id: str,
    observed_index_id: str,
    observed_ir_id: str,
    next_action: str | None = None,
    goal: str | None = None,
    pending_tasks: list[str] | None = None,
    decisions_append: list[str] | None = None,
    evidence: list[dict] | None = None,
    reason: str | None = None,
) -> dict:
    """Advance ONE canonical IR with an observed-generation fence and return a formal receipt."""
    return advance_ir(
        client,
        project_id,
        observed_index_id=observed_index_id,
        observed_ir_id=observed_ir_id,
        next_action=next_action,
        goal=goal,
        pending_tasks=pending_tasks,
        decisions_append=decisions_append,
        evidence=evidence,
        reason=reason,
        actor=RUNTIME_ID,
    )


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host=MCP_HOST,
        port=MCP_PORT,
        streamable_http_path=MCP_PATH,
        stateless_http=True,
        json_response=True,
    )
