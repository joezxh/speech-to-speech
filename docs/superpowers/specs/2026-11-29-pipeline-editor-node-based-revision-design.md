# Pipeline 编辑器修订方案：基于 node 节点的 pipeline 定制与编辑

- 日期：2026-11-29
- 状态：待批准（三项待确认已由用户拍板，见 §9）
- 权威依据：`docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md`（下称"权威设计"）。本文是其**修订与补齐**，不替代它；与权威设计冲突处以本文修订条款为准（逐条列在 §1）。权威设计已追加 §0.2 修订记录（R11–R23）与 §0.3 修订记录（R24–R27：关联链路，条款正文为权威设计 §5.6；本文对应 §4.4、§5.3 末条、§6.5–6.6、§7 S11–S14）。
- 关联：`2026-11-29-model-registry-console-integration-design.md`（下称"注册管理方案"）——其 R2「console↔pipeline 全部经 Agent 通信」与本修订共用同一套 agent 命令/上报基础设施。
- 修订对象：`console/frontend/src/views/PipelineView.vue` 及 `features/pipeline/*` 原型、配套后端与引擎导出。

---

## 0. 修订目标

把编辑器从"静态配置表单"明确升级为**基于 PipelineSpec v2 `nodes` 结构的节点级 pipeline 定制工具**：

1. 定义、编辑、校验、发布都以文档（单一事实源）为准，画布只是文档投影。
2. pipeline 运行态信息（运行图、引擎版本、目录）来自**目标 node/实例**，经 **agent 链路**拉取。
3. 编辑过程中可拉取**已注册的模型、后端服务、参数模板、默认 schema**，支撑节点选择、参数配置、后端切换、诊断定位、发布检查。

---

## 1. 差距分析（权威设计条款 → 原型现状 → 修订）

| # | 权威设计条款 | 原型现状（证据） | 差距 | 修订 |
|---|---|---|---|---|
| **G1** | §3.1 `attach: {node, point}`；`AttachSpec{node, point}`（`pipeline/spec/document.py:43-49`）；诊断读 `attach.get("point")`（`diagnostics.py:173`） | 前端写 `attach: { node, anchor }`（`PipelineView.vue:224`、`types.ts:27-31`）；`isAnchorCompatible` 比对元组（`pipeline.viewmodel.ts:228-236`） | **字段名漂移缺陷**：前端写出的 `anchor` 引擎不认，`NODE_BAD_ANCHOR` 必现或锚点被忽略 | 统一为 `point`；类型改为 `PipelineNodeAttach{node, point}`（R-A1） |
| **G2** | §3.2 **边不持久化，恒由目录 `wiring`/`attach`/`data_in` 推导**；§3.4 规则随目录下发 | `TRUNK_ORDER`、`TRUNK_CARRIES` 硬编码在 `pipeline.viewmodel.ts:47-54`；引擎侧另有 `_TRUNK_ORDER`（`introspection.py:187`）与 `build_graph` 的 `edges[{from,to}]`（无 carries） | **前端硬编码拓扑**；引擎目录未下发主干顺序与连线 carries | 目录 v2 下发 `trunk_order`/`trunk_wiring`/`ports`；前端零硬编码（R-A2） |
| **G3** | §4.2 NodeSpec 含 `ports_in/ports_out`（端口名→carries）、`settings_type` | `node_registry._spec()` 把 `ports_in/ports_out` 固定置空（`node_registry.py:64-65`）；目录 `CatalogBackend{kind,name,vram_mb}` 无参数 schema | 无法按端口着色、无法做 schema 驱动表单与 backend 切换判定 | 引擎补 ports 与 `paramSchema`/`settingsSchema` 导出（R-A2、R-A3） |
| **G4** | §3.2 归约规则；§4.2 首期 4 种节点类型 | 引擎 `assemble_graph` 仅存在于注释（`document.py:7`、`node_registry.py:9`）；`validate_config` 仅在 v2 跑 `collect_diagnostics`（`config.py:534-542`）；运行图节点状态 `not_instantiated` | **`nodes:` 尚未装配进运行时**：已启用节点发布后不生效，而编辑器无任何提示 | 目录下发 `assembles_nodes` 能力位；画布对"已启用但引擎未装配"的节点出 warning `NODE_NOT_ASSEMBLED`（R-A4） |
| **G5** | §2/§8.2：校验/目录/运行图由引擎提供 | `pipeline_validate_service._proxy_get`（:292）由 **console 直连**引擎 `/internal/*`；agent 无 graph/catalog collector（`agent/pipeline_inspect.py:69-100` 只扁平化参数） | 无 agent 链路；与注册管理方案 R2「零直连」冲突 | 新增 agent 采集器 + 上报端点 + 命令类型（§3、R-A5） |
| **G6** | §9.2 `spec_hash` 三方对账 + `expected_divergence`（R8） | `driftStatus` 以 `boot_id` 变化为代理（`PipelineView.vue:101-106`）；`pipelineApi.getGraph` 定义但未使用 | 漂移检测不真实 | 实现三方 `spec_hash` 比对（R-A6） |
| **G7** | §5.3 后端切换：**同名同类型字段自动保留，其余标黄"将丢弃"** | `onBackend` 只改 `backend` 字段，settings 原样保留（`PipelineView.vue:204-206`）；`backendSwitchRetainedFields` 已写好但 **UI 未使用** | 切换后残留旧 backend 的未知字段 → 引擎 `PARAM_UNKNOWN` | 接入保留/丢弃判定与确认弹窗（§4.3、R-A7） |
| **G8** | §5.1 ➕ 从**锚点**添加，目录按锚点过滤；§3.1 节点 id 正则 | 全局"添加节点"下拉，默认 attach 硬编码 `{node:'stt',anchor:'pre'}`（:218-229）；id 用 `Date.now()` | 不符合锚点交互；默认锚点对该类型可能非法 | 锚点 ➕ 抽屉 + 确定性 `suggestNodeId`（§4.1、R-A8） |
| **G9** | §5.3 表单由 catalog 驱动、徽标来自目录属性；env 类参数标识 | `NodeInspector.vue:49-95` 为通用 key/value 编辑器，无类型/默认值/choices/风险/模板 | 未接入注册信息 | NodeInspector v2（§4、R-A9） |
| **G10** | §3.4 诊断码表 | 引擎实现 `COMPOSITION_DIARIZATION_NEEDS_STT`，文档写的是 `NODE_NEEDS_STT`；未实现文档中的 `NODE_SR_MISMATCH`/`BACKEND_VISION_REQUIRED`/`ENV_MISSING`/`DEPENDENCY_MISSING`/`PLATFORM_LIVE_TRANSCRIPTION`（`diagnostics.py:13-14` 注明） | 诊断码与文档不一致；画布无法据规则预禁用 | **保留已实现名 `COMPOSITION_DIARIZATION_NEEDS_STT`**，权威文档表格已改名；其余码随规则由目录下发（`rules`）并由引擎补齐（R-A10） |
| **G11** | §3.3 未升级 v1 profile 画布提示升级；§9.4 升级预览 | `upgradePreview` 已封装未在 UI 使用 | v1 profile 进入画布无升级引导 | 接入升级预览弹窗（R-A11） |
| **G12** | §3.1 `--name prod` 选择语义；多 pipeline 共享 blocks | `patchNode` 用 `Object.values(pipelines).find(...)` 取第一个（:190）；画布对多 pipeline 取并集 | 多 pipeline 时编辑到错误的 block | 画布增加 pipeline 名称选择器，主干取自所选 `pipelines.<name>.stages`（R-A12） |

---

## 2. 数据事实源与投影规则（R-A13）

**文档是单一事实源，画布是文档投影，position 不回写。**

| 事实 | 来源 | 禁止 |
|---|---|---|
| 节点集合与配置 | `pipeline_draft.document`（`blocks` + `nodes` + `pipelines.<name>.stages`） | 前端硬编码节点清单 |
| 主干顺序与连线 | `catalog.trunk_order` / `catalog.trunk_wiring`（引擎目录导出） | `TRUNK_ORDER`/`TRUNK_CARRIES` 常量 |
| 挂接边 | `nodes.<id>.attach{node,point}` + 节点类型 `data_in` + `ports_in/out` carries | 持久化 `edges` |
| 节点类型/锚点/失败策略 | `catalog.node_types[]`（NodeRegistry 导出） | 前端判定锚点合法性 |
| 参数字段定义 | `catalog.backends[].param_schema` / `node_types[].settings_schema` | 前端硬编码字段表 |
| 展示元数据（标签/分组/徽标/风险） | `docs/parameter-catalog.yaml`（仅 console 读取，经 `/pipeline/display` 下发） | 引擎读取 catalog YAML |
| 坐标 | `deterministicLayout(graph)` 运行时计算 | 写入文档 |

**投影函数（纯函数，vitest 覆盖）**：
```
project(document, catalog, pipelineName) → CanvasGraph{nodes, edges}   // 替代 documentToGraph
deterministicLayout(graph) → positions                                  // 保留，不入文档
```
- 主干节点 id = 所选 `pipelines.<name>.stages` 的四个 role（`vad/stt/llm/tts`），顺序取 `catalog.trunk_order`；`type` 取 `blocks[stageRef].kind`，`backend` 取 `blocks[stageRef].backend`。
- 主干边由 `catalog.trunk_wiring` 生成（相邻 role + carries）；`stt: none` 时按 `trunk_wiring` 中 `audio_input` 旁路项生成。
- 挂接边：`point=post` → 锚点→节点（分接，`data_in=anchor_tap`）；`point=pre` → 节点→锚点（前置富化）；`point=inline_post` → 节点串在锚点右侧主干上；`data_in=<node_id>` → 该节点→本节点。carries 取 `ports_out` 首个值，缺省 `event`。
- 写回防线：`PUT /draft` 的 `normalize_document` 剔除 `position`/`edges`/`x`/`y` 等投影键（纵深防御）。

---

## 3. Node → Agent → Console 链路（R-A5）

### 3.1 复用与补齐

| 能力 | 权威设计/现状 | 复用 | 补齐 |
|---|---|---|---|
| 当前草稿文档 | `GET/PUT /pipeline/{profile}/draft`（console 库 `pipeline_draft`） | ✅ 原样 | 多 pipeline：返回 `pipeline_names[]` 与所选 `pipeline_name` |
| 目标实例状态 | `GET /pipeline/graph?instance_id=`（`get_graph_for_instance` → 直连引擎） | 端点契约不变 | 数据源改为 agent 上报快照（§3.2） |
| 运行图/拓扑 | 引擎 `GET /internal/graph` → `build_graph()`（`introspection.py:217`） | ✅ 引擎侧不动 | agent `collect_graph()`；edges 增补 `carries` |
| 引擎版本/能力 | `/internal/validate` 返回 `engine_version`/`supported_schema`；`hello` 帧带 `engine_version`/`boot_id`/`spec_hash` | ✅ | agent `collect_engine_info()` 一次取齐 `{engine_version, supported_schema, boot_id, spec_hash, assembles_nodes}` |
| 节点目录/后端目录 | 引擎 `GET /internal/catalog` → `build_catalog()`（`introspection.py:138`） | ✅ 端点不动 | 目录结构升级 v2（§5.1）；agent `collect_catalog()` |
| 模型信息 | 注册管理方案 `GET /internal/model-cards` | ✅ 与该方案 Task 1 共用导出 | agent 上报端点共用 `/agent/model-cards` |
| 服务参数 schema | 目录 v2 的 `param_schema`（`<config_prefix>.<raw_field>`，与注册管理方案同命名） | ✅ 同源 | 随目录 v2 下发 |
| 校验 | `POST /internal/validate`；console 三模式调度（`pipeline_validate_service.validate`） | runtime/structural 模式不变 | **engine 模式改为经 agent 命令**（`pipeline_validate`） |
| 结构 diff | 引擎 `diff_documents()`，console 进程内调用（`pipeline_diff_service._call_diff`） | ✅ 纯库函数导入，非服务通信，**不改** | — |
| SSE 指标流 | `GET /internal/metrics/stream`，console 直连订阅后扇出 | ✅ 帧协议不动 | **必须经 agent 中继**（§3.4）；console 直连订阅移除 |

### 3.2 采集链路（实例 → console）

```
agent（与 pipeline 同机）
  ├─ 心跳附带 pipeline_digest = hash(engine_version, supported_schema, spec_hash, catalog_digest)
  ├─ GET http://127.0.0.1:8765/internal/{catalog,graph}      ← 回环 + S2S_INTERNAL_TOKEN
  └─ POST /api/v1/agent/pipeline/report  {kind: catalog|graph|engine_info, digest, payload}
console（单实例）
  ├─ digest 与 pipeline_engine_snapshot 不一致 → 下发 pipeline_inspect 命令
  ├─ GET /pipeline/catalog?instance_id=   → 读快照；无快照/过期 → 下发命令并等待 ≤10s，超时降级
  └─ GET /pipeline/graph?instance_id=     → 读快照（契约不变）
```

**新表 `pipeline_engine_snapshot`**（迁移 `0028_pipeline_engine_snapshot`）：
`instance_id`(唯一)、`machine_id`、`engine_version`、`supported_schema`(JSON)、`assembles_nodes`(bool)、`boot_id`、`spec_hash`、`catalog`(JSON)、`graph`(JSON)、`digest`、`reported_at`、`state`(ok/stale/error)。

### 3.3 下发链路（console → 实例）

| 命令类型 | payload | agent 动作 | 回执 |
|---|---|---|---|
| `pipeline_inspect` | `{kinds: [catalog, graph, engine_info]}` | 本机 GET `/internal/*` 后调 report 端点 | `{ok, digest}` |
| `pipeline_validate` | `{request_id, yaml_text, environ?}` | 本机 `POST /internal/validate` | `{request_id, ok, engine_version, supported_schema, diagnostics[]}` |

- 校验调度：实例 agent 在线 → `pipeline_validate` 命令并等待回执（≤10s）；agent 离线/超时 → 降级 runtime（进程内导入）/ structural，与权威设计 R1 的发布门禁一致（structural 禁发布）。
- 回执经既有 `POST /agent/commands/{id}/report` 透传，console 按命令 id 唤醒等待方。
- 命令寻址：`instance_id` → `param_instance.machine_id` → 该机器 agent。

### 3.4 SSE 指标流（决策：**必须经 agent**，与 R2 零直连完全一致）

console 不再直连订阅 `/internal/metrics/stream`。agent 作为中继：

- agent 对本机引擎保持**一条** SSE（回环 + `S2S_INTERNAL_TOKEN`），按 `seq` 攒批（≤64 帧或 200 ms，先到为准）经 `POST /api/v1/agent/pipeline/events` 批量上报；每批带 `boot_id`、`from_seq`/`to_seq`。
- agent 侧重连带 `Last-Event-ID`；断线重连、跨 `boot_id` 清空、重放缓冲不足时上报 `gap` 帧——语义与权威设计 §6.2、R9 完全一致，console 与前端逻辑不变。
- 背压：agent 中继队列有界（256），满时丢弃优先级沿用权威设计（先 `stats`，再 `session`，`turn` 最后）并计数。
- console `PipelineMetricsHub` 的输入源从"直连引擎"改为"agent 上报批次"；扇出、归档、`boot_id` 变化清空帧（`usePipelineEvents.ts:162-205`）等既有逻辑不变。同一实例只由该实例的 agent 上报，hub 不再按实例向引擎开连接。
- 延迟预算：中继引入的额外延迟上限 = 攒批窗口 200 ms + agent 上报网络耗时；`turn` 帧不受攒批影响（达到 64 帧即发），实时染色与泳道游标可接受。前端显示 `via=agent`。
- 实施阶段：随 M5 交付；M0–M4 不依赖指标流。`pipeline_metrics_service` 的直连订阅代码在该任务内移除，不留双路径。

---

## 4. 节点配置面板（NodeInspector v2）

### 4.1 节点选择与添加（R-A8）

- 画布每个锚点（主干节点）有 ➕ 抽屉：列出 `catalog.node_types[]` 中 `anchors` 含该锚点且 `impl != placeholder` 的类型；`rules.needs_stt && stt 为 none` 的类型禁用并说明；`singleton` 已存在时禁用。
- 新节点默认：`attach` = 用户点击的锚点；`enabled: true`；`on_failure` = 该 impl 的 `runtime_failure` 默认值；`settings` = `settings_schema` 默认值；id 由 `suggestNodeId(type, document)` 生成（`<type>`、`<type>_2`…，满足 `[A-Za-z][A-Za-z0-9_-]{0,63}`）。
- 占位节点只能查看，开关禁用，tooltip「当前引擎版本未实装」（权威设计 D7/§10）。

### 4.2 面板分区（R-A9）

| 分区 | 内容 | 数据来源 |
|---|---|---|
| 身份 | type、impl 徽标、`enabled`、`attach`（锚点下拉仅列目录允许项）、`on_failure`（仅列该 impl `runtime_failure`）、`data_in`、`since` | `catalog.node_types[]` |
| 后端 | 下拉 = `catalog.backends[kind]`；每项展示能力标签、`vram_mb`、`required_extra`；关联**已注册模型卡**（同 kind、`managed_status=enabled`） | 目录 v2 + `GET /api/v1/models` |
| 参数表单 | schema 驱动：字段类型/默认值/choices/help 来自 `param_schema`；标签/分组/`effect`（启动生效·会话热更·皆可）/风险徽标来自展示元数据；`*_model_name` 类字段提供模型卡下拉；`{env: NAME}` 值显示「写入 .env」 | 目录 v2 + `GET /pipeline/display` |
| 参数模板 | 「套用模板」：`param_template` 中匹配 kind 的模板 → 仅写入 schema 内的键，其余列出不适用项；「保存为模板」（operator 隐藏） | `GET/POST /api/v1/templates` |
| 运行态 | 节点状态（`ready/degraded/disabled/not_instantiated`）、`q_in/q_out`、`err`、`drops`；`not_instantiated` 时提示引擎未装配 | agent 上报的 graph/stats 快照 |
| 诊断 | 该节点的 error/warning 列表，字段级错误定位到表单行 | `POST /validate` 结果按 `pathToNodeField` 映射 |

### 4.3 后端切换：保留/丢弃判定（R-A7）

```
planBackendSwitch(oldSchema, newSchema, currentSettings) →
  { retained: [{key, value}], dropped: [{key, value, reason}], fillDefaults: [{key, value}] }
```
- `retained`：键存在于新旧 schema **且类型一致**（值若违反新 choices → 归入 `dropped`，reason=`choice_mismatch`）。
- `dropped`：新 schema 无此键或类型不一致（reason=`unknown_field` / `type_mismatch`）。
- `fillDefaults`：新 schema 必填且当前无值的键，取默认值。
- 交互：切换前弹确认框，逐项列出保留/将丢弃（黄）/将补默认值；确认后 `applyBackendSwitch` 写回文档；取消则不变。`{env:...}` 值随键保留。

### 4.4 「关联」分区与部署参数入口（R25，权威设计 §5.6.3）

检视器在「参数模板」与「运行态」之间增加第七个分区 **「关联」**，主干与挂接节点通用，数据全部来自 `assocOf(machineId, pipelineName)`（权威设计 §5.6.1）：

| 行 | 内容 | 来源 |
|---|---|---|
| 模型 | 该服务节点关联的模型卡片链接（点击 → 部署页「模型」Tab，`node_id` 定位到本节点）；无关联显示「未关联模型卡片」；挂接节点 `settings.model` 未登记时显示模型名 + 「未在模型注册表登记」警示 | `assocOf.modelsOf(nodeId)` |
| 部署参数 | 该服务节点全部部署参数键（逗号分隔）与数量 | `assocOf.paramsOf(nodeId)` |
| `base_url`（注册信息） | 当前 node 实例 id + 机器注册地址，只读、小字；无实例时显示「no instance」 | `param_machine`、`param_instance` |

两个入口，语义不同、不可合并：

- **「查看部署参数」**（原地展开，不离开编辑器）：展开一张五列表——参数 / 草稿值（可编辑，与上方表单同一份数据）/ 实例实际值（只读，agent 采集）/ 生效方式（`启动生效` · `会话热更` · 风险）/ 读写边界（`校验 + 发布` 或 `会话热更`）。
  用来回答「我改的这个值，实例上现在是什么」。
- **「关联部署参数」**（跳转）：`/console/deploy?node=&tab=params&node_id=<sel>&inst=&pipeline=`，到部署页「参数」Tab 并**按该服务节点过滤参数组**。
  用来走另一条写路径（部署草稿 → 推送）。按钮旁必须有提示：此处修改经推送生效，与编辑器的 校验 → 发布 不是同一条链（权威设计 §5.6.5 末段）。

编辑器页首**不设**上下文行、「默认实例」徽标、机器管理 / 部署参数快捷按钮与跳转链路条（经确认不需要）：上下文由顶栏既有的实例、pipeline、profile 选择器表达，`base_url` 只在「关联」分区显示。
切换实例时 profile 与默认 pipeline 随该实例的 `pipeline_engine_snapshot` 同步，机器由实例反推，不单独选择。

---

## 5. 接口与数据结构变更

### 5.1 引擎目录 v2（`GET /internal/catalog`，向后兼容追加字段）

```jsonc
{
  "engine_version": "…", "supported_schema": [1, 2], "assembles_nodes": false,
  "trunk_order": ["vad", "stt", "llm", "tts"],
  "trunk_wiring": [
    {"from": "vad", "to": "stt", "carries": "audio"},
    {"from": "stt", "to": "llm", "carries": "text"},
    {"from": "llm", "to": "tts", "carries": "text"}
  ],
  "node_types": [{
    "type": "speaker_diarization", "impl": "worker",
    "anchors": [["vad", "post"]],
    "ports_in": {"audio_tap": "audio"}, "ports_out": {"enriched": "event"},
    "contexts": ["cancel"], "startup_failure": ["disable_node"], "runtime_failure": ["skip"],
    "data_in": "anchor_tap", "singleton": true, "since": "…",
    "settings_schema": {"model": {"type": "string", "default": null, "help": "…"}},
    "rules": {"needs_stt": true}
  }],
  "backends": [{
    "kind": "tts", "name": "qwen3", "vram_mb": 8192,
    "capabilities": ["speech", "stream"], "required_extra": [], "models": ["qwen3-tts-1.7b-customvoice"],
    "param_schema": {"tts.qwen3_tts_backend": {"type": "string", "default": "ggml", "choices": ["ggml", "torch"], "help": "…"}}
  }],
  "constraints": [/* 既有 vram_budget_gb / supported_schema，追加 rules 类 */]
}
```
- `param_schema` 键名与注册管理方案一致（`<config_prefix>.<raw_field>`）；面板按 `raw_field` 尾段与 `settings` 键对应。

### 5.2 console API

| 方法 | 路径 | 变更 | 说明 |
|---|---|---|---|
| GET | `/api/v1/pipeline/catalog` | 变更 | 新增 `?instance_id=`；数据来自 agent 快照；结构 v2；响应增 `source: instance|fallback`、`reported_at` |
| GET | `/api/v1/pipeline/graph` | 变更 | 数据来自 agent 快照；`offline` 结构化返回不变 |
| POST | `/api/v1/pipeline/inspect` | 新增 | `{instance_id, kinds?}` → 广播 `pipeline_inspect` 并等待回执（≤10s） |
| GET | `/api/v1/pipeline/display` | 新增 | 展示元数据（标签/分组/徽标/风险），来自 `parameter-catalog.yaml` 的 `nodes:` 与 `backends:` 展示段 |
| POST | `/api/v1/pipeline/{profile}/validate` | 变更 | engine 模式经 agent 命令；响应增 `via: agent|runtime|structural` |
| GET | `/api/v1/pipeline/{profile}/draft` | 变更 | 响应增 `pipeline_names[]`、`pipeline_name` |
| POST | `/api/v1/agent/pipeline/report` | 新增 | agent 上报 `{kind, digest, payload}`（machine token） |
| POST | `/api/v1/agent/pipeline/events` | 新增（M5） | agent 批量转发 SSE 帧 |

外部契约保持不变：`PUT /draft`、`/diff`、`/upgrade/preview`、`/publish`、`/events`。

### 5.3 前端类型与 viewmodel

- `features/pipeline/model/types.ts`：`PipelineNodeAttach{node, point}`；`CatalogNodeType` 增 `settings_schema`/`rules`；`CatalogBackend` 增 `capabilities`/`required_extra`/`models`/`param_schema`；`CatalogResponse` 增 `trunk_order`/`trunk_wiring`/`assembles_nodes`/`source`；新增 `NodeDisplayMeta`、`RegisteredModelCard`、`ParamTemplateRef`、`EngineSnapshot`。
- `features/pipeline/pipeline.viewmodel.ts`：删除 `TRUNK_ORDER`/`TRUNK_CARRIES`；`documentToGraph` → `project(document, catalog, pipelineName)`；`isAnchorCompatible(point, nodeType, catalog)` 改签名。
- 新增 `features/pipeline/nodeConfig.viewmodel.ts`（纯函数）：`nodeFormModel`、`applyTemplateToSettings`、`planBackendSwitch`、`applyBackendSwitch`、`suggestNodeId`、`defaultNodeDef`、`specHashDrift`。
- `features/pipeline/api/pipeline.ts`：`getCatalog(instanceId?)`、`inspect(instanceId, kinds)`、`getDisplayMeta()`、`getRegisteredModels(kind)`、`getTemplates(kind)`。
- **关联链路（R24–R27，权威设计 §5.6）**：新增 `features/association/association.viewmodel.ts`（纯函数）——
  `assocOf({document, catalog, pipelineName, service, deployments})`、`defaultInstance(instances)`、
  `nodeParamGroup(nodeId, catalog)`、`pipeHref(ctx)` / `deployHref(ctx)` / `parseHashCtx(query)`；
  `router/index.ts` 的 `/console/pipeline`、`/console/deploy` 增查询参数 `node` / `pipeline` / `inst` / `sel` / `profile` / `tab` / `node_id`（均可选，非法值忽略）。

---

## 6. 原型改动清单

### 6.1 `PipelineView.vue`

| 区块 | 改动 | 依据 |
|---|---|---|
| 顶栏 | 新增 **pipeline 名称选择器**（多 pipeline）；实例选择器显示 agent 状态；新增「从 Agent 刷新」按钮；目录来源徽标（实例快照/降级）；漂移提示改为 `spec_hash` 三方对账（草稿/已发布/运行实例）+ `expected_divergence` 徽标 | R-A5/A6/A12 |
| 顶栏 | v1 profile 进入时提示升级 → `upgradePreview` 弹窗逐项列变更 | R-A11 |
| 顶栏 | 删除全局"添加节点"下拉 | R-A8 |
| 画布 | 锚点 ➕ 抽屉（按锚点过滤、规则禁用）；节点徽标显示 backend + impl + enabled；`NODE_NOT_ASSEMBLED` warning 样式；边按 carries 着色（数据来自目录） | R-A2/A4/A8 |
| 检视器 | 换用 NodeInspector v2（§4.2） | R-A9 |
| 编辑逻辑 | `patchNode` 按 `pipeline_name` 定位 block；`onBackend` 走 `planBackendSwitch` 确认流；`doAddNode` → `addNodeAtAnchor` | R-A7/A8/A12 |
| 校验 | 结果面板显示 `via`（agent/runtime/structural）与 `engine_version` | R-A5 |
| 发布前检查 | 清单新增：目标引擎 `supported_schema`/`assembles_nodes` 检查、运行图节点级 diff、在途会话数 | 权威设计 §5.4 |

### 6.2 组件与前端模块

| 文件 | 改动 |
|---|---|
| `components/pipeline/CanvasTopology.vue` | 锚点 ➕ 触发、`NODE_NOT_ASSEMBLED` 样式、carries 图例数据化 |
| `components/pipeline/AnchorAddDrawer.vue` | **新增**：按锚点过滤的节点类型抽屉 |
| `components/pipeline/NodeInspector.vue` | 重写为 schema 驱动表单（复用 `ParamField`），分区见 §4.2 |
| `components/pipeline/BackendSwitchModal.vue` | **新增**：保留/丢弃/补默认值确认 |
| `components/pipeline/TemplatePicker.vue` | **新增**：套用/保存参数模板 |
| `components/pipeline/PublishChecklist.vue` | 增引擎能力检查与运行图 diff 栏 |
| `components/pipeline/DiagnosticsDrawer.vue` | 显示 `via`/`engine_version`；warning 不阻断样式 |
| `features/pipeline/composables/usePipelineEditor.ts` | **新增**：把 `PipelineView.vue` 内的 ref/编辑逻辑收敛为 composable（草稿 CAS 保存、选择、校验、发布） |
| `features/pipeline/composables/useEngineSnapshot.ts` | **新增**：目录/运行图快照拉取与刷新 |
| `i18n/locales/{zh-CN,en-US}/pipeline.ts` | 新增 `pipeline.anchor.*`、`pipeline.backendSwitch.*`、`pipeline.template.*`、`pipeline.registry.*`、`pipeline.engine.*`、`pipeline.upgrade.*` 等 key |

### 6.3 console 后端

| 文件 | 改动 |
|---|---|
| `models/pipeline_engine_snapshot.py` + 迁移 `0028` | **新增**快照表；重新生成 `alembic/sql/init-*.sql` |
| `services/pipeline_agent_sync_service.py` | **新增**：`handle_report(machine_id, kind, payload)`、`request_inspect(instance_id, kinds)`、`run_engine_validate(instance_id, yaml_text)`、digest 比对与降级 |
| `services/pipeline_validate_service.py` | `get_catalog(instance_id)`/`get_graph_for_instance` 改读快照；`validate` engine 模式经命令；`_proxy_get` 退役 |
| `services/pipeline_display_service.py` | **新增**：读取并合并 `parameter-catalog.yaml` 展示段 |
| `services/pipeline_document_service.py` | `read_or_init` 返回 `pipeline_names`；`normalize_document` 剔除投影键 |
| `routers/pipeline.py` | 新增 `/inspect`、`/display`；`/catalog` 增 `instance_id` |
| `routers/agent.py` | 新增 `POST /agent/pipeline/report`、`POST /agent/pipeline/events` |
| `services/machine_command_service.py` | 新增命令类型 `pipeline_inspect`、`pipeline_validate` |
| `core/permissions.py` | 新增 `console:pipeline:inspect`（admin+operator） |
| `tests/unit/test_pipeline_agent_sync.py`、`tests/integration/test_pipeline_inspect.py` | **新增** |

### 6.4 引擎（`src/speech_to_speech/`）

| 文件 | 改动 |
|---|---|
| `pipeline/node_registry.py` | 填充各类型 `ports_in/ports_out`；导出 `settings_schema`、`rules` |
| `pipeline/spec/introspection.py` | `build_catalog()` 升级 v2（`trunk_order`/`trunk_wiring`/`assembles_nodes`/`param_schema`）；`build_graph` edges 增 `carries` |
| `pipeline/spec/diagnostics.py` | 补齐诊断码：`NODE_SR_MISMATCH`、`BACKEND_VISION_REQUIRED`、`ENV_MISSING`、`DEPENDENCY_MISSING`、`PLATFORM_LIVE_TRANSCRIPTION`（`COMPOSITION_DIARIZATION_NEEDS_STT` 名称保持不变）；新增 warning `NODE_NOT_ASSEMBLED` |
| `agent/pipeline_inspect.py` | **新增** collector：`collect_catalog`、`collect_graph`、`collect_engine_info`；`collect_pipeline_metrics_relay`（SSE 中继，M5，强制项） |
| `agent/config_sync.py` | 心跳 payload 增 `pipeline_digest` |
| `agent/commands.py` | 新增 `pipeline_inspect`、`pipeline_validate` 处理器 |
| `agent/client.py` | 新增 `report_pipeline(kind, digest, payload)`、`post_pipeline_events(frames)` |
| `tests/test_pipeline_catalog_v2.py`、`tests/test_agent_pipeline_inspect.py` | **新增** |

### 6.5 需更新的设计与计划文档

| 文档 | 更新 |
|---|---|
| `specs/2026-11-28-pipeline-editor-console-design.md`（权威） | 追加 §0.2「三轮修订 R11–R23」记录表（本文 §1 的 G1–G12 与 R-A1–A13），正文对应条款加修订指针；**不删改原条款** |
| `plans/2026-11-29-m1-pipeline-spec-v2.md` | 增：ports 填充、诊断码补齐、`NODE_NOT_ASSEMBLED`、`assembles_nodes` |
| `plans/2026-11-29-m2-internal-endpoints.md` | 增：目录 v2、graph edges carries |
| `plans/2026-11-29-m3-console-backend.md` | 增：快照表 0028、agent 上报/命令、`/inspect`、`/display`、直连退役 |
| `plans/2026-11-29-m4-editor-frontend.md` | 重写任务清单为本文 §6.1/6.2 |
| `plans/2026-11-29-m5-realtime-observability.md` | 增：agent SSE 中继 |
| `specs/2026-11-29-model-registry-console-integration-design.md` | §5.4 增交叉引用：`pipeline_inspect`/`pipeline_validate` 与 model-cards 共用 agent 命令与上报通道 |
| `docs/parameter-catalog.yaml` | 增 `nodes:` 与 `backends:` 展示段；同步 `scripts/validate_catalog_schema.py` 与漂移测试 |
| `specs/2026-10-23-s2s-deployment-parameter-platform-design.md` | §1.4 增六个统一术语与读写边界；§3.2.1 `ParamsView` 改为 Tab 形态（Pipeline / 服务 / 模型 / 参数）；增 §7.4「部署页 Tab 与关联入口」；机器列表入口见 §3.2.1 机器行 |
| `specs/2026-11-17-console-prototype-alignment-design.md` | §4.5 机器表：实例列改链接 + 「会话 pipeline」；§4.6 部署页改 Tab 结构（页首不设关联卡；原地改写，不留旧版） |
| `docs/scene/console-scene.md` | CON-04 增实例链接 / 会话 pipeline 用例；CON-05 增 Tab 与关联链路用例（§7 S11–S14） |
| `plans/2026-11-29-master-agent-channel-registry-node-editor.md` | 增 Task B7「关联链路与部署页 Tab 化」；B4 增检视器关联分区与路由上下文；Review Focus 增两行 |

### 6.6 关联链路改动清单（R24–R27）

| 层 | 文件 | 改动 | 依据 |
|---|---|---|---|
| console 后端 | `services/association_service.py`（**新增**） | `assocOf(db, machine_id, pipeline_name) -> Association`：读文档草稿 / 目录快照 / `service_registry` / `model_deployment` / `param_instance`，输出权威设计 §5.6.1 的结构；无内部 I/O 之外的副作用 | R27 |
| console 后端 | 实例查询服务（`services/machine_*` 中实例列表所在模块） | `default_instance(machine_id) -> instance_id \| None`：`state = ok` 且 `in_use` 最小，并列取 id 最小；无 ok 取第一个；无实例返回 `None` | R24 |
| console 后端 | `routers/pipeline.py`、机器/实例路由 | 既有响应增字段（**不新增端点**）：pipeline 草稿响应带 `machineId`、`baseUrl`（只读，来自注册信息）；实例列表带 `pipelineName`、`profile`（取自 `pipeline_engine_snapshot`） | R24 |
| 前端 | `views/MachinesView.vue` | 实例列 = 实例数 + 各实例链接；行操作增「会话 pipeline」（无实例时禁用并提示）；服务展开行 pipeline 服务增「会话 pipeline」「部署参数」 | R24 |
| 前端 | `views/PipelineView.vue` | 顶部工具行与画布之间不新增任何区块（**不放**关联关系图 / 上下文行 / 默认实例徽标 / 快捷按钮 / 跳转链路条）；路由查询串 ↔ 编辑器状态双向同步；实例选择器切换时同步 profile / pipeline / 机器 | R24 |
| 前端 | `components/pipeline/NodeInspector.vue` | 第七分区「关联」+「查看部署参数」原地展开 +「关联部署参数」跳转（§4.4） | R25 |
| 前端 | `components/association/AccessLegend.vue`（**新增**） | 五档读写边界图例（编辑器与部署页共用）；**不新增**链路条 / 关联关系图 / 上下文行组件（经确认不需要） | R26、R27 |
| 前端 | `views/DeployView.vue`（原 `ParamsView`） | 拆为四个子组件 `DeployPipelineTab` / `DeployServicesTab` / `DeployModelsTab` / `DeployParamsTab`，外层保留机器 chips、漂移/离线提示、KPI、Tab 条（**不放关联卡**）；Tab 与 `node_id` 过滤回写查询串 | R26 |
| 前端 | `router/index.ts` | `/console/pipeline`、`/console/deploy` 查询参数声明与容错（非法 `node_id` / `inst` 忽略） | R24、R26 |
| 前端 | `i18n/locales/{zh-CN,en-US}/*.ts` | `machines.pipe.*`、`association.*`、`access.*`、`deploy.tab.*`、`pipeline.assoc.*` 双语对齐 | R27 |

---

## 7. 验收场景

每个场景标注：前置 → 操作 → 期望 → 验证方式。

| # | 场景 | 期望 | 验证 |
|---|---|---|---|
| S1 | **加载草稿** | 进入 `/console/pipeline?profile=prod&instance_id=X`：加载所选 pipeline 的草稿（无草稿取 `live_version` 基线）；存在补丁草稿时弹 R4 合并/丢弃；v1 profile 弹升级预览；画布节点/边全部由文档与目录投影得到，文档中无 `position`/`edges` | vitest `project`/`normalize`；手工 |
| S2 | **选择实例或 node** | 选择实例后显示 agent 状态、引擎版本、目录来源徽标与 `spec_hash` 对账；选择节点后检视器展示 §4.2 全部分区；`not_instantiated` 节点有提示 | vitest `specHashDrift`；手工 |
| S3 | **拉取节点目录** | 「从 Agent 刷新」下发 `pipeline_inspect`，agent 回报 catalog/graph/engine_info；console 在无直连引擎的情况下返回 v2 目录；agent 离线时返回降级来源并提示 | pytest `test_pipeline_agent_sync.py`、`test_pipeline_inspect.py`；手工 |
| S4 | **添加挂接节点** | 在 `vad` 锚点 ➕ 仅出现允许 `vad.post` 的类型；`stt: none` 时 `speaker_diarization` 禁用并说明；新节点 `attach.point` 正确、id 合规且确定、默认值来自 schema | vitest `AnchorAddDrawer` 过滤、`suggestNodeId`、`defaultNodeDef` |
| S5 | **启用/禁用节点** | 切换 `enabled` 只改文档该字段；占位节点开关禁用；引擎未装配时出 `NODE_NOT_ASSEMBLED` warning | vitest `toggleNodeEnabled`；pytest 诊断 |
| S6 | **配置节点参数** | 表单字段、类型、choices、默认值、徽标、风险全部来自目录 v2 + 展示元数据；套用模板只写 schema 内键；`{env:...}` 显示「写入 .env」；非法 choices 本地即时标红 | vitest `nodeFormModel`、`applyTemplateToSettings`；手工 |
| S7 | **切换 backend** | 弹确认框列出保留/将丢弃/补默认值；确认后文档只含新 schema 的键；取消不变；切换后校验无 `PARAM_UNKNOWN` | vitest `planBackendSwitch`/`applyBackendSwitch`；pytest 引擎校验 |
| S8 | **校验诊断** | engine 模式经 agent 返回并显示 `via=agent`；agent 离线降级 runtime/structural 且 structural 禁发布；诊断 path 映射到节点红框与字段红行，可点击定位；warning 黄色不阻断 | pytest `validate` 调度；vitest `pathToNodeField` |
| S9 | **diff 查看** | 发布前 `POST /diff` 列出节点增删、backend 变更、settings 变更、`enabled` 翻转，逐项标注需重启/可热更；画布节点高亮 | vitest `diffHighlights`（既有）；手工 |
| S10 | **发布前检查** | 清单包含：结构/参数/组合校验结果、资源 warnings、目标引擎 `supported_schema` 与 `assembles_nodes`、与运行实例的节点级 diff、在途会话数、生效方式；`base_version` 不一致 409；确认后走现有发布链 | pytest `publish_document`（既有）；手工全链：切换 TTS backend → 关闭 diarization → 校验 → 发布重启 → `/v1/realtime` 对话正常（权威设计 M4 验收） |
| S11 | **机器列表 → 编辑器（带上下文）** | 机器行实例列列出全部 node 实例链接，行级「会话 pipeline」可点；点击后 URL 为 `/console/pipeline?node=<机器>&pipeline=<实例上报>&inst=<默认实例>&sel=vad`；进入后顶栏实例 / pipeline / profile 选择器与 URL 一致，页首无上下文行 / 默认实例徽标 / 快捷按钮 / 跳转链路条；默认实例 = `ok` 且 `in_use` 最小（并列 id 最小）；点击实例 `s2s-a1-3`（legacy）进入即提示升级；无实例机器按钮禁用并提示；刷新页面上下文保持 | vitest `defaultInstance`、`parseHashCtx`、`pipeHref`；浏览器手工：三台机器各点一次，核对 URL 与顶栏选择器 |
| S12 | **服务节点 → 查看部署参数** | 选中 `stt`：关联分区显示模型 `qwen3-asr-1.7b-hf`、部署参数 2 个、实例与 `base_url`；「查看部署参数」原地展开五列表，草稿值可编辑且与上方表单联动，实例实际值列只读；每行标注生效方式与读写边界；选挂接节点 `diarization` 显示「未在模型注册表登记」而非报错 | vitest `assocOf().modelsOf / paramsOf`；浏览器手工 |
| S13 | **服务节点 → 关联部署参数** | 点「关联部署参数」URL 为 `/console/deploy?node=<机器>&tab=params&node_id=stt&inst=<实例>&pipeline=<name>`；落点为「参数」Tab，仅显示 STT 参数组并带「已按服务节点 stt 过滤」标签；「全部服务节点」回到全量；两个页面顶部均无关联关系图 / 跳转链路条 / 上下文行区块；后退回到编辑器且选中节点不变 | vitest `deployHref`、`nodeParamGroup`；浏览器手工 |
| S14 | **部署页 Tab 与行内跳转** | 四个 Tab 内容与读写边界符合权威设计 §5.6.4，页首不出现「关联关系」区块；切 Tab / 改过滤回写查询串；Pipeline / 服务 Tab 行「在编辑器打开」→ 编辑器选中对应节点（无 `sel` 时落 Pipeline Tab，带 `sel` 时落服务节点）；顶栏实例选择器切换到 `s2s-a2-2` → pipeline 同步为 `canary`、机器为 `node-a02`；非法 `node_id` / 他机 `inst` 被忽略不报错；zh-CN / en-US 无裸 key | vitest `assocOf` 容错用例；浏览器手工 + `i18n` key 对齐测试 |

---

## 8. 风险

| 风险 | 缓解 |
|---|---|
| 引擎尚未装配 `nodes:`（G4） | `assembles_nodes` 能力位 + `NODE_NOT_ASSEMBLED` warning，如实呈现；装配属 M1 引擎工作，不由编辑器掩盖 |
| agent 命令轮询延迟影响校验体验 | 等待上限 10s 后降级 runtime；目录/运行图走快照，不阻塞画布 |
| 目录 v2 字段在旧引擎缺失 | console 对缺失字段按"降级来源"返回并提示升级引擎；前端不提供硬编码兜底拓扑 |
| 多 pipeline 共享 block | 切换 backend/参数时提示"该 block 被N 个 pipeline 引用" |
| SSE 经 agent 中继引入延迟与丢帧 | 攒批窗口 200 ms 上限、`turn` 帧满 64 即发；中继队列有界并按权威设计优先级丢弃且计数；重连/重放/gap 语义不变；前端标注 `via=agent` |

---

## 9. 已确认决策（2026-11-29）

1. **SSE 指标流必须经 agent**（§3.4）：console 直连订阅 `/internal/metrics/stream` 移除，agent 批量转发；与注册管理方案 R2「零直连」完全一致。
2. **诊断码命名**（G10）：保留已实现名 `COMPOSITION_DIARIZATION_NEEDS_STT`；权威设计 §3.4 表格与 §3.4 末条中的 `NODE_NEEDS_STT` 已改名，其余未实现码按 §6.4 补齐。
3. **权威设计文档只追加不改写**：已在权威设计追加 §0.2「三轮修订 R11–R23」记录表；除第 2 条经确认的改名外，原条款一律不动。
4. **关联链路（四轮修订 R24–R27，2026-11-29）**：三页共用 `assocOf` 一份关联事实；上下文只走路由查询串；默认 node 实例 = `ok` 且在途会话最少；
   编辑器「查看部署参数」为原地展开、「关联部署参数」为跳转；部署页采用 Pipeline / 服务 / 模型 / 参数 四 Tab，**两个页面顶部都不设关联关系图 / 跳转链路条 / 上下文行 / 默认实例徽标 / 快捷按钮**（经确认不需要；编辑器顶部只保留既有工具行，关联信息见检视器「关联」分区与部署页各 Tab）；
   术语按权威设计 §5.6.0 全仓统一，读写边界五档图例全站一致。已在权威设计追加 §0.3 与 §5.6，原条款不改写。

## 10. 与注册管理实现计划的关系

本修订与 `plans/2026-11-29-model-registry-console-integration.md` 共用 agent 基础设施（machine token 鉴权、`param_machine_command` 队列、`/agent/commands/{id}/report` 回执、digest 比对触发上报）。建议实施顺序：先落共享 agent 通道（两方案的命令类型、上报端点、快照表），再做各自上层（注册管理 Task 3–6、本修订的编辑器改造）。对应计划文档的更新见 §6.5，待批准后执行。
