#!/usr/bin/env python3
"""AgentOS Deploy Parity 守衛（防範「有實作沒部署」漂移）。

比對主幹目標 SHA（預設為 ``origin/main`` 或 ``HEAD``）與 Realm 註冊之線上節點
（``nodes.json``）所回報的 ``source_commit``，偵測版本落後或 ``unknown`` 節點，
並輸出標準化 ``agentos.deploy-parity-report/v1`` 報告。
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
import subprocess
import sys
from typing import Any, Iterable

REPO_ROOT = Path(__file__).resolve().parent.parent


def _resolve_target_sha(repo_root: Path, ref: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", ref],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"無法解析目標 Git 參考 {ref}：{proc.stderr.strip()}")
    return proc.stdout.strip()


def _sha_matches(target_sha: str, deployed_sha: str) -> bool:
    t = target_sha.strip().lower()
    d = deployed_sha.strip().lower()
    if not t or not d or d == "unknown":
        return False
    min_len = min(len(t), len(d))
    if min_len < 7:
        return False
    return t.startswith(d) or d.startswith(t)


def evaluate_deploy_parity(
    *,
    target_sha: str,
    nodes_payload: dict[str, Any],
) -> dict[str, Any]:
    """比對線上節點回報之 source_commit 與 target_sha。"""
    raw_nodes = nodes_payload.get("nodes")
    if isinstance(raw_nodes, dict):
        items = list(raw_nodes.items())
    elif isinstance(raw_nodes, list):
        items = [(str(n.get("node_id") or idx), n) for idx, n in enumerate(raw_nodes) if isinstance(n, dict)]
    else:
        items = []

    aligned: list[dict[str, str]] = []
    drifted: list[dict[str, str]] = []
    skipped_offline: list[str] = []

    for node_id, info in items:
        if not isinstance(info, dict):
            continue
        status = str(info.get("status") or "unknown").lower()
        if status not in {"online", "live", "active"}:
            skipped_offline.append(node_id)
            continue

        runtime = info.get("runtime") if isinstance(info.get("runtime"), dict) else {}
        deployed_sha = str(
            info.get("source_commit")
            or runtime.get("source_commit")
            or "unknown"
        )
        entry = {
            "node_id": node_id,
            "status": status,
            "deployed_sha": deployed_sha,
            "target_sha": target_sha[:12],
        }
        if _sha_matches(target_sha, deployed_sha):
            aligned.append(entry)
        else:
            drifted.append(entry)

    return {
        "schema": "agentos.deploy-parity-report/v1",
        "target_sha": target_sha,
        "status": "PASS" if not drifted else "DEPLOY_DRIFT_DETECTED",
        "aligned_count": len(aligned),
        "drifted_count": len(drifted),
        "skipped_offline_count": len(skipped_offline),
        "aligned_nodes": aligned,
        "drifted_nodes": drifted,
        "skipped_offline_nodes": sorted(skipped_offline),
    }


_RELEASE_SHA_RE = re.compile(r"/releases/(?:[^/\s]+/)?([0-9a-f]{32,40})\b")
_WD_RE = re.compile(r"^WorkingDirectory=(.+)$", re.MULTILINE)


def audit_local_systemd_units(
    *,
    unit_dir: Path,
    target_sha: str,
) -> dict[str, Any]:
    """Audit local user systemd units for legacy directories or pinned stale release SHAs."""
    findings: list[dict[str, str]] = []
    scanned = 0
    if unit_dir.is_dir():
        for unit_file in sorted(unit_dir.glob("agentos-*.service")):
            scanned += 1
            text = unit_file.read_text(encoding="utf-8", errors="ignore")
            dropin_dir = unit_dir / f"{unit_file.name}.d"
            if dropin_dir.is_dir():
                for dropin in sorted(dropin_dir.glob("*.conf")):
                    text += "\n" + dropin.read_text(encoding="utf-8", errors="ignore")
            wds = _WD_RE.findall(text)
            effective_wd = wds[-1].strip() if wds else ""
            if "agentos-distributed" in effective_wd:
                findings.append(
                    {
                        "service": unit_file.name,
                        "issue": "legacy_directory",
                        "detail": effective_wd,
                    }
                )
                continue
            match = _RELEASE_SHA_RE.search(effective_wd)
            if match and not _sha_matches(target_sha, match.group(1)):
                findings.append(
                    {
                        "service": unit_file.name,
                        "issue": "pinned_stale_release",
                        "deployed_sha": match.group(1)[:12],
                        "target_sha": target_sha[:12],
                    }
                )
    return {
        "schema": "agentos.local-systemd-parity/v1",
        "unit_dir": str(unit_dir),
        "scanned_count": scanned,
        "drifted_count": len(findings),
        "status": "PASS" if not findings else "SYSTEMD_DRIFT_DETECTED",
        "findings": findings,
    }


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="檢查線上節點部署版本（source_commit）是否與主幹 SHA 對齊。"
    )
    parser.add_argument("--target-sha", default=None, help="指定目標 Commit SHA（預設讀取 --ref）。")
    parser.add_argument("--ref", default="origin/main", help="Git 參考名稱（預設 origin/main）。")
    parser.add_argument(
        "--nodes-file",
        default=None,
        help="節點註冊檔路徑（預設 $AGENT_DATA_ROOT/realm/nodes.json）。",
    )
    parser.add_argument("--json", action="store_true", help="以 JSON 格式輸出報告。")
    parser.add_argument(
        "--check-local-systemd",
        action="store_true",
        help="同步檢查本機 ~/.config/systemd/user/agentos-*.service 是否存在舊目錄或寫死舊版 SHA。",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    target_sha = args.target_sha or _resolve_target_sha(REPO_ROOT, args.ref)
    data_root = Path(os.environ.get("AGENT_DATA_ROOT", "/home/ubuntu/agent-data"))
    nodes_path = Path(args.nodes_file) if args.nodes_file else (data_root / "realm" / "nodes.json")

    if not nodes_path.is_file():
        report = {
            "schema": "agentos.deploy-parity-report/v1",
            "target_sha": target_sha,
            "status": "NODES_FILE_MISSING",
            "nodes_file": str(nodes_path),
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 2

    nodes_payload = json.loads(nodes_path.read_text(encoding="utf-8"))
    report = evaluate_deploy_parity(target_sha=target_sha, nodes_payload=nodes_payload)
    if args.check_local_systemd:
        systemd_report = audit_local_systemd_units(
            unit_dir=Path.home() / ".config/systemd/user",
            target_sha=target_sha,
        )
        report["local_systemd"] = systemd_report
        if systemd_report["drifted_count"] > 0:
            report["status"] = "DEPLOY_DRIFT_DETECTED"

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"[deploy_parity_guard] status={report['status']} "
            f"target={target_sha[:8]} "
            f"aligned={report['aligned_count']} "
            f"drifted={report['drifted_count']} "
            f"offline_skipped={report['skipped_offline_count']}"
        )
        for d in report["drifted_nodes"]:
            print(f"  - DRIFT {d['node_id']}: deployed={d['deployed_sha']} != target={d['target_sha']}")
        if args.check_local_systemd and "local_systemd" in report:
            sr = report["local_systemd"]
            print(f"[local_systemd] status={sr['status']} scanned={sr['scanned_count']} drifted={sr['drifted_count']}")
            for item in sr["findings"]:
                print(f"  - SYSTEMD_DRIFT {item['service']}: {item['issue']} ({item.get('deployed_sha') or item.get('detail')})")

    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
