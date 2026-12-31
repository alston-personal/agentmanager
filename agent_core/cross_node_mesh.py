"""Cross-Node Knowledge Mesh Hub Snapshot Store (Phase 1: PLCA L1/L2/L3).

Provides:
- Fixed L1 Distilled IR schema validation & fail-closed secret/raw-L0 guards
- Hub snapshot storage under ``$AGENT_DATA_ROOT/cross-node-mesh``
- Version & content-hash deduplication with idempotent Callback Receipts
- Offline-capable Hub L1/L2/L3 snapshot queries with ``[Node | Date | Layer]`` tags
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

L1_SCHEMA_VERSION = "agentos.mesh.l1-ir/v1"
L2_SCHEMA_VERSION = "agentos.mesh.l2-delta/v1"
L3_SCHEMA_VERSION = "agentos.mesh.l3-catalog/v1"
RECEIPT_SCHEMA_VERSION = "agentos.mesh.receipt/v1"
NODE_QUERY_CONTRACT_VERSION = "agentos.mesh.node-query/v1"
MESH_QUERY_RESULT_VERSION = "agentos.mesh.query-result/v1"
MESH_EVENT_SCHEMA_VERSION = "agentos.mesh.event/v1"
MESH_PREINVOCATION_HINT_VERSION = "agentos.mesh.preinvocation-hint/v1"
ALLOWED_MESH_EVENT_TYPES = frozenset({"mesh.ir.updated", "mesh.delta.updated", "mesh.catalog.updated"})
MAX_RAW_SLICE_LINES = 200

L1_REQUIRED_FIELDS = (
    "ir_id",
    "node_id",
    "conv_id",
    "project",
    "updated_at",
    "summary",
    "decisions",
    "lessons",
    "todos",
    "related_files",
)

L1_ALLOWED_FIELDS = set(L1_REQUIRED_FIELDS) | {"schema_version", "event_id", "sanitized"}
L1_LIST_FIELDS = ("decisions", "lessons", "todos", "related_files")
FORBIDDEN_RAW_KEYS = frozenset({"raw_transcript", "l0_raw", "raw_messages", "raw_dialog"})

_SECRET_PATTERNS = (
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]{20,}"),
)

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9._:@/-]{1,160}$")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_filename(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    if not cleaned or cleaned in (".", ".."):
        raise ValueError(f"invalid identifier: {value!r}")
    return cleaned[:160]


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp_path, path)


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _check_no_secrets_or_raw_l0(obj: Any, *, field_path: str = "payload") -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key).lower() in FORBIDDEN_RAW_KEYS:
                raise ValueError(f"forbidden L0 raw field in mesh payload: {key}")
            _check_no_secrets_or_raw_l0(value, field_path=f"{field_path}.{key}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _check_no_secrets_or_raw_l0(item, field_path=f"{field_path}[{idx}]")
    elif isinstance(obj, str):
        for pattern in _SECRET_PATTERNS:
            if pattern.search(obj):
                raise ValueError(f"unsanitized credential pattern detected in {field_path}")


def _canonical_hash(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def validate_l1_ir(payload: dict[str, Any], *, expected_node_id: str | None = None) -> dict[str, Any]:
    """Validate and normalize an L1 Distilled IR payload against the fixed schema."""
    if not isinstance(payload, dict):
        raise ValueError("L1 IR payload must be a JSON object")
    _check_no_secrets_or_raw_l0(payload)

    unknown = set(payload.keys()) - L1_ALLOWED_FIELDS
    if unknown:
        raise ValueError(f"unexpected L1 IR fields: {sorted(unknown)}")

    missing = [field for field in L1_REQUIRED_FIELDS if field not in payload]
    if missing:
        raise ValueError(f"missing required L1 IR fields: {missing}")

    schema_version = str(payload.get("schema_version") or L1_SCHEMA_VERSION)
    if schema_version != L1_SCHEMA_VERSION:
        raise ValueError(f"unsupported L1 IR schema_version: {schema_version}")

    normalized: dict[str, Any] = {"schema_version": L1_SCHEMA_VERSION}
    for str_field in ("ir_id", "node_id", "conv_id", "project", "updated_at", "summary"):
        value = payload.get(str_field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"L1 IR field {str_field!r} must be a non-empty string")
        normalized[str_field] = value.strip()

    if len(normalized["summary"]) > 8192:
        raise ValueError("L1 IR summary exceeds 8192 characters (raw L0 dump is forbidden)")

    for id_field in ("ir_id", "node_id", "conv_id"):
        if not _SAFE_ID_RE.match(normalized[id_field]):
            raise ValueError(f"L1 IR field {id_field!r} contains invalid characters")

    if expected_node_id and normalized["node_id"] != expected_node_id:
        raise PermissionError(
            f"node_id mismatch: authenticated as {expected_node_id!r}, payload claims {normalized['node_id']!r}"
        )

    for list_field in L1_LIST_FIELDS:
        items = payload.get(list_field)
        if not isinstance(items, list):
            raise ValueError(f"L1 IR field {list_field!r} must be a list of strings")
        cleaned_items: list[str] = []
        for idx, item in enumerate(items):
            if not isinstance(item, str) or not item.strip():
                raise ValueError(f"L1 IR field {list_field}[{idx}] must be a non-empty string")
            cleaned_items.append(item.strip())
        normalized[list_field] = cleaned_items

    if "sanitized" in payload:
        if not isinstance(payload["sanitized"], bool):
            raise ValueError("L1 IR field 'sanitized' must be a boolean")
        normalized["sanitized"] = payload["sanitized"]
    else:
        normalized["sanitized"] = True

    if "event_id" in payload and payload["event_id"] is not None:
        event_id = str(payload["event_id"]).strip()
        if not event_id or not _SAFE_ID_RE.match(event_id):
            raise ValueError("invalid event_id")
        normalized["event_id"] = event_id

    return normalized


class CrossNodeMeshStore:
    """Hub-side snapshot store for PLCA L1/L2/L3 cross-node knowledge mesh."""

    def __init__(self, data_root: Path | str) -> None:
        self.root = Path(data_root) / "cross-node-mesh"
        self.l1_dir = self.root / "l1"
        self.l2_dir = self.root / "l2"
        self.l3_dir = self.root / "l3"
        self.receipts_dir = self.root / "receipts"
        self.l1_index_path = self.root / "l1_index.json"
        self.events_path = self.root / "events.jsonl"

    def _record_receipt(
        self,
        *,
        event_id: str,
        node_id: str,
        layer: str,
        status: str,
        content_hash: str,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        receipt = {
            "schema_version": RECEIPT_SCHEMA_VERSION,
            "event_id": event_id,
            "node_id": node_id,
            "layer": layer,
            "status": status,
            "content_hash": content_hash,
            "received_at": _utc_now_iso(),
        }
        if extra:
            receipt.update(extra)
        _atomic_write_json(self.receipts_dir / f"{_safe_filename(event_id)}.json", receipt)
        return receipt

    def get_receipt(self, event_id: str) -> dict[str, Any] | None:
        path = self.receipts_dir / f"{_safe_filename(event_id)}.json"
        if not path.exists():
            return None
        return _read_json(path, None)

    def ingest_l1(self, payload: dict[str, Any], *, authenticated_node_id: str) -> dict[str, Any]:
        """Ingest an L1 Distilled IR with version/hash deduplication and callback receipt."""
        event_id = str(payload.get("event_id") or "").strip()
        if not event_id:
            raise ValueError("event_id is required for cross-node L1 push")

        normalized = validate_l1_ir(payload, expected_node_id=authenticated_node_id)
        hash_material = {k: v for k, v in normalized.items() if k != "event_id"}
        content_hash = _canonical_hash(hash_material)

        node_id = normalized["node_id"]
        ir_id = normalized["ir_id"]
        key = f"{node_id}::{ir_id}"

        index = _read_json(self.l1_index_path, {})
        existing = index.get(key)
        now = _utc_now_iso()

        if existing and existing.get("content_hash") == content_hash:
            return self._record_receipt(
                event_id=event_id,
                node_id=node_id,
                layer="L1",
                status="deduplicated",
                content_hash=content_hash,
                extra={"ir_id": ir_id, "project": normalized["project"], "version": existing.get("version", 1)},
            )

        version = int(existing.get("version", 0)) + 1 if existing else 1
        stored_record = {
            **normalized,
            "content_hash": content_hash,
            "version": version,
            "hub_received_at": now,
        }
        l1_path = self.l1_dir / _safe_filename(node_id) / f"{_safe_filename(ir_id)}.json"
        _atomic_write_json(l1_path, stored_record)

        index[key] = {
            "node_id": node_id,
            "ir_id": ir_id,
            "conv_id": normalized["conv_id"],
            "project": normalized["project"],
            "updated_at": normalized["updated_at"],
            "hub_received_at": now,
            "content_hash": content_hash,
            "version": version,
            "path": str(l1_path.relative_to(self.root)),
        }
        _atomic_write_json(self.l1_index_path, index)

        self.emit_event(
            event_type="mesh.ir.updated",
            node_id=node_id,
            project=normalized["project"],
            ir_id=ir_id,
            summary=normalized["summary"][:200],
            version=version,
            source_event_id=event_id,
        )

        return self._record_receipt(
            event_id=event_id,
            node_id=node_id,
            layer="L1",
            status="accepted",
            content_hash=content_hash,
            extra={"ir_id": ir_id, "project": normalized["project"], "version": version},
        )

    def ingest_l2_delta(self, payload: dict[str, Any], *, authenticated_node_id: str) -> dict[str, Any]:
        """Ingest L2 lightweight index delta entries for offline search fallback."""
        if not isinstance(payload, dict):
            raise ValueError("L2 delta payload must be a JSON object")
        _check_no_secrets_or_raw_l0(payload)

        event_id = str(payload.get("event_id") or "").strip()
        if not event_id or not _SAFE_ID_RE.match(event_id):
            raise ValueError("valid event_id is required for cross-node L2 push")

        node_id = str(payload.get("node_id") or authenticated_node_id).strip()
        if node_id != authenticated_node_id:
            raise PermissionError(f"node_id mismatch: {node_id!r} != {authenticated_node_id!r}")

        entries = payload.get("entries")
        if not isinstance(entries, list):
            raise ValueError("L2 delta 'entries' must be a list")

        updated_at = str(payload.get("updated_at") or _utc_now_iso()).strip()
        l2_path = self.l2_dir / f"{_safe_filename(node_id)}.json"
        existing_doc = _read_json(l2_path, {"node_id": node_id, "entries": {}, "last_sync_at": None})
        entry_map: dict[str, dict[str, Any]] = dict(existing_doc.get("entries") or {})

        accepted_count = 0
        dedup_count = 0
        for idx, raw_entry in enumerate(entries):
            if not isinstance(raw_entry, dict):
                raise ValueError(f"L2 entry[{idx}] must be an object")
            ir_id = str(raw_entry.get("ir_id") or "").strip()
            project = str(raw_entry.get("project") or "").strip()
            snippet = str(raw_entry.get("summary_snippet") or raw_entry.get("summary") or "").strip()
            if not ir_id or not project or not snippet:
                raise ValueError(f"L2 entry[{idx}] requires ir_id, project, and summary_snippet")
            keywords = raw_entry.get("keywords") or []
            if not isinstance(keywords, list):
                raise ValueError(f"L2 entry[{idx}].keywords must be a list")
            cleaned = {
                "ir_id": ir_id,
                "conv_id": str(raw_entry.get("conv_id") or "").strip(),
                "project": project,
                "summary_snippet": snippet[:1024],
                "keywords": [str(k).strip() for k in keywords if str(k).strip()],
                "updated_at": str(raw_entry.get("updated_at") or updated_at).strip(),
            }
            entry_hash = _canonical_hash(cleaned)
            prev = entry_map.get(ir_id)
            if prev and prev.get("content_hash") == entry_hash:
                dedup_count += 1
                continue
            entry_map[ir_id] = {**cleaned, "content_hash": entry_hash}
            accepted_count += 1

        now = _utc_now_iso()
        new_doc = {
            "schema_version": L2_SCHEMA_VERSION,
            "node_id": node_id,
            "updated_at": updated_at,
            "last_sync_at": now,
            "entries": entry_map,
        }
        _atomic_write_json(l2_path, new_doc)

        content_hash = _canonical_hash({"node_id": node_id, "entries": entries})
        status = "deduplicated" if accepted_count == 0 and dedup_count > 0 else "accepted"
        return self._record_receipt(
            event_id=event_id,
            node_id=node_id,
            layer="L2",
            status=status,
            content_hash=content_hash,
            extra={"accepted_entries": accepted_count, "deduplicated_entries": dedup_count},
        )

    def ingest_l3_catalog(self, payload: dict[str, Any], *, authenticated_node_id: str) -> dict[str, Any]:
        """Ingest an Edge Node's L3 project catalog snapshot."""
        if not isinstance(payload, dict):
            raise ValueError("L3 catalog payload must be a JSON object")
        _check_no_secrets_or_raw_l0(payload)

        event_id = str(payload.get("event_id") or "").strip()
        if not event_id or not _SAFE_ID_RE.match(event_id):
            raise ValueError("valid event_id is required for cross-node L3 push")

        node_id = str(payload.get("node_id") or authenticated_node_id).strip()
        if node_id != authenticated_node_id:
            raise PermissionError(f"node_id mismatch: {node_id!r} != {authenticated_node_id!r}")

        projects = payload.get("projects")
        if not isinstance(projects, list):
            raise ValueError("L3 catalog 'projects' must be a list")

        normalized_projects: list[dict[str, Any]] = []
        for idx, item in enumerate(projects):
            if not isinstance(item, dict) or not str(item.get("project") or "").strip():
                raise ValueError(f"L3 projects[{idx}] must be an object with non-empty 'project'")
            normalized_projects.append(
                {
                    "project": str(item["project"]).strip(),
                    "ir_count": int(item.get("ir_count") or 0),
                    "latest_ir_id": str(item.get("latest_ir_id") or "").strip(),
                    "latest_updated_at": str(item.get("latest_updated_at") or "").strip(),
                    "topics": [str(t).strip() for t in (item.get("topics") or []) if str(t).strip()],
                }
            )

        updated_at = str(payload.get("updated_at") or _utc_now_iso()).strip()
        content_hash = _canonical_hash({"node_id": node_id, "projects": normalized_projects})
        l3_path = self.l3_dir / f"{_safe_filename(node_id)}.json"
        existing = _read_json(l3_path, None)
        now = _utc_now_iso()

        if existing and existing.get("content_hash") == content_hash:
            existing["last_sync_at"] = now
            _atomic_write_json(l3_path, existing)
            return self._record_receipt(
                event_id=event_id,
                node_id=node_id,
                layer="L3",
                status="deduplicated",
                content_hash=content_hash,
                extra={"project_count": len(normalized_projects)},
            )

        doc = {
            "schema_version": L3_SCHEMA_VERSION,
            "node_id": node_id,
            "updated_at": updated_at,
            "last_sync_at": now,
            "content_hash": content_hash,
            "projects": normalized_projects,
        }
        _atomic_write_json(l3_path, doc)
        return self._record_receipt(
            event_id=event_id,
            node_id=node_id,
            layer="L3",
            status="accepted",
            content_hash=content_hash,
            extra={"project_count": len(normalized_projects)},
        )

    def query_l3_catalog(self, *, project: str | None = None, node_id: str | None = None) -> dict[str, Any]:
        """Return global L3 catalog merged across all synced nodes."""
        nodes: list[dict[str, Any]] = []
        if self.l3_dir.exists():
            for path in sorted(self.l3_dir.glob("*.json")):
                doc = _read_json(path, {})
                if not doc:
                    continue
                if node_id and doc.get("node_id") != node_id:
                    continue
                projects = list(doc.get("projects") or [])
                if project:
                    projects = [p for p in projects if p.get("project") == project]
                    if not projects:
                        continue
                nodes.append(
                    {
                        "node_id": doc.get("node_id"),
                        "updated_at": doc.get("updated_at"),
                        "last_sync_at": doc.get("last_sync_at"),
                        "projects": projects,
                    }
                )
        return {
            "schema_version": L3_SCHEMA_VERSION,
            "node_count": len(nodes),
            "nodes": nodes,
        }

    def query_l1_snapshots(
        self,
        *,
        project: str | None = None,
        node_id: str | None = None,
        ir_id: str | None = None,
        conv_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Query Hub L1 snapshots (offline-capable) with [Node | Date | Layer] source tags."""
        index = _read_json(self.l1_index_path, {})
        results: list[dict[str, Any]] = []
        for meta in index.values():
            if project and meta.get("project") != project:
                continue
            if node_id and meta.get("node_id") != node_id:
                continue
            if ir_id and meta.get("ir_id") != ir_id:
                continue
            if conv_id and meta.get("conv_id") != conv_id:
                continue
            record_path = self.root / str(meta.get("path") or "")
            if not record_path.exists():
                continue
            record = _read_json(record_path, {})
            date_label = str(record.get("updated_at") or "")[:10]
            results.append(
                {
                    **record,
                    "source_tag": f"[{record.get('node_id')} | {date_label} | L1-Hub-Snapshot]",
                    "last_sync_at": record.get("hub_received_at"),
                }
            )
        results.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
        return results

    def query_l2_snapshots(
        self,
        *,
        query: str = "",
        project: str | None = None,
        node_id: str | None = None,
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        """Search Hub L2 index snapshots (offline-capable) with [Node | Date | Layer] source tags."""
        terms = [t.lower() for t in query.split() if t.strip()]
        hits: list[tuple[int, str, dict[str, Any]]] = []
        if not self.l2_dir.exists():
            return []
        for path in sorted(self.l2_dir.glob("*.json")):
            doc = _read_json(path, {})
            doc_node = str(doc.get("node_id") or "")
            if node_id and doc_node != node_id:
                continue
            last_sync_at = doc.get("last_sync_at")
            for entry in (doc.get("entries") or {}).values():
                if project and entry.get("project") != project:
                    continue
                haystack = " ".join(
                    [
                        str(entry.get("project") or ""),
                        str(entry.get("summary_snippet") or ""),
                        " ".join(entry.get("keywords") or []),
                    ]
                ).lower()
                if terms:
                    score = sum(1 for term in terms if term in haystack)
                    if score == 0:
                        continue
                else:
                    score = 1
                date_label = str(entry.get("updated_at") or "")[:10]
                hits.append(
                    (
                        score,
                        str(entry.get("updated_at") or ""),
                        {
                            **entry,
                            "node_id": doc_node,
                            "source_tag": f"[{doc_node} | {date_label} | L2-Hub-Snapshot]",
                            "last_sync_at": last_sync_at,
                        },
                    )
                )
        hits.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [item[2] for item in hits[: max(1, min(top_k, 100))]]

    def query_mesh(
        self,
        *,
        query: str = "",
        project: str | None = None,
        node_id: str | None = None,
        mode: str = "search",
        ir_id: str | None = None,
        conv_id: str | None = None,
        start_line: int | None = None,
        end_line: int | None = None,
        time_range: str | None = None,
        top_k: int = 10,
        online_nodes: set[str] | None = None,
        live_fetcher: Callable[[str, str, dict[str, Any]], dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Orchestrate L3 catalog lookup -> online node fan-out -> dedup -> offline hub snapshot fallback."""
        valid_modes = ("search", "get_ir", "raw_slice", "catalog")
        if mode not in valid_modes:
            raise ValueError(f"unsupported mesh query mode: {mode!r} (expected one of {valid_modes})")

        catalog = self.query_l3_catalog(project=project, node_id=node_id)
        if mode == "catalog":
            return {
                "schema_version": MESH_QUERY_RESULT_VERSION,
                "mode": "catalog",
                "catalog": catalog,
                "items": catalog["nodes"],
                "degraded_nodes": [],
            }

        target_nodes: list[str] = [str(n["node_id"]) for n in catalog["nodes"] if n.get("node_id")]
        if node_id and node_id not in target_nodes:
            target_nodes.append(node_id)
        if not target_nodes and mode in ("search", "get_ir"):
            # Fallback to any node present in L1/L2 snapshots even if L3 catalog hasn't been pushed yet
            if self.l2_dir.exists():
                for p in sorted(self.l2_dir.glob("*.json")):
                    n = str(_read_json(p, {}).get("node_id") or "")
                    if n and n not in target_nodes:
                        target_nodes.append(n)
            for meta in _read_json(self.l1_index_path, {}).values():
                n = str(meta.get("node_id") or "")
                if n and n not in target_nodes:
                    target_nodes.append(n)

        online_set = set(online_nodes or set())
        merged: list[dict[str, Any]] = []
        seen_keys: set[tuple[str, str]] = set()
        degraded_nodes: list[dict[str, Any]] = []
        live_nodes: list[str] = []

        if mode == "raw_slice":
            if not node_id:
                raise ValueError("node_id is required for raw_slice mode")
            req_payload = build_node_query_request(
                "node.get_raw_slice",
                conv_id=conv_id,
                start_line=start_line,
                end_line=end_line,
            )
            if node_id in online_set and live_fetcher is not None:
                live_resp = live_fetcher(node_id, "node.get_raw_slice", req_payload)
                _check_no_secrets_or_raw_l0(
                    {k: v for k, v in live_resp.items() if k not in ("lines", "content")},
                    field_path="raw_slice",
                )
                for pattern in _SECRET_PATTERNS:
                    if pattern.search(str(live_resp.get("content") or "")):
                        raise ValueError("unsanitized credential detected in L0 raw slice")
                date_label = str(live_resp.get("updated_at") or _utc_now_iso())[:10]
                return {
                    "schema_version": MESH_QUERY_RESULT_VERSION,
                    "mode": "raw_slice",
                    "live_nodes": [node_id],
                    "degraded_nodes": [],
                    "items": [
                        {
                            **live_resp,
                            "node_id": node_id,
                            "source_tag": f"[{node_id} | {date_label} | L0-Raw-Slice]",
                            "degraded": False,
                        }
                    ],
                }
            return {
                "schema_version": MESH_QUERY_RESULT_VERSION,
                "mode": "raw_slice",
                "live_nodes": [],
                "degraded_nodes": [{"node_id": node_id, "reason": "node_offline_raw_unavailable"}],
                "items": [],
            }

        for target in target_nodes:
            used_live = False
            if target in online_set and live_fetcher is not None:
                try:
                    if mode == "search":
                        req_payload = build_node_query_request(
                            "node.search",
                            query=query,
                            project=project,
                            time_range=time_range,
                            top_k=top_k,
                        )
                        resp = live_fetcher(target, "node.search", req_payload)
                        for item in resp.get("items") or []:
                            item_ir = str(item.get("ir_id") or "")
                            dedup_key = (target, item_ir)
                            if item_ir and dedup_key in seen_keys:
                                continue
                            if item_ir:
                                seen_keys.add(dedup_key)
                            date_label = str(item.get("updated_at") or "")[:10]
                            merged.append(
                                {
                                    **item,
                                    "node_id": target,
                                    "source_tag": f"[{target} | {date_label} | L2-Live]",
                                    "degraded": False,
                                }
                            )
                    elif mode == "get_ir":
                        req_payload = build_node_query_request(
                            "node.get_ir",
                            ir_id=ir_id,
                            conv_id=conv_id,
                        )
                        resp = live_fetcher(target, "node.get_ir", req_payload)
                        ir_doc = resp.get("ir")
                        if isinstance(ir_doc, dict):
                            item_ir = str(ir_doc.get("ir_id") or "")
                            dedup_key = (target, item_ir)
                            if not item_ir or dedup_key not in seen_keys:
                                if item_ir:
                                    seen_keys.add(dedup_key)
                                date_label = str(ir_doc.get("updated_at") or "")[:10]
                                merged.append(
                                    {
                                        **ir_doc,
                                        "node_id": target,
                                        "source_tag": f"[{target} | {date_label} | L1-Live]",
                                        "degraded": False,
                                    }
                                )
                    used_live = True
                    live_nodes.append(target)
                except Exception:
                    used_live = False

            if not used_live:
                # Offline or live-fetch failed -> degrade to Hub L1/L2 snapshot
                if mode == "search":
                    snaps = self.query_l2_snapshots(query=query, project=project, node_id=target, top_k=top_k)
                else:
                    snaps = self.query_l1_snapshots(project=project, node_id=target, ir_id=ir_id, conv_id=conv_id)
                last_sync_at = snaps[0].get("last_sync_at") if snaps else None
                degraded_nodes.append(
                    {
                        "node_id": target,
                        "reason": "offline_hub_snapshot_fallback",
                        "last_sync_at": last_sync_at,
                    }
                )
                for snap in snaps:
                    item_ir = str(snap.get("ir_id") or "")
                    dedup_key = (target, item_ir)
                    if item_ir and dedup_key in seen_keys:
                        continue
                    if item_ir:
                        seen_keys.add(dedup_key)
                    merged.append({**snap, "degraded": True})

        merged.sort(key=lambda item: str(item.get("updated_at") or ""), reverse=True)
        return {
            "schema_version": MESH_QUERY_RESULT_VERSION,
            "mode": mode,
            "query": query,
            "project": project,
            "live_nodes": live_nodes,
            "degraded_nodes": degraded_nodes,
            "count": len(merged[: max(1, min(top_k, 100))]),
            "items": merged[: max(1, min(top_k, 100))],
        }

    def emit_event(
        self,
        *,
        event_type: str,
        node_id: str,
        project: str | None = None,
        ir_id: str | None = None,
        summary: str = "",
        version: int | None = None,
        source_event_id: str | None = None,
    ) -> dict[str, Any]:
        """Append a sanitized cross-node mesh event to the Hub Event Bus log."""
        clean_type = str(event_type or "").strip()
        if clean_type not in ALLOWED_MESH_EVENT_TYPES:
            raise ValueError(f"unsupported mesh event_type: {clean_type!r}")
        clean_node = str(node_id or "").strip()
        if not clean_node or not _SAFE_ID_RE.match(clean_node):
            raise ValueError(f"invalid node_id for mesh event: {clean_node!r}")
        emitted_at = _utc_now_iso()
        record: dict[str, Any] = {
            "schema_version": MESH_EVENT_SCHEMA_VERSION,
            "event_type": clean_type,
            "node_id": clean_node,
            "project": str(project or "").strip() or None,
            "ir_id": str(ir_id or "").strip() or None,
            "summary": str(summary or "").strip()[:200],
            "version": int(version) if version is not None else None,
            "source_event_id": str(source_event_id or "").strip() or None,
            "emitted_at": emitted_at,
        }
        _check_no_secrets_or_raw_l0(record)
        digest = _canonical_hash(record)[:16]
        record["event_id"] = f"evt_{digest}"

        self.events_path.parent.mkdir(parents=True, exist_ok=True)
        with self.events_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        return record

    def list_events(
        self,
        *,
        project: str | None = None,
        exclude_node_id: str | None = None,
        since: str | None = None,
        event_type: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        """List recent cross-node mesh events (newest first) with optional filters."""
        capped_limit = max(1, min(int(limit or 20), 100))
        events: list[dict[str, Any]] = []
        if self.events_path.is_file():
            for raw in self.events_path.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(ev, dict):
                    continue
                if project and str(ev.get("project") or "") != project:
                    continue
                if exclude_node_id and str(ev.get("node_id") or "") == exclude_node_id:
                    continue
                if event_type and str(ev.get("event_type") or "") != event_type:
                    continue
                if since and str(ev.get("emitted_at") or "") <= since:
                    continue
                events.append(ev)

        events.reverse()
        selected = events[:capped_limit]
        return {
            "schema_version": MESH_EVENT_SCHEMA_VERSION,
            "count": len(selected),
            "latest_event_id": selected[0].get("event_id") if selected else None,
            "latest_emitted_at": selected[0].get("emitted_at") if selected else None,
            "events": selected,
        }

    def build_preinvocation_hint(
        self,
        *,
        project: str,
        current_node_id: str | None = None,
        since: str | None = None,
        limit: int = 5,
    ) -> dict[str, Any]:
        """Build a compact cross-node IR update reminder for PreInvocation hydration."""
        listing = self.list_events(
            project=project,
            exclude_node_id=current_node_id,
            since=since,
            event_type="mesh.ir.updated",
            limit=limit,
        )
        raw_events = listing.get("events") or []
        updates: list[dict[str, Any]] = []
        seen_pairs: set[tuple[str, str]] = set()
        for ev in raw_events:
            node_id = str(ev.get("node_id") or "")
            ir_id = str(ev.get("ir_id") or "")
            pair = (node_id, ir_id)
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            updates.append(
                {
                    "event_id": ev.get("event_id"),
                    "node_id": node_id,
                    "ir_id": ir_id,
                    "project": ev.get("project"),
                    "updated_at": ev.get("emitted_at"),
                    "summary": ev.get("summary"),
                }
            )
        has_updates = bool(updates)
        nodes = sorted({u["node_id"] for u in updates if u.get("node_id")})
        hint_text = (
            f"Cross-node mesh has {len(updates)} IR update(s) for {project} from {', '.join(nodes)}; "
            "call one_query_mesh if you need details."
            if has_updates
            else ""
        )
        return {
            "schema_version": MESH_PREINVOCATION_HINT_VERSION,
            "project": project,
            "has_updates": has_updates,
            "update_count": len(updates),
            "nodes": nodes,
            "updates": updates,
            "hint_text": hint_text,
        }


def build_node_query_request(action: str, **params: Any) -> dict[str, Any]:
    """Validate and construct a standardized Node Query Contract request (4 interfaces)."""
    if action == "node.search":
        top_k = int(params.get("top_k") or 10)
        if top_k < 1 or top_k > 100:
            raise ValueError("top_k must be between 1 and 100")
        return {
            "schema_version": NODE_QUERY_CONTRACT_VERSION,
            "action": "node.search",
            "query": str(params.get("query") or "").strip(),
            "project": str(params.get("project") or "").strip() or None,
            "time_range": str(params.get("time_range") or "").strip() or None,
            "top_k": top_k,
        }
    if action == "node.get_ir":
        ir_id = str(params.get("ir_id") or "").strip() or None
        conv_id = str(params.get("conv_id") or "").strip() or None
        if not ir_id and not conv_id:
            raise ValueError("node.get_ir requires ir_id or conv_id")
        return {
            "schema_version": NODE_QUERY_CONTRACT_VERSION,
            "action": "node.get_ir",
            "ir_id": ir_id,
            "conv_id": conv_id,
        }
    if action == "node.get_raw_slice":
        conv_id = str(params.get("conv_id") or "").strip()
        if not conv_id:
            raise ValueError("node.get_raw_slice requires conv_id")
        start_line = int(params.get("start_line") or 0)
        end_line = int(params.get("end_line") or 0)
        if start_line < 1 or end_line < start_line:
            raise ValueError("node.get_raw_slice requires 1 <= start_line <= end_line")
        if (end_line - start_line + 1) > MAX_RAW_SLICE_LINES:
            raise ValueError(f"node.get_raw_slice exceeds max {MAX_RAW_SLICE_LINES} lines per request")
        return {
            "schema_version": NODE_QUERY_CONTRACT_VERSION,
            "action": "node.get_raw_slice",
            "conv_id": conv_id,
            "start_line": start_line,
            "end_line": end_line,
        }
    if action == "node.ping_catalog":
        return {
            "schema_version": NODE_QUERY_CONTRACT_VERSION,
            "action": "node.ping_catalog",
            "since_timestamp": str(params.get("since_timestamp") or "").strip() or None,
        }
    raise ValueError(f"unsupported Node Query Contract action: {action!r}")


def node_query_contract_spec() -> dict[str, Any]:
    """Return the canonical specification of the 4 Edge Node query interfaces."""
    return {
        "schema_version": NODE_QUERY_CONTRACT_VERSION,
        "interfaces": {
            "node.search": {
                "params": ["query", "project?", "time_range?", "top_k?"],
                "returns": "L2 matched summary list with [Node | Date | L2-Live] metadata",
            },
            "node.get_ir": {
                "params": ["ir_id? | conv_id?"],
                "returns": "L1 structured Distilled IR",
            },
            "node.get_raw_slice": {
                "params": ["conv_id", "start_line", "end_line"],
                "returns": f"Sanitized L0 raw text slice (max {MAX_RAW_SLICE_LINES} lines)",
            },
            "node.ping_catalog": {
                "params": ["since_timestamp?"],
                "returns": "Online status and incremental L3 project catalog",
            },
        },
    }
