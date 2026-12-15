"""Unified Fitting Room Service (試衣間服務) with Milkcat Credits billing.

Single Source of Truth:
- Mio's wardrobe is simply a preset subject (`subject_id="mio"`) calling this same service.
- External users can upload their own full-body photo as an isolated subject (EXIF-stripped, TTL-bounded).
- Billing follows the approved caller-based policy:
  1. Exact cache hit -> 0 credits.
  2. Owner / Mio system actor (`is_owner_or_system=True`) -> 0 credits charged (internal audit recorded).
  3. Regular user triggering new AI generation -> reserve via `CreditBilling` (`fitting_room.tryon.batch`),
     commit on ready, release (full refund) on failed or zero-AI-call cache hit.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from PIL import Image

from .credit_ledger import CreditLedger
from .credit_service import CreditBilling

SERVICE_ID = "fitting-room"
PRESET_MIO_SUBJECT_ID = "mio"
PRESET_MIO_CHARACTER_ID = "sunlake-milkcat-ai-001"
PRESET_MIO_BASE_BODY = "/personas/mio/mio-base-v2.webp"
MAX_SUBJECT_BYTES = 10 * 1024 * 1024  # 10 MB
SAFE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,96}$")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def _iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)


class FittingRoomService:
    def __init__(
        self,
        *,
        data_root: Path | str | None = None,
        pricing_path: Path | str | None = None,
        ledger_db_path: Path | str | None = None,
        billing_mode: str = "enforce",
    ) -> None:
        self.data_root = Path(
            data_root or os.environ.get("AGENT_DATA_ROOT", str(Path.home() / "agent-data"))
        ).expanduser()
        self.project_root = self.data_root / "projects" / "dressup-simulator"
        self.subjects_dir = self.project_root / "user_subjects"
        self.jobs_dir = self.project_root / "render_jobs" / "runtime"
        repo_root = Path(__file__).resolve().parent.parent
        self.pricing_path = Path(pricing_path or (repo_root / ".agent" / "governance" / "credit_pricing.json"))
        self.ledger_db_path = Path(ledger_db_path or (self.data_root / "credits" / "ledger.sqlite3"))
        self.ledger = CreditLedger(self.ledger_db_path)
        self.billing = CreditBilling(
            ledger=self.ledger,
            pricing_path=self.pricing_path,
            mode=billing_mode,
        )

    def _validate_id(self, value: str, field: str) -> str:
        cleaned = (value or "").strip()
        if not SAFE_ID_RE.match(cleaned):
            raise ValueError(f"invalid {field}: {value!r}")
        return cleaned

    def register_subject(
        self,
        owner_id: str,
        image_bytes: bytes,
        *,
        ttl_hours: int = 24,
    ) -> dict[str, Any]:
        """Store an EXIF-stripped user subject photo in an owner-isolated directory with TTL."""
        owner = self._validate_id(owner_id, "owner_id")
        if not image_bytes or len(image_bytes) > MAX_SUBJECT_BYTES:
            raise ValueError("subject image must be between 1 byte and 10 MB")

        with Image.open(io.BytesIO(image_bytes)) as img:
            rgb = img.convert("RGB")
            if min(rgb.size) < 128:
                raise ValueError("subject image resolution too small (min 128px)")
            out_buf = io.BytesIO()
            rgb.save(out_buf, format="WEBP", quality=92)
            clean_bytes = out_buf.getvalue()

        subject_hash = hashlib.sha256(clean_bytes).hexdigest()[:16]
        subject_id = f"usr-{subject_hash}"
        owner_dir = self.subjects_dir / owner
        owner_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(owner_dir, 0o700)

        img_path = owner_dir / f"{subject_id}.webp"
        tmp_img = img_path.with_suffix(".webp.tmp")
        tmp_img.write_bytes(clean_bytes)
        os.chmod(tmp_img, 0o600)
        tmp_img.replace(img_path)

        now = _utc_now()
        meta = {
            "schema": "agentos.fitting-room-subject/v1",
            "subjectId": subject_id,
            "ownerId": owner,
            "subjectHash": subject_hash,
            "assetPath": str(img_path),
            "createdAt": _iso(now),
            "expiresAt": _iso(now + timedelta(hours=max(1, ttl_hours))),
        }
        _atomic_write_json(owner_dir / f"{subject_id}.json", meta)
        return meta

    def resolve_subject(self, actor_id: str, subject_id: str = PRESET_MIO_SUBJECT_ID) -> dict[str, Any]:
        """Resolve either the preset Mio subject or an actor-owned uploaded subject."""
        if subject_id in {PRESET_MIO_SUBJECT_ID, PRESET_MIO_CHARACTER_ID}:
            return {
                "subjectId": PRESET_MIO_SUBJECT_ID,
                "characterId": PRESET_MIO_CHARACTER_ID,
                "baseBodyAsset": PRESET_MIO_BASE_BODY,
                "subjectHash": "mio-base-v2",
                "isPreset": True,
            }
        owner = self._validate_id(actor_id, "actor_id")
        sid = self._validate_id(subject_id, "subject_id")
        meta_path = self.subjects_dir / owner / f"{sid}.json"
        if not meta_path.exists():
            raise PermissionError(f"subject {sid} not found or not owned by {owner}")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("ownerId") != owner:
            raise PermissionError("cross-user subject access denied")
        return {
            "subjectId": sid,
            "characterId": f"user:{owner}:{sid}",
            "baseBodyAsset": meta["assetPath"],
            "subjectHash": meta["subjectHash"],
            "isPreset": False,
        }

    def create_tryon_job(
        self,
        *,
        actor_id: str,
        selected_layers: dict[str, Any],
        subject_id: str = PRESET_MIO_SUBJECT_ID,
        is_owner_or_system: bool = False,
        cache_hit: bool = False,
    ) -> dict[str, Any]:
        """Create a unified try-on job and apply caller-based Credits reservation."""
        actor = self._validate_id(actor_id, "actor_id")
        if not isinstance(selected_layers, dict) or not selected_layers:
            raise ValueError("selected_layers must be a non-empty dict")

        subject = self.resolve_subject(actor, subject_id)
        now = _utc_now()
        job_id = f"{subject['subjectId']}-tryon-{now.strftime('%Y-%m-%dT%H-%M-%SZ')}-{uuid.uuid4().hex[:8]}"

        billing_meta: dict[str, Any] = {
            "actorId": actor,
            "isOwnerOrSystem": bool(is_owner_or_system),
            "actionId": "fitting_room.cache_hit" if cache_hit else "fitting_room.tryon.batch",
            "quotedCost": 0,
            "chargedCost": 0,
            "reservationId": None,
            "receiptId": None,
            "status": "waived_cache_hit" if cache_hit else "waived_owner_internal",
        }

        if not cache_hit and not is_owner_or_system:
            quote = self.billing.quote("fitting_room.tryon.batch")
            cost = int(quote["cost"])
            if cost > 0 and self.billing.mode == "enforce":
                res = self.ledger.reserve(
                    account_id=actor,
                    amount=cost,
                    idempotency_key=f"tryon-reserve:{job_id}",
                    metadata={"serviceId": SERVICE_ID, "subjectId": subject["subjectId"], "layerCount": len(selected_layers)},
                )
                billing_meta.update(
                    {
                        "quotedCost": cost,
                        "chargedCost": 0,
                        "reservationId": (
                            res.get("entryId")
                            or (res.get("entry") or {}).get("entry_id")
                            or res.get("entry_id")
                            or res.get("reservation_id")
                        ),
                        "status": "reserved",
                    }
                )
            else:
                billing_meta.update({"quotedCost": cost, "chargedCost": 0, "status": "shadow_quoted"})

        job: dict[str, Any] = {
            "schema": "agentos.tryon-render-job/v1",
            "jobId": job_id,
            "characterId": subject["characterId"],
            "characterVersion": subject["subjectHash"],
            "view": "front",
            "pose": "neutral_standing",
            "status": "queued",
            "requestedAt": _iso(now),
            "startedAt": None,
            "completedAt": None,
            "failedAt": None,
            "supersededBy": None,
            "input": {
                "baseBodyAsset": subject["baseBodyAsset"],
                "subjectId": subject["subjectId"],
                "subjectHash": subject["subjectHash"],
                "selectedLayers": selected_layers,
            },
            "billing": billing_meta,
            "output": None,
            "error": None,
        }
        _atomic_write_json(self.jobs_dir / f"{job_id}.json", job)
        return job

    def settle_tryon_job(self, job: dict[str, Any]) -> dict[str, Any]:
        """Settle or refund a reserved Credits hold after try-on worker completes."""
        billing = job.get("billing")
        if not isinstance(billing, dict):
            return {"settled": False, "reason": "no_billing_block"}
        reservation_id = billing.get("reservationId")
        if not reservation_id or billing.get("status") != "reserved":
            return {"settled": False, "reason": f"status={billing.get('status')}"}

        job_id = str(job.get("jobId") or reservation_id)
        output = job.get("output") if isinstance(job.get("output"), dict) else {}
        provider_outputs = output.get("providerOutputs") if isinstance(output.get("providerOutputs"), list) else []
        used_ai = any(
            isinstance(p, dict) and str(p.get("provider") or "").startswith(("nano-banana", "idm-", "hf-", "qwen-", "omnitry"))
            for p in provider_outputs
        )

        if job.get("status") == "ready" and used_ai:
            self.ledger.commit(reservation_id=reservation_id, idempotency_key=f"tryon-commit:{job_id}")
            billing["status"] = "settled"
            billing["chargedCost"] = billing.get("quotedCost", 0)
            return {"settled": True, "outcome": "committed", "chargedCost": billing["chargedCost"]}

        self.ledger.release(reservation_id=reservation_id, idempotency_key=f"tryon-release:{job_id}")
        billing["status"] = "refunded_cache_hit" if (job.get("status") == "ready" and not used_ai) else "refunded_failed"
        billing["chargedCost"] = 0
        return {"settled": True, "outcome": "refunded", "chargedCost": 0}
