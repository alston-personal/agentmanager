"""Tests for Atlas Daily Digest script (scripts/atlas_daily_digest.py)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from scripts import atlas_daily_digest as digest_mod


class AtlasDailyDigestTest(unittest.TestCase):
    def test_collect_large_logs_and_zeus_and_ir_and_conversations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Large log
            logs_dir = root / "logs"
            logs_dir.mkdir(parents=True)
            big = logs_dir / "huge.log"
            big.write_bytes(b"x" * 2048)
            large = digest_mod.collect_large_logs(root, threshold_bytes=1024)
            self.assertEqual(len(large), 1)
            self.assertEqual(large[0]["name"], "huge.log")

            # Zeus gatekeeper log
            zlog = root / "projects" / "zeus-writer" / "logs" / "gatekeeper_tick.log"
            zlog.parent.mkdir(parents=True)
            zlog.write_text('{"decision": "COMPLETED_OR_NO_NEXT_CHAPTER", "reason": "No draft"}', encoding="utf-8")
            zeus = digest_mod.collect_zeus_status(root)
            self.assertEqual(zeus["decision"], "COMPLETED_OR_NO_NEXT_CHAPTER")

            # Canonical IR
            ir_file = root / "projects" / "agentos-core" / "continuity" / "latest.json"
            ir_file.parent.mkdir(parents=True)
            ir_file.write_text(
                json.dumps(
                    {
                        "project_id": "agentos-core",
                        "ir_id": "ir_test",
                        "next_action": "Fix P1",
                        "pending_tasks": ["Task A", "Task B"],
                    }
                ),
                encoding="utf-8",
            )
            ir = digest_mod.collect_canonical_ir_summary(root)
            self.assertEqual(ir["pending_count"], 2)
            self.assertEqual(ir["next_action"], "Fix P1")

            # Conversations with clickable conversation:// links
            brain = root / "brain"
            conv = brain / "11111111-2222-3333-4444-555555555555" / ".system_generated" / "logs"
            conv.mkdir(parents=True)
            (conv / "transcript.jsonl").write_text(
                '{"text": "<USER_REQUEST>\\n全面健檢測試對話\\n</USER_REQUEST>"}',
                encoding="utf-8",
            )
            convs = digest_mod.collect_recent_conversations(brain, days=7, limit=5)
            self.assertEqual(len(convs), 1)
            self.assertEqual(convs[0]["title"], "全面健檢測試對話")
            self.assertEqual(convs[0]["link"], "conversation://11111111-2222-3333-4444-555555555555")

    def test_render_markdown_includes_alerts_and_conversation_links(self) -> None:
        md = digest_mod.render_markdown(
            {
                "generated_at": "2026-12-08T01:00:00Z",
                "has_alert": True,
                "failed_services": ["agentos-remote-backup.service"],
                "public_sites": [{"url": "https://agentos.milkcat.org/health", "status": 200, "ok": True}],
                "large_logs": [{"name": "realm-fabric.log", "size_gb": 3.6}],
                "zeus_writer": {"decision": "COMPLETED_OR_NO_NEXT_CHAPTER", "reason": "No draft"},
                "open_prs": [{"number": 2424, "title": "Fix Windows join", "isDraft": False}],
                "canonical_ir": {"pending_count": 1, "next_action": "Fix P1", "pending_tasks": ["Task A"]},
                "recent_conversations": [
                    {
                        "conversation_id": "abc",
                        "title": "測試對話",
                        "updated_at": "2026-12-08 01:00 UTC",
                        "link": "conversation://abc",
                    }
                ],
            }
        )
        self.assertIn("agentos-remote-backup.service", md)
        self.assertIn("realm-fabric.log", md)
        self.assertIn("#2424", md)
        self.assertIn("[測試對話](conversation://abc)", md)


if __name__ == "__main__":
    unittest.main()
