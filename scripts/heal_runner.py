#!/usr/bin/env python3
"""
AgentOS 通用例外自癒包裝器 (Universal Zero-Token Script Runner with LLM Exception Fallback)

設計原則：
1. 平常執行確定性腳本／函式：0 token 消耗，零 LLM 呼叫。
2. 遇到非預期例外（非 0 exit code、Timeout 或 Python Exception）時，
   自動擷取現場 traceback / stderr / 腳本上下文，呼叫 LLM 進行診斷並提出修復處方。
3. 預設採唯讀建議模式 (suggest)，不擅自覆寫線上程式碼，並將每次診斷寫入審計帳本
   ($AGENT_DATA_ROOT/runtime/llm_reasoning/heal_runner_audit.jsonl)。

CLI 用法：
    python3 scripts/heal_runner.py -- python3 some_script.py --flag
    python3 scripts/heal_runner.py --json --timeout 30 -- python3 some_script.py

Decorator 用法：
    from scripts.heal_runner import heal_on_error

    @heal_on_error(task_name="daily_sync")
    def run_sync():
        ...
"""

from __future__ import annotations

import argparse
import functools
import json
import os
import subprocess
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _resolve_data_root() -> Path:
    env_root = os.environ.get("AGENT_DATA_ROOT")
    if env_root:
        return Path(env_root).expanduser()
    return PROJECT_ROOT.parent / "agent-data"


def _truncate(text: str, limit: int = 4000) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n...[truncated {len(text) - limit} chars]"


def _extract_script_snippet(command: list[str], max_chars: int = 3000) -> str | None:
    """若指令中包含本機 .py / .sh / .js 腳本路徑，讀取前段內容供 LLM 診斷。"""
    for token in command:
        if token.startswith("-"):
            continue
        p = Path(token)
        if p.suffix in {".py", ".sh", ".js", ".ts"} and p.is_file():
            try:
                content = p.read_text(encoding="utf-8", errors="replace")
                return f"File: {p}\n{_truncate(content, max_chars)}"
            except OSError:
                return None
    return None


def default_llm_diagnose(prompt: str, timeout: int = 20) -> dict[str, Any]:
    """
    Bounded LLM fallback chain:
    Claude CLI -> Gemini CLI -> Oracle GUI Worker -> DEFERRED fallback.
    """
    claude_candidates = [
        Path.home() / ".local" / "bin" / "claude",
        Path.home()
        / ".antigravity-ide-server"
        / "extensions"
        / "anthropic.claude-code-linux-arm64"
        / "resources"
        / "native-binary"
        / "claude",
    ]
    claude_bin = next((p for p in claude_candidates if p.is_file()), None)
    safe_cli_timeout = min(timeout, 15)

    if claude_bin:
        try:
            res = subprocess.run(
                [str(claude_bin), "-p", prompt],
                cwd=str(PROJECT_ROOT),
                stdin=subprocess.DEVNULL,
                text=True,
                capture_output=True,
                timeout=safe_cli_timeout,
            )
            if res.returncode == 0 and res.stdout.strip():
                return {
                    "status": "DIAGNOSED",
                    "provider": "claude",
                    "diagnosis": res.stdout.strip(),
                }
        except Exception:
            pass

    gemini_bin = Path.home() / ".local" / "bin" / "gemini"
    if gemini_bin.is_file():
        try:
            res = subprocess.run(
                [str(gemini_bin), "-p", prompt, "--skip-trust", "--output-format", "json"],
                cwd=str(PROJECT_ROOT),
                stdin=subprocess.DEVNULL,
                text=True,
                capture_output=True,
                timeout=safe_cli_timeout,
            )
            if res.returncode == 0 and res.stdout.strip():
                return {
                    "status": "DIAGNOSED",
                    "provider": "gemini",
                    "diagnosis": res.stdout.strip(),
                }
        except Exception:
            pass

    try:
        sys.path.insert(0, str(PROJECT_ROOT))
        from agent_core.gui_worker_client import query_gui_worker

        gui_res = query_gui_worker(prompt, timeout=min(timeout, 35))
        if gui_res.get("status") == "PASS" and gui_res.get("reasoning"):
            return {
                "status": "DIAGNOSED",
                "provider": gui_res.get("provider", "gui-worker-web"),
                "diagnosis": str(gui_res["reasoning"]).strip(),
            }
    except Exception:
        pass

    return {
        "status": "DEFERRED",
        "provider": "fallback_rule_engine",
        "diagnosis": "本機 LLM CLI 與 GUI Worker 暫時無法連線，已完整保留錯誤現場至審計帳本待後續人工或排程檢視。",
    }


def _append_audit_entry(entry: dict[str, Any], data_root: Path | None = None) -> Path:
    root = data_root or _resolve_data_root()
    audit_dir = root / "runtime" / "llm_reasoning"
    audit_dir.mkdir(parents=True, exist_ok=True)
    audit_file = audit_dir / "heal_runner_audit.jsonl"
    with audit_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return audit_file


def _build_diagnosis_prompt(
    task_name: str,
    error_summary: str,
    stdout: str = "",
    stderr: str = "",
    script_snippet: str | None = None,
) -> str:
    parts = [
        "你是 AgentOS 確定性腳本例外自癒診斷專家。",
        "以下腳本平常以 0-token 確定性方式執行，但本次發生非預期例外，請以繁體中文 (zh-TW) 簡明回答：",
        "1. 根本原因（Root Cause）",
        "2. 建議修正方式（具體程式碼或環境修復步驟）",
        "3. 是否適合直接修補回腳本以避免下次再犯",
        f"\n【任務名稱】: {task_name}",
        f"【錯誤摘要】: {error_summary}",
    ]
    if stderr:
        parts.append(f"【STDERR / Traceback】:\n{_truncate(stderr, 3000)}")
    if stdout:
        parts.append(f"【STDOUT】:\n{_truncate(stdout, 1500)}")
    if script_snippet:
        parts.append(f"【相關腳本片段】:\n{script_snippet}")
    return "\n".join(parts)


def run_command_with_heal(
    command: list[str],
    *,
    task_name: str | None = None,
    timeout: int | None = None,
    cwd: str | Path | None = None,
    llm_caller: Callable[[str], dict[str, Any]] | None = None,
    data_root: Path | None = None,
    dry_run_llm: bool = False,
) -> dict[str, Any]:
    """
    執行外部指令。成功時 0 token 消耗直接回傳；失敗或逾時才呼叫 LLM 診斷並寫入審計帳本。
    """
    if not command:
        raise ValueError("command 不可為空")

    effective_task = task_name or " ".join(command[:2])
    try:
        proc = subprocess.run(
            command,
            cwd=str(cwd) if cwd else None,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
        returncode = proc.returncode
        stdout = proc.stdout
        stderr = proc.stderr
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        returncode = 124
        stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        stderr = f"TimeoutExpired after {timeout}s"
        timed_out = True

    if returncode == 0 and not timed_out:
        return {
            "schema": "agentos.heal-runner-receipt/v1",
            "timestamp": _utc_now_iso(),
            "task_name": effective_task,
            "command": command,
            "status": "OK",
            "returncode": 0,
            "llm_invoked": False,
            "stdout": stdout,
            "stderr": stderr,
        }

    # 非預期失敗 -> 喚醒 LLM 診斷
    snippet = _extract_script_snippet(command)
    error_summary = f"Command exited with code {returncode}" + (" (TIMEOUT)" if timed_out else "")
    prompt = _build_diagnosis_prompt(
        task_name=effective_task,
        error_summary=error_summary,
        stdout=stdout,
        stderr=stderr,
        script_snippet=snippet,
    )

    if dry_run_llm:
        llm_result = {
            "status": "DRY_RUN",
            "provider": "dry_run",
            "diagnosis": "Dry-run 模式：未實際呼叫 LLM。",
        }
    else:
        caller = llm_caller or default_llm_diagnose
        llm_result = caller(prompt)

    receipt = {
        "schema": "agentos.heal-runner-receipt/v1",
        "timestamp": _utc_now_iso(),
        "task_name": effective_task,
        "command": command,
        "status": "FAILED_WITH_DIAGNOSIS",
        "returncode": returncode,
        "timed_out": timed_out,
        "llm_invoked": not dry_run_llm,
        "llm_provider": llm_result.get("provider", "unknown"),
        "llm_status": llm_result.get("status", "UNKNOWN"),
        "diagnosis": llm_result.get("diagnosis", ""),
        "stdout": _truncate(stdout, 1500),
        "stderr": _truncate(stderr, 3000),
    }
    audit_path = _append_audit_entry(receipt, data_root=data_root)
    receipt["audit_file"] = str(audit_path)
    return receipt


def heal_on_error(
    task_name: str | None = None,
    *,
    llm_caller: Callable[[str], dict[str, Any]] | None = None,
    data_root: Path | None = None,
    reraise: bool = True,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """
    Python Decorator：平常 0-token 直接執行原函式；
    僅在拋出例外時喚醒 LLM 診斷並記錄審計帳本。
    """
    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return func(*args, **kwargs)
            except Exception as exc:
                tb = traceback.format_exc()
                effective_task = task_name or func.__qualname__
                prompt = _build_diagnosis_prompt(
                    task_name=effective_task,
                    error_summary=f"{type(exc).__name__}: {exc}",
                    stderr=tb,
                )
                caller = llm_caller or default_llm_diagnose
                llm_result = caller(prompt)
                receipt = {
                    "schema": "agentos.heal-runner-receipt/v1",
                    "timestamp": _utc_now_iso(),
                    "task_name": effective_task,
                    "status": "EXCEPTION_WITH_DIAGNOSIS",
                    "exception_type": type(exc).__name__,
                    "exception_message": str(exc),
                    "llm_invoked": True,
                    "llm_provider": llm_result.get("provider", "unknown"),
                    "llm_status": llm_result.get("status", "UNKNOWN"),
                    "diagnosis": llm_result.get("diagnosis", ""),
                }
                audit_path = _append_audit_entry(receipt, data_root=data_root)
                receipt["audit_file"] = str(audit_path)
                if reraise:
                    raise
                return receipt

        return wrapper

    return decorator


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="AgentOS 通用例外自癒包裝器：正常跑 0-token，遇例外自動呼叫 LLM 診斷。"
    )
    parser.add_argument("--task-name", help="自訂任務名稱（供審計帳本識別）")
    parser.add_argument("--timeout", type=int, default=None, help="指令執行逾時秒數")
    parser.add_argument("--json", action="store_true", dest="as_json", help="以 JSON 格式輸出完整回執")
    parser.add_argument("--dry-run-llm", action="store_true", help="失敗時不實際呼叫 LLM，僅測試流程與寫入帳本")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="要執行的指令（建議在指令前加上 --）")

    args = parser.parse_args(argv)
    cmd = list(args.command)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        parser.error("請提供要執行的指令，例如：python3 scripts/heal_runner.py -- python3 my_script.py")

    receipt = run_command_with_heal(
        cmd,
        task_name=args.task_name,
        timeout=args.timeout,
        dry_run_llm=args.dry_run_llm,
    )

    if args.as_json:
        print(json.dumps(receipt, ensure_ascii=False, indent=2))
    else:
        if receipt["stdout"]:
            sys.stdout.write(receipt["stdout"])
        if receipt["stderr"]:
            sys.stderr.write(receipt["stderr"])
        if receipt["status"] != "OK":
            sys.stderr.write(
                f"\n[heal_runner] 偵測到非預期失敗 (code={receipt['returncode']})\n"
                f"[heal_runner] LLM Provider: {receipt.get('llm_provider')} ({receipt.get('llm_status')})\n"
                f"[heal_runner] 診斷處方:\n{receipt.get('diagnosis')}\n"
                f"[heal_runner] 審計紀錄: {receipt.get('audit_file')}\n"
            )

    return int(receipt["returncode"])


if __name__ == "__main__":
    raise SystemExit(main())
