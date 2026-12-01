# 2026-11-30 部署参数页重构（DeployView 对齐原型）设计

## 1. 意图与背景

将 `console/frontend/src/views/DeployView.vue` 改造为与原型
`console/design/console-refactor-demo.html#/deploy` 完全对齐的「部署参数」页：

- 左侧菜单名称改为「部署参数」；
- 页面结构改为：机器选择条（chips，带分页）→ 4 KPI → Tab 条
  （Pipeline / 服务 / 模型 / 参数）→ Tab 内容；
- 按「机器 1→N pipeline、pipeline 1→N 服务/模型、pipeline 1→1 参数集、
  参数可同时关联 pipeline 与模型、模型 1→N 参数」的数据关系展示每台机器
  的实际部署详情；
- 支持「pipeline agent 拉取」：选中某个 pipeline 后，从其所在机器的 agent
  真实拉取该 pipeline 的全部信息（模型、服务、全部参数配置）。

## 2. 目标 / 非目标 / 反目标

### 目标

1. 菜单与页面标题改为「部署参数」（`i18n/locales/zh-CN/nav.ts` 的
   `deploy`、`deploy.ts` 的 `pageTitle`）。
2. DeployView 重构为原型四 Tab 结构，样式与原型一致（卡片、chips、tabbar、
   KPI 网格、表格、tag/badge）。
3. 机器选择条支持分页（后端分页）。
4. Pipeline Tab：机器上注册的 node 实例（只读）+ pipeline 文档结构卡。
5. 服务 Tab：pipeline 投影出的服务节点（主干 + 挂接），含关联模型、参数数、
   运行态，行内可跳编辑器 / 参数 Tab。
6. 模型 Tab：机器 × 服务 × 模型卡（agent 采集的启动参数只读）+「从 Agent 拉取」入口。
7. 参数 Tab：智能设置 / 模板 / 场景面板（复用现有组件）+ 部署栈 + 参数组 +
   既有下发/回滚/草稿能力。
8. agent 拉取：真实经 machine_command 队列下发命令并等待 agent 回执，
   超时/离线明确降级，绝不本地编造。
9. 一致性验证：与原型逐 Tab 对照，数据关系正确、拉取可用、分页可用。

### 非目标

- 不改 Pipeline 编辑器、模板管理、智能设置、机器管理页本身的逻辑。
- 不引入新的数据模型表（复用现有 BasInstance / machine_command / 快照机制）。
- 不做 agent 侧新命令类型（复用 `machine_diagnose`）。

### 反目标

- console 直连引擎（违反「一切经 agent」架构红线）。
- 拉取失败时用本地数据冒充 agent 结果。

## 3. 约束

- 遵循仓库 AGENTS.md：不改发布元数据；测试先行于合并。
- 后端响应统一 `ok()` 包装；权限：只读查询沿用
  `require_permission("console:machine:query")`；**pull 端点触发 agent 命令**，
  权限为 `require_permission("console:machine:operate")`（与 `/commands`、
  `/test` 一致）。
- 前端沿用现有技术栈：Vue 3 `<script setup lang="ts">` + vue-i18n + Pinia store +
  viewmodel 模式（`views/deploy.viewmodel.ts`）。
- 密钥类参数在 agent 侧已掩码（`SECRET_KEY` 正则），console 只透出。

### agent 采集是机器级的，如实标注为已知原型偏差

agent 的数据真源是本机唯一的 `target_yaml`
（`pipeline_inspect.collect_pipeline_deployment` 返回整机的
`{block: model}` + 平铺 params），无法把一条采集结果精确归属到
某一个 pipeline 实例。**选 A**：UI 端如实标注为「本机部署快照」。
单实例机器视为该实例的数据；多实例机器在 Pipeline / 模型 / 参数 Tab
顶部明确提示「机器级采集，含 N 个实例共享」，绝不伪造实例级归属。
这是「绝不编造」红线的直接边界。

## 4. 方案对比（已在对话中定案）

### 决策 ①：agent 拉取实现深度

| 方案 | 说明 | 取舍 | 结论 |
|------|------|------|------|
| A. 真拉取（选定） | 新增 console 端点，经 machine_command 下发 `machine_diagnose`，`command_waiter` 等回执后返回聚合结果 | 数据真实；超时降级；复用既有命令通道，agent 侧零改动 | ✅ |
| B. 组装已有数据 | 前端拼装快照 + 上报数据 | 零后端改动，但非实时拉取，不符合需求 3 | ❌ |

### 决策 ②：机器条分页

| 方案 | 说明 | 取舍 | 结论 |
|------|------|------|------|
| A. 后端分页（选定） | `GET /machines` 加 `page/page_size`，前端 chips 条加页码切换 | 机器多时省流量；保持响应结构向后兼容 | ✅ |
| B. 前端分片 | 不动后端，前端切片 | 实现最快，但全量传输 | ❌ |

## 5. 数据关系设计（权威口径）

```
machine (BasMachine)
  1 ─→ N  pipeline 实例 (BasInstance.machine_id 绑定)
pipeline (实例，profile = 文档名，如 prod)
  1 ─→ N  服务节点（pipeline 文档 trunk + attach 投影；agent 侧 block：stt/llm/tts/vad…）
  1 ─→ N  模型（block → model，agent 采集 snapshot.models）
  1 ─ 1   参数集（snapshot.params 中 pipelines.* / runtime.* 平铺键）
  参数集内同一参数（如 model_name / voice）可同时关联 pipeline 与模型
  1 ─→ N  参数（block settings 平铺键）
```

前端 viewmodel（`deploy.viewmodel.ts` 扩展）负责把拉取结果映射为上述关系：

- 服务 = `deployment.runtime` / `params` 的 block 前缀去重 + pipeline 文档 trunk/attach；
- 模型 = `pipeline.models`（block → model 名）；
- 模型的参数 = 该 block 前缀下的平铺键；
- pipeline 的参数 = `pipelines.*` / `runtime.*` 平铺键；
- 共享参数 = 同时出现在 pipeline 参数集与模型 block 参数中的键名（如
  `model_name`、`voice`），在 UI 上以「pipeline+模型」双标签标注。

## 6. 详细设计

### 6.1 后端

#### a. 机器分页（`routers/bas_machines.py` + `services/bas_machine_service.py`）

```python
@router.get("")
def list_bas_machines(db, user, cluster: str | None = None,
                      page: int = 1, page_size: int = 0):
    # page_size=0 → 全量（兼容既有调用）；page_size>0 → 切片
    # 响应：{"machines": [...], "total": n, "page": page, "page_size": page_size}
```

- `page` 从 1 起；`page_size` 上限 100，非法值回退全量；
- service 层加 `list_bas_machines(db, cluster, page=1, page_size=0)`，
  排序保持现有顺序（machine_id 升序），切片后返回。

#### b. pipeline agent 拉取端点（`routers/bas_machines.py` 新增）

```
POST /api/v1/machines/{machine_id}/pipelines/{instance_id}/pull
权限：console:machine:operate
```

- 校验：机器存在；`BasInstance.instance_id == instance_id` 且
  `machine_id` 与路径一致（实例不在该机器 → 404）。**agent 采集为机器级**，
  `instance_id` 仅作权限校验与 UI 关联锚点，结果如实标注为
  「本机部署快照」（见 3 节已知原型偏差）。
- 实现：`machine_command_service.issue(db, machine_id, "machine_diagnose")`
  → `command_waiter.command_waiter.wait(command_id, timeout_s=30)`。
- 回执即 `machine_diagnose` 聚合结果，包含：
  `connectivity` / `pipeline{models, params, vram_gb}` /
  `deployment{runtime, declared}` / `resources` / `digest` / `errors` /
  `reported_kinds`（catalog/graph/engine_info 已由 agent 经
  `/agent/pipeline/report` 落库到 `PipeEngineSnapshot`）。
- 降级：超时（`command_waiter` 返回 None）→ `{"ok": false, "degraded": true,
  "reason": "agent_timeout"}`；agent 回执 `ok=false` → 透传 error。
  绝不返回伪造数据。
- 不落库：v1 不落机器测试/诊断表（`bas_machine_test_service` 的
  `apply_diagnostics`），结果直接回 UI，命令本身已有审计。与机器测试
  页的数据同步留作后续，避免范围膨胀。
- 响应额外附 `snapshot` 字段：`pipe_agent_sync_service` 已落库的
  catalog/graph/engine_info 摘要（引擎版本、digest、generated_at），
  供 Pipeline Tab 的文档结构卡使用。

#### c. 测试

- `tests/unit/test_bas_machine_service.py`：分页切片 / 非法参数回退全量。
- `tests/integration/test_machines_pipeline_pull.py`：
  - 实例不在该机器 → 404；
  - 命令下发成功、waiter 返回回执 → 200 聚合结果；
  - waiter 超时 → degraded 结构（不 5xx）。
  沿用 `test_machine_command_api.py` 的 monkeypatch 手法。

### 6.2 前端

#### a. API 层

- `api/machines.ts`：`listMachines` 加可选 `{ page?, pageSize?, cluster? }`，
  返回类型加 `page/pageSize`。
- `api/machineConfig.ts`：新增
  `pullPipeline(machineId, instanceId): Promise<PullResult>`，
  `PullResult` 含 `pipeline / deployment / resources / snapshot / degraded / reason`。

#### b. 组件结构（全部落在 `views/DeployView.vue` + `components/deploy/*` 新组件）

```
DeployView.vue
├─ MachinePager（新，components/deploy/MachinePager.vue）
│    chips（状态点 + machineId + 平台）+ 分页控件（上一页/下一页/页码/每页条数）
├─ KPI 网格（4 项：参数行/漂移、运维参数、热更参数、当前场景）
├─ Tab 条（pipeline | services | models | params，hash query `tab` 持久化）
├─ Tab Pipeline（新，DeployPipelineTab.vue）
│    实例表（只读：实例 ID/状态/占用/profile/base_url/引擎版本/漂移 + 打开编辑器/查看参数）
│    + pipeline 文档结构卡（pipeline 名 tags、主干顺序、挂接列表）
├─ Tab Services（新，DeployServicesTab.vue）
│    服务节点表（主干/挂接、实现 backend、挂接点、启停、失败策略、
│    关联模型链接、参数数、运行态、行内动作）
│    + 读写边界图例（只读/可编辑/校验+发布/重启/热更）
├─ Tab Models（新，DeployModelsTab.vue）
│    机器 × 服务 × 模型表（模型/服务/类型/采集时间/启动参数/校验状态/动作）
│    + 「从 Agent 拉取」按钮（调 pullPipeline，成功后刷新各 Tab 数据源，
│    显示拉取时间与降级提示）
├─ Tab Params（DeployParamsTab.vue）
│    SmartSettingsPanel + TemplatePanel + TemplateSelectBar + 场景 chips（复用）
│    + 部署栈卡（kv：机器/版本/部署时间/配置来源/GPU/状态/最近下发 + 下发/回滚/存草稿）
│    + 参数组表 + 分组 chips + 既有参数表（按 stage 卡片、草稿编辑、漂移行高亮）
└─ 日志卡（保留现有 LogPanel + LogAnalysisCard，挂在参数 Tab 底部）
```

- 状态与跳转沿用 `route.query`（`machine`、`tab`、`node_id`、`inst`、
  `pipeline`），watch 同步，与原型 hash 语义一致。
- 实例 → pipeline 文档 profile 缺省 `prod`，支持 `route.query.pipeline`
  覆盖（与原型 `deployPipeline || 'prod'` 同语义）；Pipeline 文档
  trunk/attach 投影据此取数。
- Tab 初始数据源（拉取前）：实例/文档 = `pipeline/catalog + graph + instances`；
  **模型/服务** = `GET /machines/{id}/workloads`（agent 已按
  `enrich_workload` 补模型+参数，是机器 × 服务 × 模型的真实部署行，
  不是注册表级 models store）；参数沿用 `machineConfigApi.view/drift/draft`；
  拉取结果到达后覆盖模型 Tab 的只读列，**不合并**初始数据（以 agent 为准）。
- 服务 Tab「运行态」列：优先取引擎快照 graph
  （`pipe_agent_sync_service` 落库到 `PipeEngineSnapshot.graph`）的节点态，
  取不到统一显示 `not_instantiated`（不猜、不伪造）。
- 编辑器跳转（原型「在编辑器打开」带节点定位）：**PipelineView.vue 只读
  `profile` + `instance_id` 两个 query，没有 node 定位参数，且编辑器属
  非目标**。行内动作降级为「跳编辑器顶层（带 profile + instance_id）」，
  作为已知原型偏差记录。

#### c. viewmodel（`views/deploy.viewmodel.ts` 扩展）

- `pipelineRows(state)`：实例行投影；
- `serviceRows(assoc)`：trunk + attach 投影（与原型 `assocOf` 同构：
  文档 trunk/attach × backend paramSchema × settings）；
- `modelRows(pull)`：`pull.pipeline.models` → {block, model, params}；
- `pipelineParams(pull)` / `modelParams(pull, block)` / `sharedParamKeys(pull)`：
  实现第 5 节的数据关系与共享参数标注；
- `rowTone` 等既有函数保留复用。

#### d. i18n

- `zh-CN/nav.ts`：`deploy: '部署参数'`；
- `zh-CN/deploy.ts`：`pageTitle: '部署参数'`，新增各 Tab / 列 / 拉取相关键
  （对齐原型 `deploy.tab.*`、`assoc.*`、`agent.*` 文案）；en locale 同步。

#### e. 测试

- viewmodel 单测（vitest）：服务/模型/参数/共享参数映射、分页 chips 状态；
- `vue-tsc` + 既有 lint 通过；
- 浏览器验证（browser-use）：与原型逐 Tab 对照布局与交互、
  分页切换、拉取按钮（后端离线时显示降级提示）。

## 7. 验证清单（完成定义）

1. 菜单显示「部署参数」，页面标题一致。
2. 四 Tab 与原型结构/样式一致；机器条分页可用（切页、每页条数、总数）。
3. Pipeline Tab：实例表 + 文档卡与原型一致，跳转编辑器/参数可用。
4. 服务 Tab：主干 + 挂接行齐全，模型/参数计数正确（1→N 关系成立）。
5. 模型 Tab：机器 × 服务 × 模型行成立，参数为只读 agent 采集值。
6. 参数 Tab：pipeline 参数集 1→1，共享参数有双标签，草稿/下发/回滚不回归。
7. 「从 Agent 拉取」：选中 pipeline 后点击 → 真实命令下发 → 回执刷新数据；
   agent 超时显示降级提示，不伪造数据。
8. 后端 pytest 新增用例全绿；前端 vitest + vue-tsc 全绿。

## 8. 交给实现者的裁量点

- Tab 子组件的文件粒度（可合并为一个 DeployTabs.vue，也可按上节拆分）；
- 分页控件样式细节（沿用 chips 风格即可）；
- 拉取中/降级提示的具体文案措辞；
- `page_size` 默认值（建议 20）。
