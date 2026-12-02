#!/usr/bin/env python3
"""一鍵驗證 Meta Threads OAuth Token 並以 0600 權限寫入 credentials.json。

驗證通過後可直接接上：
  1. src/threads_oauth_refresher.py（每 15 天自動續期並回寫同一份 credentials.json）
  2. src/autonomous_persona_loop.py（優先從同一份 credentials.json 讀取最新 Token 發文）
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import getpass
import json
import os
from pathlib import Path
from typing import Any, Callable
import urllib.error
import urllib.request


class InitThreadsTokenError(RuntimeError):
    def __init__(self, error_code: str) -> None:
        super().__init__(error_code)
        self.error_code = error_code


def _verify_me(access_token: str, *, timeout: float = 15.0) -> dict[str, Any]:
    req = urllib.request.Request(
        "https://graph.threads.net/v1.0/me?fields=id,username",
        headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise InitThreadsTokenError(f"http_{int(exc.code)}") from None
    except Exception as exc:
        raise InitThreadsTokenError(f"transport_{type(exc).__name__}") from None
    if not isinstance(data, dict) or data.get("error"):
        raise InitThreadsTokenError("threads_api_rejected")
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


def init_threads_credential(
    *,
    credential_path: Path,
    access_token: str,
    fetcher: Callable[[str], dict[str, Any]] = _verify_me,
) -> dict[str, Any]:
    """驗證 Token 身分並以 0600 原子寫入與 threads_oauth_refresher 相容之憑證檔。"""
    clean_tok = str(access_token or "").strip()
    if not clean_tok:
        raise InitThreadsTokenError("threads_access_token_required")

    identity = fetcher(clean_tok)
    account_id = str(identity.get("id") or "").strip()
    if not account_id:
        raise InitThreadsTokenError("threads_account_id_missing")
    username = str(identity.get("username") or "").strip() or None

    cpath = Path(credential_path).resolve()
    store: dict[str, Any] = {"bindings": {}}
    if cpath.is_file():
        loaded = json.loads(cpath.read_text(encoding="utf-8"))
        if isinstance(loaded, dict) and isinstance(loaded.get("bindings"), dict):
            store = loaded

    binding_id = f"local:threads:persona:{account_id}"
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    store["bindings"][binding_id] = {
        "product_id": "local",
        "platform": "threads",
        "provider_account_id": account_id,
        "username": username,
        "auth_profile": "persona",
        "access_token": clean_tok,
        "initialized_at": now_iso,
    }
    _atomic_write_json(cpath, store, mode=0o600)
    return {
        "schema": "agentos.threads-token-init-receipt/v1",
        "ok": True,
        "binding_id": binding_id,
        "provider_account_id": account_id,
        "username": username,
        "credential_path": str(cpath),
        "initialized_at": now_iso,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate a Threads token via /v1.0/me and save to 0600 credentials.json.")
    parser.add_argument("--credential-path", type=Path, default=Path("./credentials.json"))
    parser.add_argument("--token", default="", help="可選：直接傳入 Token；未指定時優先讀 THREADS_ACCESS_TOKEN，否則安全提示輸入")
    args = parser.parse_args(argv)

    token = str(args.token or os.environ.get("THREADS_ACCESS_TOKEN", "")).strip()
    if not token:
        token = getpass.getpass("請貼上 Threads 長期 Access Token（輸入不會顯示於螢幕）：").strip()

    try:
        receipt = init_threads_credential(credential_path=args.credential_path, access_token=token)
    except InitThreadsTokenError as exc:
        print(json.dumps({"ok": False, "error_code": exc.error_code}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
