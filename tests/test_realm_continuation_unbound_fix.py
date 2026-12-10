"""Regression test ensuring RealmHandler.do_GET does not shadow resolve_active_continuation."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

REALM_SERVER_PATH = Path(__file__).resolve().parent.parent / "agent_core" / "realm_server.py"


class RealmContinuationUnboundFixTests(unittest.TestCase):
    def test_do_get_does_not_locally_shadow_continuation_helpers(self) -> None:
        tree = ast.parse(REALM_SERVER_PATH.read_text(encoding="utf-8"))
        do_get = next(
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == "do_GET"
        )
        local_imports: set[str] = set()
        for sub in ast.walk(do_get):
            if isinstance(sub, ast.ImportFrom):
                for alias in sub.names:
                    local_imports.add(alias.asname or alias.name)
            elif isinstance(sub, ast.Import):
                for alias in sub.names:
                    local_imports.add(alias.asname or alias.name)
        for forbidden in ("resolve_active_continuation", "active_continuation_identity", "Path", "os"):
            self.assertNotIn(
                forbidden,
                local_imports,
                f"do_GET must not locally import/shadow {forbidden}",
            )


if __name__ == "__main__":
    unittest.main()
