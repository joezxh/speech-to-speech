# 【部署参数】模块与后端配置链审计报告（只读，未改任何文件）

## 一、结论速览

- 前端【部署参数】不是一个页面，而是 **DeployView 内的四 Tab + 1200px 参数编辑弹窗 + 独立 Catalog 页**，参数最终都收敛到 `machineConfigApi` 一个 API 模块。
- 实际配置值不是存在一张"部署参数表"里，而是 **`cfg_profile_doc`（基线） + `cfg_machine_draft`（机器覆盖） → 渲染成 `cfg_agent_config_version`（版本快照） → agent 拉取并回报到 `cfg_machine_value`**；另有 `cfg_config`（console 自身）与 `cfg_front_setting`（全局前台热设置）两张旁路表。
- 超参数元数据（名称/类型/choices/effect 等）运行时以 **DB 表 `meta_catalog_entry`(725 条) / `meta_catalog_console_entry`(57 条)** 为准，磁盘的 `parameter-catalog.yaml` 只是种子，缺失时 fail-closed。
- 六张表全部处于活跃链路，但存在 **双草稿机制、语义重叠、旧表遗留、只写列** 四类问题（见第七节），本轮只描述，不给清理方案。

---

## 二、前端功能点与文件清单

### 2.1 相关前端文件

| 文件 | 职责 |
|---|---|
| `frontend/src/views/DeployView.vue` | 部署主页面：机器选择、参数加载、草稿持久化、三类生效、agent 同步、pipeline 拉取 |
| `frontend/src/views/deploy.viewmodel.ts` | 纯函数视图模型：`categoryOf`、`modelConfigPatchFor`、`providerConfigPatchFor`、`reloadPlanForPatch` |
| `frontend/src/components/deploy/DeployParamsModal.vue` | 参数编辑弹窗：阶段树过滤、按元数据渲染控件、导出补丁 JSON、重置、四个动作按钮 |
| `frontend/src/components/deploy/DeployPipelineTab.vue` | 管线流程图：全局(env/runtime/deploy)、引擎(vad/stt/llm/tts)、外围(server/client) 节点，模型下拉 + 打开参数弹窗 |
| `frontend/src/components/deploy/DeployServicesTab.vue` | 服务节点 Tab |
| `frontend/src/components/deploy/DeployModelsTab.vue` | 模型 Tab |
| `frontend/src/components/deploy/DeployCatalogTab.vue` + `CatalogEntryDrawer.vue` | 参数元数据 Catalog 的增删改查 |
| `frontend/src/views/ParamsView.vue` | 另一套参数页 `/console/deploy/profile`，编辑 profile 级草稿 |
| `frontend/src/views/SettingsView.vue`、`components/SmartSettingsPanel.vue` | 前台设置页，编辑 `cfg_front_setting` |
| `frontend/src/api/machineConfig.ts` | 机器配置 API 契约（view/drift/draft/putDraft/clearDraft/deploy/sessionsUpdate/rebootAgent/modelReload/listCommands/agentSync/pullPipeline…） |
| `frontend/src/api/profiles.ts`、`api/settings.ts` | profile 草稿与前台设置 API |
| `frontend/src/i18n/locales/zh-CN/deploy.ts` | 文案与阶段说明 |

### 2.2 DeployView 的功能点（`DeployView.vue`）

1. 机器选择 + 参数加载：`reloadParams()` 并行调用 `machineConfigApi.view/drift/draft`（430-460 行）。
2. 参数按三类累积分桶：`hotPatch` / `opsPatch` / `modelPatch`，合并成 `patch`（60-68 行）。分类由 `deploy.viewmodel.ts:140-144` 的 `categoryOf(row)` 决定：`model` 作用域→model；`effect` 为 hot/both→hot；其余→ops。
3. 编辑与回显：`onParamInput`（602 行）、`resetParam`（610 行）、`_patchFor/_setPatch`（592-600 行）。
4. 草稿持久化：`persistDraft()` 调 `machineConfigApi.putDraft(machine, values, draftVersion)`（633-640 行），带乐观锁版本号。
5. 三类生效：
   - 保存草稿 `saveParams()`（643 行）
   - 热更新 `applyHotParams()` → `sessionsUpdate`（659-679 行）
   - 运维参数 `applyOpsParams()` → `rebootAgent`（680-699 行）
   - 模型参数 `applyModelParams()` → `modelReload(modules)`，VAD 变更时改用 `rebootAgent`，并用 `listCommands` 轮询结果（700-758 行）
6. 全量下发/回滚：`machineConfigApi.deploy(machine, 'push'|'rollback')`。
7. agent 同步：`loadSyncLatest`/`doAgentSync`（553-585 行），拉取 agent 实测参数并回写。
8. pipeline 拉取：`doPull(instanceId)` → `machineConfigApi.pullPipeline`（522-546 行）。
9. 打开参数弹窗：`openParamsModal(stage)`（774 行），以及阶段模型切换 `onStageModelChange`（293 行）、`ensureStageModelConfig`（364 行）。

### 2.3 DeployParamsModal 的功能点

- 阶段树过滤：`STAGE_ORDER = ['env','runtime','deploy','vad','stt','llm','tts','server','client']`（约 238 行）。
- 按元数据选择控件：`select-choices`（有 choices 的下拉）、`select-boolean`（true/false）、`input-number`（整数/浮点）、`input`（文本）（130-168 行）。
- 导出补丁 JSON `handleExport`（530-542 行）、重置已修改 `handleResetModified`（544-550 行）。
- 四个动作按钮：`saveDraft` / `applyHot` / `applyModel` / `applyOps`（190-226 行）。

### 2.4 参数元数据来源

弹窗里的参数行来自 `machineConfigApi.view()` 返回，后端 `cfg_machine_config_service.config_view()` 将 `publish_flow_service.entries()` 与 `CfgMachineValue`、`CfgMachineDraft` 连接，元数据由 `catalog_service` 从 `meta_catalog_entry` 读取（`app/services/catalog_service.py`、`app/config/_schema.py`，缺条目直接报错 fail-closed）。模型相关默认值由 `mdl_model_config_service.resolve_model_config()` 从模型卡/后端/供应商补齐（266-338 行）。

---

## 三、端到端链路（UI → API → 服务 → DB/运行时）

| 配置来源 | UI | API 端点 | 后端服务 | 落库/消费者 |
|---|---|---|---|---|
| console 自身配置 | 设置/配置页 | `GET/PUT /api/v1/config` | `config/_store.py` ConfigStore（DB 优先、env 兜底、2.0s TTL 缓存） | `cfg_config.config_key/value`；启动时 `seed_missing` 用环境默认补种（182-194 行） |
| 前台全局设置 | SettingsView / SmartSettingsPanel | `GET/PUT/POST reset /api/v1/settings/front` | `cfg_front_setting_service.update_front()`，校验 `FIELD_CATALOG` 后经 `hot_update_service.update()` 下发 `sessions_update` | `cfg_front_setting.config_key/value`，并即时推送到活跃会话 |
| 机器参数回显 | DeployParamsModal | `GET /api/v1/machines/{id}/config` | `cfg_machine_config_service.config_view`（106-155 行） | 期望值来自 `cfg_profile_doc`，实际来自 `cfg_machine_value`，草稿来自 `cfg_machine_draft`；密钥一律 `***` |
| 漂移 | 参数页提示 | `GET /{id}/drift` | `drift()`（167 行） | 期望 vs 实际对比 |
| 保存草稿 | 保存草稿按钮 | `PUT /{id}/draft` | `put_draft()`（210-241 行）：按 catalog 校验类型、乐观锁 `_draft_version == base_version`、`***` 不覆盖真密钥、upsert | `cfg_machine_draft(machine_id, param_key, value)` |
| 读/清草稿 | 页面加载/重置 | `GET/DELETE /{id}/draft` | `get_draft`（243 行）/`clear_draft`（255 行） | `cfg_machine_draft` |
| 热更新 | 生效(热) | `POST /{id}/commands {kind:'sessions_update'}` | `machine_command_service.issue` | 命令队列 → agent 运行时会话更新 |
| 模型重载 | 生效(模型) | `POST /{id}/commands {kind:'model_reload'}` | 同上 | agent 重载 stt/llm/tts 模块 |
| 重启 | 生效(运维) | `POST /{id}/commands {kind:'reboot'}` | 同上 | agent 进程重启 |
| 全量下发 | 下发按钮 | `POST /{id}/deploy {mode:'push'}` | `cfg_machine_config_service.deploy`（267-327 行）→ `agent_config_service.render_target`（129-195 行） | 渲染 `cfg_profile_doc` + `cfg_machine_draft`，生成 `cfg_agent_config_version`（yaml_text/env_text/yaml_hash），每机环形保留 5 版（`_prune_old_versions` 217-230 行） |
| agent 拉取 | agent | （agent 调用 pull） | `agent_config_service.pull`（240-264 行），ETag 命中返回 304 | `cfg_agent_config_version` 最新快照 |
| agent 回报 | agent 同步 Tab | `POST /{id}/agent-sync` / `POST /api/v1/agent/config/report` | `report_values`（302-312 行，密钥过滤）、`deploy_agent_sync_service._persist_actual_params`（256-308 行） | `cfg_machine_value(actual_value, observed_at)`，脏行删除后 upsert |
| ack | agent | ack 回调 | `ack()`（317-331 行）：成功给 `yaml_hash` 加 `ack:` 前缀，失败删快照 | `cfg_agent_config_version` |
| 回滚 | 回滚按钮 | `POST /{id}/deploy {mode:'rollback'}` | `deploy()` 取最新 `ack:` 快照 | `cfg_agent_config_version`；非 canary 机器需确认词等于 machine_id |
| profile 级草稿 | ParamsView | `GET/PUT/DELETE /api/v1/profiles/{profile}/draft` | `CfgDraftRepository`（兼容门面）→ `PipeDraftRepository` | `pipe_pipeline.patch`（旧 `param_draft` 表已合并） |
| Catalog 管理 | DeployCatalogTab | `/api/v1/meta-catalog/*` | `meta_catalog_service` | `meta_catalog_entry` / `meta_catalog_console_entry` |

---

## 四、六张核心表逐一分析

### 4.1 `cfg_config`（console 自身运行时配置）
- 定义：`app/models/cfg_config.py:11-37`，`config_key` 唯一，含 `value/description/restart_required/updated_by/timestamps`。
- 读写：`ConfigStore`（`app/config/_store.py`）DB 优先、环境变量兜底；`seed_missing` 启动补种（182-194 行）；经 `/api/v1/config` 读写。
- 活跃消费：是。57 个键来自 `meta_catalog_console_entry`（`console_parameters` 段，`parameter-catalog.yaml:14659` 起）。
- 问题：`value_type`、`section`、`version` 三列为只写列（`docs/console-config-cleanup-2026-12-03.md:18-20`）。

### 4.2 `cfg_front_setting`（前台全局热设置）
- 定义：`app/models/cfg_front_setting.py:11-30`。
- 目录：`cfg_front_setting_catalog.py` 中 7 个字段：`thresh`(vad)、`min_silence_ms`(vad)、`qwen3_asr_language`(stt)、`init_chat_prompt`(llm)、`instructions`(llm)、`qwen3_tts_speaker`(tts)、`voice`(tts)（52-87 行）。
- 读写：`GET/PUT /api/v1/settings/front`、`POST /api/v1/settings/front/reset`；`update_front()` 写库后立即下发 `sessions_update`。
- 活跃消费：是，账号级全局，作用于活跃 pipeline 会话。
- 问题：`value_type` 只写（cleanup 文档 21 行）；7 个字段与引擎 catalog 中同名参数（如 `tts.voice`、`llm.instructions`、`vad.thresh`）语义重叠，`catalogKey` 只是指向说明。

### 4.3 `cfg_machine_draft`（机器级参数草稿/覆盖层）
- 定义：`app/models/cfg_machine_config.py:36-57`，`(machine_id, param_key)` 唯一。
- 读写：`PUT/GET/DELETE /machines/{id}/draft`，`put_draft` 带乐观锁、类型校验、密钥打码保护（`cfg_machine_config_service.py:210-241`）。
- 消费者：`render_target` 渲染下发快照时作为覆盖层（`agent_config_service.py:99-195`）；前端在三类生效前都会先 `persistDraft`。
- 活跃消费：是，部署参数的核心写入口。

### 4.4 `cfg_machine_value`（机器实测值）
- 定义：`app/models/cfg_machine_config.py:11-34`，含 `actual_value`、`observed_at`。
- 写入：agent 回报 `report_values`（302-312 行，密钥过滤）或 `agent-sync` 的 `_persist_actual_params`（`deploy_agent_sync_service.py:256-308`）。
- 读取：`config_view` 计算漂移、`_verify_catalog_vs_actual`（310-338 行）校验 catalog 覆盖。
- 活跃消费：是，只作观测/漂移，不回写配置。

### 4.5 `cfg_agent_config_version`（下发快照，环形 5 版）
- 定义：`app/models/cfg_machine_config.py:59-84`，联合主键 `(machine_id, config_version)`，`yaml_hash` 在 ack 后加 `ack:` 前缀。
- 读写：`render_target` 写入并裁剪（`agent_config_service.py:129-195,217-230`）；`pull` 读取；`ack` 标记/删除（317-331 行）；rollback 只认 `ack:` 快照（`cfg_machine_config_service.py:267-327`）。
- 另被 `bas_machine_service.py:213-220` 用于判断机器"是否有配置"。
- 活跃消费：是。

### 4.6 `cfg_profile_doc`（profile 基线文档）
- 定义：`app/models/cfg_profile_doc.py:22-38`，主键 `profile`，`document`(JSON)/`env`(JSON)/`source`/`updated_at`。
- 读写：取代磁盘 `config/<profile>.yaml` 和 `.env`；`agent_config_service._baseline_profile/resolve_machine_profile`（57-92 行）据此定位机器基线；`cfg_machine_config_service._locate_in/_locate_live/expected_map`（40-91 行）据此算期望值。
- 活跃消费：是，是参数"期望值"的唯一真源。

---

## 五、数据模型：参数如何保存、表间关系与生效逻辑

> 本节从"部署参数在数据库里如何保存、表与表如何关联、改动如何闭环生效"的角度，把第二~四节的前端功能与逐表定义串成一条完整链路。结论先行：**参数不是存进一张"部署参数表"，而是"目录定义 + 多状态值表 + 命令队列"的分层模型**；所有参数值统一按字符串存储。
>
> 前端 `machineConfigApi` 的 `baseURL='/api/v1'`（`frontend/src/api/client.ts:23,96-112`），下表 URL 均相对该前缀。

### 5.1 分层模型总览

```
mdl_parameter_catalog（参数定义/元数据，key = stage + "." + name）
        │
        ├─→ cfg_profile_baseline（期望基底）──→ expected
        ├─→ cfg_machine_value（agent 上报）──→ actual   ──┐
        └─→ cfg_machine_draft（用户草稿）──→ draft          ├─ 三态比对 → drift
                                                            │
                    cfg_agent_config_version（下发快照）────┘
                                    │
                                    ▼
                    ops_machine_command（命令队列）→ agent 反向拉取执行
```

- 密钥类字段读取时统一打码为 `***`，但 drift 仍按真值计算，只是不外泄（`cfg_machine_config_service.py:112-114,135-136`）。

### 5.2 参数"定义"表：`mdl_parameter_catalog`

- 这是所有部署参数的唯一运行时真源（`MetaCatalogEntry`，`app/models/meta_catalog.py:24-85`）。
- **没有名为 `key` 的物理列**：`key` 是 Python property，值为 `f"{stage}.{name}"`（`:87-89`）。前端拿到的 `key`（如 `tts.qwen3_tts_model_name`）就是它。
- 关键列：`stage`、`backend`、`param_type`、`default_value`、`choices_json`、`effect`（hot/ops）、`exposure`、`scope`（global/model）、`impact`、`change_cost`、`risk`、`source_ref`、`what`、`anchor`。
- `config_view` 组装每行时，`key/stage/backend/default/what/type/choices/effect/exposure/risk/anchor/scope/impact/changeCost/sourceRef` 全部来自这张表（`cfg_machine_config_service.py:127-152`）；磁盘 YAML 只是种子。

### 5.3 参数"值"的四张表

| 表 | 模型/定义 | 角色 | 写入方 |
|---|---|---|---|
| `cfg_profile_baseline` | `app/models/cfg_profile_doc.py:22-37` | 期望值基底（profile 文档 + env JSON），即本报告的 `cfg_profile_doc` | 基线维护；`expected_map` 据此算期望值 |
| `cfg_machine_value` | `app/models/cfg_machine_config.py:11-33` | 实际值（漂移源），唯一键 `(machine_id, param_key)` | agent 经 `POST /api/v1/agent/config/report` 上报 |
| `cfg_machine_draft` | `app/models/cfg_machine_config.py:36-56` | 用户草稿/覆盖层，唯一键 `(machine_id, param_key)` | 前端 `persistDraft()` → `putDraft` |
| `cfg_agent_config_version` | `app/models/cfg_machine_config.py:59-83` | 下发快照，主键 `(machine_id, config_version)`，存 `yaml_text`/`env_text` | `render_target` 渲染，按机环形保留 5 版 |

`put_draft` 的三条核心规则（`cfg_machine_config_service.py:210-240`）：

1. **校验**：键必须在 catalog 中否则 400；按 `type`（int/float/bool）与 `choices` 校验值。
2. **乐观锁**：`base_version`（= 该机草稿行数，`_draft_version` `:202-207`）不匹配返回 409。
3. **打码回传保护**：前端把 `***` 原样回传时视为"未修改"跳过，避免把真密钥覆盖成字面量（`:228-229`）。

### 5.4 三态比对与漂移（drift）

`config_view`（`cfg_machine_config_service.py:106-154`）对每条目录行产出 `expected/actual/draft` 三态：

- `expected`：优先取 profile live 渲染值（`source=profile`），定位不到回落目录 `default`（`source=期望默认`），见 `expected_map`（`:64-88`）。
- `actual`：agent 上报值，未回报为 `None`。
- `drift` 判定（`:137`）：`actual is not None and str(actual) != str(expected)` —— **仅当 agent 已回报且字符串化后实际值 ≠ 期望值才算漂移**；未回报按"未知"处理，不算漂移。
- `drift()`（`:167-172`）把 `drift=true` 的行数求和为 `drift_count`。

### 5.5 三类参数隔离与生效逻辑

`DeployView.vue:59-68` 把草稿拆成三个互不干扰的 patch，合并后统一落库（`patch` computed）：

| 分类 | 判定（`deploy.viewmodel.ts:140-144`） | 生效方式 | 落库后动作 |
|---|---|---|---|
| `model` | `scope==='model'`（llm/stt/tts/vad 模型参数）**优先** | 模型重载 | `modelReload(modules)`，VAD 变更则 `rebootAgent` |
| `hot` | `effect==='hot'\|'both'` | 会话内秒级生效 | `sessionsUpdate` |
| `ops` | 其余 | 重启进程生效 | `rebootAgent` |

- **模型归属优先于 hot**：即使目录标了 hot，只要 `scope=model` 就走模型重载链路。
- 三类生效动作都是 **先 `putDraft` 落库、再下发命令**（`DeployView.vue:669-671,690-691,716-720`）；下发失败草稿不回滚。
- 前端 `reloadParams()`（`:430-460`）从后端 draft 按 `categoryOf` 反拆回三个 patch；`stageModelIdFromPatch` 由草稿派生键反推下拉选中模型。

### 5.6 模型参数的派生键与重载计划

模型下拉切换（`onStageModelChange`，`DeployView.vue:293-361`）**不写 `runtime.*`**（catalog 外键会被 `putDraft` 以 400 拒绝），而是写真实 catalog 键：

- `{stage}.backend` + 该 stage 的 `*model_name` 行（如 `llm.model_name`、`stt.qwen3_asr_model_name`、`tts.qwen3_tts_model_name`）。
- llm 另外联动 `llm.BASE_URL` / `llm.API_KEY`。
- 值优先级：`defaultLoadParams[短名]` → `repoId` → `modelNames` 分号列表首项（`modelConfigPatchFor`，`deploy.viewmodel.ts:432-467`）。

`reloadPlanForPatch`（`deploy.viewmodel.ts:613-635`）按目录行的 `stage` 映射重载模块：`stt→asr`、`llm→llm`、`tts→tts`、`vad→需重启`（无热重载）；白名单只有 `asr/llm/tts`（`STAGE_RELOAD_MODULE` `:363-368`）。

### 5.7 关联表与关系

| 表 | 作用 | 关联键 |
|---|---|---|
| `bas_machine` | 机器主表（业务唯一键 `machine_id`） | 父实体，下列表都外键到它 |
| `mdl_card`/`mdl_provider`/`mdl_backend` | 模型注册表（下拉选项来源） | `card.backend_name→backend`、`card.provider_id→provider` |
| `mdl_service`/`mdl_deployment` | 服务注册 + "机器+服务+模型"事实源 | 唯一键 `(machine_id, service_id)` |
| `ops_workload` | 机器上报的模型负载 | `machine_id` |
| `ops_engine_snapshot` | 每机最近一次引擎目录/运行图快照 | 唯一键 `machine_id` |
| `ops_agent_sync_run` | agent 同步结果快照（`associations` 是 JSON 非关系表） | `machine_id` |
| `ops_machine_command` | 命令队列，`reboot`/`model_reload`/`sessions_update` 仅是 `kind` 值，无独立表 | `machine_id` |
| `ops_audit` | 审计（`machine.draft.set`/`machine.command.issue`） | — |

关键：**草稿与目录是软关联、无外键**——`cfg_machine_draft.param_key` 对应 `mdl_parameter_catalog` 的逻辑 key（`stage.name`），读写都按该键（`cfg_machine_config_service.py:157-163,222-232`）；`cfg_machine_value.param_key` 同理。

### 5.8 命令队列反向拉取模式

console 不直连机器：`issue_command`（`bas_machines.py:302-329`）把命令写进 `ops_machine_command`，agent 用 machine token 经 `GET /api/v1/agent/commands` 拉取、再 `POST .../report` 回执。前端 `waitForCommandResult` 轮询 `GET /commands` 直到 `succeeded/failed/expired`。`model_reload` 的 TTL 600s、modules 白名单校验在 `machine_command_service.py:22-68`。

### 5.9 表名历史演进（本节旧表名对照）

部署页相关表经历两轮改名，读旧代码/旧文档时需对照（迁移目录 `console/backend/alembic/versions/`）：

- `0030_normalize_schema.py`：`param_*` → `bas_*/cfg_*/mdl_*/ops_*/pipe_*`。当前代码里**不存在** `param_config`/`param_instance`（→ `cfg_config`/`bas_instance`）。
- `0056_schema_module_refactor.py`：`meta_catalog_entry`→`mdl_parameter_catalog`、`deploy_agent_sync_run`→`ops_agent_sync_run`、`pipe_engine_snapshot`→`ops_engine_snapshot`、`cfg_profile_doc`→`cfg_profile_baseline`。
- 本报告 5.3 表格中同时标注了新旧名，例如 `cfg_profile_baseline`（即第四节的 `cfg_profile_doc`）。
- 另 `cfg_config`（旧 `param_config`）是 **console 自身配置**，与 `mdl_parameter_catalog` 不是同一链路（`0056:82-113` 用 `meta_catalog_console_entry` 回填其元数据）。

---

## 六、元数据 Catalog、种子、文档与测试

- **DB 目录**：`meta_catalog_entry`（`app/models/meta_catalog.py:26-92`，唯一索引 `(stage, backend, name)`）、`meta_catalog_console_entry`（94-142 行，唯一索引 `(stage, name)`），服务层 `meta_catalog_service.py` 提供 CRUD/软删/恢复/分页/导出 YAML。
- **种子**：`docs/scene/parameter-catalog.yaml` 含 `parameters:`（4 行起，725 条）与 `console_parameters:`（14659 行起，57 条）；同目录 `parameter-catalog-seed.sql`。运行时 DB 为准，种子仅在初始化/缺失时使用，缺失即 fail-closed。
- **文档**：`docs/scene/parameter-catalog.md`、`parameter-catalog-analysis.md`、`console-data-model-relations-index.md`、`metadata-relations.md`；`docs/console-config-cleanup-2026-12-03.md`；`docs/superpowers/specs/2026-10-23-s2s-deployment-parameter-platform-design.md`、`2026-11-30-deploy-params-page-redesign-design.md`、`2026-12-08-deploy-agent-sync-param-values-design.md`、`2026-12-16-deploy-model-config-design.md` 等。
- **测试**：`tests/unit/test_config_store.py`、`test_config_tiers.py`、`test_front_setting_model.py`、`test_front_setting_catalog.py`、`test_meta_catalog_models.py`、`test_meta_catalog_service.py`、`test_meta_catalog_repository.py`、`test_catalog_service_db.py`、`tests/integration/test_settings_api.py`；`scripts/validate_catalog_schema.py` 校验"每个 console_parameters 键必须有行为消费者"，`tests/unit/test_unused_config_entries.py` 锁死"已删列不得回流、仓储签名不得接受已删参数"。

---

## 七、每个键的归类（活跃 / 重复 / 遗留 / 只写）

**活跃且被消费**
- 57 个 console 配置键（`cfg_config`）：allocator、lb_*、session/voice 保留策略、oauth/空间/ICE、`startup_greeting` 等，均由 `app/config/_schema.py` 目录条目定义并被运行时代码读取。
- 7 个 `cfg_front_setting` 字段：均被 `update_front()` 校验并下发。
- `cfg_machine_draft.value`、`cfg_machine_value.actual_value/observed_at`、`cfg_agent_config_version.yaml_text/env_text/yaml_hash`、`cfg_profile_doc.document/env`：均在渲染、拉取、漂移或回滚中被读写。

**重复 / 语义重叠**
- `cfg_front_setting` 的 `thresh`、`min_silence_ms`、`qwen3_asr_language`、`init_chat_prompt`、`instructions`、`qwen3_tts_speaker`、`voice` 与引擎 catalog 中同名参数重叠（`cfg_front_setting_catalog.py:52-87` 中 `catalogKey` 指向 `llm.init_chat_prompt`、`tts.voice` 等）。
- 两套草稿：`pipe_pipeline.patch`（profile 级，ParamsView 使用）与 `cfg_machine_draft`（机器级，DeployView 使用），同为"未提交参数补丁"但落点不同。

**遗留**
- `param_draft` 旧表：已被合并进 `pipe_pipeline.patch`（`draft_repository.py:1-8` 说明；`alembic/versions/0030_normalize_schema.py:11,201` 删除该表）；但 `alembic/sql/init-postgresql.sql:31,3638` 与 `init-sqlite.sql:29,1106` 仍保留建表/删表语句，`test_schema_sql.py:110` 仍断言其 DROP。
- `console.verifier_mode`：仅有定义与目录登记，属预留开关（cleanup 文档"遗留"节）。

**只写**
- `cfg_config.value_type/section/version`（cleanup 文档 18-20 行）。
- `cfg_front_setting.value_type`（同文档 21 行）。

---

## 八、API 端点清单

- 机器配置：`GET /api/v1/machines/{id}/config`、`/drift`、`/draft`；`PUT/DELETE /draft`；`POST /deploy`；`POST /commands`；`POST /agent-sync`；`GET /agent-sync/latest`；`GET /commands`；`POST /pull`（pipeline 拉取）。
- agent：`POST /api/v1/agent/config/report`（及 pull/ack 对应端点）。
- 会话/设置：`POST /api/v1/sessions/update`（`routers/sessions.py:12-16`）；`GET/PUT /api/v1/settings/front`、`POST /api/v1/settings/front/reset`。
- console 配置：`GET/PUT /api/v1/config`。
- profile 草稿：`GET/PUT/DELETE /api/v1/profiles/{profile}/draft`。
- Catalog：`/api/v1/meta-catalog/*`（列表/详情/新建/更新/软删/恢复/导出）。
- 模型配置：`/api/v1/models/*`（卡片、后端参数 schema、供应商），供 `mdl_model_config_service.resolve_model_config` 使用。

---

## 九、值得关注的事实（不含清理建议）

1. 参数"元数据"与"值"分离：元数据在 `meta_*_catalog*`，值在 `cfg_profile_doc`/`cfg_machine_draft`/`cfg_machine_value`/`cfg_agent_config_version`，`cfg_config`/`cfg_front_setting` 是两条独立旁路。
2. `config_view` 对所有密钥键统一打码 `***`，前端原样回传时后端刻意不覆盖真值（`cfg_machine_config_service.py:210-241`）。
3. `cfg_agent_config_version` 同时承担下发、回滚、ack、以及机器"是否有配置"的判断（`bas_machine_service.py:213-220`）。
4. 磁盘 `parameter-catalog.yaml` 与 DB 目录可能不一致，运行时只信 DB；`scripts/validate_catalog_schema.py` 与 `test_unused_config_entries.py` 是目前唯一的防回流闸。