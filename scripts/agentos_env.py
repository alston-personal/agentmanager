#!/usr/bin/env python3
"""AgentOS 統一 .env 查詢／寫入 CLI（供跨語言子專案與維運腳本使用）。

使用範例：
  python3 scripts/agentos_env.py list
  python3 scripts/agentos_env.py get GEMINI_API_KEY
  python3 scripts/agentos_env.py get-many GEMINI_API_KEY GEMINI_API_KEY_1 --json
  python3 scripts/agentos_env.py set MY_KEY my_value
  python3 scripts/agentos_env.py set MY_KEY --prompt
  python3 scripts/agentos_env.py delete MY_KEY
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent_core.env_store import (  # noqa: E402
    delete_env,
    get_env,
    get_env_many,
    list_env_keys,
    set_env,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="AgentOS 統一 .env 查詢／寫入工具")
    parser.add_argument("--env-file", type=Path, default=None, help="選用：指定目標 .env 檔案路徑")
    sub = parser.add_subparsers(dest="command", required=True)

    p_get = sub.add_parser("get", help="查詢單一環境變數值")
    p_get.add_argument("key")

    p_many = sub.add_parser("get-many", help="批次查詢多個環境變數")
    p_many.add_argument("keys", nargs="+")
    p_many.add_argument("--json", action="store_true", dest="as_json")

    p_set = sub.add_parser("set", help="原子寫入環境變數")
    p_set.add_argument("key")
    p_set.add_argument("value", nargs="?")
    p_set.add_argument("--prompt", action="store_true", help="互動輸入密鑰，不回顯、不放入命令列參數")

    p_del = sub.add_parser("delete", help="原子移除環境變數")
    p_del.add_argument("key")

    sub.add_parser("list", help="僅列出所有已設定的環境變數名稱（不顯示明文值）")

    args = parser.parse_args()

    if args.command == "get":
        val = get_env(args.key, env_file=args.env_file)
        if val is None:
            return 1
        print(val)
        return 0

    if args.command == "get-many":
        found = get_env_many(args.keys, env_file=args.env_file)
        if args.as_json:
            print(json.dumps(found, ensure_ascii=False))
        else:
            for k, v in found.items():
                print(f"{k}={v}")
        return 0

    if args.command == "set":
        if args.prompt:
            if args.value is not None:
                p_set.error("--prompt 不可與明文值同時使用")
            if not sys.stdin.isatty():
                p_set.error("--prompt 需要互動式終端機")
            value = getpass.getpass(f"輸入 {args.key} 的新值：")
            if not value:
                p_set.error("密鑰不可為空")
        elif args.value is not None:
            value = args.value
        else:
            p_set.error("請提供值或使用 --prompt 互動輸入")
        target = set_env(args.key, value, env_file=args.env_file)
        print(f"OK: updated {args.key} in {target}")
        return 0

    if args.command == "delete":
        removed = delete_env(args.key, env_file=args.env_file)
        print(f"OK: {'deleted' if removed else 'not_found'} {args.key}")
        return 0

    if args.command == "list":
        for k in list_env_keys(env_file=args.env_file):
            print(k)
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
