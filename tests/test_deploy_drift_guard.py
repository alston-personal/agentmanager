"""Unit tests for scripts/deploy_drift_guard.py."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from scripts.deploy_drift_guard import inspect_deploy_drift


class TestDeployDriftGuard(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data_root = self.root / "agent-data"
        self.systemd_dir = self.root / "systemd"
        self.systemd_dir.mkdir(parents=True)
        self.hooks_json = self.root / "hooks.json"
        self.sha = "33a75248af6de08ee36c6a9c6472c673fcd87add"
        self.old_sha = "0382790d02b355e20f0370a24b5a2a749f8e325e"

        rel_dir = self.data_root / "releases" / "core" / self.sha
        rel_dir.mkdir(parents=True)
        os.symlink(rel_dir, self.data_root / "releases" / "core" / "current")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_clean_converged_state_returns_ok(self) -> None:
        (self.systemd_dir / "os-chronos.service").write_text(
            f"[Service]\nWorkingDirectory={self.data_root}/releases/core/current\n",
            encoding="utf-8",
        )
        self.hooks_json.write_text(
            '{"agentos-one-preinvocation": {"PreInvocation": [{"command": "cd /repo && python -m agentos_node.antigravity_one_hook"}]}}',
            encoding="utf-8",
        )
        report = inspect_deploy_drift(
            expected_sha=self.sha,
            data_root=self.data_root,
            systemd_user_dir=self.systemd_dir,
            hooks_json_path=self.hooks_json,
        )
        self.assertEqual(report["status"], "OK")
        self.assertEqual(report["drift_count"], 0)

    def test_hardcoded_systemd_sha_triggers_drift(self) -> None:
        (self.systemd_dir / "os-chronos.service").write_text(
            f"[Service]\nWorkingDirectory={self.data_root}/releases/core/{self.old_sha}\n",
            encoding="utf-8",
        )
        report = inspect_deploy_drift(
            expected_sha=self.sha,
            data_root=self.data_root,
            systemd_user_dir=self.systemd_dir,
            hooks_json_path=self.hooks_json,
        )
        self.assertEqual(report["status"], "DEPLOY_DRIFT")
        self.assertEqual(report["drifts"][0]["kind"], "SYSTEMD_HARDCODED_RELEASE_SHA")

    def test_stale_hooks_json_triggers_drift(self) -> None:
        self.hooks_json.write_text(
            f'{{"command": "cd {self.data_root}/releases/core/{self.old_sha}"}}',
            encoding="utf-8",
        )
        report = inspect_deploy_drift(
            expected_sha=self.sha,
            data_root=self.data_root,
            systemd_user_dir=self.systemd_dir,
            hooks_json_path=self.hooks_json,
        )
        self.assertEqual(report["status"], "DEPLOY_DRIFT")
        self.assertEqual(report["drifts"][0]["kind"], "HOOKS_JSON_STALE_RELEASE_SHA")

    def test_stale_current_symlink_triggers_drift(self) -> None:
        old_dir = self.data_root / "releases" / "core" / self.old_sha
        old_dir.mkdir(parents=True)
        current_link = self.data_root / "releases" / "core" / "current"
        current_link.unlink()
        os.symlink(old_dir, current_link)

        report = inspect_deploy_drift(
            expected_sha=self.sha,
            data_root=self.data_root,
            systemd_user_dir=self.systemd_dir,
            hooks_json_path=self.hooks_json,
        )
        self.assertEqual(report["status"], "DEPLOY_DRIFT")
        self.assertEqual(report["drifts"][0]["kind"], "CORE_CURRENT_SYMLINK_DRIFT")


if __name__ == "__main__":
    unittest.main()
