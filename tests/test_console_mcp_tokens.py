"""Tests for Realm Console MCP Bearer Token issuance, listing, revocation, and verification."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from agent_core.client_auth import ClientTokenStore, DEFAULT_IDE_PERMISSIONS, DEFAULT_MCP_PERMISSIONS
from agent_core.companion_web import render_my_one_html
from agent_core.distributed_control_plane import DistributedControlPlane
from agent_core.distributed_gateway import DistributedGatewayServer, DistributedGatewayService


class ConsoleMcpTokensTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "control_plane.sqlite3"
        self.store = DistributedControlPlane(str(self.db_path))
        self.service = DistributedGatewayService(self.store)
        self.server = DistributedGatewayServer(("127.0.0.1", 0), self.service, token="root-test-token")
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmpdir.cleanup()

    def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict]:
        req_headers = {"Host": "agentos.milkcat.org"}
        if headers:
            req_headers.update(headers)
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            req_headers["Content-Type"] = "application/json"
        req = Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=req_headers, method=method)
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_client_token_store_list_and_revoke_by_id_isolated_by_subject(self) -> None:
        tokens = ClientTokenStore(self.store)
        issued_a = tokens.issue("realm:realm-a:mcp", label="claude-a", permissions=DEFAULT_MCP_PERMISSIONS)
        issued_b = tokens.issue("realm:realm-b:mcp", label="claude-b", permissions=DEFAULT_MCP_PERMISSIONS)

        listed_a = tokens.list_tokens(subject="realm:realm-a:mcp")
        self.assertEqual(len(listed_a), 1)
        self.assertEqual(listed_a[0]["tokenId"], issued_a["tokenId"])
        self.assertNotIn("token", listed_a[0])
        self.assertTrue(listed_a[0]["active"])

        # Cross-subject revoke must fail
        self.assertFalse(tokens.revoke_by_id(issued_a["tokenId"], subject="realm:realm-b:mcp"))
        self.assertIsNotNone(tokens.principal(issued_a["token"]))

        # Same-subject revoke succeeds
        self.assertTrue(tokens.revoke_by_id(issued_a["tokenId"], subject="realm:realm-a:mcp"))
        self.assertIsNone(tokens.principal(issued_a["token"]))
        self.assertIsNotNone(tokens.principal(issued_b["token"]))

    def test_console_mcp_token_lifecycle_and_verify_endpoint(self) -> None:
        fake_owner = (200, {"ok": True, "realm_id": "realm-alston", "role": "owner"})
        with patch("agent_core.distributed_gateway.account_virtual_one", return_value=fake_owner):
            # 1. Cross-origin POST is rejected
            code, payload = self._request(
                "POST",
                "/v1/account/virtual-one/mcp-tokens",
                body={"label": "evil", "ttl_days": 30},
                headers={"Origin": "https://evil.example"},
            )
            self.assertEqual(code, 403)
            self.assertEqual(payload["error"], "invalid_origin")

            # 2. Issue token
            code, issued = self._request(
                "POST",
                "/v1/account/virtual-one/mcp-tokens",
                body={"label": "claude-cloud", "ttl_days": 30},
                headers={"Origin": "https://agentos.milkcat.org"},
            )
            self.assertEqual(code, 201)
            self.assertTrue(issued["ok"])
            self.assertTrue(issued["token"].startswith("agc_"))
            self.assertEqual(issued["mcp_endpoint"], "https://agentos.milkcat.org/mcp")

            # 3. Verify via /v1/auth/mcp-verify
            code, verified = self._request(
                "GET",
                "/v1/auth/mcp-verify",
                headers={"Authorization": f"Bearer {issued['token']}"},
            )
            self.assertEqual(code, 200)
            self.assertTrue(verified["ok"])
            self.assertEqual(verified["label"], "claude-cloud")

            # 4. IDE token without mcp.connect permission is rejected by /v1/auth/mcp-verify
            ide_token = self.server.client_tokens.issue(
                "github:alston", label="ide", permissions=DEFAULT_IDE_PERMISSIONS
            )
            code, _ = self._request(
                "GET",
                "/v1/auth/mcp-verify",
                headers={"Authorization": f"Bearer {ide_token['token']}"},
            )
            self.assertEqual(code, 401)

            # 5. List tokens does not expose plaintext
            code, listed = self._request("GET", "/v1/account/virtual-one/mcp-tokens")
            self.assertEqual(code, 200)
            self.assertEqual(len(listed["tokens"]), 1)
            self.assertNotIn("token", listed["tokens"][0])

            # 6. Revoke token
            code, revoked = self._request(
                "POST",
                "/v1/account/virtual-one/mcp-tokens/revoke",
                body={"token_id": issued["tokenId"]},
                headers={"Origin": "https://agentos.milkcat.org"},
            )
            self.assertEqual(code, 200)
            self.assertTrue(revoked["revoked"])

            # 7. Revoked token is rejected by /v1/auth/mcp-verify
            code, _ = self._request(
                "GET",
                "/v1/auth/mcp-verify",
                headers={"Authorization": f"Bearer {issued['token']}"},
            )
            self.assertEqual(code, 401)

    def test_my_one_html_includes_mcp_token_console_controls(self) -> None:
        html = render_my_one_html()
        self.assertIn("mcp-tokens-section", html)
        self.assertIn("issue-mcp-token", html)
        self.assertIn("/v1/account/virtual-one/mcp-tokens", html)


if __name__ == "__main__":
    unittest.main()
