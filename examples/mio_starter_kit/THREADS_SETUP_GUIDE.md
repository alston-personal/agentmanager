# 3 分鐘打通個人 Threads 自動發文與永久自動續期指南

> 本指南適用「在自己的主機／電腦上，用自己的帳號替 Clone 出來的 AI 角色自動發 Threads」，**不需要自架公開 HTTPS Callback 網域，也不需要申請 Meta App Review 公開審查**。

---

## 第一步：到 Meta Developers 領取初始 60 天長期 Token（免審查）

1. 前往 Meta Developers 後台建立一個新的開發模式 App（`https://developers.facebook.com/apps`）。
2. 在 App 用途（Use cases）選擇 **Access the Threads API**，權限至少勾選：
   - `threads_basic`
   - `threads_content_publish`
   - （選配，若未來要擴充讀留言／數據分析：`threads_read_replies`、`threads_manage_replies`、`threads_manage_insights`）
3. 進入左側 **App Roles → Roles → Threads Testers**：
   - 把您要讓 AI 角色發文的 **個人／角色 Threads 帳號** 加入為 Threads Tester。
   - 打開手機或網頁版 Threads App →「設定 → 帳號 → 網站權限 → 邀請」→ 對剛剛的測試邀請按下 **接受（Accept）**。
4. 回到 Meta Developers 後台 → **Use cases → Access the Threads API → Customize → Settings → User Token Generator**：
   - 找到剛剛接受邀請的帳號，按下 **Generate Token**，複製這組 **60 天長期 Token**。

---

## 第二步：一鍵驗證並安全寫入本機憑證庫（`chmod 0600`）

執行工具箱內附的初始化工具，驗證 Token 身分並寫入角色目錄旁的憑證庫（預設不會在螢幕印出任何密鑰）：

```bash
python3 src/init_threads_token.py --credential-path ./lan_persona/credentials.json
# 依提示貼上剛領到的 Token 按 Enter（或先 export THREADS_ACCESS_TOKEN 再執行）
```

成功後您會看到只含帳號 ID 與 `username` 的安全收據，代表憑證已用 `0600` 權限原子寫妥。

---

## 第三步：啟動「自動發文 ＋ 每 15 天自動續期」無斷點閉環

1. **測試發布第一篇正式貼文**：
   ```bash
   python3 src/autonomous_persona_loop.py --persona-dir ./lan_persona --publish-threads
   ```
   `autonomous_persona_loop.py` 會**優先讀取 `./lan_persona/credentials.json` 內最新續期後的 Token**（也支援透過 `--credential-path` 或 `THREADS_CREDENTIAL_PATH` 指定共用路徑；若無憑證檔才會退回讀取 `THREADS_ACCESS_TOKEN` 環境變數）。
2. **設定每 15 天自動續期＋每 4 小時自動發文**（參考 `deploy/` 內範本）：
   - `src/threads_oauth_refresher.py --credential-path ./lan_persona/credentials.json --receipt-path ./lan_persona/refresh_latest.json`
     會在 60 天效期過半前自動呼叫 Meta `th_refresh_token` 換發新 Token、核對 `/v1.0/me` 身分後寫回同一份 `credentials.json`。
   - `src/autonomous_persona_loop.py` 下次醒來就會直接吃到最新續期後的 Token，做到真正「一次設定、全年無人值守不掉線」。

> **注意**：Meta 規定剛簽發未滿 24 小時的新 Token 尚不需／無法立即續期；把 `systemd-token-refresh.timer` 設在每月 1 號與 15 號（每 ~15 天）即可完美避開冷卻並遠早於 60 天過期。
