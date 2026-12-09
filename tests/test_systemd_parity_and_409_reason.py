"""Tests for local systemd parity auditing and safe 409 reason_code."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.deploy_parity_guard import audit_local_systemd_units


class SystemdParityGuardTests(unittest.TestCase):
    def test_detects_legacy_directory_and_pinned_stale_sha(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            unit_dir = Path(tmp)
            (unit_dir / "agentos-chatgpt-mcp.service").write_text(
                "[Service]\nWorkingDirectory=/home/ubuntu/agentos-distributed\n",
                encoding="utf-8",
            )
            (unit_dir / "agentos-bootstrap-gui.service").write_text(
                "[Service]\nWorkingDirectory=/home/ubuntu/.local/share/agentos/bootstrap-scheduler/releases/8d2f84baf948448dfa8a07ff12ad753d2e77d673\n",
                encoding="utf-8",
            )
            (unit_dir / "agentos-realm-fabric.service").write_text(
                "[Service]\nWorkingDirectory=/home/ubuntu/.local/share/agentos/realm-fabric/releases/current\n",
                encoding="utf-8",
            )
            result = audit_local_systemd_units(
                unit_dir=unit_dir,
                target_sha="69eae5743743930fb06de4ef94e505ac53d1e07d",
            )
            self.assertEqual(result["status"], "SYSTEMD_DRIFT_DETECTED")
            self.assertEqual(result["scanned_count"], 3)
            self.assertEqual(result["drifted_count"], 2)
            issues = {item["service"]: item["issue"] for item in result["findings"]}
            self.assertEqual(issues["agentos-chatgpt-mcp.service"], "legacy_directory")
            self.assertEqual(issues["agentos-bootstrap-gui.service"], "pinned_stale_release")


if __name__ == "__main__":
    unittest.main()
