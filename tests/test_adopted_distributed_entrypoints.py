"""Regression tests for adopted distributed entrypoints under scripts/."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


class AdoptedDistributedEntrypointsTests(unittest.TestCase):
    def _run_python(self, args: list[str], *, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["PYTHONPATH"] = str(REPO_ROOT)
        if env_extra:
            env.update(env_extra)
        return subprocess.run(
            [sys.executable, *args],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )

    def test_provider_bridge_help_avoids_scripts_agentos_node_shadowing(self) -> None:
        result = self._run_python(["scripts/provider_bridge.py", "--help"])
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("usage: provider_bridge.py", result.stdout)

    def test_agentos_node_daemon_imports_cleanly_from_scripts_dir(self) -> None:
        code = (
            "import runpy, sys; "
            "sys.path.insert(0, str(__import__('pathlib').Path('scripts').resolve())); "
            "ns = runpy.run_path('scripts/agentos_node_daemon.py', run_name='not_main'); "
            "assert callable(ns['main'])"
        )
        result = self._run_python(["-c", code])
        self.assertEqual(result.returncode, 0, msg=result.stderr)

    def test_agentos_mcp_server_fails_on_missing_env_not_import_shadowing(self) -> None:
        result = self._run_python(
            ["scripts/agentos_mcp_server.py"],
            env_extra={
                "AGENTOS_CONTROL_PLANE_URL": "",
                "AGENTOS_CHATGPT_CLIENT_TOKEN": "",
            },
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("ModuleNotFoundError", result.stderr)
        self.assertIn("AGENTOS_CONTROL_PLANE_URL is required", result.stderr)


if __name__ == "__main__":
    unittest.main()
