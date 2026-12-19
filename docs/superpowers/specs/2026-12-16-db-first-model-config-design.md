# DB 优先的模型 / Provider / Backend 运行时配置设计

- 日期：2026-12-16
- 状态：待用户批准
- 关联代码：
  - `console/backend/app/models/mdl_registry.py`、`app/repositories/mdl_registry_repository.py`、`app/routers/mdl_models.py`
  - `src/speech_to_speech/agent/client.py`、`src/speech_to_speech/agent/config_sync.py`
  - `src/speech_to_speech/config.py`、`src/speech_to_speech/configured_runtime.py`、`src/speech_to_speech/backend_registry.py`

## 1. 意图与动机

用户要求：ASR / LLM / TTS 的**模型、provider、backend** 配置都以 `mdl_provider` / `mdl_backend` / `mdl_card` 三张表为**最优先级**来源，`prod.env` / `prod.yaml` 退为兜底。

现状是反的：这三张表是 pipeline→console 的**快照台账**（`pipeline/spec/model_cards.py:3-5` 明写 "pipeline registry stays the single source of truth"），pipeline 启动完全不读 DB。console 现有的"库优先/env 兜底"（`app/config/_store.py`）只作用于 console 自己的 `param_config`，再渲染成 prod.yaml 由 agent 拉走。改完 DB 里的模型/后端不会改变 pipeline 实际跑什么。

本次改造把数据方向反过来（console DB → pipeline 运行时），同时保留现有台账同步能力不被冲掉。

## 2. 目标 / 非目标 / 反目标

**目标**

- 新增一条生效配置链路：console DB → HTTP 接口 → agent 独立覆盖文件 → pipeline 配置解析层合并 → handler 实例化。
- DB 缺失 / 拉取失败 / 未标记生效时，干净回退到 `prod.yaml` + `prod.env`。
- console 模型卡片页能控制"哪个模型对哪个 stage 生效"，并保留台账语义。
- 不破坏现有 pipeline→console 的快照同步（`refresh_model_cards` / `/ops/agent/model-cards`）。

**非目标**

- 不改 `backend_registry.py` 的 `BackendSpec` / `create_handler`，只要上游产出合法 `BackendSelection`。
- 不实现"不重启热切 backend"——`module_arguments.py:33` 明确切 backend 必须重启；本次变更经 `start` 语义触发重启或 `model_reload`。
- 不改 VAD（不在 `model_reload` 白名单，见 `agent/commands.py:19-20`）。
- 不把 provider 的加密 apikey 明文写进任何 YAML 或覆盖文件。
- 不做"DB 生效选择反向写回 Python 注册表"。

**反目标**

- 下一次 agent 同步把 DB 里用户选的生效配置冲掉。
- DB 暂时不可用时 pipeline 拿着陈旧覆盖文件"假生效"。
- DB 中非法 backend/model 组合绕过 `validate_config` 直接启动。

## 3. 现状事实（已核实）

- `MdlProvider`（`mdl_registry.py:14-32`）：`provider_id` 唯一、`type`、`apikey`（EncryptedString）、`baseurl`、`timeout_sec`、`source`。
- `MdlBackend`（`:35-53`）：`backend_name` 唯一、`kind`、`config_prefix`、`vram_mb`、`capabilities`/`param_schema`（JSON）、`source`、`status`、`required_extra`。
- `MdlCard`（`:56-95`）：`model_id` 唯一、`kind`/`kinds`、`provider_id` FK→provider、`backend_name` FK→backend、`repo_id`、`default_load_params`、`status`、`managed_status`、`source`、`synced_at`。
- `repo.upsert_card`（`mdl_registry_repository.py:117-118`）会把不带点的 backend 名补成 `kind.backend`；`repo.update_card_metadata` 白名单里 `backend_name` 是只读（pipeline/agent 上报字段）。
- `config.py`：`load_config`（`:137-156`）只读 YAML；`_value`（`:209-252`）只对标量展开 `{env: NAME}`，缺 env 即报错；`validate_config`（`:454-543`）要求 `blocks.*.backend` 必须是注册表字面量；`resolve_config`（`:545-649`）从 `blocks` 取 backend、从 `models.*` 取权重覆盖（`_apply_model_overrides` `:433-451`）；`sources[path]` 记录 `environment|file|default`（`:326-333`）。
- `configured_runtime.py:_adapt`（`:60-113`）从 `ResolvedConfig` 构造 `ModuleArguments`，逐 stage 用注册表 spec 重建 `BackendSelection`。
- `agent/config_sync.py:sync_config`（`:242-300`）：`client.pull_config` → `apply_text_atomically(target_yaml, yaml_text)` → 按 `effects` 分流（start 重启 / hot 会话更新）→ report/ack。`SESSION_HOT_FIELDS`（`:30-49`）不含模型路径、backend。
- `agent/commands.py:19-20`：`RELOAD_MODULES = ("asr", "llm", "tts")`；`stage_rebuild.py:65-66,104-105` 重建时从 `StageContextStore.selections(stage)` 取内存里的 selection，不重新读 DB/YAML。
- DB 现状：38 张卡片，每个 kind 多张 `available/enabled`，只有 3 张 `status=active` + `managed_status=managed`（`nemotron-3.5-bolt-e4b`、`qwen3-tts-model`、`smart-turn-v3.2-cpu.onnx`），且这 3 张是 agent 上报的，不是用户可控开关。

## 4. 已拍板的决策

1. **方案 A**：console 新增 `GET /api/v1/models/effective-config`；agent 拉到独立覆盖文件（不污染 prod.yaml）；`config.py` 在 `validate_config` 之前合并覆盖层、`sources` 增加 `db`；DB 拉不到就回退 prod.yaml。`backend_registry.py` 不改。
2. **生效判定（本次设计者的决定，用户可改）**：给 `mdl_card` 加 `is_active: bool`，默认 `false`；每个 `kind ∈ {stt, llm, tts}` 最多一行 `is_active=true`。由 console 独占、`upsert_card` 不覆盖（与 `managed_status` 同策略）。接口只采用 `is_active=true` 且 `status` 可用、`managed_status != disabled` 的卡片。
   - 理由：现有 `status=active`/`managed` 是 agent 上报的快照，不能当控制开关；另建"每 kind 一行"的生效表会多一张表的同步/迁移负担。
3. **provider 凭据不出库**：覆盖层只带 `provider_id` / `type` / `baseurl` / `timeout_sec` 等非敏感字段；`apikey` 继续从 prod.env 的 env 变量读（env 仍是密钥的唯一真源）。若将来要 DB 优先密钥，另走密钥专链，不在本次范围。
4. **回退边界**：agent 拉取失败 → 删除独立覆盖文件 → pipeline 只用 prod.yaml；DB 某 stage 无生效卡片 → 该 stage 不覆盖；DB 里 backend 不在注册表或 kind 不匹配 → `validate_config` 失败、不启动（fail-closed）。

## 5. 方案对比（为何选 A）

- **A（选定）**：新增生效配置接口 + agent 独立覆盖文件 + pipeline 配置层合并。改动集中在三处，DB 抖动可干净回退，保留现有同步方向。代价是链路比 B 长。
- **B**：console 渲染 prod.yaml 时把 DB 选择写进去，agent 照常拉+重启。改动最小，但 DB 抖动时下一次重启会拿陈旧 YAML "假生效"，且 apikey 会落进 YAML。
- **C**：pipeline 直连 console DB。路径最短，但破坏进程边界（pipeline 与 console 是独立进程，`config/_store.py` 已有循环导入的坑），部署耦合高，不选。

## 6. 详细设计

### 6.1 数据库变更（alembic 新版本）

- `mdl_card` 增加 `is_active Boolean NOT NULL DEFAULT false`。
- 部分唯一索引：`UNIQUE (kind) WHERE is_active = true`（PostgreSQL）；SQLite 用等价的部分索引或应用层校验兜底。
- 回填策略：**不自动把任何现有卡片设为 active**——保持空，全部走 prod.yaml 兜底，由用户在 console 页面显式指定后才生效。理由：现有 `status=active` 行是 agent 快照，自动提升会静默改变生产行为。

### 6.2 console 接口

- 新增 `GET /api/v1/models/effective-config`，权限 `console:model:query`。
- 响应结构：
  ```json
  {
    "stt": {"backend": "stt.qwen3-asr", "model_id": "qwen3-asr-1.7b-hf", "provider": "self", "params": {...}},
    "llm": {"backend": "llm.chat-completions", "model_id": "nemotron-3.5-bolt-e4b", "provider": "self", "params": {...}},
    "tts": {"backend": "tts.qwen3", "model_id": "qwen3-tts-model", "provider": "self", "params": {...}}
  }
  ```
  未配置生效卡片的 stage 返回 `null`。
- `params` 来源：`MdlCard.default_load_params` 与 `MdlBackend.param_schema` 的交集（只保留 backend dataclass 认识且能安全下发的字段），具体白名单由实现者按 backend registry 收敛。
- provider 的 `apikey` **不出现**在响应里。
- 复用 `repo.card_json` / `repo.backend_json` 的序列化口径，避免新造字段语义。

### 6.3 agent 拉取与独立覆盖文件

- `agent/client.py` 增加 `pull_effective_config()`（HTTP GET 上述接口，带 ETag）。
- `agent/config_sync.py:sync_config` 增加步骤：
  1. 拉取成功 → 原子写入独立文件（建议 `settings.effective_config_path`，默认与 `target_yaml` 同目录的 `effective-config.yaml`）。
  2. 拉取失败 / 404 / 无生效项 → **删除覆盖文件**（干净回退 prod.yaml）。
  3. 按 `declared_effects` 分流：backend/model/provider 变更一律视为 `start`（重启），或经 `model_reload` 命令仅重建 asr/llm/tts；不复用 `hot` 会话路径。
- 覆盖文件是**派生文件**，不写回 `target_yaml`，避免污染用户配置与 ETag 语义。

### 6.4 pipeline 配置层合并

- `config.py` 增加 `load_effective_config(path)`：读取独立 YAML，结构对应 `{"stt": {...}, "llm": {...}, "tts": {...}}`。
- 在 `load_config` 返回后、`validate_config` 之前合并：
  - 对每个 stage，把 `is_active` 卡片的 `backend` 写入 `blocks.<stage>.backend`；
  - 把 `params` 写入 `blocks.<stage>.settings.*`；
  - `sources` 新增 `db` 枚举，记录哪些字段被 DB 覆盖（便于 introspection 与排障）。
- 合并后照常走 `validate_config` → `resolve_config`：backend 字面量校验、capability 组合校验、`ModelRegistry.validate` 一个都不跳过（fail-closed）。
- `configured_runtime.py:_adapt` 不需改：它读的是合并后的 `ResolvedConfig`。

### 6.5 console 前端（生效开关）

- `CardTab.vue` 每行增加"设为生效 / 取消生效"操作，调用 `PUT /api/v1/models/{model_id}/activate`。
- 前端 store 增加 `setActive(modelId, active)`；切换时后端保证同 kind 其他行 `is_active=false`。
- 新增/编辑卡片表单不直接暴露 `is_active`（由专门的生效开关控制，避免与台账同步混淆）。

### 6.6 测试策略

- console：接口单测（生效选择、空 stage、provider 脱敏、权限、同步不覆盖 is_active）、仓储单测（部分唯一索引、upsert 不覆盖）。
- agent：`sync_config` 拉取成功/失败/无生效项三条路径，覆盖文件原子写与删除。
- pipeline：`config.py` 合并层单测（DB 覆盖优先级、sources=db、fail-closed 校验、回退 prod.yaml）。
- 端到端冒烟：DB 设某 stage 生效 → agent 拉取 → pipeline 重启 → handler 实际使用 DB 选择的 backend/model。

## 7. 留给实现者（无需再问用户）

- 部分唯一索引在 SQLite 与 PostgreSQL 的具体 DDL 写法与迁移兼容。
- `params` 白名单的具体字段清单（按 backend registry 的 `config_type` 收敛）。
- 覆盖文件默认路径与命令行参数名。
- 重启 vs `model_reload` 的选择：默认走 `start` 重启，`model_reload` 作为后续优化。
