"""WBS-1 接線守衛（scripts/wiring_guard.py）單元測試。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.wiring_guard import inspect_wiring


class WiringGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "agent_core").mkdir(parents=True)
        (self.root / "scripts").mkdir(parents=True)
        (self.root / "tests").mkdir(parents=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_wired_module_passes(self) -> None:
        mod = self.root / "agent_core" / "wired_feature.py"
        mod.write_text("def run():\n    return 1\n", encoding="utf-8")
        caller = self.root / "scripts" / "entrypoint.py"
        caller.write_text("from agent_core import wired_feature\n", encoding="utf-8")

        report = inspect_wiring(self.root, [mod])
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["wired_count"], 1)
        self.assertEqual(report["unwired_count"], 0)

    def test_unwired_module_fails_even_if_tested(self) -> None:
        mod = self.root / "agent_core" / "orphan_feature.py"
        mod.write_text("def run():\n    return 2\n", encoding="utf-8")
        # 僅被測試引用不算完成 Runtime 接線
        test_file = self.root / "tests" / "test_orphan.py"
        test_file.write_text("from agent_core import orphan_feature\n", encoding="utf-8")

        report = inspect_wiring(self.root, [mod])
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["unwired_modules"], ["agent_core/orphan_feature.py"])

    def test_standalone_marker_passes(self) -> None:
        mod = self.root / "agent_core" / "standalone_cli.py"
        mod.write_text(
            "# agentos: standalone - 獨立診斷工具\ndef main():\n    pass\n",
            encoding="utf-8",
        )

        report = inspect_wiring(self.root, [mod])
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["standalone_count"], 1)
        self.assertEqual(report["unwired_count"], 0)


if __name__ == "__main__":
    unittest.main()
