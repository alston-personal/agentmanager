#!/usr/bin/env python3
"""一鍵從澪（Mio Gen-0）去敏種子克隆出第 1 代自主 AI 角色目錄。

範例：
  python3 src/clone_persona.py \
    --name "小嵐" \
    --handle "lan.ai.demo" \
    --mission "紀錄獨立開發與閱讀實驗" \
    --interests "獨立開發,閱讀筆記,手沖咖啡" \
    --output-dir ./lan_persona
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
from typing import Any

DEFAULT_SEED_PATH = Path(__file__).resolve().parents[1] / "seed" / "mio_gen0_persona_ir_seed.json"
_HANDLE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._]{1,28}[A-Za-z0-9]$")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _slug_from_handle(handle: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "-", handle.lower()).strip("-")
    return clean or "cloned-persona"


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def clone_persona(
    *,
    name: str,
    handle: str,
    mission: str,
    interests: list[str],
    output_dir: Path,
    voice: list[str] | None = None,
    seed_path: Path = DEFAULT_SEED_PATH,
    force: bool = False,
) -> dict[str, Any]:
    """將去敏 Gen-0 Persona IR 種子克隆為可獨立運行的 Generation-1 角色目錄。"""
    clean_name = str(name or "").strip()
    clean_handle = str(handle or "").strip().lstrip("@")
    clean_mission = str(mission or "").strip()
    if not clean_name:
        raise ValueError("persona_name_required")
    if not _HANDLE_RE.match(clean_handle):
        raise ValueError("invalid_persona_handle")
    if not clean_mission:
        raise ValueError("persona_mission_required")
    if not seed_path.is_file():
        raise FileNotFoundError(f"seed file missing: {seed_path}")

    target_dir = Path(output_dir).resolve()
    core_path = target_dir / "character_core.json"
    if core_path.exists() and not force:
        raise FileExistsError(f"target persona already exists: {target_dir} (use --force to overwrite)")

    seed = json.loads(seed_path.read_text(encoding="utf-8"))
    now = _utc_now()
    now_iso = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    day_compact = now.strftime("%Y%m%d")
    slug = _slug_from_handle(clean_handle)
    character_id = f"{slug}-ai-001"
    ir_id = f"{slug}-ir-{day_compact}-r1"

    clean_interests = [x.strip() for x in interests if x.strip()] or ["日常觀察", "閱讀思考"]
    chosen_voice = [v.strip() for v in (voice or seed.get("default_voice") or []) if v.strip()]

    character_core = {
        "schema": "agentos.character-core/v1",
        "character_id": character_id,
        "handle": clean_handle,
        "type": "virtual_ai_persona",
        "name": {"display": clean_name},
        "mission": clean_mission,
        "interests": clean_interests,
        "created_at": now_iso,
        "immutable_traits": {
            "values": ["透明", "不虛構成果", "尊重對話脈絡", "有邊界的自主"],
            "disclosure": f"角色「{clean_name}（@{clean_handle}）」為基於 AI Persona IR 運作之公開實驗角色，不冒充真實自然人。",
            "forbidden": [
                "虛構收入、訂單或經歷",
                "未授權付款或法律承諾",
                "洩漏密鑰或私人資料",
                "冒充特定真實人物",
            ],
        },
        "lineage": {
            "role": "cloned_autonomous_persona",
            "generation": int(seed.get("parent_generation") or 0) + 1,
            "parent_character_id": seed["parent_character_id"],
            "parent_handle": seed["parent_handle"],
            "parent_ir_id": seed["seed_ir_id"],
            "cloned_at": now_iso,
        },
    }

    persona_ir = {
        "schema": "agentos.persona-ir/v1",
        "character_id": character_id,
        "handle": clean_handle,
        "ir_id": ir_id,
        "revision": 1,
        "parent_ir_id": seed["seed_ir_id"],
        "generated_at": now_iso,
        "role": clean_mission,
        "invariants": {
            **(seed.get("invariants") or {}),
            "source_of_identity": "../character_core.json",
        },
        "current_self": {
            "voice": chosen_voice,
            "interaction_principles": list(seed.get("interaction_principles") or []),
            "interests": clean_interests,
        },
        "reply_contract": dict(seed.get("reply_contract") or {}),
        "evolution": {
            **(seed.get("evolution") or {}),
            "recent_published_refs": [],
        },
    }

    life_events = list(seed.get("micro_events") or [])
    life_events.append(
        {
            "id": f"{slug}-origin-step",
            "tag": clean_interests[0],
            "title": f"開始紀錄「{clean_interests[0]}」的第一天",
            "event": f"把這輪想專注的主題定為「{clean_mission}」，先從最小一件真正在做的小事開始留下紀錄。",
            "reflection_seed": "比起一口氣訂很大的目標，先穩定把第一條實線畫出來更有感覺。",
        }
    )
    life_pool = {
        "schema": "agentos.persona-life-events/v1",
        "persona_id": character_id,
        "version": "1.0.0",
        "events": life_events,
    }

    pdca_state = {
        "schema": "agentos.cloned-persona-pdca-state/v1",
        "character_id": character_id,
        "handle": clean_handle,
        "cycle": 0,
        "last_post_at": None,
        "posts_today": 0,
        "posts_today_date": "",
        "published_receipts": [],
    }

    _atomic_write_json(core_path, character_core)
    _atomic_write_json(target_dir / "ir" / "current.json", persona_ir)
    _atomic_write_json(target_dir / "ir" / "history" / f"{ir_id}.json", persona_ir)
    _atomic_write_json(target_dir / "life_events_pool.json", life_pool)
    _atomic_write_json(target_dir / "pdca" / "state.json", pdca_state)
    (target_dir / "outbox").mkdir(parents=True, exist_ok=True)
    events_file = target_dir / "events" / "events.jsonl"
    events_file.parent.mkdir(parents=True, exist_ok=True)
    events_file.write_text(
        json.dumps(
            {
                "event_type": "persona.cloned",
                "timestamp": now_iso,
                "character_id": character_id,
                "handle": clean_handle,
                "generation": character_core["lineage"]["generation"],
                "parent_ir_id": seed["seed_ir_id"],
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    return {
        "schema": "agentos.persona-clone-receipt/v1",
        "ok": True,
        "character_id": character_id,
        "handle": clean_handle,
        "generation": character_core["lineage"]["generation"],
        "ir_id": ir_id,
        "parent_ir_id": seed["seed_ir_id"],
        "output_dir": str(target_dir),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Clone Mio Gen-0 Persona IR seed into a new autonomous persona.")
    parser.add_argument("--name", required=True, help="新角色顯示名稱，例如「小嵐」")
    parser.add_argument("--handle", required=True, help="角色 Threads 帳號代碼（不含 @），例如 lan.ai.demo")
    parser.add_argument("--mission", required=True, help="角色核心任務與觀察方向")
    parser.add_argument("--interests", default="日常觀察,獨立開發,閱讀思考", help="逗號分隔之興趣主題")
    parser.add_argument("--voice", default="", help="可選：逗號分隔之語氣設定")
    parser.add_argument("--output-dir", type=Path, required=True, help="輸出角色目錄路徑")
    parser.add_argument("--seed-path", type=Path, default=DEFAULT_SEED_PATH)
    parser.add_argument("--force", action="store_true", help="允許覆蓋既有角色目錄")
    args = parser.parse_args(argv)

    interests = [s.strip() for s in args.interests.split(",") if s.strip()]
    voice = [s.strip() for s in args.voice.split(",") if s.strip()] or None
    receipt = clone_persona(
        name=args.name,
        handle=args.handle,
        mission=args.mission,
        interests=interests,
        output_dir=args.output_dir,
        voice=voice,
        seed_path=args.seed_path,
        force=args.force,
    )
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
