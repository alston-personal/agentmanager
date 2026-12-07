import json
import tempfile
import unittest
from pathlib import Path

from agent_core.ir_relation_index import (
    INDEXER_VERSION,
    IR_GRAPH_SCHEMA,
    build_ir_relation_graph,
    extract_ir_concepts,
    load_or_rebuild_ir_graph,
    project_canonical_ir,
)


class TestIRRelationIndex(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_root = Path(self.temp_dir.name)
        self.proj_dir = self.data_root / "projects" / "demo-proj"
        self.cont_dir = self.proj_dir / "continuity"
        self.cont_dir.mkdir(parents=True, exist_ok=True)

        self.mock_ir = {
            "canonical_ir": {
                "project_id": "demo-proj",
                "ir_id": "ir_demo_gen1",
                "goal": "建立 Nginx 反向代理與安全憑證 0600 防線",
                "decisions": [
                    "完成 Nginx 路由設定並通過 http 200 驗證",
                    "修訂小說章節矛盾並支援反白註解",
                    "設定 .env 權限為 0600 防止 token 洩漏",
                ],
                "pending_tasks": [
                    "任務 1: 部署 Nginx 站點",
                    "任務 2: 撰寫單元測試",
                ],
            }
        }
        (self.cont_dir / "latest.json").write_text(json.dumps(self.mock_ir), encoding="utf-8")

        # 建立另一個專案（模擬 Mio 決策共用 persona/continuation 等概念）
        mio_cont = self.data_root / "projects" / "mio-persona" / "continuity"
        mio_cont.mkdir(parents=True, exist_ok=True)
        mio_ir = {
            "canonical_ir": {
                "project_id": "mio-persona",
                "ir_id": "ir_mio_gen1",
                "goal": "Mio 生活事件與 Nginx 圖片快取",
                "decisions": [
                    "成功將 life_events_pool.json 接入 persona_post_intent_generator.py 並設定 nginx",
                ],
                "pending_tasks": ["發布 Mio 貼文"],
            }
        }
        (mio_cont / "latest.json").write_text(json.dumps(mio_ir), encoding="utf-8")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_concept_extraction(self):
        concepts = extract_ir_concepts("檢查 nginx 403 錯誤與 curl http 200 連通")
        self.assertIn("web_routing_and_gateway", concepts)

    def test_graph_build_with_version_and_fingerprint(self):
        graph = build_ir_relation_graph(self.data_root)
        self.assertEqual(graph["schema"], IR_GRAPH_SCHEMA)
        self.assertEqual(graph["indexer_version"], INDEXER_VERSION)
        self.assertTrue(graph["source_fingerprint"].startswith("sha256:"))
        self.assertGreater(graph["stats"]["node_count"], 0)
        self.assertGreater(graph["stats"]["edge_count"], 0)

    def test_project_isolation_blocks_cross_project_pollution(self):
        raw = self.mock_ir["canonical_ir"]
        proj = project_canonical_ir(raw, query_intent="nginx 路由與網路連通", data_root=self.data_root)

        self.assertEqual(proj["schema_version"], "agentos.projected-ir/v1")
        self.assertEqual(proj["project_id"], "demo-proj")
        self.assertEqual(proj["current_task"], "任務 1: 部署 Nginx 站點")
        recalled = proj["recalled_relevant_decisions"]
        self.assertTrue(any("Nginx" in d for d in recalled))
        # 嚴格零跨專案污染：Mio 決策絕不可混入 demo-proj
        self.assertFalse(any("life_events_pool" in d for d in recalled))

    def test_missing_or_conflicting_project_id_fails_closed(self):
        raw_missing = dict(self.mock_ir["canonical_ir"])
        raw_missing.pop("project_id", None)
        proj_missing = project_canonical_ir(raw_missing, query_intent="nginx", data_root=self.data_root)
        self.assertIsNone(proj_missing["project_id"])
        self.assertEqual(proj_missing["recalled_relevant_decisions"], [])

        raw = self.mock_ir["canonical_ir"]
        proj_conflict = project_canonical_ir(
            raw,
            query_intent="nginx",
            data_root=self.data_root,
            expected_project_id="other-proj",
        )
        self.assertEqual(proj_conflict["recalled_relevant_decisions"], [])

    def test_zero_limit_and_no_match_return_empty_without_fallback(self):
        raw = self.mock_ir["canonical_ir"]
        proj_zero = project_canonical_ir(
            raw, query_intent="nginx", data_root=self.data_root, max_recalled_decisions=0
        )
        self.assertEqual(proj_zero["recalled_relevant_decisions"], [])

        proj_nomatch = project_canonical_ir(
            raw, query_intent="完全不相關的量子力學實驗", data_root=self.data_root
        )
        self.assertEqual(proj_nomatch["recalled_relevant_decisions"], [])

    def test_cross_generation_dedup_and_stable_ranking(self):
        gen2 = {
            "canonical_ir": {
                "project_id": "demo-proj",
                "ir_id": "ir_demo_gen2",
                "decisions": [
                    "完成 Nginx 路由設定並通過 http 200 驗證",  # 與 gen1 重複
                    "Nginx gateway reverse proxy port 檢查完成",  # 命中更多詞元
                ],
            }
        }
        (self.cont_dir / "gen2.json").write_text(json.dumps(gen2), encoding="utf-8")

        raw = self.mock_ir["canonical_ir"]
        proj1 = project_canonical_ir(
            raw, query_intent="nginx gateway reverse proxy port", data_root=self.data_root
        )
        proj2 = project_canonical_ir(
            raw, query_intent="nginx gateway reverse proxy port", data_root=self.data_root
        )
        recalled = proj1["recalled_relevant_decisions"]
        self.assertEqual(recalled, proj2["recalled_relevant_decisions"])
        # 跨世代重複決策必須去重
        self.assertEqual(len(recalled), len(set(recalled)))
        # 高分決策排在第一位
        self.assertIn("gateway reverse proxy", recalled[0])

    def test_corrupt_cache_rebuilds_safely(self):
        cache_file = self.data_root / "knowledge" / "ir_relation_graph.json"
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text("{corrupt json", encoding="utf-8")

        graph = load_or_rebuild_ir_graph(self.data_root)
        self.assertEqual(graph["schema"], IR_GRAPH_SCHEMA)
        self.assertEqual(graph["indexer_version"], INDEXER_VERSION)
        self.assertGreater(graph["stats"]["node_count"], 0)

    def test_preinvocation_hook_wires_projected_ir(self):
        from agentos_node.antigravity_one_hook import _build_projected_ir

        raw = self.mock_ir["canonical_ir"]
        proj = _build_projected_ir(raw, self.data_root, query_intent="nginx 路由")
        self.assertEqual(proj["schema_version"], "agentos.projected-ir/v1")
        self.assertEqual(proj["projection_mode"], "dynamic_lazy_hydrated")
        self.assertEqual(proj["current_task"], "任務 1: 部署 Nginx 站點")
        self.assertFalse(any("life_events_pool" in d for d in proj["recalled_relevant_decisions"]))


if __name__ == "__main__":
    unittest.main()
