# Console 架构设计与代码差异改造方案（执行计划）

## 1. 目标与范围

以 `docs/scene/console-architecture-design.md` 及其中引用的 `model-metadata-extension-design.md` 为设计基线，对 `console/backend` 与 `console/frontend` 做全量差异比对并落地改造，重点完成：

1. 模型五维能力元数据（音色/情感/语言/方言/语速）的数据模型、接口、校验、模板绑定、预览与前端交互全链路；
2. 架构文档第 7.4 节列出的 P0/P1 一致性与正确性问题（effect 枚举、可空唯一索引、FK/NOT NULL 冲突、`apply_draft` 绑定复制）；
3. 模型选择/参数配置/效果预览/能力说明/数据存储的一致性；
4. 数据库迁移、历史数据回填、回滚能力；
5. 后端/前端/迁移/回归验证。

本轮不实现 P2 性能优化（N+1 批量化、两套模板收敛）的全部改造，仅保留任务清单与验收标准；如 P0/P1 完成后仍有时间再按第 8 节 P2 任务推进。

## 2. 当前代码与设计差异基线

### 2.1 数据模型差异

| 设计项 | 当前实现 | 差异 |
|---|---|---|
| `mdl_card` 五维能力字段 | `models/mdl_registry.py` 仅有 `kinds/backend_name/default_load_params/service_tags` 等 | 缺少 `metadata_schema_version`、`voice_capabilities`、`emotion_capabilities`、`language_capabilities`、`dialect_capabilities`、`speed_capabilities`、`capability_source`、`capability_updated_at` |
| `mdl_card_voice` | 不存在 | 缺少音色级能力关联表 |
| `meta_catalog_entry` 能力字段 | `models/meta_catalog.py` 无能力维度字段 | 缺少 `capability_key/value_source/depends_on/mutex_group/default_policy/unit/step/ui_group/capability_order` |
| `pipe_pipeline_model` 能力快照 | `models/pipe_binding.py` 无快照字段 | 缺少 `capability_snapshot/model_metadata_version` |
| 约束问题 | `effect` 枚举为 `startup/hot/both`，`cfg_template_service` 用 `start+hot`；`meta_catalog_entry` 部分唯一索引含可空 `backend`；`mdl_service.machine_id`、`mdl_card.backend_name` 非空但 FK `SET NULL` | 与设计/优化文档 P0-3 不一致 |

### 2.2 后端接口与逻辑差异

| 设计项 | 当前实现 | 差异 |
|---|---|---|
| `GET /api/v1/models` 能力过滤 | `routers/mdl_models.py` 仅支持 `kind/search/provider_id` | 缺少 `language/dialect/emotion/voice_mode/supports_speed` 过滤 |
| `GET /models/{id}/config-params` | `mdl_model_config_service.resolve_model_config` 返回 params/defaults，无能力元数据 | 缺少顶层 `capabilities`、参数 `capabilityKey/valueSource/defaultSource` |
| `POST /models/{id}/preview` | 无 | 缺少能力校验后的模型试听接口 |
| 模型保存校验 | `mdl_models` 更新直接写字段 | 缺少五维能力 schema 校验与参数 key 目录校验 |
| 模板绑定校验 | `pipe_binding_service.put_model_binding` 仅校验 `model_id` 与 `kind/backend` | 缺少能力范围/依赖/互斥/音色可用性校验；无快照、无 stale 标记、无 `skipped` |
| 渲染前校验 | `agent_config_service.render_target` 直接渲染 | 缺少模型能力校验；不支持的参数组合可进入下发 |
| `apply_draft` | `pipe_template_service.apply_draft` 只复制 document | 未复制模型/服务绑定及能力快照（P1-1） |
| 服务参数并发 | `put_service_binding` 无 revision 校验 | 并发覆盖风险（P1） |
| effect 枚举 | `cfg_template_service` 使用 `start+hot` | 与 `meta_catalog` 的 `both` 不一致 |

### 2.3 前端差异

| 设计项 | 当前实现 | 差异 |
|---|---|---|
| 模型编辑能力字段 | `components/models/CardTab.vue` 只有基础卡片字段 | 缺少五维能力分组表单与校验 |
| 模型选择能力展示 | `ModelsView.vue`/`DeployParamsModal.vue`/`PipelineTemplateWorkspace.vue` 无能力徽标与筛选 | 缺少语言/方言/情感/音色/语速展示、禁用原因、默认值提示 |
| 参数面板 | `DeployParamsModal.vue` 按 stage 渲染普通参数 | 缺少能力参数分组、联动禁用、恢复模型默认值、字段级错误 |
| 预览模块 | 仅音色有 `/voices/{id}/preview` | 缺少模型级预览面板与组合摘要/错误拦截 |
| 能力说明 | 无 | 缺少由元数据生成的只读能力说明 |
| 模板工作台 | 无 `capabilitySnapshot/stale/validation/skipped` 展示 | 缺少模型能力变更提示与不兼容推荐处理 |
| 类型与 API | `api/models.ts`、`stores/models.ts` 无能力字段/预览接口 | 需同步扩展类型、请求与状态 |

## 3. 改造方案

### 3.1 数据库改造（迁移 `0054_model_capability_metadata.py`）

新增迁移文件 `console/backend/alembic/versions/0054_model_capability_metadata.py`，采用 Alembic `op.add_column` + `op.create_table` + `op.create_index`；SQLite 使用 batch 模式。核心 DDL（PostgreSQL 方言等价）：

```sql
ALTER TABLE mdl_card ADD COLUMN metadata_schema_version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE mdl_card ADD COLUMN voice_capabilities JSON NOT NULL DEFAULT '{}';
ALTER TABLE mdl_card ADD COLUMN emotion_capabilities JSON NOT NULL DEFAULT '{}';
ALTER TABLE mdl_card ADD COLUMN language_capabilities JSON NOT NULL DEFAULT '{}';
ALTER TABLE mdl_card ADD COLUMN dialect_capabilities JSON NOT NULL DEFAULT '{}';
ALTER TABLE mdl_card ADD COLUMN speed_capabilities JSON NOT NULL DEFAULT '{}';
ALTER TABLE mdl_card ADD COLUMN capability_source VARCHAR(32) NOT NULL DEFAULT 'derived';
ALTER TABLE mdl_card ADD COLUMN capability_updated_at TIMESTAMP WITH TIME ZONE;

CREATE TABLE mdl_card_voice (
  id INTEGER PRIMARY KEY,
  model_id VARCHAR(128) NOT NULL REFERENCES mdl_card(model_id) ON DELETE CASCADE,
  voice_id VARCHAR(128) NOT NULL,
  mode VARCHAR(16) NOT NULL DEFAULT 'builtin',
  is_default BOOLEAN NOT NULL DEFAULT FALSE,
  languages JSON NOT NULL DEFAULT '[]',
  dialects JSON NOT NULL DEFAULT '[]',
  emotion_modes JSON NOT NULL DEFAULT '[]',
  source VARCHAR(32) NOT NULL DEFAULT 'manual',
  updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
  CONSTRAINT uq_mdl_card_voice UNIQUE (model_id, voice_id)
);
CREATE INDEX ix_mdl_card_voice_voice_id ON mdl_card_voice (voice_id);

ALTER TABLE meta_catalog_entry ADD COLUMN capability_key VARCHAR(32);
ALTER TABLE meta_catalog_entry ADD COLUMN value_source VARCHAR(32) NOT NULL DEFAULT 'static';
ALTER TABLE meta_catalog_entry ADD COLUMN depends_on JSON NOT NULL DEFAULT '[]';
ALTER TABLE meta_catalog_entry ADD COLUMN mutex_group VARCHAR(64);
ALTER TABLE meta_catalog_entry ADD COLUMN default_policy VARCHAR(32) NOT NULL DEFAULT 'model_then_catalog';
ALTER TABLE meta_catalog_entry ADD COLUMN unit VARCHAR(16);
ALTER TABLE meta_catalog_entry ADD COLUMN step FLOAT;
ALTER TABLE meta_catalog_entry ADD COLUMN ui_group VARCHAR(32);
ALTER TABLE meta_catalog_entry ADD COLUMN capability_order INTEGER NOT NULL DEFAULT 0;
CREATE INDEX ix_meta_catalog_capability ON meta_catalog_entry (capability_key, stage, backend);

ALTER TABLE pipe_pipeline_model ADD COLUMN capability_snapshot JSON NOT NULL DEFAULT '{}';
ALTER TABLE pipe_pipeline_model ADD COLUMN model_metadata_version INTEGER NOT NULL DEFAULT 0;
```

P0-3 约束修正（同迁移或拆 `0055`）：

- `meta_catalog_entry` 新增 `backend_key VARCHAR(128) NOT NULL DEFAULT ''`，回填 `COALESCE(backend, '')`，建立 `uq_meta_catalog_entry_stage_backend_key_name(stage, backend_key, name) WHERE is_deleted = FALSE`，替换旧索引；`backend` 保留展示。
- `mdl_service.machine_id` 改为可空（SQLite batch alter）；`mdl_card.backend_name` 的 FK 改为 `ondelete="RESTRICT"`（或改为可空，按最终选择：`mdl_service.machine_id` 可空，`mdl_card.backend_name` RESTRICT）。
- `cfg_template_service` 的 hot 判定统一使用 `effect in ("hot", "both")`，schema `EFFECTS` 保持 `startup/hot/both`。

历史数据回填：

- 迁移内将新增 JSON 列置为 `{}`/`[]` 默认；`metadata_schema_version=1`、`capability_source='derived'`；
- 新增一次性脚本 `console/backend/scripts/backfill_model_capabilities.py`（可重复执行）：对内置种子模型按 `mdl_backend`/模型 kind 写入基础能力（TTS 默认 `voice/emotion/language/dialect/speed` 的 `supported=false` 安全占位；能从 `mdl_card`/seed 推导的填入；无法推导保持 `{}` 表示未声明）；
- 迁移 downgrade 删除新增列/表/索引；回滚前需备份 `mdl_card`、`meta_catalog_entry`、`pipe_pipeline_model`。

### 3.2 后端改造

#### A. 能力模型与校验器（新增）

新增 `console/backend/app/services/model_capability.py`（名称可执行时定为 `capability_validator.py`，计划统一使用 `model_capability.py`）：

- 常量：`CAPABILITY_KEYS = ("voice","emotion","language","dialect","speed")`、允许的 voice modes/emotion modes/emotion 枚举/BCP-47 正则/范围。
- 函数：
  - `capabilities_of(card) -> dict`：从 ORM 字段构造能力 JSON，缺失/旧数据返回 `{}`。
  - `validate_capability_metadata(capabilities, card_kind, db) -> None`：校验类型、范围、枚举、默认值、语言-方言归属、`param_key` 是否存在于目录。
  - `validate_params(card, stage, params, db) -> None`：校验范围、能力 supported、依赖、互斥、音色可用性（`bas_voice`/`mdl_card_voice`）；错误抛 `ApiError` 并带 `detail` 字段。
  - `resolve_defaults(card, stage, catalog_params, db) -> dict`：按 用户值 > 模型能力默认 > 目录默认 > backend schema 默认 解析。
  - `snapshot(card) -> dict`：返回 `{metadataSchemaVersion, voice, emotion, language, dialect, speed}`。
- 错误码：`MODEL_CAPABILITY_UNSUPPORTED`、`MODEL_CAPABILITY_VALUE_OUT_OF_RANGE`、`MODEL_CAPABILITY_COMBINATION_CONFLICT`、`MODEL_CAPABILITY_REQUIRED_MISSING`、`VOICE_NOT_AVAILABLE_FOR_MODEL`、`DIALECT_LANGUAGE_MISMATCH`、`MODEL_METADATA_INCOMPLETE`、`MODEL_METADATA_STALE`、`MODEL_PREVIEW_UNSUPPORTED`。

#### B. ORM / Schema / Repository

- `models/mdl_registry.py`：`MdlCard` 增加五维 JSON 字段、`metadata_schema_version`、`capability_source`、`capability_updated_at`；新增 `MdlCardVoice`。
- `models/meta_catalog.py`：`MetaCatalogEntry` 增加能力字段与 `backend_key`。
- `models/pipe_binding.py`：`PipePipelineModel` 增加 `capability_snapshot`、`model_metadata_version`。
- `schemas/mdl_model.py`：`MdlCardCreate`/`MdlCardUpdate` 增加五维能力字段；新增 `ModelPreviewRequest`、`ModelCapabilityOut`；对能力字段做基础类型校验（详细语义由 service 校验）。
- `schemas/meta_catalog.py`：Entry 请求/响应 schema 增加能力字段。
- `repositories/mdl_registry_repository.py`：
  - `_META_FIELDS`/`create_card`/`update_card_metadata`/`card_json`/`cards_json` 透传新增字段；
  - `list_cards` 增加可选能力过滤参数（或由 service 在取回后过滤，SQLite/PG 兼容优先用 service 过滤）。

#### C. 模型接口（`routers/mdl_models.py`）

- `GET /api/v1/models`：新增 query `language`、`dialect`、`emotion`、`voice_mode`、`supports_speed`；返回模型卡含五维能力与 `metadata_schema_version`；权限 `console:model:query`。
- `GET /api/v1/models/{model_id}`（若已有详情则扩展）：返回完整能力元数据。
- `POST /api/v1/models`、`PUT /api/v1/models/{model_id}`：接受五维能力字段，保存前调用 `validate_capability_metadata`；失败返回 400 + `detail[{field, reason, suggestion}]`。
- `GET /api/v1/models/{model_id}/config-params`：响应增加 `capabilities`，每个 param 增加 `capabilityKey/valueSource/defaultSource/unit/step/uiGroup`；按模型能力过滤/校验。
- `POST /api/v1/models/{model_id}/preview`（新增，权限 `console:model:query`）：
  - 请求 `{text, stage, language, dialect, voiceMode, voiceId, emotionMode, emotion, emotionIntensity, speed}`；
  - 先 `validate_params`，TTS 模型复用 `bas_voice_service` 的 speech 反代逻辑（新建 `model_preview_service.py` 调用上游 `/v1/audio/speech`），返回 `audio/wav`；非 TTS 或后端不支持返回 400/502 明确错误码；
  - 预览不写库、不修改模板/管线。

#### D. 模板绑定与渲染（`pipe_binding_service.py` / `pipe_template_service.py` / `agent_config_service.py`）

- `put_model_binding`：
  - 读取模型卡并调用 `validate_params`；校验失败返回 400（detail 字段级）；
  - 保存 `capability_snapshot` 与 `model_metadata_version`；
  - `params` 仍回写 document 并递增 revision。
- `get_bindings`：每个 model 绑定返回 `capability`、`capabilitySnapshot`、`stale`（比较快照与当前模型元数据）、`validation`（如有错误）。
- `apply_recommended`：对推荐值调用 `validate_params`；不兼容项不写入，响应增加 `skipped[{key, reason}]`。
- `apply_draft`：同一事务复制模板 `pipe_pipeline_model`（含 snapshot/version）与 `pipe_pipeline_service` 行到目标 profile，清理 document 中不存在的旧绑定；保留 `template_id` 回填与 revision 递增（P1-1）。
- `agent_config_service.render_target`：渲染前按 profile 关联 block 的模型绑定调用 `validate_params`；失败返回 400，不生成 `cfg_agent_config_version`。
- `cfg_template_service`：`effect` 判定统一为 `hot/both`；`fields_json` 增加 `capability_key` 透传。

#### E. 元数据与同步

- `services/catalog_service.py`（或目录 Entry 结构）增加 `capability_key/value_source/depends_on/mutex_group/default_policy/unit/step/ui_group/capability_order` 字段输出。
- `mdl_registry_sync_service`：agent 上报模型卡时保留 `manual` 能力字段，不覆盖；冲突记录 drift；同步接口返回能力校验状态。
- `seed_service` / `seed_data`：为内置模型补充五维能力默认声明（TTS 至少给出 `supported=false` 的安全占位，避免未声明降级歧义）。

### 3.3 前端改造

| 文件/组件 | 改造内容 | 预期效果/兼容风险 |
|---|---|---|
| `src/api/models.ts` | 新增 `ModelCapabilities`、`ModelConfigParam`、`ModelPreviewRequest` 类型；`listModels` 增加 filters；新增 `previewModel`；`config-params` 类型增加 capabilities | 类型与后端契约一致；旧字段保持可选，兼容旧响应 |
| `src/stores/models.ts` | 增加能力筛选状态、模型预览状态、能力元数据缓存/刷新 | 筛选与预览跨组件共享；旧调用不破坏 |
| `src/views/models.viewmodel.ts` | 增加能力校验/默认值/筛选辅助函数与单元测试 | 与后端校验口径一致 |
| `src/components/models/CardTab.vue` | 新增“能力元数据”分组：音色/情感/语言/方言/语速；动态表单、范围/枚举校验、默认值、保存前校验提示 | 模型编辑页可完整维护五维能力；旧模型 `{}` 展示“未声明能力” |
| `src/components/proto/ModelEditForm.vue` | 复用/同步能力字段（若模型编辑弹窗使用该组件） | 避免两个入口字段不一致 |
| `src/components/deploy/DeployParamsModal.vue` | 参数按 `uiGroup/capabilityKey` 分组；能力控件联动；模型切换保留兼容值、重置不兼容值；恢复模型默认；错误定位 | 部署参数面板与模型能力一致；旧参数仍可编辑 |
| 新增 `components/models/CapabilityBadges.vue` | 展示语言/方言/情感/音色/语速徽标与 tooltip | 模型选择/模板工作台复用 |
| 新增 `components/models/ModelCapabilityPanel.vue` | 能力参数表单（音色/情感/语言/方言/语速）及互斥禁用 | 参数面板/预览复用 |
| 新增 `components/models/ModelPreviewPanel.vue` | 试听文本、组合摘要、播放/停止、校验错误、加载态 | 调用 `/models/{id}/preview`，不写配置 |
| 新增 `components/models/CapabilityDocPanel.vue` | 只读能力说明（来源模型元数据 + 目录） | 模型详情展示，避免手写文案漂移 |
| `src/components/pipeline/PipelineTemplateWorkspace.vue` | 绑定模型显示能力/快照/stale；处理 400 detail、`skipped`；提供“按新模型重置” | 模板绑定能力一致；模型能力变化有提示 |
| `src/views/DeployView.vue` | 参数设置入口传入模型能力上下文；展示模型切换重置提示 | 与 DeployParamsModal 联动 |
| `src/i18n/*`、`styles/*` | 新增能力字段/错误码/引导文案与响应式样式 | 暗色主题下拉对比度、窄屏布局 |
| 路由 | 不新增路由；能力说明/预览作为 ModelsView/DeployView 内面板/抽屉 | 避免无意义路由变更；旧路径不变 |

### 3.4 接口契约汇总

| 方法 | 路径 | 权限 | 请求/响应要点 | 错误码 |
|---|---|---|---|---|
| GET | `/api/v1/models` | `console:model:query` | query: `kind/search/provider_id/language/dialect/emotion/voice_mode/supports_speed`；items 含五维能力 | 400 参数非法 |
| POST/PUT | `/api/v1/models`、`/models/{id}` | `console:model:write` | body 含五维能力 JSON；返回保存后的能力元数据 | 400 能力校验失败 |
| GET | `/api/v1/models/{id}/config-params` | `console:model:query` | 返回 `params/defaults/capabilities`，参数含 `capabilityKey/defaultSource` | 404/400/503 |
| POST | `/api/v1/models/{id}/preview` | `console:model:query` | body `{text,stage,language,dialect,voiceMode,voiceId,emotionMode,emotion,emotionIntensity,speed}`；成功 `audio/wav` | 400 能力冲突、502 合成失败 |
| GET | `/api/v1/pipeline/templates/{id}/bindings` | `console:pipeline-template:query` | models 含 `capability/capabilitySnapshot/stale/validation` | 404 |
| PUT | `/api/v1/pipeline/templates/{id}/bindings/models/{block_id}` | `console:pipeline-template:write` | body `params/revision`；服务端能力校验；返回 revision/binding | 400 字段级、409 revision |
| POST | `/api/v1/pipeline/templates/{id}/bindings/apply-recommended` | `console:pipeline-template:write` | 返回 `skipped[]` 与更新后 revision | 400/409 |
| POST | `/api/v1/pipeline/templates/{id}/apply-draft` | `console:pipeline-template:write` | 复制 document + 绑定 + snapshot | 409/400 |

## 4. 改造任务拆解（含优先级/依赖/验收）

| ID | 模块 | 任务 | 优先级 | 依赖 | 验收标准 |
|---|---|---|---|---|---|
| T01 | DB | 迁移 0054 新增模型能力/目录/绑定字段与 `mdl_card_voice`；索引 | P0 | 无 | `alembic upgrade head` 成功；SQLite/PG 均可；`downgrade` 可回退 |
| T02 | DB | 约束修正（effect 枚举、backend_key 唯一索引、FK nullability） | P0 | T01 | 迁移后重复通用参数被拒；删除父行行为符合设计；`cfg_template_service` 单测覆盖 `both` |
| T03 | Backend | `model_capability.py` 校验器 + 错误码 + 默认值解析 | P0 | T01 | 单测覆盖范围/依赖/互斥/语言方言/音色可用性/旧数据降级 |
| T04 | Backend | ORM/schema/repository 透传能力字段 | P0 | T01,T03 | 模型创建/更新/查询/种子可保存并返回五维能力 |
| T05 | Backend | `/models` 过滤、`/config-params` capabilities、`/models/{id}/preview` | P0 | T03,T04 | API 测试覆盖过滤、能力返回、预览成功/冲突错误 |
| T06 | Backend | 模板绑定校验/快照/stale/apply-recommended skipped | P0 | T03,T04 | 绑定非法组合返回 400 detail；`stale` 正确；skipped 不写入 |
| T07 | Backend | `apply_draft` 复制模型/服务绑定与能力快照 | P1 | T06 | apply-draft 后目标 profile 绑定完整；回归现有模板测试 |
| T08 | Backend | `render_target` 渲染前能力校验 + 目录能力字段输出 | P1 | T03,T05 | 不支持组合渲染返回 400；目录 API 返回能力元数据 |
| T09 | Frontend | API 类型/store/viewmodel 扩展 + 单测 | P0 | T05 | `npm run build`、vitest 通过；类型与接口一致 |
| T10 | Frontend | CardTab/ModelEditForm 五维能力编辑表单 | P0 | T09 | 可编辑/保存/回显；非法值内联提示；旧模型显示未声明 |
| T11 | Frontend | DeployParamsModal 能力分组/联动/默认值/重置 | P0 | T09 | 模型切换重置不兼容值；参数校验错误可定位；旧参数正常 |
| T12 | Frontend | 能力徽标、预览面板、能力说明面板 | P0 | T09,T05 | 预览调用成功/失败提示；能力说明与元数据一致 |
| T13 | Frontend | PipelineTemplateWorkspace 绑定能力/stale/skipped | P1 | T06,T09 | 模板绑定显示能力与 stale；400 detail/skipped 正确展示 |
| T14 | Tests | 后端 pytest 新增/回归 + 迁移测试 + 前端 build/vitest + 手动 API 冒烟 | P0 | T01-T13 | 见第 6 节验证清单全部通过 |

## 5. 方案一致性校验（对照设计文档）

| 设计约束 | 落地校验 |
|---|---|
| 模型选择/参数面板/预览/能力说明/存储一致 | 全部读取 `mdl_card` 五维能力 + `meta_catalog_entry` 能力元数据；前端组件共用 `api/models.ts` 类型 |
| 默认值优先级 用户值 > 模型能力 > 目录 > schema | `model_capability.resolve_defaults` 单测覆盖四层回退与 language/dialect 覆盖 |
| 互斥规则（内置音色/参考音频、情感模式、语言方言、语速/固定时长） | `validate_params` 单测逐条覆盖；前端控件禁用 + 后端 400 双保险 |
| 旧模型未声明能力可降级 | `capabilities_of` 返回 `{}` 时 `MODEL_METADATA_INCOMPLETE` 降级为仅 backend schema 校验，不阻塞旧部署 |
| 模板绑定快照/stale | `pipe_pipeline_model.capability_snapshot/model_metadata_version` 持久化；`get_bindings` 比较当前模型版本 |
| RESTful 接口规范 | 方法/路径/状态码/错误 envelope 与现有 console 规范一致；新增接口复用 `require_permission` |
| 安全规范 | 预览不落库、不修改模板；不新增敏感字段明文；错误不回显输入值 |
| 兼容性 | 新列可空/带默认；旧 API 字段保持；迁移可回滚；旧前端未传能力字段时不强制 |

## 6. 验证步骤

1. **迁移**：在临时 SQLite 库执行 `alembic upgrade head`、`downgrade -1`、再 `upgrade head`；检查表列/索引；重复执行 `backfill_model_capabilities.py` 幂等。
2. **后端单测**：运行 console 后端 pytest（重点新增 `tests/unit/test_model_capability.py`、模型/模板 API 测试）；覆盖能力校验、默认值、互斥、旧数据降级、`apply_draft` 绑定复制、effect 枚举。
3. **API 冒烟**：启动后端，验证 `GET /models?language=...`、`GET /models/{id}/config-params`、`POST /models/{id}/preview`、模板绑定 PUT/apply-recommended/apply-draft 的成功与 400/409 错误体。
4. **前端**：`npm run build`、`npm run test`（vitest）通过；手动检查 ModelsView 能力编辑、DeployParamsModal 联动、模板工作台 stale/skipped、窄屏/暗色主题下拉可读性。
5. **回归**：现有模型/模板/部署/agent 配置下发测试全绿；旧模型未声明能力时原有参数流程不受影响。

## 7. 决策与假设

- 首期以 `mdl_card` JSON 字段为能力事实源，同时建 `mdl_card_voice` 表作为可选规范化表；二者写入时同步 `voice_capabilities.voice_ids/default_voice_id`，读取以 JSON 为主（后续可切换为表派生）。
- 模型预览首期支持 TTS（复用现有 `/v1/audio/speech` 反代链路）；STT/LLM/VAD 返回 `MODEL_PREVIEW_UNSUPPORTED`，能力校验仍执行。
- 能力元数据缺失的旧模型按“未声明”降级，不自动推导猜测；仅内置种子模型由 seed 补安全默认。
- 不新增前端路由；预览/能力说明嵌入现有 ModelsView/DeployView/模板工作台。
- P2 性能与两套模板收敛不在本轮执行，保留在优化文档与后续排期。
