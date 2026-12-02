from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import tempfile
import unittest

from scripts.refresh_social_threads_tokens import ThreadsRefreshError, run_refresh


class RefreshSocialThreadsTokensTests(unittest.TestCase):
    def _write_creds(self, path: Path, bindings: dict) -> None:
        path.write_text(json.dumps({"bindings": bindings}), encoding="utf-8")
        os.chmod(path, 0o600)

    def test_refresh_verifies_identity_updates_vault_with_0600_and_redacts_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cred_path = tmp_dir / "credentials.json"
            receipt_path = tmp_dir / "receipts" / "latest.json"
            old_tok = "TH_OLD_SECRET_TOKEN_ABC"
            new_tok = "TH_NEW_SECRET_TOKEN_XYZ"
            self._write_creds(
                cred_path,
                {
                    "galaxy:threads:persona:28875580788721778": {
                        "product_id": "galaxy",
                        "platform": "threads",
                        "provider_account_id": "28875580788721778",
                        "username": "mio.milkcat",
                        "auth_profile": "persona",
                        "access_token": old_tok,
                    }
                },
            )

            seen_urls: list[str] = []

            def fake_fetcher(url: str, *, headers: dict[str, str] | None = None, timeout: float = 15.0) -> dict:
                seen_urls.append(url)
                if "/refresh_access_token" in url:
                    self.assertIn(old_tok, url)
                    return {"access_token": new_tok, "token_type": "bearer", "expires_in": 5184000}
                if "/v1.0/me" in url:
                    self.assertEqual((headers or {}).get("Authorization"), f"Bearer {new_tok}")
                    return {"id": "28875580788721778", "username": "mio.milkcat"}
                raise AssertionError(f"Unexpected URL: {url}")

            rc, receipt = run_refresh(credential_path=cred_path, receipt_path=receipt_path, fetcher=fake_fetcher)
            self.assertEqual(rc, 0)
            self.assertTrue(receipt["ok"])
            self.assertEqual(receipt["summary"]["persona_ok"], 1)
            self.assertEqual(receipt["results"][0]["status"], "refreshed")
            self.assertEqual(receipt["results"][0]["expires_in"], 5184000)

            updated = json.loads(cred_path.read_text(encoding="utf-8"))
            self.assertEqual(
                updated["bindings"]["galaxy:threads:persona:28875580788721778"]["access_token"],
                new_tok,
            )
            mode = stat.S_IMODE(cred_path.stat().st_mode)
            self.assertEqual(mode, 0o600)

            receipt_text = receipt_path.read_text(encoding="utf-8")
            self.assertNotIn(old_tok, receipt_text)
            self.assertNotIn(new_tok, receipt_text)
            self.assertEqual(len(seen_urls), 2)

    def test_failures_never_overwrite_existing_token(self) -> None:
        cases = [
            ("http_400", ThreadsRefreshError("http_400_OAuthException_190")),
            ("transport", ThreadsRefreshError("transport_URLError")),
            ("mismatch", {"id": "99999999", "username": "wrong_user"}),
        ]
        for label, behavior in cases:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmp:
                tmp_dir = Path(tmp)
                cred_path = tmp_dir / "credentials.json"
                receipt_path = tmp_dir / "latest.json"
                keep_tok = f"TH_KEEP_{label}_TOKEN"
                fresh_tok = f"TH_FRESH_{label}_TOKEN"
                self._write_creds(
                    cred_path,
                    {
                        "galaxy:threads:persona:12345": {
                            "product_id": "galaxy",
                            "platform": "threads",
                            "provider_account_id": "12345",
                            "username": "mio.milkcat",
                            "auth_profile": "persona",
                            "access_token": keep_tok,
                        }
                    },
                )

                def fake_fetcher(url: str, *, headers: dict[str, str] | None = None, timeout: float = 15.0) -> dict:
                    if "/refresh_access_token" in url:
                        if isinstance(behavior, ThreadsRefreshError):
                            raise behavior
                        return {"access_token": fresh_tok, "expires_in": 5184000}
                    if "/v1.0/me" in url:
                        assert isinstance(behavior, dict)
                        return behavior
                    raise AssertionError(url)

                rc, receipt = run_refresh(credential_path=cred_path, receipt_path=receipt_path, fetcher=fake_fetcher)
                self.assertEqual(rc, 1)
                self.assertFalse(receipt["ok"])
                self.assertEqual(receipt["summary"]["persona_failed"], 1)
                stored = json.loads(cred_path.read_text(encoding="utf-8"))
                self.assertEqual(stored["bindings"]["galaxy:threads:persona:12345"]["access_token"], keep_tok)
                receipt_text = receipt_path.read_text(encoding="utf-8")
                self.assertNotIn(keep_tok, receipt_text)
                self.assertNotIn(fresh_tok, receipt_text)

    def test_dry_run_verifies_without_refreshing_or_mutating_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cred_path = tmp_dir / "credentials.json"
            receipt_path = tmp_dir / "latest.json"
            tok = "TH_DRY_RUN_TOKEN"
            self._write_creds(
                cred_path,
                {
                    "galaxy:threads:persona:12345": {
                        "product_id": "galaxy",
                        "platform": "threads",
                        "provider_account_id": "12345",
                        "username": "mio.milkcat",
                        "auth_profile": "persona",
                        "access_token": tok,
                    }
                },
            )
            before_bytes = cred_path.read_bytes()

            def fake_fetcher(url: str, *, headers: dict[str, str] | None = None, timeout: float = 15.0) -> dict:
                self.assertNotIn("/refresh_access_token", url)
                self.assertIn("/v1.0/me", url)
                return {"id": "12345", "username": "mio.milkcat"}

            rc, receipt = run_refresh(
                credential_path=cred_path,
                receipt_path=receipt_path,
                dry_run=True,
                fetcher=fake_fetcher,
            )
            self.assertEqual(rc, 0)
            self.assertTrue(receipt["dry_run"])
            self.assertEqual(receipt["results"][0]["status"], "verified")
            self.assertEqual(cred_path.read_bytes(), before_bytes)
            self.assertNotIn(tok, receipt_path.read_text(encoding="utf-8"))

    def test_non_persona_legacy_failure_does_not_fail_when_persona_succeeds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            cred_path = tmp_dir / "credentials.json"
            receipt_path = tmp_dir / "latest.json"
            self._write_creds(
                cred_path,
                {
                    "galaxy:threads:persona:111": {
                        "product_id": "galaxy",
                        "platform": "threads",
                        "provider_account_id": "111",
                        "username": "mio.milkcat",
                        "auth_profile": "persona",
                        "access_token": "TOK_PERSONA_OLD",
                    },
                    "galaxy:threads:viewer:111": {
                        "product_id": "galaxy",
                        "platform": "threads",
                        "provider_account_id": "111",
                        "username": "mio.milkcat",
                        "auth_profile": "viewer",
                        "access_token": "TOK_VIEWER_EXPIRED",
                    },
                    "galaxy:threads:111": {
                        "product_id": "galaxy",
                        "platform": "threads",
                        "provider_account_id": "111",
                        "username": "sunlake.milkcat",
                        "access_token": "TOK_LEGACY_EXPIRED",
                    },
                },
            )

            def fake_fetcher(url: str, *, headers: dict[str, str] | None = None, timeout: float = 15.0) -> dict:
                if "/refresh_access_token" in url:
                    if "TOK_PERSONA_OLD" in url:
                        return {"access_token": "TOK_PERSONA_NEW", "expires_in": 5184000}
                    raise ThreadsRefreshError("http_400_OAuthException_190")
                if "/v1.0/me" in url:
                    return {"id": "111", "username": "mio.milkcat"}
                raise AssertionError(url)

            rc, receipt = run_refresh(credential_path=cred_path, receipt_path=receipt_path, fetcher=fake_fetcher)
            self.assertEqual(rc, 0)
            self.assertTrue(receipt["ok"])
            self.assertEqual(receipt["summary"]["total_threads_bindings"], 3)
            self.assertEqual(receipt["summary"]["persona_total"], 1)
            self.assertEqual(receipt["summary"]["persona_ok"], 1)
            self.assertEqual(receipt["summary"]["persona_failed"], 0)
            by_id = {item["binding_id"]: item for item in receipt["results"]}
            self.assertTrue(by_id["galaxy:threads:persona:111"]["ok"])
            self.assertFalse(by_id["galaxy:threads:viewer:111"]["ok"])
            self.assertFalse(by_id["galaxy:threads:111"]["ok"])


if __name__ == "__main__":
    unittest.main()
