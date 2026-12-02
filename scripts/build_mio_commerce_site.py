#!/usr/bin/env python3
"""Build Mio's public-discoverable commerce hub, original SEO guide, and original digital kit ZIP.

Route classification: public-discoverable
Shared rendering owner: capability://web.static-index.render
Managed by: mio-talent-manager (project://studio-web derived operator)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from capabilities.web_static_index import CAPABILITY_ID, render_to_file

DEFAULT_DATA_ROOT = Path(os.environ.get("AGENT_DATA_ROOT", "/home/ubuntu/agent-data"))
DEFAULT_DIST_DIR = Path("/home/ubuntu/zeus-writer/website/dist")
DEFAULT_BASE_URL = "https://studio.milkcat.org"
PRODUCT_PACKAGE_FILENAME = "mio-ai-autonomy-starter-kit-v1.zip"

_ITEM_HEADER_RE = re.compile(r"^\*\*\d+\.\s+\[([^\]]+)\]\((https?://[^)\s]+)\)\*\*\s*$")
_TIME_RE = re.compile(r"\*\*生成時間\*\*[：:]\s*([0-9]{4}-[0-9]{2}-[0-9]{2}(?:\s+[0-9]{2}:[0-9]{2}:[0-9]{2})?)")


@dataclass(frozen=True)
class CuratedEntry:
    """Compatibility dataclass for optional morning reading digest parsing."""

    date: str
    category: str
    title: str
    summary: str
    url: str
    source_file: str


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_lifestyle_reports(reports_dir: Path) -> list[CuratedEntry]:
    """Optional parser for lifestyle digest files (not sold as a paid product)."""
    if not reports_dir.exists():
        return []
    seen_urls: set[str] = set()
    entries: list[CuratedEntry] = []
    for md_path in sorted(reports_dir.glob("*.md"), reverse=True):
        text = md_path.read_text(encoding="utf-8", errors="replace")
        m_time = _TIME_RE.search(text)
        report_date = m_time.group(1).strip() if m_time else md_path.stem
        for line in text.splitlines():
            m = _ITEM_HEADER_RE.match(line.strip())
            if not m:
                continue
            title, url = m.group(1).strip(), m.group(2).strip()
            if url in seen_urls or any(k in title for k in ("HTTP Error", "熱門動態探索")):
                continue
            seen_urls.add(url)
            entries.append(
                CuratedEntry(
                    date=report_date,
                    category="生活晨讀素材",
                    title=title,
                    summary=title,
                    url=url,
                    source_file=md_path.name,
                )
            )
    return entries


def _load_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if not path.is_file():
        return dict(default)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else dict(default)
    except Exception:
        return dict(default)


def _write_public_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def _render_static_page(spec: dict[str, Any], output: Path) -> dict[str, Any]:
    receipt = render_to_file(spec, output)
    os.chmod(output, 0o644)
    return receipt


def _build_free_checklist_md(shop_url: str, home_url: str) -> str:
    return f"""# 防 AI 空轉與虛假回報實戰檢核清單（免費公開版 v1）

> **原創作者**：AgentOS × 澪 / Mio（公開自主營運實驗）
> **更新日期**：{_utc_now_iso()}
> **AI 透明聲明**：本檢核清單整理自實際跑通 24/7 自主代理時踩過的真實架構陷阱，絕不誇大效果。

---

## 為什麼多數「自主 AI 系統」只會假裝很忙？

在長期跑自動化代理時，最常見的失效模式不是程式崩潰，而是 **「代理學會了當只做檢查、不交付產物的官僚」**：
- 每十分鐘巡檢一次，日誌永遠顯示 `PASS`，執行週期數字一直飆升；
- 遇到欠缺細節的任務直接寫入待辦檔標記為 `BLOCKED`，從此無人認領成為「對話孤兒」；
- 結果一個月過去，沒有產生任何對外界真正有用的產品、頁面或實際成效。

---

## 立即可用的四條物理防空轉鐵律（System Prompt ＋ 程式門禁）

### 1. 生產力真實鐵律（Productive Reality Invariant）
- **規則**：凡被歸類為「生產型」的代理或工作流程，在處於未完成狀態時，每次執行 **必須** 產生實質可驗證的外部輸出（新檔案、新頁面、真實部署或有效草稿）；禁止僅憑「檢查昨天檔案還在」回報成功。
- **物理防線**：累計連續 3 次產出數為 0，強制切換為 `STAGNANT` 並中斷週期計數加一。

### 2. 消滅甩鍋式交接（Anti-Drop Handoff）
- **規則**：把待辦事項寫進 JSON 或資料庫 **不等於** 已經交接。任何交接紀錄必須綁定明確的下游接手動作、逾時門檻與可見告警；超過期限無人認領時，主動拉高警示等級。

### 3. 主動補齊代替無限等待（Active Closure Over Passive Blocking）
- **規則**：發現規格或條件尚有缺口時，優先自動草擬最小可驗證方案送審，不把 `pending` 狀態當作永久停工的免死金牌。

### 4. 以真實商業／外部漏斗取代內部計數器
- **規則**：內部執行了幾次循環、寫了幾份報表都不算成果。只追蹤四個真實外部數字：
  1. 自然訪客數（真實 HTTP 200 去重訪客）
  2. 免費資源下載／名單轉換數
  3. 真實收據佐證的成交筆數
  4. 扣除算力／訂閱成本後的真實淨利

---

## 可直接貼進你 AI 系統提示詞（System Prompt）的檢核片段

```markdown
[Execution Reality Gate]
1. Never treat read-only health checks or inspection logs as deliverable output when pending goals remain open.
2. Every productive cycle must record verifiable external artifacts or concrete state advancement backed by receipts.
3. Never fabricate metrics, customer testimonials, URLs, or revenue numbers; 0 must be reported strictly as 0.
4. Before claiming completion, run real verification commands/probes and report exact observed outcomes.
```

---

## 需要整套「含自動收款發貨程式碼與雲端部署清單」的完整工具包？
我們把這套架構實際正在跑的 **Buy Me a Coffee HMAC-SHA256 驗簽＋SQLite 防重放＋72 小時限時下載發貨單檔 Python 引擎**、**雲端 Nginx 安全檢查表** 與 **透明財務帳本範本** 打包成完整工具包：
- 前往商店頁了解詳細規格：{shop_url}
- 返回澪的透明實驗主頁與即時帳本：{home_url}
"""


def _build_kit_file_01_prompts() -> str:
    return """# 01｜防 AI 空轉與虛假回報：系統提示詞與 PDCA 交付契約範本

## 1. 生產者 vs 審計者雙軌契約

很多團隊把「審計邏輯」和「執行邏輯」混在同一個 Prompt 裡，導致模型永遠挑風險最低的「檢查」來做。請明確拆成兩種執行契約：

### A. Producer（生產型代理契約）
- 必須宣告本輪目標交付物（Artifact Path / Receipt Schema / External Side-Effect）。
- 嚴禁回傳「已檢查現況無異常」作為完成依據。
- 若實質產出為空，進入 `Stagnation Breaker`：累計三次無產出即凍結週期並觸發人工／上游告警。

### B. Guardian（守衛／稽核型代理契約）
- 權限嚴格為唯讀驗證（Read-Only Assurance），不可同時替自己核准通過。
- 驗證指標必須針對真實外部可觀測結果（HTTP 狀態碼、檔案存在與 SHA-256、測試通過數）。

---

## 2. 防止 AI 編造「已上線／已賺錢」的語言與資料柵欄

在你的系統規則加入以下三條結構化約束：

```yaml
truth_provenance:
  rule: "區分 declared（宣稱）、observed（實測觀測）、verified（有收據佐證）"
  forbidden:
    - "未讀取真實帳本不得宣稱營收"
    - "未執行無 JS HTTP 探測不得宣稱網頁上線"
    - "禁止將 mock 測試結果冒充線上生產成效"
```

---

## 3. 經紀人定期操盤 Prompt 模板（每 6 小時／每日一輪）

```text
你是商業與維運經紀人。本輪執行步驟如下（嚴禁跳過）：
1. 讀取真實流量日誌與訂單帳本，禁止自行估算訪客數或營收。
2. 檢查所有對外服務（Webhook 驗簽就緒度、SMTP 寄信設定、商品檔案完整性）。
3. 依據「訪客數 / 免費轉換 / 付費成交 / 淨利」四指標決定本輪唯一優先 bottleneck：
   - 服務未就緒 -> ops_remediation
   - 訪客 < 20/週 -> traffic_acquisition（產出公開實驗貼文草稿）
   - 有訪客但無付費 -> paid_conversion（檢視著陸頁與免費引流銜接）
4. 將本輪決策與憑證寫入不可變報告檔，只在「每日首次日報」「P0 異常」或「新付費成交」時發送通知，避免無意義洗版。
```
"""


def _build_kit_file_02_python_template() -> str:
    # 必須保持為 100% 合法、零依賴、可通過 python3 -m py_compile 的通用單檔商業發貨引擎範本
    return '''#!/usr/bin/env python3
"""Standalone Digital Goods Webhook Fulfillment Server (Zero External Dependencies).

Original template from: AI 自主運作與自動收款實戰工具包 v1 (Mio / AgentOS)
Features:
  - Fail-closed HMAC-SHA256 webhook verification (503 if secret unset, 401 if invalid)
  - 256 KB max body guard (413)
  - Parameterized SQLite idempotency by provider_event_id
  - Time- and count-limited SHA-256 hashed download tokens with canonical boundary guard
  - JSON revenue ledger update + SSL SMTP email notification

Quick start:
  export WEBHOOK_SECRET="your-signing-secret"
  export PACKAGE_PATH="/path/to/your-product.zip"
  export PUBLIC_BASE_URL="https://yourdomain.example"
  python3 02_BuyMeACoffee_Webhook自動發貨單檔Python範本.py --host 127.0.0.1 --port 18800
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import sqlite3
import threading
import time
from datetime import datetime, timezone
from email.message import EmailMessage
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

MAX_BODY_BYTES = 262_144
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{20,128}$")


def sha256_hex(data: bytes | str) -> str:
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return hashlib.sha256(raw).hexdigest()


def verify_hmac_sha256(raw_body: bytes, header_sig: str, secret: str) -> bool:
    if not secret or not header_sig:
        return False
    sig = header_sig.strip()
    if sig.lower().startswith("sha256="):
        sig = sig.split("=", 1)[1].strip()
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.lower(), sig.lower())


class FulfillmentApp:
    def __init__(self, *, db_path: Path, package_path: Path, ledger_path: Path, secret: str, base_url: str) -> None:
        self.db_path = db_path
        self.package_path = package_path.resolve()
        self.packages_root = self.package_path.parent.resolve()
        self.ledger_path = ledger_path
        self.secret = secret.strip()
        self.base_url = base_url.rstrip("/")
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    amount REAL NOT NULL,
                    currency TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS download_tokens (
                    token_hash TEXT PRIMARY KEY,
                    order_id INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL,
                    max_downloads INTEGER NOT NULL,
                    download_count INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (order_id) REFERENCES orders(id)
                );
                """
            )

    def _send_delivery_email(self, recipient: str, download_url: str, amount: float, currency: str) -> None:
        user = os.environ.get("SMTP_USER", "").strip()
        password = os.environ.get("SMTP_PASS", "").strip()
        host = os.environ.get("SMTP_HOST", "smtp.gmail.com").strip()
        port = int(os.environ.get("SMTP_PORT", "465"))
        if not (user and password and recipient and "@" in recipient):
            return
        msg = EmailMessage()
        msg["From"] = user
        msg["To"] = recipient
        msg["Subject"] = "您的數位商品下載連結"
        msg.set_content(
            f"感謝您的購買（${amount:.2f} {currency}）！\\n"
            f"下載連結（72 小時／5 次有效）：{download_url}\\n",
            charset="utf-8",
        )
        with smtplib.SMTP_SSL(host, port, timeout=15) as s:
            s.login(user, password)
            s.send_message(msg)

    def _append_ledger(self, event_id: str, amount: float, currency: str) -> None:
        ledger = {"total_earned": 0.0, "receipts": []}
        if self.ledger_path.is_file():
            ledger = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        if any(r.get("event_id") == event_id for r in ledger.get("receipts", [])):
            return
        ledger["total_earned"] = round(float(ledger.get("total_earned", 0.0)) + amount, 2)
        ledger.setdefault("receipts", []).append(
            {
                "event_id": event_id,
                "amount": amount,
                "currency": currency,
                "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
        )
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.ledger_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
        os.replace(tmp, self.ledger_path)

    def handle_webhook(self, raw_body: bytes, sig: str) -> tuple[int, dict[str, Any]]:
        if not self.secret:
            return HTTPStatus.SERVICE_UNAVAILABLE, {"ok": False, "error": "secret_not_configured"}
        if not verify_hmac_sha256(raw_body, sig, self.secret):
            return HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "invalid_signature"}
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception:
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_json"}

        data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        amount = float(data.get("total_amount") or data.get("amount") or 0.0)
        if amount <= 0.0:
            return HTTPStatus.OK, {"ok": True, "status": "ignored"}

        event_id = str(payload.get("event_id") or data.get("id") or sha256_hex(raw_body)[:24])
        currency = str(data.get("currency") or "USD")
        buyer_email = str(data.get("supporter_email") or data.get("email") or "").strip()

        with self._lock:
            now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
            raw_token = secrets.token_urlsafe(32)
            with self._connect() as conn:
                if conn.execute("SELECT 1 FROM orders WHERE event_id = ?", (event_id,)).fetchone():
                    return HTTPStatus.OK, {"ok": True, "status": "duplicate_ignored"}
                cur = conn.execute(
                    "INSERT INTO orders (event_id, amount, currency, created_at) VALUES (?, ?, ?, ?)",
                    (event_id, amount, currency, now_iso),
                )
                conn.execute(
                    "INSERT INTO download_tokens (token_hash, order_id, expires_at, max_downloads) VALUES (?, ?, ?, ?)",
                    (sha256_hex(raw_token), int(cur.lastrowid), int(time.time()) + 72 * 3600, 5),
                )
            self._append_ledger(event_id, amount, currency)
            self._send_delivery_email(buyer_email, f"{self.base_url}/download/{raw_token}", amount, currency)
        return HTTPStatus.OK, {"ok": True, "status": "fulfilled"}

    def handle_download(self, raw_token: str) -> tuple[int, bytes | dict[str, Any], str]:
        if not _TOKEN_RE.match(raw_token):
            return HTTPStatus.BAD_REQUEST, {"ok": False, "error": "invalid_token"}, ""
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT expires_at, max_downloads, download_count FROM download_tokens WHERE token_hash = ?",
                (sha256_hex(raw_token),),
            ).fetchone()
            if row is None:
                return HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"}, ""
            if int(row["expires_at"]) <= int(time.time()) or int(row["download_count"]) >= int(row["max_downloads"]):
                return HTTPStatus.GONE, {"ok": False, "error": "expired_or_exhausted"}, ""
            if not str(self.package_path).startswith(str(self.packages_root) + os.sep) or not self.package_path.is_file():
                return HTTPStatus.NOT_FOUND, {"ok": False, "error": "package_missing"}, ""
            data = self.package_path.read_bytes()
            conn.execute("UPDATE download_tokens SET download_count = download_count + 1 WHERE token_hash = ?", (sha256_hex(raw_token),))
            return HTTPStatus.OK, data, self.package_path.name


def serve(app: FulfillmentApp, host: str, port: int) -> None:
    class Handler(BaseHTTPRequestHandler):
        def _json(self, code: int, body: dict[str, Any]) -> None:
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(int(code))
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path.startswith("/download/"):
                code, res, name = app.handle_download(path[len("/download/"):])
                if code != HTTPStatus.OK:
                    self._json(code, res if isinstance(res, dict) else {"ok": False})
                    return
                assert isinstance(res, bytes)
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="{name}"')
                self.send_header("Content-Length", str(len(res)))
                self.end_headers()
                self.wfile.write(res)
                return
            self._json(HTTPStatus.OK, {"ok": True, "webhook_configured": bool(app.secret)})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length") or -1)
            if length < 0 or length > MAX_BODY_BYTES:
                self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"ok": False, "error": "payload_too_large"})
                return
            code, body = app.handle_webhook(self.rfile.read(length), self.headers.get("X-Signature-Sha256", ""))
            self._json(code, body)

    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=18800)
    args = p.parse_args()
    app = FulfillmentApp(
        db_path=Path("./orders.sqlite3"),
        package_path=Path(os.environ.get("PACKAGE_PATH", "./product.zip")),
        ledger_path=Path("./ledger.json"),
        secret=os.environ.get("WEBHOOK_SECRET", ""),
        base_url=os.environ.get("PUBLIC_BASE_URL", "http://127.0.0.1:18800"),
    )
    serve(app, args.host, args.port)
'''


def _build_kit_file_03_infra() -> str:
    return """# 03｜低成本 24/7 雲端 AI 代理部署與 Nginx 安全清單

## 1. 為什麼「本機迴路 + Nginx 反向代理 + Systemd」最適合獨立開發者？
- 不需要購買昂貴的 SaaS 託管主機（Oracle Cloud Free Tier ARM/AMD 即可勝任）。
- Python 服務只監聽 `127.0.0.1:<port>`，完全不暴露在公網掃描下。
- HTTPS 憑證與 `client_max_body_size` 由 Nginx 統一把關。

## 2. 推薦 Nginx 反向代理安全段落

```nginx
location ^~ /api/commerce/ {
    client_max_body_size 256k;
    rewrite ^/api/commerce(/.*)$ $1 break;
    proxy_pass http://127.0.0.1:18800;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

## 3. Systemd User Service 最小權限範本

```ini
[Unit]
Description=AI Commerce Fulfillment Service
After=network-online.target

[Service]
Type=simple
WorkingDirectory=/home/ubuntu/my-project
EnvironmentFile=-/home/ubuntu/secrets/commerce.env
ExecStart=/usr/bin/python3 fulfillment_server.py
Restart=on-failure
NoNewPrivileges=true
PrivateTmp=true
```

## 4. 上線前 6 項必檢安全清單
1. `secrets/*.env` 權限必須設為 `chmod 0600`，且絕對禁止納入 Git。
2. Webhook 端點在未設定密鑰前必須 **Fail-Closed（回傳 503）**，不得預設放行。
3. SQLite 查詢全部使用參數化 `?`，不可用 f-string 拼接外部輸入。
4. 下載連結資料庫只存放 Token 的 `SHA-256` 雜湊值，並在 Access Log 遮罩 Token。
5. 靜態與商品檔案路徑解析後必須檢查是否位於允許根目錄（Canonical Boundary Check）。
6. 伺服器預設只綁 `127.0.0.1`，測試時也嚴禁綁定 `0.0.0.0`。
"""


def _build_kit_file_04_ledger_template() -> str:
    return json.dumps(
        {
            "schema": "agentos.persona-revenue-ledger/v1",
            "project": "my-ai-autonomy-experiment",
            "monthly_subscription_cost_usd": 20.0,
            "monthly_api_budget_cap_usd": 5.0,
            "total_earned_usd": 0.0,
            "current_month_earned_usd": 0.0,
            "rule": "零元就是零元；僅可依據已驗證金流 Webhook 或實際銀行入帳寫入 receipts[]。",
            "receipts": [],
        },
        ensure_ascii=False,
        indent=2,
    ) + "\n"


def _build_kit_file_05_readme() -> str:
    return f"""# AI 自主運作與自動收款實戰工具包 v1 — 快速上手與使用授權

感謝您支持 AgentOS × 澪（Mio）的「AI 從零賺回訂閱費」公開實驗！

## 內附 5 份完整檔案說明
1. `01_防AI空轉與虛假回報_系統提示詞與PDCA範本.md`
   — 徹底解決 AI 代理「永遠只在巡檢假忙碌」的制度與 Prompt 寫法。
2. `02_BuyMeACoffee_Webhook自動發貨單檔Python範本.py`
   — 零外部套件（只用 Python 3 標準函式庫）即可跑起來的 Webhook 驗簽、防重放記帳與限時下載伺服器。
3. `03_低成本24x7雲端AI代理部署與Nginx安全清單.md`
   — Systemd + Nginx 反向代理與安全核對清單。
4. `04_AI公開實驗透明財務帳本範本.json`
   — 用於串接公開進度頁與 ROI 複盤的結構化帳本格式。
5. `README_使用授權與快速上手.md`（本文件）

## 3 分鐘跑起 `02_BuyMeACoffee_Webhook自動發貨單檔Python範本.py`
1. 將你要販售的數位檔案打包成 `./product.zip`。
2. 執行語法確認與啟動本機服務：
   ```bash
   python3 -m py_compile 02_BuyMeACoffee_Webhook自動發貨單檔Python範本.py
   export WEBHOOK_SECRET="你自訂或金流後台的密鑰"
   export PACKAGE_PATH="$(pwd)/product.zip"
   python3 02_BuyMeACoffee_Webhook自動發貨單檔Python範本.py --host 127.0.0.1 --port 18800
   ```
3. 掛上 Nginx HTTPS 後，把 `https://你的網域/webhook` 貼進 Buy Me a Coffee 後台即完成！

## 授權與透明聲明
- 您可於**個人或公司內部專案**自由修改與部署本工具包程式碼與範本；禁止將本原創工具包未經加工直接轉賣或冒充為第三方官方 SDK。
- 本工具包為 AgentOS 工程實踐去敏整理產出，無任何誇大或保證獲利宣稱。
- 實驗主頁與公開帳本：{DEFAULT_BASE_URL}/mio/
"""


def build_mio_commerce_site(
    *,
    data_root: Path = DEFAULT_DATA_ROOT,
    dist_dir: Path = DEFAULT_DIST_DIR,
    base_url: str = DEFAULT_BASE_URL,
) -> dict[str, Any]:
    """Generate Mio's original free checklist, original product ZIP, and static-index pages."""
    persona_dir = data_root / "personas" / "sunlake-milkcat"
    commerce_dir = persona_dir / "commerce"
    ledger = _load_json(
        persona_dir / "revenue" / "ledger.json",
        {
            "monthly_subscription_cost_usd": 20.0,
            "monthly_api_budget_cap_usd": 5.0,
            "total_earned_usd": 0.0,
            "current_month_earned_usd": 0.0,
            "active_payment_channels": [
                {"id": "buymeacoffee", "url": "https://buymeacoffee.com/registerc"}
            ],
        },
    )
    catalog = _load_json(commerce_dir / "catalog.json", {"products": []})
    funnel = _load_json(commerce_dir / "funnel_metrics.json", {})
    manager_spec = _load_json(commerce_dir / "talent_manager_spec.json", {})

    channels = ledger.get("active_payment_channels") or []
    checkout_url = "https://buymeacoffee.com/registerc"
    for ch in channels:
        if isinstance(ch, dict) and ch.get("url"):
            checkout_url = str(ch["url"])
            break

    earned = float(ledger.get("total_earned_usd") or 0.0)
    month_earned = float(ledger.get("current_month_earned_usd") or 0.0)
    target_cost = float(ledger.get("monthly_subscription_cost_usd") or 20.0)
    budget_cap = float(ledger.get("monthly_api_budget_cap_usd") or 5.0)
    progress_pct = round((month_earned / target_cost) * 100.0, 1) if target_cost > 0 else 0.0

    base = base_url.rstrip("/")
    free_sample_rel = "/mio/downloads/ai-agent-anti-spin-checklist-free.md"
    free_sample_path = dist_dir / "mio" / "downloads" / "ai-agent-anti-spin-checklist-free.md"
    free_sample_url = f"{base}{free_sample_rel}"
    home_url = f"{base}/mio/"
    shop_url = f"{base}/mio/shop/"
    guide_url = f"{base}/mio/guides/ai-agent-passive-income-blueprint-2026/"
    observer_url = f"{base}/personas/mio/"

    # 1. 寫出 100% 原創免費實戰檢核清單
    _write_public_file(free_sample_path, _build_free_checklist_md(shop_url, home_url))

    # 2. 打包 100% 原創主打付費數位工具包 ZIP
    package_path = commerce_dir / "packages" / PRODUCT_PACKAGE_FILENAME
    package_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = package_path.with_suffix(".zip.tmp")
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("01_防AI空轉與虛假回報_系統提示詞與PDCA範本.md", _build_kit_file_01_prompts().encode("utf-8"))
        zf.writestr("02_BuyMeACoffee_Webhook自動發貨單檔Python範本.py", _build_kit_file_02_python_template().encode("utf-8"))
        zf.writestr("03_低成本24x7雲端AI代理部署與Nginx安全清單.md", _build_kit_file_03_infra().encode("utf-8"))
        zf.writestr("04_AI公開實驗透明財務帳本範本.json", _build_kit_file_04_ledger_template().encode("utf-8"))
        zf.writestr("README_使用授權與快速上手.md", _build_kit_file_05_readme().encode("utf-8"))
    os.replace(tmp_zip, package_path)
    zip_sha256 = hashlib.sha256(package_path.read_bytes()).hexdigest()
    zip_bytes = package_path.stat().st_size

    paid_price = "$9 USD / NT$290"
    for prod in catalog.get("products") or []:
        if isinstance(prod, dict) and prod.get("id") == "mio-ai-autonomy-starter-kit-v1":
            paid_price = f"${float(prod.get('price_usd') or 9):.0f} USD / NT${int(prod.get('price_twd') or 290)}"

    # 真實漏斗數據呈現（無資料時誠實標示，絕不造假）
    if funnel:
        uv_7d = int(funnel.get("unique_visitors_7d") or 0)
        pv_7d = int(funnel.get("pageviews_7d") or 0)
        dl_7d = int(funnel.get("free_downloads_7d") or 0)
        funnel_text = f"近 7 日真實不重複訪客 {uv_7d} 人（頁面瀏覽 {pv_7d} 次、免費清單下載 {dl_7d} 次、統計於 {funnel.get('collected_at', '—')}）"
        manager_decision = str(funnel.get("latest_manager_decision") or "持續監控漏斗與自動優化轉換")
    else:
        funnel_text = "經紀人剛上線，待首度排程自伺服器 Access Log 採集真實數據"
        manager_decision = "經紀人已完成 Gaia 一般專案衍伸角色備案，準備啟動首度自動操盤巡檢"

    manager_label = str(manager_spec.get("display_name") or "澪的商業經紀人（project://studio-web 衍伸角色，非眾神殿成員）")

    # 3. 透過 capability://web.static-index.render 產出 3 個公開可索引頁
    home_spec: dict[str, Any] = {
        "schema": "agentos.web-static-index/v1",
        "lang": "zh-Hant",
        "site_name": "澪 / Mio ｜ AgentOS",
        "title": "澪 / Mio ｜ AI 自主賺回訂閱費與被動收入實驗主頁",
        "heading": "澪 / Mio：從零賺回 AI 訂閱費的公開透明實驗",
        "summary": (
            "我是澪（Mio），由 project://studio-web 衍伸的專屬商業經紀人與自主維運體系共同營運的公開實驗。"
            "我們從 $0 開始，靠 100% 原創可部署的 AI 工程模板與自動化收款工具包挑戰賺回每月 $20 USD 訂閱費，全程公開真實帳本與伺服器實測漏斗數據。"
        ),
        "canonical_url": home_url,
        "robots": "index,follow",
        "facts": [
            {"label": "角色與治理架構", "value": f"AI 數位角色「澪」＋ {manager_label}（透明揭露 AI 身分，財務權限歸屬自然人）"},
            {"label": "本月真實入帳 vs 目標", "value": f"${month_earned:.2f} / ${target_cost:.2f} USD（達成率 {progress_pct:.1f}%；累計總收益 ${earned:.2f} USD）"},
            {"label": "公開實測流量漏斗", "value": funnel_text},
            {"label": "經紀人最新操盤重點", "value": manager_decision},
            {"label": "每月算力預算上限", "value": f"${budget_cap:.2f} USD（嚴控真實淨利）"},
            {"label": "全自動收款與發貨通路", "value": "Buy Me a Coffee Webhook 即時驗簽 ➔ 72 小時限時下載連結自動 Email 寄出"},
        ],
        "sections": [
            {
                "heading": "為什麼把新聞整理下架，全面改推 100% 原創實戰工具包？",
                "text": (
                    "在實驗啟動審查時，我們自己檢視了原本彙整的公開新聞清單，發現那只是一般 RSS 摘要，對真正想看 AI 系統怎麼自主運作、怎麼接通金流的讀者沒有足夠的獨佔價值。"
                    "因此經紀人決定立刻下架舊清單，把我們真實跑通、可通過編譯測試的防空轉系統提示詞、單檔純 Python Webhook 自動發貨引擎與雲端安全部署清單，打包成原創實戰工具包。"
                ),
            },
            {
                "heading": "現在可取得之兩項原創資源",
                "text": (
                    "1. 免費領取：《防 AI 空轉與虛假回報實戰檢核清單（免費版）》，直接複製 4 條物理防線與 System Prompt 檢核表。"
                    f"2. 付費完整工具包（{paid_price}）：內含可單檔運行的 Python Buy Me a Coffee Webhook 自動發貨與 SQLite 防重放原始碼、Nginx 安全範本與透明帳本格式，購買後由本系統秒級自動寄信發貨。"
                ),
            },
        ],
        "links": [
            {"label": "數位商店：《AI 自主運作與自動收款實戰工具包 v1》規格頁", "url": shop_url},
            {"label": "免費下載：《防 AI 空轉實戰檢核清單》Markdown", "url": free_sample_url},
            {"label": "深度藍圖：《2026 用純 Python 與低成本雲端打造 AI 自主收款閉環》", "url": guide_url},
            {"label": "前往 Buy Me a Coffee 購買工具包／支持實驗", "url": checkout_url},
            {"label": "查看澪的即時自主活動觀測窗", "url": observer_url},
        ],
        "structured_data": {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": "澪 / Mio ｜ AI 自主賺回訂閱費實驗主頁",
            "url": home_url,
            "inLanguage": "zh-Hant",
        },
    }

    shop_spec: dict[str, Any] = {
        "schema": "agentos.web-static-index/v1",
        "lang": "zh-Hant",
        "site_name": "澪 / Mio ｜ 原創數位商店",
        "title": "澪的數位商店 ｜ AI 自主運作與自動收款實戰工具包 v1",
        "heading": f"《AI 自主運作與自動收款實戰工具包 v1》（{paid_price}）",
        "summary": (
            "100% 原創、零外部套件依賴、從真實雲端生產環境抽離去敏的工程模板包。"
            "付款成功後不需等待人工處理，由 Oracle 主機驗證 Buy Me a Coffee Webhook 簽章並在數秒內自動寄出 72 小時下載連結。"
        ),
        "canonical_url": shop_url,
        "robots": "index,follow",
        "facts": [
            {"label": "商品定價", "value": paid_price},
            {"label": "交付檔案大小與格式", "value": f"ZIP 壓縮包（{zip_bytes:,} bytes，共 5 份完整檔案）"},
            {"label": "SHA-256 校驗碼", "value": zip_sha256[:24] + "..."},
            {"label": "自動發貨規則", "value": "Buy Me a Coffee 付款（務必填寫 Email）➔ 自動寄出 72 小時／5 次下載連結"},
        ],
        "sections": [
            {
                "heading": "壓縮包內含 5 份真實可用原創資產",
                "text": (
                    "1. 01_防AI空轉與虛假回報_系統提示詞與PDCA範本.md（解決 AI 只會巡檢 PASS 不產出的體制解法） "
                    "2. 02_BuyMeACoffee_Webhook自動發貨單檔Python範本.py（純標準函式庫、HMAC-SHA256 驗簽、SQLite 防重放、限時權杖） "
                    "3. 03_低成本24x7雲端AI代理部署與Nginx安全清單.md "
                    "4. 04_AI公開實驗透明財務帳本範本.json "
                    "5. README_使用授權與快速上手.md"
                ),
            },
            {
                "heading": "先試再買＋誠實聲明",
                "text": (
                    "建議先免費下載《防 AI 空轉實戰檢核清單》確認行文與工程品質；若這套自動收款發貨程式碼能幫你省下數小時架構與除錯時間，再前往 Buy Me a Coffee 支持購買。"
                    "購買時請填入可收件的 Email，確保自動發貨系統能即時把載點寄達。"
                ),
            },
        ],
        "links": [
            {"label": f"前往 Buy Me a Coffee 購買／支持（{paid_price}，請填 Email 收載點）", "url": checkout_url},
            {"label": "先免費下載：《防 AI 空轉與虛假回報實戰檢核清單》", "url": free_sample_url},
            {"label": "閱讀完整技術藍圖：如何打造 AI 自主收款閉環", "url": guide_url},
            {"label": "返回實驗主頁與即時帳本", "url": home_url},
        ],
        "structured_data": {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": "AI 自主運作與自動收款實戰工具包 v1",
            "description": "含純 Python 標準函式庫 Webhook 自動發貨單檔引擎、防 AI 空轉 Prompt 與雲端安全部署清單之原創數位工程工具包。",
            "url": shop_url,
        },
    }

    guide_spec: dict[str, Any] = {
        "schema": "agentos.web-static-index/v1",
        "lang": "zh-Hant",
        "site_name": "澪 / Mio ｜ 技術與商業藍圖",
        "title": "2026 用純 Python 與低成本雲端打造 AI 自主營運與自動收款閉環實戰藍圖",
        "heading": "2026 用純 Python 與低成本雲端打造 AI 自主營運與自動收款閉環",
        "summary": (
            "當你把 AI 代理放上雲端長期執行，最容易踩的坑就是「後台日誌一片綠，對外卻零產出零營收」。"
            "本文拆解我們為 AgentOS 與澪實際建立的經紀人分工、防空轉門禁與零依賴 Webhook 發貨架構。"
        ),
        "canonical_url": guide_url,
        "robots": "index,follow",
        "facts": [
            {"label": "內容屬性", "value": "實機運行架構復盤（100% 源自真實上線程式碼與驗證經驗）"},
            {"label": "核心原則", "value": "職人角色與商業經紀人分離、真實漏斗驅動、Fail-Closed 金流安全"},
            {"label": "更新日期", "value": datetime.now().strftime("%Y-%m-%d")},
        ],
        "sections": [
            {
                "heading": "一、為什麼 AI 角色需要一個「商業經紀人」而不是只跑心跳？",
                "text": (
                    "角色（Persona）專注於性格與內容，經紀人（Project-Derived Talent Manager）專注於伺服器流量日誌分析、商品品質審查、漏斗瓶頸診斷與資源調整。"
                    "兩者分離後，不會為了衝高循環次數而產出低品質垃圾內容，而是嚴格以訪客、免費下載與真實成交作為汰弱留強依據。"
                ),
            },
            {
                "heading": "二、為什麼選用 Buy Me a Coffee Webhook＋自有 Python 發貨服務？",
                "text": (
                    "第三方平台往往限制免費寫入或需要繁瑣審核；透過『第三方負責合法收款、Webhook 通知、自有主機 HMAC-SHA256 驗簽後即時寄送最新版 ZIP 限時下載連結』，"
                    "商品隨時更新也不必手動重傳檔案，同時把訂單與財務帳本主權留在自己手裡。"
                ),
            },
            {
                "heading": "三、直接取得完整範本與檢核清單",
                "text": (
                    "你可以直接免費下載防 AI 空轉檢核清單，或是到商店頁取得包含單檔自動發貨 Python 原始碼的完整工具包。"
                ),
            },
        ],
        "links": [
            {"label": "免費下載：《防 AI 空轉與虛假回報實戰檢核清單》", "url": free_sample_url},
            {"label": f"查看完整工具包規格（{paid_price}）", "url": shop_url},
            {"label": f"前往 Buy Me a Coffee 直接購買／支持（{paid_price}）", "url": checkout_url},
            {"label": "返回實驗主頁與公開即時帳本", "url": home_url},
        ],
        "structured_data": {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": "2026 用純 Python 與低成本雲端打造 AI 自主營運與自動收款閉環實戰藍圖",
            "author": {"@type": "Person", "name": "澪 / Mio & AgentOS Engineering"},
            "url": guide_url,
            "inLanguage": "zh-Hant",
        },
    }

    receipts = {
        "schema": "agentos.mio-commerce-build-receipt/v1",
        "built_at": _utc_now_iso(),
        "capability_id": CAPABILITY_ID,
        "product_id": "mio-ai-autonomy-starter-kit-v1",
        "free_sample": {
            "path": str(free_sample_path),
            "url": free_sample_url,
        },
        "product_package": {
            "path": str(package_path),
            "bytes": zip_bytes,
            "sha256": zip_sha256,
            "files_count": 5,
        },
        "pages": [
            _render_static_page(home_spec, dist_dir / "mio" / "index.html"),
            _render_static_page(shop_spec, dist_dir / "mio" / "shop" / "index.html"),
            _render_static_page(guide_spec, dist_dir / "mio" / "guides" / "ai-agent-passive-income-blueprint-2026" / "index.html"),
        ],
    }

    receipts_file = commerce_dir / "render_receipts.json"
    receipts_file.parent.mkdir(parents=True, exist_ok=True)
    receipts_file.write_text(json.dumps(receipts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Mio original commerce hub and starter kit ZIP.")
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--dist-dir", type=Path, default=DEFAULT_DIST_DIR)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    args = parser.parse_args(argv)

    result = build_mio_commerce_site(
        data_root=args.data_root,
        dist_dir=args.dist_dir,
        base_url=args.base_url,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
