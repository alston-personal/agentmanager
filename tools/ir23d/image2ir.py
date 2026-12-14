#!/usr/bin/env python3
"""Image2IR extractor: parses a 2D anime character image into agentos.character-ir/v1."""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import sys
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agent_core.env_store import get_env  # noqa: E402

SCHEMA_VERSION = "agentos.character-ir/v1"
DEFAULT_MODELS = ("gemini-2.5-flash", "gemini-2.0-flash")


def validate_character_ir(ir: dict[str, Any]) -> dict[str, Any]:
    """Validate minimal required structure of agentos.character-ir/v1."""
    if ir.get("schema") != SCHEMA_VERSION:
        raise ValueError(f"Expected schema={SCHEMA_VERSION}, got {ir.get('schema')!r}")
    if not ir.get("character_id"):
        raise ValueError("Missing character_id")
    for section in ("body", "hair", "eyes", "outfit"):
        if not isinstance(ir.get(section), dict):
            raise ValueError(f"Missing or invalid section: {section}")
    return ir


def extract_character_ir(
    image_path: str,
    character_id: str,
    models: tuple[str, ...] = DEFAULT_MODELS,
) -> dict[str, Any]:
    api_key = (get_env("GEMINI_API_KEY") or "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured in agent_core.env_store")

    mime, _ = mimetypes.guess_type(image_path)
    mime = mime or "image/webp"
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")

    prompt = (
        "Analyze this 2D anime character reference image and return ONLY a valid JSON object "
        "(no markdown fences) matching this exact schema:\n"
        "{\n"
        f'  "schema": "{SCHEMA_VERSION}",\n'
        f'  "character_id": "{character_id}",\n'
        '  "body": {"height_scale": 0.98, "build": "slim"},\n'
        '  "hair": {"style_tag": "long_straight_bangs", "rgba": [r, g, b, 1.0], "shade_rgba": [r, g, b, 1.0]},\n'
        '  "eyes": {"style_tag": "anime_gentle", "iris_rgba": [r, g, b, 1.0]},\n'
        '  "outfit": {"top_tag": "short_sleeve_tshirt", "top_rgba": [r, g, b, 1.0], "bottom_tag": "casual_shorts", "bottom_rgba": [r, g, b, 1.0]}\n'
        "}\n"
        "All rgba values must be floats between 0.0 and 1.0 sampled accurately from the image."
    )

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": mime, "data": b64}},
                ]
            }
        ],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
    }

    last_err: Exception | None = None
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return validate_character_ir(json.loads(text))
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"All Gemini models failed: {last_err}") from last_err


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract agentos.character-ir/v1 from a 2D character image.")
    parser.add_argument("--image", required=True, help="Path to 2D reference image.")
    parser.add_argument("--character-id", default="mio", help="Character identifier.")
    parser.add_argument("--out", required=True, help="Output JSON path.")
    args = parser.parse_args(argv)

    ir = extract_character_ir(args.image, args.character_id)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(ir, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("IMAGE2IR_OK=" + json.dumps(ir, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
