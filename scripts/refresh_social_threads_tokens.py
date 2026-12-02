#!/usr/bin/env python3
"""Periodic Threads OAuth long-lived token verifier and refresher.

Uses Meta's ``th_refresh_token`` grant against ``graph.threads.net`` and verifies
the returned token against ``/v1.0/me`` before updating ``FileCredentialVault``.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
# Ensure repo root precedes scripts/ in sys.path so scripts/agentos_node.py never shadows agentos_node/.
if sys.path[:1] != [str(ROOT)]:
    sys.path.insert(0, str(ROOT))

from agentos_node.social.runtime_storage import FileCredentialVault

DEFAULT_CREDENTIAL_PATH = Path("/home/ubuntu/.local/state/agentos/social/credentials.json")
DEFAULT_RECEIPT_PATH = Path("/home/ubuntu/agent-data/runtime/social/threads_token_refresh_latest.json")
THREADS_GRAPH_BASE = "https://graph.threads.net"
REQUEST_TIMEOUT_SECONDS = 15.0
RECEIPT_SCHEMA = "agentos.threads-token-refresh-receipt/v1"


class ThreadsRefreshError(RuntimeError):
    """Sanitized Threads API error (never embeds tokens or signed URLs)."""

    def __init__(self, error_code: str) -> None:
        super().__init__(error_code)
        self.error_code = error_code


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _http_error_code(exc: urllib.error.HTTPError) -> str:
    parts = [f"http_{int(exc.code)}"]
    try:
        raw = exc.read().decode("utf-8", errors="replace")
        payload = json.loads(raw)
        err = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(err, dict):
            etype = str(err.get("type") or "").strip()
            code = str(err.get("code") or "").strip()
            subcode = str(err.get("error_subcode") or "").strip()
            if etype:
                parts.append(etype)
            if code:
                parts.append(code)
            if subcode:
                parts.append(f"subcode{subcode}")
    except Exception:
        pass
    return "_".join(parts)


def _fetch_json(url: str, *, headers: dict[str, str] | None = None, timeout: float = REQUEST_TIMEOUT_SECONDS) -> dict[str, Any]:
    req_headers = {"Accept": "application/json", "User-Agent": "AgentOS-Social-Refresh/1.0"}
    if headers:
        req_headers.update(headers)
    request = urllib.request.Request(url, headers=req_headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ThreadsRefreshError(_http_error_code(exc)) from None
    except Exception as exc:
        raise ThreadsRefreshError(f"transport_{type(exc).__name__}") from None
    if not isinstance(payload, dict):
        raise ThreadsRefreshError("invalid_json_object")
    err = payload.get("error")
    if isinstance(err, dict):
        etype = str(err.get("type") or "").strip()
        code = str(err.get("code") or "").strip()
        suffix = "_".join(p for p in (etype, code) if p)
        raise ThreadsRefreshError(f"api_error_{suffix}" if suffix else "api_error")
    return payload


def verify_threads_identity(
    access_token: str,
    *,
    graph_base: str = THREADS_GRAPH_BASE,
    fetcher: Callable[..., dict[str, Any]] = _fetch_json,
) -> dict[str, Any]:
    """Verify a Threads token against ``/v1.0/me`` using a Bearer header."""
    url = f"{graph_base.rstrip('/')}/v1.0/me?fields=id,username"
    return fetcher(url, headers={"Authorization": f"Bearer {access_token}"})


def refresh_threads_token(
    access_token: str,
    *,
    graph_base: str = THREADS_GRAPH_BASE,
    fetcher: Callable[..., dict[str, Any]] = _fetch_json,
) -> dict[str, Any]:
    """Exchange an active long-lived Threads token for a refreshed token."""
    query = urllib.parse.urlencode({"grant_type": "th_refresh_token", "access_token": access_token})
    url = f"{graph_base.rstrip('/')}/refresh_access_token?{query}"
    return fetcher(url)


def _write_receipt_atomic(receipt_path: Path, receipt: dict[str, Any]) -> None:
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = receipt_path.with_suffix(receipt_path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(receipt, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, receipt_path)


def run_refresh(
    *,
    credential_path: Path,
    receipt_path: Path,
    dry_run: bool = False,
    graph_base: str = THREADS_GRAPH_BASE,
    fetcher: Callable[..., dict[str, Any]] = _fetch_json,
) -> tuple[int, dict[str, Any]]:
    """Inspect or refresh all Threads bindings in ``credential_path``."""
    checked_at = _utc_now()
    if not credential_path.is_file():
        receipt = {
            "schema": RECEIPT_SCHEMA,
            "dry_run": dry_run,
            "checked_at": checked_at,
            "credential_path": str(credential_path),
            "ok": False,
            "error_code": "credential_file_missing",
            "summary": {"total_threads_bindings": 0, "persona_total": 0, "persona_ok": 0, "persona_failed": 0},
            "results": [],
        }
        _write_receipt_atomic(receipt_path, receipt)
        return 1, receipt

    raw_store = json.loads(credential_path.read_text(encoding="utf-8"))
    if not isinstance(raw_store, dict) or not isinstance(raw_store.get("bindings"), dict):
        receipt = {
            "schema": RECEIPT_SCHEMA,
            "dry_run": dry_run,
            "checked_at": checked_at,
            "credential_path": str(credential_path),
            "ok": False,
            "error_code": "credential_store_invalid",
            "summary": {"total_threads_bindings": 0, "persona_total": 0, "persona_ok": 0, "persona_failed": 0},
            "results": [],
        }
        _write_receipt_atomic(receipt_path, receipt)
        return 1, receipt

    vault = FileCredentialVault(credential_path)
    binding_ids = sorted(raw_store["bindings"].keys())
    results: list[dict[str, Any]] = []

    for binding_id in binding_ids:
        binding = vault.get_binding(binding_id)
        if binding is None or binding.platform != "threads":
            continue
        is_persona = ":persona:" in binding_id
        entry: dict[str, Any] = {
            "binding_id": binding_id,
            "product_id": binding.product_id,
            "platform": binding.platform,
            "provider_account_id": binding.provider_account_id,
            "username": binding.username,
            "is_persona": is_persona,
            "ok": False,
            "status": "failed",
            "error_code": None,
        }
        try:
            current_token = vault.get_access_token(binding_id)
            if dry_run:
                identity = verify_threads_identity(current_token, graph_base=graph_base, fetcher=fetcher)
                returned_id = str(identity.get("id") or "").strip()
                if not returned_id or returned_id != str(binding.provider_account_id):
                    entry["error_code"] = "identity_mismatch"
                else:
                    entry["ok"] = True
                    entry["status"] = "verified"
                    if identity.get("username"):
                        entry["username"] = str(identity["username"])
            else:
                refreshed = refresh_threads_token(current_token, graph_base=graph_base, fetcher=fetcher)
                new_token = str(refreshed.get("access_token") or "").strip()
                if not new_token:
                    entry["error_code"] = "missing_refreshed_token"
                else:
                    identity = verify_threads_identity(new_token, graph_base=graph_base, fetcher=fetcher)
                    returned_id = str(identity.get("id") or "").strip()
                    if not returned_id or returned_id != str(binding.provider_account_id):
                        entry["error_code"] = "identity_mismatch"
                    else:
                        vault.bind(binding, new_token)
                        entry["ok"] = True
                        entry["status"] = "refreshed"
                        if identity.get("username"):
                            entry["username"] = str(identity["username"])
                        if isinstance(refreshed.get("expires_in"), int):
                            entry["expires_in"] = refreshed["expires_in"]
        except ThreadsRefreshError as exc:
            entry["error_code"] = exc.error_code
        except Exception as exc:
            entry["error_code"] = f"unexpected_{type(exc).__name__}"
        results.append(entry)

    persona_results = [item for item in results if item["is_persona"]]
    persona_ok = sum(1 for item in persona_results if item["ok"])
    persona_failed = len(persona_results) - persona_ok
    overall_ok = persona_failed == 0

    receipt = {
        "schema": RECEIPT_SCHEMA,
        "dry_run": dry_run,
        "checked_at": checked_at,
        "credential_path": str(credential_path),
        "ok": overall_ok,
        "summary": {
            "total_threads_bindings": len(results),
            "persona_total": len(persona_results),
            "persona_ok": persona_ok,
            "persona_failed": persona_failed,
        },
        "results": results,
    }
    _write_receipt_atomic(receipt_path, receipt)
    return (0 if overall_ok else 1), receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify or periodically refresh Threads OAuth tokens.")
    parser.add_argument("--credential-path", type=Path, default=DEFAULT_CREDENTIAL_PATH)
    parser.add_argument("--receipt-path", type=Path, default=DEFAULT_RECEIPT_PATH)
    parser.add_argument("--dry-run", action="store_true", help="Verify tokens via /v1.0/me without refreshing or writing credentials.")
    args = parser.parse_args(argv)

    exit_code, receipt = run_refresh(
        credential_path=args.credential_path,
        receipt_path=args.receipt_path,
        dry_run=args.dry_run,
    )
    print(json.dumps(receipt, ensure_ascii=False))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
