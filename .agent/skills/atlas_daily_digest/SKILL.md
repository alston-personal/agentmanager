---
name: atlas_daily_digest
description: 執行 Atlas 每日系統健檢與主動簡報：彙整失敗服務、公開站點、超大日誌、小說與排程狀態、Open PR、Canonical IR 待辦與最近 7 天可點擊 Antigravity 對話連結。
---

# Atlas 每日系統健檢技能 (`atlas_daily_digest`)

當使用者詢問「目前系統狀況？」「有沒有掉鏈或卡住的任務？」「跑一次 Atlas 健檢」時，直接執行本技能對應的標準腳本，確保按需查詢與每日定時推播使用同一份真相來源。

## 執行指令

```bash
python3 scripts/atlas_daily_digest.py --markdown
```

若需輸出結構化 JSON 或主動推送至 Telegram：

```bash
python3 scripts/atlas_daily_digest.py --json
python3 scripts/atlas_daily_digest.py --markdown --notify-telegram
```

## 輸出規範
- 遵循**異常優先**原則：優先凸顯 `failed` systemd units、公開站點非 200、>1 GB 日誌檔與待核准 Open PR。
- 對話摘要必須保留可點擊的 `[標題](conversation://<conversation-id>)` 連結。
