"""Tests for P1 ONE_ACTIVE_CONTINUATION generation parity in project_state and gateway."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agent_core.distributed_control_plane import DistributedControlPlane
from agent_core.distributed_gateway import DistributedGatewayService
from agent_core.project_state import read_project_state
from runtime_core.canonical_ir import CanonicalIR


class _ScopedPrincipal:
    def __init__(self, allowed: set[str]) -> None:
        self._allowed = allowed

    def allows_project(self, project_id: str) -> bool:
        return project_id in self._allowed


def _fake_active_continuation(project_id: str = "agentos-core") -> dict:
    return {
        "selector": {
            "schema": "agentos.active-continuation/v1",
            "project_id": project_id,
            "index_id": "idx-core-20261209T030000Z-newgen",
            "ir_id": "ir_20261209T030000Z_newgen",
            "activated_at": "2026-12-09T03:00:00Z",
        },
        "resolution": {
            "execution_head": {
                "schema": "agentos.execution-head/v1",
                "index_id": "idx-core-20261209T030000Z-newgen",
                "status": "in_progress",
            },
            "continuation": {
                "canonical_ir": {
                    "schema_version": "agentos.ir/v1",
                    "project_id": project_id,
                    "index_id": "idx-core-20261209T030000Z-newgen",
                    "ir_id": "ir_20261209T030000Z_newgen",
                    "goal": "authoritative new generation goal",
                    "next_action": "continue from authoritative generation",
                }
            },
        },
    }


class P1GenerationParityTests(unittest.TestCase):
    def test_project_state_prefers_one_active_continuation_over_stale_task_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = DistributedControlPlane(Path(tmp) / "control.db")
            store.submit_ir(
                CanonicalIR(
                    goal="stale 2026-11-06 task_input goal",
                    project_id="agentos-core",
                    capability="agentos.legacy",
                )
            )
            with mock.patch(
                "agent_core.project_state.resolve_active_continuation",
                return_value=_fake_active_continuation("agentos-core"),
            ):
                state = read_project_state(store, "agentos-core")

            self.assertEqual(state["currentSource"], "one_active_continuation")
            self.assertEqual(state["freshness"], "authoritative")
            self.assertEqual(state["recommendedAction"], "continue")
            self.assertEqual(state["currentIR"]["ir_id"], "ir_20261209T030000Z_newgen")
            self.assertEqual(state["currentIR"]["goal"], "authoritative new generation goal")
            # Historical task remains visible as telemetry without overriding currentIR.
            self.assertIsNotNone(state["latestTask"])

    def test_resolve_active_project_without_hint_uses_one_active_continuation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = DistributedControlPlane(Path(tmp) / "control.db")
            store.submit_ir(
                CanonicalIR(
                    goal="unrelated newer ledger task",
                    project_id="other-project",
                    capability="agentos.test",
                )
            )
            service = DistributedGatewayService(store)
            fake = _fake_active_continuation("agentos-core")
            with (
                mock.patch("agent_core.distributed_gateway.resolve_active_continuation", return_value=fake),
                mock.patch("agent_core.project_state.resolve_active_continuation", return_value=fake),
            ):
                res = service.resolve_active_project({})

            self.assertEqual(res["resolution"], "resolved")
            self.assertEqual(res["authority"], "one_active_continuation")
            self.assertEqual(res["project_id"], "agentos-core")
            self.assertEqual(res["selected"]["current_source"], "one_active_continuation")
            self.assertEqual(res["selected"]["freshness"], "authoritative")

    def test_resolve_active_project_respects_principal_scope(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = DistributedControlPlane(Path(tmp) / "control.db")
            store.submit_ir(
                CanonicalIR(
                    goal="scoped project task",
                    project_id="allowed-project",
                    capability="agentos.test",
                )
            )
            service = DistributedGatewayService(store)
            fake = _fake_active_continuation("agentos-core")
            principal = _ScopedPrincipal({"allowed-project"})
            with (
                mock.patch("agent_core.distributed_gateway.resolve_active_continuation", return_value=fake),
                mock.patch("agent_core.project_state.resolve_active_continuation", return_value=fake),
            ):
                res = service.resolve_active_project({}, principal=principal)

            self.assertEqual(res["resolution"], "resolved")
            self.assertEqual(res["project_id"], "allowed-project")


if __name__ == "__main__":
    unittest.main()
