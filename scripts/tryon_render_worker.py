#!/usr/bin/env python3
from __future__ import annotations

import base64
import json
import os
import hashlib
import inspect
import io
import itertools
import sys
import time
import shutil
import subprocess
import tempfile
import urllib.request
import urllib.parse
from html.parser import HTMLParser
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:
    from agent_core.env_store import get_env as _env_store_get
except Exception:
    _env_store_get = None

from gradio_client import Client, handle_file
from PIL import Image, ImageOps

try:
    from huggingface_hub import InferenceClient
except Exception:
    InferenceClient = None

SCHEMA = "agentos.tryon-render-job/v1"
SPACE_ID = os.environ.get("AGENTOS_TRYON_SPACE_ID", "yisol/IDM-VTON")
ANY_ITEM_SPACE_IDS = [
    value.strip()
    for value in os.environ.get(
        "AGENTOS_TRYON_ANY_ITEM_SPACE_IDS",
        "pbgo/OmniTry,Kunbyte/OmniTry",
    ).split(",")
    if value.strip()
]
HF_TOKEN = (os.environ.get("HF_TOKEN") or os.environ.get("HUGGINGFACE_TOKEN") or "").strip() or None
TRYON_PROVIDER_MODE = os.environ.get("AGENTOS_TRYON_PROVIDER", "auto").strip().lower()
NANO_BANANA_MODEL = (
    os.environ.get("AGENTOS_TRYON_GEMINI_MODEL", "gemini-nano-banana-3").strip() or "gemini-nano-banana-3"
)
NANO_BANANA_ENDPOINT_BASE = os.environ.get(
    "AGENTOS_TRYON_GEMINI_ENDPOINT",
    "https://generativelanguage.googleapis.com/v1beta",
).rstrip("/")
DATA_ROOT = Path(os.environ.get("AGENT_DATA_ROOT", str(Path.home() / "agent-data"))).expanduser()
JOB_DIR = DATA_ROOT / "projects" / "dressup-simulator" / "render_jobs" / "runtime"
CURRENT_DIR = DATA_ROOT / "projects" / "dressup-simulator" / "current_outfits"
ASSET_DIR = DATA_ROOT / "projects" / "dressup-simulator" / "render_assets"
CACHE_DIR = DATA_ROOT / "projects" / "dressup-simulator" / "render_cache"
BASE_BODY_URL = os.environ.get(
    "AGENTOS_MIO_BASE_BODY_URL",
    "https://studio.milkcat.org/personas/mio/mio-base-v2.webp",
)

CLOTHING_SUPPORTED = {
    "upper_inner": "upper garment",
    "upper_main": "upper garment",
    "upper_body": "upper garment",
    "upper_outer": "outerwear",
    "lower_main": "lower garment",
    "onepiece": "one-piece garment",
}

ANY_ITEM_SUPPORTED = {
    "socks": "socks",
    "shoes": "shoe",
    "bag": "bag",
    "accessory_1": "headwear or primary accessory",
    "accessory_2": "scarf or secondary accessory",
    "accessories": "fashion accessory",
}

ORDER = [
    "upper_inner",
    "upper_main",
    "upper_body",
    "lower_main",
    "onepiece",
    "upper_outer",
    "socks",
    "shoes",
    "bag",
    "accessory_1",
    "accessory_2",
    "accessories",
]


# Scoped to this worker process: stop retrying providers that report terminal
# configuration/credit errors. A service restart permits a fresh health probe.
_PROVIDER_DISABLED: dict[str, str] = {}


def terminal_provider_reason(error: BaseException) -> str | None:
    message = str(error).lower()
    if "config_error" in message or "invalid state" in message:
        return "provider_configuration_error"
    if any(value in message for value in (
        "inference_credits_exhausted",
        "no remaining credits",
        "insufficient credits",
        "zerogpu runs limit",
        "exceeded your zerogpu",
    )):
        return "provider_credits_exhausted"
    return None


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_json(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except Exception:
        return None


def atomic_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)


_CLIENT: Client | None = None
_ANY_ITEM_CLIENTS: dict[str, Client] = {}
_QWEN_EDIT_CLIENT: Client | None = None
QWEN_EDIT_SPACE_ID = os.environ.get(
    "AGENTOS_TRYON_QWEN_EDIT_SPACE_ID",
    "Qwen/Qwen-Image-2.1-workflow",
)
INFERENCE_PROVIDER_ROUTES = []
for _route in os.environ.get(
    "AGENTOS_TRYON_INFERENCE_PROVIDER_ROUTES",
    "fal-ai:Qwen/Qwen-Image-Edit,wavespeed:Qwen/Qwen-Image-Edit-2511",
).split(","):
    _route = _route.strip()
    if not _route or ":" not in _route:
        continue
    _provider, _model = _route.split(":", 1)
    if _provider.strip() and _model.strip():
        INFERENCE_PROVIDER_ROUTES.append((_provider.strip(), _model.strip()))


def client() -> Client:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = Client(
            SPACE_ID,
            download_files=True,
            verbose=False,
            httpx_kwargs={"timeout": 240.0},
        )
    return _CLIENT


def any_item_client(space_id: str) -> Client:
    cached = _ANY_ITEM_CLIENTS.get(space_id)
    if cached is None:
        client_kwargs = {
            "download_files": True,
            "verbose": False,
            "httpx_kwargs": {"timeout": 360.0},
        }
        if HF_TOKEN:
            params = inspect.signature(Client).parameters
            if "token" in params:
                client_kwargs["token"] = HF_TOKEN
            elif "hf_token" in params:
                client_kwargs["hf_token"] = HF_TOKEN
        cached = Client(space_id, **client_kwargs)
        _ANY_ITEM_CLIENTS[space_id] = cached
    return cached


def qwen_edit_client() -> Client:
    global _QWEN_EDIT_CLIENT
    if _QWEN_EDIT_CLIENT is None:
        client_kwargs = {
            "download_files": True,
            "verbose": False,
            "httpx_kwargs": {"timeout": 420.0},
        }
        if HF_TOKEN:
            params = inspect.signature(Client).parameters
            if "token" in params:
                client_kwargs["token"] = HF_TOKEN
            elif "hf_token" in params:
                client_kwargs["hf_token"] = HF_TOKEN
        _QWEN_EDIT_CLIENT = Client(QWEN_EDIT_SPACE_ID, **client_kwargs)
    return _QWEN_EDIT_CLIENT


class _ImageMetaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.image_url: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.image_url or tag.lower() != "meta":
            return
        row = {str(k).lower(): (v or "") for k, v in attrs}
        prop = row.get("property") or row.get("name")
        if prop and prop.lower() in {"og:image", "twitter:image", "twitter:image:src"} and row.get("content"):
            self.image_url = row["content"].strip()


def resolve_input_image_url(url: str) -> str:
    # NET `_color_` URLs are 40x40 color swatches, not garment photos; upgrade to `_400_`.
    if "net.wimg.tw/" in url and "_color_" in url:
        url = url.replace("_color_", "_400_")
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 AgentOS-Mio-TryOn/1.5",
            "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        content_type = (resp.headers.get("Content-Type") or "").lower()
        final_url = resp.geturl()
        if "image" in content_type:
            return final_url
        if "html" not in content_type:
            raise RuntimeError(f"input URL is neither image nor HTML: {content_type}")
        body = resp.read(2_000_000).decode(resp.headers.get_content_charset() or "utf-8", "replace")

    parser = _ImageMetaParser()
    parser.feed(body)
    if not parser.image_url:
        raise RuntimeError("product page has no og:image/twitter:image")
    return urllib.parse.urljoin(final_url, parser.image_url)


def download_input(url: str, suffix: str) -> Path:
    image_url = resolve_input_image_url(url)
    req = urllib.request.Request(image_url, headers={"User-Agent": "AgentOS-Mio-TryOn/1.5"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        content_type = (resp.headers.get("Content-Type") or "").lower()
        if "image" not in content_type:
            raise RuntimeError(f"resolved input is not image content: {content_type}")
        data = resp.read()
    if len(data) < 1000:
        raise RuntimeError("input image is unexpectedly small")
    fd, name = tempfile.mkstemp(prefix="mio-vton-", suffix=suffix)
    os.close(fd)
    path = Path(name)
    path.write_bytes(data)
    return path


def output_path(result: Any) -> Path:
    candidate: Any = result
    if isinstance(candidate, (list, tuple)) and candidate:
        candidate = candidate[0]
    if isinstance(candidate, dict):
        candidate = candidate.get("path") or candidate.get("url")
    if not isinstance(candidate, str) or not candidate:
        raise RuntimeError(f"try-on provider returned no output path: {result!r}")
    path = Path(candidate)
    if not path.exists() or path.stat().st_size < 1000:
        raise RuntimeError(f"try-on provider output missing or too small: {candidate}")
    return path


GEMINI_FREE_KEY_NAMES = (
    "GEMINI_API_KEY",
    "GEMINI_API_KEY_1",
    "GEMINI_API_KEY_2",
    "GEMINI_API_KEY_3",
)
GEMINI_PAID_KEY_NAMES = ("GEMINI_API_PAID_KEY",)
GEMINI_KEY_COOLDOWN_SECONDS = int(os.environ.get("AGENTOS_TRYON_KEY_COOLDOWN_SECONDS", "600"))
NANO_BANANA_BATCH_SIZE = max(1, int(os.environ.get("AGENTOS_TRYON_BATCH_SIZE", "3")))
_GEMINI_KEY_COOLDOWN_UNTIL: dict[str, float] = {}


def _is_key_in_cooldown(key_name: str, now: float | None = None) -> bool:
    until = _GEMINI_KEY_COOLDOWN_UNTIL.get(key_name)
    if until is None:
        return False
    cur = time.monotonic() if now is None else now
    if cur >= until:
        _GEMINI_KEY_COOLDOWN_UNTIL.pop(key_name, None)
        return False
    return True


def _mark_key_cooldown(key_name: str, seconds: int | None = None) -> None:
    ttl = GEMINI_KEY_COOLDOWN_SECONDS if seconds is None else seconds
    if ttl > 0:
        _GEMINI_KEY_COOLDOWN_UNTIL[key_name] = time.monotonic() + ttl


def _is_quota_or_rate_limit_error(exc: BaseException) -> bool:
    code = getattr(exc, "code", None)
    if code == 429:
        return True
    msg = str(exc).lower()
    return "429" in msg or "too many requests" in msg or "quota" in msg


def _lookup_env_secret(key_name: str) -> str:
    val = (os.environ.get(key_name) or "").strip()
    if val:
        return val
    if _env_store_get is not None:
        try:
            stored = (_env_store_get(key_name) or "").strip()
            if stored:
                return stored
        except Exception:
            pass
    return ""


def resolve_gemini_api_key_chain() -> list[tuple[str, str]]:
    """Return ordered (key_name, key_value) pairs: free-tier keys first, paid key last."""
    chain: list[tuple[str, str]] = []
    seen_values: set[str] = set()
    for key_name in (*GEMINI_FREE_KEY_NAMES, *GEMINI_PAID_KEY_NAMES):
        val = _lookup_env_secret(key_name)
        if val and val not in seen_values:
            seen_values.add(val)
            chain.append((key_name, val))
    return chain


def resolve_gemini_api_key() -> str | None:
    chain = resolve_gemini_api_key_chain()
    return chain[0][1] if chain else None


def _load_image_b64(
    source: str,
    default_suffix: str,
    crop_layer: str | None = None,
) -> tuple[str, str, list[Path]]:
    temp_paths: list[Path] = []
    if source.startswith(("http://", "https://")):
        local_path = download_input(source, default_suffix)
        temp_paths.append(local_path)
    else:
        local_path = Path(source)
        if not local_path.exists():
            raise RuntimeError(f"image input missing: {source}")

    with Image.open(local_path) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        # For full-body portrait model photos, crop to the target garment region so
        # non-target items (e.g. a pants photo's short-sleeve T-shirt) cannot leak.
        if crop_layer and h >= int(w * 1.15):
            if crop_layer in {"upper_inner", "upper_main", "upper_outer"}:
                rgb = rgb.crop((0, 0, w, int(h * 0.60)))
            elif crop_layer == "lower_main":
                rgb = rgb.crop((0, int(h * 0.35), w, h))
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=92)
        encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return "image/jpeg", encoded, temp_paths


def nano_banana_try_on_batch(
    person_source: str,
    items: list[tuple[str, str, str]],
) -> tuple[str, str]:
    """Apply 1..N (layer, garment_url, description) items in a single Nano Banana 3 call."""
    if not items:
        raise RuntimeError("nano_banana_try_on_batch requires at least one item")
    key_chain = resolve_gemini_api_key_chain()
    if not key_chain:
        single = resolve_gemini_api_key()
        if single:
            key_chain = [("GEMINI_API_KEY", single)]
    if not key_chain:
        raise RuntimeError("GEMINI_API_KEY not configured for nano-banana-3")

    temp_inputs: list[Path] = []
    try:
        person_mime, person_b64, p_temps = _load_image_b64(person_source, ".webp")
        temp_inputs.extend(p_temps)

        parts: list[dict[str, Any]] = []
        item_lines: list[str] = []
        garment_parts: list[dict[str, Any]] = []
        layer_isolation_rules = {
            "upper_inner": "Extract ONLY the inner upper-body top (exact color, sleeve length, neckline, fabric); strictly IGNORE any pants, skirts, shoes, hats, or accessories in this reference image.",
            "upper_main": "Extract ONLY the main upper-body top/shirt (exact color, sleeve length—such as long sleeves vs short sleeves—neckline, ribbed/fabric texture); strictly IGNORE any pants, skirts, shoes, hats, or accessories in this reference image. Completely replace the base top from Image 1.",
            "upper_outer": "Extract ONLY the outer jacket/coat/cardigan; strictly IGNORE any inner tops, pants, skirts, or shoes in this reference image.",
            "lower_main": "Extract ONLY the lower-body trousers/pants/skirt (exact waist/tie detail, silhouette, color, length); strictly IGNORE the top/T-shirt, shoes, or bags worn by the model in this reference image.",
            "onepiece": "Extract ONLY the one-piece dress/jumpsuit; strictly IGNORE shoes, bags, or accessories in this reference image.",
            "shoes": "Extract ONLY the footwear/shoes and put them on BOTH feet of the person in Image 1; strictly IGNORE any clothing in this reference image.",
            "socks": "Extract ONLY the socks and wear them naturally on BOTH ankles/feet (visible above the shoes if applicable); strictly IGNORE any other items in this reference image.",
            "bag": "Extract ONLY the bag/handbag and wear or carry it naturally using one of the person's TWO real arms (either draped over a shoulder/forearm OR naturally adjusting one arm's pose to hold it)—NEVER add a third arm or extra hand; strictly IGNORE any clothing in this reference image.",
            "accessory_1": "Extract ONLY this primary accessory (e.g. cap/hat/headwear) and wear it naturally on the person in Image 1 without distorting face identity or hair; strictly IGNORE any other items.",
            "accessory_2": "Extract ONLY this secondary accessory (e.g. scarf/neckwear/belt) and drape or wear it naturally on the person in Image 1; strictly IGNORE any other items.",
            "accessories": "Extract ONLY this fashion accessory and wear it naturally on the person in Image 1; strictly IGNORE any other items.",
        }
        for idx, (layer, garment_url, description) in enumerate(items, start=2):
            g_mime, g_b64, g_temps = _load_image_b64(garment_url, ".jpg", crop_layer=layer)
            temp_inputs.extend(g_temps)
            rule = layer_isolation_rules.get(
                layer,
                f"Extract ONLY the {layer} item; ignore all other garments worn by the model in this reference image.",
            )
            item_lines.append(f"- Image {idx} [{layer}] ({description}): {rule}")
            garment_parts.append({"inlineData": {"mimeType": g_mime, "data": g_b64}})

        prompt = (
            "Perform a precise multi-item virtual try-on. "
            "Keep the exact person from Image 1—preserving face identity, hair, "
            "body proportions, pose, lighting, and clean studio background—and naturally "
            "dress or equip them with ALL of the following target items simultaneously with realistic "
            "fabric draping and fit, full body head-to-toe visible.\n"
            "CRITICAL RULE: Each reference image may show a full-body model wearing multiple garments. "
            "For EVERY reference image below, you MUST extract ONLY its designated layer and STRICTLY IGNORE "
            "all other garments worn by the reference model (for example, NEVER copy the T-shirt/top from a lower_main pants photo, "
            "and NEVER copy the pants from an upper_main top photo). "
            "STRICT ANATOMY RULE: The person MUST have EXACTLY TWO arms and TWO hands—NEVER generate a third arm, extra hand, or extra limb. "
            "You may naturally adjust one arm's pose to hold or carry a bag/accessory if needed, or drape it over a shoulder/forearm, as long as the person has strictly two arms total. "
            "Every listed layer MUST be visibly applied:\n"
            + "\n".join(item_lines)
        )
        parts.append({"text": prompt})
        parts.append({"inlineData": {"mimeType": person_mime, "data": person_b64}})
        parts.extend(garment_parts)

        payload_bytes = json.dumps(
            {
                "contents": [{"role": "user", "parts": parts}],
                "generationConfig": {"responseModalities": ["IMAGE"]},
            }
        ).encode("utf-8")
        url = f"{NANO_BANANA_ENDPOINT_BASE}/models/{NANO_BANANA_MODEL}:generateContent"

        active_chain = [(k, v) for k, v in key_chain if not _is_key_in_cooldown(k)]
        if not active_chain:
            active_chain = key_chain

        last_exc: Exception | None = None
        for key_name, api_key in active_chain:
            req = urllib.request.Request(
                url,
                data=payload_bytes,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": api_key,
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                for candidate in body.get("candidates") or []:
                    cand_parts = (candidate.get("content") or {}).get("parts") or []
                    for part in cand_parts:
                        inline = part.get("inlineData") or part.get("inline_data")
                        if isinstance(inline, dict) and inline.get("data"):
                            raw_bytes = base64.b64decode(inline["data"])
                            fd, out_name = tempfile.mkstemp(prefix="mio-nb3-tryon-", suffix=".png")
                            os.close(fd)
                            out_path = Path(out_name)
                            out_path.write_bytes(raw_bytes)
                            return str(out_path), f"{NANO_BANANA_MODEL}:{key_name}"
                last_exc = RuntimeError(f"nano-banana-3 ({key_name}) response did not contain image data")
            except Exception as exc:
                if key_name in GEMINI_FREE_KEY_NAMES and _is_quota_or_rate_limit_error(exc):
                    _mark_key_cooldown(key_name)
                last_exc = exc
                continue
        raise last_exc or RuntimeError("nano-banana-3 failed across all configured keys")
    finally:
        for path in temp_inputs:
            try:
                path.unlink()
            except FileNotFoundError:
                pass


def nano_banana_try_on(
    person_source: str,
    garment_url: str,
    layer: str,
    description: str,
) -> tuple[str, str]:
    return nano_banana_try_on_batch(person_source, [(layer, garment_url, description)])


def idm_try_on(person_source: str, garment_url: str, description: str, seed: int) -> str:
    temp_inputs: list[Path] = []
    try:
        if person_source.startswith(("http://", "https://")):
            person_path = download_input(person_source, ".webp")
            temp_inputs.append(person_path)
        else:
            person_path = Path(person_source)
            if not person_path.exists():
                raise RuntimeError(f"person input missing: {person_source}")

        garment_path = download_input(garment_url, ".jpg")
        temp_inputs.append(garment_path)

        result = client().predict(
            {
                "background": handle_file(str(person_path)),
                "layers": [],
                "composite": None,
            },
            handle_file(str(garment_path)),
            description,
            True,
            False,
            20,
            int(seed),
            api_name="/tryon",
        )
        return str(output_path(result))
    finally:
        for path in temp_inputs:
            try:
                path.unlink()
            except FileNotFoundError:
                pass


def build_reference_board(person_path: Path, object_path: Path) -> Path:
    person = Image.open(person_path).convert("RGB")
    product = Image.open(object_path).convert("RGB")

    board_w, board_h = 1536, 1536
    person_box = (80, 80, 1000, 1456)
    product_box = (1060, 420, 1496, 1116)

    board = Image.new("RGB", (board_w, board_h), "white")
    person_fit = ImageOps.contain(
        person,
        (person_box[2] - person_box[0], person_box[3] - person_box[1]),
        method=Image.Resampling.LANCZOS,
    )
    product_fit = ImageOps.contain(
        product,
        (product_box[2] - product_box[0], product_box[3] - product_box[1]),
        method=Image.Resampling.LANCZOS,
    )

    person_xy = (
        person_box[0] + (person_box[2] - person_box[0] - person_fit.width) // 2,
        person_box[1] + (person_box[3] - person_box[1] - person_fit.height) // 2,
    )
    product_xy = (
        product_box[0] + (product_box[2] - product_box[0] - product_fit.width) // 2,
        product_box[1] + (product_box[3] - product_box[1] - product_fit.height) // 2,
    )
    board.paste(person_fit, person_xy)
    board.paste(product_fit, product_xy)

    fd, name = tempfile.mkstemp(prefix="mio-reference-board-", suffix=".jpg")
    os.close(fd)
    path = Path(name)
    board.save(path, format="JPEG", quality=95)
    return path


def inference_provider_reference_try_on(
    person_source: str,
    object_url: str,
    object_class: str,
    seed: int,
) -> tuple[str, str]:
    if not HF_TOKEN:
        raise RuntimeError("HF_TOKEN not configured for Inference Providers")
    if InferenceClient is None:
        raise RuntimeError("huggingface_hub InferenceClient is unavailable")
    if not INFERENCE_PROVIDER_ROUTES:
        raise RuntimeError("no Inference Provider routes configured")

    temp_inputs: list[Path] = []
    errors: list[str] = []
    try:
        if person_source.startswith(("http://", "https://")):
            person_path = download_input(person_source, ".webp")
            temp_inputs.append(person_path)
        else:
            person_path = Path(person_source)
            if not person_path.exists():
                raise RuntimeError(f"person input missing: {person_source}")

        if object_url.startswith(("http://", "https://")):
            object_path = download_input(object_url, ".jpg")
            temp_inputs.append(object_path)
        else:
            object_path = Path(object_url)
            if not object_path.exists():
                raise RuntimeError(f"object input missing: {object_url}")

        board_path = build_reference_board(person_path, object_path)
        temp_inputs.append(board_path)

        target = "shoes" if object_class == "shoe" else object_class
        instruction = (
            "The large full-body person on the left is the canonical subject. "
            "The product on the right is a reference item only and must disappear as a separate object. "
            f"Create one final photorealistic full-body image of the left person naturally wearing the exact {target} "
            "from the right reference. Preserve the person's face, identity, hair, body proportions, pose, all other "
            "clothing, hands, background, framing, and lighting. Change only the requested wearable item. Preserve the "
            "product's exact color, silhouette, material, and design. Remove the reference-board layout and output only "
            "one full-body person."
        )
        board_bytes = board_path.read_bytes()

        for provider, model in INFERENCE_PROVIDER_ROUTES:
            provider_key = f"inference:{provider}:{model}"
            if provider_key in _PROVIDER_DISABLED:
                errors.append(f"{provider}:{model}=DISABLED:{_PROVIDER_DISABLED[provider_key]}")
                continue
            try:
                client = InferenceClient(
                    provider=provider,
                    api_key=HF_TOKEN,
                    timeout=420,
                )
                result = client.image_to_image(
                    board_bytes,
                    prompt=instruction,
                    model=model,
                )
                fd, name = tempfile.mkstemp(prefix="mio-hf-provider-", suffix=".webp")
                os.close(fd)
                output = Path(name)
                if isinstance(result, Image.Image):
                    image = result.convert("RGB")
                elif isinstance(result, (bytes, bytearray)):
                    image = Image.open(io.BytesIO(bytes(result))).convert("RGB")
                else:
                    raise RuntimeError(f"unexpected image_to_image result: {type(result).__name__}")
                image.save(output, format="WEBP", quality=95, method=6)
                if output.stat().st_size < 1000:
                    output.unlink(missing_ok=True)
                    raise RuntimeError("Inference Provider output is unexpectedly small")
                return str(output), f"{provider}:{model}"
            except Exception as exc:
                reason = terminal_provider_reason(exc)
                if reason:
                    _PROVIDER_DISABLED[provider_key] = reason
                errors.append(f"{provider}:{model}={type(exc).__name__}:{exc}"[:700])

        raise RuntimeError("Inference Providers failed: " + " | ".join(errors))
    finally:
        for path in temp_inputs:
            try:
                path.unlink()
            except FileNotFoundError:
                pass


def qwen_reference_try_on(
    person_source: str,
    object_url: str,
    object_class: str,
    seed: int,
) -> tuple[str, str]:
    temp_inputs: list[Path] = []
    global _QWEN_EDIT_CLIENT
    try:
        if person_source.startswith(("http://", "https://")):
            person_path = download_input(person_source, ".webp")
            temp_inputs.append(person_path)
        else:
            person_path = Path(person_source)
            if not person_path.exists():
                raise RuntimeError(f"person input missing: {person_source}")

        if object_url.startswith(("http://", "https://")):
            object_path = download_input(object_url, ".jpg")
            temp_inputs.append(object_path)
        else:
            object_path = Path(object_url)
            if not object_path.exists():
                raise RuntimeError(f"object input missing: {object_url}")

        board_path = build_reference_board(person_path, object_path)
        temp_inputs.append(board_path)

        target = "shoes" if object_class == "shoe" else object_class
        instruction = (
            "The large full-body person on the left is the canonical subject. "
            "The isolated product on the right is a reference item only and must not remain as a separate object. "
            f"Create one final full-body image of the left person naturally wearing the exact {target} from the right reference. "
            "Preserve the person's face, identity, hair, body proportions, pose, all other clothing, hands, background style, "
            "framing, and lighting. Change only the requested wearable item. Preserve the product's exact color, shape, material, "
            "and design. Remove the reference-board layout and the separate product. Output only one photorealistic full-body person."
        )

        result = qwen_edit_client().predict(
            handle_file(str(board_path)),
            instruction,
            api_name="/rewritten_instruction",
        )
        if not isinstance(result, (list, tuple)) or len(result) < 2:
            raise RuntimeError(f"Qwen workflow returned unexpected result: {result!r}")
        edited = result[1]
        return str(output_path(edited)), QWEN_EDIT_SPACE_ID
    except Exception:
        _QWEN_EDIT_CLIENT = None
        raise
    finally:
        for path in temp_inputs:
            try:
                path.unlink()
            except FileNotFoundError:
                pass

def omni_try_on(
    person_source: str,
    object_url: str,
    object_class: str,
    seed: int,
) -> tuple[str, str]:
    temp_inputs: list[Path] = []
    errors: list[str] = []
    try:
        if person_source.startswith(("http://", "https://")):
            person_path = download_input(person_source, ".webp")
            temp_inputs.append(person_path)
        else:
            person_path = Path(person_source)
            if not person_path.exists():
                raise RuntimeError(f"person input missing: {person_source}")

        object_path = download_input(object_url, ".jpg")
        temp_inputs.append(object_path)

        for space_id in ANY_ITEM_SPACE_IDS:
            if space_id in _PROVIDER_DISABLED:
                errors.append(f"{space_id}=DISABLED:{_PROVIDER_DISABLED[space_id]}")
                continue
            for attempt in range(1, 4):
                try:
                    result = any_item_client(space_id).predict(
                        handle_file(str(person_path)),
                        handle_file(str(object_path)),
                        object_class,
                        20,
                        30,
                        int(seed),
                        api_name="/generate",
                    )
                    return str(output_path(result)), space_id
                except Exception as exc:
                    message = f"{type(exc).__name__}:{exc}"
                    reason = terminal_provider_reason(exc)
                    if reason:
                        _PROVIDER_DISABLED[space_id] = reason
                    transient = not reason and any(
                        marker in message.lower()
                        for marker in (
                            "502 bad gateway",
                            "503 service unavailable",
                            "504 gateway timeout",
                            "connection reset",
                            "temporarily unavailable",
                        )
                    )
                    errors.append(
                        f"{space_id}[attempt={attempt}]={message}"[:500]
                    )
                    _ANY_ITEM_CLIENTS.pop(space_id, None)
                    if not transient or attempt >= 3:
                        break
                    time.sleep(4 * attempt)

        try:
            return qwen_reference_try_on(
                str(person_path),
                str(object_path),
                object_class,
                int(seed),
            )
        except Exception as exc:
            errors.append(f"{QWEN_EDIT_SPACE_ID}={type(exc).__name__}:{exc}"[:700])

        try:
            return inference_provider_reference_try_on(
                str(person_path),
                str(object_path),
                object_class,
                int(seed),
            )
        except Exception as exc:
            errors.append(f"inference-providers={type(exc).__name__}:{exc}"[:1200])

        detail = " | ".join(errors)
        quota_exhausted = (
            "provider_credits_exhausted" in detail
            or "inference_credits_exhausted" in detail.lower()
            or "no remaining credits" in detail.lower()
            or "zerogpu runs limit" in detail.lower()
            or "exceeded your zerogpu" in detail.lower()
        )
        code = "any_item_provider_quota_exhausted" if quota_exhausted else "any_item_provider_failed"
        auth_hint = " (HF_TOKEN not configured)" if quota_exhausted and not HF_TOKEN else ""
        raise RuntimeError(f"{code}{auth_hint}: {detail}")
    finally:
        for path in temp_inputs:
            try:
                path.unlink()
            except FileNotFoundError:
                pass


def copy_output(source: str, target: Path) -> None:
    path = Path(source)
    if not path.exists() or path.stat().st_size < 1000:
        raise RuntimeError("provider output image is missing or unexpectedly small")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    shutil.copyfile(path, tmp)
    os.chmod(tmp, 0o600)
    tmp.replace(target)


def current_outfit_path(character_id: str) -> Path:
    return CURRENT_DIR / f"{character_id}.json"


def update_current(job: dict[str, Any]) -> None:
    path = current_outfit_path(str(job["characterId"]))
    current = read_json(path)
    if not current or current.get("tryOn", {}).get("jobId") != job.get("jobId"):
        return
    current["updatedAt"] = utc_now()
    current["tryOn"] = {
        "jobId": job["jobId"],
        "status": job["status"],
        "asset": job["output"].get("asset"),
        "previewAsset": job["output"].get("previewAsset"),
        "view": job.get("view", "front"),
    }
    atomic_write(path, current)


def public_asset_path(job_id: str) -> str:
    return f"/dashboard/api/wardrobe/tryon/assets/{job_id}"


def outfit_cache_key(job: dict[str, Any], rendered_layers: list[str]) -> str:
    selected = job.get("input", {}).get("selectedLayers", {})
    uses_any_item = any(layer in ANY_ITEM_SUPPORTED for layer in rendered_layers)
    signature = {
        "schema": "agentos.tryon-cache/v1",
        "characterId": job.get("characterId"),
        "characterVersion": job.get("characterVersion"),
        "view": job.get("view", "front"),
        "pose": job.get("pose", "neutral_standing"),
        "renderer": "idm-vton+inference-provider-fallback/v5" if uses_any_item else "idm-vton-gradio-client/v1",
        "layers": [
            {
                "layer": layer,
                "garmentId": (selected.get(layer) or {}).get("garmentId"),
            }
            for layer in rendered_layers
        ],
    }
    raw = json.dumps(signature, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def cache_path(key: str) -> Path:
    return CACHE_DIR / f"{key}.webp"


def cached_render(job: dict[str, Any], rendered_layers: list[str]) -> tuple[str, Path] | None:
    key = outfit_cache_key(job, rendered_layers)
    cached = cache_path(key)
    if not cached.exists() or cached.stat().st_size < 1000:
        return None
    # A generated image is NOT a verified garment application. Do not let
    # historical unreviewed candidates become a trusted input to later layers.
    sidecar = cached.with_suffix(".json")
    receipt = read_json(sidecar) if sidecar.exists() else None
    if not isinstance(receipt, dict) or receipt.get("qualityAccepted") is not True:
        return None
    return key, cached


def longest_cached_prefix(
    job: dict[str, Any],
    target_layers: list[str],
) -> tuple[list[str], str | None, Path | None]:
    for end in range(len(target_layers) - 1, 0, -1):
        prefix = target_layers[:end]
        hit = cached_render(job, prefix)
        if hit is not None:
            key, cached = hit
            return prefix, key, cached
    return [], None, None


def largest_cached_subset(
    job: dict[str, Any],
    target_layers: list[str],
) -> tuple[list[str], str | None, Path | None]:
    """Find the largest quality-accepted cached subset of target_layers (e.g. {1,2,7} for {1,2,5,7})."""
    if len(target_layers) <= 1:
        return [], None, None
    # Prefer contiguous prefix first when tied in size.
    for size in range(len(target_layers) - 1, 0, -1):
        prefix = target_layers[:size]
        hit = cached_render(job, prefix)
        if hit is not None:
            key, cached = hit
            return prefix, key, cached
        for combo in itertools.combinations(target_layers, size):
            subset = list(combo)
            if subset == prefix:
                continue
            hit = cached_render(job, subset)
            if hit is not None:
                key, cached = hit
                return subset, key, cached
    return [], None, None


def restore_cached_render(job: dict[str, Any], rendered_layers: list[str], target: Path) -> bool:
    hit = cached_render(job, rendered_layers)
    if hit is None:
        return False
    key, cached = hit
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cached, target)
    os.chmod(target, 0o600)
    job["output"] = {
        "asset": public_asset_path(job["jobId"]),
        "previewAsset": public_asset_path(job["jobId"]),
        "width": None,
        "height": None,
        "provider": "real-render-cache",
        "cacheKey": key,
        "renderedLayers": rendered_layers,
        "pendingLayers": [],
        "quality": {
            "accepted": True,
            "checkedAt": (read_json(cached.with_suffix(".json")) or {}).get("reviewedAt"),
            "checks": [{"code": "approved_render_cache", "passed": True}],
        },
    }
    return True


def persist_render_cache(job: dict[str, Any], rendered_layers: list[str], source: Path) -> str:
    key = outfit_cache_key(job, rendered_layers)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cached = cache_path(key)
    if not cached.exists():
        tmp = cached.with_suffix(".webp.tmp")
        shutil.copyfile(source, tmp)
        os.chmod(tmp, 0o600)
        tmp.replace(cached)
    return key


def process_job(path: Path, job: dict[str, Any]) -> None:
    job["status"] = "rendering"
    job["startedAt"] = utc_now()
    job["error"] = None
    atomic_write(path, job)
    update_current(job)

    selected = job.get("input", {}).get("selectedLayers", {})
    if not isinstance(selected, dict):
        raise RuntimeError("selectedLayers missing")

    target_layers = [
        layer
        for layer in ORDER
        if layer in selected and (layer in CLOTHING_SUPPORTED or layer in ANY_ITEM_SUPPORTED)
    ]
    if not target_layers:
        raise RuntimeError("No renderable wardrobe layers selected yet")

    target = ASSET_DIR / f"{job['jobId']}.webp"
    if restore_cached_render(job, target_layers, target):
        job["status"] = "ready"
        job["completedAt"] = utc_now()
        job["failedAt"] = None
        atomic_write(path, job)
        update_current(job)
        return

    # Each successful pass uses the previous output as the next person image.
    # If an earlier outfit is an exact prefix of this new one, reuse its real
    # cached render and only compute the newly added layers. This is especially
    # important for quota-bound any-item providers such as shoes and bags.
    person_url = BASE_BODY_URL
    requested_body = job.get("input", {}).get("baseBodyAsset")
    if isinstance(requested_body, str) and requested_body.strip():
        candidate_body = Path(requested_body.strip())
        user_subjects_root = (DATA_ROOT / "projects" / "dressup-simulator" / "user_subjects").resolve()
        try:
            resolved_body = candidate_body.resolve()
            if resolved_body.is_relative_to(user_subjects_root) and resolved_body.is_file():
                person_url = str(resolved_body)
        except Exception:
            pass
    seed_base = abs(hash(job["jobId"])) % 100000
    provider_outputs: list[dict[str, Any]] = []
    rendered_layers: list[str] = []
    pending_layers: list[str] = []
    warnings: list[dict[str, str]] = []

    prefix_layers, prefix_cache_key, prefix_cache_path = largest_cached_subset(job, target_layers)
    if prefix_cache_path is not None:
        person_url = str(prefix_cache_path)
        rendered_layers.extend(prefix_layers)
        provider_outputs.append(
            {
                "layer": "+".join(prefix_layers),
                "provider": "real-render-cache-subset",
                "providerSpace": "local-cache",
                "output": str(prefix_cache_path),
            }
        )

    remaining_layers = [layer for layer in target_layers if layer not in prefix_layers]
    start_index = len(prefix_layers)
    batch_handled = False
    if (
        len(remaining_layers) > 1
        and TRYON_PROVIDER_MODE != "legacy"
        and (TRYON_PROVIDER_MODE == "nano-banana-3" or resolve_gemini_api_key())
    ):
        batchable: list[tuple[str, str, str]] = []
        valid_remaining: list[str] = []
        for layer in remaining_layers:
            item = selected[layer]
            source_url = item.get("sourceImageUrl") if isinstance(item, dict) else None
            if not isinstance(source_url, str) or not source_url.startswith(("http://", "https://")):
                pending_layers.append(layer)
                warnings.append({"layer": layer, "code": "missing_source_image"})
                continue
            try:
                resolved_url = resolve_input_image_url(source_url)
            except Exception as url_exc:
                pending_layers.append(layer)
                warnings.append(
                    {
                        "layer": layer,
                        "code": "invalid_source_image",
                        "message": f"{type(url_exc).__name__}: {url_exc}"[:700],
                    }
                )
                continue
            garment_name = str(item.get("name") or "garment") if isinstance(item, dict) else "garment"
            layer_label = CLOTHING_SUPPORTED.get(layer) or ANY_ITEM_SUPPORTED.get(layer) or layer
            batchable.append((layer, resolved_url, f"{garment_name}; {layer_label}"))
            valid_remaining.append(layer)

        remaining_layers = valid_remaining
        if batchable:
            try:
                for chunk_start in range(0, len(batchable), NANO_BANANA_BATCH_SIZE):
                    chunk = batchable[chunk_start : chunk_start + NANO_BANANA_BATCH_SIZE]
                    person_url, provider_space = nano_banana_try_on_batch(person_url, chunk)
                    chunk_layers = [c[0] for c in chunk]
                    rendered_layers.extend(chunk_layers)
                    provider_outputs.append(
                        {
                            "layer": "+".join(chunk_layers),
                            "provider": "nano-banana-3-gemini-api-batch",
                            "providerSpace": provider_space,
                            "output": person_url,
                        }
                    )
                batch_handled = True
            except Exception as batch_exc:
                if TRYON_PROVIDER_MODE == "nano-banana-3":
                    raise
                warnings.append(
                    {
                        "layer": "+".join(c[0] for c in batchable),
                        "code": "nano_banana_batch_fallback",
                        "message": f"{type(batch_exc).__name__}: {batch_exc}"[:700],
                    }
                )

    for index, layer in enumerate([] if batch_handled else remaining_layers, start=start_index):
        item = selected[layer]
        source_url = item.get("sourceImageUrl") if isinstance(item, dict) else None
        if not isinstance(source_url, str) or not source_url.startswith(("http://", "https://")):
            pending_layers.append(layer)
            warnings.append({"layer": layer, "code": "missing_source_image"})
            continue

        try:
            garment_name = str(item.get("name") or "garment") if isinstance(item, dict) else "garment"
            layer_label = CLOTHING_SUPPORTED.get(layer) or ANY_ITEM_SUPPORTED.get(layer) or layer
            description = f"{garment_name}; {layer_label}"

            rendered_via_nb3 = False
            if TRYON_PROVIDER_MODE != "legacy" and (
                TRYON_PROVIDER_MODE == "nano-banana-3" or resolve_gemini_api_key()
            ):
                try:
                    person_url, provider_space = nano_banana_try_on(
                        person_url,
                        source_url,
                        layer,
                        description,
                    )
                    provider = "nano-banana-3-gemini-api"
                    rendered_via_nb3 = True
                except Exception as nb3_exc:
                    if TRYON_PROVIDER_MODE == "nano-banana-3":
                        raise
                    warnings.append(
                        {
                            "layer": layer,
                            "code": "nano_banana_fallback",
                            "message": f"{type(nb3_exc).__name__}: {nb3_exc}"[:700],
                        }
                    )

            if not rendered_via_nb3:
                if layer in CLOTHING_SUPPORTED:
                    try:
                        person_url = idm_try_on(person_url, source_url, description, seed_base + index)
                        provider = "idm-vton-gradio-client"
                        provider_space = SPACE_ID
                    except Exception as primary_exc:
                        person_url, provider_space = inference_provider_reference_try_on(
                            person_url,
                            source_url,
                            CLOTHING_SUPPORTED[layer],
                            seed_base + index,
                        )
                        provider = "hf-inference-provider-reference-edit"
                        warnings.append(
                            {
                                "layer": layer,
                                "code": "specialized_renderer_fallback",
                                "message": f"{type(primary_exc).__name__}: {primary_exc}"[:700],
                            }
                        )
                else:
                    person_url, provider_space = omni_try_on(
                        person_url,
                        source_url,
                        ANY_ITEM_SUPPORTED[layer],
                        seed_base + index,
                    )
                    provider = (
                        "qwen-image-2.1-reference-edit"
                        if provider_space == QWEN_EDIT_SPACE_ID
                        else "omnitry-gradio-client"
                    )

            rendered_layers.append(layer)
            provider_outputs.append(
                {
                    "layer": layer,
                    "provider": provider,
                    "providerSpace": provider_space,
                    "output": person_url,
                }
            )
        except Exception as exc:
            pending_layers.append(layer)
            error_message = f"{type(exc).__name__}: {exc}"
            if len(error_message) > 900:
                error_message = error_message[:300] + " ... [tail] ... " + error_message[-580:]
            warnings.append(
                {
                    "layer": layer,
                    "code": "layer_renderer_failed",
                    "message": error_message,
                }
            )

    if not rendered_layers:
        detail = "; ".join(
            f"{row.get('layer')}:{row.get('message') or row.get('code')}"
            for row in warnings
        )
        failure = f"No selected layer could be rendered: {detail}"
        if len(failure) > 1600:
            failure = failure[:500] + " ... [tail] ... " + failure[-1080:]
        raise RuntimeError(failure)

    copy_output(person_url, target)
    cache_key = None
    if not pending_layers:
        cache_key = persist_render_cache(job, target_layers, target)

    job["status"] = "ready"
    job["completedAt"] = utc_now()
    job["failedAt"] = None
    only_prefix_reused = bool(prefix_layers) and rendered_layers == prefix_layers
    job["output"] = {
        "asset": public_asset_path(job["jobId"]),
        "previewAsset": public_asset_path(job["jobId"]),
        "width": None,
        "height": None,
        "provider": "real-render-cache-prefix" if only_prefix_reused else "hybrid-vton",
        "providerOutputs": provider_outputs,
        "renderedLayers": rendered_layers,
        "pendingLayers": pending_layers,
        "warnings": warnings,
        "cacheKey": cache_key,
        "prefixCacheKey": prefix_cache_key,
    }
    _settle_job_billing(job)
    atomic_write(path, job)
    update_current(job)
    report_tryon_anomaly_to_github(job)


def _settle_job_billing(job: dict[str, Any]) -> None:
    if not isinstance(job.get("billing"), dict) or not job["billing"].get("reservationId"):
        return
    try:
        from agent_core.fitting_room_service import FittingRoomService
        FittingRoomService(data_root=DATA_ROOT).settle_tryon_job(job)
    except Exception:
        pass


def _should_report_tryon_anomaly(job: dict[str, Any]) -> bool:
    if job.get("status") == "failed":
        return True
    output = job.get("output") if isinstance(job.get("output"), dict) else {}
    if output.get("pendingLayers"):
        return True
    warnings = output.get("warnings") if isinstance(output.get("warnings"), list) else []
    reportable_codes = {
        "invalid_source_image",
        "missing_source_image",
        "layer_renderer_failed",
        "nano_banana_batch_fallback",
    }
    return any(isinstance(w, dict) and w.get("code") in reportable_codes for w in warnings)


def report_tryon_anomaly_to_github(job: dict[str, Any]) -> dict[str, Any] | None:
    """自動將試穿異常（缺層、壞圖連結、渲染失敗）登記或更新至追蹤 GitHub Issue（不阻斷主流程）。"""
    if os.environ.get("AGENTOS_TRYON_AUTO_ISSUE", "1").strip() == "0":
        return None
    if not _should_report_tryon_anomaly(job):
        return None

    job_id = str(job.get("jobId") or "").strip()
    if not job_id:
        return None

    state_file = DATA_ROOT / "projects" / "dressup-simulator" / "render_jobs" / "anomaly_issue_reported.json"
    reported: dict[str, Any] = read_json(state_file) or {}
    reported_jobs = reported.get("reportedJobIds") if isinstance(reported.get("reportedJobIds"), list) else []
    if job_id in reported_jobs:
        return {"skipped": "already_reported", "jobId": job_id}

    repo = os.environ.get("AGENTOS_TRYON_ISSUE_REPO", "alston-personal/agentmanager").strip()
    issue_number = os.environ.get("AGENTOS_TRYON_ISSUE_NUMBER", "2497").strip()
    output = job.get("output") if isinstance(job.get("output"), dict) else {}
    warnings = output.get("warnings") if isinstance(output.get("warnings"), list) else []
    warning_lines = [
        f"- `{w.get('layer')}` / `{w.get('code')}`: {str(w.get('message') or '')[:300]}"
        for w in warnings[:8]
        if isinstance(w, dict)
    ]
    error_obj = job.get("error") if isinstance(job.get("error"), dict) else None
    body_lines = [
        f"### 自動回報：澪試穿生成異常 (`{job_id}`)",
        f"- **時間 (UTC)**：`{utc_now()}`",
        f"- **狀態**：`{job.get('status')}`",
        f"- **已渲染圖層**：`{output.get('renderedLayers') or []}`",
        f"- **未完成圖層**：`{output.get('pendingLayers') or []}`",
    ]
    if error_obj:
        body_lines.append(f"- **錯誤**：`{error_obj.get('code')}` — {str(error_obj.get('message') or '')[:400]}")
    if warning_lines:
        body_lines.append("- **警告明細**：")
        body_lines.extend(warning_lines)
    body = "\n".join(body_lines)

    try:
        if issue_number:
            cmd = ["gh", "issue", "comment", issue_number, "--repo", repo, "--body", body]
        else:
            cmd = [
                "gh", "issue", "create", "--repo", repo,
                "--title", "[Mio Wardrobe] 試穿生成異常自動回報",
                "--body", body,
            ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False)
        if proc.returncode != 0:
            return {"error": (proc.stderr or proc.stdout).strip()[:300]}
        reported_jobs = (reported_jobs + [job_id])[-200:]
        reported["reportedJobIds"] = reported_jobs
        reported["lastUpdatedAt"] = utc_now()
        atomic_write(state_file, reported)
        return {"reported": True, "jobId": job_id, "url": proc.stdout.strip()}
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}"[:300]}


def mark_failed(path: Path, job: dict[str, Any], exc: Exception) -> None:
    job["status"] = "failed"
    job["failedAt"] = utc_now()
    job["error"] = {
        "code": "renderer_failed",
        "message": f"{type(exc).__name__}: {exc}"[:1000],
    }
    _settle_job_billing(job)
    atomic_write(path, job)
    update_current(job)
    report_tryon_anomaly_to_github(job)


def next_job() -> tuple[Path, dict[str, Any]] | None:
    JOB_DIR.mkdir(parents=True, exist_ok=True)
    candidates: list[tuple[str, Path, dict[str, Any]]] = []
    for path in JOB_DIR.glob("*.json"):
        job = read_json(path)
        if not job or job.get("schema") != SCHEMA or job.get("status") != "queued":
            continue
        candidates.append((str(job.get("requestedAt") or ""), path, job))
    if not candidates:
        return None
    _, path, job = sorted(candidates, key=lambda row: row[0])[0]
    return path, job


def main() -> int:
    interval = float(os.environ.get("AGENTOS_TRYON_POLL_SECONDS", "2"))
    once = os.environ.get("AGENTOS_TRYON_ONCE") == "1"
    while True:
        found = next_job()
        if found is None:
            if once:
                return 0
            time.sleep(interval)
            continue
        path, job = found
        try:
            process_job(path, job)
        except Exception as exc:
            mark_failed(path, job, exc)
        if once:
            return 0


if __name__ == "__main__":
    raise SystemExit(main())
