#!/usr/bin/env python3
"""Meta Threads 60 天長期 OAuth Token 驗證與定期續期工具（純標準庫版）。

安全原則：
  - 先用 /v1.0/me 驗證新 Token 屬於同一個帳號 ID，確認無誤才以 chmod 0600 原子寫回憑證檔。
  - 若 API 失敗或帳號不符，絕不覆寫既有 Token；輸出與收據 JSON 嚴禁包含任何 Token 明文。
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request

GRAPH_BASE = "https://graph.threads.net"


class ThreadsTokenError(RuntimeError):
    def __init__(self, error_code: str) -> None:
        super().__init__(error_code)
        self.error_code = error_code


def _fetch_json(url: str, *, headers: dict[str, str] | None = None, timeout: float = 15.0) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"Accept": "application/json", **(headers or {})}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ThreadsTokenError(f"http_{int(exc.code)}") from None
    except Exception as exc:
        raise ThreadsTokenError(f"transport_{type(exc).__name__}") from None
    if not isinstance(data, dict) or data.get("error"):
        raise ThreadsTokenError("threads_api_rejected")
    return data


def _atomic_write_json(path: Path, payload: dict[str, Any], *, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)
    os.chmod(path, mode)


def refresh_all_threads_tokens(
    *,
    credential_path: Path,
    receipt_path: Path,
    dry_run: bool = False,
    fetcher: Callable[..., dict[str, Any]] = _fetch_json,
) -> tuple[int, dict[str, Any]]:
    store = json.loads(credential_path.read_text(encoding="utf-8"))
    bindings = store.get("bindings") or {}
    results: list[dict[str, Any]] = []
    updated = False

    for binding_id in sorted(bindings):
        item = bindings[binding_id]
        if not isinstance(item, dict) or item.get("platform") != "threads":
            continue
        account_id = str(item.get("provider_account_id") or "")
        token = str(item.get("access_token") or "")
        entry: dict[str, Any] = {
            "binding_id": binding_id,
            "provider_account_id": account_id,
            "username": item.get("username"),
            "ok": False,
            "status": "failed",
            "error_code": None,
        }
        try:
            if dry_run:
                me = fetcher(f"{GRAPH_BASE}/v1.0/me?fields=id,username", headers={"Authorization": f"Bearer {token}"})
                if str(me.get("id") or "") != account_id:
                    entry["error_code"] = "identity_mismatch"
                else:
                    entry["ok"] = True
                    entry["status"] = "verified"
            else:
                q = urllib.parse.urlencode({"grant_type": "th_refresh_token", "access_token": token})
                refreshed = fetcher(f"{GRAPH_BASE}/refresh_access_token?{q}")
                new_token = str(refreshed.get("access_token") or "").strip()
                if not new_token:
                    entry["error_code"] = "missing_refreshed_token"
                else:
                    me = fetcher(
                        f"{GRAPH_BASE}/v1.0/me?fields=id,username",
                        headers={"Authorization": f"Bearer {new_token}"},
                    )
                    if str(me.get("id") or "") != account_id:
                        entry["error_code"] = "identity_mismatch"
                    else:
                        item["access_token"] = new_token
                        updated = True
                        entry["ok"] = True
                        entry["status"] = "refreshed"
        except ThreadsTokenError as exc:
            entry["error_code"] = exc.error_code
        results.append(entry)

    if updated:
        _atomic_write_json(credential_path, store, mode=0o600)

    all_ok = all(r["ok"] for r in results) if results else True
    receipt = {
        "schema": "agentos.threads-token-refresh-receipt/v1",
        "dry_run": dry_run,
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "ok": all_ok,
        "results": results,
    }
    _atomic_write_json(receipt_path, receipt, mode=0o600)
    return (0 if all_ok else 1), receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify or periodically refresh Threads OAuth tokens.")
    parser.add_argument("--credential-path", type=Path, required=True)
    parser.add_argument("--receipt-path", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    code, receipt = refresh_all_threads_tokens(
        credential_path=args.credential_path,
        receipt_path=args.receipt_path,
        dry_run=args.dry_run,
    )
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
