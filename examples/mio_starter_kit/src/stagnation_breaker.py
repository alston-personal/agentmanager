#!/usr/bin/env python3
"""防 AI 空轉與虛假回報核心守衛模組（Stagnation Breaker & Truth Provenance Guard）。

解決自主 AI 代理最常見的兩種失靈模式：
  1. 假忙碌空轉：連續只回報「已檢查無異常」卻沒有產生任何外部可驗證產出。
  2. 虛構進度：在沒有真實收據佐證下宣稱已上線或已成交。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class ArtifactReceipt:
    """代表一個可客觀驗證的真實產出物。"""

    kind: str  # 例如 "file"、"http_receipt"、"social_publish"、"ledger_entry"
    location: str
    sha256: str = ""
    verified_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))

    @classmethod
    def from_file(cls, path: Path, *, kind: str = "file") -> "ArtifactReceipt":
        resolved = path.resolve()
        if not resolved.is_file():
            raise FileNotFoundError(f"artifact missing: {resolved}")
        digest = hashlib.sha256(resolved.read_bytes()).hexdigest()
        return cls(kind=kind, location=str(resolved), sha256=digest)


@dataclass
class ProducerContract:
    """定義生產者（Producer）與審計者（Guardian）不可逾越的契約邊界。"""

    role_id: str
    mode: str = "producer"  # "producer" | "guardian"
    max_empty_cycles: int = 3

    def validate_cycle(self, *, artifacts: list[ArtifactReceipt], claimed_summary: str) -> dict[str, Any]:
        if self.mode == "guardian":
            # Guardian 只負責唯讀驗證，不得自我核准生產任務
            return {"accepted": True, "mode": "guardian", "artifacts_count": len(artifacts)}
        if not artifacts:
            return {
                "accepted": False,
                "reason": "STAGNATION_EMPTY_ARTIFACT",
                "message": f"{self.role_id} 未提交任何真實產出物，拒絕僅以口頭摘要（「{claimed_summary[:40]}」）結案。",
            }
        return {
            "accepted": True,
            "mode": "producer",
            "artifacts_count": len(artifacts),
            "digests": [a.sha256 for a in artifacts if a.sha256],
        }


class StagnationBreaker:
    """持久化計數器：連續 N 輪無實質產出即自動凍結，阻止盲目燒 Token。"""

    def __init__(self, state_path: Path, *, threshold: int = 3) -> None:
        self.state_path = Path(state_path)
        self.threshold = max(1, int(threshold))

    def _load(self) -> dict[str, Any]:
        if not self.state_path.is_file():
            return {"consecutive_empty": 0, "frozen": False, "history": []}
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def _save(self, state: dict[str, Any]) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.state_path)

    def record_cycle(self, *, produced_artifacts: list[ArtifactReceipt], note: str = "") -> dict[str, Any]:
        state = self._load()
        if state.get("frozen"):
            return {"status": "BLOCKED_FROZEN", "consecutive_empty": state["consecutive_empty"], "frozen": True}

        if produced_artifacts:
            state["consecutive_empty"] = 0
            state["frozen"] = False
            status = "ACTIVE_PRODUCED"
        else:
            state["consecutive_empty"] = int(state.get("consecutive_empty") or 0) + 1
            if state["consecutive_empty"] >= self.threshold:
                state["frozen"] = True
                status = "TRIPPED_FROZEN"
            else:
                status = "WARN_EMPTY_CYCLE"

        state.setdefault("history", []).append(
            {
                "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "status": status,
                "artifacts": len(produced_artifacts),
                "note": note[:120],
            }
        )
        state["history"] = state["history"][-20:]
        self._save(state)
        return {"status": status, "consecutive_empty": state["consecutive_empty"], "frozen": state["frozen"]}

    def reset_after_human_review(self) -> None:
        state = self._load()
        state["consecutive_empty"] = 0
        state["frozen"] = False
        self._save(state)


class TruthProvenanceGuard:
    """區分 declared（宣稱）與 verified（收據佐證），阻擋 AI 編造營收或上線成果。"""

    @staticmethod
    def verify_revenue_claim(*, claimed_usd: float, ledger_path: Path) -> dict[str, Any]:
        if not ledger_path.is_file():
            return {"ok": False, "reason": "ledger_missing", "verified_usd": 0.0}
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        receipts = ledger.get("receipts") or []
        verified_usd = round(sum(float(r.get("amount_usd") or r.get("amount") or 0.0) for r in receipts), 2)
        if round(float(claimed_usd), 2) > verified_usd:
            return {
                "ok": False,
                "reason": "FALSE_REVENUE_CLAIM",
                "claimed_usd": round(float(claimed_usd), 2),
                "verified_usd": verified_usd,
            }
        return {"ok": True, "claimed_usd": round(float(claimed_usd), 2), "verified_usd": verified_usd}
