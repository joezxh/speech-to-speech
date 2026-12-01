# 管线管理（Pipeline Management）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 console"管线编辑器"升级为"管线管理"：统一管线表（模板/非模板同表）+ 模板 CRUD 与另存/应用 + 机器↔管线关联展示 + 双链路下发。

**Architecture:** 后端新增 `pipe_pipeline` 统一表（Alembic 0035，从 `pipe_draft` 回填），既有草稿端点内部改查新表、对外契约不变；模板端点操作表中 `is_template=true` 行；发布在 `cfg_version` 记 `source_pipeline_id/source_template_id/spec_hash`；新增机器 pipeline-overview 聚合端点（spec_hash 同形对比）。前端新增 `/console/pipelines` 管理页（双 Tab），编辑页 `/console/pipeline` 以 `pipeline_id` 定位、支持两类行，i18n 更名双语同步。

**Tech Stack:** FastAPI + SQLAlchemy 2.0 + Alembic（console/backend）；Vue 3 + TS + vitest（console/frontend）。

**Spec:** `docs/superpowers/specs/2026-12-01-pipeline-management-design.md`（计划与其 §9/§10 决议配套阅读）

## Global Constraints

- 用户可见名"管线管理"；"管线编辑/Pipeline Editor"仅出现在编辑页内。技术标识不改：路由 `name:'pipeline'`、路径 `/console/pipeline`、`PipelineView.vue` 文件名、后端 router 前缀。
- 所有新增用户文案 zh-CN 与 en-US 成对；`console/frontend/src/i18n/locales/{zh-CN,en-US}/` 按域分文件，注册进各自 `index.ts`。
- 新权限码必须同时登记：`console/backend/app/core/permissions.py` 的 `PERMISSION_ROLES`、`console/frontend/src/utils/permissions.ts` 镜像、`utils/permissions.spec.ts` 的码集合断言。
- Alembic 迁移在 `console/backend/alembic/versions/`，编号顺延（下一个是 0035）；生产靠容器入口 `alembic upgrade head`，测试用 `alembic.command.upgrade(cfg, "head")`。
- 既有草稿端点契约不变：`console/backend/tests/integration/test_pipeline_draft.py` 不修改且必须继续通过。
- drift 对比只用 `spec_hash`（canonical-JSON sha256，同引擎 `introspection.py` 算法）；禁止拿 `pipe_engine_snapshot.digest` 与 `cfg_version.yaml_sha256` 直接比。
- 模板删除守卫从严：任何状态（live/publishing/失败/rolled_back）的 `cfg_version` 引用都拒绝删除。
- console 不新增直连引擎路径；逐机下发复用既有 `cfg_machine_draft` + `machines/{id}/deploy`/agent-sync 与 machine_command 回执。
- 后端测试运行：`cd console/backend && python -m pytest tests/<path> -v`（conftest 的 `db_session` 是 SQLite tmp_path fixture；integration `client` fixture 在 `tests/integration/conftest.py`）。前端测试：`cd console/frontend && npm run test`；类型检查 `npm run build`。

## Review Focus

1. 引擎不可达时保存模板 → 校验降级为 structural/runtime 且响应带 `mode`，UI 标注校验级别。Test: Task 3 integration 断言 `mode=="structural"`。
2. 机器快照缺失/过期/graph 无 spec_hash → overview 返回 `unknown/offline`，不得返回 `match`。Test: Task 6 四态参数化测试。
3. 参数目录 registry 外的 key 逐机下发会被渲染层 400 拒收 → 下发确认弹窗把目录外变更明确列为"不可逐机下发、需走发布"，不静默丢弃。Test: Task 11 viewmodel 测试。
4. 编辑页刷新/后退后上下文（pipeline_id/profile/sel/machine_id）必须从 URL 完整恢复。Test: Task 10 viewmodel 测试。
5. 被发布的 cfg_version 引用的模板删除必须 409 并返回引用明细。Test: Task 3 integration 测试。

---

### Task 1: 统一管线表迁移 + PipePipeline 模型

**Files:**
- Create: `console/backend/alembic/versions/0035_pipe_pipeline_and_version_source.py`
- Create: `console/backend/app/models/pipe_pipeline.py`
- Modify: `console/backend/app/models/__init__.py`（import + `__all__` 两处）
- Test: `console/backend/tests/unit/test_migration_0035.py`

**Interfaces:**
- Produces: 表 `pipe_pipeline`，模型 `PipePipeline`（后继任务全部经它读写）。列：`id`(Integer PK)、`name`(String(128) unique not null)、`description`(String(500) nullable)、`is_template`(Boolean not null server_default false)、`template_id`(Integer nullable)、`profile`(String(64) nullable + `UniqueConstraint("profile", name="uq_pipe_pipeline_profile")`)、`schema_version`(Integer not null default 2)、`base_version`(Integer nullable)、`revision`(Integer not null default 1)、`document`(JSON nullable)、`created_by`(String(64))、`created_at`/`updated_at`(DateTime(timezone=True), utcnow default + onupdate)。`cfg_version` 加列：`source_pipeline_id`(Integer nullable)、`source_template_id`(Integer nullable)、`spec_hash`(String(64) nullable)。

- [ ] **Step 1: 写失败测试**（照 `tests/unit/test_migration_0034.py` 的 alembic 命令模式）

```python
# 断言三点：a) upgrade head 后 pipe_pipeline 表存在且含 is_template/template_id/profile 列；
# b) 在 0034 后插入两条 pipe_draft（profile="prod"/"dev"，document、base_version=3、revision=7、schema_version=2、updated_by="op"），
#    upgrade 到 0035 后 pipe_pipeline 出现两行 is_template=false、name==profile、document/base_version/revision 原样搬入、created_by=="op"；
# c) cfg_version 存在新列 source_pipeline_id/source_template_id/spec_hash。
```

- [ ] **Step 2: 跑测试确认失败**：`python -m pytest tests/unit/test_migration_0035.py -v` → FAIL（无该迁移文件）
- [ ] **Step 3: 写迁移**（`revision = "0035_pipe_pipeline_and_version_source"`，`down_revision = "0034_deploy_agent_sync_run"`；upgrade：`op.create_table("pipe_pipeline", ...)` + 三个 `op.add_column("cfg_version", ...)`（带 server_default/nullable），然后 INSERT INTO pipe_pipeline SELECT 回填（name=profile、is_template=false、created_by=updated_by；SQLAlchemy `sa.table()/sa.column()` 构造 + `op.execute`）；downgrade：drop 表 + drop 三列）
- [ ] **Step 4: 写模型**（照 `app/models/pipe_pipeline.py` 全新文件，风格对齐 `app/models/pipe_draft.py`：`from app.db.base import Base, utcnow`，SQLAlchemy 2.0 `Mapped`/`mapped_column`；注册进 `app/models/__init__.py`）
- [ ] **Step 5: 跑测试通过**：同 Step 2 命令 → PASS
- [ ] **Step 6: Commit**：`git add` 上述文件；`git commit -m "feat(console): unified pipe_pipeline table with template fields (migration 0035)"`

### Task 2: 草稿读写切换到 pipe_pipeline（契约不变）

**Files:**
- Create: `console/backend/app/services/pipe_pipeline_service.py`
- Modify: `console/backend/app/routers/pipe_pipeline.py`（draft GET/PUT/discard/merge-param 四个 handler 改调 service）
- Test: `console/backend/tests/integration/test_pipeline_pipeline_rows.py`（新增）+ 既有 `test_pipeline_draft.py`（不改，跑通即契约）

**Interfaces:**
- Produces（`pipe_pipeline_service.py`，后继任务调用）:
  - `get_profile_row(db, profile: str) -> PipePipeline | None`
  - `ensure_profile_row(db, profile: str) -> PipePipeline`（缺则创建：name=profile、is_template=False、schema_version=2、revision=1）
  - `save_profile_row(db, profile: str, *, document: dict, base_version: int | None, schema_version: int, actor: str) -> PipePipeline`（CAS：`base_version` 与行 `revision` 不符 → `ApiError(409)`，错误码形态对齐现 pipe_pipeline.py 草稿 409）
  - `discard_profile_row(db, profile: str) -> bool`
  - `get_row(db, pipeline_id: int) -> PipePipeline | None`
  - `list_rows(db, is_template: bool) -> list[PipePipeline]`
- Produces（响应增量字段）：`GET /pipeline/{profile}/draft` 响应体新增 `pipeline_id: int`、`template_id: int | None`、`is_template: false`（additive，既有字段不动）。

- [ ] **Step 1: 写失败测试**：新 integration 测试复用 `test_pipeline_draft.py` 的本地 `client` fixture 写法（monkeypatch `console_settings.param_config_dir`/`param_catalog_path`、stub `restart_runner.restart` 与 `pool`）——PUT draft 后直接查 `db_session` 断言 `pipe_pipeline` 表出现该 profile 行且 `pipe_draft` 表为空；GET draft 响应含 `pipeline_id`/`template_id`/`is_template` 字段
- [ ] **Step 2: 跑测试确认失败**：`python -m pytest tests/integration/test_pipeline_pipeline_rows.py tests/integration/test_pipeline_draft.py -v` → 新测试 FAIL、旧测试 PASS
- [ ] **Step 3: 实现 service 与 handler 适配**：`pipe_pipeline.py` 四个 draft handler 全部改调 `pipe_pipeline_service`（GET 响应补三个新字段；审计 `OpsAuditRepository.record(...)` 调用保持原 action 名与参数）；不删 `pipe_draft.py` 模型与路由内其它引用（events/graph/publish 不动）
- [ ] **Step 4: 跑测试通过**：同 Step 2 命令 → 全 PASS
- [ ] **Step 5: Commit**：`git commit -m "feat(console): pipeline draft endpoints read/write pipe_pipeline (contract unchanged)"`

### Task 3: 权限码 + 管线/模板查询与模板 CRUD 端点

**Files:**
- Modify: `console/backend/app/core/permissions.py`（`PERMISSION_ROLES` 加 `"console:pipeline-template:query": frozenset({"admin","operator"})`、`"console:pipeline-template:write": frozenset({"admin"})`）
- Create: `console/backend/app/services/pipe_template_service.py`
- Create: `console/backend/app/routers/pipe_templates.py`
- Modify: `console/backend/app/core/router_registry.py`（import + `app.include_router(pipe_templates.router)`）
- Test: `console/backend/tests/integration/test_pipeline_templates_api.py`

**Interfaces:**
- Consumes: Task 2 `pipe_pipeline_service.get_row/list_rows/get_profile_row`；`pipe_validate_service.validate(profile, yaml_text, *, environ=None, mode=None)`；`pipe_document_service.normalize_document(document)`；`renderer_service.dump_yaml(...)`；`require_permission(code)`（`app/core/permissions.py`）。
- Produces（`pipe_template_service.py`）:
  - `create_template(db, *, name: str, description: str, document: dict, schema_version: int, actor: str) -> PipePipeline`（name 冲突 → `ApiError(409, "NAME_CONFLICT")`）
  - `update_template(db, template_id: int, *, name, description, document, revision: int, actor: str) -> PipePipeline`（行 revision 不符 → 409 `"REVISION_CONFLICT"`；行非模板 → 404）
  - `delete_template(db, template_id: int, actor: str) -> dict`（任何状态 `CfgVersion.source_template_id == id` → 409 `"TEMPLATE_IN_USE"`，detail 携带 `versions: [{version, profile, status}]` 与指引文案 key；零引用物理删除）
  - `validate_template_document(db, document: dict, *, schema_version: int) -> dict`（yaml_text = `dump_yaml(normalize_document(document))`；校验 profile 固定 `"prod"`，environ 解析方式照抄 `pipe_pipeline.py` 现有 validate handler；返回 `{ok, mode, diagnostics, profile_used}`）
  - `usage_summary(db, template_id: int) -> dict`（`referenced_versions`/`profiles`/`machine_count`/`last_published_at`：反查 `CfgVersion.source_template_id`；machine_count 本任务先返回 0 占位，Task 4 重命名 `resolve_machine_profile` 后补全为按回落链解析计数）
- Produces（`pipe_templates.py`，`router = APIRouter(prefix="/api/v1/pipeline/templates", tags=["pipeline"])`）:
  - `GET ""` 列表（query 权限）→ `[{id,name,description,schema_version,node_count,created_at,updated_at,usage}]`
  - `GET "/{template_id}"` 详情（含 `document`）
  - `POST ""` 创建、`PUT "/{template_id}"`（body 含 `revision` CAS）、`DELETE "/{template_id}"`（均 write 权限）
  - `POST "/validate"`（body：`{document, schema_version}` → validate_template_document；注意路由须声明在 `/{template_id}` 之前或用 int converter 避免吞并）
- Produces（同文件另挂到 `pipe_pipeline.py` 已有 `/api/v1` 前缀上更简单——在 `pipe_pipeline.py` 内新增）：
  - `GET "/pipeline/pipelines"`（require_user；query `is_template: bool = False`）→ 每行 `{id,name,profile,is_template,template_id,schema_version,revision,node_count,published:{version,status,created_at}|None,machine_count}`
  - `GET "/pipeline/pipelines/{pipeline_id}"`（require_user）→ 行详情含 `document`
  - `published` 取该 profile 最新 cfg_version 行；`machine_count` 本任务返回 0 占位，Task 4 补全（两任务接口字段名以此处为准）

- [ ] **Step 1: 写失败测试**（integration）：admin 创建模板 201；重名 409 NAME_CONFLICT；PUT 带过期 revision 409 REVISION_CONFLICT；`POST /validate` 在引擎不可达 stub 下返回 `mode=="structural"`；构造一条 `cfg_version(source_template_id=id, status="live")` 后 DELETE → 409 且 detail 含 versions；无引用 DELETE → 200；GET `/pipeline/pipelines` 只返回非模板行；GET `/pipeline/pipelines/{id}` 含 document；operator 用户可 query、不可 write（403）
- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 实现**（permissions 两个码 → service → router → registry）
- [ ] **Step 4: 跑测试通过**；并跑 `python -m pytest tests/integration/test_templates_api.py -v` 确认既有参数模板 API 无回归
- [ ] **Step 5: Commit**：`git commit -m "feat(console): pipeline template CRUD + unified pipeline rows endpoints"`

### Task 4: save-as-template 与 apply-draft 端点

**Files:**
- Modify: `console/backend/app/services/pipe_template_service.py`（加两个函数）
- Modify: `console/backend/app/routers/pipe_templates.py` + `pipe_pipeline.py`（挂路由）
- Test: `console/backend/tests/integration/test_pipeline_template_actions.py`

**Interfaces:**
- Consumes: Task 2/3 全部 service 函数；`agent_config_service._resolve_profile(db, machine)`（重命名为公开 `resolve_machine_profile(db, machine) -> str`，保留 `_resolve_profile = resolve_machine_profile` 兼容别名，供 Task 3 的 usage_summary 与 Task 5 overview 复用）。
- Produces:
  - `save_as_template(db, pipeline_id: int, *, name: str, description: str, actor: str) -> PipePipeline`（行必须非模板否则 404；复制 document/profile 无关字段：is_template=True、template_id=None、profile=None、revision=1、schema_version 沿用原行；name 冲突 409）
  - `apply_draft(db, template_id: int, *, profile: str, actor: str) -> PipePipeline`（模板行 → 目标 profile 非模板行 `ensure_profile_row`；覆盖写入 document，`template_id=模板行 id`；`schema_version` 不一致 → `ApiError(409, "SCHEMA_MISMATCH")`，detail 提示走既有 `upgrade/preview`）
  - 路由：`POST "/api/v1/pipeline/pipelines/{pipeline_id}/save-as-template"`（write 权限，body `{name, description?}`）、`POST "/api/v1/pipeline/templates/{template_id}/apply-draft"`（write 权限，body `{profile}`），均带审计 record

- [ ] **Step 1: 写失败测试**：非模板行 save-as-template → 新模板行字段断言（is_template=True、document 相同、profile None、revision=1），原行不变；重名 409；对模板行 save-as-template → 404。apply-draft → 目标 profile 行 document 为模板 document、template_id==模板 id；schema_version 不一致 → 409 SCHEMA_MISMATCH
- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 实现**（`_resolve_profile` 重命名为公开 `resolve_machine_profile` 并保留别名 + 两个 service 函数 + 路由 + 补全 Task 3 的 `usage_summary.machine_count` 与 `GET /pipeline/pipelines` 的 `machine_count`）
- [ ] **Step 4: 跑测试通过**（含 Task 3 测试回归）
- [ ] **Step 5: Commit**：`git commit -m "feat(console): save-as-template and apply-draft actions"`

### Task 5: publish 透传来源与 spec_hash

**Files:**
- Modify: `console/backend/app/services/publish_flow_service.py`（`publish_document` 内 cfg_version 写入点 L389-396 附近；`_sha` 旁加 `_spec_hash(text)`）
- Modify: `console/backend/app/models/cfg_version.py`（三列 Mapped 声明，对齐迁移 0035）
- Test: `console/backend/tests/integration/test_publish_source.py`

**Interfaces:**
- Consumes: Task 2 草稿行（读 `template_id`、行 `id`）；`CfgVersionRepository.create(...)`（加可选 kwargs `source_pipeline_id/source_template_id/spec_hash`）。
- Produces: 发布后 cfg_version 行带三字段。`_spec_hash(text) -> str`：`hashlib.sha256(json.dumps(yaml.safe_load(text), sort_keys=True, separators=(",",":"), ensure_ascii=False).encode()).hexdigest()`（与引擎 `speech_to_speech/pipeline/spec/introspection.py` 同算法）。

- [ ] **Step 1: 写失败测试**：照 `test_pipeline_draft.py` 的 client fixture 走完整 PUT draft（先 apply-draft 一个模板使 template_id 非空）→ publish → 断言最新 cfg_version 行 `source_pipeline_id == 草稿行 id`、`source_template_id == 模板 id`、`spec_hash == len 64 且等于 _spec_hash(yaml_text)`
- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 实现**（`publish_document` 读草稿行两字段 + 算 spec_hash → `versions.create(...)` 透传）
- [ ] **Step 4: 跑测试通过**；回归 `python -m pytest tests/integration/test_publish.py tests/unit/test_publish_flow.py -v`
- [ ] **Step 5: Commit**：`git commit -m "feat(console): publish records source pipeline/template and spec_hash"`

### Task 6: 机器 pipeline-overview 聚合端点

**Files:**
- Create: `console/backend/app/services/machine_pipeline_overview_service.py`
- Modify: `console/backend/app/routers/bas_machines.py`（两个 GET 端点；权限依赖照抄该文件机器列表端点现用依赖）
- Test: `console/backend/tests/integration/test_machines_pipeline_overview.py`

**Interfaces:**
- Consumes: `agent_config_service.resolve_machine_profile(db, machine)`（Task 4）；`PipeEngineSnapshot`（`app/models/pipe_engine_snapshot.py`，machine 唯一行：catalog/graph/engine_info/digest/pipeline_version + 上报时间列）；最新 `CfgVersion`（按 profile）；`PipePipeline`（source_pipeline_id → 模板行 name）。
- Produces:
  - `build_overview(db, machine) -> dict`：键 `machine_id, name, role, state, profile, pipeline:{name, version, schema_version, published_at, template_id, template_name, source:"template"|"direct"|None}, snapshot_compare:"match"|"drift"|"offline"|"unknown", models_summary, services_summary, params_summary, last_report_at, last_command`
  - `list_overviews(db) -> list[dict]`
  - 对比规则：cfg_version.spec_hash 与 `snapshot.graph["spec_hash"]` 同为 64 位 hex 才比较 → 相等 `"match"`、不等 `"drift"`；快照行缺失或上报时间超过 `SNAPSHOT_STALE_FACTOR * 心跳间隔`（模块级常量，心跳间隔取 console 配置既有值）→ `"offline"`；graph 无 `spec_hash` 键 → `"unknown"`；机器未发布过配置 → pipeline/snapshot_compare 为 `None/"unknown"`。models/services/params 摘要从 `snapshot.graph` 提取，缺失项为 `None`（前端显示"未知"）
  - 路由：`GET "/machines/pipeline-overview"`（列表）与 `GET "/machines/{machine_id}/pipeline-overview"`（单机；静态路由须注册在动态 `{machine_id}` 路由之前）

- [ ] **Step 1: 写失败测试**：四态参数化——(a) 快照 graph.spec_hash == cfg_version.spec_hash → `match`；(b) 不等 → `drift`；(c) 无快照行 → `offline`；(d) graph 无 spec_hash → `unknown`；另断言 template_name 回填（source_pipeline_id 关联）与列表端点含全部机器
- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 实现** service 与路由
- [ ] **Step 4: 跑测试通过**；回归 `tests/integration/test_machines_pipeline_pull.py`
- [ ] **Step 5: Commit**：`git commit -m "feat(console): machines pipeline-overview aggregate endpoint"`

### Task 7: 前端更名 + 管理页骨架（双 Tab）+ i18n 域文件

**Files:**
- Modify: `console/frontend/src/i18n/locales/zh-CN/nav.ts`（`pipeline: '管线管理'`）、`en-US/nav.ts`（`'Pipeline Management'`）、`zh-CN/pipeline.ts`（`title: '管线编辑'`；en-US/pipeline.ts `title` 保持 `'Pipeline Editor'`）
- Create: `console/frontend/src/i18n/locales/{zh-CN,en-US}/pipelineManage.ts`（域键见 Task 8/9/10 使用处；本任务先建 `tabs.pipelines/tabs.templates`、`col.*`、`action.edit/action.saveAsTemplate`、`badge.sourceTemplate` 等骨架键）
- Modify: 两语言 `i18n/locales/{zh-CN,en-US}/index.ts`（注册 pipelineManage）
- Create: `console/frontend/src/views/PipelineManageView.vue` + `console/frontend/src/views/pipeline-manage.viewmodel.ts` + `console/frontend/src/views/pipeline-manage.viewmodel.spec.ts`
- Modify: `console/frontend/src/router/index.ts`（新增 `{ path: 'pipelines', name: 'pipeline-manage', component: () => import('@/views/PipelineManageView.vue'), meta: { navGroup: 'ops', navKey: 'nav.pipeline', navIcon: 'pipeline', navOrder: 22 } }`；并把既有 pipeline 路由 meta 中的 `navGroup/navKey/navIcon` 移除，使其退出侧栏派生）
- Modify: `console/frontend/src/router/router.spec.ts`、`src/router/nav.spec.ts`、`src/i18n/i18n.spec.ts`

**Interfaces:**
- Produces（`pipeline-manage.viewmodel.ts`）: `type PipelineTab = 'pipelines' | 'templates'`；`buildManageTabs(): {key: PipelineTab, label: string}[]`（i18n 取词）；`toEditorQuery(row): Record<string,string>`（非模板行 → `{pipeline_id: String(row.id), profile: row.profile}`；模板行 → `{pipeline_id: String(row.id)}`）。
- Produces（`pipeline.ts` API 模块，`src/features/pipeline/api/pipeline.ts` 新增方法，供 Task 8-10）: `listPipelineRows(): Promise<PipelineRowSummary[]>`、`getPipelineRow(id: number)`、`listTemplates(): Promise<TemplateSummary[]>`、`getTemplate(id: number)`、`createTemplate(body)`、`updateTemplate(id, body)`、`deleteTemplate(id)`、`validateTemplate(body)`、`saveAsTemplate(id, body)`、`applyDraft(id, body)`（路径与 Task 3/4 端点一一对应）。

- [ ] **Step 1: 写失败测试**：`router.spec` 断言新路由存在且 pipeline 路由不再出现在派生导航；`nav.spec` 断言侧栏"管线管理"项指向 `/console/pipelines`；`i18n.spec` 之外新增断言：zh-CN 全 locale 深度遍历无字符串含"管线编辑器"（en-US 断言排除 `pipeline.title` 白名单键）；viewmodel spec 断言 `buildManageTabs` 两项与 `toEditorQuery` 两形态
- [ ] **Step 2: 跑测试确认失败**：`cd console/frontend && npm run test -- --reporter=verbose 2>&1 | grep -E "router|nav|i18n|pipeline-manage"`
- [ ] **Step 3: 实现**（i18n 三处更名 + 新域文件与注册 + 视图骨架：顶栏标题 `pipelineManage.title`、两个 Tab 用 `buildManageTabs`、Tab 内容先渲染空态文案 `pipelineManage.empty.*`、Tab1 行点击已可输出 toEditorQuery）
- [ ] **Step 4: 跑测试通过** + `npm run build`（vue-tsc 无新错误）
- [ ] **Step 5: Commit**：`git commit -m "feat(console-web): pipeline management landing view and i18n rename"`

### Task 8: 管理页 Tab1 管线列表 + 另存为模板

**Files:**
- Modify: `console/frontend/src/views/PipelineManageView.vue`、`pipeline-manage.viewmodel.ts`、`pipeline-manage.viewmodel.spec.ts`、`src/features/pipeline/api/pipeline.ts`（Task 7 已声明的方法在此真正接线）
- Test: `pipeline-manage.viewmodel.spec.ts` 扩展

**Interfaces:**
- Consumes: Task 7 API 方法；后端 `GET /pipeline/pipelines` 行结构（Task 3）。
- Produces（viewmodel）: `mapPipelineRows(rows): PipelineRowVm[]`（发布状态徽标映射 published/unpublished；node_count 缺失 → "未知"）；`saveAsTemplateAction(row, name): Promise<{pipeline_id:number}>`（调 saveAsTemplate API，409 NAME_CONFLICT → 返回 `{error:'NAME_CONFLICT'}`）；另存为模板成功后 emit 跳转 `{pipeline_id: 新 id}` 进入模板编辑。

- [ ] **Step 1: 写失败测试**：`mapPipelineRows` 对 published/None/machine_count 缺失三种输入的映射；`saveAsTemplateAction` 成功/409 两分支（mock API）
- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 实现**（Tab1 表格列：名称、发布状态、schema_version、节点数、关联机器数、最近发布、操作[进入编辑/另存为模板]；另存为模板走确认弹窗输入名称；加载/失败/空态文案齐全）
- [ ] **Step 4: 跑测试通过** + `npm run build`
- [ ] **Step 5: Commit**：`git commit -m "feat(console-web): pipelines tab with save-as-template"`

### Task 9: 管理页 Tab2 模板列表 + 编辑抽屉 + 删除守卫 UI

**Files:**
- Create: `console/frontend/src/components/pipeline/TemplateDrawer.vue`
- Modify: `console/frontend/src/views/PipelineManageView.vue`、`pipeline-manage.viewmodel.ts`、`pipeline-manage.viewmodel.spec.ts`
- Test: `pipeline-manage.viewmodel.spec.ts` + `console/frontend/src/components/pipeline/templateDrawer.spec.ts`

**Interfaces:**
- Consumes: Task 7 模板 API 方法；validate 响应 `{ok, mode, diagnostics, profile_used}`。
- Produces（viewmodel）: `mapTemplateRows(rows): TemplateRowVm[]`（usage → 引用徽标文案：未被引用 / N 个版本·M 台机器）；`deleteTemplateAction(id): Promise<{ok:true} | {ok:false, reason:'TEMPLATE_IN_USE', versions:[...]}>`；`mapDiagnostics(result): {level:'structural'|'runtime'|'engine', items:[...]}`（`structural` 时 UI 标注"结构级校验（引擎不可达）"）。

- [ ] **Step 1: 写失败测试**：`mapTemplateRows` 引用徽标两形态；`deleteTemplateAction` 409 分支返回引用明细；`mapDiagnostics` structural 标注；抽屉组件 spec：保存前必调 validate、validate 失败渲染 diagnostics 列表、mode==structural 显示降级提示
- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 实现**（Tab2 表格列：名称、描述、schema_version、节点数、引用状态、创建/更新时间、最近发布、操作[编辑/用作草稿/删除]；TemplateDrawer：document JSON 编辑器 + "载入既有管线"下拉（listPipelineRows）+ 保存前 validate；删除二次确认弹窗，被引用时展示版本/profile 明细与解除指引、禁用确认按钮；"用作草稿"选目标 profile → applyDraft API → 409 SCHEMA_MISMATCH 时弹既有 upgrade 引导文案）
- [ ] **Step 4: 跑测试通过** + `npm run build`
- [ ] **Step 5: Commit**：`git commit -m "feat(console-web): templates tab with drawer and delete guard UI"`

### Task 10: 编辑页 pipeline_id 定位与两类行模式

**Files:**
- Modify: `console/frontend/src/views/PipelineView.vue`、`src/features/pipeline/pipeline.viewmodel.ts`、`src/features/pipeline/pipeline.viewmodel.spec.ts`
- Modify: `console/frontend/src/features/pipeline/api/pipeline.ts`（getDraft 响应类型加 `pipeline_id/template_id/is_template`）
- Test: `pipeline.viewmodel.spec.ts` 扩展

**Interfaces:**
- Consumes: Task 2 草稿响应新字段；Task 3 `getPipelineRow(id)`；Task 6 overview 单机端点（`src/api/machines.ts` 新增 `getMachinePipelineOverview(machineId)`）。
- Produces（viewmodel）: `resolveEditorContext(route.query): {pipeline_id?: number, profile: string, machine_id?: number, sel?: string}`（非法/缺失回落：无 pipeline_id 时按 profile 走 getDraft 旧路径）；`isTemplateRow(row): boolean`；`templateBadge(row): string | null`（非模板行且有 template_id → 徽标文案 key）。

- [ ] **Step 1: 写失败测试**：`resolveEditorContext` 对 `{pipeline_id:'7', profile:'prod', machine_id:'3', sel:'asr-1'}` 的解析与对空 query 的回落；`templateBadge` 有/无 template_id 两形态；模板行模式下操作集（无发布按钮、有"用作草稿"）
- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 实现**：PipelineView onMounted 读 query → pipeline_id 存在时 `getPipelineRow` 加载（模板行 → 保存走 `updateTemplate`，隐藏 publish/discard，顶栏"正在编辑模板"标注与"用作草稿"入口；非模板行 → 既有流程 + 来源模板徽标 + machine_id 时顶栏挂"下发到机器"入口与该机 overview 摘要卡）；`sel` 命中 `document.nodes`/trunk 时自动选中打开 NodeInspector；全部状态由 URL 恢复，不加内存态
- [ ] **Step 4: 跑测试通过** + `npm run build`
- [ ] **Step 5: Commit**：`git commit -m "feat(console-web): editor opens by pipeline_id with template/machine context"`

### Task 11: 下发确认链路（PublishChecklist 扩展 + 参数下发弹窗）

**Files:**
- Modify: `console/frontend/src/components/pipeline/PublishChecklist.vue`（新增受影响机器清单段 + 来源模板段）
- Create: `console/frontend/src/components/pipeline/DispatchConfirmModal.vue`
- Create: `console/frontend/src/features/pipeline/machineDispatch.ts` + `machineDispatch.spec.ts`
- Modify: `console/frontend/src/views/PipelineView.vue`（顶栏"下发到机器…"接弹窗）、`src/i18n/locales/{zh-CN,en-US}/pipelineManage.ts`（machineDispatch 段）
- Test: `machineDispatch.spec.ts`

**Interfaces:**
- Consumes: Task 6 overview（前端 `getMachinePipelineOverview` / 新增 `listMachinePipelineOverviews()`）；参数目录 effect 字段（catalog API 已有 `getCatalog`）；既有 `machineConfigApi`（`src/api/machineConfig.ts`）与 `issueMachineCommand`（`src/api/machines.ts`）。
- Produces（`machineDispatch.ts` 纯函数）:
  - `splitByEffect(catalog, changedKeys): {hot: string[], restart: string[], outside: string[]}`（目录内 key 按 effect 分组；目录外 → `outside`，UI 文案"不可逐机下发，需走发布"）
  - `buildDispatchConfirmState(overview, split): {machineLabel, pipelineLabel, snapshotState, interruptionWarning: boolean, blocked: boolean}`（snapshot_compare 非 match 时 blocked 仅告警不阻断；restart 非空 → interruptionWarning=true）
  - `mapDispatchError(err): {code: string, messageKey: string}`（machine_command 失败态/HTTP 状态 → agent_unreachable/queue_failed/offline/validation_failed/engine_error 五类映射）
  - PublishChecklist 受影响机器清单数据：`pickAffectedMachines(overviews, profile): MachineOverview[]`（resolved profile 相等的机器）

- [ ] **Step 1: 写失败测试**：`splitByEffect` 三桶（含目录外 key）；`buildDispatchConfirmState` 的 interruptionWarning/blocked 两形态；`mapDispatchError` 五类映射；`pickAffectedMachines` 过滤
- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 实现**：DispatchConfirmModal（目标机器/实例/pipeline、变更摘要、hot/restart 分组、中断警告、实例状态、drift/unknown 标注、outside 清单指向发布、确认按钮 loading、失败展示 mapDispatchError 结果与命令 id）→ 确认调既有机器配置下发 API（machineConfigApi / issueMachineCommand，按现状既有入口）；PublishChecklist 扩展两段（机器清单来自 pickAffectedMachines；来源模板名取草稿响应 template_id → listTemplates 反查）
- [ ] **Step 4: 跑测试通过** + `npm run build`
- [ ] **Step 5: Commit**：`git commit -m "feat(console-web): dispatch confirm flow for per-machine params and publish checklist"`

### Task 12: 机器页管线列 + 跳转 + i18n 收尾

**Files:**
- Modify: `console/frontend/src/views/InstancesView.vue`、`src/views/machines.viewmodel.ts`、`src/views/machines.viewmodel.spec.ts`
- Modify: `console/frontend/src/i18n/locales/{zh-CN,en-US}/machines.ts`（管线列/徽标键）
- Test: `machines.viewmodel.spec.ts` 扩展；`i18n.spec.ts`（zh 无"管线编辑器"断言如 Task 7 已加则此处跑全量）

**Interfaces:**
- Consumes: Task 6 overview；Task 7 `toEditorQuery`。
- Produces（machines.viewmodel）: `attachPipelineColumns(rows, overviews): MachineRowVm[]`（列值：生效 profile、管线来源名/模板名、snapshot_compare 徽标 match/drift/offline/unknown → 四色文案 key）；`editorJumpQuery(row): Record<string,string>`（machine_id + 解析 profile 的非模板行 pipeline_id，经 listPipelineRows 按 profile 反查）。

- [ ] **Step 1: 写失败测试**：`attachPipelineColumns` 四态徽标映射与"未知"回填；`editorJumpQuery` 输出含 machine_id/pipeline_id/profile
- [ ] **Step 2: 跑测试确认失败**
- [ ] **Step 3: 实现**（机器页加"管线"列 + 行内展开摘要面板：profile、管线来源、对比徽标、最近上报、最近下发；"编辑管线"跳转 `/console/pipeline?`+editorJumpQuery）
- [ ] **Step 4: 跑测试通过** + `npm run build`
- [ ] **Step 5: Commit**：`git commit -m "feat(console-web): machine page pipeline column and editor jump"`

### Task 13: 全量回归

**Files:** 无新文件；只跑验证。

- [ ] **Step 1: 后端全量**：`cd console/backend && python -m pytest tests -q` → 与改动前基线对照（既有失败集合不得扩大）
- [ ] **Step 2: 前端全量**：`cd console/frontend && npm run test` → 全绿；`npm run build` → vue-tsc 无新增错误
- [ ] **Step 3: i18n 手工核对**：zh-CN locale 目录 grep"管线编辑器"零命中；en-US `pipeline.title` 为唯一 "Pipeline Editor" 白名单
- [ ] **Step 4: Commit（如有零散修复）**：`git commit -m "fix(console): pipeline management regression fixes"`
