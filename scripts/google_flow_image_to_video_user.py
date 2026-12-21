#!/usr/bin/env python3
"""Google Flow Image-to-Video runner adapted for the zh-TW quick-action UI."""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeoutError


def _click_first(page, patterns: list[str], timeout_ms: int = 3000) -> bool:
    for pat in patterns:
        rx = re.compile(pat, re.IGNORECASE)
        for role in ("button", "link"):
            try:
                loc = page.get_by_role(role, name=rx).first
                if loc.is_visible(timeout=timeout_ms):
                    loc.click(timeout=timeout_ms)
                    return True
            except Exception:
                pass
        try:
            loc = page.get_by_text(rx).first
            if loc.is_visible(timeout=timeout_ms):
                loc.click(timeout=timeout_ms)
                return True
        except Exception:
            pass
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Google Flow image-to-video via local CDP")
    parser.add_argument("--cdp-url", default="http://127.0.0.1:9225")
    parser.add_argument("--image", required=True, help="Path to keyframe image")
    parser.add_argument("--prompt", required=True, help="Motion prompt")
    parser.add_argument("--out", required=True, help="Output MP4 path")
    parser.add_argument("--timeout", type=int, default=360, help="Max wait seconds for video")
    args = parser.parse_args()

    img_path = Path(args.image).expanduser().resolve()
    out_path = Path(args.out).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if not img_path.is_file():
        print(f"flow_i2v=IMAGE_MISSING:{img_path}", file=sys.stderr)
        return 2

    with sync_playwright() as p:
        print("flow_i2v_stage=CONNECT_CDP", flush=True)
        browser = p.chromium.connect_over_cdp(args.cdp_url)
        context = browser.contexts[0]
        page = context.pages[0] if context.pages else context.new_page()

        print("flow_i2v_stage=NAVIGATE_HOME", flush=True)
        page.goto("https://flow.google.com/", wait_until="domcontentloaded", timeout=30000)
        try:
            page.wait_for_selector("button", timeout=15000)
        except Exception:
            pass
        page.wait_for_timeout(3000)

        # Dismiss optional banners
        for dismiss in ("Skip", "Dismiss", "略過", "關閉"):
            try:
                btn = page.get_by_role("button", name=re.compile(dismiss, re.IGNORECASE)).first
                if btn.is_visible(timeout=500):
                    btn.click(timeout=1000)
            except Exception:
                pass

        # Enter Image-to-Video ("圖像轉動畫")
        print("flow_i2v_stage=CLICK_IMAGE_TO_VIDEO", flush=True)
        if not _click_first(page, ["圖像轉動畫", "Bring a still image to life", "生成影片", "Image to video"], timeout_ms=4000):
            btns = page.evaluate("() => Array.from(document.querySelectorAll('button')).map(b => (b.innerText || b.getAttribute('aria-label') || '').trim()).filter(Boolean).slice(0, 25)")
            print("flow_i2v_error=MODE_BUTTON_NOT_FOUND", flush=True)
            print("flow_i2v_url=" + page.url, flush=True)
            print("flow_i2v_buttons=" + repr(btns), flush=True)
            return 3
        page.wait_for_timeout(2500)
        print("flow_i2v_url_after_mode=" + page.url, flush=True)

        # Upload keyframe image
        print("flow_i2v_stage=UPLOAD_IMAGE", flush=True)
        file_inputs = page.locator("input[type='file']")
        uploaded = False
        if file_inputs.count() > 0:
            try:
                file_inputs.first.set_input_files(str(img_path))
                uploaded = True
            except Exception as exc:
                print(f"flow_i2v_upload_direct_err={exc}", flush=True)
        if not uploaded:
            try:
                with page.expect_file_chooser(timeout=6000) as fc_info:
                    _click_first(page, ["新增圖片", "上傳", "Upload", "add", "新增"], timeout_ms=3000)
                fc_info.value.set_files(str(img_path))
                uploaded = True
            except Exception as exc:
                print(f"flow_i2v_upload_chooser_err={exc}", flush=True)
                # Some UIs open an intermediate upload menu or reveal input[type=file]
                page.wait_for_timeout(1000)
                file_inputs = page.locator("input[type='file']")
                if file_inputs.count() > 0:
                    file_inputs.first.set_input_files(str(img_path))
                    uploaded = True
        if not uploaded:
            print("flow_i2v_error=IMAGE_UPLOAD_FAILED", flush=True)
            return 4
        page.wait_for_timeout(3000)
        print("flow_i2v_stage=IMAGE_UPLOADED", flush=True)

        # Handle any post-upload modal dialog (crop/consent/confirm)
        if page.locator("mat-dialog-container, .cdk-overlay-container button").count() > 0:
            _click_first(page, ["我同意", "同意", "繼續", "確認", "儲存", "裁切", "Agree", "Continue", "Confirm", "Save", "Crop"], timeout_ms=2000)
            page.wait_for_timeout(1500)

        # Fill motion prompt
        print("flow_i2v_stage=FILL_PROMPT", flush=True)
        filled = False
        for sel in ("[aria-label='描述動作']", "[contenteditable='true']", "textarea", "input[type='text']"):
            try:
                loc = page.locator(sel).first
                if loc.is_visible(timeout=2000):
                    loc.click(timeout=2000)
                    page.wait_for_timeout(300)
                    page.keyboard.insert_text(args.prompt)
                    filled = True
                    break
            except Exception as exc:
                print(f"flow_i2v_fill_err({sel})={exc}", flush=True)
        if not filled:
            print("flow_i2v_error=PROMPT_INPUT_NOT_FOUND", flush=True)
            return 5
        page.wait_for_timeout(1000)

        # Trigger generation
        print("flow_i2v_stage=TRIGGER_GENERATE", flush=True)
        existing_srcs = set(page.evaluate("() => Array.from(document.querySelectorAll('video')).map(v => v.currentSrc || v.src || '').filter(Boolean)"))
        if not _click_first(page, ["開始生成", "arrow_forward", "Generate", "建立", "產生"], timeout_ms=3000):
            page.keyboard.press("Enter")
        print("flow_i2v_stage=WAITING_VIDEO", flush=True)

        deadline = time.time() + args.timeout
        video_src = ""
        confirmed = False
        while time.time() < deadline:
            page.wait_for_timeout(5000)
            # Auto-confirm agentic side-panel generation confirmation if prompted
            if not confirmed:
                if _click_first(page, ["核准", "確認", "Confirm", "繼續生成", "Approve", "允許", "同意並生成"], timeout_ms=800):
                    confirmed = True
                    print("flow_i2v_stage=CONFIRMATION_CLICKED", flush=True)
            # Hover generated video thumbnail so Flow mounts the <video> element
            try:
                thumb = page.locator('img[alt="生成的影片縮圖"]').first
                if thumb.count() > 0 and thumb.is_visible(timeout=500):
                    thumb.hover(timeout=1500)
                    page.wait_for_timeout(1200)
            except Exception:
                pass
            srcs = page.evaluate("() => Array.from(document.querySelectorAll('video')).map(v => v.currentSrc || v.src || '').filter(Boolean)")
            new_srcs = [s for s in srcs if s and s not in existing_srcs]
            if new_srcs:
                video_src = new_srcs[-1]
                break
        if not video_src:
            print("flow_i2v_error=VIDEO_TIMEOUT", flush=True)
            print("flow_i2v_final_url=" + page.url, flush=True)
            return 6

        print(f"flow_i2v_stage=DOWNLOADING src_prefix={video_src[:60]}", flush=True)
        resp = context.request.get(video_src, timeout=60000)
        if not resp.ok:
            print(f"flow_i2v_error=DOWNLOAD_HTTP_{resp.status}", flush=True)
            return 7
        out_path.write_bytes(resp.body())
        print(f"flow_i2v=SUCCESS path={out_path} bytes={out_path.stat().st_size}", flush=True)
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
