# 工具整合對照表

## 概述
本文件說明 SOP 各階段如何與現有工具整合，包括 Redmine、AgentOS、Jira、GitHub 等。

---

## Redmine 整合

| SOP 階段 | Redmine 對應功能 | 操作說明 | 自動化建議 |
|---------|---------------|---------|-----------|
| **階段 0** | 建立 Issue（需求） | 建立「需求釐清」Issue，設定成功標準 | AI 自動生成 Issue 描述 |
| **階段 1** | 建立子任務 | 將 WBS 轉為 Redmine 子任務 | AI 自動建立任務樹 |
| **階段 2** | 更新任務狀態 | 每日更新任務進度（%） | AI 自動更新進度報告 |
| **階段 3** | 追蹤器 + 儀表板 | 設定 KPI 追蹤器，建立儀表板 | AI 自動生成 KPI 報告 |
| **階段 4** | 建立版本（Version） | 建立交付版本，關聯 Issue | AI 自動生成版本說明 |
| **階段 5** | 建立「複盤」Issue | 建立複盤 Issue，關聯原專案 | AI 自動生成複盤報告 |

### Redmine 欄位對應
```
SOP 欄位 → Redmine 欄位
---------------------------------
任務描述 → Issue 主題
成功標準 → 描述欄位（使用模板）
執行模式 → 自訂欄位「執行模式」
里程碑 → 版本（Version）
KPI → 自訂欄位「進度%」「品質%」
時效性 → 自訂欄位「有效至日期」
```

### Redmine 自動化腳本範例
```powershell
# 階段 1：自動建立 WBS 子任務
$parentIssueId = 12345
$wbsTasks = @(
    @{Subject="Phase 1: 需求確認"; EstimatedHours=16},
    @{Subject="Phase 2: 開發"; EstimatedHours=64},
    @{Subject="Phase 3: 測試"; EstimatedHours=24}
)

foreach ($task in $wbsTasks) {
    # 呼叫 Redmine API 建立子任務
    # ...
}
```

---

## AgentOS 整合

| SOP 階段 | AgentOS 對應功能 | 操作說明 | 自動化建議 |
|---------|---------------|---------|-----------|
| **階段 0** | 建立 Goal | 建立「任務釐清」Goal，設定成功標準 | AI 自動生成 Goal 描述 |
| **階段 1** | 建立子 Goal | 將 WBS 轉為 AgentOS 子 Goal | AI 自動建立 Goal 樹 |
| **階段 2** | 執行 Goal | 每日更新 Goal 狀態 | AI 自動執行任務 |
| **階段 3** | 監控儀表板 | 設定 KPI 監控，建立告警 | AI 自動監控並告警 |
| **階段 4** | 建立 Deliverable | 建立交付物記錄 | AI 自動生成交付清單 |
| **階段 5** | 建立 Retrospective | 建立複盤記錄，關聯原 Goal | AI 自動生成複盤報告 |

### AgentOS Goal 結構範例
```
Goal: 開發客戶資料匯入工具
├── SubGoal: 階段 0 - 任務釐清（狀態：完成）
├── SubGoal: 階段 1 - 規劃拆解（狀態：完成）
│   ├── SubGoal: Task 1.1 - 需求確認
│   ├── SubGoal: Task 1.2 - WBS 建立
│   └── SubGoal: Task 1.3 - 風險評估
├── SubGoal: 階段 2 - 執行產出（狀態：進行中）
│   ├── SubGoal: Task 2.1 - CSV 模組
│   └── SubGoal: Task 2.2 - Excel 模組
├── SubGoal: 階段 3 - 監控調整（狀態：監控中）
├── SubGoal: 階段 4 - 交付驗收（狀態：待執行）
└── SubGoal: 階段 5 - 複盤知識（狀態：待執行）
```

---

## Jira 整合

| SOP 階段 | Jira 對應功能 | 操作說明 | 自動化建議 |
|---------|-------------|---------|-----------|
| **階段 0** | 建立 Epic | 建立「需求釐清」Epic | AI 自動生成 Epic 描述 |
| **階段 1** | 建立 Story + Task | 將 WBS 轉為 Story/Task | AI 自動建立任務樹 |
| **階段 2** | 更新 Sprint | 每日更新 Sprint 進度 | AI 自動更新 Story Point |
| **階段 3** | 儀表板 + 報告 | 設定 KPI 儀表板 | AI 自動生成燃盡圖 |
| **階段 4** | 建立 Release | 建立交付版本 | AI 自動生成 Release Note |
| **階段 5** | 建立 Retrospective Issue | 建立複盤 Issue | AI 自動生成複盤報告 |

### Jira Workflow 對應
```
SOP 狀態 → Jira 狀態
-------------------------
未開始 → To Do
進行中 → In Progress
待審查 → In Review
已完成 → Done
需修改 → Reopened
```

---

## GitHub/GitLab 整合

| SOP 階段 | Git 對應功能 | 操作說明 | 自動化建議 |
|---------|-----------|---------|-----------|
| **階段 0** | 建立 Issue | 建立需求 Issue | AI 自動生成 Issue |
| **階段 1** | 建立 Branch 策略 | 為每個 Phase 建立 Branch | AI 自動建立 Branch |
| **階段 2** | Commit + PR | 每日 Commit，建立 PR | AI 自動 Commit + PR |
| **階段 3** | CI/CD 監控 | 設定 CI/CD 儀表板 | AI 自動監控測試 |
| **階段 4** | Release + Tag | 建立 Release Tag | AI 自動生成 Release |
| **階段 5** | 建立 Discussion | 建立複盤 Discussion | AI 自動生成複盤 |

### Git Branch 策略範例
```
main
├── feature/phase0-requirement
├── feature/phase1-planning
├── feature/phase2-execution
│   ├── feature/task-2-1-csv-module
│   └── feature/task-2-2-excel-module
├── feature/phase3-monitoring
├── feature/phase4-delivery
└── feature/phase5-retrospective
```

---

## 通用工具整合

### 時效性追蹤工具
| 工具類型 | 推薦工具 | 整合方式 |
|---------|---------|---------|
| 日曆提醒 | Google Calendar / Outlook | 自動建立「數據更新提醒」事件 |
| 監控儀表板 | Grafana / Power BI | 自動生成 KPI 儀表板 |
| 文件版本 | Google Docs / Notion | 自動標註版本與有效期限 |
| 通知系統 | Slack / Teams | 自動發送 KPI 警報 |

### 自動化腳本範例（時效性監控）
```python
# 檢查所有交付物的時效性
import datetime

def check_timeliness(deliverables):
    today = datetime.date.today()
    expired = []
    expiring_soon = []
    
    for d in deliverables:
        expiry_date = datetime.datetime.strptime(d['valid_until'], '%Y-%m-%d').date()
        
        if expiry_date < today:
            expired.append(d)
        elif (expiry_date - today).days < 30:
            expiring_soon.append(d)
    
    # 發送通知
    if expired:
        send_alert(f"⚠️ {len(expired)} 個交付物已過期！", expired)
    if expiring_soon:
        send_alert(f"🔔 {len(expiring_soon)} 個交付物即將過期", expiring_soon)
```

---

## 工具選擇建議

### 小型團隊（< 5 人）
- **推薦**：Redmine + GitHub + Google Calendar
- **理由**：免費、易上手、整合簡單

### 中型團隊（5-20 人）
- **推薦**：Jira + GitLab + Slack + Grafana
- **理由**：功能完整、自動化程度高

### 大型團隊（> 20 人）
- **推薦**：AgentOS + Jira + GitLab + Power BI + Teams
- **理由**：企業級功能、完整監控、跨平台整合

---

## 快速開始指南

### 步驟 1：選擇主要工具
根據團隊規模選擇上述工具組合

### 步驟 2：設定欄位與模板
- 在工具中建立 SOP 自訂欄位（執行模式、時效性、KPI）
- 建立 Issue/Goal 模板（階段 0-5 模板）

### 步驟 3：設定自動化
- 建立自動化腳本（Python/PowerShell）
- 設定 Cron Job 或 CI/CD 觸發器

### 步驟 4：培訓團隊
- 提供 SOP 使用手冊
- 進行工具操作培訓
- 建立 FAQ 文件

---

**版本**：v1.0  
**最後更新**：2026-12-04  
**適用工具**：Redmine, AgentOS, Jira, GitHub, GitLab, Slack, Teams
