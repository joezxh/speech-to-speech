# 总计划：共享 Agent 通道 → 模型注册管理 → 基于 node 的 Pipeline 编辑器

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立 console↔pipeline 的唯一通信通道（全部经 s2s agent），在其上交付模型/服务注册管理，并把 pipeline 编辑器升级为基于 PipelineSpec v2 `nodes` 结构的节点级定制工具。

**Architecture:** console 单实例、pipeline 多实例；采集（实例→console）走 agent 上报 + console 快照，下放（console→实例）走 `param_machine_command` 命令队列 + 回执；console 与引擎之间零直连（唯一的进程内调用是纯库函数 `diff_documents` 与 runtime/structural 校验降级）。pipeline 文档是单一事实源，画布是文档投影。

**Tech Stack:** Python 3.12 / FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic v2 / Vue 3.4 + Pinia + Vue Flow + vue-i18n + ant-design-vue / Vitest / pytest。

**Specs:**
- `docs/superpowers/specs/2026-11-29-model-registry-console-integration-design.md`（注册管理，含 R1 种子 / R2 Agent 拓扑 / R3 服务注册）
- `docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md`（pipeline 编辑器权威设计，含 §0.2 三轮修订 R11–R23、§0.3 四轮修订 R24–R27 与 §5.6 关联链路）
- `docs/superpowers/specs/2026-11-29-pipeline-editor-node-based-revision-design.md`（node 编辑器修订方案：差距 G1–G12、目录 v2、关联链路 §4.4/§6.6、验收 S1–S14）
- `docs/superpowers/specs/2026-10-23-s2s-deployment-parameter-platform-design.md` §1.4 / §7.4（统一术语、读写边界、部署页 Tab 形态）

**本计划取代并合并：** `2026-11-29-model-registry-console-integration.md`（其 Task 1–6 即 Phase A）；`2026-11-29-m1…m5-*.md` 中已落地部分不重做，未落地增量归入 Phase B。

## 依赖关系

```
Phase 0  共享 agent 通道
  0.1 命令类型 + 回执等待 ─┬─→ 0.3 快照表与同步服务 ─→ B2 console 接线
  0.2 agent 采集器/命令处理 ┘        │
  0.4 SSE 中继（独立，可并行）        │
        │                            │
        ├──────────────→ Phase A 模型注册管理（A1 可先行；A3 起依赖 0.1/0.2）
        │                 A1 → A2 → A3 → A4 → A5 → A6 → A7
        │                            │
        └──────────────→ Phase B node 编辑器
                          B1 → B2 → B3 → B4 ─┬→ B5 ─┐
                                              │      ├→ B6
                                              └→ B7 ─┘
                                              ▲
                              A3 / A5 ────────┘（B7 需要 model_deployment、services、models 接口）
关联链路（R24–R27）：机器管理 ─「会话 pipeline」→ Pipeline 编辑器 ─检视器「关联」→ 部署参数页（四 Tab）
验收：A7 与 B6 各自全链（B6 覆盖 S1–S14）；Phase 0 无独立界面，由 A3/B2 的测试覆盖
```

## Global Constraints

- **零直连**：console 不得向 pipeline 发起 HTTP/SSE（`httpx` 直连引擎的代码全部移除）；允许的例外只有进程内导入纯函数（`diff_documents`）与 runtime/structural 校验降级。agent→本机 pipeline 走 `127.0.0.1` 回环 + `S2S_INTERNAL_TOKEN`。
- **单一事实源**：pipeline 文档（`pipeline_draft.document`）是唯一事实源；`position`/`edges` 永不入文档；前端不得硬编码主干顺序与连线（`TRUNK_ORDER`/`TRUNK_CARRIES` 必须删除）。
- **不改运行时加载链路**：ModelCard 与目录 v2 只做元信息导出；`nodes:` 的运行时装配不在本计划范围，编辑器须以 `assembles_nodes` + `NODE_NOT_ASSEMBLED` 如实呈现。
- **种子与同步**：种子只在表空时播种；同步 upsert 不得覆盖 `managed_status`/`managed_notes`；单台 agent 失败不清全局快照、不删除关联。
- **降级不阻断**：agent 离线/超时（上限 10 s）一律降级（runtime/structural、旧参数目录、种子快照），不得让既有功能报错；structural 模式禁发布。
- **命名**：参数 schema 键 `<config_prefix>.<raw_field>`；`attach` 用 `{node, point}`；诊断码保留已实现名 `COMPOSITION_DIARIZATION_NEEDS_STT`。
- **术语（R27，权威设计 §5.6.0）**：代码、注释、文案统一使用 机器（machine / `machine_id`）/ node 实例（`instance_id`）/ pipeline（`pipeline_name`）/ 服务节点（主干 `<role>` 或挂接 `<node_id>`）/ 部署参数 / 模型（`model_card_id`）；「节点」单独出现只指服务节点，「实例」只指 node 实例。i18n key 前缀：`machines.pipe.*`、`association.*`、`access.*`、`deploy.tab.*`、`pipeline.assoc.*`。
- **关联事实单一来源（R27）**：编辑器检视器「关联」分区、部署页四 Tab 的关联列只读 `assocOf(machine_id, pipeline_name)` 的结果（后端 `association_service` + 前端同构 viewmodel），任何视图不得自行 join `service_registry` / `model_deployment` / 文档投影。**页面顶部区块（经确认不需要，两个页面都不设）**：跳转链路条、关联关系图、上下文行、默认实例徽标、机器管理·部署参数快捷按钮；编辑器顶部只保留既有工具行（profile / pipeline / 实例选择器、刷新、校验、发布）。不新增 `AssocStrip` / `AssocGraph` 组件。
- **上下文只走路由查询串（R24/R26）**：`/console/pipeline?node=&pipeline=&inst=&sel=[&profile=]`、`/console/deploy?node=&tab=&node_id=&inst=&pipeline=`；不从全局 store 猜测上一次选择；非法值忽略不报错；`base_url` 只读且 console 不以它发起请求。
- **既有已批决策**：别名消歧专用字段优先（`init_chat_prompt` 赢 `instructions`、`qwen3_tts_speaker` 赢 `voice`）；operator 隐藏「保存为模板」；草稿保存 `draft_revision` CAS（409 不静默覆盖）；发布 `base_version == live_version`。
- **工程约定**：console API `{code,message,data}` 信封 + camelCase schema；权限码登记在 `console/backend/app/core/permissions.py`；迁移续 head（当前 `0025_pipeline_turn_event`，本计划依次 0026/0027/0028）；迁移后重新生成 `alembic/sql/init-*.sql`；双方言（sqlite/PG）；文案 zh-CN/en-US 双语。
- **AGENTS.md**：分支名/PR 标题不得含 `codex`；不提交构建产物；改动音频路径才需 Big Bench Audio eval（本计划不触碰音频热路径，SSE 中继为独立线程）。

## Review Focus

| 输入/条件 | 期望行为 | 覆盖任务 |
|---|---|---|
| agent 离线 / 命令 10 s 无回执 / 从未上报 | 目录与运行图读快照或返回降级来源；校验降级 runtime/structural；注册表用种子；既有页面不报错 | 0.3, A2, B2 |
| console 代码库全量搜索引擎直连 | `_proxy_get`、`_run_feed` 的 httpx 直连、`hot_update_service._forward` 直连均为 0 处 | A4, B2, 0.4 |
| 多机上报冲突 / 同步覆盖 | 合并以最新 `generated_at` 为准并记 drift；`managed_*` 不被覆盖 | A3 |
| `attach` 写入与主干投影 | 文档中只出现 `point`；画布节点/边全部来自 `catalog.trunk_order`/`trunk_wiring`/`attach`，源码无拓扑常量 | B3 |
| 切换 backend（voxcpm↔qwen3） | 弹出保留/将丢弃/补默认值清单；确认后引擎校验无 `PARAM_UNKNOWN` | B3, B4 |
| SSE 帧跨 `boot_id` / 重放不足 | agent 中继上报 `gap`；console 与前端语义不变（清空帧、重连带 `Last-Event-ID`） | 0.4 |
| 同一 patch 双字段 / 两分区 patch | 专用字段胜出；设置分区与热更分区 patch 互不含对方字段 | A6 |
| 机器列表「会话 pipeline」/ 实例链接（R24） | 进入编辑器时 URL 携带 `node`/`pipeline`/`inst`/`sel`；默认实例 = `ok` 且 `in_use` 最小（并列 id 最小）；无 ok 取第一个；无实例按钮禁用且编辑器 degraded 只读；刷新后上下文不变 | B7 |
| 编辑器 → 部署页「关联部署参数」（R25/R26） | 落点为参数 Tab 且只显示该服务节点对应参数组；非法 `node_id`、他机 `inst` 被忽略；四 Tab 均不自行 join 关联数据；只读项（`base_url`、模型卡片、采集值）无编辑控件 | B7 |
| 读写边界标注（R27） | 文档草稿显示「校验 + 发布」且含启动参数时清单标「需重启」；部署草稿显示推送链路；`effect=hot` 显示「会话热更」；两处文案不互相冒充 | B4, B7 |

---

# Phase 0 — 共享 agent 通道

### Task 0.1: console 命令类型与回执等待机制

**依赖：** 无
**Files:**
- Modify: `console/backend/app/services/machine_command_service.py`（`KINDS` :23、`TTL_BY_KIND` :28、`issue` :87）
- Create: `console/backend/app/services/command_waiter.py`
- Modify: `console/backend/app/routers/agent.py`（`POST /commands/{id}/report` :126 回执时唤醒等待方）
- Test: `console/backend/tests/unit/test_machine_command_service.py`（扩展）、`tests/unit/test_command_waiter.py`

**Interfaces:**
- Produces: 新命令类型 `pipeline_inspect`、`pipeline_validate`、`refresh_model_cards`、`refresh_model_deployments`、`verify_service`、`verify_model`、`sessions_update`；`TTL_BY_KIND["pipeline_validate"] = 30`，其余沿用 `DEFAULT_TTL_S`。
- Produces: `class CommandWaiter`：`async wait(command_id: str, timeout_s: float) -> dict | None`、`resolve(command_id: str, report: dict) -> None`（供回执路由调用；超时返回 `None`，不抛）。
- Consumes: 既有 `MachineCommandRepository`、`issue(db, machine_id, kind, ...)`。

- [ ] **Step 1: 写失败测试**：7 个新 kind 可 `issue`；非法 kind 仍被拒；`wait` 在 `resolve` 后返回回执、超时返回 `None`；重复 `resolve` 幂等；多等待方同 command 只唤醒一次。
- [ ] **Step 2: 运行 `cd console/backend && python -m pytest tests/unit/test_machine_command_service.py tests/unit/test_command_waiter.py -v`，确认 FAIL**
- [ ] **Step 3: 扩展 `KINDS`/`TTL_BY_KIND`；实现 `command_waiter.py`（进程内 `asyncio.Event` 注册表，console 单实例无需跨进程）**
- [ ] **Step 4: 回执路由调用 `CommandWaiter.resolve`（既有落库/审计逻辑不变）**
- [ ] **Step 5: 运行测试，确认 PASS；`python -m pytest tests/unit -q` 无回归**
- [ ] **Step 6: Commit**

### Task 0.2: agent 采集器、本机引擎客户端与命令处理

**依赖：** 无（与 0.1 并行）
**Files:**
- Create: `src/speech_to_speech/agent/engine_client.py`
- Modify: `src/speech_to_speech/agent/pipeline_inspect.py`、`agent/commands.py`（处理器 `_pipeline_inspect`、`_pipeline_validate`）、`agent/client.py`（`report_pipeline`、`post_pipeline_events`）、`agent/embedded.py`（`_heartbeat_body` :230 增 `pipeline_digest`；`AGENT_ACTIONS` :52 增两个动作）
- Test: `tests/test_agent_pipeline_inspect.py`

**Interfaces:**
- Consumes: 引擎内部端点（`websocket_router.py`：`/internal/catalog` :1102、`/internal/graph` :1110、`/internal/validate` :1085、`/internal/model-cards`（A1 新增）、`/internal/metrics/stream` :1127）；`_require_internal_token`。
- Produces: `EngineClient`：`get_catalog()`、`get_graph()`、`get_engine_info()`、`validate(yaml_text, environ=None)`、`get_model_cards()`、`metrics_stream(last_event_id=None)`（回环 + Bearer，构造参数取 agent settings 的 pipeline 端口，复用 `collectors.pipeline_port`）。
- Produces: `pipeline_inspect.pipeline_digest() -> str`（`sha256(engine_version, supported_schema, spec_hash, catalog_digest)` 前 16 位）；`collect_catalog()`、`collect_graph()`、`collect_engine_info()`。

- [ ] **Step 1: 写失败测试**：mock 本机引擎 → 三个采集函数返回结构正确、token 缺失时采集失败而非返回假数据；`pipeline_digest` 对同输入稳定；命令处理器执行后调用 `client.report_pipeline`。
- [ ] **Step 2: 运行 `python -m pytest tests/test_agent_pipeline_inspect.py -v`，确认 FAIL**
- [ ] **Step 3: 实现 `engine_client.py` 与采集函数**
- [ ] **Step 4: 实现 `_pipeline_inspect`/`_pipeline_validate` 命令处理与心跳 `pipeline_digest`**
- [ ] **Step 5: 运行测试，确认 PASS；`python -m pytest tests -q -k "agent"` 无回归**
- [ ] **Step 6: Commit**

### Task 0.3: console 快照表与 agent 同步服务

**依赖：** 0.1, 0.2
**Files:**
- Create: `console/backend/app/models/pipeline_engine_snapshot.py`、`console/backend/app/alembic/versions/0028_pipeline_engine_snapshot.py`
- Create: `console/backend/app/services/pipeline_agent_sync_service.py`
- Modify: `console/backend/app/models/__init__.py`、`console/backend/app/routers/agent.py`（`POST /agent/pipeline/report`；心跳处理比对 digest）、`console/backend/app/core/permissions.py`、`alembic/sql/init-*.sql`（重新生成）
- Test: `console/backend/tests/unit/test_pipeline_agent_sync.py`、`tests/integration/test_pipeline_inspect.py`、`tests/unit/test_schema_sql.py`（既有，校验 init SQL 覆盖）

**Interfaces:**
- Consumes: `machine_command_service.issue` + `CommandWaiter.wait`；`param_instance` → `machine_id` 解析。
- Produces: `handle_report(machine_id: str, kind: str, digest: str, payload: dict) -> dict`（写 `pipeline_engine_snapshot`，按 kind 更新 catalog/graph/engine_info 列）；`digest_matches(instance_id) -> bool`；`request_inspect(instance_id: str, kinds: list[str] | None = None, timeout_s: float = 10.0) -> dict`（`{ok, degraded: bool, reason?}`）；`run_engine_validate(instance_id, yaml_text, environ=None, timeout_s=10.0) -> dict | None`。

- [ ] **Step 1: 写失败测试**：上报幂等 upsert；digest 一致时心跳不触发命令；`request_inspect` 在 agent 在线时等待回执、离线/超时返回 `degraded`；`run_engine_validate` 超时返回 `None`；未注册实例返回 `instance_not_registered`。
- [ ] **Step 2: 运行 `cd console/backend && python -m pytest tests/unit/test_pipeline_agent_sync.py tests/integration/test_pipeline_inspect.py -v`，确认 FAIL**
- [ ] **Step 3: 实现模型与迁移 0028；重新生成 init SQL**
- [ ] **Step 4: 实现同步服务与上报端点（machine token 鉴权，风格同 `/agent/config/report`）**
- [ ] **Step 5: 运行测试 + `tests/unit/test_schema_sql.py`，确认 PASS；`alembic upgrade head && alembic downgrade -1 && alembic upgrade head`**
- [ ] **Step 6: Commit**

### Task 0.4: SSE 指标流经 agent 中继（强制）

**依赖：** 0.2
**Files:**
- Create: `src/speech_to_speech/agent/metrics_relay.py`
- Modify: `src/speech_to_speech/agent/embedded.py`（tick 中启动中继）、`agent/client.py`（`post_pipeline_events`）、`console/backend/app/routers/agent.py`（`POST /agent/pipeline/events`）、`console/backend/app/services/pipeline_metrics_service.py`（`_run_feed` :162 与 `_default_base_url` 直连逻辑移除，改为 `ingest_batch`）
- Test: `tests/test_agent_metrics_relay.py`、`console/backend/tests/unit/test_pipeline_metrics_relay_ingest.py`

**Interfaces:**
- Produces（引擎侧）：`MetricsRelay`：对本机 `/internal/metrics/stream` 保持一条 SSE；攒批 ≤64 帧或 200 ms；批次 `{instance_id, boot_id, from_seq, to_seq, frames[]}`；中继队列有界 256，丢弃优先级 `stats`→`session`→`turn` 并计数；重连带 `Last-Event-ID`，跨 `boot_id` 上报 `gap`。
- Produces（console 侧）：`PipelineMetricsHub.ingest_batch(instance_id, batch)`——帧解析与扇出复用既有 `parse`/`_dispatch`；`subscribe(instance_id)` 不再懒启动直连 feed。

- [ ] **Step 1: 写失败测试**：引擎侧——攒批窗口与帧数上限、丢弃优先级、重连 `Last-Event-ID`、跨 boot 发 `gap`；console 侧——`ingest_batch` 后订阅者收到帧、`boot_id` 变化清空、无直连 feed 启动。
- [ ] **Step 2: 运行两侧测试，确认 FAIL**
- [ ] **Step 3: 实现 `metrics_relay.py` 并接入 tick**
- [ ] **Step 4: 实现 console `ingest_batch` 与上报端点；移除 `pipeline_metrics_service` 的 httpx 直连**
- [ ] **Step 5: 运行 `cd console/backend && python -m pytest tests/unit/test_pipeline_metrics_service.py tests/unit/test_pipeline_metrics_relay_ingest.py -q` 与引擎侧测试，确认 PASS**
- [ ] **Step 6: `grep -rn "internal/metrics/stream" console/backend/app` 应为 0 处**
- [ ] **Step 7: Commit**

---

# Phase A — 模型注册管理

### Task A1: pipeline 模型卡片与参数 schema 导出 + 种子生成脚本

**依赖：** 无（可与 Phase 0 并行）
**Files:**
- Create: `src/speech_to_speech/pipeline/spec/model_cards.py`、`scripts/export_console_seeds.py`
- Modify: `src/speech_to_speech/api/openai_realtime/websocket_router.py`（`GET /internal/model-cards`）
- Test: `tests/test_model_cards_export.py`

**Interfaces:**
- Consumes: `model_registry`（`ModelCard`、注册表、`load_param_types`）、`backend_registry`（各 `*_BACKENDS` 与 `BackendSpec.config_type/config_prefix/capabilities/vram_mb`）。
- Produces: `param_schema_for(config_type: type) -> dict[str, dict]`（`{type, default, help?, choices?}`，键 `<config_prefix>.<raw_field>`，无 aliases）；`build_model_cards() -> dict`（`{generatedAt, pipelineVersion, cards[], backends[{name, kind, configPrefix, vramMb, capabilities, requiredExtra, paramSchema}]}`）。

- [ ] **Step 1: 写失败测试**：17 张 builtin 卡全部出现且无重复 id；qwen3 TTS 后端 `param_schema` 的 `tts.qwen3_tts_backend.choices == ["ggml","torch"]`；schema 键形如 `<config_prefix>.<raw_field>` 且不含 aliases；`/internal/model-cards` 缺 token 返回 503/401（按 `_require_internal_token` 现有语义）。
- [ ] **Step 2: 运行 `python -m pytest tests/test_model_cards_export.py -v`，确认 FAIL**
- [ ] **Step 3: 实现 `model_cards.py`（`dataclasses.fields` + `typing.get_type_hints`，choices 取 Literal）；不改 `model_registry.py`/`backend_registry.py` 行为**
- [ ] **Step 4: 注册 `GET /internal/model-cards`**
- [ ] **Step 5: 实现 `scripts/export_console_seeds.py --out-dir DIR`，写出 `model_cards.json`/`param_schemas.json`；测试断言文件内容与 `build_model_cards()` 等价**
- [ ] **Step 6: 运行 `python -m pytest tests/test_model_cards_export.py tests/test_introspection.py -q`，确认 PASS**
- [ ] **Step 7: Commit**

### Task A2: console 注册数据模型、迁移与三类种子播种

**依赖：** A1
**Files:**
- Create: `console/backend/app/models/model_registry.py`、`app/models/service_registry.py`、`app/alembic/versions/0026_model_registry.py`、`0027_service_registry.py`、`app/seed_data/{model_cards,param_schemas,config_templates}.json`、`app/services/seed_service.py`
- Modify: `app/models/__init__.py`、`app/main.py`（lifespan 调用）、`alembic/sql/init-*.sql`
- Test: `console/backend/tests/unit/test_seed_service.py`、`tests/unit/test_migration_0026_0028.py`

- Produces: ORM `ParamModelBackend`/`ParamModelCard`/`ParamModelReport`/`ParamServiceRegistry`/`ParamModelDeployment`；`apply_seeds(db: Session, seed_dir: Path) -> dict`。

- [ ] **Step 1: 写失败测试**：表空时三类种子落库（17 卡、后端、预置模板）；二次调用不重复；表非空跳过；种子行 `source=builtin_seed`；audit `seed.apply`；种子结构非法时告警不阻断启动；迁移 0026/0027 up/down。
- [ ] **Step 2: 运行 `cd console/backend && python -m pytest tests/unit/test_seed_service.py tests/unit/test_migration_0026_0028.py -v`，确认 FAIL**
- [ ] **Step 3: 实现 5 个 ORM 与两个迁移（字段见注册管理 spec §5.2/§5.6）**
- [ ] **Step 4: 用 A1 脚本生成种子 JSON 并提交；实现 `apply_seeds`；lifespan 接入**
- [ ] **Step 5: 运行测试，确认 PASS；重新生成 init SQL 并通过 `tests/unit/test_schema_sql.py`**
- [ ] **Step 6: Commit**

### Task A3: 模型/服务注册 API、Agent 上报合并与关联验证

**依赖：** 0.1, 0.2, 0.3, A2
**Files:**
- Create: `console/backend/app/repositories/model_registry_repository.py`、`app/services/model_registry_sync_service.py`、`app/services/service_registry_service.py`、`app/schemas/model.py`、`app/schemas/service.py`、`app/routers/models.py`、`app/routers/services.py`
- Modify: `app/routers/agent.py`（`POST /agent/model-cards`、`POST /agent/model-deployments`）、`app/core/permissions.py`、`app/core/router_registry.py`、`src/speech_to_speech/agent/commands.py`（`refresh_model_cards`、`refresh_model_deployments`、`verify_service`、`verify_model` 处理器）、`agent/pipeline_inspect.py`（`collect_model_cards`、`collect_model_deployments`）
- Test: `console/backend/tests/unit/test_model_sync.py`、`tests/integration/test_models_api.py`、`tests/integration/test_agent_model_cards.py`、`tests/test_agent_model_collectors.py`（引擎侧）

**Interfaces:**
- Produces: `merge_from_reports(reports: list[dict]) -> dict`（`{added[], removed[], changed[], drift[]}`）、`handle_agent_cards(machine_id, payload)`、`handle_agent_deployments(machine_id, payload)`。
- API：`GET/POST/PUT/DELETE /api/v1/models|/api/v1/services`、`GET /api/v1/models/backends/{backend_name}`、`POST /api/v1/models/sync`（广播 `refresh_model_cards` 并聚合，语义见 spec §5.2）。权限码 `console:model:query/write/sync`、`console:service:query/write`。

- [ ] **Step 1: 写失败测试**：多机上报合并/冲突 drift/单台失败不清快照/`managed_*` 不被覆盖；agent 端点 machine token 鉴权；CRUD 与 operator 只读；`verify_*` 回执更新 `verified_at`/`agent_state`。
- [ ] **Step 2: 运行四个测试文件，确认 FAIL**
- [ ] **Step 3: 实现 repository upsert/merge 与 sync service（复用 0.3 的 `request_inspect` 模式做广播与等待）**
- [ ] **Step 4: 实现 agent 侧采集器与命令处理器、console 上报端点**
- [ ] **Step 5: 实现 routers/permissions/schemas 并注册**
- [ ] **Step 6: 运行测试，确认 PASS；`python -m pytest tests/unit tests/integration -q` 无回归**
- [ ] **Step 7: Commit**

### Task A4: schema 派生消费者 + 会话热更经命令队列

**依赖：** 0.1, 0.3, A2, A3
**Files:**
- Create: `console/backend/app/services/param_schema_service.py`
- Modify: `app/services/template_service.py`、`app/services/hot_update_service.py`（`_forward` :155-207 改命令队列）、`app/services/machine_config_service.py`、`app/services/front_setting_catalog.py`（hot 显式声明）、`src/speech_to_speech/agent/commands.py`（`sessions_update` 处理器 → 本机 `/internal/sessions/update` :1040）
- Test: `tests/unit/test_param_schema_service.py`、`tests/unit/test_hot_update_whitelist.py`、`tests/unit/test_machine_deploy.py`、`tests/integration/test_session_hot_update_agent.py`

**Interfaces:**
- Produces: `all_param_keys() -> set[str]`、`resolve_schema(kind: str) -> dict`、`validate_param(key: str, value: object) -> tuple[bool, str]`；`hot_update_service._forward` 外部契约不变，内部按 scope 解析目标机器 → `sessions_update` 命令 → 等回执聚合。

- [ ] **Step 1: 写失败测试**：kind 并集键解析不误拒；坏类型/choices 拒绝（`invalid_param_value`）；空快照回退 parameter-catalog；热更白名单路径集合与现状等价；scope=all 广播目标数、target 经 `param_instance` 解析、部分失败 207 `data.perMachine`、全不可达 502 `agent_unreachable`、未注册 400 `instance_not_registered`。
- [ ] **Step 2: 运行测试，确认 FAIL**
- [ ] **Step 3: 实现 `param_schema_service`；template/deploy 校验改为 schema 优先 + 旧目录兜底**
- [ ] **Step 4: 热更白名单声明源统一到 `FIELD_CATALOG`（不新增路径）**
- [ ] **Step 5: `_forward` 改命令队列 + 回执聚合；实现 agent `sessions_update` 处理器**
- [ ] **Step 6: 运行测试，确认 PASS；`grep -rn "internal/sessions/update" console/backend/app` 应为 0 处**
- [ ] **Step 7: Commit**

### Task A5: 前端模型注册页 / 服务注册页 / 接线

**依赖：** A3
**Files:**
- Create: `console/frontend/src/api/models.ts`、`src/api/services.ts`、`src/stores/models.ts`、`src/stores/services.ts`、`src/views/ModelsView.vue`、`src/views/ServicesView.vue`、`src/views/models.viewmodel.ts` + `.spec.ts`、`src/views/services.viewmodel.ts` + `.spec.ts`
- Modify: `src/router/index.ts`、`src/layouts/ConsoleLayout.vue`、`src/i18n/locales/{zh-CN,en-US}/index.ts`、`src/views/DeployView.vue`、`src/views/TemplatesView.vue`
- Test: 上述两个 spec + `src/router/router.spec.ts`

- [ ] **Step 1: 写失败测试**：两页 viewmodel 的列表/筛选/详情/同步/验证动作与 API 调用映射；路由可达；DeployView 模型下拉有/无快照两态。
- [ ] **Step 2: 运行 `cd console/frontend && npx vitest run src/views/models.viewmodel.spec.ts src/views/services.viewmodel.spec.ts src/router/router.spec.ts`，确认 FAIL**
- [ ] **Step 3: 实现 api client + store + viewmodel + 页面（形态对齐原型 `console/design/console-refactor-demo.html` 的 `#/models`、`#/services`）**
- [ ] **Step 4: 接线路由/导航/i18n；DeployView 下拉取 `/api/v1/models`，TemplatesView 字段候选来自 schema**
- [ ] **Step 5: 运行测试，确认 PASS；`npm run build 2>&1 | findstr /i "ModelsView ServicesView DeployView TemplatesView"` 无新增类型错误**
- [ ] **Step 6: Commit**

### Task A6: 设置与会话热更统一页面 + 对话页清理

**依赖：** A4
**Files:**
- Modify: `console/frontend/src/views/SettingsView.vue`、`src/utils/hotParams.ts`、`src/router/index.ts`、`src/features/voice/types.ts`、`src/stores/voice.ts`、`src/views/VoiceView.vue`、`src/features/voice/transport/s2s-client.ts`
- Delete: `console/frontend/src/utils/session-patch.ts`、`src/views/SessionsView.vue`
- Test: `src/views/settingsView.spec.ts`、`src/utils/hotParams.spec.ts`、`src/stores/voice.spec.ts`、`src/features/voice/transport/s2s-client.spec.ts`

- [ ] **Step 1: 写失败测试**：能力覆盖清单逐项断言（scope 三选/target/instructions/createResponse/interruptResponse/language/extensions/7 字段落库下发/重置/保存为模板/机器实时值/音色）；两分区 patch 互不污染；别名消歧；2000 字提示词拦截；SettingsDialog 提交体无 voice/instructions 且渲染迁移提示；新会话初值取 `/settings/front` 落库值，接口失败回退默认。
- [ ] **Step 2: 运行四个 spec，确认 FAIL**
- [ ] **Step 3: `SettingsView` 新增热更分区（直推不经落库），patch 组装统一 `hotParams.ts`**
- [ ] **Step 4: 删除 `session-patch.ts`/`SessionsView.vue`；`/console/session-update` 重定向 `/settings`（查询参数不丢）；导航项移除**
- [ ] **Step 5: 对话页移除 voice/instructions 字段与 localStorage 键，保留本地偏好并标注；`s2s-client` 建会话前取 `/settings/front` 构造初值**
- [ ] **Step 6: 运行测试，确认 PASS；`npm run build 2>&1 | findstr /i "SettingsView VoiceView s2s-client"` 无新增类型错误**
- [ ] **Step 7: Commit**

### Task A7: Phase A 全链验收

**依赖：** A1–A6
- [ ] **Step 1: `cd console/backend && python -m pytest -q`**（记录既有失败与新增失败）
- [ ] **Step 2: `python -m pytest -q tests/test_model_cards_export.py tests/test_agent_pipeline_inspect.py tests/test_agent_model_collectors.py`**
- [ ] **Step 3: `cd console/frontend && npx vitest run`**（过滤既有 vue-tsc 错误另记）
- [ ] **Step 4: 手工全链**：起本地 pipeline + agent → console 首启见 17 卡/预置模板 → agent 上报 model-cards 与 model-deployments → 服务注册页验证成功 → schema 引用模板 → deploy draft 校验 → 统一页设置保存+下发、热更分区定向推送 → 对话页新会话初值来自落库设置。
- [ ] **Step 5: 回滚演练**：`alembic downgrade -3`；断开 agent（快照保留 + 回退旧真源）；恢复后重新上报。
- [ ] **Step 6: 结果记入 `docs/verification/2026-11-29-agent-channel-registry-checklist.md` 并 Commit**

---

# Phase B — 基于 node 的 Pipeline 编辑器

### Task B1: 引擎目录 v2、诊断码补齐、运行图 carries

**依赖：** 无（可与 Phase A 并行；A1 的 `param_schema_for` 供复用）
**Files:**
- Modify: `src/speech_to_speech/pipeline/node_registry.py`（`_spec` :64-65 填充 `ports_in/ports_out`）、`pipeline/spec/introspection.py`（`build_catalog` :138、`build_graph` :217、`_TRUNK_ORDER` :187 改为单一来源）、`pipeline/spec/diagnostics.py`（补码 :13-14 列出的未实现项 + `NODE_NOT_ASSEMBLED` warning）
- Test: `tests/test_pipeline_catalog_v2.py`、`tests/test_introspection.py`（扩展）、`tests/test_diagnostics.py`（扩展）

**Interfaces:**
- Produces: `build_catalog()` 返回 v2：`engine_version`、`supported_schema`、`assembles_nodes`、`trunk_order`、`trunk_wiring[{from,to,carries}]`、`node_types[{…, settings_schema, rules}]`、`backends[{kind,name,vram_mb,capabilities,required_extra,models,param_schema}]`、`constraints`（向后兼容，仅追加字段）；`build_graph` 的 `edges[{from,to,carries}]`。

- [ ] **Step 1: 写失败测试**：目录含 `trunk_order == ["vad","stt","llm","tts"]` 与 3 条 `trunk_wiring`；`assembles_nodes == False`（如实反映现状）；`speaker_diarization` 的 `ports_in/ports_out` 非空且 `rules.needs_stt`；backend `param_schema` 键与 A1 导出一致；`COMPOSITION_DIARIZATION_NEEDS_STT` 名称不变；`ENV_MISSING`/`DEPENDENCY_MISSING`/`PLATFORM_LIVE_TRANSCRIPTION`/`NODE_SR_MISMATCH`/`BACKEND_VISION_REQUIRED` 各有触发用例；已启用非占位节点在 `assembles_nodes=False` 时出 warning `NODE_NOT_ASSEMBLED`。
- [ ] **Step 2: 运行 `python -m pytest tests/test_pipeline_catalog_v2.py tests/test_introspection.py tests/test_diagnostics.py -v`，确认 FAIL**
- [ ] **Step 3: 实现 ports 填充与目录 v2（`param_schema` 直接复用 A1 的 `param_schema_for`）**
- [ ] **Step 4: 补齐诊断码与 `NODE_NOT_ASSEMBLED`**
- [ ] **Step 5: 运行测试，确认 PASS；`python -m pytest tests -q -k "spec or introspection or diagnostic"` 无回归**
- [ ] **Step 6: Commit**

### Task B2: console 读快照、校验经命令、直连退役

**依赖：** 0.1, 0.2, 0.3, B1
**Files:**
- Create: `console/backend/app/services/pipeline_display_service.py`
- Modify: `app/services/pipeline_validate_service.py`（`get_catalog` :212、`get_graph` :226、`get_graph_for_instance` :237 改读快照；`validate` :47 engine 模式改 `run_engine_validate`；删除 `_proxy_get` :292）、`app/services/pipeline_document_service.py`（`read_or_init` 返回 `pipeline_names`；`normalize_document` :66 剔除投影键）、`app/routers/pipeline.py`（新增 `POST /pipeline/inspect`、`GET /pipeline/display`；`/catalog` :60 增 `instance_id`；`/validate` :337 响应增 `via`）、`app/schemas/pipeline.py`、`app/core/permissions.py`、`docs/parameter-catalog.yaml`（`nodes:`/`backends:` 展示段）、`scripts/validate_catalog_schema.py`
- Test: `tests/unit/test_pipeline_validate_service.py`（扩展）、`tests/unit/test_pipeline_display_service.py`、`tests/integration/test_pipeline_api.py`（扩展）、`tests/unit/test_catalog_schema_drift.py`

- [ ] **Step 1: 写失败测试**：`/pipeline/catalog` 无快照且 agent 离线时返回降级来源；`/inspect` 触发 `pipeline_inspect` 并等待；`validate` 三种 `via`（agent/runtime/structural）；`normalize_document` 剔除 `position`/`edges`；`read_or_init` 对多 pipeline 返回全部名称；展示元数据与 YAML 漂移测试通过。
- [ ] **Step 2: 运行 `cd console/backend && python -m pytest tests/unit/test_pipeline_validate_service.py tests/unit/test_pipeline_display_service.py tests/integration/test_pipeline_api.py tests/unit/test_catalog_schema_drift.py -v`，确认 FAIL**
- [ ] **Step 3: 目录/运行图改读快照；engine 校验改经 `run_engine_validate`；删除 `_proxy_get`**
- [ ] **Step 4: 新增 `/inspect`、`/display`；草稿接口增 `pipeline_names`；`normalize_document` 加投影键防线**
- [ ] **Step 5: 补 `parameter-catalog.yaml` 展示段并同步校验脚本**
- [ ] **Step 6: 运行测试，确认 PASS；`grep -rn "_proxy_get\|internal/catalog\|internal/graph" console/backend/app` 仅剩 agent 侧/注释 0 处业务引用**
- [ ] **Step 7: Commit**

### Task B3: 前端 viewmodel — 投影去硬编码与节点配置纯函数

**依赖：** B2
**Files:**
- Modify: `console/frontend/src/features/pipeline/model/types.ts`、`features/pipeline/pipeline.viewmodel.ts`、`features/pipeline/api/pipeline.ts`
- Create: `console/frontend/src/features/pipeline/nodeConfig.viewmodel.ts`
- Test: `features/pipeline/pipeline.viewmodel.spec.ts`（重写相关用例）、`features/pipeline/nodeConfig.viewmodel.spec.ts`

**Interfaces:**
- Produces: `project(document, catalog, pipelineName) -> CanvasGraph`（替代 `documentToGraph`）；`isAnchorCompatible(point: {node, point}, nodeType, catalog)`；删除导出 `TRUNK_ORDER`/`TRUNK_CARRIES`。
- Produces: `suggestNodeId(type, document)`、`defaultNodeDef(catalog, type, anchor)`、`nodeFormModel(catalog, display, kind, backend, settings)`、`applyTemplateToSettings(schema, template, current)`、`planBackendSwitch(oldSchema, newSchema, settings)`、`applyBackendSwitch(document, nodeId, plan, pipelineName)`、`specHashDrift({draft, live, runtime, expectedDivergence})`。

- [ ] **Step 1: 写失败测试**：`project` 的主干顺序与边来自 `catalog.trunk_order`/`trunk_wiring`；`stt: none` 时按旁路项出边；`attach.point` 三种锚点与 `data_in=<node_id>` 的边方向正确；`suggestNodeId` 合规且确定；`planBackendSwitch` 的 retained/dropped/fillDefaults（含 `choice_mismatch`、`type_mismatch`、`{env:...}` 随键保留）；`specHashDrift` 对 `expected_divergence` 返回徽标而非告警；源码中无 `TRUNK_ORDER`/`anchor:` 写法。
- [ ] **Step 2: 运行 `cd console/frontend && npx vitest run src/features/pipeline`，确认 FAIL**
- [ ] **Step 3: 更新类型（`PipelineNodeAttach{node, point}`、目录 v2 字段）与 api client（`getCatalog(instanceId?)`、`inspect`、`getDisplayMeta`）**
- [ ] **Step 4: 实现 `project`/`isAnchorCompatible`，删除硬编码常量；实现 `nodeConfig.viewmodel.ts`**
- [ ] **Step 5: 运行测试，确认 PASS；`grep -rn "TRUNK_ORDER\|TRUNK_CARRIES" console/frontend/src` 为 0 处**
- [ ] **Step 6: Commit**

### Task B4: 前端面板 v2 与 PipelineView 重构

**依赖：** B3, A5（注册信息 API）、A3（模型卡/模板接口）
**Files:**
- Create: `console/frontend/src/components/pipeline/AnchorAddDrawer.vue`、`BackendSwitchModal.vue`、`TemplatePicker.vue`、`features/pipeline/composables/usePipelineEditor.ts`、`features/pipeline/composables/useEngineSnapshot.ts`
- Modify: `console/frontend/src/views/PipelineView.vue`、`components/pipeline/CanvasTopology.vue`、`NodeInspector.vue`（重写为 schema 驱动表单，复用 `ParamField`）、`DiagnosticsDrawer.vue`、`PublishChecklist.vue`
- Test: `src/views/pipelineEditor.viewmodel.spec.ts`（composable 的纯逻辑部分）、`src/components/pipeline/anchorAddFilter.spec.ts`

> **R24–R27 增量（由 B7 接线，本任务只预留）**：`NodeInspector` 的分区容器预留第七分区「关联」的插槽（`<slot name="association">`），
> `usePipelineEditor` 暴露 `context = {machineId, instanceId, pipelineName, profile}` 与 `setDefaultInstance()` 的注入点，
> `PipelineView` 顶部工具行与画布之间不预留任何新区块（不放上下文行 / 链路条 / 关系图）。路由查询串同步在 B7 完成，避免两个任务同时重写 `PipelineView.vue`。

- [ ] **Step 1: 写失败测试**：锚点抽屉过滤（允许锚点、`rules.needs_stt`、`singleton` 已存在、占位类型不出现）；编辑动作（启用/禁用、改参数、套用模板、切换 backend）均按 `pipeline_name` 定位到正确 block 且经 CAS 保存；`via`/`engine_version` 进入校验状态；切换实例时 `context` 同步 profile / pipeline / 机器。
- [ ] **Step 2: 运行 `cd console/frontend && npx vitest run src/views/pipelineEditor.viewmodel.spec.ts src/components/pipeline/anchorAddFilter.spec.ts`，确认 FAIL**
- [ ] **Step 3: 实现 `usePipelineEditor`（迁出 `PipelineView.vue` 的 ref/编辑/校验/发布逻辑）与 `useEngineSnapshot`**
- [ ] **Step 4: 实现锚点 ➕ 抽屉与 `BackendSwitchModal`、`TemplatePicker`；重写 `NodeInspector`（六分区：身份/后端/参数表单/参数模板/运行态/诊断 + 关联插槽）**
- [ ] **Step 5: 重构 `PipelineView.vue`：pipeline 名称选择器、实例选择器 + agent 状态、从 Agent 刷新、目录来源徽标、漂移对账、`via` 显示；`patchNode`/`onBackend`/`doAddNode` 改用新 viewmodel**
- [ ] **Step 6: 运行测试，确认 PASS；`npm run build 2>&1 | findstr /i "PipelineView NodeInspector AnchorAddDrawer BackendSwitchModal TemplatePicker"` 无新增类型错误**
- [ ] **Step 7: Commit**

### Task B5: i18n、升级预览、发布前检查

**依赖：** B4
**Files:**
- Modify: `console/frontend/src/i18n/locales/{zh-CN,en-US}/pipeline.ts`、`src/views/PipelineView.vue`（v1 profile 进入提示升级 → `upgradePreview` 弹窗）、`src/components/pipeline/PublishChecklist.vue`（目标引擎 `supported_schema`/`assembles_nodes`、与运行实例节点级 diff、在途会话数）、`src/components/pipeline/DiagnosticsDrawer.vue`（`via`/`engine_version`、warning 不阻断）
- Test: `src/i18n/pipeline.keys.spec.ts`（双语 key 对齐）

- [ ] **Step 1: 写失败测试**：`pipeline.anchor.*`、`pipeline.backendSwitch.*`、`pipeline.template.*`、`pipeline.registry.*`、`pipeline.engine.*`、`pipeline.upgrade.*` 在 zh-CN/en-US 完全对齐。
- [ ] **Step 2: 运行 `cd console/frontend && npx vitest run src/i18n/pipeline.keys.spec.ts`，确认 FAIL**
- [ ] **Step 3: 补齐双语文案**
- [ ] **Step 4: 接入升级预览弹窗与发布前检查清单扩展**
- [ ] **Step 5: 运行 `npx vitest run src/i18n src/features/pipeline src/views/pipelineEditor.viewmodel.spec.ts`，确认 PASS；`npm run build` 无新增类型错误**
- [ ] **Step 6: Commit**

### Task B7: 关联链路与部署页 Tab 化（R24–R27）

**依赖：** B4（检视器插槽、`usePipelineEditor.context`）、A5（`/api/v1/models`、`/api/v1/services`）、A3（`model_deployment` 读取）、0.3（实例 `pipeline_name` / `profile` 快照）

**Files:**
- Create: `console/backend/app/services/association_service.py`
- Modify: 实例查询服务（`default_instance`）、`console/backend/app/routers/pipeline.py` 与机器/实例路由（既有响应增 `machineId`、`baseUrl`、`pipelineName`、`profile`，**不新增端点**）
- Create: `console/frontend/src/features/association/association.viewmodel.ts` + `.spec.ts`、`src/components/association/AccessLegend.vue`、`src/views/deploy/DeployPipelineTab.vue`、`DeployServicesTab.vue`、`DeployModelsTab.vue`、`DeployParamsTab.vue`
- Modify: `console/frontend/src/views/MachinesView.vue`（实例链接 + 「会话 pipeline」）、`views/PipelineView.vue`（查询串同步；顶部不新增任何区块）、`components/pipeline/NodeInspector.vue`（第七分区「关联」）、`views/ParamsView.vue`（Tab 外层）、`router/index.ts`、`i18n/locales/{zh-CN,en-US}/*.ts`
- Test: `console/backend/tests/unit/test_association_service.py`、`src/features/association/association.viewmodel.spec.ts`、`src/router/router.spec.ts`（扩展）、`src/i18n/association.keys.spec.ts`

**Interfaces:**
- Produces（后端）: `association_service.assocOf(db, machine_id: str, pipeline_name: str) -> Association`——`{node, pipeline, trunk, attach, nodeIds, service, deployments, modelsOf(node_id), paramsOf(node_id)}`（字段语义见权威设计 §5.6.1）；`default_instance(db, machine_id: str) -> str | None`（`state = ok` 且 `in_use` 最小，并列 `instance_id` 最小；无 ok 取第一个；无实例 `None`）。
- Produces（前端）: 纯函数 `assocOf({document, catalog, pipelineName, service, deployments})`、`defaultInstance(instances)`、`nodeParamGroup(nodeId, catalog)`（`vad/stt/llm/tts` 同名；挂接按 `data_in` 锚点，跨组归 `platform`；映射来自 `parameter-catalog.yaml` `nodes:` 展示段）、`pipeHref(ctx)`、`deployHref(ctx)`、`parseHashCtx(query)`；组件 `AccessLegend`；**不新增**链路条 / 关联关系图 / 上下文行组件；路由查询参数 `node` / `pipeline` / `inst` / `sel` / `profile`（pipeline 页）与 `node` / `tab` / `node_id` / `inst` / `pipeline`（deploy 页）。

- [ ] **Step 1: 写失败测试**：后端——`default_instance` 三条规则（ok 且最小 `in_use` / 并列取 id 最小 / 无 ok 取第一个 / 无实例 `None`）；`assocOf` 对主干节点 `modelsOf` = `backend.models ∩ deployments`、`paramsOf` 含 `effect` 与 `risk`；对挂接节点 `settings.model` 未登记时返回 `unregistered=True` 而非报错；`service` 缺失时 `deployments` 为空列表。前端——`parseHashCtx` 对非法 `node_id`、不属于 `node` 的 `inst`、未知 `tab` 一律忽略并回默认；无查询串时 deploy 页回到 `tab=pipeline`、无过滤；`pipeHref` / `deployHref` 输出与权威设计 §5.6.2 路由逐字一致；`nodeParamGroup('visemes') == 'tts'`、`nodeParamGroup('diarization') == 'platform'`；router 两个路由声明全部查询参数可选。
- [ ] **Step 2: 运行 `cd console/backend && python -m pytest tests/unit/test_association_service.py -v` 与 `cd console/frontend && npx vitest run src/features/association src/router/router.spec.ts src/i18n/association.keys.spec.ts`，确认 FAIL**
- [ ] **Step 3: 实现 `association_service.py` 与 `default_instance`；既有 pipeline 草稿 / 实例列表响应增 `machineId`、`baseUrl`、`pipelineName`、`profile`（camelCase，信封不变）**
- [ ] **Step 4: 实现 `association.viewmodel.ts` 与 `AccessLegend`；`router/index.ts` 增查询参数与容错**
- [ ] **Step 5: `MachinesView`：实例列改为实例链接、行级「会话 pipeline」（无实例禁用并提示）、服务展开行两个入口；`PipelineView`：顶部工具行与画布之间不新增任何区块（**不放**关联关系图 / 上下文行 / 默认实例徽标 / 快捷按钮 / 链路条），查询串 ↔ `usePipelineEditor.context` 双向同步；`NodeInspector` 第七分区「关联」（「查看部署参数」原地展开、「关联部署参数」跳转）**
- [ ] **Step 6: `ParamsView` 拆为四个 Tab 子组件（外层保留机器 chips / 漂移离线提示 / KPI / Tab 条，**不放关联卡、链路条、关系图**）；Tab 切换与 `node_id` 过滤回写查询串；参数 Tab 过滤走 `nodeParamGroup`**
- [ ] **Step 7: 补齐 zh-CN / en-US 文案；运行 `npx vitest run src/features/association src/router src/i18n`，确认 PASS；`npm run build 2>&1 | findstr /i "MachinesView PipelineView NodeInspector ParamsView Deploy Assoc"` 无新增类型错误**
- [ ] **Step 8: `grep -rn "model_deployment\|service_registry" console/frontend/src` 仅出现在 `api/` 与 `features/association`（视图层无自行 join）**
- [ ] **Step 9: Commit**

### Task B6: Phase B 验收（S1–S14）

**依赖：** B1–B5, B7
- [ ] **Step 1: 自动化**：`cd console/backend && python -m pytest -q`；`python -m pytest tests -q -k "catalog or introspection or agent"`；`cd console/frontend && npx vitest run`；`npm run build`。
- [ ] **Step 2: S1 加载草稿 / S2 选择实例或 node / S3 拉取节点目录**（agent 在线与离线两态）。
- [ ] **Step 3: S4 添加挂接节点 / S5 启用禁用节点 / S6 配置节点参数**（含套用模板、`{env:...}` 标识）。
- [ ] **Step 4: S7 切换 backend**（确认后引擎校验无 `PARAM_UNKNOWN`）/ S8 校验诊断（`via=agent` 与降级两态、路径定位）。
- [ ] **Step 5: S9 diff 查看 / S10 发布前检查**，并跑权威设计 M4 全链：切换 TTS backend → 关闭 diarization → 校验 → 发布重启 → `/v1/realtime` 对话正常。
- [ ] **Step 6: S11 机器列表 → 编辑器（带上下文）/ S12 查看部署参数 / S13 关联部署参数 / S14 部署页 Tab 与行内跳转**（三台机器各点一次核对 URL 与顶栏选择器；legacy 实例进入提示升级；两个页面页首均不出现上下文行 / 跳转链路条，部署参数页不出现「关联关系」区块；非法 `node_id` 与他机 `inst` 被忽略；zh-CN / en-US 无裸 key；场景定义见修订方案 §7）。
- [ ] **Step 7: 结果记入 `docs/verification/2026-11-29-node-pipeline-editor-checklist.md` 并 Commit**

---

## 最终验证（全部完成后）

- [ ] `grep -rn "internal/" console/backend/app` 结果中不存在 console 直连引擎的调用点
- [ ] `grep -rn "TRUNK_ORDER\|TRUNK_CARRIES" console/frontend/src` 为 0 处
- [ ] `cd console/backend && python -m pytest -q` 与 `cd console/frontend && npx vitest run` 结果与基线对比，仅允许既有失败
- [ ] 迁移链 `0025 → 0028` 双向演练通过，init SQL 与 ORM 一致
- [ ] 关联链路全链（S11–S14）：机器管理「会话 pipeline」→ 编辑器（顶栏选择器与 URL 一致）→ 检视器「关联部署参数」→ 部署页参数 Tab 按服务节点过滤 → 后退 → 部署页 Pipeline / 服务 Tab 行「在编辑器打开」反向跳转；部署参数页页首无「关联关系」区块；两个页面均无上下文行 / 跳转链路条；`grep -rn "model_deployment\|service_registry" console/frontend/src` 视图层无自行 join

## Self-Review

- **Spec 覆盖**：注册管理 spec（种子 §5.2、同步/合并 §5.2、Agent 拓扑 §5.4、服务注册 §5.6、统一页面 §5.3-4）→ Phase 0 + A1–A6；node 编辑器修订（G1–G12、§2 投影、§3 链路、§4 面板 + §4.4 关联分区、§5 接口、§6.6 关联链路清单、§7 验收 S1–S14）→ 0.2–0.4 + B1–B7。权威设计 §0.2 的 R11–R23 逐条落在 B1（R12/R13/R14/R16）、B2（R15/R23）、B3（R11/R12/R17/R18 基础）、B4（R18/R19/R20）、B5（R21）、0.4（R22）；权威设计 §0.3 的 R24–R27 落在 B7，B4 只预留插槽与 `context` 注入点（R25）。
- **不重做已落地工作**：M0–M4 已有实现（`PipelineSpecV2`、`NODE_REGISTRY`、`/internal/*`、`pipeline_draft`、`PipelineView.vue`）仅做增量修改；M5 的直连指标流按 R22 改为中继；M6 不在本计划。
- **类型/命名一致性**：`CommandWaiter`、`run_engine_validate`、`request_inspect`、`param_schema_for`、`project`、`planBackendSwitch`、`assocOf`、`default_instance` / `defaultInstance`、`nodeParamGroup` 在各任务间同名（后端 snake_case、前端 camelCase，按既有信封约定）；迁移号 0026/0027（A2）→ 0028（0.3）无冲突；A2 与 0.3 都改 `init-*.sql`，先完成者重新生成，后完成者再生成一次（计划内顺序为 A2 先于 0.3 时需在 0.3 Step 3 重跑生成——已在 0.3 Step 3/5 写明）。
- **Review Focus 十行**分别由 0.3/A2/B2、A4/B2/0.4、A3、B3、B3/B4、0.4、A6、B7、B7、B4/B7 的测试覆盖。
- **B4 与 B7 的文件边界**：两者都改 `PipelineView.vue` 与 `NodeInspector.vue`，故 B4 只预留插槽与 `context` 注入点，关联分区与查询串同步全部在 B7 落地；B7 依赖 A3/A5 的接口，若 Phase A 未完成，可先做不依赖注册表的部分（机器列表入口、Pipeline Tab），模型/服务两 Tab 留空态。
- **已知顺序约束**：0.3 与 A2 无依赖可并行，但都触碰 `init-*.sql` 与 `models/__init__.py`，建议串行（A2 → 0.3）以避免合并冲突。
