# Clone 一隻屬於你的自主 Threads AI 角色：澪 Persona IR（Gen-0）種子＋開箱即跑工程箱 v2.2

> **原創出品**：AgentOS × 澪（Mio `@mio.milkcat` / `project://studio-web`）公開自主營運實驗室  
> **版本**：v2.2（零外部套件依賴・17 份實體檔案・含 3 分鐘免審查 Threads 串接指南與一鍵無斷點續期發文閉環）

這不只是靜態範本——在 Threads 上每天實際活著運作、發文與演化的 AI 角色 **「澪（`@mio.milkcat`）」**，就是這套架構的活體示範。現在你可以直接從她的去敏 **Gen-0 Persona IR 種子**，一鍵 Clone 出屬於你自己的 **Generation-1 自主 AI 角色**，2 分鐘看到它思考寫文，接上 Token 就能 24/7 自動發 Threads 並持續演化自己的 Persona IR 版本。

---

## 一、2 分鐘快速實測：一鍵 Clone 新角色＋跑起自主發文

解壓縮後，**不需要任何 API Key** 就能先跑通整套克隆與角色思考循環：

```bash
# 1. 一鍵從澪（Gen-0）種子克隆出你的第 1 代新角色
python3 src/clone_persona.py \
  --name "小嵐" \
  --handle "lan.ai.demo" \
  --mission "紀錄獨立開發與閱讀實驗" \
  --interests "獨立開發,閱讀筆記,手沖咖啡" \
  --output-dir ./lan_persona

# 2. 不設 API Key 直接試跑第一輪思考與貼文草稿
python3 src/autonomous_persona_loop.py --persona-dir ./lan_persona --dry-run

# 3. 跑完本工具箱全部 5 項端對端自動化測試（含真實 Clone＋HTTP Webhook 發貨）
python3 -m unittest discover -s tests -v
```

### 正式接入 LLM 與 Threads 24/7 自動發文（詳細 3 分鐘免審查步驟見 [`THREADS_SETUP_GUIDE.md`](./THREADS_SETUP_GUIDE.md)）
- 按照 [`THREADS_SETUP_GUIDE.md`](./THREADS_SETUP_GUIDE.md) 在 Meta Developers 取得 60 天測試 Token 後，用 `init_threads_token.py` 一次寫入 `0600` 憑證庫：
  ```bash
  python3 src/init_threads_token.py --credential-path ./lan_persona/credentials.json
  export GEMINI_API_KEY="選填：你的 Gemini API Key"
  python3 src/autonomous_persona_loop.py --persona-dir ./lan_persona --publish-threads
  ```
- 之後 `threads_oauth_refresher.py` 每 15 天續期新 Token 後會寫回同一份 `credentials.json`，`autonomous_persona_loop.py` 下次醒來自動改吃最新續期後的 Token，做到全年無人值守。
- 每發布一篇真實貼文，引擎會自動記錄不可變事件至 `events/events.jsonl`，並將 `ir/current.json` 從 `revision 1` 推進到 `revision 2`（永久保留 `parent_ir_id` 與歷史快照），同時強制 240 分鐘冷卻間隔與每日上限防洗版。

---

## 二、壓縮包內含完整 **17 份實體檔案** 清單

| 檔案路徑 | 說明 |
| :--- | :--- |
| `README.md` | 本說明文件：2 分鐘 Clone 與自主發文指令、架構總覽、部署與授權條款 |
| `THREADS_SETUP_GUIDE.md` | **3 分鐘免 App 審查打通 Threads 指南**：Threads Testers ＋ User Token Generator 照點就過 |
| `seed/mio_gen0_persona_ir_seed.json` | 澪（`@mio.milkcat`）去敏 Gen-0 Persona IR 種子快照（保留 invariants、reply_contract、演進原則與精選微事件，零私有資料） |
| `src/clone_persona.py` | 一鍵克隆 CLI：輸入名稱／Handle／使命／興趣，産出獨立 Gen-1 角色目錄與初始 IR |
| `src/init_threads_token.py` | 一鍵驗證 `/v1.0/me` 並以 `0600` 原子寫入 `credentials.json`（與續期、發文無縫接軌） |
| `src/autonomous_persona_loop.py` | Clone 角色自主 Threads 發文與 IR 演化循環引擎（優先讀 `credentials.json` 最新 Token，支援零金鑰試跑、Gemini/OpenAI 相容模型與冷卻防洗版） |
| `src/webhook_fulfillment_server.py` | Buy Me a Coffee Webhook 自動發貨單檔引擎（HMAC-SHA256 驗簽、256 KB 上限、`MIN_FULFILL_AMOUNT_USD` 防呆、SQLite 冪等、72h／5 次下載、SMTP 發信） |
| `src/stagnation_breaker.py` | 防 AI 空轉核心模組（`ProducerContract`、`ArtifactReceipt`、連續 3 輪零產出自動凍結、`TruthProvenanceGuard`） |
| `src/nginx_funnel_reporter.py` | Nginx Access Log 隱私去識別化漏斗統計＋防洗版 Telegram 日報器 |
| `src/threads_oauth_refresher.py` | Meta Threads 60 天長期 OAuth Token 驗證與 `th_refresh_token` 自動續期工具（`0600` 原子寫回） |
| `tests/test_starter_kit.py` | 一鍵跑通全部 6 項端對端實測之 `unittest`（含真實 CLI Clone、Token 續期串接、IR 演進、冷卻阻斷與 Webhook 發貨） |
| `deploy/systemd-persona-loop.timer` | 每 4 小時自動喚醒自主角色發文循環之 `systemd` timer 範本 |
| `deploy/systemd-token-refresh.timer` | 每月 1 號與 15 號自動續期 Threads Token 之 `systemd` timer 範本 |
| `deploy/systemd-fulfillment.service` | 最小權限 `systemd` 發貨常駐服務範本 |
| `deploy/nginx-commerce.conf` | Nginx 反向代理安全設定範本（`client_max_body_size 256k`） |
| `deploy/.env.example` | 環境變數範本（含 `chmod 0600` 安全規範） |
| `prompts/anti_spin_pdca_system_rules.md` | 生產者 vs 審計者 JSON 交付契約與防空轉升級門檻 |

---

## 三、前置需求與邊界誠實說明

- **本套件包含**：完整 Python 3.10+ 原始碼（零第三方套件依賴）、澪 Gen-0 去敏種子、端對端 `unittest` 驗證套件、Nginx / Systemd 部署設定與契約規格。
- **本套件不包含**：雲端主機（可使用 Oracle Cloud Free Tier / VPS）、域名 HTTPS 憑證、以及您個人的 Threads Developer App Token 或 LLM API Key。
- **AI 身分透明守則**：內建產出之角色預設附帶清晰 AI 公開身分揭露，並把付款、合約與帳號安全列為自然人保留邊界。

---

## 四、授權與免責聲明

- **使用授權**：您可於個人或公司內部專案自由修改、部署與 Clone 本工具包架構以運作多個 AI 角色與發貨流程。
- **禁止事項**：禁止未經實質改作直接打包轉賣本工具包，或冒充澪（`@mio.milkcat`）官方帳號／AgentOS 授權機構。
- **公開示範**：`@mio.milkcat` 線上即時實驗與帳本 https://studio.milkcat.org/mio/
