"""Unit tests for Thin Client Atlas PreInvocation hook & auto-provisioning."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from agentos_node.client_cli import _run_atlas_hook
from agentos_node.onboarding import provision_host_surfaces


class TestThinClientAtlasHook(unittest.TestCase):
    def test_provision_host_surfaces_writes_atlas_hook(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)
            cfg_path = fake_home / "client.json"
            with mock.patch("agentos_node.onboarding.Path.home", return_value=fake_home):
                res = provision_host_surfaces(
                    node_id="vopc5750",
                    realm_id="realm-alston",
                    config_path=cfg_path,
                )
            self.assertEqual(res["antigravity"], "PROVISIONED")
            self.assertEqual(res["antigravity_hook"], "PROVISIONED")
            self.assertEqual(res["codex"], "PROVISIONED")
            self.assertEqual(res["claude"], "PROVISIONED")
            hooks_file = fake_home / ".gemini" / "config" / "hooks.json"
            self.assertTrue(hooks_file.exists())
            data = json.loads(hooks_file.read_text(encoding="utf-8"))
            cmd = data["agentos-one-preinvocation"]["PreInvocation"][0]["command"]
            self.assertIn("atlas-hook", cmd)
            self.assertIn("sys.path.insert", cmd)
            self.assertIn("system.atlas", (fake_home / ".codex" / "AGENTS.md").read_text(encoding="utf-8"))
            self.assertIn("system.atlas", (fake_home / ".claude" / "CLAUDE.md").read_text(encoding="utf-8"))

    def test_provision_host_surfaces_preserves_oracle_local_hook(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)
            hooks_file = fake_home / ".gemini" / "config" / "hooks.json"
            hooks_file.parent.mkdir(parents=True, exist_ok=True)
            original = {
                "agentos-one-preinvocation": {
                    "PreInvocation": [
                        {"command": "python -m agentos_node.antigravity_one_hook", "type": "command"}
                    ],
                    "enabled": True,
                }
            }
            hooks_file.write_text(json.dumps(original), encoding="utf-8")
            with mock.patch("agentos_node.onboarding.Path.home", return_value=fake_home):
                res = provision_host_surfaces(
                    node_id="oracle-core-node",
                    realm_id="realm-alston",
                    config_path=fake_home / "client.json",
                )
            self.assertEqual(res["antigravity_hook"], "PRESERVED_ORACLE_LOCAL")
            after = json.loads(hooks_file.read_text(encoding="utf-8"))
            self.assertEqual(after, original)

    def test_run_atlas_hook_outputs_system_message(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "client.json"
            cfg_path.write_text(
                json.dumps(
                    {
                        "one_url": "https://one.example.test",
                        "node_id": "vopc5750",
                        "realm_id": "realm-alston",
                        "node_token": "tok-test",
                    }
                ),
                encoding="utf-8",
            )
            fake_resp = mock.MagicMock()
            fake_resp.__enter__.return_value.read.return_value = json.dumps(
                {"role_avatar": {"role_id": "system.atlas", "mission": "Closure Owner"}}
            ).encode("utf-8")

            buf = io.StringIO()
            with mock.patch("urllib.request.urlopen", return_value=fake_resp):
                with redirect_stdout(buf):
                    rc = _run_atlas_hook(cfg_path)
            self.assertEqual(rc, 0)
            out = json.loads(buf.getvalue())
            self.assertIn("systemMessage", out)
            self.assertIn("system.atlas", out["systemMessage"])

    def test_run_atlas_hook_fails_open_when_missing_config(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = _run_atlas_hook(Path("/nonexistent/client.json"))
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(buf.getvalue()), {})


if __name__ == "__main__":
    unittest.main()
