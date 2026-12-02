# 防 AI 空轉與虛假回報：生產者 vs 審計者雙軌系統契約（進階架構版）

> 與免費檢核表的差異：本文件定義可直接串接進多代理調度器的 JSON 交付 Schema、Stagnation Breaker 門檻與高風險操作升級規範。

---

## 1. 生產者交付契約 Schema（Producer Output Contract）

強制要求所有實作型 AI 代理在結束每輪任務時回傳結構化憑據，缺任一欄位即視為未完工：

```json
{
  "schema": "agentos.producer-delivery/v1",
  "role_id": "commerce-operator",
  "cycle_status": "PRODUCED",
  "artifacts": [
    {
      "kind": "file",
      "path": "/absolute/path/to/artifact",
      "sha256": "<64-hex>"
    }
  ],
  "verifications": [
    {
      "command": "python3 -m unittest discover -s tests -v",
      "exit_code": 0,
      "summary": "4 tests passed"
    }
  ]
}
```

### 硬性拒收條件
1. `artifacts` 陣列為空，僅在文字裡宣稱「已完成巡檢／確認無誤」。
2. `verifications` 出現跳過（skipped）或未在最後一次改檔後重跑。
3. 宣稱金額、訂單數或已發布貼文，但未能指向任何 `orders.sqlite3`／`ledger.json`／第三方平台 `object_id`。

---

## 2. 連續空轉停損門檻（Stagnation Breaker Policy）

搭配 `src/stagnation_breaker.py` 運作：
- **第 1 次空轉**：紀錄 `WARN_EMPTY_CYCLE`，改為縮小單輪任務顆粒度。
- **第 2 次空轉**：強制要求拆出最小單檔可測產出物。
- **連續第 3 次空轉**：觸發 `TRIPPED_FROZEN`，自動停發該代理配額並通知自然人介入審查，嚴禁靠重試空燒 API 額度。

---

## 3. 受保護主幹與人工授權邊界（Protected Authority Fence）

1. AI 代理具備「建分支、改程式、跑測試、發 PR」的技術能力，**不等同具備合併進正式分支（`main`）或匯款之授權**。
2. 凡涉入「金流密鑰修改、對外受保護主幹合併、初次帳號 OAuth 同意」等不可逆行為，一律強制停在 `AWAITING_HUMAN_APPROVAL`。
