import json
import tempfile
import unittest
from pathlib import Path

from scripts.security_sentinel_audit import (
    audit_sshd_output,
    audit_ufw_output,
    build_security_report,
    main,
)


class TestSecuritySentinelAudit(unittest.TestCase):
    def test_clean_ufw_and_sshd_passes(self) -> None:
        ufw_clean = (
            "Status: active\n\n"
            "22/tcp ALLOW IN Anywhere\n"
            "25565/tcp ALLOW IN Anywhere\n"
        )
        sshd_clean = "permitrootlogin no\npasswordauthentication no\n"
        report = build_security_report(
            ufw_text=ufw_clean,
            sshd_text=sshd_clean,
            skip_pip_audit=True,
        )
        self.assertEqual(report["status"], "OK")
        self.assertEqual(report["high_or_critical_count"], 0)

    def test_exposed_ufw_samba_and_internal_port_flagged(self) -> None:
        ufw_bad = (
            "Status: active\n"
            "Samba ALLOW IN Anywhere\n"
            "8000/tcp ALLOW IN Anywhere\n"
        )
        findings = audit_ufw_output(ufw_bad)
        ids = {f["id"] for f in findings}
        self.assertIn("HOST-UFW-EXPOSED-SAMBA", ids)
        self.assertIn("HOST-UFW-EXPOSED-8000_TCP", ids)

    def test_sshd_password_auth_flagged(self) -> None:
        findings = audit_sshd_output("PasswordAuthentication yes\nPermitRootLogin yes\n")
        ids = {f["id"] for f in findings}
        self.assertIn("HOST-SSH-PASSWORD-AUTH", ids)
        self.assertIn("HOST-SSH-ROOT-LOGIN", ids)

    def test_dry_run_does_not_write_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "security_sentinel_latest.json"
            rc = main(["--dry-run", "--skip-pip-audit", "--output", str(out_path)])
            self.assertIn(rc, (0, 2))
            self.assertFalse(out_path.exists())


if __name__ == "__main__":
    unittest.main()
