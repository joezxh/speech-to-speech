# Console 数据模型优化改造方案

> 范围：仅针对 `console/backend` 的数据结构、表关系、关联逻辑、一致性与查询性能提出可落地改造建议；本轮不改代码。  
> 配套评估见 [console-engine-modeling-assessment.md](./console-engine-modeling-assessment.md)。  
> 改造顺序建议：**P0 先补一致性与同步 → P1 统一元数据/模板关系 → P2 性能与模板收敛**，所有迁移采用“先增量加列/表 → 回填/双写 → 切换读取 → 清理旧结构”的兼容策略。

## 1. P0-1：消除编辑态与运行时配置双源

**问题**

- `pipe_pipeline.document` 是编辑器/模板态的完整 v2 文档；`cfg_profile_doc.document/env` 是 `agent_config_service.render_target` 的实际渲染基底。
- 两者没有同步链路：模板 `apply_draft` / 文档保存只写 `pipe_pipeline.document`，渲染只读 `cfg_profile_doc`。

**证据**

- [agent_config_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/agent_config_service.py)：`render_target` 调用 `publish_flow_service.require_profile(profile)`，读取 `cfg_profile_doc`。
- [pipe_template_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_template_service.py)：`apply_draft` 只更新 `row.document` / `template_id` / `revision`。
- [pipe_draft_repository.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/repositories/pipe_draft_repository.py)：`update_if_revision` 只写 `pipe_pipeline`。

**改造方案**

1. 明确 `pipe_pipeline(is_template=false, profile=<p>)` 的 `document` 为 profile 配置唯一编辑态事实源。
2. 增加显式“应用到运行时基底”动作（或在 `apply_draft`/文档保存后提供发布动作），将 `pipe_pipeline.document` 写入 `cfg_profile_doc.document`，同时同步 `.env` 绑定键（或保留 `cfg_profile_doc.env` 仅作为环境基底）。
3. 在 `cfg_profile_doc` 增加 `source_revision`、`source_hash`（可选）用于识别与 `pipe_pipeline` 的漂移；机器总览/参数页展示“编辑态 revision vs 已发布 revision”。
4. 过渡期保留 `cfg_profile_doc` 读路径，发布动作写基底；后续可改为渲染直接读取 `pipe_pipeline` profile 行并移除 `cfg_profile_doc.document` 副本。

**迁移与兼容**

- 新增迁移：给 `cfg_profile_doc` 增加可空 `source_revision`/`source_hash`，不改变现有读路径。
- 发布接口先做“渲染校验通过后写入 `cfg_profile_doc`”，失败不更新；旧 profile 无发布记录时回退现有基底。
- 增加一致性巡检：比较 `pipe_pipeline` profile 行与 `cfg_profile_doc` 的摘要，报告差异但不自动覆盖。

**影响范围**

- 后端：`pipe_template_service`、`pipe_draft` 路由、`agent_config_service`、`publish_flow_service`。
- 前端：模板应用/管线编辑保存后的提示与漂移状态展示。
- 兼容性：现有 agent 下发协议（`cfg_agent_config_version`）不变。

## 2. P0-2：统一参数元数据双源

**问题**

- `mdl_backend.param_schema` 与 `meta_catalog_entry` 都描述参数类型、默认值、choices；读取优先级在不同服务中不一致。

**证据**

- [model_cards.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/pipeline/spec/model_cards.py)：`param_schema_for` 反射 `config_type` 生成 schema。
- [mdl_model_config_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/mdl_model_config_service.py)：先加载目录，再用 `mdl_backend.param_schema` 补齐缺项。
- [cfg_param_schema_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/cfg_param_schema_service.py)：优先读 `mdl_backend.param_schema`，目录仅兜底。

**改造方案**

1. 将 `mdl_backend.param_schema` 定为**技术 schema 主源**（类型、默认值、choices、help），由引擎反射快照生成/更新。
2. `meta_catalog_entry` 只维护**运维元数据**（`stage`、`backend`、`name` 作为键，`exposure`、`scope`、`effect`、`risk`、`what`、`source_ref`、`anchor`、`product_baseline`、`category`）；对 `param_type/default_value/choices_json` 改为由 backend schema 派生或校验一致，禁止人工独立修改。
3. 增加一致性校验任务：启动/定时比较 `meta_catalog_entry` 与 `mdl_backend.param_schema`，差异写入日志/元数据页提示。
4. 统一读取入口（如 `resolve_param_metadata(db, stage, backend, name)`），避免各服务自行决定优先级。

**迁移与兼容**

- 迁移不改表结构；先增加校验与只读派生接口，再逐步把写入口收敛。
- 历史目录条目保留，校验失败时告警并回退旧值，不阻塞现有页面。

## 3. P0-3：修复约束与枚举不一致

### 3.1 统一 effect 枚举

- 现状：`schemas/meta_catalog.py` 的 `EFFECTS = ("startup", "hot", "both")`；`cfg_template_service.normalize_fields` 使用 `("hot", "start+hot")`。
- 方案：全系统统一为 `startup`、`hot`、`both`（或统一为 `start+hot`，二选一）；修改 `cfg_template_service` 判断与 schema 校验，增加单测覆盖 `both`。
- 影响：`cfg_template` 的 `hot` 派生值、模板前端展示与热更白名单判断。

### 3.2 修复可空 backend 的唯一约束

- 现状：`uq_meta_catalog_entry_stage_backend_name(stage, backend, name)` 包含可空 `backend`，`backend IS NULL` 时数据库不保证唯一。
- 方案 A（推荐）：新增非空列 `backend_key String(128) NOT NULL DEFAULT ''`，写入时 `backend_key = backend or ''`，唯一索引改为 `(stage, backend_key, name) WHERE is_deleted = FALSE`；保留 `backend` 展示兼容。
- 方案 B：使用表达式唯一索引 `UNIQUE(stage, COALESCE(backend, ''), name) WHERE is_deleted = FALSE`（需确认 SQLite/PostgreSQL 双方言支持）。
- 影响：迁移需回填 `backend_key` 并检查重复通用参数。

### 3.3 修复 FK 与 NOT NULL 冲突

- 现状：`mdl_service.machine_id`、`mdl_card.backend_name` 为 `nullable=False` 且 FK `ondelete="SET NULL"`。
- 方案：按业务语义二选一：
  - 允许脱离父级：改为 `nullable=True`（`mdl_service.machine_id` 可空；`mdl_card.backend_name` 可空需要同步调整查询与唯一约束）；
  - 不允许删除被引用行：改为 `ondelete="RESTRICT"`，删除前由服务层给出引用提示。
- 建议：`mdl_service.machine_id` 改为可空（空表示未绑定机器），`mdl_card.backend_name` 改为 `RESTRICT`（模型卡必须绑定有效后端）。
- 影响：删除服务/后端/模型的 API 错误码与提示文案；历史空串数据需清洗为 NULL 或合法值。

### 3.4 服务绑定并发控制

- 现状：`put_service_binding` 不校验 `revision`，不递增 `pipe_pipeline.revision`。
- 方案：为 `pipe_pipeline_service` 增加 `revision Integer NOT NULL DEFAULT 1`（或使用模板行 revision + 目标级校验）；`put_service_binding` 接收 `expectedRevision` 并 CAS 更新。
- 兼容：旧客户端不传 revision 时可按当前值处理并返回新 revision；前端绑定保存后刷新 revision。

## 4. P1-1：完善模板应用到草稿的绑定复制

**问题**：`pipe_template_service.apply_draft` 只复制 document，不复制 `pipe_pipeline_model`、`pipe_pipeline_service` 行及服务 `params`。

**方案**

- 在 `apply_draft` 同一事务内：
  1. 复制模板 `pipe_pipeline_model` 行到目标 profile 行（`pipeline_id` 改为目标行 id，`block_id/kind/backend_name/model_id/params/recommended/status` 复制或按目标 document 重新计算）；
  2. 复制 `pipe_pipeline_service` 行（`target/service_id/params/recommended`）；
  3. 清理目标 profile 行原有的、document 中已不存在的绑定行；
  4. 保持 `revision += 1`，必要时递增模板引用关系。
- 若不希望复制服务启动参数，需在 API/UI 明确“仅应用管线文档，不应用服务绑定”，并清理目标旧绑定避免错配。

**迁移**：无 schema 变更；先补事务内复制逻辑和测试（模板含模型/服务绑定 → apply-draft → 校验目标行绑定完整）。

## 5. P1-2：服务与全局参数元数据入表

### 5.1 服务参数元数据

- 新增表建议：`mdl_service_param`（或复用扩展目录）：
  - `id` PK；
  - `service_kind String(32)`、`engine String(64)`（联合唯一）；
  - `name String(128)`、`param_type`、`default_value`、`choices_json`、`required`；
  - `effect/exposure/scope/impact/change_cost/risk/what/source_ref`；
  - `is_deleted/deleted_at/updated_at`。
- 初始数据由 `SERVICE_PRESETS` 与引擎服务 arguments（`ModuleArguments`、`RealtimeServerArguments` 等）生成；`SERVICE_PRESETS` 仅保留场景推荐值（latency/quality/default），不再承载参数定义。
- `mdl_service.reg_info` / `mdl_deployment.startup_params` 保留原始快照，但展示与校验改为引用服务参数元数据。

### 5.2 全局参数元数据

- 将 `pipe_binding_service.GLOBALS` 迁入统一参数元数据表（`meta_catalog_entry` 增加 `group`/`doc_path`/`compute` 字段，或新建 `meta_catalog_global_entry`）：
  - 字段：`key`、`group`、`doc_path`、`param_type`、`choices`、`default`、`recommended`、`effect`、`scope`、`compute`、`description`；
  - `get_bindings` 从表读取目录，路径解析逻辑不变；
  - 增加保存时校验：`doc_path` 必须在 document 中可定位，类型与值匹配。

**兼容**：迁移期间 `GLOBALS`/`SERVICE_PRESETS` 作为 fallback；新表为空时回退硬编码并告警；元数据 CRUD 后调用缓存失效。

## 6. P1-3：统一 backend 标识

**问题**：引擎 registry 使用短名，console `mdl_backend.backend_name` 使用 `kind.name`，目录使用短名/旧别名（`openai_compatible`、`voxcpm2`）。

**方案**

1. 定义 canonical key：`backend_key = f"{kind}.{canonical_name}"`，`canonical_name` 由引擎 registry 提供；建立 `BACKEND_ALIASES` 仅用于历史数据导入。
2. `mdl_card.backend_name`、`pipe_pipeline_model.backend_name`、`meta_catalog_entry.backend_key` 统一存 canonical key；目录 `backend` 字段保留展示或迁移为 canonical。
3. 入库/同步边界（`mdl_registry_sync_service`、`pipe_binding_service`）做归一化；读取时兼容旧值并记录告警。
4. 增加校验任务扫描非法/未注册 backend。

**迁移**：新增 `backend_key` 列（可空）→ 回填 → 双写 → 切换唯一约束/查询 → 清理别名数据。历史数据冲突需人工确认（如 `openai_compatible` 与 `openai`）。

## 7. P1-4：收敛模板参数存储与推荐快照

**问题**：`document.blocks.<id>.settings` 与 `pipe_pipeline_model.params` 双写；`recommended` 落库快照随 backend schema/模型默认值变化而过期。

**方案**

- 明确 document 为模型参数唯一事实源：
  - `pipe_pipeline_model.params` 改为只读投影/缓存，增加 `params_hash`（对 `document.blocks.<id>.settings` 的哈希），`get_bindings` 读取时若哈希不一致以 document 为准并回写；
  - 或删除 `params` 列，由查询时从 document 投影（若查询性能可接受）。
- `recommended` 改为按需计算（`get_bindings` 实时调用 `_model_reco`），或落库时记录 `schema_version`/`computed_at`，读取时检查 backend/model 版本，不一致则重算。
- 保留 `MODEL_PRESETS`/`MODEL_ENV` 为可配置元数据，不再散落硬编码。

**迁移**：先加 `params_hash` 并回填；查询逻辑先校验后回退；稳定后移除冗余列或改为派生字段。

## 8. P1-5：补齐软关联约束与完整性校验

- `pipe_pipeline.template_id`：增加自引用 FK `REFERENCES pipe_pipeline(id) ON DELETE SET NULL`（或 `RESTRICT`，与删除守卫一致）；模板删除前已有 `template_in_use` 校验，FK 作为兜底。
- `bas_machine.profile` / `cfg_profile_doc.profile` / `pipe_pipeline.profile`：增加保存时存在性校验（profile 必须在 `cfg_profile_doc` 或允许“未发布”状态），在机器总览提示缺失 profile。
- `block_id` / `target`：在 `sync_bindings`、`put_model_binding`、`put_service_binding` 增加文档结构校验；增加定时清理孤儿绑定行任务。
- `pipe_pipeline_model.model_id` 已有 FK；补充 `backend_name` 与模型卡 `backend_name` 的一致性校验（当前已有 `model_backend_mismatch`）。
- 增加复合索引：
  - `pipe_pipeline(is_template, profile)`；
  - `pipe_pipeline(template_id)`；
  - `pipe_pipeline_model(pipeline_id)`（联合唯一已覆盖前导列，可评估是否额外需要 `(pipeline_id, status)`）；
  - `pipe_pipeline_service(pipeline_id)`；
  - `meta_catalog_entry(stage, backend)` 或 `backend_key` 索引。

## 8.1 P1-6：模型能力元数据标准化与统一校验 `[新增-2026-12-17]`

**问题**

- `mdl_card` 缺少音色、情感控制、语言、方言、语速的能力声明；`meta_catalog_entry` 无 `capability_key/depends_on/mutex_group`；模型选择、参数面板、预览、模板绑定各自缺少统一能力校验。

**证据**

- `mdl_card` 现有字段只有 `kinds/backend_name/default_load_params/service_tags`（见 [metadata-relations.md](./metadata-relations.md) §1.4）。
- 引擎 `arguments_classes` 已有 `tts.speed`、`tts.emotion`、TTS instructions、`stt.language` 等参数，但 console 未建模“模型支持范围”。
- `pipe_binding_service.put_model_binding` 仅校验 `model_id` 与 backend 匹配，未校验能力组合。

**改造方案**

1. **数据层（增量迁移）**：
   - `mdl_card` 增加 `metadata_schema_version`、`voice_capabilities`、`emotion_capabilities`、`language_capabilities`、`dialect_capabilities`、`speed_capabilities`、`capability_source`、`capability_updated_at`（均可空/带默认）。
   - `meta_catalog_entry` 增加 `capability_key`、`value_source`、`depends_on`、`mutex_group`、`default_policy`、`unit`、`step`、`ui_group`、`capability_order`。
   - `pipe_pipeline_model` 增加 `capability_snapshot`、`model_metadata_version`。
   - 可选 P1 后续增加 `mdl_card_voice` 规范化表；首期先用 JSON，避免双写。
2. **校验层**：新增 `capability_validator`（或 service 内共享模块），实现范围/依赖/互斥/音色可用性/语言-方言一致性校验；在模型保存、`config-params`、模板绑定、`apply-recommended`、预览、`render_target` 前调用，错误码见扩展设计 §6.2。
3. **接口层**：`GET /models` 增加 `language/dialect/emotion/voice_mode/supports_speed` 过滤；`GET /models/{id}/config-params` 返回 `capabilities` 与参数 `capability_key/default_source`；新增 `POST /models/{id}/preview`。
4. **模板层**：绑定保存能力快照；模型元数据变更后标记 `stale`；推荐值过滤不兼容项并在 `skipped` 返回原因；`apply_draft` 复制能力快照（与 P1-1 合并实施）。
5. **前端**：模型选择器展示能力徽标/禁用原因；参数面板按 `ui_group/capability_key` 动态分组，支持恢复模型默认值；预览模块展示组合摘要与校验错误。

**迁移与兼容**

- 新增列全部带默认值，不改变旧数据读取；启动/迁移任务从 `builtin_seed` 和 `mdl_backend.param_schema` 推导初始能力，无法推导的模型标记 `derived/unknown`，UI 显示“未声明能力”，仅按 backend schema 校验。
- 能力元数据由 agent 上报时采用保守合并：`manual` 来源不被覆盖，冲突记录 drift；不反向修改引擎注册表。
- 能力字段版本化（`metadata_schema_version`），后续扩展维度时按版本兼容解析。

**影响范围**

- 后端：`models/mdl_registry.py`、`models/meta_catalog.py`、`models/pipe_binding.py`、`schemas/mdl_model.py`、`schemas/meta_catalog.py`、`services/mdl_model_config_service.py`、`services/pipe_binding_service.py`、`services/agent_config_service.py`、新增 `capability_validator`。
- 前端：模型选择组件、部署参数弹窗、模板绑定工作台、模型详情/能力说明、预览面板。
- 兼容性：旧模板/管线参数保留；不兼容项只标记/提示，不自动覆盖用户值。

## 9. P2-1：消除查询 N+1 与全量扫描

- `machines_resolving_to_profiles`：改为一次查询 `bas_cluster` 构建 `cluster_id → baseline_profile` 映射，再批量解析机器 profile；模板列表 `usage_summary` 一次查询所有模板引用行并按 `template_id` 分组，避免逐模板扫描。
- `get_bindings` / `sync_bindings`：一次预加载当前 pipeline 涉及的 `mdl_backend`、`mdl_card`、`mdl_service` 映射；`_backend_fields` 改为传入预加载 map；`_candidates` 一次性加载 `mdl_service` 并按 target 过滤。
- `mdl_model_config_service._catalog_entries`：单次请求内缓存按 `(stage, backend)` 过滤结果；`catalog_service.load()` 已有 TTL 缓存，避免在循环中重复构造。
- 模板详情/列表接口输出可增加分页或投影字段，减少大 `document` JSON 的重复序列化。

## 10. P2-2：收敛两套模板体系

**问题**：`cfg_template` 与 `pipe_pipeline(is_template=true)` 都叫“模板”，但字段、分类、生命周期和消费方不同。

**方案（二选一，建议先做 A）**

- **A. 明确职责并统一入口**：`cfg_template` 保留为“参数片段模板”（用于快速套用一组参数，不承载完整管线），管线模板负责完整 document + 模型/服务绑定；在 UI 与 API 文档中明确两者边界，统一分类字段（effect/scope/category）与参数 key 校验。
- **B. 迁移合并**：将 `cfg_template.fields_json` 迁移为管线模板的全局/模型参数片段（或在 `pipe_pipeline` 模板 document 中生成对应 settings），提供一次性迁移脚本与双读兼容期，最终废弃 `cfg_template`。
- 无论哪种方案，统一 `HOT_FIELDS`、参数分类和校验入口，避免 `cfg_template_service` 与 `pipe_binding_service` 各自维护一套。

## 11. 推荐实施顺序

```mermaid
flowchart LR
    P0A["P0-3 修约束/枚举<br/>迁移 + 校验"] --> P0B["P0-1 编辑态→运行时同步<br/>发布动作 + hash 漂移检测"]
    P0A --> P0C["P0-2 元数据双源收敛<br/>schema 主源 + 目录校验"]
    P0B --> P1A["P1-1 apply_draft 复制绑定"]
    P0C --> P1B["P1-2 服务/全局参数入表"]
    P0C --> P1C["P1-3 canonical backend key"]
    P1A --> P1D["P1-4 模板参数单一事实源<br/>params 投影 + recommended 按需计算"]
    P1B --> P1E["P1-5 软关联约束/索引"]
    P1C --> P1E
    P1D --> P1F["P1-6 模型能力元数据标准化<br/>五维能力 + 校验器 + 快照"]
    P1F --> P2A["P2-1 消除 N+1/批量预加载"]
    P1E --> P2A
    P2A --> P2B["P2-2 两套模板收敛"]
```

## 12. 验收与回归建议

- 每个 P0 项配套迁移脚本与回滚说明；新增约束前先跑重复/孤儿数据扫描。
- 模板链路回归：模板创建/更新 → 绑定模型/服务 → 推荐应用 → `apply_draft` → 目标 profile 绑定与参数完整 → 机器下发/漂移。
- 元数据回归：模型配置参数接口（`GET /models/{model_id}/config-params`）在目录与 backend schema 一致/缺失/别名场景下返回正确。
- 能力元数据回归：模型五维能力保存/读取/筛选、参数面板默认值与互斥提示、预览校验、模板绑定能力快照与 stale 提示、旧模型未声明能力降级路径。
- 运行时回归：`render_target` 的 YAML/env、etag、304、ack 回滚、密钥过滤保持不变；切换配置源时对比新旧渲染结果字节级一致（除预期变更）。
- 性能回归：模板列表/详情与机器总览查询次数、响应时间对比改造前基线。
