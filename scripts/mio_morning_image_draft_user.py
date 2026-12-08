#!/usr/bin/env python3
"""
Mio Morning Reading -> Content-Driven Image Post Draft Generator (mio_morning_image_draft_user.py)

Reads Mio's daily external morning_reading.json, composes a natural Traditional Chinese
Threads post weaving in concrete external news highlights, and builds a content-specific
image generation prompt aligned with Mio's canonical reference pack.

Strict Fail-Closed Policy:
- NEVER recycles old already-used photos from personas/mio/approved/assets/.
- Only marks a draft `ready_for_review` when a freshly generated high-resolution image
  (>= 100 KB) is attached via `--generated-image` (or produced by an enabled generator).
- Otherwise emits `status: "pending_image_generation"` with a complete
  `image_generation_request` payload for the image executor.
- Does NOT publish automatically; drafts are written to
  `$AGENT_DATA_ROOT/personas/sunlake-milkcat/drafts/`.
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
DEFAULT_REFERENCE_PACK = AGENT_DATA_ROOT / "personas/sunlake-milkcat/reference_pack.json"
DEFAULT_VISUAL_STATE = AGENT_DATA_ROOT / "personas/sunlake-milkcat/visual_state.json"
DEFAULT_WARDROBE_CATALOG = AGENT_DATA_ROOT / "personas/sunlake-milkcat/wardrobe/catalog.json"
DEFAULT_CANONICAL_REF_IMAGE = AGENT_DATA_ROOT / "media/mio/references/mio-wardrobe-body-reference-v2.1.jpg"
DEFAULT_OUTPUT_DIR = AGENT_DATA_ROOT / "personas/sunlake-milkcat/drafts"

# Minimum file size (100 KB) to physically reject tiny PIL/geometric placeholder images
MIN_REAL_IMAGE_BYTES = 100_000

MIO_VISUAL_IDENTITY = (
    "Young Taiwanese woman in her early 20s, oval face, elongated gentle eyes, "
    "soft straight eyebrows, deep brown shoulder-length hair with a 7:3 side part, "
    "subtle small beauty mark under her right eye, calm and warm restrained smile."
)


def _is_real_highres_image(path: Path) -> bool:
    return path.is_file() and path.stat().st_size >= MIN_REAL_IMAGE_BYTES


def _clean_headline(raw: str) -> str:
    """Strips trailing publisher suffix like ' - 自由藝文網' for natural prose."""
    text = str(raw or "").strip()
    if not text:
        return ""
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
    return text[:480]


def detect_season(month: int) -> str:
    if month in (12, 1, 2):
        return "winter"
    if month in (3, 4, 5):
        return "spring"
    if month in (6, 7, 8):
        return "summer"
    return "autumn"


def resolve_visual_state(
    month: int,
    visual_state_path: Path = DEFAULT_VISUAL_STATE,
    wardrobe_catalog_path: Path = DEFAULT_WARDROBE_CATALOG,
) -> dict[str, Any]:
    """Combines immutable identity anchors with mutable temporal state (hair, body, season, wardrobe)."""
    raw: dict[str, Any] = {}
    if visual_state_path.is_file():
        try:
            raw = json.loads(visual_state_path.read_text(encoding="utf-8"))
        except Exception:
            raw = {}

    temporal = raw.get("temporal_state") if isinstance(raw.get("temporal_state"), dict) else {}
    hair = temporal.get("hairstyle") if isinstance(temporal.get("hairstyle"), dict) else {}
    body = temporal.get("body_condition") if isinstance(temporal.get("body_condition"), dict) else {}
    sw = temporal.get("seasonal_wardrobe") if isinstance(temporal.get("seasonal_wardrobe"), dict) else {}

    season = str(sw.get("current_season_override") or "").strip().lower() or detect_season(month)
    fallbacks = sw.get("fallback_outfit_by_season") if isinstance(sw.get("fallback_outfit_by_season"), dict) else {}
    outfit = str(
        fallbacks.get(season)
        or "seasonal casual outfit appropriate for Taipei weather"
    )
    wardrobe_item_id: str | None = None

    if wardrobe_catalog_path.is_file():
        try:
            cat = json.loads(wardrobe_catalog_path.read_text(encoding="utf-8"))
            for item in cat.get("items") or []:
                if not isinstance(item, dict):
                    continue
                seasons = item.get("seasons") or ([item.get("season")] if item.get("season") else [])
                seasons_norm = [str(s).strip().lower() for s in seasons if s]
                if season in seasons_norm and (item.get("description") or item.get("name")):
                    outfit = str(item.get("description") or item.get("name")).strip()
                    wardrobe_item_id = str(item.get("id") or item.get("item_id") or "")
                    break
        except Exception:
            pass

    return {
        "season": season,
        "hairstyle": f"{hair.get('color', 'deep brown')} {hair.get('length', 'shoulder-length')} hair, {hair.get('style', 'natural loose with 7:3 side part')}",
        "body_condition": f"{body.get('build', 'slim natural')} build ({body.get('recent_trend', 'stable')})",
        "outfit": outfit,
        "wardrobe_item_id": wardrobe_item_id,
        "accessories": temporal.get("accessories") or [],
        "mood_expression": str(temporal.get("mood_expression") or "calm warm restrained smile"),
        "require_reference_image_conditioning": True,
    }


def build_image_generation_prompt(
    post_text: str,
    visual_state: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Builds a content-driven image generation prompt combining immutable identity + temporal state."""
    lowered = post_text.lower()
    scene_hints: list[str] = []
    alt_hints: list[str] = []

    if any(k in lowered for k in ("書店", "閱讀", "獨立書店")):
        scene_hints.append("inside a cozy Taiwanese independent bookstore with warm wooden bookshelves")
        alt_hints.append("溫馨獨立書店木質書架旁")
    if any(k in lowered for k in ("咖啡", "手沖", "咖啡節")):
        scene_hints.append("a handmade ceramic pour-over coffee cup on a sunlit wooden table")
        alt_hints.append("桌上有手沖咖啡與筆記本")
    if any(k in lowered for k in ("散步", "公園", "城市", "街頭")):
        scene_hints.append("soft natural afternoon daylight coming through a large street-facing window")
        alt_hints.append("午後自然日光灑落的窗邊")
    if any(k in lowered for k in ("貓", "貓咪")):
        scene_hints.append("a calm tabby cat resting nearby in the warm sunlight")
        alt_hints.append("身旁有慵懶曬太陽的貓咪")
    if any(k in lowered for k in ("海", "海邊", "離島", "花蓮")):
        scene_hints.append("relaxed slow-living coastal town atmosphere")
        alt_hints.append("慢步調的旅行氛圍")

    if not scene_hints:
        scene_hints.append("sitting by a sunlit wooden window table in a quiet Taiwanese café with a notebook and ceramic cup")
        alt_hints.append("窗邊日光下的安靜咖啡館木桌旁")

    vs = visual_state or resolve_visual_state(datetime.now(timezone.utc).month)
    accessories_str = f", accessories: {', '.join(vs['accessories'])}" if vs.get("accessories") else ""
    prompt = (
        f"Reference-conditioned 35mm candid lifestyle photograph of Mio (preserve exact face identity from canonical reference image): "
        f"{MIO_VISUAL_IDENTITY} "
        f"Current temporal state ({vs['season']}): {vs['hairstyle']}; {vs['body_condition']}; "
        f"wearing {vs['outfit']}{accessories_str}; expression: {vs['mood_expression']}. "
        f"Scene inspired by today's post: {'; '.join(scene_hints)}. "
        f"Realistic natural lighting, shallow depth of field, high detail, no text or watermarks."
    )
    alt_text = f"澪的日常圖文紀錄：{'、'.join(alt_hints)}。"
    return {
        "generation_prompt": prompt,
        "image_alt_text": alt_text,
    }


def generate_morning_image_draft(
    morning_reading_path: Path = DEFAULT_MORNING_READING,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    generated_image_path: Path | None = None,
    visual_state_path: Path = DEFAULT_VISUAL_STATE,
    wardrobe_catalog_path: Path = DEFAULT_WARDROBE_CATALOG,
    dry_run: bool = False,
) -> dict[str, Any]:
    if not morning_reading_path.is_file():
        raise FileNotFoundError(f"morning_reading.json not found: {morning_reading_path}")

    morning_data = json.loads(morning_reading_path.read_text(encoding="utf-8"))
    post_text = build_post_text(morning_data)

    gen_at = str(morning_data.get("generated_at") or "")
    date_match = re.search(r"(\d{4})-(\d{2})-(\d{2})", gen_at)
    if date_match:
        date_slug = "".join(date_match.groups())
        post_month = int(date_match.group(2))
    else:
        now = datetime.now(timezone.utc)
        date_slug = now.strftime("%Y%m%d")
        post_month = now.month

    visual_state = resolve_visual_state(
        month=post_month,
        visual_state_path=visual_state_path,
        wardrobe_catalog_path=wardrobe_catalog_path,
    )
    prompt_bundle = build_image_generation_prompt(post_text, visual_state=visual_state)

    stem = f"mio-post-{date_slug}-morning-intel-image-v1"
    txt_path = output_dir / f"{stem}.txt"
    json_path = output_dir / f"{stem}.json"
    default_generated_png = output_dir / f"{stem}.png"

    resolved_image: Path | None = None
    if generated_image_path is not None:
        if not _is_real_highres_image(generated_image_path):
            raise ValueError(
                f"Generated image missing or below {MIN_REAL_IMAGE_BYTES} bytes: {generated_image_path}"
            )
        resolved_image = generated_image_path
    elif _is_real_highres_image(default_generated_png):
        resolved_image = default_generated_png

    if resolved_image is not None:
        image_spec: dict[str, Any] = {
            "status": "ready_for_review",
            "image_source": "generated_for_post",
            "image_path": str(resolved_image),
            "image_alt_text": prompt_bundle["image_alt_text"],
            "generation_prompt": prompt_bundle["generation_prompt"],
        }
    else:
        image_spec = {
            "status": "pending_image_generation",
            "image_source": "pending_generation",
            "image_path": None,
            "image_alt_text": prompt_bundle["image_alt_text"],
            "image_generation_request": {
                "mode": "generate",
                "action_id": stem,
                "require_reference_image_conditioning": True,
                "generation_prompt": prompt_bundle["generation_prompt"],
                "visual_state_snapshot": visual_state,
                "target_output_path": str(default_generated_png),
                "reference_pack_path": str(DEFAULT_REFERENCE_PACK),
                "canonical_reference_image": str(DEFAULT_CANONICAL_REF_IMAGE),
            },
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
        "status": image_spec["status"],
        "stem": stem,
        "txt_path": str(txt_path),
        "json_path": str(json_path),
        "text_length": len(post_text),
        "image_path": image_spec["image_path"],
        "image_alt_text": image_spec["image_alt_text"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Mio content-driven morning image post draft.")
    parser.add_argument("--morning-reading", type=Path, default=DEFAULT_MORNING_READING)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--generated-image", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    result = generate_morning_image_draft(
        morning_reading_path=args.morning_reading,
        output_dir=args.output_dir,
        generated_image_path=args.generated_image,
        dry_run=args.dry_run,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
