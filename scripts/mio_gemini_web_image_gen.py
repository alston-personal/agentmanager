#!/usr/bin/env python3
"""
Mio Reference-Conditioned Image Generator via Gemini Web (mio_gemini_web_image_gen.py)

Connects to the persistent Oracle GUI Chromium (CDP 127.0.0.1:9222), opens a clean
Gemini Web tab (https://gemini.google.com/app), uploads Mio's canonical reference image
(`mio-wardrobe-body-reference-v2.1.jpg`), submits the content-driven `generation_prompt`,
downloads the generated image, validates >= 100 KB, and updates the draft JSON from
`pending_image_generation` to `ready_for_review`.

Strict Fail-Closed Policy:
- Never falls back to old already-used images.
- Always closes the temporary tab it opens.
- Returns structured JSON receipt with `ok`, `error_code`, `image_path`, `bytes`.
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

MIN_REAL_IMAGE_BYTES = 100_000
DEFAULT_CDP_URL = "http://127.0.0.1:9222"
GEMINI_APP_URL = "https://gemini.google.com/app"
IDLE_TAB_PREFIXES = ("about:blank", "https://example.com", "http://example.com", "")


def _trace(step: str, detail: str = "") -> None:
    msg = f"[mio_gemini_web_image_gen] step={step}"
    if detail:
        msg += f" {detail}"
    sys.stderr.write(msg + "\n")
    sys.stderr.flush()


def cleanup_idle_cdp_tabs(cdp_url: str = DEFAULT_CDP_URL, keep_at_least: int = 1) -> int:
    """Closes leaked about:blank / example.com tabs via CDP HTTP API without restarting Chrome."""
    try:
        raw = urllib.request.urlopen(f"{cdp_url.rstrip('/')}/json/list", timeout=5).read()
        tabs = json.loads(raw)
    except Exception as e:
        _trace("cleanup_warn", str(e))
        return 0
    pages = [t for t in tabs if t.get("type") == "page"]
    if len(pages) <= keep_at_least:
        return 0
    closed = 0
    remaining = len(pages)
    for t in pages:
        if remaining <= keep_at_least:
            break
        url = str(t.get("url") or "").strip()
        tid = str(t.get("id") or "").strip()
        if tid and (url in ("", "about:blank") or url.startswith(("https://example.com", "http://example.com"))):
            try:
                urllib.request.urlopen(f"{cdp_url.rstrip('/')}/json/close/{tid}", timeout=2).read()
                closed += 1
                remaining -= 1
            except Exception:
                pass
    if closed:
        _trace("cleanup_idle_tabs", f"closed={closed} remaining={remaining}")
    return closed


def build_reference_conditioned_instruction(prompt: str) -> str:
    return (
        "Generate a single photorealistic image based on the attached reference portrait. "
        "Keep the exact same woman's face identity, eye shape, eyebrows, and small beauty mark "
        "under her anatomical right eye from the attached reference photo. "
        f"{prompt}"
    )


def _extract_image_bytes(page, img_locator) -> bytes:
    """Fetches image bytes from inside the browser context (works for blob:/data:/authenticated URLs)."""
    b64 = img_locator.evaluate(
        """async (img) => {
            const src = img.currentSrc || img.src || '';
            if (src.startsWith('data:')) {
                return src.split(',')[1] || '';
            }
            const resp = await fetch(src, { credentials: 'include' });
            const blob = await resp.blob();
            return await new Promise((resolve, reject) => {
                const reader = new FileReader();
                reader.onloadend = () => resolve(String(reader.result || '').split(',')[1] || '');
                reader.onerror = reject;
                reader.readAsDataURL(blob);
            });
        }"""
    )
    if not b64:
        return b""
    return base64.b64decode(b64)


def generate_image_via_gemini_web(
    prompt: str,
    reference_image: Path,
    output_path: Path,
    cdp_url: str = DEFAULT_CDP_URL,
    timeout_seconds: int = 120,
) -> dict[str, Any]:
    if not reference_image.is_file():
        return {"ok": False, "error_code": "REFERENCE_IMAGE_MISSING", "detail": str(reference_image)}

    from playwright.sync_api import sync_playwright

    cleanup_idle_cdp_tabs(cdp_url=cdp_url)
    instruction = build_reference_conditioned_instruction(prompt)
    page = None
    with sync_playwright() as p:
        _trace("connect", cdp_url)
        browser = p.chromium.connect_over_cdp(cdp_url, timeout=15_000)
        context = browser.contexts[0] if browser.contexts else browser.new_context()
        _trace("new_page")
        page = context.new_page()
        try:
            _trace("goto", GEMINI_APP_URL)
            page.goto(GEMINI_APP_URL, wait_until="domcontentloaded", timeout=30_000)
            page.wait_for_timeout(3000)
            _trace("loaded", page.url)
            if "accounts.google.com" in page.url:
                return {"ok": False, "error_code": "GEMINI_WEB_LOGIN_REQUIRED", "url": page.url}

            # Snapshot existing large images before submission
            before_srcs: set[str] = set()
            for im in page.locator("img").all():
                try:
                    src = im.get_attribute("src") or ""
                    if src:
                        before_srcs.add(src)
                except Exception:
                    pass

            # 1. Upload canonical reference image
            _trace("upload_locate")
            file_input = page.locator('input[type="file"]').first
            if file_input.count() == 0:
                # Try clicking upload / '+' button to reveal file input
                for sel in (
                    'button[aria-label*="Upload"]',
                    'button[aria-label*="上傳"]',
                    'button[aria-label*="Add files"]',
                    'button[aria-label*="新增檔案"]',
                ):
                    btn = page.locator(sel).first
                    if btn.count() > 0:
                        try:
                            btn.click(timeout=3000)
                            page.wait_for_timeout(800)
                            break
                        except Exception:
                            pass
                file_input = page.locator('input[type="file"]').first

            if file_input.count() == 0:
                _trace("upload_missing", page.url)
                return {"ok": False, "error_code": "GEMINI_WEB_FILE_INPUT_NOT_FOUND", "url": page.url}

            _trace("upload_set_files", str(reference_image))
            file_input.set_input_files(str(reference_image))
            page.wait_for_timeout(2500)

            # 2. Fill prompt in Gemini Web editor
            _trace("prompt_locate")
            editor = None
            for sel in (
                'div.ql-editor[contenteditable="true"]',
                'rich-textarea div[contenteditable="true"]',
                'div[contenteditable="true"][role="textbox"]',
                'textarea',
            ):
                loc = page.locator(sel).first
                if loc.count() > 0 and loc.is_visible():
                    editor = loc
                    break
            if editor is None:
                _trace("prompt_missing", page.url)
                return {"ok": False, "error_code": "GEMINI_WEB_PROMPT_BOX_NOT_FOUND", "url": page.url}

            # Register response interceptor AFTER prompt submit to capture clean raw generated image bytes
            ref_bytes = reference_image.read_bytes()
            ref_len = len(ref_bytes)
            captured_raw_images: list[tuple[str, bytes]] = []
            prompt_submitted_at = 0.0

            def _on_response(resp) -> None:
                if prompt_submitted_at <= 0.0:
                    return
                # Skip immediate echo of the uploaded reference image (first 8s after submit)
                if time.time() - prompt_submitted_at < 8.0:
                    return
                try:
                    ctype = (resp.headers.get("content-type") or "").lower()
                    if not ctype.startswith("image/"):
                        return
                    if resp.status != 200:
                        return
                    body = resp.body()
                    if len(body) >= MIN_REAL_IMAGE_BYTES and body != ref_bytes and abs(len(body) - ref_len) > 512:
                        captured_raw_images.append((resp.url, body))
                except Exception:
                    pass

            page.on("response", _on_response)

            _trace("prompt_submit")
            editor.click()
            editor.fill(instruction)
            page.wait_for_timeout(800)
            prompt_submitted_at = time.time()
            sent_via_btn = False
            for sel in (
                'button[aria-label*="Send"]',
                'button[aria-label*="傳送"]',
                'button[aria-label*="Submit"]',
                'button.send-button',
                'button[data-test-id="send-button"]',
            ):
                btn = page.locator(sel).first
                if btn.count() > 0 and btn.is_visible():
                    try:
                        btn.click(timeout=3000)
                        sent_via_btn = True
                        _trace("prompt_sent_btn", sel)
                        break
                    except Exception:
                        pass
            if not sent_via_btn:
                editor.press("Enter")
                _trace("prompt_sent_enter")

            # 3. Wait for newly generated high-res image
            _trace("wait_img", f"timeout={timeout_seconds}s")
            deadline = time.time() + timeout_seconds
            while time.time() < deadline:
                page.wait_for_timeout(3000)
                if captured_raw_images:
                    _, raw_bytes = captured_raw_images[-1]
                    output_path.parent.mkdir(parents=True, exist_ok=True)
                    output_path.write_bytes(raw_bytes)
                    _trace("img_intercepted_raw", f"bytes={len(raw_bytes)}")
                    return {
                        "ok": True,
                        "provider": "gemini-web-cdp-response-intercept",
                        "image_path": str(output_path),
                        "bytes": len(raw_bytes),
                    }
                imgs = page.locator("img").all()
                for im in reversed(imgs):
                    try:
                        src = im.get_attribute("src") or ""
                        if not src or src in before_srcs:
                            continue
                        dims = im.evaluate("(el) => ({w: el.naturalWidth || 0, h: el.naturalHeight || 0})")
                        if dims.get("w", 0) >= 512 and dims.get("h", 0) >= 512:
                            raw_bytes = b""
                            try:
                                raw_bytes = _extract_image_bytes(page, im)
                            except Exception as fe:
                                _trace("fetch_fallback_screenshot", str(fe)[:80])
                            if len(raw_bytes) < MIN_REAL_IMAGE_BYTES:
                                raw_bytes = im.screenshot(type="png")
                            if len(raw_bytes) >= MIN_REAL_IMAGE_BYTES:
                                output_path.parent.mkdir(parents=True, exist_ok=True)
                                output_path.write_bytes(raw_bytes)
                                _trace("img_saved", f"bytes={len(raw_bytes)} {dims['w']}x{dims['h']}")
                                return {
                                    "ok": True,
                                    "provider": "gemini-web-cdp",
                                    "image_path": str(output_path),
                                    "bytes": len(raw_bytes),
                                    "width": dims["w"],
                                    "height": dims["h"],
                                }
                    except Exception:
                        continue

            # Diagnostic summary on timeout
            try:
                new_dims = []
                for im in page.locator("img").all():
                    src = im.get_attribute("src") or ""
                    if src and src not in before_srcs:
                        d = im.evaluate("(el) => ({w: el.naturalWidth || 0, h: el.naturalHeight || 0})")
                        new_dims.append(f"{d.get('w')}x{d.get('h')}")
                _trace("timeout_diag", f"new_imgs={new_dims[:6]}")
            except Exception:
                pass
            return {"ok": False, "error_code": "GEMINI_WEB_IMAGE_TIMEOUT", "url": page.url}
        finally:
            try:
                page.close()
            except Exception:
                pass


def fulfill_draft_json(
    draft_json_path: Path,
    cdp_url: str = DEFAULT_CDP_URL,
    timeout_seconds: int = 120,
) -> dict[str, Any]:
    data = json.loads(draft_json_path.read_text(encoding="utf-8"))
    req = data.get("image_generation_request")
    if not isinstance(req, dict):
        return {"ok": False, "error_code": "NO_IMAGE_GENERATION_REQUEST", "draft_json": str(draft_json_path)}

    res = generate_image_via_gemini_web(
        prompt=str(req.get("generation_prompt") or ""),
        reference_image=Path(str(req.get("canonical_reference_image") or "")),
        output_path=Path(str(req.get("target_output_path") or draft_json_path.with_suffix(".png"))),
        cdp_url=cdp_url,
        timeout_seconds=timeout_seconds,
    )
    if res.get("ok"):
        data["status"] = "ready_for_review"
        data["image_source"] = "generated_for_post_gemini_web"
        data["image_path"] = res["image_path"]
        draft_json_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return res


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate reference-conditioned Mio image via Gemini Web CDP.")
    parser.add_argument("--draft-json", type=Path, default=None)
    parser.add_argument("--prompt", type=str, default="")
    parser.add_argument("--reference-image", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--cdp-url", type=str, default=DEFAULT_CDP_URL)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--cleanup-only", action="store_true", help="Only close leaked idle CDP tabs and exit.")
    args = parser.parse_args()

    if args.cleanup_only:
        closed = cleanup_idle_cdp_tabs(cdp_url=args.cdp_url)
        print(json.dumps({"ok": True, "closed_idle_tabs": closed}, ensure_ascii=False))
        return 0

    if args.draft_json:
        result = fulfill_draft_json(args.draft_json, cdp_url=args.cdp_url, timeout_seconds=args.timeout)
    else:
        if not args.prompt or not args.reference_image or not args.output:
            raise SystemExit("Either --draft-json or (--prompt, --reference-image, --output) is required.")
        result = generate_image_via_gemini_web(
            prompt=args.prompt,
            reference_image=args.reference_image,
            output_path=args.output,
            cdp_url=args.cdp_url,
            timeout_seconds=args.timeout,
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
