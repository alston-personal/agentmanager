---
name: secret_manager
description: AgentOS 統一環境變數與密鑰管理規範，統一透過 agent_core/env_store.py 與 scripts/agentos_env.py 進行安全查詢與原子寫入。
---

# Secret Manager Skill（統一密鑰與 `.env` 治理）

## 🎯 核心規範（Single Source of Truth）

依據 `AGENTS.md` 之 **Centralized `.env` / Secret Governance** 規範，所有 AgentOS 模組、子專案與跨節點維運腳本，**嚴禁**直接 `open()`、`cat`、`echo` 或硬編路徑存取 `.env` 或任何密鑰檔。

所有環境變數與密鑰查詢／寫入必須統一透過以下介面：
- **Python 模組**：`agent_core/env_store.py`（`get_env` / `get_env_many` / `set_env` / `delete_env` / `list_env_keys`）
- **跨語言 / Shell CLI**：`scripts/agentos_env.py`

### 預設搜尋優先序
1. 程序環境變數（`os.environ`）
2. 專案根目錄 `.env`（由 `AGENT_PROJECT_ROOT` 或 repo 根目錄決定）
3. 使用者家目錄 `~/.agentos.secrets`

所有寫入皆為**原子寫入（Atomic Write）**並自動設定 `0600` 檔案權限。

---

## 🚀 標準操作指令（CLI）

### 1. 安全寫入密鑰（強烈推薦使用 `--prompt`）
使用 `--prompt` 進行互動式輸入，**不會回顯明文、不會留在 shell history、也不會進入對話紀錄**：

```bash
python3 scripts/agentos_env.py set TESTRAIL_USERNAME --prompt
python3 scripts/agentos_env.py set TESTRAIL_API_KEY --prompt
```

### 2. 查詢已設定的鍵名（不顯示明文值）
```bash
python3 scripts/agentos_env.py list
```

### 3. 腳本／工具讀取密鑰
```bash
python3 scripts/agentos_env.py get TESTRAIL_USERNAME
python3 scripts/agentos_env.py get-many TESTRAIL_USERNAME TESTRAIL_API_KEY --json
```

### 4. 移除密鑰
```bash
python3 scripts/agentos_env.py delete TESTRAIL_API_KEY
```

### 5. 指定特定 `.env` 檔案（選用）
```bash
python3 scripts/agentos_env.py --env-file ~/.agentos.secrets list
```

---

## 🌐 跨節點集中派發（Central Secret Broker — 推薦給 Thin Client）

邊緣節點（如 `dqa03`）**不需各自維護 `.env` 或 `~/.agentos.secrets`**，改由中樞（Oracle ONE）統一保管並採 **Fail-Closed 白名單**授權，Thin Client 僅於記憶體取用、不落盤：

### 中樞端授權（Oracle ONE）
```bash
# 授權指定節點可讀取特定鍵名
python3 scripts/agentos_env.py grant dqa03 TESTRAIL_URL TESTRAIL_USERNAME TESTRAIL_API_KEY

# 查看授權白名單（不顯示明文）
python3 scripts/agentos_env.py grants dqa03

# 撤銷授權
python3 scripts/agentos_env.py revoke dqa03 TESTRAIL_API_KEY
```

### Thin Client 端取用（邊緣節點，不落盤）
```bash
# 查看本節點被授權的鍵名
agentos-client secret list

# 直接將授權密鑰注入子程序環境變數並執行（推薦，完全不落盤）
agentos-client secret exec --keys TESTRAIL_URL TESTRAIL_USERNAME TESTRAIL_API_KEY -- <your-mcp-command>

# 單鍵取值（供腳本注入環境變數，嚴禁 echo 印出）
agentos-client secret get TESTRAIL_API_KEY
```

---

## 🐍 Python 程式呼叫方式

```python
from agent_core.env_store import get_env, get_env_many, set_env

username = get_env("TESTRAIL_USERNAME")
secrets = get_env_many(["TESTRAIL_USERNAME", "TESTRAIL_API_KEY"])
```

---

## ⚠️ 安全鐵律（Zero-Leak Policy）

1. **嚴禁印出明文密鑰**：絕對禁止執行 `cat .env`、`cat ~/.agentos.secrets` 或 `cat .../secrets/*.env` 將明文金鑰輸出到終端或對話紀錄。確認是否存在時，一律使用 `python3 scripts/agentos_env.py list`。
2. **嚴禁在對話中索取明文金鑰**：不要要求使用者把密碼或 API Key 直接貼在聊天視窗中；應引導使用者在本機終端執行 `python3 scripts/agentos_env.py set <KEY> --prompt`。
3. **禁止硬編路徑與密鑰**：不可寫死 `/home/ubuntu/...` 或 `/home/<user>/...` 路徑，也不可將 Token 硬編在程式碼或腳本內。

---

## ⛔ 已棄用（DEPRECATED）的舊作法

以下舊機制**已停止使用**，請勿再採用：
- ❌ `SECRET_BACKEND=local` 與 `/home/ubuntu/agent-data/secrets/<project-name>.env`
- ❌ `.agent/skills/secret_manager/scripts/get_secret.py` 與 `edit_secret.py`
- ❌ 手動 `echo 'KEY=...' > ...` 搭配 `head` / `tail` / `cut` 讀取密鑰

> 若所在節點找不到 `scripts/agentos_env.py`，代表該節點的 AgentOS 倉庫版本落後，請先同步（`git pull`）至最新 `main` 分支，切勿退回舊作法。
