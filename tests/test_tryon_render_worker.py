import importlib.util
import json
import sys
import types
from pathlib import Path


def load_worker(monkeypatch, tmp_path):
    fake_gradio = types.ModuleType("gradio_client")

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

    fake_gradio.Client = FakeClient
    fake_gradio.handle_file = lambda value: value
    monkeypatch.setitem(sys.modules, "gradio_client", fake_gradio)
    monkeypatch.setenv("AGENT_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("AGENTOS_TRYON_PROVIDER", "legacy")

    path = Path(__file__).resolve().parents[1] / "scripts" / "tryon_render_worker.py"
    spec = importlib.util.spec_from_file_location("tryon_render_worker_test_target", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class FakeResponse:
    def __init__(self, body: bytes, content_type: str, url: str):
        self._body = body
        self._url = url
        self.headers = types.SimpleNamespace(
            get=lambda key, default=None: content_type if key.lower() == "content-type" else default,
            get_content_charset=lambda: "utf-8",
        )

    def read(self, limit=-1):
        return self._body if limit < 0 else self._body[:limit]

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_resolve_product_page_og_image(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    html = b'<html><head><meta property="og:image" content="/assets/shoe.jpg"></head></html>'

    monkeypatch.setattr(
        worker.urllib.request,
        "urlopen",
        lambda req, timeout=45: FakeResponse(html, "text/html; charset=utf-8", "https://shop.example/p/123"),
    )

    assert worker.resolve_input_image_url("https://shop.example/p/123") == "https://shop.example/assets/shoe.jpg"


def test_partial_render_keeps_failed_bag_pending(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    person = tmp_path / "person.webp"
    person.write_bytes(b"x" * 2000)

    monkeypatch.setattr(worker, "BASE_BODY_URL", str(person))
    monkeypatch.setattr(worker, "idm_try_on", lambda *args, **kwargs: str(person))

    def fail_any_item(*args, **kwargs):
        raise RuntimeError("provider temporarily unavailable")

    monkeypatch.setattr(worker, "omni_try_on", fail_any_item)

    job = {
        "schema": worker.SCHEMA,
        "jobId": "partial-job",
        "characterId": "sunlake-milkcat-ai-001",
        "characterVersion": "mio-body-v1",
        "view": "front",
        "pose": "neutral_standing",
        "status": "queued",
        "requestedAt": "2026-09-28T00:00:00Z",
        "startedAt": None,
        "completedAt": None,
        "failedAt": None,
        "supersededBy": None,
        "input": {
            "selectedLayers": {
                "upper_main": {
                    "garmentId": "top-1",
                    "name": "top",
                    "sourceImageUrl": "https://example.com/top.jpg",
                },
                "bag": {
                    "garmentId": "bag-1",
                    "name": "bag",
                    "sourceImageUrl": "https://example.com/bag.jpg",
                },
            }
        },
        "output": {"asset": None, "previewAsset": None, "width": None, "height": None},
        "error": None,
    }
    job_path = worker.JOB_DIR / "partial-job.json"
    worker.atomic_write(job_path, job)
    worker.process_job(job_path, job)

    saved = json.loads(job_path.read_text(encoding="utf-8"))
    assert saved["status"] == "ready"
    assert saved["output"]["renderedLayers"] == ["upper_main"]
    assert saved["output"]["pendingLayers"] == ["bag"]
    assert saved["output"]["warnings"][0]["layer"] == "bag"
    assert (worker.ASSET_DIR / "partial-job.webp").exists()


def test_cached_prefix_is_reused_when_new_bag_provider_fails(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    cached = tmp_path / "cached-prefix.webp"
    cached.write_bytes(b"c" * 3000)

    job = {
        "schema": worker.SCHEMA,
        "jobId": "prefix-job",
        "characterId": "sunlake-milkcat-ai-001",
        "characterVersion": "mio-body-v1",
        "view": "front",
        "pose": "neutral_standing",
        "status": "queued",
        "requestedAt": "2026-09-30T00:00:00Z",
        "startedAt": None,
        "completedAt": None,
        "failedAt": None,
        "supersededBy": None,
        "input": {
            "selectedLayers": {
                "lower_main": {
                    "garmentId": "pants-1",
                    "name": "pants",
                    "sourceImageUrl": "https://example.com/pants.jpg",
                },
                "shoes": {
                    "garmentId": "shoes-1",
                    "name": "shoes",
                    "sourceImageUrl": "https://example.com/shoes.jpg",
                },
                "bag": {
                    "garmentId": "bag-1",
                    "name": "bag",
                    "sourceImageUrl": "https://example.com/bag.jpg",
                },
            }
        },
        "output": {"asset": None, "previewAsset": None, "width": None, "height": None},
        "error": None,
    }

    prefix_key = worker.outfit_cache_key(job, ["lower_main", "shoes"])
    prefix_path = worker.cache_path(prefix_key)
    prefix_path.parent.mkdir(parents=True, exist_ok=True)
    prefix_path.write_bytes(cached.read_bytes())
    prefix_path.with_suffix('.json').write_text(json.dumps({'qualityAccepted': True}), encoding='utf-8')

    def should_not_rerender_clothing(*args, **kwargs):
        raise AssertionError("cached lower_main must not be re-rendered")

    calls = []

    def fail_new_bag(person_source, source_url, object_class, seed):
        calls.append((person_source, object_class))
        assert person_source == str(prefix_path)
        assert object_class == "bag"
        raise RuntimeError("bag provider quota exhausted")

    monkeypatch.setattr(worker, "idm_try_on", should_not_rerender_clothing)
    monkeypatch.setattr(worker, "omni_try_on", fail_new_bag)

    job_path = worker.JOB_DIR / "prefix-job.json"
    worker.atomic_write(job_path, job)
    worker.process_job(job_path, job)

    saved = json.loads(job_path.read_text(encoding="utf-8"))
    assert saved["status"] == "ready"
    assert saved["output"]["provider"] == "real-render-cache-prefix"
    assert saved["output"]["renderedLayers"] == ["lower_main", "shoes"]
    assert saved["output"]["pendingLayers"] == ["bag"]
    assert saved["output"]["prefixCacheKey"] == prefix_key
    assert calls == [(str(prefix_path), "bag")]
    asset = worker.ASSET_DIR / "prefix-job.webp"
    assert asset.exists()
    assert asset.read_bytes() == cached.read_bytes()


def test_any_item_only_job_can_render_bag(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    person = tmp_path / "person.webp"
    person.write_bytes(b"x" * 2000)

    monkeypatch.setattr(worker, "BASE_BODY_URL", str(person))
    monkeypatch.setattr(worker, "omni_try_on", lambda *args, **kwargs: (str(person), "pbgo/OmniTry"))

    job = {
        "schema": worker.SCHEMA,
        "jobId": "bag-job",
        "characterId": "sunlake-milkcat-ai-001",
        "characterVersion": "mio-body-v1",
        "view": "front",
        "pose": "neutral_standing",
        "status": "queued",
        "requestedAt": "2026-09-28T00:00:00Z",
        "startedAt": None,
        "completedAt": None,
        "failedAt": None,
        "supersededBy": None,
        "input": {
            "selectedLayers": {
                "bag": {
                    "garmentId": "bag-1",
                    "name": "bag",
                    "sourceImageUrl": "https://example.com/bag.jpg",
                }
            }
        },
        "output": {"asset": None, "previewAsset": None, "width": None, "height": None},
        "error": None,
    }
    job_path = worker.JOB_DIR / "bag-job.json"
    worker.atomic_write(job_path, job)
    worker.process_job(job_path, job)

    saved = json.loads(job_path.read_text(encoding="utf-8"))
    assert saved["status"] == "ready"
    assert saved["output"]["renderedLayers"] == ["bag"]
    assert saved["output"]["pendingLayers"] == []
    assert saved["output"]["provider"] == "hybrid-vton"


def test_clothing_only_cache_key_remains_compatible(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    job = {
        "characterId": "sunlake-milkcat-ai-001",
        "characterVersion": "mio-body-v1",
        "view": "front",
        "pose": "neutral_standing",
        "input": {
            "selectedLayers": {
                "upper_main": {"garmentId": "net-43774-002"}
            }
        },
    }
    assert (
        worker.outfit_cache_key(job, ["upper_main"])
        == "c4a850d62a8dd41826d583e229ee230e009ef536aa4b1fae9d7036ede4a394c8"
    )


def test_any_item_provider_fallback(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    person = tmp_path / "person.webp"
    item = tmp_path / "item.jpg"
    output = tmp_path / "output.webp"
    person.write_bytes(b"p" * 2000)
    item.write_bytes(b"i" * 2000)
    output.write_bytes(b"o" * 2000)

    monkeypatch.setattr(worker, "ANY_ITEM_SPACE_IDS", ["broken/OmniTry", "pbgo/OmniTry"])
    monkeypatch.setattr(worker, "download_input", lambda url, suffix: person if "person" in url else item)

    class FakeBroken:
        def predict(self, *args, **kwargs):
            raise RuntimeError("configuration error")

    class FakeWorking:
        def predict(self, *args, **kwargs):
            return str(output)

    monkeypatch.setattr(
        worker,
        "any_item_client",
        lambda space_id: FakeBroken() if space_id.startswith("broken/") else FakeWorking(),
    )

    rendered, provider = worker.omni_try_on(
        "https://example.com/person.webp",
        "https://example.com/item.jpg",
        "shoe",
        123,
    )
    assert rendered == str(output)
    assert provider == "pbgo/OmniTry"


def test_any_item_client_passes_hf_token(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    worker._ANY_ITEM_CLIENTS.clear()
    worker.HF_TOKEN = "hf_test_token"
    captured = {}

    class TokenClient:
        def __init__(self, source, token=None, **kwargs):
            captured["source"] = source
            captured["token"] = token
            captured["kwargs"] = kwargs

    monkeypatch.setattr(worker, "Client", TokenClient)
    client = worker.any_item_client("pbgo/OmniTry")
    assert isinstance(client, TokenClient)
    assert captured["source"] == "pbgo/OmniTry"
    assert captured["token"] == "hf_test_token"


def test_any_item_transient_failure_retries_same_provider(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    person = tmp_path / "person.webp"
    item = tmp_path / "item.jpg"
    output = tmp_path / "output.webp"
    person.write_bytes(b"p" * 2000)
    item.write_bytes(b"i" * 2000)
    output.write_bytes(b"o" * 2000)

    monkeypatch.setattr(worker, "ANY_ITEM_SPACE_IDS", ["pbgo/OmniTry"])
    monkeypatch.setattr(worker, "download_input", lambda url, suffix: person if "person" in url else item)
    monkeypatch.setattr(worker.time, "sleep", lambda seconds: None)

    calls = {"count": 0}

    class FlakyClient:
        def predict(self, *args, **kwargs):
            calls["count"] += 1
            if calls["count"] < 3:
                raise RuntimeError("502 Bad Gateway")
            return str(output)

    monkeypatch.setattr(worker, "any_item_client", lambda space_id: FlakyClient())

    rendered, provider = worker.omni_try_on(
        "https://example.com/person.webp",
        "https://example.com/item.jpg",
        "shoe",
        123,
    )
    assert rendered == str(output)
    assert provider == "pbgo/OmniTry"
    assert calls["count"] == 3


def test_any_item_falls_back_to_qwen_reference_edit(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    person = tmp_path / "person.webp"
    item = tmp_path / "item.jpg"
    output = tmp_path / "qwen-output.webp"
    person.write_bytes(b"p" * 2000)
    item.write_bytes(b"i" * 2000)
    output.write_bytes(b"o" * 2000)

    monkeypatch.setattr(worker, "ANY_ITEM_SPACE_IDS", ["broken/OmniTry"])
    monkeypatch.setattr(worker, "download_input", lambda url, suffix: person if "person" in url else item)

    class Broken:
        def predict(self, *args, **kwargs):
            raise RuntimeError("CONFIG_ERROR")

    monkeypatch.setattr(worker, "any_item_client", lambda space_id: Broken())
    monkeypatch.setattr(
        worker,
        "qwen_reference_try_on",
        lambda *args, **kwargs: (str(output), worker.QWEN_EDIT_SPACE_ID),
    )

    rendered, provider = worker.omni_try_on(
        "https://example.com/person.webp",
        "https://example.com/item.jpg",
        "shoe",
        123,
    )
    assert rendered == str(output)
    assert provider == worker.QWEN_EDIT_SPACE_ID


def test_qwen_reference_edit_uses_reference_board_workflow(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    from PIL import Image

    person = tmp_path / "person.webp"
    item = tmp_path / "item.jpg"
    output = tmp_path / "qwen-output.webp"
    Image.new("RGB", (500, 900), "white").save(person, "WEBP")
    Image.new("RGB", (400, 400), "white").save(item, "JPEG")
    output.write_bytes(b"q" * 2000)

    calls = []

    class FakeQwen:
        def predict(self, *args, **kwargs):
            calls.append((args, kwargs))
            assert kwargs.get("api_name") == "/rewritten_instruction"
            assert len(args) == 2
            assert "canonical subject" in args[1]
            return ("rewritten instruction", str(output))

    monkeypatch.setattr(worker, "qwen_edit_client", lambda: FakeQwen())

    rendered, provider = worker.qwen_reference_try_on(
        str(person),
        str(item),
        "shoe",
        123,
    )
    assert rendered == str(output)
    assert provider == worker.QWEN_EDIT_SPACE_ID
    assert len(calls) == 1


def test_build_reference_board_is_valid_image(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    from PIL import Image

    person = tmp_path / "person.png"
    item = tmp_path / "item.png"
    Image.new("RGB", (400, 800), "white").save(person)
    Image.new("RGB", (300, 300), "white").save(item)

    board = worker.build_reference_board(person, item)
    try:
        image = Image.open(board)
        assert image.size == (1536, 1536)
        assert image.mode == "RGB"
    finally:
        board.unlink(missing_ok=True)


def test_unapproved_cache_never_restores_candidate(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    job = {
        "jobId": "unapproved-cache-job",
        "characterId": "sunlake-milkcat-ai-001",
        "characterVersion": "mio-body-v1",
        "view": "front",
        "pose": "neutral_standing",
        "input": {"selectedLayers": {"upper_main": {"garmentId": "top-1"}}},
        "output": {},
    }
    layers = ["upper_main"]
    cache = worker.cache_path(worker.outfit_cache_key(job, layers))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(b"visually-wrong-candidate" * 150)
    output = tmp_path / "restored.webp"

    assert worker.cached_render(job, layers) is None
    assert worker.restore_cached_render(job, layers, output) is False
    assert not output.exists()

    sidecar = cache.with_suffix(".json")
    sidecar.write_text(json.dumps({"qualityAccepted": False}), encoding="utf-8")
    assert worker.cached_render(job, layers) is None
    assert worker.restore_cached_render(job, layers, output) is False

    sidecar.write_text(json.dumps({"qualityAccepted": True, "reviewedAt": "2026-10-12T00:00:00Z"}), encoding="utf-8")
    assert worker.restore_cached_render(job, layers, output) is True
    assert output.read_bytes() == cache.read_bytes()
    assert job["output"]["quality"]["accepted"] is True
    assert job["output"]["provider"] == "real-render-cache"


def test_nano_banana_try_on_parses_inline_image(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    import base64
    import io
    from PIL import Image

    person = tmp_path / "person.jpg"
    garment = tmp_path / "garment.jpg"
    Image.new("RGB", (200, 300), "white").save(person, "JPEG")
    Image.new("RGB", (200, 200), "brown").save(garment, "JPEG")

    out_buf = io.BytesIO()
    Image.new("RGB", (256, 384), "navy").save(out_buf, "PNG")
    out_b64 = base64.b64encode(out_buf.getvalue()).decode("ascii")

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"inlineData": {"mimeType": "image/png", "data": out_b64}}
                                ]
                            }
                        }
                    ]
                }
            ).encode("utf-8")

    monkeypatch.setattr(worker, "resolve_gemini_api_key_chain", lambda: [("GEMINI_API_KEY", "test-key")])
    monkeypatch.setattr(worker.urllib.request, "urlopen", lambda req, timeout=120: FakeResp())

    rendered_path, model_name = worker.nano_banana_try_on(
        str(person), str(garment), "upper_main", "brown square-neck top"
    )
    try:
        assert model_name == f"{worker.NANO_BANANA_MODEL}:GEMINI_API_KEY"
        assert Path(rendered_path).exists()
        assert Path(rendered_path).stat().st_size > 100
    finally:
        Path(rendered_path).unlink(missing_ok=True)


def test_nano_banana_try_on_rotates_free_keys_before_paid_fallback(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    import base64
    import io
    from PIL import Image

    person = tmp_path / "person.jpg"
    garment = tmp_path / "garment.jpg"
    Image.new("RGB", (200, 300), "white").save(person, "JPEG")
    Image.new("RGB", (200, 200), "navy").save(garment, "JPEG")

    out_buf = io.BytesIO()
    Image.new("RGB", (256, 384), "navy").save(out_buf, "PNG")
    out_b64 = base64.b64encode(out_buf.getvalue()).decode("ascii")

    attempted_keys = []

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {
                    "candidates": [
                        {
                            "content": {
                                "parts": [
                                    {"inlineData": {"mimeType": "image/png", "data": out_b64}}
                                ]
                            }
                        }
                    ]
                }
            ).encode("utf-8")

    def fake_urlopen(req, timeout=120):
        key = req.get_header("X-goog-api-key")
        attempted_keys.append(key)
        if key != "paid-key":
            raise RuntimeError("HTTP Error 429: Too Many Requests")
        return FakeResp()

    monkeypatch.setattr(
        worker,
        "resolve_gemini_api_key_chain",
        lambda: [
            ("GEMINI_API_KEY", "free-0"),
            ("GEMINI_API_KEY_1", "free-1"),
            ("GEMINI_API_PAID_KEY", "paid-key"),
        ],
    )
    monkeypatch.setattr(worker.urllib.request, "urlopen", fake_urlopen)

    rendered_path, model_name = worker.nano_banana_try_on(
        str(person), str(garment), "shoes", "white canvas shoes"
    )
    try:
        assert attempted_keys == ["free-0", "free-1", "paid-key"]
        assert model_name == f"{worker.NANO_BANANA_MODEL}:GEMINI_API_PAID_KEY"
        assert Path(rendered_path).exists()
    finally:
        Path(rendered_path).unlink(missing_ok=True)


def test_process_job_prefers_nano_banana_and_falls_back(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    from PIL import Image

    person = tmp_path / "person.webp"
    nb3_out = tmp_path / "nb3.png"
    idm_out = tmp_path / "idm.png"
    Image.new("RGB", (300, 500), "white").save(person, "WEBP")
    Image.new("RGB", (300, 500), "white").save(nb3_out, "PNG")
    Image.new("RGB", (300, 500), "white").save(idm_out, "PNG")

    monkeypatch.setattr(worker, "BASE_BODY_URL", str(person))
    monkeypatch.setattr(worker, "TRYON_PROVIDER_MODE", "auto")
    monkeypatch.setattr(worker, "resolve_gemini_api_key", lambda: "test-key")
    monkeypatch.setattr(worker, "nano_banana_try_on_batch", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("batch_disabled_for_single_fallback_test")))

    calls = []

    def fake_nb3(person_source, garment_url, layer, description):
        calls.append(layer)
        if layer == "lower_main":
            raise RuntimeError("transient_nb3_error")
        return str(nb3_out), "nano-banana-3"

    monkeypatch.setattr(worker, "nano_banana_try_on", fake_nb3)
    monkeypatch.setattr(worker, "idm_try_on", lambda *a, **kw: str(idm_out))

    job = {
        "jobId": "nb3-fallback-job",
        "characterId": "sunlake-milkcat-ai-001",
        "characterVersion": "mio-body-v1",
        "view": "front",
        "pose": "neutral_standing",
        "status": "queued",
        "input": {
            "selectedLayers": {
                "upper_main": {"garmentId": "top-1", "name": "Top", "sourceImageUrl": "https://example.com/top.jpg"},
                "lower_main": {"garmentId": "bot-1", "name": "Pants", "sourceImageUrl": "https://example.com/bot.jpg"},
            }
        },
        "output": {},
    }
    job_path = worker.JOB_DIR / "nb3-fallback-job.json"
    worker.atomic_write(job_path, job)
    worker.process_job(job_path, job)

    assert calls == ["upper_main", "lower_main"]
    assert job["status"] == "ready"
    providers = [entry["provider"] for entry in job["output"]["providerOutputs"]]
    assert providers == ["nano-banana-3-gemini-api", "idm-vton-gradio-client"]
    assert any(w.get("code") == "nano_banana_fallback" for w in job["output"].get("warnings", []))


def test_process_job_batches_multi_items_in_single_nb3_call(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    from PIL import Image

    person = tmp_path / "person.webp"
    nb3_out = tmp_path / "nb3_batch.png"
    Image.new("RGB", (300, 500), "white").save(person, "WEBP")
    Image.new("RGB", (300, 500), "white").save(nb3_out, "PNG")

    monkeypatch.setattr(worker, "BASE_BODY_URL", str(person))
    monkeypatch.setattr(worker, "TRYON_PROVIDER_MODE", "auto")
    monkeypatch.setattr(worker, "resolve_gemini_api_key", lambda: "test-key")

    batch_calls = []

    def fake_batch(person_source, items):
        batch_calls.append([layer for layer, _, _ in items])
        return str(nb3_out), "gemini-nano-banana-3:GEMINI_API_PAID_KEY"

    monkeypatch.setattr(worker, "nano_banana_try_on_batch", fake_batch)

    job = {
        "jobId": "nb3-batch-job",
        "characterId": "sunlake-milkcat-ai-001",
        "characterVersion": "mio-body-v1",
        "view": "front",
        "pose": "neutral_standing",
        "status": "queued",
        "input": {
            "selectedLayers": {
                "upper_main": {"garmentId": "top-1", "name": "Top", "sourceImageUrl": "https://example.com/top.jpg"},
                "lower_main": {"garmentId": "bot-1", "name": "Pants", "sourceImageUrl": "https://example.com/bot.jpg"},
                "shoes": {"garmentId": "shoe-1", "name": "Shoes", "sourceImageUrl": "https://example.com/shoe.jpg"},
            }
        },
        "output": {},
    }
    job_path = worker.JOB_DIR / "nb3-batch-job.json"
    worker.atomic_write(job_path, job)
    worker.process_job(job_path, job)

    assert batch_calls == [["upper_main", "lower_main", "shoes"]]
    assert job["status"] == "ready"
    assert job["output"]["renderedLayers"] == ["upper_main", "lower_main", "shoes"]
    assert job["output"]["providerOutputs"][0]["provider"] == "nano-banana-3-gemini-api-batch"


def test_429_free_key_cooldown_skips_on_second_call(monkeypatch, tmp_path):
    worker = load_worker(monkeypatch, tmp_path)
    import base64
    import io
    from PIL import Image

    person = tmp_path / "person.jpg"
    garment = tmp_path / "garment.jpg"
    Image.new("RGB", (200, 300), "white").save(person, "JPEG")
    Image.new("RGB", (200, 200), "navy").save(garment, "JPEG")

    out_buf = io.BytesIO()
    Image.new("RGB", (256, 384), "navy").save(out_buf, "PNG")
    out_b64 = base64.b64encode(out_buf.getvalue()).decode("ascii")

    attempted = []

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": out_b64}}]}}]}
            ).encode("utf-8")

    def fake_urlopen(req, timeout=120):
        k = req.get_header("X-goog-api-key")
        attempted.append(k)
        if k == "free-0":
            raise RuntimeError("HTTP Error 429: Too Many Requests")
        return FakeResp()

    monkeypatch.setattr(
        worker,
        "resolve_gemini_api_key_chain",
        lambda: [("GEMINI_API_KEY", "free-0"), ("GEMINI_API_PAID_KEY", "paid-key")],
    )
    monkeypatch.setattr(worker.urllib.request, "urlopen", fake_urlopen)

    p1, _ = worker.nano_banana_try_on(str(person), str(garment), "shoes", "shoes")
    p2, _ = worker.nano_banana_try_on(str(person), str(garment), "shoes", "shoes")
    Path(p1).unlink(missing_ok=True)
    Path(p2).unlink(missing_ok=True)
    # Second call skips cooled-down free-0 directly!
    assert attempted == ["free-0", "paid-key", "paid-key"]
