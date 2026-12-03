# AgentOS Node Contract v0.1

`agentos-node` is the node-local canonical discovery and responsibility-resolution surface. It is not a second manager, a second role registry, or an authority-granting shell bridge.

## Runtime entrypoint

On the Oracle self-hosted node identity:

```text
/home/agentos-node/.local/bin/agentos-node
```

The runtime bundle is derived from the AgentOS logic repository and reads mutable state from `/home/ubuntu/agent-data`.

## Harvest

```bash
agentos-node harvest
```

Harvest advertises what the node surface can route/query/observe. It may include governance, resource, resolve, runtime/surface, and other registered capabilities depending on the installed node version.

Examples from the original v0.1 surface include:

- `governance.resolve`
- `governance.get`
- `governance.list`
- `resource.query`
- `resource.register`
- `resource.verify.site`

The authoritative capability set is the node's live advertisement/NodeRegistry record, not this illustrative list.

## Capability semantics

Keep four states separate:

```text
advertised capability
    != routable transport
    != authorized effect
    != successful execution
```

Rules:

- Harvest/NodeRegistry capability advertisement is descriptive; it does not grant authority.
- ONE/ControllerService may be reachable even when the target node does not advertise the requested capability.
- A `NODE_CAPABILITY_NOT_ADVERTISED` result after ControllerService entry is a node-readiness/capability-convergence outcome, not evidence that the Core controller route is missing.
- A capability that is advertised still requires whatever governance/effect authorization applies before mutation.
- Architecture diagrams and expected capabilities are not substitutes for live capability advertisement.

## Responsibility resolution

Before implementing reusable or cross-project capability:

```bash
agentos-node governance resolve capability://network.port.allocate
```

Expected established ownership example:

```text
manager://port
```

An active exclusive owner means the caller must reuse/extend that owner instead of creating a competing implementation.

Examples:

```bash
agentos-node governance get role://governance.spec_steward
agentos-node governance list --kind manager
agentos-node governance list --kind role
```

## World-model query

```bash
agentos-node resource get site://studio.milkcat.org
agentos-node resource list --kind site
```

If a registered resource is fresh, use it. Only stale/unverified records should invoke targeted verification:

```bash
agentos-node resource verify-site site://studio.milkcat.org
```

## Project identity and source authority

Project identity is not the repository or checkout path.

Canonical Project Identity is owned by the AgentOS project store / resolver and projected into Governance Directory. A node may expose/query project information, but it must not infer canonical identity from its local filesystem.

A canonical project separates:

```text
project_id
aliases
source repo/branch
canonical source path
source node
state/data location
runtime/deployment location
```

For mutation, project/source integrity must be resolved before acting. A local checkout that merely looks like the right repository is not sufficient source authority.

## Canonical authority boundaries

The node surface is an index/router over existing authorities:

| Concern | Authority |
|---|---|
| Role semantics | `.agent/roles/registry.yaml` |
| Responsibility/provider resolution | Governance Directory |
| Canonical Project Identity / source locator | Project Store + canonical resolver, projected to Governance Directory |
| World/environment state | Resource Registry |
| Port allocation | `manager://port` / Port Manager |
| Node liveness/capability advertisement | NodeRegistry / live node heartbeat |
| Core deployed generation | Core deployment authority state |
| Execution authorization | Governance / effect-derived authority |
| Execution proof | receipts/evidence |

`agentos-node` must not silently take ownership from those components.

## Required executor startup protocol

For system/cross-project work:

```text
1. harvest / inspect live node capabilities
2. resolve canonical project identity when project-scoped
3. governance resolve(required capability/responsibility)
4. query relevant registered resources
5. targeted verify only if stale/missing
6. reuse/extend active owner
7. only if unresolved: discover -> register provider/resource
8. authorize effect
9. execute
10. persist receipt/evidence
```

This protocol operationalizes:

> Discover before invent. Resolve before implement. Verify before trust.

## Node Map / heartbeat rules

The Realm Node Map is ONE-side persistent state. A node should be treated as live only when runtime evidence supports enrollment/status/heartbeat freshness.

Do not:

- count a conceptual ChatGPT/PC surface as a live Realm node without enrollment evidence;
- infer freshness from a stale manifest alone;
- infer capability from intended role or source code presence;
- infer Node readiness from Core `/health` or ControllerService reachability.

For Golden Path work, preserve heartbeat provenance, advertised capability set, runtime/version provenance where relevant, and the final action receipt.

## Core / Node failure boundary established by Issue #64

On 2026-08-28 the real Control Inbox path was used to test `agent.surface.inspect` for `vopc5750`.

The request reached ControllerService, proving the Core route was alive, but the target node did not advertise the capability. The resulting node-level outcome was therefore the correct boundary.

This establishes the debugging order:

```text
transport
 -> ONE / controller route
 -> ControllerService
 -> node presence / heartbeat
 -> capability advertisement
 -> effect authority
 -> node execution
 -> receipt
```

Do not reopen or modify Core routing merely because a downstream node capability is missing unless fresh evidence shows the controller path itself has regressed.

## Historical verified evidence

The 2026-08-25 Oracle validation proved the original v0.1 discovery/governance/resource surface, including runtime entrypoint installation, governance/resource harvest, exclusive responsibility resolution, registered resource query, and Governance Directory audit.

That evidence remains valid for those behaviors, but its enumerated capability list is not a permanent complete Node contract. Newer node/runtime capabilities must be verified from live advertisement and receipts.

## Cross-Node Task Dispatching and Thin-Client OTA

### 1. 跨節點派工契約（No Direct Git Commits for Task Dispatch）
所有跨節點任務派遣（Cross-node Task Dispatching，例如從 `vopc5750` 派發任務至 `dqa03restore`）**嚴禁透過直接向 GitHub `agent-data` 或 `fabric.json` 發動 Git Commit / Push**：
- **架構原則**：中央 Oracle Core（ONE 調度器）的 `RealmServer` 是記憶體與本機磁碟的權威主控，長輪詢節點依賴即時隊列喚醒。邊緣節點若直接對遠端 Git push，中央未 pull 便無法載入記憶體，導致任務永久滯後（`tasks: []`）。
- **規範途徑**：邊緣節點必須透過 HTTP Runtime API `POST /v1/tasks` 或 CLI `agentos-client dispatch --target-node <node_id> --task-file <file>` 直接向中央 ONE 端點請求排隊，由 Central RealmServer 驗證呼叫者節點權限並即時寫入隊列，以零延遲喚醒 Long-poll 接收端。

### 2. 邊緣節點 Over-The-Air (OTA) 版本收斂機制
- **單一權威 OTA 執行路徑（Controller 驅動）**：
  - Thin-Client 節點在週期 Heartbeat（`POST /v1/heartbeat`）時透過 `runtime-provenance.json` 回報當前運行版本與環境。
  - Central ONE 依 `agent-data/realm/runtime-ota.json` 回傳 `target_release_commit` 與 `target_release_ref`；Thin-Client 端 `_check_and_trigger_ota()` **僅記錄版本漂移遙測**，不在心跳輪詢中自行原地突變。
  - 當啟用 `auto_converge: true` 或由 Controller 觸發 `realm.runtime.rollout` / `node.runtime.converge` 時，由中樞派發受簽章驗證的收斂任務：Linux 節點支援 `~/.local/share/AgentOS/venv`（`pip install --upgrade git+...@<commit>`）與傳統 `.git` checkout 雙路徑，原子寫入 `runtime-provenance.json` 後延遲重啟 `agentos-thin-client.service`。
- **Windows 雙軌安全與受限節點相容**：
  - 主 OTA 路徑（`controller_api.py` Windows 分支與 `transactional_ota.ps1` / `transactional_ota_finalize.ps1`）採用完整 Commit ZIP 壓縮包、切換前 `candidate_import=PASS` 預檢、`last-known-good.json` 自動回滾，以及「工作排程器／GPO 受限隱藏進程」雙模重啟，支援平坦目錄（如 `VO10005870`）與版本目錄（如 `vopc5750`）。
  - 獨立安全救援軌道（`scripts/windows/recovery_slot_runner.py`、`recovery_one_probe.py`、`thin_client_watchdog.ps1`、`user_runtime_watchdog.ps1`）完全獨立於 OTA 通道之外，確保更新異常時仍保有最終觀測與拉起恢復能力。
  - `VO10005870` 與 `vopc5750` 之實機 OTA 驗收須於對應 PR 合併並部署 Oracle `realm-fabric` 後另行確認。

## Legacy NodeRegistry snapshot recovery (source contract)

NodeRegistry ordinarily reads one validated JSON snapshot and publishes under its existing exclusive lock using atomic replacement. For historical data consisting of **two or more complete, consecutive, individually valid snapshots from exactly one Realm**, it may read the final complete snapshot as the latest state. Missing, truncated, non-object, malformed or cross-Realm segments must fail closed; no attempt is made to infer or repair arbitrary corruption. The next authorized mutation uses the existing locked atomic publication path to canonicalize the file. This is a source-level compatibility behavior, not a claim that any current Oracle registry is corrupted or that runtime recovery has been exercised.
