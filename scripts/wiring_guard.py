#!/usr/bin/env python3
"""AgentOS WBS-1 接線守衛（Wiring Guard）。

防止「已合併未接線（Merged-but-Unwired）」模組進入主幹：
凡在 ``agent_core/`` 下新增或受檢之 Python 模組，必須滿足下列條件之一：
1. 在非測試之 Runtime 原始碼目錄中存在外部引用；或
2. 於檔案前 30 行內明確宣告 ``# agentos: standalone`` 或
   ``# agentos: wiring-exempt`` 並說明用途。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Iterable, Sequence

RUNTIME_SEARCH_ROOTS: tuple[str, ...] = (
    "agent_core",
    "agentos_node",
    "scripts",
    "capabilities",
    "mcp_servers",
    "dashboard",
)

STANDALONE_MARKER_RE = re.compile(
    r"^\s*#\s*agentos:\s*(standalone|wiring-exempt)\b",
    re.IGNORECASE,
)

EXCLUDED_BASENAMES = {"__init__.py", "__main__.py"}


def _iter_runtime_files(repo_root: Path) -> list[Path]:
    files: list[Path] = []
    for rel_root in RUNTIME_SEARCH_ROOTS:
        root_dir = repo_root / rel_root
        if not root_dir.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(root_dir):
            dirnames[:] = [
                d
                for d in dirnames
                if d not in {"__pycache__", ".git", "node_modules", ".next", "venv", ".venv"}
            ]
            for fn in filenames:
                if fn.endswith((".py", ".ts", ".tsx", ".js", ".mjs", ".sh", ".ps1")):
                    files.append(Path(dirpath) / fn)
    return files


def _has_standalone_marker(file_path: Path, max_lines: int = 30) -> bool:
    try:
        with file_path.open("r", encoding="utf-8", errors="ignore") as fh:
            for idx, line in enumerate(fh):
                if idx >= max_lines:
                    break
                if STANDALONE_MARKER_RE.search(line):
                    return True
    except OSError:
        return False
    return False


def _git_added_core_modules(repo_root: Path, base_ref: str) -> list[Path]:
    cmd = [
        "git",
        "-C",
        str(repo_root),
        "diff",
        "--name-only",
        "--diff-filter=A",
        f"{base_ref}...HEAD",
        "--",
        "agent_core/*.py",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"無法透過 git diff 取得相對於 {base_ref} 的新增模組：{proc.stderr.strip()}"
        )
    paths: list[Path] = []
    for line in proc.stdout.splitlines():
        rel = line.strip()
        if not rel:
            continue
        p = repo_root / rel
        if p.is_file() and p.name not in EXCLUDED_BASENAMES:
            paths.append(p)
    return sorted(paths)


def _all_core_modules(repo_root: Path) -> list[Path]:
    core_dir = repo_root / "agent_core"
    if not core_dir.is_dir():
        return []
    return sorted(
        p
        for p in core_dir.glob("*.py")
        if p.is_file() and p.name not in EXCLUDED_BASENAMES
    )


def inspect_wiring(
    repo_root: Path,
    target_modules: Sequence[Path],
) -> dict[str, object]:
    """檢查指定之 ``agent_core`` 模組是否已接線至 Runtime 或宣告 standalone。"""
    runtime_files = _iter_runtime_files(repo_root)
    contents: dict[Path, str] = {}
    for rf in runtime_files:
        try:
            contents[rf] = rf.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            contents[rf] = ""

    wired: list[dict[str, object]] = []
    standalone: list[str] = []
    unwired: list[str] = []

    for mod_path in target_modules:
        rel_mod = mod_path.relative_to(repo_root).as_posix()
        mod_name = mod_path.stem
        if _has_standalone_marker(mod_path):
            standalone.append(rel_mod)
            continue

        pattern = re.compile(rf"\b{re.escape(mod_name)}\b")
        referrers: list[str] = []
        resolved_mod = mod_path.resolve()
        for rf, text in contents.items():
            if rf.resolve() == resolved_mod:
                continue
            if pattern.search(text):
                referrers.append(rf.relative_to(repo_root).as_posix())

        if referrers:
            wired.append(
                {
                    "module": rel_mod,
                    "referrer_count": len(referrers),
                    "sample_referrers": sorted(referrers)[:5],
                }
            )
        else:
            unwired.append(rel_mod)

    return {
        "schema": "agentos.wiring-guard/v1",
        "checked_count": len(target_modules),
        "wired_count": len(wired),
        "standalone_count": len(standalone),
        "unwired_count": len(unwired),
        "status": "PASS" if not unwired else "FAIL",
        "unwired_modules": unwired,
        "standalone_modules": standalone,
        "wired_modules": wired,
    }


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="AgentOS 接線守衛：防範 agent_core 出現已合併未接線（0 外部引用）模組。"
    )
    parser.add_argument(
        "--repo-root",
        default=str(Path(__file__).resolve().parent.parent),
        help="專案根目錄路徑（預設為腳本所在倉庫根目錄）。",
    )
    parser.add_argument(
        "--base",
        default=None,
        help="Git 基準參考（例如 origin/main），僅檢查相對於基準新增的 agent_core 模組。",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="全量掃描所有 agent_core/*.py 模組。",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="以 JSON 格式輸出檢查結果。",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    repo_root = Path(args.repo_root).resolve()

    if args.base and not args.all:
        targets = _git_added_core_modules(repo_root, args.base)
    else:
        targets = _all_core_modules(repo_root)

    report = inspect_wiring(repo_root, targets)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"[wiring_guard] status={report['status']} "
            f"checked={report['checked_count']} "
            f"wired={report['wired_count']} "
            f"standalone={report['standalone_count']} "
            f"unwired={report['unwired_count']}"
        )
        if report["unwired_modules"]:
            print("未接線模組（無外部 Runtime 引用且未宣告 # agentos: standalone）：")
            for mod in report["unwired_modules"]:
                print(f"  - {mod}")

    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
