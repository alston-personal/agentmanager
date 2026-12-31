from __future__ import annotations

import argparse
import json
import os
import socket
import sys
from pathlib import Path
from typing import Any

from agentos_node.conversation_backfill import backfill_conversation_candidates
from agentos_node.executor_experience_recovery import enqueue_executor_experience_harvest
from agentos_node.onboarding import check_node_supervisor, install_node_supervisor, provision_host_surfaces
from agentos_node.thin_client import NodeIdentity, ThinClient, ThinClientPolicy, render_json
from agentos_node.thin_client_transport import ClientConfig, ThinClientTransport, build_client


_RUN_MUTEX_HANDLE: object | None = None


def _acquire_run_guard(node_id: str) -> bool:
    """Keep one persistent Thin Client daemon per Windows node identity."""
    if os.name != 'nt':
        return True
    import ctypes
    from ctypes import wintypes

    global _RUN_MUTEX_HANDLE
    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)
    create_mutex = kernel32.CreateMutexW
    create_mutex.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
    create_mutex.restype = wintypes.HANDLE
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = [wintypes.HANDLE]
    close_handle.restype = wintypes.BOOL

    name = 'Local\\AgentOS-ThinClient-' + ''.join(ch if ch.isalnum() or ch in '._-' else '_' for ch in node_id)
    handle = create_mutex(None, False, name)
    if not handle:
        raise OSError(ctypes.get_last_error(), 'CreateMutexW failed')
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        close_handle(handle)
        return False
    _RUN_MUTEX_HANDLE = handle
    return True


def _default_config() -> Path:
    root = os.environ.get('AGENTOS_CLIENT_HOME')
    if root:
        return Path(root) / 'client.json'
    return Path.home() / '.agentos' / 'client.json'


def _default_policy() -> Path:
    root = os.environ.get('AGENTOS_CLIENT_HOME')
    if root:
        return Path(root) / 'policy.json'
    return Path.home() / '.agentos' / 'policy.json'


def _absolute_policy_path(value: str | Path, field: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ValueError(f'{field}_must_be_absolute')
    return path.resolve()


def _load_policy(path: Path) -> ThinClientPolicy:
    if not path.exists():
        raise FileNotFoundError(f'policy file not found: {path}; run `agentos-client policy-init` first')
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict):
        raise ValueError('client_policy_must_be_object')
    wake_raw = data.get('employee_wake_root')
    if wake_raw is not None and not isinstance(wake_raw, str):
        raise ValueError('employee_wake_root_must_be_string_or_null')
    wake_root = None if wake_raw in (None, '') else _absolute_policy_path(wake_raw, 'employee_wake_root')
    return ThinClientPolicy(
        allowed_executables=set(data.get('allowed_executables') or []),
        readable_roots=tuple(Path(p) for p in (data.get('readable_roots') or [])),
        writable_roots=tuple(Path(p) for p in (data.get('writable_roots') or [])),
        employee_wake_root=wake_root,
        max_timeout_seconds=int(data.get('max_timeout_seconds') or 300),
    )


def _save_default_policy(
    path: Path,
    root: str | None = None,
    employee_wake_root: str | Path | None = None,
) -> None:
    workspace = str(Path(root or Path.home() / 'AgentOS').expanduser().resolve())
    wake_root = None
    if employee_wake_root is not None and str(employee_wake_root) != '':
        wake_root = str(_absolute_policy_path(str(employee_wake_root), 'employee_wake_root'))
    payload = {
        'schema': 'agentos.client-policy/v0.1',
        'allowed_executables': ['git', 'python', 'python.exe', 'python3', 'powershell', 'powershell.exe', 'pwsh', 'cmd', 'cmd.exe'],
        'readable_roots': [workspace],
        'writable_roots': [workspace],
        'employee_wake_root': wake_root,
        'max_timeout_seconds': 120,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(path)


def _run_atlas_hook(config_path: Path, timeout: float = 4.0) -> int:
    """Fetch Atlas Avatar context from the enrolled ONE Realm for PreInvocation hydration."""
    import urllib.request

    try:
        config = ClientConfig.load(config_path)
    except Exception:
        print("{}")
        return 0

    url = f"{config.one_url.rstrip('/')}/v1/atlas/avatar"
    headers = {"Accept": "application/json"}
    if config.node_token:
        headers["Authorization"] = f"Bearer {config.node_token}"
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except Exception:
        print("{}")
        return 0

    envelope = {
        "source": "ONE_THIN_CLIENT_ATLAS_HOOK",
        "node_id": config.node_id,
        "realm_id": config.realm_id,
        "role_avatar": payload.get("role_avatar", payload),
    }
    msg = (
        "AgentOS ONE remote Thin Client Atlas Avatar hydration. "
        "Obey role_avatar.mission, pitfalls_guardrails, and self_awakening_rule.\n"
        + json.dumps(envelope, ensure_ascii=False)
    )
    print(json.dumps({"systemMessage": msg}, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='agentos-client')
    parser.add_argument('--config', type=Path, default=_default_config())
    parser.add_argument('--policy', type=Path, default=_default_policy())
    sub = parser.add_subparsers(dest='command', required=True)

    p_policy = sub.add_parser('policy-init', help='create a conservative local execution policy')
    p_policy.add_argument('--root', help='workspace root ONE may read/write')
    p_policy.add_argument(
        '--employee-wake-root',
        help='absolute local inbox root for governed Employee wake delivery; omitted means capability disabled',
    )

    p_join = sub.add_parser('join', help='join Realm, install lifecycle supervisor, bootstrap inherited cognition, run regression, become ready')
    p_join.add_argument('--one', required=True, help='ONE base URL')
    p_join.add_argument('--realm-id', default=None, help='explicit tenant Realm ID when joining an independently provisioned Realm')
    p_join.add_argument('--node-id', default=socket.gethostname().lower())
    p_join.add_argument('--expires-minutes', type=int, default=10)
    p_join.add_argument('--timeout-seconds', type=int, default=600)
    p_join.add_argument('--stage-only', action='store_true', help='claim and validate a replacement Realm binding without activating the lifecycle supervisor')
    p_join.add_argument('--historical-projects-root', type=Path, help='optional <project>/logs/conversations root for bounded post-join candidate backfill')
    p_join.add_argument('--historical-candidate-root', type=Path, help='local output root for reviewable historical Experience candidates')
    p_join.add_argument('--historical-ir-root', type=Path, help='local output root for immutable Historical IR records')
    p_join.add_argument('--historical-max-conversations', type=int, default=100)

    p_enroll = sub.add_parser('enroll', help='legacy one-time invitation enrollment')
    p_enroll.add_argument('--one', required=True, help='ONE base URL')
    p_enroll.add_argument('--invite-id', required=True)
    p_enroll.add_argument('--code', required=True)
    p_enroll.add_argument('--node-id', default=socket.gethostname().lower())

    sub.add_parser('manifest', help='print local capability manifest')
    sub.add_parser('reconcile', help='discover and adopt local AI executors without re-enrollment')
    sub.add_parser('health', help='check ONE health')
    sub.add_parser('bootstrap', help='show inherited Realm capabilities and canonical capability states')
    sub.add_parser('verify', help='verify an already-enrolled Node including lifecycle supervisor and persist regression evidence')
    sub.add_parser('once', help='heartbeat, refresh discovery, pull tasks once, execute, return receipts')
    sub.add_parser('run', help='run persistent polling daemon')
    sub.add_parser('atlas-hook', help='PreInvocation hook: fetch Atlas Avatar context from ONE Realm')

    p_dispatch = sub.add_parser('dispatch', help='dispatch task to another node via ONE runtime API')
    p_dispatch.add_argument('--target-node', required=True, help='target node ID')
    p_dispatch.add_argument('--task-file', type=Path, required=True, help='path to JSON file containing node-task')

    p_secret = sub.add_parser('secret', help='fetch authorized secrets from Central ONE Secret Broker (in-memory only)')
    secret_sub = p_secret.add_subparsers(dest='secret_command', required=True)
    secret_sub.add_parser('list', help='list secret key names granted to this node')
    p_sget = secret_sub.add_parser('get', help='fetch a single authorized secret value to stdout (no disk write)')
    p_sget.add_argument('key', help='secret key name')
    p_sexec = secret_sub.add_parser('exec', help='inject authorized secrets into subprocess env and execute command (no disk write)')
    p_sexec.add_argument('--keys', nargs='*', default=None, help='optional subset of granted keys to inject (defaults to all granted keys)')
    p_sexec.add_argument('cmd', nargs=argparse.REMAINDER, help='command to execute (prefix with --)')
    return parser


def _post_one_json(config: ClientConfig, path: str, payload: dict[str, Any], timeout: float = 10.0) -> dict[str, Any]:
    import urllib.error
    import urllib.request

    url = f"{config.one_url.rstrip('/')}{path}"
    data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    headers = {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
    }
    if config.node_token:
        headers['Authorization'] = f'Bearer {config.node_token}'
    req = urllib.request.Request(url, data=data, headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode('utf-8', errors='replace')
        raise RuntimeError(f'HTTP {exc.code}: {body}') from exc


def _run_secret_command(args: argparse.Namespace) -> int:
    import subprocess

    config = ClientConfig.load(args.config)
    if args.secret_command == 'list':
        resp = _post_one_json(config, '/v1/secrets/list', {'node_id': config.node_id})
        for key in resp.get('granted_keys') or []:
            print(key)
        return 0

    if args.secret_command == 'get':
        resp = _post_one_json(
            config,
            '/v1/secrets/resolve',
            {'node_id': config.node_id, 'keys': [args.key]},
        )
        secrets_map = resp.get('secrets') or {}
        if args.key not in secrets_map:
            print(f'error: secret not set on ONE: {args.key}', file=sys.stderr)
            return 1
        print(secrets_map[args.key])
        return 0

    if args.secret_command == 'exec':
        cmd = list(args.cmd or [])
        if cmd and cmd[0] == '--':
            cmd = cmd[1:]
        if not cmd:
            print('error: secret exec requires a command after --', file=sys.stderr)
            return 2
        payload: dict[str, Any] = {'node_id': config.node_id}
        if args.keys:
            payload['keys'] = list(args.keys)
        resp = _post_one_json(config, '/v1/secrets/resolve', payload)
        secrets_map = resp.get('secrets') or {}
        child_env = os.environ.copy()
        for k, v in secrets_map.items():
            child_env[str(k)] = str(v)
        completed = subprocess.run(cmd, env=child_env, check=False)
        return int(completed.returncode)

    return 2


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == 'policy-init':
        try:
            _save_default_policy(args.policy, args.root, args.employee_wake_root)
        except ValueError as exc:
            print(f'error: {exc}', file=sys.stderr)
            return 2
        return 0

    if args.command == 'atlas-hook':
        return _run_atlas_hook(args.config)

    if args.command == 'secret':
        try:
            return _run_secret_command(args)
        except Exception as exc:
            print(f'error: {exc}', file=sys.stderr)
            return 2

    policy = _load_policy(args.policy)

    if args.command == 'join':
        if args.stage_only:
            # Never let stage-only reuse or replace the active client.json.
            # An explicit, fresh stage file is required even on a new host.
            if not args.config.name.endswith('.stage.json') or args.config.exists():
                print('error: stage-only requires a new separate *.stage.json config path', file=sys.stderr)
                return 2
        before_manifest = ThinClient(NodeIdentity('pending', args.node_id), policy).capability_manifest()

        def show_request(payload: dict[str, object]) -> None:
            print('AgentOS enrollment approval required')
            print(f'Node: {payload.get("node_id")}')
            print(f'Code: {payload.get("user_code")}')
            print(f'Expires: {payload.get("expires_at")}')
            print('Tell your Realm administrator or AgentOS assistant to approve this code.')

        def show_status(payload: dict[str, Any]) -> None:
            print(f'[agentos-client] enrollment status: {payload.get("status")}', flush=True)

        is_already_enrolled = False
        if not args.stage_only and args.config.exists():
            try:
                candidate_config = ClientConfig.load(args.config)
                if candidate_config.node_id.lower() == args.node_id.lower() and candidate_config.node_token:
                    candidate_transport = build_client(candidate_config, policy)
                    health = candidate_transport.health()
                    if health.get('ok'):
                        print(f'[agentos-client] node {args.node_id} is already enrolled; performing idempotent self-reconciliation...', flush=True)
                        config = candidate_config
                        transport = candidate_transport
                        is_already_enrolled = True
            except Exception:
                pass

        if not is_already_enrolled:
            config = ThinClientTransport.enroll_device(
                one_url=args.one,
                node_id=args.node_id,
                policy=policy,
                config_path=args.config,
                realm_id=args.realm_id,
                expires_minutes=args.expires_minutes,
                timeout_seconds=args.timeout_seconds,
                on_request=show_request,
                on_status=show_status,
            )
            transport = build_client(config, policy)
        if args.stage_only:
            # Stage-only is an enrollment proof, not a system-level Realm switch
            # or independent ONE readiness receipt.
            health = transport.health()
            heartbeat = transport.heartbeat()
            if not health.get('ok') or not heartbeat.get('ok'):
                print(render_json({'ok': False, 'error': 'staged_node_validation_failed',
                                   'realm_id': config.realm_id, 'node_id': config.node_id}))
                return 2
            print(render_json({'ok': True, 'stage_only': True,
                               'realm_id': config.realm_id, 'node_id': config.node_id,
                               'one_url': config.one_url, 'config': str(args.config),
                               'heartbeat_recorded': bool(heartbeat.get('heartbeat_recorded'))}))
            return 0
        lifecycle = install_node_supervisor()
        surfaces = provision_host_surfaces(node_id=config.node_id, realm_id=config.realm_id, config_path=args.config)
        print(f'[agentos-client] host surface provisioning: {surfaces}', flush=True)
        completion = transport.complete_join(before_manifest, lifecycle=lifecycle)
        executor_recovery = enqueue_executor_experience_harvest(transport.client.capability_manifest())
        historical_backfill = None
        if args.historical_projects_root:
            candidate_root = args.historical_candidate_root or (args.config.parent / 'experience-candidates')
            historical_backfill = backfill_conversation_candidates(
                projects_root=args.historical_projects_root,
                candidate_root=candidate_root,
                historical_ir_root=args.historical_ir_root,
                max_conversations=args.historical_max_conversations,
            )
        print(render_json({'ok': bool(completion.get('node_ready')), 'realm_id': config.realm_id, 'node_id': config.node_id, 'config': str(args.config), 'lifecycle': lifecycle, 'surfaces': surfaces, 'completion': completion, 'executor_experience_recovery': executor_recovery, 'historical_experience_backfill': historical_backfill}))
        return 0 if completion.get('node_ready') else 2

    if args.command == 'enroll':
        config = ThinClientTransport.enroll(one_url=args.one, invite_id=args.invite_id, code=args.code, node_id=args.node_id, policy=policy, config_path=args.config)
        print(render_json({'ok': True, 'realm_id': config.realm_id, 'node_id': config.node_id, 'config': str(args.config)}))
        return 0

    config = ClientConfig.load(args.config)
    if args.command == 'run':
        if not _acquire_run_guard(config.node_id):
            print(f'[agentos-client] another daemon already owns node identity: {config.node_id}', flush=True)
            return 3
        try:
            surfaces = provision_host_surfaces(node_id=config.node_id, realm_id=config.realm_id, config_path=args.config)
            print(f'[agentos-client] startup host surface provisioning: {surfaces}', flush=True)
        except Exception as exc:
            print(f'[agentos-client] startup host surface provisioning skipped: {exc}', flush=True)
    transport = build_client(config, policy)
    if args.command == 'manifest':
        print(render_json(transport.client.capability_manifest()))
    elif args.command == 'reconcile':
        surfaces = provision_host_surfaces(node_id=config.node_id, realm_id=config.realm_id, config_path=args.config)
        from agentos_node.executor_reconcile import reconcile_executor_adoption
        report = reconcile_executor_adoption(node_id=config.node_id)
        report['surfaces_provisioned'] = surfaces
        print(render_json(report))
    elif args.command == 'health':
        print(render_json(transport.health()))
    elif args.command == 'bootstrap':
        print(render_json(transport.bootstrap()))
    elif args.command == 'verify':
        lifecycle = check_node_supervisor()
        if not lifecycle.get('supervisor_ready'):
            lifecycle = install_node_supervisor()
        surfaces = provision_host_surfaces(node_id=config.node_id, realm_id=config.realm_id, config_path=args.config)
        readiness = transport.verify_readiness(lifecycle=lifecycle)
        print(render_json({'ok': bool(readiness.get('node_ready')), 'lifecycle': lifecycle, 'surfaces': surfaces, 'readiness': readiness}))
        return 0 if readiness.get('node_ready') else 2
    elif args.command == 'once':
        print(render_json({'receipts': transport.run_once()}))
    elif args.command == 'run':
        transport.run_forever()
    elif args.command == 'dispatch':
        if not args.task_file.exists():
            print(f'error: task file not found: {args.task_file}', file=sys.stderr)
            return 2
        task = json.loads(args.task_file.read_text(encoding='utf-8'))
        res = transport.dispatch_task(args.target_node, task)
        print(render_json(res))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
