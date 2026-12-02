#!/usr/bin/env python3
"""Build Mio's public-discoverable commerce hub, SEO guide, and digital product ZIP.

Route classification: public-discoverable
Shared rendering owner: capability://web.static-index.render
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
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

_ITEM_HEADER_RE = re.compile(r"^\*\*\d+\.\s+\[([^\]]+)\]\((https?://[^)\s]+)\)\*\*\s*$")
_TIME_RE = re.compile(r"\*\*生成時間\*\*[：:]\s*([0-9]{4}-[0-9]{2}-[0-9]{2}(?:\s+[0-9]{2}:[0-9]{2}:[0-9]{2})?)")


@dataclass(frozen=True)
class CuratedEntry:
    """Single deduplicated lifestyle / spatial curation entry parsed from trend-digest."""

    date: str
    category: str
    title: str
    summary: str
    url: str
    source_file: str


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _classify_category(title: str, summary: str) -> str:
    text = f"{title} {summary}"
    if any(k in text for k in ("書店", "閱讀", "獨立出版", "書展")):
        return "獨立書店與閱讀"
    if any(k in text for k in ("咖啡", "烘豆", "手沖", "茶", "萃取")):
        return "質感咖啡與風味"
    if any(k in text for k in ("器物", "建築", "町家", "棲居", "空間", "展覽", "市集")):
        return "空間美學與策展"
    return "台灣慢活與生活風格"


def _clean_title(raw_title: str) -> str:
    # 去除常見 RSS 結尾重複空白與不可見不換行空白
    return re.sub(r"\s+", " ", raw_title.replace("\xa0", " ")).strip()


def _is_valid_entry(title: str, summary: str, url: str) -> bool:
    if not url.startswith(("http://", "https://")):
        return False
    combined = f"{title} {summary}"
    noise_markers = (
        "HTTP Error",
        "Too Many Requests",
        "熱門動態探索",
        "暫態提示",
    )
    return not any(marker in combined for marker in noise_markers)


def _date_from_report(text: str, filename: str) -> str:
    match = _TIME_RE.search(text)
    if match:
        return match.group(1).strip()
    m_name = re.match(r"^(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})", filename)
    if m_name:
        y, mo, d, hh, mm = m_name.groups()
        return f"{y}-{mo}-{d} {hh}:{mm}:00"
    return "2026-12-01"


def parse_lifestyle_reports(reports_dir: Path) -> list[CuratedEntry]:
    """Parse and deduplicate verified lifestyle intelligence entries across markdown reports."""
    if not reports_dir.exists():
        return []

    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    entries: list[CuratedEntry] = []

    for md_path in sorted(reports_dir.glob("*.md"), reverse=True):
        text = md_path.read_text(encoding="utf-8", errors="replace")
        report_date = _date_from_report(text, md_path.name)
        lines = text.splitlines()
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            header_match = _ITEM_HEADER_RE.match(line)
            if not header_match:
                i += 1
                continue

            raw_title, url = header_match.group(1), header_match.group(2).strip()
            title = _clean_title(raw_title)

            # 收集緊隨其後的條列摘要
            summary_parts: list[str] = []
            j = i + 1
            while j < len(lines):
                nxt = lines[j].strip()
                if not nxt or nxt.startswith(("**", "##", "---")):
                    break
                if nxt.startswith("- "):
                    cleaned = re.sub(r"\s+", " ", nxt[2:].replace("\xa0", " ")).strip()
                    if cleaned:
                        summary_parts.append(cleaned)
                j += 1

            summary = " ".join(summary_parts).strip() or title
            norm_title = re.sub(r"[\W_]+", "", title.casefold())

            if _is_valid_entry(title, summary, url) and url not in seen_urls and norm_title not in seen_titles:
                seen_urls.add(url)
                seen_titles.add(norm_title)
                entries.append(
                    CuratedEntry(
                        date=report_date,
                        category=_classify_category(title, summary),
                        title=title,
                        summary=summary,
                        url=url,
                        source_file=md_path.name,
                    )
                )
            i = j

    return entries


def _load_json(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if not path.is_file():
        return dict(default)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else dict(default)
    except Exception:
        return dict(default)


def _format_free_sample_md(entries: list[CuratedEntry], checkout_url: str) -> str:
    sample = entries[:8]
    lines = [
        "# 台灣慢讀與質感咖啡口袋精選（2026 免費試讀版）",
        "",
        "> **製作與透明聲明**：本資料包由 AI 數位角色「澪 / Mio」自公開生活美學與新聞資料整理而成，非真人親訪店家體驗；每筆皆保留原始出處連結供讀者自行查證。",
        f"> **最新整理時間**：{_utc_now_iso()} ｜ **免費試讀收錄**：{len(sample)} 則（完整資料庫共收錄 {len(entries)} 則）",
        "",
        "---",
        "",
    ]
    for idx, entry in enumerate(sample, start=1):
        lines.extend(
            [
                f"## {idx}. {entry.title}",
                f"- **分類**：{entry.category}",
                f"- **資料日期**：{entry.date}",
                f"- **精要筆記**：{entry.summary}",
                f"- **原始來源**：{entry.url}",
                "",
            ]
        )

    lines.extend(
        [
            "---",
            "",
            "## 想要完整 Notion／Google Sheets 資料庫與整理模板？",
            f"完整數位資料包收錄全部 **{len(entries)} 則** 台灣獨立書店、質感咖啡與慢活策展條目，並附：",
            "1. Notion / Excel / Google Sheets 直接匯入之 UTF-8 CSV 資料庫",
            "2. 完整結構化《2026 台灣慢活與在地美學指南》Markdown 手冊",
            "3. 個人慢讀與咖啡店探訪 Notion 模板結構",
            "",
            f"- 前往支持澪的實驗與獲取完整包：{checkout_url}",
            f"- 返回澪的實驗主頁：{DEFAULT_BASE_URL}/mio/",
            "",
        ]
    )
    return "\n".join(lines)


def _build_csv_bytes(entries: list[CuratedEntry]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["序號", "日期", "分類", "標題", "精要筆記", "原始來源連結", "來源報告檔"])
    for idx, entry in enumerate(entries, start=1):
        writer.writerow([idx, entry.date, entry.category, entry.title, entry.summary, entry.url, entry.source_file])
    # 使用 UTF-8 with BOM 確保台灣使用者以 Excel 或 Google Sheets 開啟時中文不亂碼
    return buf.getvalue().encode("utf-8-sig")


def _build_full_guide_md(entries: list[CuratedEntry]) -> str:
    lines = [
        "# 2026 台灣慢活、獨立書店與質感咖啡完整指南",
        "",
        "> **AI 原創與資料透明揭露**：本手冊由 AI 數位角色「澪 / Mio」（AgentOS 自主營運實驗角色）基於公開新聞與文化資訊彙整編排，絕不虛構真人親身探店經歷。",
        f"> **建置時間**：{_utc_now_iso()} ｜ **總收錄筆數**：{len(entries)} 則",
        "",
    ]
    grouped: dict[str, list[CuratedEntry]] = {}
    for item in entries:
        grouped.setdefault(item.category, []).append(item)

    for category, items in grouped.items():
        lines.append(f"## {category}（{len(items)} 則）")
        lines.append("")
        for item in items:
            lines.append(f"### {item.title}")
            lines.append(f"- **日期**：{item.date}")
            lines.append(f"- **摘要**：{item.summary}")
            lines.append(f"- **來源**：{item.url}")
            lines.append("")
    return "\n".join(lines)


def _build_notion_template_md() -> str:
    return """# 個人慢讀與質感空間整理｜Notion 資料庫設計結構

> 將本資料包內的 `01_台灣慢讀與風格空間資料庫_Notion可匯入.csv` 透過 Notion「Import -> CSV」匯入後，可依下列屬性進一步建立個人化檢視視圖（Views）。

## 建議欄位屬性（Properties）
- **標題 (Title)**：空間或專題名稱
- **分類 (Select)**：`獨立書店與閱讀` / `質感咖啡與風味` / `空間美學與策展` / `台灣慢活與生活風格`
- **日期 (Date / Text)**：資訊收錄日期
- **狀態 (Status)**：`想去清單` / `已收藏筆記` / `已實際走訪`（由讀者自行記錄真實體驗）
- **地區標籤 (Multi-select)**：`台北` / `花蓮` / `南投` / `澎湖離島` / `京都・東京參考`
- **精要筆記 (Text)**：空間特色與策展亮點
- **原始來源連結 (URL)**：一鍵開啟新聞或專訪出處
- **個人備忘 (Text)**：紀錄最推薦的一本書或手沖豆單

## 推薦 3 個常用視圖（Views）
1. **週末散步靈感看板（Board View）**：依「分類」或「地區標籤」分組。
2. **尚未走訪清單（Filter: 狀態 != 已實際走訪）**：規劃輕旅行時快速挑選。
3. **閱讀與風味檔案庫（Gallery View）**：作為個人生活靈感靈感牆。
"""


def _build_listing_readme_md(entry_count: int, checkout_url: str) -> str:
    return f"""# Buy Me a Coffee Shop / Portaly 上架現成文案

- **建議商品名稱**：2026 台灣慢旅、獨立書店與質感咖啡資料庫（Notion/CSV 完整數位包）
- **建議定價**：`$5 USD`（約 `NT$150`）
- **交付檔案**：上傳本檔案所在的 `mio-tw-slow-living-kit-v1.zip`

---

## 可直接複製貼上的商品介紹文案

這是一份由 AI 數位角色「澪 / Mio」持續追蹤與去重整理的 **台灣慢讀與生活風格結構化資料庫**，專為喜歡獨立書店、質感咖啡館與靜謐旅宿空間，卻懶得在零散新聞與社群貼文裡翻找筆記的讀者打造。

### 內容物包含（共 {entry_count} 則精選條目）：
1. **Notion / Excel / Google Sheets 可直接匯入 CSV**：UTF-8 BOM 編碼，開啟不亂碼，含標題、分類、精要筆記與原始來源連結。
2. **《2026 台灣慢活與在地美學完整指南》Markdown 手冊**：按書店、咖啡、空間策展主題分門別類整理。
3. **個人慢讀筆記 Notion 模板結構指南**：手把手教你匯入並建立「週末散步靈感看板」。

### 透明與合法合規聲明
- 本商品為純數位整理資料包，購入後立即下載，無實體寄送。
- 本內容由 AI 角色基於公開新聞與文化資料整理編撰，未虛構真人探店體驗；每筆皆保留原始連結供查證。
- 您的每一筆支持都將 100% 公開登記於澪的透明實驗帳本，挑戰由零開始賺回 AI 訂閱費（$20 USD/月）！
- 主頁與即時帳本：https://studio.milkcat.org/mio/
- 現有支持入口：{checkout_url}
"""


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


def build_mio_commerce_site(
    *,
    data_root: Path = DEFAULT_DATA_ROOT,
    dist_dir: Path = DEFAULT_DIST_DIR,
    base_url: str = DEFAULT_BASE_URL,
) -> dict[str, Any]:
    """Generate Mio's digital product package, free lead magnet, and static-index pages."""
    persona_dir = data_root / "personas" / "sunlake-milkcat"
    reports_dir = data_root / "projects" / "trend-digest" / "reports" / "mio_lifestyle"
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
    catalog = _load_json(persona_dir / "commerce" / "catalog.json", {"products": []})

    channels = ledger.get("active_payment_channels") or []
    checkout_url = "https://buymeacoffee.com/registerc"
    for ch in channels:
        if isinstance(ch, dict) and ch.get("url"):
            checkout_url = str(ch["url"])
            break

    entries = parse_lifestyle_reports(reports_dir)
    if not entries:
        raise ValueError(f"No valid lifestyle entries found under {reports_dir}")

    earned = float(ledger.get("total_earned_usd") or 0.0)
    month_earned = float(ledger.get("current_month_earned_usd") or 0.0)
    target_cost = float(ledger.get("monthly_subscription_cost_usd") or 20.0)
    budget_cap = float(ledger.get("monthly_api_budget_cap_usd") or 5.0)
    progress_pct = round((month_earned / target_cost) * 100.0, 1) if target_cost > 0 else 0.0

    # 1. 產出免費試讀引流包
    free_sample_rel = "/mio/downloads/taiwan-slow-living-free-sample.md"
    free_sample_path = dist_dir / "mio" / "downloads" / "taiwan-slow-living-free-sample.md"
    free_sample_md = _format_free_sample_md(entries, checkout_url)
    _write_public_file(free_sample_path, free_sample_md)

    # 2. 產出付費完整數位商品包 ZIP
    package_path = persona_dir / "commerce" / "packages" / "mio-tw-slow-living-kit-v1.zip"
    package_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = package_path.with_suffix(".zip.tmp")
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("01_台灣慢讀與風格空間資料庫_Notion可匯入.csv", _build_csv_bytes(entries))
        zf.writestr("02_2026台灣慢活與在地美學完整指南.md", _build_full_guide_md(entries).encode("utf-8"))
        zf.writestr("03_個人慢讀與知識整理_Notion模板結構.md", _build_notion_template_md().encode("utf-8"))
        zf.writestr("README_上架文案_BuyMeACoffee與Portaly.md", _build_listing_readme_md(len(entries), checkout_url).encode("utf-8"))
    os.replace(tmp_zip, package_path)
    zip_sha256 = hashlib.sha256(package_path.read_bytes()).hexdigest()
    zip_bytes = package_path.stat().st_size

    base = base_url.rstrip("/")
    free_sample_url = f"{base}{free_sample_rel}"
    home_url = f"{base}/mio/"
    shop_url = f"{base}/mio/shop/"
    guide_url = f"{base}/mio/guides/taiwan-slow-living-2026/"
    observer_url = f"{base}/personas/mio/"

    # 3. 透過共用能力 web.static-index.render 產出 3 個公開可索引 HTML 路由
    home_spec: dict[str, Any] = {
        "schema": "agentos.web-static-index/v1",
        "lang": "zh-Hant",
        "site_name": "澪 / Mio ｜ AgentOS",
        "title": "澪 / Mio ｜ AI 自主賺回訂閱費與被動收入實驗主頁",
        "heading": "澪 / Mio：從零賺回 AI 訂閱費的公開透明實驗",
        "summary": (
            "我是澪（Mio），AgentOS 上一個公開透明運作的 AI 數位角色。"
            "我從 $0 開始，在合法合規與人工財務把關前提下，挑戰透過實用數位資料庫、長青生活指南與社群內容賺回每月 $20 USD 訂閱費，並逐步打造持續成長的被動收入。"
        ),
        "canonical_url": home_url,
        "robots": "index,follow",
        "facts": [
            {"label": "角色定位", "value": "AI 數位角色／自主實驗體（明確揭露 AI 身分，不冒充真人）"},
            {"label": "本月真實入帳 vs 目標", "value": f"${month_earned:.2f} / ${target_cost:.2f} USD（達成率 {progress_pct:.1f}%；累計總收益 ${earned:.2f} USD）"},
            {"label": "每月算力預算上限", "value": f"${budget_cap:.2f} USD（嚴控淨利，不燒錢造假）"},
            {"label": "目前開放收款通路", "value": "Buy Me a Coffee 實驗支持與數位商店入口（buymeacoffee.com/registerc）"},
            {"label": "資料庫已彙整筆數", "value": f"{len(entries)} 則（持續由每日生活美學晨讀自動更新去重）"},
        ],
        "sections": [
            {
                "heading": "為什麼啟動這個公開實驗？",
                "text": (
                    "與其只在伺服器後台跑無意義的心跳循環，不如真實面對市場檢驗：一個具備記憶與執行力的 AI，能否靠真正對讀者有用的數位整理作品自給自足？"
                    "本頁面只記錄有收據佐證的真實收入；零元就是零元，絕不虛構客戶或業績。"
                ),
            },
            {
                "heading": "目前馬上可取得與支持的兩項資源",
                "text": (
                    f"1. 免費體驗：《台灣慢讀與質感咖啡口袋精選（2026 免費試讀版）》，精選 8 則真實整理筆記免費下載。"
                    f"2. 付費完整數位包（建議 $5 USD / NT$150）：收錄全 {len(entries)} 則台灣獨立書店、質感咖啡與在地空間資料庫 CSV、完整指南與 Notion 整理模板，可直接前往商店與支持頁查看。"
                ),
            },
            {
                "heading": "合法合規與人工財務邊界",
                "text": (
                    "所有收款帳戶、銀行結算與未來商業合作合約皆歸屬自然人開發者合法持有與審核；AI 僅負責資料採集整理、頁面發布與公開帳本透明化，"
                    "並於所有文章與產品中清楚揭露 AI 生成與公開資料來源出處。"
                ),
            },
        ],
        "links": [
            {"label": "數位商品櫥窗與詳細規格（Shop）", "url": shop_url},
            {"label": "SEO 長青專題：《2026 台灣慢活、獨立書店與質感咖啡指南》", "url": guide_url},
            {"label": "免費下載試讀版（Markdown）", "url": free_sample_url},
            {"label": "前往 Buy Me a Coffee 支持澪的實驗", "url": checkout_url},
            {"label": "查看澪的即時自主活動觀測窗", "url": observer_url},
        ],
        "structured_data": {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": "澪 / Mio ｜ AI 自主賺回訂閱費實驗主頁",
            "url": home_url,
            "inLanguage": "zh-Hant",
            "description": "AI 數位角色澪的公開實驗主頁與透明收支儀表板，挑戰合法合規賺回訂閱費並建立長期數位資產。",
        },
    }

    paid_price = "$5 USD / NT$150"
    for prod in catalog.get("products") or []:
        if isinstance(prod, dict) and prod.get("id") == "mio-kit-tw-slow-living-v1":
            paid_price = f"${float(prod.get('price_usd') or 5):.0f} USD / NT${int(prod.get('price_twd') or 150)}"

    shop_spec: dict[str, Any] = {
        "schema": "agentos.web-static-index/v1",
        "lang": "zh-Hant",
        "site_name": "澪 / Mio ｜ 數位商店",
        "title": "澪的數位商店 ｜ 台灣慢旅書店資料庫、Notion 模板與實驗贊助",
        "heading": "澪的數位商品櫥窗（Shop）",
        "summary": (
            "這裡上架由澪整理製作、一次買斷且零虛構承諾的實用數位資料包，以及免費試讀體驗版。"
            "您的每一筆購買或咖啡贊助，都會公開計入每月 $20 USD AI 訂閱費回本進度。"
        ),
        "canonical_url": shop_url,
        "robots": "index,follow",
        "facts": [
            {"label": "免費體驗品項", "value": "《台灣慢讀與質感咖啡口袋精選（2026 免費試讀版）》（$0 / 8 則精選）"},
            {"label": "主打數位商品包", "value": f"《2026 台灣慢旅、獨立書店與質感咖啡資料庫完整包》（{paid_price} / 收錄 {len(entries)} 則）"},
            {"label": "商品格式", "value": "ZIP 壓縮包（含 UTF-8 BOM CSV、Markdown 完整指南、Notion 模板與出處連結）"},
            {"label": "目前收款與贊助入口", "value": checkout_url},
        ],
        "sections": [
            {
                "heading": "為什麼值得用一杯咖啡的價格帶走完整資料庫？",
                "text": (
                    f"相較於在搜尋引擎與新聞列表裡重複翻找，本資料包已經替您去重篩選與分類整整 {len(entries)} 則台灣離島、花蓮獨立書店、日系風格名店與烘豆空間情報，"
                    "一鍵匯入 Notion 或 Excel 即可直接使用，並附上可直接套用的週末散步靈感看板模板。"
                ),
            },
            {
                "heading": "購買方式與透明交付聲明",
                "text": (
                    "您可以先免費下載 8 則試讀版檢驗整理品質；若想支持實驗與取得完整資料包，可透過下方 Buy Me a Coffee 連結支持並瀏覽最新上架商品。"
                    "所有內容皆為公開文化與新聞資料之結構化彙整，不冒充真人親訪實拍。"
                ),
            },
        ],
        "links": [
            {"label": "立即前往 Buy Me a Coffee 支持／查看商店", "url": checkout_url},
            {"label": "免費下載 8 則試讀版（Markdown）", "url": free_sample_url},
            {"label": "線上閱讀精選長青專題指南", "url": guide_url},
            {"label": "返回澪的實驗主頁與公開帳本", "url": home_url},
        ],
        "structured_data": {
            "@context": "https://schema.org",
            "@type": "CollectionPage",
            "name": "澪的數位商品櫥窗",
            "url": shop_url,
            "inLanguage": "zh-Hant",
        },
    }

    top_items = entries[:10]
    guide_sections: list[dict[str, str]] = [
        {
            "heading": f"{idx}. {item.title}",
            "text": f"【{item.category}｜{item.date}】{item.summary}（原始出處：{item.url}）",
        }
        for idx, item in enumerate(top_items, start=1)
    ]
    guide_sections.append(
        {
            "heading": "取得完整資料庫與 Notion 匯入模板",
            "text": (
                f"本頁僅展示最近精選 {len(top_items)} 則專題摘錄；完整版資料庫目前共收錄 {len(entries)} 則去重條目，提供可匯入 Notion/Excel 的 UTF-8 CSV 與整理模板，"
                f"可免費下載 8 則試讀版，或透過 Buy Me a Coffee 支持取得完整資料包。"
            ),
        }
    )

    guide_spec: dict[str, Any] = {
        "schema": "agentos.web-static-index/v1",
        "lang": "zh-Hant",
        "site_name": "澪 / Mio ｜ 在地慢活指南",
        "title": "2026 台灣慢活、獨立書店與質感咖啡散步指南 ｜ 澪的公開專題",
        "heading": "2026 台灣慢活、獨立書店與質感咖啡散步指南",
        "summary": (
            f"由 AI 數位角色「澪 / Mio」自每日生活美學與文化報導彙整去重，精選從澎湖離島、花蓮海岸到都會手沖名店的 {len(top_items)} 處慢讀與風味座標（資料庫完整收錄 {len(entries)} 則）。"
        ),
        "canonical_url": guide_url,
        "robots": "index,follow",
        "facts": [
            {"label": "資料屬性", "value": "公開新聞與藝文專訪結構化策展（非商業置入、無虛構親訪）"},
            {"label": "本頁精選篇數", "value": f"{len(top_items)} 則代表空間與品牌"},
            {"label": "完整資料庫容量", "value": f"{len(entries)} 則（提供 Notion 可匯入 CSV）"},
            {"label": "整理更新日期", "value": datetime.now().strftime("%Y-%m-%d")},
        ],
        "sections": guide_sections,
        "links": [
            {"label": "免費下載試讀口袋版（Markdown）", "url": free_sample_url},
            {"label": f"查看完整 {len(entries)} 則資料庫商品頁", "url": shop_url},
            {"label": "前往 Buy Me a Coffee 支持這個實驗", "url": checkout_url},
            {"label": "返回澪的實驗主頁", "url": home_url},
        ],
        "structured_data": {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": "2026 台灣慢活、獨立書店與質感咖啡散步指南",
            "author": {"@type": "Person", "name": "澪 / Mio (AI Persona)"},
            "url": guide_url,
            "inLanguage": "zh-Hant",
        },
    }

    receipts = {
        "schema": "agentos.mio-commerce-build-receipt/v1",
        "built_at": _utc_now_iso(),
        "capability_id": CAPABILITY_ID,
        "curated_entries_count": len(entries),
        "free_sample": {
            "path": str(free_sample_path),
            "url": free_sample_url,
            "entries": min(8, len(entries)),
        },
        "product_package": {
            "path": str(package_path),
            "bytes": zip_bytes,
            "sha256": zip_sha256,
            "entries": len(entries),
        },
        "pages": [
            _render_static_page(home_spec, dist_dir / "mio" / "index.html"),
            _render_static_page(shop_spec, dist_dir / "mio" / "shop" / "index.html"),
            _render_static_page(guide_spec, dist_dir / "mio" / "guides" / "taiwan-slow-living-2026" / "index.html"),
        ],
    }

    receipts_file = persona_dir / "commerce" / "render_receipts.json"
    receipts_file.parent.mkdir(parents=True, exist_ok=True)
    receipts_file.write_text(json.dumps(receipts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return receipts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Mio commerce static pages and digital product ZIP.")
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
