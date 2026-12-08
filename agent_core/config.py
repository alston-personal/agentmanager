from __future__ import annotations

import os
from pathlib import Path

from agent_core.env_store import (
    default_project_root,
    delete_env,
    get_env,
    get_env_many,
    list_env_keys,
    load_default_env,
    set_env,
)

PROJECT_ROOT = default_project_root()
load_default_env(override=False)

HOME = Path.home()
AGENT_DATA_ROOT = Path(
    os.environ.get("AGENT_DATA_ROOT")
    or os.environ.get("AGENT_DATA_DIR")
    or HOME / "agent-data"
).expanduser()
AGENT_DATA_DIR = AGENT_DATA_ROOT
WORKSPACE_NAME = os.environ.get("WORKSPACE_NAME") or __import__("platform").node()
AGENT_MODE = os.environ.get("AGENT_MODE", "CLIENT")

PROJECTS_DIR = AGENT_DATA_ROOT / "projects"
MEMORY_DIR = AGENT_DATA_ROOT / "memory"
RUNTIME_DIR = AGENT_DATA_ROOT / "runtime"
LOGS_DIR = AGENT_DATA_ROOT / "logs"
KNOWLEDGE_DIR = AGENT_DATA_ROOT / "knowledge"

