#!/usr/bin/env python3
"""#197: 在隔離暫存資料與 loopback 驗證既有 Participant/ONE 前置條件。

從儲存庫根目錄執行 python3 -m scripts.probe_agentos_rooms_prerequisites。
僅測試本機暫時啟動的真實 RealmHTTPServer；不接入正式 ONE、
不做派工或核准真實身分。非零結束碼代表前置條件仍未通過。
"""
from __future__ import annotations

import json
import subprocess
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from agent_core.node_registry import NodeRegistry
from agent_core.participant_registry import ParticipantRegistry
from agent_core.realm_fabric import RealmFabricStore
from agent_core.realm_server import RealmHTTPServer


def manifest(actor: str) -> dict:
    return {
        "participant": {
            "id": "participant://agent/" + actor,
            "instance_id": actor + "-synthetic-test",
            "roles": ["agent"],
        },
        "adapter": {"name": "rooms-preflight-fixture", "version": "0.1"},
        "protocol": {"name": "agentos-participant", "supported": ["1.0"]},
    }


def request(registry: ParticipantRegistry, actor: str) -> dict:
    return registry.request_join(
        manifest=manifest(actor), host_runtime_id="participant://host/test-fixture"
    )


def complete(registry: ParticipantRegistry, pending: dict) -> dict:
    registry.approve_join(pending["request_id"])
    registry.verify_challenge(
        request_id=pending["request_id"],
        claim_secret=pending["claim_secret"],
        response={
            "request_id": pending["request_id"],
            "participant_id": pending["participant_id"],
            "challenge": pending["challenge"],
            "protocol": "agentos-participant/1.0",
            "ack": "ACCEPT",
        },
    )
    return registry.claim_join(
        request_id=pending["request_id"], claim_secret=pending["claim_secret"]
    )


def identity_probe(registry: ParticipantRegistry) -> dict:
    # 這三個只是合成測試身分，不是真實 Dot、Eve、Gemini。
    identities = [
        complete(registry, request(registry, actor))
        for actor in ("dot-fixture", "eve-fixture", "gemini-fixture")
    ]
    denials = 0
    for actor in identities:
        for other in identities:
            if actor is other:
                continue
            try:
                registry.authenticate(actor["participant_id"], other["participant_token"])
            except PermissionError:
                denials += 1
    collision_a = request(registry, "collision-fixture")
    # 同一 ID 並存 pending 可能已被未來修正為拒絕。
    try:
        collision_b = request(registry, "collision-fixture")
    except (PermissionError, ValueError):
        collision_b = None
    first = complete(registry, collision_a)
    second_claim_denied = collision_b is None
    if collision_b is not None:
        try:
            complete(registry, collision_b)
        except (PermissionError, ValueError):
            second_claim_denied = True
    try:
        registry.authenticate(first["participant_id"], first["participant_token"])
        first_still_valid = True
    except PermissionError:
        first_still_valid = False
    return {
        "synthetic_participants": len(identities),
        "distinct_tokens": len({p["participant_token"] for p in identities}),
        "cross_identity_denials": denials,
        "duplicate_join_second_claim_denied": second_claim_denied,
        "first_token_still_valid": first_still_valid,
    }


def http_probe(root: Path) -> dict:
    fabric = RealmFabricStore(
        root / "fabric.json", node_registry=NodeRegistry(root / "nodes.json")
    )
    fabric.initialize_realm("realm-test-rooms")
    server = RealmHTTPServer(("127.0.0.1", 0), fabric, controller_token="")
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def status(path: str, method: str) -> int:
        req = urllib.request.Request(
            base + path,
            method=method,
            data=b"{}" if method == "POST" else None,
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer synthetic-invalid-credential",
            },
        )
        try:
            # 不使用環境 proxy；目的地限定本機暫時伺服器。
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=4) as response:
                return response.status
        except urllib.error.HTTPError as exc:
            return exc.code

    try:
        routes = {
            "request": ("POST", "/v1/participants/join/request"),
            "status": ("POST", "/v1/participants/join/status"),
            "challenge": ("POST", "/v1/participants/join/challenge"),
            "claim": ("POST", "/v1/participants/join/claim"),
            "describe": ("GET", "/v1/participants/describe?participant_id=fixture"),
        }
        observed = {name: status(path, method) for name, (method, path) in routes.items()}
        # 這只是兩個提議入口的可達性探針，不等於測得房間 ACL。
        room_candidates = {
            "list": status("/v1/rooms/list", "GET"),
            "post": status("/v1/rooms/post", "POST"),
        }
        return {"participant_http": observed, "proposed_room_paths": room_candidates}
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="agentos-rooms-preflight-") as td:
        root = Path(td)
        # 清除服務憑證及外部 host 設定；只保留隔離的暫存資料根。
        with patch.dict("os.environ", {"AGENT_DATA_ROOT": str(root), "AGENTOS_DATA_ROOT": str(root)}, clear=True):
            identity = identity_probe(ParticipantRegistry(root / "participants.json"))
            http = http_probe(root)
    # 只有 400/401/403/422 表示現有呼叫被路由且安全拒絕；
    # 仍須之後用合法合成身分驗證完整的 HTTP enrollment。
    http_shape_ready = all(
        code in (400, 401, 403, 422)
        for code in http["participant_http"].values()
    )
    identity_ready = (
        identity["distinct_tokens"] == 3
        and identity["cross_identity_denials"] == 6
        and identity["duplicate_join_second_claim_denied"]
        and identity["first_token_still_valid"]
    )
    report = {
        "schema": "agentos.rooms-prerequisite-probe/v1",
        "tested_source_head": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], text=True
        ).strip(),
        "scope": "synthetic-local-real-engine",
        "identity": identity,
        **http,
        "registry_prerequisite": "PASS" if identity_ready else "FAIL",
        "http_shape_prerequisite": "PASS" if http_shape_ready else "FAIL",
        "live_three_party_receipt": "NOT_TESTED",
        "room_acl_acceptance": "NOT_TESTED",
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if identity_ready and http_shape_ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
