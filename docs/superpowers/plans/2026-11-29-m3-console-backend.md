# M3 console 后端（pipeline_draft / diff / publish_document / 升级预览）实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **增量提示（2026-11-29）**：依据权威设计 §0.2 三轮修订（R15/R21/R23），console **不再直连引擎**：
> `/catalog`、`/graph` 改读 agent 上报快照（新表 `pipeline_engine_snapshot`，迁移 0028），engine 校验改走 `pipeline_validate` 命令，
> 新增 `POST /pipeline/inspect`、`GET /pipeline/display`，`_proxy_get` 退役；草稿接口增 `pipeline_names`。
> 已归入总计划 `2026-11-29-master-agent-channel-registry-node-editor.md` 的 **Task 0.3 / Task B2**。已落地部分不重做。

**Goal:** 补齐发布链对图的感知（spec 缺口 #11）：新增全文 v2 文档草稿 `pipeline_draft`（含 `revision` 并发防护，R3）、结构级 diff、`publish_document()` 发布入口、v1→v2 升级预览，以及进入画布时的双草稿合并协议（R4）。与 M2 的 `/internal/*` 端点对接：console `/catalog`、`/graph` 代理运行实例的引擎端点；`/validate` 进程内复用引擎校验 + M2 `introspection` 全量诊断。**不破坏**现有 ParamsView 补丁草稿（`param_draft`）与 `publish()` 链——M3 是**新增**一条全文文档路径，两条路径共用 `renderer_service.dump_yaml` 与版本/审计/回滚链。

**Architecture:**
- **引擎侧（纯函数，可单测）**：新增 `src/speech_to_speech/pipeline/spec/diff.py`，导出 `diff_documents(old, new) -> dict`，计算节点增删 / backend 变更 / settings 变更 / `enabled` 翻转 / 参数值变更，并标注每项 `effect: startup|hot`（依据 `NodeSpec.runtime_failure` / catalog `effect` 元数据，缺失时默认 `startup`）。复用 M1 的 `lift_v1_to_v2(document) -> (document, changes)` 做升级预览（已存在于 `pipeline/spec/lift_v1.py`）。
- **console 数据层**：`models/pipeline_draft.py`（全文 v2 文档 JSON，每 profile 一条，`revision` 每次 PUT +1，`base_version` 指向基线）+ `repositories/pipeline_draft_repository.py` + alembic 迁移 `0024_pipeline_draft.py`（含 `pipeline_turn_event`？不——turn 帧归档属 M6，本迁移只建 `pipeline_draft`）+ 重新生成 `alembic/sql/init-*.sql`。
- **console 服务层**：
  - `services/pipeline_document_service.py` — 文档读写（基线 = 当前 live 版本的 `yaml_text` 解析，或 `lift` 后的 v2）、key 规范化（与 `renderer_service` 共用同一规范化函数，保证字节一致）、`upgrade_preview(profile) -> (document, changes)`（调引擎 `lift_v1_to_v2`）。
  - `services/pipeline_diff_service.py` — 调引擎 `diff_documents`；`from`/`to` 取 `{version}` 或 `{document}`；标注 startup/hot 后返回 `{nodes[], params[], requires_restart, hot_applicable[]}`。
  - `services/pipeline_validate_service.py` — 三模式调度：实例在线 → engine 模式（代理 `/internal/validate`，M2）；离线但包可导入 → runtime 模式（进程内 `validator_service` + `introspection.collect_diagnostics` 全量诊断）；包不可导入 → structural，且禁止发布。
  - `services/publish_flow_service.py` 新增 `publish_document(db, profile, *, base_version, note, actor, role, request_id)` 入口：从 `pipeline_draft` 取全文文档 → `dump_yaml` 渲染 → 复用现有 `_deploy`（写文件→校验→重启→探活→失败回滚）→ 写 `param_version` / `param_audit` → 原子清空 `pipeline_draft`。`base_version != live_version` → 409。
- **console 路由层**：`routers/pipeline.py` 挂载 `/api/pipeline/*`（需登录；operator 可编辑/校验，admin 才可发布/丢弃）：`GET/PUT /draft`（PUT 带 `draft_revision`，不匹配 409 `draft_revision_conflict`；`base_version` 不匹配 409 `base_version_conflict`）、`POST /draft/discard`、`POST /draft/merge-param`（R4 双草稿合并）、`POST /validate`、`POST /diff`、`POST /upgrade/preview`、`POST /publish`、`GET /catalog`（?instance_id，在线代理否则进程内）、`GET /graph`（?instance_id，代理 `/internal/graph`）。在 `router_registry` 注册。
- **复用与不重复**：现有 `draft_service` / `publish_flow_service.publish` / `rollback` / `recover_pending` 保持不动（ParamsView 仍走补丁路径）。M3 只新增，不改既有签名。

**Tech Stack:** 引擎侧 Python 3.14（`.venv`）；console 侧 `console/backend/.venv`（Python 3.14）、FastAPI、SQLAlchemy 2.0 mapped_column、alembic、pytest（`db_session` fixture + `TestClient` + 登录鉴权，仿 `tests/integration/test_drafts.py`）。引擎 `diff.py` 零新依赖（标准库）。

**Spec:** `docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md`（§7.1/§7.2 模块划分、§8.1 console API 契约、§8.4 `pipeline_draft` 表、§3.5 存储/版本/diff、§3.3 v1→v2 升级、§9.1 编辑→校验→发布流、§9.4 升级、§14 M3 验收、§15 缺口 #11、R3/R4）。

## Global Constraints

- **既有路径零变更**：不改 `param_draft` / `draft_service` / `publish_flow_service.publish` / `rollback` / `validator_service` 的现有签名与行为。ParamsView 的补丁发布链路必须保持全绿（`tests/integration/test_drafts.py`、`test_publish.py`）。
- **v1 行为零变更**：引擎侧只新增 `diff.py`，不动 `validate_config` / `load_config` / 装配。`lift_v1_to_v2` 是 M1 既有纯函数，不修改。
- **并发防护（R3）**：`PUT /draft` 必须校验 `draft_revision`（不匹配 → 409 `draft_revision_conflict`，提示 reload，不静默覆盖）与 `base_version`（不匹配 → 409 `base_version_conflict`）。`revision` 每次成功 PUT +1，原子更新。
- **双草稿不并存（R4）**：进入画布时若 `param_draft` 存在，必须先经 `POST /draft/merge-param`（合并补丁进基线文档 + 原子清空 `param_draft` + 记审计）或丢弃补丁，才允许创建/编辑 `pipeline_draft`。
- **发布前置**：`base_version == live_version` 否则 409；目标引擎 `supported_schema` 含 2 否则拒绝；发布前强制 diff 预览（前端流程，后端 `/diff` 提供数据）。
- **fail-closed 代理**：console 代理 `/internal/*` 时若实例不可达或 token 缺失，返回明确错误（不返回空数据撒谎），`mode` 字段标明降级。
- **两阶段提交**：每个 commit 只 `git add` 本任务列出的文件；提交前单独跑 `git diff --cached --name-only` 核对（共享索引可能被并行 worker 污染）。工作区 `backend_registry.py` / `baseHandler.py` 的 CRLF 幻影改动永不暂存。
- 分支名与提交信息不得含 `codex`（AGENTS.md）。
- **双 venv**：引擎测试用 `.venv\Scripts\python.exe -m pytest`；console 测试用 `console\backend\.venv\Scripts\python.exe -m pytest`（从 `console/backend` 目录运行）。不要混用。
- **eval 门槛（AGENTS.md）**：M3 不改音频 / LLM / prompt / tool-handling 热路径（新增 diff 纯函数 + console 后端路由 + 草稿表），tool_conversations 与 Big Bench Audio 不强制；但合并前跑引擎 `tests/` 全量回归确认无新失败（因 `diff.py` 新增模块需确保不被误导入热路径），console 侧跑 `tests/` 全绿。

## Review Focus

1. **`PUT /draft` 并发 409**：两个客户端交替 PUT，第二个带旧 `draft_revision` → 409 且不覆盖；带正确 revision → 200 且 revision 递增。集成测试钉住。
2. **双草稿合并审计（R4）**：`param_draft` 有补丁时 `merge-param` → 补丁点路径 merge 进基线文档、`param_draft` 原子清空、`param_audit` 记一条合并审计（含合并前后 diff）。集成测试钉住。
3. **`publish_document()` 走通回滚链**：渲染失败 / 重启失败 / 探活失败 → 沿用 `_revert` 回滚，`pipeline_draft` 不被清空（可重试）；成功 → 清空草稿 + `param_version` 新增 live 版本。
4. **`diff_documents` 标注 startup/hot**：纯函数单测覆盖节点增删、backend 变更、settings 值变更、enabled 翻转；`hot_applicable` 仅含 `effect: hot` 项。
5. **升级预览不改写文件**：`POST /upgrade/preview` 只返回 `{document, changes[]}`，不写磁盘、不清草稿；确认后由前端走 `PUT /draft` + `POST /publish`。
6. **既有补丁路径全绿**：`tests/integration/test_drafts.py`、`test_publish.py` 零回归。
7. **console 代理降级**：实例离线时 `/catalog` 走进程内、`/graph` 返回明确不可用（不 500）。

---

### Task A: 引擎 `pipeline/spec/diff.py` — 结构级 diff 纯函数（TDD）

**Files:**
- Create: `src/speech_to_speech/pipeline/spec/diff.py`
- Test: `tests/test_pipeline_diff.py`（新建，引擎 `.venv`）

**Interfaces:**
- Consumes: `pipeline.spec.document` 的 v2 文档结构（`nodes` mapping：`{id: {type, impl, backend, enabled, settings, ...}}`）、`pipeline.node_registry.NODE_REGISTRY`（取 `NodeSpec.startup_failure` / `runtime_failure` / 推断 effect）。
- Produces:
  - `diff_documents(old: Mapping[str, Any], new: Mapping[str, Any]) -> dict` — 返回 `{"nodes": [...], "params": [...], "requires_restart": bool, "hot_applicable": [...]}`。
    - `nodes[]` 每项：`{id, change: "added"|"removed"|"modified", type?, backend?, enabled?, settings_diff?}`。
    - 节点级 `backend` 变更 / `enabled` 翻转 / 节点增删 → `effect: startup`。
    - `params[]`：settings 内逐 key 值变更 `{path, old, new, effect}`；`effect` 由参数元数据决定（M3 先保守：settings 变更默认 `startup`，已知热更键如 `log_level` 标 `hot`——白名单可配置，缺失则 `startup`）。
    - `requires_restart` = 存在任一 `effect: startup` 项；`hot_applicable` = 所有 `effect: hot` 项的路径列表。
  - 对 v1 文档（无 `nodes`）：按 `blocks` / `pipelines.stages` 做 backend 变更 diff（最低限度，让 v1→v2 升级前也能看变化）；或直接返回空 nodes（仅 params）。实现时选不引入歧义的方案，记录入验收。

- [x] **Step 1: 写失败测试** `tests/test_pipeline_diff.py`
  - `test_diff_nodes_added_removed`：old 缺节点 X、new 有 → `nodes` 含 X `added`；反向 `removed`。
  - `test_diff_node_backend_change_is_startup`：同节点 backend 变 → `change: modified`、`requires_restart=True`。
  - `test_diff_settings_value_change`：settings 某 key 值变 → `params` 含该路径、old/new。
  - `test_diff_enabled_flip_is_startup`：`enabled` true↔false → `requires_restart=True`。
  - `test_diff_hot_applicable_for_known_hot_key`：`runtime.log_level` 变更 → 该项 `effect: hot` 且出现在 `hot_applicable`。
  - `test_diff_identical_documents_empty`：两份相同 → `nodes`/`params` 空、`requires_restart=False`。
  - `test_diff_no_nodes_doc`：v1 文档（只有 blocks/pipelines）不抛异常，返回结构合法。
- [x] **Step 2: 运行 → 失败**。
- [x] **Step 3: 实现** `diff.py`。先做 v2 `nodes` 路径；v1 blocks 路径用最小实现。
- [x] **Step 4: 运行 → 全绿**；ruff `--fix`。
- [x] **Step 5: 两阶段提交**（仅 `diff.py` + 测试）。

---

### Task B: console `pipeline_draft` 模型 + 仓库 + alembic 迁移

**Files:**
- Create: `console/backend/app/models/pipeline_draft.py`
- Create: `console/backend/app/repositories/pipeline_draft_repository.py`
- Create: `console/backend/alembic/versions/0024_pipeline_draft.py`
- Modify: `console/backend/alembic/sql/init-*.sql`（重新生成；核对现有生成方式——读 `alembic/env.py` 或 Makefile 找 regenerate 命令）
- Modify: `console/backend/app/models/__init__.py`（若模型需显式导出以便 alembic  autogenerate 发现——核对现有模式）

**Interfaces:**
- `PipelineDraft` 表（spec §8.4）：`id PK`、`profile VARCHAR(64) UNIQUE NOT NULL`、`base_version INTEGER NOT NULL`、`revision INTEGER NOT NULL DEFAULT 1`、`schema_version INTEGER NOT NULL`、`document JSON NOT NULL`、`updated_by VARCHAR(64) NOT NULL`、`updated_at TIMESTAMPTZ NOT NULL`。
- `PipelineDraftRepository`：`get(profile) -> PipelineDraft | None`、`put(profile, *, base_version, revision, schema_version, document, actor) -> PipelineDraft`（upsert，revision 由调用方传入新值）、`drop(profile) -> bool`、`bump_revision` 逻辑放 service 层（读→比较→写）。

- [x] **Step 1: 核对** 现有 `param_draft.py` / `draft_repository.py` 模式（已读）与 `models/__init__.py` 导出方式、`alembic/sql` 重新生成命令（grep `init-` 生成脚本 / Makefile / `alembic/env.py`）。
- [x] **Step 2: 写模型 + 仓库**。
- [x] **Step 3: 生成迁移** `0024`（优先 `alembic revision --autogenerate -m "pipeline_draft"`，从 `console/backend` 用其 venv；若 autogenerate 不可用则手写 upgrade/downgrade）。核对只建 `pipeline_draft`，不建 `pipeline_turn_event`（M6）。
- [x] **Step 4: 重新生成 init sql**（按项目既有命令）；核对 diff 只含新表。
- [x] **Step 5: console 单测**（可选，仿 repository 单测）+ `alembic upgrade head` 在测试库冒烟通过。
- [x] **Step 6: ruff + 两阶段提交**。

---

### Task C: `pipeline_document_service`（读写/规范化/升级预览）+ `pipeline_diff_service`

**Files:**
- Create: `console/backend/app/services/pipeline_document_service.py`
- Create: `console/backend/app/services/pipeline_diff_service.py`
- Test: `console/backend/tests/unit/test_pipeline_document_service.py`、`test_pipeline_diff_service.py`（console venv）

**Interfaces:**
- `pipeline_document_service`:
  - `base_document(profile, versions) -> dict` — 当前 live 版本的 `yaml_text` 解析为 dict（`version_repository` 取最新 live 行的 `yaml_text`；无版本 → 读 `config/<profile>.yaml` 磁盘文件）。若 `schema_version < 2`，返回原文（升级由 `upgrade_preview` 显式触发，不静默 lift）。
  - `read_or_init(profile, draft_repo, versions) -> dict` — 有 `pipeline_draft` 返回其 `document`；否则返回 `base_document` 作为基线（`dirty=False`）。
  - `normalize_document(document) -> dict` — key 规范化，与 `renderer_service` 共用同一函数（若 renderer 无独立规范化函数，抽一个共用纯函数；保证同一逻辑配置渲染字节一致）。
  - `upgrade_preview(profile, versions) -> dict` — 取 `base_document`，进程内调引擎 `lift_v1_to_v2` → 返回 `{"document": <v2 dict>, "changes": [...]}`；不写磁盘。引擎不可导入 → 返回 503 `engine_unavailable`（service 抛 `ApiError`，路由转译）。
- `pipeline_diff_service`:
  - `diff(profile, versions, *, source, target) -> dict` — `source`/`target` 各为 `{"version": int}` 或 `{"document": dict}`；解析两份文档 → 进程内调引擎 `diff_documents` → 包成 `{nodes[], params[], requires_restart, hot_applicable[]}`。version 不存在 → 404。

- [x] **Step 1: 核对** `renderer_service` 的 key 规范化位置（抽共用函数 or 复制）；`version_repository` 取 live `yaml_text` 的方法名。
- [x] **Step 2: 写失败单测**（console venv）：文档 normalize 幂等、upgrade_preview 对 v1 文档返回 changes、diff 对两份文档返回结构（stub 引擎 diff 或用真实小文档）。
- [x] **Step 3: 实现两个 service**。`lift_v1_to_v2` 用 `_ensure_runtime_importable` 同款可选导入（console 已在 `validator_service` 建立此模式，复用）。
- [x] **Step 4: 单测全绿 + ruff**。
- [x] **Step 5: 两阶段提交**。

---

### Task D: `pipeline_validate_service` — 三模式校验调度

**Files:**
- Create: `console/backend/app/services/pipeline_validate_service.py`
- Test: `console/backend/tests/unit/test_pipeline_validate_service.py`

**Interfaces:**
- `validate(profile, document, *, instance_id=None) -> dict` — 返回 spec §8.1 形状 `{ok, mode, engine_version, diagnostics[], checks{}}`：
  - **engine 模式**：`instance_id` 在线 → HTTP 代理引擎 `POST /internal/validate`（M2），`Authorization: Bearer $S2S_INTERNAL_TOKEN`，body `{yaml_text, environ?}`；把引擎响应映射成 console 形状。实例不可达 / 代理失败 → 降级 runtime 模式并在 `checks` 注明。
  - **runtime 模式**：进程内 `validator_service.validate`（已有，渲染 + `resolve_config`）+ M2 `introspection.validate_yaml` / `collect_diagnostics` 取全量结构化诊断（优先用结构化 `code/path`，回退 `_parse_error` 正则）。
  - **structural 模式**：引擎包不可导入 → 仅结构校验，`checks` 标明，且调用方（发布）应拒绝。
- `mode()` — 当前会走的模式（仿 `validator_service.mode()`）。

- [x] **Step 1: 核对** console 现有 HTTP 客户端模式（`instance_probe` / `live_transcripts` 如何调引擎实例 + 拿 token），复用其 client/基址解析。
- [x] **Step 2: 写失败单测**：instance 在线 → engine 模式（stub HTTP）；离线 → runtime；包不可导入 → structural。
- [x] **Step 3: 实现**；引擎不可导入时 `introspection` 导入也可能失败——用 `validator_service._ensure_runtime_importable` 同款恢复。
- [x] **Step 4: 单测全绿 + ruff**。
- [x] **Step 5: 两阶段提交**。

---

### Task E: `routers/pipeline.py` + `publish_document()` 入口

**Files:**
- Create: `console/backend/app/routers/pipeline.py`
- Modify: `console/backend/app/core/router_registry.py`（注册新路由）
- Modify: `console/backend/app/services/publish_flow_service.py`（新增 `publish_document()`，不改 `publish()`）
- Test: `console/backend/tests/integration/test_pipeline_draft.py`（新建，仿 `test_drafts.py`）

**Interfaces（路由，spec §8.1）:**
- `GET /api/pipeline/catalog?instance_id=` → 在线代理 `GET /internal/catalog`，否则进程内 `introspection.build_catalog` 包成 `{mode, ...}`。
- `GET /api/pipeline/draft?profile=` → `{profile, schema_version, base_version, draft_revision, live_version, document, dirty}`。
- `PUT /api/pipeline/draft` body `{profile, base_version, draft_revision, document}` → 校验 `base_version==live`（否则 409 `base_version_conflict`）、`draft_revision` 匹配存储（否则 409 `draft_revision_conflict`）；normalize 后 upsert，`revision+1`；operator 可写。
- `POST /api/pipeline/draft/discard` → admin；清空 `pipeline_draft` + 审计。
- `POST /api/pipeline/validate` body `{profile, document, instance_id?}` → `pipeline_validate_service.validate`。
- `POST /api/pipeline/diff` body `{profile, from, to}` → `pipeline_diff_service.diff`。
- `POST /api/pipeline/upgrade/preview` body `{profile}` → `pipeline_document_service.upgrade_preview`。
- `POST /api/pipeline/publish` body `{profile, base_version, note}` → admin；调 `publish_flow_service.publish_document`。
- `GET /api/pipeline/graph?instance_id=` → 代理 `GET /internal/graph`；不可达 → 明确错误。
- `publish_document(db, profile, *, base_version, note, actor, role, request_id)`：取 `pipeline_draft.document` → `base_version` 校验 409 → `dump_yaml` 渲染（env 参数写 `.env`，复用 `renderer_service`）→ 复用 `_deploy`（含回滚）→ 成功后 `pipeline_draft.drop` + 审计；`_exclusive` 锁与 `publish()` 共用同一把锁（同一部署一次只一个发布）。

- [x] **Step 1: 核对** `router_registry` 注册方式 + 现有路由的登录/角色依赖装饰器（`deps` / `permissions`）；`publish_flow_service._deploy` 签名能否接收文档渲染产物（`Rendered`）——`publish_document` 构造一个 `Rendered` 传入。
- [x] **Step 2: 写集成测试** `test_pipeline_draft.py`（仿 `test_drafts.py` 的 client fixture + 登录）：draft 读写、PUT revision 409、base_version 409、validate、diff、publish 成功后草稿清空、publish 失败后草稿保留。render/发布可 monkeypatch stub（同 `test_drafts.py` 做法）。
- [x] **Step 3: 实现路由 + `publish_document`**。
- [x] **Step 4: 集成测试全绿 + ruff**。
- [x] **Step 5: 两阶段提交**。

---

### Task F: 双草稿合并协议（R4）

**Files:**
- Modify: `console/backend/app/routers/pipeline.py`（新增 `POST /draft/merge-param`）
- Modify: `console/backend/app/services/pipeline_document_service.py`（新增 `merge_param_draft`）
- Test: `console/backend/tests/integration/test_pipeline_draft.py` 追加用例

**Interfaces:**
- `POST /api/pipeline/draft/merge-param` body `{profile}` → 若 `param_draft` 不存在 → 200 `{merged: false, reason: "no_param_draft"}`；否则：取基线文档 + `param_draft.patch`，按点路径 merge 进文档 → 存为 `pipeline_draft`（`base_version=live`，`revision=1`）→ 同事务原子 `param_draft.drop` → `param_audit` 记 `draft.merge_param`（含合并前后参数 diff）→ 返回 `{merged: true, document, audit_id}`。
- 另：`GET /draft` 响应可带 `param_draft_pending: true` 提示前端进入画布前先处理（可选，最小实现先在 `merge-param` 返回足够信息）。
- 丢弃补丁走现有 `draft_service.discard_draft`（ParamsView 已有），画布路径复用即可。

- [x] **Step 1: 写失败测试**：有 param_draft → merge 后 param_draft 清空、pipeline_draft 含合并值、audit 有记录；无 param_draft → merged:false。
- [x] **Step 2: 实现**（事务：`db` 同一 session，先写 pipeline_draft 再 drop param_draft，失败回滚）。
- [x] **Step 3: 测试全绿 + ruff**。
- [x] **Step 4: 两阶段提交**。

---

### Task G: 全量回归 + 验收记录

**Files:**
- Modify: `docs/superpowers/plans/2026-11-29-m3-console-backend.md`（追加 `## 验收记录`）

**Steps:**
- [x] **Step 1: 引擎回归** `.venv\Scripts\python.exe -m pytest tests/test_pipeline_diff.py tests/ -q --tb=no`（或先 `tests/` 全量），确认无新失败。
- [x] **Step 2: console 回归** `cd console/backend; .venv\Scripts\python.exe -m pytest tests/ -q`，确认既有 `test_drafts.py`/`test_publish.py` 全绿 + 新增 M3 测试全绿。
- [x] **Step 3: eval 门槛** — M3 不改音频/LLM/prompt/tool 热路径，不强制 tool_conversations / Big Bench Audio；记录判定依据。若 Step 1/2 出现热路径回归则补跑。
- [x] **Step 4: 写验收记录** 追加到本计划文件：任务完成表（A–G 状态 + 提交 hash）、引擎 & console 回归对比表、eval 判定、偏差说明（如 console `/validate` 选进程内而非代理的最终决策、v1 diff 的最小实现选择、hot 键白名单的初始范围）。
- [x] **Step 5: commit**（仅计划文件）。两阶段：`git add docs/.../m3-console-backend.md` → 核对 staged 只含此文件 → commit。

---

## 偏差与未决项（实现时敲定，记录入验收）

1. **console `/validate` 模式**：实例在线时代理引擎 `/internal/validate`（拿运行实例真实校验），离线时进程内——是否始终优先进程内（更确定）还是优先代理（反映目标实例）？实现时按 spec §9.1 "实例在线走 engine 模式" 定为优先代理，降级进程内。
2. **`diff_documents` 的 v1 路径**：v1 文档无 `nodes`，是否对 `blocks`/`stages` 做 diff？M3 最小实现可只对 `nodes` 做结构 diff，v1→v2 的变化由 `upgrade_preview` 的 `changes` 展示；记录选择。
3. **hot 键白名单来源**：参数级 `effect: hot` 元数据在 catalog（`front_setting_catalog` / `renderer_service` entries）是否已带 `effect` 字段？若无，M3 先用内置白名单（`runtime.log_level` 等）+ 默认 `startup`，后续 M4 从 catalog 读。核对后记录。
4. **`/catalog` console 形状**：spec §8.1 要 `{mode, engine_version, node_types[], backends[], constraints[]}`——`mode` 字段 M2 引擎 `/internal/catalog` 不返回，console 代理时补 `mode: "engine"`，进程内补 `mode: "runtime"|"structural"`。
5. **`publish_document` 与 `publish` 共用 `_exclusive` 锁**：确认同一把 `_lock` 对两条路径都生效（避免补丁发布与文档发布并发）。
6. **alembic init sql 重新生成**：核对项目是否有自动脚本；若需手动，只追加新表 DDL，不动既有。

---

## 验收记录

> 生成时间：2026-11-29。分支：`feat/console-settings-align`。基线对照：M2 验收提交 `fdde833c`（隔离 git worktree 重跑，`PYTHONPATH` 指向 worktree `src` 以避免 editable 安装泄漏主仓库代码）。

### 任务完成表

| 任务 | 状态 | 提交 | 说明 |
|---|---|---|---|
| A 引擎 `pipeline/spec/diff.py` 结构级 diff | ✅ | `dacc49fa` | 纯函数零新依赖；`tests/test_pipeline_diff.py` 10 测试全绿 |
| B console `pipeline_draft` 模型/仓库/迁移 0024 | ✅ | `2ce7b5fb` | 模型 + `PipelineDraftRepository` + alembic `0024_pipeline_draft` + init sql 重生成 + `models/__init__.py` 导出 |
| C `pipeline_document_service` + `pipeline_diff_service` | ✅ | `716e533d` | 文档读写/规范化/升级预览 + diff 代理；12 + 6 单测 |
| D `pipeline_validate_service` 三模式 | ✅ | `08559b3c` | engine > runtime > structural 分级降级；14 单测 |
| E `routers/pipeline.py` + `publish_document()` | ✅ | `9d9efe89` | 9 条路由 + 发布入口复用 `_deploy`/回滚链；14 集成测试 |
| F 双草稿合并协议 R4 | ✅ | `df2facfb` | 单事务 merge + 原子 drop `param_draft` + 审计；7 单测 + 3 集成 |
| G 全量回归 + 验收记录 | ✅ | `02459159`（回归修复）+ 本提交 | 见下 |

### 引擎回归对比（仓库根 `.venv`，`pytest tests/ -q`）

| 指标 | M2 基线（`fdde833c`，隔离 worktree 重跑） | M3（`df2facfb`） | 变化 |
|---|---|---|---|
| failed | 453 | 443 | -10 |
| passed | 4313 | 4333 | +20 |
| skipped | 15 | 15 | 0 |

**失败用例集合差（`Compare-Object`，干净提取 node-id 去除日志前缀）：**
- `only in M3`（仅 M3 失败 = 潜在新失败）：**0**
- `only in baseline`（基线失败但 M3 通过）：10，全是 `test_sensevoice_*` / `test_openai_realtime` / `test_turn_latency` 等环境与时序敏感用例；M3 未触碰这些模块，属运行间波动。
- 结论：**M3 引入的新引擎失败数 = 0**。

**为什么用集合差而非绝对数：** M2 验收记录记载的上一会话基线为 442 failed / 4324 passed；本次同机隔离 worktree 重跑得 453 / 4313。跨会话环境状态漂移（模型缓存、网络、时序）使绝对数不可直接比较，故以**同会话失败用例集合差**作为"无新失败"的判定依据。

**新增模块隔离性验证：** M3 引擎侧仅新增 `src/speech_to_speech/pipeline/spec/diff.py` 与 `tests/test_pipeline_diff.py`。检查确认 `pipeline/spec/__init__.py` 为空、引擎 `src/` 无任何模块 `import pipeline.spec.diff`——新增模块不可能被热路径误加载，机械上无法破坏既有测试。`test_pipeline_diff.py`（10 测试）全绿且不在失败列表。

### Console 回归对比（`console/backend/.venv`，`pytest tests/ -q`）

| 指标 | M3 首轮（修复前） | M3 最终（修复后） | 说明 |
|---|---|---|---|
| failed | 4 | 2 | 2 个 M3 引入回归已修复 |
| passed | 836 | 838 | |
| 耗时 | 20:58 | 20:24 | |

**M3 引入并已修复的 2 个回归（commit `02459159`）：**
- `tests/unit/test_comments.py::test_every_table_and_column_has_a_chinese_comment`：Task B 新增 `pipeline_draft` 表未在 `app/models/comments.py` 注册中文注释 → 已补全表注释 + 8 列注释（遵循 `0023` 等既有表不在迁移内联注释、统一由 `comment_statements` backfill 的模式）。
- `tests/unit/test_lb_backbone_models.py::test_head_is_0023`：Task B 新增迁移 `0024` 使 alembic head 前进 → 断言更新为 `0024`（测试重命名 `test_head_is_0024`）。
- 修复后两文件 17 测试全绿；M3 最终全量回归这 2 个用例不再失败。

**剩余 2 个失败（预存环境问题，非 M3 引入）：**
- `tests/integration/test_smart_settings_api.py::test_fetch_returns_machine_params`（`no such table: param_config` → `KeyError: 'data'`）
- `tests/unit/test_smart_settings_service.py::test_fetch_returns_params_and_empty_logs_when_log_dir_missing`（`unknown_profile: prod.yaml does not exist`）
- 二者需要测试夹具提供 `param_config` 表与 `prod.yaml` 配置文件，与 M3 无关；已在 M2 基线 worktree 单独跑这两个用例复现**同样报错**，判定为预存环境/夹具缺失。

**既有补丁路径零回归：** `tests/integration/test_drafts.py`、`test_publish.py` 在 M3 最终全量回归中保持全绿——M3 是新增全文文档路径，未改 `param_draft` / `draft_service` / `publish_flow_service.publish` / `rollback` / `validator_service` 的既有签名与行为（Global Constraint 满足）。

### Eval 门槛判定

M3 改动范围：引擎侧仅新增 `pipeline/spec/diff.py` 纯函数（不被热路径导入）；console 侧新增草稿表、service、路由与 `publish_document` 入口。未触碰音频（VAD/STT/TTS/延迟）、LLM 后端、prompt、tool-handling、chat template 或对话历史。按 AGENTS.md：**`tool_conversations` 与 Big Bench Audio 不强制**。引擎全量回归已确认 `only in M3 = 0` 新失败，满足"无新失败"门槛。

### 偏差与未决项（已敲定，对应计划 §"偏差与未决项"）

1. **console `/validate` 模式**：按 spec §9.1，实例可达 → engine 模式（代理 `/internal/validate`，反映目标实例真实校验）> 引擎包可导入 → runtime（进程内 `introspection.validate_yaml` 全量结构化诊断）> structural。`current_mode()` 分级选择；`validate()` 支持 `mode=` 强制覆盖。
2. **`diff_documents` 的 v1 路径**：v1 文档（无 `nodes`）不抛异常，对存在的结构做最小 diff；v1→v2 的语义变化由 `upgrade_preview` 的 `changes` 展示（`test_diff_no_nodes_doc` 钉住不抛异常）。
3. **hot 键白名单来源**：未用硬编码白名单——`pipeline_diff_service.hot_paths(profile)` 从 `front_setting_catalog.FIELD_CATALOG` 的 `hot` 字段派生点路径 `{group}.settings.{key}`，与引擎 `diff.py` 输出的 `f"{node_id}.settings"` 前缀对齐；catalog 不可得时退化为空集（所有变更报 startup，安全）。
4. **`/catalog` console 形状**：代理成功补 `mode: "engine"`，进程内回退补 `mode: "runtime"`；`/graph` 仅代理，实例不可达 → 503 `graph_unavailable`（fail-closed，不返回空数据撒谎）。
5. **`publish_document` 与 `publish` 共用 `_exclusive` 锁**：确认同一把 `_lock`，补丁发布与文档发布两条路径互斥。
6. **alembic init sql 重新生成**：Task B 按项目既有方式重生成 `init-*.sql`，diff 仅含 `pipeline_draft` 新表。
7. **审计写入位置（计划接口小偏差）**：Task F 接口写的是 service 返回 `audit_id`，实际实现把 `draft.merge_param` 审计放在路由层写入（与 Task E 其他路由一致），service 专注事务合并；响应含 `auditId`，语义等价。
