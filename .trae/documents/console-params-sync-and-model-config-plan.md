# 控制台参数全量同步与部署页模型参数联动实施计划

## 1. 目标与范围

本计划覆盖两项改造：

1. **全量同步控制台参数目录到最新代码**：以最新 `backend_registry` / arguments dataclass / console settings 为准，补齐新增模型后端参数、移除已废弃参数、统一当前 `scope` 分类口径，并让种子文件、数据库与校验闸保持一致。
2. **优化部署页参数设置弹窗的模型选择联动**：在 `DeployParamsModal` 上部选择已注册 STT/LLM/TTS 模型后，返回该模型全部可配置参数，并自动回填 `backend`、`model_name`、`base_url`、`api_key` 等公共参数及后端默认参数。

不改变现有部署草稿/热更新/模型重载/重启流程，不破坏已有 VAD、模板、Pipeline 编辑器和音色能力。

---

## 2. 现状分析（基于代码核实）

### 2.1 参数目录现状

- 运行时目录唯一真源是 console 数据库 `meta_catalog_entry` / `meta_catalog_console_entry`，`catalog_service.load()` 已 fail-closed 只读数据库；`docs/scene/parameter-catalog.yaml` 只是播种材料，`parameter-catalog-seed.sql` 由 `generate_catalog_seed_sql.py` 生成。
- 当前 YAML 共 228 条 `parameters` + 58 条 `console_parameters`，`generated_from` 为旧 commit，仅覆盖旧 12 个后端（如 `openai_compatible`、`voxcpm2`、`qwen3` 等），而最新代码已注册更多后端：
  - STT：`whisper`、`whisper-mlx`、`mlx-audio-whisper`、`faster-whisper`、`parakeet-unified`、`nemotron-streaming`、`orukeet`、`paraformer`、`sense-voice`、`openai`、`openai-realtime`、`vllm-realtime`、`dashscope` 等；
  - LLM：`zerogpu`、`transformers`、`mlx-lm`、`responses-api`、`chat-completions`、`dashscope`、`anthropic`、`audio-llm`、`moshi`；
  - TTS：`zerogpu`、`chatTTS`、`facebookMMS`、`omnivoice`、`cosyvoice2`、`pocket`、`phonon`、`kokoro`、`kitten`、`qwen3`、`openai`、`drama3`、`irodori`、`minimax`、`supertonic`、`voxcpm`、`dashscope`、`firered-tts3`；
  - VAD：`silero`、`firered`。
- 最新后端参数 schema 已可由 `src/speech_to_speech/pipeline/spec/model_cards.py:build_model_cards()` 反射 dataclass 得到，`scripts/export_console_seeds.py` 用它生成 `console/backend/app/seed_data/model_cards.json` 与 `param_schemas.json`；但参数目录未消费这份 schema，导致目录落后于代码。
- 目录 `backend` 命名与注册表不一致：旧目录使用 `openai_compatible` / `voxcpm2`，代码注册表使用 `openai` / `voxcpm`（`bas_voice_service.py` 中也只有单点 `REGISTRY_TO_CONSOLE` 映射）。前端按 backend 过滤时会漏掉这些后端的参数。
- 当前分类规则：`cfg_param_scope.py` 将 `llm/stt/tts/vad` 推导为 `model`、`runtime` 为 `pipeline`、`server` 为 `service`、其余为 `global`；前端 `deploy.viewmodel.ts:categoryOf` 按 `scope=model` → `model`、`effect=hot/both` → `hot`、其余 → `ops`。目录中仍残留旧 `scope`（client/deploy/llm 等）与旧后端命名，需要统一。
- 现有校验：`validate_catalog_schema.py` 校验 console 段与 settings/登记表一致；`test_catalog_schema_drift.py`、`test_catalog_extra_fields.py` 中有硬编码数量断言（如 57 条 ops），目录变更需同步更新。

### 2.2 部署页参数弹窗现状

- `DeployView.vue`：
  - `stageModelOptions` 从 `modelsStore.rows` 按 `kind/kinds` 过滤生成 STT/LLM/TTS/VAD 下拉项；
  - `onStageModelChange(stage, modelId)` 当前只清理旧 `modelPatch` 中 `backend`、`*model_name`、`llm.BASE_URL`、`llm.API_KEY`，再调用 `modelConfigPatchFor` + `providerConfigPatchFor` 写入少量键；
  - `modelDefaults` 只从模型卡 `defaultLoadParams` 推导，且 `DeployParamsModal.displayValueOf` 中 `row.default` 优先于 `modelDefaults`；
  - `stageModelBackends` 用 `modelBackendOf` 取 `backendName` 裸名，未做注册表/目录别名归一化；
  - 仅 LLM 的 provider `baseurl/apikey` 会映射到 `llm.BASE_URL/llm.API_KEY`，STT/TTS 的 `*_base_url`、`*_api_key` 等未联动；`defaultLoadParams` 中的其他后端参数也未全部回填。
- `DeployParamsModal.vue`：
  - 模型下拉只在引擎 stage（VAD/STT/LLM/TTS）显示，选择后只 emit `modelChange`；
  - 参数行来自 `config_view` 的目录行，按 `stageModelBackends` 过滤；若目录缺失某后端参数则不会显示，无法保证“返回该模型全部可配置参数”；
  - 没有加载态/失败提示，也没有接收后端返回的完整参数集。
- 已有可复用能力：
  - `GET /api/v1/models` 返回模型卡（含 `backendName`、`repoId`、`modelNames`、`defaultLoadParams`、`providerBaseurl`、`providerApikey`）；
  - `GET /api/v1/models/backends/{backend_name}` 返回 `paramSchema`；
  - `GET /api/v1/backends` 列表已由 models store 加载；
  - `cfg_param_schema_service` 可合并 `mdl_backend.param_schema` 与目录兜底。

---

## 3. 方案与关键决策

### 决策 1：目录同步采用“代码反射 + 保留人工元数据 + 快照入库”

- 不恢复运行时读 YAML；仍以数据库为运行时真源。
- 新增可重复执行的同步脚本，从最新代码生成目录快照，再更新 YAML、seed SQL、打包快照 JSON，并通过 Alembic 数据迁移写入现有数据库。
- 已存在且仍有效条目的 `risk`、`what`、`exposure`、`product_baseline` 等人工整理字段优先保留；新增字段自动生成默认元数据；废弃字段按 `source_ref` / 后端注册表判定后软删。
- 只软删“可证明来自代码且已失效”的条目；用户通过元数据管理页手工新增的条目（`source_ref` 不在代码中）不自动删除。

### 决策 2：后端名以 `backend_registry` 为准并做别名归一

- 目录和后端 schema 使用注册表名（如 `openai`、`voxcpm`、`sense-voice`、`silero`）。
- 提供统一别名映射（至少 `openai_compatible → openai`、`voxcpm2 → voxcpm`），在目录同步、后端接口、前端 `deploy.viewmodel` 过滤与补丁生成处共用，兼容旧数据和旧配置。
- `stage.backend` 写入归一后的注册表名。

### 决策 3：新增模型配置解析接口，前端以接口结果为准

- 新增 `GET /api/v1/models/{model_id}/config-params?stage=stt|llm|tts|vad`（权限沿用 `console:model:query`），由后端一次性返回：
  - 模型/后端/provider 上下文；
  - 该模型对应 stage 的完整参数描述列表（目录共享参数 + 当前后端参数 + `mdl_backend.param_schema` 兜底补齐，保证无遗漏）；
  - 每个参数的默认值映射 `defaults`（含 `backend`、`model_name`、`base_url`、`api_key` 及其他 `defaultLoadParams`/schema 默认值）。
- 前端选中模型后调用该接口，将 `defaults` 写入 `modelPatch`，并用接口返回的 `params` 补全弹窗参数视图；接口失败时降级到现有 `modelConfigPatchFor` + `providerConfigPatchFor`，不阻断操作。
- provider 的 `baseurl/apikey` 复用现有 `/models` 明文返回口径（仅 `console:model:query` 权限可见），不写日志、不落仓；仅在用户选择模型生成草稿时进入 `modelPatch`，读取面继续由后端打码。

---

## 4. 具体改动

### 4.1 参数目录同步（后端脚本与种子）

#### 新增：`console/backend/scripts/sync_parameter_catalog.py`

职责：

1. **读取最新代码模型参数**：调用 `speech_to_speech.pipeline.spec.model_cards.build_model_cards()`，遍历 `stt/llm/tts/vad` 所有后端及 `paramSchema`，得到 `(stage, canonical_backend, field_name, type, default, choices, help, config_prefix, source_class)`。
2. **读取非模型参数**：
   - 通过 AST/反射检查 `src/speech_to_speech/arguments_classes/` 下的 `ModuleArguments`、`RealtimeServerArguments`、`RealtimeAudioClientConfig`、`VADHandlerArguments` 等 dataclass 字段，以及 `config/_console.py`、`_app.py` 等 pydantic settings 字段；
   - 对旧目录条目校验 `source_ref` 指向的类/字段是否仍存在；不存在则判定为废弃；
   - 对 `.env`、compose、deploy 等非 Python 条目保留其来源校验（文件/键存在性）。
3. **合并元数据**：
   - 以旧 `docs/scene/parameter-catalog.yaml` 为人工元数据来源，按 `(stage, canonical_backend, name)` 匹配，保留非空的 `risk/what/exposure/product_baseline/effect` 等；
   - 新增参数自动生成：
     - `type`：`number → float`，其余沿用 schema；
     - `default` / `choices`：取 schema；
     - `scope`：按 `cfg_param_scope` 规则（`stt/llm/tts/vad → model`、`runtime → pipeline`、`server → service`、其余 `global`）；
     - `effect`：默认 `startup`，仅保留既有 `hot/both` 声明；
     - `exposure`：密钥类（`api_key/api-key/token/password/secret`）→ `ops`；模型连接/标识类（`model_name/base_url/backend`）及常用运行项 → `advanced`；其余后端调优项 → `expert`；
     - `impact`/`change_cost`：按 stage 与 effect 推导（引擎默认 `pipeline`/`restart`，container/env 为 `container`/`minutes`，hot 为 `seconds`）；
     - `source_ref`：`src/speech_to_speech/arguments_classes/<file>:<Class>.<field>` 或对应后端 dataclass 路径；`anchor` 同步；
     - `what`：优先使用 schema `help`，否则按字段名生成简短说明。
   - 后端别名归一：将旧 `openai_compatible`/`voxcpm2` 条目迁移为 `openai`/`voxcpm`，合并重复项时人工元数据优先。
4. **输出物**：
   - 覆盖写 `docs/scene/parameter-catalog.yaml`（更新 `generated_from` 为当前 git commit、`generated_at` 为当天日期）；
   - 调用现有 `generate_catalog_seed_sql.py` 重新生成 `docs/scene/parameter-catalog-seed.sql`；
   - 生成 `console/backend/app/seed_data/parameter_catalog.json`（包含 `parameters`、`console_parameters` 与 `removed` 自然键列表，供部署镜像内迁移使用）；
   - 支持 `--check`：只比对不写文件，发现目录与代码不一致返回非零，用于 CI 漂移闸。
5. **数据库同步模式**：
   - `--apply-db`：按自然键 upsert `meta_catalog_entry` / `meta_catalog_console_entry`，对 `removed` 列表软删（置 `is_deleted=true/deleted_at`），更新 `generated_from/generated_at`，最后调用 `catalog_service.invalidate()` / `_schema.invalidate()`；保证幂等。

#### 修改：`docs/scene/parameter-catalog.yaml` / `docs/scene/parameter-catalog-seed.sql`

- 由同步脚本全量重生成：包含最新所有后端参数、补齐 `silero` 等缺失项、移除废弃项、统一 `scope` 为新分类值、后端名归一。
- `generate_catalog_seed_sql.py` 的注释/数量说明同步更新；SQL 继续使用幂等播种，并确保重新生成的 seed SQL 可覆盖新增条目（必要时将 `ON CONFLICT DO NOTHING` 调整为 `DO UPDATE` 仅更新元数据字段）。

#### 新增：Alembic 迁移 `console/backend/alembic/versions/0053_sync_parameter_catalog.py`

- 依赖 `0052`（当前最新迁移）。
- `upgrade()` 读取随包发布的 `app/seed_data/parameter_catalog.json`：
  - 对 `parameters` 按 `(stage, backend, name)` upsert；对 `console_parameters` 按 `(stage, name)` upsert；
  - 对 `removed` 中的自然键执行软删（仅当行存在且未删除）；
  - 不删除/覆盖用户手工新增的目录条目；
  - 更新 `generated_from/generated_at`。
- `downgrade()` 至少保证不破坏表结构（数据迁移可记录旧值或为空操作，并在注释中说明）。

#### 修改：校验与测试

- `console/backend/scripts/validate_catalog_schema.py`：
  - 增加目录 ↔ 代码参数覆盖校验（或新增独立 `validate_catalog_code_sync.py`）：每个注册后端 `paramSchema` 字段必须在 `meta_catalog_entry` 存在对应 `(stage, backend, name)`，且无指向已删除后端的旧条目；
  - 保留现有 console_parameters ↔ settings 一致性校验。
- 更新测试：
  - `tests/unit/test_catalog_extra_fields.py`：硬编码 ops 数量改为基于目录/规则断言或更新为新值；
  - `tests/unit/test_catalog_schema_drift.py` / `test_catalog_service_db.py` / `test_catalog_service.py`：适配新后端名/别名与条目数量；
  - 新增同步脚本测试：`--check` 通过、幂等、能识别新增/废弃字段、保留人工元数据；
  - 新增目录覆盖测试：`build_model_cards()` 的每个 backend 字段都能在目录/DB 找到；
  - 确认 `tests/unit/test_unused_config_entries.py` 等已有约束仍通过。
- 更新 `docs/scene/parameter-catalog.md` 中的数量、后端枚举与 scope 分类说明。

### 4.2 模型参数解析接口（后端）

#### 新增：`console/backend/app/services/mdl_model_config_service.py`

实现 `resolve_model_config(db, model_id, stage) -> dict`：

1. 校验 `stage ∈ {stt, llm, tts, vad}`，读取 `MdlCard`、`MdlProvider`、`MdlBackend`（`backend_name` 缺前缀时补 `${kind}.`，并做别名归一）。
2. 读取目录：
   - `catalog_service.load()` 中 `stage == stage` 且 `backend is None`（共享参数）或 `backend == canonical_backend`（含别名匹配）的条目；
   - 对 `backend.param_schema` 中每个字段生成 `<stage>.<leaf>`：
     - 已在目录中的合并元数据；
     - 目录缺失的用 schema 合成描述（`type/default/choices/help`，`backend=canonical_backend`，`scope=model`，`exposure` 按密钥/连接/调优规则）；
   - 确保结果按“公共参数 → 模型标识/连接参数 → 后端专属参数”稳定排序，无重复 key。
3. 计算 `defaults`：
   - `{stage}.backend` = canonical backend；
   - **model_name 类**（leaf 含 `model_name` 或以 `_model` 结尾，或 leaf 为 `model`）：
     - 优先 `card.default_load_params[leaf]`，其次 `card.repo_id`，再次 `card.model_names` 分号第一项；
   - **base_url 类**（leaf 为 `base_url`/`baseurl`/`api_base`/`endpoint`/`url` 或以 `_base_url`/`_baseurl` 结尾）：
     - 优先 `provider.baseurl`（非空），否则 `card.default_load_params[leaf]`，否则 schema default；
   - **api_key 类**（leaf 为 `api_key`/`apikey` 或以 `_api_key` 结尾）：
     - 优先 `provider.apikey`（非空），否则 `card.default_load_params[leaf]`，否则 schema default；
   - 其他字段：`card.default_load_params[leaf]` 优先，其次 `backend.param_schema` / 目录 default；
   - 兼容共享键：`llm.BASE_URL`/`llm.API_KEY` 同步 provider 值；`llm.model_name` 等共享 `*model_name` 同步模型值；
   - 仅输出在参数列表中存在的 key，空值不写入 defaults（保留原值/目录默认）。
4. 返回：
   ```json
   {
     "modelId": "...",
     "stage": "llm",
     "backend": "chat-completions",
     "backendName": "llm.chat-completions",
     "providerId": "self",
     "params": [ { "key": "llm.backend", "type": "...", "choices": [], "default": "...", "effect": "...", "exposure": "...", "scope": "model", "impact": "...", "changeCost": "...", "risk": "...", "what": "...", "sourceRef": "..." } ],
     "defaults": { "llm.backend": "chat-completions", "llm.model_name": "...", "llm.BASE_URL": "...", "llm.API_KEY": "..." }
   }
   ```

#### 修改：`console/backend/app/routers/mdl_models.py`

- 增加 `GET /api/v1/models/{model_id}/config-params`，查询参数 `stage` 必填，权限 `console:model:query`。
- 模型不存在返回 404，stage 与模型 `kind/kinds` 不匹配返回 400，目录不可用沿用 503 语义。

#### 修改：`console/backend/app/repositories/mdl_registry_repository.py` / 后端别名工具

- 抽出后端名归一/别名函数（或在 `mdl_model_config_service` 与 `catalog_service` 共享工具模块），供目录过滤、schema 解析、模型卡后端匹配使用。

#### 后端测试

- 新增 `tests/unit/test_mdl_model_config_service.py`：
  - STT/LLM/TTS 三类模型分别验证返回参数完整（含目录共享 + 后端专属 + schema 兜底合成项）；
  - 验证 `backend`、`model_name`、`base_url`、`api_key` 自动取值优先级（provider → defaultLoadParams → repoId/modelNames → schema default）；
  - 验证别名模型（`openai_compatible`/`openai`、`voxcpm2`/`voxcpm`）匹配；
  - 验证 provider 为空时不覆盖默认值、密钥不落日志。
- 新增/补充集成测试 `tests/integration/test_models_api.py`（或现有模型 API 测试文件）：接口返回结构、404/400/权限。

### 4.3 部署页前端联动

#### 修改：`console/frontend/src/api/models.ts`

- 新增类型 `ModelConfigParam` / `ModelConfigResult` 与函数 `getModelConfigParams(modelId, stage)`，调用 `/models/{modelId}/config-params`。

#### 修改：`console/frontend/src/stores/models.ts`

- 新增 `resolveModelConfig(modelId, stage)`：调用 API，带简单内存缓存（key `${stage}:${modelId}`），失败返回 null 并保留错误信息；不阻塞模型列表加载。

#### 修改：`console/frontend/src/views/deploy.viewmodel.ts`

- 增加后端别名归一 helper（与后端规则一致：`openai_compatible ↔ openai`、`voxcpm2 ↔ voxcpm`），让 `modelBackendOf`、`paramVisibleForModel`、`modelConfigPatchFor`、`isStageModelConfigKey` 统一使用。
- 新增纯函数：
  - `modelDefaultsFromConfig(result)`：把接口 `defaults` 转为 `Record<string, string>`；
  - `resolvedParamsAsRows(result)`：将接口 `params` 转为 `ParamRow` 形态，供弹窗补全目录缺失项；
  - `modelDerivedKeys(stage, result)`：返回该模型配置涉及的全部键，用于切换模型时清理旧草稿。
- 保留 `modelConfigPatchFor`/`providerConfigPatchFor` 作为接口失败时的降级路径，但扩展 `providerConfigPatchFor` 不再限定 `stage === 'llm'`：对当前 stage 下 key 以 `base_url/baseurl` 结尾的映射 `baseurl`，以 `api_key/apikey` 结尾的映射 `apikey`。

#### 修改：`console/frontend/src/views/DeployView.vue`

- 新增状态：`resolvedModelConfigs: Record<string, ModelConfigResult | null>`、`modelConfigLoading`、`modelConfigError`。
- 改造 `onStageModelChange(stage, modelId)` 为异步流程：
  1. 记录 `stageSelectedModel`；
  2. 清理该 stage 旧的模型派生键（旧 `isStageModelConfigKey` + 上一次 `resolvedModelConfigs[stage]` 的 `defaults` 键）；
  3. 若 `modelId` 非空，调用 `modelsStore.resolveModelConfig(modelId, stage)`：
     - 成功：将 `result.defaults` 全部写入 `modelPatch`，保存 `resolvedModelConfigs[stage]`；
     - 失败：降级执行现有 `modelConfigPatchFor` + `providerConfigPatchFor`，设置 `modelConfigError`；
  4. 清空时只清理不写，回退运行值。
- 新增 `ensureStageModelConfig(stage)`：弹窗打开、切换到 STT/LLM/TTS/VAD stage、或页面加载已有当前模型时，若尚未解析则调用同一解析流程，保证“模型已选但未重新点选”也能返回完整参数与默认值。
- `stageModelBackends`：优先使用 `resolvedModelConfigs[stage]?.backend`，否则 `modelBackendOf`（带别名归一）。
- `modelDefaults`：合并 `resolvedModelConfigs[stage].defaults` 与 `defaultLoadParams` 兜底，接口结果优先。
- 向 `DeployParamsModal` 传递：`:model-resolved-params="..."`（当前 stage 的接口参数列表）、`:model-config-loading`、`:model-config-error`。
- 保留原有 apply hot/model/ops、draft 保存与重载计划逻辑不变；切换模型后仍通过现有 `applyModelParams` 走 `model_reload`/重启链路。

#### 修改：`console/frontend/src/components/deploy/DeployParamsModal.vue`

- 模型下拉仍仅在引擎 stage 展示；增加加载中/错误提示（复用已有 i18n 风格，新增少量文案）。
- 接收 `modelResolvedParams`、`modelConfigLoading`、`modelConfigError` props。
- 参数展示：
  - `filteredRows` 在当前选中引擎 stage 下，以 `props.rows` 中属于该 stage 且通过 backend 过滤的行作为基础；再将 `modelResolvedParams` 中未出现在 `rows` 的 key 补成行，确保接口返回的完整参数全部可见；
  - 行元数据（`type/choices/description/default`）优先用目录行，缺失时用接口返回参数；
  - 显示值优先级调整为：`patch` → `modelDefaults`（选中模型后自动回填的默认值）→ `actual` → `expected` → `row.default`，避免旧目录默认值盖住所选模型默认值；
  - 当接口返回 `defaults` 已写入 `modelPatch` 时，修改状态、计数和底部“模型重载”按钮自然生效。
- `modelChange` emit 保持 `(stage, modelId)`，由父组件统一异步解析并回传，避免弹窗与主界面两套逻辑。

#### 前端测试

- `deploy.viewmodel.spec.ts`：
  - 补充别名归一测试（`openai_compatible`/`openai`、`voxcpm2`/`voxcpm`）；
  - 补充 `modelDefaultsFromConfig`、`resolvedParamsAsRows`、`modelDerivedKeys`、`providerConfigPatchFor` 对 STT/TTS 的映射测试。
- `DeployParamsModal.spec.ts`：
  - 补充选中模型后接口返回参数补全显示、`defaults` 回填显示优先级、加载/错误态、切换模型清空旧值的测试。
- 更新 `deploy.viewmodel.spec.ts` 既有 `modelConfigPatchFor`/`providerConfigPatchFor` 断言，保持行为兼容。

### 4.4 文案与文档

- `console/frontend/src/i18n/locales/zh-CN/deploy.ts`、`en-US/deploy.ts`：新增模型参数解析的加载中/失败提示文案（如需要），复用现有 `deploy.params.model.*` 键。
- 更新 `docs/scene/parameter-catalog.md` 与 `parameter-catalog-analysis.md` 中条目数、后端列表、scope 分类说明；如需，在 `docs/scene/console-scene.md` 补充模型参数解析接口说明。

---

## 5. 验证步骤

### 5.1 参数目录同步验证

1. 在 `console/backend` 下运行同步脚本（`python scripts/sync_parameter_catalog.py`），确认生成文件无未预期 diff；再次运行确认幂等。
2. 运行 `python scripts/sync_parameter_catalog.py --check`，返回 0。
3. 运行 `python scripts/validate_catalog_schema.py` 与 `python scripts/validate_scenarios.py`，均返回 0。
4. 运行目录相关后端测试：
   - `pytest tests/unit/test_catalog_extra_fields.py tests/unit/test_catalog_schema_drift.py tests/unit/test_catalog_service.py tests/unit/test_catalog_service_db.py tests/unit/test_meta_catalog_* tests/unit/test_unused_config_entries.py`
   - 确认新增覆盖校验测试通过：所有注册后端 `paramSchema` 字段都能在目录中找到，且无指向已删除后端的旧条目。
5. 在测试库执行 Alembic 升级/降级（或 pytest 迁移测试），确认 `0053` 幂等且软删逻辑正确。

### 5.2 模型参数接口与前端联动验证

1. 后端单测/集成测试：
   - `pytest tests/unit/test_mdl_model_config_service.py tests/integration/test_models_api.py`
   - 覆盖 STT/LLM/TTS 三类模型：返回参数集合完整、无重复、默认值正确回填 `backend/model_name/base_url/api_key` 及后端参数。
2. 前端测试与类型检查：
   - `npm test -- --run src/views/deploy.viewmodel.spec.ts src/components/deploy/DeployParamsModal.spec.ts`
   - 运行项目 typecheck/build 命令，确保无类型错误。
3. 页面验证（`http://localhost:3000/console/deploy`）：
   - 打开部署页参数设置弹窗，依次在 STT/LLM/TTS stage 下拉选择已注册模型；
   - 确认列表返回该模型全部可配置参数（共享参数 + 后端专属参数，无遗漏、无其它后端参数混入）；
   - 确认 `backend`、`model_name`、`base_url`、`api_key` 及其他模型默认参数自动填充到草稿，切换模型后旧模型参数被清理、新模型参数重新回填；
   - 确认修改计数、“应用模型重载”按钮、草稿保存/重置功能正常，VAD 与原有参数分类（Hot/Model/Ops）展示不受影响。

---

## 6. 风险与兼容性说明

- **数据库已有数据**：迁移仅按快照 upsert/软删已知废弃键，不删除用户手工目录条目；软删保留引用完整性。
- **旧配置/旧模型卡后端名**：通过别名归一兼容 `openai_compatible`/`voxcpm2` 等历史值，避免已有部署与模型卡失效。
- **密钥安全**：`config-params` 复用 `console:model:query` 权限与现有 `/models` 的明文返回口径；接口不记录日志，前端仅写入 `modelPatch` 草稿，后端读取面继续打码。
- **接口失败降级**：`config-params` 不可用时前端仍走原有补丁生成逻辑，不阻断部署页参数编辑。
- **不破坏现有能力**：不修改热更新、模型重载、重启、VAD、音色预计算、Pipeline 编辑器逻辑；目录分类仍遵循 `categoryOf` 与 `cfg_param_scope` 规则。
