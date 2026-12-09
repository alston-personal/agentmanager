"""Role resolution, cross-role task chain dispatch, and handoff receipts for AgentOS ONE."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from runtime_core.canonical_ir import CanonicalIR

ROLE_RESOLUTION_PROTOCOL = "agentos.role-resolution/v1"
ROLE_CHAIN_PROTOCOL = "agentos.role-chain/v1"
HANDOFF_RECEIPT_PROTOCOL = "agentos.role-handoff-receipt/v1"

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parent.parent / ".agent" / "roles" / "registry.yaml"

# Governed role bindings supplementing .agent/roles/registry.yaml with bilingual aliases,
# default project routing, and handoff targets so external callers (e.g. Web GPT) can address
# roles directly without knowing internal project_ids upfront.
GOVERNED_ROLE_BINDINGS: dict[str, dict[str, Any]] = {
    "sector.hermes": {
        "role_id": "sector.hermes",
        "display_name": "赫密士 Hermes (Recon & Technology Scout)",
        "employee_id": "hermes-technology-scout",
        "default_project_id": "agentos-core",
        "default_capability": "research.recon.scout",
        "handoff_target": "manager.mio",
        "aliases": [
            "hermes",
            "sector.hermes",
            "sector-hermes",
            "research.hermes",
            "hermes-technology-scout",
            "赫密士",
            "技術偵察使",
        ],
    },
    "persona.mio": {
        "role_id": "persona.mio",
        "display_name": "澪 / Mio (Persona Agent)",
        "employee_id": "persona-mio",
        "default_project_id": "sunlake-milkcat-persona",
        "default_capability": "social.threads.reply",
        "handoff_target": "manager.mio",
        "aliases": [
            "mio",
            "persona.mio",
            "persona-mio",
            "澪",
            "sunlake-milkcat",
            "sunlake-milkcat-ai-001",
        ],
    },
    "manager.mio": {
        "role_id": "manager.mio",
        "display_name": "澪的經紀人 (Mio Manager)",
        "employee_id": "mio-manager",
        "default_project_id": "sunlake-milkcat-persona",
        "default_capability": "persona.mio.manage",
        "manages": "persona.mio",
        "handoff_target": "persona.mio",
        "aliases": [
            "manager.mio",
            "mio-manager",
            "mio manager",
            "mio_manager",
            "澪的經紀人",
            "澪經紀人",
            "mio經紀人",
            "mio 經紀人",
        ],
    },
}


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _normalize(value: str) -> str:
    return " ".join(str(value or "").strip().casefold().split())


def _load_registry_roles(registry_path: Path | None = None) -> dict[str, dict[str, Any]]:
    """Merge governed bindings with lightweight entries from .agent/roles/registry.yaml."""
    roles: dict[str, dict[str, Any]] = {
        role_id: dict(meta) for role_id, meta in GOVERNED_ROLE_BINDINGS.items()
    }
    path = registry_path or DEFAULT_REGISTRY_PATH
    if not path.is_file():
        return roles

    # Minimal dependency-free parse of top-level `- id:` blocks in registry.yaml.
    current_id: str | None = None
    in_aliases = False
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- id:"):
            current_id = stripped.split(":", 1)[1].strip().strip("'\"")
            in_aliases = False
            if current_id and current_id not in roles:
                roles[current_id] = {
                    "role_id": current_id,
                    "display_name": current_id,
                    "employee_id": None,
                    "default_project_id": "agentos-core",
                    "default_capability": "agentos.role.execute",
                    "handoff_target": None,
                    "aliases": [current_id],
                }
            continue
        if not current_id:
            continue
        if stripped.startswith("name:") and current_id not in GOVERNED_ROLE_BINDINGS:
            roles[current_id]["display_name"] = stripped.split(":", 1)[1].strip().strip("'\"")
            in_aliases = False
        elif stripped.startswith("aliases:"):
            in_aliases = True
        elif in_aliases and stripped.startswith("- "):
            alias = stripped[2:].strip().strip("'\"")
            if alias and alias not in roles[current_id]["aliases"]:
                roles[current_id]["aliases"].append(alias)
        elif ":" in stripped:
            in_aliases = False
    return roles


def resolve_role(
    query: str,
    *,
    registry_path: Path | None = None,
    principal: Any | None = None,
) -> dict[str, Any]:
    """Resolve a human/agent role reference into canonical role/project/capability metadata.

    Always returns actionable recovery_actions when resolution fails or is ambiguous.
    """
    needle = _normalize(query)
    roles = _load_registry_roles(registry_path)

    if not needle:
        return {
            "protocol": ROLE_RESOLUTION_PROTOCOL,
            "resolution": "missing_query",
            "query": query,
            "role": None,
            "candidates": list(GOVERNED_ROLE_BINDINGS.values()),
            "recovery_actions": [
                {
                    "action": "specify_role_query",
                    "description": "請提供角色名稱或別名（例如 Hermes、澪、Mio Manager）。",
                    "example_queries": ["Hermes", "Mio Manager", "澪"],
                }
            ],
        }

    scored: list[tuple[int, dict[str, Any]]] = []
    for meta in roles.values():
        project_id = str(meta.get("default_project_id") or "")
        if principal is not None and project_id and hasattr(principal, "allows_project"):
            if not principal.allows_project(project_id):
                continue

        aliases = [_normalize(a) for a in meta.get("aliases") or []]
        role_id_norm = _normalize(meta.get("role_id") or "")
        name_norm = _normalize(meta.get("display_name") or "")

        score = 0
        if needle == role_id_norm or needle in aliases:
            score = 100
        elif needle in name_norm or any(needle in a for a in aliases):
            score = 80
        elif any(a in needle for a in aliases if len(a) >= 2):
            score = 60

        if score > 0:
            scored.append((score, meta))

    if not scored:
        return {
            "protocol": ROLE_RESOLUTION_PROTOCOL,
            "resolution": "no_role_match",
            "query": query,
            "role": None,
            "candidates": list(GOVERNED_ROLE_BINDINGS.values()),
            "recovery_actions": [
                {
                    "action": "retry_with_known_role_alias",
                    "description": "查無對應角色，請改用已知角色別名重新呼叫 /v1/roles/resolve。",
                    "known_roles": [
                        {"role_id": m["role_id"], "aliases": m["aliases"][:4]}
                        for m in GOVERNED_ROLE_BINDINGS.values()
                    ],
                },
                {
                    "action": "register_role_alias",
                    "description": "若為新角色或新別名，請於 .agent/roles/registry.yaml 或 GOVERNED_ROLE_BINDINGS 註冊。",
                },
            ],
        }

    scored.sort(key=lambda item: (item[0], item[1]["role_id"]), reverse=True)
    best_score = scored[0][0]
    tied = [item[1] for item in scored if item[0] == best_score]

    if len(tied) > 1:
        return {
            "protocol": ROLE_RESOLUTION_PROTOCOL,
            "resolution": "ambiguous",
            "query": query,
            "role": None,
            "candidates": tied[:5],
            "recovery_actions": [
                {
                    "action": "disambiguate_role_id",
                    "description": "多個角色符合查詢，請指定明確 role_id。",
                    "candidate_role_ids": [item["role_id"] for item in tied[:5]],
                }
            ],
        }

    selected = tied[0]
    return {
        "protocol": ROLE_RESOLUTION_PROTOCOL,
        "resolution": "resolved",
        "query": query,
        "role": selected,
        "candidates": [item[1] for item in scored[:5]],
        "recovery_actions": [],
    }


def build_handoff_receipt(
    *,
    chain_id: str,
    from_role_id: str,
    to_role_id: str,
    deliverable_summary: str,
    artifacts: list[str] | None = None,
    status: str = "accepted",
) -> dict[str, Any]:
    """Create a verifiable cross-role handoff receipt."""
    recorded_at = _utcnow_iso()
    payload = {
        "protocol": HANDOFF_RECEIPT_PROTOCOL,
        "receipt_id": f"rcpt_{uuid.uuid4().hex[:12]}",
        "chain_id": chain_id,
        "from_role_id": from_role_id,
        "to_role_id": to_role_id,
        "deliverable_summary": deliverable_summary,
        "artifacts": list(artifacts or []),
        "status": status,
        "recorded_at": recorded_at,
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    payload["digest"] = f"sha256:{digest}"
    return payload


def dispatch_role_chain(
    body: dict[str, Any],
    *,
    store: Any | None = None,
    registry_path: Path | None = None,
    principal: Any | None = None,
) -> dict[str, Any]:
    """Resolve and dispatch a multi-role task chain without requiring upfront project_ids."""
    goal = str(body.get("goal") or "").strip()
    steps_raw = body.get("steps")
    if not goal:
        raise ValueError("goal is required")
    if not isinstance(steps_raw, list) or not steps_raw:
        raise ValueError("steps must be a non-empty list")

    chain_id = str(body.get("chain_id") or f"chain_{uuid.uuid4().hex[:12]}")
    resolved_steps: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []

    for index, raw_step in enumerate(steps_raw, start=1):
        if not isinstance(raw_step, dict):
            raise ValueError(f"step {index} must be an object")
        role_query = str(raw_step.get("role") or "").strip()
        step_goal = str(raw_step.get("goal") or goal).strip()
        res = resolve_role(role_query, registry_path=registry_path, principal=principal)
        if res["resolution"] != "resolved" or not res["role"]:
            unresolved.append(
                {
                    "step_index": index,
                    "role_query": role_query,
                    "resolution": res["resolution"],
                    "recovery_actions": res["recovery_actions"],
                }
            )
            continue
        role_meta = res["role"]
        resolved_steps.append(
            {
                "step_index": index,
                "role_query": role_query,
                "role_id": role_meta["role_id"],
                "employee_id": role_meta.get("employee_id"),
                "project_id": str(raw_step.get("project_id") or role_meta["default_project_id"]),
                "capability": str(raw_step.get("capability") or role_meta["default_capability"]),
                "goal": step_goal,
                "status": "pending",
            }
        )

    if unresolved:
        return {
            "protocol": ROLE_CHAIN_PROTOCOL,
            "chain_id": chain_id,
            "status": "resolution_failed",
            "goal": goal,
            "resolved_steps": resolved_steps,
            "unresolved_steps": unresolved,
            "handoff_receipts": [],
        }

    # Prepare planned handoff edges between consecutive roles in the chain.
    handoff_edges: list[dict[str, Any]] = []
    for idx in range(len(resolved_steps) - 1):
        handoff_edges.append(
            build_handoff_receipt(
                chain_id=chain_id,
                from_role_id=resolved_steps[idx]["role_id"],
                to_role_id=resolved_steps[idx + 1]["role_id"],
                deliverable_summary=resolved_steps[idx]["goal"],
                status="pending_handoff",
            )
        )

    dispatched_task = None
    first = resolved_steps[0]
    first["status"] = "dispatched"
    if store is not None:
        ir = CanonicalIR(
            goal=first["goal"],
            project_id=first["project_id"],
            capability=first["capability"],
            payload={
                "chain_id": chain_id,
                "step_index": first["step_index"],
                "role_id": first["role_id"],
                "next_role_id": resolved_steps[1]["role_id"] if len(resolved_steps) > 1 else None,
            },
            constraints=list(body.get("constraints") or []),
            context={"role_chain": resolved_steps},
        )
        dispatched_task = store.submit_ir(ir, idempotency_key=body.get("idempotency_key"))

    return {
        "protocol": ROLE_CHAIN_PROTOCOL,
        "chain_id": chain_id,
        "status": "dispatched",
        "goal": goal,
        "steps": resolved_steps,
        "handoff_receipts": handoff_edges,
        "initial_task": dispatched_task,
        "created_at": _utcnow_iso(),
    }
