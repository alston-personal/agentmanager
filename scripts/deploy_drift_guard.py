#!/usr/bin/env python3
"""AgentOS Core Deployment Drift Guard.

Detects drift between the repository HEAD commit and live runtime surfaces:
1. $AGENT_DATA_ROOT/releases/core/current symlink target vs HEAD
2. Systemd user units with hardcoded /releases/core/<sha> paths
3. Antigravity hooks.json with hardcoded /releases/core/<sha> paths

Exits 0 when converged (OK), or 1 when DEPLOY_DRIFT is detected.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

PINNED_RELEASE_RE = re.compile(r"/releases/core/([0-9a-f]{32,40})\b")


def _default_repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _default_data_root() -> Path:
    env_root = os.environ.get("AGENT_DATA_ROOT")
    if env_root:
        return Path(env_root)
    return _default_repo_root().parent / "agent-data"


def get_repo_head(repo_root: Path) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def inspect_deploy_drift(
    *,
    expected_sha: str,
    data_root: Path,
    systemd_user_dir: Path,
    hooks_json_path: Path,
) -> dict[str, Any]:
    drifts: list[dict[str, Any]] = []

    current_link = data_root / "releases" / "core" / "current"
    current_target: str | None = None
    if current_link.exists() or current_link.is_symlink():
        resolved = str(current_link.resolve())
        current_target = resolved
        if not resolved.endswith(f"/{expected_sha}") and not resolved.endswith(f"\\{expected_sha}"):
            drifts.append(
                {
                    "kind": "CORE_CURRENT_SYMLINK_DRIFT",
                    "path": str(current_link),
                    "expected_sha": expected_sha,
                    "actual_target": resolved,
                }
            )
    else:
        drifts.append(
            {
                "kind": "CORE_CURRENT_SYMLINK_MISSING",
                "path": str(current_link),
                "expected_sha": expected_sha,
            }
        )

    if systemd_user_dir.is_dir():
        for unit_path in sorted(systemd_user_dir.glob("*.service")):
            try:
                content = unit_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            matches = sorted(set(PINNED_RELEASE_RE.findall(content)))
            if matches:
                drifts.append(
                    {
                        "kind": "SYSTEMD_HARDCODED_RELEASE_SHA",
                        "unit": unit_path.name,
                        "path": str(unit_path),
                        "pinned_shas": matches,
                        "remediation": "Replace hardcoded /releases/core/<sha> with /releases/core/current",
                    }
                )

    if hooks_json_path.is_file():
        try:
            hooks_content = hooks_json_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            hooks_content = ""
        matches = sorted(set(PINNED_RELEASE_RE.findall(hooks_content)))
        stale_matches = [sha for sha in matches if sha != expected_sha]
        if stale_matches:
            drifts.append(
                {
                    "kind": "HOOKS_JSON_STALE_RELEASE_SHA",
                    "path": str(hooks_json_path),
                    "pinned_shas": stale_matches,
                    "expected_sha": expected_sha,
                }
            )

    status = "OK" if not drifts else "DEPLOY_DRIFT"
    return {
        "schema": "agentos.deploy-drift-guard/v1",
        "status": status,
        "expected_sha": expected_sha,
        "core_current_target": current_target,
        "drift_count": len(drifts),
        "drifts": drifts,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check AgentOS Core deployment drift.")
    parser.add_argument("--repo-root", type=Path, default=_default_repo_root())
    parser.add_argument("--data-root", type=Path, default=_default_data_root())
    parser.add_argument(
        "--systemd-user-dir",
        type=Path,
        default=Path.home() / ".config" / "systemd" / "user",
    )
    parser.add_argument(
        "--hooks-json",
        type=Path,
        default=Path.home() / ".gemini" / "config" / "hooks.json",
    )
    parser.add_argument("--expected-sha", type=str, default=None)
    args = parser.parse_args(argv)

    expected_sha = args.expected_sha or get_repo_head(args.repo_root)
    report = inspect_deploy_drift(
        expected_sha=expected_sha,
        data_root=args.data_root,
        systemd_user_dir=args.systemd_user_dir,
        hooks_json_path=args.hooks_json,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "OK" else 1


if __name__ == "__main__":
    sys.exit(main())
