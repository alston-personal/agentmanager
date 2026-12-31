from __future__ import annotations

import json
import os
import re
import secrets
from pathlib import Path
from typing import Any

from agent_core.realm_fabric import RealmFabricStore
from agent_core.runtime_ota import ALLOWED_SOURCE_REFS, RuntimeOTAPolicyStore


CONTROLLER_ACTION_CAPABILITY = {
    'agent.surface.inspect': 'agent.surface.inspect',
    'agent.session.discover': 'agent.session.discover',
    'agent.session.inspect': 'agent.session.inspect',
    'agent.context.harvest': 'agent.context.harvest',
    'desktop.session.inspect': 'desktop.session.inspect',
    'desktop.windows.inspect': 'desktop.windows.inspect',
    'desktop.screenshot': 'desktop.screenshot',
    'desktop.preview.capture': 'desktop.preview.capture',
    'desktop.open_url': 'desktop.open_url',
    'desktop.window.stage': 'desktop.windows.tile',
    'desktop.pointer.click': 'desktop.mouse',
    'desktop.text.insert': 'desktop.keyboard',
    'desktop.key.press': 'desktop.keyboard',
    'node.runtime.converge': 'shell.exec',
    'node.ssh.inspect': 'node.ssh.inspect',
    'node.ssh.recover': 'node.ssh.recover',
    'node.runner.inspect': 'node.runner.inspect',
    'node.runner.recover': 'node.runner.recover',
    'shell.exec': 'shell.exec',
    'process.exec': 'shell.exec',
    'filesystem.read': 'filesystem.read',
    'filesystem.write': 'filesystem.write',
    'filesystem.patch': 'filesystem.write',
    'filesystem.search': 'filesystem.read',
    'git.status': 'shell.exec',
    'git.diff': 'shell.exec',
    'test.run': 'shell.exec',
}


class ControllerService:
    """Governed controller-side facade for ONE."""

    def __init__(self, fabric: RealmFabricStore, ota_policy: RuntimeOTAPolicyStore | None = None, executor_job_dispatcher: Any | None = None):
        self.fabric = fabric
        self.ota_policy = ota_policy or RuntimeOTAPolicyStore()
        self._executor_job_dispatcher = executor_job_dispatcher

    def _executor_dispatcher(self):
        if self._executor_job_dispatcher is None:
            from agentos_node.executor_job_action_relay import ActionRelayExecutorJobDispatcher
            self._executor_job_dispatcher = ActionRelayExecutorJobDispatcher()
        return self._executor_job_dispatcher

    def realm(self) -> dict[str, Any]:
        node_map = self.nodes()
        return {
            'schema': 'agentos.controller-realm/v0.1',
            'realm_id': node_map.get('realm_id'),
            'node_count': node_map.get('node_count', 0),
            'online_node_count': node_map.get('online_node_count', 0),
            'realm_capabilities': list(node_map.get('realm_capabilities') or []),
            'realm_tool_presence': list(node_map.get('realm_tool_presence') or []),
            'realm_surface_providers': list(node_map.get('realm_surface_providers') or []),
            'runtime_ota': self.ota_policy.load(),
            'runtime_converged_count': node_map.get('runtime_converged_count', 0),
            'runtime_drifted_count': node_map.get('runtime_drifted_count', 0),
            'runtime_unknown_count': node_map.get('runtime_unknown_count', 0),
        }

    def nodes(self) -> dict[str, Any]:
        return self.fabric.node_registry.node_map()

    def scheduler(self) -> dict[str, Any]:
        """Read-only structured projection of the AgentOS role scheduler.

        The scheduler owns execution state outside the Realm Fabric registry, so
        the controller projects only bounded operational metadata: worker role,
        state, current typed action, priority, declared locks, queue depth and
        recent failure classifications. File paths and raw worker output are
        deliberately excluded.
        """
        data_root = Path(os.environ.get('AGENTOS_DATA_ROOT') or os.environ.get('AGENT_DATA_ROOT', '/home/ubuntu/agent-data'))
        status_path = data_root / 'runtime' / 'bootstrap-scheduler' / 'status.json'
        incident_root = data_root / 'runtime' / 'bootstrap-scheduler' / 'incidents'

        try:
            raw = json.loads(status_path.read_text(encoding='utf-8')) if status_path.exists() else {}
        except (OSError, json.JSONDecodeError):
            raw = {}
        workers_raw = raw.get('workers') if isinstance(raw.get('workers'), dict) else {}
        workers: dict[str, Any] = {}
        lock_holders: dict[str, str] = {}
        for worker_id, row in sorted(workers_raw.items()):
            if not isinstance(row, dict):
                continue
            current_raw = row.get('current_job') if isinstance(row.get('current_job'), dict) else None
            current = None
            if current_raw is not None:
                locks = [str(item)[:128] for item in (current_raw.get('locks') or []) if isinstance(item, str)]
                current = {
                    'request_id': str(current_raw.get('request_id') or '')[:160] or None,
                    'action': str(current_raw.get('action') or '')[:160] or None,
                    'priority': str(current_raw.get('priority') or '')[:32] or None,
                    'locks': locks,
                }
                for lock_key in locks:
                    lock_holders.setdefault(lock_key, str(worker_id)[:128])
            workers[str(worker_id)[:128]] = {
                'role': str(row.get('role') or '')[:32] or None,
                'state': str(row.get('state') or 'unknown')[:32],
                'heartbeat': str(row.get('heartbeat') or '')[:64] or None,
                'current_job': current,
            }

        queue_raw = raw.get('queue_depth') if isinstance(raw.get('queue_depth'), dict) else {}
        queue_depth = {
            role: max(0, int(queue_raw.get(role) or 0))
            for role in ('control', 'social', 'gui', 'build')
        }

        incidents: list[dict[str, Any]] = []
        if incident_root.exists():
            try:
                paths = sorted(incident_root.glob('*.json'), key=lambda path: path.stat().st_mtime, reverse=True)
            except OSError:
                paths = []
            for path in paths[:20]:
                try:
                    row = json.loads(path.read_text(encoding='utf-8'))
                except (OSError, json.JSONDecodeError):
                    continue
                if not isinstance(row, dict):
                    continue
                incidents.append({
                    'project': str(row.get('project') or '')[:80] or None,
                    'request_id': str(row.get('request_id') or '')[:160] or None,
                    'action': str(row.get('action') or '')[:160] or None,
                    'priority': str(row.get('priority') or '')[:32] or None,
                    'requested_capabilities': [
                        str(item)[:128] for item in (row.get('requested_capabilities') or [])
                        if isinstance(item, str)
                    ][:32],
                    'preferred_node': str(row.get('preferred_node') or '')[:128] or None,
                    'failure_class': str(row.get('failure_class') or '')[:64] or None,
                    'fallback_attempted': bool(row.get('fallback_attempted')),
                    'receipt_required': bool(row.get('receipt_required')),
                    'observed_at': str(row.get('observed_at') or '')[:64] or None,
                })

        relevant_caps = {
            'threads.gui.read', 'threads.gui.write', 'threads.api.read',
            'browser.gui', 'browser.cdp', 'desktop.open_url', 'node.runtime.converge',
        }
        failover_candidates = []
        for node in self.nodes().get('nodes') or []:
            if not isinstance(node, dict) or node.get('role') != 'client':
                continue
            caps = sorted(relevant_caps.intersection(set(node.get('capabilities') or [])))
            if caps or node.get('node_id') in {'mbpr', 'vopc5750', 'oracle-exec'}:
                failover_candidates.append({
                    'node_id': str(node.get('node_id') or '')[:128],
                    'status': str(node.get('status') or 'unknown')[:32],
                    'platform': str(node.get('platform') or '')[:64] or None,
                    'capabilities': caps,
                })

        return {
            'schema': 'agentos.runner-pool/v1',
            'node': str(raw.get('node') or 'oracle')[:128],
            'updated_at': str(raw.get('updated_at') or '')[:64] or None,
            'worker_count': len(workers),
            'busy_worker_count': sum(1 for row in workers.values() if row.get('state') == 'running'),
            'queue_depth': queue_depth,
            'workers': workers,
            'lock_holders': lock_holders,
            'recent_incidents': incidents,
            'failover_candidates': failover_candidates,
        }

    def node(self, node_id: str) -> dict[str, Any]:
        node_id = str(node_id or '').strip()
        if not node_id:
            raise ValueError('node_id is required')
        node = next((item for item in self.nodes().get('nodes') or [] if item.get('node_id') == node_id), None)
        if node is None:
            raise KeyError(node_id)
        return node

    @staticmethod
    def _maintenance_cwd(node: dict[str, Any]) -> str:
        roots = node.get('workspace_roots') or {}
        readable = roots.get('readable') if isinstance(roots, dict) else None
        if not isinstance(readable, list):
            raise ValueError('node does not advertise readable workspace roots')
        candidates = [str(item).strip() for item in readable if str(item).strip()]
        if not candidates:
            raise ValueError('node does not advertise readable workspace roots')
        return candidates[0]

    def _existing_task(self, task_id: str) -> dict[str, Any] | None:
        data = self.fabric.load()
        receipt = (data.get('receipts') or {}).get(task_id)
        if isinstance(receipt, dict):
            return {'state': 'completed', 'node_id': receipt.get('node_id'), 'action': receipt.get('action'), 'queued_at': None}
        for queued_node_id, queue in (data.get('tasks') or {}).items():
            for task in queue or []:
                if isinstance(task, dict) and task.get('task_id') == task_id:
                    return {
                        'state': 'queued',
                        'node_id': queued_node_id,
                        'action': task.get('controller_action') or task.get('action'),
                        'queued_at': task.get('queued_at'),
                    }
        return None

    @staticmethod
    def _runtime_convergence_task(
        task_id: str,
        source_commit: str,
        source_ref: str = 'core/integration',
        *,
        cwd: str,
        platform_name: str,
    ) -> dict[str, Any]:
        if not re.fullmatch(r'[0-9a-f]{40}', source_commit):
            raise ValueError('source_commit must be a 40-character lowercase git SHA')
        if source_ref not in ALLOWED_SOURCE_REFS:
            raise ValueError('source_ref is not allowlisted')
        if not str(cwd or '').strip():
            raise ValueError('runtime convergence cwd is required')

        platform_name = str(platform_name or '').strip()
        if platform_name == 'Windows':
            script = r'''$ErrorActionPreference='Stop'
$install=Join-Path $env:LOCALAPPDATA 'AgentOS'
$state=Join-Path $install 'state'
if(-not(Test-Path (Join-Path $state 'client.json'))){ $state=Join-Path $HOME '.agentos' }
$versions=Join-Path $install 'versions'
$candidate=Join-Path $versions 'SOURCE_COMMIT'
$provPath=Join-Path $install 'runtime-provenance.json'
$currentFile=Join-Path $install 'current.json'
$lkgFile=Join-Path $install 'last-known-good.json'
$launcher=Join-Path $install 'agentos-client.cmd'
New-Item -ItemType Directory -Force -Path $versions,$state | Out-Null

# Resolve working Python executable and parent client PID without WMI (survives wedged Winmgmt)
$pyExe=''
$pyCands=New-Object System.Collections.Generic.List[string]
foreach($cand in @('python','python3')){
  $cmd=Get-Command $cand -ErrorAction SilentlyContinue
  if($cmd -and $cmd.Source -and $cmd.Source -notmatch 'WindowsApps'){ $pyCands.Add([string]$cmd.Source) }
}
foreach($pat in @("$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe","$env:ProgramFiles\Python3*\python.exe")){
  Get-ChildItem -Path $pat -File -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | ForEach-Object { $pyCands.Add($_.FullName) }
}
foreach($c in ($pyCands | Select-Object -Unique)){
  if($c -and (Test-Path -LiteralPath $c)){ $pyExe=$c; break }
}
if(-not $pyExe -or -not(Test-Path -LiteralPath $pyExe)){ throw 'python_executable_missing' }

$parentClientPid=0
$ppidPy=@'
import ctypes, os
from ctypes import wintypes

TH32CS_SNAPPROCESS = 0x00000002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ('dwSize', wintypes.DWORD),
        ('cntUsage', wintypes.DWORD),
        ('th32ProcessID', wintypes.DWORD),
        ('th32DefaultHeapID', ctypes.c_size_t),
        ('th32ModuleID', wintypes.DWORD),
        ('cntThreads', wintypes.DWORD),
        ('th32ParentProcessID', wintypes.DWORD),
        ('pcPriClassBase', ctypes.c_long),
        ('dwFlags', wintypes.DWORD),
        ('szExeFile', wintypes.WCHAR * 260),
    ]

k32 = ctypes.WinDLL('kernel32', use_last_error=True)
snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
ppid_map, name_map = {}, {}
if snap not in (-1, 0):
    try:
        pe = PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if k32.Process32FirstW(snap, ctypes.byref(pe)):
            while True:
                ppid_map[int(pe.th32ProcessID)] = int(pe.th32ParentProcessID)
                name_map[int(pe.th32ProcessID)] = str(pe.szExeFile)
                if not k32.Process32NextW(snap, ctypes.byref(pe)):
                    break
    finally:
        k32.CloseHandle(snap)

cur = os.getpid()
found_pid, found_exe = 0, ''
for _ in range(8):
    cur = ppid_map.get(cur, 0)
    if not cur:
        break
    if name_map.get(cur, '').lower() in ('python.exe', 'pythonw.exe'):
        found_pid = cur
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, cur)
        if h:
            try:
                buf = ctypes.create_unicode_buffer(1024)
                sz = wintypes.DWORD(1024)
                if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(sz)):
                    found_exe = buf.value
            finally:
                k32.CloseHandle(h)
        break
print(f'{found_pid}|{found_exe}')
'@
try{
  $ppidInfo=(& $pyExe -c $ppidPy | Select-Object -Last 1).Trim()
  $parts=$ppidInfo.Split('|',2)
  if($parts.Count -ge 1 -and $parts[0] -match '^\d+$'){ $parentClientPid=[int]$parts[0] }
  if($parts.Count -ge 2 -and $parts[1] -and (Test-Path -LiteralPath $parts[1])){ $pyExe=$parts[1] }
}catch{}

# Download immutable commit archive and selectively extract only agentos_node/ and agent_core/ via Python zipfile
$tmpRoot=Join-Path $env:TEMP ('agentos-ota-SOURCE_COMMIT-'+(Get-Date).ToUniversalTime().ToString('yyyyMMddHHmmss'))
$zipPath=Join-Path $tmpRoot 'repo.zip'
$archiveUrl='https://github.com/alston-personal/agentmanager/archive/SOURCE_COMMIT.zip'
New-Item -ItemType Directory -Force -Path $tmpRoot | Out-Null
$extractPy=@'
import os, shutil, sys, urllib.request, zipfile
from pathlib import Path

url, zip_path, dest_dir = sys.argv[1], sys.argv[2], Path(sys.argv[3])
req = urllib.request.Request(url, headers={'Cache-Control': 'no-cache', 'User-Agent': 'AgentOS-OTA/1.0'})
with urllib.request.urlopen(req, timeout=60) as resp, open(zip_path, 'wb') as out:
    shutil.copyfileobj(resp, out)

if dest_dir.exists():
    shutil.rmtree(dest_dir, ignore_errors=True)
dest_dir.mkdir(parents=True, exist_ok=True)
dest_resolved = dest_dir.resolve()

with zipfile.ZipFile(zip_path, 'r') as zf:
    for info in zf.infolist():
        if info.is_dir():
            continue
        parts = info.filename.split('/', 1)
        if len(parts) < 2:
            continue
        rel = parts[1]
        if not (rel.startswith('agentos_node/') or rel.startswith('agent_core/')):
            continue
        rel_path = Path(rel)
        if rel_path.is_absolute() or '..' in rel_path.parts:
            raise SystemExit(f'unsafe_zip_member:{info.filename}')
        target = (dest_dir / rel_path).resolve()
        if not str(target).startswith(str(dest_resolved) + os.sep):
            raise SystemExit(f'unsafe_zip_target:{info.filename}')
        target.parent.mkdir(parents=True, exist_ok=True)
        with zf.open(info, 'r') as src, open(target, 'wb') as dst:
            shutil.copyfileobj(src, dst)
'@
try{
  & $pyExe -c $extractPy $archiveUrl $zipPath $candidate
  if($LASTEXITCODE -ne 0){ throw 'archive_selective_extract_failed' }
  foreach($req in @('agentos_node/runtime_provenance.py','agentos_node/client_cli.py')){
    if(-not(Test-Path -LiteralPath (Join-Path $candidate ($req -replace '/','\\')))){ throw "missing $req in archive" }
  }
}finally{
  Remove-Item -Recurse -Force $tmpRoot -ErrorAction SilentlyContinue
}

# Pre-cutover import check; fail before mutating active runtime
$env:PYTHONPATH=$candidate
& $pyExe -c "import agentos_node.thin_client,agentos_node.client_cli,agentos_node.thin_client_transport; print('candidate_import=PASS')"
if($LASTEXITCODE -ne 0){
  Remove-Item -Recurse -Force $candidate -ErrorAction SilentlyContinue
  throw 'candidate_import_failed'
}

# Persist Last-Known-Good snapshot for automatic rollback if restart fails
$hasFlat=(Test-Path -LiteralPath (Join-Path $install 'agentos_node'))
$prevProv=$null
if(Test-Path -LiteralPath $provPath){
  try{ $prevProv=Get-Content -Raw -LiteralPath $provPath | ConvertFrom-Json }catch{}
}
$lkgPath=''
$lkgCommit='unknown'
if($prevProv){
  if($prevProv.source_commit){ $lkgCommit=[string]$prevProv.source_commit }
  if($prevProv.path -and (Test-Path -LiteralPath (Join-Path ([string]$prevProv.path) 'agentos_node'))){
    $lkgPath=[string]$prevProv.path
  }
}
if(-not $lkgPath -and $hasFlat){
  $lkgPath=Join-Path $versions ('lkg-'+(Get-Date).ToUniversalTime().ToString('yyyyMMddHHmmss'))
  New-Item -ItemType Directory -Force -Path $lkgPath | Out-Null
  Copy-Item -Recurse -Force (Join-Path $install 'agentos_node') (Join-Path $lkgPath 'agentos_node')
}
$lkgRecord=[ordered]@{
  schema='agentos.thin-client-runtime/v0.1'
  source_ref=$(if($prevProv -and $prevProv.source_ref){[string]$prevProv.source_ref}else{'unknown'})
  source_commit=$lkgCommit
  path=$lkgPath
  has_flat=$hasFlat
  recorded_at=(Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
  status='last-known-good'
}
[System.IO.File]::WriteAllText($lkgFile,($lkgRecord | ConvertTo-Json -Depth 6),(New-Object System.Text.UTF8Encoding($false)))

# Sync flat install layout if present (VO10005870), and always point launcher + provenance to $candidate
if($hasFlat){
  $flatPkg=Join-Path $install 'agentos_node'
  $flatBak=Join-Path $install 'agentos_node.ota_bak'
  Remove-Item -Recurse -Force $flatBak -ErrorAction SilentlyContinue
  Copy-Item -Recurse -Force (Join-Path $candidate 'agentos_node') $flatBak
  Remove-Item -Recurse -Force $flatPkg -ErrorAction SilentlyContinue
  Move-Item -Force $flatBak $flatPkg
}
$cmdLines=@(
  '@echo off'
  'set "PYTHONSAFEPATH=1"'
  ('cd /d "{0}"' -f $candidate)
  ('set "PYTHONPATH={0}"' -f $candidate)
  ('set "AGENTOS_CLIENT_HOME={0}"' -f $state)
  ('set "AGENTOS_RUNTIME_PROVENANCE={0}"' -f $provPath)
  ('"{0}" -m agentos_node.client_cli %*' -f $pyExe)
)
[System.IO.File]::WriteAllText($launcher,($cmdLines -join "`r`n")+"`r`n",[System.Text.Encoding]::ASCII)

$prov=[ordered]@{
  schema='agentos.thin-client-runtime/v0.1'
  source_ref='SOURCE_REF'
  source_commit='SOURCE_COMMIT'
  path=$candidate
  provenance_path=$provPath
  installed_at=(Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
  install_mode='controller-single-owner-converge'
} | ConvertTo-Json -Depth 6
[System.IO.File]::WriteAllText($provPath,$prov,(New-Object System.Text.UTF8Encoding($false)))
[System.IO.File]::WriteAllText($currentFile,$prov,(New-Object System.Text.UTF8Encoding($false)))
$candProvPath=Join-Path $candidate 'runtime-provenance.json'
[System.IO.File]::WriteAllText($candProvPath,$prov,(New-Object System.Text.UTF8Encoding($false)))
Get-ChildItem -Path $install -Filter 'agentos-thin-client-hidden.ps1' -Recurse -ErrorAction SilentlyContinue | ForEach-Object {
  try{
    $hTxt=Get-Content -Raw -LiteralPath $_.FullName
    if($hTxt -match 'current\.json' -and $hTxt -notmatch 'PYTHONSAFEPATH' -and $hTxt.Contains('$env:PYTHONPATH=$runtime')){
      $nl="`r`n"
      $repl='Set-Location -LiteralPath $runtime'+$nl+'$env:PYTHONSAFEPATH="1"'+$nl+'$env:PYTHONPATH=$runtime'
      $patched=$hTxt.Replace('$env:PYTHONPATH=$runtime',$repl)
      [System.IO.File]::WriteAllText($_.FullName,$patched,(New-Object System.Text.UTF8Encoding($false)))
    }
  }catch{}
}

$taskName='AgentOS Thin Client'
$watchdogName='AgentOS Thin Client Watchdog'
$ErrorActionPreference='Continue'
& schtasks.exe /Query /TN $taskName >$null 2>&1
$hasTask=($LASTEXITCODE -eq 0)
& schtasks.exe /Query /TN $watchdogName >$null 2>&1
$hasWatchdog=($LASTEXITCODE -eq 0)
$ErrorActionPreference='Stop'
$convergeScript=Join-Path $install 'agentos-runtime-converge.ps1'
$statusPath=Join-Path $install 'runtime-convergence.json'
$body=@'
$ErrorActionPreference='Stop'
Start-Sleep -Seconds 10
$taskName='AgentOS Thin Client'
$watchdogName='AgentOS Thin Client Watchdog'
$statusPath='STATUS_PATH'
$install='INSTALL_PATH'
$candidate='CANDIDATE_PATH'
$stateDir='STATE_PATH'
$provPath='PROV_PATH'
$currentFile='CURRENT_PATH'
$lkgFile='LKG_PATH'
$launcher='LAUNCHER_PATH'
$pyExe='PY_EXE'
$parentPid=[int]'PARENT_PID'
$hasTask=('HAS_TASK' -eq '1')
$hasWatchdog=('HAS_WATCHDOG' -eq '1')

$wmiJob=Start-Job -ScriptBlock {
  Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    $_.Name -match '^pythonw?\.exe$' -and
    $_.CommandLine -match '(?i)-m\s+agentos_node\.client_cli\s+run(?:\s|$)'
  } | Select-Object ProcessId
}
$wmiOk=$false
$old=@()
if(Wait-Job $wmiJob -Timeout 4){
  $wmiOk=$true
  $old=@(Receive-Job $wmiJob -ErrorAction SilentlyContinue)
  Remove-Job $wmiJob -Force -ErrorAction SilentlyContinue
}

if($hasTask){
  $ErrorActionPreference='Continue'
  & schtasks.exe /End /TN $taskName >$null 2>&1
  $ErrorActionPreference='Stop'
}
Start-Sleep -Seconds 2
foreach($proc in $old){ Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue }
if($parentPid -gt 0){ Stop-Process -Id $parentPid -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 3
$restartAt=(Get-Date).AddSeconds(-2)
$restartEpoch=[DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - 1
$hbFile=Join-Path $stateDir 'heartbeat.json'
$hbFresh=$false
$state='HiddenProcess'
if($hasTask){
  if($wmiOk){
    Start-ScheduledTask -TaskName $taskName
  }else{
    $ErrorActionPreference='Continue'
    & schtasks.exe /Run /TN $taskName >$null 2>&1
    $ErrorActionPreference='Stop'
  }
  $state='Unknown'
  for($i=0;$i -lt 15;$i++){
    Start-Sleep -Seconds 2
    if(Test-Path -LiteralPath $hbFile){
      try{
        $hb=Get-Content -Raw -LiteralPath $hbFile | ConvertFrom-Json
        if([double]$hb.recorded_at_epoch -ge $restartEpoch){ $hbFresh=$true; $state='Running'; break }
      }catch{}
    }
    if($wmiOk){
      $state=[string](Get-ScheduledTask -TaskName $taskName -ErrorAction Stop).State
      if($state -eq 'Running'){ break }
    }else{
      try{
        $sched=New-Object -ComObject Schedule.Service
        $sched.Connect()
        $tState=[int]$sched.GetFolder('\').GetTask($taskName).State
        if($tState -eq 4){ $state='Running' }
      }catch{}
    }
  }
}else{
  $env:PYTHONSAFEPATH='1'
  $env:PYTHONPATH=$candidate
  $env:AGENTOS_CLIENT_HOME=$stateDir
  $env:AGENTOS_RUNTIME_PROVENANCE=$provPath
  Start-Process -FilePath $pyExe -WindowStyle Hidden -WorkingDirectory $candidate -ArgumentList @('-m','agentos_node.client_cli','run')
  for($i=0;$i -lt 10;$i++){
    Start-Sleep -Seconds 2
    if(Test-Path -LiteralPath $hbFile){
      try{
        $hb=Get-Content -Raw -LiteralPath $hbFile | ConvertFrom-Json
        if([double]$hb.recorded_at_epoch -ge $restartEpoch){ $hbFresh=$true; break }
      }catch{}
    }
  }
}
$clients=@()
if($wmiOk){
  $cJob=Start-Job -ScriptBlock {
    Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
      $_.Name -match '^pythonw?\.exe$' -and
      $_.CommandLine -match '(?i)-m\s+agentos_node\.client_cli\s+run(?:\s|$)'
    } | Select-Object ProcessId
  }
  if(Wait-Job $cJob -Timeout 4){
    $clients=@(Receive-Job $cJob -ErrorAction SilentlyContinue)
    Remove-Job $cJob -Force -ErrorAction SilentlyContinue
  }
}
if($clients.Count -eq 0 -and $hbFresh){
  $clients=@([pscustomobject]@{ ProcessId=0; Source='local-heartbeat' })
}
if($clients.Count -eq 0 -and -not $wmiOk){
  $clients=@(Get-Process -Name python,pythonw -ErrorAction SilentlyContinue | Where-Object { try{ $_.Id -ne $parentPid -and $_.StartTime -ge $restartAt }catch{ $false } })
  if($clients.Count -eq 0 -and $hasTask -and $state -eq 'Running'){
    $clients=@(Get-Process -Name python,pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Id -ne $parentPid })
  }
}
$rolledBack=$false
if($clients.Count -eq 0 -and (Test-Path -LiteralPath $lkgFile)){
  $rolledBack=$true
  try{
    $lkg=Get-Content -Raw -LiteralPath $lkgFile | ConvertFrom-Json
    if($lkg.path -and (Test-Path -LiteralPath (Join-Path ([string]$lkg.path) 'agentos_node'))){
      if($lkg.has_flat){
        Remove-Item -Recurse -Force (Join-Path $install 'agentos_node') -ErrorAction SilentlyContinue
        Copy-Item -Recurse -Force (Join-Path ([string]$lkg.path) 'agentos_node') (Join-Path $install 'agentos_node')
      }
      $rbProv=[ordered]@{
        schema='agentos.thin-client-runtime/v0.1'
        source_ref=[string]$lkg.source_ref
        source_commit=[string]$lkg.source_commit
        path=[string]$lkg.path
        provenance_path=$provPath
        installed_at=(Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
        install_mode='controller-lkg-auto-rollback'
      } | ConvertTo-Json -Depth 6
      [System.IO.File]::WriteAllText($provPath,$rbProv,(New-Object System.Text.UTF8Encoding($false)))
      [System.IO.File]::WriteAllText($currentFile,$rbProv,(New-Object System.Text.UTF8Encoding($false)))
      $lkgProvPath=Join-Path ([string]$lkg.path) 'runtime-provenance.json'
      [System.IO.File]::WriteAllText($lkgProvPath,$rbProv,(New-Object System.Text.UTF8Encoding($false)))
      if($hasTask){
        if($wmiOk){
          Start-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
        }else{
          $ErrorActionPreference='Continue'
          & schtasks.exe /Run /TN $taskName >$null 2>&1
          $ErrorActionPreference='Stop'
        }
      }else{
        $env:PYTHONSAFEPATH='1'
        $env:PYTHONPATH=[string]$lkg.path
        $env:AGENTOS_CLIENT_HOME=$stateDir
        $env:AGENTOS_RUNTIME_PROVENANCE=$provPath
        Start-Process -FilePath $pyExe -WindowStyle Hidden -WorkingDirectory ([string]$lkg.path) -ArgumentList @('-m','agentos_node.client_cli','run')
      }
    }
  }catch{}
}
$converged=((-not $rolledBack) -and ($clients.Count -ge 1) -and ((-not $hasTask) -or ($state -eq 'Running')))
$result=[ordered]@{
  schema='agentos.node-runtime-convergence/v0.1'
  source_commit='SOURCE_COMMIT'
  source_ref='SOURCE_REF'
  supervisor_mode=$(if($hasTask){'scheduled-task'}else{'hidden-process'})
  wmi_available=$wmiOk
  retired_client_count=$old.Count
  managed_client_count=$clients.Count
  thin_client_task_state=$state
  watchdog_present=$hasWatchdog
  auto_rolled_back=$rolledBack
  converged=$converged
  completed_at=(Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
}
[System.IO.File]::WriteAllText($statusPath,($result | ConvertTo-Json),(New-Object System.Text.UTF8Encoding($false)))
if(-not $result.converged){ exit 4 }
'@
$body=$body.Replace('STATUS_PATH',$statusPath.Replace("'","''")).Replace('INSTALL_PATH',$install.Replace("'","''")).Replace('CANDIDATE_PATH',$candidate.Replace("'","''")).Replace('STATE_PATH',$state.Replace("'","''")).Replace('PROV_PATH',$provPath.Replace("'","''")).Replace('CURRENT_PATH',$currentFile.Replace("'","''")).Replace('LKG_PATH',$lkgFile.Replace("'","''")).Replace('LAUNCHER_PATH',$launcher.Replace("'","''")).Replace('PY_EXE',$pyExe.Replace("'","''")).Replace('PARENT_PID',[string]$parentClientPid).Replace('HAS_TASK',$(if($hasTask){'1'}else{'0'})).Replace('HAS_WATCHDOG',$(if($hasWatchdog){'1'}else{'0'})).Replace('SOURCE_COMMIT','SOURCE_COMMIT').Replace('SOURCE_REF','SOURCE_REF')
[System.IO.File]::WriteAllText($convergeScript,$body,(New-Object System.Text.UTF8Encoding($false)))
Start-Process powershell.exe -WindowStyle Hidden -ArgumentList "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$convergeScript`""
Write-Output 'agentos_runtime_converge=PASS'
Write-Output 'agentos_single_owner_convergence=DEFERRED'
Write-Output $(if($hasWatchdog){'agentos_watchdog_preserved=PASS'}else{'agentos_watchdog_preserved=NOT_REGISTERED'})
Write-Output 'agentos_source_commit=SOURCE_COMMIT'
'''.replace('SOURCE_COMMIT', source_commit).replace('SOURCE_REF', source_ref)
            return {
                'schema': 'agentos.node-task/v0.1',
                'task_id': task_id,
                'action': 'shell.exec',
                'controller_action': 'node.runtime.converge',
                'executable': 'powershell',
                'argv': ['-NoProfile', '-NonInteractive', '-Command', script],
                'cwd': str(cwd),
                'timeout_seconds': 120,
                'cognition_ids_used': [],
            }

        if platform_name == 'Linux':
            script = r'''from __future__ import annotations
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

source_commit='SOURCE_COMMIT'
source_ref='SOURCE_REF'
venv_py=Path.home()/'.local/share/AgentOS/venv/bin/python'
if venv_py.is_file():
    subprocess.run(
        [str(venv_py),'-m','pip','install','-q','--force-reinstall','--no-deps',f'git+https://github.com/alston-personal/agentmanager.git@{source_commit}'],
        check=True,
        timeout=180,
    )
    install_mode='controller-single-owner-converge-venv'
else:
    cwd=Path.cwd()
    candidates=[cwd/'AgentOS', cwd]
    repo=next((p for p in candidates if (p/'.git').exists()), None)
    if repo is None:
        raise SystemExit('agentos_linux_runtime_missing')
    subprocess.run(['git','-C',str(repo),'fetch','--no-tags','origin',source_commit],check=True,timeout=45)
    subprocess.run(['git','-C',str(repo),'checkout','--detach',source_commit],check=True,timeout=30)
    install_mode='controller-single-owner-converge'

runtime=Path.home()/'.local/share/agentos'
runtime.mkdir(parents=True,exist_ok=True)
prov={
  'schema':'agentos.thin-client-runtime/v0.1',
  'source_ref':source_ref,
  'source_commit':source_commit,
  'installed_at':datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z'),
  'install_mode':install_mode,
}
prov_path=runtime/'runtime-provenance.json'
prov_tmp=prov_path.with_name(prov_path.name+'.tmp')
prov_tmp.write_text(json.dumps(prov,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
os.replace(prov_tmp,prov_path)

helper=runtime/'agentos-runtime-converge-linux.py'
status=runtime/'runtime-convergence.json'
helper.write_text("""import json,subprocess,time
from datetime import datetime,timezone
from pathlib import Path
time.sleep(10)
unit='agentos-thin-client.service'
subprocess.run(['systemctl','--user','restart',unit],check=True,timeout=20)
state='unknown'
for _ in range(12):
    time.sleep(1)
    p=subprocess.run(['systemctl','--user','is-active',unit],capture_output=True,text=True,timeout=5)
    state=p.stdout.strip()
    if p.returncode==0 and state=='active':
        break
result={
  'schema':'agentos.node-runtime-convergence/v0.1',
  'source_commit':'SOURCE_COMMIT',
  'source_ref':'SOURCE_REF',
  'install_mode':'INSTALL_MODE',
  'thin_client_service_state':state,
  'converged':state=='active',
  'completed_at':datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z'),
}
Path('STATUS_PATH').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\\n',encoding='utf-8')
raise SystemExit(0 if result['converged'] else 4)
""".replace('SOURCE_COMMIT',source_commit).replace('SOURCE_REF',source_ref).replace('INSTALL_MODE',install_mode).replace('STATUS_PATH',str(status)),encoding='utf-8')
subprocess.Popen([sys.executable,str(helper)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True,close_fds=True)
print('agentos_runtime_converge=PASS')
print('agentos_single_owner_convergence=DEFERRED')
print('agentos_install_mode='+install_mode)
print('agentos_source_commit='+source_commit)
'''.replace('SOURCE_COMMIT', source_commit).replace('SOURCE_REF', source_ref)
            return {
                'schema': 'agentos.node-task/v0.1',
                'task_id': task_id,
                'action': 'shell.exec',
                'controller_action': 'node.runtime.converge',
                'executable': 'python3',
                'argv': ['-c', script],
                'cwd': str(cwd),
                'timeout_seconds': 240,
                'cognition_ids_used': [],
            }

        raise ValueError(f'node runtime convergence unsupported on platform: {platform_name}')

    def rollout_runtime(self, request: dict[str, Any]) -> dict[str, Any]:
        source_commit = str(request.get('source_commit') or '').strip()
        source_ref = str(request.get('source_ref') or 'feature/realm-node-fabric-readiness').strip()
        auto_converge = bool(request.get('auto_converge', False))
        policy = self.ota_policy.set_desired(source_commit=source_commit, source_ref=source_ref, auto_converge=auto_converge)
        rollout_id = str(request.get('task_id') or '').strip() or 'ota_' + secrets.token_hex(8)
        results: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        for node in self.nodes().get('nodes') or []:
            node_id = str(node.get('node_id') or '')
            if node.get('role') != 'client':
                skipped.append({'node_id': node_id, 'reason': 'not_client'})
                continue
            if node.get('status') != 'online':
                skipped.append({'node_id': node_id, 'reason': 'offline'})
                continue
            if node.get('runtime_status') == 'converged':
                skipped.append({'node_id': node_id, 'reason': 'already_converged'})
                continue
            if 'shell.exec' not in set(node.get('capabilities') or []):
                skipped.append({'node_id': node_id, 'reason': 'missing_maintenance_capability'})
                continue
            try:
                cwd = self._maintenance_cwd(node)
            except ValueError:
                skipped.append({'node_id': node_id, 'reason': 'missing_workspace_authority'})
                continue
            task_id = f'{rollout_id}_{node_id}'
            existing = self._existing_task(task_id)
            if existing is not None:
                results.append({'node_id': node_id, 'task_id': task_id, 'state': existing.get('state'), 'reused': True})
                continue
            task = self._runtime_convergence_task(
                task_id, source_commit, source_ref, cwd=cwd,
                platform_name=str(node.get('platform') or ''),
            )
            queued = self.fabric.queue_task(node_id, task)
            results.append({'node_id': node_id, 'task_id': task_id, 'state': 'queued', 'queued_at': queued.get('queued_at'), 'reused': False, 'cwd': cwd})
        return {
            'schema': 'agentos.realm-runtime-rollout/v0.1',
            'ok': True,
            'action': 'realm.runtime.rollout',
            'rollout_id': rollout_id,
            'policy': policy,
            'queued_node_count': len(results),
            'skipped_node_count': len(skipped),
            'nodes': results,
            'skipped': skipped,
        }

    def verify_runtime_rollout(self, rollout_id: str) -> dict[str, Any]:
        rollout_id = str(rollout_id or '').strip()
        if not rollout_id:
            raise ValueError('rollout_id is required')
        policy = self.ota_policy.load()
        desired = str(policy.get('desired_source_commit') or '')
        nodes = [node for node in self.nodes().get('nodes') or [] if node.get('role') == 'client']
        observations: list[dict[str, Any]] = []
        for node in nodes:
            node_id = str(node.get('node_id') or '')
            task_id = f'{rollout_id}_{node_id}'
            receipt = self.fabric.get_receipt(task_id)
            observations.append({
                'node_id': node_id,
                'task_id': task_id,
                'task_receipt_ok': None if receipt is None else bool(receipt.get('ok')),
                'observed_runtime_commit': (node.get('runtime') or {}).get('source_commit'),
                'desired_runtime_commit': desired or None,
                'runtime_status': node.get('runtime_status'),
                'converged': node.get('runtime_status') == 'converged',
            })
        converged = [item for item in observations if item['converged']]
        pending = [item for item in observations if not item['converged']]
        return {
            'schema': 'agentos.realm-runtime-rollout-receipt/v0.1',
            'ok': not pending,
            'rollout_id': rollout_id,
            'desired_runtime_commit': desired or None,
            'client_node_count': len(observations),
            'converged_node_count': len(converged),
            'pending_node_count': len(pending),
            'nodes': observations,
        }

    @staticmethod
    def _typed_desktop_task(task_id: str, action: str, request: dict[str, Any]) -> dict[str, Any]:
        base = {
            'schema': 'agentos.node-task/v0.1',
            'task_id': task_id,
            'controller_action': action,
            'cognition_ids_used': list(request.get('cognition_ids_used') or []),
        }
        if action == 'desktop.window.stage':
            title = str(request.get('title_contains') or '').strip()
            zone = str(request.get('zone') or '').strip().lower()
            if not title or len(title) > 120:
                raise ValueError('desktop.window.stage requires title_contains 1..120 chars')
            if zone not in {'left', 'right', 'full'}:
                raise ValueError('desktop.window.stage zone must be left|right|full')
            reserve_top = int(request.get('reserve_top_px') if request.get('reserve_top_px') is not None else 8)
            margin = int(request.get('margin_px') if request.get('margin_px') is not None else 4)
            if not 0 <= reserve_top <= 160:
                raise ValueError('desktop.window.stage reserve_top_px must be 0..160')
            if not 0 <= margin <= 40:
                raise ValueError('desktop.window.stage margin_px must be 0..40')
            return {
                **base,
                'action': 'desktop.windows.tile',
                'windows': [{'title_contains': title, 'zone': zone}],
                'reserve_top_px': reserve_top,
                'margin_px': margin,
            }
        if action == 'desktop.pointer.click':
            if 'x' not in request or 'y' not in request:
                raise ValueError('desktop.pointer.click requires x and y')
            x, y = int(request['x']), int(request['y'])
            if not 0 <= x <= 16383 or not 0 <= y <= 16383:
                raise ValueError('desktop.pointer.click coordinates out of bounds')
            button = str(request.get('button') or 'left').strip().lower()
            if button not in {'left', 'right'}:
                raise ValueError('desktop.pointer.click button must be left|right')
            return {**base, 'action': 'desktop.mouse', 'operation': 'click', 'x': x, 'y': y, 'button': button}
        if action == 'desktop.text.insert':
            text = str(request.get('text') or '')
            if not text or len(text) > 1000:
                raise ValueError('desktop.text.insert text must contain 1..1000 characters')
            return {**base, 'action': 'desktop.keyboard', 'operation': 'paste', 'text': text}
        raise ValueError(f'unsupported typed desktop action: {action}')

    def dispatch(self, node_id: str, request: dict[str, Any]) -> dict[str, Any]:
        action = str(request.get('action') or '').strip()
        if action == 'realm.runtime.rollout':
            return self.rollout_runtime(request)
        # Generic shell/process authority must never be exposed to Control API callers.
        # Typed runtime convergence builds its own fixed, validated task separately.
        if action in {'shell.exec', 'process.exec'}:
            raise PermissionError(f'controller action not permitted: {action}')

        node = self.node(node_id)
        if node.get('status') != 'online':
            raise ValueError(f'node is not online: {node_id}')
        required_capability = CONTROLLER_ACTION_CAPABILITY.get(action)
        if required_capability is None:
            raise PermissionError(f'controller action not permitted: {action}')
        if required_capability not in set(node.get('capabilities') or []):
            raise ValueError(f'node lacks capability: {required_capability}')

        task_id = str(request.get('task_id') or '').strip() or 'ctl_' + secrets.token_hex(12)
        existing = self._existing_task(task_id)
        if existing is not None:
            existing_action = str(existing.get('action') or '')
            typed_node_actions = {
                'desktop.window.stage': 'desktop.windows.tile',
                'desktop.pointer.click': 'desktop.mouse',
                'desktop.text.insert': 'desktop.keyboard',
                'desktop.key.press': 'desktop.keyboard',
            }
            compatible = (
                existing_action == action
                or (action == 'node.runtime.converge' and existing_action == 'shell.exec')
                or existing_action == typed_node_actions.get(action)
            )
            if existing.get('node_id') != node_id or not compatible:
                raise ValueError(f'task_id already belongs to another request: {task_id}')
            return {
                'schema': 'agentos.controller-dispatch/v0.1', 'ok': True, 'node_id': node_id,
                'task_id': task_id, 'action': action, 'queued_at': existing.get('queued_at'),
                'state': existing.get('state'), 'reused': True,
            }

        if action == 'node.runtime.converge':
            task = self._runtime_convergence_task(
                task_id,
                str(request.get('source_commit') or '').strip(),
                str(request.get('source_ref') or 'feature/realm-node-fabric-readiness').strip(),
                cwd=self._maintenance_cwd(node),
                platform_name=str(node.get('platform') or ''),
            )
        elif action in {'desktop.window.stage', 'desktop.pointer.click', 'desktop.text.insert', 'desktop.key.press'}:
            task = self._typed_desktop_task(task_id, action, request)
        elif action in {'node.ssh.inspect', 'node.ssh.recover', 'node.runner.inspect', 'node.runner.recover'}:
            # Privileged maintenance actions are semantic, not remotely supplied shell or unit commands.
            # The Node adapter owns the fixed authorized operation.
            task = {
                'schema': 'agentos.node-task/v0.1',
                'task_id': task_id,
                'action': action,
                'cognition_ids_used': list(request.get('cognition_ids_used') or []),
            }
        else:
            task = {
                'schema': 'agentos.node-task/v0.1',
                'task_id': task_id,
                'action': action,
                'cognition_ids_used': list(request.get('cognition_ids_used') or []),
            }
            reserved = {'schema', 'task_id', 'action', 'node_id', 'cognition_ids_used'}
            for key, val in request.items():
                if key not in reserved:
                    task[key] = val

        queued = self.fabric.queue_task(node_id, task)
        return {
            'schema': 'agentos.controller-dispatch/v0.1', 'ok': True, 'node_id': node_id,
            'task_id': task_id, 'action': action, 'queued_at': queued.get('queued_at'),
            'state': 'queued', 'reused': False,
        }

    def discover(self, node_id: str) -> dict[str, Any]:
        return self.dispatch(node_id, {'action': 'agent.surface.inspect'})

    def receipt(self, task_id: str) -> dict[str, Any]:
        task_id = str(task_id or '').strip()
        if not task_id:
            raise ValueError('task_id is required')
        if task_id.startswith('action-'):
            receipt = self._executor_dispatcher().inspect(task_id)
            if receipt is None:
                raise KeyError(task_id)
            return dict(receipt)
        receipt = self.fabric.get_receipt(task_id)
        if receipt is None:
            raise KeyError(task_id)
        return receipt