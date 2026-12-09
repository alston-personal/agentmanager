#!/usr/bin/env python3
"""
Mio <-> if-tv-station Video Generation Bridge (mio_iftv_video_bridge.py)

Exposes if-tv-station's real video generation engine (`src/lib/google_flow_provider.py`)
to Mio so she can create short video posts when needed (zero Shadow Demo, direct real-engine
invocation, zero extra paid API budget by default, never auto-publishes without human approval).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

AGENT_DATA_ROOT = Path(os.environ.get("AGENT_DATA_ROOT") or "/home/ubuntu/agent-data")
IFTV_ROOT = Path(os.environ.get("IFTV_ROOT") or "/home/ubuntu/if-tv-station")
IFTV_FLOW_PROVIDER = IFTV_ROOT / "src/lib/google_flow_provider.py"
DEFAULT_DRAFTS_DIR = AGENT_DATA_ROOT / "personas/sunlake-milkcat/drafts"
DEFAULT_CANONICAL_REF_IMAGE = AGENT_DATA_ROOT / "media/mio/references/mio-wardrobe-body-reference-v2.1.jpg"


def inspect_iftv_video_engine(iftv_root: Path = IFTV_ROOT) -> dict[str, Any]:
    flow = iftv_root / "src/lib/google_flow_provider.py"
    composer = iftv_root / "src/lib/commercial_composer.py"
    return {
        "iftv_root": str(iftv_root),
        "google_flow_provider_ready": flow.is_file(),
        "google_flow_provider_path": str(flow),
        "commercial_composer_ready": composer.is_file(),
        "commercial_composer_path": str(composer),
    }


def create_mio_video_post_draft(
    post_text: str,
    scene_prompt: str,
    output_dir: Path = DEFAULT_DRAFTS_DIR,
    iftv_root: Path = IFTV_ROOT,
    reference_image: Path = DEFAULT_CANONICAL_REF_IMAGE,
    execute: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    engine = inspect_iftv_video_engine(iftv_root)
    if not engine["google_flow_provider_ready"]:
        return {"ok": False, "error_code": "IFTV_VIDEO_ENGINE_NOT_FOUND", "engine": engine}

    date_slug = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    stem = f"mio-video-{date_slug}-v1"
    txt_path = output_dir / f"{stem}.txt"
    json_path = output_dir / f"{stem}.json"
    video_output_path = output_dir / f"{stem}.mp4"

    spec: dict[str, Any] = {
        "schema": "agentos.mio-video-draft/v1",
        "status": "pending_video_generation",
        "media_type": "VIDEO",
        "video_engine": engine["google_flow_provider_path"],
        "video_path": None,
        "target_video_path": str(video_output_path),
        "reference_image": str(reference_image),
        "scene_prompt": scene_prompt.strip(),
        "created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
    }

    if execute and not dry_run:
        output_dir.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            [
                sys.executable,
                engine["google_flow_provider_path"],
                "--prompt",
                scene_prompt.strip(),
                "--output",
                str(video_output_path),
            ],
            cwd=str(iftv_root),
            capture_output=True,
            text=True,
            timeout=300,
        )
        if proc.returncode == 0 and video_output_path.is_file() and video_output_path.stat().st_size > 0:
            spec["status"] = "ready_for_review"
            spec["video_path"] = str(video_output_path)
        else:
            spec["status"] = "video_generation_failed"
            spec["error_tail"] = (proc.stderr or proc.stdout or "")[-400:]

    if not dry_run:
        output_dir.mkdir(parents=True, exist_ok=True)
        txt_path.write_text(post_text.strip() + "\n", encoding="utf-8")
        json_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "ok": True,
        "dry_run": dry_run,
        "status": spec["status"],
        "txt_path": str(txt_path),
        "json_path": str(json_path),
        "engine": engine,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Bridge if-tv-station video generation capability for Mio.")
    parser.add_argument("--inspect", action="store_true", help="Inspect if-tv-station video engine readiness.")
    parser.add_argument("--post-text", type=str, default="")
    parser.add_argument("--scene-prompt", type=str, default="")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_DRAFTS_DIR)
    parser.add_argument("--execute", action="store_true", help="Invoke real google_flow_provider.py to render video.")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.inspect:
        print(json.dumps(inspect_iftv_video_engine(), ensure_ascii=False, indent=2))
        return 0

    if not args.post_text or not args.scene_prompt:
        raise SystemExit("--post-text and --scene-prompt are required unless --inspect is set.")

    res = create_mio_video_post_draft(
        post_text=args.post_text,
        scene_prompt=args.scene_prompt,
        output_dir=args.output_dir,
        execute=args.execute,
        dry_run=args.dry_run,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
