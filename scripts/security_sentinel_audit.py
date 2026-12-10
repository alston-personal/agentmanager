#!/usr/bin/env python3
"""AgentOS Security Sentinel Audit (P1).

定期執行主機基線（SSH / UFW）、依賴漏洞（pip-audit）與公開端點檢查，
產出標準化 `agentos.security-sentinel-report/v1` 報告寫入
`$AGENT_DATA_ROOT/runtime/security_sentinel_latest.json`，
僅在偵測到 High / Critical 風險時回傳非零狀態並觸發告警。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_ROOT = Path(os.environ.get("AGENT_DATA_ROOT", "/home/ubuntu/agent-data"))

FORBIDDEN_PUBLIC_UFW_RULES = (
    "Samba",
    "139/tcp",
    "445/tcp",
    "3000/tcp",
    "3001/tcp",
    "3002/tcp",
    "4321/tcp",
    "5173/tcp",
    "8000/tcp",
    "8765/tcp",
)


def _run_cmd(cmd: list[str], timeout: int = 30) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout, proc.stderr
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return 127, "", str(exc)


def audit_ufw_output(output: str) -> list[dict[str, str]]:
    """Parse `ufw status` output and flag forbidden Anywhere ALLOW rules."""
    findings: list[dict[str, str]] = []
    if "Status: inactive" in output:
        findings.append(
            {
                "id": "HOST-UFW-INACTIVE",
                "severity": "critical",
                "summary": "UFW 防火牆未啟用（Status: inactive）",
            }
        )
        return findings

    for line in output.splitlines():
        if "ALLOW" not in line or "Anywhere" not in line:
            continue
        for token in FORBIDDEN_PUBLIC_UFW_RULES:
            if re.search(rf"\b{re.escape(token)}\b", line):
                findings.append(
                    {
                        "id": f"HOST-UFW-EXPOSED-{token.replace('/', '_').upper()}",
                        "severity": "high",
                        "summary": f"UFW 允許 Anywhere 存取高風險內部服務：{token}",
                    }
                )
    return findings


def audit_sshd_output(output: str) -> list[dict[str, str]]:
    """Parse `sshd -T` output and verify password/root login are disabled."""
    findings: list[dict[str, str]] = []
    lower = output.lower()
    if "passwordauthentication yes" in lower:
        findings.append(
            {
                "id": "HOST-SSH-PASSWORD-AUTH",
                "severity": "high",
                "summary": "SSH 仍允許密碼登入（PasswordAuthentication yes）",
            }
        )
    if "permitrootlogin yes" in lower:
        findings.append(
            {
                "id": "HOST-SSH-ROOT-LOGIN",
                "severity": "high",
                "summary": "SSH 允許 root 直接登入（PermitRootLogin yes）",
            }
        )
    return findings


def run_pip_audit(requirements_path: Path) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    if not requirements_path.exists():
        return findings
    pip_audit_bin = shutil.which("pip-audit")
    if not pip_audit_bin:
        return findings
    rc, stdout, _ = _run_cmd(
        [pip_audit_bin, "-r", str(requirements_path), "--format", "json"],
        timeout=90,
    )
    if rc == 0:
        return findings
    try:
        data = json.loads(stdout)
        deps = data.get("dependencies", []) if isinstance(data, dict) else data
        for dep in deps:
            for vuln in dep.get("vulns", []):
                vuln_id = vuln.get("id", "UNKNOWN")
                findings.append(
                    {
                        "id": f"DEP-PIP-{vuln_id}",
                        "severity": "high",
                        "summary": f"Python 套件 {dep.get('name')}=={dep.get('version')} 存在已知漏洞 {vuln_id}",
                    }
                )
    except json.JSONDecodeError:
        findings.append(
            {
                "id": "DEP-PIP-AUDIT-ERROR",
                "severity": "medium",
                "summary": "pip-audit 執行回傳非零狀態且輸出無法解析",
            }
        )
    return findings


def build_security_report(
    *,
    ufw_text: str | None = None,
    sshd_text: str | None = None,
    skip_pip_audit: bool = False,
) -> dict[str, Any]:
    findings: list[dict[str, str]] = []

    if ufw_text is None:
        rc, out, _ = _run_cmd(["sudo", "-n", "ufw", "status"])
        ufw_text = out if rc == 0 else ""
    if ufw_text:
        findings.extend(audit_ufw_output(ufw_text))

    if sshd_text is None:
        rc, out, _ = _run_cmd(["sudo", "-n", "sshd", "-T"])
        sshd_text = out if rc == 0 else ""
    if sshd_text:
        findings.extend(audit_sshd_output(sshd_text))

    if not skip_pip_audit:
        findings.extend(run_pip_audit(PROJECT_ROOT / "requirements.txt"))

    high_or_critical = [
        f for f in findings if f.get("severity") in {"high", "critical"}
    ]
    return {
        "schema": "agentos.security-sentinel-report/v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "ALERT" if high_or_critical else "OK",
        "high_or_critical_count": len(high_or_critical),
        "total_findings": len(findings),
        "findings": findings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AgentOS Security Sentinel Audit")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只輸出掃描結果，不寫入 $AGENT_DATA_ROOT/runtime/security_sentinel_latest.json",
    )
    parser.add_argument(
        "--skip-pip-audit",
        action="store_true",
        help="略過 pip-audit 套件掃描（僅檢查主機基線）",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_DATA_ROOT / "runtime" / "security_sentinel_latest.json",
        help="報告輸出路徑",
    )
    args = parser.parse_args(argv)

    report = build_security_report(skip_pip_audit=args.skip_pip_audit)
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    print(rendered)

    if not args.dry_run:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")

    return 2 if report["high_or_critical_count"] > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
