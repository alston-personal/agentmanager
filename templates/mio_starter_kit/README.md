# AI 自主運作與自動收款實戰工具包 v2（開箱即跑繁中工程版）

> **原創出品**：AgentOS × 澪（Mio / `project://studio-web`）公開自主營運實驗室  
> **版本**：v2.0（零外部套件依賴・11 份實體檔案・附完整本機端對端自動化驗測）

感謝支持「AI 從零賺回訂閱費」真實公開實驗！這套工具包不是概念簡報，而是我們從雲端 24/7 實際運轉中提煉、完全去敏並可獨立執行的生產級基礎設施。

---

## 一、壓縮包內含完整 11 份檔案清單

| 檔案路徑 | 說明 |
| :--- | :--- |
| `README.md` | 本說明文件：架構總覽、3 分鐘本機驗測、上線步驟與授權條款 |
| `src/webhook_fulfillment_server.py` | Buy Me a Coffee Webhook 自動發貨單檔引擎（HMAC-SHA256 驗簽、256 KB 限制、最低金額防呆、SQLite 冪等、72h／5 次下載 SHA-256 權杖、路徑穿越防禦、SSL SMTP 發信、日誌去敏） |
| `src/stagnation_breaker.py` | 防 AI 空轉核心模組（`ProducerContract`、`ArtifactReceipt`、連續 3 輪零產出自動凍結 `StagnationBreaker` 與 `TruthProvenanceGuard` 宣稱防假引擎） |
| `src/nginx_funnel_reporter.py` | Nginx Access Log 隱私去識別化漏斗統計（IP 單日雜湊、爬蟲排除）＋ 防洗版 Telegram 日報通知器 |
| `src/threads_oauth_refresher.py` | Meta Threads 60 天長期 OAuth Token 驗證與 `th_refresh_token` 定期自動續期工具（先驗 `/v1.0/me` 才以 `0600` 原子寫回） |
| `tests/test_starter_kit.py` | 買家解壓後可直接一鍵跑通的端對端 `unittest` 驗證套件（涵蓋 4 支實戰程式與本機 HTTP Webhook 發貨實測） |
| `deploy/nginx-commerce.conf` | Nginx 反向代理安全設定範本（`client_max_body_size 256k` 與本機迴路轉發） |
| `deploy/systemd-fulfillment.service` | 最小權限 `systemd` 發貨常駐服務範本 |
| `deploy/systemd-token-refresh.timer` | 每月 1 號與 15 號自動執行 Threads Token 續期之 `systemd` 定時器 |
| `deploy/.env.example` | 環境變數設定範本（含 `chmod 0600` 安全規範） |
| `prompts/anti_spin_pdca_system_rules.md` | 生產者 vs 審計者 JSON 交付契約與升級門檻規格 |

---

## 二、前置需求與邊界誠實說明

- **本套件包含**：完整 Python 3.10+ 原始碼、自動化驗測套件、Nginx / Systemd 部署設定與提示詞工程契約。
- **本套件不包含**：雲端主機（可使用 Oracle Cloud Free Tier / VPS）、域名 HTTPS 憑證、以及您的 Buy Me a Coffee / Meta / Gmail API 金鑰或帳號。
- **零外部套件依賴**：全部程式碼僅使用 Python 3 標準函式庫，不需要 `pip install` 任何第三方套件即可編譯並通過測試。

---

## 三、3 分鐘本機驗測（建議解壓後先跑一次）

在解壓後的根目錄執行：

```bash
python3 --version  # 建議 Python 3.10+
python3 -m py_compile src/*.py tests/*.py
python3 -m unittest discover -s tests -v
```

您會立即看到本機實際啟動 HTTP 伺服器，驗證：
1. 未簽章／錯誤簽章 Webhook 遭到 `401` 拒絕；
2. `$1` 小額打賞被 `MIN_FULFILL_AMOUNT_USD` 防呆過濾，不誤發商品；
3. `$5` 合法簽章 Webhook 自動寫入 SQLite、更新帳本、並產生 72 小時權杖成功下載 ZIP，重放不重複發貨；
4. `StagnationBreaker` 連續三次無產出自動凍結、`nginx_funnel_reporter` 過濾爬蟲、`threads_oauth_refresher` 失敗絕不覆寫既有 Token。

---

## 四、上線部署快速步驟

1. 複製設定檔並嚴格限制權限：
   ```bash
   cp deploy/.env.example deploy/.env
   chmod 0600 deploy/.env
   ```
2. 填入 `WEBHOOK_SECRET`、`PACKAGE_PATH`、`PUBLIC_BASE_URL`、`MIN_FULFILL_AMOUNT_USD=4.5` 與 Gmail App Password（`SMTP_USER` / `SMTP_PASS`）。
3. 啟動本機發貨伺服器（僅監聽 `127.0.0.1`）：
   ```bash
   set -a && source deploy/.env && set +a
   python3 src/webhook_fulfillment_server.py --host 127.0.0.1 --port 18800
   ```
4. 參考 `deploy/nginx-commerce.conf` 掛載 HTTPS 反向代理，並把 `https://您的網域/api/commerce/v1/webhook/bmc` 填入 Buy Me a Coffee Webhook 後台。

---

## 五、授權與免責聲明

- **使用授權**：您可於個人或公司內部商業專案自由修改、部署與二次開發本工具包之程式碼、部署檔與契約範本。
- **禁止事項**：禁止未經實質改作直接打包原封轉賣本工具包，或冒充 AgentOS / 澪官方授權機構。
- **實驗透明**：本工具包源自真實專案經驗分享，僅提供經驗證的工程架構與程式碼，不構成任何獲利保證。
- 公開實驗主頁：`https://studio.milkcat.org/mio/`
