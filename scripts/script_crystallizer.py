#!/usr/bin/env python3
"""
AgentOS Script Crystallizer（推理結晶為腳本產生器）

將 AI 推理驗證後的確定性步驟清單，自動編譯為：
1. 0-token 可重複執行的確定性 Python 腳本（內建 --dry-run 與 heal_runner 例外自癒）
2. 對應的 unittest 測試骨架
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _sanitize_name(name: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9_]+", "_", name.strip()).strip("_").lower()
    if not clean or clean[0].isdigit():
        raise ValueError(f"無效的腳本名稱: {name!r}（須為英數底線且不可數字開頭）")
    return clean


def _validate_steps(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(steps, list) or not steps:
        raise ValueError("steps 必須為非空 list")
    validated = []
    for idx, item in enumerate(steps):
        if not isinstance(item, dict):
            raise ValueError(f"第 {idx + 1} 步必須是 dict")
        step_name = str(item.get("name") or f"step_{idx + 1}").strip()
        cmd = item.get("command")
        if not isinstance(cmd, list) or not cmd or not all(isinstance(x, str) for x in cmd):
            raise ValueError(f"步驟 {step_name!r} 的 command 必須是非空字串陣列")
        validated.append({"name": step_name, "command": cmd})
    return validated


def render_crystallized_script(name: str, description: str, steps: list[dict[str, Any]]) -> str:
    steps_literal = json.dumps(steps, ensure_ascii=False, indent=4)
    return f'''#!/usr/bin/env python3
"""
Crystallized Script: {name}
Description: {description}

由 AgentOS Script Crystallizer 生成：
- 平常執行：0 token 確定性腳本。
- 遇到非預期失敗：透過 scripts.heal_runner 自動喚醒 LLM 診斷並寫入審計帳本。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

_DEFAULT_REPO_ROOT = Path(os.environ.get("AGENTOS_REPO_ROOT") or {str(PROJECT_ROOT)!r})
for _candidate in (Path(__file__).resolve().parent.parent, _DEFAULT_REPO_ROOT):
    if (_candidate / "scripts" / "heal_runner.py").is_file() and str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from scripts.heal_runner import run_command_with_heal

STEPS: list[dict[str, Any]] = {steps_literal}


def execute_steps(*, dry_run: bool = False, dry_run_llm: bool = False) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for step in STEPS:
        if dry_run:
            results.append({{"step": step["name"], "command": step["command"], "status": "DRY_RUN"}})
            continue
        receipt = run_command_with_heal(
            step["command"],
            task_name=f"{name}:{{step['name']}}",
            dry_run_llm=dry_run_llm,
        )
        results.append(receipt)
        if receipt["status"] != "OK":
            break
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description={description!r})
    parser.add_argument("--dry-run", action="store_true", help="僅列印將執行的確定性步驟，不實際執行")
    parser.add_argument("--dry-run-llm", action="store_true", help="失敗時不實際呼叫 LLM（測試用）")
    parser.add_argument("--json", action="store_true", dest="as_json", help="輸出 JSON 結果")
    args = parser.parse_args(argv)

    results = execute_steps(dry_run=args.dry_run, dry_run_llm=args.dry_run_llm)
    if args.as_json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for r in results:
            print(f"[{{r.get('step') or r.get('task_name')}}] status={{r['status']}}")

    failed = any(r["status"] not in {{"OK", "DRY_RUN"}} for r in results)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def render_test_skeleton(name: str, script_rel_module: str) -> str:
    return f'''import unittest

import {script_rel_module} as crystallized_mod


class TestCrystallized_{name}(unittest.TestCase):
    def test_dry_run_lists_all_steps(self):
        results = crystallized_mod.execute_steps(dry_run=True)
        self.assertEqual(len(results), len(crystallized_mod.STEPS))
        self.assertTrue(all(r["status"] == "DRY_RUN" for r in results))


if __name__ == "__main__":
    unittest.main()
'''


def crystallize(
    *,
    name: str,
    description: str,
    steps: list[dict[str, Any]],
    output_dir: Path | None = None,
    tests_dir: Path | None = None,
) -> dict[str, str]:
    clean_name = _sanitize_name(name)
    validated_steps = _validate_steps(steps)

    out_dir = output_dir or (PROJECT_ROOT / "scripts" / "crystallized")
    tst_dir = tests_dir or (PROJECT_ROOT / "tests")
    out_dir.mkdir(parents=True, exist_ok=True)
    tst_dir.mkdir(parents=True, exist_ok=True)

    script_path = out_dir / f"{clean_name}.py"
    test_path = tst_dir / f"test_crystallized_{clean_name}.py"

    script_code = render_crystallized_script(clean_name, description, validated_steps)
    script_path.write_text(script_code, encoding="utf-8")

    try:
        rel = script_path.resolve().relative_to(PROJECT_ROOT.resolve())
        module_name = ".".join(rel.with_suffix("").parts)
    except ValueError:
        module_name = clean_name

    test_code = render_test_skeleton(clean_name, module_name)
    test_path.write_text(test_code, encoding="utf-8")

    return {
        "name": clean_name,
        "script_path": str(script_path),
        "test_path": str(test_path),
        "steps_count": str(len(validated_steps)),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="將推理步驟結晶為 0-token 自癒腳本與測試骨架。")
    parser.add_argument("--name", required=True, help="結晶腳本名稱（英數底線）")
    parser.add_argument("--description", required=True, help="腳本用途說明")
    parser.add_argument("--steps-json", required=True, help="步驟 JSON 陣列")
    parser.add_argument("--output-dir", type=Path, default=None, help="腳本輸出目錄（預設 scripts/crystallized）")
    parser.add_argument("--tests-dir", type=Path, default=None, help="測試輸出目錄（預設 tests）")
    args = parser.parse_args(argv)

    steps = json.loads(args.steps_json)
    result = crystallize(
        name=args.name,
        description=args.description,
        steps=steps,
        output_dir=args.output_dir,
        tests_dir=args.tests_dir,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
