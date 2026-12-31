"""Unit tests for Cross-Node Knowledge Mesh Phase 1 (Schema, Storage, Dedup, HTTP Endpoints)."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from agent_core.cross_node_mesh import (
    CrossNodeMeshStore,
    L1_SCHEMA_VERSION,
    MESH_QUERY_RESULT_VERSION,
    NODE_QUERY_CONTRACT_VERSION,
    RECEIPT_SCHEMA_VERSION,
    build_node_query_request,
    node_query_contract_spec,
    validate_l1_ir,
)
from agent_core.node_registry import NodeRegistry
from agent_core.realm_fabric import RealmFabricStore
from agent_core.realm_server import RealmHTTPServer


def _sample_l1_payload(**overrides):
    base = {
        "schema_version": L1_SCHEMA_VERSION,
        "event_id": "evt-vopc5750-001",
        "ir_id": "IR-CROSS-NODE-MESH-20261214",
        "node_id": "vopc5750",
        "conv_id": "conv-f629bfcf",
        "project": "agentos-core",
        "updated_at": "2026-12-14T09:20:00+08:00",
        "summary": "定義 PLCA 四層快取架構與跨節點知識互通規格。",
        "decisions": ["L0 留本機，L1/L2/L3 同步至 ONE Hub"],
        "lessons": ["禁止直接灌入原始對話至中心"],
        "todos": ["完成 Phase 1 接收端點與 Schema 定稿"],
        "related_files": ["agent_core/cross_node_mesh.py"],
        "sanitized": True,
    }
    base.update(overrides)
    return base


class CrossNodeMeshStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.store = CrossNodeMeshStore(Path(self._tmp.name))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_l1_ingest_and_version_dedup(self) -> None:
        r1 = self.store.ingest_l1(_sample_l1_payload(), authenticated_node_id="vopc5750")
        self.assertEqual(r1["schema_version"], RECEIPT_SCHEMA_VERSION)
        self.assertEqual(r1["status"], "accepted")
        self.assertEqual(r1["version"], 1)

        # Same content with new event_id -> deduplicated
        r2 = self.store.ingest_l1(
            _sample_l1_payload(event_id="evt-vopc5750-002"),
            authenticated_node_id="vopc5750",
        )
        self.assertEqual(r2["status"], "deduplicated")
        self.assertEqual(r2["version"], 1)

        # Updated summary -> version 2 accepted
        r3 = self.store.ingest_l1(
            _sample_l1_payload(event_id="evt-vopc5750-003", summary="更新摘要內容"),
            authenticated_node_id="vopc5750",
        )
        self.assertEqual(r3["status"], "accepted")
        self.assertEqual(r3["version"], 2)

        snapshots = self.store.query_l1_snapshots(project="agentos-core")
        self.assertEqual(len(snapshots), 1)
        self.assertEqual(snapshots[0]["version"], 2)
        self.assertEqual(snapshots[0]["source_tag"], "[vopc5750 | 2026-12-14 | L1-Hub-Snapshot]")

    def test_l1_rejects_raw_l0_and_secrets(self) -> None:
        with self.assertRaises(ValueError):
            validate_l1_ir(_sample_l1_payload(raw_transcript="user: hello"))

        with self.assertRaises(ValueError):
            validate_l1_ir(_sample_l1_payload(summary="token is ghp_1234567890abcdefghijklmno"))

        with self.assertRaises(PermissionError):
            validate_l1_ir(_sample_l1_payload(node_id="other-node"), expected_node_id="vopc5750")

    def test_l2_and_l3_ingest_and_offline_query(self) -> None:
        l2_receipt = self.store.ingest_l2_delta(
            {
                "event_id": "evt-l2-001",
                "node_id": "vopc5750",
                "updated_at": "2026-12-14T09:25:00+08:00",
                "entries": [
                    {
                        "ir_id": "IR-CROSS-NODE-MESH-20261214",
                        "conv_id": "conv-f629bfcf",
                        "project": "agentos-core",
                        "summary_snippet": "PLCA 四層快取與離線降級快照",
                        "keywords": ["PLCA", "mesh", "snapshot"],
                    }
                ],
            },
            authenticated_node_id="vopc5750",
        )
        self.assertEqual(l2_receipt["status"], "accepted")
        self.assertEqual(l2_receipt["accepted_entries"], 1)

        hits = self.store.query_l2_snapshots(query="PLCA snapshot", project="agentos-core")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["source_tag"], "[vopc5750 | 2026-12-14 | L2-Hub-Snapshot]")

        l3_receipt = self.store.ingest_l3_catalog(
            {
                "event_id": "evt-l3-001",
                "node_id": "vopc5750",
                "updated_at": "2026-12-14T09:26:00+08:00",
                "projects": [
                    {
                        "project": "agentos-core",
                        "ir_count": 3,
                        "latest_ir_id": "IR-CROSS-NODE-MESH-20261214",
                        "latest_updated_at": "2026-12-14T09:20:00+08:00",
                        "topics": ["mesh", "realm"],
                    }
                ],
            },
            authenticated_node_id="vopc5750",
        )
        self.assertEqual(l3_receipt["status"], "accepted")
        catalog = self.store.query_l3_catalog(project="agentos-core")
        self.assertEqual(catalog["node_count"], 1)
        self.assertEqual(catalog["nodes"][0]["node_id"], "vopc5750")

    def test_node_query_contract_validation(self) -> None:
        spec = node_query_contract_spec()
        self.assertEqual(spec["schema_version"], NODE_QUERY_CONTRACT_VERSION)
        self.assertEqual(
            set(spec["interfaces"].keys()),
            {"node.search", "node.get_ir", "node.get_raw_slice", "node.ping_catalog"},
        )
        req = build_node_query_request("node.get_raw_slice", conv_id="c1", start_line=1, end_line=50)
        self.assertEqual(req["end_line"], 50)
        with self.assertRaises(ValueError):
            build_node_query_request("node.get_raw_slice", conv_id="c1", start_line=1, end_line=500)
        with self.assertRaises(ValueError):
            build_node_query_request("node.get_ir")

    def test_query_mesh_live_fanout_and_offline_degradation(self) -> None:
        # Seed offline node (dqa03backup) + online node (vopc5750) in L3 & L2
        self.store.ingest_l3_catalog(
            {
                "event_id": "evt-l3-vopc",
                "node_id": "vopc5750",
                "projects": [{"project": "agentos-core", "ir_count": 1}],
            },
            authenticated_node_id="vopc5750",
        )
        self.store.ingest_l3_catalog(
            {
                "event_id": "evt-l3-dqa",
                "node_id": "dqa03backup",
                "projects": [{"project": "agentos-core", "ir_count": 1}],
            },
            authenticated_node_id="dqa03backup",
        )
        self.store.ingest_l2_delta(
            {
                "event_id": "evt-l2-dqa",
                "node_id": "dqa03backup",
                "entries": [
                    {
                        "ir_id": "IR-DQA-001",
                        "project": "agentos-core",
                        "summary_snippet": "PLCA 離線備份節點快照",
                        "keywords": ["PLCA", "backup"],
                        "updated_at": "2026-12-13T10:00:00Z",
                    }
                ],
            },
            authenticated_node_id="dqa03backup",
        )

        def fake_live_fetcher(target_node: str, action: str, payload: dict):
            if target_node == "vopc5750" and action == "node.search":
                return {
                    "items": [
                        {
                            "ir_id": "IR-VOPC-LIVE",
                            "project": "agentos-core",
                            "summary_snippet": "PLCA 即時在線查詢結果",
                            "updated_at": "2026-12-14T09:40:00Z",
                        }
                    ]
                }
            raise RuntimeError("unreachable")

        res = self.store.query_mesh(
            query="PLCA",
            project="agentos-core",
            mode="search",
            online_nodes={"vopc5750"},
            live_fetcher=fake_live_fetcher,
        )
        self.assertEqual(res["schema_version"], MESH_QUERY_RESULT_VERSION)
        self.assertEqual(res["live_nodes"], ["vopc5750"])
        self.assertEqual(len(res["degraded_nodes"]), 1)
        self.assertEqual(res["degraded_nodes"][0]["node_id"], "dqa03backup")
        self.assertEqual(res["count"], 2)
        tags = {item["source_tag"] for item in res["items"]}
        self.assertIn("[vopc5750 | 2026-12-14 | L2-Live]", tags)
        self.assertIn("[dqa03backup | 2026-12-13 | L2-Hub-Snapshot]", tags)


class CrossNodeMeshHTTPTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._old_data_root = os.environ.get("AGENT_DATA_ROOT")
        os.environ["AGENT_DATA_ROOT"] = self._tmp.name

        root = Path(self._tmp.name)
        registry = NodeRegistry(path=root / "nodes.json")
        self.fabric = RealmFabricStore(path=root / "fabric.json", node_registry=registry)
        self.fabric.initialize_realm("realm-test")
        invite = self.fabric.create_invite(label="vopc5750", expires_minutes=10)
        enrolled = self.fabric.enroll(
            invite_id=invite["invite_id"],
            code=invite["code"],
            manifest={
                "schema": "agentos.node-manifest/v0.1",
                "realm_id": "realm-test",
                "node_id": "vopc5750",
                "role": "client",
                "hostname": "vopc5750",
                "platform": "windows",
                "platform_release": "11",
                "capabilities": ["cognition.interactive"],
                "tool_presence": {},
                "surface_inventory": {"surfaces": []},
            },
        )
        self.node_token = enrolled["node_token"]

        self.server = RealmHTTPServer(("127.0.0.1", 0), self.fabric)
        self.port = self.server.server_address[1]
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self._thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self._thread.join(timeout=2)
        if self._old_data_root is None:
            os.environ.pop("AGENT_DATA_ROOT", None)
        else:
            os.environ["AGENT_DATA_ROOT"] = self._old_data_root
        self._tmp.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None, token: str | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=headers, method=method)
        with urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_http_push_and_query_roundtrip(self) -> None:
        status, res = self._req("POST", "/v1/mesh/l1", _sample_l1_payload(), token=self.node_token)
        self.assertEqual(status, 200)
        self.assertTrue(res["ok"])
        self.assertEqual(res["receipt"]["status"], "accepted")

        status, res_l3 = self._req(
            "POST",
            "/v1/mesh/l3",
            {
                "event_id": "evt-http-l3-1",
                "node_id": "vopc5750",
                "projects": [{"project": "agentos-core", "ir_count": 1, "latest_ir_id": "IR-CROSS-NODE-MESH-20261214"}],
            },
            token=self.node_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(res_l3["receipt"]["layer"], "L3")

        status, cat = self._req("GET", "/v1/mesh/catalog?caller_node_id=vopc5750&project=agentos-core", token=self.node_token)
        self.assertEqual(status, 200)
        self.assertEqual(cat["catalog"]["node_count"], 1)

        status, l1 = self._req("GET", "/v1/mesh/snapshots/l1?caller_node_id=vopc5750&project=agentos-core", token=self.node_token)
        self.assertEqual(status, 200)
        self.assertEqual(l1["count"], 1)

        status, contract = self._req("GET", "/v1/mesh/contract")
        self.assertEqual(status, 200)
        self.assertIn("node.search", contract["contract"]["interfaces"])

        status, mesh_res = self._req(
            "POST",
            "/v1/mesh/query",
            {"caller_node_id": "vopc5750", "mode": "get_ir", "project": "agentos-core"},
            token=self.node_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(mesh_res["result"]["count"], 1)

        # Unauthenticated push must fail
        with self.assertRaises(HTTPError) as ctx:
            self._req("POST", "/v1/mesh/l1", _sample_l1_payload(), token="wrong-token")
        self.assertIn(ctx.exception.code, (401, 403))

        # Phase 3: Event Bus HTTP roundtrip (auto-emitted from POST /v1/mesh/l1 + explicit POST /v1/mesh/events)
        status, ev_list = self._req(
            "GET",
            "/v1/mesh/events?caller_node_id=vopc5750&project=agentos-core",
            token=self.node_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(ev_list["count"], 1)
        self.assertEqual(ev_list["events"][0]["event_type"], "mesh.ir.updated")

        status, ev_post = self._req(
            "POST",
            "/v1/mesh/events",
            {
                "node_id": "vopc5750",
                "event_type": "mesh.catalog.updated",
                "project": "agentos-core",
                "summary": "Catalog refreshed on vopc5750",
            },
            token=self.node_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(ev_post["event"]["event_type"], "mesh.catalog.updated")

        status, ev_filtered = self._req(
            "GET",
            "/v1/mesh/events?caller_node_id=vopc5750&project=agentos-core&exclude_node_id=oracle-hub",
            token=self.node_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(ev_filtered["count"], 2)


class CrossNodeMeshPhase3EventBusTests(unittest.TestCase):
    def test_event_bus_and_preinvocation_hint(self) -> None:
        from agentos_node.antigravity_one_hook import _build_cross_node_mesh_hint

        with tempfile.TemporaryDirectory() as tmp:
            store = CrossNodeMeshStore(tmp)
            # No events yet -> hook returns None
            self.assertIsNone(
                _build_cross_node_mesh_hint(Path(tmp), project_id="agentos-core", current_node_id="oracle-hub")
            )

            # Ingest L1 from vopc5750 -> auto-emits mesh.ir.updated
            r1 = store.ingest_l1(_sample_l1_payload(), authenticated_node_id="vopc5750")
            self.assertEqual(r1["status"], "accepted")
            # Duplicate ingest must NOT emit a second event
            r2 = store.ingest_l1(_sample_l1_payload(), authenticated_node_id="vopc5750")
            self.assertEqual(r2["status"], "deduplicated")

            events = store.list_events(project="agentos-core")
            self.assertEqual(events["count"], 1)

            # Current node is oracle-hub -> sees vopc5750 update
            hint = _build_cross_node_mesh_hint(Path(tmp), project_id="agentos-core", current_node_id="oracle-hub")
            self.assertIsNotNone(hint)
            self.assertTrue(hint["has_updates"])
            self.assertEqual(hint["update_count"], 1)
            self.assertEqual(hint["nodes"], ["vopc5750"])
            self.assertIn("one_query_mesh", hint["hint_text"])

            # Current node is vopc5750 itself -> excluded, returns None
            self.assertIsNone(
                _build_cross_node_mesh_hint(Path(tmp), project_id="agentos-core", current_node_id="vopc5750")
            )


if __name__ == "__main__":
    unittest.main()
