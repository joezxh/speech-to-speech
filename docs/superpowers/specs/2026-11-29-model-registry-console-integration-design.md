# 模型卡片注册管理与 console 集成设计（Model Registry & Console Integration）

- 日期：2026-11-29
- 状态：待批准
- 前置决策（用户已拍板）：
  - Q1=**A**：模型注册元数据以 pipeline 为真源，console 存快照 + 管理字段，提供同步 API（零漂移）。
  - Q2=**A**：参数 schema 为单一事实源，模板校验/热更白名单/部署校验/前端 choices 统一从 schema 快照派生，淘汰三处硬编码真源。
  - Q3=**A**：前台设置分类处理——会话级参数归 `/settings` + 会话热更；设备/传输等浏览器本地偏好保留 localStorage 并标注；`SessionsView` 旧 patch 组装逻辑废弃、统一到 `hotParams.ts`。
  - Q4=**A**（builder check 后补充）：对话页删掉 voice/instructions 后，新会话建立前先 `GET /api/v1/settings/front` 拉落库值 + 别名消歧构造初始 instructions/voice；不新增权限面（console 登录用户已有 `console:settings:query`）。
  - Q5=**A**（builder check 后补充）：快照全局一份（console 视角单一真源，存 pipeline 版本元数据）；个别机器与快照漂移只告警不阻断；多机多版本 schema 留待后续。
- 修订 R1（2026-11-29 用户追加）：
  - R1-1：从现有数据整理**三类初始化种子数据**——模型卡片、handler 参数（参数 schema）、配置模板——作为 console 系统初始化数据来源（首启播种，同步仍为刷新真源，Q1 决策不变）。
  - R1-2：将前台「设置」页与会话热更新（原 `/console/session-update`）**整合为一个统一模块页面**，必须覆盖原设置页全部设置项与会话热更新全部操作能力，交互逻辑一致，不丢失现有能力（取代 Q3 中「SessionsView 路由保留」的表述）。
- 修订 R2（2026-11-29 用户追加：通信拓扑）：
  - R2-1：**console 与 s2s pipeline 的全部服务通信（信息采集与配置下放）一律经 s2s pipeline 的 Agent 中转**；console 不直连 pipeline 数据面。
  - R2-2：**console 服务仅一份（单实例）；s2s pipeline 为多实例**；通信目标一律来自注册信息（agent 注册的机器档案 / `param_instance` 实例注册表），不使用静态 `pipeline_base_url` 寻址。
- 修订 R3（2026-11-29 用户追加：服务注册与关联）：
  - R3-1：console 数据库补充**服务注册**能力：注册服务与集群机器关联，关联关系经 agent 通信验证（console → agent 命令 → 本机服务 → 回执）。
  - R3-2：**集群注册机器与模型注册卡片关联**，模型启动参数由 agent 自动采集与更新（不经人工登记）；原型页面须展示上述能力。

---

## 1. 意图与动机

speech-to-speech 运行时已有完整的模型卡片体系（`model_registry.py` ModelCard + `backend_registry.py` BackendSpec + `arguments_classes/` 41 个参数 dataclass），但 console 控制台侧**没有任何模型注册表**：模型只是 `param_machine_workload.model` 的一个字符串；参数字段真源分裂在三处（parameter-catalog YAML、`hot_update_service.WHITELIST` 硬编码 4 条、`front_setting_catalog.FIELD_CATALOG` 7 条），必然漂移；对话页 SettingsDialog 与 `/settings` 页对同类会话参数双轨维护。

目标：让「模型卡片/参数信息 → pipeline 服务能力 → console 数据库注册管理 → 机器部署、参数模板、会话热更新」形成一条以 pipeline 导出为唯一事实源、console 落库管理与消费的链路。

## 2. 目标 / 非目标 / 反目标

**目标**
1. pipeline 导出全部 ModelCard 元数据与参数 JSON Schema（新内部端点）。
2. console 新增模型注册表（后端快照 + 管理字段）、同步 API、管理 UI。
3. **三类初始化种子数据**（模型卡片 / handler 参数 schema / 配置模板）随 console 发布，首启自动播种，保证零同步即有完整初始数据。
4. 模板字段校验、热更白名单校验、机器部署校验统一从 schema（种子或同步快照）派生（均缺失时优雅回退）。
5. 对话页 SettingsDialog 分类清理；`session-patch.ts` 废弃，patch 组装统一到 `utils/hotParams.ts`。
6. **设置与会话热更新整合为统一模块页面**：覆盖原 `/settings` 全部设置项与原 SessionsView 全部热更操作（scope/target/createResponse/interruptResponse/language/extensions），交互逻辑一致，能力不丢失。

**非目标**
- 不改 speech_to_speech 运行时加载链路（ModelCard 只作元信息导出，不新增运行时行为）。
- 不改 OpenAI Realtime 协议、`RuntimeConfig.apply_update` 热更机制本身。
- 不做模型权重下载/分发管理、不做版本升级编排。
- 不在本轮实现 pipeline 参数 schema 的**运行时**强校验（只在 console 侧校验下发的配置）。

**反目标（做了即失败）**
- console 手工登记模型导致与 `builtin.py` 漂移。
- 三处字段真源在重构后仍各自独立维护。
- 前台同一会话参数在 SettingsDialog 与 `/settings` 两处可改。

## 3. 约束

- console 技术栈：FastAPI + SQLAlchemy 2.0 + Alembic + Pydantic v2（camelCase schema）、权限码集中登记 `core/permissions.py`、append-only `param_audit` 审计；前端 Vue 3 + Pinia + vue-i18n + ant-design-vue。
- 数据库双方言（sqlite 开发 / PG 生产），列名避开保留字。
- **通信拓扑（R2）**：console → agent 走 machine token Bearer（既有 `/api/v1/agent/*` 鉴权，sha256 反查 `ParamMachine`）；agent → 本机 pipeline 走 `127.0.0.1` 回环 + `S2S_INTERNAL_TOKEN` Bearer。console 与 pipeline 之间无直接网络通路。
- 已批准的 2026-11-28 `/settings` spec 决策必须保持：全局一套 `param_front_setting`、主按钮=落库+下发串联、别名消歧专用字段优先（`qwen3_tts_speaker` 赢 `voice`、`init_chat_prompt` 赢 `instructions`）、operator 隐藏「保存为模板」。
- 迁移 head 当前为 `0025_pipeline_turn_event`，新迁移从其续链。

## 4. 现状与影响面

### 4.1 pipeline 侧现状（speech-to-speech-src/src/speech_to_speech/）

| 事实 | 位置 |
|---|---|
| ModelCard 类（frozen dataclass）：id/name/kind/version/provider/weight_format/backend_name 必填，repo_id/default_load_params/min_vram_gb/license/status/notes 可选 | `model_registry.py:34-47` |
| 17 张内置卡（STT 5 / TTS 7 / LLM 5） | `models/builtin.py` |
| 后端内联卡 + `bind_model_cards()` 统一注册 + 重复 id/未知参数校验 | `backend_registry.py:129-130`、`model_registry.py:144-153, 97-112` |
| BackendSpec：config_type/create_handler/config_prefix/required_extra/capabilities/models/vram_mb | `backend_registry.py:118-133` |
| 后端注册表：STT 16 / LLM 5 / TTS 16 / VAD 2 | `backend_registry.py:370, 558, 615, 859` |
| 参数 dataclass（metadata help/choices），`HfArgumentParser` 隐式生成 schema | `arguments_classes/*.py`、`s2s_pipeline.py:277` |
| YAML 配置下 default_load_params 白名单+类型校验 | `config.py:414-448`、`model_registry.py:83-95`（load_param_types） |
| 既有目录导出 `build_catalog()`（node_types/backend/vram），挂 `GET /internal/catalog` | `pipeline/spec/introspection.py:138-180` |
| 热更运行时：`RuntimeConfig.apply_update` 只合并客户端显式字段 | `api/openai_realtime/runtime_config.py:57-91` |

### 4.2 pipeline 组合 → 对外服务形态（注册管理需登记的能力标签）

主干固定 `vad → stt → llm → tts`（`pipeline/spec/introspection.py:187`），`num_pipelines` 决定并发。服务形态由活跃后端组合决定：

| 服务 | 端点 | 依赖 |
|---|---|---|
| WS 实时语音 | `WS /v1/realtime` | vad+stt+llm+tts 全链 |
| 能力声明 | `GET /v1/realtime/capabilities` | 活跃后端 |
| ASR 转写 | `POST /v1/audio/transcriptions` | stt |
| TTS 合成 | `POST /v1/audio/speech`（wav） | tts |
| 语音情感 | `POST /v1/audio/emotion`、`GET /v1/audio/emotion/health` | SER 组件 |
| 声纹嵌入 | `POST /v1/audio/embeddings`、capability 端点 | speaker encoder |
| LLM 代理 | `/v1/chat/completions`、`/v1/responses` | llm |
| 运维 | `GET /v1/pool`、`/v1/usage`、`/internal/{catalog,graph,validate}` | — |

卡片登记时按 `kind` + backend `capabilities` 生成服务标签（stt→asr/转写、tts→speech、llm→chat/responses；SER/embeddings 属组件能力，非 ModelCard，另行在 backend capabilities 中标注）。

### 4.3 console 后端现状（console/backend/）

| 事实 | 位置 |
|---|---|
| **无模型注册表**；模型仅 `param_machine_workload.model` 字符串 | `models/machine.py:77` |
| `param_config` 是 console 自配置白名单 KV，非业务参数表 | `models/param_config.py` |
| `param_template`（fields_json[{key,value,patch,source,hot}]），字段 key 校验走 parameter-catalog（缺失降级只存不校验） | `models/template.py:22`、`services/template_service.py:44-71` |
| 热更白名单硬编码 4 条：instructions/extensions/audio.input.turn_detection/audio.input.transcription.language | `services/hot_update_service.py:29-44` |
| `front_setting_catalog.FIELD_CATALOG` 7 条（含 patch/catalogKey 别名映射） | `services/front_setting_catalog.py` |
| 机器配置下发 D1–D6：期望/草稿/deploy/drift/ack | `routers/machines.py:124-224`、`models/machine_config.py` |
| 内部鉴权 `S2S_INTERNAL_TOKEN` Bearer | `services/hot_update_service.py:155-207`、`config/_console.py:17` |
| 迁移 head `0025_pipeline_turn_event` | `alembic/versions/0025_pipeline_turn_event.py` |

### 4.4 console 前端现状（console/frontend/）

| 事实 | 位置 |
|---|---|
| `/settings` 页已按已批 spec 落地（后端下发目录、落库+下发串联） | `views/SettingsView.vue`、`stores/settings.ts`、`api/settings.ts` |
| 对话页 SettingsDialog 双轨：voice/instructions 等会话参数与 /settings 重复；audioInputId/audioOutputId/noiseGateDb/playbackBufferMs/transport/localVad/tools 为纯浏览器本地偏好（localStorage `SETTINGS_KEY`） | `views/VoiceView.vue:16,72-80`、`features/voice/types.ts:108-118`、`stores/voice.ts:54-64,244-259` |
| patch 组装逻辑两份并存：`utils/hotParams.ts`（新）与 `utils/session-patch.ts`（SessionsView 旧用） | `utils/hotParams.ts`、`utils/session-patch.ts`、`views/SessionsView.vue:10` |
| 模板页字段目录真源在后端 settings/front | `views/TemplatesView.vue` |
| 机器页/部署页 | `views/InstancesView.vue`、`views/DeployView.vue` |

## 5. 方案（已选定：真源 pipeline + schema 单一真源 + 分类清理）

### 5.1 pipeline 侧：元数据导出（只读，零运行时改动）

1. 新增 `pipeline/spec/model_cards.py`：`build_model_cards()` 汇总
   - 全部已注册卡片（builtin + 后端内联，经 `bind_model_cards()` 后的 registry），全字段；
   - 全部 BackendSpec（name/kind/config_prefix/vram_mb/capabilities/required_extra）；
   - 每个后端的参数 JSON Schema：从 `spec.config_type` dataclass 反射生成（field 名→{type, default, help, choices, aliases, prefix 完整路径}），复用 `model_registry.load_param_types` 与 dataclass metadata；不做新校验逻辑，仅导出。
2. 新内部端点 `GET /internal/model-cards`（与 `/internal/catalog` 同层、同内部鉴权风格——复用 `websocket_router.py` 已有的 `_require_internal_token`），返回：
   ```json
   { "generatedAt": "...", "pipelineVersion": "...", "cards": [...], "backends": [{...,"paramSchema": {...}}] }
   ```
3. **schema 键命名**：参数 schema 的键统一为 `<config_prefix>.<raw_field>`（如 `stt.qwen3_asr_language`、`tts.qwen3_tts_streaming_chunk_size`），与模板/机器 draft 键、`front_setting_catalog.catalogKey` 的现有命名空间一致。dataclass metadata 实际只有 `help`，choices 来自 Literal 注解；**不导出 aliases**（数据模型中不存在）。
4. 兼容：`/internal/catalog` 不动；`build_catalog` 不改语义。

### 5.2 console 后端：模型注册管理

**新表（迁移 `0026_model_registry`，命名风格 `0026_model_registry.py`）**

- `model_backend`（后端快照，参数 schema 的载体）
  - `backend_name`(唯一)、`kind`(stt/llm/tts/vad)、`config_prefix`、`vram_mb`、`capabilities`(JSON)、`required_extra`、`param_schema`(JSON)、`synced_at`
- `model_card`（卡片快照 + 管理字段）
  - `model_id`(唯一)、`name`、`kind`、`version`、`provider`、`repo_id`、`backend_name`(软关联 model_backend)、`weight_format`、`default_load_params`(JSON)、`min_vram_gb`、`license`、`status`(available/planned/deprecated，pipeline 报告值)、`notes`、
  - 管理字段：`managed_status`(枚举：enabled/disabled，默认 enabled——console 侧启用开关，独立于 pipeline 报告的 status)、`managed_notes`、`service_tags`(JSON，由 kind+capabilities 派生)、`synced_at`、`created_at`、`updated_at`
- `model_report`（R2：各机器 agent 的最近上报，机器维度原始快照）
  - `machine_id`(唯一)、`pipeline_version`、`generated_at`(pipeline 导出时间)、`payload_digest`(内容 hash，用于心跳摘要比对)、`reported_at`、`state`(ok/stale/error)

**同步（R2：采集经 Agent 上报，console 不外呼 pipeline）**
- 采集链路：agent 在本机以 `GET http://127.0.0.1:8765/internal/model-cards`（回环 + `S2S_INTERNAL_TOKEN`）采集卡片与参数 schema，经 **`POST /api/v1/agent/model-cards`**（machine token Bearer，风格同 `/agent/config/report`）上报 console。
- 触发方式（双通道）：
  - **心跳摘要**：agent 心跳附带 model-cards 版本摘要（`pipeline_version` + `payload_digest`）；console 比对与最近 `model_report` 不一致 → 下发 `refresh-model-cards` 命令 → agent 全量上报；
  - **手动刷新**：`POST /api/v1/models/sync`（admin）→ console 向**全部在线且托管 pipeline 的机器**广播 `refresh-model-cards` 命令（既有 `param_machine_command` 队列 + `GET /agent/commands` 拉取），agent 执行后上报；console 聚合并返回合并 diff 摘要（新增/移除/变更的模型与参数字段），落 `param_audit`（action=`model.sync`，fields 存模型 id 列表，不存值）。
- 合并语义：`services/model_registry_sync_service.py` 改为 `merge_from_reports(reports)`——console 是唯一实例、pipeline 是多实例，因此**先按机器写 `model_report`**（每台机器一份最近上报），再把多份上报**合并进全局 `model_backend`/`model_card` 快照**（以最新 `generated_at` 报告为准；不同机器上报不一致 → 合并成功但记 drift 警告列表，机器页展示「与控制台快照不一致」）。
- 失败语义：单台 agent 上报失败仅标记该机器 `model_report.state=error/stale`，不清全局快照；种子数据保证首启即有完整初始数据（见下），同步失败不产生空窗；schema 派生消费者在种子与快照均缺失时仍优雅回退旧真源（防御性兜底）。

**初始化种子数据（R1-1：三类，从现有数据整理）**

种子生成与加载双向分工：pipeline 仓生成、console 仓发布、console 首启播种。

| 种子类 | 内容 | 来源（现有数据） | 生成方式 |
|---|---|---|---|
| 模型卡片 | 17 张 builtin 卡 + 后端内联卡全字段 | `models/builtin.py` + `backend_registry.py` | pipeline 仓新增 `scripts/export_console_seeds.py`，复用 §5.1 `build_model_cards()` 导出 |
| handler 参数 | 各后端参数 JSON Schema（`<config_prefix>.<raw_field>` 键） | `arguments_classes/*.py` dataclass 反射 | 同上脚本，同一导出逻辑（与 `/internal/model-cards` 完全同源） |
| 配置模板 | 预置 param_template 初始行（默认 runtime 模板 + restart 模板，fields 由 FIELD_CATALOG 7 字段 + 默认值组装） | `front_setting_catalog.FIELD_CATALOG` + 既有默认值 | console 仓内维护 `app/seed_data/config_templates.json`（人工整理，随 schema 演进更新） |

- 落盘：种子 JSON 提交在 `console/backend/app/seed_data/`（`model_cards.json`、`param_schemas.json`、`config_templates.json`）；pipeline 侧脚本输出直接写到该目录（跨仓一次性生成，之后随代码提交演进）。
- 播种：console `main.py` lifespan 启动时调用 `services/seed_service.py`——**仅当目标表为空**时插入（幂等），种子行打 `source=builtin_seed` 标记（存 `synced_at=null` + 种子版本号），`param_audit` 落 `action=seed.apply`；表非空（已有同步/人工数据）则跳过。
- 与同步的关系：`POST /models/sync` 的 upsert 覆盖快照字段但**保留管理字段**（managed_status/managed_notes）；种子只解决「首次部署/未同步」的空窗，不参与日常刷新（Q1 真源决策不变）。
- 校验：种子加载时跑与 sync 相同的结构校验（重复 id/未知 load param），失败启动不阻断、记审计并告警。

**Router / 权限 / Schema**
- `routers/models.py`，注册进 `core/router_registry.py`：
  - `GET /api/v1/models`（筛选 kind/status/backend/q，分页风格对齐 templates）
  - `GET /api/v1/models/{model_id}`
  - `PUT /api/v1/models/{model_id}`（仅管理字段：managed_status/managed_notes）
  - `GET /api/v1/models/backends/{backend_name}`（含 paramSchema）
  - `POST /api/v1/models/sync`
- 权限码 `core/permissions.py` 新增：`console:model:query`（admin+operator）、`console:model:write`（admin）、`console:model:sync`（admin）。
- Schema 层 camelCase Pydantic（`schemas/model.py`），Update 用 `exclude_unset`。

**schema 派生消费者（Q2 落地）**
- `services/param_schema_service.py`（新）：统一入口 `all_param_keys()` / `resolve_schema(kind)` / `validate_param(kind_prefix_key, value)`，读 `model_backend.param_schema` 快照；快照为空时返回 None（=不可校验）。
- **键解析规则**：消费侧键为 `<kind>.<raw_field>`；校验按该 kind 内所有后端 param_schema 的**并集**——键命中任一后端即通过类型/choices 校验。这与运行时语义一致（pipeline 对不活跃后端的旧选项本就是「兼容解析并忽略」，`s2s_pipeline.py:170-201`）；并集可能放过个别后端不支持的键，属可接受假阴性。
- `template_service`：字段 key 校验改为「param_schema_service 命中 → 按 schema 校验类型/choices；未命中 → 维持 parameter-catalog / HOT_FIELDS 别名兜底」。即 schema 优先、旧目录兜底，不做破坏性切换。
- `hot_update_service`：**声明源统一到 `front_setting_catalog.FIELD_CATALOG`**（`hot` 显式声明），消除与 WHITELIST 的重复定义（现状 FIELD_CATALOG.hot 本就派生自 `hot_whitelisted`，存在循环引用）；**本轮不新增热更路径**——voice/qwen3_tts_speaker 类保持不可热推（需动 pipeline RuntimeConfig，违背非目标），改默认人设/音色走发布流。同 sync 服务对 FIELD_CATALOG 的 `catalogKey` 做 drift 检查（catalogKey 不在 schema 快照中 → sync 响应警告列表）。
- 机器部署校验：**校验对象是下发输入（draft KV，字符串值）**，不是心跳采集的只读镜像 `params_json`。draft 值按 schema 类型做字符串→bool/int/float 转换后校验，转换失败/非法 choices → 新失败码 `invalid_param_value`；`workload.model`（agent 心跳采集、与卡片 id 命名空间不重合）**本轮不做注册闸门**，仅在机器页展示低置信匹配告警（card id/repo_id 模糊匹配）。模型存在性/显存校验作用于 draft 中模型选择类 KV 与模板 meta（沿用 template 已有 platform+min_vram 校验思路）。
- 删除的硬编码：无（本轮全部改为「schema 优先 + 旧真源兜底」，硬编码退役在快照稳定后的下一轮）。

**审计**：模型同步、管理字段变更均落 `param_audit`（沿用 actor/role/action/fields/result 模式）。

### 5.3 console 前端

1. **新页面 ModelsView（`/console/models`）**：
   - 列表：按 kind 分组卡片（id/name/backend/weight_format/min_vram_gb/license/status/managed_status），筛选与搜索对齐 TemplatesView 风格；
   - 详情抽屉：default_load_params、paramSchema 表格（字段/类型/默认值/choices/help）、capabilities、service_tags、同步时间；
   - 操作：同步（admin，展示 diff 摘要）、编辑管理字段（admin）；
   - 配套 `api/models.ts`、`stores/models.ts`、路由、菜单、i18n（zh-CN/en-US）。
2. **既有页面接线**：
   - DeployView / InstancesView：workload 模型下拉改从 `/api/v1/models` 取（kind 过滤 + managed_status=enabled），不再手填；无快照时回退自由输入并提示同步；
   - TemplatesView：新增字段时提供按 schema 的候选 key/choices 提示（校验仍由后端兜底）。
3. **对话页清理（Q3-A 分类处理 + Q4-A 新会话初值）**：
   - SettingsDialog 移除 `voice`、`instructions` 两个会话级字段（与 `/settings` 重复），弹窗内加一行 i18n 迁移提示「语音/人设等会话参数请到 设置 页调整（会话热更新生效）」；
   - **新会话初值来源**：对话页（VoiceView / `s2s-client.ts`）建立会话前先调 `GET /api/v1/settings/front`，用落库值经 `buildSessionPatch` 同款别名消歧（`init_chat_prompt` 赢 `instructions`、`qwen3_tts_speaker` 赢 `voice`）构造 `RealtimeAgent` 的初始 `instructions/voice`；登录用户已有 `console:settings:query` 权限，不新增权限面。落库值缺失/接口失败时回退 pipeline 默认并静默提示；
   - 保留 `audioInputId/audioOutputId/noiseGateDb/playbackBufferMs/transport/localVad/tools` 在 localStorage，UI 上标注「本地偏好（仅本浏览器）」；
   - `features/voice/types.ts` 的 VoiceSettings 同步删字段；相关单测更新。
4. **设置与会话热更新统一页面（R1-2）**：
   - 统一页面即 `/settings`（SettingsView 扩展），分区结构：
     - **设置分区**（既有，交互不变）：字段目录驱动的 7 个前台字段分组、智能面板、机器实时值、音色选择；主按钮保持 2026-11-28 spec 语义 = 落库 `PUT /settings/front` + 下发 `POST /sessions/update`(scope=all) 串联；「保存为模板」「重置」不变；operator 隐藏「保存为模板」不变；
     - **会话热更新分区**（新增，承接 SessionsView 全部能力）：scope 选择（session/pipeline/all）+ target 输入、instructions、createResponse、interruptResponse、language、extensions——独立「推送」按钮直接 `POST /api/v1/sessions/update`（不经落库），与原 SessionsView 交互一致；与设置分区的联动提示保留（改默认人设需发布+重启的 HINT 文案）；
   - patch 组装全部走 `utils/hotParams.ts`（含别名消歧）；设置分区主按钮与热更分区推送各自组装各自 patch，互不污染；
   - 下线：删除 `views/SessionsView.vue` 与 `utils/session-patch.ts`；路由 `/console/session-update` **重定向**到 `/settings`（带查询参数不丢失），导航菜单项移除；
   - 能力覆盖清单（验收基准，实现后逐项核对）：scope 三选、target 定向、instructions 编辑推送、createResponse/interruptResponse 开关、language、extensions、设置 7 字段落库+下发、重置、保存为模板、机器实时值、音色选择——**一项不缺**。

### 5.4 通信拓扑（R2：全部经 Agent，注册地址寻址）

**拓扑原则**：console 单实例部署；pipeline 多实例（每台机器一个 pipeline 进程 + 一个 s2s agent）；console 与 pipeline 之间**零直连**——采集（pipeline → console）与下放（console → pipeline）都由 agent 中转。所有通信目标来自注册信息：机器来自 `param_machine`（agent 注册），pipeline 实例来自 `param_instance` 注册表（instance_id ↔ machine_id 绑定，心跳按 public_addr 反查绑定）。

**下放链路（配置下发）**——`hot_update_service._forward` 改造（现状为 console 直连 `{pipeline_base_url}/internal/sessions/update`，废弃该直连）：

```
POST /api/v1/sessions/update  (console API)
  → hot_update_service：白名单校验/别名消歧（不变）
  → 目标解析：
      scope=all        → 全部 state=ok 且有 pipeline workload 的注册机器
      scope=pipeline/session + target → param_instance 注册表解析 instance → machine_id
  → 逐台投递命令 param_machine_command（type=sessions_update，payload=patch+scope+target）
  → agent GET /agent/commands 拉取 → 本机 POST http://127.0.0.1:8765/internal/sessions/update（回环+S2S_INTERNAL_TOKEN）
  → agent POST /agent/commands/report 回执（ok/failed/error + 耗时）
  → console 聚合回执：全部成功=200；部分失败=207 语义（data.perMachine 明细）；全部不可达=502 agent_unreachable
```

- 未注册/离线目标 → 失败码 `instance_not_registered` / `agent_unreachable`（沿用 ApiError 模式）；命令保留在队列中按既有重试语义执行。
- 时效性：命令队列是拉取模式，热更延迟受 agent 心跳/轮询间隔影响——`sessions_update` 命令投递后 console 等待回执（超时上限沿用现有 `_forward` 的 401/503 处理语义，默认 10s），超时的机器按部分失败计入 `perMachine` 明细。
- 审计：action 仍为 `session.update`，fields 存路径名；detail 追加目标机器数与回执摘要。

**采集链路（信息采集）**：见 §5.2 同步小节（agent 本机采集 → `POST /agent/model-cards` 上报 → console 合并）。机器部署配置下发（D1–D6：期望/草稿/deploy/drift/ack）**本就走 agent 拉取链路，不变**。

**兼容说明**：开发单机形态下 agent 与 pipeline 同机运行（agent 注册本机），拓扑同样成立；不再提供 console 直连 pipeline 的配置面（`pipeline_base_url` 数据面用途退役）。

### 5.5 快照范围与一致性保障（Q5-A：全局一份，R2 修订为「各 agent 上报的合并视图」）

**快照范围**：`model_backend`/`model_card` 是**全局一份**快照（console 视角单一真源，消费侧接口不变），由各机器 agent 的上报**合并**而成（§5.2 合并语义）；快照元数据记录 `pipelineVersion`/`generatedAt`/`synced_at`。机器维度的原始上报存 `model_report`（每台一份），部署环境多机异构（不同镜像/版本/后端组合）时，个别机器与全局快照的漂移**只告警不阻断**（机器页展示「与控制台快照不一致」提示）；按集群维度的多版本快照留待后续另案。

| 参数 | 旧真源（保留兜底） | 新真源（优先） |
|---|---|---|
| 加载参数定义 | parameter-catalog YAML | `model_backend.param_schema` 快照 |
| 热更字段映射 | FIELD_CATALOG / HOT_FIELDS | FIELD_CATALOG 作为显式声明源（本轮不新增热更路径） |
| 模型存在性/显存 | workload.model 自由字符串 / 模板 min_vram | draft KV 层 schema 校验 + `model_card` managed_status |

### 5.6 服务注册与机器-模型关联（R3）

**新增表（`0027_service_registry`，与 0026 同风格）**
- `service_registry`：`service_id`(唯一)、`machine_id`(soft→`param_machine`)、`kind`(pipeline/llm/embed/jepa/video)、`engine`、`port`、`endpoint`、`state`、`reg_info`、`model_card_id`(soft→`model_card`，可空)；展示与机器档案、模型注册页双向关联。
- `model_deployment`：`machine_id` + `model_card_id` + `service_id`、`startup_params`(JSON，agent 采集的启动参数)、`collected_at`、`agent_state`(online/degraded/draining/offline/unregistered)、`verified_at`；唯一键三者组合。

**Agent 自动采集与验证**
- 启动参数采集：agent 心跳时从本机 pipeline 采集生效启动参数（`<kind>.<field>` 键，来自 §5.2 参数 schema），经 `POST /api/v1/agent/model-deployments` 上报 upsert `model_deployment`（覆盖 startup_params + collected_at，不阻塞部署）；console 亦可通过 `refresh-model-deployments` 命令触发全量采集。
- 关联验证：服务注册页/机器服务展开行/模型详情的「Agent 验证」按钮 → 投递 `verify_service` / `verify_model` 命令类型，agent 探测本机服务可达性并回执 → 更新 `verified_at`/`agent_state`；失败标记不删除关联。
- 界面能力（原型已实现，真实前端按同形态接线）：
  - **服务注册页** `/console/services`：注册服务列表（service/kind/机器/agent 状态/关联模型/参数数/验证状态），支持类型筛选、单条验证、全部验证、从 Agent 采集；
  - **机器管理页**：服务展开行增加「关联模型」「Agent」两列 + 单服务验证按钮（机器 ↔ 服务 ↔ 模型 三者关联可见）；
  - **模型注册页**：卡片列表增加「部署机器」列、表头「从 Agent 采集」按钮；详情弹窗展示每台关联机器的 agent 状态、采集时间与启动参数表，并提供单条验证。
  - **关联入口（2026-11-29 增补，条款正文见 Pipeline 编辑器权威设计 §5.6）**：`service_registry` / `model_deployment` 不再只服务注册页——
    机器管理列表（实例链接 + 「会话 pipeline」）、Pipeline 编辑器检视器「关联」分区、部署参数页「服务」「模型」Tab 的关联列统一经
    `assocOf(machine_id, pipeline_name)` 读取这两张表与 pipeline 文档投影的关联结果；**页面不得直接 join 这两张表**。
    `service_registry.service_id` 即 `assocOf.service`，`model_deployment` 按 `(machine_id, service_id)` 过滤后供 `modelsOf(node_id)` 与「模型」Tab 共用。

## 6. API 变更清单

| 变更 | 接口 | 说明 |
|---|---|---|
| 新增（pipeline 内部） | `GET /internal/model-cards` | 卡片+后端+参数 schema 导出（agent 在本机采集用） |
| 新增（agent 面） | `POST /api/v1/agent/model-cards` | agent 上报本机 pipeline 的卡片/schema 快照（machine token，风格同 /agent/config/report） |
| 新增（R3） | `POST /api/v1/agent/model-deployments`、命令 `refresh-model-deployments`/`verify_service`/`verify_model` | agent 自动采集启动参数 / 关联通信验证 |
| 新增（命令） | `refresh-model-cards` / `sessions_update` 命令类型 | 经既有 `param_machine_command` 队列下发，agent 执行后经 commands/report 回执 |
| 新增 | `GET /api/v1/models`、`GET /api/v1/models/{model_id}`、`GET /api/v1/models/backends/{backend_name}` | 查询 |
| 新增 | `PUT /api/v1/models/{model_id}` | 仅管理字段 |
| 语义变更 | `POST /api/v1/models/sync` | 广播 refresh-model-cards 命令给在线 agent 并聚合上报，返回合并 diff 摘要（不再由 console 直连 pipeline 拉取） |
| 行为变更 | `POST /api/v1/sessions/update` | 外部契约不变；转发链路改为命令队列 + agent 中转（部分失败 207 语义，`data.perMachine` 明细） |
| 行为变更 | 模板创建/更新校验 | schema（种子或快照）优先、旧目录兜底（对外契约不变） |
| 行为变更 | 机器 deploy/draft 校验 | draft KV 按 schema 类型/choices 校验（新失败码 `invalid_param_value`，需前端提示）；workload.model 仅告警不阻断 |
| 无新接口 | 种子播种 | lifespan 启动时表空插入，无新端点；`param_audit` 落 `seed.apply` |
| 废弃 | `hot_update_service` 直连 `{pipeline_base_url}/internal/sessions/update` | R2：console 与 pipeline 零直连，统一走 agent 命令队列 |
| 废弃（前端） | `views/SessionsView.vue`、`utils/session-patch.ts`、路由 `/console/session-update` | 删除；路由重定向到 `/settings`（统一页面承接全部能力） |

## 7. 迁移与回滚

- 迁移 `0026_model_registry`：建三张新表（`model_backend`/`model_card`/`model_report`）；迁移 `0027_service_registry`：建 `service_registry`/`model_deployment` 两表；种子播种在应用层（lifespan）完成而非迁移内，downgrade 直接 drop 表。
- 回滚策略：代码层所有 schema 派生消费者在种子与快照均缺失时回退旧真源；回滚迁移删表后行为回到现状。统一页面回滚 = 恢复 SessionsView（git revert 即可，`/console/session-update` 重定向一并还原）。
- 历史数据兼容：存量 `workload.model` 字符串不迁移；存量 `param_template` 行不受种子影响（种子只在表空时插入）；首次同步后若与快照不匹配，机器页展示「模型未注册」告警但不阻断存量运行。
- 种子演进：pipeline 参数/卡片变更时重新跑 `scripts/export_console_seeds.py` 更新 JSON 并提交；已播种环境靠 sync 刷新，种子不重复写入。

## 8. 测试清单

**pipeline 侧（pytest）**
- schema 生成：抽样 3+ 个后端 dataclass → JSON Schema（类型/默认值/choices/help/`<config_prefix>.<raw_field>` 键名）正确；`qwen3_tts` 等含 Literal 的 choices 正确。
- `/internal/model-cards`：返回 17 张 builtin 卡 + 后端内联卡；无重复 id；schema 键与 `default_load_params` 白名单一致。

**console 后端（pytest）**
- 迁移 up/down（sqlite 内存 + 测试库）。
- 种子播种：表空时三类种子全部插入（幂等，二次启动不重复）；表非空跳过；种子结构校验失败不阻断启动；audit `seed.apply`；种子数据与 `/internal/model-cards` 导出同源（同脚本断言）。
- sync/上报合并：mock agent 上报（多机器、多版本）→ `model_report` 每台一份、合并进全局快照幂等、diff 摘要正确、冲突机器记 drift 警告、单台上报失败不清全局快照、**管理字段不被覆盖**、审计落库；心跳摘要不一致 → 下发 refresh-model-cards 命令。
- models router：CRUD/权限（operator 只读）/camelCase envelope。
- template_service：schema（种子加载后）命中时按 schema 校验（坏类型/非法 choices 拒绝）；种子与快照均缺失回退 parameter-catalog。
- hot_update_service：白名单声明源统一到 FIELD_CATALOG，路径集合与现状等价（回归断言：现有 4 条路径 + hot 声明行为不变）；catalogKey drift 警告；**转发链路**：mock 命令队列与 agent 回执 → scope=all 广播目标解析正确、target 经 param_instance 解析、部分失败 207 perMachine 明细、全不可达 502 agent_unreachable、instance 未注册 400 instance_not_registered。
- 机器部署校验：draft KV 字符串→类型转换与 choices 校验（含 `invalid_param_value` 失败码）；键按 kind 并集解析（合法键不误拒）；无快照放行（兼容）。
- 对话页初值：mock `/settings/front` → 初始 instructions/voice 取落库值+别名消歧；接口失败回退默认。
- R3 关联：agent 上报 model-deployments → upsert 幂等、启动参数覆盖、离线机器不删除关联；verify_service/verify_model 命令回执更新 verified_at/agent_state；服务注册 CRUD 与机器/模型双向查询。

**console 前端（vitest）**
- models store/api；TemplatesView 候选提示；DeployView 模型下拉（有/无快照两态）。
- SettingsDialog：移除字段后表单提交体不含 voice/instructions；迁移提示渲染。
- **统一页面**：设置分区主按钮 = 落库+下发串联（交互与 2026-11-28 spec 等价回归）；热更分区推送按 scope/target 组 patch、不经落库；两分区 patch 互不污染；**能力覆盖清单逐项断言**（scope 三选/target/createResponse/interruptResponse/language/extensions/7 字段/重置/保存为模板/机器实时值/音色）；`/console/session-update` 重定向生效。

**手工验证**
- 全链：起本地 pipeline（8765）→ console 首启（种子可见 17 卡）→ 同步刷新 diff → 建模板引用 schema 字段 → 机器 deploy 校验 → 统一页面：设置保存+下发、热更分区按 session scope 定向推送成功 → 对话页 SettingsDialog 不再含 voice/instructions、新会话初值来自落库设置。

## 9. 风险

| 风险 | 缓解 |
|---|---|
| pipeline 未升级时 console 无快照 | 所有消费者回退旧真源（快照为空即兼容态） |
| 参数 schema 生成与 HfArgumentParser 实际解析不一致 | 抽样断言 + sync 时 diff 警告；本轮不改运行时 |
| FIELD_CATALOG/HOT_FIELDS 与 schema 冲突 | drift 警告在 sync 响应中显式暴露，不静默 |
| 前端删字段影响用户习惯 | SettingsDialog 内迁移提示 + 本地偏好字段全部保留；新会话初值从 `/settings` 落库值获取，功能不回退 |
| 机器存量 workload.model 与卡片命名空间不重合 | 不做闸门，仅低置信告警不阻断 |
| 多机版本异构与全局快照漂移 | 机器级告警不阻断；快照记录 pipelineVersion 供排查；`model_report` 保留每台上报 |
| agent 离线/命令积压导致热更延迟或采集滞后 | 命令队列既有重试语义 + 回执超时按部分失败计入 perMachine；全局快照不清空，种子兜底 |
| agent 上报互相冲突（多版本 pipeline） | 合并以最新 generated_at 为准，冲突记 drift 警告列表并在机器页暴露 |
| 种子 JSON 与 pipeline 实际模型/参数脱节（忘记重新导出） | 种子与 `/internal/model-cards` 同脚本生成；sync 时 diff 警告暴露差异；种子仅首启生效不阻塞日常刷新 |
| 统一页面两分区 patch 互相污染（scope=all 主按钮误带热更分区字段） | 组装函数按分区隔离；vitest 断言两 patch 互不含对方字段 |

## 10. 留给实现者的决定

- schema JSON 的具体字段命名与 JSON Schema 方言（draft-07 子集即可）。
- ModelsView 列表分页/虚拟滚动细节（卡片量小，简单表格即可）。
- sync 响应 diff 的具体结构（前端展示需要的新增/移除/变更三个列表）。
- SettingsDialog 迁移提示的具体文案与样式（走 i18n）。
- 统一页面「会话热更新分区」的折叠/展开交互细节（默认收起，避免干扰设置主流程）。
- 配置模板种子的具体预置条目数量与默认值（以 FIELD_CATALOG 7 字段 + 既有默认值为基准，可增减）。
