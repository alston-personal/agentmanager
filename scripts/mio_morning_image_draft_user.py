#!/usr/bin/env python3
"""
Mio Morning Reading -> Image Post Draft Generator (mio_morning_image_draft_user.py)

Reads Mio's daily external morning_reading.json and pairs the synthesized reflection
with a matching image from Mio's existing approved visual asset library
(personas/mio/approved/assets/, zero extra API cost), emitting a paired `.txt` + `.json`
draft compatible with `scripts/publish_galaxy_threads_day1_user.sh`.

Does NOT publish automatically; drafts are written to `$AGENT_DATA_ROOT/personas/sunlake-milkcat/drafts/`
for governed review and authorized publishing.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
AGENT_DATA_ROOT = Path(os.environ.get("AGENT_DATA_ROOT") or "/home/ubuntu/agent-data")
DEFAULT_MORNING_READING = AGENT_DATA_ROOT / "personas/sunlake-milkcat/morning_reading.json"
DEFAULT_OUTPUT_DIR = AGENT_DATA_ROOT / "personas/sunlake-milkcat/drafts"

# Approved reusable asset catalog (all paths relative to PROJECT_ROOT)
APPROVED_IMAGE_CATALOG: list[dict[str, Any]] = [
    {
        "keywords": ("貓", "貓咪", "毛孩", "動物"),
        "image_path": "personas/mio/approved/assets/mio-mountain-cat-20260922.jpg",
        "image_alt_text": "山林步道旁遇見的貓咪：柔和自然光下的日常散步觀察。",
    },
    {
        "keywords": ("松鼠", "小動物", "生態"),
        "image_path": "personas/mio/approved/assets/mio-mountain-squirrel-20260922.jpg",
        "image_alt_text": "樹梢與林間小徑上的松鼠：安靜觀察自然細節的瞬間。",
    },
    {
        "keywords": ("爬山", "步道", "健行", "山林", "健走"),
        "image_path": "personas/mio/approved/assets/mio-hike-20260920.jpg",
        "image_alt_text": "戶外山林步道的健行視角：自然日光與開闊風景。",
    },
    {
        "keywords": ("公園", "散步", "傍晚", "城市", "街頭", "黃昏"),
        "image_path": "personas/mio/approved/assets/mio-evening-park-20260920.png",
        "image_alt_text": "傍晚公園散步情境：柔和光影下的城市慢走時刻。",
    },
    {
        "keywords": ("美食", "餐", "吃", "料理", "早午餐", "點心"),
        "image_path": "personas/mio/approved/assets/mio-after-hike-meal-20260920.jpg",
        "image_alt_text": "日常散步後的餐桌餐點：溫暖光線下的生活紀錄。",
    },
    {
        "keywords": ("海邊", "海", "旅行", "出遊", "花蓮", "海岸"),
        "image_path": "personas/mio/approved/assets/mio-seaside-fantasy-20260926-baseline.jpg",
        "image_alt_text": "海邊微風與開闊天色：澪在海岸邊感受慢步調旅行氛圍。",
    },
    {
        "keywords": ("咖啡", "書店", "閱讀", "創作", "日記", "窗邊", "晨讀"),
        "image_path": "personas/mio/approved/assets/mio-friday-window-20260925.jpg",
        "image_alt_text": "窗邊日光下的室內創作情境：澪坐在木桌旁望向窗外，桌上有白色陶杯與空白筆記本。",
    },
]

DEFAULT_IMAGE_ASSET = APPROVED_IMAGE_CATALOG[-1]


def select_approved_image(text_blob: str, project_root: Path = PROJECT_ROOT) -> dict[str, str]:
    """Selects the best matching approved image asset that exists on disk."""
    lowered = text_blob.lower()
    for entry in APPROVED_IMAGE_CATALOG:
        if any(kw in lowered for kw in entry["keywords"]):
            if (project_root / entry["image_path"]).is_file():
                return {
                    "image_path": entry["image_path"],
                    "image_alt_text": entry["image_alt_text"],
                }
    if (project_root / DEFAULT_IMAGE_ASSET["image_path"]).is_file():
        return {
            "image_path": DEFAULT_IMAGE_ASSET["image_path"],
            "image_alt_text": DEFAULT_IMAGE_ASSET["image_alt_text"],
        }
    raise FileNotFoundError("No approved Mio image asset found under personas/mio/approved/assets/")


def _clean_headline(raw: str) -> str:
    """Strips trailing publisher suffix like ' - 自由藝文網' for natural prose."""
    text = str(raw or "").strip()
    if not text:
        return ""
    # Strip trailing ' - Publisher' or ' | Publisher'
    text = re.split(r"\s+[-|｜]\s+", text, maxsplit=1)[0].strip()
    return text


def build_post_text(morning_data: dict[str, Any]) -> str:
    """Builds a natural Traditional Chinese Threads post from morning_reading.json."""
    synthesized = morning_data.get("synthesized") if isinstance(morning_data.get("synthesized"), dict) else {}
    reflection = str(synthesized.get("persona_reflection") or "").strip()
    takeaway = str(synthesized.get("one_sentence_takeaway") or "").strip()

    raw_sources = morning_data.get("raw_sources") or []
    highlights = synthesized.get("highlights") or []

    featured_headline = ""
    if highlights and isinstance(highlights[0], dict):
        featured_headline = _clean_headline(str(highlights[0].get("headline") or ""))
    if not featured_headline and raw_sources and isinstance(raw_sources[0], dict):
        featured_headline = _clean_headline(str(raw_sources[0].get("title") or ""))

    second_headline = ""
    for src in raw_sources[1:]:
        if not isinstance(src, dict):
            continue
        cand = _clean_headline(str(src.get("title") or ""))
        if cand and featured_headline and cand[:6] != featured_headline[:6]:
            second_headline = cand
            break

    parts: list[str] = []
    if featured_headline:
        parts.append(f"今天晨讀看到一篇很有意思的分享：「{featured_headline}」。")
        if second_headline:
            parts.append(f"順手還滑到「{second_headline}」，覺得最近的生活靈感又多了一點。")
    elif takeaway:
        parts.append(takeaway)

    if reflection:
        parts.append(reflection)
    elif not parts:
        parts.append("今天早上整理了一下外部資訊，慢慢走、把喜歡的細節記下來。")

    parts.append("你們最近有私藏的散步路線或小店嗎？")

    text = "\n\n".join(p for p in parts if p).strip()
    # Threads post length safety cap (500 chars)
    return text[:480]


def generate_morning_image_draft(
    morning_reading_path: Path = DEFAULT_MORNING_READING,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    project_root: Path = PROJECT_ROOT,
    dry_run: bool = False,
) -> dict[str, Any]:
    if not morning_reading_path.is_file():
        raise FileNotFoundError(f"morning_reading.json not found: {morning_reading_path}")

    morning_data = json.loads(morning_reading_path.read_text(encoding="utf-8"))
    post_text = build_post_text(morning_data)
    # Match image specifically against the featured post text so image and copy stay aligned
    asset = select_approved_image(post_text, project_root=project_root)

    gen_at = str(morning_data.get("generated_at") or "")
    date_match = re.search(r"(\d{4})-(\d{2})-(\d{2})", gen_at)
    if date_match:
        date_slug = "".join(date_match.groups())
    else:
        date_slug = datetime.now(timezone.utc).strftime("%Y%m%d")

    stem = f"mio-post-{date_slug}-morning-intel-image-v1"
    txt_path = output_dir / f"{stem}.txt"
    json_path = output_dir / f"{stem}.json"

    image_spec = {
        "image_path": asset["image_path"],
        "image_alt_text": asset["image_alt_text"],
    }

    if not dry_run:
        output_dir.mkdir(parents=True, exist_ok=True)
        txt_path.write_text(post_text + "\n", encoding="utf-8")
        json_path.write_text(
            json.dumps(image_spec, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    return {
        "ok": True,
        "dry_run": dry_run,
        "stem": stem,
        "txt_path": str(txt_path),
        "json_path": str(json_path),
        "text_length": len(post_text),
        "image_path": image_spec["image_path"],
        "image_alt_text": image_spec["image_alt_text"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Mio morning-reading image post draft.")
    parser.add_argument("--morning-reading", type=Path, default=DEFAULT_MORNING_READING)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    result = generate_morning_image_draft(
        morning_reading_path=args.morning_reading,
        output_dir=args.output_dir,
        dry_run=args.dry_run,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
