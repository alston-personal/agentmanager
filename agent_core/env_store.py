"""AgentOS 統一環境變數與密鑰讀寫層（Single Source of Truth for .env）。

所有 AgentOS 模組與子專案嚴禁直接 open()/read()/write() 專案根目錄 .env；
應一律透過本模組提供的 get_env / get_env_many / set_env / delete_env / list_env_keys
或 CLI (`scripts/agentos_env.py`) 進行查詢與原子寫入。
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Dict, Iterable, List, Optional

KEY_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def default_project_root() -> Path:
    return Path(
        os.environ.get("AGENT_PROJECT_ROOT", Path(__file__).resolve().parents[1])
    ).expanduser().resolve()


def default_env_files() -> List[Path]:
    root = default_project_root()
    return [
        root / ".env",
        Path.home() / ".agentos.secrets",
    ]


def _parse_env_file(path: Path) -> Dict[str, str]:
    result: Dict[str, str] = {}
    if not path.exists():
        return result
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = os.path.expandvars(value.strip().strip('"').strip("'"))
        if key:
            result[key] = value
    return result


def load_default_env(override: bool = False) -> Dict[str, str]:
    """將預設 .env 與 ~/.agentos.secrets 載入 os.environ，回傳載入的鍵值映射。"""
    loaded: Dict[str, str] = {}
    for env_path in default_env_files():
        for key, value in _parse_env_file(env_path).items():
            if override or key not in os.environ:
                os.environ[key] = value
            loaded.setdefault(key, value)
    return loaded


def get_env(
    key: str,
    default: Optional[str] = None,
    env_file: Optional[Path] = None,
    prefer_process_env: bool = True,
) -> Optional[str]:
    """統一查詢單一環境變數：預設優先序為 os.environ → 指定/預設 .env → ~/.agentos.secrets。"""
    if not key or not KEY_NAME_RE.match(key):
        raise ValueError(f"無效的環境變數名稱：{key!r}")

    if prefer_process_env and key in os.environ and os.environ[key] != "":
        return os.environ[key]

    search_files = [Path(env_file)] if env_file is not None else default_env_files()
    for path in search_files:
        parsed = _parse_env_file(path)
        if key in parsed and parsed[key] != "":
            return parsed[key]

    return default


def get_env_many(
    keys: Iterable[str],
    env_file: Optional[Path] = None,
    prefer_process_env: bool = True,
) -> Dict[str, str]:
    """批次查詢多個環境變數，僅回傳有值的鍵。"""
    found: Dict[str, str] = {}
    for key in keys:
        val = get_env(key, env_file=env_file, prefer_process_env=prefer_process_env)
        if val is not None:
            found[key] = val
    return found


def list_env_keys(env_file: Optional[Path] = None) -> List[str]:
    """僅列出已設定的環境變數名稱（絕不回傳明文密鑰值）。"""
    keys = set()
    search_files = [Path(env_file)] if env_file is not None else default_env_files()
    for path in search_files:
        keys.update(_parse_env_file(path).keys())
    return sorted(keys)


def _atomic_write_lines(target: Path, lines: List[str]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    content = "\n".join(lines).rstrip("\n") + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".env.tmp.", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _format_env_value(value: str) -> str:
    if any(ch in value for ch in (" ", "#", '"', "'", "\t")):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def set_env(
    key: str,
    value: str,
    env_file: Optional[Path] = None,
    sync_process_env: bool = True,
) -> Path:
    """原子更新或新增環境變數至 .env（保留註解與其他行，權限鎖定 0600）。"""
    if not key or not KEY_NAME_RE.match(key):
        raise ValueError(f"無效的環境變數名稱：{key!r}")
    if "\n" in value or "\r" in value:
        raise ValueError("環境變數值不可包含換行字元")

    target = Path(env_file) if env_file is not None else default_env_files()[0]
    existing_lines = target.read_text(encoding="utf-8").splitlines() if target.exists() else []

    new_line = f"{key}={_format_env_value(value)}"
    updated_lines: List[str] = []
    replaced = False

    for raw_line in existing_lines:
        stripped = raw_line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k, _ = stripped.split("=", 1)
            if k.strip() == key:
                if not replaced:
                    updated_lines.append(new_line)
                    replaced = True
                continue
        updated_lines.append(raw_line)

    if not replaced:
        updated_lines.append(new_line)

    _atomic_write_lines(target, updated_lines)
    if sync_process_env:
        os.environ[key] = value
    return target


def delete_env(
    key: str,
    env_file: Optional[Path] = None,
    sync_process_env: bool = True,
) -> bool:
    """自 .env 原子移除指定環境變數，回傳是否有實際刪除。"""
    if not key or not KEY_NAME_RE.match(key):
        raise ValueError(f"無效的環境變數名稱：{key!r}")

    target = Path(env_file) if env_file is not None else default_env_files()[0]
    if not target.exists():
        return False

    existing_lines = target.read_text(encoding="utf-8").splitlines()
    new_lines: List[str] = []
    removed = False

    for raw_line in existing_lines:
        stripped = raw_line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            k, _ = stripped.split("=", 1)
            if k.strip() == key:
                removed = True
                continue
        new_lines.append(raw_line)

    if removed:
        _atomic_write_lines(target, new_lines)
        if sync_process_env:
            os.environ.pop(key, None)
    return removed
