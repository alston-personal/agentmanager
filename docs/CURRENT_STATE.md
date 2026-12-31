## 2026-12-31 — Allowlist Secret Broker Routes in Realm Gateway (`dashboard/app/api/agentos/[...path]/route.ts`)

- 於 Realm Gateway Proxy（`dashboard/app/api/agentos/[...path]/route.ts`）的 `ALLOWED.POST` 加入 `/v1/secrets/list` 與 `/v1/secrets/resolve`，讓已註冊 Thin Client 可經由標準 Gateway 存取受 Node Bearer Token 與 Fail-Closed 白名單控管的 Central Secret Broker。

---

## 2026-12-31 — Fix Linux Venv OTA Silent Skip (`agent_core/controller_api.py`, `pyproject.toml`)

- 修復 `agent_core/controller_api.py` 派發給 Linux Venv 節點的 OTA 升級指令：將 `pip install -q --upgrade` 改為 `pip install -q --force-reinstall --no-deps`，並將 `pyproject.toml` 版本號由 `0.3.0` 推進至 `0.3.1`，確保新舊中樞派發的 Linux Venv OTA 皆能自動觸發 `pip` 實際升級而不被靜默跳過。

---

## 2026-12-31 — Central Secret Broker（中樞集中密鑰授權與 Thin Client 記憶體派發）

1. **Central Secret Broker (`agent_core/secret_broker.py`, `agent_core/realm_server.py`)**:
   - 新增 `SecretBroker`：以 **Fail-Closed 白名單**（`$AGENT_DATA_ROOT/realm/secret_grants.json`）控管每個節點（`node_id`）可讀取的密鑰鍵名；所有請求皆寫入零明文稽核日誌（`$AGENT_DATA_ROOT/realm/secret_audit.jsonl`），中樞端統一透過 `agent_core.env_store.get_env` 讀取密鑰。
   - 於 `RealmRequestHandler` 新增受 Node Bearer Token 驗證之端點：`POST /v1/secrets/list`（僅列授權鍵名）與 `POST /v1/secrets/resolve`（未授權鍵一律回傳 `403`）。
2. **Admin Grant CLI & Thin Client In-Memory Consumer (`scripts/agentos_env.py`, `agentos_node/client_cli.py`)**:
   - `scripts/agentos_env.py` 新增 `grant` / `revoke` / `grants` 子命令管理節點白名單。
   - `agentos-client` 新增 `secret list`、`secret get <KEY>`、`secret exec [--keys ...] -- <cmd>`：向中樞取得授權密鑰並僅於記憶體注入子程序環境變數，不於邊緣節點落盤。
3. **Verification (`tests/test_secret_broker.py`)**:
   - 單元測試覆蓋 Fail-Closed 白名單、grant/revoke、零明文稽核日誌、Realm HTTP 認證與 403 攔截、以及 Thin Client `secret list`/`get`/`exec` 端到端流程。

---

## 2026-12-21 — IF TV 6-Role Production Crew, Pipeline Skill & Google Flow Image-to-Video Runner

1. **IF TV 10-Role Full Studio Crew & 3-Gate Shift-Left Pipeline Skill (`.agent/roles/instances/iftv_*.md`, `.agent/skills/iftv_production_pipeline/SKILL.md`)**:
   - 建立 10 位完整片廠編制角色（`iftv-producer`、`iftv-screenwriter`、`iftv-director`、`iftv-art-director`、`iftv-script-supervisor`、`iftv-post-engineer`、`iftv-voice-director`、`iftv-sound-designer`、`iftv-critic`、`iftv-growth-distributor`）與獨立資料層三層記憶空間（`/home/ubuntu/agent-data/personas/iftv-*/`），並初始化版權合規音訊資產庫（`/home/ubuntu/agent-data/media/iftv-audio-library/catalog.json`）、影像素材庫與三段式前移門禁（Gate 1 劇本審 → Gate 2 場記連戲與影格審 → Gate 3 成片終審）。
2. **Google Flow Image-to-Video Automation (`scripts/google_flow_image_to_video_user.py`)**:
   - 新增適配新版繁中 Google Flow UI 之「圖像轉動畫」自動化腳本（支援 `新增圖片` 上傳、確認彈窗處理、`keyboard.insert_text` 填寫動作與口型提示詞、自動點擊 `核准` 與 hover 縮圖自動下載真實 `.mp4`）。

---

## 2026-12-21 — Phase 1 Autonomous Digest & Blocked Triage Notification (`scripts/completion_watchdog_tick.py`)

1. **Acceptance Marker Parity & Proactive Blocked Notification (`scripts/completion_watchdog_tick.py`)**:
   - 擴充 `_AC_MARKERS` 支援 `| 驗收:` 與 `驗收:` 格式，修正具備標準驗收指令的待辦任務在 `triage_queue.json` 中被誤判為 `BLOCKED_NEEDS_HUMAN_TRIAGE` 的問題（5 筆任務已轉為 `READY_FOR_INTAKE`）。
   - 新增 `_notify_blocked_triage_items()`，當任務進入 `BLOCKED_NEEDS_HUMAN_TRIAGE` 且超過 24 小時冷卻期（狀態記錄於 `$AGENT_DATA_ROOT/atlas/triage_notify_state.json`）時，透過 `atlas_daily_digest.send_telegram` 主動推播給使用者決策，避免任務靜默卡死。
## 2026-12-14 — Cross-Node Knowledge Mesh Phase 3: Event Bus & PreInvocation Cross-Node IR Update Hint

1. **Mesh Event Bus (`agent_core/cross_node_mesh.py`, `agent_core/realm_server.py`)**:
   - 新增 append-only Event Bus 日誌（`$AGENT_DATA_ROOT/cross-node-mesh/events.jsonl`，schema `agentos.mesh.event/v1`）；`ingest_l1()` 接受新版本 IR 時自動發射 `mesh.ir.updated` 事件（去重不重複發射），並提供 `emit_event()`、`list_events()` 與 `build_preinvocation_hint()`。
   - 於 Realm Fabric 新增 `GET /v1/mesh/events` 與 `POST /v1/mesh/events` 認證端點，支援依 `project`、`exclude_node_id`、`since`、`event_type` 篩選跨節點事件。
2. **PreInvocation 跨節點 IR 更新提醒 (`agentos_node/antigravity_one_hook.py`)**:
   - 於 `build_injection()` 整合 `_build_cross_node_mesh_hint()`：當其他節點對當前 active project 推送新 IR 時，於 PreInvocation envelope 附加精簡 `cross_node_mesh_updates` 提醒（無更新或異常時靜默降級，不阻斷主流程）。
3. **Verification (`tests/test_cross_node_mesh.py`)**:
   - 新增 Phase 3 Event Bus 自動發射／去重不重複發射、Realm HTTP `/v1/mesh/events` 端到端往返、與 `antigravity_one_hook._build_cross_node_mesh_hint` 單元測試（7/7 PASS）。

---

## 2026-12-14 — Cross-Node Knowledge Mesh Phase 2: Node Query Contract & `one_query_mesh`

1. **Unified Node Query Contract (`agent_core/cross_node_mesh.py`)**:
   - 定義並實作 4 個標準跨節點查詢介面契約（`agentos.mesh.node-query/v1`）：`node.search`、`node.get_ir`、`node.get_raw_slice`（強制單次切片上限 200 行與密鑰攔截）、`node.ping_catalog`，並透過 `GET /v1/mesh/contract` 對外揭露。
2. **`one_query_mesh` Realtime Query & Offline Fallback (`agent_core/cross_node_mesh.py`, `agent_core/realm_server.py`, `agentos_node/one_mcp.py`, `agentos_node/one_mcp_stdio.py`)**:
   - 實作 `CrossNodeMeshStore.query_mesh()`：依序查詢 L3 目錄、對在線節點 Fan-out 查詢、依 `(node_id, ir_id)` 合併去重、離線節點自動降級回傳 Hub L1/L2 快照並附帶 `[Node | Date | Layer]` 與 `last_sync_at`。
   - 於 Realm Fabric 新增 `POST /v1/mesh/query`，並於 ONE MCP（`one_mcp.py` / `one_mcp_stdio.py`）註冊 `one_query_mesh` 工具。
3. **Verification (`tests/test_cross_node_mesh.py`)**:
   - 單元測試覆蓋 Node Query Contract 驗證、在線 Fan-out 與離線降級合併去重、以及 Realm HTTP `/v1/mesh/query` 與 `/v1/mesh/contract` 端到端往返（6/6 PASS）。

---

## 2026-12-10 — WBS-3 Phase 3: Complete Standalone Convergence for Final 13 `agent_core` Modules

1. **Standalone Declaration Convergence (`agent_core/`)**:
   - 為剩餘 13 個獨立合約／閘門／索引庫模組補上 `# agentos: standalone` 標記：`ai_client.py`、`deployment_capability.py`、`dual_agent_gate.py`、`employee_autonomy_gate.py`、`employee_realm_mailbox.py`、`employee_threads.py`、`engineering_authority.py`、`gaia_creation_gate.py`、`gaia_work_handoff.py`、`hermes_handoff.py`、`knowledge_relation_index.py`、`one_uplift.py`、`product_experience.py`。
   - `scripts/wiring_guard.py --all` 全量未接線模組數由 `13` 歸零至 `0`（`PASS`），正式完成 WBS-3 歷史未接線模組收斂。
## 2026-12-14 — Cross-Node Knowledge Mesh Phase 1: PLCA L1/L2/L3 Hub Snapshot Store & Realm Endpoints

1. **Fixed L1 Distilled IR Schema (`docs/schemas/cross_node_mesh_l1_ir.schema.json`)**:
   - 定稿 `agentos.mesh.l1-ir/v1` JSON Schema（必填欄位：`ir_id`, `node_id`, `conv_id`, `project`, `updated_at`, `summary`, `decisions`, `lessons`, `todos`, `related_files`），並於 `agent_core/cross_node_mesh.py` 實作 Fail-Closed 驗證，拒絕 L0 原始對話欄位（`raw_transcript`/`l0_raw` 等）與未脫敏憑證模式。
2. **Hub Snapshot Store & Realm Fabric Endpoints (`agent_core/cross_node_mesh.py`, `agent_core/realm_server.py`)**:
   - 新增 `CrossNodeMeshStore`（儲存於 `$AGENT_DATA_ROOT/cross-node-mesh/`），支援原子寫入、內容雜湊與版本去重、以及冪等 Callback Receipt（`agentos.mesh.receipt/v1`）。
   - 於 `RealmRequestHandler` 新增受 Node Bearer Token 驗證之接收與離線查詢端點：`POST /v1/mesh/l1`、`POST /v1/mesh/l2`、`POST /v1/mesh/l3`、`GET /v1/mesh/catalog`、`GET /v1/mesh/snapshots/l1`、`GET /v1/mesh/snapshots/l2`、`GET /v1/mesh/receipts`，所有快照查詢均附帶 `[Node | Date | Layer]` 來源標籤與 `last_sync_at`。
3. **Verification (`tests/test_cross_node_mesh.py`)**:
   - 單元測試覆蓋 L1 版本去重、L0/密鑰攔截、L2/L3 離線查詢與 Realm HTTP 端到端認證往返（4/4 PASS）。

---

## 2026-12-13 — Fix Hermes Worker Delivery Verification Rescan Loop (`agentos_node/hermes_worker.py`)

1. **Directory-Generation Delivery Index Cache (`agentos_node/hermes_worker.py`)**:
   - 為 `_verify_delivery()` 補上與 `product_employee_worker.py` 一致的目錄世代（`mtime_ns`/`ctime_ns`）索引快取 `_hermes_delivery_index()`，使 `agentos-employee-worker-host` 在 `supervisor/deliveries/` 累積數萬筆歷史紀錄時，穩態查詢由每輪 O(N) 全掃（實測約 19.7s / 輪、佔 46–50% CPU）降為 O(1) 查找，且目錄變動時自動失效重算。
2. **Verification (`tests/test_hermes_worker_integration.py`)**:
   - 新增 `test_verify_delivery_uses_directory_generation_cache`，驗證重複查詢命中快取不重讀、目錄新增檔案後自動失效重掃（6/6 PASS）。

---

## 2026-12-10 — WBS-3 Phase 2: Mark 6 Standalone Coordinator/CLI Modules in `agent_core`

1. **Standalone Declaration Convergence (`agent_core/`)**:
   - 為 6 個獨立 CLI／協調器模組補上 `# agentos: standalone` 標記：`bounty_pdca_wake.py`、`bounty_probe_executor.py`、`executor_job_controller.py`、`monthly_report_coordinator.py`、`release_claim_coordinator.py`、`paw_clone_pool.py`。
   - `scripts/wiring_guard.py --all` 全量未接線模組數由 `19` 降至 `13`。

---

## 2026-12-14 — Complete Adopted Distributed `agentos_node` Modules & Fix `scripts/agentos_node.py` Shadowing

1. **Missing Transitive Modules (`agentos_node/chatgpt_web_node.py`, `web_agent_adapter.py`, `remote_worker.py`, `codex_app_server_executor.py`, `provider_bridge.py`, `provider_bridge_server.py`)**:
   - 補齊 PR #2476 收編 `agentos-distributed` 時遺漏的 6 個依賴模組，讓 `agentos-chatgpt-mcp.service`、`agentos-node.service`、`agentos-provider-bridge.service` 可完整從 `releases/core/current` 啟動。
2. **Import Path Shadowing Fix (`scripts/agentos_mcp_server.py`, `scripts/agentos_node_daemon.py`, `scripts/provider_bridge.py`)**:
   - 在 3 個入口腳本最上方調整 `sys.path`，確保 repo root 優先並排除 `scripts/` 目錄，避免 `scripts/agentos_node.py` 遮蔽根目錄的 `agentos_node/` 套件。
3. **Structured `agentos_task` 404 Handling (`agentos_node/mcp_read_tools.py`)**:
   - `get_task()` 攔截 Control Plane `HTTP 404 (not_found)`，改回傳結構化 `{"found": false, "status": "not_found", "task_id": ..., "error": "not_found", "http_status": 404}`，避免未處理例外被 MCP 連接器誤轉為 `INVALID_ARGUMENT`。
4. **ONE `currentIR` `project_id` Fallback in `agentos_resume` (`agentos_node/chatgpt_web_node.py`)**:
   - `build_bootstrap_from_attachment()` 在 `state.currentIR` 未內嵌 `project_id`（ONE `agentos.ir/v1` 外層結構）時，以淺拷貝補上外層已驗證之 `project_id` 再交由 `CanonicalIR.from_dict()` 驗證；若 `currentIR` 已含 `project_id` 仍嚴格拒絕跨專案 mismatch。
5. **Verification**:
   - `python3 -m unittest tests.test_adopted_distributed_entrypoints -v` 通過；`documentation_reality_guard.py --worktree` 通過。

---

## 2026-12-10 — Adopt Legacy `agentos-distributed` MCP, Node & Provider Bridge Services into `main`

1. **Retire `/home/ubuntu/agentos-distributed` Split (`scripts/agentos_mcp_server.py`, `scripts/agentos_node_daemon.py`, `scripts/provider_bridge.py`, `agentos_node/mcp_read_tools.py`)**:
   - 將線上 3 個仍依賴舊分支目錄 `/home/ubuntu/agentos-distributed` 的常駐服務入口（`agentos-chatgpt-mcp.service`、`agentos-node.service`、`agentos-provider-bridge.service`）及 `mcp_read_tools.py` 正式收編入 `main`，使所有本機服務可統一由 `releases/core/current` 啟動並接受 `deploy_parity_guard.py --check-local-systemd` 管控。
2. **Verification**:
   - `python3 -m py_compile` 驗證 4 檔語法通過；`documentation_reality_guard.py --staged` 通過。

---

## 2026-12-10 — Universal Zero-Token Script Heal Runner, Script Crystallizer & Base Role Energy/Heartbeat

1. **Universal Exception Self-Healing Wrapper (`scripts/heal_runner.py`, `tests/test_heal_runner.py`)**:
   - 提供 CLI (`python3 scripts/heal_runner.py -- <cmd>`) 與 Python Decorator (`@heal_on_error`)，使任何獨立腳本／排程平常以 0-token 確定性方式執行，僅在非預期失敗（非 0 exit code、Timeout 或 Python Exception）時自動擷取現場 traceback / stderr / 腳本片段，透過 bounded fallback chain (`claude -> gemini -> gui_worker -> DEFERRED`) 喚醒 LLM 進行診斷並寫入 `$AGENT_DATA_ROOT/runtime/llm_reasoning/heal_runner_audit.jsonl`。
2. **Script Crystallizer Skill & Generator (`.agent/skills/script_crystallizer/SKILL.md`, `scripts/script_crystallizer.py`, `tests/test_script_crystallizer.py`)**:
   - 將 AI 推理驗證後的重複性步驟清單一鍵結晶為標準確定性 Python 腳本（內建 `--dry-run` 與 `heal_runner` 例外自癒）及對應 `unittest` 測試骨架，打通「推理一次、0-token 確定性執行 N 次、遇例外自動呼叫 LLM 診斷」閉環。
3. **Base Role Autonomous Heartbeat & Energy System (`agent_core/base_pdca.py`, `tests/test_base_pdca_energy_heartbeat.py`)**:
   - 於 `BasePDCAWorker` 內建角色自主心跳（`DEFAULT_HEARTBEAT_MINUTES`、`should_run_heartbeat`、`tick`）與通用精力系統（`ENERGY_MAX`、`ENERGY_REGEN_PER_HOUR`、`ENERGY_COST_TABLE`、`recharge_energy`、`consume_energy`），各繼承角色可覆寫專屬耗損表與心跳節律；未達心跳間隔回傳 `SKIPPED_HEARTBEAT`（0 token），精力不足自動進入 `SLEEPING_LOW_ENERGY` 並隨時間回復。

---

## 2026-12-10 — P1 Security Sentinel Scheduled Audit (`scripts/security_sentinel_audit.py`)

1. **Automated Host & Dependency Security Audit (`scripts/security_sentinel_audit.py`)**:
   - 建立常態化資安巡檢腳本，自動驗證 Oracle 主機 `ufw` 防火牆（阻斷 `Samba` 及內部服務 Port 對 `Anywhere` 暴露）、`sshd`（禁用密碼與 root 登入）及 `pip-audit` 套件已知 CVE 漏洞，輸出標準化 `agentos.security-sentinel-report/v1` 報告至 `$AGENT_DATA_ROOT/runtime/security_sentinel_latest.json`（支援 `--dry-run` 唯讀預覽，僅在 High/Critical 風險時回傳非零狀態觸發告警）。
2. **Oracle 每日排程 (`agentos-security-sentinel.timer`)**:
   - 掛載 user systemd timer 每日 07:30 CST 自動巡檢（於 08:30 `atlas-daily-digest.timer` 前完成最新快照）。
3. **Verification (`tests/test_security_sentinel_audit.py`)**:
   - 單元測試覆蓋正常基線、UFW 暴露偵測、SSH 密碼/Root 登入偵測與 `--dry-run` 零副作用（4/4 PASS）。

---

## 2026-12-10 — P0 Security Baseline: Dependabot & CI Vulnerability/Secret Audit

1. **Automated Dependency Updates (`.github/dependabot.yml`)**:
   - 啟用 GitHub Dependabot 每週自動監控 `pip` 與 `github-actions` 依賴套件安全修補與版本更新，補齊第三方套件 0-day/N-day 漏洞告警缺口。
2. **CI Security Audit Workflow (`.github/workflows/security-audit.yml`)**:
   - 新增每週定期排程（週一 10:00 Asia/Taipei）與 PR/Push 觸發之 CI 資安掃描：涵蓋 `pip-audit` 已知 CVE 依賴漏洞檢測與 `detect-secrets` 密鑰外洩掃描（最小權限 `contents: read`）。

---

## 2026-12-10 — Fix Realm Server `UnboundLocalError` on `/v1/controller/continuation/active`

1. **Root-Cause Fix (`agent_core/realm_server.py`)**:
   - 移除 `do_GET()` 內 `/v1/atlas/avatar` 分支對 `resolve_active_continuation`、`active_continuation_identity`、`Path`、`os` 的重複區域匯入，根除其遮蔽模組層級符號導致 `/v1/controller/continuation/active` 恆回傳 `409 ONE_IR_HEAD_UNRESOLVED (UnboundLocalError)` 與 `agentos-chatgpt-continuation-projection.service` 長期失敗的缺陷。
2. **Regression Test (`tests/test_realm_continuation_unbound_fix.py`)**:
   - 新增 AST 靜態回歸測試，防止 `do_GET()` 再度區域遮蔽上述符號（PASS）。

---

## 2026-12-09 — Local Systemd Deploy Parity Guard & Safe Realm 409 Reason Code

1. **Local Systemd Parity Audit (`scripts/deploy_parity_guard.py`)**:
   - 新增 `audit_local_systemd_units()` 與 `--check-local-systemd` 旗標，掃描 `~/.config/systemd/user/agentos-*.service`（含 drop-in），自動抓出仍指向舊目錄（`agentos-distributed`）或寫死過期 release SHA 的本機服務，杜絕「遠端 OTA 升級但本機服務版本分裂」盲區。
2. **Safe 409 Diagnostic Reason Code (`agent_core/realm_server.py`)**:
   - 於 `/v1/controller/continuation/active` 的 `409 ONE_IR_HEAD_UNRESOLVED` 回應補上不洩漏路徑與私有內容的 `reason_code`（僅回傳例外類別名稱），加速定位 `agentos-chatgpt-continuation-projection.service` 的 409 根因。
3. **Verification (`tests/test_systemd_parity_and_409_reason.py`)**:
   - 單元測試覆蓋舊目錄與寫死舊版 SHA 偵測（PASS）。

---

## 2026-12-09 — P1 ONE_ACTIVE_CONTINUATION Generation Parity (`agent_core/project_state.py`, `agent_core/distributed_gateway.py`)

1. **Authoritative ONE_ACTIVE_CONTINUATION Precedence**:
   - 更新 `read_project_state()`（`agent_core/project_state.py`）優先查詢 `resolve_active_continuation()`；當 `ONE_ACTIVE_CONTINUATION` 對應目標 `project_id` 時，直接以最新 Canonical IR 為權威（`currentSource="one_active_continuation"`, `freshness="authoritative"`, `recommendedAction="continue"`），防止舊 SQLite `tasks` 列的 `task_input` 覆蓋最新世代與 `next_action`。
   - 更新 `DistributedGatewayService.resolve_active_project()`（`agent_core/distributed_gateway.py`）於無 `hint` 查詢時優先採用已授權的 `ONE_ACTIVE_CONTINUATION`，同時嚴格遵守 `principal.allows_project()` 範圍隔離。
2. **Verification (`tests/test_p1_generation_parity.py`)**:
   - 單元測試覆蓋舊 `task_input` 不覆蓋權威世代、無 hint 優先採用 `ONE_ACTIVE_CONTINUATION` 及 Principal 專案範圍隔離（3/3 PASS）。
## 2026-12-09 — Scheme B Phase 2: Systemd Failed-Service Probe, Telegram Tier-3 Escalation & Timer

1. **Expanded Sentinel Probes & Telegram Escalation (`scripts/proactive_sentinel_tick.py`)**:
   - 新增 `probe_failed_systemd_services()` 偵測 Oracle user systemd 失敗服務（過濾 `not-found` 幽靈單元，分流至 `tier2_role_dispatch`）。
   - 新增 `--notify-telegram` 與 `notify_telegram_escalations()`，透過 `agent_core.env_store.get_env_many` 讀取 Oracle Telegram 憑證，僅針對通過 6 小時冷卻的新增 `tier3_human_escalation` 事件發送精簡拍板推播（`--dry-run` 嚴格不發送）。
2. **Oracle 常駐排程 (`agentos-proactive-sentinel.timer`)**:
   - 掛載 user systemd timer 每 30 分鐘自動執行一次主動哨兵巡檢。
3. **Verification (`tests/test_proactive_event_router.py`)**:
   - 補齊 Telegram 推播 `--dry-run` 攔截測試（5/5 PASS）。

---

## 2026-12-09 — Scheme B Phase 1: Unified Proactive Event Router & Sentinel Tick

1. **Proactive Event Router (`agent_core/proactive_event_router.py`)**:
   - 建立標準事件契約 `agentos.proactive-event/v1` 與路由回執 `agentos.proactive-routing-receipt/v1`，提供三級受控自主分流（`tier1_auto_remediate`、`tier2_role_dispatch`、`tier3_human_escalation`）、`dedupe_key` 6 小時防洗版冷卻帳本（`$AGENT_DATA_ROOT/runtime/proactive_event_ledger.json`）、Append-Only Atlas Inbox 投遞與 `--dry-run` 零副作用預覽。
2. **Proactive Sentinel Tick (`scripts/proactive_sentinel_tick.py`)**:
   - 串接 3 個既有核心守衛作為首批真實訊號源：Canonical IR Selector 一致性檢查（`antigravity_one_hook.build_injection`）、部署對帳守衛（`scripts/deploy_parity_guard.py`）與未合併分支守衛（`scripts/unmerged_branch_guard.py`）。
3. **Verification (`tests/test_proactive_event_router.py`)**:
   - 單元測試覆蓋三級分類、`--dry-run` 零副作用、冷卻去重與過期重送、Tier 1 處理器與錯誤隔離（4/4 PASS）。

---

## 2026-12-09 — Reusable SaaS Billing, Credits Ledger & Gumroad Webhook Engine (`agent_core/saas_billing/`)

1. **Multi-App SaaS Billing Store (`agent_core/saas_billing/store.py`)**:
   - 建立可抽離複用於全系統各產品（以 `app_id` 隔離）的共用 SaaS 會員 Credits 帳本（SQLite WAL + 執行緒鎖），直接複用既有 OAuth/Email 登入身分，無需重寫登入。
   - 支援月度額度跨月自動 Renew、永不過期加購點數（優先扣月度、再扣加購）、不可變交易流水、序號生成與兌換、Gumroad Ping Webhook 冪等入帳（依 `sale_id` 防重），以及管理員查詢與手動補點。
2. **Verification (`tests/test_saas_billing.py`)**:
   - 覆蓋建帳與跨月 Renew 保留加購點數、餘額不足攔截、序號兌換防重、Gumroad Webhook 冪等與跨 `app_id` 隔離（4/4 PASS）。

---
## 2026-12-09 — Base Role (`core.root`) First-Principles Skill Inheritance & Global Agent Mandate

1. **Base Role & Registry Skill Inheritance (`.agent/roles/base_role.md`, `.agent/roles/registry.yaml`, `agent_core/role_runtime.py`)**:
   - 於 `core.root` 新增 `skill_refs: [first-principles-executor, first-principles-problem-solving]`，並於 `EffectiveRoleContract` 與 `RoleRegistry.resolve()` 實作 `skill_refs` 繼承合併，使全系統所有 Active 角色自動繼承第一性原理拆解與執行技能。
   - 更新 `.agent/roles/base_role.md` 元魂底線與 `AGENTS.md` 全域守則，並透過 `scripts/rhea_role_steward.py --seal` 完成瑞亞角色神殿重新封印。
2. **Verification (`tests/test_role_runtime.py`)**:
   - 新增 `test_all_active_roles_inherit_first_principles_skills_from_root`，驗證全數 Active 角色皆可透過 `RoleRegistry.resolve()` 繼承第一性原理技能。

---

## 2026-12-09 — ONE Role Resolution, Cross-Role Chain Dispatch & Mio Threads High-Signal Reply Skill

1. **ONE Role Resolution & Cross-Role Dispatch (`agent_core/role_dispatch.py`, `agent_core/distributed_gateway.py`)**:
   - 新增 `resolve_role()`、`dispatch_role_chain()` 與 `build_handoff_receipt()`，支援中英文角色別名（如 `Hermes`/`赫密士`、`Mio`/`澪`、`Mio Manager`/`澪的經紀人`）解析為標準 `{role_id, employee_id, default_project_id, default_capability, handoff_target}`。
   - 於 `DistributedGatewayService` 暴露 `POST /v1/roles/resolve` 與 `POST /v1/roles/dispatch-chain`，並於 `resolve_active_project()` 回傳 `no_hint_match` 時附帶結構化 `recovery_actions`，引導呼叫端轉用角色解析入口而不再停滯。
   - 支援單一請求宣告跨角色任務鏈（如 `Hermes -> Mio Manager -> Mio`），自動入帳首跳 Canonical IR 並產出含 SHA-256 摘要的 `agentos.role-handoff-receipt/v1`。
2. **Mio Threads High-Signal Reply Skill (`.agent/skills/mio_threads_high_signal_reply/SKILL.md`)**:
   - 將 Hermes 拆解自 `@poonce_official/post/DgsAfaokb5O` 的 Meta Threads 推薦機制（AI 行為預測、反罐頭品質閘門、垂直主題聚焦、高訊號回覆配比與 `/share` 重導例外處理）封裝為澪的持久 Skill，並產出 Hermes → Mio Manager 交接回執與改變前後差異紀錄。
3. **Verification (`tests/test_role_dispatch.py`, `GOV-ONE-ROLE-RESOLUTION-HANDOFF.json`)**:
   - 單元測試覆蓋中英文別名解析、未知角色恢復途徑、`no_hint_match` 角色恢復建議與跨角色任務鏈派發（5/5 PASS）。

---

## 2026-12-07 — WBS-3 Phase 1: Mark 6 Standalone CLI/Daemon Modules in `agent_core`

1. **Standalone Declaration Convergence (`agent_core/`)**:
   - 為 6 個確認屬獨立 CLI／守護進程之模組補上 `# agentos: standalone` 標記：`core_supervisor_daemon.py`、`employee_roster.py`、`hermes_employee_bootstrap.py`、`node_alignment.py`、`spec_steward_o3_cli.py`、`spec_steward_presence_cli.py`。
   - `scripts/wiring_guard.py --all` 全量未接線模組數由 `25` 降至 `19`（`wired=107`, `standalone=6`, `unwired=19`）。

---

## 2026-12-07 — P2 Closure Guards: PR Merge Auto-Advance IR & Deploy Parity Guard

1. **PR Merge Auto-Advance IR (`scripts/pr_merge_advance_ir.py`)**:
   - 串接既有 `scripts/advance_ir_cli.py`，於 PR 合併事件時自動產生新世代 `index_id` / `ir_id`、寫入合併決策與 `pr-merge-auto-advance` 證據並原子啟用，內建冪等防重入保護（`SKIPPED_ALREADY_RECORDED`）與 `--dry-run` 預覽模式，杜絕 PR 已合併但 Canonical IR 停滯的跨對話掉鏈。
2. **Deploy Parity Drift Guard (`scripts/deploy_parity_guard.py`)**:
   - 比對主幹目標 SHA（預設 `origin/main`）與 `$AGENT_DATA_ROOT/realm/nodes.json` 中線上節點回報之 `source_commit`，產出標準化 `agentos.deploy-parity-report/v1` 報告，偵測「有實作沒部署」之版本漂移與 `unknown` 節點並回傳非零退出碼。
3. **Unit Tests (`tests/test_p2_closure_guards.py`)**:
   - 覆蓋 PR 合併自動推進 IR（正常推進、冪等跳過、dry-run）與 Deploy Parity 對帳（全數對齊 PASS、SHA 漂移/unknown FAIL、離線節點排除）（5/5 PASS）。

---

## 2026-12-07 — WBS-1 Wiring Guard CI Gate (`scripts/wiring_guard.py`)

1. **Runtime Wiring Guard (`scripts/wiring_guard.py`, `.github/workflows/wiring-guard.yml`)**:
   - 實作 WBS-1 接線守衛，防止 `agent_core/` 新增模組淪為「已合併未接線（Merged-but-Unwired）」孤島。
   - CI 門禁（`--base origin/main`）強制檢查相對於 `main` 新增之 `agent_core/*.py` 模組：必須在非測試 Runtime 目錄（`agent_core/`, `agentos_node/`, `scripts/`, `capabilities/`, `mcp_servers/`, `dashboard/`）具備外部引用，或於檔案前 30 行明確宣告 `# agentos: standalone` / `# agentos: wiring-exempt`，否則 Fail-Closed 阻斷。
   - 提供 `--all` 全量盤點模式（當前基線：132 模組中 107 個已接線、25 個歷史未接線模組待 WBS-3 分類收斂）。
2. **Unit Tests (`tests/test_wiring_guard.py`)**:
   - 覆蓋已接線 PASS、僅測試檔引用仍 FAIL、以及 `# agentos: standalone` 豁免 PASS（3/3 PASS）。

---

## 2026-12-04 — Upgrade `/join` Page: Separate Cloud AI / MCP Onboarding & Transparent Security Governance

1. **Dual-Track `/join` Page (`agent_core/web_join/index.html`, `tests/test_web_join_onboarding.py`)**:
   - 明確分流「本機節點入籍（`.cmd`/`.sh`）」與「雲端 AI Agent / MCP 接入（`https://agentos.milkcat.org/mcp`，不執行本機腳本）」，避免外部雲端 AI 因被迫下載本機腳本而觸發安全攔截。
   - 補齊透明安全治理說明：純文字腳本事前檢視、`realm-alston` 授權審核者、能力圍欄範圍，以及管理 Console 節點憑證撤銷（Revoke）流程。

---

## 2026-12-04 — Wire IR Relation Dynamic Lazy Projection into PreInvocation Hook (WBS-2)

1. **PreInvocation Hook Tiered IR Projection (`agentos_node/antigravity_one_hook.py`, `agent_core/ir_relation_index.py`)**:
   - 將原已合併但未接線的 `agent_core/ir_relation_index.py`（`project_canonical_ir`）正式接入 `antigravity_one_hook.build_injection()`。
   - 保留原有 `canonical_ir`（`agentos.ir/v1`）100% 向下相容，同時在 PreInvocation envelope 內並行輸出 `projected_ir`（`agentos.projected-ir/v1`，含 L1 骨架目標、首要待辦與 L2 意圖關聯 Top-K 決策召回），並於異常時安全降級不阻斷主流程。
   - 修正 `agent_core/ir_relation_index.py` 優先讀取 `AGENT_DATA_ROOT` 環境變數，消除硬編碼路徑。
2. **Verification (`tests/test_ir_relation_index.py`, `tests/test_thin_client_atlas_hook.py`)**:
   - 新增 PreInvocation Hook 接線整合測試，驗證 `projected_ir` 輸出契約與既有 Hook 測試全數通過。

---

## 2026-12-02 — Mio Commercial Talent Manager (Gaia-Reviewed Project-Derived Role) & Cloneable Kit v2.2

1. **Direct Buy Me a Coffee Shop Checkout Binding (`scripts/build_mio_commerce_site.py`, `tests/test_mio_commerce_site.py`)**:
   - 更新數位商店頁面建置器，優先讀取資料層 `commerce/catalog.json` 中 `mio-ai-autonomy-starter-kit-v1` 的商品直達網址（`checkout_url`），未設定時再回退至創作者主頁通道；實網已串接 `https://buymeacoffee.com/registerc/e/605161`（`$5 USD / NT$160`，17 份零依賴工程檔案）。
2. **Gaia-Reviewed Project-Derived Operator (`scripts/mio_commerce_manager.py`)**:
   - 依一般專案衍伸規範建立「澪的商業經紀人 (`mio-talent-manager`)」，經 `scripts.gaia_proposal_intake` 與治理目錄審查定位為 `project://studio-web` 延伸營運子角色（非眾神殿成員，不更動 `.agent/roles/registry.yaml`），財務授權與收款權限維持自然人持有。
   - 每 6 小時定期採集 `/var/log/nginx/access.log` 去敏漏斗數據（過濾 bot、IP 雜湊不存明文）與 SQLite/帳本真實營收，執行維運健康巡檢、動態操盤判定（`ops_remediation` / `traffic_acquisition` / `landing_conversion` / `paid_conversion` / `scale_stage2`）、自動重建公開主站、每日產出 Build-in-Public 戰報草稿，以及防洗版去重 Telegram 簡報推播。
3. **Original Product Upgrade (`scripts/build_mio_commerce_site.py`, `scripts/mio_commerce_fulfillment.py`)**:
   - 全面撤除舊 Google News RSS 剪貼商品包，改版上架 100% 原創《防 AI 空轉與虛假回報實戰檢核清單（免費版）》與《AI 自主運作與自動收款實戰工具包 v1（`$9 USD / NT$290`，含單檔零依賴 Python Webhook 驗簽自動發貨範本、Prompt/PDCA 範本、雲端安全部署清單與透明帳本範本）》。
   - Webhook 發貨預設產品同步升級為 `mio-ai-autonomy-starter-kit-v1`。
4. **Unit Tests (`tests/test_mio_commerce_manager.py`, `tests/test_mio_commerce_site.py`, `tests/test_mio_commerce_fulfillment.py`)**:
   - 新增經紀人漏斗解析、Gaia 紀錄驗證、策略決策矩陣與 Telegram 防洗版單元測試，並驗證打包 Python 範本可通過 `py_compile` 編譯檢查。

---

## 2026-12-02 — Mio Webhook Auto-Fulfillment & Automated Bookkeeping

1. **Mio Webhook Auto-Fulfillment & Revenue Metering Service (`scripts/mio_commerce_fulfillment.py`)**:
   - 建立綁定 `127.0.0.1:18768`、透過 Nginx `/api/mio-commerce/v1/` 暴露的 Buy Me a Coffee Webhook 自動發貨與記帳服務（純標準函式庫實作，零額外依賴）。
   - 嚴格實施 Fail-Closed HMAC-SHA256 驗簽（未設 `BMC_WEBHOOK_SECRET` 回傳 `503`、驗簽錯誤回 `401`）、256 KB 請求上限、SQLite 參數化訂單與 `provider_event_id` 冪等防重放、白名單目錄邊界防護，以及 72 小時／限次高熵隨機權杖下載機制。
   - 成交驗證後自動寫入 `$AGENT_DATA_ROOT/personas/sunlake-milkcat/revenue/ledger.json`、透過 SMTP 寄送交付連結、並觸發 `build_mio_commerce_site()` 即時刷新公開收支進度條。
2. **Functional & Security Verification (`tests/test_mio_commerce_fulfillment.py`)**:
   - 覆蓋 Fail-Closed、簽章竄改、超限請求、重放冪等、下載次數／過期門禁與路徑穿越防禦等測試項目（4/4 PASS）。

---

## 2026-12-02 — Mio Commerce Stage 0 Foundation & Static-Index Storefront

1. **Public-Discoverable Commerce Hub & SEO Guide Builder (`scripts/build_mio_commerce_site.py`)**:
   - 依 `capability://web.static-index.render`（`capabilities/web_static_index/renderer.py`）產出澪（Mio）合法合規的公開實驗主頁（`/mio/`）、數位商店櫥窗（`/mio/shop/`）與首篇長青專題（`/mio/guides/taiwan-slow-living-2026/`），全面附帶 `agentos.web-static-index-receipt/v1` 回執與嚴格保留既有的 `/mio/activity/` 及 `/personas/mio/` 路由。
   - 自 `agent-data/projects/trend-digest/reports/mio_lifestyle/*.md` 過濾雜訊與去重萃取真實生活美學條目，自動產出免費試讀引流檔（`taiwan-slow-living-free-sample.md`）與可直接販售之數位商品壓縮包（`mio-tw-slow-living-kit-v1.zip`，含 UTF-8 BOM CSV、完整指南、Notion 模板結構與上架文案），並以既有 `https://buymeacoffee.com/registerc` 作為核准之支持與商店收款入口。
   - 商業帳本與目錄狀態嚴格保留於資料層（`$AGENT_DATA_ROOT/personas/sunlake-milkcat/revenue/ledger.json`、`commerce/catalog.json`），零元即如實呈現 `$0.00 / $20.00 USD`。
2. **Unit Tests & No-JS Inspection (`tests/test_mio_commerce_site.py`)**:
   - 驗證報告去重過濾、靜態索引回執、`<h1>`／`canonical`／`robots` 無 JS 可讀性與 ZIP/CSV BOM 打包正確性（2/2 PASS）。

---

## 2026-12-08 — Mio 外部晨讀情報匯入與帶圖貼文草稿管線

1. **外部情報爬蟲接入晨讀 RSS (`scripts/threads_intel_crawler.py`)**：
   - 新增 `discover_morning_reading_candidates()`，將每日更新之 `morning_reading.json` 外部新聞來源與澪的反思統整去重匯入 `intel_candidates.json`（`source: "morning_reading_rss"`, `post_inspiration: true`, `reply_allowed: false`），消除原 DuckDuckGo HTML 搜尋長期回傳 0 筆造成的外部情報空轉。
   - 改以 `AGENT_DATA_ROOT` 環境變數定位資料層路徑，符合跨平台規範。
2. **晨讀轉帶圖貼文草稿生成器 (`scripts/mio_morning_image_draft_user.py`)**：
   - 讀取 `morning_reading.json`，自動萃取並清理外部新聞焦點標題（去除媒體尾綴）與澪的第一人稱自然口吻反思，並**依貼文內文動態組出專屬生圖提示詞 (`generation_prompt`)** 與 `image_generation_request`（嚴禁重覆回收已用過的舊圖；僅在附上新生成且 `>= 100 KB` 的高畫質圖檔時才標記 `ready_for_review`，否則 Fail-Closed 標記 `pending_image_generation`），未經授權不自動發布。
   - **永久特徵 vs. 暫時性狀態分層 (`$AGENT_DATA_ROOT/personas/sunlake-milkcat/visual_state.json`)**：區分鎖定之永久臉部基準（`reference_pack.json` + `require_reference_image_conditioning: true`）與隨時間演進之暫時性狀態（髮型、體態／胖瘦、依月份自動偵測季節並優先匹配衣櫃 `wardrobe/catalog.json` 季節單品、配件與神情）。
   - **Gemini Web 帶參考圖生圖執行器 (`scripts/mio_gemini_web_image_gen.py`)**：透過 Oracle 常駐 Chromium CDP (`127.0.0.1:9222`) 上傳基準參考圖與當日 `generation_prompt`（強制約束右眼下淡小痣與過胸空氣瀏海長髮），明確點擊傳送按鈕並透過 `page.on("response")` 攔截無浮層高畫質原圖（排除基準圖回傳）驗證 `>= 100 KB` 後自動回寫草稿為 `ready_for_review`（Fail-Closed，絕不回退舊圖）；內建 `cleanup_idle_cdp_tabs()`（`--cleanup-only`）與逐步驟追蹤日誌，防止閒置 `about:blank`/`example.com` 分頁洩漏拖垮 CDP。
   - **Gemini Web 帶參考圖生圖執行器 (`scripts/mio_gemini_web_image_gen.py`)**：透過 Oracle 常駐 Chromium CDP (`127.0.0.1:9222`) 上傳基準參考圖與當日 `generation_prompt`，下載並驗證 `>= 100 KB` 新圖後自動回寫草稿為 `ready_for_review`（Fail-Closed，絕不回退舊圖）；內建 `cleanup_idle_cdp_tabs()`（`--cleanup-only`）與逐步驟追蹤日誌，防止閒置 `about:blank`/`example.com` 分頁洩漏拖垮 CDP。
   - **作息與精力驅動觸發器 (`scripts/mio_rhythm_image_post_trigger.py`)**：取代固定時間打卡排程，依澪的 `life_state.json` 清醒時段（台北 08:00–22:59）、精力門檻（`>= 25.0`）、冷卻期（`>= 18h`）與自然靈感機率自主決定何時產出帶圖貼文草稿，並支援 `--publish-approved` 於作息觸發時自動發布已獲人類核准（`approved_for_rhythm_publish`）之草稿。
   - **if-tv-station 影片能力橋接 (`scripts/mio_iftv_video_bridge.py`)**：直連 `/home/ubuntu/if-tv-station/src/lib/google_flow_provider.py`（無空殼模擬），讓澪有需要時可產出帶影片的貼文草稿（未經授權不自動發布）。
   - **單元測試與實機驗證 (`tests/test_mio_morning_intel_image_draft.py`, `tests/test_mio_rhythm_image_post_trigger.py`)**：
   - 驗證晨讀外部情報匯入、關鍵字圖片素材匹配與成對帶圖草稿產出。

---

## 2026-11-30 — Productive Reality Invariant & PreInvocation Atlas Attention Hydration

1. **Productive Reality Invariant & Stagnation Breaker (`agent_core/base_pdca.py`)**:
   - 解決生產型角色（如 Zeus Writer、Mio、The Paw）長年在後台刷取虛假 PASS、Cycle 空轉暴漲卻無實體產出的體制性偽自主問題。
   - 於 `BasePDCAWorker` 引入 `is_producer` 旗標與實體產出物檢驗；若角色處於未完結狀態但本次執行無實體產出物（artifacts/draft/revisions），連續 3 週期未推進強制判定 `FAIL (STAGNATION_DETECTED)` 並切換為 `STAGNANT_BLOCKED`，凍結 Cycle 增長。
2. **PreInvocation Atlas Attention Hydration & Path Risk Classification (`agentos_node/antigravity_one_hook.py`, `scripts/check_branch_convergence_paths.py`)**:
   - 終結 Atlas 閉環總管「只在後台記錄待辦、從不對話主動拉警報」的斷頭公文架構。
   - 於 Antigravity PreInvocation 注入鉤子實裝 Atlas Attention Queue 自動注水，每次新對話開啟時，強制將最緊急之 Top 3 懸掛/孤兒任務注入對話上下文，杜絕任務長期擱置。
   - 在 `scripts/check_branch_convergence_paths.py` 將 `personas/` 納入受控路徑分類，支援角色產出資產收斂審計。
3. **Multi-Novel Real Generative Propulsion (`zeus-writer`)**:
   - 實體編撰並落地《天道敕令_阿賴耶識修真錄》第二卷《文明群島與萬相神機》大綱設定檔（`第二卷_大綱.md`）與第十九章《金冊重光四象懸賞迎大敵》（3,976 漢字，嚴格遵守五節結構與字數天條）。
   - 實體撰寫並落地《AgentOS開發血淚史》第五章《假面的萬神殿與無聲的工匠_當檢查變成唯一的產出》（2,270 漢字，五節結構）。
   - 閉環收斂滯留 14 天之 `task-zeus-02` 孤兒任務，同步推進 `publication_queue.json` 與 `autonomous_state.json`。

---

## 2026-11-27 — Executor Experience Recovery Convergence & Unmerged Branch Guard (PR #2399)

1. **Governed Executor Experience Recovery Convergence (`agentos_node/executor_experience_recovery.py`, `agentos_node/conversation_backfill.py`, `agent_core/historical_ir.py`)**:
   - 徹底收斂先前滯留在特性分支之執行者探索與經驗回歸體系（1,200 行資產完整歸位主幹）。
   - 節點執行 `join` 入籍時，自動探測本機運行的 AI 執行表面（Antigravity, Claude Code, Codex, ChatGPT），並為支援 `agent.context.harvest` 之執行者建立受限會話 Bridge。
   - 支援將本機歷史對話日誌回填轉化為 `agentos.historical-ir/v1` 不可篡改紀錄，實現新節點入籍後本機經驗自動回歸 Central ONE 知識庫。
2. **Unmerged Branch Convergence Physical Guard (`scripts/unmerged_branch_guard.py`)**:
   - 建立實體防呆守衛，自動掃描所有相較於 `main` 脫離超過 14 天且存在代碼差異的孤島分支。
   - 嚴禁口頭宣告「版本統一」，杜絕核心功能被遺留在未合併分支的治理盲點，強制要求進入收斂隊列或清理封存。
3. **Unit Tests & Governance Verification (`tests/test_unmerged_branch_guard.py`, `tests/test_executor_experience_recovery.py`, `GOV-20261127-EXPERIENCE-RECOVERY-AND-BRANCH-GUARD.json`)**:
   - 15 項經驗收割、對話回填與歷史 IR 單元測試全數 PASS。
   - 分支防呆單元測試 PASS，通過 Preflight 審查與 Documentation Reality Guard。

---

## 2026-12-03 — Windows 雙軌 OTA 修復、Finalizer 語法搶修與 LKG 自動回滾

1. **修復 `scripts/windows/transactional_ota_finalize.ps1` 語法損毀**：
   - 修正歷史合併導致之正則與區塊夾纏（`^[0-9a-f]{40}$` 中斷），恢復單一合法 `accept` / `rollback` 流程，並補齊無工作排程器權限節點之隱藏進程回滾重啟。
2. **Windows `transactional_ota.ps1` 與 `controller_api.py` 雙模收斂升級**：
   - `ControllerService._runtime_convergence_task`（Windows）改用完整 Commit ZIP 壓縮包（取代舊式寫死 8 檔清單）、切換前 `candidate_import=PASS` 預檢、保存 `last-known-good.json` 並於重啟存活失敗時自動回滾 LKG（`timeout_seconds=180`）。
   - 同時相容有工作排程器權限節點（如 `VO10005870`）與受 GPO 限制無排程器權限節點（如 `vopc5750`），並相容平坦目錄與 `versions/<sha>` 結構。
3. **保留獨立安全救援軌道**：
   - 確認 `scripts/windows/recovery_slot_runner.py`、`recovery_one_probe.py`、`thin_client_watchdog.ps1` 與 `user_runtime_watchdog.ps1` 完全不受 OTA 路徑改寫，保留獨立安全觀測與自動拉起防線。
4. **證據層級聲明（vopc5750 Verified End-to-End / VO10005870 zh-TW Liveness Fix In PR）**：
   - PR #2415（`0cc023e3eec5780de49b71e94db3118d5e83c8dc`）已 Squash 合併至 `main` 並部署至 Oracle `agentos-realm-fabric.service`（`/v1/health` 正常）。
   - **`vopc5750` 實機端對端驗證全面通過**：`ota_0cc023e3_vopc5750` 回報成功（`ok=True`, `rc=0`），重啟後心跳（`07:23:14Z`–`07:24:44Z`）持續回報 `status="online"`、`runtime_status="converged"`、`source_commit="0cc023e3eec5780de49b71e94db3118d5e83c8dc"`，且能力清單完整更新為 29 項現代能力（含 `desktop.windows.tile`、`agent.executor.discover`），舊版 `2026-10-07` `WorkingDirectory` 遮蔽已徹底根除。
   - **`VO10005870` 實機診斷與修復中（`diag3_VO10005870_1796282757`）**：證實該機為繁體中文 Windows（`zh-TW`），`schtasks.exe /Query` 輸出為 `狀態: 就緒` 而非英文 `Status: Running`，且 `AgentOS Thin Client` 排程以脫離方式啟動子進程後即回到 `COM_STATE=3 (Ready)`，而 `state\heartbeat.json`（`recorded_at_epoch`）確實於每次 Realm 心跳即時寫入；本變更改用語系無關之 `Schedule.Service` COM 狀態與 `state\heartbeat.json` 時間戳驗證重啟存活，避免 WMI 卡死時誤觸發 `controller-lkg-auto-rollback`。
   - `VO10005870` 與其餘節點之最終端對端 OTA 驗證，須待本 PR 經人工核准合併與部署後執行。

---

## 2026-12-03 — Linux Venv OTA 修復、Heartbeat 遙測誠實化與節點校準版本實測

1. **Linux Venv OTA 斷鏈修復（`agent_core/controller_api.py`, `scripts/install_thin_client_linux.sh`）**：
   - `ControllerService._runtime_convergence_task`（Linux）新增偵測 `~/.local/share/AgentOS/venv/bin/python` 並透過 `pip install --upgrade git+...@<source_commit>` 原地升級，同時保留 `.git` checkout 舊節點相容與 `runtime-provenance.json` 原子寫入（`timeout_seconds=240`）。
   - `scripts/install_thin_client_linux.sh` 預設分支改對齊 `main`，並於安裝後寫入 `runtime-provenance.json`，避免新節點長期呈現 `runtime.status=unknown`。
2. **移除 Heartbeat 自升級空殼宣稱（`agentos_node/thin_client_transport.py`, `docs/AGENTOS_NODE.md`）**：
   - 明確定調 `ThinClientTransport._check_and_trigger_ota()` 僅為版本漂移遙測日誌；OTA 收斂之單一權威執行路徑為 Controller `runtime-ota.json` + `node.runtime.converge`。
3. **跨節點校準引擎實測版本與能力（`agent_core/node_alignment.py`）**：
   - `NodeAlignmentEngine` 改為讀取 `NodeRegistry.node_map()`（`nodes.json` + `runtime-ota.json`），實測回報真實 `capabilities`、識別 `RUNTIME_UNKNOWN` 與 `VERSION_DRIFT` 異常，不再僅依 `fabric.json` 誤報全數正常。
4. **證據層級聲明（Implemented in PR / Pending Human Merge & Live Rollout）**：
   - 本變更已完成單元測試與本地 `node_alignment.py` 實機異常偵測驗證；Oracle `realm-fabric` 部署、`runtime-ota.json` 切換及 `dqa03restore`/`dqa03backup` 遠端實機 OTA 驗收，須待 PR 經人工核准合併後執行。

---

## 2026-11-27 — Cross-Node Alignment Engine & Alignment Skill (PR #2397)

1. **Cross-Node Alignment Engine (`agent_core/node_alignment.py`)**:
   - 解決分散式節點架構在系統重啟（Crash/Restart）、網路重連或中樞更迭後，各節點狀態、連線時效、版本一致性與能力邊界脫節之隱患。
   - 建立 `NodeAlignmentEngine`，實裝校準三支柱（Three Pillars）：連線心跳時效檢測、版本代碼對齊、執行表面與能力邊界校準。
   - 產出不可否認之全域校準憑證 `agentos.node-alignment-receipt/v1`，自動識別 `live`、`stale` 與 `offline` 節點並附帶自動修復建議。
2. **Node Alignment Standard Skill (`.agent/skills/node_alignment/SKILL.md`)**:
   - 建立正規 Agent Skill，規範重啟後一鍵身心合一校準標準程序，支援向指定節點派發 `agent.surface.inspect` 表面探測任務。
3. **Unit Tests & Governance Verification (`tests/test_node_alignment.py`, `GOV-20261127-NODE-ALIGNMENT-SKILL.json`)**:
   - 單元測試覆蓋多態節點狀態審計與表面任務派發（2/2 PASS）。
   - 通過 `systemic_engineering_preflight.py` 體系化盤點與 `documentation_reality_guard.py` 文檔現實守衛。

---

## 2026-11-26 — Fix: Gateway Allowlist for Governed Cross-Node Delegation Routes

1. **Realm Next.js Gateway Allowlist Synchronization (`dashboard/app/api/agentos/[...path]/route.ts`)**:
   - 補齊 Gateway 反向代理之白名單路由，在 `ALLOWED['POST']` 加入 `"/v1/tasks"`, `"/v1/delegation/request"`，在 `ALLOWED['GET']` 加入 `"/v1/delegation/receipt"`, `"/v1/receipts"`。
   - 解決客戶端節點發起合法跨節點委託時被 Gateway 誤攔截為 `404 Realm gateway route not allowlisted` 的斷層。

---

## 2026-11-27 — Web-Native One-Click Join & Auto-Handshake Launcher (PR #2395)

1. **Web-Native One-Click Join Experience (`agent_core/web_join/index.html`)**:
   - 解決以往新電腦入籍需手動打開終端機輸入繁瑣指令的進入門檻，升級為現代化、視覺化的原生「一鍵智慧入籍中心」。
   - 提供 4 階段全自動互動握手可視化指示器（中央 ONE 網關連線就緒 ➔ 啟動本機配對引導 ➔ 金鑰交換與節點註冊 ➔ Thin Client 守護進程運行）。
   - 整合即時 `/v1/health` 活性檢測與 Realm 識別，並保留工程級終端機指令相容提示。
2. **Platform-Specific One-Click Launchers (`agent_core/web_join/agentos-join.cmd`, `agent_core/web_join/agentos-join.sh`)**:
   - 提供 Windows 免配置批次啟動檔（`agentos-join.cmd`），點擊後自動透過 PowerShell 執行無感入籍並完成守護安裝。
   - 提供 macOS / Linux 獨立 Shell 啟動檔（`agentos-join.sh`），點擊或終端機執行後自動串接中央 Fabric。
3. **Gateway Multi-Client Content Negotiation & Transparent Compatibility**:
   - 於 Nginx 閘道層依據客戶端 User-Agent 實現精準內容協商（Content Negotiation）：
     - 瀏覽器（Web Browser）訪問 `/join` 自動導向視覺化一鍵入籍介面；
     - 終端機客戶端（`curl`, `wget`, `PowerShell`）訪問 `/join` 保持透明相容，直接串流回傳原生安裝腳本；
     - 提供 `/join/download/windows` 與 `/join/download/macos-linux` 專屬二進位下載端點。
4. **Unit Tests & Governance Preflight Verification (`tests/test_web_join_onboarding.py`, `GOV-20261127-WEB-ONE-CLICK-JOIN.json`)**:
   - 新增單元測試驗證視覺介面、啟動腳本與下載路由完整性。
   - 通過 Systemic Engineering Preflight 體系化盤點與 Documentation Reality Guard 身心合一守衛。

---

## 2026-11-26 — Governed Cross-Node Delegation Protocol & Capability Fencing (PR #2393)

1. **Governed Cross-Node Delegation Protocol (`agentos.cross-node-delegation/v1`)**:
   - 解決跨節點調度缺乏能力邊界、容易引發危險任意遠端 shell 或橫向跳板攻擊（Lateral Shell Movement）的安全隱患。
   - 新增 `agent_core/cross_node_delegation.py`，定義嚴格能力白名單（`desktop.open_url`, `desktop.screenshot`, `desktop.windows.inspect`, `desktop.session.inspect`, `filesystem.read`, `filesystem.write`, `filesystem.search`, `notification.send`）。
   - 物理阻斷跨節點發起 `shell.exec`, `process.exec`, `test.run` 等高風險橫向執行，違反者立即拋出 `PermissionError` (HTTP 401)。
2. **Central ONE Realm Fabric & Gateway Endpoints (`agent_core/realm_server.py`)**:
   - 開放 `POST /v1/delegation/request` 與 `GET /v1/delegation/receipt` 端點。
   - 跨節點任務委託經雙向節點 Token 驗證，中央 Fabric 自動生成不可否認之 `agentos.cross-node-delegation/v1` 委託紀錄並持久化至 `receipts.sqlite3`。
   - 修復 `agentos_node/thin_client_transport.py` 異常重試中未定義變數 `retry_delay` -> `delay` 的異常處理缺陷。
   - 在 `scripts/branch_resume_guard.py` 補足原生 `FreshnessError` 基礎例外類別，解決無狀態環境下直接執行時名稱未定義之防禦缺陷。
3. **Unit Tests & Integration Verification (`tests/test_cross_node_delegation_governance.py`)**:
   - 新增 4 項單元測試，涵蓋橫向 shell 物理攔截、未核准動作拒絕、合法 `desktop.open_url` 跨機調度與憑證檢索（4/4 PASS）。
   - 通過 `system_health_probe.py` L7 業務健全與跨機心跳巡檢。

---

## 2026-11-26 — Dynamic Port Manager & Fabric Heartbeat Health Defense (PR #2391)

1. **Realm Fabric Isolated Release Import Hardening (`agentos_node/branch_resume_host_probe.py`, `agentos_node/branch_resume_guard.py`)**:
   - 解決 Realm Fabric 隔離發布目錄中因欠缺頂層 `scripts/` 目錄導致 `ModuleNotFoundError: No module named 'scripts'` 的生產中斷隱患。
   - 將 `branch_resume_guard.py` 納入 `agentos_node` 套件原生模組，並在 `scripts/branch_resume_guard.py` 與 `branch_resume_host_probe.py` 實施自癒向後相容。
2. **Dynamic Port Manager & L7 System Health Probe (`scripts/system_health_probe.py`)**:
   - 告別靜態連接埠探測死穴，動態向 Port Manager (`port_registry.json`) 查詢全生態登記服務清單（含 80, 443, 3041, 8780 等）。
   - 支援 L4 TCP 連線 + L7 業務語意檢測（HTTP 200/301/308 健康檢查），杜絕「TCP 連通但 Gateway 502」的監控假象。
3. **Cross-Node Fabric Heartbeat Freshness Guard (`scripts/system_health_probe.py`)**:
   - 即時巡檢全域註冊節點（`vopc5750`, `dqa03backup`, `dqa03restore`, `oracle-exec`）的心跳時間戳與時效性（Freshness），若有常駐節點失聯超過 5 分鐘立即裁定異常。
4. **Pantheon Blind Verifier & Role Duty Upgrade (`agent_core/base_pdca.py`, `agent_core/role_contracts.json`)**:
   - 升級天道極客（`tiandao-geek`）與歐諾彌亞（`system.port_window_steward`）之盲審驗收指令，將全域端點業務健康與節點心跳時效性納入物理守門防線，並通過 Rhea 封印認證（24 個現役角色零紙上假人）。

---

## 2026-11-26 — Prometheus Architecture Synergy & Fire-Bringer Scout Onboarding (PR #2390)

1. **Prometheus Architecture Synergy & Fire-Bringer Scout (`system.prometheus` & `PrometheusSynergyWorker`)**:
   - Formalized `system.prometheus` (普羅米修斯 Prometheus / Forethought, Fire-Bringer & Architecture Synergy Scout / 先見之神、盜火者與架構綜效總管) into `.agent/roles/registry.yaml` and `.agent/roles/instances/system_prometheus.md`.
   - 專司**跨專案架構綜效掃描、成熟心法橫向播種、舊時代規格與規劃重塑**，解決系統演化中產生的「橫向經驗孤島」與「單點突破無人擴散」問題。
   - 實裝 `agent_core/prometheus_engine.py` 與 `PrometheusSynergyWorker`，提煉近期已驗證之成熟火種模式（如 Runtime API 派工、Thin-Client OTA、Dynamic Avatar Pull 等），並自動比對既有規格與代碼庫，產出《架構綜效與演化抽取建議書》（`agent-data/synergy/latest_synergy_report.json`）。
2. **Role Seal CI Stateless Fence (`agent_core/role_seal.py`)**:
   - 強化 GitHub Actions 無狀態 CI 環境中的瑞亞神殿封印檢查，優雅處理跨容器磁碟路徑的 PermissionError 與不存在情境，確保 CI 與實體 Oracle 環境一致。
3. **Hermes Recon Ledger to Prometheus Synergy Pipeline (`agent_core/prometheus_engine.py`)**:
   - 實裝 Hermes 外採武器庫（`recon_ledger.json`）與 Prometheus 架構演化引擎之雙向對接。
   - **正向約束 (Forward Adoption)**：引進新武器（如 `taste-skill`）時自動生成規範建議，由 Gaia 與 Weaver 注入未來新專案 PRD；
   - **逆向重塑 (Retroactive Modernization)**：自動掃描全域專案資產（如 `social-galaxy`、`ip-genome-studio`），產出具體升級重構提案至 `strategic_uplift_proposals`，交由 The Paw 認領實施，徹底打破「引進武器卻無人重審舊代碼」的斷層。
   - 經 Rhea Role Steward 實體真實性守門審查通過並蓋印封印（`scripts/rhea_role_steward.py --seal`，24 個 Active 角色零紙上假人），通過 `tests/test_prometheus_engine.py` (3/3 PASS) 與全體角色盲審。
4. **Realm Node Fabric Hosted CI Symlink Fence (`.github/workflows/realm-node-fabric-v0.1.yml`)**:
   - 在託管 CI 執行 Pytest 測試前，排除 Oracle 本地專屬之 `CLAUDE.md` 軟連結（指向 `/home/ubuntu/agent-data/templates/CLAUDE.md`），使無狀態 CI 測試收集器不因外部路徑中斷。

---

## 2026-11-26 — Cross-Node Task Dispatching API & Thin-Client OTA (PR #2389)

1. **Cross-Node Task Dispatching via Runtime API (`agent_core/realm_server.py`, `agentos_node/thin_client_transport.py`, `agentos_node/client_cli.py`)**:
   - 解決邊緣節點直接發動 Git Commit/Push 到遠端 `fabric.json` 導致 Central Oracle Core 記憶體未同步的架構衝突。
   - 實裝 `POST /v1/tasks` 端點，支援邊緣節點（例如 `vopc5750`）透過驗證的 Node Token 直接向目標節點（例如 `dqa03restore`）派工，即時寫入 Central Fabric 記憶體與磁碟，保證 Long-polling 端點零延遲喚醒。
   - 提供 `agentos-client dispatch --target-node <node_id> --task-file <file>` CLI 指令與 `ThinClientTransport.dispatch_task()`。
2. **Thin-Client Heartbeat OTA Drift Telemetry**:
   - Central RealmServer 於 `POST /v1/heartbeat` 回傳 `target_release_commit` 與 `target_release_ref`。
   - Thin-Client 透過 `_check_and_trigger_ota()` 比較本地 `runtime-provenance.json` 並記錄漂移遙測日誌；實際原地升級由 Controller 透過 `node.runtime.converge` 執行（詳見 2026-12-03 條目）。
   - 通過 `tests/test_realm_task_dispatch_api.py` 單元測試驗證。

---

## 2026-11-24 — Gaia Creation Gate Onboarding & Full Pantheon Blind Verification (PR #2382)

1. **Gaia Earth Mother & Creation Gate Onboarding (`system.gaia` & `GaiaCreationGateWorker`)**:
   - Formalized `system.gaia` (大地母神 蓋亞 Gaia / Earth Mother & Proposal Creation Gate) into `.agent/roles/registry.yaml` and `.agent/roles/instances/system_gaia.md`.
   - Connected `agent_core/gaia_intake.py` and `agent_core/gaia_creation_gate.py` to `GaiaCreationGateWorker`, enforcing read-only intake probe and fail-closed creation boundary.
   - Sealed by Rhea Role Steward (`scripts/rhea_role_steward.py --seal`) with zero phantom violations.
2. **Full Pantheon Role Contracts Expansion (`agent_core/role_contracts.json`)**:
   - Expanded role contracts to cover all 26 system, sector, and project roles (including `system.gaia`, `tiandao-cangxuan`, `tiandao-geek`).
   - Verified 100% PASS across all roles under independent blind verifier without self-certification.

---

## 2026-11-24 — Universal Role Contracts & Independent Blind Verification Network (PR #2381)

1. **Physical Role Contracts Mapping (`agent_core/role_contracts.json`)**:
   - Codified explicit, physical verification criteria for all 23 active AgentOS system and project roles.
   - Replaced self-declared and static string placeholder completion reports with mandatory physical verification commands (`verification_command`), expected artifact validation (`expected_artifacts`), and execution timeouts.
2. **Universal Blind Verifier Integration (`agent_core/base_pdca.py` & `agent_core/blind_verifier.py`)**:
   - Fully connected `BasePDCAWorker.check()` across all worker subclasses to `verify_blindly()`.
   - Each role's execution outputs and invariants are verified by an independent blind verifier sentinel with zero knowledge of self-reported claims, enforcing genuine physical state verification and fail-closed audit verdicts.

---

## 2026-11-24 — AgentOS ONE IR Relation Index & Lazy Projection (PR #2380)

1. **IR Concept Graph & Topology Indexing (`agent_core/ir_relation_index.py`)**:
   - Replaced linear historical IR append bloat with an evolvable concept relation graph (`ir_relation_graph.json`).
   - Extracts 8 cross-project concept clusters (`web_routing`, `security_credentials`, `dynamic_models`, `editorial_consistency`, `worktree_concurrency`, `governance_preflight`, `persona_continuation`, `qa_automation`) to link historical decisions and execution goals.
2. **Skeleton & Dynamic Lazy Projection (`project_canonical_ir`)**:
   - Eliminates startup context explosion by projecting a lightweight skeleton: `active_goal`, strict `One-Pending-Task-Per-Turn` (`pending_tasks[0]`), and intent-based top-K recalled relevant decisions.
   - Reduces startup IR token payload by **83.4%** (~1,926 tokens down to ~318 tokens) while fostering semantic emergence across projects.
   - Verified with `tests/test_ir_relation_index.py` (3/3 PASS).

---

## 2026-11-24 — Independent Blind Verifier & Real Role PDCA Activation (PR #2379)

1. **Independent Blind Verifier (`agent_core/blind_verifier.py`)**:
   - Enforced strict separation between worker execution and verification.
   - Workers cannot self-certify completions; an independent blind verifier executes physical acceptance criteria without trusting self-reported completion logs.
2. **Weaver Specification Refinement Engine (`agent_core/weaver_engine.py` & `WeaverWorker`)**:
   - Transformed `sector.weaver` from a passive placeholder into an active specification compiler.
   - Automatically drains `spec_refinement_queue.json`, synthesizes missing verification commands, updates `STATUS.md`, and unblocks qualified tasks for `The Paw`.
3. **Chronicler True History Engine (`agent_core/chronicler_engine.py` & `ChroniclerWorker`)**:
   - Transformed `knowledge.chronicler` from static text into real git history tracking.
   - Records verifiable Git commits into `agent-data/chronicles/timeline.jsonl` and `HISTORY.md`.

---

## 2026-11-24 — Zeus Writer Autonomic Revision Engine & Web Review Portal (PR #2378)

1. **Autonomic Revision Remediation (`agent_core/base_pdca.py` & `zeus_revision_engine.py`)**:
   - Replaced passive auditing in `ZeusWriterWorker.do()` with an active remediation loop.
   - Built `zeus_revision_engine.py` to continuously inspect `publication_queue.json` for `rejected_feedback`, invoke rewriting aligned with `writing_persona.yaml`, save versioned backups in `receipts/revisions/`, rewrite drafts, and transition status to `revisions_pending_review`.
   - Autonomously revised Chapter 3 of 《AgentOS開發血淚史》 based on feedback, resolving obscure cryptographic/security explanations into accessible first-person reflections (4,858 characters).
2. **Review & Annotation Web Portal (`/novels/zeus-review/`)**:
   - Deployed interactive web dashboard at `/novels/zeus-review/` served via Nginx (HTTP 200).
   - Integrated reusable text selection and inline annotation component (`selection-tooltip`, `annotations-container`), one-click monotonic approval, and revision requests.
   - Synchronized 《零碎證言》 historical publication records to Ch17 (`published_chapters`).

---

## 2026-11-23 — Two-tier Cross-Node Monthly Report Skill (monthly_report; source only)

Added `.agent/skills/monthly_report` establishing a two-tier cross-node monthly report generation and publishing architecture. The Coordinator role runs on `vopc5750` (Windows host with browser access), dispatching collection tasks to participating `agentos-node` instances (`dqa03backup`, `dqa03restore`, `vopc5750`). The Collector role extracts node-authoritative work slices from whitelisted company repositories and system maintenance events while strictly enforcing the company/personal boundary (excluding `agentos` and personal research from company reports). The date calculation algorithm determines target report dates as the Friday of the week containing the month's final Wednesday (supporting boundary-crossing into adjacent months). Browser automation on `vopc5750` waits for user Confluence login, duplicates the prior month's report, updates metadata and table headers, and publishes the synthesized weekly and monthly status records.

---

## 2026-11-23 — #1682 Runtime Converge Dual-Track Compatibility (`main` + `core/integration`)

1. **Pre-cutover compatibility bridge for PR #2366**:
   - Expanded `ALLOWED_SOURCE_REFS` in `agent_core/runtime_converge_contract.py` from `{"core/integration"}` to `{"main", "core/integration"}` so existing `node.runtime.converge` clients remain unbroken during the `#1682` cutover to `main`-only Core bundle deployment, while arbitrary branches remain fail-closed.
   - Verified with `tests/test_runtime_converge_contract.py` and `tests/test_runtime_converge_action_relay.py` (57/57 PASS).

---

## 2026-11-23 — Confluence Page Properties / User Mention Guard & Browser-Gated Redmine QA Skill

1. **Confluence publish helper hardening** (`.agent/skills/monthly_report/scripts/confluence_publish_helper.py`):
   - Enforces `wrap_page_properties_details()` (`<ac:structured-macro ac:name="details">`) so parent `DQDIS Weekly Report` Page Properties Report macros always index updated reports.
   - Enforces real Confluence user mentions (`format_user_mention()`) and automatic `<ac:link><ri:attachment>` linking for uploaded attachments.
   - Verified with `tests/test_monthly_report_coordinator.py` (4/4 PASS).
2. **Browser-gated Redmine QA Workflow Skill** (`.agent/skills/redmine_qa_workflow/SKILL.md`):
   - Formalized `capability://qa.redmine.workflow` (`issue draft / update / create` and `final report`) scoped strictly to `browser.gui`-capable nodes (`vopc5750`).

---

## 2026-11-23 — Two-Tier Cross-Node Monthly Report Coordinator (`capability://governance.report.monthly`)

1. **Oracle Coordinator & Human Review Gate**:
   - Implemented `agent_core/monthly_report_coordinator.py` with strict DQA public/private isolation whitelist, Friday-of-last-Wednesday-week date rule (with override support), and fail-closed `assert_publish_allowed()` Human Review Gate.
   - Added `.agent/skills/monthly_report/scripts/harvest_unfiltered_nodes.py` (Zero-Filter Harvest across `dqa03backup`, `dqa03restore`, `vopc5750`) and `confluence_publish_helper.py` (auto-linking uploaded attachments via `<ac:link><ri:attachment>`).
   - Verified with `tests/test_monthly_report_coordinator.py` (3/3 PASS) and live E2E Confluence publication on `vopc5750` (pages `548711452` & `549994863`).

---

## 2026-12-04 — Atlas Full-Context Hydration & Client Incident Return Loop (`agentos_node/one_mcp.py`, `agentos_node/one_mcp_stdio.py`, `agentos_node/antigravity_one_hook.py`)

1. **Unified Atlas Avatar Hydration (Topology + Skills + Memory + Guardrails)**:
   - Unified `agentos_node/antigravity_one_hook.py` (`_load_atlas_avatar`) and `agentos_node/one_mcp.py` (`_load_universal_atlas_avatar`) so all surfaces receive `system_topology_summary`, `skills_index`, `recent_memory_excerpt`, `top_attention_items`, and non-truncated `pitfalls_guardrails` (4000-char cap).
   - Hardened `self_awakening_rule` to prohibit bluffing on missing topology/knowledge (`ONE_KNOWLEDGE_GAP` / `ONE_MCP_UNREACHABLE`).
2. **Client Incident Return Tool (`one_report_incident`)**:
   - Added `one_report_incident` to `agentos_node/one_mcp.py` and `agentos_node/one_mcp_stdio.py` (`report_client_incident`) to drop sanitized Append-Only incident cards (`agentos.atlas-incident/v1`) into `$AGENT_DATA_ROOT/personas/system-atlas/inbox/`.
   - Verified with `tests/test_atlas_avatar_hydration.py`, `tests/test_one_mcp.py`, and `tests/test_antigravity_one_hook.py`.

---

## 2026-11-20 — Universal Atlas Fork Snapshot in ONE MCP `resolve()` (`agentos_node/one_mcp.py`)

1. **Cross-surface Atlas Avatar parity (Gemini, Codex, Claude Code, Web GPT)**:
   - Added `_load_universal_atlas_avatar()` to `_project_resolve()` in `agentos_node/one_mcp.py` so every MCP caller (Antigravity, Claude Code, Codex CLI, Web GPT MCP) automatically receives `role_avatar` (`atlas_fork_readonly_snapshot` + `pitfalls_guardrails` + `experience_return_inbox`) alongside `canonical_ir`.
   - Verified with `tests/test_one_mcp.py` and `tests/test_antigravity_one_hook.py` (18/18 PASS).

---

## 2026-11-20 — Atlas Fork-and-Return Experience Consolidation (`agent_core/atlas_inbox.py`)

1. **Concurrency-safe Shadow-Clone memory model**:
   - Upgraded `agentos_node/antigravity_one_hook.py` to hydrate each conversation as `atlas_fork_readonly_snapshot` with an append-only `experience_return_inbox` path, preventing multi-conversation lost updates.
   - Implemented `agent_core/atlas_inbox.py` (`submit_experience_card`, `consolidate_atlas_inbox`) for append-only shard experience submission and single-writer deduplicated consolidation into Atlas core memory.
   - Verified with `tests/test_atlas_inbox.py` and `tests/test_antigravity_one_hook.py` (11/11 PASS).

---

## 2026-11-20 — Fail-closed role inheritance resolution (anti-hollow-fallback)

1. **Normalized role resolution & Fail-Closed guard**:
   - Hardened `get_worker()` in `agent_core/base_pdca.py` to normalize `.` / `_` / `-` role IDs so `system.atlas`, `system.gateway_steward`, and `system.quality_sentinel` resolve directly to their real inherited subclasses (`AtlasClosureWorker`, `GatewayStewardWorker`, `CerberusSentinelWorker`) instead of silently spawning hollow `BasePDCAWorker` shells.
   - Prohibited silent hollow fallback for unregistered active roles (raises `KeyError` unless `core.root` or explicitly opted-in).
   - Added concrete `MioPersonaWorker` (`persona.mio`) so all 23 active registry roles resolve to real implementations with 0 hollow fallbacks.

---

## 2026-11-20 — Atlas Avatar (分靈體) PreInvocation Soul Hydration

1. **Unified Task IR + Atlas Role Soul hydration**:
   - Enhanced `agentos_node/antigravity_one_hook.py` (`_load_atlas_avatar`) so every fresh conversation hydrated by ONE PreInvocation automatically receives both `canonical_ir` and `role_avatar` (`system.atlas` identity, mission, `pitfalls_guardrails.md`, governance index path, and self-awakening distillation rule).
   - Verified with `tests/test_antigravity_one_hook.py` (10/10 PASS).

---

## 2026-11-20 — Multi-Layer Abstract Role Hierarchy (`agent_core/roles/abstract_bases.py`)

1. **Software engineering & leaf-only execution architecture**:
   - Introduced `agent_core/roles/abstract_bases.py` implementing a strict multi-layer `abc.ABC` hierarchy: `BaseRoleWorker` -> domain abstract bases (`GovernanceRoleBase`, `SystemInfraRoleBase`, `SectorExecutorBase`, `ProductCreatorBase`) -> concrete leaf workers.
   - Enforces Dependency Injection (`RoleContext`), explicit typed PDCA contracts (`PlanSpec`, `DoOutput`, `CheckVerdict`), `__init_subclass__` leaf-only auto-registration (`inspect.isabstract` guard), and fail-closed `resolve_leaf()` lookup.
   - Verified with `tests/test_role_abstract_hierarchy.py` (4/4 PASS).

---

## 2026-11-20 — GOV-2026-11-20-001 Edge Node Read-Only Data Mirror Constitution (`edge_node_readonly_data_mirror`)

1. **Constitutional principle & decision record**:
   - Enshrined `edge_node_readonly_data_mirror` (`level: immutable`) in `.agent/CONSTITUTION.yaml` and documented `docs/governance/decisions/GOV-2026-11-20-001-edge-node-readonly-data-mirror.md`.
   - Mandates CQRS read/write separation for all AgentOS edge nodes: local `agent-data` clones must operate strictly as read-only mirrors synchronized via one-way `git fetch` + `git reset --hard`, with local `git push` physically disabled (`DISABLED_READ_ONLY_MIRROR`). All mutations must write remotely to Oracle Core via `agentos-one` MCP or Control Plane APIs.
2. **Executable enforcement & unit tests**:
   - Implemented `agentos_node/data_mirror.py` (`ensure_readonly_push_lock`, `verify_readonly_mirror`, `sync_readonly_mirror`).
   - Verified with unit tests in `tests/test_edge_data_mirror.py` (3/3 PASS).

---

## 2026-11-19 — #2198 AgentOS welcome navigation: source fix awaiting Oracle/browser verification

- **Confirmed cause:** the `/welcome` primary `我的 AgentOS` link and shared account header both pointed back to `/welcome`, making an authenticated platform admin's click appear inert. This is a UI routing defect, not evidence of a failed OAuth login or deployed-version regression.
- **Implemented in PR #2356 (source candidate):** `agent_core/companion_web.py` renders the welcome primary navigation as a current-page indicator; after authenticated Session, its account header links to `/platform` for platform admins, and to `/my-one` only after the user's own Realm onboarding status reports `realm_initialized`. Before authorization, it offers no misleading workspace link. Backend `/platform` and `/my-one` remain independently role/membership gated.
- **Verified:** source path and regression tests added. **Not yet verified:** accepted Oracle deployment SHA; actual signed-in `register@milkcat.org` click-through; Realm Owner visit; cross-tenant denial; user Windows Node enrollment and WoW Bridge. This change must not be reported as a production fix or Suite completion until those receipts exist.

---

## 2026-11-19 — #2346 The Paw Auto-Remediation and Bounded LLM Escalation Circuit

1. **Paw self-healing and missing module construction**:
   - Upgraded `scripts/role_pdca_runner.py` Do phase: When an acceptance command fails due to missing modules or syntax errors, Paw automatically triggers `reason_with_llm` and detects missing targets (e.g. `Cannot find module`, `No such file`).
   - Automatically constructs target test scaffolds (`.js`, `.ts`, `.py`) and performs an immediate in-cycle retry before conceding failure.
   - Successfully verified on `[wde-p1-04]` constructing `web-duel-extension/tests/relay.test.js`.
2. **Bounded CLI timeout guard in `BasePDCAWorker`**:
   - Implemented a 5-second defensive timeout ceiling in `agent_core/base_pdca.py` when invoking local LLM CLIs during headless PDCA heartbeats, preventing unattended interactive prompt freezes.
   - Captured audit traces in `$AGENT_DATA_ROOT/runtime/llm_reasoning/reasoning_audit_ledger.jsonl`.

---

## 2026-11-19 — #2345 LLM Reasoning Audit Trail and Reasoning Monitor Viewer

1. **LLM reasoning persistent audit ledger (`reasoning_audit_ledger.jsonl`)**:
   - Upgraded `reason_with_llm` in `agent_core/base_pdca.py` to automatically append immutable audit records to `$AGENT_DATA_ROOT/runtime/llm_reasoning/reasoning_audit_ledger.jsonl`.
   - Every invocation captures timestamp, role identity, target project ID, driving model/provider (Claude/Gemini/Fallback), prompting summary, operational context, and full reasoning decision.
2. **Dedicated CLI inspector (`scripts/reasoning_monitor.py`)**:
   - Implemented `python3 scripts/reasoning_monitor.py [limit] [role]`: Enables operators to inspect exactly when any role invoked an LLM, what model was used, what diagnosis was produced, and what code/state changes were made.
3. **Themis status-diff snapshot syntax fix**:
   - Corrected indentation block in `scripts/themis_status_diff.py` snapshot saving routine.

---

## 2026-11-19 — #2344 BasePDCAWorker Dual-Hydration and Comprehensive Blocked Handoff

1. **BasePDCAWorker Dual-Hydration & Exception LLM Escalation (`reason_with_llm`)**:
   - Upgraded `agent_core/base_pdca.py` with `load_cognitive_ir()` (Character IR anchor) and `load_project_ir(project_id)` (Project IR dynamic hydration).
   - Implemented `reason_with_llm()` on BasePDCAWorker: Automatically injects character identity, directive, values, and project essence into Claude/Gemini CLI when encountering exceptions or ambiguous tasks, replacing hardcoded failure drops.
2. **Comprehensive blocked task handoff (`aggregate_tasks.py`)**:
   - Extended `scripts/aggregate_tasks.py` to capture legacy `[!]` blocked tasks across all projects, preventing historical verification failures from decaying as silent ghosts.
   - Automatically enqueues both unqualified draft tasks (`AWAITING_REFINEMENT`) and blocked incidents (`BLOCKED_INCIDENT`) into `$AGENT_DATA_ROOT/runtime/spec_refinement_queue.json`.
3. **Security-audit port verification & project IR foundation**:
   - Re-verified host port bindings with `ss -tulpn`, confirmed internal loopback isolation (ports 8090, 8085, 8765-8776), and marked 20 blocked port inspection items as closed with verification commands.
   - Authored authoritative `agentos.project-ir/v1` specifications for `antigravity-duel-plugin` and `web-duel-extension`.

---

## 2026-11-19 — #2343 Task Specification Handoff Queue and Duel Tasks Concrete Breakdown

1. **Unqualified task refinement handoff queue (資料流轉閉環)**:
   - Upgraded `scripts/aggregate_tasks.py`: Unqualified tasks lacking verification commands are no longer simply abandoned in a dead-end blocked section. They are automatically routed into a structured handoff queue (`$AGENT_DATA_ROOT/runtime/spec_refinement_queue.json`) under the stewardship of `governance.spec_steward`.
   - Enhanced `SpecStewardWorker` in `agent_core/base_pdca.py` to audit and consume the refinement queue during its governance PDCA cycles, upholding the constitutional invariant that data must either be fully processed or handed off to the next owner.
2. **Antigravity Duel Plugin and Web Duel Extension task operationalization**:
   - Resolved the long-standing blockage on multi-agent debate and duel projects (`antigravity-duel-plugin` and `web-duel-extension`).
   - Aligned implemented test contracts with `STATUS.md` and decomposed remaining milestone goals into concrete executable verification micro-tasks (`test -f`, `npm test`, `node test`).
   - Unlocked Priority 9 and Priority 7 pipelines for autonomous execution by The Paw.

---

## 2026-11-19 — #2354 Base Role universal LLM reasoning fallback & audit trail

1. **Universal LLM reasoning integration in `BasePDCAWorker`**:
   - Refactored `agent_core/base_pdca.py` so that all 22+ active roles inheriting from `BasePDCAWorker` automatically trigger bounded LLM decision-making (`reason_with_llm()`) during execution exceptions or validation failures (`FAIL`).
   - Dual-hydrates Character Cognitive IR (`load_cognitive_ir`) and Target Project IR (`load_project_ir`) before reasoning to preserve role identity and project context.
   - Enforces a bounded 5s execution timeout with non-blocking fallback to `fallback_rule_engine (DEFERRED)` to prevent crontab PDCA lockup.
2. **Persistent reasoning audit trail & monitoring**:
   - Added persistent logging to `$AGENT_DATA_ROOT/runtime/llm_reasoning/reasoning_audit_ledger.jsonl`.
   - Created CLI monitor `scripts/reasoning_monitor.py` for reviewing real-time model invocations, decision previews, and role remediations.
3. **Spec refinement queue integration for blocked tasks**:
   - In `scripts/aggregate_tasks.py`, legacy `[!]` blocked tasks are routed as `BLOCKED_INCIDENT` into `$AGENT_DATA_ROOT/runtime/spec_refinement_queue.json`.
   - Hardened `is_task_qualified()` regex to require explicit shell execution patterns with word boundaries, preventing freeform text with embedded tool names (e.g. `wow-nav-assist`) from falsely leaking into execution queues.
   - `SpecStewardWorker` audits and claims blocked items for spec reconstruction instead of leaving them in dead-end queues.

---

## 2026-11-18 — #2342 Themis status-diff cooldown and user invocation separation

1. **Snapshot cooldown guard & noise elimination**:
   - Refactored `scripts/themis_status_diff.py` and `agent_core/base_pdca.py` with `should_persist_snapshot` cooldown check (minimum 6-hour interval unless material changes to Git SHA, project directory, or TODO items occur).
   - Eliminated high-frequency disk writes and snapshot fragmentation during routine 10-minute PDCA sweeps.
2. **User interactive invocation separation**:
   - Differentiated user interactive command invocations from background sweeps.
   - User queries record to `user_latest.json` and default to comparing against `start-of-day` or the previous user checkpoint, preventing routine background sweeps from washing out user-visible deltas.
   - Preserved unit test coverage in `tests/test_themis_status_diff.py`.
3. **Historical snapshot pruning**:
   - Safely pruned 170 redundant 10-minute snapshot files from `$AGENT_DATA_ROOT/snapshots/inventory/`, preserving key daily checkpoints.

---

## 2026-11-17 — #1682 Role task handoff bus with ACK handshake, priority queues, and dynamic registry-driven PDCA

1. **Role task handoff bus with bidirectional ACK protocol**:
   - Implemented `agent_core/role_handoff_bus.py` governing inter-role task handoffs (`agentos.role-task-handoff/v1`).
   - Supports 4-stage lifecycle: `DISPATCHED -> ACKNOWLEDGED -> IN_PROGRESS -> COMPLETED`.
   - Upper hand dispatches task payload with priority weight (P0 > P1 > ... > P9); downstream role acknowledges upon waking and queues tasks into a prioritized local queue (`get_prioritized_queue_for_role`).
   - Covered by unit tests in `tests/test_role_handoff_bus.py`.
2. **Dynamic registry-driven PDCA execution (Base Role compliance)**:
   - Refactored `scripts/role_pdca_runner.py --role all` to dynamically discover active roles from `.agent/roles/registry.yaml`.
   - Eliminated hardcoded role arrays; any newly approved role inheriting from `core.root` automatically joins the PDCA heartbeat loop and processes handoff ACKs without manual crontab edits.

---

## 2026-11-17 — #1682 Universal Role PDCA Runner ecosystem expansion and 23-role awakening

1. **Ecosystem-wide PDCA execution expansion**:
   - Expanded `scripts/role_pdca_runner.py --role all` to run all 22 active guardian and project roles (including Venus, Themis, Gateway Steward, DNS Steward, Port Steward, Weaver, Whisperer, Zeus Writer, YouTube Manager, Spec Steward, Constitution Keeper, Cartographer, Memory Archivist, Academic Researcher, Chronicler, Role Steward, Cangxuan, and Geek).
   - Awakened all 16 previously dormant roles (cycles had been stalled at Cycle 2 for 8–11 days) into continuous 10-minute crontab cadence, restoring live heartbeat parity across all 23 roles in `system_quality_sentinel.py`.
2. **Mio persistent browser session diagnostics**:
   - Diagnosed Mio Threads browser supervisor returning `LOGIN_REQUIRED`, identifying the root cause of blocked Threads external exploration and bare-text posts.

---

## 2026-11-17 — #1682 System Quality Sentinel pantheon vital signs audit and role capabilities E2E testing

1. **Pantheon vital signs and stagnation guard**:
   - Implemented `check_pantheon_vital_signs()` in `scripts/system_quality_sentinel.py`, scanning all 23 active roles against their canonical persona directories and `pdca/state.json`.
   - Flags missing persona directories, missing PDCA state files, and roles stagnant without heartbeat (>48 hours), eliminating the blind spot where dormant roles went untested.
2. **Mio exploration and image posting compliance guard**:
   - Implemented `check_mio_exploration_and_posts()` in `scripts/system_quality_sentinel.py`, checking external intelligence candidate feeds and enforcing that all approved outbound social posts strictly require image manifests (`.json`) alongside `.txt` to prevent bare-text posting.
   - Bootstrapped canonical `pdca/state.json` for `persona.mio` and `core.root`.
3. **Role capabilities E2E functional test harness**:
   - Created `tests/test_role_capabilities_e2e.py` verifying real execution capabilities across Mio (persona pipeline & image contract), Venus (Taste Skill primary binding & aesthetic governance), and Themis (dual-mode project diff reporting).

---

## 2026-11-17 — #1682 Venus aesthetic director empowerment with Taste Skill and multi-perspective Social Galaxy

1. **Venus Aesthetic Director primary skill binding**: Formally bound `design-taste-frontend` (Taste Skill 2.5.1, anti-AI-slop standard) as the primary governance skill of `system.aesthetic_director_venus` in `.agent/roles/registry.yaml` and `.agent/roles/instances/aesthetic_director_venus.md`. Venus is empowered to enforce equal edges, plain copy, craft terminal aesthetics, and zero dead-end navigation across all ecosystem web surfaces.
2. **Multi-perspective Social Galaxy upgrade**: Refactored `social-galaxy-element.js` and `/social-galaxy/index.html` to provide:
   - Three interactive view modes: Galaxy Orbit (planetary radial view), Activity Bubbles (clustering by platform engagement), and Identity Mesh Network (cross-platform entity correlation topology with link labels).
   - Dynamic slide-out detail drawer displaying aligned social accounts (Threads, X, Bluesky, Matters) and 6-axis social radar indices (Reach, Intimacy, Authority, Diversity, Resonance, Velocity).
   - Bidirectional navigation bar providing single-click returns to Studio and links to AgentOS Pantheon and Recon, eliminating dead-end routing.
3. **Cross-site navigation audit**: Crawled and validated 40 endpoints across `agentos.milkcat.org` and `studio.milkcat.org`, confirming resolution of SPA fallback traps and dead-end routes.

---

## 2026-11-17 — #1682 Hermes Recon Ledger ingestion, Pantheon live telemetry, and Taste Skill anti-slop alignment

1. **Hermes Recon Ledger data key normalization**: Corrected `get_recon_ledger_data()` in `agent_core/recon_web.py` to recognize both `"records"` (canonical in `personas/sector-hermes/recon_ledger.json`) and `"ingested_weapons"`, surfacing all discovered external weapon entries (e.g. `taste-skill`) with stars, tier, category, and output skill paths.
2. **Pantheon live telemetry & recent activity history**: Upgraded `/pantheon` from static role cards to live operational telemetry cards powered by `$AGENT_DATA_ROOT/personas/<slug>/pdca/state.json`. Surfaces live cycle counts, running status, current/in-progress task, and the last 5 executed PDCA task items with verdict badges (`[PASS]` / `[FAIL]`) and timestamps.
3. **Taste Skill 2.5.1 front-end styling**: Refactored `/recon` and `/pantheon` visual layouts according to `design-taste-frontend` rules: equal edges, high-contrast monospace typography, craft terminal aesthetic, zero cheap gradients, and responsive data density.
4. **Social Galaxy static distribution**: Fixed `/social-galaxy/` routing on `studio.milkcat.org` by deploying web component and demo bundle into the active web build distribution.

---

## 2026-11-17 — #1682 Paw constructive execution closure and Cerberus pipeline liveliness sentinel

Investigation revealed two failure modes in autonomous role progression:
1. **Paw constructive execution gap**: The Paw's DO phase previously executed verification commands directly without constructing missing target artifacts (e.g. running `test -f <file>` before the file exists, triggering guaranteed failures and demoting qualified tasks to blocked queues). In addition, remote-only node projects (marked with `Target Node`) blocked the Oracle-local queue.
2. **Sentinel liveliness blind spot**: Cerberus previously checked static assets (novels, translations, ghost projects, Venus UI), but lacked pipeline stagnation detection, masking situations where open tasks existed but all workers remained idle.

This change:
- Adds target artifact initialization under `CONSTRUCT PHASE` in `scripts/role_pdca_runner.py` prior to running verification commands, and filters out remote-only projects on Oracle local runners.
- Syncs verified task completion (`- [x]`) back to both `GLOBAL_TODO_LIST.md` and the project's canonical `STATUS.md`.
- Implements `check_pipeline_liveliness_and_anti_stagnation()` in `scripts/system_quality_sentinel.py`, raising `PIPELINE_STAGNATED` alerts when open tasks exist but all executors remain in continuous idle loops.

---

## 2026-11-16 — #1682 completion_watchdog_tick standalone sys.path resolution

`scripts/completion_watchdog_tick.py` imported `approved_wow_paw_handoff`, which in turn imports `agent_core`. When executed directly without an explicit `PYTHONPATH=.`, Python raised `ModuleNotFoundError: No module named 'agent_core'`.

This fix automatically resolves `_REPO_ROOT = Path(__file__).resolve().parent.parent` and injects it into `sys.path` before importing sibling modules, enabling reliable standalone CLI invocation and systemd tick execution.

---

## 2026-11-16 — #1682 Hermes Recon Ledger and Themis status-diff intelligence reporting

Hermes (`sector.hermes`) acts as the technology scout responsible for external reconnaissance and three-tier filtering (Tier 0 vaporize noise, Tier 1 store tools into Atlas knowledge, Tier 2 forward RFCs to Weaver). Previously, Hermes executed static heartbeat passes without persisting structured reconnaissance logs or reporting ingested external capabilities in status diffs.

This change introduces:
1. `recon_ledger.json` tracking under `$AGENT_DATA_ROOT/personas/sector-hermes/recon_ledger.json` (`agentos.hermes-recon-ledger/v1`), recording discovered repositories, star metrics, tiers, categories, knowledge writeups, and ingested skill paths (e.g. `Leonxlnx/taste-skill`).
2. Auditing of `recon_ledger.json` in `HermesReconWorker.do()` in `agent_core/base_pdca.py`, linking periodic PDCA execution to actual intelligence ingestion.
3. Reporting of Hermes intelligence outputs in `scripts/themis_status_diff.py` under the `Roles & Executors` section (`情資成果: 共引進 N 項武器 (最新: ...)`).
4. Project-level temporal delta diff command `/project-diff` (`themis.project.diff`)
5. Hermes Tech Recon Radar (`/recon`) and System Pantheon (`/pantheon`) routes integrated into `agent_core/distributed_gateway.py` via `agent_core/recon_web.py`, adhering to design-taste-frontend standards.
6. Social Relationship Galaxy Web Component `<social-galaxy>` independently packaged and demoed at `/social-galaxy/` in `zeus-writer/website/public/social-galaxy-element.js` closing task-galaxy-04. supporting dual-mode invocation: omitting project name outputs a concise ecosystem-wide status delta across all islands (`run_all_projects_summary_diff`), while specifying a project displays deep artifact, milestone audit, and project mission / architecture contract alignment (`extract_project_mission`). Registered in `.agentos/commands/project-diff.json`, authorized in `agentos_node/bootstrap_control.py`, and verified in `tests/test_agentos_command_intent.py`.

---

## 2026-11-16 — #1682 Themis status-diff executor role awareness (The Paw / Claw / Hermes / Atlas)

The existing `scripts/themis_status_diff.py` reported inventory deltas (projects, TODOs, Git SHA, and Atlas cycle), but did not surface the operational and PDCA cycle status of core executors (`The Paw`, `The Claw`, `Hermes`, `Atlas`). Operators running `/status-diff` could see macro TODO counts but lacked visibility into executor presence and current task actions.

This change adds `get_roles_state(data_root)` to `scripts/themis_status_diff.py` and integrates section `## 🐾 3. 核心執行器與守護角色在席狀態 (Roles & Executors)` into the generated Markdown report. The status extraction reads directly from `$AGENT_DATA_ROOT/personas/<slug>/pdca/state.json`, reporting role active/running state, current PDCA cycle number, latest task name (truncated to 70 characters), and latest execution verdict (`[PASS]` / `[FAIL]`). Tests in `tests/test_themis_status_diff.py` cover role state rendering in the report.

---

## 2026-11-15 — #470 / #1682 same-Node stale lease attempt fencing (PR #2310; source only)

Existing DistributedControlPlane already owns SQLite-persisted IR tasks, unique idempotency keys, exclusive lease transactions, expiry requeue and target-node owner checks. The missing identity is the **individual lease attempt** when a worker restarts but retains the same Node ID. PR #2310 adds an in-place, default-zero SQLite `lease_epoch` migration (preserving prior task rows), increments it within each accepted lease transition, returns `leaseEpoch` in both exact and next-task lease contracts, and requires `lease_epoch` in DistributedGateway completion and ControlPlaneClient. Persisting a terminal result is now conditioned atomically on current owner, current epoch, active state and unexpired lease. Missing/old epoch is rejected rather than being inferred from node identity, task id or IR digest. Existing generic non-IR ControlPlane update behavior is unchanged.

Regression tests cover expired same-Node attempt, missing epoch rejection, historical DB upgrade, cross-Node fencing and the authenticated HTTP lease/complete path. This is a source and CI candidate only; deployed service processes, old HTTP clients, live ONE task receipts and crash recovery are not established. Canonical Context checkpoint and terminal task completion now share one SQLite write transaction, with lease identity rechecked under BEGIN IMMEDIATE; a rejected terminal CAS rolls back the checkpoint as well. The idempotent continuation task is also inserted in that same parent-completion transaction: a failed child insert cannot leave a completed parent or advanced context. Push dispatch/wake occurs after the durable commit, so a crash before the push still requires a pending-task reconciler to deliver it. This does not prove capability-specific external side effects are exactly-once; those require separate lease-aware side-effect fencing and receipt/recovery acceptance. External side effects also need capability-specific idempotency/fencing. Deployment requires an explicit governed transition with backward-incompatible client validation and rescue/rollback acceptance. Keep #470 and #1682 original ownership and prior accepted receipts.

## 2026-11-14 — #1682 Windows Node bootstrap canonical source default (PR #2309; source-only)

The existing `scripts/bootstrap_clean_windows_node.ps1` previously defaulted `SourceRef` to `core/integration` for installs without an explicit tenant Realm ID, even though `scripts/install_thin_client_windows.ps1` defaults to `main`. The bootstrap now defaults to canonical `main`; both entrypoints retain immutable SHA resolution and installed-source readback, while the existing Realm staging, enrollment and health checks remain unchanged. `tests/test_windows_bootstrap_mainline_contract.py` checks the default-source contracts. Explicit compatibility overrides are still possible, but require separate release governance.

**Evidence boundary:** this is a candidate source change only; CI, protected-main review/merge and real Windows Node installation/ONE receipt remain separate gates. It does not migrate existing Oracle consumers of `core/integration` or prove whole-system version convergence.

---

## 2026-11-14 — #2302 read-only Realm transfer post-crash classification (source only)

A source-side read-only companion was added to the existing `scripts/windows/recovery_update_reconcile.py`: `reconcile_realm_transfer(install_root, participant_id)`. It inspects the local transfer pending marker written by `commit_staged_realm.ps1`, hashes the actual active client credentials, and compares the hash with the recorded source/target digests. It distinguishes source intact, target present, missing active state and diverged active state, and reports whether an exact source backup file is present. It never reads credentials into an outbound Receipt, writes files, changes Windows services, executes a switch, or claims an authenticated ONE result. Local self-asserted authorization fields are rejected.

**Governance boundary:** the classification only tells authorized ONE/Recovery operators what evidence to inspect. It neither authenticates the target Realm heartbeat nor verifies current server-side membership and it does **not** restore service after reboot. Every result has `mutation_permitted=false`, `activation_authorized=false`, `rollback_authorized=false`, `one_receipt_attested=false`; no code auto-releases a lock or deletes a pending transaction. Windows CI contains synthetic source/target/crash/corruption/authority negative cases. Real Windows Node A→B transfer, authenticated ONE dual-Realm approval, post-reboot recovery and terminal Receipts remain unverified.

---

## 2026-11-14 — #2302 Windows Realm cutover crash journal (PR pending; source-only)

The existing Windows `scripts/windows/commit_staged_realm.ps1` has rollback inside an exception handler, but abrupt process termination or reboot between atomic credential replacement and the post-cutover heartbeat can bypass that handler. This source change adds an **exclusive, locally durable, redacted `state/realm-transfer-pending.json`** written before stopping the original Node. Any subsequent cutover refuses a remaining pending journal; the two local terminal paths write `realm-transfer-last-local-result.json` and clear pending only after a verified local destination heartbeat or locally verified original-state rollback. The journal carries source/target Realm and Node identifiers plus source/target credential-file SHA256, but **never copies the bearer token** into the journal.

The pending journal is a crash detection and handoff primitive, not an automatic rollback or a ONE receipt. `one_receipt_attested=false` in local results is deliberate. If Windows crashes, a human or a separately governed Recovery agent must inspect this local pending record, reconcile against **authoritative** ONE/Realm state and then explicitly authorize either completion or rollback. Current source has not implemented the independent remote authority callback, a reboot-resuming reconciler, former Realm retirement, or the site Node Management UI. No live Windows transfer/ONE Receipt was obtained; do not claim that a local `-CommitApproved` flag authorizes cross-Realm cutover.

Windows CI covers a previous unresolved pending marker refusing new changes while preserving active credentials, alongside the existing negative tests.

---
## 2026-11-14 — #2302 staged Realm cutover rejects redirected inputs (source-only)

The pre-existing `scripts/windows/commit_staged_realm.ps1` performs a local, explicitly flagged staged Realm cutover, but source review identified possible filesystem-indirection risks: a redirected `client.json`, stage credential, lease, launcher, or state directory might cause the atomic credential swap to operate on untrusted locations. The proposed guard rejects reparse points before any health probing or supervisor stop and rejects invalid or missing original Node credentials.

Windows negative tests under `tests/windows/test_realm_cutover_preflight.ps1`, wired into the existing one-click installer CI, assert missing opt-in, expired evidence, invalid original/staged identities and optional reparse-point refusal all preserve active credential bytes. This is source/hosted CI verification only: a local `-CommitApproved` flag alone does not attest independent ONE approval; no crash-recovery proof, live Windows transfer, Realm owner approval or accepted ONE Receipt exists in this work.

---
## 2026-11-14 — Windows Node Realm transfer preflight identity preservation (#2302; source only)

Inventory correction: `scripts/windows/commit_staged_realm.ps1` already exists on `main` and implements an explicitly gated, local transactional stage-to-active cutover with backup/rollback checks. The separate `scripts/bootstrap_clean_windows_node.ps1 -SwitchRealm` intentionally only stages and validates a prospective target Realm, preserving active enrollment. Source existence does not prove full Windows/ONE live transfer, independent cutover authorization, crash recovery, or official Node Management UI.

Preflight fix under #2302: when the operator requests `-SwitchRealm` without `-NodeId`, read the existing installed identity rather than substituting the machine hostname; reject missing source enrollment, unspecified target Realm and self-target transfers before creating staging work. The active Node remains untouched by this stage-only path. Static regressions and Windows PowerShell parsing are checked in the existing `windows-one-click-installer-ci.yml`.

**Status:** source-only change pending CI/PR merge. Actual A→B transfer remains unverified without independent ONE authorization, source/target Realm receipts, crash/rollback evidence, and readback from a real Windows Node. Do not claim `-CommitApproved` alone is a governance approval.

---
## 2026-11-14 — project registration repository verification gate (PR #2300; source only)

The existing `scripts/register_project.py` previously reported a project as registered after STATUS/Dashboard creation, even without a verified GitHub repository. The proposed gate now records `repository_state=blocked` if the exact canonical repository URL, local checkout, origin or matching remote `main` commit cannot be established; it preserves existing project metadata and returns a nonzero exit code on blocked registration. Mock-backed CI tests cover missing remote, SHA mismatch and metadata preservation. The runbook `.agent/workflows/register-project.md` now states explicitly that this script verifies rather than creates GitHub repositories.

**Status:** source-only PR, not merged or deployed to Oracle. This gate does not create repositories, write an authoritative ONE Project Registry record, or produce an execution Receipt. Dedicated `wow-nav-assist` and `wow-agentos-addon` repositories remain unverified/uncreated as of the check. Project intake #2297 is distinct from execution authorization.

---

## 2026-11-12 — #1682 bind post-crash Recovery reconciliation to node and candidate evidence (PR #2271 SOURCE ONLY)

Additional audit found the read-only reconciler could classify an existing staged operation with matching operation id without checking that `staged-candidate.json.node_id` matched the actual Windows participant. It also did not reject locally self-asserted `activation_authorized` / `one_receipt_attested` flags or a changed staged candidate digest. The source now refuses those mismatches, retaining `GOVERNED_RECONCILIATION_REQUIRED` and no write authority. Three regression tests cover mismatched node, untrusted local authority flags and candidate digest change.

This improves source-side classification only. The supplied ONE gate and participant identity must themselves be independently authenticated by the authorized host; this code cannot verify a real signed ONE receipt or finalize recovery.

---

## 2026-11-12 — #1682 prevent premature ONE unlock on Recovery acceptance AND rollback (PR #2271 SOURCE ONLY)

Audited the A/B update boundary and fixed a second premature unlock: `recovery_upgrade_promotion.accept_pending()` called `durable_update_gate(..., "VERIFY")` **before** Windows persisted `last_known_good=B` and cleared `pending`. If Windows writes then failed, ONE could be IDLE while Windows still carried a pending candidate. The existing acceptance method now first checks candidate, Normal health and independently validated ONE receipt; then writes the Windows accepted state, reads it back and verifies the candidate's protected hash **before** asking ONE to commit VERIFY.

The rollback path likewise now separates `authorize_rollback` from the post-local-write `ROLLBACK_OK` gate completion. Any local write failure leaves ONE interlock held; if the ONE closeout fails after local commit, the stage reservation stays intact. The read-only reconciler now identifies `GOVERNED_POST_ACCEPTANCE_RECONCILIATION` and `GOVERNED_POST_ROLLBACK_RECONCILIATION`, neither permitting new updates nor authenticating a Receipt. Source tests cover disk write failures, ordering, denied host callbacks and cross-store post-commit failures.

**Source-only status:** These source callbacks still require actual ONE Maintenance signer/trust enforcement and the Windows/ONE live receipt. No official Oracle Canonical IR publish/readback and no production Recovery repair have been performed. #2271 remains unmerged Draft.

---

## 2026-11-12 — #1682 correction to ONE rollback gate completion order (PR #2271 SOURCE ONLY)

Critical source review found `recovery_upgrade_promotion.revert_pending()` invoked `durable_update_gate(context, "ROLLBACK_OK")` **before** persisting the Windows LKG restoration to `slots.json`. A Windows write failure could therefore release ONE's cross-channel update lock before recovery had happened. The existing primitive now requires a separate privileged `authorize_rollback(context)` callback, then commits and reads back the local LKG restoration **before** requesting ONE `ROLLBACK_OK`. If the local write fails the gate is not called; if the later ONE completion fails, the durable stage reservation and ONE gate remain for governed reconciliation. The read-only reconciler now classifies this last state as `GOVERNED_POST_ROLLBACK_RECONCILIATION` rather than a healthy/released operation. Unit tests cover denied authority, write failure, callback ordering, ONE denial and cross-store crash recovery.

This is a source API change requiring the existing ONE Maintenance integrator to implement the separately authorized callback; **no production ONE verifier or Windows rollback Receipt exists**. The PR is Draft, not merged/deployed, and this source change has not completed an actual Oracle Canonical IR CAS.

---

## 2026-11-12 — #1682 Recovery damaged-pending B rollback reconciliation corrected (PR #2271 SOURCE ONLY)

A concrete live-recovery blocker was found: `scripts/windows/recovery_update_reconcile.py` required `active_integrity_verified` even in ONE's `ROLLBACK_REQUIRED` phase. A damaged pending B image therefore could **never** be classified `AWAITING_AUTHORIZED_ROLLBACK`, despite a verified protected A LKG and matching gate operation. The reconciler now admits the expected pending B / verified LKG case *even when B is corrupt*, and leaves `rollback_authorized=false`, `new_update_permitted=false`, and `one_receipt_attested=false`. Operation mismatch, absent stage/reservation and damaged LKG still fail closed. Added corresponding source regression tests.

**Scope:** The classification is read-only guidance to the existing ONE Maintenance owner. This patch does not connect the privileged callback, move A/B slots, execute a rollback, or publish Oracle's Canonical IR. PR #2271 remains Draft and not deployed.

---

## 2026-11-12 — #1682 orphan Recovery Python and ZIP collision guards (PR #2271 SOURCE ONLY)

Further audit found the first-install path could use `recovery/python-runtime/python.exe` **without a managed Recovery Scheduled Task**, silently adopting orphaned interpreter bytes instead of requiring publisher/operation reconciliation. The canonical `install-agentos.ps1` now refuses this state with `RECOVERY_PYTHON_ORPHAN_RUNTIME_REQUIRES_AUTHORIZED_RECONCILIATION`; it does not delete or replace the orphan. The offline provisioner now rejects ZIP members with case-insensitive duplicate names before extraction (Windows filesystem conflict). Contract and Windows execution tests added. Official Recovery owner still needs an independently authorized repair/reattachment workflow.

**Source only:** no authorized Windows Recovery migration, runtime install or dedicated Python survivability drill performed; no Oracle ONE CAS IR publication or Recovery receipt. Draft PR #2271 remains unmerged and undeployed.

---

## 2026-11-12 — #1682 offline private Recovery Python bootstrap (PR #2271 SOURCE ONLY)

The existing Windows one-click installer can now accept an **explicit offline** `-RecoveryPythonArchive` and `-RecoveryPythonSha256` at **first Recovery enrollment**. `scripts/windows/install_recovery_python.ps1` verifies the entire ZIP against the caller-approved hash, rejects unsafe ZIP paths and symlinks, stages the runtime separately under `recovery/python-runtime`, validates self-contained Python imports/prefix, and refuses replacing any existing private runtime. The Recovery Scheduled Task uses this interpreter if provisioned; existing Recovery scheduled tasks are never silently rebound by a Normal reinstall. Windows CI includes real PowerShell negative tests for mismatched hash, traversal and overwrite. The default without a supplied approved archive remains shared Python and **does not** satisfy independent Recovery interpreter acceptance.

**Safety/Reality:** A caller-supplied SHA-256 checks only bytes against the **caller-selected** hash, not independent authenticity of the publisher. No trusted official package or hash has been approved here; no private Recovery Python has been installed on real Nodes and no actual Windows Normal-Python-loss/ONE recovery Receipt exists. Same-user filesystem access and shared Node credentials remain relevant risks. The official Canonical IR in Oracle has not been CAS-published; this is a source-side IR proposal update, not a verified live IR transition. PR #2271 remains Draft, unmerged, not deployed.

---

## 2026-11-12 — #1682 fresh LKG status evidence guard (PR #2271 source only)

The read-only LKG fallback must not infer a successful Recovery-to-ONE roundtrip from subprocess exit code alone. The runner now clears the previous LKG status file before the test and verifies a **freshly written, schema-valid status** with `one_transport_roundtrip=true` and `recovery_update_authorized=false` / `adapter_download_verified=false`. Exit-zero without fresh result is classified failed; the active B status remains failed and A/B metadata remains unchanged. Regression tests cover stale success and valid fresh status. This is still a source-level check; it does not provide cryptographic receipt verification or a live Windows Recovery demonstration.

---

## 2026-11-12 — #1682 Recovery interpreter readback and probe binding fix (PR #2271; source only)

Further review found normal reinstall preserved the existing Recovery task's Python executable **but** ran Recovery bootstrap and live ONE probes with the new Normal Python before reading the task action. The installer now validates the existing Recovery Scheduled Task first and uses that **actual preserved interpreter** for bootstrap/readiness; only an initial installation uses the freshly discovered Python. No existing task is rewritten. Contract tests guard ordering, interpreter selection and no Normal-Python probe.

This prevents a misleading check with the wrong interpreter. It does NOT provision or demonstrate a fully independent Python runtime, recover from a missing interpreter, or produce a Windows ONE Receipt; actual Canonical IR remains uncommitted in Oracle. PR #2271 Draft/unmerged/uninstalled.

---

## 2026-11-12 — #1682 Recovery scheduled task retention across Normal reinstall (#2271 source only)

Source review found canonical `install-agentos.ps1` used `Register-ScheduledTask ... -Force` during **every** Normal reinstall, re-binding Recovery to the Normal install's then-current `$PythonPath` even though Recovery source/slot bytes were preserved. Reinstall now detects an existing `AgentOS Recovery ONE Probe` task, validates its recognized launcher path, root/config/status arguments and existing executable, and **preserves its original action and schedule** instead of recreating it. An unknown/missing interpreter/task action fails closed rather than silently replacing a protected task. First enrollment still creates its read-only probe task and includes LKG diagnosis on corrupt pending B.

This is a binding-preservation fix, not independent interpreter provisioning, protected OS ACLs or proof that recovery survives a broken Normal Python installation. Normal reinstall still performs a probe using the installer-selected Python to establish a live roundtrip, and it has not been tested on a real Windows Node. Evidence needed: read back the actual Scheduled Task action/triggers/Python executable before and after a Normal update; run a separate broken-Normal-Python Recovery probe drill and obtain a real ONE receipt. The Canonical IR proposal now tracks that validation; official Oracle IR has not been published in this session.

---

## 2026-11-12 — #1682 LKG Recovery ONE diagnostic without bypassing rollback authority (PR #2271 SOURCE ONLY)

The previous scheduled Recovery probe failed closed when a pending B slot image was corrupt, correctly preserving ONE authority but losing **all Recovery-to-ONE probe liveness** even if protected A remained healthy. The existing `recovery_slot_runner.py` now provides an explicit `--diagnose-lkg-when-pending-corrupt` mode, wired into the canonical `install-agentos.ps1` scheduled Recovery task. On corrupt pending B with SHA-256 verified protected LKG, it can run the read-only A probe against ONE and record `lkg-diagnostic.json` / `lkg-rescue-diagnostic.json`, while **keeping the primary active status unsuccessful and leaving `slots.json`, pending operation and LKG completely unchanged**. A passing LKG probe never means a rollback, active Recovery recovery, authorized update or ONE Receipt. Corrupt LKG/other invalid states still fail closed. Tests verify successful and failed isolated diagnostics, no A/B state mutation and no false rollback/receipt.

The existing ONE Maintenance Owner must still implement trusted staged package authorization, durable interlock transitions, protected A/B rollback and real Windows/ONE readback receipts. Canonical IR proposal/decisions updated accordingly, but **the actual Oracle Canonical IR has not been CAS-published from this GitHub-only change**. PR #2271 remains Draft, unmerged and not deployed.

---

## 2026-11-12 — #1682 scheduled Recovery runner unauthorized rollback fixed (#2271 SOURCE ONLY)

Identified an actual authority bypass: the independent `recovery_slot_runner.py` previously rewrote `active=A` and cleared `pending` on a corrupted pending B image during a routine scheduled health check, without a ONE durable interlock transition or authorized rollback Receipt. The code now **does not mutate A/B slot state during probe runs**; it fails closed with `recovery_pending_corrupt_rollback_authority_required`, preserving pending and the protected LKG for the existing governed `recovery_upgrade_promotion.revert_pending` operation. The slot check also refuses symlinked slot directories, and tests verify no state mutation or unauthorized process execution.

**Safety boundary:** This prevents silent state divergence but can temporarily leave the independent Recovery probe offline until the authorized host reconciles and rolls back. Real ONE authorization, maintenance binding and a Windows live rollback/Recovery Receipt are STILL outstanding, as is a real Canonical IR CAS publish/readback. The structured IR change proposal and #1682 work ledger include this deficit; this source PR remains Draft and not deployed.

---

## 2026-11-12 — #1682 IR CAS interrupted-selector recovery (PR #2271; source-only)

Added `--resume-selector-only` to the same `scripts/publish_recovery_1682_ir.py` to recover a crash **after** a Canonical IR generation is published but **before** the Active Continuation selector is updated, without publishing another IR generation. It verifies that the authoritative `agentos-core` IR and execution head match, the IR is the #1682 handoff and has a real parent, and the selector remains on that precise parent before performing guarded selector CAS and readback. Already-current selectors are idempotent; missing/other-project/stale/concurrently updated selectors fail closed. Re-running `--from-current --apply` after a successful publication is unsafe because it creates unnecessary IR generations. Source tests and the updated IR proposal reflect this next action.

**Reality:** CI pass is not a live ONE CAS Receipt. Official Canonical IR and selector have **not** been published or reconciled on Oracle by this session, PR #2271 is still Draft and not deployed, and no independent Recovery rescue Receipt exists.

---

## 2026-11-12 — #1682 Canonical IR automatic generation read + guarded selector CAS (PR #2271)

Source-only continuation: `scripts/publish_recovery_1682_ir.py --from-current` now reads the actual `agentos-core` Canonical IR generation from the authorized ONE data root instead of requiring manual copy of parent IDs. It refuses mismatched execution-head / IR versions and delegates the actual write to the existing `advance_canonical_ir` CAS publisher; only new child IDs are generated. `--sync-active-selector` requires `--apply` and only updates a pre-existing `agentos-core` selector that still points to the exact parent generation. `activate_continuation(expected_previous=...)` compares under the existing selector file lock to avoid overriding a different Executor's active project. Both Canonical IR and active selector require authoritative readback after publishing. `ir_published=true` describes only a successful CAS generation; `runtime_accepted=false` and `recovery_live_receipt=false` remain until separate evidence.

**No actual Oracle ONE publish has occurred in this GitHub-only session**. PR #2271 remains Draft, unmerged, uninstalled and without a real Recovery Receipt. Do not mark the official Canonical IR or active selector as synchronized until ONE produces the real CAS publish and exact readback.

---

## 2026-11-12 — #1682 / PR #2271 Recovery IR continuation checkpoint (SOURCE ONLY)

**Truth boundary:** [PR #2271](https://github.com/alston-personal/agentmanager/pull/2271) remains **Draft and unmerged**. Source-level Normal/Recovery maintenance protections, independent Windows read-only ONE bootstrap probe, A/B slot integrity, staging/host-only promotion primitives, crash-persistent interlock, audit and cross-store restart reconciliation have source tests and GitHub CI. NONE of this is evidence that a trusted ONE authority callback, protected OS anti-tamper, formal B-slot updater, live Node deployment or end-to-end Recovery Receipt exists. Do not record those as DONE.

**Canonical IR consistency:** Source-controlled proposed goal/decisions/evidence/pending steps live at \`docs/recovery-1682-canonical-ir-proposal.json\`. \`scripts/publish_recovery_1682_ir.py\` calls the **existing** \`agent_core.canonical_ir_handoff.advance_canonical_ir\` under explicit expected/new generation \`index_id/ir_id\` CAS; default is dry-run. The current Oracle ONE generation has NOT been observed from this session, so \`ir_published=false\` and no canonical IR CAS publication or active selector update is claimed. Pending acceptance: ONE current-generation read -> authorized CAS publish -> exact receipt/readback -> active continuation selector matches new generation. See \`docs/VERSION_CONVERGENCE_SIGNAL.md\`.

**Next action:** Existing ONE Runtime/Maintenance Owner must bind real signed authority, fresh Normal rescue, exact signed candidate manifest and ONE Receipt to the existing durable gate, using #2271 rather than a parallel PR or second update system. Then run an authorized disposable Windows Node drill: normal failure -> Recovery authenticates to ONE -> trusted repair -> normal service restored -> independent Receipt. Do not disturb current live clients before this evidence exists.

---

## 2026-11-11 — #2198 transactional Windows Realm cutover contract (explicit approval)

After protected-main #2266 stage-only proof, a separate `scripts/windows/commit_staged_realm.ps1` is packaged into the existing Thin Client Windows installer. It requires the local operator's explicit `-CommitApproved` flag and an approved, separate `AgentOS-realm-stage-...` folder. The script validates unchanged Node identity, destination tenant ID, matching fresh staged lease (<=600s), target bearer-authenticated health and original health before touching active state. Only the *known* hidden Windows Supervisor shape is supported (current single-task installer or prior task+watchdog); unknown task actions fail closed. It stops the tasks, refuses to proceed if a Python Thin Client daemon still runs, uses Windows atomic File.Replace to swap staged credential while preserving old bytes in a local rollback file, restarts the prior Supervisor, checks the active Realm and sends a **fresh** authenticated heartbeat. A failing post-switch check triggers a reverse atomic File.Replace, Supervisor restart, and explicit distinction between `ROLLED_BACK_VERIFIED` and `ROLLBACK_UNVERIFIED`. No token or cookie is printed; staged credentials remain device-local. The script does not change the old Realm's stored node binding, migrate data, or grant authority in a new Realm.

**Governance:** This is code+CI only until an authorized real Windows device proves the complete switch and old-binding recovery path with receipts. The stage-only script never automatically invokes this cutover; a user/operator approval is required at the device. Cross-Realm permissions remain controlled by the destination Realm Owner's separate code approval. The tenant ONE autonomous scheduler/learning is still separately unverified (`one_runtime_attested=false`), and the signed-in Google `register@milkcat.org` platform admin Session remains separately unverified.

## 2026-11-11 — #2198 safe Realm rebind staging; live cutover intentionally gated

After Windows recovery PR #2263 (`main@487d37002b1644e25fe63d8044ee7cd01a785d65`), the existing `bootstrap_clean_windows_node.ps1 -SwitchRealm` was still destructive: it backed up then removed `state/client.json` **before** the target Realm's Owner approved and the Node claimed its credential. This is unsafe for any active Node (including the WoW desktop). The current mitigation routes an explicit cross-Realm `-SwitchRealm` through a *separate staged installation root* and `client.stage.json`; protected-main `client_cli.py join --stage-only` requires a fresh separate stage file and verifies actual target health and bearer-bound heartbeat after Owner's authorized code approval/claim, without installing a new Supervisor. Old `client.json`, policy, node daemon and old Realm are not removed or switched. The Windows installer parser CI includes this real bootstrap script. No arbitrary old Realm binding or duplicate token is silently migrated.

**Not yet supported:** the final two-phase **commit** of the active Node to the staged realm. It requires preserving and recovering old config, supervisor stop/restart and on-target heartbeat proof, with deterministic rollback/receipt on failed cutover. The current script emits `agentos_realm_switch=STAGED_VERIFIED`, `agentos_active_binding=PRESERVED`, and `agentos_realm_switch_cutover=NOT_AUTHORIZED_UNTIL_SUPERVISOR_ROLLBACK_VERIFIED`; it must not claim a successful switch. Staging is also not evidence of an independent tenant ONE executor or a real user's browser OAuth role.

## 2026-11-11 — #2198 Windows tenant bootstrap source recovery (#2263)

Protected-main Windows bootstrap had a truncated `RealmId` guard and duplicated script body after #2260, while the thin-client installer omitted imported desktop/executor/social modules. Existing [PR #2263](https://github.com/alston-personal/agentmanager/pull/2263) reuses the valid `core/integration` Python resolver and installer module manifest, retains explicit `realm-u-<24hex>` targeting and owner-approved device claim, and preserves legacy ONE defaults. Windows syntax and isolated installed package checks are necessary source/CI gates, not proof of a live Node.

**Safety boundary:** the existing `-SwitchRealm` path is not transactional: it backs up and removes current `client.json` before a new Realm claim is authenticated. Do **not** direct users to run it for rebind until a staged new credential has been validated, a rollback path proved and Node identity isolation accepted. Neither successful source CI nor install proves authenticated `register@milkcat.org` administrator Session or external tenant ONE runtime.

## 2026-11-11 — #2198 minimal tenant Node heartbeat after device claim

Existing [PR #2260](https://github.com/alston-personal/agentmanager/pull/2260) merged at `bb26ccc76130d5f19e60aa3a3583f27a5e3c9a16` with Windows, Linux, Control Inbox and Control Plane guards passing. It repairs the Windows installer and aligns the first independent Realm Node request/approval/claim path with `/v1/realms/<realm-id>/join/*` without modifying legacy node enrollment. This is source/CI, not a real first device receipt.

Follow-on source contract reuses the existing tenant `RealmFabricStore`, per-tenant `NodeRegistry` and Gateway for **bearer-secret-bound**, Realm-scoped Node heartbeat, bounded bootstrap, empty task pulling and pending-task receipts. The Thin Client uses `/v1/realms/<realm-id>/heartbeat|health|bootstrap|tasks|benchmark|receipts` only for `realm-u-...` on the AgentOS host; legacy `/v1/*` remains unchanged. No OAuth cookie becomes a Node credential. Cross-tenant credentials, mismatched Realm/node/manifest, missing bearer and forged unknown-task receipts are rejected. The deployment workflow is updated to auto-release the actual changed Gateway/tenant runtime paths via the same governed immutable Oracle lane. Private device tokens are never returned through owner Node Map or logs.

**Strict stage boundary:** the minimal tenant bootstrap is not an independently operational tenant ONE scheduler, so `one_runtime_attested=false`, and the uplift/benchmark action returns `ok=false` rather than marking the device A7 ready. A real disposable/authorized physical Node must still do claim→fresh heartbeat→Node Map, then tenant ONE dispatch/Receipt needs independent runtime acceptance. Source tests/PR green/automatic deployment cannot replace those receipts.

## 2026-11-11 — #2198 independent tenant Node device-flow routing gap

Existing `/my-one` instructs tenants to request a device code at `https://agentos.milkcat.org/v1/realms/<realm-id>/join/request`; the older `agentos_node/thin_client_transport.py` always sent to `<one_url>/v1/join/request` with a blank `manifest.realm_id`, so it could not satisfy the independently provisioned Realm Fabric device API. Targeted fix extends the **existing** CLI `join --realm-id realm-u-<24 hex>`, transport request/status/claim, and Windows `bootstrap_clean_windows_node.ps1 -RealmId` to route to the explicit tenant path while preserving the legacy ONE URL join path and preventing silent switching of already enrolled nodes. Tenant enrollment accepts only the AgentOS public origin and an exact Realm ID; owner code approval still requires verified, same-origin Owner Session and the device still holds its own claim secret.

**Acceptance boundary:** source tests of request/status/claim and Owner isolation are not evidence of an actual external device, fresh heartbeat, tenant runtime or task Receipt. Tenant-specific heartbeat/task delivery is a separate explicit runtime integration gate and must not be marked complete from device claim alone. An authorized disposable/new Node and real Owner session remain necessary for golden path. No cross-tenant credential reuse or automatic forced Realm transfer.

## 2026-11-11 — #2198 serving Dashboard admin identity configuration attestation

Production Control Plane already accepted `main@db35199b2bcb73fa388ee5451d2d7f6953bfa9c9` via [Run 42992742781](https://github.com/alston-personal/agentmanager/actions/runs/42992742781); its independent GitHub `report-release-receipt` posted a success receipt to original #2198 automatically. Public anonymous `/welcome` and role-aware account-header markup passed, but the signed-in `register@milkcat.org` effective `role=admin` has **not** been observed.

The historical owner-authorized grant in #449 created a private provider-qualified allowlist under the owner user HOME. New bounded read-only probe `scripts/inspect_dashboard_admin_identity_user.py` is invoked *after* the existing Dashboard blue/green cutover, using the active Nginx upstream port to discover its **serving process** UID and its private owner-only identity file or effective environment. It returns only `PASS/MISSING/UNKNOWN`, plus process/file classification; no allowlist entries, OAuth subjects, cookies, credentials or write mutations. The existing release's separate Issue reporter adds that **configuration-only** classification to #2198 via a constrained GitHub job output. `PASS` is **not** an authenticated browser Session receipt and cannot grant admin authority or tenant Owner access. `MISSING/UNKNOWN` is diagnostic evidence requiring review, not permission to auto-grant a role. Existing immutable deployment acceptance and rollback remain unchanged; the optional configuration probe occurs afterwards. Until a real Oracle run and original Issue comment confirm this feature, source/CI is not deployment evidence.

## 2026-11-11 — #2198 unattended Oracle deployment receipts (PR #2255)

Verified existing production Control Plane Run [42965407789](https://github.com/alston-personal/agentmanager/actions/runs/42965407789) completed successfully for exact `main@1ef305c623d5b41165b5af807ce54187a53d0904`. Its Oracle job log contains `agentos_control_plane_login_release=PASS`, an accepted immutable source path matching that SHA, `shared_auth_providers_configured=4/4` and Realm provisioning `initialized=1, blocked=0`. This is a deployment and anonymous-route acceptance receipt, **not** evidence of a live `register@milkcat.org` Google `role=admin` session, signed-in `/platform` authorization, or tenant Node/ONE runtime.

Source change in PR #2255 extends the **existing** `.github/workflows/oracle-agentos-login-control-plane-release.yml` with a separate least-privilege `report-release-receipt` job that publishes an idempotent Actions Run ID + exact source SHA + deploy result to the original #2198 after **success or failure**. It uses `needs: [deploy]`, `if: always()`, `issues: write` only in the report job, and no SSH credentials; the rollout, rollback and acceptance gate remain unchanged. Source CI is not proof the new reporting job has run in production until its main-push deployment and comment are observed. The connected GitHub API can also discover Runs automatically via `/repos/alston-personal/agentmanager/actions/runs?head_sha=<sha>&per_page=100`; do not ask the owner to find an Actions URL when this lookup is authorized and available. The reusable run-discovery rule is documented in `docs/GOLDEN_PATH_RUNTIME_REPAIR_DISCOVERY.md`.

## 2026-11-11 — Rain Exit r20 one-shot production command prepared after #2245

Following specific user approval, PR #2245 (the targeted Google Flow prompt-editor reacquisition/fill repair) was squash merged to `main@3dd3e095671dbcf5f292b83be083c2da18ef8dbe`. All 11 PR checks passed. The last source-pinned production Run `42986353884` on older `main@372f81a531d8251ef9f5a18774143835a7134813` genuinely reached Oracle GUI but returned `PLAYWRIGHT_TIMEOUT` at `PROMPT_INPUT_BEGIN`, failed shot `s01`, with no MP4. Rerunning that immutable run would not test the new fix.

The exact existing `.agentos/commands/vision-studio-rain-exit.json` approved production nonce is advanced `rain-exit-approved-20261111-r19` → `r20`, with `schema`, `approved:true` and single project `rain-exit-v001` unchanged. This is a **prepared one-shot command only** until explicitly approved and merged to protected `main`; existing `Vision Studio - Rain Exit` push trigger source-pins the new merge commit and dispatches `media.vision-studio/produce` through ONE. It may use approved Google Flow generation credits; no uncapped retries. Acceptance requires run ID, ONE Request ID, real Oracle receipt, four shot artifacts and final 10-second MP4 with camera IR provenance. Never claim successful production from CI or initial dispatch alone. Original owner WorkItem #1160.

## 2026-11-11 — Rain Exit Flow prompt-input timeout after mode transition (#1160)

The newly approved command `rain-exit-approved-20261111-r19` was merged to main source `372f81a531d8251ef9f5a18774143835a7134813`. Existing [Vision Studio workflow Run 42986353884](https://github.com/alston-personal/agentmanager/actions/runs/42986353884) passed signed GitHub OIDC, authenticated ONE catalog, and dispatch to Oracle GUI worker with `request_id=agentos.vision_studio.produce-1794385283-b3f5bced`. Real worker returned `ok=false`, `vision_studio_flow_error_class=PLAYWRIGHT_TIMEOUT`, `vision_studio_flow_stage=PROMPT_INPUT_BEGIN`, and `vision_studio_failed_shot=s01`; no first clip or final MP4 was produced. Previously observed `Try it now!` entry is no longer the blocking stage.

**Suspected narrow cause, not yet proven:** `scripts/generate_google_flow_user.sh` held a previously resolved prompt element while clicking Image and Video controls, which can replace the prompt DOM and leave the old element stale or non-actionable. The next bounded, source-controlled change resolves the prompt again **after** media mode transitions, returns a bounded `PROMPT_AFTER_MODE_SWITCH_MISSING` result when no visible editor exists, and uses Playwright `locator.fill` with a screenshot and sanitized UI-controls digest on errors. This does not select a random existing project, change session login, bypass Google Flow credit approval, trigger generation during PR checks, or change any four-shot camera IR. Only a separately approved protected-main merge and a **new source-pinned production command** can establish real repair success. Parent WorkItem remains #1160.

## 2026-11-11 — Approved Rain Exit Flow GUI production command r19 (existing #1160)

Following explicit user approval of the Flow landing CTA fix in PR #2241 (merged main at `c15a149676ec19632017ed873164701fe84d3541`), the existing one-shot production command `.agentos/commands/vision-studio-rain-exit.json` is advanced from nonce `rain-exit-approved-20261111-r18` to `rain-exit-approved-20261111-r19`. Scope remains exactly `approved: true` and `project_id: rain-exit-v001`. This change alone dispatches nothing before the command is merged to protected `main`; the existing `Vision Studio - Rain Exit` push workflow then source-pins the new merge commit and requests the existing ONE Runner Window `media.vision-studio/produce` action on Oracle GUI. The earlier production Run `42945784895` was pinned to the older source and returned a real `UI_UNRECOGNIZED`/missing s01 artifact; it cannot verify the new `Try it now!` navigation. The new run must provide a unique Actions Run ID, ONE Request ID, actual worker receipt, first shot and all 4 video artifacts, 10-second final MP4, and camera IR provenance. Any failure is recorded as bounded evidence, with no claim of completed video. One-shot production can consume approved Google Flow credits subject to existing quota and authorization policy. Parent WorkItem #1160.

## Vision Studio / Google Flow UI entry regression (2026-11-11; #1160)

The first real Rain Exit dispatch after repairing Gateway and OIDC succeeded end-to-end through ONE: request `agentos.vision_studio.produce-1794374674-76941892` on Oracle GUI worker, source `836639cb6c7a4f0ecbb6636387c8bb3492f5fb47`. Worker reached authenticated `flow.google.com` (FLOW_LOADED) but returned `UI_UNRECOGNIZED` and `SHOT_ARTIFACT_MISSING s01`; actual visible landing button was `Try it now!`, absent from legacy entry-button patterns. Existing `scripts/generate_google_flow_user.sh` now checks the exact localized/current landing CTA before searching for new-project/prompt controls. Never choose an arbitrary existing project as fallback. If no suitable new-workspace input is available, stop with a bounded UI status and no generation charge. The four-shot production YAML, Camera Motion IR, costs and source-pinning behavior are unchanged. Evidence of successful video still requires a **new, explicitly source-pinned** approved run with real four clips, MP4 and sanitized ONE Receipt; this UI fix is code-level only until verified by Oracle.

## 2026-11-11 — Rain Exit shared Gateway overwrite / exact OIDC carrier (#1160)

**Observed cross-release regression, not a Reader defect:** Oracle Core gateway deployed from `core/integration@28c503d` passed at 03:49:45 UTC. A concurrent main-based AgentOS Control Plane Login Release (Run 42955207787, source `1db240ab`) performed a Blue/Green Dashboard switch at 03:50:23 UTC, replacing the Gateway route with main's intentionally read-only GET dispatch variant. Rain Exit approved production Run 42945784895 (attempt 3) passed `vision_studio_intent_live=PASS` but at 03:50:30 UTC received `runner_window_submit_http=404`, `Realm gateway route not allowlisted` for `POST /v1/dispatch`. No Oracle video generation or production Receipt occurred. Root is inconsistent shared Gateway route ownership across release sources.

**Constrained reconciliation on main:** the existing shared Realm Gateway proxy forwards only exact `agentos.runner-window-dispatch/v1` `media.vision-studio/produce` with single project `rain-exit-v001`, 40-hex pinned commit, and bearer header; all other unknown public dispatch writes remain 404. GET only the `agentos.vision_studio.produce-...` correlated receipt path is routed; upstream ONE still validates cryptographically signed OIDC, exact workflow identity, trusted ref, event, source-SHA, scheduler and worker authority. Include the exact `vision-studio-rain-exit.yml@main` push-only OIDC carrier from Core PR #2231 in main so later main-based Dashboard login releases do not roll back OIDC authorization. The existing Gateway PR clean-Next acceptance tests approved POST→upstream-unavailable 502, unrelated POST→404, permitted correlated receipt read→502, with no real production dispatch in CI.

**Acceptance remains live:** deployment to the effective Dashboard Blue/Green slot and actual ONE readback plus correlated POST→202, worker receipt and 10s MP4. No result is claimed from source/CI alone. Preserve original #1160 and #1682 single branch convergence work; do not add a parallel media service or generic Control Inbox permissions.

## Vision Studio approved main-source production dispatch (2026-11-11)

Existing `.github/workflows/vision-studio-rain-exit.yml` now accepts an **explicit approved command-file push** on `main` as well as `core/integration`, without widening the push trigger to ordinary code changes, and retains the existing `workflow_dispatch` interface. Existing governed production work uses GitHub OIDC Runner Window `media.vision-studio produce` with its exact GitHub source commit, `rain-exit-v001` fixed project, timeout and existing authorized user/receipt checks. The command `.agentos/commands/vision-studio-rain-exit.json` has a one-time owner-directed nonce for 2026-11-11. This dispatch-on-merge must be inspected for actual Action Run, Runner Window/Oracle dispatch and MP4/Production Receipt; CI green or a push event is not itself proof of render. This change does not grant arbitrary Control Inbox actions, reset sessions, add a new workflow, or guarantee paid provider capacity.

## Vision Studio camera-motion IR (2026-11-11; source candidate)

Existing Vision Studio #1160 `examples/vision-studio/rain-exit-v001.yaml` now carries optional `shots[].camera_motion` version 1 in addition to legacy `camera` prose. `agentos_node/vision_studio_camera.py` compiles motion type/direction/speed/start/end framing/subject lock to bounded natural-language camera instructions, with fail-closed invalid values and a legacy `camera` fallback. The existing `scripts/produce_vision_studio_user.sh` now materializes that compiler, project manifest and the pre-existing Google Flow generator from the SAME `AGENTOS_SOURCE_COMMIT`, verifies exact shot ID/order/count and adds the compiled camera instructions to each existing hardcoded content prompt. This avoids the previous source/production mismatch in which the YAML camera fields never reached the generator. It preserves four shots, timing, identity continuity, shot assembly, final file and receipt schema. This is a prompt-direction feature, **not** proof that MiniMax/Seedance/Flow faithfully executes every camera command. CI/unit tests and a real authorized Oracle 10-second Rain Exit MP4 with visual review and sanitized receipts are separate acceptance requirements. Do not publish or claim video results before live receipt.

## Shared Threads public-reader URL ingress (2026-11-11; candidate)

The canonical Core social read path `agentos_node/social/public_threads.py` now includes bounded HTTPS Threads `/share/<id>` resolution before fetching canonical post HTML. The unchanged product-neutral capability `social.threads.public_post.read` is the authority that Vendor, LeopardCat Tarot, Mio and Hermes should consume, with the existing Vendor Playwright Reader treated as an optional browser transport/legacy adapter, not a new shared capability owner. Vendor PR #32 is retained for its product compatibility path; the Core change has explicit malicious-redirect and untrusted-input regression tests. Source merge alone is **not** proof that each product's current runtime route has been switched, that Oracle has deployed the Core source revision, or that `BAaVMSEntH` was retrieved. Collect actual authorized read-only Oracle/ONE source and Hermes receipts before claiming completion. No social publication, login bypass, new Reader daemon or duplicate scheduling authority is permitted.

## Vendor Threads public Reader release pin (2026-11-11; candidate)

The existing Oracle Vendor publisher workflow now targets the merged Vendor Reader source `e7a5d5a6864612f322393b40dd4add04874192b2` (vendor-reputation-service PR #32), replacing the earlier `42e88fd45bd25ae34bad6ff665b02d582759796a` release pin. That Vendor commit includes the bounded `/share/<id>` to canonical `/@author/post/<id>` resolution in the existing public Reader. The workflow is reused rather than creating a second deployment carrier. It still performs a **full Compose build**; this is not a Reader-only rollout and must respect current Vendor/Studio release ownership and production continuity. Source alignment, PR CI, and merging do not prove actual Oracle deployment. Acceptance requires successful canonical workflow and sanitized version/health readback from the existing `threads-reader` service on localhost port `18766`, then verified read-only source evidence for `https://www.threads.com/share/BAaVMSEntH` before handing it to Hermes #2120. Never infer a Threads post body, publish/reply, or count a Hermes ONE lifecycle receipt from source merge alone.

## Registered AgentOS slash command through ONE — source implemented, live acceptance pending (2026-11-10)

PR #2195 reuses Themis `/status-diff` manifest and `scripts/themis_status_diff.py` without introducing a ChatGPT-specific executor. `scripts/resolve_agentos_command.py` produces a declarative `agentos.command/invoke` Runner Window intent; `scripts/submit_agentos_command.sh` delegates submission and bounded Receipt polling to existing `scripts/agentos_dispatch.sh`. ONE Runner Window action `agentos.command.invoke` is admitted through `agent_core/runner_window.py`, `agentos_node/bootstrap_scheduler.py` and the trusted `bootstrap_control.py`, which **independently** allowlists only `/status-diff` paired with `themis.inventory.diff` and calls installed Themis, never a caller-provided runner or shell. Returned Receipt projects a bounded Markdown report, inventory summary, Git state, Atlas cycle and delta. Registration is not execution authorization: the general resolver can parse existing manifest names, but Runtime currently admits ONLY the exact `/status-diff` + `themis.inventory.diff` pair. Further commands require reviewed Runtime handlers and capabilities. This chat's GitHub connector is currently read-oriented rather than an authorized ONE submit tool. **NOT DEPLOYED / NOT LIVE ACCEPTED** until main merge, real installed SHA + ONE dispatch ID + oracle-origin receipt + caller readback. Existing Themis and ONE infrastructure remain authoritative; no new scheduler, role, or task engine.

# AgentOS Current Architecture & Reality

## Galaxy monitor child-failure redaction during branch convergence (2026-11-12)

The immutable Galaxy experiment queue now persists and reports only an exact
allowlist of child-monitor failure classifications. Arbitrary stderr is reduced
to `UNCLASSIFIED_CHILD_FAILURE`, so credentials, account data, post text, and
free-form trace output are not copied into queue state or logs. A later
successful observation clears both the generic error and its bounded class.
Focused tests cover accepted markers and reject marker lines with appended
untrusted content.

This is a source-level extraction from the legacy `core/integration` lane. The
historical Oracle readback probes remain tied to that lane's OIDC/deployment
carrier and are not copied as if they were a main-authorized runtime. Merge and
CI do not prove Oracle deployment, a real Galaxy observation, or learning.

## Fail-closed executable task quality contract (2026-11-11)

AgentOS separates historical prose TODOs from executor-eligible work. Every new executable task written through project registration, `add_todo`, Architect, White Hat, Command Center registration, or the central board projection must use `description | workspace=<path-or-repo> | acceptance=<command-or-evidence>`; `prerequisite=` is supported when sequencing matters. Generic placeholders such as `Define objectives`, `Break work into milestones`, and `Execute and report progress` are forbidden. The shared validator is `agent_core/task_quality.py`. Lobster applies the same validation at selection and immediately before execution, so manually inserted or historical underspecified tasks fail closed rather than reaching Paw. Quota exhaustion opens a 1800-second circuit without consuming three task attempts or converting the task into a generic verification failure. This guard does not mechanically rewrite historical STATUS files; owners must refine them deliberately.

Oracle completion-controller run `42955632229` installed immutable release `d3578dd7eb80f36131cd0ab6d749e80b1381e69c` and restarted `lobster-engine.service` from that exact release. A live runtime probe rejected the historical placeholder forms, accepted a fully scoped task contract, classified the observed `RESOURCE_EXHAUSTED` response on the first attempt, restored the task to pending, and entered the 1800-second cooldown. This is runtime acceptance for the task-quality/quota guard only; it does not prove Paw provider capacity or completion of the queued Vendor work.

## Vendor release Receipt governance (2026-11-10; candidate)

The first file-transport Oracle run 42786582114 successfully checked out Vendor source 42e88fd, applied Migration 008 (schema readback PASS), brought up and read back the API, and returned source registry v2 with `active_sources=2`, `canonical_state=resolved`, `registered_input_alias=1`, `unique_source_objects=2`. The overall workflow remained FAILED because the old source assertion expected the removed `new_source_registered` key and the final evidence commit tried to push directly to protected `main` (GH013; protected-branch rule correctly rejected it). The bounded correction validates the actual canonical v2 contract and retains sanitized JSON receipts as GitHub Actions artifacts, with no protected-main bypass or secret printing. Require terminal workflow SUCCESS and artifact inspection before marking this release fully accepted. The shared AgentOS execution / readback mechanism is already implemented and is not being rebuilt.

## Vendor Oracle script-file transport (2026-11-10; candidate)

Oracle Vendor deployment runs 42785844403 and 42786199377 both returned empty sanitized JSON output, including after redirecting stdin for Docker Compose operations. The release transport was still executing the remote Bash program directly from SSH stdin, where any child can consume the command stream. The bounded fix delivers the existing script as a base64-encoded temporary shell file over authorized SSH, runs Bash from the file, deletes it on exit, emits non-secret stage markers to stderr, and fails closed on an empty Receipt. No alternate executor or authorization bypass is introduced. Migration 008 and API delivery remain unverified until the workflow reports terminal success and actual JSON/health readback.

## Vendor Oracle SSH stdin isolation (2026-11-10; candidate)

The first post-merge Vendor Oracle deployment run 42785844403 returned an empty remote JSON stream and failed receipt parsing; no successful migration/API deployment was asserted. The existing publisher sends its remote Bash program over SSH stdin. Nested Docker Compose commands that inherit stdin may consume the remainder of the remote program. The bounded correction redirects stdin from `/dev/null` for commands that do not need it, while preserving explicit SQL-file stdin for migration execution. Acceptance requires an independent successful Oracle run, validated JSON receipt including Migration 008 and live API readback. This is a source-level suspected cause until the rerun proves completion.

## Vendor/Studio approved-source release alignment (2026-11-10; candidate)

The existing Oracle Vendor service publisher now pins the merged Vendor approval adapter (`vendor-reputation-service#31`, `42e88fd45bd25ae34bad6ff665b02d582759796a`) rather than the old service source. For a persistent PostgreSQL volume, it starts/checks the existing DB, applies existing schema files 002/007/008 before promoting the new API image, verifies `vendor_mentions.review_version` and `review_decisions`, and records the review schema in the sanitized deployment evidence. Source-registration replays are allowed without assuming one new source per deployment. The existing Studio `/vendors/` publisher pins the merged search consumer (`studio-web#148`, `fb7b9f0b10f2818f9c998ae16fac3752b23dd67d`). These workflows remain independently governed; release order is Vendor DB/API first, then Studio consumer. No new execution facility is introduced. This source update is not Oracle runtime proof: require the corresponding GitHub deployment jobs and live API/public source readback. No reviewer identity is synthesized; the distinct reviewer credential must be provisioned server-side by the authorized identity owner before real approvals, and a nonempty evidence/mention approval Receipt must result from an authorized actor.

## Event Facility subscription-root correction (2026-11-10)

After #2178 and #2187 deployment, the new independent facility timer was installed on Oracle, but there were no canonical `pdca/event_receipts/` or `pdca/event_deliveries/` records. Source inspection found the facility shell worker resolved `personas/<slug>/pdca/event_subscriptions/<name>.json` by walking up only **two** parents, producing `.../pdca` instead of `.../<slug>`. That mislabels `slug=pdca` and causes the standalone CLI's subscriber target identity validation to fail. The correction walks up **three** parents and adds a path-identity regression test. This is a confirmed source defect, **not yet proven as the runtime's only failure** until Oracle logs and persisted post-deployment receipts are inspected. Source+authoritative docs are updated together; do not infer event facility live success solely from merge, install or CI.

## Social Runtime convergence source contract (2026-11-10)

The Social Gateway deployment health check now reaches the configured local Nginx HTTPS route with the canonical Host/SNI and certificate verification, so blue/green Dashboard upstream selection does not require a guessed listener port (`scripts/deploy_social_runtime_user.sh`). Galaxy Monitor migration rewrites its existing owner enablement drop-in to the same immutable release and rejects effective units referencing the mutable checkout; queued post monitors resolve their child script from that release (`scripts/migrate_galaxy_monitor_immutable_runtime_user.sh`, `scripts/run_social_post_experiment_queue_user.py`).

Social post observations retain v1 compatibility while adding exact returned-caption SHA-256, age-based maturity and conservative source-evidence readiness. Numeric provider metrics never grant analysis eligibility or causal claims; precision remains unverified (`agentos_node/social/post_experiment.py`, `docs/SOCIAL_POST_EXPERIMENT_CAPABILITY.md`). Focused coverage lives in `tests/test_social_post_experiment.py` and `tests/test_galaxy_monitor_immutable_runtime.py`. The Social Post Experiment and Core Social Runtime PR guards also cover `main`, so convergence runs their validation before merge. These are source contracts: merging does not establish a deployed generation, successful migration or live runtime acceptance; those require node-authoritative execution receipts.

## Event Facility installer acceptance — historical systemd failed latch (2026-11-10)

Post-merge Persona PDCA Heartbeat run `42738460689` confirmed Oracle created/enabled the `agentos-event-facility.timer` symlink, but its installer failed before structural PASS because `agentos-persona-pdca-heartbeat.service` retained a historical failed state (older non-fast-forward `my-agent-data` push). A newer canonical Persona state was subsequently observed at cycle 803, `2026-11-10T06:26:58Z`. This patch keeps a stale canonical state as a hard installer failure but treats an older failed systemd latch as an advisory condition when the authoritative canonical state is fresh within the existing 5400-second recovery window. This does **not** establish Event Facility timer liveness, a persisted daily draw, event emission, wake execution or Persona ACK. Re-run the existing installation workflow and inspect Oracle user units and emitted data before asserting mind-body acceptance. Do not restart Persona PDCA merely to turn an installation check green.

## Event Facility / Mio subscription — independent facility source implementation (2026-11-10)

**Owner-defined contract:** Subscriber `persona:sunlake-milkcat` registers its own nine fictional daily-life event definitions, 42% per-day probability, maximum two occurrences/day, four-hour separation, severity weights and temporary effects in `my-agent-data/personas/sunlake-milkcat/pdca/event_subscriptions/mio-daily-life.json`. The shared, independent `scripts/agentos_event_facility.py` enforces declarative schemas, target identity, allowed effects, deterministic daily count and stable occurrence identifiers. Its code cannot publish to Threads, execute arbitrary subscriber code or promote persona IR.

**Independent facility execution:** The **single shared** `agentos-event-facility.timer` invokes `scripts/run_agentos_event_facility_user.sh` every fifteen minutes in Oracle user systemd (offset to reduce concurrent Git/I/O load), via the existing Persona installer/deployment workflow; it does not depend on either Mio PDCA timer or Social Executor. It scans registered Persona subscriptions from the canonical `my-agent-data` clone, uses the existing shared lock, appends occurrences under `events/events.jsonl`, records bounded draws/emissions under `pdca/event_receipts/` and creates immutable-ID delivery intentions under `pdca/event_deliveries/`. All writes are persisted before any notification.

**Notification and ACK:** Only an allowlisted, installed recipient service is invoked; initially `sunlake-milkcat` maps to the existing `agentos-persona-pdca-heartbeat.service`, invoked by `systemctl --user start --no-block` after successful Git persistence and release of the shared lock. A failed or lost wake is retried on the next shared facility tick when a subscribed event remains newer than the Persona event-consumption cursor, without regenerating the occurrence. Other registered targets are deliberately reported `UNROUTABLE` until their authorized transport mapping is explicitly installed. `persona_pdca_tick.py` no longer draws life events; it observes the canonical ledger, applies bounded once-only energy/mood deltas with mood expiration, records consumed IDs in `check.event_facility_consumption` and marks matching delivery intentions `CONSUMED` in the same Persona data transaction. `WAKE_REQUESTED` means systemd accepted a start request; it does **not** prove the Persona consumed the event.

**Limits/acceptance:** Independent facility service and Mio subscription adapter are implemented only on PR #2178 (DRAFT, UNMERGED, NOT DEPLOYED). Multi-node delivery, transport ACKs, generalized Worker/App routing, dead-letter handling and actual observed Oracle wake and Persona receipt still require verification or further implementation. Do not declare full multi-subscriber availability or event-driven growth from code/CI alone. Platform-visible image publication #1644 and external discussion reply #1825 remain separate uncompleted goals.


## Runtime repair discovery contract

Golden Path development must resolve the existing `agentos.runtime / repair` Runner Window route to the Oracle Bootstrap repair script and independent Action Relay installer before declaring deployment unsupported. The persistent contract and fail-closed checks are in `docs/GOLDEN_PATH_RUNTIME_REPAIR_DISCOVERY.md` and `tests/test_golden_path_runtime_repair_discovery.py`. Existing source and hosted OIDC path are implemented; fresh Oracle installed-release and Node receipts are still required. Do not substitute `node.runtime/converge` or workflow-run acknowledgement for installed Action Relay proof.

**Status date:** 2026-10-02  
**Purpose:** canonical public map of what is implemented, what is verified, and what is still research.

This document exists to prevent architecture drift between code and prose. It is intentionally narrower than a roadmap: every item marked **Implemented** must have a concrete repository path; every item marked **Verified** must also have a test or evidence path.

## Product goal

AgentOS has one continuity goal:

> A user should be able to switch session, model, executor, or machine and continue useful work without manually reconstructing the project from a large conversation history.

This goal is broader than memory retrieval. AgentOS treats durable project/working state as an external system concern and treats models as replaceable executors.

## Reality map

| Capability | State | Implementation | Verification / evidence |
|---|---|---|---|
| Logic / data separation | Implemented | `agent_core/config.py`, bootstrap/runtime scripts | existing bootstrap/runtime tests |
| Session close / handoff record | Implemented | `agent_core/session_lifecycle.py`, `runtime_core/` | `tests/test_session_close.py` |
| Continuation-state monotonicity | Implemented + tested | `scripts/continuation_state.py` | `tests/test_continuation_state.py` |
| Persistent control plane | Implemented + tested | `agent_core/control_plane.py` | `tests/test_control_plane.py`, `.agentos/evidence/bootstrap-control-plane.txt` |
| Canonical Project Identity | Implemented + tested | `agent_core/project_store.py`, `agent_core/resolve_facade.py` | `tests/test_project_store_canonical.py`, governed Core registration workflow/evidence |
| Project release-lane authority | Implemented + tested | `.agent/governance/project_release_lanes.yaml`, `scripts/check_project_release_lane.py` | `tests/test_project_release_lane.py`, `Project Release Lane Guard` |
| Runtime ownership isolation | Implemented policy + CI guard; Dashboard immutable-runtime migration candidate | `.agent/governance/runtime_ownership.json`, `scripts/check_runtime_ownership.py`, `scripts/deploy_dashboard_release.sh` | `tests/test_runtime_ownership.py`, `Runtime and Completion Governance`, issue #470 |
| Durable work completion ownership | Implemented + live accepted | `scripts/work_completion.py`, Lobster integration in `scripts/lobster.py`, immutable completion-executor runtime | `tests/test_work_completion.py`, Oracle run `36130001931`, issue #470 |
| Pinned project POC candidate deployment | Implemented for LayoutLib candidate path | `.github/workflows/oracle-release-layoutlab-v08-dev.yml` | release-lane static acceptance + public POC acceptance after dispatch |
| Node registry / capability discovery | Implemented + tested | `agent_core/node_registry.py`, `scripts/agentos_node.py` | `tests/test_agentos_node.py`, `tests/test_node_registry_v01.py` |
| Web static index render capability | Implemented candidate + tested | `capabilities/web_static_index/`, `scripts/web_static_index.py`, `agent_core/capability_manifest_adapter.py` | `tests/test_web_static_index.py`, `tests/test_capability_manifest_adapter.py` |
| Google Colab remote compute provider | Declared integration candidate | `capabilities/colab_compute/capability-manifest.json`, `docs/COLAB_GPU_PROVIDER.md` | live Oracle preflight/session/output receipt required |
| MiniMax H3 video generation via Colab | Declared integration candidate | `capabilities/minimax_h3_colab/capability-manifest.json`, upstream `killkli/minimax-h3-colab-skill` | pinned upstream install + end-to-end MP4 receipt required |
| Canonical Project Identity | Implemented + tested | `agent_core/project_store.py`, `agent_core/resolve_facade.py` | `tests/test_resolve_facade.py`, `tests/test_project_continuation_index.py`, governed Core registration workflow/evidence |
| Project release-lane authority | Implemented + tested | `.agent/governance/project_release_lanes.yaml`, `scripts/check_project_release_lane.py` | `tests/test_project_release_lane.py`, `Project Release Lane Guard` |
| Runtime ownership isolation | Implemented policy + CI guard; Dashboard immutable-runtime migration candidate | `.agent/governance/runtime_ownership.json`, `scripts/check_runtime_ownership.py`, `scripts/deploy_dashboard_blue_green_user.sh` | `tests/test_core_runtime_ownership.py`, `Runtime and Completion Governance`, issue #470 |
| Durable work completion ownership | Implemented + live accepted | `scripts/work_completion.py`, Lobster integration in `scripts/lobster.py`, immutable completion-executor runtime | `tests/test_work_completion.py`, Oracle run `36130001931`, issue #470 |
| Autonomous Task Engine / Role PDCA loop | Implemented + live verified | `agent_core/base_pdca.py`, `agent_core/role_seal.py`, `scripts/rhea_role_steward.py`, `scripts/spec_steward.py`, `scripts/role_pdca_runner.py`, `docs/PANTHEON.md`, `personas/` | Base Role PDCA worker inheritance, SpecSteward live spec closure audit & False Completion Detector (`--check`), ConstitutionKeeper physical barrier check, Rhea Pantheon Steward with Quadruple Invariant Barrier (chmod 444 write-protect, runtime seal fast-fail, pre-commit/CI guard, Rhea delegation workflow), Hermes Tech Scout, Titan Atlas Arch-Pillar Closure Owner, Olympus & LCS dual-layer aliases, role reality guard verified |
| Pinned project POC candidate deployment | Implemented for LayoutLib candidate path | `.github/workflows/oracle-release-layoutlab-v08-dev.yml` | release-lane static acceptance + public POC acceptance after dispatch |
| Node registry / capability discovery | Implemented + tested | `agent_core/node_registry.py`, `scripts/agentos_node.py` | `tests/test_agentos_node.py`, `tests/test_node_registry_v01.py` |
| Web static index render capability | Mainline merged candidate (PR #500, pending branch sync) | `capabilities/web_static_index/` (origin/main) | `tests/test_web_static_index.py` |
| Google Colab remote compute provider | Proposed / Unimplemented specification | Proposed design; manifests not present on disk | Blocked on real GPU provider requirements |
| MiniMax H3 video generation via Colab | Proposed / Unimplemented specification | Upstream `killkli/minimax-h3-colab-skill` | Blocked on compute provider implementation |
| Governance responsibility resolution | Implemented + tested | `agent_core/governance_directory.py` | `tests/test_governance_directory.py`, governance audit workflow/evidence |
| Resource registry / world-state lookup | Implemented + tested | `agent_core/resource_registry.py` | `tests/test_resource_registry.py` |
| Realm / cross-node fabric | Implemented slices + tested | `agent_core/realm_fabric.py`, `agent_core/realm_server.py`, `agent_core/realm_cli.py` | `tests/test_realm_fabric.py`, `.agentos/commands/` |
| Controller dispatch route | Implemented + tested; capability-first selection candidate | `agent_core/controller_service.py`, Realm server `/v1/controller/dispatch` | `tests/test_controller_service.py`; historical Control Inbox evidence proves the route, while capability-auto routing still requires post-merge live acceptance |
| Core deployment authority / generation fence | Implemented + live accepted | governed claim/install/release path, Action Relay deployment fence | `docs/CORE_DEPLOYMENT_AUTHORITY.md`, active-lease conflict proof, Issue #64 acceptance |
| Core deployment authority / generation fence | Implemented + live accepted | governed claim/install/release path, Action Relay deployment fence | `docs/governance/decisions/GOV-2026-08-27-001-protected-branch-authority.md`, active-lease conflict proof |
| Platform driver abstraction | Implemented + tested | `agent_core/platform/`, `scripts/platform_runtime.py` | `tests/test_platform_runtime.py` |
| Governance drift guard | Implemented + tested | `scripts/drift_guard.py`, constitution/role registries | `tests/test_drift_guard.py` |
| Protected-branch authority guard | Implemented | `.agent/governance/protected_branches.yaml`, `scripts/protected_branch_authority.py` | `tests/test_protected_branch_authority.py`, `docs/governance/decisions/GOV-2026-08-27-001-protected-branch-authority.md` |
| Evidence-first operational acceptance | Implemented | `.agentos/evidence/` | live acceptance files committed by workflows |
| Documentation Reality Guard | Implemented | `scripts/documentation_reality_guard.py` | `.github/workflows/documentation-reality-guard.yml`, `tests/test_documentation_reality_guard.py` |
| Off-chain Credits ledger | Implemented + tested | `agent_core/credit_ledger.py` | `tests/test_credit_ledger.py`, `tests/test_reuse_before_build_credits.py` |
| Credits pricing + shadow metering | Implemented candidate + tested | `agent_core/credit_service.py`, `.agent/governance/credit_pricing.json` | `tests/test_credit_service.py`, `.github/workflows/credits-contract.yml` |
| Local Credits service boundary | Implemented candidate + tested | `agent_core/credit_http.py` | `tests/test_credit_http.py`, `.github/workflows/credits-contract.yml` |
| Model-independent Cognitive IR | Research | operational handoff envelopes exist, but general sufficiency is not canonical | requires repeatable cross-model continuity benchmark |
| Zero-cost model switch with only `continue` | Target / not yet proven generally | depends on portable working-state + canonical resolution layer | continuity benchmark still required |

### Character Fusion governed Runner Window entrypoint (2026-11-02 migration candidate)

Protected `main` is gaining the existing Character Fusion dispatch entrypoint as a bounded #1682 capability migration rather than by merging `core/integration` wholesale. The candidate adds the reusable `agentos-dispatch.yml`, the Character Fusion runner-window smoke workflow, its dispatch/smoke scripts, `agent_core/runner_window.py`, and the runner-window regression tests. Existing `main` copies of `scripts/character_fusion_worker.py` and `agentos_node/bootstrap_control.py` are intentionally not overwritten; their branch differences remain subject to RECONCILE if hosted validation finds an incompatible contract.

This source migration only makes the default branch capable of exposing the governed execution entrypoint. It does **not** prove a successful production image, deployment, or browser-facing demo. #1438 remains open until a post-merge workflow dispatch yields an Oracle receipt for `studio.character-fusion/smoke`, a real accepted PNG with SHA-256 and renderer provenance, and a successful browser-facing `/drop/` acceptance. No new scheduler or parallel Character Fusion architecture is introduced.

| Documentation Reality Guard & Atomic Doc-Code Parity | Implemented + triple-barrier guarded | `scripts/documentation_reality_guard.py`, `.agent/scripts/pre_commit_guard.sh`, `agent_core/base_pdca.py`, `.github/copilot-instructions.md` | `.github/workflows/documentation-reality-guard.yml`, `tests/test_documentation_reality_guard.py`, pre-commit hook staged check, Claw worktree audit, universal scope covering scripts/ and workflows, retired legacy direct main push hardcoding |
| Off-chain Credits ledger | Implemented unit logic (Isolated) | `agent_core/credit_ledger.py` | `tests/test_credit_ledger.py`; not wired to live production daemons |
| Credits pricing + shadow metering | Implemented unit logic (Isolated) | `agent_core/credit_service.py`, `.agent/governance/credit_pricing.json` | `tests/test_credit_service.py`; not integrated into live API gateways |
| Local Credits service boundary | Implemented unit logic (Isolated) | `agent_core/credit_http.py` | `tests/test_credit_http.py`; no active daemon bound |
| Zero-Residual Baton SOP & Lifecycle Governance | Implemented | `docs/sop/AGENTOS_SOP.md` | `scripts/documentation_reality_guard.py`, continuation self-test |
| Telegram Notification Gate & ONE Node Fence | Implemented + tested | `agent_core/telegram_gate.py`, `scripts/chronos.py`, `scripts/lobster.py`, `scripts/pipeline.py` | `tests/test_telegram_gate.py`, node role fence fail-closed |
| Multi-Novel Swarm & Gaia Persona Matrix | Implemented + live verified | `agent_core/base_pdca.py`, `zeus-writer/` writing personas | `ZeusWriterWorker` multi-novel audit, outline-driven event chaining |
| Model-independent Cognitive IR | Research | operational handoff envelopes exist, but general sufficiency is not canonical | requires repeatable cross-model continuity benchmark |
| Zero-cost model switch with only `continue` | Target / not yet proven generally | depends on portable working-state + canonical resolution layer | continuity benchmark still required |

## Canonical Project Identity contract

### Mio public reply continuity (2026-10-12 candidate)

The existing reply owner `persona_reply_intent_generator.py` validates public
comment/root IDs, a verified root-post text and an aware timestamp before
selection. An old screenshot or malformed comment is counted as unrouteable;
it cannot hide a later valid comment. Reply completion is matched to the exact
parent comment ID, never inferred from a later reply to somebody else under
the same root post. A successful observation with zero *new* replies does not
mean the already-observed reply backlog is empty.

The shared social timestamp parser normalizes platform compact offsets such as
`+0000` to `+00:00` before parsing, including on Python 3.10. Posts use that same
parser for chronological continuity and posting-liveness calculations. Naive
or invalid times cannot become current platform evidence. This addresses a
reproduced 3.10 parsing incompatibility and the production journal's repeated
`missing_required_thread_context` / empty-reply-ID defer; it does not itself
prove which Python generation was live on the runtime node.

Replies reuse the bounded Claude/Gemini/Codex chain in the existing post owner,
with a reply-specific strict decision validator. Provider failure never creates
a canned reply. A valid `no_reply` or human-required decision is terminal for
that comment/IR-context snapshot, so subsequent ticks can review other comments;
a changed IR or comment/root text permits fresh review. This is not a mandate
to answer every comment. Existing delays, public-write authorization, adapter
receipts, energy accounting and timers remain in force. Reply capacity evicts
only a terminal entry and holds when every slot is unfinished.

Sanitized `pdca/reply_reasoning/` receipts bind selection IDs, skip counts,
provider attempts, source hashes and the exact decision-time IR snapshot. They
distinguish policy `NO_REPLY` / `HUMAN_REQUIRED`, reasoning `DEFER` and
`CANDIDATE_CREATED`; none means a public reply was sent. IR changes during
inference hold both reply and no-reply results. Unchanged non-provider defers
are deduplicated. Private decisions/receipts remain in the data layer, with
`publication_acceptance=NOT_OBSERVED` until the existing social executor and
platform readback supply real delivery evidence. Tests live in
`tests/test_persona_reply_reasoning.py`, plus post and observation regressions;
reasoning CI covers Python 3.10 and 3.12. Merge, production source binding and a
natural exact-parent reply receipt remain required for live acceptance.

### Mio PDCA social observation (#814 candidate)

The currently deployed Persona PDCA sources are on `main`, separately from
the historical Social Runtime patrol workflow on `core/integration`. Do not
infer live PDCA acceptance from a manual patrol run or from either branch head.

`persona_pdca_tick.py` now queues `social.threads.observe` as `pending_external`.
Follow-up candidate: each active, sufficiently energized PDCA heartbeat also
plans a read when the last successful, receipt-linked read would exceed the
freshness goal before the next heartbeat. `social_observation.max_age_minutes`
defaults to `heartbeat_minutes` (60 if omitted); periodic observation can be
disabled with `social_observation.enabled=false`. Invalid interval policy does
not schedule a supplemental read. This environmental input does not replace
the randomly selected creative/reflection intent or compel a public reply.
Sleep/rest and energy below 15 defer periodic reads; an existing candidate or
in-progress read prevents duplicates, and a blocked read prevents supplemental
retry until repair. An explicitly selected observe remains a separate decision.
If all 12 pending slots hold unfinished work, supplemental observation is
deferred with `pending_capacity`; only terminal entries may be evicted for it.
The passive read cost is accounted in energy, and the existing worker prioritizes
the queued observation over a public write candidate. No new timer is introduced.
Freshness is a planning goal sampled at heartbeats, not a wall-clock SLA through
rest, adapter outages or worker backlog. This follow-up is source-tested only;
merge/deployment and a real autonomous read receipt remain required.
The existing short-cycle `run_persona_social_actions_user.sh` consumes that
durable intent through `persona_social_executor.py` and the existing Social
Runtime `post.read` / `replies.read` boundary. It never uses Threads Web DM.
No read, failed required reads, or malformed adapter result cannot produce a
completed observation. The executor stores action/cycle-bound receipts, a
cursor, and a separate last-observation summary. It queues `social.reply.review`
only after fresh externally authored replies are observed. Newest five posts
are read even when `has_replies=false`; the bounded scan covers at most 20 posts
and newly eligible replies at most 42 hours old. It does not prove exhaustive
historical/paginated coverage or successful autonomous reply delivery.

Read failure records BLOCKED plus an open, sanitized Persona incident in the
data layer; the heartbeat and other work continue. These local incidents are
pending repair, not proof that GitHub Incident/repair routing completed.
The public activity projection exposes the last actual read status/time/counts
separately from the heartbeat without comment text, binding IDs or credentials.

This candidate uses the existing Oracle-local social worker lane. The unified
AgentOS scheduler route, owner Observer parity, automatic repair routing and
live new-comment acceptance in #814 remain pending. Offline tests prove only
the source contract. Merge approval and exact-generation Oracle deployment
must precede any live-restored claim.


### Mio post reasoning Codex failover and diagnostics (candidate)

`scripts/persona_post_intent_generator.py` records each provider attempt's elapsed
time and a bounded failure classification, including unsupported OAuth clients,
authentication, rate limits, CLI contracts and network failures. Raw CLI output,
prompts and credentials are not persisted. Unmatched errors stay unknown; these
classes are diagnostic hints, not a substitute for provider/node acceptance.
Receipts identify the executing generator by SHA-256 and use completion time.
Post candidates link the receipt and distinguish Claude, Gemini, Codex and deterministic
liveness fallback. Model responses require boolean decision fields before they
can be accepted; missing executors also leave a durable receipt. Noninteractive
CLI invocations have closed stdin. Claude retains its 45-second timeout; Gemini
and Codex each have a 60-second timeout (at most 165 seconds of model calls).
Codex is tried after the existing providers fail, before deterministic fallback.
It composes the existing Codex provider's executable discovery and read-only
`exec` recipe with an ephemeral empty workspace/config home, no shell/apps/MCP
configuration and a local reference to existing OAuth authentication. It cannot
publish; its final answer only enters the existing delayed candidate lane.

`tests/test_persona_post_reasoning.py` exercises failover, redaction, malformed
output, no-post decisions and truthful fallback provenance without live posts.
This candidate improves diagnosis; it does not claim restored model authoring.
The 2026-10-10 Oracle `gemini.cli.health` receipt reported
`GEMINI_CLI_OAUTH_CLIENT_UNSUPPORTED` in Control Inbox #50 (comment 6097605043;
command `chatgpt-mio-gemini-health-20261010T124158678Z`). That provider rejection
requires a supported, independently accepted provider/auth path; retrying or
relabeling fallback text cannot establish recovery. The same Oracle returned
`CODEX_CLI_HEALTH_READY` at 12:46:03Z in #50 comment 6097639114. That accepts the
existing Codex health recipe, not this isolated Mio invocation. Exact-generation
deployment and a new node-authoritative Mio reasoning receipt remain required.

### Mio IR-grounded authoring and post continuity (source candidate)

Post authoring uses an interpreted projection of the current persona IR as its
primary persona basis: version/parent lineage, role, invariants, full
`current_self`, promoted growth with adoption status, curated notable/recent
experiences, reply conflict contract and evolution boundaries. Processed-ID
inventories and raw event counters do not substitute for that interpreted self.
The existing generator reads one byte-bound IR snapshot and supplies this
projection to every reasoning provider. Discovery guidance and recent popular
comments are advisory; governed effects, source rights, image and energy gates
remain binding. Recent published posts check continuity/repetition rather than
generate Mio's identity or topic by themselves.

Receipts and candidates bind the decision-time IR ID, revision, exact source
hash and delivered projection hash. A missing/invalid IR emits a sanitized
durable hold without asking a provider to author from recent feed alone. If
the same local input snapshot changes during inference, the consider remains
pending without creating a post or consuming a no-post decision. This check
does not claim to query a newer remote IR during inference or enforce fresh
interpretation at later platform publication. The existing emergency liveness
fallback uses evidence-backed interests from that IR; absent interests retain
an unclaimed generic question rather than selecting a popular growth lane.
Neither snapshot delivery nor a model PASS proves faithful interpretation;
`interpretation_acceptance` remains NOT_OBSERVED until later content evaluation.

The existing `scripts/persona_post_intent_generator.py` now filters relevant
events before bounding the model context, instead of allowing raw PDCA
housekeeping to displace earlier published claims. It separately supplies the
last 12 public post objects, with up to 500 characters per post, and the last 20
relevant events with up to 240 characters each. Execution and platform-observed
post records sharing the same object ID are one post; distinct or missing IDs
are not merged merely because their text matches. Own post history is ordered
by publication timestamp, so late ingestion of an older post cannot make it
the newest claim. Post count, gap and liveness calculations use the full parsed,
deduplicated post ledger rather than its last 80 raw entries. These history
bounds are context budgets, not posting or topic quotas.

The authoring instructions ask for a new underlying observation, question or
interpretation when returning to a topic, and preserve evidence-backed interest
exploration without forced rotation. Agreeing comments do not automatically
justify restating a claim in another standalone post. Literal repeats within
the own-post window, ignoring Unicode punctuation, spacing and case, defer
without creating a publish action; the consider stays pending for a later
natural attempt. This guard also applies to the existing safe liveness fallback.
It does not detect arbitrary semantic paraphrases. If every model is unavailable
and the fallback repeats a recent post, publishing remains held rather than
being reported as a successful new post.

Reasoning receipts bind the delivered history with counts, source object IDs
and SHA-256 hashes rather than raw prompt/provider content. Provider PASS or a
delivered history digest does not establish novelty or self-growth; the receipt
explicitly records semantic novelty acceptance as NOT_OBSERVED. No persona IR,
promoted growth, source rights, image policy, energy settings, pending live
actions, timers, provider deadlines or reply routing is changed by this source
candidate. Tests extend `tests/test_persona_post_reasoning.py` and run in the
existing reasoning/media contract workflows. Exact installed generator digest,
natural IR/history-bound reasoning receipts and later post-content review remain
required after separate protected-main approval and deployment; offline provider
doubles do not prove improved topic diversity or real publishing acceptance.

### Mio reviewed single-image delivery (source candidate)

The existing PDCA media worker, draft-only FLUX executor, identity-manifest
validator and `agentos.social_runtime` image publisher remain the owners. This
candidate connects independently reviewed drafts to that publisher; it creates
no second image API, patrol timer, account session or nginx serving root.

`scripts/persona_media_asset.py` binds a `milkcat.image-manifest/v2` review to
the action, caption SHA-256, exact image bytes, current reference pack/visual
policy and world/wardrobe catalog digests. Required content checks cover scene
provenance, wardrobe rights, season, caption facts, final image/caption, world
selection and assembly. Catalog candidates and unverified retail image rights
cannot be upgraded by a model's pass label. Identity validation reuses
`validate_mio_visual_manifest.py`; this initial lane requires the existing
photo-like-face identity checks. A review lives at
`pdca/media_reviews/<action_id>.json`; it is evidence input, not a generated
approval. Generated drafts remain unverified until this review exists.

The existing worker hosts reviewed JPEG/PNG bytes by content hash in the
existing Mio static subtree, verifies the exact public bytes, and records an
action-bound asset receipt. `persona_social_executor.py` rechecks the receipt,
review and public digest before requesting the existing IMAGE acceptance/write.
It completes only after the exact returned platform ID reads back with the
same caption, `media_type=IMAGE`, visible image and permalink. Deferred readback
is read-only and charges the write's energy once, even when the write leaves
energy negative. Missing image prompts/assets defer rather than downgrade to
text. Text and public-reply receipts now retain the provider's top-level object
ID, and public-reply events retain their parent/root IDs.

A private, node-local write journal survives disposable data clones and failed
Git pushes. Once image dispatch starts, subsequent cycles may only reconcile;
timeouts/unknown results cannot trigger another publish. Missing platform ID
requires separate bounded reconciliation/repair, never a blind retry. Image
readback does not prove the visible picture matches Mio's identity; that remains
the independent review's responsibility.

The FLUX executor now requires `AGENTOS_MIO_REFERENCE_IMAGE` to identify bytes
matching the canonical approved reference pack; the public avatar is no longer
a substitute. Node-private optional configuration lives in
`~/.config/agentos/mio-media.env`. The existing deployment installs both shared
asset resolver and visual validator. It does not populate reference bytes,
approve catalog rights, invent reviews or force an image post. Automatic visual
review generation is still not integrated/verified. Current catalog eligibility,
reference availability, provider execution, hosting and real autonomous IMAGE
delivery require independent Oracle receipts after approved merge/deployment.

Offline verification: `tests/test_persona_media_publish.py`,
`tests/test_mio_media_ledger_smoke.py`, `tests/test_persona_post_reasoning.py`,
and `Persona Reviewed Media Contract`. No public test posts or historical asset
reuse are performed. Carousel and media replies remain outside this candidate.

Project identity is explicitly separated from repository, checkout path, runtime path, deployment target, and state storage.

### Mio independent draft review and readiness follow-up (source candidate)

`scripts/persona_media_review.py` extends the existing PDCA media worker; no new
timer, publishing adapter or account session is introduced. Post authoring now
receives only eligible world/wardrobe catalog entries and preserves selected IDs
in media intent. Missing/unusable sources defer the image decision without a
text downgrade. These IDs become part of the media-selection digest, and new
generation receipts bind the caption and selection. Catalog candidates and
unverified rights remain blocked before generation/review; no rights are granted
by inference. Existing generated receipts lacking the new binding require repair,
not automatic retrospective approval.

The reviewer composes the existing isolated Codex CLI recipe with two exact image
attachments: generated draft first, approved canonical reference second. An empty
ephemeral workspace/config disables shell, apps, MCP configuration and web search;
existing OAuth authentication is referenced without reading/printing credentials.
Each tick can make at most one 60-second review call. The current lane requires a
visible realistic Mio face, resolved mirroring, specific identity/content evidence,
natural anatomy/garments and all visible wearables matched to selected IDs.
Unseen input, ambiguity, missing features, unseen/unlisted clothing or failed gates
leave a hold. The model cannot change caption, catalog state, licenses or provenance.
Exact action, image, canonical reference, policy and authority are rechecked after
review. The existing manifest guard and reviewed-asset publisher still decide
hosting/delivery; review success is not publication success.

`pdca/media_review_receipts/` records sanitized outcomes and source/image bindings.
Unchanged failed/successful inputs do not invoke the provider again; policy, image,
reviewer/executor or authentication-file revision changes permit a new review.
Externally supplied reviews are preserved. This bounded mechanism does not claim
that policy edits repair a provider failure or establish visual accuracy.
`pdca/media_readiness.json` reports reference digest match, executable presence,
eligible catalog counts, reviewer/worker source digests and observation time.
It refreshes on changes or after an hour, and distinguishes configuration from
provider/hosting/autonomous-publication acceptance. Optional malformed review
inputs remain local holds rather than discarding a completed social observation.

The existing installer installs the reviewer and enables `codex_cli` review mode
in the social unit; private `mio-media.env` can override it. It does not copy the
canonical reference to Oracle, read another service's API key, promote catalogs,
force image frequency or make a public test post. Workflow-dispatch dependencies
are installed before the one-cycle path and resolved from that installed bundle.
The social runner now reports pending image readback and unknown write outcome
without falsely reporting a definite non-write or failing its receipt assertion.

Offline verification: `tests/test_persona_media_review.py`,
`tests/test_persona_media_publish.py`, `tests/test_persona_post_reasoning.py`, and
`tests/test_mio_media_ledger_smoke.py`. Deployment, node reference configuration,
image-input provider acceptance, real review quality and a natural autonomous IMAGE
delivery remain unverified. The 2026-10-11 source investigation found the existing
reference Library bytes match the approved reference-pack SHA-256; that proves
source availability only, not the Oracle file/environment configuration.

### Mio scene/object image review (source candidate, policy opt-in)

The existing authoring, FLUX draft generator, independent Codex reviewer,
manifest guard and reviewed-image publisher now share an explicit
`subject_mode`: omitted means the unchanged `mio_portrait` lane; `scene_only`
requires `visual_content_policy.json.scene_only_images.enabled` to be the
boolean `true`. Unknown modes, absent/disabled policy and nonempty wardrobe
selections hold the image decision. This is a source candidate, not live policy
activation. The existing production v3 policy has no opt-in; a separately
reviewed data-policy change is required before authoring advertises scene mode.

Scene generation uses a neutral canvas through the existing FLUX Kontext
provider, never the private identity reference as provider input. Its receipt
records subject mode, generation-input hash and `identity_reference_used=false`;
the approved canonical pack remains a bound policy/reference revision. Portrait
generation continues to use exact approved reference bytes. The scene reviewer
receives only the draft and must establish absence of people, human parts,
reflections, silhouettes, mannequins/human depictions and any wearables,
including detached or animal-worn items. A hidden face cannot qualify. All
seven existing content/source/rights checks plus `no_people` and photorealistic
quality require independent evidence; selected usable world IDs remain required.
No unapproved food, animals, props, clothing, logos, real-visit/ownership claims
or commercial assertions are authorized by the scene label.

Scene manifests remain `milkcat.image-manifest/v2` with explicit scene evidence,
without an identity blueprint or a claim that Mio likeness was verified. The
existing validator requires its mutually exclusive `--scene-only` flag; all
portrait checks remain on `--photo-like-face`. Subject choice is bound into the
selection hash only when explicitly present, preserving old portrait receipt
digests. Changed caption, mode, source selection, draft, policy or authority
invalidates review. Hosting, public-byte verification, exact IMAGE readback,
node-local dispatch journal and one-time energy debit reuse the existing lane.
No image intent is converted into text and no timer/post quota is changed.

Readiness separates supported vs policy-enabled modes and binds installed
generator/resolver/validator hashes alongside the existing worker/reviewer
hashes. These configuration receipts remain `NOT_OBSERVED` for provider,
hosting and autonomous publication until real natural requests supply evidence.
Offline `tests/test_persona_scene_media.py` verifies authoring, neutral input,
one-image review, strict absence evidence, stale/revoked policy, subject tampering,
existing host/write/readback/journal/energy behavior and portrait regressions.
No live provider call or public acceptance post is made. Wardrobe extraction
and verified backfill in #1704 remain separate; removing a uniform background
does not identify/extract a target garment from a complete outfit.

### Mio private canonical reference installation (source candidate)

`scripts/persona_reference_install.py` completes the missing reference transfer
on the existing Persona PDCA deployment carrier. Exact Library bytes have been
replicated in the private data repository on `assets/mio-reference-v2.1`, commit
`87320a45ad554ed61453eb8e0acef5b32552d5a6`; SHA-256 remains
`0725379743f3a908babaa711c8fc016daf7161aa1a3d912c3d15ecaf2bd9aa64`.
The installer fetches only this pinned reference/transfer record, verifies the
repository is private and the current main reference pack approves the exact ID
and bytes, then rechecks approval after downloading. It uses the existing node's
GitHub authentication without reading or printing credentials. The reference
is not copied into the public logic repository or public static media subtree.

Only UID 1001 may install into the fixed private Mio reference directory. Atomic
0600 files and a separate `mio-reference.env` configure the existing social unit;
the existing `mio-media.env` is preserved. Identical installs leave asset/config
timestamps unchanged. Symlink paths, digest changes, revoked approval, invalid
source data or a public source repository block installation. A sanitized
node-authoritative `agentos.execution-receipt/v1` is persisted at
`/home/ubuntu/agent-data/runtime/persona-media/reference-install.json` and returned
through the existing carrier. Installation does not call a generation provider,
review an image, publish a post, change catalog eligibility or create a timer.

The #1718 deployment was observed on Oracle at 2026-10-11 11:35 Asia/Taipei.
Its first new-setting readiness report at 11:40:55 confirmed exact worker/reviewer
digests and `codex_cli` mode, but reference availability remained blocked and
eligible world/wardrobe counts were both zero. This follow-up's offline tests
are `tests/test_persona_reference_install.py`; protected-main merge and exact
Oracle installation/readiness evidence remain required. Even a matched reference
does not establish source eligibility, image-provider acceptance, visual-review
quality, hosting or autonomous IMAGE publication/readback.

### Role task handoff bus with progress ticks, execution receipts, and declarative callbacks
- **Declarative Handoff Callback**: `dispatch_task` supports optional `callback={"target_role": ..., "intent": ..., "context": ...}` declarations, preserving upstream session context across asynchronous boundaries.
- **Progress Ticks & Real-time Inspection**: Runtime workers update intermediate execution status via `update_task_progress(task_id, stage, percent, message)`. Executors can inspect status at any time via `get_task_progress(task_id)`.
- **Closed-Loop Execution Receipts**: `complete_handoff_task` attaches standard `agentos.execution-receipt/v1` and automatically dispatches a reverse callback task to the originating executor's priority inbox upon finalization. Fully covered by `tests/test_role_handoff_bus.py`.

### Mio lifestyle intelligence, authentic life micro-events and session keeper
- **Threads authenticated session keeper**: Implemented `scripts/mio_threads_session_keeper.py` and persistent sealed vault at `agent-data/secrets/mio-threads-session/cookies.json` with automatic keep-alive and restore capabilities.
- **Trend Digest daily intelligence restored**: Configured automated crontab schedule (08:00 and 16:00) running `trend_digest/runner.py --all` into `morning_reading.json`.
- **Authentic life events integration**: Integrated `agent-data/personas/sunlake-milkcat/life_events_pool.json` into `scripts/persona_post_intent_generator.py` via `read_life_event_context()`, empowering Mio to anchor posts and reflections in genuine daily micro-events (coffee, walks, seasonal wardrobe reflections).
- **Flexible posting contract**: Sentinel upgraded to allow both pure text reflections and image-manifest posts, eliminating the artificial block on text-only community interactions.

The existing media reviewer now adds a bounded, read-only `wardrobe.source.inspect`
execution receipt to `pdca/media_readiness.json`. The deployment sets
`AGENTOS_MIO_GARMENT_DATA_ROOT=/home/ubuntu/agent-data` so the reader inspects the
existing garment owner's `projects/dressup-simulator/garments/{seeded,imported}`
store, not the disposable social-data clone. Imported records override seeded
records by exact garment ID. Missing configuration does not scan any fallback
directory; it reports `NOT_CONFIGURED`. Unscoped/other-character records are counted
separately. Legacy flat garment fixtures are not active registry inputs.
Catalog joins require explicit `items[].garment_id`; names, prices, retail URLs,
ownership or a try-on result never create that binding or publication authority.

The receipt distinguishes catalog state, unverified product-image rights,
missing rights evidence and a garment link not observed in this bounded scan.
It reports registry absence, unreadable/invalid records, duplicate IDs and scan
limits separately from observed counts. Each directory permits at most 128
enumerated entries, each JSON at most 128 KiB, and at most 24 catalog diagnostics
and 24 safe garment projections are emitted. Symlink/nonregular inputs are rejected. Source snapshot and reviewer
digests bind the observation; raw images, paths, URLs, notes and credentials are
not returned. Declared isolation approvals are explicitly not asset verification.
Only the installed Oracle reviewer under the expected user/node and configured
live store marks runtime-node provenance; offline fixtures remain offline.

This candidate is diagnostic: it does not import products, rewrite the catalog,
grant rights, extract assets, force try-on/review/posting or add a scheduler.
The existing #1704 isolation work remains separate and staged pending a working
extractor/backfill; it cannot be merged to solve social catalog eligibility.
Tests extend `tests/test_persona_media_review.py`. Protected-main approval,
deployment and an actual node receipt are required before claiming this audit
is live or identifying the live registry's contents.

Accepted configuration evidence as of 2026-10-11: #1719 deployed exact source
`3f6e3f9fbd25cf6fe0cc94bf4c3a9184faf61ddf` via Persona PDCA run
`38111271580`; `canonical_reference.install` returned runtime-node `completed`,
`parity=matched` at 12:21:42 Asia/Taipei. The natural 12:30:57 readiness report
after private data PR #38 returned `reference_status=MATCHED`, eligible world
count 5, wardrobe count 0 and `CONFIGURED_NOT_ACCEPTED`. This supersedes the
earlier missing-reference/zero-world observations, but does not establish image
provider, independent review, hosting or autonomous IMAGE publication acceptance.

Accepted wardrobe inspection evidence as of 2026-10-11: #1720 deployed exact
source `013c1678c8b90af52c0111e3bc4a545777b9c8dd` via Persona PDCA run
`38113027203`. The natural 12:55:48 Asia/Taipei readiness receipt returned
runtime-node `completed`, canonical registry `OBSERVED`, eight explicitly scoped
active garments, no scan issues and zero catalog links. All eight isolation
declarations were `UNKNOWN`; no asset verification was performed. The five
legacy social wardrobe candidates still had unverified rights and no explicit
canonical links. Eligible wardrobe count remained zero. Source snapshot SHA-256
was `867047f2e2244f6ada6e499a6a481487e714e6942af87bd754abdf3edcf816b3`.
This accepts the diagnostic reader, not isolation, try-on or IMAGE publication.

### Mio canonical wardrobe planning (source candidate)

`scripts/tryon_render_worker.py` now supports **Nano Banana 3** (`gemini-nano-banana-3` via Gemini API, resolved through `agent_core.env_store` with free-tier key rotation `GEMINI_API_KEY` -> `GEMINI_API_KEY_1..3` + HTTP 429 cooldown skip before falling back to `GEMINI_API_PAID_KEY`, configurable via `AGENTOS_TRYON_PROVIDER` / `AGENTOS_TRYON_GEMINI_MODEL` / `AGENTOS_TRYON_BATCH_SIZE`) as the primary multi-item batch virtual try-on renderer (up to 3 items per API call) across all clothing and accessory layers (`upper_inner`, `upper_main`, `upper_body`, `lower_main`, `onepiece`, `upper_outer`, `socks`, `shoes`, `bag`, `accessory_1`, `accessory_2`, `accessories`), with automatic fallback to the legacy IDM-VTON / OmniTry providers when `AGENTOS_TRYON_PROVIDER=auto`. Before batch rendering, `tryon_render_worker.py` pre-validates each layer's `sourceImageUrl` (including upgrading NET `_color_` 40x40 swatch URLs to `_400_` full garment photos) and isolates invalid/403 URLs into `pendingLayers` (`invalid_source_image`) so a single broken garment URL does not abort the entire batch, crops full-body portrait garment reference photos to the target region (`upper_*` top 60%, `lower_main` bottom 65%) alongside per-layer garment-isolation and strict two-arm anatomy rules (preventing extra-arm hallucinations when draping bags over posed arms) in the Nano Banana 3 batch prompt so non-target garments cannot leak across layers, reuses the largest quality-accepted cached outfit subset (`largest_cached_subset`, e.g. reusing `{1,2,7}` to render `{1,2,5,7}` by only generating `{5}`), and automatically reports/updates try-on anomalies (`pendingLayers`, `layer_renderer_failed`, `invalid_source_image`, or `failed`) to GitHub Issue #2497 (deduplicated by `jobId`, controllable via `AGENTOS_TRYON_AUTO_ISSUE`). `scripts/deploy_mio_tryon_worker_user.sh` injects `HF_TOKEN` and the full Gemini key chain via `agent_core.env_store.get_env(..., prefer_process_env=False)` into the systemd service environment so stale process environment variables cannot shadow updated `.env` credentials, and uses a direct garment image URL for the live E2E probe. `agent_core/fitting_room_service.py` (tested by `tests/test_fitting_room_service.py`) provides the unified Fitting Room service layer where Mio is a preset subject (`subject_id="mio"`) and external users can register EXIF-stripped, TTL-bounded, owner-isolated subject photos, with caller-based Milkcat Credits billing (`.agent/governance/credit_pricing.json`: `fitting_room.cache_hit=0`, `fitting_room.tryon.batch=2`, owner/system waived, reserve on job creation, commit on AI render success, automatic refund on failure or cache hit); Next.js dashboard routes `dashboard/app/fitting-room/page.tsx`, `dashboard/app/api/fitting-room/subject/route.ts`, and `dashboard/app/api/fitting-room/render/route.ts` expose the unified Fitting Room UI (subject switcher + full-body photo upload + Credits balance/pricing) directly backed by `FittingRoomService`.

`scripts/persona_wardrobe_sources.py` reuses the bounded reader above for internal
outfit planning, post ideation and media readiness. It projects the existing
garment owner's exact IDs and normalized layers into at most 24 safe planning
candidates, including clothing, shoes, bags and accessories. Imported records
override seeded IDs. No catalog is copied, joined by retail URL or rewritten.
Canonical candidates are always planning-only and publication-ineligible,
irrespective of declared ownership, wear, rights, successful try-on or isolation.
Internal proposals do not infer real ownership, wear or purchase.

Explicit live-store configuration wins over the legacy persona catalog, including
when the configured store is empty. Absent directories or a partial/unreadable
scan hold planning without falling back to old ZARA/DIANA entries. Legacy persona
catalog compatibility applies only when no live-store configuration exists.
Source snapshot, active record and adapter digests bind the internal proposal;
post reasoning receipts record only safe source provenance/counts. The authoring
prompt treats labels as untrusted hypothetical styling data. Planning IDs never
extend `eligible_media_sources`; the existing rights and media checks still
reject planning-only image selections.

The existing Persona PDCA installer/carrier ships the shared helper and sets
the same explicit garment data root for both heartbeat and social units. Timer
cadence and authoring frequency are unchanged. Readiness exposes the safe
planning projection to verify installed source and owner bindings without forcing
a cycle, provider call, try-on or public post. Tests in
`tests/test_persona_wardrobe_sources.py` cover source precedence, held inputs,
read-only provenance, internal proposals and authoring's image boundary.
This consumer integration remains a source candidate until separate protected-main
approval, deployment and an exact node receipt. #1704 still needs operational
extraction and verified backfill; this integration does not satisfy that gate.

The canonical project document uses schema `agentos.project/v1` and includes at minimum `project_id`, `display_name`, aliases, source repository/branch/path/node, and state locations. `project_id` is a stable logical identity and must not be derived from a repository name or checkout directory.

### Mio optional media fault isolation (source candidate)

On 2026-10-11, an offline malformed media-request fixture reproduced an uncaught
worker exit. The social runner's prior unconditional media invocation under
`set -e` then stopped reply/post cognition and persistence of an already completed
observation. This is a reproduced failure condition, not evidence that production
currently contains a malformed request or that today's silence has this cause.

The existing social runner now treats a missing or nonzero-exit media worker as
an optional media failure. It records a sanitized `persona.media.worker.tick`
execution receipt in `pdca/media_worker_runtime.json`, then continues existing
reply/post cognition and observation persistence. The receipt binds worker/runner
digests and distinguishes installed Oracle runtime-node provenance from offline
fixtures. Repeated unchanged outcomes do not rewrite timestamps. Raw worker
stdout/stderr stay in the disposable clone and are not committed or echoed.
A successful worker tick does not prove image acceptance or grant publication.

Durable persona state must still be a valid JSON object before any adapter call
and after the media worker. Corrupt state stops the lane before cognition or
persistence, including if the failed worker produced that corruption. This guard
does not turn image failures into text posts, bypass visual/rights checks, remove
the global lock, change provider deadlines or alter scheduler/posting frequency.
Tests in `tests/test_persona_media_fault_isolation.py` execute the real shell lane
with offline adapters and Git/gh doubles, including the real media worker against
a malformed request. Separate main approval, deployment and an installed-node
receipt remain required; no bad request is injected into production for testing.

Accepted #1722 evidence: exact source
`1e42503a1080ff0c6f6f85a968764500a2981b58` deployed via Persona PDCA run
`38114235724`. The natural 13:20:51 Asia/Taipei node receipt bound eight canonical
planning candidates and exact adapter/reviewer digests, with eligible world and
wardrobe counts 5/0. At 13:26:50 the natural `oracle_local_timer` advanced cycle
194 to 195 with `reflect / reflection_note`, a matching cognitive IR projection,
and `RUNNING` state. This supersedes the preceding planning source-candidate
installation status; no autonomous wardrobe selection or IMAGE publication was
claimed from that configuration acceptance. #1704 extraction/backfill remains
unaccepted and must not be enabled merely to bypass social media eligibility.

Accepted #1724 evidence: source `af084328d68f4f38146aa201afa4a8a9b8f46a9c`
deployed through the existing main-push Persona PDCA run `38118238636`.
Both timers remained active; stale recovery and an installer live cycle were
skipped. The natural social lane persisted a `persona.media.worker.tick` receipt
at 14:35:52.163832 Asia/Taipei on `instance-20260129-0852`, with runtime-node
authority, production environment, worker exit zero and exact installed runner
and worker hashes. Cycle 196 remained `RUNNING`; its natural 14:30:53 observation
read 13 posts and 66 replies successfully, without a public write. This accepts
the installed optional-worker guard. Its failure behavior is proven offline;
image generation/publication and #1704 extraction/backfill remain unaccepted.

### Mio image holds and independent social actions (source candidate)

An offline executor regression reproduced a second failure boundary: a due,
unvalidated image post at the front of the queue repeatedly consumed the action
turn, leaving an already-due public reply untouched. This is a reproducible queue
condition, not evidence that production currently contains a pending image or
that today's posting cadence was caused by this defect.

The existing `persona_social_executor.py` now selects an independent due action
ahead of an image candidate waiting for media validation. Environmental reads
retain priority, and other due actions retain their queue order. If there is no
independent action, the original image hold is still reported; selection does not
convert it into text, discard it, mark its review complete or bypass publication
checks. Validated images and in-progress writes keep their existing turns. A
node-local image write journal also preserves reconciliation when a failed Git
push leaves a stale candidate in the data repository. Journal resolution is
shared with image dispatch and the depleted-energy recovery check, so changing
selection cannot accidentally create another publish or miss a prior write.
The existing worker runtime receipt also binds the social executor's SHA-256
captured before invocation, alongside worker and runner hashes. This enables
natural installed-source acceptance without injecting a pending image into
production or forcing a public test reply.

`tests/test_persona_social_selection.py` runs the actual executor with offline
adapters, including exact image review/readback and the private write journal.
It covers reply progress behind both image modes and review failures, preserving
the original hold, future due times, read priority, ordinary write order, energy
gates, validated images and read-only recovery at negative energy. Separate main
approval, deployment and a natural installed-node receipt remain required.

## Project release-lane authority

Project identity alone does not authorize a branch mutation or deployment. AgentOS Core models project development, promotion, POC deployment, and production deployment as separate authorities.

For LayoutLib the canonical contract is:

```text
active development: alston-personal/layoutlib/develop or explicit feature/fix/governance branch
promotion state:    alston-personal/layoutlib/main
POC surface:        https://studio.milkcat.org/poc/layout-lab/
POC source:         validated, pinned develop candidate
production surface: https://studio.milkcat.org/layout-lab/
production source:  promoted main/release state
immutable baseline: release/v0.7.9
promotion/deploy authority: AgentOS Core
```

A project-development action targeting LayoutLib `main` is denied. Promotion to `main` is a distinct action requiring an explicit human approval event plus Core governance. A passing test, a mergeable PR, a deployment capability, or the user's generic `continue` instruction is not promotion approval.

Project threads may create project commits, tests, evidence, and candidate requests on the development lane. They must not acquire deployment authority by directly editing `agentmanager` deployment workflows. POC deployment consumes a validated candidate commit selected from the registered development branch; production consumes only promoted state. These rules are machine-readable in `.agent/governance/project_release_lanes.yaml` and enforced by `scripts/check_project_release_lane.py`.

For LayoutLib POC deployment, Core additionally requires an exact 40-character `candidate_sha`. The deployment workflow first authorizes `poc_deploy` against `develop`, clones the explicit `develop` branch, verifies the candidate is an ancestor of that branch, checks out the candidate in detached mode, and records both `layoutlib-source-branch=develop` and the exact candidate commit in the public POC document. The release-lane CI guard checks this workflow contract so it cannot silently regress to cloning the repository default branch.

This contract was introduced after the LayoutLib v0.8 development incident in which project development landed directly on project `main` and the project thread then attempted to own Core deployment orchestration. Existing history is not rewritten; the correction establishes the authority boundary from this point forward.

## Runtime ownership and work-completion contract

Production runtime identity is separate from repository checkout identity. The shared Oracle checkout `/home/ubuntu/agentmanager` is a source/cache surface only; it is not a valid authority for deciding which production generation is live. Each service declares a release owner, immutable release root, live pointer and lock namespace in `.agent/governance/runtime_ownership.json`. Newly modified automation is rejected when it adds destructive Git operations against the shared checkout, copies a release into that checkout, or declares a new service runtime directly from it. Existing legacy runtimes are migrated service-by-service rather than silently grandfathered forever.

Promised implementation work is also durable state. Once accepted, a work item remains externally represented until it is either verified Done or explicitly Cancelled. Active work requires an owner, next action, acceptance criteria and an owner lease. A context, chat, model, machine or project switch is represented as a handoff that advances owner generation; it is not completion and it may not erase the work item. While a live owner lease exists, Lobster does not duplicate that work. If the owner disappears and the lease expires, the completion watchdog reclaims the item to `role://completion.controller`, after which it is projected back into the autonomous queue. Blocked work remains owned and records both blocker and next action. Done requires evidence plus a passed verification receipt.

The canonical work ledger is `/home/ubuntu/agent-data/governance/work-items.json` with schema `agentos.work-completion/v1`. `scripts/work_completion.py` performs atomic state transitions and can project unfinished items back into the central `TASK_BOARD.md`. Lobster consumes those `[WI:<id>]` entries before ordinary backlog and may only close the durable item after its existing Inspector/physical-output verification path succeeds. The governed Oracle installation lane is `.github/workflows/oracle-install-completion-controller.yml`; it installs Lobster from an immutable release root and installs a periodic stale-owner watchdog without using the shared checkout as runtime authority. Oracle run `36130001931` accepted the immutable Lobster runtime, active watchdog timer and expired-owner reclaim/projection probe. This closes the failure mode where switching to another project leaves a prior promise as a plan with no executor.

### Autonomous task pipeline and role routing (Lobster ➔ Paw/Claw)

As of 2026-11-04, Lobster (`scripts/lobster.py`) resolves idle starvation by seamlessly penetrating to the 57 project islands' `STATUS.md` and `GLOBAL_TODO_LIST.md` whenever the central `TASK_BOARD.md` has no eligible backlog. Non-writing engineering tasks automatically route to **The Paw (`persona.engineering.paw`)** as the primary engineering builder, executing via `agy` with governed boundaries and safety invariants, while **The Claw (`persona.security.claw`)** and Inspector enforce independent verification before tasks advance. Verified completions atomically synchronize `STATUS.md` and `GLOBAL_TODO_LIST.md`, promoting the next task (A ➔ B) for headless continuous execution.

## Dashboard production runtime boundary

The Milkcat Dashboard production process name is `agentos-dashboard`. New Dashboard generations are built from an exact Git commit into service-owned directories below `/home/ubuntu/agent-data/releases/dashboard/apps/`; `/home/ubuntu/agent-data/runtime/dashboard/current` identifies the selected generation. PM2 must run the selected immutable release directory and must not use `/home/ubuntu/agentmanager/dashboard` as its production cwd.

Dashboard secrets and OAuth configuration are configuration state, not source-tree state. The migration controller canonicalizes them in the owner-only file `/home/ubuntu/.config/milkcat/dashboard.env.local`; release builds receive that configuration without logging values. The shared checkout remains a source/cache surface and may move independently.

`scripts/deploy_dashboard_release.sh` owns the release switch, exact listener verification, canary, PM2 replacement, rollback, auth/admin route checks and a regression probe that temporarily removes only the legacy shared `.next` build. A release is accepted only if the public protected routes remain healthy while that legacy build is absent. Until the first successful Oracle receipt, the registry marks this Dashboard migration as candidate rather than live.

## Windows Thin Client self-update receipt boundary

As of 2026-10-06, governed Thin Client upgrades initiated through ONE must not execute the installer inline inside the same `shell.exec` task that is expected to report the rollout receipt. The Windows installer intentionally stops the existing Thin Client process before replacing runtime files; if invoked inline, that process can terminate itself before it submits the task receipt.

The canonical rollout pattern is therefore two-stage: ONE asks the current Thin Client to register a delayed, one-shot Windows Scheduled Task pinned to an immutable source commit; that scheduling action returns a receipt first. The deferred updater then stops/replaces/restarts the Thin Client independently. Live acceptance waits for a fresh heartbeat and only then invokes the new capability. This keeps GitHub Actions as a deployment trigger/audit surface while Windows execution and acceptance continue through ControllerService/ONE.

## Windows one-click node onboarding

The canonical Windows onboarding entry point is `install-agentos.cmd`, backed by `install-agentos.ps1`. A user starts the installer once. The bootstrap resolves an immutable source commit, ensures a real Python 3 interpreter is available, installs the Thin Client files, preserves any existing enrollment identity, and configures the per-user `AgentOS Thin Client` Scheduled Task. The scheduled task is headless: it launches a hidden PowerShell runner rather than a visible `cmd.exe`, so logon starts, watchdog restarts, and task restarts must not flash a console window in the interactive desktop session. Upgrades also remove obsolete `AgentOS Thin Client Watchdog` and `AgentOS Thin Client Headless Switch` tasks from earlier builds, and the successful `.cmd` bootstrap exits automatically instead of pausing in a visible console.

A fresh machine may require one Realm enrollment approval. That approval is the intentional trust boundary: the installer displays the bounded enrollment code and waits for approval, then continues automatically in the same invocation. It must not require a second installer run merely to enable autostart. A machine with an existing `state/client.json` must preserve that identity and token, skip re-enrollment, repair/restart the background task, and proceed directly to readiness verification.

Acceptance is end-to-end rather than file-copy success. The installer only reports `AGENTOS_ONE_CLICK_INSTALL=PASS` after the background Thin Client remains running and `agentos-client verify` succeeds against ONE. The installer may auto-install Python through winget when Python is absent, but Windows Store App Execution Alias stubs are not accepted as a valid interpreter.

The Windows bootstrap CI also evaluates only the two resolver function ASTs in
isolation on `windows-latest`, without executing surrounding onboarding logic.
It requires exactly one existing, executable
Python path and verifies that winget output is discarded rather than becoming
part of the resolver result. This is source/CI coverage only; it does not prove
a real clean-node installation, enrollment, or Windows runtime deployment.

## Studio Web production serving authority

As of the 2026-10-02 live Oracle nginx audit, the TLS server for `studio.milkcat.org:443` still serves its default static root from `/home/ubuntu/zeus-writer/website/dist` with `try_files $uri $uri/ /index.html`. This is current observed serving topology, not source-of-truth ownership.

`alston-personal/studio-web` is the canonical platform website source for the extracted shell and root-owned artifacts. The historical `oracle-cutover-milkcat-world-home.yml` did not change nginx root; it built a pinned `studio-web` commit and copied selected generated artifacts into the existing live dist. Therefore earlier language calling that operation a "cutover" referred to content publication, not a serving-root migration.

The legacy Action Relay capability `site.sync_build` is retired from mutation authority and now fails closed rather than fetching/building Zeus Writer. Production publication from `studio-web` must use the governed Studio Web release path. A future nginx-root migration is a separate change and must preserve the route ownership matrix and independent aliases/proxies.

## Hosted Participant enrollment control lane

As of 2026-10-02, the existing Oracle Realm enrollment control workflow is being generalized to carry Participant join requests without creating a second direct-Oracle workflow. Enrollment mutations execute only from `main`; feature-branch pushes may run governance checks but must not create, approve, challenge, or claim live Participants.

For hosted Participant join requests, ONE-issued `claim_secret` is stored only under `/home/ubuntu/agent-data/runtime/participant-enrollment/` and is never committed or printed. The directory/file ACL is limited to the trusted `agentos` service group (`0750` directory, `0640` state file) so the `agentos-node` enrollment ingress can hand the credential to the `ubuntu` GUI Host Runtime without making it world-readable. Repository evidence may contain only non-secret correlation fields such as Participant ID, request ID, user code, negotiated protocol, expiry, and challenge.

The initial live Gemini Web join request proved that the Participant runtime endpoint is reachable and can negotiate protocol 1.0. That request remains an experiment artifact; acceptance does not advance above A0 until the actual Gemini Participant returns the correlated challenge response and ONE records verification.

## Participant runtime enrollment

As of 2026-10-02, Participant Protocol enrollment is implemented as a generic ONE runtime surface rather than documentation-only guidance. The first runtime slice supports hosted or direct Participants without provider-specific Core logic.

Implemented endpoints:

- `POST /v1/participants/join/request`
- `POST /v1/participants/join/status`
- `POST /v1/participants/join/claim`
- `GET /v1/participants/describe?participant_id=...` with Participant bearer credential

ONE negotiates the highest common supported Participant Protocol version from the currently supported set (`1.0`). Enrollment uses a pending request + correlated Participant challenge response + operator approval + claim flow. The challenge response must echo the ONE-issued `request_id`, stable `participant_id`, exact challenge, negotiated protocol, and `ack: ACCEPT`; claim is rejected until ONE records challenge verification. Operator approval is available through `agentos-one participant-approve --code ...`. Claimed enrollment records stable Participant identity separately from `host_runtime_id` and issues a Participant credential to the Host Runtime.

Enrollment/negotiation may advance a Participant to A3 only. Core conformance, capability verification, ONE-routed execution, correlated receipts, and A7 READY remain separate runtime work and must not be inferred from successful enrollment. Missing required v1.0 methods (for example `shutdown`) are preserved explicitly after enrollment.

The first Gemini Web experiment remains A0 until the new runtime surface is deployed and a Host Runtime submits/claims a real enrollment request. This implementation is generic and must be reused by future model, Agent, service, browser, and Executor Participants.

## Capability-first dispatch ingress

As of 2026-10-02, the ControllerService source contract no longer requires normal callers to provide a concrete node identifier. A caller may submit only an action/capability. ONE then considers online nodes advertising that capability and deterministically prefers lower pending queue depth, then fresher heartbeat, then stable node ID. Explicit `node_id` targeting remains available for diagnostics, conformance, break-glass recovery, or work whose semantics truly require a specific physical target.

This is an implemented and source-tested scheduling step, not yet proof that all production workflows use it. A large grandfathered set of GitHub workflows still encodes `runs-on: [self-hosted, Linux, ARM64, oracle]`; `.agentos/governance/main-legacy-direct-oracle-workflows.txt` is therefore a retirement list, not evidence that migration is complete. New direct-Oracle workflow paths are rejected by `Main Runner Window Guard`.

The canonical caller rule is documented in `docs/DISPATCH_INGRESS.md`: GitHub Actions is an ingress/transport and must not become the scheduler. The target runtime topology is caller → ONE dispatch ingress → capability/policy/load selection → Participant/Node/Executor → correlated receipt. Full production acceptance still requires migrating representative legacy workflows and proving that unrelated jobs no longer block one another merely because they historically shared an Oracle runner label.

## Realm Node Map and capability semantics

The Realm Node Map is persistent ONE-side state. A node record may include heartbeat freshness, reported/effective status, capabilities, tool presence, and surface inventory.

Important distinctions:

- a conceptual/logical surface is not automatically an enrolled live node;
- a capability advertised by a node is not authority to execute it;
- transport reachability is not the same as capability availability;
- reaching ControllerService and receiving a node-level capability error proves the Core dispatch route is alive even though the target node is not yet ready for that action.

The authoritative live node count/status comes from the runtime NodeRegistry, not from architecture diagrams or conversation assumptions.

### Hosted node readiness verification

A freshly enrolled client may complete its readiness regression without requiring an operator to paste a local verification command. The bounded command surface is `.agentos/commands/realm-node-readiness-verify.json`; it names only the target node and an idempotency nonce. The hosted carrier validates that fixed schema, enters Oracle through the existing restricted deploy SSH identity, and uses the live `NodeRegistry` plus `RealmFabricStore` as the execution authority.

The carrier may queue only the fixed local `agentos-client verify` operation through the node's already-advertised `shell.exec` capability. It must require the node to be freshly online, require an allowed readable workspace, and wait for the ordinary Realm node receipt. Acceptance requires a zero process return code plus `node_ready:true`, the expected Realm and node identities, and `benchmark_persisted:true`. Node tokens are never read from Oracle, copied into GitHub Actions, or printed as evidence.

This path preserves the authority boundary: GitHub Hosted Actions is transport/orchestration only; Oracle Core owns node registry and task queuing; the enrolled client enforces its local execution policy; the resulting Realm receipt and persisted readiness benchmark are the end-to-end evidence. If the node is offline, the carrier fails closed rather than bypassing the local lifecycle supervisor or inventing a second control path.

## Web static-index capability contract

Crawler/AI-friendly public rendering is a reusable capability, not product-specific page code. The canonical capability is `web.static-index.render`, declared by `capabilities/web_static_index/capability-manifest.json` and discoverable through the Governance Directory via the generic manifest adapter.

A web-producing agent or workflow classifies the route, prepares only the already-authorized public page summary as `agentos.web-static-index/v1`, resolves the existing capability under Reuse Before Build, and invokes `scripts/web_static_index.py` (or the manifest-declared equivalent). The capability owns the baseline semantic HTML, escaping, metadata, robots intent and render receipt. Product applications own their dynamic UI and page data; they should not copy or fork the crawler-facing template into each project.

The output is a static initial representation or deterministic public summary/share route. Public-discoverable acceptance requires a render receipt plus a no-JavaScript HTTP inspection. Private/authenticated content is never made public merely to satisfy indexing.

## Core runtime authority status

Realm Fabric is a single live Core service governed by canonical deployment state in `/home/ubuntu/agent-data/governance/core-deployment.json`. The deployment state tracks desired/observed commit, monotonic generation, lease owner/expiry, and deployment status. A live generation is converged only when desired and observed commits match and status is `converged`.

A deployment claim and an installation are separate operations. Installation cannot silently advance generation. While a deployment lease is active, another generation advance is rejected even for the same owner; the current generation must first be released/expired according to the deployment contract.

## Milkcat Credits boundary

Milkcat Credits are an off-chain integer accounting primitive for platform services. The canonical ledger is append-only: grants, reservations, commits, releases, and refunds are immutable entries, while balance and outstanding reservations are projections.

Pricing and settlement are separate concerns. Stable action identifiers resolve through `.agent/governance/credit_pricing.json`. `CreditBilling` supports three explicit rollout modes:

- `off`: quoteable but not metered;
- `shadow`: record intended usage and quoted cost without mutating the credit ledger;
- `enforce`: reserve before execution and commit or release after the service result.

Usage receipts use schema `milkcat.credit-usage-receipt/v1` and are idempotent by account plus operation ID. A loopback-first server-to-server HTTP boundary is provided by `agent_core/credit_http.py`; it exposes health, quote, usage receipt, and account usage-summary operations and can require a bearer token. It does not establish user identity itself. A service integration must not trust a browser-supplied account identity as authorization; the account/subject must come from the platform's trusted identity/session boundary, except for explicitly anonymous shadow subjects during pre-login observation. Zero-cost actions remain zero-cost in enforce mode. Current Fengshui prices are seed values for observation, not a claim of final commercial pricing.

## Important invariants

### Newer user intent must never be rolled back

Compaction, replay, stale tool results, or executor switching must not replace a newer goal/correction with an older one.

### Evidence is not intent

Tool results and execution evidence can inform decisions, but they do not silently rewrite the user's active goal.

### Capability does not imply authority

The presence of a mutation tool, a mergeable pull request, a node capability, or passing CI does not itself authorize mutation. Protected-branch, Core-deployment, project-source, project-release-lane, and effect-level authority remain separate checks.

### Discover before invent

Reusable/cross-project work should resolve existing responsibility, project identity, node capability, resources, and release lane before creating parallel implementations.

### Models are executors, not the durable source of truth

AgentOS does not assume access to model activations or model-specific internal state. Durable coordination and continuity state must remain external and transportable.

### Receipts are first-class evidence

A successful process start, health endpoint, or workflow status is not enough to claim end-to-end correctness. Architecture-sensitive acceptance should preserve capability/action receipts and, when relevant, real transport-path evidence under `.agentos/evidence/`.

## Memory and Cognitive IR boundary

### Evidence-only Stop compatibility (source candidate)

The reused `agentos_node/ir_stop_sync.py` now records automatic Stop text only as
unverified turn evidence while preserving task semantics and execution status.
Explicit semantic checkpoint changes require the observed project/index/IR tuple;
missing selectors no longer trigger a guessed Core fallback. The guarded publisher

### Scoped Control Plane ONE IR Advance (`POST /v1/ir/advance`)

`agent_core/distributed_gateway.py` (`DistributedGatewayService.advance_ir`) and
`agentos_node/control_plane_client.py` (`ControlPlaneClient.advance_ir`) now expose a
scoped `ir.advance` endpoint guarded by `observed_index_id`/`observed_ir_id`
generation fencing (`409 stale_generation` on mismatch), resolving the governance
directory relative to the active `data_root` and returning an
`agentos.ir-writeback-receipt/v1` receipt after `advance_canonical_ir` +
`activate_continuation`. `agent_core/canonical_ir_handoff.py` (`advance_canonical_ir`)
enforces bounded rolling windows (`decisions[-20:]`, `evidence[-12:]`, and
`<= 480` chars per decision) so `latest.json` stays compact and lossless under
`one_mcp._project_resolve`. `scripts/completion_watchdog_tick.py`
(`consume_atlas_attention_queue`) consumes `atlas/attention_queue.json` into
`atlas/triage_queue.json` (`agentos.atlas-triage/v1`) with `orphan_count=0`,
routing items to `IN_COMPLETION_LEDGER`, `READY_FOR_INTAKE`, or
`BLOCKED_NEEDS_HUMAN_TRIAGE` without inventing execution authority.
still validates every write. See [Stop writeback compatibility](IR_STOP_WRITEBACK.md)
for deployment dependencies, real temporary-store tests, and remaining session-binding
limits. This does not repair the production active IR or claim platform deployment.

### Mandatory Core IR validation (source candidate)

The canonical publisher calls the deterministic [IR validation contract](IR_VALIDATION.md)
inside its generation lock before writing either output. Failures reject publication;
receipts bind passing validation to rule version and parent/child hashes. The same
validator is available through `scripts/validate_canonical_ir.py`. Existing pre-commit
and CI documentation guards require validator/CLI/test/contract changes together.
No new role or model invocation is introduced. Legacy Stop semantic rewrites will
be rejected; deployment needs compatible evidence-only hooks. This is not deployed,
not semantic relevance proof, and not protection for every IR family or raw file writes.

### Handoff semantic preservation (source candidate)

`agent_core/canonical_ir_handoff.py` now preserves existing `context`, `artifacts`,
`pruned_paths`, `tensions`, `frontier`, and continuation metadata across a guarded
generation advance. Omitted pending tasks are retained; an explicit empty list
still clears them. Unsupported parent fields or structured entries in the string-list
profile fail before publication instead of silently losing or stringifying data.
Inherited sensitive credential fields are rejected. This does not add authority,
translate MSCS profiles, prevent unrelated Stop-hook writeback, or prove cognitive
continuity. Tests include real temporary-store publish/resolve and stale-write rejection.

See [IR origin, authoring contract and drift inventory](COGNITIVE_IR_ORIGIN_AND_CONTRACT.md)
for dated source provenance, the distinction between transport/continuation/reasoning/governance
representations, and observed field-preservation gaps. Its unified semantic contract and
migration checklist are **proposed**, not a deployed schema or proven cross-model continuity.

Historical three-layer memory remains a useful conceptual model: L1 immediate/working state, L2 project/continuation state, and L3 stable cross-project knowledge and learned patterns. Current AgentOS separates canonical project state, continuation/work state, governance state, runtime state, receipts/evidence, and validated knowledge.

Model-independent Cognitive IR remains a research hypothesis until repeatable cross-model continuity benchmarks demonstrate preservation of active goal, decisions/constraints, rejected paths, open questions, and next direction.

## Deprecated / historical paths

Historical or compatibility surfaces must not be described as current canonical architecture by themselves, including pulse files/brain dumps as canonical state, repository name as Project Identity, direct GitHub rediscovery as the normal continuation path, process health alone as deployment proof, installer-side implicit generation advance, and project threads directly owning Core deployment orchestration.

## Documentation ownership rule

`README.md`, `ONBOARDING.md`, `AGENTS.md`, `docs/CURRENT_STATE.md`, and `docs/CORE_CONTROL_ROOM.md` are authoritative entry points. Architecture-sensitive implementation changes must update at least one appropriate canonical document in the same change set.

When implementation contradicts this file, fix the file immediately; do not preserve an obsolete narrative for continuity's sake.

## Low-latency interactive GUI execution

The Windows Thin Client now has an explicit low-latency interactive execution path in addition to single-step desktop actions. Idle long-poll waits are state-change driven: an empty task pull does not rewrite Realm state, and the server watches the fabric file signature while idle rather than reparsing/writing it at a fixed 20 Hz cadence.

- `/v1/tasks` accepts bounded `wait_seconds` long polling so an enrolled Node does not need to sleep for the historical five-second polling interval before seeing work.
- the Thin Client keeps heartbeat cadence independent from task delivery and waits for work through the long-poll channel;
- Windows manifests advertise `desktop.plan.execute`;
- `desktop.plan.execute` runs a bounded, allowlisted desktop plan locally on the Node and returns one structured receipt containing per-step status, elapsed time and the failed step when applicable;
- non-ASCII or long `desktop.keyboard` input uses Unicode clipboard paste so GUI execution does not depend on the user's active IME;
- GitHub Actions remains a deployment/governance/audit mechanism and is not the intended per-click interactive runtime.

This is not yet a claim of fully human-equivalent desktop autonomy. WebSocket/SSE transport, desktop session leasing/mutex, cancellation, durable plan checkpoints, semantic Gemini/Threads skills and vision fallback for canvas/WebGL remain follow-up work. See `docs/LOW_LATENCY_GUI_AGENT.md`.

## Governed VOPC5750 multi-agent acceptance

VOPC5750 is an enrolled Windows Realm Node, but surface discovery alone is not sufficient evidence that a local model/IDE provider is operational through AgentOS. The canonical acceptance path now distinguishes discovery from execution:

- `agent.surface.inspect` proves the live Thin Client can report its current Antigravity, Codex, Claude Code and Gemini surfaces.
- Antigravity is considered wired only when its session bridge is ready and an actual governed `agent.session.discover` task returns a Node receipt.
- Codex, Claude Code and Gemini CLI are accepted only after a minimal governed `shell.exec` smoke reaches VOPC5750 through the Controller/Realm task transport and the expected response marker is observed in the returned receipt.
- Acceptance evidence is sanitized and uploaded as a workflow artifact. The acceptance workflow must not push evidence directly to protected `main`; source changes and promotions remain PR-governed.
- A provider that is merely installed/running but has no working AgentOS invocation path must be reported as `NOT_WIRED` or `FAIL`, never promoted to READY from presence alone.

The reusable probe lives in `scripts/vopc5750_multi_agent_acceptance.py` and is triggered by `.agentos/commands/vopc5750-multi-agent-acceptance.json` or changes to its workflow/probe definition.

## Windows Node self-healing lifecycle

A Windows Node must not be considered durable merely because enrollment succeeded or the Thin Client process started once.

The canonical Windows one-click supervisor now uses two independent Scheduled Tasks:

- `AgentOS Thin Client`: the hidden interactive-user Thin Client that owns Realm heartbeat, task transport and desktop/GUI capabilities.
- `AgentOS Thin Client Watchdog`: a separate one-minute liveness supervisor that does not share process lifetime with the Thin Client.

Every successful Realm heartbeat writes a local non-secret liveness marker at `state/heartbeat.json`. The watchdog evaluates both process/task presence and heartbeat freshness. A missing process/task is restarted on the next watchdog cycle; a still-running client whose heartbeat marker remains stale beyond the bounded threshold is treated as wedged and restarted. Restart attempts are rate-limited and written to the local watchdog log/state so recovery loops remain diagnosable.

This watchdog is an immediate reliability layer, not the final machine lifecycle architecture. The intended next boundary is to separate a machine-level AgentOS Node Daemon (heartbeat, transport, recovery, OTA and health) from the interactive session adapter (desktop, GUI Worker, Antigravity, Codex, Claude and Gemini). Loss of the interactive user session must eventually degrade only interactive capabilities, not make the entire Node disappear from the Realm.

Windows Node Ready therefore requires recovery acceptance in addition to enrollment: process termination and intentional Scheduled Task stop must self-recover without human intervention, fresh heartbeat must return, and a governed task receipt must succeed after recovery.

## Google web media providers

Google Flow and Google Vids are now represented as governed AgentOS media providers rather than assumed API integrations.

- `capability://media.video.generate.google-flow` represents Google Flow as an authenticated web/GUI provider for generative filmmaking.
- `capability://media.video.compose.google-vids` represents Google Vids as an authenticated web/GUI provider for composition, editing and export workflows when those features are available to the active account.
- Both capabilities begin in `declared` lifecycle state. Public reachability alone is not verification.
- The canonical first acceptance is a read-only provider probe through the existing Realm desktop-inspection lane on `vopc5750`. The probe opens only allowlisted Flow and Vids URLs, waits for each page, inspects visible window titles/processes, and records only non-sensitive screenshot metadata after stripping image bytes.
- Probe classification is conservative: `READY`, `AUTH_REQUIRED`, or `UNKNOWN`. It does not generate media, enter credentials, purchase credits, or bypass provider challenges.
- Provider-specific quota discovery and effect execution require later evidence and remain subject to ordinary capability, policy and receipt gates.

The current probe command is carried by `.agentos/commands/realm-desktop-inspect.json`; this reuses an existing governed desktop lane instead of adding another direct Oracle workflow.


## GPT Web invoice-to-SQLite integration (PR #2091, candidate only)

The optional `INVOICE_GPT_WEB_BRIDGE_ROOT` enables a background GPT Web
invoice extraction attempt after the fast OCR path detects a need for further
recognition. The worker uses the existing local session-request bridge queue,
matches the outer bridge receipt ID separately from the inner model correlation
ID, and applies fields only to a previously archived, reviewable invoice.
The SQLite `gpt_web_invoice_bindings` table binds the issued request ID to
the invoice ID and archived image SHA-256; an unregistered or mismatched receipt
is rejected. Receipt retries do not create duplicate extraction evidence.
Model output cannot mark an invoice human-accepted. A failed, missing, or timed-out
bridge attempt falls back to existing local deep recognition. No public receipt
injection endpoint is provided.

Verification is limited to `tests/test_invoice_gpt_web_provider.py` and the
invoice validation job in GitHub Actions Run #40823092825, which passed on
2026-10-29. This proves the simulated queue/receipt-to-SQLite contract, **not**
a live browser handoff or Oracle deployment. The PR is draft; the new env var
has not been enabled on Oracle and a production upload-to-UI-readback receipt
is still required before declaring end-to-end success.

## Invoice whole-image comparison candidate

`services/invoice_intake/vision_ocr.py` extends the existing financial-intake reader
with the Gemini Interactions transport previously used only by the benchmark.
`INVOICE_VISION_MODE=off|shadow|primary` defaults to off. Both enabled modes require
`GEMINI_API_KEY` and an explicit `GEMINI_INVOICE_MODEL`; CONFIGURED is not READY.
The existing service deployment reads an optional private
`/home/ubuntu/invoice-intake-service/vision.env` (restrict it to the service owner).
No credentials are committed, copied from another service, or enabled by default.
The provider receives the exact archived image bytes, independently of legacy OCR.
Shadow mode records differences without replacing fields; primary uses validated
vision candidates and always requires human review. Missing credentials, provider
failure and rate limits remain explicit and cannot be presented as vision success.

Buyer, line-item and stamp text/address/contact candidates are preserved in the
existing immutable extraction JSON. The authenticated invoice detail API exposes
`recognition`; no public route or automatic stamp learning is added. Physical
stamp identity remains owned by `document.stamp-recognition`, whose current
contract alone does not prove matching or a populated stamp database.

The local template reader no longer selects the first page-wide tax ID as the
seller of a three-part invoice, and vendor selection excludes the buyer header.
A vendor without sufficient confidence requires review. The legacy stamp fallback
now imports its checksum validator rather than failing when that path executes.

Verification: `tests/test_invoice_vision.py`, existing invoice DB/regression tests,
and the existing public fixture recall gate. Production model quality, credential
availability, frontend consumption of extended fields, and Oracle runtime parity
remain unverified until a pinned rollout and node receipt exist. Run
`python scripts/invoice_vision_benchmark.py --image /path/to/original.jpg --model MODEL --out /private/comparison.json`
to compare the same archived bytes without writing to the production database.
Model responses are provisional evidence, not ground truth; use independent human
labels and additional samples before promoting accuracy claims.

## Read-only ONE runtime inspection trigger

`.agentos/commands/realm-one-runtime-inspect.json` is a bounded read-only trigger for the existing Oracle Realm/ONE inspection carrier. Changing its nonce requests a fresh observation of live identity, processes, listeners, user/system services, the local ONE health surface, Node Map, current shared-checkout HEAD/dirty-count, and a bounded projection of recent runtime-converge Action Relay receipts. Receipt projection excludes raw stdout/stderr, paths, argv, credentials, and free-form error text; only a short error type and allowlisted convergence fields may be emitted.

Inspection evidence is uploaded as a short-retention GitHub Actions artifact. The workflow does not commit or push evidence directly to protected `main`.

On 2026-10-06 this trigger is being used to diagnose the shared Core runtime-convergence failure blocking #200/#470 completion-ownership acceptance for Market Master #1200. A successful inspection is evidence only; it is not a deployment or completion claim.

### 2026-10-06 vopc5750 rollout diagnostic

After the first semantic-preview rollout attempted an inline Thin Client self-update, the expected rollout receipt was not returned. A second attempt using deferred self-update also failed before the deferred task could be scheduled, indicating that vopc5750 was no longer consuming ONE tasks. The recovery sequence therefore treats node liveness as the blocker: refresh the existing ONE runtime inspection, verify NodeRegistry heartbeat freshness and bootstrap/health surfaces, restore the Windows Thin Client transport if stale, and only then resume semantic-preview live acceptance. No semantic-preview PASS is claimed until a new node receipt is observed.

The ONE runtime inspection now also emits only task_id/action/queued_at metadata for vopc5750's pending queue during this recovery, so a stale self-update action can be detected before the Windows Thin Client is restarted. Payloads, credentials, and receipt contents are not exposed by this queue diagnostic.

### Windows visible-console recovery guard

Windows repair must never start an already-registered Thin Client task before validating/replacing its action. A legacy task may still point at a visible cmd.exe launcher even when current source defines a hidden PowerShell supervisor. The one-click repair therefore stops legacy tasks first, reinstalls the runtime, atomically re-registers both Thin Client and watchdog actions with `-WindowStyle Hidden`, verifies those registered actions are hidden PowerShell, and only then starts them. The low-level installer also includes `agentos_node/semantic_preview.py` so a repaired node cannot advertise code paths whose runtime module was omitted.

### Windows stale Thin Client file-lock recovery

Stopping the Scheduled Task alone is insufficient on Windows because a previously spawned Python Thin Client child can outlive the task wrapper and retain locks on installed modules. Repair therefore enumerates and terminates all recognized Thin Client process shapes (module invocation, launcher cmd, and installed thin_client/client_cli paths) before replacing files, then rechecks until no matching process remains or fails closed. This prevents in-place upgrade from partially overwriting a locked runtime.

### Windows repair watchdog race guard

Windows in-place repair must stop and temporarily disable the independent Thin Client watchdog before stopping/killing the Thin Client. Otherwise the watchdog can observe the intentional repair stop as a liveness failure, immediately restart the client, and re-lock installed source files during overwrite. The canonical order is: stop/disable watchdog, stop/disable primary task, terminate surviving Thin Client processes, replace files, re-register validated hidden actions, then start the repaired runtime.

### Non-admin Windows repair task ownership

Windows repair is expected to succeed from a normal user PowerShell. If a legacy scheduled task was created under a more privileged ACL and cannot be overwritten by the current user, repair keeps the legacy task stopped/disabled and creates a new current-user-owned hidden task instead. The fallback primary and watchdog remain hidden PowerShell tasks, and the watchdog is rebound to the effective primary task name. Administrator elevation is not a normal prerequisite for repair.

### Windows non-admin HKCU runtime fallback

If Task Scheduler registration is denied for a normal user, one-click repair does not require elevation and does not retry with another task name. It switches to a per-user runtime: hidden PowerShell autorun entries under HKCU start the Thin Client and a persistent 60-second watchdog loop. Protected legacy scheduled tasks remain stopped/disabled. The fallback verifies both autorun commands contain `-WindowStyle Hidden` before reporting success.

### Windows immutable versioned runtime cutover

Windows Thin Client upgrades no longer overwrite the active runtime in place. The canonical installer writes each source commit into `%LOCALAPPDATA%\AgentOS\versions\<commit>` and keeps enrollment, policy, and runtime state in the shared `%LOCALAPPDATA%\AgentOS\state` directory. Supervisor and per-user fallback launch the immutable version root. This removes file-lock races from an old Thin Client or watchdog that is still exiting or cannot be fully governed by the current user's Task Scheduler ACL. New-version installation must therefore succeed without modifying locked files belonging to the previous version.

### Windows shared-state preservation

Versioned runtime repair treats `state\policy.json` as persistent configuration. If it already exists, the installer preserves it byte-for-byte and never rewrites it during runtime upgrades; the default policy is created only on first install when the file is absent. This prevents an active or protected legacy Thin Client from blocking a versioned upgrade by holding the shared policy file open.

### Windows managed-endpoint supervisor policy

Per-user persistence via HKCU Run plus hidden PowerShell watchdog is not an acceptable fallback on managed endpoints because endpoint security products can classify that pattern as malicious behavior. The canonical installer therefore fails closed with `WINDOWS_SUPERVISOR_APPROVAL_REQUIRED` when Task Scheduler registration is denied. Recovery must use an administrator/IT-approved supervisor installation path; AgentOS must not attempt to bypass endpoint security or recreate persistence through alternate user autorun mechanisms.

### Windows runtime dependency closure

The Windows Thin Client installer must ship every transitive `agentos_node.*` module imported by the installed CLI/runtime. `thin_client_transport.py` imports `agentos_node.onboarding`, so `onboarding.py` is part of the required runtime payload. CI now guards this dependency to prevent readiness failures caused by incomplete file manifests.

### Windows immutable install instance

A Windows repair run must never overwrite files in an already-running version directory, even when reinstalling the same source commit. The installer therefore creates a unique runtime instance under `%LOCALAPPDATA%\AgentOS\versions\<commit>\<install-id>` for every repair execution. Only after readiness passes does it write `current-runtime.txt` to point at the accepted instance. This makes same-commit repair idempotent with respect to Windows file locks.

### Realm task lease / receipt acknowledgement

ONE task delivery is at-least-once rather than destructive-on-pull. Pulling a node task now places a bounded lease on the task instead of deleting it. A successful node receipt acknowledges and removes the task. If the client crashes, execution fails before receipt submission, or the receipt transport fails, the lease expires and the task becomes eligible for redelivery. This closes the pull-to-receipt loss window observed during live vopc5750 semantic-preview and desktop-session canaries.

### Windows single hidden supervisor

The canonical Windows runtime no longer uses a separate one-minute Scheduled Task watchdog. Managed endpoints can visibly flash a console when Task Scheduler creates a new PowerShell process every minute even when `-WindowStyle Hidden` is requested. The primary `AgentOS Thin Client` Scheduled Task is now a single long-running hidden PowerShell supervisor that launches the Python Thin Client, waits for exit, and restarts it after a short delay. Installer repair removes/disables legacy auxiliary task names including `AgentOS Thin Client Watchdog`, `AgentOS Thin Client Watchdog User`, `AgentOS Thin Client User`, and `AgentOS Thin Client Headless Switch`. This eliminates periodic process creation while preserving automatic Thin Client recovery.

### Windows accepted runtime pointer semantics

A successful readiness verification is authoritative. Each accepted immutable install instance writes a unique record under `accepted-runtimes/<install-id>.txt`. The legacy `current-runtime.txt` file is only a compatibility mirror and is updated best-effort after readiness. If another process holds that compatibility file open, the installer reports a warning but must not convert an already-running, readiness-verified runtime into `AGENTOS_ONE_CLICK_INSTALL=FAIL`.

### Thin Client active runtime provenance

Each immutable Windows runtime instance writes `runtime-provenance.json` with its exact source ref, source commit, instance path and installation timestamp. The Thin Client reads the provenance file adjacent to its own loaded package and includes it in every capability manifest/heartbeat. NodeRegistry therefore records the runtime that is actually sending the heartbeat instead of preserving stale provenance from an older instance.

### Semantic preview native-call isolation

Windows semantic preview capture runs inside a short-lived spawned worker process rather than inside the Thin Client transport process. Native GDI stages report progress (`session_info`, `foreground_window`, `capture_bmp`) to the parent. The parent enforces a bounded timeout and terminates a wedged worker, ensuring heartbeat/task receipt transport remains live even if a GDI call hangs. A timeout receipt identifies the last completed stage for diagnosis.

### Semantic preview subprocess isolation

The initial multiprocessing-spawn isolation still failed to produce a receipt in the managed Windows Scheduled Task environment. Semantic preview therefore uses a bounded child interpreter launched as `python -m agentos_node.semantic_preview --worker` with `CREATE_NO_WINDOW`. The parent uses `communicate(timeout=...)`, kills the child on timeout, and reports the last native stage emitted on stderr. This avoids Windows multiprocessing bootstrap/pickle behavior while retaining native-call isolation.

### Semantic preview proven screenshot backend

Live acceptance on vopc5750 showed the established `desktop.screenshot` PowerShell/System.Drawing path returns receipts reliably, while custom GDI and Python-worker isolation paths did not. Semantic preview therefore reads foreground-window identity/bounds first and calls `Graphics.CopyFromScreen` only for that rectangle, scales the result to the configured pixel cap in memory, and returns JPEG evidence. It never captures the full desktop and then crops it; background-window pixels outside the foreground bounds are not requested from the capture backend.

### Thin Client receipt envelope integrity

Capability results may carry their own schema and metadata, but they must never overwrite the canonical `agentos.node-receipt/v0.1` envelope. Thin Client execution now preserves reserved receipt fields including schema, node/task identity, action, timestamps, cognition ids, and final ok status. A capability-level `schema` is projected as `result_schema`; other reserved result keys are projected with a `result_` prefix. This closes the live vopc5750 failure where semantic preview produced `agentos.desktop-semantic-preview/v0.1` and accidentally replaced the receipt schema, causing ONE to reject the receipt with `invalid receipt schema`.

### Realm Fabric transactional mutation lock

The JSON-backed Realm Fabric store is concurrently mutated by threaded ONE HTTP handlers and by governed Oracle-side control workflows. Transport-critical read-modify-write paths (heartbeat, task enqueue, task lease/pull, and receipt acknowledgement) must execute under one in-process re-entrant lock plus a cross-process file lock on `fabric.json.lock`. Atomic file replacement alone is insufficient because two writers can load the same snapshot and later overwrite each other's independent updates. This lock prevents lost task leases and lost receipts while preserving the existing atomic-replace durability boundary.


## Branch convergence governance (proposal, 2026-10-13)

PR #1921 proposes main as the single future development integration line while core/integration temporarily retains verified production release authority. This is **proposed, not yet merged or deployed**. The branch-convergence path-audit CI classifies changes for review and fails unclassified paths; RED classification is informational pending independently enforced human-owner approval and GitHub branch ruleset verification. The complete pinned branch-delta inventory, current Oracle runtime proof, OIDC migration and rollback validation remain outstanding under #1682 and coordinator #889. An approved PR or successful CI is not deployment evidence. Do not use this proposal to bypass main's explicit human merge approval.

## Project continuation publication (candidate PR, 2026-10-13)

Draft PR #1923 proposes the narrow `agentos.project.publish_continuation` action and `agent_core/project_continuation_index.py` with its existing regression tests from `core/integration` onto `main`. It is **not merged, not deployed, and not a runtime receipt**. Publication is constrained to the canonical `agentos-core` project with governance-resolved mutation authority, matching index generations, lock and atomic file updates. Main's `resolve_facade` compatibility and Relay authorization behavior must pass hosted tests, while `core/integration` retains release authority pending #1682 acceptance and explicit protected-main merge approval.

## Node Registry legacy snapshot recovery — source convergence candidate (2026-10-15)

The Node Registry remains an atomic, locked single-JSON registry. A bounded compatibility reader may recover only multiple fully valid, sequential snapshots from the same Realm, selecting the final complete snapshot. Incomplete, cross-Realm, or malformed data continues to fail closed. The next authorized write canonicalizes through the normal locked atomic path. This is candidate source behavior; production Oracle adoption is not yet attested. See #1682 and PR #1969.

## Runtime ownership registry convergence (2026-10-15)

The declarative runtime ownership policy (`.agent/governance/runtime_ownership.json`)
now reflects integration policy version `2026.10.06.1`, including the
source-checkout reference-context allowlist and the Core release pointer's
recorded acceptance metadata. It keeps the shared source checkout explicitly
**non-production**, forbids mutable checkouts as a deployment primitive, and
retains controller-owned immutable releases and service-specific locks.

The `agentos-core` entry has a **recorded** `migration_state: active`,
`accepted_release: 1387daab2309bcbc4e9098a5744cef5eff59a669`, and
`live_receipt: github-actions:37394284772`, with historical audit counters
(`immutable_count: 10`, `mutable_count: 0`, `result: PASS`). These are
**historical declarations carried forward from integration**, not a fresh
2026-10-15 Oracle runtime or production acceptance test. Live equivalence and
receipt freshness must be revalidated independently before making operational
claims or promoting deployments.

## Distributed Control Plane source convergence (2026-11-06 candidate)

`agent_core/distributed_gateway.py`, `client_auth.py`, and
`distributed_control_plane.py` now live beside their canonical context, dispatch,
continuity mirror, and portable IR dependencies in this repository. This change
ports the legacy gateway and its existing tests; PR #2113's Character Fusion /
runner window consolidation did not contain these modules. It does not promote
the older distributed execution model to the ONE active-continuation authority.

The gateway reuses this repository's NodeRegistry and RealmFabricStore for
`GET /v1/nodes` and `POST /v1/nodes/approve`. The companion shell is
**public-noindex**, contains no server credentials, and requires the operator's
browser credential for private APIs. The data APIs remain **private/authenticated**.
The imported approval broker records decisions; it does not itself authorize or
perform protected-branch merges.

`scripts/deploy_distributed_control_plane.sh` pins only the user control-plane
service to an immutable agentmanager commit, with a service lock and rollback on
failed acceptance. It preserves the existing environment files, database and port;
it does not switch the Realm Fabric generation or other services.
`scripts/inspect_distributed_control_plane.py` emits a sanitized node-local
`agentos.execution-receipt/v1` with separate source, local HTTP, public HTTP and
DNS/transport results. Empty-code rejection is the non-mutating live approval
probe; successful approval and authorization are exercised in isolated stores by
`tests/test_control_plane_convergence.py`. Runtime receipts belong in
`$AGENT_DATA_ROOT/runtime/control-plane/`, not in this repository.

The former copy-based workaround is not synchronization. Remove its copied
modules only after live release acceptance, retaining a data-layer rollback
archive and checking other legacy consumers. Source tests and a PR alone do not
prove live deployment or mainline merge.

The branch-convergence path gate classifies `runtime_core/` as RED (governed
review required), matching `agent_core/`; portable IR/runtime modules are not
unknown or exempt paths.

### Provider-capacity failure continuity (#470 source candidate, 2026-11-06)

The existing `scripts/work_completion.py` has a candidate generation-fenced recovery call for abrupt executor capacity failure, preserving work in a blocked reconciliation state rather than replaying uncertain operations. `scripts/persona_post_intent_generator.py` and `scripts/persona_reply_intent_generator.py` now classify sanitized reasoning availability on posts and replies. The existing Claude/Gemini/Codex fallback and `DEFER` behavior remain: no provider quota failure becomes an invented `NO_POST`, `NO_REPLY`, or public post. Tests cover the outage case, but this is **not** a live Oracle acceptance or write-path enforcement proof. Runtime failure receipt verification, GitHub/Oracle authoritative fencing, Orion local state reconciliation, and Mio real Threads/media liveness are pending. See `docs/PROVIDER_QUOTA_HANDOFF_470.md`.
## Unified Realm Fabric active-resolve, fast-forward deployment guard, and Canonical IR CLI (2026-10-30)

`agent_core/realm_server.py` supports both project-scoped and active-selector
(`selection == "active"`, `ONE_ACTIVE_CONTINUATION`) resolution on `POST /v1/resolve`
alongside all 22 declarative `agentos.executor.job` contracts on
`POST /v1/controller/dispatch`.

`agentos_node/action_relay.py` (`_install_realm_fabric_release`) enforces a
fast-forward git ancestry guard (`git merge-base --is-ancestor`) when an existing
observed Core commit is present on `agentos-realm-fabric.service`, rejecting
older unmerged branch commits with `rejected_non_fast_forward`.

`scripts/advance_ir_cli.py` (verified by `tests/test_advance_ir_cli.py`) provides
a standard CLI to inspect and advance `agentos-core` Canonical IR generations
with CAS parent checks and atomic `active-continuation.json` activation.

### Themis Sacred Invocations & Temporal Inventory Diff Engine (2026-11-09)

Consecrated **Themis 忒彌斯** (`governance.themis_command_steward`) as the Sacred Invocations and Slash Command Steward.
Implemented `scripts/themis_status_diff.py` (verified by `tests/test_themis_status_diff.py`) and command specification `.agentos/commands/status-diff.json`. `themis_status_diff.py` CLI fails closed (`NON_AUTHORITATIVE_DATA_ROOT`, exit `2`) when run against a non-Oracle `AGENT_DATA_ROOT` lacking `governance/directory.json` and documented projects.
Features:
- Scans full project island inventory (61+ projects, STATUS.md presence, Open/Closed/AC TODOs).
- Persists historical snapshots in Data Layer (`$AGENT_DATA_ROOT/snapshots/inventory/`) preserving physical Logic/Data separation.
- Computes atomic temporal deltas (Git SHA, project count, TODO progression, and Atlas closure cycles) against baseline `latest.json`, with flexible baseline selection (`--base <snapshot|start-of-day>` and `--previous <N>`).
- Integrated `ThemisCommandWorker` into `agent_core/base_pdca.py` under Rhea's physical seal (`scripts/rhea_role_steward.py --seal`).
- Hardened `scripts/role_pdca_runner.py` and `scripts/aggregate_tasks.py` with anti-head-of-line blocking, sub-heading markdown support, and PATH execution environment injection.
- Extended ecosystem island governance to `social-galaxy` (Project 62/63), initiating multi-platform architecture decoupling from single-network Threads binding to generic Social Graph Engine.
- Implemented `agent_core/social_galaxy/` multi-platform adapter suite (Threads, X, Bluesky, Generic JSON) with unified entity space identity resolution and S/A/B/C/D graph tiering (`tests/test_social_galaxy_adapters.py`).
- Implemented `web/telemetry.js` lightweight (<1KB) privacy-friendly, cookie-free web telemetry probe (`agentos.web-telemetry/v1`) verified by `tests/test_web_telemetry.py`, with `web/` path registered in branch convergence gate.

## Hermes #2120: first live scan and post-claim clock fix (2026-11-09)

- Hermes `research.hermes` is deployed through the existing immutable Core and existing ONE/Supervisor/V2 Worker Host, retaining the shared Worker Host `PrivateNetwork=true`. The ONE Wake Node obtains fixed public GitHub metadata only after governed S4 delivery and passes a bounded digest-bound snapshot to Hermes.
- Live Oracle job [run 42569086970, attempt 2](https://github.com/alston-personal/agentmanager/actions/runs/42569086970) confirmed the initial assignment `hermes-2120-discovery-v1` is `active`, an S4 delivery was `claimed`, and one GitHub metadata snapshot existed. At observation time it had **zero terminal Lifecycle Receipts**. Do not call this two-cycle accepted or fully autonomous.
- Root-cause correction: the worker had computed `propose_scan(now=datetime.now(...), last_scan_at=datetime.now(...))`. Independent clock reads could make `last_scan_at` greater than `now`, raising `future_last_scan_at` *after lease claim*. Now one `completed_at` observation is passed to `plan_after_completed_scan` for both values, with regression coverage.
- Immutable Core deployment workflow now tracks changes to Hermes Worker/scan/policy/recurrence modules, so subsequent fixes trigger the existing governed deployment path rather than remaining in an un-deployed source branch. No additional daemon or schedule created.
- Remaining acceptance: prove true first successful terminal scan receipt, due-only second scan with independently persisted Receipt and checkpoint, safe recovery of the pre-fix interrupted lease, and restart continuity. Keep canonical #2120 open until live evidence meets the minimum autonomy gate.


### Hermes #2120: sanitize exact failed Worker result (2026-11-09)

Real Oracle [immutable run 42576275799](https://github.com/alston-personal/agentmanager/actions/runs/42576275799) reported two Hermes V2 Worker dispatches as `unknown` with `employee_worker_child_wake_mismatch`, one expired active Lease at generation 1, two metadata snapshots, and **zero** completed lifecycle receipts. Source inspection confirmed the Hermes CLI's failure branch omitted `employee_id`, `assignment_id`, `wake_id` and `presence_generation`; the shared Host therefore classified any actual child failure as a wake mismatch rather than recording the reason. The V2 Host now pins the exact WorkItem as a CLI argument, checked against the validated capsule before any lifecycle mutation. The CLI returns this exact identity with an allowlisted error code *only when it fails*, so the Host can preserve a terminal `failed` result without treating it as successful work. No raw exception text, paths, credentials, network access, general command execution or additional scheduling are exposed. This is error attribution, not a fix for any underlying scan failure. Genuine two-cycle receipts remain required before accepting this Employee as autonomously operational.

## Core Integration Harmonization & Full CI Convergence (#2180) (2026-11-10)

- Harmonized `origin/core/integration` and `origin/main` divergence into `converge/core-integration-to-main` across 112 unique integration commits and mainline Olympus governance.
- Resolved branch audit gate: registered `schedule.yaml` in `RED_EXACT` path audit review list.
- Restored `milkcat-credits.service` user unit generation and shadow metering contract in `scripts/install_systemd_user.sh`.
- Reconciled Oracle identity boundary overrides for 4 historical governed workflows and scripts, enforcing zero new unreviewed P0 boundaries.
- Hardened Rhea physical role seal in `agent_core/role_seal.py` to recognize stateless CI runners where external `agent-data` is not mounted, ensuring full test portability without weakening node physical tamper-proofing.
- Restored `scripts/lobster.py` durable completion selection (`next_durable_completion_task`), executor lease handoff, and external wait directives.
- Aligned `scripts/work_completion.py` `wake_due` watchdog to fail closed into `blocked` status upon machine retry budget exhaustion.
- Enabled alias resolution in `agent_core/role_runtime.py` and restored `github.technology.scan` capability to `sector.hermes` under Rhea's physical seal.

## Gaia proposal intake classifier (#420 candidate, 2026-11-09)

`agent_core/gaia_intake.py` is a **read-only, fail-closed proposal classifier** on draft PR #2157. Given an explicitly supplied canonical asset snapshot and its completeness assertion, it can suggest reuse of an existing capability, extension of an identified project, or a requirement for evidence/human approval. Its reference test fixture routes proposed mobile secretary work to the pre-existing Mobile Node parent, rather than creating a second mobile project.

**Not implemented or verified:** real Atlas/Project Registry snapshot ingestion, system-wide Creation Gate enforcement at write entrypoints, review/approval persistence, Gaia Employee registration and scheduler continuity, ONE dispatch, Oracle deployment, or lifecycle receipt. The classifier's output is advice, not authorization, and no actor may self-declare the registry complete without a verified provenance contract. The existing fail-closed, port-check-only `scripts/issue_work_intake.py` is unchanged and must not be relaxed for idea intake. Related work: #420, #889, #200, #1528, #2156.


### Local Project Store adapter (candidate)

`agent_core/gaia_project_adapter.py` reads the existing `agent_core.project_store.list_projects()` and declares provenance/errors for the local Project Store. It can recommend extending an explicitly matched project, but deliberately returns `NEEDS_EVIDENCE` for unmatched proposals because local inventory does not attest Atlas/global completeness. The adapter neither registers projects nor supplies a Creation Gate/authorization token. Unit tests are run in the existing Documentation Reality Guard workflow. This remains source/CI evidence only, not a live Oracle ONE receipt.


### Governance Directory projection adapter (candidate, #420)

`agent_core/gaia_directory_adapter.py` reads the pre-existing Governance Directory as a *non-authoritative query projection* with source-path and structural error evidence. It can identify a known project/role/capability and recommend reuse/extension, but a missing match is NOT proof that a new asset is unique. It does not mint approval, change `register_canonical_project`, or enable new repository/role creation. Additional adapter tests run through the existing Documentation Reality Guard. The write-path Creation Gate, canonical source reconciliation, scheduler/ONE receipt and Gaia deployment remain unimplemented/unverified.


### Gaia cross-source reconciliation (#420 candidate)

`agent_core/gaia_reconcile.py` cross-checks a proposed parent between existing local Project Store and Governance Directory query evidence. Only consistent positive matches yield read-only reuse/extension recommendations; missing, conflicting, or unreadable sources are `NEEDS_EVIDENCE`. A new trust boundary requires human authorization. Neither adapter nor reconciler asserts Atlas/global inventory completeness, grants authority, intercepts write paths, or runs a durable Employee. CI runs its targeted tests. This is an incremental source candidate, not a deployed Gaia creation gate.


### Gaia content-addressed review evidence (#420 candidate)

`agent_core/gaia_decision_record.py` now defines `agentos.gaia-review/v1` as an **informational, content-addressed review record** bound to explicit source references and timezone-aware review time. Its SHA-256 content hash detects altered record contents but cannot authenticate source provenance, establish fresh Atlas coverage, or serve as a Creation Gate approval. `authority` is fixed to `none`, and downstream work still requires a separate authorization attestation and existing guarded Work Intake. Its tests run under the existing Documentation Reality Guard. No project-write enforcement, stateful scheduling, runtime deployment, or ONE verified receipt is claimed.


### Gaia guarded create entrypoint (#420 candidate, not active enforcement)

`agent_core/gaia_creation_gate.py` adds `register_reviewed_project()` as an opt-in guarded wrapper of the existing `register_canonical_project()`. It validates a content-addressed informational review, requires a distinct scoped/time-limited authorization record, and invokes a caller-injected verifier before any write. Unit tests demonstrate rejection of missing/expired/unverified/wrong-scope approvals and extensions misclassified as new projects. **It does not yet implement the trusted ONE verifier or migrate all legacy callers; `register_canonical_project()` remains directly callable.** Thus the system-wide Creation Gate is NOT deployed or enforced. No one should label this a production authorization boundary until trusted verifier wiring and caller migration are completed and tested against bypass. Existing approved-issue intake and governance policy remain unchanged.


### Gaia guarded create scope hardening (2026-11-09)

Draft PR #2157 strengthens its **optional** reviewed-create wrapper to reject wrong project kind/title, proposals still identifying related existing assets, future/stale review timestamps and already-invalid approval scopes. This is not the production Creation Gate: the old canonical write function is still callable and the injected authority verifier is not bound to authenticated ONE decisions. `agent_core/approval_broker.py` persists an operator approval inbox in local JSON and must not be construed as a trusted signed, replay-safe, scoped authorization source. Do not wire its history directly to write permission. Needed next: canonical authority identity, freshness, one-time consumption, atomic admission, and migration of all trusted project-create callers; neither CI nor hash proves this is live.


### Executable Gaia read-only idea intake (#420 draft, 2026-11-09)

`python3 scripts/gaia_proposal_intake.py --proposal /path/to/idea.json` now composes existing local Project Store and Governance Directory read adapters, cross-source reconciliation, and content-addressed informational review into one bounded CLI. It accepts JSON project proposals (title/kind/optional explicit related IDs/capabilities), emits `REVIEWED_INFORMATIONAL_ONLY` with the proposed existing parent or `NEEDS_EVIDENCE`, local snapshot fingerprints, and explicit `creation_authorized: false` / `execution_authorized: false`. No project, queue item, role, approval or receipt is written. Registry source checks do **not** establish Atlas-global completeness, and CLI data is not an authoritative source proof; stale or incomplete inventories must not approve creation. Tests are wired into existing Documentation Reality Guard. Still pending: Atlas authoritative discovery, durable idea inbox, ONE permission verifier, protected canonical write boundary, Supervisor handoff, live receipts, deployed Gaia employee. This candidate is not a live autonomous worker.


### Gaia existing-project Work Intake handoff (#420 draft, 2026-11-09)

`agent_core/gaia_work_handoff.py` now converts a validated informational `EXTEND_PROJECT` review record into a deterministic bounded `agentos.work-intake/v1` candidate, using the existing Completion Controller intake schema rather than a new queue. It cannot submit an unrelated `CREATE_NEW_PROJECT` proposal, inject an executor/command/owner, or mutate state without a separately supplied admission verification callback. Tests exercise idempotent handoff to the existing work-completion ledger under a simulated trusted admission and denial without writes. **The admission callback is NOT yet bound to authenticated ONE policy, nor is the real Oracle Scheduler/Employee loop deployed or proven; a test lambda is not evidence of production authority.** The API is an integration seam, not a live secure entrypoint, and only the existing Completion Controller owns queued accepted work. Dedicated durable intake, authorized automatic forwarding, and genuine ONE receipts remain pending.


### Gaia Work Intake exact-envelope binding (2026-11-09, draft)

The candidate `admit_existing_project_work` now requires the source `ReviewRecord` at admission time and reconstructs the exact bounded Work Intake envelope from that review. Mutated project IDs, actions, acceptance, owners or other extra fields fail before an admission callback or ledger write. This blocks caller-provided envelope substitution but **does not authenticate the callback**; a trusted ONE identity/authority integration is still missing, and no live work was dispatched. The old read-only approved-issue workflow remains unchanged by design.


### Gaia work-item re-review deduplication (2026-11-09)

Draft Gaia handoff work identity is now derived from the canonical GitHub Issue URL and matched parent project ID, not from the review-record content hash (which changes each time a new review timestamp or inventory snapshot is recorded). Therefore the same source issue and parent map to the same existing WorkItem across repeated reviews; the proposal's review hash still remains in the bounded `next_action` evidence and must be checked by trusted admission. Canonical GitHub Issue URLs are validated structurally before handoff. This is source/CI continuity only: real autonomous scheduler admission, one-time trusted authorization and persisted ONE receipts remain unverified.


### Gaia Runtime bridge convergence checkpoint (2026-11-10)

The Gaia candidate PR branch now carries a preserving-history merge of the current main runtime source instead of using the outdated branch bootstrap_control.py. The read-only `scripts/gaia_intake_probe.py` is NOT registered as an executable Runner Window action; production ONE authorization and dispatch receipts remain pending. Do not mistake Git merge CI for deployed Oracle Runtime.


### Gaia ONE Runner Window inspection route (2026-11-10; source candidate)

After safely converging #2157 onto the current main Runtime, Gaia's **read-only** inspection route is registered consistently across `agent_core/runner_window.py` (`agentos.gaia` / `intake.inspect`), `agentos_node/bootstrap_control.py` (allowlisted action running installed trusted Python code, not a caller-supplied source-commit script), and `agentos_node/bootstrap_scheduler.py` (control-role policy). The operation accepts no user-provided command/payload keys, and the probe prints informational review status only. Unit tests verify routing and non-authority. The route is **not** a work-item admission, creation gate, or permission grant; no real ONE request ID, Oracle release SHA, or deployment/receipt has yet been observed. The Oracle runtime must deploy this exact candidate under existing governance before any live inspection claim. Production scope for Gaia write-side admission remains separately unimplemented.


### Gaia #2157 IP provenance declaration (2026-11-10)

The project owner confirmed Gaia/AgentOS work in this PR was developed independently and has declared `IP-Scope: personal-independent` in the PR description for the existing IP Provenance Guard. This declaration does not establish release authorization or runtime acceptance: the PR remains subject to CI, mainline protection, ONE permissions and live Receipt verification.


### Realm Gateway deployment preflight regression repair (2026-11-10, candidate)

The mainline `scripts/deploy_realm_gateway_user.sh` lost required source-path and Dashboard variable declarations while retaining `set -u`. The merged Gaia main SHA `6a5b9cc8aa698e1c3852e1e84f3d21966d877261` consequently failed Oracle request `realm-gateway-42759733953-1` with `DASH: unbound variable`. The matching `core/integration` script still contained the original declarations. The bounded repair restores only those definitions, adds nondeploying PR-time syntax/variable-order tests, and reconciles the workflow's maintenance worker receipt expectation to the existing scheduler policy. The workflow still deploys on an approved main push; passing a PR build check is not Oracle execution proof. The repair must receive the existing protected-main approval; no unapproved main mutation or live retry is asserted.

### Realm Gateway Runner Window catalog allowlist defect (2026-11-10, candidate)

Post-merge Oracle request `realm-gateway-42773608848-1` executed the existing dashboard Blue/Green cutover and Core runtime staged/restarted on source commit `4fc8555e123588c972edcb521f8a51c439274631` (PASS markers), but the final deploy receipt was `worker_failed` after `realm_gateway_public=PASS`. The last two tests require unauthorized GET `/v1/bootstrap` and `/v1/dispatch` to reach upstream ONE and return HTTP 401. Source inspection found that `dashboard/app/api/agentos/[...path]/route.ts` permits GET `/v1/bootstrap` but rejects GET `/v1/dispatch` at the Gateway with a 404 allowlist error. The bounded candidate adds **GET only** for the Runner Window catalog; **POST /v1/dispatch remains denied at the public gateway** and ONE still authenticates the GET request. Existing Gateway CI checks both GET routing and POST rejection on a clean Next server; live Oracle release/receipt is still required and not claimed by source tests. No new scheduler, queue or permission grant is created.


### Realm Gateway Blue/Green success-receipt verifier alignment (2026-11-10, candidate)

The post-#2190 deployment run `42780958034` for exact source `73915278ae191d85276afef40a9047452f7f4563` emitted a real Oracle Scheduler bootstrap Receipt `realm-gateway-42780958034-1` with `ok=true` and `run_script.returncode=0`. Its stdout confirmed `realm_gateway_dashboard_bg=PASS`, live `green/3041`, `realm_core_runtime_staged/cutover/restart=PASS`, `realm_core_runtime_source_commit=73915278...`, `realm_gateway_public=PASS`, both public bootstrap/dispatch checks `PASS`, and `realm_gateway_blue_green=PASS`. **The GitHub workflow nevertheless ended FAILURE** because its outer receipt assertions still demanded legacy-only markers `route_source`, `dashboard_build`, `realm_gateway_bootstrap_local` and `nginx_mutation=NONE`. These cannot be produced by the existing Blue/Green helper which emits `nginx_mutation=BLUE_GREEN_HELPER`.

The bounded repair updates **only the existing Oracle Gateway workflow's post-execution validation** to recognize either strict legacy or strict Blue/Green success signatures. It still requires exact source commit, successful Oracle Scheduler worker, `ok=true`, `run_script.returncode=0`, public health and bootstrap checks. For Blue/Green, it additionally requires release/cutover, configured slot/port, successful public dispatch and exact Core source identity. A rejected or incomplete deploy does not become a pass. No extra deployment, write permission, Gateway route, or AgentOS queue is introduced.

This incident is a Gateway workflow assertion mismatch, distinct from Gaia's `agentos.gaia/intake.inspect` ONE Receipt and autonomous intake/employee lifecycle proofs. A green workflow after the fix requires a *new valid acceptance event*; do not retroactively claim the prior GitHub run succeeded.


## 2026-11-10 — AgentOS public console login entry (#2198, PR #2200)

Source-side distinction: `agent_core/distributed_gateway.py` formerly served the privileged `agent_core/companion_web.py` operator interface at `/`, which automatically prompted for the device-local operator token. The change separates anonymous `/` (public sign-in landing) from legacy `/companion` (operator UI), retaining server-side root checks for Node approvals and governance endpoints. This change **does not** make the login buttons functional on production by itself. Shared OAuth routes from PR #2199 require an actual AgentOS reverse-proxy mapping, provider callback registration, and server-side identity-to-Realm membership validation. Do not advertise operator console as available to ordinary authenticated users; do not use an operator bearer token as account login. Do not infer that source changes are live: deployment owner, immutable runtime source SHA, and live OAuth/Realm isolation Receipts remain open. Studio deployment is a separate surface and must not be mutated for this fix.


## 2026-11-10 — AgentOS OAuth transport bridge (#2198)

The AgentOS DistributedGateway in agent_core/distributed_gateway.py now has a narrowly scoped bridge to the existing Dashboard OAuth endpoints, using a fixed local target from the registered Dashboard active-slot port (3000 legacy, or 3040/3041 Blue/Green). Only GET/HEAD for Google/GitHub sign-in/callback and session/logout endpoints are allowlisted. The bridge requires the AgentOS Host identity, retains separate Set-Cookie headers, does not forward operator bearer credentials, and cannot become a generic reverse proxy. This is transport integration only: existing Dashboard OAuth provider credentials and registered callback URLs must support https://agentos.milkcat.org/dashboard/api/auth/callback/{provider}. Runtime release, DNS/Nginx upstream, active port, service health, and provider configuration need independent live verification.

An authenticated OAuth session is not an authorized Realm or operator identity. Until ONE implements and verifies a signed-in account-to-Realm membership path, the landing screen displays an onboarding-pending state and offers no protected operator actions. Do not default newly signed-in identities to realm-alston. Legacy root-only /companion remains unchanged and still requires separate restricted authorization. Deployment must be gated on immutable source SHA and live no-token/cross-Realm tests.


## 2026-11-10 — AgentOS Control Plane release acceptance after public login change (#2198)

The existing immutable Control Plane deploy controller (scripts/deploy_distributed_control_plane.sh) deploys a source-locked release and uses scripts/inspect_distributed_control_plane.py to accept/roll back the effective systemd runtime. After the public homepage changed from the Operator Console to the login page, the old inspection's root-page "Node Map" requirement was obsolete, causing correct deployments to be rejected. The inspection now verifies unauthenticated / is a no-token login entry, /companion retains the legacy Operator UI, /dashboard/api/auth/session is a valid anonymous OAuth session readback, and existing authorized node map and approval checks still pass on both localhost and public AgentOS URL. An unavailable OAuth provider/service or wrong Nginx route should FAIL acceptance instead of claiming success.

This change is source-side only; it does not authorize deployment, prove a successful login, grant ordinary users access to /companion, or implement account-to-Realm creation. Do not run the separate Studio Dashboard deployer as a substitute for Control Plane release. Completion requires approved control-plane deploy of exact source commit, successful immutable acceptance evidence and separate Google/GitHub callback + Realm isolation tests.


## 2026-11-10 — Controlled Oracle AgentOS Console release carrier (#2198)

A service-specific GitHub Actions carrier in .github/workflows/oracle-agentos-login-control-plane-release.yml targets only the immutable AgentOS Distributed Control Plane (agentos-control-plane.service). It uses the established Oracle SSH deployment account and secrets, exact main commit, existing scripts/deploy_distributed_control_plane.sh immutable worktree + systemd release + rollback + live Inspector. It never runs the Studio Dashboard blue/green deployer, mutates Nginx, or installs a second ONE. Because the deploy script may be executed as a source-locked temporary script, AGENTOS_REPO is now an explicit optional source repository override; default behavior is retained for normal in-repository execution. The resulting readback is the accepted-release path and live Inspector, not proof that user OAuth and Realm provisioning works.

This carrier runs on merge of its own workflow file to main and may also be manually dispatched. Failure is visible as a failed GitHub Actions run; never claim a completed Oracle deployment if it fails or live acceptance rolls back. Public auth session, old operator-only APIs, live OAuth callback registration, Account-to-Realm bindings, and cross-Realm access require independent acceptance. Existing owners retain the legacy /companion route; no OAuth user is promoted to root automatically.


## 2026-11-10 — AgentOS Control Plane first Oracle login release readback

Exact release e5e616d00c558e8fd928cbb61c5d5a8672f10cc9 was actually staged and run on Oracle via workflow 42838381233. Immutable runtime source SHA matched, public and local root showed the new sign-in UI and no operator prompt, legacy companion and privileged Node approvals passed; public OAuth session returned 200 with loggedIn=false. The acceptance correctly FAILED and deployment was rejected because local OAuth probe sent loopback Host 127.0.0.1 and got 400 from the deliberately strict virtual-host fence. Follow-up source correction sends canonical Host agentos.milkcat.org *only* on OAuth session readback so local probe matches public traffic. This is a test transport correction, not a relaxation of the gateway's Host restriction. A new successful Oracle release and independent OAuth account-to-Realm checks are still required.


## 2026-11-10 — AgentOS OAuth provider parity and host continuity (#2198)

A real user reported that after the first successful Console landing deployment, the AgentOS login screen listed only Google/GitHub and authentication entered Studio rather than returning to AgentOS. The existing shared OAuth adapter registry has four providers (Google, GitHub, Facebook, LINE); the AgentOS HTML and Python Gateway path allowlist had copied only two. The site resolver derived origin from the internal Next request URL even though Next is shared by Studio and AgentOS. The bounded fix exposes all four existing provider routes; the Python Gateway sets fixed Host, X-Forwarded-Host and HTTPS scheme for the AgentOS virtual host (not caller-supplied headers); the Next resolver accepts the incoming Host allowlisted for this site rather than its internal deployment URL. No additional OAuth provider or realm authority is created.

Both the shared Next OAuth application and the AgentOS Control Plane Python release must be converged from the same exact source revision. The approved carrier first uses the existing Studio Dashboard Blue/Green release and its rollback protection; then the existing immutable Control Plane release and its runtime Inspector. Both public and Oracle-local Inspector now verify each of the four OAuth start endpoints returns a provider redirect carrying exactly an agentos.milkcat.org callback and an OAuth state, never Studio. Real code exchange and provider console redirect registration remain separate acceptance: static redirects do not prove completing an external login. A newly logged-in ordinary user remains onboarding-pending without Realm membership; operator approvals are not granted.


## 2026-11-10 — AgentOS four-provider production rollout failure and exact correction (#2198)

The first combined OAuth release carrier run 42841461044 failed before the shared Dashboard deployment started: a run identifier produced by the workflow had a literal trailing dollar sign, violating the existing Dashboard Blue/Green release controller's numeric-only RUN_ID contract. There was no accepted new AgentOS Control Plane release from that failed job. PR #2206 changes only the generated run identifier to GNU date seconds plus nanoseconds (numeric unique ID), preserving the existing exact-SHA Dashboard Blue/Green deployment, provider configuration gate and immutable Control Plane deployment. This is a deployment orchestration correction, not a relaxation of authentication, site isolation, Nginx authority or rollback rules. The new live Actions success receipt and four-provider AgentOS callback-origin acceptance are still required.


## 2026-11-11 — Post-Google-authorization return to sign-in loop (#2198)

After Google OAuth callback URI registration, a user reported returning repeatedly to the AgentOS sign-in page. Source inspection established a certain UX defect: AgentOS links used returnTo=/ while / is explicitly the anonymous login screen; the async frontend silently skipped rendering an authenticated view when the session was missing or inaccessible. No user cookie or private callback trace was available, so a specific cookie transport defect was not yet independently proven. The bounded correction sends every AgentOS provider to /welcome after callback; this separate unprivileged page calls the existing same-origin /dashboard/api/auth/session and distinguishes a valid session from missing/invalid session and service errors without any automatic redirect loop. Shared Next.js OAuth now issues and reads an explicit host-specific agentos_auth_token cookie, while Studio keeps its original auth_token cookie. AgentOS rejects Studio cookies, and logout removes the correct site-specific cookie. No ordinary OAuth identity receives operator privileges or implicit realm-alston membership. Existing Google/GitHub/Facebook/LINE provider mappings and site-bound redirect state remain intact.

Deployment requires building the Next Dashboard shared auth release and then deploying the matching immutable AgentOS Control Plane release. Acceptance must confirm /welcome is served on AgentOS, the four signin links returnTo=/welcome, and a human-completed OAuth login yields loggedIn=true in the same-origin session, with /welcome displaying the signed-in-but-Realm-pending state. A successful anonymous session probe or provider redirect alone is NOT proof of login success. Account-to-Realm provisioning remains separate.


## 2026-11-11 — AgentOS signed-in onboarding action (#2198)

After confirmed Google login, the real user reached /welcome and correctly saw "Realm 建立或加入授權尚未完成", but the page offered no action. This is a distinct post-auth onboarding gap, NOT an OAuth error. The existing ONE Realm Fabric is per-Realm Node enrollment and cannot be repurposed to silently attach a new OAuth account to realm-alston. A minimal bounded intake now makes /welcome actionable: authenticated site-bound Session is checked server-side through the existing fixed Host Next OAuth bridge; GET /v1/account/realm-request returns account-specific pending state; same-origin POST accepts only {kind:create} or {kind:join,realm_id}, writes one durable, idempotent account request using a hashed provider subject (no access token or email) and parks a review card in existing AgentOS approval broker. Never treat a request or approval card as an initialized ONE Realm or membership. Operator-only approval and actual per-tenant runtime/ONE provisioning remain separate future work and MUST emit receipts before access is granted. Unauthorized GET/POST and cross-site POST are denied, and neither Studio session nor a browser-supplied Realm selector can grant privileged access. The release inspector now verifies the actionable /welcome controls and anonymous request denial on both local and public surfaces.

Caveat: The request intake does not automatically install a personal ONE. It is only a non-privileged, auditable request that unblocks formal provisioning without fake UI success. Completing #2198 requires wiring approval to isolated Realm creation/join and verifying account-to-Realm-bound API authorization and cross-Realm denies.


## 2026-11-11 — OAuth-protected platform Realm governance entry (#2198)

The user confirmed the exact request `realm-onboarding-109412f34a5210a52fe2551e8d774da6` was submitted using **Create new Realm**, not Join. The existing account onboarding record already persists `kind=create`, and the broker approval payload carries the same kind. It was incorrect to infer that no request type was recorded just because the visible request ID does not encode it.

The AgentOS public login and account onboarding are now distinct from a platform governance interface. A new `/platform` page and `GET/POST /v1/platform/realm-requests` use the existing OAuth Session and the existing trusted Dashboard admin identity allowlist, never a browser-supplied user, Realm, or operator token. Anonymous and ordinary accounts cannot read the platform queue or access the HTML. The platform reviewer can inspect **only** Realm onboarding cards, and a successful decision calls the existing approval broker. Cross-origin POST, self-review and unrelated approval IDs are denied. The applicant's own `GET /v1/account/realm-request` now reflects broker history: `pending_review`, `approved_pending_provisioning`, or `rejected`. An approval does NOT provision a Realm or grant an Account→Realm membership; the ONE runtime and scoped Virtual ONE view remain downstream acceptance gates.

The platform role currently derives from the existing globally configured admin allowlist. This MUST NOT be mistaken for per-Realm `owner/admin/member/viewer` authorization: a Realm's Virtual ONE UI must be hidden and its APIs denied until a verified, explicit account-to-Realm binding exists. No operator-only console or cross-tenant permission is granted by this change. The live deployment acceptance checks that anonymous users cannot fetch the platform review API or HTML. Separately validate an authorized platform account can review the exact create request, followed by approval Receipt, ONE provision Receipt, verified account ownership, and cross-Realm read/write denials before calling #2198 complete.


## 2026-11-11 — Platform Realm review authorization error (#2198)

A real signed-in user opening /platform received `{"error":"platform_review_forbidden","ok":false}`. This was an over-generic presentation error in the Gateway: it obscured 401 signin_required versus 403 platform_admin_required. The delegated platform review contract checks the current AgentOS OAuth Session and requires a server-side admin role granted by the already existing Dashboard admin identity allowlist. Normal Google sign-in alone does not give platform provisioning authority. A new account's own pending CREATE request must not grant the ability to review that request; existing self-review denial remains active. The Gateway now propagates only the existing safe specific denial codes (not session claims or secrets), retaining 401/403 and all access controls.

Operational action: check the signed-in AgentOS /dashboard/api/auth/session response for role without leaking token; if role=user, an already-authorized platform administrator must configure a verified platform operator identity through the existing private admin identity configuration (not by making the applicant admin by default), then reopen the governance UI. A separate authorized reviewer must decide the create request; approval still does not provision ONE or grant Realm membership. Never put a provider subject, email, auth cookie, or root token into a public Git repository.


## 2026-11-11 — AgentOS /platform denied-user experience (#2198)

A user correctly accessing /platform using a newly registered non-privileged OAuth account saw only a JSON 403. The privilege enforcement was correct but the page lacked an actionable sign-in/account-switch path. The server now presents a non-sensitive HTML gate for /platform: anonymous 401 shows the four existing OAuth providers, each with site=agentos and returnTo=/platform; authenticated 403 explains the account is not a platform administrator and provides an explicit same-site logout/account-switch link with returnTo=/platform, plus a link to the user's own /welcome Realm request. No automatic logout is performed and no hidden administrative data is rendered in either HTML. GET/POST /v1/platform/realm-requests remain protected JSON endpoints, denying anonymous/ordinary accounts regardless of UI. The canonical live inspector verifies anonymous 401 page offers login and does not include review controls. This is UX only: no role elevation, grant, review, or Realm provisioning. The new account's CREATE request remains pending for authorized independent platform review.


## 2026-11-11 — Platform governance reviewer information and navigation (#2198)

A real platform administrator screenshot showed that /platform presented only a request ID and Approve/Reject buttons. This was too narrow to act as an AgentOS governance center and lacked essential applicant context. The existing onboarding request already contained a provider and creation timestamp, but deliberately hashed the provider subject and discarded the OAuth profile display name. The platform review previously projected only request ID, kind, status, and time. This revision adds the server-verified OAuth session username as an applicant display label for new requests, stored only in the private Account Realm onboarding record; it does not persist OAuth subject, access tokens, or credentials. For legacy requests the applicant's own authenticated /welcome GET may update their private request label from that **same verified account**, without changing the request kind, grant, or approval. Until that occurs the reviewer explicitly sees "未提供（舊申請）", rather than a guessed name.

The platform-admin-only review API projects identity label, provider, abbreviated pseudonymous applicant reference, request type, application time, target Realm, review state/time and reviewed-by identifier, and **unprovisioned** ONE status. It verifies that the stored request ID and hashed actor correspond to the approval item before displaying applicant metadata, and never emits the provider's raw subject or session token. The frontend uses textContent for data and renders review history as well as pending applications. The interface now identifies the other desired governance areas (Realm inventory, node/resource management, receipts) as **not yet available**, without pretending they are usable. Authorization remains enforced on the backend; the applicant cannot self-review; approval remains separate from actual ONE provisioning and per-Realm Virtual ONE membership.

Acceptance: authorized platform admin sees the request detail and explicit distinction of unknown legacy identity; new applicant profile is shown only when verified, and old request may be enriched only by its own holder returning to /welcome. Anonymous and non-admin access must continue to fail. Multi-Realm operations and ONE provisioning are still unfinished under #2198.


## 2026-11-11 — approved Realm request: navigation and handoff status (#2198)

The real platform reviewer approved the CREATE request, then reported that the "我的 AgentOS" link from /platform to /welcome had no corresponding way back except browser history. /welcome now has persistent links to the protected /platform entry, /welcome and public login. A user without platform privilege may click the link, but backend still enforces the platform admin boundary and shows the existing account-switch gate. Platform review history now explicitly indicates approved applications await a **separate isolated ONE creation and verified account Owner binding**, not a completed usable Virtual ONE. Once approved, the existing broker moves the request from pending to history, and the applicant GET status reports approved_pending_provisioning. There is no legitimate basis to claim operational provisioning simply from that governance decision.

Existing RealmFabricStore supports an explicit per-file path and initialize_realm refuses cross-realm reuse. It does not by itself provide a per-tenant service lifecycle, account-bound authorization, independent runtime credential ownership or tenant UI; no automatic provisioning worker is currently attached to the approval broker. The next completion gate in #2198 is a governed, receipt-backed provisioner that reads only approved CREATE records and creates isolated resources, binds the verified original OAuth applicant as Owner, and enforces cross-Realm API isolation. This bounded navigation repair neither recreates realm-alston nor auto-grants owner authority.


## 2026-11-11 — Approved CREATE Realm isolated bootstrap and Owner binding (#2198)

Original request realm-onboarding-109412f34a5210a52fe2551e8d774da6 is reported approved by the platform administrator. The old broker only moved the card to approval history, and applicant status was approved_pending_provisioning; no automatically initialized Realm existed. The bounded bootstrap now reuses the **existing** per-path RealmFabricStore and per-path NodeRegistry with an isolated managed tenant directory under AGENT_DATA_ROOT/realms/managed/realm-u-<digest-prefix>. Its owner.json binds the verified original OAuth provider+subject digest (never plaintext subject) to a single Realm as Owner, and bootstrap-receipt.json records that isolated fabric and binding were initialized. The approval must be a unique APPROVED CREATE item in the existing broker history, have a matching request ID and applicant hashed actor, and show a separate platform-oauth reviewer not equal to the applicant. An unapproved, rejected, join or mismatched request cannot initialize a Realm. The procedure is file-lock-serialized, idempotent and rejects incompatible preexisting ownership data. A successful review POST calls the provisioner; a new exact-source Oracle deploy also reconciles prior approved CREATE requests, without asking the user to approve again. The deployment reconciliation emits only numeric counts, never subjects, tokens or private applicant information.

Only the verified account owner can view the new /my-one page and /v1/account/virtual-one API, with strict same-site OAuth session and backend membership checking; unrelated and unauthenticated users are denied even by direct API. The applicant /welcome returns realm_initialized with a link to /my-one once an owner binding and isolated FabricStore are verified. Platform review history distinguishes verified Realm bootstrap from a merely approved request.

**Acceptance boundary:** This is verified **Realm storage and OAuth Owner binding**, not a separate running ONE execution process or proof of task dispatch, node join, receipts from a live tenant Runtime, or full Virtual ONE features. The bootstrap receipt explicitly has one_runtime_attested=false. Do not call the managed Realm a full independent Virtual ONE until its runtime service lifecycle, Realm-specific routing/auth, operational execution, agent tools and multi-tenant direct API isolation are verified. Existing realm-alston is never migrated or reused. Keep #2198 open until real customer-facing use and cross-Realm command/data denial receipts are obtained.


## 2026-11-11 — /my-one 401 error reason release acceptance correction (#2198)

The first combined release of isolated approved CREATE bootstrap (`c26cad86f0616ca132074c3d6ff5e29a487c685d`) failed the Oracle local/public immutable inspector because the HTML access gate returned HTTP 401 with generic `realm_membership_required` rather than the backend's correct anonymous-session `signin_required`; the direct virtual-one JSON API correctly returned 401 signin_required. The new gateway preserves the actual backend error reason for /my-one so anonymous 401, signed-in nonmember 403, and invalid host 400 remain distinct without disclosing other Realm data. No change to approvals, authorization or tenant bootstrap semantics. This repair must be merged and deployed before the approved historical request reconciliation can be claimed; the previous failed release did not reach that stage.

### Mio #1825 — gated external root reply intent

Review note (2026-11-11): PR #2216 is Ready for Review and aligned to the then-current main via merge commit f9b9efba34c65a75e627ce16c830f29086aa0b67. The branch alignment is not a protected-main merge or an Oracle deployment. The independent IP scope declaration is maintained in PR metadata; source-read/write authorization remains fail-closed. (2026-11-11, draft PR #2216)

The existing `scripts/persona_reply_intent_generator.py` now has an optional, fail-closed external public-root candidate path, rather than a second publisher/Reader. It considers only platform-authoritative `public.post.verified` events carrying independently persisted `public_post.read` Social Runtime receipts, exact numeric parent/root IDs, source text/author/canonical URL, an account binding and a fresh timestamp. It also requires the separate `proactive_external_reply_authorized=true` reply policy; absent that policy, no outward candidate is created. Historical read-only Inbox records do not grant write authority; ordinary owned-thread reply processing retains priority. The contract and regression tests are part of draft PR #2216, not deployed or authorized for production. Current Core public HTML Reader does not yet attest the numeric IDs/root/visibility required by this gate. Oracle readback, independent social write approval, platform-visible parent/reply readback, and Growth Proof remain unverified. Do not claim #1825 completion from CI alone.

The outward-root reasoning payload now identifies the foreign original post as `external_post` (not an incoming reply to Mio). Candidate routing additionally requires the root/parent IDs to be identical and a provider `completed_at` timestamp within the bounded observation interval; a freshly timestamped event cannot launder an old provider read into new evidence. These are offline gates, not evidence that the current Core HTML Reader supplies numeric IDs or that the feature is live.

#1825 source compatibility: official account-bound `keyword.search` returns numeric media IDs and permalinks, while Core HTML `public_post.read` returns bounded text/author/canonical URL. The outward candidate requires an independent matching receipt for each source, identical binding and text, and an explicitly observed `is_reply=false` from official results; omitted fields cannot be treated as non-replies. This enables source-contract compatibility without deriving numeric IDs from shortcodes. Official search scope/app approval and Oracle deployment remain unverified; no policy permission is enabled.

#1825 bridge closure in draft #2216: the existing reply-intent script now performs a bounded, **in-memory** correlation of already persisted account-bound `public_post.read` Core receipts and official `keyword.search` receipts before selecting outward candidates. This replaces a hypothetical standalone `public.post.verified` producer and does not create a new scheduler, daemon, API or public post. Correlation still requires provider-attested original-post status, identical permalink, text, author and binding, close receipt timestamps, and a separately enabled outward-reply policy. Without Meta-approved keyword scope and actual fresh Oracle receipts, no eligible event is projected. Offline fixture passes are not Oracle acceptance.


## 2026-11-11 — New Realm Virtual ONE Node Map and code approval (#2198)

Following approved CREATE and successful isolated Fabric bootstrap, the next user journey is device/node enrollment. Existing `RealmFabricStore.request_join`, `approve_join`, `join_status`, `claim_join` and `NodeRegistry.node_map` are reused rather than re-created. A verified account Owner can read only its own minimal node map through `GET /v1/account/virtual-one/nodes` and approve a time-limited join code via `POST /v1/account/virtual-one/join/approve` with same-site OAuth session and Origin enforcement. The Virtual ONE UI now shows actual node count/online status, safe projected node capability/heartbeat fields, pending codes, explicit code entry and result stage (approved pending device claim). The owner view does not disclose device claim secrets or private node paths. Separate device-flow endpoints `POST /v1/realms/<realm_id>/join/request|status|claim` use that realm's isolated store, enforce Realm-specific manifest and require a high-entropy request secret for status/claim. Public device request is an unauthenticated enrollment invitation proposal only; it cannot approve or access a Node Map, and needs rate limiting/anti-abuse before large scale general release. A node is not considered enrolled until its secret-bound claim succeeds.

The existing server-scoped Owner membership prevents ordinary/anonymous/other-Realm accounts using Node Map or approve. There is no fallthrough to `realm-alston`. The platform-admin global role does not override Realm Owner. This release does **not** turn on a separate ONE worker/executor, nor verify third-party Node installation or task dispatch; runtime receipt remains `one_runtime_attested=false`. Do not claim a complete Virtual ONE just because the Node Map UI exists. Email is not automatically sent from the approval HTTP handler. Recommended notification: optional, consented email and in-app event only when the provisioning/owner-binding receipt is committed; status updates at governance approval. Use existing notification and outbox infrastructure, with dedupe, retries, delivery receipts and no sensitive credentials in mail. Do not invent a notification recipient address from an OAuth display name.

### 2026-11-11 — Virtual ONE account navigation (#2198)

The account-bound `/my-one` console exposes explicit `切換使用者` and `登出` actions using the existing AgentOS site-scoped OAuth logout endpoint (`/dashboard/api/auth/logout?returnTo=%2F`), following the established `/platform` pattern. This is a UI navigation change, not a new authentication model or additional Realm entitlement. Source/CI alone does not attest a production rollout or live cross-account session regression; those remain release acceptance gates. The newly created Realm's independent ONE Runtime and first external Node join/claim/heartbeat receipt remain unverified.

### 2026-11-11 — /my-one account actions protected-main release carrier (#2232)

PR #2230 merged source-level AgentOS-scoped logout/switch navigation into main, but that alone does not update the immutable Oracle Control Plane. This subsequent release-only change marks the existing `.github/workflows/oracle-agentos-login-control-plane-release.yml` for a **governed protected-main push trigger**. Its existing blue/green shared auth, exact-SHA immutable cutover and rollback checks remain unchanged. Production release SHA and actual signed-in logout/relogin and tenant isolation must be read back from Oracle/public UI before claiming acceptance. Keep the first real tenant Node join/claim/heartbeat and ONE runtime lifecycle under #2198.

### 2026-11-11 — Platform admin versus tenant Owner landing (#2198)

The AgentOS `/welcome` page now distinguishes server-verified OAuth `role=admin` from ordinary authenticated tenant applicants: a verified admin gets an explicit `/platform` governance entry without being asked to apply for a personal Realm, while regular accounts continue the existing CREATE/JOIN onboarding. This UI is NOT a new identity grant, does NOT bind any platform administrator to tenants, and does NOT elevate accounts based on displayed email. Actual `register@milkcat.org` privilege must be confirmed from the protected, provider-qualified admin allowlist and signed-in Session on live Oracle; do not publish private allowlist entries or OAuth subject. The platform governance inventory/resources interface remains incomplete and needs its own acceptance, and the first real tenant Node/runtime remains unverified.

### 2026-11-11 — Platform admin welcome governed release (#2234)

Source merged for verified platform administrators to see `/platform` instead of normal tenant CREATE/JOIN on `/welcome`, without granting Realm Owner access. This release marker reuses the protected-main-triggered immutable Control Plane workflow, with existing Dashboard Blue/Green, exact-SHA and rollback behavior. Real Oracle release, signed-in `register@milkcat.org` Session role, and proper administrative vs tenant isolation remain external acceptance requirements; no email-only elevation is permitted.

### 2026-11-11 — AgentOS account identity header (#2198)

The `/welcome`, `/my-one` and `/platform` views now render one shared account header that reads the existing same-origin AgentOS OAuth Session. It displays the verified `username`, provider and session role using `textContent` only, and offers same-site account switch and logout. Platform management navigation appears only for the verified `admin` role; the server remains authoritative for `/platform` and tenant APIs. This does not grant administrator authority to `register@milkcat.org` automatically. The previously observed live `/welcome` still showed obsolete text absent from main, proving a deployment/accepted-release parity gap requiring an actual Oracle immutable-release SHA and public readback. Do not claim the UI fixed in production based only on merge or CI; also verify exact register session role and private allowlist safely.

### 2026-11-11 — eliminate repetitive manual Console release marker PRs (#2198)

The existing governed `AgentOS Control Plane Immutable Login Release` workflow now triggers on protected `main` changes to `agent_core/companion_web.py` as well as on its own workflow updates. This reuses its existing immutable exact-SHA Oracle release, Dashboard Blue/Green, release lock and rollback; it does not add a second deploy path or bypass protected-main CI. Triggering an Action is not proof of a successful live release: record run ID, accepted source SHA, the actual public `/welcome` account-header marker and authenticated Session/role checks before completion. A previously observed public page with obsolete `管理者 Console 不會自動開放` proves that a merge alone did not update the live Control Plane.

### 2026-11-11 — Release inspector stale contract blocked current `/welcome` deployment (#2198)

Root cause identified in `scripts/inspect_distributed_control_plane.py`: `kind=welcome` had hardcoded the removed historical phrase `管理者 Console 不會自動開放`. The updated role-aware UI had already removed it, creating an unconditional inspection failure and likely rollout rollback despite correct application source. The new inspector asserts present account-header marker, Session-derived username/role handling, role-aware Platform entry, tenant request UI, and absence of obsolete copy and credentials; anonymous `/platform`/tenant API rejection remains separate and mandatory. CI tests use current `render_welcome_html()` and a negative stale-page case. These changes still require an exact-SHA Oracle release and public acceptance; source fix alone is not deployment evidence.

### 2026-11-11 — Mio #1825 provider-neutral external parent identity contract (draft #2240)

Source-only change to the existing Mio external reply candidate gate. Prior to this update, the correlation path required an account-bound `keyword.search` SocialReceipt even for public Threads posts discovered from trusted external trends or explicitly supplied URLs. The revised evidence consumer retains official keyword-search support and can additionally recognize a distinct, independently attested `social.threads.parent_identity.read` receipt containing a genuine numeric provider ID, exact public URL, author and text, explicit non-reply/root declaration and matching account-binding and receipt timestamps. Shortcodes, unsupported/missing attestors, unverified roots or contradictory sources remain rejected. The alternate receipt is additionally fail-closed unless its exact SHA-256 digest is explicitly placed in the separate governed `approved_parent_identity_receipt_sha256` policy allowlist; a self-declared `provider_verified` field does not establish issuer trust. This allowlist is empty/unset by default, and does not replace independently auditing the real upstream provider's numeric ID and root attestation. This does **not** implement an upstream Parent-ID provider or authorize a live reply; until an authorized runtime actually issues attested source evidence, the alternate path will produce no candidates. Existing `proactive_external_reply_authorized` remains default-off and must not be enabled by source integration. Oracle execution, real third-party ID and platform reply/readback remain unverified; #1825 stays open.

### 2026-11-11 — #1825 legacy Mio Intelligence Hub candidate-ID safety (draft #2240)

The already deployed intelligence architecture includes `scripts/mio_intel_hub.py` (human-fed URL intake) and `scripts/threads_intel_crawler.py` (external trend URL discovery), both using `shortcode_to_media_id()` to derive a numeric-looking `id` from a public Threads shortcode. This is only a local candidate/dedupe key, not provider-attested reply-to identity. The legacy `mio_persona_social_loop_user.py` previously read the same `intel_candidates.json` rows and, under a separate legacy owner-enabled flag, could pass their `id` into a scheduled outbound `reply_id/root_post_id`. The proposed source fix retains discovery and read-only candidates, explicitly labels new entries `id_provenance=shortcode_derived_unverified` / `reply_allowed=false`, and prevents this legacy feed path from scheduling any outbound reply. Even historical entries lacking the new field remain blocked by the loop-level gate. The legacy outbound publisher also explicitly skips pre-existing persisted `outbound_discovery` scheduled intents before the publish call, so upgrading the code does not accidentally release an old queue. The current guarded #1825 Core Reader plus independently approved provider parent-receipt route remains the only candidate future outbound path; no new provider and no social write authority are created. These changes are source-only until exact-head CI and Oracle deployment/readback acceptance. They do not imply Meta App Review or another provider has been approved.

### 2026-11-11 — #1825 reuse Intelligence Hub URL candidates in the 5-minute Oracle read-only PDCA lane (draft #2240)

The existing Mio URL intake (`mio_intel_hub.py`) and trend crawler (`threads_intel_crawler.py`) persist pending records in `intel_candidates.json`, but the active Oracle 5-minute social cognition lane previously imported only verified `external_observations` files. Consequently URLs could sit in the Intelligence Hub without entering the canonical PDCA observation Inbox, except via the separately gated legacy social reply loop. This draft extends the existing `persona_external_observation_inbox.py` importer with a tightly bounded, optional URL observer: on Oracle, for at most two valid, non-Mio pending known post URLs per tick, call the already deployed localhost Vendor public `/v1/threads/resolve` Reader; require exact canonical URL/username, bounded non-empty text and no login/anti-bot bypass; then create an immutable hashed observation file with `reply_allowed=false`, `ir_adoption_allowed=false`, and `write_performed=false` (social write). Existing importer performs its established strict validation before copying the observation into PDCA. The existing `run_persona_social_actions_user.sh` invokes this before social reasoning; no new cron, service, public endpoint, paid data provider or legacy proactive reply authority. An offline unit test verifies correct URL normalization, immutable dedupe, negative provenance and no parent-ID claim.

This gives the prior human-fed URL / external trend path a meaningful bounded read-only route to Mio cognition. It does **not** provide a Meta-attested numeric reply parent, demonstrate a production Oracle run or license outbound replying; all outward reply gates remain off. Real Oracle pre/post deploy readback and an actual fresh candidate consumption Receipt remain required for acceptance.

### 2026-11-11 — #1825 share-URL input parity and strict Threads URL boundaries (Draft #2240)

The existing Mio human-fed Intelligence Hub previously parsed Threads URLs by regex substring search, meaning a non-Threads host containing an embedded Threads-looking path could be accepted as a candidate, and user-supplied `https://www.threads.com/share/...` links could not be ingested. This draft restricts human-fed inputs to HTTPS `threads.com`/`threads.net` hostnames with an exact supported post, short-post or share path. A share link is stored as an unresolved local candidate key `share:<shortcode>`, **not** a verified platform media ID. The existing Oracle Vendor Reader resolves the share URL to a canonical third-party post; the read-only observer validates returned host, author, URL and content and deduplicates using the canonical post URL hash before transferring evidence to the existing PDCA Inbox. A mismatched, private, malformed or self-authored result fails closed. Tests explicitly check share→canonical→Inbox, spoofed-host rejection and nonreply candidate status. These are source/CI-level changes only; no true provider parent ID or live Oracle readback is yet claimed.

## 2026-11-11 — #1825 Trend Digest → Mio advisory cognition source binding

`my-agent-data/projects/trend-digest/subscriptions.yaml` already defines the independent `mio_lifestyle` 08:00 Asia/Taipei subscription and output to `personas/sunlake-milkcat/morning_reading.json`. The only current persisted file and `projects/trend-digest/reports/mio_lifestyle` archive remain from **2026-11-04 14:02**. `projects/trend-digest/STATUS.md` marks scheduled timer deployment incomplete; do not infer that its 08:00 job is active. Source files live in Oracle `/home/ubuntu/trend-digest` and the Logic/Data split must be preserved; no new competing Trend Digest collector, scheduler or Reader is created here.

The existing `scripts/persona_post_intent_generator.py` formerly had no morning-reading consumer. This narrow source change reads the existing local `morning_reading.json` as a **bounded, explicitly untrusted advisory** only when its `subscription_id=mio_lifestyle`, timestamp is valid Asia/Taipei time, and age is within 36h. It supplies at most three validated headline/source references to the current post-reasoning context; older/missing/invalid output is classified STALE/MISSING/INVALID, with no stale headline text passed to reasoning. The reasoning receipt records the sanitized morning-trend source status/age/digest without copying arbitrary article text. This does **not** convert Google News/RSS URLs to Threads candidates, grant authoring authority, constitute personal lived experience, alter the IR, or allow an external social reply. The historical owner-approved third-party Threads observations remain a separate read-only input.

This fixes only the **existing briefing → Mio advisory cognition** source gap. The separate Trend Digest Oracle timer must be restored by its existing authorized owner and independently read back; another already-owned Threads URL collector must supply actual verified third-party permalink candidates to Mio's existing `intel_candidates.json`. Successful CI does not prove Trend Digest ran, or that Mio interpreted a fresh briefing. #1825 stays open until timed source→fresh briefing→cognition and independent Threads URL→reader→PDCA receipt are demonstrated.

The existing Oracle 5-minute social runner clones `my-agent-data` into a **temporary worktree**, while Trend Digest writes the morning briefing under `/home/ubuntu/agent-data/personas/sunlake-milkcat/morning_reading.json`. A consumer that reads only the worktree could miss fresh local reports indefinitely. The same Draft PR now stages only a correctly scoped, <=36-hour fresh local `mio_lifestyle` JSON into that temporary checkout, if newer than its existing file, immediately before post cognition. It never edits the durable source or commits the staged briefing to GitHub. A subprocess regression test executes the exact heredoc with fresh, stale, wrong-subscription fixtures and tests non-overwrite semantics. The stage print is bounded sanitized status and does not expose news text. No new scheduler and no self-authorizing write actions.

The same pre-existing `persona-pdca-heartbeat.yml` deploy workflow has a bounded **read-only Oracle Trend Digest inventory step**. It reports whether `/home/ubuntu/trend-digest` exists, whether the local `mio_lifestyle` output is fresh/stale/invalid and approximate counts of matching user/system systemd timers or user crontab entries (including -1 for inaccessible commands). It discloses neither source contents nor credentials and does not create/enable/restart any service. The step executes only when the normal protected-main deployment workflow runs following approved merge; its mere presence on the PR is not an Oracle inventory receipt.

## Oracle Colab H3 Smoke reliability boundary (2026-11-11)

The pre-existing `oracle-colab-minimax-h3-smoke.yml` remains the **manual-only,
governed GPU acceptance** route. For the already-authorized IFTV #3 work, the
latest observed run [#42990501470](https://github.com/alston-personal/agentmanager/actions/runs/42990501470)
consumed 17.54 Colab compute units, produced no MP4 and ended after 7,260 seconds
with remote Jupyter kernel `Connection was lost`. The same pinned H3 upstream
revision previously produced a four-second MP4 with audio on
[run #36832326925](https://github.com/alston-personal/agentmanager/actions/runs/36832326925).
This is evidence of intermittent execution failure, **not** proof that ADC
authentication failed or a new model must be written.

The existing smoke is now explicitly **bounded**: a 1,500-second runner timeout,
a 45-minute enclosing job limit, no retry, and a mandatory successful
`colab --auth=adc usage` preflight *before* any GPU inference. Receipts retain
runner progress and sanitized tail, and add a conservative failure class
(`COLAB_KERNEL_CONNECTION_LOST`, `COLAB_EXECUTION_TIMEOUT`,
`COLAB_USAGE_PREFLIGHT_FAILED`, etc.). This categorization is observational
and does not prove root cause. Its pull-request checks only execute offline
static safety tests: the GPU `smoke` job remains guarded by
`github.event_name == 'workflow_dispatch'`, never by a PR event.

This source-level guard does not trigger a new GPU run, resolve previously
failed jobs, verify Oracle's loaded runtime, or deliver the final six-second
spoken IFTV leopard-cat outro. Existing ONE/Supervisor approval and original
IFTV #3 receipt/QA requirements remain unchanged.

### Governed automatic H3 smoke dispatch (source-only)

The fixed `media.colab.h3.smoke` executor-job route reuses the existing Ubuntu
Action Relay to dispatch only `oracle-colab-minimax-h3-smoke.yml` on `main`,
with no caller-supplied inputs. The provider fails closed on GitHub read errors
and suppresses another GPU dispatch whenever a workflow-dispatch run less than
24 hours old already exists. A workflow dispatch or successful Actions run is
only an intermediate acknowledgement: the job remains pending until the
separate media-generation receipt proves the requested output.
The provider therefore reports `ACK_ONLY` for a correlated workflow run and
never promotes that transport acknowledgement to terminal media success.
The convergence change also restores the relay's bounded dispatch function body
where the action registry already referenced it, keeping import and execution
behavior aligned with the allowlist contract.
The same source repair restores the pre-existing Realm deployment-fence
definitions referenced by the relay registry; it does not claim a deployment,
lease acquisition, service restart, or Oracle runtime readback.

This is source-level convergence only. It does not attest that Oracle has loaded
the provider, that ONE delivered the job, that a GPU run occurred, or that the
final H3 media was accepted. Those require independent runtime deployment,
executor acknowledgement, and media receipt evidence.

## 2026-11-11 — #1682 protected-main Version Convergence source-event contract

Existing PR #2269 owns the separate pre-resume stale-work safety gate; do not duplicate its `branch_resume_guard.py` or `ControllerService` integration. Draft PR #2271 adds a **source event only** after trusted protected-main push: `.github/workflows/version-convergence-signal-contract.yml` uses the existing GitHub Actions transport to record exact main/previous SHA, changed paths, affected source domains and deterministic event ID in a 30-day JSON artifact. `scripts/version_convergence_signal.py` validates event/ack schema and makes statuses `NOTIFIED`, `SOURCE_CONVERGED`, `RUNTIME_DEPLOYED`, `TASK_RESUMED`, and `BLOCKED` distinct. The unit tests reject forged event IDs, dirty-worktree-reset claims and notifications masquerading as actual deployed runtime. It does NOT connect ONE fanout or authenticate ack issuers. No Executor received an event by virtue of a CI artifact, no scheduler/daemon added, and no runtime deployment is claimed.

The existing ONE Supervisor/Runner Window is the intended trusted delivery path. Subsequent owner-governed integration must verify protected-main lineage, authenticate online/offline executor identity, correlate per-executor acknowledgement with independent source and deployed runtime SHAs, and reuse #2269's stale-write gate. Current execution state: **CONTRACT_ONLY / NO_LIVE_FANOUT**. Full design/acceptance boundary: `docs/VERSION_CONVERGENCE_SIGNAL.md`. Issue: #1682.

## Action Relay handler recovery — 2026-11-12 (source-only, not deployed)

The current `agentmanager/main` Action Relay module had a broken action dispatch registration: `_github_actions_dispatch` plus six Realm Fabric deployment handlers were referenced but not defined, and `_verify_continuation_capsule_owner` used `pwd` without importing it. This caused CI import failure `NameError: name '_github_actions_dispatch' is not defined`, including the Studio old-root migration carrier #2257. The existing implementations and shared state/lock helpers were recovered from the separately maintained `core/integration` source into the focused repair candidate PR #2275; `pwd` was restored. This is not a new arbitrary CLI or deployment path. Workflow dispatch remains scoped to the upstream allowlist and source-CAS verification; Realm Fabric lease/release functions remain typed and bounded.

**Reality boundary:** A source repair/CI pass is not a deployed Action Relay binary, a live Oracle approval, or evidence of any Studio Nginx root cutover. Do not promote the separate PR #2257 root change before the actual effective-vhost audit, staged immutable Studio release and rollback. Canonical accepted Studio public host source is `studio-web`; its route-parity source protections merged at Studio PR #151 / commit `4420214d`.

## Studio real Nginx audit remediation — 2026-11-12 (read-only diagnostic)

The legacy `.github/workflows/oracle-diagnose-studio-webserver.yml` previously bound its push trigger to `core/integration` and printed raw Nginx configuration and unrelated system privilege data. The replacement in this branch reuses **that same workflow** with `contents: read`, a hosted-runner pull-request redaction test, and an Oracle self-hosted **read-only** diagnostic job only after authorized merge to `main` or manual dispatch. It cannot modify the live host or write directly to protected main. Raw `nginx -T` output and stderr are captured only in memory and must never enter GitHub logs, artifacts or issue comments. The allowlisted JSON receipt exposes only matching Studio server block root classifications, routing/fallback types, safe status/MIME outcomes, a public non-secret canary equality bit and bounded known-file reference census. An unavailable or invalid Nginx configuration must fail closed.

**Not a production cutover.** Live virtual host identity, old-root writers, complete route parity, exact source SHA, protected API continuity and reversible release promotion are still unresolved until a real Oracle audit Receipt is returned and reviewed. Keep AgentOS PR #2257 Draft before the effective Nginx host switch. Existing ZeusWriter writing/n8n workflow remains out of scope.

### Studio Nginx read-permission reality — 2026-11-12 Oracle readback

The first protected-main execution of the existing, sanitized `Diagnose Studio Web Server` workflow (run `43183463667`) reached the Oracle self-hosted runner. `nginx -T` returned a non-zero status under the runner identity; the audit artifact reported `nginx.available=false`, `reason=read_denied_or_invalid`. The public-origin `/.well-known/studio-root-authority.txt` returned HTTP 200 but did **not** match `studio-web-production-root/v1`; all checked product URLs returned 200 but were not yet content-identity verified. This does not establish a new Studio root.

The source remediation retains the same read-only workflow and reads only the fixed, readable `/etc/nginx/sites-enabled/studio.milkcat.org` vhost as a **provisional** fallback when `nginx -T` is inaccessible; it never mislabels that on-disk file as effective configuration. It validates the symlink target against allowlisted paths and emits only root categories and allowlisted directives. Read-only local origin checks now compare the **actual body** of the non-secret Studio root canary plus product-specific World/WoW/Layout Lab markers, not HTTP 200. No sudo escalation, raw config export, production mutation, or route switch is authorized by these probes. PR #2257 remains gated pending the effective-config audit, all active old-root writers, cutover and rollback Receipt.

## Deployment Capability extraction — source contract only (2026-11-12)

Core #165 / #1672 / #175 now have a focused source-only proposal for the reusable `agentos.deployment-capability/v1` contract at `agent_core/deployment_capability.py`, `governance/deployment-capabilities.json`, `tests/test_deployment_capability.py`, and `docs/GOVERNED_DEPLOYMENT_CAPABILITY.md`. The existing governed execution workflow runs its contract tests. The API is a deterministic, non-executing lifecycle gate over existing product release carriers, not another Runner Window, dispatcher, privileged deployer or runtime permission. All resulting gate receipts state `execution_performed=false`; source-only Studio targets cannot qualify for production promotion until live authority and all writers are accepted.

This is **not installed/activated as a ONE runtime deploy capability**, and not evidence of an Oracle Nginx cutover. PR #2257 remains Draft with actual production website root and legacy writers still requiring migration; any product-specific rollout remains owned by its existing adapter with exclusive lease, exact SHA, independent receipt and rollback.

## AgentOS and Studio deployment capability boundary — 2026-11-12, source only

The reusable Core `agentos.deployment-capability/v1` inventory now models `agentos.public-console` (AgentOS Python `agentos-control-plane.service` and `agentos.milkcat.org`), `agentos.shared-auth-dashboard` (existing shared Next Dashboard OAuth blue/green), `studio.public-site` (`studio-web` Astro served on `studio.milkcat.org`) and Studio-hosted `studio.layout-lab` as separate registered targets. This is **not** a single all-sites release or permission for one product to deploy another. Both public sites require healthy shared OAuth/API dependencies; the existing immutable AgentOS login release currently invokes a shared Dashboard blue/green deployment in its own lane and therefore must preserve separate receipts and rollback states. AgentOS Console login/Realm/session acceptance is distinct from Studio static route, Nginx root and generated Persona acceptance. See `docs/GOVERNED_DEPLOYMENT_CAPABILITY.md`.

The new registrations remain `migration_state=source_only`: the pure gate always emits `execution_performed=false` and is not yet connected as a runtime ONE deployment action. Existing AgentOS source authority `agentmanager/main` and existing Studio source authority `studio-web/main` must not be conflated. Studio root migration PR #2257 remains DRAFT because the Oracle on-disk TLS 443 vhost was still pointing to legacy ZeusWriter, effective Nginx readback is incomplete, and active old-root writers remain unclassified. These facts must not be inferred to describe the independent AgentOS Console vhost.

## ONE Deployment Capability inspection integration — 2026-11-12 (source-only)

Core's source-only deployment lifecycle policy (merged PR #2279/#2280) is now being connected to the existing ONE `agentos.executor.job` Action Relay interface for **read-only observation only**, via `agentos_node/deployment_inspect_provider.py` and two allowlisted exact job types: `deployment.agentos.inspect` and `deployment.studio.inspect`. The first checks the AgentOS Console systemd service and fixed localhost-bound public HTTPS origin; the second inspects only the known on-disk Studio Nginx site-file identity and fixed localhost HTTPS canary. They return sanitized classifications, never raw config, content, secrets or caller-controlled shell. Both intentionally fail closed without definitive release identity/effective Nginx/independent parity proof, so availability is not reported as a successful deploy.

This is a **proposed source integration**, not a deployed ONE runtime. Until approved merge plus the existing Action Relay runtime update and an independent real ONE receipt, do not describe these new job types as remotely routable or live. No new deployment scheduler, process, SSH, Nginx mutation or cross-website promotion authority is introduced. Existing Studio PR #2257 remains Draft and all legacy-writer/recovery gates remain binding.

## ONE deployment inspection runtime rollout — 2026-11-12 (pending protected-main promotion)

PR #2281 merged `agentmanager/main` as `88c1bc3679af062e1c4794adb01e367207e385b4` and registered two fixed read-only executor jobs `deployment.agentos.inspect` and `deployment.studio.inspect`. **Actual** Control Inbox #50 requests `deploy-inspect-agentos-20261112094859` and `deploy-inspect-studio-20261112094859` both returned `one_dispatch_http_400` (https://github.com/alston-personal/agentmanager/issues/50#issuecomment-6820301661 and #issuecomment-6820304318). The cause may be the old installed provider registry or an upstream ONE allowlist; a 400 is not sufficient to distinguish these. No job receipt was produced and no release was performed.

The pre-existing protected-main workflow `.github/workflows/main-action-runtime-migration-20261007.yml` used the governed `agentos.runtime/repair` Runner Window with OIDC and exact SHA receipts but was triggered **only** when the workflow YAML itself changed. This candidate expands that same existing carrier's push path filter to the exact ONE job type/provider registry/adapter files, adds a hosted, unprivileged contract preflight and shares the existing Oracle Action Runtime rollout concurrency key. It does not create another deployer, direct SSH fallback, unapproved shell interface or public-site deployment. The existing repair adapter must still validate and return `action_relay_install=PASS` and `agentos_source_commit=<exact new SHA>` or the workflow fails closed. Do not infer deployment or repair success from merging this source change; verify actual Runner Window run, exact receipt and repeat ONE read-only requests, and distinguish controller allowlist failures from node runtime code rollout.

**Studio Nginx cutover #2257 remains blocked.** This Runtime Repair updates Action Relay only; it does not grant Studio publisher/active-writer migration authority, rewrite the Nginx vhost, or change AgentOS Console/Studio front-end release generations.

## Runtime Repair Gateway and OIDC authority — 2026-11-12, candidate only

The protected-main Action Relay rollout [run #43195829487](https://github.com/alston-personal/agentmanager/actions/runs/43195829487) did execute after PR #2282 merged at `85ed7e9d8a7aafa895d438e5b61cb26992c07d2b`. Its hosted preflight passed, but the authorized Runner Window GET `/v1/dispatch` returned **HTTP 401** at `Confirm runtime repair catalog`; the mutation job never ran and there is **NO Runtime Repair Receipt**. Source inspection identified a two-sided permission boundary: Realm Scheduler's OIDC accepted canonical `core/integration`, one health main carrier and one Vision Studio main carrier, but not `main-action-runtime-migration-20261007.yml@refs/heads/main`. The public Dashboard gateway also allowed only a Rain Exit special POST `/v1/dispatch`, not the bounded `agentos.runtime/repair` mutation or its own receipt path; fixing the OIDC side alone would leave an HTTP 404.

This candidate reuses existing `oracle-deploy-realm-gateway.yml` and **does not create another deployment service**. Only the exact signed `main` push workflow identity may obtain the new OIDC authority, and it is constrained to the exact `agentos.runner-window-dispatch/v1` body `capability=agentos.runtime`, `operation=repair`, empty payload, and exact signed source SHA. Its request-status access is scoped to `agentos.transport.repair-<timestamp>-<token>` and all generic scheduler/controller endpoints remain denied. The Gateway performs request-shape checks, while upstream Realm must cryptographically verify OIDC and exact SHA; a dummy Bearer is NOT authorization. Tests assert rejected generic actions and wrong workflow, event, payload, repo/ref or SHA. The existing Realm Gateway source-pinned Blue/Green + Core runtime restart and rollback must provide the actual release Receipt.

**Not deployed yet:** This source PR cannot be treated as live Gateway permission or active Action Relay code. When accepted, deploy/verify the Gateway first via its existing lane and only then rerun the existing main Runtime Repair through its own governed exact-SHA carrier. After that, repeat ONE read-only `deployment.agentos.inspect` and `deployment.studio.inspect` and record real receipts. Do not use it to switch Studio Nginx root, to unblock Draft #2257, or to weaken the backup safe channel.

## ONE Runtime Repair post-Gateway continuation — 2026-11-12

Actual source acceptance: read-only ONE `deployment.agentos.inspect` and `deployment.studio.inspect` commands both returned `one_dispatch_http_400` on Control Inbox #50 (no deployment job result). The first protected-main Runtime Repair attempt, GitHub run `43195829487`, passed preflight but received HTTP 401 at the authenticated Runner Window GET catalogue, therefore **did not install** the new Action Relay. Gateway/OIDC narrow-scope fix PR #2283 subsequently merged at `dd141cc84b8a9299665aa9515c94af946a6e031c` and **Oracle Realm Gateway run `43197127808` succeeded**, with exact source SHA `dd141cc84b8a9299665aa9515c94af946a6e031c`, `realm_gateway_dashboard_bg=PASS`, `realm_core_runtime_cutover=PASS`, `realm_gateway_dispatch_public=PASS` and `realm_gateway_deploy=PASS`.

This continuation uses ONLY the existing protected-main `Main Action Runtime Migration 20261007` OIDC Runner Window Runtime Repair carrier, with preflight verifying the narrowed Realm Scheduler OIDC claims and fixed executor job contracts. It does **not** alter AgentOS Console or Studio public-site release generations or cut over Studio's ZeusWriter Nginx root. Workflow success must have a separately returned Runtime Repair receipt at its **new exact merge SHA** with `action_relay_install=PASS`; do not treat a successful Gateway deploy as an Action Relay update. After Runtime acceptance, retry two independent read-only ONE inspect jobs; HTTP 400 may remain an upstream allowlist issue and must be reported distinctly. Any failure is a fail-closed blocker; no shell or second deployment lane.

## Runtime Repair repeated 401 after live Gateway acceptance — 2026-11-12

The read-only deployment inspection jobs remain unaccepted by ONE (Control Inbox #50 `one_dispatch_http_400`). The Gateway/OIDC scope fix was **actually deployed** in Realm Gateway run `43197127808` at `dd141cc84b8a9299665aa9515c94af946a6e031c`, with blue/green Dashboard and Realm Core runtime restart PASS. Nonetheless the old Runtime Repair run `43195829487` failed at GET Runner Window catalogue with HTTP 401 even on retry attempt 2, and the existing follow-up main PR #2284 source `6792fab845f2acc28984dba696276b6ff66126e4` also ran the existing workflow as `43197783438` and returned HTTP 401. Do NOT claim the Action Relay was installed.

This focused read-only diagnostic extends the **same original** `main-action-runtime-migration-20261007.yml` failure path to log only the HTTP code, whether the response carries the fixed Gateway marker, a fixed allowlisted OIDC/scheduler rejection category and Boolean matches of signed workflow identity fields against the protected-main source. It deliberately never prints the token/JWT, raw HTTP body, headers, unrecognized error values, environment variables or private Realm data. Any non-200 remains a hard failure: it cannot dispatch, update Runtime, or weaken OIDC/Runner Window authentication. Use the resulting GitHub Actions run as the next independent evidence for rejecting the specific issuer/ref/claims/JWKS/current-live-version hypothesis before modifying authority again. Preserve the original #165 governance and #2257 Studio source-only cutover block.

## Realm 8780 exact-source diagnosis — 2026-11-12 (read-only)

After Oracle Realm Gateway #2283 merged, the live Gateway [run 43197127808](https://github.com/alston-personal/agentmanager/actions/runs/43197127808) returned `realm_core_runtime_source_commit=dd141cc8`, Blue/Green PASS, port 8780 restart PASS and dispatch route PASS. Nevertheless existing main Runtime Repair [run 43197783438](https://github.com/alston-personal/agentmanager/actions/runs/43197783438) still received authenticated catalog HTTP 401. An independent sanitized diagnostic from already-merged #2285 [run 43198595631](https://github.com/alston-personal/agentmanager/actions/runs/43198595631) showed six JWT claim matches for repository/ref/workflow/event/SHA/audience, but Realm replied `OIDC_REF_NOT_AUTHORIZED`. Therefore the active Realm authorization generation or process import identity must be compared to the accepted source before changing privileges. Do not broaden ref permissions based on a 401.

The existing `oracle-attest-realm-fabric-process.yml` workflow was historically unsafe for this task: it printed raw unit/launcher, process arguments/environment, NODE MAP and request contents to a public CI log. The focused change reuses and hardens that **same** workflow with an unprivileged PR test and an Oracle read-only report. It observes only the fixed `agentos-realm-fabric.service` MainPID/ActiveState and `/v1/health` schema, compares candidate Python module file digests against checked-out exact source and labels them *advisory*. It emits no user paths, raw config, JWT, environment, credentials or PID. A matching file SHA cannot prove the Python interpreter already loaded those bytes, so the JSON explicitly states `loaded_module_in_memory_verified=false` and `release_accepted=false`. Do not treat this as a runtime deployment or a replacement for a real authorized ONE inspect Receipt. The Goal is to distinguish old process source / wrong unit ownership from a separate authorization implementation bug without introducing a second deployment lane.

Studio public Nginx root #2257 stays a separate fail-closed migration.

### Non-owner Oracle Runner observed 8780 healthy but not systemd unit — 2026-11-12

The first sanitized Oracle readback [run 43199620780](https://github.com/alston-personal/agentmanager/actions/runs/43199620780) reached the existing 8780 HTTP health endpoint and verified `agentos.one-health/v0.1`, but the GitHub Oracle Runner's `systemctl --user show agentos-realm-fabric.service` returned `unit_status=unavailable` and no MainPID. Its first `process_candidate_matches_checkout=true` compared a generic checkout file, not an attributable live process: **do not claim it proved the loaded version**. The task failed closed while retaining the sanitized JSON artifact #13934013033. The hypothesis now is a **Runner user-manager identity mismatch or unreadable service namespace**, not proof that ONE itself is down.

The existing read-only attestation is revised to distinguish canonical checkout file presence from a specifically identified fixed `agent_core.realm_cli serve ... 8780` process, using only bounded public `/proc` argv inspection. It reports booleans for process visibility and Ubuntu-user ownership without exposing PID/argv/environment/path. Hash checks of process-derived PYTHONPATH/CWD remain advisory; `loaded_module_in_memory_verified=false` and `release_accepted=false` must remain even if hashes match. No sudo, shell bridge, new deployment workflow or authorization expansion is allowed. The actual OIDC 401 remains open until the effective service owner can attest the runtime code.

### 2026-11-12 Oracle 8780 read-only evidence: likely different service user

Original sanctioned Realm attestation workflow [run #43199620780](https://github.com/alston-personal/agentmanager/actions/runs/43199620780) returned `health_schema_valid=true`, `unit_status=unavailable`, `unit_pid_present=false` for the Oracle runner's **own** `systemctl --user` bus. The current canonical checkout's candidate `realm_server.py` file hash matched the workflow source, but this is not process-source proof. The service is healthy while this user-scoped unit query is unavailable; never infer that the active owner is the runner or that OIDC is misconfigured. The prior main Runtime Repair run `43198595631` continued to reject a correctly shaped/signed identity with `OIDC_REF_NOT_AUTHORIZED`.

Continue **existing PR #2288** and its previously registered `oracle-inspect-realm-fabric-endpoint.yml` audit only. A supplementary bounded read-only /proc scan may detect exact `agent_core.realm_cli serve` candidate process and classify its **owner by an allowlisted category** (`ubuntu` / `agentos-node` / `other` / `multiple`), without printing PID, argv, environment, secret, arbitrary path or user properties. These candidates are not conclusively tied to port 8780 and cannot prove an in-memory module or release; report `candidate_owns_8780_proved=false`. Source and final runtime permissions must remain scoped to the original signed main Runtime Repair workflow, not a generalized main/shell grant. Do not add a direct-Oracle job to `main-action-runtime-migration-20261007.yml`: it is prohibited by the existing Main Runner Window Guard.

## Effective Realm workdir vs checkout source — 2026-11-12, read-only continuation

Actual approved main-only read-only `Oracle Inspect Realm Fabric Endpoint` run [43201994715](https://github.com/alston-personal/agentmanager/actions/runs/43201994715) returned sanitized artifact `realm-effective-runtime-readonly` #13934839155. It reached Oracle; the script reported `service.active=true`, `pid_present=true`, `execstart_realm_module=true`, `working_directory_class=other`, `process_cwd_class=unknown`, one `ubuntu` Realm CLI *candidate* process (port ownership NOT proven), and `classification=REALM_EFFECTIVE_UNIT_UNKNOWN`. The canonical `/home/ubuntu/agentmanager` checkout's `realm_server.py` has the narrow main-runtime-repair OIDC symbol, but the fixed older Realm immutable-release pointer's `realm_server.py` does not; their SHA256 hashes differ. `current_immutable_release_commit` and provenance commit were unavailable. This is evidence of **multiple different code generations**, NOT proof that the process has loaded the old module.

The existing (already approved) sanitized `oracle-inspect-realm-fabric-endpoint.yml` is reused to read **only** a fixed `agent_core/realm_server.py` under an allowlisted resolved systemd WorkingDirectory or candidate process CWD. The new projection returns only code-file digest, narrow OIDC-symbol presence, approved-root/readability bits and a sanitized class. It does not emit the actual runtime path, raw service config, command, credentials or journal, does not modify runtime, and cannot prove the in-memory module. A positive known OLD workdir file classifies `REALM_EFFECTIVE_SOURCE_OIDC_ABSENT` and still fails closed. Do not retry or expand OIDC authority until actual effective source and immutable release owner are identified. Studio root transition #2257 remains Draft.

## Realm Fabric installer version proof before authorized repair — 2026-11-12 (source only)

Actual sanitized Oracle [effective-source audit run 43202680976](https://github.com/alston-personal/agentmanager/actions/runs/43202680976) returned `REALM_EFFECTIVE_SOURCE_OIDC_ABSENT`: the **configured active** systemd WorkingDirectory contains an existing readable `agent_core/realm_server.py` with SHA256 `9b7d61a9b78a9d177f411760cae34388fa6a8e6d7e35ebd82061f4e9cdb5b21f` but lacks the exact protected-main Runtime Repair OIDC carrier. The checked-out canonical file `47414a3774d44783f957da6befc0f3d47a3931522cb54602367fe90b9bf67f48` has the correct carrier. The legacy Realm immutable pointer `3cf563f0...` also lacks it. This explains the continuing `OIDC_REF_NOT_AUTHORIZED` hypothesis at a concrete effective-unit source level, although imported in-memory Python identity remains independently unproven.

Before executing any existing `Deploy Realm Fabric Core` release, the live Action Relay itself must prove that its installed installer implements `realm_fabric_effective_unit_fence_v1` (including strictly recognized `runtime-generation.conf` quarantine). Existing `agentos.realm-fabric.deployment_status` is now prepared to return fixed `installer_revision=realm-fabric-effective-unit-fence/v1`, independent of external caller parameters or mutable deployment-state fields. Historical Action Relay generations lack this revision. A source merge does **not** mean that the ubuntu Action Relay runtime has been refreshed: only an actual installed-provider receipt bearing the fixed revision may pass the next deployment preflight. Preserve the existing deployment lease, generation CAS and independent rollback; do not perform a blind service restart, widen OIDC trust, or bypass the guarded Runner Window channel. No Studio root cutover (PR #2257 remains DRAFT) is authorized by this change.


## 2026-11-12 — #1682 Realm deployment strict installed-Relay revision preflight (PR #2293 DRAFT; source only)

Live Oracle read-only Realm audit [run 43202680976](https://github.com/alston-personal/agentmanager/actions/runs/43202680976) identified effective 8780 Realm source missing the protected-main Runtime Repair OIDC carrier, despite that carrier existing in canonical main source. The six expected workflow identity checks matched but authenticated Runner Window catalog GET still returned `OIDC_REF_NOT_AUTHORIZED`. This is live source-generation drift, not proof of which Python module bytes are imported in memory.

[PR #2292](https://github.com/alston-personal/agentmanager/pull/2292) merged a fixed `installer_revision=realm-fabric-effective-unit-fence/v1` into the **source** of the existing `agentos.realm-fabric.deployment_status` Action Relay capability. That merge does not prove the installed Oracle Relay has been updated.

The original `.github/workflows/deploy-realm-fabric-core.yml` previously treated any successful deployment-status receipt as sufficient proof of runtime version and might implicitly bootstrap the Relay before installing Realm. This scoped Draft PR #2293 closes that **exact acceptance gap** without adding a deployment lane: it requires a real installed Relay receipt with the exact fixed revision, checks `GITHUB_SHA` equals checked-out HEAD and that the workflow runs on main branch, removes moving `git reset --hard origin/main`, and refuses any implicit bootstrap/replacement of the old Action Relay within the Realm deployment workflow. A missing/old live revision fails closed **before** Realm installation. Full unredacted relay receipts are not printed. Existing focused regression tests verify these source guards.

**Status:** SOURCE ONLY / DRAFT; no protected-main merge, no Oracle Relay refresh, no Realm Fabric mutation, no OIDC positive/negative live acceptance, no IR CAS, and no Paw/Claw autonomous-completion receipt. Existing Action Relay maintenance owner must independently update/attest the Relay via its authorized lifecycle if its installed status lacks the revision. Only then may the established exact-SHA immutable Realm release proceed under existing deployment lease, rollback and independent effective-source/OIDC readback. Do not promote based only on PR checks or this documentation.


## 2026-11-13 — #1682 targeted Control Inbox no-redispatch migration (source candidate)

Comparing canonical `main` against the 27 unique `core/integration` commits revealed one material, still-missing protection: the existing `agent_core/control_inbox_bridge.py` had dispatched ONE tasks without persisting their actual returned `task_id` until **after** synchronous receipt polling. If a transient ONE GET-receipt HTTP 5xx occurred immediately after a successful dispatch, the bridge could emit a terminal error and lose the durable lookup handle. This is not proof of an observed duplicate dispatch; it is a source-level at-most-once recovery defect.

The scoped #1682 candidate restores persistence of the returned task identity **immediately after dispatch**, before any GET-receipt attempt; on `one_receipt_http_5xx`, retain the already-queued state and rely only on the existing read-only `_flush_pending` polling path. It adds an explicit restart/5xx regression test asserting a single dispatch and a recovered terminal receipt. No new dispatcher, new privileged actions, Retry-POST, public scope expansion, or Oracle deployment is included.

This is a **separate candidate** until reviewed, merged, tested and verified in the effective runtime. It must not be mistaken for a completion of Realm Fabric OIDC repair or #470 autonomous A→B receipts. The previous PR #2293 source-side deploy guard was merged at `472c4f33c7cac5bb730360447136a7883d7395a3`; post-merge push/deployment run status cannot be inferred using a PR-only GitHub workflow search.

### 2026-11-11 — #426 Galaxy Monitor: bounded Gateway migration carrier (protected-main candidate)

The protected `main` Dashboard Gateway currently denies generic `POST /dashboard/api/agentos/v1/dispatch`; only the approved Rain Exit production intent has an exact authorization exception. Oracle Galaxy Monitor migrations launched from the existing `core/integration` workflow were confirmed to reach the authenticated Runner Window catalog but receive Gateway `404 route not allowlisted` on submission (for example [run 42991637072](https://github.com/alston-personal/agentmanager/actions/runs/42991637072)). This reflects cross-branch Gateway publication differences, not evidence that the Monitor data parser or public Threads permissions are broken.

Candidate PR #2258 permits only the fixed `social.monitor` / `runtime.migrate` intent with empty `payload`, exact 40-hex immutable `source_commit` and Bearer header, plus a matching narrowly typed migration request status GET route. Generic POST dispatch remains denied; the upstream ONE remains responsible for signed GitHub OIDC validation, registered action and scheduler authority. The existing Rain Exit allowlist remains unchanged. The existing protected-main Gateway release workflow deploys this route when authorized; PR CI alone is not a production deployment. Reusing the existing Galaxy migration workflow and immutable release is mandatory, with sanitized post-deploy Receipt and real `learning.jsonl` readback required before closing #426. This candidate neither expands arbitrary shell access nor approves new social writes.


## 2026-11-14 — #1682 Galaxy Monitor exact-main OIDC migration candidate (PR #2295; source-only)

ONE's generic Scheduler GitHub identity remains bound to `core/integration`, while Galaxy migration currently has a scoped Gateway route on `main`. To move this specific consumer without expanding general privileges, add a signed `main` workflow identity restricted to the existing `oracle-install-galaxy-threads-experiment-monitor.yml` and manual `workflow_dispatch` event. The allowed routes are GET Runner Window catalog, POST an exact `social.monitor/runtime.migrate` intent with empty payload and source SHA equal to the signed workflow SHA, and GET only the matching Galaxy migration request receipt. All general Scheduler/controller endpoints remain denied for this identity. The existing Galaxy workflow's triggers and integration rollback path remain unchanged; no new deployment trigger, social write or background job is added. Runtime acceptance requires a protected-main merge, effective Oracle loaded-source readback, a live signed main-workflow migration receipt, and a separate real eligible `learning.jsonl` row. This source-only change is not itself a successful migration or evidence of full branch retirement.

Governance follow-up: the legacy Galaxy Workflow remains byte-identical to protected main; this avoids introducing a second deployment owner or explicit main-ref mutation. The PR's employment-scope declaration is recorded in its standalone `IP-Scope:` field for the existing Core provenance guard.


### 2026-11-14 — #1682 /v1/resolve Core deploy preflight regression repair

The canonical Realm Fabric deploy preflight failed before mutation because the authenticated POST `/v1/resolve` route returned HTTP 404 after validating the enrolled node token and constructing `bootstrap_snapshot`. The handler omitted its existing `resolve_continuation(project, node_context=...)` call and success response/return, so execution fell through to unknown-route handling. The minimal repair restores project validation, the existing canonical resolution facade, `agentos.resolve/v1` response, and immediate return after successful Node authentication. It neither removes authentication nor widens GitHub Scheduler OIDC authority. Existing `tests.test_realm_resolve_endpoint` validates authorized 200, anonymous 401 and incorrect node token 401. This is a source and CI candidate only until protected main acceptance, Oracle deployment Receipt, and effective process/module readback prove adoption.


### 2026-11-14 — #1682 original Action Relay repair carrier conflict cleanup (source candidate)

A readback of canonical `scripts/repair_antigravity_relay_user.sh` revealed unresolved Git merge-conflict markers and missing initialization of `SOURCE_REF`, `EXPECTED_SOURCE_COMMIT`, `ACTION_RUNTIME`, `DATA_ROOT`, `TMPDIR` and other required variables. The recovery script could not be trusted. Repair the existing script by restoring the guarded input/preflight and temporary-file cleanup section from the surviving integration version, while retaining the protected-main Realm authority separation: transport repair does not install or restart Realm Fabric. Preserve exact SHA/ref checks, fail-closed input validation and release evidence; add syntax, unresolved-conflict and authority-separation regression tests to existing main Action Runtime migration **PR-only** validation. The main push trigger remains unchanged, so merging this source fix cannot itself dispatch runtime repair. Installed Relay revision and effective Realm 8780 identity require separate attestation.


### 2026-11-14 — #1682 Bootstrap Control transport repair source authority correction (source-only)

The existing `agentos.transport.repair` action in `agentos_node/bootstrap_control.py` forced `AGENTOS_REF=core/integration` whenever an exact `source_commit` was supplied, even though protected-main Action Relay source has the required `realm-fabric-effective-unit-fence/v1` installer revision and integration lacks it. This could invalidate main-SHA repairs or reinstall obsolete Relay capabilities. The bounded correction pins the pre-existing recovery action to `AGENTOS_REF=main` for both exact and unpinned requests while keeping the already-governed exact commit ancestry verification, spool preparation, timeouts and the repair script's Realm Fabric no-mutation fence. Existing integration workflow remains available solely as an explicit legacy recovery route, not as the source authority for protected-main transport repair. This source change does not deploy Relay or attest the effective Oracle revision; post-merge source SHA and installed Relay provenance must be independently verified before Realm Fabric is retried.


### 2026-11-14 — #1682 existing manual Safe Chronos recovery exact-source fence

The emergency-only `oracle-bootstrap-action-relay-via-chronos-safe.yml` already uses a one-time Chronos transport bridge and temporary restoration, but the nested recovery command fetched the floating `origin/main` script and installed a moving `main` Action Relay. The script is a separately governed manual-only route, not a normal deployment owner. Its candidate hardening requires a 40-hex `GITHUB_SHA` checked out on `main`, passes the pinned commit into the one-time bridge, checks that exact commit is an ancestor of `origin/main`, extracts the exact commit's original repair script, invokes it with `AGENTOS_REF=main` and `AGENTOS_SOURCE_COMMIT`, and matches the resulting `action_relay_source_commit` in the original ubuntu repair receipt. It neither runs on push nor broadens the control-plane identity. No manual operation is authorized by a source-only PR; installed Relay revision and effective Realm listener still require separate live acceptance and rollback checks.


### 2026-11-14 — emergency Relay receipt mutation semantics

The manual Safe Chronos bootstrap materially changes the Action Relay transport and Antigravity Relay services; it must never claim the whole production environment was untouched. The receipt marker is `action_relay_transport_mutation=EXECUTED`, while only the website is covered by `production_website_mutation=NONE` and `site_sync_build=SKIPPED`. Installed Relay capability and source still require actual Oracle receipt verification before Realm Fabric is authorized.


### 2026-11-14 — #1682 fail-closed Experience predecessor probe before Relay mutation

The existing canonical `scripts/repair_antigravity_relay_user.sh` combined Action Relay replacement with a digest-fenced ONE Experience convergence, but checked the hard-coded `ONE_EXPERIENCE_EXPECTED_PREDECESSOR` only **after** the Relay worktree/service could be modified. If the accepted Experience set had evolved independently, the repair could fail late and leave an already-mutated Relay. The bounded source correction first reads the exact pinned seed from the governed Git commit, compares its canonical digest to the existing accepted record (must equal either the expected predecessor or the already-converged seed), and fails before touching the Relay worktree, systemd unit or listener on any missing, symlink, malformed or unexpected predecessor. This does **not** provide comprehensive transactional rollback of the Action Relay installer, which remains a separate acceptance requirement before invoking emergency Safe Chronos. No automatic production invocation occurs from this source PR.


### 2026-11-14 — #1682 Action Relay installer rollback candidate (source-only)

After #2306 merged on protected main (merge `8bb401b5be25e261d4f7aa3d9e4842d0dd3a2027`), a separate candidate modifies the **existing** `scripts/install_action_relay_user.sh` rather than creating another deployment lane. Before runtime mutation it snapshots the prior worktree HEAD, user-unit bytes, capability marker and service active/enabled state. On nonzero exit its EXIT trap attempts rollback of all three and restoration of prior service state, failing closed on dirty or symlinked state. It also corrects the undefined `LEGACY_BACKUP` failure-path variable. Rollback failure preserves the forensic snapshot and prints `ROLLBACK_FAILED` instead of claiming recovery.

**Not a completed production rollback gate:** source-only tests do not demonstrate forced failures at each mutation stage, SIGKILL/power-loss recovery, concurrent update serialization, or an independent rescue channel. No Safe Chronos invocation, Oracle install, service restart, installed-version readback or effective 8780 acceptance was conducted in this change. The PR must remain DRAFT until failure-injection tests and independently verified alternate transport/rollback have been completed. Never infer Oracle runtime acceptance from source CI.


### 2026-11-14 — #2308 follow-up: durable fail-closed snapshot and isolated fault injection

The installer candidate now acquires a nonblocking flock beside the Action Relay runtime and uses a persistent .action-relay-install.pending snapshot, refusing a later update if an interrupted transaction remains. This prevents concurrent mutation and silent loss of post-SIGKILL/power-loss forensic state, **but does not automatically replay rollback after a process kill**. Tests in tests/test_action_relay_rollback_injection.py exercise the actual shell rollback function in isolated temporary paths with mocked git/systemctl: prior unit/marker/HEAD restoration and injected git reset failure retaining the snapshot. These are **not** service-level Oracle failure-injection receipts and must not be counted as live rollback acceptance. Before promotion, confirm the fixed persistence location is access controlled, validate cross-stage failures with the real installer in an isolated runner and prove rescue access.


### 2026-11-14 — #2308 recovery continuation and live-worktree mutation ordering

The existing Action Relay installer candidate now reads only fixed-format pending transaction metadata (never shell-sources it), validates snapshot ownership/mode and required backups, acquires the same exclusive update lock, and attempts rollback of old generation, unit and capability marker on the next installer invocation after interruption. Successful recovery deliberately exits with a distinct nonzero status so a **separate** governed install can revalidate the source; malformed or incomplete snapshots remain fail-closed for manual rescue. Crucially, the normal install was reordered so the old consumer drains and stops before the production worktree reset/add, preventing mutation of code while the old worker is live. A failed stop also blocks restoration rather than modifying code beneath a running process.

**Acceptance limitation:** the pending state currently stores no cryptographic hashes of the unit/marker backups; source contract checks and mocked-shell fault-injection tests are not equivalent to an end-to-end process-kill, power-loss, concurrent installation or real Oracle systemd acceptance test. The recovery code is a **DRAFT candidate**, not approved for production. No live Oracle installation/rollback was attempted.


### 2026-11-14 — #2308 snapshot checksum hardening

The interrupted-transaction candidate now records SHA-256 checksums for the prior systemd unit and capabilities marker alongside the immutable transaction snapshot. Recovery runs checksum verification before touching the old service or runtime, and refuses to restore absent or altered backups. This detects accidental corruption, not an attacker able to modify both snapshot and digest under the same OS identity. Independent Oracle trial, end-to-end process-kill/power-loss testing, prior rollback restoration, and alternate rescue access remain required before main merge/live use.


### 2026-11-14 — #2308 further rollback acceptance corrections

Review identified a rescue liveness dependency: the existing installer fetched the governed Git source **before** inspecting a prior pending rollback. The source fetch now occurs only on fresh installs under the same exclusive lock, before a new snapshot is created, so an interrupted rollback can proceed without GitHub/network availability. A rollback now independently reads back prior worktree HEAD, unit/capability byte equality, service active state and enablement before declaring `ROLLED_BACK` or deleting the pending snapshot. On failed readback/rollback it preserves the transaction snapshot, removes the advertised capability marker and returns distinct exit code `74`. Source/injection tests exercise generation mismatch, a still-running consumer and failed reset. A separate test executes the metadata `printf` to prevent a literal backslash-n from rendering the interrupted-state record unparseable (a real defect found during review).

**Boundary remains unchanged:** this code and CI are not a real installer end-to-end failure matrix or Oracle systemd acceptance. Source branch remains Draft; emergency Safe Chronos is not authorized by this work. Offline fallback does not establish independent SSH rescue availability; fault injection and readback must be evidenced separately.


### 2026-11-14 — #2308 recovery-path execution tests

Added `tests/test_action_relay_pending_recovery_integration.py` to run the **actual existing installer transaction/recovery shell section** in temporary, isolated paths with stubbed systemd and Git interfaces. Cases cover valid interrupted snapshot recovery (expected exit 73, no new GitHub fetch), corrupted snapshot fail-closed prior to service stop (exit 72), still-running consumer protection (exit 74) and failed source restore retaining pending evidence (exit 74). An additional fixture creates a **real local Git repository and detached Worktree** with old/new commits and verifies the recovery section resets the Worktree content to the prior commit, rather than only mocking `git reset`. Test harness adjusts the ubuntu ownership check **only in test-extracted text**, not in production source. This is more evidence than static checks but **is not a full end-to-end installer fault matrix**; still no actual Oracle systemd/SSH/Safe Chronos test. #2308 remains Draft until full isolated installer injection, independent rescue proof and authorized production readback.


### 2026-11-14 — #2308 mutation-stage failure matrix + SIGKILL recovery exercised (isolated only)

The existing `tests/test_action_relay_pending_recovery_integration.py` now injects a real SIGKILL after the actual Git worktree reset in the pending recovery path, confirms the transaction snapshot survives, then re-enters that existing recovery segment and reads back prior worktree contents, user unit and capability marker. Separate `tests/test_action_relay_installer_mutation_faults.py` executes original installer source fragments (snapshot, service stop, real local detached worktree reset, unit generation/systemctl operation and the EXIT rollback trap), with mock systemd and an isolated Git repository. Fault stages cover managed stop, worktree reset, new unit write, daemon-reload, service start, and simulated capability marker write. Each verifies return failure, restoration of old commit/file/unit/marker, and pending-snapshot cleanup when rollback succeeded. No live Oracle service was touched.

**Acceptance limit:** the source fragments are assembled in a harness; this does not exercise the entire canonical installer uninterrupted, production `sg agentos`, real systemd user bus, action imports, consumer process drain, actual publisher or OCI SSH rescue. The capability-marker stage uses simulated marker writing, not the actual publisher. These hosted source tests cannot be treated as production deployment or full transactional rollback acceptance. #2308 remains DRAFT and main remains unchanged; the next gate is complete installer isolated execution with real service/worker boundaries or independently verified Oracle staging and alternate rescue capability before promotion.


## 2026-11-14 — #2308 redacted Action Relay installed-generation readback (source-only; Oracle pending)

The existing Action Relay rollback PR now includes `scripts/attest_action_relay_readonly.py`: a fixed-path **read-only** check of the `agentos-action-relay.service` systemd ActiveState, unit WorkingDirectory and allowlisted version fields, the immutable Worktree HEAD/cleanliness, the capability marker source ref and commit, and a pending transaction marker. The output includes only booleans, a validated Git SHA and an allowlisted source-ref label; it does not output raw systemd unit, process environment, args, credentials or filesystem paths. A matching disk/unit/marker observation is explicitly **not** proof of loaded Python module identity, independent rescue access or production rollback. Missing/dirty evidence fails closed.

The existing `action-relay-rollback-contract.yml` runs isolated redaction/fail-closed tests in PR CI. A proposed direct Oracle self-hosted job was rejected by the pre-existing Main Runner Window Guard and removed; **no new direct Oracle runner entrypoint is allowed**. Any subsequent *actual* Oracle readback must go through the existing governed Runner Window/ONE capability path with authenticated authorization and a real read-only Receipt, and must not invoke the mutating Action Relay reconcile or Chronos bootstrap scripts. No Oracle readback or live Receipt is claimed.


## 2026-11-14 — #2308 canonical main marker publisher parity

Existing installer `scripts/install_action_relay_user.sh` already permits `main`, `core/integration` and the fixed Realm readiness source, but existing `agentos_node.runtime_converge_action_relay.capability_marker_payload()` rejected every source except `core/integration`. This could make a correctly started `main` Action Relay fail at the final capability publish step and then enter transactional rollback. In the existing #2308 PR, the publisher source-ref allowlist now exactly matches the installer while continuing to require a canonical lowercase 40-hex commit and keeping the existing bounded action lists unchanged. New `tests/test_action_relay_marker_provenance.py` covers main, legacy, fixed readiness ref, malformed SHA and unauthorized refs, executed by the existing rollback contract CI. This is a source-level compatibility correction, **not** evidence of an installed Oracle `main` Action Relay. The other `core/integration` consumers and reconcilers remain separately gated pending migration.

## 2026-11-14 — #2308 reconciler generation ownership fence

The legacy `agentos-action-relay-reconcile.timer` still fires every five minutes and its Python reconciler is **deliberately pinned** to `core/integration`; silently changing its source would alter live deployment authority before consumer acceptance. Existing draft PR #2308 now adds a **fail-closed preflight** before any fetch or installer call: a pending `.action-relay-install.pending` transaction stops reconciliation, as does a capability marker or effective systemd unit whose source ref is not the reconciler's pinned legacy ref. Corrupt/ambiguous markers and ambiguous effective unit source fields are rejected. Existing legitimate legacy reconciliation remains operational. This prevents a newly approved `main` generation from being automatically downgraded by a stale legacy timer **once the guarded reconciler has been deployed**; it is not proof of Oracle's currently installed timer code. Focused regression tests are attached to the existing Action Relay rollback CI, not a new runner or parallel installer. The migration of the timer's authoritative source to `main` remains a separate governed consumer cutover after ONE Receipt and rescue-lane acceptance.

## 2026-11-13 — #1682 bounded code-resume freshness Draft #2269, reconciled to current main

Existing [PR #2269](https://github.com/alston-personal/agentmanager/pull/2269) proposes a protected-main PR Git ancestry check plus trusted host-side Executor code-job claim/resume gating. Only `bounded-code-fix` work requires `MAINLINE_CURRENT` proof; read-only inspection remains separate. The intended bridge uses an operator-owned config and a source-pinned Git worktree rather than untrusted IR/job data. The queued Action Relay execution boundary must re-check freshness before running a code-writing provider, closing the check-to-use race. **This source is DRAFT; Oracle host mapping, live service reload and accepted receipts are not verified.**

A dangerous earlier draft had overwritten the canonical `main` Action Relay with an old snapshot that denied **active** Realm Fabric lease/status/install actions, and had omitted protected-main Runtime Repair OIDC and newer Executor providers. Draft repair commits `b6d1ba5333dbb1c94ea5fc0ee7777217fcd8a0c4`, `7c0cc75e5ec93584b1a46d206f447786647eb528`, and `e1621a604fff73d2f825f857a7fd331aa1c1ecb8` restore canonical-main source and preserve the exact Realm installed-revision fence, the OIDC carrier, deployment-inspection and Colab providers while layering the bounded freshness hooks. `tests/test_action_relay.py` was also restored from main to preserve the latest GitHub workflow correlation regression.

Do not merge #2269 solely on historical green CI: current-head tests, fresh merge-base, remaining scope, live Oracle maintenance authorization, and source/loaded-generation evidence require independent review. `main` currently includes merged #2293 Realm deployment fence and #2294 Control Inbox ONE task-id durability. These source merges **do not** prove effective Oracle Runtime generation, installed Relay revision, OIDC 401 resolution, IR CAS or Paw/Claw closure.

#2269 rebase note (2026-11-14): the newer protected-main reconciler preflight from merged #2308 supersedes the older #2269 after-fetch main-marker check. Preserve #2308 guard and its tests; do not restore the older reconcile implementation that might downgrade or alter fail-closed behavior.


## 2026-11-15 — #1682 Teams Commander immutable ownership regression: minimal repair candidate

On 2026-10-06, Oracle hosted audit run `37394284772` recorded all ten Core user services under immutable release `1387daab...`, including `teams-commander.service` (then in `activating` state). On 2026-11-15, successive read-only Oracle audits recorded the active Teams unit **and the actual process cwd** under the mutable `/home/ubuntu/agentmanager` checkout. The unit file's reported mtime was 2026-11-06 02:35:07 UTC and its current process started 2026-11-08 23:33:21 UTC; this narrows the window but does not identify a responsible actor.

The existing Core installer had deliberately stopped rendering Teams because the then-deployed immutable Core release (`f9d6c93...`) lacks `scripts/teams_bridge.py`, while current `main` contains that script. Consequently Core convergence could preserve the active mutable Teams service without adopting it into the new release. The existing release workflow also omitted Teams from the explicit live PID cwd verification loop; other service successes were not sufficient proof of Teams ownership.

Minimal fix [PR #2311](https://github.com/alston-personal/agentmanager/pull/2311) stays separate from unmerged lease-epoch PR #2310: when a candidate immutable release actually contains the Teams bridge, the *existing* installer renders the existing `teams-commander.service` with that release as WorkingDirectory and restarts it only if already active. Core convergence fails closed before installation if Teams is active but the bridge is absent, and must attest both the active Teams PID cwd and unit WorkingDirectory equal the exact accepted release. The existing Core release controller retains the previous-unit backup/restart rollback. This is a **source-side repair candidate**, not yet proof that Oracle Teams has been migrated. Do not restart the whole Core bundle or claim 10/10 restored without latest-head CI, controlled rollout and an observed Oracle receipt.


## 2026-11-15 — #1682 isolated Oracle Teams immutable cutover proposal

The source-only Teams regression fix [PR #2311](https://github.com/alston-personal/agentmanager/pull/2311) has been merged into protected `main` at `038f63481dc47351c0253cc73f059ac1a2623939`, but was **not** installed in Oracle. Its automatic generic `Deploy Distributed AgentOS Core` push workflow [run #43671888717](https://github.com/alston-personal/agentmanager/actions/runs/43671888717) attempted SSH against legacy `n8n.milkcat.org` and returned `Network is unreachable` during preflight, with no installation. This generic lane must NOT be blindly repointed to Oracle.

The existing `Oracle Core Bundle Immutable Runtime Convergence` is the correct Oracle host/SSH/release owner, but its standard mode restarts multiple critical services. A proposed protected-main push-driven one-shot release intent was **rejected by Mainline Governance and Runtime Ownership CI**; the guards were not weakened. Instead, the existing `workflow_dispatch` event adds an explicitly operator-selected `teams_only=true` mode on the accepted `main` ref. The Teams-only and legacy whole-bundle modes are mutually exclusive. No new main-push production mutation path is created, and the existing legacy `core/integration` push trigger is unchanged.

The `scripts/converge_teams_immutable_user.sh` one-service controller verifies the previously live Teams unit, unit fragment owner, ExecStart shape, no drop-ins, prior cwd and immutable source ancestry; then it materializes a separate exact-commit Core release worktree. It copies the pre-existing unit under a private backup, modifies **only** Teams WorkingDirectory, restarts Teams alone and validates stable process cwd/active state plus localhost health. On error after the service change it restores the original unit and restarts the prior Teams owner. It must NOT update `runtime/core/current`, restart Chronos/Supervisor/Employee Workers, modify distributed lease-epoch schema, or touch other services.

**Acceptance is conditional:** PR CI passing merely proves the controller contract, not successful Oracle execution. An operator-authorized `Oracle Core Bundle Immutable Runtime Convergence` workflow_dispatch from `main` with `teams_only=true` must produce a successful `teams_cutover=PASS` receipt and a subsequent independent 10/10 Core runtime audit. There is no workflow_dispatch invocation tool in this chat connection, so no live release is claimed yet. Until both, Teams drift is still open under #1682. Historical #1067 remains completed, and PR #2310 lease-epoch/continuation remains a separate, not-yet-deployed upgrade.


## 2026-11-15 — #1682 Teams-only cutover rollback timing correction

Review of the already-merged Teams-only cutover controller (PR #2312) found a genuine recovery gap: the original `changed=1` rollback flag was set *after* the Python unit rewrite completed. If `os.replace()` succeeded but the Python process errored before exit, the unit could have changed without the rollback fence being armed. The narrow follow-up arms the restore flag **before** entering that atomic rewrite and validates on rollback that BOTH the effective systemd WorkingDirectory and live restored process cwd match the previous mutable owner. A merely `active` systemd service no longer produces a false rollback-success message. This repair does not change the intended immutable target, launch additional services, or authorize deployment. Oracle Teams-only `workflow_dispatch` remains required and is not claimed completed.


## 2026-11-15 — #1682 GitHub Workflow Dispatch is an EXISTING capability, not a missing subsystem

The current mainline already exposes Runner Window public intent `github.actions/workflow.dispatch` through `agent_core/runner_window.py`, `agentos_node/bootstrap_control.py::ACTION_GITHUB_ACTIONS_DISPATCH` and Oracle `agentos_node/action_relay.py::_github_actions_dispatch`. It already uses trusted relay-side `gh workflow run`, correlates GitHub Run IDs, and distinguishes dispatch acknowledgement from actual workflow terminal success. A direct ChatGPT GitHub connector may still lack a workflow_dispatch write action, but that does NOT mean AgentOS cannot support it through the existing ONE/Runner Window channel.

This follow-up extends the existing bootstrap allowlist and existing Action Relay allowlist for exactly one preapproved target:
- repository `alston-personal/agentmanager`;
- workflow `oracle-core-bundle-immutable-runtime-convergence.yml`;
- ref `main`;
- **exact** inputs `{"teams_only": "true"}`;
- required 40-character lowercase expected source commit, existing identity/freshness and Runner Window authorization remain enforced.

Any other Teams ref/inputs, including `teams_only=false`, absence of the input, additional fields, alternate repo or arbitrary workflow, MUST be rejected before invoking `gh`. This is not a generic release or arbitrary-shell grant. Existing `oracle-core-bundle-immutable-runtime-convergence.yml` keeps its separate `workflow_dispatch` operator gate. A dispatch acknowledgement is not a terminal service deployment Receipt; require the workflow to complete successfully, then fresh Oracle live Unit/PID and 10/10 audit, before closing #1682. A mainline code merge alone does NOT imply Oracle has loaded the new bootstrap/relay allowlist. Check the installed generation and execution policy separately, rather than claiming this chat can already invoke live ONE.


## 2026-11-15 — #1682 Existing Action Runtime migration blocked by hosted test collection

After the existing `github.actions/workflow.dispatch` capability allowlist and discovery manifest merged into `main` under `09d0229340b8b4a8b861e1e7dbb30bf946de2146`, `Main Action Runtime Migration 20261007` automatically ran as [GitHub Action 43710173663](https://github.com/alston-personal/agentmanager/actions/runs/43710173663). The `validate` job FAILED while pytest attempted to follow the tracked `CLAUDE.md` symlink to an Oracle-host-only path unavailable on GitHub hosted runners (`PermissionError: CLAUDE.md`); `migrate` was SKIPPED. The new GitHub Dispatch allowlist therefore had **source and PR CI evidence only**, with no proof of actual Oracle installation.

The existing migration workflow's checkout now removes ONLY the exact symlink pointing at `/home/ubuntu/agent-data/templates/CLAUDE.md` in its disposable hosted test checkout, before pytest. This does not delete the tracked repo symlink, modify the Oracle file, alter the ONE/OIDC deployment authority, change the rollout lock or add a new execution lane. The `migrate` job remains under its existing `push` and successful-validation gates. After merge, inspect the actual live migration job and the current Oracle Runtime code generation before describing the feature as deployed. A successful test job is not an Oracle update receipt; a dispatch ACK is not Teams deployment acceptance.


## 2026-11-15 — #1682 Gateway OIDC policy loaded-source investigation, reuse existing attestation

Following #2314 (existing GitHub workflow.dispatch allowlist) and #2315 (hosted pytest CLAUDE.md symlink fix), the [Main Action Runtime Migration run 43710754640](https://github.com/alston-personal/agentmanager/actions/runs/43710754640) passed its `validate` job, but its `migrate` job failed BEFORE dispatch with public Realm Gateway HTTP 401 `OIDC_REF_NOT_AUTHORIZED`. All six decoded GitHub OIDC claim checks (repo, ref, workflow_ref, event, sha, aud) were true. Separately, [Oracle Deploy Realm Gateway run 43710173614](https://github.com/alston-personal/agentmanager/actions/runs/43710173614) reported the main source `09d0229340b8b4a8b861e1e7dbb30bf946de2146` staged, cut over and Runtime restarted. **Both observations are real, but they do not jointly prove the HTTP request is verified against the installed expected policy.**

An initial limited read-only diagnostic in [PR #2316](https://github.com/alston-personal/agentmanager/pull/2316) compared the `systemctl MainPID` cwd with source. It observed that the source checkout matched main and the MainPID cwd did not contain the expected module. On inspection, this is NOT sufficient to conclude a version drift because the existing Realm unit uses `/usr/bin/sg agentos -c 'python ... -m agent_core.realm_cli serve ...'`, so MainPID can be a wrapper rather than the actual port-8780 listener.

**Reuse Before Build corrective action:** AgentOS already has `scripts/attest_realm_loaded_source_redacted.py` and the existing `Attest Realm Fabric Process Identity` workflow. The parallel diagnostic job was removed from the PR rather than promoted. The existing bounded attestation was extended with redacted booleans for `unit_mainpid_is_listener`, `checkout_main_runtime_oidc_policy_present`, and `process_candidate_main_runtime_oidc_policy_present`; this checks the actual listener PID, selected `PYTHONPATH` candidates and source fingerprints without printing tokens, process argv, env or paths. The already-existing `on.push: paths: scripts/attest_realm_loaded_source_redacted.py` in its workflow will perform **read-only** Oracle attestation when merged into main.

Acceptance remains conditional: confirm actual listener's candidate module source fingerprint and policy existence, then fix OIDC authority at its rightful owner; do not broaden main OIDC claims, silently repoint gateways or declare Teams installed. The existing attester intentionally reports `loaded_module_in_memory_verified=false` even with a matching disk hash; no stale-source inference is treated as a positive code-load proof.


## 2026-11-15 — #1682 Realm OIDC attestation owner mismatch (concrete live evidence)

The existing `Attest Realm Fabric Process Identity` workflow was triggered by [main commit dd595c46e3e99858da0143082ea4c1af9096457a, run 43711366944](https://github.com/alston-personal/agentmanager/actions/runs/43711366944). Its sanitized artifact (ID `14160124553`) reports a healthy 8780 listener owned by `ubuntu`, and the repository source contains the main Runtime Repair OIDC policy. However the self-hosted runner identity was `agentos-node`, not `ubuntu`: `runner_identity_is_ubuntu=false`, `unit_status=unavailable`, `unit_pid_present=false`, `process_candidate_source_available=false`. The attestation step therefore returned failure although the listener health check passed. This is an **observer identity failure**, not proof that the installed OIDC policy is old.

The existing attestation implementation and workflow have been corrected **in place**, not duplicated: the workflow uses the already-provisioned Oracle Ubuntu read-only SSH identity (no action restart or writes) to stream the same canonical attester from exact GitHub source, with an independently trusted SHA256 digest of the checkout's `agent_core/realm_server.py`. The attester accepts this fixed source root/digest and still outputs only bounded booleans, no process/environment/secret contents. The original workflow's existing main-push trigger is retained, so merging the correction should yield a new real listener provenance receipt. No Gateway OIDC policy was relaxed.

A successful listener-source match is advisory disk/module-path evidence, never conclusive in-memory module provenance or a signed OIDC authorization Receipt. Follow-up must reconcile [main Action Runtime Migration failed run 43710754640](https://github.com/alston-personal/agentmanager/actions/runs/43710754640) (HTTP 401 `OIDC_REF_NOT_AUTHORIZED`) against the actual source and effective Realm Gateway deployment owner. Do not close #1682 or claim Teams-only production deployment until true Runtime and workflow receipts prove it.


## 2026-11-15 — #1682 Realm Fabric actual service-owner attestation result

The corrected owner-authenticated [Realm attestation run 43711747621](https://github.com/alston-personal/agentmanager/actions/runs/43711747621), commit `af4f0286c7038f0242544fff25c639a8349e3d79`, completed successfully and uploaded sanitized artifact `14160309560`. Observed: `runner_identity_is_ubuntu=true`, `unit_active=true`, `listener_owner_is_ubuntu=true`, `single_listener_process_identified=true`, `health_schema_valid=true`, and source checkout matches trusted SHA. However `unit_mainpid_is_listener=false`, `process_candidate_source_available=false`, `process_candidate_matches_checkout=false`. **There is still no reliable in-memory Realm OIDC source identity, despite the healthy listener.**

The existing `scripts/attest_realm_loaded_source_redacted.py` only checked process PYTHONPATH and cwd. The systemd unit's effective WorkingDirectory is an independent read-only provenance candidate; and the immutable Realm releases use their own root `/home/ubuntu/.local/share/agentos/realm-fabric/`, which the attester's previous approved-path hint omitted. The canonical attestation was extended in place to classify the effective user-systemd workdir and report OIDC-policy presence and SHA equality from that exact directory, redacting all paths, token values and raw unit contents. This is still only a candidate on-disk source, NOT proof of imported module memory. The existing workflow's main push on the attester source triggers the next real readback; no deployment or authority change is performed.


## 2026-11-15 — #1682 Exact cause of OIDC_REF_NOT_AUTHORIZED in live Realm release

The authoritative [ubuntu-owned Realm attestation run 43712157675](https://github.com/alston-personal/agentmanager/actions/runs/43712157675), artifact `14161246111`, proved active port-8780 listener and systemd unit, while the **unit's effective Realm-specific immutable release** did NOT contain the main runtime OIDC repair policy and did NOT match the trusted main `agent_core/realm_server.py` SHA256. The shared checkout DID match main and contained the allowlist. This establishes a material *on-disk configured-runtime source mismatch*, not proof of the interpreter's in-memory module bytes.

The mainline `Oracle Deploy Realm Gateway` workflow updated shared source and restarted Realm, but failed to update the independent `/home/ubuntu/.local/share/agentos/realm-fabric/current` release owned by `Deploy Realm Fabric Core`. The subsequent [Main Action Runtime Migration run 43710754640](https://github.com/alston-personal/agentmanager/actions/runs/43710754640) failed public OIDC preflight 401 `OIDC_REF_NOT_AUTHORIZED` despite all six JWT claims matching. The correct repair is to reuse the existing CAS-fenced `agentos.realm-fabric.install_release` workflow instead of expanding OIDC authorization or adding another deployment path.

The existing `.github/workflows/deploy-realm-fabric-core.yml` is now extended only with an independent post-deployment **ubuntu-owned, read-only OIDC policy source acceptance job** using `scripts/attest_realm_loaded_source_redacted.py` and the exact source SHA256 from the approved GitHub main commit. This job requires the effective systemd unit's Realm source candidate to match main and contain the main Runtime Repair policy; it keeps `realm_oidc_in_memory_verified=false` until stronger proof. It does NOT replace the existing fenced Relay release, source commit and process identity gate. A mainline merge triggers this existing workflow; acceptance requires actual Relay installation Receipt and new source attestation. Until proven, no Teams cutover or blanket OIDC policy grant is authorized.


## 2026-11-15 — #1682 manual safe Chronos recovery was triggered but blocked by wrong user

Operator explicitly dispatched the existing `Oracle Safe Chronos Transport Bootstrap` on protected `main`, [run 43722749717](https://github.com/alston-personal/agentmanager/actions/runs/43722749717), exact `dea9c635ef333cadaf98f83c037cbbd21e02ec96`. The manual authorization gate passed but the rescue aborted at its FIRST `chmod 2770 /home/ubuntu/agent-data/runtime/action-relay-bootstrap-safe` operation with `Operation not permitted`. Its GitHub job runs as `agentos-node` and therefore cannot own the `ubuntu` Chronos repair directory. No one-time injection or installed Relay revision acceptance occurred.

Do not treat this as a source capability missing or attempt to bypass directory permissions. An isolated follow-up changes only the existing **manual** rescue Workflow to run its source-pinned, already-built Chronos script as the actual `ubuntu` service owner over the **existing** Oracle SSH identity (the same fixed identity used by accepted read-only Oracle audits and other releases). The hosted stage verifies exact main event/SHA, remote `ubuntu` identity, matching remote origin/main SHA, writable fixed target/bridge, and shell syntax before streaming the exact approved script to `/home/ubuntu/agentmanager` for execution. No new trigger, no permissive chmod, no sudo, no new Cron or executor; the existing script retains its trap/restoration, bounded receipt and `installed_relay_effective_unit_fence_revision=PASS` acceptance. A failed or interrupted remote execution remains UNKNOWN until inspected; no blind automatic retry.

A PR merge only repairs the entrypoint. Because the safe lane is exclusively `workflow_dispatch`, protected-main merge will NOT trigger live mutation. A new explicitly approved manual run is needed; require `safe_transport_recovery_v2=PASS`, `action_relay_source_commit` matching the exact main dispatch SHA and `installed_relay_effective_unit_fence_revision=PASS` before retrying the previously blocked Realm Fabric deployment. Preserve the separation of safe/normal channels, #2310 lease scope, and #1682 open until live receipt.


## 2026-11-15 — #1682 Manual safe transport rescue #43724088797: Chronos injection did not execute

Operator triggered existing manual `Oracle Safe Chronos Transport Bootstrap` as protected `main` `615e037f55c23afab1bc79a78f39831b218a1d88`, [run 43724088797](https://github.com/alston-personal/agentmanager/actions/runs/43724088797). The corrected `ubuntu` SSH/owner/main-SHA preflight succeeded. Running as Ubuntu, the emergency script confirmed the long-running Chronos process and fresh log, prepared the shared spool, and wrote a one-time injection into `scripts/update_scheduler_board.py` (`one_time_safe_bridge_v2_installed=YES`). **After 330 seconds no Chronos receipt appeared:** `chronos_safe_v2_receipt=TIMEOUT_NO_RECEIPT`. The workflow ended failure before installing the new Action Relay. The script has `trap restore_target EXIT` to restore the modified file; the workflow did not independently attest the restoration after this error, so treat post-failure hook cleanup as UNKNOWN until readback.

Existing `scripts/chronos.py` loads `schedule.yaml` once when its process begins, then spawns configured jobs; its fresh heartbeat/log is not evidence that this live long-running process is executing the specific `swarm-board-refresh` entry that invokes `update_scheduler_board.py`. A code injection plus waiting cannot substitute a receipt proving the executed child process. Do not repeat this injection.

Under a follow-up PR, retain the same **manual-only** Oracle Safe Transport Workflow but avoid scheduler injection entirely. It uses the already-authorized `ubuntu` SSH and exact current protected `main` SHA to extract the existing `scripts/repair_antigravity_relay_user.sh` from the Git object and execute it directly under the existing service owner. Before any mutation: confirm exact source SHA, existing rescue directory writability, exclusive `flock`, and no stale Chronos injection; fail closed if any are unknown. The existing repair script already contains its exact-source/experience predecessor/Realm isolation preflights and Action Relay install/rollback logic. Require both installer markers and a NEW live Action Relay `agentos.realm-fabric.deployment_status` receipt showing `installer_revision=realm-fabric-effective-unit-fence/v1`, without treating an installer printout as a terminal receipt.

No new service, additional capability, auto Push, issue-comment trigger, sudo, or OIDC relaxation; existing safe/normal channels stay distinct. The workflow's historical name is retained to preserve navigation, but the actual operation no longer depends on Chronos polling. Merging the updated workflow does not launch rescue; a NEW `workflow_dispatch` must be independently authorized. Keep #1682 open pending the actual Relay, Realm, OIDC, Teams and Core 10/10 receipts.

### Oracle Approved Issue Intake — #2297 bounded readback candidate (PR #2342, 2026-11-18)

The pre-existing `.github/workflows/oracle-approved-issue-intake.yml` receives explicitly approved GitHub Issues through the established Oracle durable Ledger, with no additional execution authority. PR #2342 adds only a read-only, sanitized diagnostic for `gh-issue-2297-engineering` from the already-written `work-items.json` and `last-sync-result.json`. It prints bounded intake status, work-item presence/state, role owner, execution authorization, blocker class and whether terminal evidence verification passed. This is NOT a new queue, a new dispatcher, project registration, a GitHub repository creation operation, or proof that #2297 was executed. Existing #2134 diagnostics remain untouched.

Until this PR is accepted and the next existing Oracle Intake run is examined, these fields are **source-only**, not live Oracle readback. In particular, a recent existing run scanned four approved issues and reported three admissions but did not identify whether #2297 was one of them. The WoW Companion suite remains held in draft PR #2339, while dedicated `wow-agentos-addon` and `wow-nav-assist` repositories require separate authorized provisioning and actual project/Executor receipts under existing Issue #2297.


### Oracle #2297 WorkItem readback — diagnostic correction (2026-11-18)

The first scheduled Oracle Approved Issue Intake run after PR #2342 merged, [run 44214976813](https://github.com/alston-personal/agentmanager/actions/runs/44214976813), confirmed exact engineering intake **accepted**, WorkItem **present**, owner `role://completion.controller`, `execution_authorized=false`, `verified_done=false`. GitHub Actions masked part of literal issue ID 2297, making `wow_2297_*` appear as `wow_***97_*`. The initial status diagnostic also omitted the existing `accepted` and other canonical work-completion states, reporting `unknown` even though the intake returned `accepted`.

This candidate correction prints the same data using a non-issue-number key prefix `wow_repo_split_*` and correctly whitelists `accepted`, `in_progress`, `waiting_external`, `blocked`, `verifying`, `done`, and `cancelled`. It does not modify the WorkItem, authorize an engineering Executor, bypass Supervisor, provision repositories, or assert any live client delivery. The durable issue intake still requires independently governed execution, and the old #2134 output remains separate.


### Hosted CI isolation for Oracle-only CLAUDE.md link (2026-11-18)

The tracked repository-root `CLAUDE.md` is a symlink to `/home/ubuntu/agent-data/templates/CLAUDE.md`, an Oracle-only path that is unavailable to GitHub-hosted runner workspaces. In `.github/workflows/core-social-runtime-guard.yml`, pytest previously failed during the initial root directory scan, before collecting the requested social tests, with `PermissionError: CLAUDE.md`. A narrowly scoped hosted-checkout preparation step checks that the exact tracked link is dangling and then unlinks **only the GitHub runner's local symlink**; the Oracle target, repository source, social runtime implementation and test assertions are unchanged. This is not a new deployment capability and is unrelated to the WoW repo provisioning logic; the independent WoW #2297 draft PR may be considered only after governance CI passes on its rebased source.

### WoW #2297 — exact private repository provisioning candidate (2026-11-18)

The approved WoW AddOn project split (#2297) is admitted to Oracle's durable engineering intake, but `gh-issue-2297-engineering` has `execution_authorized=false` by design and does **not** grant the Completion Controller or Lobster arbitrary GitHub execution. The preexisting Oracle `ubuntu` Bootstrap Control supports a fixed `ziwei-master` private repo action, while the existing Actions Workflow Dispatch and Executor Job registrations do not automatically authorize an arbitrary new repository.

The proposed separate branch `feat/wow-2297-fixed-repo-provision` introduces the **specific fixed action** `agentos.repository.provision_wow_2297_repos` into the *same* Bootstrap owner, with no generic command/repo parameters. Its canonical script `scripts/provision_wow_2297_repos_user.sh` permits exactly `alston-personal/wow-agentos-addon` and `alston-personal/wow-nav-assist`, requires the ubuntu owner and existing personal `gh` authentication, reuses existing private repositories, rejects non-private or identity-mismatched outcomes, and independently reads back numeric remote repository IDs. The existing manual-only Oracle workflow `oracle-provision-ziwei-master-via-bootstrap.yml` gains a fixed `repository_group` choice (`ziwei-master` default or `wow-2297`) and is restricted to the authorized account actor and exact protected main source SHA, then awaits a separately validated `agentos.bootstrap-receipt/v1` for both repositories. There is no new Oracle self-hosted workflow window, push/schedule/comment trigger, or generic shell dispatch; ZiWei's fixed action remains supported as the default option.

**Source-only proposal, not deployment**: acceptance requires completed PR CI + protected merge, readback that the installed Oracle Bootstrap actually includes the new exact action, the separately authorized manual dispatch, a successful owner-scoped receipt, and remote GitHub readback for both repository IDs. Project registry registration, transfer of Lua/TOC AddOn source from draft PR #2339, CI, Studio release, and real Windows/WoW acceptance remain separate pending gates. A repo-create receipt alone does not mark either project registered or deployed.


### Branch safe synchronization checkpoint (2026-11-18; source-only candidate)

The existing branch resume freshness guard and PR convergence audit now have a **decision-only** policy proposal at `scripts/branch_sync_policy.py`, tested by `tests/test_branch_sync_policy.py` within the existing Branch Convergence Path Audit. It classifies a trusted code Executor's current remote-main ancestry, saved work checkpoint, fenced lease, clean worktree, verified dependency overlap, relevant governance/security changes, and authoritative last-sync age. Results include `SAFE_SYNC_CANDIDATE`, `RECONCILE_REQUIRED`, `WAIT_FOR_SAFE_CHECKPOINT`, and `ESCALATE_STALE_BRANCH`. The 72-hour threshold is an initial **proposed review/escalation rule**, not a deployed Scheduler or mandatory merge timer. This code does not automatically fetch or merge, mutate shared worktrees, dispatch Executor actions, or write a ONE Receipt. Required future Supervisor hookup, isolated merge/test, atomic expected-HEAD/lease fencing and real concurrency evidence are specified in `docs/governance/branch-safe-sync-checkpoint.md`. Do not claim cross-Executor enforcement or real-world branch convergence until those are implemented and read back.

### WoW #2297 fixed Bootstrap workflow preflight repair (2026-11-18)

A direct read of the merged `oracle-provision-ziwei-master-via-bootstrap.yml` exposed a **real execution blocker** missed by previous source-token-only CI: its `SOURCE_COMMIT` SHA grep had an unterminated single quote and the request/receipt block was accidentally duplicated. Consequently the prior 14/14 checks on #2344 did not prove the actual Workflow Bash could run. The bounded repair in `fix/wow-2297-bootstrap-workflow-executable` restores an anchored full-40-hex SHA validation, moves the main-ref/source-head fence before any request write, and keeps **exactly one** request and one receipt verifier. It preserves the existing owner allowlist, two fixed WoW repo names, original ZiWei option and Oracle Bootstrap owner. `tests/test_wow_2297_provision_contract.py` now runs `bash -n` on the extracted real `run: |` payload, asserts one request/receipt and pre-submit source fence; token matching alone is insufficient. This is still source-only repair, not an actual Workflow dispatch, new repository, installed Bootstrap readback or ONE receipt.


### Issue / WorkItem closure reconciliation (2026-11-18; Draft PR #2349)

After Issue #2297 was observed closed despite its required WoW repos and ONE registration receipts being absent, the branch `fix/issue-completion-reconciliation-2297` introduces `scripts/issue_completion_reconciliation.py`, a **read-only source candidate**, plus `tests/test_issue_completion_reconciliation.py`. Given an explicit snapshot containing actual GitHub `open` and `closed` states and the durable AgentOS WorkItem ledger, it reports `CLOSED_WITHOUT_VERIFIED_DONE` for a closed Issue whose corresponding work item is active or whose claimed done state lacks nonempty evidence and passed verification. It does not infer closed from missing data in a partial Issue snapshot. Cancelled work requires reason review, not automatic reopening; verified done closed items are distinguished. There is **no** GitHub mutation, ONE advance, new workflow, running production monitor, or executor authorization in this change. The existing Oracle Approved Issue Intake still only fetches open approved Issues. Production wiring needs a separately reviewed complete snapshot and bounded audit-only integration. Original #2297 close actor/event remains unverified; this tool diagnoses state inconsistency, not historical attribution.


### Issue closure audit intake integration (2026-11-18, source candidate)

The existing `.github/workflows/oracle-approved-issue-intake.yml` has an opt-in-by-deployment read-only comparison extension in `feat/issue-close-reconciliation-intake-2297`: the ordinary intake still fetches only `open` approved Issues; a **separate**, paginated and bounded snapshot collects only issue numbers and explicit `open`/`closed` states for approved Issues, excluding PRs. It transfers data (never the GitHub token) to Oracle via the existing SSH channel, and calls `scripts/issue_completion_reconciliation.py` **only when that checker is present in the installed immutable Core release**. `CLOSED_WITHOUT_VERIFIED_DONE` is reported as an anomaly, not an automatic Issue reopening, ONE transition or executor grant. Unexpected checker errors are errors, while a missing checker reports `NOT_DEPLOYED`. Source-level CI tests validate shell syntax, pagination and policy; tests do not constitute live deployment or canonical Oracle Receipt. The query is scoped to approved-labeled issues: if an Issue loses that label, it is not discoverable through this snapshot; a later separately governed completeness enhancement may query the exact canonical WorkItem source URLs. No historical closer attribution is claimed.


### WoW Suite independent repository Bootstrap candidate (#2346; 2026-11-18)

The user explicitly requested the **third** dedicated GitHub repository `alston-personal/wow-companion-suite` and canonical AgentOS Project registration in addition to the two previously approved AddOn repositories. This source candidate adds a distinct, fixed-name, ubuntu-owned, private-only `agentos.repository.provision_wow_2346_suite_repo` action to the **existing** Oracle Bootstrap Control, with an independent exact `wow-2346` manual owner-scoped workflow selection. It uses the existing runner, mandatory current `main` SHA check, one request and one validated receipt; the existing `wow-2297` two-repo action is left unchanged. The provision script is fixed to a single repository name with readback of numeric GitHub ID, full name, privacy and `default_branch=main`, and does not accept arbitrary names or commands. Tests are exercised by the pre-existing WoW provisioning CI workflow.

**Boundaries:** A merged GitHub workflow/Bootstrap source and CI are *not* evidence of installed Oracle Bootstrap version, authorized manual dispatch or repository creation. The third private repo has no verified existence, project.yaml, ONE Project registration, or source migration yet. Independent Project Registry collision check, actual authorized repository execution/readback, provenance-preserving migration of Suite-only files from the held PR #2339 and canonical ONE registration are separate gates. Never claim three managed AgentOS Projects before those receipts exist. Do not move shared Node/Realm/Bridge code to the Suite.


### WoW Fixed Repository Bootstrap failure diagnostics (2026-11-20; PR #2363)

Two authorized manual `workflow_dispatch` runs from protected `main` (`44712675205` for `wow-2297`, `44712701517` for `wow-2346`) both failed at the strict receipt `source_commit` equality assertion. The fetched job logs do not reveal whether the receipt source was missing or mismatched, whether the handler reported its own failure, or which Oracle handler revision produced it; neither run provides repository-provision acceptance. This scoped workflow candidate adds metadata-only log fields `bootstrap_receipt_source_state` (`MATCH`/`MISSING`/`MISMATCH`), `bootstrap_receipt_action_match`, `bootstrap_receipt_executor_match`, `bootstrap_receipt_ok`, and a fixed-allowlist error class. The workflow must never print full Bootstrap receipts, command output, arbitrary exception strings, credentials or tokens. It retains exact current-main SHA fence, schema/action/uid/ok assertions, fixed repository identities, private/main requirement and numeric repository-ID checks. These diagnostics do **not** repair an installed Oracle handler or grant dispatch authority; use only the existing operator-controlled flow and real Oracle source/receipt attestation before retry or declaring successful provisioning.


### 2026-11-22 — Main-only Core bundle deployment gate candidate (#1682)

The current `main` copy of `.github/workflows/oracle-core-bundle-immutable-runtime-convergence.yml` still permitted automatic Oracle Core convergence on `core/integration` pushes and broad `workflow_dispatch` outside protected `main`. This is incompatible with a single canonical release authority. The scoped main-only candidate removes the `push` trigger and requires an operator `workflow_dispatch` on protected `main`, an exactly matching operator-supplied 40-character source SHA, and an explicit boolean approval for broad Core bundle cutover; the Teams-only path preserves its special scope but now also checks exact source SHA. Existing core bundle systemd backup/rollback remains unchanged and does **not** constitute WAL-consistent Control Plane SQLite backup/rollback.

**Critical branch-specific limitation:** The `core/integration` branch has its **own divergent copy** of this Workflow, with a `push` trigger and broad `converge` Job. Merging this candidate into `main` alone **does not disable** that legacy branch's events. An authorized repository/operator action must separately quarantine or disable the actual legacy workflow trigger (or lock branch writes) before claiming the Oracle dual-writer path closed. Do not treat source-side `main` tests as a deployed protection against events evaluated from `core/integration`. Do not directly merge to the old branch under generic continuation, as the merge/push could itself trigger the dangerous workflow. The real Oracle unit/DB version, Rollback Receipt and independent routing/child-wake acceptance remain separate gates.


### 2026-11-22 — Teams live preflight is state-aware but mutation stays fail-closed (#2366)

During #2366 PR CI, the existing Teams read-only check returned `active=true`, `unit_file_not_symlink=true`, `unit_text_exact_workdir=true`, `no_dropins=true`, but `unit_workdir_mutable=false`. This is evidence that the old assumption of a still-mutable Teams service is outdated, not evidence of a broken Teams service. The revised read-only preflight accepts either the original mutable workdir or a **verified** immutable release: it requires a live PID, its resolved `/proc/<pid>/cwd` equal to the actual unit workdir, an immutable release path ending in the exact 40-hex source SHA, Git worktree HEAD equal to that SHA, and the expected installed script. Other unit and ExecStart guards remain unchanged. Unknown ownership still fails closed. Only the PR's non-mutating preflight changes; `scripts/converge_teams_immutable_user.sh` still refuses to mutate an already immutable deployment unless its own strict original-owner preconditions are met. Passing source/read-only CI is not authorization to rerun an obsolete Teams-only migration.

The separate unmodified `core/integration` branch workflow still has automatic push convergence. Operator-level disable/branch quarantine with readback remains required before #1682 single publisher acceptance.

---

### 2026-11-22 — Candidate Control Plane sweep liveness instrumentation (#2365, DRAFT)

The existing Distributed Control Plane gateway already starts its `ResilientRuntimeDispatcher.run_sweep_loop` only when a push target is registered and the configured interval is positive. A running HTTP PID or a registered target alone does **not** prove the sweep thread is alive or successfully reconciling persisted children.

Draft #2365 adds a non-authoritative, process-scoped `dispatch-sweep-heartbeat.json` under `$AGENT_DATA_ROOT/runtime/control-plane/`. Each periodic sweep writes an atomic minimal 0600 observation (PID, timestamp, boolean success); whole-sweep exceptions and per-task `dispatcher_error` mark it unhealthy. The existing Oracle read-only workflow independently parses the serialized heartbeat as data (without importing or executing installed Runtime code) and checks the active PID, process start, loaded Gateway identity and bounded freshness. Missing/stale/future/mismatched/unhealthy observations remain fail-closed. No task data, endpoint, token or executor identity is included. This heartbeat only attests a recent local sweep; it never grants a lease, authorizes an external side effect, or proves a push was delivered.

**Acceptance boundary:** Candidate source and hosted CI are separate from Oracle installed runtime acceptance. This draft must not be merged/deployed without review, successful exact-head tests, a governed rollback plan, and real child-wake/lease/ONE receipts. Legacy Client `lease_epoch` rollout and external Git/deploy/filesystem result fencing remain independent open gates in #1682/#470. Other active `agentos-core` continuation selectors must not be overwritten.


### 2026-11-22 — Missing capability taxonomy, read-only candidate (#1682 / #2365)

The 2026-11-21 20:15 UTC Oracle read-only audit observed 89 tasks, eight untargeted submitted canonical IRs spanning two capabilities, zero eligible push-by-capability matches and two enabled push targets. The previously reported `no_registered_push_capability=8` checks enabled registrations only, and therefore cannot distinguish capabilities that exist solely on **disabled** target records from those entirely absent from the target registry. It does not prove a specific Executor has been removed or that a sweep failed. The current deployed Gateway SHA (`24dedbe4d3e5cb85c8391117dcd90cc6dc111bfc`) is not the current source SHA.

Draft #2365 now adds a third safe aggregated reason `registered_but_disabled_push_capability` to the existing Oracle `missing_runtime_reasons` report. No capability values, task contents, target identities, endpoints or secrets are exported, and this does not change actual dispatch selection or target registration. The split becomes actionable only after an authorized read-only audit runs against the new workflow source. Do not infer the eight tasks belong to the new group before such evidence. Re-enable or migrate only upon private owner/provenance verification; the unrelated Windows vopc5750 ONE active IR must remain unchanged.


### 2026-11-22 — Oracle missing-push capability and Pull-node registration distinction (#2365)

PR #2365's existing read-only Oracle job genuinely ran against the effective Oracle database at 2026-11-21 20:35 UTC and returned `missing_runtime_reasons = {no_registered_push_capability: 8, registered_but_disabled_push_capability: 0, excluded_by_runtime_policy: 0}`. Its workflow source thus validated the **enabled/disabled push** distinction, but the installed Control Plane release remained SHA `24dedbe4d3e5cb85c8391117dcd90cc6dc111bfc` and lacked the candidate sweep heartbeat. That is neither a healthy-sweep certificate nor a proof that no Pull node was ever registered for these IRs.

The subsequent draft candidate adds a separate non-sensitive `missing_push_pull_history` aggregate among unmatched submitted tasks: `nononline_pull_capability_registered` versus `no_nonline_pull_capability_registration`. It examines registered Node manifests with `status != online` without reporting capability labels, node IDs, project names, payloads or credentials. A matching offline or merely registered Pull manifest is **not** authorization to route a task, proof the machine is still available, or proof of a valid legacy owner. This is independent observational evidence; real routing and lease behavior are unchanged. New counts must be read from an actual Oracle audit run, not assumed before CI and execution.


### 2026-11-22 — Cross-registry capability provenance check (#2365)

A crucial distinction is now explicit: the Distributed Control Plane stores its own Node manifests in SQLite `nodes.manifest_json`, while the existing Realm `agent_core.node_registry.NodeRegistry` reads a separate `$AGENT_DATA_ROOT/realm/nodes.json` with `agentos.node-registry/v0.1` schema and a different capability field shape. Absence in Control Plane SQLite does **not** establish absence in the Realm Node Registry. To avoid a duplicate reconciler or broad dispatcher changes, the existing Oracle read-only audit now parses that Realm JSON **as data**, with bounded size/schema/symlink checks, and compares only untargeted submitted Canonical IR capabilities to Realm registrations. The audit exports two aggregate counts and registry read-state only, never task/capability/node identities or payloads. Realm presence is historical registration evidence, **not** proof of availability, authorization, or safe cross-Realm dispatch. No registry data is copied into the Control Plane or automatically synchronized; actual owner/reason for the two missing capability labels still requires governed private reconciliation.


### 2026-11-23 — Paw Clone Pool (`PAW-CLONE-01..03`)

Implemented `agent_core/paw_clone_pool.py` (`PawClonePool`, `PawCloneTask`, `PawCloneHandle`, `PawCloneResult`) to enable isolated `git worktree` parallel execution for `HephaestusPawWorker`:

- **Atomic task locking (`O_CREAT | O_EXCL`)** prevents duplicate claims across concurrent clones (`TaskAlreadyClaimedError`), bounded by `max_clones` (`PoolCapacityExceededError`).
- **Isolated worktree lifecycle**: spawns `paw-clone-<n>-<task_id>` worktrees per task and guarantees worktree removal and lock release on both completion and failure.
- **Experience return**: automatically submits completion/failure experience cards to `agent_core.atlas_inbox.submit_experience_card` for single-writer consolidation.
- **Verification**: `tests/test_paw_clone_pool.py` (3/3 PASS) covering parallel isolated writes, duplicate claim/capacity enforcement, Atlas inbox consolidation, and failure lock release + retry.


### 2026-11-23 — Evolvable Knowledge Relation Index & Recall-before-Act (`KG-LINK-01..02`)

Implemented `agent_core/knowledge_relation_index.py` following the **Immutable Raw Data + Evolvable Index Layer** architecture:

- **Read-only Raw Data**: indexes `$AGENT_DATA_ROOT/projects/*/STATUS.md`, `personas/*/pitfalls_guardrails.md`, and `personas/*/consolidated_experiences.jsonl` without mutating any raw source file.
- **Rebuildable Relation Graph**: writes versioned `$AGENT_DATA_ROOT/knowledge/relation_graph.json` (`agentos.relation-graph/v1`) where every node and edge carries a `raw_ref` pointer back to the exact raw file/line/record.
- **Recall-before-Act (`recall_for_task`)**: retrieves relevant guardrails, cross-project experiences, and related projects with `raw_ref` pointers before task execution.
- **Verification**: `tests/test_knowledge_relation_index.py` (2/2 PASS) verifying byte-for-byte raw data immutability and cross-project recall accuracy.


### 2026-11-24 — Oracle GUI Worker Gemini Web Surface Native Parity

Fully converged `gemini-web` surface to run natively inside Oracle GUI Worker (`:99`, `agentos-gui-browser.service`, CDP `127.0.0.1:9222`) matching `chatgpt-web` architecture:

- **Persistent Profile & Session Acceptance**: Verified session discovery, attachment, draft injection, and cleanup via `accept_gemini_web_session_user.sh` (ALL PASS).
- **End-to-End Roundtrip**: Executed `accept_gemini_web_roundtrip_user.sh` verifying prompt submission, model response streaming, and marker harvesting (`AGENTOS_GEMINI_BRIDGE_OK` PASS).
- **Service & Boot Persistence**: Enabled `agentos-gemini-web-bridge.service` under user systemd and confirmed zero exposed temporary routes.
- **Evidence**: `oracle-gui-gemini-web-acceptance-receipt-20261124.json`.


### 2026-11-25 — Base Role GUI Worker Remediation & Self-Healing Verification Loop

Implemented free-tier autonomous self-healing in `BasePDCAWorker` (`agent_core/base_pdca.py`) powered by Oracle GUI Worker:

- **Oracle GUI Worker Fallback Client**: Added `agent_core/gui_worker_client.py` allowing any Pantheon role to query online browser tabs (ChatGPT Web / Gemini Web via CDP `127.0.0.1:9222`) without requiring paid API keys or relying on brittle terminal CLI timeouts.
- **Autonomous Remediation & Physical Apply**: When Check phase yields `FAIL`, BasePDCAWorker automatically requests a concrete fix prescription from the GUI Worker and physically applies the generated code patches to the workspace.
- **Deterministic Re-Check Gate**: The applied fix is immediately re-verified against the original objective acceptance command. Verdict is promoted to `PASS (self_healed=True)` only if the physical command exits with 0.
- **Verification**: `tests/test_base_pdca_self_healing.py` (PASS) verifying end-to-end FAIL detection, GUI prescription, file generation, and re-check verdict promotion.


### 2026-11-25 — Base Role Parametric Base-IR Pattern (PB-IR) Mindset Evolution

Formalized and injected the Parametric Base-IR Pattern (`PB-IR`) into `BasePDCAWorker` (`agent_core/base_pdca.py`) as universal reasoning doctrine across all Pantheon roles:

- **Core Axioms**: "幾何／物理的歸引擎，語義／決策的歸大模型" (Geometry/Physics to Deterministic Engine, Semantics/Decisions to LLM).
- **Anti-Pattern Elimination**: Strict rejection of raw end-to-end physics or GUI simulation (e.g. blind mesh vertices generation or GUI clicking) in favor of parametric sliders (Shape Keys / Timeline Markers / Clean Schemas) over deterministic templates.
- **Delta Editability**: Enforced structured IR representation allowing granular 1% parameter changes without breaking whole-pipeline regenerations.
- **Authoritative Architecture Specification**: `docs/architecture/PARAMETRIC_BASE_IR_PATTERN.md`.
- **Verification**: `tests.test_role_runtime` and `tests.test_role_reality` (10/10 PASS).


### 2026-11-25 — Atlas Avatar Dynamic Pull Endpoint (Gemini Gem / GPTs Active Fetch)

Implemented public-facing lightweight dynamic pull endpoint `/v1/atlas/avatar` (aliased to `/api/v1/one/atlas-avatar`) in `agent_core/realm_server.py`:

- **Active Fetch Parity (Zero Hardcoded Prompts in Gems)**: Web executors, Google Gems, and custom GPTs can now actively pull the latest Atlas Avatar identity, system guardrails (`pitfalls_guardrails.md`), active continuation selector, and lossless projected canonical IR directly via `GET /v1/atlas/avatar` or `GET https://agentos.milkcat.org/api/v1/atlas/avatar`.
- **Credential Fence**: Returns credential-isolated `agentos.atlas-avatar-context/v1` without exposing Realm tokens or private keys.
- **Verification**: `tests/test_atlas_avatar_endpoint.py` (PASS) and `tests/test_realm_resolve_endpoint.py` (PASS).


### 2026-11-25 — Gemini Web Executor Auto-Hook & Session Bootstrap

Implemented universal `on_session_attach` Auto-Hook in `agentos_node/web_agent_surface.py` and `gemini_web_bridge.py`:

- **Universal Auto-Hook Mechanism**: Added `on_session_attach` callback in `WebSurfaceAdapter` triggering automatically whenever a web surface session is attached via CDP.
- **Executor Preamble & Identity Injection**: `gemini_web_bridge.py` dynamically resolves the active continuation (`agentos-core`) and injects an AgentOS Web Executor registration preamble (`[AgentOS ONE Session Hook - Executor Registration]`) into the web chat upon session attach.
- **Idempotent Guard**: Bootstrapped session IDs are tracked in `BOOTSTRAPPED_SESSIONS` to prevent duplicate preamble injection during ongoing conversations.
- **Verification**: `tests/test_gemini_web_bridge.py` (4/4 PASS) verifying attach hook trigger, preamble injection, and idempotent deduplication.


### 2026-11-24 — Dual-Agent Dynamic Model Catalog Registry (`DUAL-01`)

Refactored `agent_core/dual_agent_gate.py` to completely eliminate hardcoded model labels:

- **External Dynamic Catalog**: Loads model tiers, IDs, and reasoning intensities from `$AGENT_DATA_ROOT/knowledge/model_catalog.json` (`ModelCatalogRegistry`).
- **Live Menu Alignment**: Aligned with live UI selectors:
  * `chatgpt-web`: `GPT-6.2` (`deep_thought`), `GPT-6` (`high`), `GPT-5.6 Sol` (`medium/low`).
  * `gemini-web`: `Thinking` (`deep_thought`), `Pro` (`high`), `Fast` (`medium`), `自動` (`low`).
- **Dynamic Cross-Model Consensus**: `DualAgentConsensusGate` resolves model routes dynamically from the catalog without any code modification when models evolve.
- **Verification**: `tests/test_dual_agent_gate.py` (2/2 PASS) and `documentation_reality_guard.py` (PASS).


### 2026-12-02 — Threads OAuth Periodic Token Refresh

Implemented periodic official Threads OAuth long-lived token verification and renewal (`th_refresh_token`) in `scripts/refresh_social_threads_tokens.py`:

- **Credential Vault Reuse**: Consumes `agentos_node.social.runtime_storage.FileCredentialVault` in `/home/ubuntu/.local/state/agentos/social/credentials.json` (`0600` atomic updates) after verifying `/v1.0/me` identity match before overwriting any token.
- **Fail-Closed & Secret-Free Receipts**: Writes redacted operational receipts (`agentos.threads-token-refresh-receipt/v1`) without logging or storing token material, and treats `:persona:` bindings as required while preserving legacy/viewer diagnostics.
- **Scheduling & Verification**: Scheduled via user systemd unit `agentos-threads-token-refresh.timer` (`*-*-01,15 04:30:00`) and verified with `tests/test_refresh_social_threads_tokens.py` plus live `--dry-run` identity checks.


### 2026-12-02 — Mio Talent Manager Official Threads API Health & Daily Distribution

Closed the autonomous traffic loop in `scripts/mio_commerce_manager.py`:

- **Official API Health Alignment**: `_default_threads_probe` prioritizes the official `threads_token_refresh_latest.json` receipt (`galaxy:threads:persona:28875580788721778`) before falling back to browser session diagnostics.
- **Governed Daily Threads Distribution (`--publish-threads`)**: Composes first-person `zh-TW` Build-in-Public posts (strictly `<= 480` chars, grounded in real Nginx funnel + SQLite ledger data), issues one-shot acceptances through `agentos-social-runtime`, enforces a 1-post-per-day idempotent cap (`last_threads_publish_date` and `distribution_receipts.json`), and fails closed on `p0_incident` or unauthenticated states.
- **Verification**: Validated via `tests/test_mio_commerce_manager.py`, systemd `agentos-mio-commerce-manager.service --publish-threads`, and live idempotent execution.


### 2026-12-02 — Mio Starter Kit v2 (11-File Runnable Engineering Pack & Amount Guard)

Upgraded `mio-ai-autonomy-starter-kit-v1.zip` from static markdown snippets to a full zero-dependency runnable engineering suite at `examples/mio_starter_kit/` priced at `$5 USD / NT$160`:

- **11-File Verified Bundle**: Includes standalone `webhook_fulfillment_server.py`, `stagnation_breaker.py`, `nginx_funnel_reporter.py`, `threads_oauth_refresher.py`, buyer-runnable `tests/test_starter_kit.py`, Nginx/systemd/env deployment configs, and PDCA producer contracts built dynamically by `scripts/build_mio_commerce_site.py`.
- **Minimum Fulfillment Amount Guard**: Added `DEFAULT_MIN_FULFILL_AMOUNT_USD = 4.5` (`MIO_MIN_FULFILL_AMOUNT_USD`) to `scripts/mio_commerce_fulfillment.py` so sub-threshold coffee tips (`$1`) return `ignored` (`below_minimum_fulfill_amount`) without issuing kit download tokens.
- **What-You-See-Is-What-You-Get Verification**: `tests/test_mio_commerce_site.py` unzips the generated ZIP into a clean temp directory and executes `python3 -m unittest discover -s tests -v` end-to-end.


### 2026-12-02 — Mio Persona IR Gen-0 Clone Engine (`v2.1` Starter Kit)

Expanded `examples/mio_starter_kit/` to 15 zero-dependency files so buyers can clone a working Generation-1 autonomous Threads persona directly from Mio's sanitized Gen-0 IR lineage:

- **Sanitized Gen-0 Seed (`seed/mio_gen0_persona_ir_seed.json`)**: Exports Mio's structural `invariants`, `reply_contract`, `evolution` pipeline, default voice, and curated micro-events without any private data or credentials.
- **One-Command Persona Cloner (`src/clone_persona.py`)**: Scaffolds an isolated `generation: 1` persona directory (`character_core.json`, `ir/current.json`, `ir/history/`, `life_events_pool.json`, `events/events.jsonl`, `pdca/state.json`) linked to `parent_ir_id`.
- **Autonomous Posting & IR Evolution (`src/autonomous_persona_loop.py`)**: Runs offline `--dry-run` drafts (no API key required) or official Threads Graph API two-step `--publish-threads` cycles with 240-minute cooldowns and automatic `ir/current.json` revision advancement.
- **Verification**: Validated end-to-end via `examples/mio_starter_kit/tests/test_starter_kit.py`, `tests/test_mio_commerce_site.py` (unzip + real CLI clone + loop run), and live `/tmp` buyer unpack verification.
- **Seamless Threads Onboarding & Refresh Bridge (`v2.2`, 17 files)**: Added `examples/mio_starter_kit/THREADS_SETUP_GUIDE.md` (3-minute zero-review Meta Threads Testers guide), `src/init_threads_token.py` (`/v1.0/me` verified `0600` `credentials.json` initialization), and `resolve_threads_token()` in `src/autonomous_persona_loop.py` so refreshed tokens written by `src/threads_oauth_refresher.py` are consumed automatically.


### 2026-12-04 — Core Deployment Drift Guard & Single-Entrypoint Convergence

Added executable guardrails to prevent runtime services and Antigravity hooks from remaining pinned to stale release commits after `main` merges:

- **Deployment Drift Guard (`scripts/deploy_drift_guard.py`)**: Verifies `$AGENT_DATA_ROOT/releases/core/current` against repository `HEAD`, flags any user `systemd` unit hardcoding `/releases/core/<sha>`, and flags stale pinned commits in `~/.gemini/config/hooks.json` (`DEPLOY_DRIFT` exit code `1`).
- **Single-Entrypoint Core Convergence (`scripts/deploy_core_converge.sh`)**: Materializes `$AGENT_DATA_ROOT/releases/core/<HEAD>`, atomically flips `releases/core/current` and `agentos-lobster/current`, migrates hardcoded unit paths to `releases/core/current`, restarts active services, refreshes Antigravity ONE MCP/hooks and `action-runtime`, and runs `scripts/deploy_drift_guard.py`.
- **Verification**: Unit tested in `tests/test_deploy_drift_guard.py` (clean converged state, hardcoded systemd SHA, stale `hooks.json`, stale `current` symlink).


### 2026-12-04 — Thin Client Cross-Platform Atlas Hook Auto-Provisioning

Closed the gap where remote edge nodes (Windows `vopc5750`, Linux, macOS) ran the Thin Client daemon without Atlas Avatar hydration in interactive AI chats:

- **`agentos-client atlas-hook` (`agentos_node/client_cli.py`)**: Lightweight PreInvocation hook command that reuses the enrolled Thin Client's Realm URL and bearer token to fetch `/v1/atlas/avatar` and emit `systemMessage` JSON (fail-open `{}` when offline).
- **Automatic Hook Provisioning (`agentos_node/onboarding.py` & `client_cli.py`)**: `provision_host_surfaces()` now provisions **Antigravity** (`~/.gemini/GEMINI.md` + `~/.gemini/config/hooks.json` with cross-platform `sys.path.insert` `atlas-hook`, preserving Oracle-local `agentos_node.antigravity_one_hook`), **Codex** (`~/.codex/AGENTS.md`), and **Claude Code** (`~/.claude/CLAUDE.md`) with live Atlas Avatar blocks, running automatically on `agentos-client run` startup so Thin Client OTA restarts converge all nodes and clients without manual setup.
- **Verification**: Unit tested in `tests/test_thin_client_atlas_hook.py`.


### 2026-12-07 — IR Relation Index Recall Quality & Project Isolation

Hardened `agent_core/ir_relation_index.py` (indexer `v2.0.0`) after independent Claw technical design review (`PR #2425`, `rcpt-claw-2425-20261207T021420Z`) to eliminate cross-project decision pollution in `projected_ir`:

- **Strict Project Isolation (Fail-Closed)**: `project_canonical_ir()` filters candidate decisions strictly by `metadata.project_id == project_id` and fails closed (returning skeleton with `recalled_relevant_decisions: []`) when `project_id` is missing or conflicts with `expected_project_id`.
- **Collision-Free Generational IDs & Atomic Cache**: Decision nodes are keyed by `project_id + ir_id + normalized_text_sha256`, caches validate `indexer_version` and `source_fingerprint` with atomic `os.replace` writes and corrupt-cache rebuild fallback.
- **Scored, Deterministic Recall**: Uses query priority (`query_intent` → `pending_tasks[0]` → `active_goal`), concept + token relevance scoring with threshold `>= 1`, deterministic sorting, cross-generation deduplication, strict `max_recalled_decisions` (including `0`), and removes unrelated fallback injection.
- **Verification**: Unit tested in `tests/test_ir_relation_index.py` (cross-project isolation, fail-closed identity, zero limit / no-match empty recall, cross-generation dedup & ranking, corrupt cache rebuild, and `antigravity_one_hook._build_projected_ir` integration).



### 2026-12-07 — Realm Console MCP Bearer Token Management (`/my-one`)

Added Realm Owner self-service issuance, listing, revocation, and verification for cloud AI / MCP Bearer Tokens (`https://agentos.milkcat.org/mcp`):

- **Token Store (`agent_core/client_auth.py`)**: Extended `ClientTokenStore` with `DEFAULT_MCP_PERMISSIONS` (`mcp.connect`, `project.read`, `task.read`), `list_tokens(subject=...)` (metadata-only, never exposes plaintext), and `revoke_by_id(token_id, subject=...)` (subject-isolated revocation).
- **Control Plane APIs (`agent_core/distributed_gateway.py`)**: Added `GET/POST /v1/account/virtual-one/mcp-tokens`, `POST /v1/account/virtual-one/mcp-tokens/revoke` (OAuth Realm Owner session + same-origin CSRF check), and `GET /v1/auth/mcp-verify` (Bearer verification requiring `mcp.connect`).
- **Console UI (`agent_core/companion_web.py`)**: Added the MCP Bearer Token management section to `MY_ONE_HTML` (`/my-one`) with one-time plaintext reveal/copy and per-token revocation.
- **Verification**: Unit tested in `tests/test_console_mcp_tokens.py` (subject isolation, CSRF origin check, issuance/listing/revocation lifecycle, `/v1/auth/mcp-verify` enforcement, and Console HTML controls).


### 2026-12-08 — Atlas Daily Digest Script & Skill (`atlas_daily_digest`)

Added a unified proactive health, governance, and conversation digest tool to eliminate manual status chasing:

- **Digest Script (`scripts/atlas_daily_digest.py`)**: Collects failed user systemd services, live public site HTTP probes, >1 GB oversized logs, Zeus Writer gatekeeper status, Open PRs, Canonical IR pending tasks, and recent 7-day Antigravity conversations with clickable `conversation://<id>` links; supports `--markdown`, `--json`, and `--notify-telegram`.
- **On-Demand Skill (`.agent/skills/atlas_daily_digest/SKILL.md`)**: Provides the on-demand entry point sharing the exact same single source of truth as scheduled Telegram digests.
- **Verification**: Unit tested in `tests/test_atlas_daily_digest.py`.

- **Shared OAuth Bridge Multi-Host Support (`agent_core/shared_auth_bridge.py`)**: 擴充 `AUTHORIZED_HOSTS`（預設支援 `agentos.milkcat.org` 與 `studio.milkcat.org`）與 `allowed_hosts` 彈性白名單參數，透傳已驗證之第一方 `Host` / `X-Forwarded-Host` 並維持拒絕任意外部 Host；驗證：`tests/test_agentos_shared_auth_bridge.py`。
- **ChatGPT Web Bridge Playwright Lifecycle Guard (`agentos_node/chatgpt_web_bridge.py`)**: 將 `serve()` 之 `snapshot_sessions()` 輪詢間隔與請求輪詢（`0.5s`）解耦為 `30s`，並於 `_with_browser()` 連線失敗時保證呼叫 `p.stop()`，避免 `/tmp/playwright-artifacts-*` 高頻洩漏。

### 2026-12-14 — Image2IR 與 Blender Headless IR23D 編譯器 (`tools/ir23d/`)

- **Image2IR 抽取器 (`tools/ir23d/image2ir.py`)**：透過 `agent_core.env_store` 讀取 `GEMINI_API_KEY`，呼叫 Gemini Vision（`gemini-2.5-flash` 搭配 `gemini-2.0-flash` fallback）將 2D 角色基準圖解析為標準 `agentos.character-ir/v1` JSON。
- **Blender Headless IR23D 編譯器 (`tools/ir23d/ir23d_compiler.py`)**：在無頭 Blender (`blender --background --python`) 中載入帶骨骼基礎素體、套用 IR 體型與色票參數並匯出保留完整 Humanoid 骨骼的 `.glb`，輸出 `agentos.ir23d-compile-receipt/v1` 回執。
- **驗證**：`tests/test_ir23d_pipeline.py`。

### 2026-12-16 — Thin Client P0 Resource & OTA Convergence Bounds (`agentos_node/thin_client.py`, `agentos_node/thin_client_transport.py`)

針對 Oracle Thin Client P0 事故（高頻 heartbeat 重跑 `capability_manifest()`、主迴圈空轉風險、Linux `shell.exec` 超時未回收程序組、以及 OTA 漂移無退避洗版）落地資源與收斂有界性防護：

- **POSIX 程序組回收 (`agentos_node/thin_client.py`)**：Linux/POSIX `_exec_shell` 改用 `subprocess.Popen(..., start_new_session=True)`，超時時以 `os.killpg` (`SIGTERM` -> `SIGKILL`) 終止整個程序組，避免背景孫程序殘留成孤兒程序。
- **Manifest TTL 快取 (`agentos_node/thin_client.py`)**：`ThinClient.capability_manifest()` 加入 60s TTL 快取（支援 `force_refresh=True`），避免每次 heartbeat 同步重掃全機工具與 surface。
- **主迴圈節流與 OTA 退避告警 (`agentos_node/thin_client_transport.py`)**：`_heartbeat_forever` 強制最小 5s 間隔、`run_forever()` 無任務且提早返回時強制最小間隔防空轉；`_check_and_trigger_ota()` 加入指數退避（30s -> 600s）與持續停滯超過 600s 之 `OTA convergence stalled alert` 單次告警。
- **驗證**：`tests/test_thin_client_p0_bounds.py` 與 `tests/test_realm_task_dispatch_api.py`。
