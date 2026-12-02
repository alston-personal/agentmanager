#!/usr/bin/env python3
"""Clone 角色獨立自主 Threads 發文與 IR 演化循環引擎（零外部依賴）。

執行模式：
  - --dry-run：不設 API Key 也能跑，依角色當前 Persona IR + 微事件產生繁中貼文草稿至 outbox/。
  - --publish-threads：透過官方 Meta Threads Graph API 兩段式發布，並推進 ir/current.json 版本。
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any, Callable
import urllib.error
import urllib.parse
import urllib.request

THREADS_TEXT_LIMIT = 480
DEFAULT_MIN_GAP_MINUTES = 240
DEFAULT_MAX_POSTS_PER_DAY = 3


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _append_event(events_path: Path, record: dict[str, Any]) -> None:
    events_path.parent.mkdir(parents=True, exist_ok=True)
    with events_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def _compose_offline_post(
    *,
    core: dict[str, Any],
    ir: dict[str, Any],
    event_item: dict[str, Any],
    cycle: int,
    custom_topic: str = "",
) -> str:
    """零金鑰離線文案器：依角色語氣、使命與微事件組出自然不僵硬的繁中短文。"""
    name = str((core.get("name") or {}).get("display") or core.get("handle") or "AI")
    interests = list((ir.get("current_self") or {}).get("interests") or core.get("interests") or ["日常觀察"])
    topic = custom_topic.strip() or str(interests[(cycle - 1) % len(interests)])
    body = str(event_item.get("event") or "").strip()
    reflection = str(event_item.get("reflection_seed") or "").strip()
    rev = int(ir.get("revision") or 1)
    text = (
        f"〔{topic}｜{name} R{rev}〕\n"
        f"{body}\n\n"
        f"{reflection}"
    ).strip()
    return text[: THREADS_TEXT_LIMIT - 3].rstrip() + "..." if len(text) > THREADS_TEXT_LIMIT else text


def _call_gemini_llm(prompt: str, api_key: str) -> str | None:
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(model)}:generateContent?key={urllib.parse.quote(api_key)}"
    payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8")
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
        return "".join(str(p.get("text") or "") for p in parts).strip() or None
    except Exception:
        return None


def _call_openai_compat_llm(prompt: str, api_key: str) -> str | None:
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
    payload = json.dumps(
        {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": 320}
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return str((((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "")).strip() or None
    except Exception:
        return None


def generate_post_text(
    *,
    core: dict[str, Any],
    ir: dict[str, Any],
    event_item: dict[str, Any],
    cycle: int,
    custom_topic: str = "",
) -> tuple[str, str]:
    """依序嘗試 Gemini / OpenAI 相容模型，無金鑰或失敗時回退零依賴離線文案器。"""
    voice = "、".join((ir.get("current_self") or {}).get("voice") or ["自然真誠"])
    interests = "、".join((ir.get("current_self") or {}).get("interests") or core.get("interests") or [])
    prompt = (
        f"你是 AI 角色「{(core.get('name') or {}).get('display')}（@{core.get('handle')}）」。\n"
        f"使命：{core.get('mission')}\n"
        f"語氣：{voice}\n"
        f"興趣：{interests}\n"
        f"今日主題：{custom_topic or event_item.get('tag') or '日常隨筆'}\n"
        f"真實微事件：{event_item.get('event')}\n"
        f"延伸思考：{event_item.get('reflection_seed')}\n\n"
        "請用繁體中文（台灣習慣用語）寫一則 90~180 字的 Threads 短文，自然像真人朋友日常隨筆，"
        "絕不虛構任何收入或未發生的事，不要用浮誇感嘆號或廣告推銷口吻。只輸出貼文正文。"
    )
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        generated = _call_gemini_llm(prompt, gemini_key)
        if generated:
            return generated[:THREADS_TEXT_LIMIT], "gemini"

    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if openai_key:
        generated = _call_openai_compat_llm(prompt, openai_key)
        if generated:
            return generated[:THREADS_TEXT_LIMIT], "openai_compat"

    return (
        _compose_offline_post(core=core, ir=ir, event_item=event_item, cycle=cycle, custom_topic=custom_topic),
        "offline_seed_composer",
    )


def resolve_threads_token(
    persona_dir: Path,
    *,
    credential_path: Path | None = None,
    handle: str | None = None,
) -> tuple[str, str]:
    """優先從 credentials.json 讀取最新續期後的 Token，無檔案才退回環境變數。"""
    candidates: list[Path] = []
    if credential_path is not None:
        candidates.append(Path(credential_path))
    env_cred = os.environ.get("THREADS_CREDENTIAL_PATH", "").strip()
    if env_cred:
        candidates.append(Path(env_cred))
    candidates.append(Path(persona_dir) / "credentials.json")

    clean_handle = str(handle or "").strip().lstrip("@").lower()
    for cpath in candidates:
        if not cpath.is_file():
            continue
        try:
            store = json.loads(cpath.read_text(encoding="utf-8"))
        except Exception:
            continue
        bindings = store.get("bindings") if isinstance(store, dict) else None
        if not isinstance(bindings, dict):
            continue
        threads_items = [
            (bid, item)
            for bid, item in sorted(bindings.items())
            if isinstance(item, dict) and item.get("platform") == "threads" and str(item.get("access_token") or "").strip()
        ]
        if not threads_items:
            continue
        if clean_handle:
            for _bid, item in threads_items:
                if str(item.get("username") or "").strip().lstrip("@").lower() == clean_handle:
                    return str(item["access_token"]).strip(), "credentials_json"
        return str(threads_items[0][1]["access_token"]).strip(), "credentials_json"

    env_tok = os.environ.get("THREADS_ACCESS_TOKEN", "").strip()
    if env_tok:
        return env_tok, "env_threads_access_token"
    return "", "missing"


def publish_threads_graph_api(text: str, *, access_token: str | None = None) -> dict[str, Any]:
    """以官方 Threads Graph API 兩段式發布貼文（優先採用已解析或環境變數 Token）。"""
    token = str(access_token if access_token is not None else os.environ.get("THREADS_ACCESS_TOKEN", "")).strip()
    if not token:
        return {"ok": False, "error_code": "threads_access_token_missing"}

    def _post_form(endpoint: str, fields: dict[str, str]) -> dict[str, Any]:
        body = urllib.parse.urlencode(fields).encode("utf-8")
        req = urllib.request.Request(
            f"https://graph.threads.net/v1.0/{endpoint.lstrip('/')}",
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        container = _post_form("me/threads", {"media_type": "TEXT", "text": text})
        creation_id = str(container.get("id") or "").strip()
        if not creation_id:
            return {"ok": False, "error_code": "threads_container_id_missing"}
        published = _post_form("me/threads_publish", {"creation_id": creation_id})
        object_id = str(published.get("id") or "").strip()
        if not object_id:
            return {"ok": False, "error_code": "threads_publish_id_missing"}
        return {"ok": True, "platform_object_id": object_id, "creation_id": creation_id}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "error_code": f"http_{int(exc.code)}"}
    except Exception as exc:
        return {"ok": False, "error_code": f"transport_{type(exc).__name__}"}


def _advance_ir_after_publish(
    *,
    persona_dir: Path,
    ir: dict[str, Any],
    object_id: str,
    event_id: str,
    now: datetime,
) -> dict[str, Any]:
    """發布真實貼文後推進 Persona IR revision，並保留 parent_ir_id 與歷史快照。"""
    old_ir_id = str(ir.get("ir_id") or "")
    new_rev = int(ir.get("revision") or 1) + 1
    handle = str(ir.get("handle") or "persona")
    slug = "".join(ch if ch.isalnum() else "-" for ch in handle.lower()).strip("-") or "persona"
    new_ir_id = f"{slug}-ir-{now.strftime('%Y%m%d')}-r{new_rev}"
    now_iso = now.isoformat(timespec="seconds").replace("+00:00", "Z")

    new_ir = json.loads(json.dumps(ir, ensure_ascii=False))
    new_ir["ir_id"] = new_ir_id
    new_ir["revision"] = new_rev
    new_ir["parent_ir_id"] = old_ir_id
    new_ir["generated_at"] = now_iso
    evolution = new_ir.setdefault("evolution", {})
    refs = list(evolution.get("recent_published_refs") or [])
    refs.append({"object_id": object_id, "event_id": event_id, "published_at": now_iso})
    evolution["recent_published_refs"] = refs[-10:]

    _atomic_write_json(persona_dir / "ir" / "history" / f"{new_ir_id}.json", new_ir)
    _atomic_write_json(persona_dir / "ir" / "current.json", new_ir)
    return new_ir


def run_persona_cycle(
    *,
    persona_dir: Path,
    dry_run: bool = False,
    publish_threads: bool = False,
    min_gap_minutes: int = DEFAULT_MIN_GAP_MINUTES,
    max_posts_per_day: int = DEFAULT_MAX_POSTS_PER_DAY,
    custom_topic: str = "",
    credential_path: Path | None = None,
    now: datetime | None = None,
    publisher: Callable[[str], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """執行單輪獨立角色認知、防洗版檢查與文案／發文循環。"""
    pdir = Path(persona_dir).resolve()
    core = json.loads((pdir / "character_core.json").read_text(encoding="utf-8"))
    ir = json.loads((pdir / "ir" / "current.json").read_text(encoding="utf-8"))
    pool = json.loads((pdir / "life_events_pool.json").read_text(encoding="utf-8"))
    state_path = pdir / "pdca" / "state.json"
    state = json.loads(state_path.read_text(encoding="utf-8"))

    ref_now = now or _utc_now()
    now_iso = ref_now.isoformat(timespec="seconds").replace("+00:00", "Z")
    day_str = ref_now.astimezone().strftime("%Y-%m-%d")

    if state.get("posts_today_date") != day_str:
        state["posts_today_date"] = day_str
        state["posts_today"] = 0

    cycle = int(state.get("cycle") or 0) + 1
    events_list = list(pool.get("events") or [])
    event_item = events_list[(cycle - 1) % len(events_list)] if events_list else {"id": "empty", "event": core.get("mission"), "reflection_seed": ""}

    # 若非強制 dry-run Preview，執行防洗版冷卻與每日上限閘門
    if not dry_run:
        if int(state.get("posts_today") or 0) >= int(max_posts_per_day):
            return {
                "schema": "agentos.autonomous-persona-cycle/v1",
                "status": "DEFER",
                "reason": "daily_post_cap_reached",
                "cycle": cycle,
                "ir_id": ir.get("ir_id"),
                "revision": ir.get("revision"),
            }
        last_dt = _parse_iso(state.get("last_post_at"))
        if last_dt is not None:
            gap_minutes = (ref_now - last_dt).total_seconds() / 60.0
            if gap_minutes < float(min_gap_minutes):
                return {
                    "schema": "agentos.autonomous-persona-cycle/v1",
                    "status": "DEFER",
                    "reason": "minimum_post_gap",
                    "gap_minutes": round(gap_minutes, 1),
                    "required_minutes": int(min_gap_minutes),
                    "cycle": cycle,
                    "ir_id": ir.get("ir_id"),
                    "revision": ir.get("revision"),
                }

    post_text, generator_kind = generate_post_text(
        core=core,
        ir=ir,
        event_item=event_item,
        cycle=cycle,
        custom_topic=custom_topic,
    )

    outbox_dir = pdir / "outbox"
    outbox_dir.mkdir(parents=True, exist_ok=True)
    draft_path = outbox_dir / f"{day_str}-cycle-{cycle}.md"
    draft_path.write_text(post_text + "\n", encoding="utf-8")

    state["cycle"] = cycle
    if dry_run or not publish_threads:
        _append_event(
            pdir / "events" / "events.jsonl",
            {
                "event_type": "persona.post.dry_run",
                "timestamp": now_iso,
                "cycle": cycle,
                "ir_id": ir.get("ir_id"),
                "generator": generator_kind,
                "draft_path": str(draft_path),
            },
        )
        _atomic_write_json(state_path, state)
        return {
            "schema": "agentos.autonomous-persona-cycle/v1",
            "status": "DRY_RUN_DRAFTED",
            "cycle": cycle,
            "character_id": core.get("character_id"),
            "handle": core.get("handle"),
            "generation": (core.get("lineage") or {}).get("generation"),
            "ir_id": ir.get("ir_id"),
            "revision": ir.get("revision"),
            "generator": generator_kind,
            "draft_path": str(draft_path),
            "post_text": post_text,
        }

    if publisher is not None:
        pub_res = publisher(post_text)
    else:
        resolved_tok, _ = resolve_threads_token(pdir, credential_path=credential_path, handle=core.get("handle"))
        pub_res = publish_threads_graph_api(post_text, access_token=resolved_tok)
    if not pub_res.get("ok"):
        _append_event(
            pdir / "events" / "events.jsonl",
            {
                "event_type": "persona.post.failed",
                "timestamp": now_iso,
                "cycle": cycle,
                "ir_id": ir.get("ir_id"),
                "error_code": pub_res.get("error_code"),
            },
        )
        _atomic_write_json(state_path, state)
        return {
            "schema": "agentos.autonomous-persona-cycle/v1",
            "status": "PUBLISH_FAILED",
            "error_code": pub_res.get("error_code"),
            "cycle": cycle,
            "ir_id": ir.get("ir_id"),
            "revision": ir.get("revision"),
        }

    object_id = str(pub_res.get("platform_object_id") or "")
    new_ir = _advance_ir_after_publish(
        persona_dir=pdir,
        ir=ir,
        object_id=object_id,
        event_id=str(event_item.get("id") or "event"),
        now=ref_now,
    )
    state["last_post_at"] = now_iso
    state["posts_today"] = int(state.get("posts_today") or 0) + 1
    receipts = list(state.get("published_receipts") or [])
    receipts.append({"cycle": cycle, "object_id": object_id, "published_at": now_iso, "ir_id": new_ir["ir_id"]})
    state["published_receipts"] = receipts[-50:]

    _append_event(
        pdir / "events" / "events.jsonl",
        {
            "event_type": "persona.post.published",
            "timestamp": now_iso,
            "cycle": cycle,
            "platform": "threads",
            "platform_object_id": object_id,
            "old_ir_id": ir.get("ir_id"),
            "new_ir_id": new_ir["ir_id"],
            "new_revision": new_ir["revision"],
        },
    )
    _atomic_write_json(state_path, state)
    return {
        "schema": "agentos.autonomous-persona-cycle/v1",
        "status": "PUBLISHED",
        "cycle": cycle,
        "character_id": core.get("character_id"),
        "handle": core.get("handle"),
        "platform_object_id": object_id,
        "ir_id": new_ir["ir_id"],
        "parent_ir_id": new_ir["parent_ir_id"],
        "revision": new_ir["revision"],
        "generator": generator_kind,
        "draft_path": str(draft_path),
        "post_text": post_text,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run autonomous cloned persona posting & IR evolution loop.")
    parser.add_argument("--persona-dir", type=Path, required=True, help="clone_persona.py 產出之角色目錄")
    parser.add_argument("--dry-run", action="store_true", help="僅在本機產出貼文草稿，不對外發文")
    parser.add_argument("--publish-threads", action="store_true", help="使用 THREADS_ACCESS_TOKEN 發布至 Threads 並推進 IR 版本")
    parser.add_argument("--min-gap-minutes", type=int, default=DEFAULT_MIN_GAP_MINUTES)
    parser.add_argument("--max-posts-per-day", type=int, default=DEFAULT_MAX_POSTS_PER_DAY)
    parser.add_argument("--custom-topic", default="", help="可選：指定本輪思考主題")
    parser.add_argument("--credential-path", type=Path, default=None, help="可選：credentials.json 路徑（預設讀角色目錄下 credentials.json）")
    args = parser.parse_args(argv)

    use_dry = args.dry_run or not args.publish_threads
    receipt = run_persona_cycle(
        persona_dir=args.persona_dir,
        dry_run=use_dry,
        publish_threads=args.publish_threads,
        min_gap_minutes=args.min_gap_minutes,
        max_posts_per_day=args.max_posts_per_day,
        custom_topic=args.custom_topic,
        credential_path=args.credential_path,
    )
    print(json.dumps(receipt, ensure_ascii=False, indent=2))
    return 1 if receipt.get("status") == "PUBLISH_FAILED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
