---
name: script_crystallizer
description: 將 AI 推理後已驗證可行的重複性工作流程，結晶（Crystallize）為 0-token 確定性 Python 腳本，並自動掛載 heal_runner 例外自癒與單元測試骨架。
---

# Script Crystallizer（推理結晶為腳本技能）

## 核心目標
落實 AgentOS「**推理一次、確定性執行 N 次、遇例外才喚醒 LLM**」的節能閉環：
1. **平時 0 token**：將已驗證的操作步驟固化為確定性腳本，重複執行不再消耗 LLM token。
2. **例外不卡死**：結晶出的腳本自動掛載 `scripts/heal_runner.py`（`@heal_on_error` / `run_command_with_heal`），遇到非預期錯誤或環境變動時自動喚醒 LLM 診斷並寫入審計帳本。
3. **杜絕 Scratch 孤兒**：產出物直接符合 Repo 標準格式（含 `--dry-run` 與單元測試骨架），避免停留在臨時腳本。

## 觸發時機
- 同一類型的多步驟操作已重複出現 ≥ 2 次。
- 在對話中剛跑通一段穩定的工具／指令流程，準備交給排程或背景任務定期執行。
- 使用者明確要求「把剛剛的做法做成腳本」。

## 標準執行流程
1. **抽取確定性步驟**：將本次推理驗證成功的動作整理成 JSON 陣列（每步包含 `name` 與 `command`）。
2. **執行結晶產生器**：
   ```bash
   python3 scripts/script_crystallizer.py \
     --name sync_daily_metrics \
     --description "每日同步指標並檢查異常" \
     --steps-json '[{"name": "check_health", "command": ["python3", "scripts/system_health_probe.py"]}]'
   ```
3. **補齊測試與驗證**：
   - 先執行產出腳本的 `--dry-run` 確認步驟清單無誤。
   - 執行 `python3 -m unittest` 驗證產出的測試骨架通過。
   - 確認無硬編密鑰（統一透過 `agent_core.env_store`）與無寫死單機路徑（使用 `AGENT_DATA_ROOT` 或相對路徑）。
