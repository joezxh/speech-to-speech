---
name: schema-module-refactor
overview: 对 console 数据库全部活跃表按五大业务模块统一前缀与职责，合并模板体系，下线废弃配置面，并同步迁移后端、前端、测试与验证链路。
todos:
  - id: baseline
    content: 冻结 Alembic/测试基线，备份数据库并记录回滚方式
    status: completed
  - id: naming
    content: 定义最终表名映射与 schema 测试
    status: completed
  - id: migration
    content: 实现 0056 数据保留迁移、sess_tool_call 与离线 SQL
    status: completed
  - id: metadata
    content: 改造元数据模块 ORM/仓储/服务/路由并下线 console catalog
    status: completed
  - id: config-templates
    content: 配置模块改名并合并两套模板体系
    status: completed
  - id: ops-session-callback
    content: 改造运维、对话、回调模块并接入工具调用记录
    status: completed
  - id: frontend
    content: 前端删除废弃界面并接入新模块契约
    status: completed
  - id: validate
    content: 执行后端/前端全量验证、迁移演练与浏览器冒烟
    status: in_progress
isProject: false
---

# 数据库模块重构实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将当前 46 张活跃表按元数据、配置管理、运维管理、对话记录、回调管理五模块重构，统一表前缀与归属，合并两套模板体系，并废弃 `cfg_front_setting` 与 `meta_catalog_console_entry` 的前台/控制台配置界面。

**Architecture:** 采用“先冻结清单与备份、再逐模块迁移表与代码、最后统一验证”的渐进式策略。所有物理表变更通过新增 Alembic 迁移链完成，所有写表代码通过仓储层收敛改名，前端仅改 API 契约与展示入口，不直接依赖表名。

**Tech Stack:** FastAPI、SQLAlchemy、Alembic、SQLite/PostgreSQL、Vue 3、TypeScript、Vitest、pytest、ruff。

## Global Constraints

- 执行前记录 `alembic heads`、`alembic current`、sqlite/PG 备份与测试基线；未确认单头不得执行迁移。
- 目标表前缀严格遵循：`mdl_`（元数据）、`bas_`/`cfg_`（配置）、`ops_`（运维）、`sess_`（对话）、`cb_`（回调）。
- 模板采用用户确认方案：一个配置模板模块、两张物理表：`cfg_pipeline_template`（完整 pipeline 模板）与 `cfg_model_stage_template`（单模型单阶段参数模板）。
- 废弃 `cfg_front_setting` 与 `meta_catalog_console_entry` 的数据、接口与界面；不迁移到新表。
- 未点名表按职责归类：`bas_user` 保留配置基础身份表；`bas_voice` 迁入元数据模块为 `mdl_voice`；`tool_definition`/`tool_calendar_event` 迁入会话工具模块为 `sess_tool_definition`/`sess_tool_calendar_event`；`pipe_engine_snapshot` 迁入运维为 `ops_engine_snapshot`；`pipe_turn_event` 迁入对话记录为 `sess_turn_event`；`deploy_agent_sync_run` 迁入运维为 `ops_agent_sync_run`。
- 运维模块保留所有现有 `ops_*` 表，不因本次改名丢失历史数据。
- 对话模块新增 `sess_tool_call`，用于记录会话中的工具调用。
- 所有迁移必须支持 SQLite 与 PostgreSQL，离线 SQL 由 `scripts/dump_schema_sql.py` 重新生成，禁止手改生成物。
- 不使用 skip/xfail 消化迁移或接口失败；保持现有已知失败清单，新增失败必须修复。

---

### Task 0: 基线与数据保护

**Files:**

- Modify: `console/backend/docs/config-audit/README.md`（如不存在则创建）
- Test: `console/backend/tests/unit/test_schema_sql.py`

**Interfaces:**

- Consumes: 当前工作树、Alembic 迁移链、测试套件。
- Produces: 迁移前基线记录、备份文件、回滚说明。

- [ ] **Step 1: 冻结基线**

Run:

```bash
cd d:/work/qwen-audio-agent/speech-to-speech-src/console/backend
alembic heads
alembic current
pytest -q
```

Expected: 单一 head；记录当前 revision、测试通过与失败清单。

- [ ] **Step 2: 备份数据库**

Run（SQLite）:

```bash
sqlite3 <db> ".backup '<backup-path>'"
```

Run（PostgreSQL）:

```bash
pg_dump -Fc -f <backup-path> "$CONSOLE_DATABASE_URL"
```

Expected: 备份可恢复；记录时间与校验值。

- [ ] **Step 3: 导出 46 张活跃表行数与关键表快照**

Run:

```bash
python scripts/dump_schema_sql.py
```

Expected: 当前 init SQL 与迁移链一致，输出文件仅作为基线，不手改。

- [ ] **Step 4: 提交**

```bash
git add docs/config-audit/README.md
git commit -m "docs: record schema refactor baseline"
```

---

### Task 1: 建立统一命名清单与迁移骨架

**Files:**

- Create: `console/backend/docs/config-audit/table-rename-map.md`
- Create: `console/backend/alembic/versions/0056_schema_module_refactor.py`
- Test: `console/backend/tests/unit/test_schema_sql.py`

**Interfaces:**

- Consumes: 探索清单中的 46 张表与分类决策。
- Produces: 唯一重命名映射、Alembic revision `0056_schema_module_refactor`。

- [ ] **Step 1: 写入重命名映射**

至少包含：

```text
meta_catalog_entry -> mdl_parameter_catalog
bas_voice -> mdl_voice
tool_definition -> sess_tool_definition
tool_calendar_event -> sess_tool_calendar_event
pipe_engine_snapshot -> ops_engine_snapshot
pipe_turn_event -> sess_turn_event
deploy_agent_sync_run -> ops_agent_sync_run
cfg_template -> cfg_model_stage_template
cfg_profile_doc -> cfg_profile_baseline
```

模板拆分映射：

```text
pipe_pipeline WHERE is_template=true -> cfg_pipeline_template
pipe_pipeline WHERE is_template=false -> cfg_pipeline_instance
pipe_pipeline_model -> cfg_pipeline_template_model
pipe_pipeline_service -> cfg_pipeline_template_service
```

- [ ] **Step 2: 写迁移测试断言**

```python
def test_final_table_names(engine):
    names = set(inspect(engine).get_table_names())
    expected = {
        "mdl_provider", "mdl_backend", "mdl_card", "mdl_card_voice",
        "mdl_service", "mdl_deployment", "mdl_parameter_catalog", "mdl_voice",
        "bas_cluster", "bas_machine", "bas_instance", "bas_user",
        "cfg_config", "cfg_machine_value", "cfg_machine_draft",
        "cfg_agent_config_version", "cfg_profile_baseline",
        "cfg_pipeline_template", "cfg_pipeline_template_model",
        "cfg_pipeline_template_service", "cfg_model_stage_template",
        "ops_workload", "ops_instance_runtime", "ops_instance_metric",
        "ops_proxy_metric", "ops_allocator_lease", "ops_token_metric",
        "ops_backend_metric", "ops_turn_latency", "ops_lb_rule",
        "ops_lb_affinity", "ops_lb_route_log", "ops_machine_command",
        "ops_audit", "ops_engine_snapshot", "ops_agent_sync_run",
        "sess_record", "sess_message", "sess_clip", "sess_turn_event",
        "sess_tool_definition", "sess_tool_calendar_event", "sess_tool_call",
        "cb_target", "cb_delivery_log",
    }
    assert expected <= names
    assert "cfg_front_setting" not in names
    assert "meta_catalog_console_entry" not in names
    assert "pipe_pipeline" not in names
```

- [ ] **Step 3: Run failing test**

Run: `pytest tests/unit/test_schema_sql.py -q`
Expected: FAIL because revision `0056` and final names not present.

- [ ] **Step 4: 提交**

```bash
git add docs/config-audit/table-rename-map.md console/backend/tests/unit/test_schema_sql.py
git commit -m "test: define final schema module naming"
```

---

### Task 2: 新增 0056 迁移并保留数据

**Files:**

- Create: `console/backend/alembic/versions/0056_schema_module_refactor.py`
- Modify: `console/backend/alembic/sql/init-sqlite.sql`
- Modify: `console/backend/alembic/sql/init-postgresql.sql`
- Test: `console/backend/tests/unit/test_schema_sql.py`

**Interfaces:**

- Consumes: Task 1 rename map。
- Produces: 单 head `0056_schema_module_refactor`，所有目标表存在。

- [ ] **Step 1: 实现 upgrade 的复制式重命名与数据搬运**

For every renamed table:

```python
def _rename_or_copy(op, source, target, select_sql, insert_sql):
    if table_exists(op, source):
        op.execute(f"CREATE TABLE IF NOT EXISTS {target} AS SELECT * FROM {source} WHERE 1=0")
        op.execute(f"INSERT INTO {target} {select_sql} FROM {source}")
        op.drop_table(source)
```

对 `pipe_pipeline` 分三路复制：

```sql
INSERT INTO cfg_pipeline_template SELECT * FROM pipe_pipeline WHERE is_template = true;
INSERT INTO cfg_pipeline_instance SELECT * FROM pipe_pipeline WHERE is_template = false;
```

绑定表连同 `pipeline_id` 改指向 `cfg_pipeline_template.id`。

- [ ] **Step 2: 创建 `sess_tool_call`**

```python
op.create_table(
    "sess_tool_call",
    sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
    sa.Column("session_id", sa.Integer, sa.ForeignKey("sess_record.id", ondelete="CASCADE"), nullable=False),
    sa.Column("message_id", sa.Integer, sa.ForeignKey("sess_message.id", ondelete="SET NULL"), nullable=True),
    sa.Column("tool_name", sa.String(128), nullable=False),
    sa.Column("arguments_json", sa.JSON, nullable=False, server_default="{}"),
    sa.Column("result_json", sa.JSON, nullable=True),
    sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
    sa.Column("error", sa.Text, nullable=True),
    sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
)
op.create_index("ix_sess_tool_call_session_id", "sess_tool_call", ["session_id"])
```

- [ ] **Step 3: 删除废弃表**

```python
op.drop_table("cfg_front_setting")
op.drop_table("meta_catalog_console_entry")
```

- [ ] **Step 4: downgrade 重建空表结构**

```python
def downgrade():
    # 按 0055 的反向顺序重建旧表结构；不承诺恢复用户数据
    pass
```

- [ ] **Step 5: 重生成离线 SQL**

Run:

```bash
python scripts/dump_schema_sql.py
pytest tests/unit/test_schema_sql.py -q
```

Expected: PASS；`cfg_front_setting`/`meta_catalog_console_entry` 不在最终 schema。

- [ ] **Step 6: 提交**

```bash
git add alembic/versions/0056_schema_module_refactor.py alembic/sql/init-sqlite.sql alembic/sql/init-postgresql.sql tests/unit/test_schema_sql.py
git commit -m "feat: add schema module refactor migration"
```

---

### Task 3: 元数据模块模型与仓储改造

**Files:**

- Modify: `console/backend/app/models/meta_catalog.py`
- Modify: `console/backend/app/models/bas_voice.py`
- Modify: `console/backend/app/models/__init__.py`
- Modify: `console/backend/app/models/comments.py`
- Modify: `console/backend/app/repositories/meta_catalog_repository.py`
- Modify: `console/backend/app/services/meta_catalog_service.py`
- Modify: `console/backend/app/routers/meta_catalog.py`
- Test: `console/backend/tests/unit/test_meta_catalog_models.py`

**Interfaces:**

- Consumes: 0056 表名。
- Produces: `mdl_parameter_catalog`、`mdl_voice` 的 ORM 与 `/api/v1/meta-catalog` 契约。

- [ ] **Step 1: 修改 ORM**

```python
class MetaCatalogEntry(Base):
    __tablename__ = "mdl_parameter_catalog"

class MdlVoice(Base):
    __tablename__ = "mdl_voice"
```

- [ ] **Step 2: 删除 `MetaCatalogConsoleEntry` 的所有导入、路由 source 分支、schema 分支和种子逻辑**

Search:

```bash
rg "MetaCatalogConsoleEntry|meta_catalog_console_entry|console_parameters|source='console'" app scripts tests
```

Expected: 仅历史文档保留。

- [ ] **Step 3: 跑测试**

Run:

```bash
pytest tests/unit/test_meta_catalog_models.py tests/unit/test_meta_catalog_repository.py tests/unit/test_meta_catalog_service.py -q
```

Expected: PASS。

- [ ] **Step 4: 提交**

```bash
git add app/models/meta_catalog.py app/models/bas_voice.py app/models/__init__.py app/models/comments.py app/repositories/meta_catalog_repository.py app/services/meta_catalog_service.py app/routers/meta_catalog.py tests/unit/test_meta_catalog_models.py
git commit -m "refactor: metadata module tables"
```

---

### Task 4: 配置管理模块与模板合并

**Files:**

- Modify: `console/backend/app/models/cfg_template.py`
- Modify: `console/backend/app/models/pipe_pipeline.py`
- Modify: `console/backend/app/models/pipe_binding.py`
- Modify: `console/backend/app/models/cfg_profile_doc.py`
- Modify: `console/backend/app/services/pipe_template_service.py`
- Modify: `console/backend/app/services/cfg_template_service.py`
- Modify: `console/backend/app/routers/pipe_templates.py`
- Modify: `console/backend/app/routers/cfg_templates.py`
- Modify: `console/backend/app/routers/pipe_pipeline.py`
- Test: `console/backend/tests/integration/test_templates_api.py`

**Interfaces:**

- Consumes: `cfg_pipeline_template`, `cfg_pipeline_template_model`, `cfg_pipeline_template_service`, `cfg_pipeline_instance`, `cfg_model_stage_template`。
- Produces: 统一 `/api/v1/templates` 模块，完整 pipeline 模板与单模型阶段模板均可 CRUD、应用、部署下发。

- [ ] **Step 1: 修改 ORM 映射**

```python
class CfgPipelineTemplate(Base):
    __tablename__ = "cfg_pipeline_template"

class CfgPipelineInstance(Base):
    __tablename__ = "cfg_pipeline_instance"

class CfgPipelineTemplateModel(Base):
    __tablename__ = "cfg_pipeline_template_model"

class CfgPipelineTemplateService(Base):
    __tablename__ = "cfg_pipeline_template_service"

class CfgModelStageTemplate(Base):
    __tablename__ = "cfg_model_stage_template"
```

- [ ] **Step 2: 改写服务层引用**

Use exact replacements:

```text
PipePipeline -> CfgPipelineTemplate where is_template=True
PipePipeline -> CfgPipelineInstance where is_template=False
PipePipelineModel -> CfgPipelineTemplateModel
PipePipelineService -> CfgPipelineTemplateService
CfgTemplate -> CfgModelStageTemplate
```

- [ ] **Step 3: 合并路由并保留兼容路径**

```python
router = APIRouter(prefix="/api/v1/templates", tags=["templates"])

@router.get("/pipeline")
@router.get("/pipeline/{template_id}")
@router.post("/pipeline")
@router.put("/pipeline/{template_id}")
@router.delete("/pipeline/{template_id}")
@router.post("/pipeline/{template_id}/apply-draft")

@router.get("/model-stage")
@router.get("/model-stage/{template_id}")
@router.post("/model-stage")
@router.put("/model-stage/{template_id}")
@router.delete("/model-stage/{template_id}")
```

- [ ] **Step 4: Run template tests**

Run:

```bash
pytest tests/integration/test_templates_api.py tests/integration/test_pipeline_templates_api.py tests/integration/test_pipeline_template_actions.py tests/integration/test_pipeline_bindings_api.py tests/unit/test_template_service.py -q
```

Expected: PASS；所有模板可在 pipeline 管理流程中直接应用。

- [ ] **Step 5: 提交**

```bash
git add app/models app/services app/routers app/repositories tests/integration tests/unit
git commit -m "refactor: unify configuration templates"
```

---

### Task 5: 运维、对话、回调模块改造

**Files:**

- Modify: `console/backend/app/models/deploy_agent_sync_run.py`
- Modify: `console/backend/app/models/pipe_engine_snapshot.py`
- Modify: `console/backend/app/models/pipe_turn_event.py`
- Modify: `console/backend/app/models/tool_definition.py`
- Modify: `console/backend/app/models/cb_callback.py`
- Modify: `console/backend/app/repositories/pipe_turn_event_repository.py`
- Modify: `console/backend/app/services/pipe_metrics_service.py`
- Modify: `console/backend/app/services/tool_execution_service.py`
- Modify: `console/backend/app/routers/sess_records.py`
- Modify: `console/backend/app/routers/pipe_pipeline.py`
- Test: `console/backend/tests/integration/test_session_records_api.py`

**Interfaces:**

- Consumes: 0056 表名与 `sess_tool_call`。
- Produces: 五模块后端全链路一致。

- [ ] **Step 1: ORM 改名**

```python
class DeployAgentSyncRun(Base):
    __tablename__ = "ops_agent_sync_run"

class PipeEngineSnapshot(Base):
    __tablename__ = "ops_engine_snapshot"

class PipeTurnEvent(Base):
    __tablename__ = "sess_turn_event"

class ToolDefinition(Base):
    __tablename__ = "sess_tool_definition"

class ToolCalendarEvent(Base):
    __tablename__ = "sess_tool_calendar_event"
```

保留 `OpsMachineCommand`、`OpsAudit`、`CbTarget`、`CbDeliveryLog` 原名。

- [ ] **Step 2: 接入 `sess_tool_call` 写入**

Tool execution success/failure path writes:

```python
session.add(SessToolCall(
    session_id=record.id,
    message_id=message.id,
    tool_name=definition.name,
    arguments_json=arguments,
    result_json=result,
    status="ok" if ok else "failed",
    error=error,
    started_at=started,
    finished_at=finished,
))
```

- [ ] **Step 3: Run module tests**

Run:

```bash
pytest tests/integration/test_session_records_api.py tests/integration/test_callbacks_api.py tests/integration/test_audit_api.py tests/integration/test_pipeline_events_archive.py tests/unit/test_turn_event_repository.py tests/unit/test_callback_models.py -q
```

Expected: PASS。

- [ ] **Step 4: 提交**

```bash
git add app/models app/repositories app/services app/routers tests
git commit -m "refactor: align ops session and callback modules"
```

---

### Task 6: 废弃前端配置面并接入新模块

**Files:**

- Modify: `console/frontend/src/api/settings.ts`
- Modify: `console/frontend/src/stores/settings.ts`
- Modify: `console/frontend/src/views/SettingsView.vue`
- Modify: `console/frontend/src/components/proto/SmartSettingsPanel.vue`
- Modify: `console/frontend/src/views/VoiceView.vue`
- Modify: `console/frontend/src/api/metaCatalog.ts`
- Modify: `console/frontend/src/types/metaCatalog.ts`
- Modify: `console/frontend/src/components/deploy/DeployCatalogTab.vue`
- Modify: `console/frontend/src/components/deploy/CatalogEntryDrawer.vue`
- Modify: `console/frontend/src/api/templates.ts`
- Modify: `console/frontend/src/features/pipeline/api/pipelineManage.ts`
- Modify: `console/frontend/src/views/TemplatesView.vue`
- Modify: `console/frontend/src/views/PipelineManageView.vue`
- Test: `console/frontend/src/stores/settings.spec.ts`

**Interfaces:**

- Consumes: Task 4 的新模板 API；Task 3 的新元数据 API。
- Produces: 前端不再暴露 front settings 与 console catalog；模板管理统一在 pipeline 配置流程中。

- [ ] **Step 1: 删除 front settings API/store/UI 分支**

Remove exports:

```text
getFront, putFront, resetFront, FrontField, FrontSettingsSnapshot
```

Remove UI branches in `SettingsView.vue`, `SmartSettingsPanel.vue`, `VoiceView.vue`.

- [ ] **Step 2: 删除 console catalog source switch**

```text
source: 'console' | 'parameters' -> source: 'parameters'
```

Remove console-only UI and tests.

- [ ] **Step 3: 接入统一模板 API**

```typescript
export const templateApi = {
  listPipeline, getPipeline, createPipeline, updatePipeline, deletePipeline,
  applyPipelineToDraft,
  listModelStage, getModelStage, createModelStage, updateModelStage, deleteModelStage,
}
```

`PipelineManageView.vue` 使用 `listPipeline` / `applyPipelineToDraft`；`TemplatesView.vue` 改为统一模板页或删除独立导航（按实现选择，但不得保留旧 `/templates` 双轨语义）。

- [ ] **Step 4: Frontend tests**

Run:

```bash
cd d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend
npm run test
npm run build
```

Expected: PASS，除已记录既有失败外无新增失败。

- [ ] **Step 5: 提交**

```bash
git add src
git commit -m "refactor: align frontend with module schema"
```

---

### Task 7: 全链路验证与文档收尾

**Files:**

- Modify: `console/backend/docs/config-audit/README.md`
- Test: `console/backend/tests/integration/`
- Test: `console/frontend/src/`

**Interfaces:**

- Consumes: 全部任务。
- Produces: 最终验证报告与已知问题清单。

- [ ] **Step 1: 后端全量**

Run:

```bash
cd d:/work/qwen-audio-agent/speech-to-speech-src/console/backend
pytest -q
```

Expected: 新增失败 0；与 Task 0 基线对比。

- [ ] **Step 2: 前端全量**

Run:

```bash
cd d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend
npm run test
npm run build
npm run lint
```

Expected: 新增失败 0；构建成功。

- [ ] **Step 3: 迁移演练**

Run:

```bash
cd d:/work/qwen-audio-agent/speech-to-speech-src/console/backend
alembic downgrade 0055
alembic upgrade head
```

Expected: downgrade/upgrade 成功；抽样行数与 Task 0 一致（`cfg_front_setting`、`meta_catalog_console_entry` 除外）。

- [ ] **Step 4: 浏览器冒烟**

覆盖：

1. 元数据 CRUD；
2. 集群/机器/实例 CRUD；
3. pipeline 实例草稿保存、模板应用、发布下发；
4. agent 同步与 `ops_machine_command`/`ops_agent_sync_run`；
5. 会话记录、消息、音频片段、工具调用；
6. 回调目标与投递日志；
7. 审计日志；
8. 确认设置页不再出现前台设置，catalog 不再有 console source。

- [ ] **Step 5: 文档记录**

Include:

```text
migration: 0056_schema_module_refactor
backup location: ...
data count comparison: ...
known failures: ...
```

- [ ] **Step 6: 提交**

```bash
git add docs/config-audit/README.md
git commit -m "docs: record schema refactor validation"
```

```markdown
@speech-to-speech-src 请对当前数据库中的所有数据表及相关业务模块，严格按照以下指定的模块划分规范进行全面梳理、重构与适配改造工作：

1.  元数据模块：统一使用 `mdl_` 作为表前缀，包含以下子模块：
    - 模型注册子模块：覆盖供应商、后端片参数、模型卡片参数、音色、语言、情感、方言、语速等相关表与逻辑
    - 服务驻车子模块：覆盖服务、服务参数、服务与模型关联关系的相关表与逻辑
    - 音色库子模块：覆盖音色、语言、情感、方言、语速等基础元数据的相关表与逻辑
    - 会话工具注册子模块：覆盖会话工具注册相关的表与逻辑

2.  配置管理模块：
    - 层级结构：集群 → 机器 → pipeline instance（管线实例） → 阶段 → 参数，所有配置项需正确引用元数据模块的对应资源
    - 表前缀规范：集群、机器、pipeline instance（管线实例）相关表统一使用 `bas_` 前缀；参数、模板相关表统一使用 `cfg_` 前缀
    - 模板合并：将现有管线模板与参数模板合并为单一模块统一管理，其中管线模板需包含完整pipeline各阶段的全量配置定义，参数模板需定义单个模型在单个阶段的参数配置模板，合并后的模板体系需在pipeline管理配置流程中直接应用
    - 配置流程：所有配置操作统一在console控制台完成，配置下发后直接同步至pipeline的agent节点生效；废弃现有 `cfg_front_setting` 前端配置、`meta_catalog_console_entry` 控制台配置相关的所有代码与表结构，完成清理下线

3.  运维管理模块：统一使用 `ops_` 作为表前缀，包含以下内容：
    - 操作审计日志相关表与逻辑
    - 配置下发同步日志，包含现有 `ops_machine_command` 等相关表
    - 其他所有现有以 `ops_` 为前缀的相关表与逻辑

4.  对话记录模块：
    - 会话记录、会话消息、会话音频片段相关表与逻辑
    - 会话工具调用记录相关表与逻辑

5.  回调管理模块：
    - 回调目标配置、回调投递日志相关表与逻辑

请按照上述模块划分规范，完成现有所有数据库表的重命名、结构调整、关系梳理，同时同步修改对应后端业务逻辑、前端交互代码，确保全链路功能正常运行，无数据丢失、无逻辑异常。改造完成后需进行全流程功能验证，覆盖各模块的增删改查、配置下发、数据流转全链路场景。
```