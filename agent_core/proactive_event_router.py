"""Unified proactive event normalization, cooldown deduplication, and tiered routing.

Implements Scheme B (Phase 1): bridges existing AgentOS guards/detectors to
governed actions (Tier 1 idempotent remediation, Tier 2 role/Atlas inbox dispatch,
Tier 3 human escalation with recommended action) without creating a parallel
unbounded daemon.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

EVENT_SCHEMA_VERSION = "agentos.proactive-event/v1"
RECEIPT_SCHEMA_VERSION = "agentos.proactive-routing-receipt/v1"
DEFAULT_COOLDOWN_SECONDS = 6 * 3600  # 6 hours anti-spam window

TIER3_EVENT_TYPES = frozenset(
    {
        "ir_selector_stale",
        "deploy_parity_drift",
        "protected_branch_violation",
        "security_boundary_breach",
    }
)
TIER2_EVENT_TYPES = frozenset(
    {
        "unmerged_branch_stale",
        "wiring_drift",
        "service_degraded",
        "guard_execution_error",
    }
)


def _utc_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def _iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _default_data_root() -> Path:
    return Path(os.environ.get("AGENT_DATA_ROOT", "/home/ubuntu/agent-data"))


@dataclass(slots=True)
class ProactiveEvent:
    source_guard: str
    event_type: str
    severity: str  # info | warn | critical
    dedupe_key: str
    summary: str
    recommended_action: str
    evidence_ref: str = ""
    target_role: str = "system.atlas"
    detected_at: str = ""
    event_id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.severity not in {"info", "warn", "critical"}:
            raise ValueError(f"Unsupported severity: {self.severity}")
        if not self.detected_at:
            self.detected_at = _iso_utc(_utc_now())
        if not self.event_id:
            digest = hashlib.sha256(
                f"{self.source_guard}:{self.event_type}:{self.dedupe_key}:{self.detected_at}".encode("utf-8")
            ).hexdigest()[:12]
            ts_compact = self.detected_at.replace("-", "").replace(":", "")
            self.event_id = f"pevt-{ts_compact}-{digest}"

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["schema"] = EVENT_SCHEMA_VERSION
        return payload


def classify_tier(event: ProactiveEvent) -> str:
    """Classify an event into governed autonomy tiers."""
    if event.severity == "critical" or event.event_type in TIER3_EVENT_TYPES:
        return "tier3_human_escalation"
    if event.severity == "warn" or event.event_type in TIER2_EVENT_TYPES:
        return "tier2_role_dispatch"
    return "tier1_auto_remediate"


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


class ProactiveEventRouter:
    """Routes proactive guard events with anti-spam cooldown and Append-Only inbox persistence."""

    def __init__(
        self,
        *,
        data_root: str | Path | None = None,
        cooldown_seconds: int = DEFAULT_COOLDOWN_SECONDS,
        tier1_handlers: dict[str, Callable[[ProactiveEvent], dict[str, Any]]] | None = None,
    ) -> None:
        self.data_root = Path(data_root) if data_root is not None else _default_data_root()
        self.cooldown_seconds = max(0, int(cooldown_seconds))
        self.tier1_handlers = dict(tier1_handlers or {})
        self.ledger_path = self.data_root / "runtime" / "proactive_event_ledger.json"
        self.atlas_inbox_dir = self.data_root / "personas" / "system-atlas" / "inbox"

    def _load_ledger(self) -> dict[str, Any]:
        if not self.ledger_path.is_file():
            return {"schema": "agentos.proactive-event-ledger/v1", "entries": {}}
        try:
            data = json.loads(self.ledger_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("entries"), dict):
                return data
        except Exception:
            pass
        return {"schema": "agentos.proactive-event-ledger/v1", "entries": {}}

    def _is_in_cooldown(self, ledger: dict[str, Any], dedupe_key: str, now_dt: datetime) -> bool:
        entry = ledger.get("entries", {}).get(dedupe_key)
        if not isinstance(entry, dict):
            return False
        last_seen_raw = str(entry.get("last_routed_at") or "").strip()
        if not last_seen_raw:
            return False
        try:
            last_dt = datetime.fromisoformat(last_seen_raw.replace("Z", "+00:00"))
        except ValueError:
            return False
        elapsed = (now_dt - last_dt).total_seconds()
        return elapsed < self.cooldown_seconds

    def _write_atlas_inbox_card(self, event: ProactiveEvent, tier: str) -> str:
        self.atlas_inbox_dir.mkdir(parents=True, exist_ok=True)
        card_path = self.atlas_inbox_dir / f"{event.event_id}.json"
        card = {
            "schema": "agentos.atlas-inbox-event/v1",
            "event_id": event.event_id,
            "tier": tier,
            "requires_human_decision": tier == "tier3_human_escalation",
            "source_guard": event.source_guard,
            "event_type": event.event_type,
            "severity": event.severity,
            "dedupe_key": event.dedupe_key,
            "target_role": event.target_role,
            "summary": event.summary,
            "recommended_action": event.recommended_action,
            "evidence_ref": event.evidence_ref,
            "detected_at": event.detected_at,
            "metadata": event.metadata,
        }
        _atomic_write_json(card_path, card)
        return str(card_path)

    def route(
        self,
        events: list[ProactiveEvent],
        *,
        dry_run: bool = False,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        now_dt = _utc_now(now)
        now_iso = _iso_utc(now_dt)
        ledger = self._load_ledger()
        entries = ledger.setdefault("entries", {})
        decisions: list[dict[str, Any]] = []
        counts = {
            "total": len(events),
            "routed": 0,
            "suppressed_cooldown": 0,
            "tier1_auto_remediate": 0,
            "tier2_role_dispatch": 0,
            "tier3_human_escalation": 0,
            "errors": 0,
        }

        for event in events:
            tier = classify_tier(event)
            if self._is_in_cooldown(ledger, event.dedupe_key, now_dt):
                counts["suppressed_cooldown"] += 1
                decisions.append(
                    {
                        "event_id": event.event_id,
                        "dedupe_key": event.dedupe_key,
                        "tier": tier,
                        "action": "suppressed_cooldown",
                        "dry_run": dry_run,
                    }
                )
                continue

            outcome: dict[str, Any] = {
                "event_id": event.event_id,
                "dedupe_key": event.dedupe_key,
                "source_guard": event.source_guard,
                "event_type": event.event_type,
                "severity": event.severity,
                "tier": tier,
                "target_role": event.target_role,
                "recommended_action": event.recommended_action,
                "dry_run": dry_run,
            }

            try:
                if tier == "tier1_auto_remediate":
                    handler = self.tier1_handlers.get(event.event_type)
                    if dry_run:
                        outcome["action"] = "would_auto_remediate" if handler else "would_record_info"
                    elif handler is not None:
                        outcome["remediation_result"] = handler(event)
                        outcome["action"] = "auto_remediated"
                    else:
                        outcome["action"] = "recorded_no_handler"
                elif tier == "tier2_role_dispatch":
                    if dry_run:
                        outcome["action"] = "would_dispatch_to_atlas_inbox"
                    else:
                        outcome["inbox_card_path"] = self._write_atlas_inbox_card(event, tier)
                        outcome["action"] = "dispatched_to_atlas_inbox"
                else:
                    if dry_run:
                        outcome["action"] = "would_escalate_to_human"
                    else:
                        outcome["inbox_card_path"] = self._write_atlas_inbox_card(event, tier)
                        outcome["action"] = "escalated_to_human_inbox"

                counts["routed"] += 1
                counts[tier] += 1
                if not dry_run:
                    entries[event.dedupe_key] = {
                        "last_routed_at": now_iso,
                        "last_event_id": event.event_id,
                        "tier": tier,
                        "source_guard": event.source_guard,
                    }
            except Exception as exc:
                counts["errors"] += 1
                outcome["action"] = "routing_error"
                outcome["error"] = f"{type(exc).__name__}: {exc}"

            decisions.append(outcome)

        if not dry_run and counts["routed"] > 0:
            ledger["updated_at"] = now_iso
            _atomic_write_json(self.ledger_path, ledger)

        return {
            "schema": RECEIPT_SCHEMA_VERSION,
            "generated_at": now_iso,
            "dry_run": dry_run,
            "counts": counts,
            "decisions": decisions,
        }
