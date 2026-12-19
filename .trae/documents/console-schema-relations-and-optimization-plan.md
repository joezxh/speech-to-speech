# Console 数据模型关系梳理与优化方案计划

## 1. 目标与范围

对 `console/backend/app/schemas` 全量数据模型做盘点，并以 `console/backend/app/models`、Alembic 迁移、相关 service 及 `src/speech_to_speech` 引擎实现为事实依据，在 `docs/scene` 下产出一套结构化关系文档，覆盖：

1. 集群层级链路：集群 → 机器 → pipeline/profile → 模型/服务 → 参数值。
2. 元数据链路：供应商 → 后端 → 模型注册 → 模型参数元数据；服务 → 服务参数元数据；全局参数元数据。
3. 模板数据链路：模板 → pipeline 全局参数值；模板 → 关联模型参数值；模板 → 关联服务参数值。
4. 基于现状的 console 侧可落地优化方案（结构、关联、一致性、查询性能、扩展性）。
5. 对照 `src/speech_to_speech` 实现，系统评估 console 表关系的优点与缺点，并针对每项缺点给出可落地的改造方案（目标结构、迁移步骤、兼容策略、影响范围）。

本轮只产出文档，不修改代码、数据库模型或迁移。文档中的每个实体均标注 ORM 模型、Pydantic schema、表名、字段类型、主外键、约束、默认值、删除策略及业务软关联。

## 2. 现状分析结论

### 2.1 schema 与持久化实体的关系

- `app/schemas/*.py` 主要是 API 请求/响应 DTO，不是数据库实体定义；真实持久化结构在 `app/models/*.py` 与 `alembic` 迁移中。
- `schemas` 目录共 26 个文件，除三类核心链路外，还包含 auth、ops、session、callback、tool、voice、logs 等外围模型。文档需给出全量 schema 清单及“核心链路 / 外围 / 通用响应”分类，避免遗漏。
- 字段命名存在三套口径：数据库 snake_case、Pydantic 请求 camelCase、引擎 YAML/参数目录中的 `stage.name` 与 backend 短名，文档需建立映射表。

### 2.2 集群层级链路的实际实现

- `bas_cluster.name` 是业务身份键；`bas_machine.cluster_id`、`bas_instance.cluster_id` 以 FK 指向它。
- 机器通过 `profile` 字段关联配置档，解析顺序为 `bas_machine.profile → bas_cluster.baseline_profile → prod`，逻辑在 `agent_config_service.resolve_machine_profile`。
- `pipe_pipeline` 是统一管线表：
  - 非模板行：`is_template=False`、`profile` 唯一，承载编辑器中的整份 v2 `document` 与扁平 `patch`。
  - 模板行：`is_template=True`、`profile` 为空，`template_id` 为空。
  - 非模板行的 `template_id` 为软关联，指向来源模板。
- 运行时配置存在第二条载体：`cfg_profile_doc` 保存完整 YAML 基底与 `.env` 键值，`agent_config_service.render_target` 以它为渲染基底，再叠加 `cfg_machine_draft`，生成 `cfg_agent_config_version` 下发快照；机器上报实际值落入 `cfg_machine_value`。
- 当前 `pipe_pipeline.document` 与 `cfg_profile_doc.document` 没有自动同步路径：前者是编辑/模板数据，后者是机器下发渲染基底。这是层级链路中最需要显式说明和优化的断点。
- 参数值分散在多个载体：pipeline document 的 `blocks.<id>.settings`、`pipelines.<profile>.options`、`runtime.*`；绑定表 `pipe_pipeline_model.params`；`pipe_pipeline_service.params`；`cfg_profile_doc.document/env`；`cfg_machine_draft.value`；`cfg_machine_value.actual_value`；`cfg_agent_config_version.yaml_text/env_text`。
- 引擎侧 `config.py` 的实际结构为 `runtime / blocks / pipelines / models / nodes`；`resolve_config` 将 block 解析为 `ResolvedStage`，并校验 backend 属于 `STT_BACKENDS / LLM_BACKENDS / TTS_BACKENDS / VAD`。

### 2.3 元数据链路的实际实现

- 供应商 `mdl_provider` 与后端 `mdl_backend` 当前不是直接父子关系，而是通过 `mdl_card` 并行关联：`mdl_card.provider_id → mdl_provider.provider_id`，`mdl_card.backend_name → mdl_backend.backend_name`。
- 模型参数元数据有双来源：
  - `mdl_backend.param_schema`（由引擎 `pipeline/spec/model_cards.py` 反射 backend arguments dataclass 生成）；
  - `meta_catalog_entry`（数据库参数目录，按 `stage + backend + name` 组织）。
  - `cfg_param_schema_service` 与 `mdl_model_config_service` 优先读 backend schema，目录作为兜底/补全，存在双源漂移风险。
- 参数目录的 `backend` 是短名或别名（如 `openai_compatible`、`voxcpm2`），而 `mdl_backend.backend_name` 是 `kind.name`；代码通过 `BACKEND_ALIASES`、`normalize_backend_key` 兼容，无数据库级 FK。
- 服务参数元数据当前没有独立表：服务绑定参数推荐值来自 `pipe_binding_service.SERVICE_PRESETS` 硬编码字典，服务实例实际启动参数存于 `mdl_deployment.startup_params`，服务原始信息存于 `mdl_service.reg_info`。
- 全局参数元数据当前也没有入库：`pipe_binding_service.GLOBALS` 硬编码了参数 key、group、文档路径、类型、默认值和推荐值；值存在模板 document 的 `runtime.*` 或 `pipelines.<first>.*` 路径中。
- 已知不一致点：
  - `meta_catalog` schema 的 `EFFECTS = ("startup", "hot", "both")`，而 `cfg_template_service` 判断热更使用 `("hot", "start+hot")`。
  - `meta_catalog_entry` 的部分唯一索引包含可空 `backend`，在 PostgreSQL/SQLite 中 NULL 不参与唯一性比较，`backend IS NULL` 的全局参数可能重复。
  - `mdl_service.machine_id` 为 `nullable=False` 且 `ondelete="SET NULL"`、默认空串；`mdl_card.backend_name` 同样为 `nullable=False` 且 `ondelete="SET NULL"`，删除被引用行时与 NOT NULL 冲突。

### 2.4 引擎实现与 console 表关系的对照基线

- 引擎侧单一事实源：
  - `pipeline/spec/document.py` 定义 `PipelineSpecV2`：`schema_version/models/blocks/nodes/runtime/pipelines`，`blocks.<id>` 为 `kind/backend/settings`，`pipelines.<name>` 为 `stages/num_pipelines/options`。
  - `config.py` 的 `validate_config` / `resolve_config` 以 `blocks.<id>.settings` 按 backend `config_type` 校验，解析为 `ResolvedStage(kind, backend, settings, selection)` 和 `ResolvedConfig(runtime, pipelines, data)`。
  - `backend_registry.py` 的 `BackendSpec` 持有 `config_type`，`pipeline/spec/model_cards.py` 通过 `param_schema_for(spec.config_type, prefix)` 反射生成 backend `paramSchema`；`model_registry.py` 的 `ModelCard` 校验 `default_load_params` 必须属于对应 backend config_type。
  - `config.py` 的 `_apply_model_overrides` 支持文档 `models.<model_id>.repo_id/default_load_params` 覆盖全局模型卡，但不会修改全局 registry。
- console 表关系与引擎概念的映射：
  - `pipe_pipeline.document` ↔ 引擎 `PipelineSpecV2` 文档；`pipe_pipeline_model.block_id` ↔ `blocks.<block_id>`；`pipe_pipeline_service.target` ↔ `@process`/block/node。
  - `mdl_backend` ↔ `BackendSpec` 快照；`mdl_card` ↔ `ModelCard` 快照；`mdl_card.default_load_params` ↔ `ModelCard.default_load_params`；`meta_catalog_entry` ↔ 面向运维的参数元数据目录（引擎参数 + 部署/环境参数）。
  - `cfg_profile_doc` ↔ 已解析/可渲染的完整 profile YAML；`cfg_machine_draft` ↔ 机器级 patch；`cfg_agent_config_version` ↔ 下发快照；`cfg_machine_value` ↔ 机器实际值。
- 对照结论：console 的 JSON 文档与引擎结构基本同形，但存在“引擎结构可表达而表关系未约束”“引擎参数 schema 与 console 目录双源”“编辑态文档与下发基底分离”等结构性差距，需在文档中逐项列出优点、缺点及改造方案。

### 2.5 模板数据链路的实际实现

- 存在两套“模板”：
  - `pipe_pipeline(is_template=True)`：管线模板，文档 + `pipe_pipeline_model` + `pipe_pipeline_service`，是当前模板工作台的主模型。
  - `cfg_template`：参数模板，`fields_json` 存字段快照，按 `effect=runtime/restart` 分类，主要面向参数模板与旧版参数场景。
- 管线模板 → 全局参数：`pipe_binding_service.GLOBALS` 定义目录，值位于模板 `document` 的 `runtime.*`、`pipelines.<name>.options.*`、`pipelines.<name>.num_pipelines`；`get_bindings` 计算当前值、推荐值与偏离计数。
- 管线模板 → 模型参数：`pipe_pipeline_model` 按 `(pipeline_id, block_id)` 唯一；`block_id` 指向 document 的 `blocks.<id>`；`params` 是 `blocks.<id>.settings` 的镜像，`recommended` 是推荐快照；绑定写入时同步回写 document 并递增 `revision`。
- 管线模板 → 服务参数：`pipe_pipeline_service` 按 `(pipeline_id, target)` 唯一；`target` 可为 `@process`、block id 或 node id；`params` 独立于 document 保存，不触发 revision；`service_id` 指向 `mdl_service.service_id`。
- 模板应用为草稿 `apply_draft` 当前只复制 `document` 并回填 `template_id`，不复制模型/服务绑定行及服务 `params`；且 `pipe_pipeline_service.params` 不参与 revision CAS。
- 模型参数中的提示词类字段（如 `init_chat_prompt`、`instructions`、TTS `instructions` 等）目前作为普通 backend settings/参数 key 存在，没有独立的分类元数据；需要在模板文档中说明其实际存储位置、归属阶段和推荐来源。

## 3. 交付文档设计

在 `docs/scene/` 新增以下 6 份文档：

### 3.1 `console-data-model-relations-index.md`

内容：

- 文档目的、事实来源与版本口径（schema / ORM / Alembic / service / engine）。
- 全量 `app/schemas` 文件清单（26 个）与对应持久化实体/用途分类。
- 全局 ER 总览（Mermaid `erDiagram`）：覆盖集群、机器、pipeline、模型/服务、参数元数据、模板全部核心实体，逐条关系标注关联字段与基数，实线=数据库真实 FK，虚线=业务软关联。
- 命名与标识规范：`cluster_id/name`、`machine_id`、`profile`、`pipeline_id`、`block_id`、`target`、`service_id`、`backend_name`、`param_key`。
- 字段字典索引和阅读顺序。

### 3.2 `cluster-pipeline-parameter-chain.md`

内容：

- 链路总图：`bas_cluster → bas_machine → profile 解析 → pipe_pipeline(非模板行) → blocks/models/services → 参数值`，并并列展示运行时下发支路 `cfg_profile_doc → cfg_machine_draft → cfg_agent_config_version → cfg_machine_value`。
- 分图要求：
  - Mermaid `erDiagram` 1：集群与机器/实例层级（`bas_cluster` 1:N `bas_machine`、`bas_cluster` 1:N `bas_instance`、`bas_machine` 1:N `bas_instance`、`bas_machine` 1:N `ops_workload`），标注 FK 字段与 ondelete。
  - Mermaid `erDiagram` 2：机器 → profile → 管线/模板/参数载体（`bas_machine.profile` 软关联 `pipe_pipeline.profile`、`pipe_pipeline.template_id` 自关联、`pipe_pipeline_model.model_id`、`pipe_pipeline_service.service_id`、`pipe_pipeline_model.pipeline_id`、`pipe_pipeline_service.pipeline_id`）。
  - Mermaid `erDiagram` 3：运行时配置下发与漂移（`cfg_profile_doc.profile` → `cfg_machine_draft.machine_id/param_key` → `cfg_agent_config_version(machine_id, config_version)` → `cfg_machine_value.machine_id/param_key`，说明 profile 与机器为软关联、param_key 与参数目录为软关联）。
  - Mermaid `flowchart`：机器建档 → profile 回落 → 编辑/模板应用 → 渲染 YAML/env → agent 拉取/ack → 上报实际值 → 漂移计算的完整数据流，边标签写明读写字段。
- 每个实体字段表：`bas_cluster`、`bas_machine`、`bas_instance`、`pipe_pipeline`、`pipe_pipeline_model`、`pipe_pipeline_service`、`cfg_profile_doc`、`cfg_machine_draft`、`cfg_machine_value`、`cfg_agent_config_version`、`ops_workload`、`pipe_engine_snapshot`（含字段、类型、可空、默认值、PK/FK/唯一约束、删除策略）。
- profile 回落规则与机器/管线关联推导；`pipe_pipeline_model.block_id`、`pipe_pipeline_service.target` 的多态引用规则。
- 参数值载体对照表：编辑态、模板态、下发态、机器实际态分别存在哪个字段，谁是单一事实源，当前是否存在同步断点。
- 端到端数据流时序/流程图：机器建档 → 选择 profile → 编辑/模板应用 → 渲染 YAML/env → agent 拉取/ack → 上报实际值 → 漂移计算。

### 3.3 `metadata-relations.md`

内容：

- 链路 A：供应商 → 后端 → 模型注册 → 模型参数元数据。
  - 实体：`mdl_provider`、`mdl_backend`、`mdl_card`、`meta_catalog_entry`、`mdl_deployment`。
  - 明确 provider/backend 并非直接父子，而是 `mdl_card` 双 FK；`mdl_card.kinds` 支持多阶段；backend `param_schema` 与 `meta_catalog_entry` 的双源关系及优先级。
  - Mermaid `erDiagram`（元数据链路 A）：`mdl_provider ||--o{ mdl_card : provider_id`、`mdl_backend ||--o{ mdl_card : backend_name`、`mdl_card ||--o{ mdl_deployment : model_card_id`、`mdl_backend ||..o{ meta_catalog_entry : stage+backend 软关联`，并标出 `mdl_card.kinds` 与参数元数据 `stage` 的多阶段对应关系。
  - Mermaid `flowchart`：引擎 `ModelCard/BackendSpec` → `pipeline/spec/model_cards.py` 反射 `paramSchema` → `mdl_backend.param_schema` → `mdl_model_config_service` 合并 `meta_catalog_entry` → 返回模型可配置参数与默认值。
  - 参数元数据字段表：stage、backend、name、param_type、default_value、choices_json、effect、exposure、scope、source_ref、is_deleted 等，以及唯一索引/软删规则。
- 链路 B：服务 → 服务参数元数据。
  - `mdl_service`、`mdl_deployment` 字段表；服务 kind/engine 与 target 匹配规则（`@process`、block、node、`NODE_SERVICE_KINDS`）。
  - 当前服务参数元数据来源：`SERVICE_PRESETS`、`reg_info`、`startup_params`，以及缺失独立元数据表的事实。
  - Mermaid `erDiagram`（元数据链路 B）：`bas_machine ||--o{ mdl_service : machine_id`、`mdl_card ||--o{ mdl_service : model_card_id`、`bas_machine ||--o{ mdl_deployment : machine_id`、`mdl_card ||--o{ mdl_deployment : model_card_id`、`mdl_service ||--o{ mdl_deployment : service_id`，并虚线标出 `mdl_service.kind/engine` → `SERVICE_PRESETS` / 服务参数元数据的隐式关联。
- 全局参数元数据规则：
  - `GLOBALS` 目录字段、文档路径解析（`*` 取首个 pipeline）、推荐值计算（含 `num_pipelines` 按显存预算推导）、与 `meta_catalog_entry` 的关系。
  - 参数分类口径：`scope`（global/pipeline/model/service）与 `stage`、`group` 的对应关系。
  - Mermaid `flowchart`（全局参数关系）：`pipe_pipeline.document` 的 `runtime.*` / `pipelines.*.options.*` / `pipelines.*.num_pipelines` ↔ `GLOBALS` 目录 ↔ `meta_catalog_entry` 全局条目 ↔ `cfg_profile_doc.document`，每条边标注路径或 key 映射关系。
- 引擎侧对齐：`backend_registry.py`、`model_registry.py`、`pipeline/spec/model_cards.py`、`arguments_classes` 如何生成 backend `param_schema` 和 model card 字段。

### 3.4 `template-data-relations.md`

内容：

- 两套模板体系对比：`pipe_pipeline(is_template=True)` 与 `cfg_template`，说明职责、字段、生命周期、当前并存关系。
- Mermaid `erDiagram`（模板总关系）：`pipe_pipeline` 模板行与非模板行的自关联（`template_id` 软关联）、`pipe_pipeline ||--o{ pipe_pipeline_model : pipeline_id`、`pipe_pipeline ||--o{ pipe_pipeline_service : pipeline_id`、`pipe_pipeline_model }o..|| mdl_card : model_id`、`pipe_pipeline_service }o..|| mdl_service : service_id`、`cfg_template` 独立参数模板关系，全部标注关联字段与基数。
- 链路 ① 模板 → pipeline → 全局参数值（含参数分类）：
  - `pipe_pipeline.document` 的 `runtime`、`pipelines.<name>.options`、`num_pipelines` 路径；
  - `GLOBALS` 分组（process/server/worker/pipeline/instances）与 `scope` 分类；
  - 当前值/推荐值/偏离计数/一键应用逻辑。
  - Mermaid `flowchart`：`pipe_pipeline(is_template)` → `document` 各全局参数路径 → `GLOBALS` 元数据 → `get_bindings` 的 current/recommended/off → `apply_recommended` 回写 document 与 revision 递增，边标签写明字段路径和参数分类。
- 链路 ② 模板 → 关联模型 → 模型参数值（含参数分类、提示词字段）：
  - `pipe_pipeline_model` 与 `blocks.<block_id>` 的对应；
  - `params` 镜像、`recommended` 快照、`backend_name` 匹配、`model_id` 软约束；
  - 提示词字段（`init_chat_prompt`、`instructions`、TTS instructions 等）的实际 key、所在 stage、推荐来源与展示分类。
  - Mermaid `flowchart`：`pipe_pipeline(is_template)` → `blocks.<block_id>.settings` ↔ `pipe_pipeline_model(block_id, model_id, params, recommended)` → `mdl_card` → `mdl_backend.param_schema` / `meta_catalog_entry`，标出提示词字段的 key、分类和推荐来源。
- 链路 ③ 模板 → 关联服务 → 服务参数值：
  - `pipe_pipeline_service.target` 与 `service_id`、`params`、`recommended`；
  - 候选服务匹配规则、服务参数不进入文档/不触发 revision 的现状。
  - Mermaid `flowchart`：`pipe_pipeline(is_template)` → `pipe_pipeline_service(target, service_id, params, recommended)` → `mdl_service(kind, engine)` → `SERVICE_PRESETS` / `mdl_deployment.startup_params`，标出 target 类型（`@process`/block/node）与服务匹配关系。
- 模板生命周期数据流：创建/更新 → `sync_bindings` → 绑定 PUT → 推荐应用 → `apply_draft` → 模板删除守卫；指出 `apply_draft` 未复制绑定/服务参数的事实。用 Mermaid `flowchart` 标出每一步读写的表与字段（含 revision CAS、template_id 回填）。
- 实体字段表：`pipe_pipeline`、`pipe_pipeline_model`、`pipe_pipeline_service`、`cfg_template`、`cfg_template_field`（若为 JSON 则说明字段结构）。

### 3.5 `console-engine-modeling-assessment.md`

专门对照 `src/speech_to_speech` 评估 console 数据建模与表关系的优缺点，必须包含：

- **评估基线**：列出引擎侧权威结构（`PipelineSpecV2`、`ResolvedConfig/ResolvedStage`、`BackendSpec`、`ModelCard`、`param_schema_for`、`_apply_model_overrides`、`validate_config/resolve_config`）与 console 表/JSON 字段的逐项映射表。
- **优点清单**（每条附证据与引擎对齐点）：
  - `pipe_pipeline.document` 保留引擎 v2 文档结构，模板/编辑/校验可直接复用引擎 `validate_config`、`lift_v1`、`collect_diagnostics`。
  - `mdl_backend.param_schema` 由引擎 arguments dataclass 反射生成，模型卡 `default_load_params` 有引擎侧类型约束，避免前端自由造参。
  - `mdl_card`/`mdl_backend`/`mdl_provider` 采用快照表，支持多机 agent 上报合并而不反向污染引擎注册表。
  - `pipe_pipeline_model`/`pipe_pipeline_service` 将 block/target 与模型/服务解耦，支持模板工作台按块绑定和推荐参数。
  - `cfg_profile_doc`/`cfg_machine_draft`/`cfg_agent_config_version`/`cfg_machine_value` 形成“基底—草稿—下发快照—实际值”的闭环，支撑漂移与回滚。
  - 参数目录支持 exposure/scope/effect/风险等运维元数据，并已实现软删与部分唯一索引。
- **缺点清单**（每条必须给出：涉及表/字段、引擎侧对应实现、问题表现、影响、证据文件/行号）：
  - 运行时双源：`pipe_pipeline.document` 与 `cfg_profile_doc.document` 不互通，引擎 `resolve_config` 的输入与编辑器/模板文档可能不一致。
  - 参数元数据双源：`mdl_backend.param_schema` 与 `meta_catalog_entry` 重复且优先级隐式，易与引擎 arguments dataclass 漂移。
  - backend 标识不统一：引擎 registry 使用 `kind.name`，目录/绑定使用短名与别名，缺少数据库级规范化。
  - 服务/全局参数元数据缺失：`SERVICE_PRESETS`、`GLOBALS` 硬编码，无法随引擎 arguments/服务类型扩展。
  - 文档内多态引用无约束：`block_id`、`target`、`template_id`、`profile` 依赖 JSON/软关联，引擎结构变化时无 DB 级校验。
  - 模板双写与快照漂移：`blocks.<id>.settings` 与 `pipe_pipeline_model.params/recommended` 双写，`recommended` 随 backend schema 变化会过期。
  - `apply_draft` 未复制绑定/服务参数，模板应用到 profile 后数据不完整。
  - 服务参数无 revision/CAS；`mdl_service.machine_id`、`mdl_card.backend_name` 的 `SET NULL` 与非空约束冲突；`meta_catalog_entry` 可空 backend 部分唯一索引失效；effect 枚举 `both` vs `start+hot` 不一致。
  - 查询性能：机器 profile 解析、绑定列表、模板 usage 存在 N+1/全量扫描，缺少面向模板/绑定的复合索引。
  - 两套模板（`cfg_template` 与 `pipe_pipeline` 模板行）职责重叠，分类与字段口径不统一。
- **结论矩阵**：按“优点/缺点 × 引擎对齐度 × 改造优先级（P0/P1/P2）× 建议目标形态”汇总。
- 使用 Mermaid `flowchart` 画出“引擎实现 ↔ console 表/JSON 字段”的映射与断点，问题边用虚线/标注标出。

### 3.6 `console-optimization-proposals.md`

按“问题 → 证据（文件/行号）→ 方案 → 影响范围 → 迁移/兼容策略 → 优先级”组织，至少覆盖：

1. **运行时配置双源**：`pipe_pipeline.document` 与 `cfg_profile_doc.document` 无同步；建议明确发布链路或让渲染基底读取 profile 管线行，避免编辑态与下发态漂移。
2. **模板应用到草稿的完整性**：`apply_draft` 只复制 document；建议复制或重建模型/服务绑定，或显式定义模板仅作用于文档并清理旧绑定。
3. **元数据枚举不一致**：`meta_catalog` 的 `both` 与 `cfg_template_service` 的 `start+hot` 不一致；统一 effect 取值并集中校验。
4. **可空列唯一约束漏洞**：`meta_catalog_entry(stage, backend, name)` 在 `backend IS NULL` 时无法保证唯一；建议使用 `COALESCE(backend, '')` 表达式索引或规范化为非空 `backend_key`。
5. **FK 与 NOT NULL 冲突**：`mdl_service.machine_id`、`mdl_card.backend_name` 的 `SET NULL` 与非空约束冲突；建议改为可空或 `RESTRICT`，并统一空串语义。
6. **backend 标识不统一**：`kind.name`、短名、别名并存；建议建立 canonical backend key，元数据/模型/模板统一引用，减少别名兼容逻辑。
7. **参数元数据双源**：`mdl_backend.param_schema` 与 `meta_catalog_entry` 重复；建议明确主从或由 schema 生成目录条目，增加一致性校验。
8. **服务参数元数据缺失**：`SERVICE_PRESETS` 硬编码、`reg_info/startup_params` 无结构；建议新增服务参数元数据表或复用目录表并增加 `service` 维度。
9. **全局参数未入库**：`GLOBALS` 硬编码；建议纳入统一参数元数据/分类体系，补充校验与版本管理。
10. **模板参数重复存储与快照漂移**：`document` 与绑定表 `params/recommended` 双写；建议明确单一事实源、增加变更时校验或派生缓存策略。
11. **服务参数缺少并发控制**：`pipe_pipeline_service.params` 更新不递增 revision；建议增加 revision 或独立版本字段。
12. **软关联缺约束**：`pipe_pipeline.template_id`、`block_id`、`target` 无 FK/结构校验；建议补自引用 FK（可行时）及文档引用校验。
13. **查询性能**：`machines_resolving_to_profiles` 全量扫描机器、`get_bindings` 按 block 逐次查询 backend/card、模板列表 usage N+1；建议批量预加载/映射与补充复合索引（如 `pipe_pipeline(is_template, profile)`、`pipe_pipeline_model(pipeline_id)`、`pipe_pipeline_service(pipeline_id)`、`meta_catalog_entry(stage, backend)`）。
14. **两套模板并存**：`cfg_template` 与管线模板功能重叠；建议明确迁移/废弃策略或限定各自职责，避免字段与分类重复维护。

## 4. 关键决策与假设

- 以当前代码和数据库模型为准，不沿用 `docs/console-db-schema-CN.md` 中已过时的字段（如旧版 `pipe_draft`、旧 provider/backend 字段）。
- 文档同时标注“数据库真实 FK”和“业务软关联”，不把软关联写成数据库约束。
- 不修改任何业务代码、模型或迁移；优化方案以可落地建议形式写入文档，包含建议的迁移顺序和兼容注意事项。
- 改造方案按“先补约束与同步、再统一元数据、最后收敛双源/双模板”的顺序给出，优先采用增量迁移、双写/回填、兼容读取、再切换读取路径的策略，避免一次性破坏现有 agent 下发与模板工作台。
- 字段定义以 SQLAlchemy 模型为主，Pydantic schema 作为 API 契约补充；若二者字段名/约束不同，在文档中单独列出映射与差异。
- **所有数据模型关系必须绘制 Mermaid 图并标示关系**：每份文档均包含至少一张 Mermaid `erDiagram` 或 `flowchart`；实体间用带标签的连线标出关联字段、基数（`1:1`、`1:N`、`0..N`）和关联性质（实线=数据库 FK，虚线=业务软关联/JSON 路径引用）。字段级 ER 图中同时标注 PK/FK/UK。

## 5. 实施步骤

1. 读取并核对 `app/schemas` 全量 26 个文件，建立 schema → ORM/表 → 链路分类清单。
2. 核对 `app/models` 与 `alembic` 中三类链路涉及的全部表、列、索引、FK、唯一约束及删除策略。
3. 核对 `app/services` 中 profile 解析、绑定同步、元数据读取、模板应用、配置渲染、机器上报的调用链与数据流。
4. 核对 `src/speech_to_speech` 中 `backend_registry.py`、`model_registry.py`、`pipeline/spec/model_cards.py`、`config.py`、相关 `arguments_classes`，补齐引擎侧参数生成与校验机制。
5. 按第 3 节结构创建 6 份文档，所有实体使用统一字段表模板，所有关系图使用 Mermaid，代码引用使用可点击文件路径。
6. 编写引擎对照评估：逐项列出 console 表关系相对 `speech_to_speech` 实现的优点、缺点、证据与影响，并给出目标架构与分阶段改造路线。
7. 编写优化方案，逐条附证据、影响、建议方案、迁移/兼容策略和优先级。
8. 自检：三类链路覆盖完整、字段无遗漏、FK/软关联标注准确、文档间链接有效、优缺点与优化项均有代码依据。

## 6. 验证方式

- 逐表核对文档字段与 `app/models/*.py` 一致，重点检查 PK/FK/唯一约束/可空性/默认值/ondelete。
- 对照 `alembic` 迁移确认新增表列与索引未被遗漏（如 `pipe_pipeline_model.status`、`cfg_agent_config_version.env_text`、`cfg_profile_doc`）。
- 用 `rg` 核对每个优化项引用的文件与行号存在且语义一致。
- 检查 26 个 schema 文件均出现在总索引中，且三类核心链路均有端到端流程图和字段表。
- 检查每份文档的 Mermaid 图数量与内容：总索引全局 ER、集群链路 3 张 ER + 1 张 flowchart、元数据链路 2 张 ER + 2 张 flowchart、模板链路 1 张总 ER + 3 张子链路 flowchart + 1 张生命周期 flowchart；所有连线均标注关联字段与基数/关系性质。
- 检查 Mermaid 代码块语法（节点 id 合法、关系符号正确、标签无未转义引号）及 Markdown 链接路径有效。
- 检查 `console-engine-modeling-assessment.md` 中每个优点/缺点均能对应到引擎或 console 的具体文件/字段，且每个缺点在优化方案中都有对应改造项和迁移步骤。
