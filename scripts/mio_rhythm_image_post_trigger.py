#!/usr/bin/env python3
"""
Mio Circadian & Energy-Driven Image Post Trigger (mio_rhythm_image_post_trigger.py)

Replaces rigid fixed-clock posting schedules with Mio's own life rhythm:
- Checks Taipei local time (awake active hours: 08:30–22:30, never posts while asleep).
- Checks `life_state.json` energy >= 25.0 (covers `new_post: 8 + image_creation: 12` with safety reserve).
- Enforces an organic minimum cooldown (default >= 18 hours since the last generated image post draft).
- Rolls an organic mood/inspiration probability (boosted when fresh external news or life events exist)
  so Mio naturally creates image+text drafts when she feels like sharing rather than on a fixed clock.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parent.parent
AGENT_DATA_ROOT = Path(os.environ.get("AGENT_DATA_ROOT") or "/home/ubuntu/agent-data")
DEFAULT_LIFE_STATE = AGENT_DATA_ROOT / "runtime/persona/sunlake-milkcat/life_state.json"
DEFAULT_DRAFTS_DIR = AGENT_DATA_ROOT / "personas/sunlake-milkcat/drafts"
PUBLISH_SCRIPT = PROJECT_ROOT / "scripts/publish_galaxy_threads_day1_user.sh"
LOCAL_TZ = ZoneInfo("Asia/Taipei")

MIN_ENERGY_FOR_IMAGE_POST = 25.0
MIN_COOLDOWN_HOURS = 18.0
MIN_REAL_IMAGE_BYTES = 100_000
AWAKE_START_HOUR = 8
AWAKE_END_HOUR = 22


def find_approved_draft_for_publish(drafts_dir: Path) -> Path | None:
    """Finds the newest human-approved draft ready for Mio's rhythm-driven publish."""
    if not drafts_dir.is_dir():
        return None
    for p in sorted(drafts_dir.glob("mio-post-*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if data.get("status") != "approved_for_rhythm_publish":
            continue
        img = Path(str(data.get("image_path") or ""))
        txt = p.with_suffix(".txt")
        if txt.is_file() and img.is_file() and img.stat().st_size >= MIN_REAL_IMAGE_BYTES:
            return p
    return None


def find_pending_image_draft(drafts_dir: Path) -> Path | None:
    """Finds the newest draft stuck in pending_image_generation with missing image_path."""
    if not drafts_dir.is_dir():
        return None
    for p in sorted(drafts_dir.glob("mio-post-*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if data.get("status") != "pending_image_generation":
            continue
        req = data.get("image_generation_request")
        if not isinstance(req, dict) or not req.get("generation_prompt"):
            continue
        img_raw = str(data.get("image_path") or "").strip()
        img = Path(img_raw) if img_raw else None
        if img is None or not img.is_file() or img.stat().st_size < MIN_REAL_IMAGE_BYTES:
            return p
    return None


def publish_approved_draft(draft_json_path: Path, publish_script: Path = PUBLISH_SCRIPT) -> dict[str, Any]:
    """Publishes a human-approved paired .txt + .json draft via the governed Threads publisher."""
    data = json.loads(draft_json_path.read_text(encoding="utf-8"))
    if data.get("status") != "approved_for_rhythm_publish":
        return {"ok": False, "error_code": "DRAFT_NOT_APPROVED"}
    txt_path = draft_json_path.with_suffix(".txt")
    if not txt_path.is_file():
        return {"ok": False, "error_code": "DRAFT_TEXT_MISSING"}

    env = os.environ.copy()
    env["AGENTOS_REQUIRE_IMAGE"] = "1"
    env["AGENTOS_POST_TEXT_FILE"] = str(txt_path)
    env["AGENTOS_POST_IMAGE_SPEC"] = str(draft_json_path)

    proc = subprocess.run(
        ["bash", str(publish_script)],
        cwd=str(PROJECT_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    if proc.returncode == 0:
        data["status"] = "published"
        data["published_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        data["publish_stdout_tail"] = (proc.stdout or "")[-500:]
        draft_json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {"ok": True, "status": "published", "draft_json": str(draft_json_path)}
    return {
        "ok": False,
        "error_code": "PUBLISH_FAILED",
        "returncode": proc.returncode,
        "stderr_tail": (proc.stderr or proc.stdout or "")[-500:],
    }


def _latest_draft_mtime(drafts_dir: Path) -> datetime | None:
    if not drafts_dir.is_dir():
        return None
    candidates = sorted(
        drafts_dir.glob("mio-post-*-morning-intel-image-v1.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        return None
    return datetime.fromtimestamp(candidates[0].stat().st_mtime, tz=timezone.utc)


def evaluate_rhythm_trigger(
    life_state: dict[str, Any],
    now_utc: datetime,
    last_draft_utc: datetime | None,
    roll_value: float | None = None,
    min_energy: float = MIN_ENERGY_FOR_IMAGE_POST,
    min_cooldown_hours: float = MIN_COOLDOWN_HOURS,
) -> dict[str, Any]:
    now_local = now_utc.astimezone(LOCAL_TZ)
    hour = now_local.hour
    if hour < AWAKE_START_HOUR or hour > AWAKE_END_HOUR:
        return {
            "should_trigger": False,
            "reason": "outside_awake_hours",
            "local_hour": hour,
        }

    energy = float(life_state.get("energy") or 0.0)
    if energy < min_energy:
        return {
            "should_trigger": False,
            "reason": "insufficient_energy",
            "energy": energy,
            "required": min_energy,
        }

    if last_draft_utc is not None:
        elapsed_hours = (now_utc - last_draft_utc).total_seconds() / 3600.0
        if elapsed_hours < min_cooldown_hours:
            return {
                "should_trigger": False,
                "reason": "cooldown_active",
                "elapsed_hours": round(elapsed_hours, 2),
                "min_cooldown_hours": min_cooldown_hours,
            }

    # Organic probability: base 0.25 per check, boosted when energy is high or life events occurred today
    prob = 0.25
    if energy >= 75.0:
        prob += 0.15
    if life_state.get("events_today"):
        prob += 0.20
    prob = min(prob, 0.75)

    roll = random.random() if roll_value is None else float(roll_value)
    if roll > prob:
        return {
            "should_trigger": False,
            "reason": "not_in_the_mood_yet",
            "energy": energy,
            "probability": round(prob, 2),
            "roll": round(roll, 4),
        }

    return {
        "should_trigger": True,
        "reason": "rhythm_and_mood_ready",
        "local_hour": hour,
        "energy": energy,
        "probability": round(prob, 2),
        "roll": round(roll, 4),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate Mio's rhythm/energy and optionally trigger image post draft.")
    parser.add_argument("--life-state", type=Path, default=DEFAULT_LIFE_STATE)
    parser.add_argument("--drafts-dir", type=Path, default=DEFAULT_DRAFTS_DIR)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--generate-image", action="store_true", help="Also run Gemini Web image gen when triggered.")
    parser.add_argument("--publish-approved", action="store_true", help="Publish an approved_for_rhythm_publish draft when triggered.")
    args = parser.parse_args()

    life_state = {}
    if args.life_state.is_file():
        life_state = json.loads(args.life_state.read_text(encoding="utf-8"))

    now_utc = datetime.now(timezone.utc)
    approved_draft = find_approved_draft_for_publish(args.drafts_dir) if args.publish_approved else None
    pending_image_draft = (
        find_pending_image_draft(args.drafts_dir)
        if (args.generate_image and approved_draft is None)
        else None
    )
    now_local_hour = now_utc.astimezone(LOCAL_TZ).hour

    if pending_image_draft is not None and AWAKE_START_HOUR <= now_local_hour <= AWAKE_END_HOUR:
        result: dict[str, Any] = {
            "ok": True,
            "dry_run": args.dry_run,
            "decision": {
                "should_trigger": True,
                "reason": "fulfill_pending_image_draft",
                "local_hour": now_local_hour,
                "draft_json": str(pending_image_draft),
            },
        }
        if not args.dry_run:
            from scripts.mio_gemini_web_image_gen import fulfill_draft_json

            result["image_gen"] = fulfill_draft_json(pending_image_draft, timeout_seconds=90)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    # When a human-approved draft is waiting, skip the 18h draft-creation cooldown so Mio can choose when to publish it today
    last_draft = None if approved_draft is not None else _latest_draft_mtime(args.drafts_dir)
    decision = evaluate_rhythm_trigger(life_state=life_state, now_utc=now_utc, last_draft_utc=last_draft)

    result = {"ok": True, "dry_run": args.dry_run, "decision": decision}
    if decision["should_trigger"] and not args.dry_run:
        if approved_draft is not None:
            result["publish"] = publish_approved_draft(approved_draft)
        else:
            from scripts.mio_morning_image_draft_user import generate_morning_image_draft

            draft = generate_morning_image_draft(output_dir=args.drafts_dir, dry_run=False)
            result["draft"] = draft
            if args.generate_image and draft.get("ok") and draft.get("json_path"):
                from scripts.mio_gemini_web_image_gen import fulfill_draft_json

                img_res = fulfill_draft_json(Path(draft["json_path"]), timeout_seconds=90)
                result["image_gen"] = img_res
                if img_res.get("ok"):
                    draft["status"] = "ready_for_review"
                    draft["image_path"] = img_res.get("image_path")

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
