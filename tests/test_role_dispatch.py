"""Tests for ONE role resolution, cross-role chain dispatch, and no_hint_match recovery."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from agent_core.distributed_control_plane import DistributedControlPlane
from agent_core.distributed_gateway import DistributedGatewayService
from agent_core.role_dispatch import (
    HANDOFF_RECEIPT_PROTOCOL,
    ROLE_CHAIN_PROTOCOL,
    ROLE_RESOLUTION_PROTOCOL,
    build_handoff_receipt,
    dispatch_role_chain,
    resolve_role,
)
from runtime_core.canonical_ir import CanonicalIR


class RoleDispatchTests(unittest.TestCase):
    def test_resolve_hermes_and_mio_bilingual_aliases(self) -> None:
        for query, expected_role in [
            ("Hermes", "sector.hermes"),
            ("赫密士", "sector.hermes"),
            ("Mio", "persona.mio"),
            ("澪", "persona.mio"),
            ("Mio Manager", "manager.mio"),
            ("澪的經紀人", "manager.mio"),
        ]:
            result = resolve_role(query)
            self.assertEqual(result["protocol"], ROLE_RESOLUTION_PROTOCOL)
            self.assertEqual(result["resolution"], "resolved", f"failed for query={query}")
            self.assertEqual(result["role"]["role_id"], expected_role)
            self.assertEqual(result["recovery_actions"], [])

    def test_unknown_role_returns_actionable_recovery(self) -> None:
        result = resolve_role("nonexistent-mythical-role")
        self.assertEqual(result["resolution"], "no_role_match")
        self.assertIsNone(result["role"])
        self.assertTrue(len(result["recovery_actions"]) >= 1)
        self.assertEqual(result["recovery_actions"][0]["action"], "retry_with_known_role_alias")

    def test_resolve_active_project_no_hint_match_suggests_role_resolution(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = DistributedControlPlane(Path(tmp) / "control.db")
            store.submit_ir(
                CanonicalIR(
                    goal="existing unrelated project task",
                    project_id="alpha-project",
                    capability="agentos.test",
                )
            )
            service = DistributedGatewayService(store)
            res = service.resolve_active_project({"hint": "Hermes"})
            self.assertEqual(res["resolution"], "no_hint_match")
            self.assertTrue(res.get("recovery_actions"))
            action = res["recovery_actions"][0]
            self.assertEqual(action["action"], "use_role_resolution")
            self.assertEqual(action["endpoint"], "/v1/roles/resolve")
            self.assertEqual(action["role_id"], "sector.hermes")

    def test_dispatch_hermes_to_mio_manager_chain_and_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = DistributedControlPlane(Path(tmp) / "control.db")
            result = dispatch_role_chain(
                {
                    "goal": "將 Threads 演算法方法轉化為澪的持久能力",
                    "steps": [
                        {"role": "Hermes", "goal": "取得並研究 Threads 貼文方法"},
                        {"role": "澪的經紀人", "goal": "接收 Skill 並安排澪產出作品"},
                        {"role": "澪", "goal": "依新 Skill 產出高訊號回覆作品"},
                    ],
                },
                store=store,
            )
            self.assertEqual(result["protocol"], ROLE_CHAIN_PROTOCOL)
            self.assertEqual(result["status"], "dispatched")
            self.assertEqual([s["role_id"] for s in result["steps"]], ["sector.hermes", "manager.mio", "persona.mio"])
            self.assertEqual(len(result["handoff_receipts"]), 2)
            self.assertEqual(result["handoff_receipts"][0]["protocol"], HANDOFF_RECEIPT_PROTOCOL)
            self.assertEqual(result["handoff_receipts"][0]["from_role_id"], "sector.hermes")
            self.assertEqual(result["handoff_receipts"][0]["to_role_id"], "manager.mio")
            self.assertIsNotNone(result["initial_task"])

    def test_build_handoff_receipt_has_sha256_digest(self) -> None:
        receipt = build_handoff_receipt(
            chain_id="chain_demo",
            from_role_id="sector.hermes",
            to_role_id="manager.mio",
            deliverable_summary="已封裝 mio_threads_high_signal_reply Skill",
            artifacts=[".agent/skills/mio_threads_high_signal_reply/SKILL.md"],
        )
        self.assertEqual(receipt["protocol"], HANDOFF_RECEIPT_PROTOCOL)
        self.assertTrue(receipt["digest"].startswith("sha256:"))


if __name__ == "__main__":
    unittest.main()
