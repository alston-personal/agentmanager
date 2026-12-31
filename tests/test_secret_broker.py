"""Unit tests for Central Secret Broker, Realm HTTP endpoints, and Thin Client secret CLI."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from agent_core.env_store import set_env
from agent_core.node_registry import NodeRegistry
from agent_core.realm_fabric import RealmFabricStore
from agent_core.realm_server import RealmRequestHandler
from agent_core.secret_broker import SecretBroker
from agentos_node.client_cli import main as client_cli_main
from agentos_node.thin_client import NodeIdentity, ThinClient, ThinClientPolicy
from agentos_node.thin_client_transport import ClientConfig


class SecretBrokerCoreTests(unittest.TestCase):
    def test_fail_closed_grant_resolve_revoke_and_zero_leak_audit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env_file = root / ".env"
            set_env("TESTRAIL_USERNAME", "qa@example.com", env_file=env_file)
            set_env("TESTRAIL_API_KEY", "super-secret-tr-key", env_file=env_file)
            set_env("GITHUB_TOKEN", "ghp-do-not-leak", env_file=env_file)

            broker = SecretBroker(data_root=root / "data", env_file=env_file)

            # Fail-Closed: 未授權節點一律拒絕
            self.assertEqual(broker.list_granted_keys("dqa03"), [])
            with self.assertRaises(PermissionError):
                broker.resolve_secrets("dqa03", ["TESTRAIL_API_KEY"])

            # 授權指定 keys
            broker.grant_keys("dqa03", ["TESTRAIL_USERNAME", "TESTRAIL_API_KEY"], note="TestRail MCP")
            self.assertEqual(broker.list_granted_keys("dqa03"), ["TESTRAIL_API_KEY", "TESTRAIL_USERNAME"])

            # 可讀取授權鍵
            res = broker.resolve_secrets("dqa03", ["TESTRAIL_USERNAME", "TESTRAIL_API_KEY"])
            self.assertEqual(res["secrets"]["TESTRAIL_USERNAME"], "qa@example.com")
            self.assertEqual(res["secrets"]["TESTRAIL_API_KEY"], "super-secret-tr-key")
            self.assertEqual(res["missing"], [])

            # 未授權鍵（GITHUB_TOKEN）仍被攔截
            with self.assertRaises(PermissionError):
                broker.resolve_secrets("dqa03", ["GITHUB_TOKEN"])

            # 撤銷後立即失效
            broker.revoke_keys("dqa03", ["TESTRAIL_API_KEY"])
            with self.assertRaises(PermissionError):
                broker.resolve_secrets("dqa03", ["TESTRAIL_API_KEY"])

            # 稽核日誌存在且絕不包含明文密鑰值
            audit_text = broker.audit_path.read_text(encoding="utf-8")
            self.assertIn('"node_id": "dqa03"', audit_text)
            self.assertNotIn("super-secret-tr-key", audit_text)
            self.assertNotIn("ghp-do-not-leak", audit_text)


class SecretBrokerHttpAndClientCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.data_root = self.root / "data"
        self.env_file = self.root / ".env"
        set_env("TESTRAIL_URL", "https://dqa03.example/testrail", env_file=self.env_file)
        set_env("TESTRAIL_USERNAME", "qa@example.com", env_file=self.env_file)
        set_env("TESTRAIL_API_KEY", "tr-api-secret-xyz", env_file=self.env_file)
        set_env("PRIVATE_ADMIN_KEY", "admin-only-secret", env_file=self.env_file)
        for k in ("TESTRAIL_URL", "TESTRAIL_USERNAME", "TESTRAIL_API_KEY", "PRIVATE_ADMIN_KEY"):
            os.environ.pop(k, None)

        registry = NodeRegistry(self.data_root / "realm" / "nodes.json")
        self.fabric = RealmFabricStore(self.data_root / "realm" / "fabric.json", node_registry=registry)
        self.fabric.initialize_realm("realm-test")
        invite = self.fabric.create_invite(expires_minutes=10)
        manifest = ThinClient(NodeIdentity("realm-test", "dqa03"), ThinClientPolicy()).capability_manifest()
        enrolled = self.fabric.enroll(
            invite_id=invite["invite_id"],
            code=invite["code"],
            manifest=manifest,
        )
        self.node_token = enrolled["node_token"]

        self.broker = SecretBroker(data_root=self.data_root, env_file=self.env_file)
        self.broker.grant_keys("dqa03", ["TESTRAIL_URL", "TESTRAIL_USERNAME", "TESTRAIL_API_KEY"])

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), RealmRequestHandler)
        self.server.fabric = self.fabric  # type: ignore[attr-defined]
        self.server.secret_broker = self.broker  # type: ignore[attr-defined]
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

        self.config_path = self.root / "client.json"
        ClientConfig(
            one_url=f"http://127.0.0.1:{self.port}",
            realm_id="realm-test",
            node_id="dqa03",
            node_token=self.node_token,
        ).save(self.config_path)

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self._tmp.cleanup()

    def test_client_cli_secret_list_get_exec_and_deny(self) -> None:
        # 1. secret list
        with mock.patch("sys.stdout") as fake_out:
            rc = client_cli_main(["--config", str(self.config_path), "secret", "list"])
            self.assertEqual(rc, 0)
            printed = "".join(call.args[0] for call in fake_out.write.call_args_list)
            self.assertIn("TESTRAIL_API_KEY", printed)
            self.assertNotIn("tr-api-secret-xyz", printed)

        # 2. secret get (authorized)
        with mock.patch("sys.stdout") as fake_out:
            rc = client_cli_main(["--config", str(self.config_path), "secret", "get", "TESTRAIL_USERNAME"])
            self.assertEqual(rc, 0)
            printed = "".join(call.args[0] for call in fake_out.write.call_args_list)
            self.assertEqual(printed.strip(), "qa@example.com")

        # 3. secret get (unauthorized -> non-zero)
        with mock.patch("sys.stderr") as fake_err:
            rc = client_cli_main(["--config", str(self.config_path), "secret", "get", "PRIVATE_ADMIN_KEY"])
            self.assertEqual(rc, 2)
            err_text = "".join(call.args[0] for call in fake_err.write.call_args_list)
            self.assertIn("PermissionError", err_text)

        # 4. secret exec (in-memory injection only, no disk write)
        marker = self.root / "exec_probe.json"
        probe_code = (
            "import json, os, pathlib; "
            f"pathlib.Path({str(marker)!r}).write_text("
            "json.dumps({'u': os.environ.get('TESTRAIL_USERNAME'), 'k': os.environ.get('TESTRAIL_API_KEY'), 'a': os.environ.get('PRIVATE_ADMIN_KEY')}))"
        )
        rc = client_cli_main([
            "--config", str(self.config_path),
            "secret", "exec", "--",
            sys.executable, "-c", probe_code,
        ])
        self.assertEqual(rc, 0)
        observed = json.loads(marker.read_text(encoding="utf-8"))
        self.assertEqual(observed["u"], "qa@example.com")
        self.assertEqual(observed["k"], "tr-api-secret-xyz")
        self.assertIsNone(observed["a"])


if __name__ == "__main__":
    unittest.main()
