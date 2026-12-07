"""P2 閉環守衛單元測試：PR 合併自動推進 IR 與 Deploy Parity 漂移檢查。"""

from __future__ import annotations

import unittest
from unittest.mock import patch

from scripts.deploy_parity_guard import evaluate_deploy_parity
from scripts.pr_merge_advance_ir import advance_ir_on_pr_merge


class DeployParityGuardTests(unittest.TestCase):
    def test_all_online_nodes_aligned_passes(self) -> None:
        payload = {
            "nodes": {
                "oracle-core": {"status": "online", "source_commit": "0b82b0eb12345678"},
                "vopc5750": {"status": "online", "runtime": {"source_commit": "0b82b0eb"}},
                "offline-box": {"status": "offline", "source_commit": "00000000"},
            }
        }
        report = evaluate_deploy_parity(target_sha="0b82b0eb1234567890abcdef", nodes_payload=payload)
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["aligned_count"], 2)
        self.assertEqual(report["drifted_count"], 0)
        self.assertEqual(report["skipped_offline_count"], 1)

    def test_drifted_or_unknown_online_node_fails(self) -> None:
        payload = {
            "nodes": {
                "oracle-core": {"status": "online", "source_commit": "0b82b0eb12345678"},
                "dqa03backup": {"status": "online", "source_commit": "aaaa1111"},
                "dqa03restore": {"status": "online", "source_commit": "unknown"},
            }
        }
        report = evaluate_deploy_parity(target_sha="0b82b0eb12345678", nodes_payload=payload)
        self.assertEqual(report["status"], "DEPLOY_DRIFT_DETECTED")
        self.assertEqual(report["aligned_count"], 1)
        self.assertEqual(report["drifted_count"], 2)


class PrMergeAdvanceIrTests(unittest.TestCase):
    @patch("scripts.pr_merge_advance_ir.advance_ir")
    @patch("scripts.pr_merge_advance_ir.inspect_ir")
    def test_dry_run_does_not_mutate(self, mock_inspect, mock_advance) -> None:
        mock_inspect.return_value = {
            "index_id": "idx-core-20261205T160621Z-43b97913",
            "ir_id": "ir_20261205T160621Z_43b97913",
            "goal": "收斂控制迴路",
            "next_action": "WBS-1",
        }
        out = advance_ir_on_pr_merge(
            pr_number=2430,
            pr_title="add wiring guard",
            merge_sha="6fe5575e99999999",
            dry_run=True,
        )
        self.assertEqual(out["status"], "DRY_RUN")
        self.assertTrue(out["new_ir_id"].endswith("_6fe5575e"))
        mock_advance.assert_not_called()

    @patch("scripts.pr_merge_advance_ir.advance_ir")
    @patch("scripts.pr_merge_advance_ir.inspect_ir")
    def test_idempotent_skip_when_sha_already_recorded(self, mock_inspect, mock_advance) -> None:
        mock_inspect.return_value = {
            "index_id": "idx-core-20261207T034000Z-6fe5575e",
            "ir_id": "ir_20261207T034000Z_6fe5575e",
            "goal": "收斂控制迴路",
            "next_action": "下一步",
        }
        out = advance_ir_on_pr_merge(
            pr_number=2430,
            pr_title="add wiring guard",
            merge_sha="6fe5575e99999999",
        )
        self.assertEqual(out["status"], "SKIPPED_ALREADY_RECORDED")
        mock_advance.assert_not_called()

    @patch("scripts.pr_merge_advance_ir.advance_ir")
    @patch("scripts.pr_merge_advance_ir.inspect_ir")
    def test_advances_ir_with_pr_decision_and_evidence(self, mock_inspect, mock_advance) -> None:
        mock_inspect.return_value = {
            "index_id": "idx-core-20261205T160621Z-43b97913",
            "ir_id": "ir_20261205T160621Z_43b97913",
            "goal": "收斂控制迴路",
            "next_action": "WBS-1",
        }
        mock_advance.return_value = {"ok": True}
        out = advance_ir_on_pr_merge(
            pr_number=2430,
            pr_title="add wiring guard",
            merge_sha="6fe5575e99999999",
        )
        self.assertEqual(out["status"], "ADVANCED")
        mock_advance.assert_called_once()
        kwargs = mock_advance.call_args.kwargs
        self.assertEqual(kwargs["decisions_append"], ["PR #2430 (6fe5575e) 合併：add wiring guard"])
        self.assertEqual(kwargs["evidence"][0]["kind"], "pr-merge-auto-advance")


if __name__ == "__main__":
    unittest.main()
