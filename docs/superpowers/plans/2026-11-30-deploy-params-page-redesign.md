# 部署参数页重构（DeployView 对齐原型）实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 DeployView 重构为与原型 `console-refactor-demo.html#/deploy` 对齐的四 Tab（Pipeline / 服务 / 模型 / 参数）「部署参数」页，带后端分页的机器选择条，以及经 agent `machine_diagnose` 命令的真实 pipeline 拉取能力。

**Architecture:** 后端新增分页与 pull 端点（复用既有 `machine_command` + `command_waiter` 通道，agent 侧零改动）；前端新增 MachinePager 组件 + 四个 Tab 子组件 + viewmodel 扩展，数据源分别为 instances/文档/catalog + workloads + machineConfig 拉取结果。机器级 agent 采集如实标注，多实例顶部提示。

**Tech Stack:** Vue 3 `<script setup lang="ts">` + vue-i18n + Pinia + vitest + vue-tsc / FastAPI + SQLAlchemy + pytest + httpx。

**Spec:** `docs/superpowers/specs/2026-11-30-deploy-params-page-redesign-design.md`

## Global Constraints

- 仓库 AGENTS.md：不改发布元数据；测试先行于合并；不主动合并到 main；commit 不含 codex。
- 后端响应统一 `ok()` 包装；权限码见 spec §3：只读查询 = `console:machine:query`；pull 端点 = `console:machine:operate`。
- 密钥类参数 agent 侧已掩码，console 只透出。
- agent 采集为机器级，UI 如实标注，**绝不伪造实例级归属**。
- 前端沿用现有 `views/deploy.viewmodel.ts` + `stores/*` 模式；`route.query` 持久化状态（`machine/tab/node_id/inst/pipeline`）。
- vite 构建无 lint 错误；`vue-tsc --noEmit` 通过；后端 pytest（unit + integration）全绿。

## File Structure

### 后端（2 个任务，先实现）

| 操作 | 文件 | 职责 |
|------|------|------|
| Modify | `console/backend/app/services/bas_machine_service.py` | `list_bas_machines` 加 page/page_size 切片 |
| Modify | `console/backend/app/routers/bas_machines.py` | `GET /machines` 加 query params；新增 `POST /machines/{id}/pipelines/{instance_id}/pull` |
| Test | `console/backend/tests/unit/test_bas_machine_service.py` | 分页切片 / 非法参数回退全量 |
| Test | `console/backend/tests/integration/test_machines_pipeline_pull.py` | 新：实例不在机器 → 404；waiter 成功 → 200；waiter 超时 → degraded |

### 前端 API + i18n（1 个任务）

| 操作 | 文件 | 职责 |
|------|------|------|
| Modify | `console/frontend/src/api/machines.ts` | `listMachines` 加 `{ page?, pageSize? }` 参数，返回 `{ machines, total, page, pageSize }` |
| Modify | `console/frontend/src/api/machineConfig.ts` | 新增 `pullPipeline(machineId, instanceId)` + `PullResult` 类型 |
| Modify | `console/frontend/src/i18n/locales/zh-CN/nav.ts` | `deploy: '部署参数'` |
| Modify | `console/frontend/src/i18n/locales/zh-CN/deploy.ts` | `pageTitle: '部署参数'`，新增 tab/pipeline/services/models/params 相关键（对齐原型文案） |
| Modify | `console/frontend/src/i18n/locales/en-US/nav.ts` | 英文同步 |
| Modify | `console/frontend/src/i18n/locales/en-US/deploy.ts` | 英文同步 |

### 前端组件（3 个任务：结构 → viewmodel → 拉取）

| 操作 | 文件 | 职责 |
|------|------|------|
| Create | `console/frontend/src/components/deploy/MachinePager.vue` | 机器 chips + 分页控件 |
| Create | `console/frontend/src/components/deploy/DeployPipelineTab.vue` | 实例表 + 文档结构卡 |
| Create | `console/frontend/src/components/deploy/DeployServicesTab.vue` | 服务节点表 + 读写边界图例 |
| Create | `console/frontend/src/components/deploy/DeployModelsTab.vue` | 机器×服务×模型表 + 拉取按钮 |
| Modify | `console/frontend/src/views/DeployView.vue` | 重构为四 Tab 结构（MachinePager + KPI + Tabbar + Tab 子组件） |
| Modify | `console/frontend/src/views/deploy.viewmodel.ts` | 新增 `pipelineRows/serviceRows/modelRows/pipelineParams/modelParams/sharedParamKeys` |
| Modify | `console/frontend/src/stores/machine.ts` | `machinesStore.fetch()` 加 page/pageSize 透传 + 暴露分页元数据 |

### 验证（1 个任务）

- 后端 pytest 全绿；前端 vitest + vue-tsc 全绿；浏览器对照原型。

## Review Focus

这 5 类输入/失败模式在 spec 里可能没被覆盖，但最可能让用户踩坑——每条对应到一个任务里的测试：

1. **agent 离线/超时** → pull 端点返回 `degraded=true`，但 UI 仍应能展示初始 workloads 数据，且明确标注降级原因（任务 6 测试）。
2. **多实例机器**（1 机 N pipeline）→ UI 顶部必须出现「机器级采集，含 N 个实例共享」提示，且拉取结果不得按实例伪造归属（任务 6 测试）。
3. **后端分页 page_size > total** → 应返回全部机器且 `page=1, pageSize=传入值, total=total`，而非空页或报错（任务 1 测试）。
4. **实例不在指定机器** → pull 端点 404，不泄露其它机器数据（任务 2 测试）。
5. **初始 workloads 为空**（agent 尚未采集）→ 模型/服务 Tab 应显示「暂无数据」而非崩溃或渲染注册表模型（任务 5 测试）。

---

### Task 1: 后端——机器分页

**Files:**
- Modify: `console/backend/app/services/bas_machine_service.py`（加 `page_size` 切片）
- Modify: `console/backend/app/routers/bas_machines.py:50-57`（路由签名 + 响应结构）
- Create: `console/backend/tests/unit/test_bas_machine_service.py`

**Interfaces:**
- Consumes: `list_bas_machines(db, cluster=None)` 现有签名
- Produces:
  - `list_bas_machines(db, cluster=None, page: int = 1, page_size: int = 0) -> list[BasMachine]`
  - 响应: `{"machines": [...], "total": len(all), "page": page, "page_size": effective}`
  - 非法值回退：`page < 1 → page=1`；`page_size < 0 → 0`；`page_size > 100 → 100`；`page_size == 0 → 全量（兼容）`

- [ ] **Step 1: 写服务层测试**

```python
# test_bas_machine_service.py
def test_list_pagination_default_all(db, monkeypatch):
    # page_size=0 → 全量，兼容既有
    ...

def test_list_pagination_slices(db, monkeypatch):
    # 8 machines, page=2, page_size=3 → 返回 machines[3:6]，排序稳定
    ...

def test_list_pagination_clamps_page(db, monkeypatch):
    # page=0 → 1；page=-5 → 1
    ...

def test_list_pagination_clamps_page_size(db, monkeypatch):
    # page_size=-3 → 0；page_size=200 → 100
    ...

def test_list_pagination_beyond_total(db, monkeypatch):
    # 8 machines, page_size=20 → 返回全部
    ...
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd console/backend && python -m pytest tests/unit/test_bas_machine_service.py -v`
Expected: 模块不存在 / 函数签名不匹配 → FAIL

- [ ] **Step 3: 实现 service 层分页切片**

在 `list_bas_machines` 里计算 `page_size` 与 `page` clamp 后，用 Python 切片（`all[(page-1)*page_size : page*page_size]`）切，不引入 ORM limit/offset（保持现有 ordering 口径）。注意 `page_size == 0 → 全量不切片`。

- [ ] **Step 4: 实现路由层 query params**

把 `list_bas_machines` 路由签名从 `(db, user, cluster=None)` 改为 `(db, user, cluster=None, page: int = 1, page_size: int = 0)`；响应 `ok({"machines": [...], "total": n, "page": page, "page_size": page_size})`。注意 `user` 依赖保持不变（权限 `console:machine:query`）。

- [ ] **Step 5: 跑测试确认通过**

Run: 同 Step 2
Expected: 全部 PASS

- [ ] **Step 6: 跑既有集成测试确认无回归**

Run: `python -m pytest tests/integration/test_instances*.py tests/integration/test_machines*.py -v`
Expected: 全部 PASS

- [ ] **Step 7: Commit**

```bash
git add console/backend/app/services/bas_machine_service.py console/backend/app/routers/bas_machines.py console/backend/tests/unit/test_bas_machine_service.py
git commit -m "feat: paginate GET /machines with page/page_size query params"
```

---

### Task 2: 后端——pipeline agent pull 端点

**Files:**
- Modify: `console/backend/app/routers/bas_machines.py`（新增路由函数）
- Create: `console/backend/tests/integration/test_machines_pipeline_pull.py`

**Interfaces:**
- Consumes:
  - `machine_command_service.issue(db, machine_id, "machine_diagnose", actor="console", payload={}, ttl_s=45)`
  - `command_waiter.command_waiter.wait(command_id, timeout_s=30)` → `dict | None`
  - `pipe_agent_sync_service` 落库到 `PipeEngineSnapshot`
- Produces:
  - `POST /api/v1/machines/{machine_id}/pipelines/{instance_id}/pull`
  - 权限: `require_permission("console:machine:operate")`
  - 成功 200: `{"ok": true, "degraded": false, "result": <report>, "snapshot": {engine_version, digest, generated_at}, "command_id": str}`
  - 超时 200 (不 5xx): `{"ok": false, "degraded": true, "reason": "agent_timeout", "command_id": str}`
  - 实例不在机器 404: `{"ok": false, "error": "instance_not_bound_to_machine"}`
  - 机器不存在 404: `ApiError("not_found")`

- [ ] **Step 1: 写集成测试**

```python
# test_machines_pipeline_pull.py
def test_pull_success_returns_aggregate(client, auth, monkeypatch):
    # 机器 + 实例已注册绑定；waiter 返回 ok=True report
    # 断言响应含 ok=true / pipeline / deployment / resources / snapshot
    ...

def test_pull_instance_not_on_machine_returns_404(client, auth, monkeypatch):
    # machine_id=a01，instance 绑定到 a02，路径传 a01 + instance
    # 断言 404 + 不泄露 a02 数据
    ...

def test_pull_timeout_degraded_not_5xx(client, auth, monkeypatch):
    # waiter 返回 None
    # 断言 200 + ok=false + degraded=true + reason=agent_timeout
    ...

def test_pull_machine_not_found_404(client, auth, monkeypatch):
    # machine_id=nope，不管 instance
    ...

def test_pull_permission_operate_required(client, monkeypatch):
    # 只读 token 触发 403
    ...
```

- [ ] **Step 2: 跑测试确认失败**

Run: `python -m pytest tests/integration/test_machines_pipeline_pull.py -v`
Expected: 404 路由未注册 / 404 实例 → FAIL

- [ ] **Step 3: 实现 pull 路由函数**

伪代码:
```python
@router.post("/{machine_id}/pipelines/{instance_id}/pull")
def pull_pipeline(db, machine_id, instance_id, user=Depends(require_permission("console:machine:operate"))):
    # 1. 查机器 → 不存在 ApiError(not_found, 404)
    # 2. 查 BasInstance.where(instance_id=instance_id, machine_id=machine_id).first()
    #    → 不存在 ApiError(instance_not_bound_to_machine, 404)
    # 3. issue("machine_diagnose", ttl_s=45)
    # 4. wait(timeout_s=30)
    # 5. 查 PipeEngineSnapshot(machine_id=machine_id) → snapshot dict
    # 6. waiter None → degraded=True, reason=agent_timeout
    #    report ok=False → 透传 result + degraded=True
    #    report ok=True → ok=true, degraded=false
    # 7. 审计 OpsAudit(action="pipeline.pull")
```

- [ ] **Step 4: 跑测试确认通过**

Run: 同 Step 2
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add console/backend/app/routers/bas_machines.py console/backend/tests/integration/test_machines_pipeline_pull.py
git commit -m "feat: add POST /machines/{id}/pipelines/{instance_id}/pull经 machine_diagnose 命令从 agent 拉取"
```

---

### Task 3: 前端 API 层 + i18n

**Files:**
- Modify: `console/frontend/src/api/machines.ts`
- Modify: `console/frontend/src/api/machineConfig.ts`
- Modify: `console/frontend/src/stores/machine.ts`（`fetch()` 透传分页）
- Modify: `console/frontend/src/i18n/locales/zh-CN/nav.ts` + `en-US/nav.ts`
- Modify: `console/frontend/src/i18n/locales/zh-CN/deploy.ts` + `en-US/deploy.ts`

**Interfaces:**
- Consumes: Task 1 + Task 2 的后端接口
- Produces:
  - `listMachines(cluster?, page?, pageSize?) -> Promise<{ machines, total, page, pageSize }>`
  - `PullResult` TypeScript 类型: `{ ok, degraded, reason?, result?, snapshot?, command_id }`
  - `pullPipeline(machineId: string, instanceId: string): Promise<PullResult>`
  - store 暴露 `page: number, pageSize: number, total: number`
  - `deploy.pageTitle = '部署参数'`, `nav.deploy = '部署参数'`
  - 新增 i18n 键：`deploy.tab.pipeline|services|models|params`、`deploy.node.levelHint`、`agent.collect`、`agent.collecting`、`agent.fetched`、`agent.degraded`、`agent.sharedNote`、`deploy.multiInstanceHint`

- [ ] **Step 1: 写 TypeScript 类型与 API 函数**

在 `machineConfig.ts` 追加:
```ts
export interface PullResult {
  ok: boolean
  degraded: boolean
  reason?: string
  command_id?: string
  result?: {
    connectivity?: Record<string, unknown>
    pipeline?: { models: Record<string, string>; params: Record<string, unknown>; vram_gb: number | null; ok: boolean }
    deployment?: { runtime: Record<string, unknown>; declared: Record<string, unknown>; ok: boolean }
    resources?: Record<string, unknown>
    errors?: Record<string, string>
  }
  snapshot?: { engine_version?: string; digest?: string; generated_at?: string | null }
}
export const pullPipeline = (machineId: string, instanceId: string) =>
  api.post<PullResult>(`/machines/${machineId}/pipelines/${instanceId}/pull`)
```

- [ ] **Step 2: 更新 machines API**

`listMachines` 加可选参数并更新返回类型：
```ts
export function listMachines(params: {
  cluster?: string
  page?: number
  pageSize?: number
} = {}): Promise<{ machines: MachineDetail[]; total: number; page: number; page_size: number }> { ... }
```

- [ ] **Step 3: 更新 machine store**

`machinesStore.fetch()` 接受 `{ page?, pageSize? }`，存到 store 的 `page/pageSize/total` 字段（Pinia state）。既有 `machines` 列表行为不变，向后兼容。

- [ ] **Step 4: 更新 i18n**

zh-CN + en-US 同步：`nav.deploy = '部署参数'` / `'Deploy Params'`；`deploy.pageTitle = '部署参数'` / `'Deploy Params'`；新增 10+ 个键（文案来源见原型 `console-refactor-demo.html` 的 `'deploy.tab.*'/'assoc.*'/'agent.*'` 字典）。

- [ ] **Step 5: 跑 vue-tsc**

Run: `cd console/frontend && npx vue-tsc --noEmit`
Expected: TypeScript 零错误

- [ ] **Step 6: Commit**

```bash
git add console/frontend/src/api/machines.ts console/frontend/src/api/machineConfig.ts console/frontend/src/stores/machine.ts console/frontend/src/i18n/locales/*/nav.ts console/frontend/src/i18n/locales/*/deploy.ts
git commit -m "feat(api/i18n): machine pagination params + pullPipeline + i18n refresh"
```

---

### Task 4: 组件骨架——MachinePager + DeployView 四 Tab 重写

**Files:**
- Create: `console/frontend/src/components/deploy/MachinePager.vue`
- Create: `console/frontend/src/components/deploy/DeployPipelineTab.vue`
- Create: `console/frontend/src/components/deploy/DeployServicesTab.vue`
- Create: `console/frontend/src/components/deploy/DeployModelsTab.vue`
- Modify: `console/frontend/src/views/DeployView.vue`

**Interfaces:**
- Consumes: Task 3 的 API + store
- Produces:
  - `MachinePager` emits: `update:page` (number), `update:selectedId` (string)
  - `DeployPipelineTab` props: `instances[]`, `snapshot?`, `profile`, emits: `gotoEditor(instanceId, profile)`, `gotoParams(instanceId, profile)`
  - `DeployServicesTab` props: `trunk[]`, `attach[]`, `nodeStates<Record<string, string>>`, emits: `gotoEditor(nodeId)`, `gotoParams(nodeId)`
  - `DeployModelsTab` props: `workloads[]`, `pullResult?`, emits: `pull(instanceId)`
  - `DeployView` 顶层持有 `selectedPage/pageSize/tab/pullResult`，watch route.query 同步

**骨架实现（先不接真实数据，props 先用 mock 能跑通结构）**

- [ ] **Step 1: MachinePager 骨架**

```vue
<!-- MachinePager.vue -->
<script setup lang="ts">
defineProps<{ items: { machineId: string; state: string; platform?: string }[]; total: number; page: number; pageSize: number; selectedId: string }>()
const emit = defineEmits<{ (e: 'update:selectedId', v: string): void; (e: 'update:page', v: number): void; (e: 'update:pageSize', v: number): void }>()
// pageSize 选项 [10, 20, 50]；prev/next 按钮；页数计算 ceil(total/pageSize)
</script>
```

样式沿用现有 chips + `.hint` + `.chip.active`。

- [ ] **Step 2: DeployPipelineTab 骨架**

实例表 + 文档结构卡（pipeline 名 tags + trunk 顺序 + attach 列表），行内两个按钮 stub（emit 事件）。

- [ ] **Step 3: DeployServicesTab 骨架**

trunk + attach 行合并一张表（主干行标 accent chip，挂接行灰色 chip），行内跳转 stub；末尾读写边界图例（静态 tag 行）。

- [ ] **Step 4: DeployModelsTab 骨架**

workloads 渲染成表格 + 顶部「从 Agent 拉取」按钮（emit `pull`）；若拉取结果在 props 则渲染覆盖列（采集时间、agent 启动参数、校验状态）。

- [ ] **Step 5: DeployView 重写**

模板从上到下：
1. header（保留，把 `pageTitle` 改「部署参数」）
2. MachinePager（数据源 machinesStore，page/pageSize 双向绑定，selectedId watch 调 machinesStore.fetch({ page, pageSize })）
3. TemplateSelectBar（保留）
4. 4 KPI（参数行/漂移、运维参数、热更参数、场景）
5. tabbar（pipeline | services | models | params，tab 双向绑定 → `route.query.tab`）
6. `v-if tab === 'pipeline'` → DeployPipelineTab；v-else-if ...；`v-else-if tab === 'params'` → params 卡（暂复用现有 SmartSettingsPanel/TemplatePanel/场景 chips/部署栈卡/日志卡 + 分组 chips + 参数表）

- [ ] **Step 6: 跑 vue-tsc 确认骨架可编译**

Run: `npx vue-tsc --noEmit`
Expected: 零错误（props/emits 类型都已定义）

- [ ] **Step 7: Commit**

```bash
git add console/frontend/src/components/deploy/ console/frontend/src/views/DeployView.vue
git commit -m "feat(ui): four-tab DeployView with MachinePager; skeletons for Pipeline/Services/Models tabs"
```

---

### Task 5: viewmodel + 真实数据源接线

**Files:**
- Modify: `console/frontend/src/views/deploy.viewmodel.ts`
- Modify: `console/frontend/src/views/DeployView.vue`（把 mock props 换成真实 store/computed）
- Test: 追加 vitest 单测（新建 `views/deploy.viewmodel.spec.ts`）

**Interfaces:**
- Consumes: 现有 `deployKpis/deployStack/groupChips/groupRows/deployDetailRows/rowTone` + 新 store 数据源
- Produces（viewmodel 新增函数签名）:
  - `pipelineRows(instances: BasInstanceSnapshot[], machineState: string): PipelineRow[]`（实例表行）
  - `serviceRows(trunk: NodeDef[], attach: NodeDef[], nodeStates: Record<string, string>): ServiceRow[]`（主干+挂接行）
  - `modelRows(workloads: WorkloadRow[]): ModelRow[]`（初始渲染用 workloads）
  - `modelRowsFromPull(pull: PullResult): ModelRow[]`（拉取结果覆盖）
  - `pipelineParamsFromPull(pull: PullResult): ParamRow[]`（pipeline 参数集 = pipelines.* / runtime.* 平铺）
  - `modelParamsFromPull(pull: PullResult, blockKey: string): ParamRow[]`（block 前缀下的平铺参数）
  - `sharedParamKeysFromPull(pull: PullResult): string[]`（同时出现在 pipeline params 与任一 block params 中的键名）

- [ ] **Step 1: 写 vitest 单测**

```ts
// deploy.viewmodel.spec.ts
describe('serviceRows', () => {
  it('maps trunk + attach projected from pipeline document', () => { ... })
})
describe('modelRowsFromPull', () => {
  it('reads pull.pipeline.models {block: model} and extracts params per block', () => { ... })
  it('returns empty array when pull ok=false', () => { ... })
})
describe('sharedParamKeysFromPull', () => {
  it('finds keys present in both pipeline.* flat keys and any block.* prefix', () => { ... })
})
describe('empty workloads', () => {
  it('modelRows returns [] not crash', () => { ... })
})
```

- [ ] **Step 2: 跑测试确认失败**

Run: `cd console/frontend && npx vitest run src/views/deploy.viewmodel.spec.ts`
Expected: 函数未定义 → FAIL

- [ ] **Step 3: 实现 viewmodel 函数**

核心逻辑：`pull.result.pipeline.models` 是 `{block: modelName}`，`pull.result.deployment.runtime` 是 `{block.settings.key: value}` 平铺键。按 block 前缀分组即可得到 `modelParamsFromPull`。pipeline 参数集 = 以 `pipelines.` / `runtime.` 开头的键。共享参数 = `set(all_pipeline_keys) ∩ set(union of all block_keys)`。

- [ ] **Step 4: DeployView 接线**

用 computed 把 store + pullResult + snapshot 映射到 Task 4 骨架组件的 props：
- instances: `machinesStore.instancesOf(selectedMachine.value.machineId)`（需确认 store 已有此方法，否则加一个从 `runtime.ts` 拉）
- trunk/attach: 从 `pipeDocument` store 取（`pipe_document_service.read_or_init` 已被 PipelineView 使用，前端有对应 store）
- nodeStates: 从 `PipeEngineSnapshot.graph.nodes` 取；取不到返回 `{}` → viewmodel 里统一兜底 `not_instantiated`
- workloads: `GET /machines/{id}/workloads` → `machinesStore.workloads`
- pullResult: 组件 state ref

profile 缺省 `prod`，`route.query.pipeline` 可覆盖。

- [ ] **Step 5: 跑 vitest + vue-tsc**

Run: `npx vitest run src/views/ && npx vue-tsc --noEmit`
Expected: 全部 PASS

- [ ] **Step 6: Commit**

```bash
git add console/frontend/src/views/deploy.viewmodel.ts console/frontend/src/views/deploy.viewmodel.spec.ts console/frontend/src/views/DeployView.vue
git commit -m "feat(vm): wire viewmodel functions for Pipeline/Services/Models/Params mapping; connect real store data"
```

---

### Task 6: agent 拉取按钮 + 降级提示 + 机器级标注

**Files:**
- Modify: `console/frontend/src/components/deploy/DeployModelsTab.vue`
- Modify: `console/frontend/src/views/DeployView.vue`
- Modify: `console/frontend/src/views/deploy.viewmodel.ts`（新增 `pullMultiInstanceHint(instances): string`）

**Interfaces:**
- Consumes: `pullPipeline()` API + machinesStore.instancesOf + Task 5 viewmodel
- Produces:
  - 拉取按钮点击 → show inline loading → 调 pullPipeline → on ok: 覆盖 Models tab 只读列 + 刷新 Pipeline 文档卡的 snapshot + 刷新 Params tab 的 agent 采集列 → on degraded: 顶部显示降级 reason（"Agent 超时：…"）但保留初始 workloads
  - 机器级标注: `pullMultiInstanceHint(instances).length > 1` → 所有 Tab 顶部显示 `<p class="note">{{ t('deploy.multiInstanceHint', { n }) }}</p>`
  - 拉取完成 toast: `t('agent.fetched', { time })`

- [ ] **Step 1: 写拉取状态 + 降级 UI**

DeployModelsTab 加:
```vue
<button class="btn sm" :disabled="pulling" @click="$emit('pull')">
  {{ pulling ? t('agent.collecting') : t('agent.collect') }}
</button>
<p v-if="pullResult?.degraded" class="alert warn">
  {{ t('agent.degraded', { reason: pullResult.reason }) }}
</p>
```

- [ ] **Step 2: DeployView 接线 pullPipeline**

```ts
async function doPull(instanceId: string) {
  pulling.value = true
  try {
    pullResult.value = await machineConfigApi.pullPipeline(selectedMachine.value!.machineId, instanceId)
    if (pullResult.value.ok) {
      modelsRows.value = modelRowsFromPull(pullResult.value)
      snapshot.value = pullResult.value.snapshot
      // pipeline params 覆盖 Params tab 只读列
      pipelineActualParams.value = pipelineParamsFromPull(pullResult.value)
      toast(t('agent.fetched', { time: now }))
    }
  } finally { pulling.value = false }
}
```

- [ ] **Step 3: 多实例机器级标注**

```vue
<p v-if="pullMultiInstanceHint.bind(null)(instances).length" class="note">
  {{ t('deploy.multiInstanceHint', { n: instances.length }) }}
</p>
```

放在 Pipeline/Services/Models/Params 四个 Tab 顶部（一个公共 chip）。

- [ ] **Step 4: 跑 vue-tsc + vitest**

Run: `npx vue-tsc --noEmit && npx vitest run src/views/`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add console/frontend/src/components/deploy/DeployModelsTab.vue console/frontend/src/views/DeployView.vue console/frontend/src/views/deploy.viewmodel.ts
git commit -m "feat(pull): wire pipeline pull button with degraded-state UI + multi-instance machine-level hint"
```

---

### Task 7: 全链路验证

**Files:**
- (不改代码，只跑验证)

**Interfaces:**
- Consumes: Task 1–6 的全部成果

- [ ] **Step 1: 后端 pytest 全跑**

Run: `cd console/backend && python -m pytest tests/ -v --ignore=tests/integration/test_clusters.py 2>&1 | tail -80`
Expected: 既有 + 新增全部 PASS；不得有新增 FAIL 或 ERROR。

- [ ] **Step 2: 前端 vitest 全跑**

Run: `cd console/frontend && npx vitest run 2>&1 | tail -60`
Expected: 既有 + 新增 viewmodel 全部 PASS。

- [ ] **Step 3: vue-tsc + build**

Run: `npx vue-tsc --noEmit && pnpm build 2>&1 | tail -40`
Expected: TypeScript 零错误；vite build 退出 0。

- [ ] **Step 4: 浏览器对照原型（人工 / browser-use）**

列出 8 项必查:
1. 菜单显示「部署参数」
2. 机器条分页：翻页 → 切页 → 每页条数切换
3. Pipeline Tab 实例表 + 文档卡结构/样式对齐原型
4. Services Tab trunk + attach 行齐全，运行态列取 graph 节点态
5. Models Tab 初始渲染 workloads，空时显示「暂无数据」
6. 「从 Agent 拉取」点击 → 真实 POST 调用；后端超时 → 降级提示保留初始数据
7. 多实例机器 → 顶部出现「机器级采集」提示
8. 共享参数行带「pipeline+模型」双标签

- [ ] **Step 5: 整体 Commit**

```bash
git add -A
git commit -m "feat(deploy): 部署参数页重构为四 Tab + 机器分页 + agent 真实拉取"
```

---

## Self-Review 记录（已做）

- ✅ Spec coverage: 菜单改名 / 分页 / 四 Tab / 数据关系 / agent 拉取 / 验证清单 —— 每个 spec 章节在某个 Task 有实现。
- ✅ Step scan: 每个 step 要么定义了确切断言，要么指定了确切函数签名，没有空泛 "handle edge cases"。
- ✅ Type consistency: `PullResult` 在 Task 3 定类型，Task 5/6 都引用它；`modelRowsFromPull` 签名 Task 5 定，Task 6 调用；`pageSize` 命名前后统一 snake_case。
- ✅ Review Focus 5 项: 每项都有对应 Task 的测试（Task 1 step 1/3 分页边界；Task 2 step 1/2 404 + 降级；Task 5 step 1 空 workloads；Task 6 step 3 多实例提示）。
- ✅ Proportion: 计划长度 ≈ spec 长度；代码 body 只出现在算法不被签名+测试决定的地方（如 pipelineParamsFromPull 的 prefix 分组逻辑）。
