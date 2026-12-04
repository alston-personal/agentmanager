from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agentos_node.antigravity_one_hook import _load_atlas_avatar
from agentos_node.one_mcp import _load_universal_atlas_avatar, report_client_incident


class AtlasAvatarHydrationTests(unittest.TestCase):
    def test_universal_avatar_hydrates_topology_skills_memory_and_guardrails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            atlas_dir = root / "personas" / "system-atlas"
            atlas_dir.mkdir(parents=True, exist_ok=True)
            (atlas_dir / "pitfalls_guardrails.md").write_text("# Guardrails\nRule 1..6\n", encoding="utf-8")
            (atlas_dir / "system_topology_summary.md").write_text("# Topology\nagentos.milkcat.org\n", encoding="utf-8")
            (atlas_dir / "skills_index.md").write_text("# Skills\none_report_incident\n", encoding="utf-8")
            (atlas_dir / "consolidated_experiences.jsonl").write_text(
                json.dumps({"id": "exp-1", "summary": "Avoid hardcoded paths"}) + "\n",
                encoding="utf-8",
            )
            (root / "atlas").mkdir(parents=True, exist_ok=True)
            (root / "atlas" / "attention_queue.json").write_text(
                json.dumps({"top_attention_items": ["[task-1] sample"]}),
                encoding="utf-8",
            )

            avatar = _load_universal_atlas_avatar(data_root=root)
            hook_avatar = _load_atlas_avatar(root)

            self.assertEqual(avatar, hook_avatar)
            self.assertEqual(avatar["avatar_mode"], "atlas_fork_readonly_snapshot")
            self.assertIn("Rule 1..6", avatar["pitfalls_guardrails"])
            self.assertIn("agentos.milkcat.org", avatar["system_topology_summary"])
            self.assertIn("one_report_incident", avatar["skills_index"])
            self.assertEqual(len(avatar["recent_memory_excerpt"]), 1)
            self.assertEqual(avatar["top_attention_items"], ["[task-1] sample"])
            self.assertIn("ONE_KNOWLEDGE_GAP", avatar["self_awakening_rule"])

    def test_report_client_incident_writes_append_only_inbox_card(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = report_client_incident(
                title="Missing topology context on edge node",
                detail="Edge client could not find agentos.milkcat.org stack",
                category="knowledge_gap",
                reporter="vopc5750-codex",
                data_root=root,
            )
            self.assertTrue(result["accepted"])
            self.assertEqual(result["status"], "pending_triage")
            inbox_path = Path(result["inbox_path"])
            self.assertTrue(inbox_path.is_file())
            payload = json.loads(inbox_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["schema"], "agentos.atlas-incident/v1")
            self.assertEqual(payload["category"], "knowledge_gap")
            self.assertEqual(payload["reporter"], "vopc5750-codex")


if __name__ == "__main__":
    unittest.main()
