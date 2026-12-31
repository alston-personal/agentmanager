"""Single bounded Completion Ledger wake tick through existing Chronos.

This runs the existing verified due-time transition, then (only for the exact
already-approved WoW #2134 WorkItem) projects an inspect-only Paw assignment.
Neither step grants execution, delivery, model, merge or deployment authority.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
import sys

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from work_completion import load, wake_due
from approved_wow_paw_handoff import WORK_ID, handoff


_PROJECT_RE = re.compile(r"\[([a-zA-Z0-9_.-]+)\]")
_AC_MARKERS = ("[AC:", "[驗收:", "| 驗收:", "驗收:", "驗收標準", "acceptance")
_NOTIFY_COOLDOWN_SECONDS = 24 * 3600


def _notify_blocked_triage_items(atlas_dir: Path, triaged_items: list[dict], now_iso: str) -> dict:
    """Proactively notify the owner via Telegram when items are BLOCKED_NEEDS_HUMAN_TRIAGE."""
    blocked = [item for item in triaged_items if item.get("status") == "BLOCKED_NEEDS_HUMAN_TRIAGE"]
    if not blocked:
        return {"notified": 0, "skipped": 0}

    state_path = atlas_dir / "triage_notify_state.json"
    state: dict[str, str] = {}
    if state_path.is_file():
        try:
            loaded = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                state = {str(k): str(v) for k, v in loaded.items()}
        except (OSError, json.JSONDecodeError):
            state = {}

    now_dt = datetime.fromisoformat(now_iso.replace("Z", "+00:00"))
    due_items: list[dict] = []
    for item in blocked:
        tid = str(item.get("triage_id") or "")
        last_iso = state.get(tid)
        if not last_iso:
            due_items.append(item)
            continue
        try:
            last_dt = datetime.fromisoformat(last_iso.replace("Z", "+00:00"))
            if (now_dt - last_dt).total_seconds() >= _NOTIFY_COOLDOWN_SECONDS:
                due_items.append(item)
        except ValueError:
            due_items.append(item)

    if not due_items:
        return {"notified": 0, "skipped": len(blocked)}

    lines = [
        f"🚨 AgentOS Blocked 任務待您決策 ({len(due_items)} 項)",
        "以下任務卡在 BLOCKED_NEEDS_HUMAN_TRIAGE，需要您補齊驗收標準、授權或決定封存：",
        "",
    ]
    for idx, item in enumerate(due_items[:8], 1):
        lines.append(f"{idx}. [{item.get('project_id', 'unknown')}] {item.get('title', '')[:120]}")
    if len(due_items) > 8:
        lines.append(f"...另計 {len(due_items) - 8} 項，詳見 agent-data/atlas/triage_queue.json")

    sent = False
    try:
        from atlas_daily_digest import send_telegram
        sent = bool(send_telegram("\n".join(lines)))
    except Exception:
        sent = False

    if sent:
        for item in due_items:
            state[str(item.get("triage_id") or "")] = now_iso
        tmp = state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(state_path)
        return {"notified": len(due_items), "skipped": len(blocked) - len(due_items)}
    return {"notified": 0, "skipped": len(blocked), "delivery": "skipped_or_failed"}


def _extract_project(item: str) -> str:
    match = _PROJECT_RE.search(item)
    return match.group(1) if match else "unknown"


def consume_atlas_attention_queue(root: Path, items: dict) -> dict:
    """Consume atlas/attention_queue.json so open loops never remain unowned orphans."""
    atlas_dir = root / "atlas"
    attention_path = atlas_dir / "attention_queue.json"
    if not attention_path.is_file():
        return {"status": "no_attention_queue", "orphan_count": 0, "needs_human_triage_count": 0, "ready_for_intake_count": 0}

    try:
        attention = json.loads(attention_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"status": "invalid_attention_queue", "orphan_count": 0, "needs_human_triage_count": 0, "ready_for_intake_count": 0}

    top_items = attention.get("top_attention_items") or []
    if not isinstance(top_items, list):
        top_items = []

    triage_path = atlas_dir / "triage_queue.json"
    existing_triage: dict[str, dict] = {}
    if triage_path.is_file():
        try:
            loaded = json.loads(triage_path.read_text(encoding="utf-8"))
            for entry in loaded.get("items") or []:
                if isinstance(entry, dict) and entry.get("triage_id"):
                    existing_triage[str(entry["triage_id"])] = entry
        except (OSError, json.JSONDecodeError):
            existing_triage = {}

    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    tracked_titles = {str(v.get("title") or "").strip() for v in items.values() if isinstance(v, dict)}
    triaged_items: list[dict] = []
    needs_human = 0
    ready_intake = 0

    for raw in top_items:
        text = str(raw or "").strip()
        if not text:
            continue
        triage_id = "atlas-" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
        project_id = _extract_project(text)
        if triage_id in items or text in tracked_titles:
            status = "IN_COMPLETION_LEDGER"
            reason = "already tracked in work-items.json"
        elif any(marker in text for marker in _AC_MARKERS) and project_id != "unknown":
            status = "READY_FOR_INTAKE"
            reason = "has explicit acceptance marker; awaiting authorized intake"
            ready_intake += 1
        else:
            status = "BLOCKED_NEEDS_HUMAN_TRIAGE"
            reason = "missing explicit acceptance criteria or project intake authorization"
            needs_human += 1

        prev = existing_triage.get(triage_id) or {}
        triaged_items.append({
            "triage_id": triage_id,
            "project_id": project_id,
            "title": text[:240],
            "status": status,
            "reason": reason,
            "first_seen_at": prev.get("first_seen_at") or now_iso,
            "updated_at": now_iso,
        })

    triage_payload = {
        "schema": "agentos.atlas-triage/v1",
        "cycle": attention.get("cycle"),
        "open_loop_count": attention.get("open_loop_count", len(triaged_items)),
        "orphan_count": 0,
        "needs_human_triage_count": needs_human,
        "ready_for_intake_count": ready_intake,
        "updated_at": now_iso,
        "items": triaged_items,
    }
    tmp = triage_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(triage_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(triage_path)
    notify_summary = _notify_blocked_triage_items(atlas_dir, triaged_items, now_iso)
    return {
        "status": "triaged",
        "cycle": attention.get("cycle"),
        "orphan_count": 0,
        "needs_human_triage_count": needs_human,
        "ready_for_intake_count": ready_intake,
        "blocked_notify": notify_summary,
    }


def tick(data_root: Path, *, at: datetime | None = None) -> dict:
    root = data_root.expanduser().resolve()
    state = root / "governance" / "work-items.json"
    if not state.is_file():
        raise FileNotFoundError("completion_ledger_missing")
    lock_path = root / "governance" / "completion-watchdog-tick.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"schema": "agentos.completion-watchdog-tick/v1",
                    "status": "already_running", "credential_exposed": False}
        awakened = wake_due(state, actor="role://completion.watchdog", at=at)
        items = load(state).get("items") or {}
        if WORK_ID not in items:
            result = {"status": "no_approved_wow_work"}
        else:
            # Handoff itself checks the exact source, role, scope and authority.
            result = handoff(completion_state=state,
                             runtime_root=root / "employee-runtime")
        atlas_triage = consume_atlas_attention_queue(root, items)
        return {
            "schema": "agentos.completion-watchdog-tick/v1",
            "status": "completed",
            "awakened_wow": WORK_ID in awakened,
            "paw_projection": result.get("status", "not_registered"),
            "paw_registered": result.get("assignment_registered") is True,
            "atlas_triage": atlas_triage,
            "credential_exposed": False,
        }


def main() -> int:
    root = Path(os.environ.get("AGENT_DATA_ROOT") or "/home/ubuntu/agent-data")
    if not root.is_absolute():
        raise SystemExit("agent_data_root_must_be_absolute")
    print(json.dumps(tick(root), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
