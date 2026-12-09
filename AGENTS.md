# AgentOS — agentmanager Project Context

This repository is the **AgentOS logic/runtime root**. Mutable project state belongs in the configured data layer; runtime semantics, contracts, tests, governance, and automation live here.

## Required reading order

Before architecture or system-level changes:

1. `README.md` — current product goal and public architecture.
2. `docs/CURRENT_STATE.md` — canonical map of **Implemented / Verified / Research** capabilities.
3. `docs/AGENTOS_NODE.md` — responsibility/resource discovery contract for cross-project work.
4. `.agent/CONSTITUTION.yaml` and relevant governance/role sources when authority or policy is involved.

Do not rely on older memory/pulse-era documents as current architecture if they disagree with `docs/CURRENT_STATE.md` and executable evidence.

## Current architectural role

AgentOS currently contains, among other components:

- continuation-state reconciliation;
- persistent control-plane coordination;
- session lifecycle / handoff persistence;
- governance and capability responsibility resolution;
- resource/world-state registry;
- Realm cross-node execution surfaces;
- platform runtime drivers;
- operational evidence and drift guards.

The model-independent **Cognitive IR / zero-cost arbitrary model switching** layer is still research unless and until a repeatable benchmark proves it.

## Critical constraints

- Preserve Logic/Data separation: mutable user/project state must not be accidentally committed into the logic repository.
- Discover/resolve existing capability ownership before creating parallel infrastructure.
- Newer user intent must never be rolled back by stale snapshots, replay, or tool results.
- Evidence and tool results do not silently rewrite user intent.
- Claims in documentation must be backed by implementation paths; verified claims also need tests/evidence.
- **Capability does not imply authority.** A tool being available or a PR being mergeable does not authorize a protected-branch mutation.
- **Production runtime truth is node-authoritative.** For runtime parity/health claims, consume the runtime node's `agentos.execution-receipt/v1`. A ChatGPT/container sandbox DNS or HTTP probe must never override or substitute for Oracle/runtime-node evidence. DNS failure, local-service failure, source mismatch, and public HTTP failure must remain distinguishable in the receipt.
- **Centralized `.env` / Secret Governance (`agent_core/env_store.py`).** 所有 AgentOS 模組與子專案嚴禁直接讀取、寫入或硬編路徑存取 `.env` 檔案；所有環境變數與密鑰查詢／寫入必須統一透過 `agent_core.env_store`（`get_env` / `get_env_many` / `set_env` / `delete_env` / `list_env_keys`）或跨語言 CLI `scripts/agentos_env.py` 執行。
- **Real-Engine Demo / Trial Parity (展示與試用直連本體，嚴禁另造空殼).** 任何產品展示頁、線上試用（Trial）、Demo 或導購範例，必須直接呼叫被展示產品的真實核心引擎／程式碼路徑；嚴禁為了省事另寫簡化版平行實作（Shadow Demo）或由 LLM 腦補假輸出。若核心不支援唯讀／預覽模式，必須先擴充核心本身支援 `--dry-run` 或唯讀預覽介面。
- **First Principles Execution Mandate (第一性原理執行律).** 所有 Agent 與繼承 `core.root`（`.agent/roles/base_role.md`）的角色，在處理非 trivial 任務時預設套用 `first-principles-executor`（`.agent/skills/first-principles-executor/SKILL.md`）與 `first-principles-problem-solving`（`.agent/skills/first-principles-problem-solving/SKILL.md`）：先釐清可量測成功定義與限制，再進行 MECE/WBS 拆解與方案選型，最後執行、獨立驗收並沉澱知識，嚴禁未拆解問題本質即零碎修補。

## Systemic Engineering First — High-Risk Change Preflight

在變更 AgentOS 核心架構、Runtime、Executor、正式部署或治理權限前，**先盤點整體系統，再規劃，最後實作**。必須先確認既有能力、權限與資料流、所有相關副作用入口、已知及未知風險、完整修復計畫、回滾和驗收證據；不要因新發現一個局部問題便立即另建狀態機或繼續零碎修補。新發現的風險先回到整體模型重新審查。

- 狹義、低風險、可逆的修正採輕量審查，不強迫進行整個系統的重盤點。
- 高風險實作需以 **該 PR 中新增或更新的 preflight 紀錄**先完成盤點與獨立審查，再進入實作。常態核心變更得以獨立 Claw 技術審查搭配 ONE 可驗證審查回執（`agentos.independent-review-receipt/v1`）取代第二位人類技術審查；受保護分支合併、正式部署與根本權限／憑證／核心治理修訂仍保留明確人類授權。
- 每次「繼續」應延續目前治理階段，而非自動開始下一個程式修改。
- 「程式存在／CI 成功／已部署／實機與對抗驗收完成」屬不同證據層級，不得互相替代。
- CI 的紀錄格式檢查不能代替正式人工核准，也不能授予 ONE 或 Oracle 發布權限。

規格：`docs/governance/decisions/GOV-2026-11-22-001-systemic-engineering-first.md`；檢查器：`scripts/systemic_engineering_preflight.py`。

## Protected Branch Authority Rule

For `main`, `master`, and `release/*`:

1. agents may create branches, commits, tests, reviews, and pull requests;
2. agents may report a PR as `READY_FOR_MERGE`;
3. agents MUST then stop at `AWAITING_HUMAN_APPROVAL`;
4. CI success, mergeability, positive review, or a generic `continue` instruction are not merge authorization;
5. do not merge or directly push to a protected branch without a separate explicit human authorization event;
6. development repository writes must name an explicit non-protected branch; never rely on an API's omitted/default branch argument;
7. Core deployment authority, live acceptance, or evidence generation never grants repository publication authority;
8. GitHub provider-side protection for `main` is mandatory. AgentOS policy/CI without a provider ref fence is incomplete enforcement.

Evaluate the executable policy with:

```bash
python3 scripts/protected_branch_authority.py \
  --branch main \
  --actor-kind agent \
  --via-pull-request
```

The expected result without explicit human approval is `AWAITING_HUMAN_APPROVAL` and a non-zero exit status.

Provider-side acceptance is tracked separately and must prove that GitHub rejects a direct `main` push before mutation. See [`docs/governance/decisions/GOV-2026-08-27-001-protected-branch-authority.md`](file:///home/ubuntu/agentmanager/docs/governance/decisions/GOV-2026-08-27-001-protected-branch-authority.md).

## Traditional Chinese Mandate (正體/繁體中文鐵律)

依據使用者最高指示與 `.agent/CONSTITUTION.yaml` 之 `traditional_chinese_mandate` 條款（`level: immutable`）：
- **全系統所有輸出、對話回應、提示詞（System Prompts）、說明文件與代碼註解，嚴禁使用任何簡體中文**。
- 所有 AI 代理（包括 Antigravity、Codex、Claude 等）回應一律嚴格使用**繁體中文（台灣習慣用語，zh-TW）**。
- 違者視為嚴重違憲與治理失敗。

## Real-Engine Demo / Trial Parity Rule (展示與試用直連本體鐵律)

凡建立產品展示頁、線上試用（Trial / Sandbox）、導購互動頁或範例輸出時，必須嚴格遵守：

1. **禁止平行空殼（No Shadow Demo）**：嚴禁為了展示而另寫一套簡化版邏輯、獨立 LLM Prompt 或假資料生成器來「模擬」產品功能。
2. **強制直連本體引擎**：展示／試用服務必須直接 `import` 或呼叫被展示產品的真實核心模組／CLI（Single Source of Truth），確保使用者在試用頁看到的品質、欄位與邊界行為與實際出貨版本一致。
3. **唯讀預覽由本體提供**：若展示情境不能產生外部副作用（例如不可寫回使用者的 YouTube 頻道、不可改動正式資料庫），應在**產品本體**擴充唯讀預覽介面或 `--dry-run` 模式，再由展示層呼叫該介面，不得在展示層繞過本體。
4. **禁止腦補輸出**：若本體因外部限流、缺來源或失敗無法產出某項結果（例如無法取得字幕或分析失敗），必須誠實回報錯誤或明確標示來源限制，嚴禁由模型自行編造看似合理的假字幕或假數據充數。

## Documentation Reality Rule (Atomic Doc-Code Parity)

Architecture-sensitive implementation changes and code modifications MUST update at least one authoritative entry-point document in the same change set:

- `README.md`
- `docs/CURRENT_STATE.md`
- `ONBOARDING.md`
- `AGENTS.md`

Mio public-route smoke markers (`scripts/mio_public_route_smoke.py`, checked by the Mio Public Routes Diagnostic) match the live site navigation: `/personas/mio/` links out to Mio Room (`/mio-room/`), and the wardrobe (`/personas/mio/wardrobe/`) is linked from `/personas/mio/observer/`.

### Three Lines of Defense:
1. **First Line (Active Development & PDCA Lifecycle)**: "動 Code 必動 Doc，兩者為不可分割的原子操作"。Paw 的實作完成標準 (Definition of Done) 必須包含文檔同步；Claw 在 Check 階段主動執行工作區同步審計 (`python3 scripts/documentation_reality_guard.py --worktree`)，若代碼變更而文檔未動，直接裁定 `FAIL` 打回重做。
2. **Second Line (Pre-Commit Physical Hook)**: Git pre-commit hook 強制執行 `python3 scripts/documentation_reality_guard.py --staged`。任何未帶權威文檔更新的代碼暫存變更在提交時立即被物理攔截。
3. **Third Line (CI & Protected Branch Authority)**: GitHub Actions CI 執行 `python3 scripts/documentation_reality_guard.py --base origin/main`，拒絕任何文檔滯後的分支合併入 `main`。

Run:

```bash
python3 scripts/documentation_reality_guard.py --worktree
python3 scripts/documentation_reality_guard.py --staged
```

Treat a documentation-drift failure as an architecture regression, not optional cleanup.

## Two-Track Mind-Body Dual Parity Rule (身心合一雙軌律)

為了兼顧「憲法體制不可妥協之嚴肅性」與「產品創新探索必然之研發週期」，AgentOS 嚴格區分治理層與專案層之身心合一標準：

1. **軌道一：核心治理與體制層（Constitutional & Governance Track）**
   - **範圍**：`.agent/CONSTITUTION.yaml`、`AGENTS.md`、`.agent/roles/`、Agent Rules。
   - **標準**：**永恆零時差身心合一 (Strict Zero-Lag Immediate Parity)**。
   - **鐵律**：條文與代碼必須雙向同步。凡在憲法中宣示之守則，代碼層必須有物理守衛攔截（Guard/Hook/Fail-closed check），嚴禁空洞宣誓；動 code 必動 doc，文檔修改若無實裝代碼支撐亦屬違憲。由 `ConstitutionKeeperWorker` 與 `drift_guard.py` 實時裁決。

2. **軌道二：產品與專案研發層（Product & Feature Engineering Track）**
   - **範圍**：專案開發、新功能發想、PRD 架構、`agent-data/specs/*.md`、`docs/CURRENT_STATE.md`。
   - **標準**：**生命週期受控演進 (Lifecycle Controlled Evolution)**。
   - **允許發想先行**：允許專案存在研發孕育期（發想、架構設計、任務拆解早於代碼完工），但必須誠實受控：
     - 明確標示狀態：`proposed`（已發想/待立案）或 `in-progress`（實作中）；
     - 必須聲明 `owner`、`target_projects` 與清晰的待辦清單（`[ ]`）。
   - **絕對紅線 (Zero False Completion)**：
     - **嚴禁未落實卻標示完工**：凡標記為 `closed`、`implemented`、`verified` 之規格，必須完成項清零（0 open items）並具備實體代碼/驗證憑據。
     - 若宣稱完成但有未勾選項目或缺乏憑證，`scripts/spec_steward.py --check` 直接裁定 `FALSE_COMPLETION` 並阻斷。
     - 嚴禁無人維護之陳舊遊魂（超過 60 天無人推進之 proposed 規格強制標記警告）。

## Public Web Surface Machine-Readability Rule

Web surfaces created or materially changed by AgentOS MUST be classified before implementation as one of:

1. **public-discoverable** — intended to be found, shared, indexed, summarized, or understood by humans, search engines, link previewers, or AI agents;
2. **public-noindex** — publicly reachable but intentionally excluded from discovery/indexing;
3. **private/authenticated** — user-specific, administrative, sensitive, or access-controlled.

The reusable implementation owner is **`capability://web.static-index.render`**. Public web generators MUST resolve and invoke that capability; they MUST NOT independently embed another project-specific crawler/AI static-index implementation into application code.

For **public-discoverable** routes:

- Produce an `agentos.web-static-index/v1` input from the page/result's already-authorized public data and invoke `capability://web.static-index.render`.
- Serve the generated semantic HTML as the initial representation of the public route, or as a deterministic public summary/share route included in the product's discovery strategy. Client JavaScript may enhance the page but must not be the only source of its purpose or primary result.
- The static representation must contain a descriptive `<title>`, one meaningful `<h1>`, a concise textual summary, canonical URL, share metadata, correct robots intent, stable URLs, and correct HTTP status codes.
- Product code supplies page-specific data; the shared capability owns escaping, base semantic markup, crawler-facing metadata, and its render receipt. Do not fork/copy its template merely to customize a product.
- Structured data may be supplied only when it accurately represents the public page. Keep `robots.txt`, sitemap, canonical/noindex behavior, and route intent consistent.
- Do not expose private inputs, hidden state, account data, secrets, or internal diagnostics merely to improve discoverability.

For **public-noindex** routes, the same capability may be invoked with an explicit `noindex` robots policy when a machine-readable/shareable representation is useful. For **private/authenticated** routes, access control wins: do not create a public index artifact from private data.

**AI-friendly does not mean blanket training permission.** Content machine-readability and crawler authorization are separate controls. Search, archival, and AI-training crawlers may be allowed or denied independently through deployment policy. Optional conventions such as `llms.txt` may be added as hints, but they do not replace the static-index capability, semantic HTML, access control, or robots directives.

Acceptance for a public-discoverable route requires both the `agentos.web-static-index-receipt/v1` render receipt and a no-JavaScript fetch/inspection proving that a crawler can recover the route's title, primary heading, concise summary, canonical URL, and intended indexability.

## Public Web Surface Machine-Readability Rule

Web surfaces created or materially changed by AgentOS MUST be classified before implementation as one of:

1. **public-discoverable** — intended to be found, shared, indexed, summarized, or understood by humans, search engines, link previewers, or AI agents;
2. **public-noindex** — publicly reachable but intentionally excluded from discovery/indexing;
3. **private/authenticated** — user-specific, administrative, sensitive, or access-controlled.

The reusable implementation owner is **`capability://web.static-index.render`**. Public web generators MUST resolve and invoke that capability; they MUST NOT independently embed another project-specific crawler/AI static-index implementation into application code.

For **public-discoverable** routes:

- Produce an `agentos.web-static-index/v1` input from the page/result's already-authorized public data and invoke `capability://web.static-index.render`.
- Serve the generated semantic HTML as the initial representation of the public route, or as a deterministic public summary/share route included in the product's discovery strategy. Client JavaScript may enhance the page but must not be the only source of its purpose or primary result.
- The static representation must contain a descriptive `<title>`, one meaningful `<h1>`, a concise textual summary, canonical URL, share metadata, correct robots intent, stable URLs, and correct HTTP status codes.
- Product code supplies page-specific data; the shared capability owns escaping, base semantic markup, crawler-facing metadata, and its render receipt. Do not fork/copy its template merely to customize a product.
- Structured data may be supplied only when it accurately represents the public page. Keep `robots.txt`, sitemap, canonical/noindex behavior, and route intent consistent.
- Do not expose private inputs, hidden state, account data, secrets, or internal diagnostics merely to improve discoverability.

For **public-noindex** routes, the same capability may be invoked with an explicit `noindex` robots policy when a machine-readable/shareable representation is useful. For **private/authenticated** routes, access control wins: do not create a public index artifact from private data.

**AI-friendly does not mean blanket training permission.** Content machine-readability and crawler authorization are separate controls. Search, archival, and AI-training crawlers may be allowed or denied independently through deployment policy. Optional conventions such as `llms.txt` may be added as hints, but they do not replace the static-index capability, semantic HTML, access control, or robots directives.

Acceptance for a public-discoverable route requires both the `agentos.web-static-index-receipt/v1` render receipt and a no-JavaScript fetch/inspection proving that a crawler can recover the route's title, primary heading, concise summary, canonical URL, and intended indexability.

## Useful verification

```bash
python3 scripts/continuation_state.py --self-test
python3 -m unittest tests.test_continuation_state tests.test_control_plane -v
python3 -m unittest tests.test_protected_branch_authority -v
python3 -m unittest tests.test_production_parity_receipt -v
python3 -m unittest tests.test_role_reality tests.test_role_runtime -v
python3 scripts/documentation_reality_guard.py --worktree
python3 scripts/documentation_reality_guard.py --staged
```

## Git reporting

After pushing changes, report the remote/branch and latest commit hash.


## Growth Proof ownership

AgentOS has a fixed **Growth Auditor** responsibility. Executors perform work; the Closure Owner / Atlast keeps goals moving through execution -> acceptance -> close -> next work; the Growth Auditor independently evaluates whether accumulated validated experience caused later execution to improve.

Architecture-sensitive runtimes that reuse prior experience SHOULD emit Growth Auditor observations after acceptance. Mutable proof evidence belongs in `$AGENT_DATA_ROOT/growth-proof/ledger.json`; do not commit live evidence into this repository.

The Growth Auditor must classify conservatively:

- persistence/source experience alone is not self-growth;
- independent later reuse may qualify as G2;
- causal/measured before-vs-after uplift is required for G3;
- cross-boundary measured transfer may qualify as G4;
- G5 is longitudinal and must not be inferred from one event.

See `docs/GROWTH_AUDITOR.md` for the runtime contract.
