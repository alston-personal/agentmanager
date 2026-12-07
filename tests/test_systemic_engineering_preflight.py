"""Systemic engineering admission guard: risk classification and negative cases."""
import unittest

from scripts.systemic_engineering_preflight import (
    classify,
    validate_manifest,
    validate_review_receipt,
    SCHEMA,
    REVIEW_RECEIPT_SCHEMA,
)


def example():
    return {
        "schema": SCHEMA,
        "change_id": "GOV-20261122-SYSTEMIC-PREFLIGHT",
        "goal": "Prevent high-risk incremental patching before inventory",
        "risk_tier": "high",
        "phase": "implementation",
        "status": "in-progress",
        "scope_inventory": ["Core release and execution surfaces"],
        "existing_capabilities": ["AGENTS.md, governance directory, engineering authority"],
        "authority_map": ["GitHub human approval / ONE canonical runtime authority"],
        "failure_modes": ["parallel writers bypass preflight"],
        "implementation_plan": ["PR-local CI admission guard"],
        "verification_plan": ["negative unit tests and PR CI"],
        "rollback_plan": ["revert guard through protected PR approval"],
        "unknowns": ["Oracle deployment acceptance remains separate"],
        "reviewers": ["human protected-branch approver required"],
        "evidence_refs": ["docs/governance/decisions/GOV-2026-09-17-001-discovery-cost-reuse-floor.md"],
        "ready_for_implementation": True,
        "review_status": "reviewed",
    }


class PreflightTests(unittest.TestCase):
    def test_high_risk_sources_and_lightweight_docs(self):
        self.assertEqual(classify(["agentos_node/action_relay.py"]), "high")
        self.assertEqual(classify([".github/workflows/engineering-authority.yml"]), "high")
        self.assertEqual(classify(["AGENTS.md"]), "high")
        self.assertEqual(classify(["docs/design-notes.md"]), "standard")
        self.assertEqual(classify(["tests/test_math.py"]), "standard")

    def test_valid_complete_manifest(self):
        self.assertEqual(validate_manifest(example(), ["agentos_node/action_relay.py"]), [])

    def test_incomplete_or_unreviewed_manifest(self):
        for field in ("scope_inventory", "existing_capabilities", "authority_map",
                      "failure_modes", "implementation_plan", "verification_plan",
                      "rollback_plan", "unknowns", "reviewers", "evidence_refs"):
            with self.subTest(field=field):
                data = example()
                data[field] = []
                self.assertTrue(validate_manifest(data, ["agent_core/runtime_dispatcher.py"]))
        data = example()
        data["review_status"] = "pending"
        self.assertIn("review_not_recorded",
                      validate_manifest(data, ["agent_core/runtime_dispatcher.py"]))
        data = example()
        data["phase"] = "inventory"
        self.assertIn("invalid_implementation_phase",
                      validate_manifest(data, ["agent_core/runtime_dispatcher.py"]))

    def test_proposal_can_be_recorded_before_implementation(self):
        data = example()
        data.update(phase="design", status="proposed", ready_for_implementation=False,
                    review_status="pending")
        self.assertEqual(validate_manifest(data, ["AGENTS.md"]), [])

    def test_no_self_certified_empty_evidence(self):
        data = example()
        data["authority_map"] = ["unknown"]
        self.assertIn("unresolved_authority",
                      validate_manifest(data, ["agentos_node/action_relay.py"]))

    def test_claw_one_review_receipt_validation(self):
        receipt = {
            "schema": REVIEW_RECEIPT_SCHEMA,
            "receipt_id": "rcpt-claw-2425-001",
            "repo": "alston-personal/agentmanager",
            "pr_number": 2425,
            "head_sha": "4e03636735db0de67b1679a9f1e86d2cafa7895d",
            "preflight_digest": "sha256:abcdef123456",
            "author_principals": ["executor:antigravity-gemini"],
            "reviewer_principal": "executor:claw-independent",
            "reviewer_role": "sector.claw",
            "reviewer_session_id": "sess-claw-001",
            "verdict": "PASS",
        }
        data = example()
        data["review_mode"] = "claw_one_receipt"
        data["review_receipt"] = receipt
        self.assertEqual(validate_manifest(data, ["agent_core/ir_relation_index.py"]), [])

        # Negative: self-review must be rejected fail-closed
        self_review = dict(receipt, reviewer_principal="executor:antigravity-gemini")
        self.assertIn("self_review_forbidden", validate_review_receipt(self_review))

        # Negative: non-PASS verdict or invalid SHA must be rejected
        bad_verdict = dict(receipt, verdict="REQUEST_CHANGES", head_sha="shortsha")
        errs = validate_review_receipt(bad_verdict)
        self.assertIn("review_receipt_not_pass", errs)
        self.assertIn("invalid_receipt_head_sha", errs)


if __name__ == "__main__":
    unittest.main()
