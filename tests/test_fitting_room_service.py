from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from agent_core.fitting_room_service import (
    PRESET_MIO_CHARACTER_ID,
    PRESET_MIO_SUBJECT_ID,
    FittingRoomService,
)


def _sample_image_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (256, 384), (240, 235, 230)).save(buf, format="JPEG")
    return buf.getvalue()


class TestFittingRoomService(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_root = Path(self._tmp.name)
        self.svc = FittingRoomService(
            data_root=self.data_root,
            ledger_db_path=self.data_root / "credits" / "ledger.sqlite3",
            billing_mode="enforce",
        )
        self.layers = {
            "upper_main": {"garmentId": "net-43774-002", "name": "合身坑條圓領上衣"},
        }

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_mio_preset_owner_is_free_and_uses_same_service(self) -> None:
        job = self.svc.create_tryon_job(
            actor_id="alston",
            subject_id=PRESET_MIO_SUBJECT_ID,
            selected_layers=self.layers,
            is_owner_or_system=True,
        )
        self.assertEqual(job["characterId"], PRESET_MIO_CHARACTER_ID)
        self.assertEqual(job["billing"]["quotedCost"], 0)
        self.assertEqual(job["billing"]["status"], "waived_owner_internal")

    def test_regular_user_reserves_commits_and_refunds_credits(self) -> None:
        self.svc.ledger.grant(
            account_id="user_a",
            amount=10,
            idempotency_key="grant-user-a-1",
            metadata={"reason": "welcome_bonus"},
        )
        subject = self.svc.register_subject("user_a", _sample_image_bytes())
        self.assertTrue(Path(subject["assetPath"]).exists())

        # Cross-user access must be denied
        with self.assertRaises(PermissionError):
            self.svc.resolve_subject("user_b", subject["subjectId"])

        # Successful AI try-on commits 2 credits
        job_ok = self.svc.create_tryon_job(
            actor_id="user_a",
            subject_id=subject["subjectId"],
            selected_layers=self.layers,
            is_owner_or_system=False,
        )
        self.assertEqual(job_ok["billing"]["status"], "reserved")
        self.assertEqual(self.svc.ledger.summary("user_a")["available"], 8)

        job_ok["status"] = "ready"
        job_ok["output"] = {"providerOutputs": [{"provider": "nano-banana-3-gemini-api-batch"}]}
        res_ok = self.svc.settle_tryon_job(job_ok)
        self.assertEqual(res_ok["outcome"], "committed")
        self.assertEqual(self.svc.ledger.summary("user_a")["available"], 8)
        self.assertEqual(self.svc.ledger.summary("user_a")["reserved"], 0)

        # Failed try-on refunds full 2 credits
        job_fail = self.svc.create_tryon_job(
            actor_id="user_a",
            subject_id=PRESET_MIO_SUBJECT_ID,
            selected_layers=self.layers,
            is_owner_or_system=False,
        )
        self.assertEqual(self.svc.ledger.summary("user_a")["available"], 6)
        job_fail["status"] = "failed"
        res_fail = self.svc.settle_tryon_job(job_fail)
        self.assertEqual(res_fail["outcome"], "refunded")
        self.assertEqual(self.svc.ledger.summary("user_a")["available"], 8)

    def test_exact_cache_hit_charges_zero_credits(self) -> None:
        job = self.svc.create_tryon_job(
            actor_id="user_free",
            subject_id=PRESET_MIO_SUBJECT_ID,
            selected_layers=self.layers,
            is_owner_or_system=False,
            cache_hit=True,
        )
        self.assertEqual(job["billing"]["quotedCost"], 0)
        self.assertEqual(job["billing"]["status"], "waived_cache_hit")


if __name__ == "__main__":
    unittest.main()
