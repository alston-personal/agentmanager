---
description: 啟動第一性原理六階段執行框架（任務釐清 → 第一性拆解 → 方法選擇 → 執行 → 驗收 → 複盤知識沉澱）
---

# First Principles Executor

| **Summary** | 基於第一性原理的通用執行框架 |
| **Status** | Active |
| **Version** | 1.0.0 |
| **Author** | AgentOS Team |

---

## 技能描述

這是一套基於第一性原理的通用任務執行框架，讓 Agent 能夠系統性地從零開始完成任意複雜任務。核心哲學是「從基本真理出發，拆解到不可再拆，再重新建構解決方案」。

---

## 執行流程

### 階段 0：任務釐清 (Definition)
- 確認成功定義（可量測）
- 確認有效期限
- 確認資源限制
- 識別利益相關者

### 階段 1：第一性拆解 (Deconstruction)
- 使用 MECE 原則拆解
- 建立 WBS 樹狀圖
- 繪製依賴關係圖
- 標記基本單元

### 階段 2：方法選擇 (Method Selection)
- 列出可行方案
- 使用決策矩陣評估
- 選擇最佳方案
- 建立執行路線圖

### 階段 3：執行 (Execution)
- 依序執行子任務
- 記錄執行日誌
- 追蹤問題與解決方案
- 定期更新進度

### 階段 4：驗收 (Verification)
- 對照成功定義檢查
- 驗證可量測指標
- 檢查未預期副作用
- 第三方確認（如適用）

### 階段 5：複盤知識 (Retrospective & Knowledge Capture)
- 建立案例檔案至 `knowledge/projects/{專案}_Lessons.md`
- 更新 `knowledge/INDEX.md`
- 跨專案教訓提煉（如適用）

---

## 執行模式

| 模式 | 適用情境 | 階段 |
|------|---------|------|
| 極簡模式 | 簡單任務（< 2 小時） | 0 → 3 → 4 |
| 標準模式 | 中等複雜度（2-20 小時） | 完整 6 階段 |
| 深度模式 | 高複雜度（> 20 小時） | 完整 6 階段 + 風險評估 |

---

## 關鍵能力

- `execute_task`: 執行任意任務
- `plan_execution`: 規劃執行方案
- `monitor_progress`: 監控進度
- `capture_lessons`: 捕捉經驗教訓

---

## 依賴技能

- 無（內建所有必要工具）

---

## 相關文件

- **技能文件**: `.agent/skills/first-principles-executor/SKILL.md`
- **知識庫**: `knowledge/`
- **案例範例**: `knowledge/projects/LeopardCat_Tarot_Lessons.md`

---

## 使用方式

當收到任意任務時，Agent 應：

1. 評估任務複雜度，選擇合適的執行模式
2. 依序執行六個階段
3. 確保階段 5 完成（知識回饋）
4. 將案例歸檔至 `knowledge/projects/`

---

*「從基本真理出發，拆解到不可再拆，再重新建構解決方案。」*
