# Model Registry & Console Integration Implementation Plan

> **⚠️ 已被总计划取代（2026-11-29）**：本文件的 Task 1–6 已并入
> `2026-11-29-master-agent-channel-registry-node-editor.md` 的 **Phase A（Task A1–A7）**，
> 并调整为其 Phase 0「共享 agent 通道」的上层。**请勿按本文件执行**；以总计划为准。

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 pipeline 的 ModelCard/参数 schema → 服务注册 → console 注册管理 → 机器部署/模板/会话热更串成以 pipeline 导出为真源、Agent 中转通信的统一链路，并把前台设置与会话热更合并为一个页面。

**Architecture:** pipeline 只读导出模型/后端元数据（不碰加载链路）；console 单实例首启播种、经 agent 上报合并快照并管理注册数据；所有 console↔pipeline 通信经 agent 命令队列与上报端点、按注册信息寻址；前端把原 /settings 与会话热更页合并，新增模型注册/服务注册两个管理页。

**Tech Stack:** Python 3.12 / FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic v2 / Vue 3.4 + Pinia + vue-router + vue-i18n + ant-design-vue / Vitest / pytest。

**Spec:** `docs/superpowers/specs/2026-11-29-model-registry-console-integration-design.md`（含 R1 种子数据、R2 Agent 通信拓扑、R3 服务注册与机器-模型关联）

## Global Constraints

- ModelCard 只是元信息与参数约束来源，**不得引入新的运行时权重加载逻辑**。
- 参数 schema 键统一为 `<config_prefix>.<raw_field>`；dataclass 只导出 help / type / default / choices，**不导出 aliases**。
- 种子只在目标表为空时播种（幂等），已播种/已同步数据不得被种子覆盖；同步 upsert **不得覆盖 managed_status / managed_notes**。
- console 与 pipeline **零直连**：采集经 agent 上报端点，下放经 `param_machine_command` 命令队列；目标由注册信息解析，不使用静态 `pipeline_base_url`。
- 零同步/零上报状态必须优雅回退旧真源（parameter-catalog / FIELD_CATALOG / 硬编码白名单），不得阻断既有功能。
- 别名消歧沿用已批准决策：`init_chat_prompt` 赢 `instructions`、`qwen3_tts_speaker` 赢 `voice`；operator 隐藏「保存为模板」。
- 数据库双方言（sqlite 开发 / PG 生产），列名避开 SQL 保留字；API 统一 `{code,message,data}` 信封 + camelCase schema；权限码须在 `console/backend/app/core/permissions.py` 登记。
- 迁移续 head：pipeline 卡片/后端导入用 0026，服务注册用 0027。

## Review Focus

| 输入/条件 | 期望行为 | 覆盖任务 |
|---|---|---|
| console 首次部署、agent 从未上报 | 三类种子可见；模板/部署/热更校验回退旧真源，不报错 | Task 2 / Task 4 |
| 同一 patch 双字段（instructions + init_chat_prompt、voice + qwen3_tts_speaker） | 专用字段胜出，patch 只有一条路径、值确定 | Task 6 |
| 多机上报同一模型不同版本 / agent 离线 | 合并以最新 generated_at 为准并记 drift；单台失败不清空全局快照、不删除关联 | Task 3 |
| 2000 字提示词、非法 choices、机器显存不足 | 落库前拒绝（提示词）／schema 校验拒绝（choices）／模板硬件校验拒绝（显存） | Task 4 / Task 6 |
| scope=all 广播与 target 定向 | 按注册机器/实例解析目标；部分失败 207 perMachine；全不可达 502 | Task 4 |

---

### Task 1: Pipeline 模型卡片与参数 schema 导出 + 种子生成脚本

**Files:**
- Create: `src/speech_to_speech/pipeline/spec/model_cards.py`
- Create: `scripts/export_console_seeds.py`
- Modify: `src/speech_to_speech/pipeline/spec/introspection.py`（挂载内部路由）
- Test: `tests/test_model_cards_export.py`

**Interfaces:**
- Consumes: `model_registry.get_model()`/`all_models()`/`load_param_types()`、`backend_registry.STT_BACKENDS`/`LLM_BACKENDS`/`TTS_BACKENDS`/`VAD_BACKENDS`、`BackendSpec.config_type/config_prefix/capabilities/vram_mb`
- Produces: `build_model_cards() -> dict`（含 `generatedAt`/`pipelineVersion`/`cards`/`backends`，后端项含 `paramSchema`）；`param_schema_for(config_type: type) -> dict[str, dict]`；`GET /internal/model-cards`（沿用 `_require_internal_token`）

- [ ] **Step 1: 写失败测试**
  `tests/test_model_cards_export.py`：断言 (a) 17 张 builtin 卡全部出现且无重复 id；(b) qwen3 TTS 后端 `paramSchema` 含 `qwen3_tts_backend` 的 `choices == ["ggml","torch"]`；(c) schema 键形如 `<config_prefix>.<raw_field>`、不含 aliases；(d) `/internal/model-cards` 返回 `pipelineVersion` 且缺 token 401。
- [ ] **Step 2: 运行 `pytest tests/test_model_cards_export.py -v`，确认 FAIL**
- [ ] **Step 3: 实现 `model_cards.py` 的 `param_schema_for` 与 `build_model_cards`**
  用 `dataclasses.fields(config_type)` + `typing.get_type_hints`；`help` 取 metadata、`choices` 取 Literal 参数；卡片字段直接取 ModelCard dataclass 字段；不改 `model_registry.py` / `backend_registry.py` 行为。
- [ ] **Step 4: 在 introspection.py 注册路由** `GET /internal/model-cards`，鉴权复用 `api/openai_realtime/websocket_router.py` 的 `_require_internal_token`。
- [ ] **Step 5: 运行测试，确认 PASS**
- [ ] **Step 6: 实现 `scripts/export_console_seeds.py --out-dir DIR`** 复用 `build_model_cards()` 写 `model_cards.json` / `param_schemas.json`；测试断言两文件内容与端点导出等价（同脚本断言）。
- [ ] **Step 7: 运行 `pytest tests/test_model_cards_export.py tests/test_introspection.py tests/test_model_registry.py -v`，确认 PASS**
- [ ] **Step 8: Commit**

### Task 2: console 注册数据模型 + 迁移 + 三类种子播种

**Files:**
- Create: `console/backend/app/models/model_registry.py`、`console/backend/app/models/service_registry.py`
- Create: `console/backend/app/alembic/versions/0026_model_registry.py`、`0027_service_registry.py`
- Create: `console/backend/app/seed_data/{model_cards,param_schemas,config_templates}.json`
- Create: `console/backend/app/services/seed_service.py`
- Modify: `console/backend/app/models/__init__.py`、`console/backend/app/main.py`（lifespan 调用）
- Test: `console/backend/tests/unit/test_seed_service.py`、`tests/unit/test_migration_0026_0027.py`

**Interfaces:**
- Consumes: Task 1 生成的种子 JSON
- Produces: ORM `ParamModelCard`/`ParamModelBackend`/`ParamModelReport`/`ParamServiceRegistry`/`ParamModelDeployment`；`apply_seeds(db: Session, seed_dir: Path) -> dict`

- [ ] **Step 1: 写失败测试**：表空时三类种子全部落库（17 卡/10 后端/预置模板）、二次调用不重复、表非空跳过、`source=builtin_seed`、audit `seed.apply`；迁移 up/down 两轮。
- [ ] **Step 2: 运行 `cd console/backend && pytest tests/unit/test_seed_service.py tests/unit/test_migration_0026_0027.py -v`，确认 FAIL**
- [ ] **Step 3: 实现 5 个 ORM 模型与两个迁移**（字段见 spec §5.2/§5.6；`model_report` 存 machine_id/pipeline_version/generated_at/payload_digest/reported_at/state；`model_deployment` 唯一键 machine_id+model_card_id+service_id）
- [ ] **Step 4: 实现 `apply_seeds`**：结构校验（重复 id / 未知 load param）失败只告警不阻断启动。
- [ ] **Step 5: lifespan 接入**：`main.py` 启动时调用，幂等。
- [ ] **Step 6: 运行测试，确认 PASS；运行 `alembic upgrade head && alembic downgrade -2 && alembic upgrade head` 验证双向迁移**
- [ ] **Step 7: Commit**

### Task 3: 模型/服务注册 API + Agent 上报与合并 + 通信验证

**Files:**
- Create: `console/backend/app/repositories/model_registry_repository.py`、`console/backend/app/services/model_registry_sync_service.py`、`console/backend/app/schemas/model.py`、`console/backend/app/schemas/service.py`、`console/backend/app/routers/models.py`、`console/backend/app/routers/services.py`
- Modify: `console/backend/app/routers/agent.py`、`console/backend/app/services/machine_command_service.py`、`console/backend/app/core/permissions.py`、`console/backend/app/core/router_registry.py`
- Test: `console/backend/tests/unit/test_model_sync.py`、`tests/integration/test_models_api.py`、`tests/integration/test_agent_model_cards.py`

**Interfaces:**
- Consumes: Task 2 ORM；既有 `agent_registry_service.authenticate`、命令队列 `param_machine_command`
- Produces: `merge_from_reports(reports: list[dict]) -> dict`、`handle_agent_cards(machine_id: str, payload: dict) -> dict`、`handle_agent_deployments(machine_id: str, payload: dict) -> dict`；API `GET/POST/PUT/DELETE /api/v1/models|/services`、`POST /api/v1/models/sync`、`POST /api/v1/agent/model-cards`、`POST /api/v1/agent/model-deployments`

- [ ] **Step 1: 写失败测试**：多机上报合并/冲突 drift/单台失败不清快照/管理字段不覆盖；agent 端点 machine token 鉴权；models/services CRUD 与 operator 只读；verify_service/verify_model 命令回执更新 verified_at。
- [ ] **Step 2: 运行三个测试文件，确认 FAIL**
- [ ] **Step 3: 实现 repository 的 upsert/merge 方法**：合并以最新 `generated_at` 胜出；保留 managed_* 字段；写 model_report。
- [ ] **Step 4: 实现 sync service 三个函数与命令下发/回执处理**；`models/sync` 语义=广播 refresh-model-cards + 返回合并 diff。
- [ ] **Step 5: 实现 routers/permissions/schemas 并注册**；权限码 `console:model:query/write/sync`、`console:service:query/write`（admin+operator 只读）。
- [ ] **Step 6: 运行测试，确认 PASS；运行 `pytest tests/unit tests/integration -q`（console/backend）确认无回归**
- [ ] **Step 7: Commit**

### Task 4: schema 派生消费者 + 会话热更经 Agent 转发

**Files:**
- Create: `console/backend/app/services/param_schema_service.py`
- Modify: `console/backend/app/services/template_service.py`、`console/backend/app/services/hot_update_service.py`、`console/backend/app/services/machine_config_service.py`（draft 校验）、`console/backend/app/services/front_setting_catalog.py`（hot 显式声明）
- Test: `console/backend/tests/unit/test_param_schema_service.py`、`tests/unit/test_hot_update_whitelist.py`（扩展）、`tests/unit/test_machine_deploy.py`（扩展）、`tests/integration/test_session_hot_update_agent.py`

**Interfaces:**
- Consumes: Task 2/3 的 `param_schema` 快照、命令队列、`param_instance` 注册表
- Produces: `all_param_keys() -> set[str]`、`resolve_schema(kind: str) -> dict`、`validate_param(key: str, value: object) -> tuple[bool, str]`；`hot_update_service._forward` 改为命令队列实现（外部契约不变）

- [ ] **Step 1: 写失败测试**：并集键解析（合法键不误拒）、bad 类型/choices 拒绝、空快照回退 parameter-catalog；hot 白名单路径集合等价 + scope=all 广播目标数/target 经 instance 解析 + 部分失败 207 `data.perMachine` + 全不可达 502 + 未注册 400。
- [ ] **Step 2: 运行测试，确认 FAIL**
- [ ] **Step 3: 实现 `param_schema_service`**：按 kind 汇总所有后端 schema 并集；value 的字符串→bool/int/float 转换（draft 用）。
- [ ] **Step 4: template_service / machine deploy 校验改为 schema 优先 + 旧目录兜底**；新增失败码 `invalid_param_value`。
- [ ] **Step 5: hot_update_service 声明源改为 FIELD_CATALOG（不新增热更路径）；转发改为命令队列 + 回执聚合**；审计 detail 追加目标机器数。
- [ ] **Step 6: 运行测试，确认 PASS；运行 `pytest tests/unit/test_template_service.py tests/unit/test_machine_deploy.py tests/integration/test_sessions_api.py -q` 无回归**
- [ ] **Step 7: Commit**

### Task 5: 前端模型注册页 / 服务注册页 / 接线

**Files:**
- Create: `console/frontend/src/api/models.ts`、`src/api/services.ts`、`src/stores/models.ts`、`src/stores/services.ts`、`src/views/ModelsView.vue`、`src/views/ServicesView.vue`、`src/views/models.viewmodel.spec.ts`、`src/views/services.viewmodel.spec.ts`
- Modify: `src/router/index.ts`、`src/layouts/ConsoleLayout.vue`(nav)、`src/i18n/locales/{zh-CN,en-US}/index.ts`、`src/views/DeployView.vue`、`src/views/TemplatesView.vue`
- Test: 上述两个 spec + `src/router/router.spec.ts`

**Interfaces:**
- Consumes: Task 3 的 REST API（camelCase 信封）
- Produces: `modelsApi`/`servicesApi` client；`useModelsStore`/`useServicesStore`；路由 `/console/models`、`/console/services`

- [ ] **Step 1: 写失败测试**：两页 viewmodel 的列表/筛选/详情/同步/验证动作与 API 调用映射；路由与导航可达；DeployView 模型下拉有/无快照两态。
- [ ] **Step 2: 运行 `cd console/frontend && npx vitest run src/views/models.viewmodel.spec.ts src/views/services.viewmodel.spec.ts src/router/router.spec.ts`，确认 FAIL**
- [ ] **Step 3: 实现 api client + store + viewmodel + 页面**（按原型 `console/design/console-refactor-demo.html` 的 `#/models`、`#/services` 形态；沿用 ant-design-vue 组件与 i18n key 命名）。
- [ ] **Step 4: 接线路由/导航/i18n；DeployView 下拉改用 `/api/v1/models`，TemplatesView 字段候选来自 schema**。
- [ ] **Step 5: 运行测试，确认 PASS；`npm run build 2>&1 | Select-String "ModelsView|ServicesView|DeployView|TemplatesView"` 确认无新增类型错误**
- [ ] **Step 6: Commit**

### Task 6: 前台设置与会话热更统一页面 + 对话页清理

**Files:**
- Modify: `console/frontend/src/views/SettingsView.vue`、`src/utils/hotParams.ts`、`src/views/SessionsView.vue`、`src/router/index.ts`
- Delete: `console/frontend/src/utils/session-patch.ts`
- Modify: `console/frontend/src/features/voice/types.ts`、`src/stores/voice.ts`、`src/views/VoiceView.vue`、`src/features/voice/transport/s2s-client.ts`
- Test: `console/frontend/src/views/settingsView.spec.ts`、`src/utils/hotParams.spec.ts`、`src/stores/voice.spec.ts`、`src/features/voice/transport/s2s-client.spec.ts`

**Interfaces:**
- Consumes: Task 4 的 `POST /api/v1/sessions/update`（命令队列转发）、`GET/PUT /settings/front`
- Produces: 统一页面两分区（设置：落库+下发串联；热更：scope/target/createResponse/interruptResponse/language/extensions 直推）；新会话初值从 `/settings/front` 获取

- [ ] **Step 1: 写失败测试**：(a) 能力覆盖清单逐项断言；(b) 两分区 patch 互不污染；(c) 别名消歧专用字段胜出；(d) 2000 字提示词拦截；(e) SettingsDialog 提交体无 voice/instructions + 迁移提示；(f) mock `/settings/front` 新会话初值取落库值+消歧，失败回退默认。
- [ ] **Step 2: 运行四个 spec，确认 FAIL**
- [ ] **Step 3: SettingsView 新增热更分区**（承接 SessionsView 全部字段与按钮语义），patch 组装统一走 `hotParams.ts`。
- [ ] **Step 4: 删除 `session-patch.ts`；SessionsView 改用 hotParams；`/console/session-update` 重定向 `/settings`（查询参数不丢）；导航项移除。**
- [ ] **Step 5: VoiceView/SettingsDialog 移除 voice/instructions 字段与 localStorage 键，保留纯本地偏好并加「本地偏好」标注；`s2s-client.ts` 会话建立前拉取 `/settings/front` 构造初始 instructions/voice。**
- [ ] **Step 6: 运行测试，确认 PASS；`npm run build 2>&1 | Select-String "SettingsView|VoiceView|s2s-client"` 无新增类型错误**
- [ ] **Step 7: Commit**

### Task 7: 全链验收与手工用例

**Files:** 无新增（验收记录写入 `docs/verification/2026-11-29-model-registry-checklist.md`）

- [ ] **Step 1: 后端全量**：`cd console/backend && pytest -q`（记录既有失败与新增失败区分）；pipeline 侧 `pytest -q tests/test_model_cards_export.py tests/test_internal_endpoints.py tests/test_config.py`
- [ ] **Step 2: 前端全量**：`cd console/frontend && npx vitest run` + `npm run build`（过滤既有 vue-tsc 错误）
- [ ] **Step 3: 手工全链**：起本地 pipeline（8765）+ agent 注册 → console 首启可见 17 卡/10 后端/预置模板 → agent 上报 model-cards 与 model-deployments → 服务注册页显示机器-服务-模型关联并验证成功 → 建 schema 引用模板 → 机器 deploy draft 校验 → 统一页设置保存+下发、热更分区定向推送 → 对话页新会话初值来自落库设置。
- [ ] **Step 4: 回滚演练**：迁移 downgrade -2、断开 agent（快照保留 + 回退旧真源）、恢复后重新上报。
- [ ] **Step 5: 记录结果到验收清单并 Commit**

## Self-Review

- Spec §1（映射枚举）/§2（服务形态）为设计梳理，产物在 spec 文档本身；Task 1 落地其机器可读导出。
- Spec §3/§5.2（注册管理+种子）→ Task 2/3；§5.4 R2（Agent 通信）→ Task 3/4；§5.6 R3（服务注册+关联）→ Task 2/3/5；§5.3（前端）→ Task 5/6；测试/迁移/回滚 → Task 2/4/7。
- 类型/命名一致性：`merge_from_reports`/`handle_agent_cards`/`handle_agent_deployments` 在 Task 3 定义，Task 4/5 仅消费；`validate_param(key, value)` 全计划同名；API 路径全计划一致。
- Review Focus 五行分别由 Task 2/6/3/4/4 的测试覆盖。
