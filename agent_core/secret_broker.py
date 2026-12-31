"""AgentOS Central Secret Broker（中樞集中密鑰授權與派發層）。

設計原則：
1. Fail-Closed 白名單：每個節點（node_id）僅能讀取在 secret_grants.json 中明確授權的 key。
2. 零明文稽核：所有存取皆寫入 secret_audit.jsonl，僅記錄 node_id、鍵名與結果，絕不記錄密鑰值。
3. Single Source of Truth：中樞端統一透過 agent_core.env_store.get_env 讀取密鑰。
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

from agent_core.env_store import KEY_NAME_RE, get_env


SCHEMA_GRANTS = "agentos.secret-grants/v1"
SCHEMA_AUDIT = "agentos.secret-audit/v1"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _default_data_root() -> Path:
    raw = os.environ.get("AGENT_DATA_ROOT")
    if raw:
        return Path(raw).expanduser().resolve()
    return Path("/home/ubuntu/agent-data")


def _validate_node_id(node_id: str) -> str:
    cleaned = str(node_id or "").strip()
    if not cleaned:
        raise ValueError("node_id 不可為空")
    return cleaned


def _validate_keys(keys: Iterable[str]) -> List[str]:
    result: List[str] = []
    seen = set()
    for raw in keys:
        k = str(raw or "").strip()
        if not k or not KEY_NAME_RE.match(k):
            raise ValueError(f"無效的密鑰鍵名：{raw!r}")
        if k not in seen:
            seen.add(k)
            result.append(k)
    return result


class SecretBroker:
    """中樞集中密鑰授權與解析器（Fail-Closed）。"""

    def __init__(
        self,
        data_root: Optional[Path] = None,
        env_file: Optional[Path] = None,
    ) -> None:
        self.data_root = Path(data_root) if data_root is not None else _default_data_root()
        self.realm_dir = self.data_root / "realm"
        self.grants_path = self.realm_dir / "secret_grants.json"
        self.audit_path = self.realm_dir / "secret_audit.jsonl"
        self.env_file = Path(env_file) if env_file is not None else None

    def _load_grants_doc(self) -> Dict[str, Any]:
        if not self.grants_path.exists():
            return {"schema": SCHEMA_GRANTS, "grants": {}}
        try:
            doc = json.loads(self.grants_path.read_text(encoding="utf-8"))
        except Exception:
            return {"schema": SCHEMA_GRANTS, "grants": {}}
        if not isinstance(doc, dict) or not isinstance(doc.get("grants"), dict):
            return {"schema": SCHEMA_GRANTS, "grants": {}}
        return doc

    def _save_grants_doc(self, doc: Dict[str, Any]) -> None:
        self.realm_dir.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
        fd, tmp_name = tempfile.mkstemp(prefix=".secret_grants.tmp.", dir=str(self.realm_dir))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
            os.chmod(tmp_name, 0o600)
            os.replace(tmp_name, self.grants_path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    def _append_audit(
        self,
        *,
        node_id: str,
        action: str,
        requested_keys: Sequence[str],
        granted_keys: Sequence[str],
        denied_keys: Sequence[str],
        missing_keys: Sequence[str],
        outcome: str,
    ) -> None:
        self.realm_dir.mkdir(parents=True, exist_ok=True)
        record = {
            "schema": SCHEMA_AUDIT,
            "timestamp": _utc_now(),
            "node_id": node_id,
            "action": action,
            "requested_keys": list(requested_keys),
            "granted_keys": list(granted_keys),
            "denied_keys": list(denied_keys),
            "missing_keys": list(missing_keys),
            "outcome": outcome,
        }
        with self.audit_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def grant_keys(self, node_id: str, keys: Iterable[str], note: str = "") -> Dict[str, Any]:
        nid = _validate_node_id(node_id)
        valid_keys = _validate_keys(keys)
        if not valid_keys:
            raise ValueError("至少需要指定一個密鑰鍵名")
        doc = self._load_grants_doc()
        grants = doc.setdefault("grants", {})
        entry = grants.get(nid) if isinstance(grants.get(nid), dict) else {}
        existing = list(entry.get("keys") or [])
        merged = sorted(set(existing) | set(valid_keys))
        grants[nid] = {
            "keys": merged,
            "updated_at": _utc_now(),
            "note": note or str(entry.get("note") or ""),
        }
        doc["schema"] = SCHEMA_GRANTS
        self._save_grants_doc(doc)
        self._append_audit(
            node_id=nid,
            action="grant",
            requested_keys=valid_keys,
            granted_keys=merged,
            denied_keys=[],
            missing_keys=[],
            outcome="ok",
        )
        return {"node_id": nid, **grants[nid]}

    def revoke_keys(self, node_id: str, keys: Iterable[str]) -> Dict[str, Any]:
        nid = _validate_node_id(node_id)
        valid_keys = _validate_keys(keys)
        doc = self._load_grants_doc()
        grants = doc.setdefault("grants", {})
        entry = grants.get(nid) if isinstance(grants.get(nid), dict) else {}
        existing = set(entry.get("keys") or [])
        remaining = sorted(existing - set(valid_keys))
        if remaining:
            grants[nid] = {
                "keys": remaining,
                "updated_at": _utc_now(),
                "note": str(entry.get("note") or ""),
            }
        else:
            grants.pop(nid, None)
        doc["schema"] = SCHEMA_GRANTS
        self._save_grants_doc(doc)
        self._append_audit(
            node_id=nid,
            action="revoke",
            requested_keys=valid_keys,
            granted_keys=remaining,
            denied_keys=[],
            missing_keys=[],
            outcome="ok",
        )
        return {"node_id": nid, "keys": remaining}

    def list_granted_keys(self, node_id: str) -> List[str]:
        nid = _validate_node_id(node_id)
        doc = self._load_grants_doc()
        entry = (doc.get("grants") or {}).get(nid)
        if not isinstance(entry, dict):
            return []
        return sorted(str(k) for k in (entry.get("keys") or []) if isinstance(k, str) and KEY_NAME_RE.match(k))

    def get_grants(self, node_id: Optional[str] = None) -> Dict[str, Any]:
        doc = self._load_grants_doc()
        grants = doc.get("grants") or {}
        if node_id is not None:
            nid = _validate_node_id(node_id)
            return {nid: grants.get(nid) or {"keys": []}}
        return dict(grants)

    def resolve_secrets(
        self,
        node_id: str,
        keys: Optional[Iterable[str]] = None,
    ) -> Dict[str, Any]:
        """依據節點白名單解析密鑰（Fail-Closed）。

        - 若指定 keys 中包含任何未授權鍵名，直接拋出 PermissionError（HTTP 403）。
        - 若未指定 keys，則回傳該節點全部已授權且中樞存在值的密鑰。
        """
        nid = _validate_node_id(node_id)
        allowed = set(self.list_granted_keys(nid))

        if keys is None:
            requested = sorted(allowed)
        else:
            requested = _validate_keys(keys)
            if not requested:
                requested = sorted(allowed)

        denied = [k for k in requested if k not in allowed]
        if denied:
            self._append_audit(
                node_id=nid,
                action="resolve",
                requested_keys=requested,
                granted_keys=[],
                denied_keys=denied,
                missing_keys=[],
                outcome="denied",
            )
            raise PermissionError(f"節點 {nid} 未獲授權讀取密鑰：{', '.join(denied)}")

        resolved: Dict[str, str] = {}
        missing: List[str] = []
        for k in requested:
            val = get_env(k, env_file=self.env_file, prefer_process_env=(self.env_file is None))
            if val is None:
                missing.append(k)
            else:
                resolved[k] = val

        self._append_audit(
            node_id=nid,
            action="resolve",
            requested_keys=requested,
            granted_keys=sorted(resolved.keys()),
            denied_keys=[],
            missing_keys=missing,
            outcome="ok",
        )
        return {
            "node_id": nid,
            "secrets": resolved,
            "missing": missing,
            "granted_keys": sorted(allowed),
        }
