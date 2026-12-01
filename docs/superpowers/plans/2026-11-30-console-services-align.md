# Console 服务注册页对齐原型 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 `/console/services` 从最小 CRUD 页改造成与 `console-refactor-demo.html#/services` 视觉/交互一致的页面，并把验证、采集、编辑接通真实后端。

**Architecture:** 后端只新增一个读接口 `GET /api/v1/services/deployments`，一次返回部署快照、命令回执 checks 与最后采集时间；验证/采集复用现成的机器命令下发 + 轮询回执通道，不新增命令类型、不新增迁移。前端用原型同名 class 重写页面，新增一个服务信息编辑弹窗（原型机器弹窗的服务字段区 + 三步 Agent 验证合并），数据全部来自真实 API。

**Tech Stack:** Vue 3 + TypeScript + Vite + Pinia + vue-i18n + Less（前端）；FastAPI + SQLAlchemy + PostgreSQL（后端）；Vitest + pytest（测试）。

**Spec:** `docs/superpowers/specs/2026-11-30-console-services-align-design.md`

## Global Constraints

- 不新增前端依赖、不新增数据库迁移（`mdl_deployment` 已存在）。
- 样式只用 `src/styles/prototype.less` 已有的原型同名 class 与 `--s2s-*` token；禁止裸 hex（`hex-ban.spec.ts`）。
- i18n 新增 key 必须 en/zh 完全同步（`i18n.spec.ts:19-28`）。
- 验证命令 payload 必须是 `{ service_id: <探针键> }`，探针键 = `kind:port`（无 port 时 = `kind`），**不是注册表 Service ID**。
- 同机同类型命令有 in-flight 去重（`machine_command_service.py:126-127`）：「全部验证」必须逐条串行等终态，不得并发。
- 权限：`console:service:query` admin+operator；`console:service:write` 与 `console:machine:operate` admin-only。operator 看不到任何写/验证/采集按钮。
- 路由是 history 模式：跨页链接用 `<router-link>` 指向 `/console/machines`、`/console/models`，不用 `#/...`。
- 新接口 `GET /services/deployments` 必须注册在 `/services/{service_id}` **之前**。
- 工作区已有未提交改动（模型注册页、`i18n/locales/*/index.ts`、`styles/prototype.less`）：编辑这些文件必须做增量补丁，保留现有内容，不要整文件覆盖。

## Review Focus

1. **新建服务的验证 ID 误用**（注册表 ID 传给 Agent 必然失败 → 服务永远无法落库）：Task 4 的 `probeKeyFor` 测试 + Task 5 的下发 payload 断言钉住。
2. **全部验证并发触发 409**（同机同 kind 只允许一条未完成命令）：Task 5 的串行下发测试钉住。
3. **验证失败仍允许保存**（原型门禁是验证通过才入库）：Task 6 的「失败时不得 emit saved」测试钉住。
4. **operator 看到写按钮**（点了必然 403）：Task 7 的权限结构测试钉住。
5. **`/services/deployments` 被 `/services/{service_id}` 抢先匹配**（返回 404 或错对象）：Task 2 的集成测试钉住。

---

### Task 1: 后端部署概览 service 与单测

**Files:**
- Create: `console/backend/app/services/mdl_deployment_service.py`
- Test: `console/backend/tests/unit/test_service_deployments.py`

**Interfaces:**
- Consumes: `app.models.mdl_service.MdlDeployment`、`app.models.bas_machine.BasMachine`、`app.models.ops_machine_command.OpsMachineCommand`（已存在）。
- Produces: `overview(db: Session) -> dict`，返回 `{"items": list[dict], "checks": dict[str, dict], "lastCollectAt": str | None}`；被调用方 Task 2 使用。

- [ ] **Step 1: 写失败测试（字段与空态）**

在 `tests/unit/test_service_deployments.py` 建 SQLite fixture（照抄 `test_token_analytics.py:24-34` 的 `db_session`），并写：

```python
def test_overview_empty_returns_empty_items_and_none(db_session):
    assert overview(db_session) == {"items": [], "checks": {}, "lastCollectAt": None}
```

- [ ] **Step 2: 运行确认失败**

Run: `cd console/backend && python -m pytest tests/unit/test_service_deployments.py -v`
Expected: FAIL，`ModuleNotFoundError: app.services.mdl_deployment_service`

- [ ] **Step 3: 实现 `overview(db: Session) -> dict`**

在 `mdl_deployment_service.py` 实现：
- 查 `MdlDeployment` 全表；每行输出 `machineId/modelId/serviceId/params(=startup_params)/collectedAt/agentState/verifiedAt`，时间统一 `isoformat()`，缺失为 `None`。
- 关联 `BasMachine`（按 `machine_id`）取 `state`，按设计文档规则派生 `online/degraded/draining/offline`；机器行缺失时取 `MdlDeployment.agent_state`，再缺失为 `unregistered`。
- `checks`：查 `kind == 'verify_service'` 的 `OpsMachineCommand`，从 `payload["service_id"]` 取探针键；按 `(machine_id, probe)` 分组取最新一条（`created_at` 最大，平局用 `id`）。**把探针键翻译回注册表 ID**：查 `MdlService` 全表建索引 `(machine_id, f"{kind}:{port}" 或 kind) -> service_id`，用它生成 key `service:<serviceId>:<machineId>`；匹配不到的命令跳过（前端用注册表 ID 查 checks，不能让 key 变成探针键）。值 `{"ok": status == "succeeded", "at": finished_at or created_at, "status": status, "error": error}`。
- `lastCollectAt` = 所有 `collected_at` 的最大值。

- [ ] **Step 4: 补三条行为测试并运行**

```python
def test_overview_maps_machine_state_and_params(db_session):  # ok→online, startup_params→params
def test_overview_checks_take_latest_command_per_service(db_session):  # 成功命令在后 → ok=True
def test_overview_last_collect_is_max_collected_at(db_session):
```

Run: `python -m pytest tests/unit/test_service_deployments.py -v`
Expected: PASS（4 tests）

- [ ] **Step 5: Commit**

```bash
git add console/backend/app/services/mdl_deployment_service.py console/backend/tests/unit/test_service_deployments.py
git commit -m "feat(console): add service deployments overview service"
```

---

### Task 2: `GET /api/v1/services/deployments` 路由与门禁

**Files:**
- Modify: `console/backend/app/routers/mdl_services.py:13-21`（在 `list_mdl_services` 之前插入新路由）
- Test: `console/backend/tests/integration/test_service_deployments_api.py`（新建，照抄 `test_machine_command_api.py:17-34` 的 client/_auth fixture）

**Interfaces:**
- Consumes: `overview` from Task 1。
- Produces: `GET /api/v1/services/deployments` → 200 `{code,message,data:{items,checks,lastCollectAt}}`；`console:service:query` 门禁。

- [ ] **Step 1: 写失败测试**

```python
def test_deployments_route_is_not_shadowed_by_service_id(client, db_session):
    r = client.get("/api/v1/services/deployments", headers=_auth(client))
    assert r.status_code == 200
    assert r.json()["data"] == {"items": [], "checks": {}, "lastCollectAt": None}

def test_operator_can_read_deployments(client, db_session):
    assert client.get("/api/v1/services/deployments", headers=_auth(client, "op")).status_code == 200
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/integration/test_service_deployments_api.py -v`
Expected: FAIL 404（被 `/services/{service_id}` 吃掉）

- [ ] **Step 3: 加路由**

在 `mdl_services.py` 的 `GET /services` 之前加：

```python
@router.get("/services/deployments")
def list_service_deployments(db: DbSession, _user=Depends(require_permission("console:service:query"))):
    return ok(mdl_deployment_service.overview(db))
```

并 `from app.services import mdl_deployment_service`。

- [ ] **Step 4: 运行确认通过**

Run: `python -m pytest tests/integration/test_service_deployments_api.py -v`
Expected: PASS（2 tests）

- [ ] **Step 5: Commit**

```bash
git add console/backend/app/routers/mdl_services.py console/backend/tests/integration/test_service_deployments_api.py
git commit -m "feat(console): expose GET /services/deployments"
```

---

### Task 3: 前端 services i18n 命名空间

**Files:**
- Create: `console/frontend/src/i18n/locales/en-US/services.ts`、`console/frontend/src/i18n/locales/zh-CN/services.ts`
- Modify: `console/frontend/src/i18n/locales/en-US/index.ts:1-30`、`zh-CN/index.ts:1-30`（增量加 import 与导出键，保留 `models` 等并发改动）
- Test: `console/frontend/src/i18n/i18n.spec.ts:49-64`（追加 services key 断言）

**Interfaces:**
- Produces: `services.*` 命名空间，含 `desc/hint/kpi.*/col.*/note/kind.*/agent.*/status.*/verify/collect/verifyAll/add/edit/save/cancel/form.*/validation.*/toast.*`；被 Task 4/6/7 使用。文案取原型 demo `:957-973,1738-1744`。

- [ ] **Step 1: 写失败测试**

在 `i18n.spec.ts` 追加：

```typescript
for (const key of ['services.desc', 'services.kpi.services', 'services.col.verify', 'services.form.port', 'services.validation.badPort']) {
  expect(zh).toHaveProperty(key)
  expect(en).toHaveProperty(key)
}
```

- [ ] **Step 2: 运行确认失败**

Run: `cd console/frontend && npx vitest run src/i18n/i18n.spec.ts`
Expected: FAIL（`toHaveProperty` 不成立）

- [ ] **Step 3: 新增两个 locale 文件并注册**

两侧 key 集合逐字相同（值分别为中文/英文），按原型文案填写；在两份 `index.ts` 各加一行 import 与导出键。

- [ ] **Step 4: 运行确认通过**

Run: `npx vitest run src/i18n/i18n.spec.ts`
Expected: PASS（4 tests，含原有 parity）

- [ ] **Step 5: Commit**

```bash
git add console/frontend/src/i18n
git commit -m "feat(console): add services i18n namespace"
```

---

### Task 4: 前端服务页纯函数与单测

**Files:**
- Modify: `console/frontend/src/views/services.viewmodel.ts`（整文件重写，保留 `serviceDetail/serviceOptions` 导出以免他处引用断裂）
- Test: `console/frontend/src/views/services.viewmodel.spec.ts`（新建）

**Interfaces:**
- Consumes: `ServiceRow`、`ServiceDeploymentRow`、`ServiceCheck`、`MachineRow` 类型（Task 5 定义在本文件与 `api/services.ts`）。
- Produces（供 Task 5/6/7 使用）:
  - `probeKeyFor(kind: string, port: number | null): string`
  - `agentStateOf(machine: MachineRow | undefined, deploymentState?: string): string`
  - `serviceStatusTag(state: string): string`
  - `checkKey(serviceId: string, machineId: string): string`
  - `export interface ServiceFormState { serviceId: string; machineId: string; kind: string; engine: string; model: string; portText: string; vram: number; enabled: boolean }`
  - `validateServiceForm(form: ServiceFormState, rows: ServiceRow[], editingId: string): string`（返回 i18n key 或空串）
  - `servicesKpi(rows, deployments, checks, machines)` / `filterByKind(rows, kind)`

- [ ] **Step 1: 写失败测试**

```typescript
describe('services viewmodel', () => {
  it('probeKeyFor uses kind:port and falls back to kind', () => {
    expect(probeKeyFor('pipeline', 8765)).toBe('pipeline:8765')
    expect(probeKeyFor('llm', null)).toBe('llm')
  })
  it('agentStateOf maps machine state', () => {
    expect(agentStateOf({ state: 'ok' } as MachineRow)).toBe('online')
    expect(agentStateOf({ state: 'warn' } as MachineRow)).toBe('degraded')
    expect(agentStateOf({ state: 'draining' } as MachineRow)).toBe('draining')
    expect(agentStateOf({ state: 'bad' } as MachineRow)).toBe('offline')
    expect(agentStateOf(undefined, 'online')).toBe('online')
  })
  it('validateServiceForm reports port, model, duplicate in that order', () => {
    const rows = [{ serviceId: 'other', machineId: 'node-a01', kind: 'pipeline', port: 8765 } as ServiceRow]
    const base = { serviceId: 'x', machineId: 'node-a01', kind: 'llm', engine: 'vllm', model: 'qwen', portText: '8040', vram: 0, enabled: true }
    expect(validateServiceForm({ ...base, portText: '12a' }, rows, '')).toBe('services.validation.badPort')
    expect(validateServiceForm({ ...base, model: '' }, rows, '')).toBe('services.validation.badModel')
    expect(validateServiceForm({ ...base, portText: '8765' }, rows, '')).toBe('services.validation.dupPort')
  })
  it('checkKey matches prototype colon form', () => {
    expect(checkKey('svc-1', 'node-a01')).toBe('service:svc-1:node-a01')
  })
})
```

- [ ] **Step 2: 运行确认失败**

Run: `npx vitest run src/views/services.viewmodel.spec.ts`
Expected: FAIL（导出不存在）

- [ ] **Step 3: 实现纯函数**

按接口签名实现；`validateServiceForm` 的同机重复判定取 `rows.filter(r => r.machineId === form.machineId && r.serviceId !== editingId)`，不硬编码 8765；端口用 `/^\d{2,5}$/`。保留 `serviceDetail/serviceOptions` 原样。

- [ ] **Step 4: 运行确认通过 + 类型检查**

Run: `npx vitest run src/views/services.viewmodel.spec.ts && npx vue-tsc --noEmit`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add console/frontend/src/views/services.viewmodel.ts console/frontend/src/views/services.viewmodel.spec.ts
git commit -m "feat(console): add services page viewmodel helpers"
```

---

### Task 5: 前端 API 与 store（部署快照 / 验证 / 采集 / CRUD）

**Files:**
- Modify: `console/frontend/src/api/services.ts:3-35`
- Modify: `console/frontend/src/stores/services.ts`（整文件重写）
- Test: `console/frontend/src/stores/services.spec.ts`（新建，Pinia `setActivePinia(createPinia())` + mock api）

**Interfaces:**
- Exports from `api/services.ts`: `ServiceDeploymentRow`、`ServiceCheck`、`ServiceOverview`、`listServiceDeployments(): Promise<ServiceOverview>`。
- Store state: `rows, deployments, checks, lastCollectAt, selected, loading, error`；actions: `load()`, `verifyOne(serviceId, machineId, kind, port)`, `verifyAll()`, `collect()`, `save(form, mode)`。
- Consumes: Task 4 的 `probeKeyFor/checkKey` 与 `issueMachineCommand/listMachineCommands`（`api/machines.ts:52-61`）。

- [ ] **Step 1: 写失败测试（探针键与串行）**

```typescript
it('verifyOne issues verify_service with the probe key, not the registry id', async () => {
  await store.verifyOne('svc-a01-pipe', 'node-a01', 'pipeline', 8765)
  expect(issueMachineCommand).toHaveBeenCalledWith('node-a01', 'verify_service', '', { service_id: 'pipeline:8765' })
})

it('verifyAll waits for each command to finish before issuing the next', async () => {
  // mock issueMachineCommand 记录调用顺序，listMachineCommands 首次返回 pending、二次返回 succeeded
  await store.verifyAll()
  expect(order).toEqual(['issue-A', 'done-A', 'issue-B', 'done-B'])
})
```

- [ ] **Step 2: 运行确认失败**

Run: `npx vitest run src/stores/services.spec.ts`
Expected: FAIL（`verifyOne` 不存在）

- [ ] **Step 3: 实现 API 与 store**

- `api/services.ts` 加 `listServiceDeployments` 与三个类型。
- `load()` 并发取 `listServices()` + `listServiceDeployments()`，写入全部 state。
- `verifyOne()`：`issueMachineCommand(machineId, 'verify_service', '', { service_id: probeKeyFor(kind, port) })` → 以 1s 间隔最多 15 次轮询 `listMachineCommands(machineId)`，按 `commandId` 找 `status in ('succeeded','failed','expired')`；写 `checks[checkKey(...)]`（`ok = status === 'succeeded'`，`at = finishedAt ?? createdAt`，`status`, `error`），返回布尔；超时按 failed 写。
- `verifyAll()`：`for...of` 串行 await `verifyOne()`；结束重新 `load()`。
- `collect()`：对每个有部署的 `machineId` 下发 `refresh_model_deployments`（无 payload），轮询终态后 `load()`，返回采集条数。
- `save()`：新建调 `createService`、编辑调 `updateService`（字段包含 `regInfo.probeKey`），成功后 `load()`。

- [ ] **Step 4: 运行确认通过 + 类型检查**

Run: `npx vitest run src/stores/services.spec.ts && npx vue-tsc --noEmit`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add console/frontend/src/api/services.ts console/frontend/src/stores/services.ts console/frontend/src/stores/services.spec.ts
git commit -m "feat(console): wire services store to real agent commands"
```

---

### Task 6: 服务信息编辑弹窗

**Files:**
- Create: `console/frontend/src/components/proto/ServiceFormModal.vue`
- Test: `console/frontend/src/components/proto/ServiceFormModal.spec.ts`（新建，`// @vitest-environment jsdom`，createApp 手挂 + i18n + pinia，mock Task 5 store）

**Interfaces:**
- Props: `open: boolean`、`mode: 'create' | 'edit'`、`service: ServiceRow | null`、`machines: MachineRow[]`、`rows: ServiceRow[]`
- Emits: `close`、`saved`
- Consumes: `PModal.vue`（`components/proto/PModal.vue`）、Task 4 的 `validateServiceForm/probeKeyFor`、Task 5 的 `store.verifyOne/save`。

- [ ] **Step 1: 写失败测试（校验反馈 + 验证门禁 + 落库）**

```typescript
it('shows .ferr and does not verify on invalid port', async () => {
  // 填 portText='12a'，点提交
  expect(root.querySelector('.ferr.show')?.textContent).toContain('端口')
  expect(store.verifyOne).not.toHaveBeenCalled()
})

it('does not emit saved when agent verification fails', async () => {
  // 合法字段，mock verifyOne → false
  expect(root.querySelector('.test-note-bad')).toBeTruthy()
  expect(root.querySelector('.test-note-ok')).toBeNull()
  expect(emitted.saved).toBeUndefined()
})

it('saves with probeKey in regInfo after passing verification', async () => {
  // mock verifyOne → true
  expect(store.save).toHaveBeenCalledWith(expect.objectContaining({ regInfo: expect.objectContaining({ probeKey: 'llm:8040' }) }), 'create')
})
```

- [ ] **Step 2: 运行确认失败**

Run: `npx vitest run src/components/proto/ServiceFormModal.spec.ts`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现弹窗**

- 用 `PModal` 作壳；字段结构照设计文档表格：`serviceId`（edit 时 disabled）、`machine` select、`kind` select、启用 checkbox（pipeline 勾选后 disabled）、`engine` select（按 kind 预设）、`model` text、`port` text `.mono`、`vram` number。
- 字段容器用 `.grid.g2` + `.field`；负载字段区用 `.svcbox/.svcgrid/.svcitem/.cbr`。
- 校验走 `validateServiceForm`，错误写入 `.ferr.show`，非法值保留在表单。
- 通过后进入 `.test-steps` 三步：`.tstep.running/.ok/.fail` + `.tstat` 文案取 `services.test.*`；调用 `store.verifyOne`；成功 `.test-note-ok` 并允许点「保存」，失败 `.test-note-bad` 且保存按钮 disabled。
- 保存调用 `store.save({... form, regInfo: { vramGb, probeKey: probeKeyFor(kind, Number(portText)) } }, props.mode)`，成功后 emit `saved` + `close`。

- [ ] **Step 4: 运行确认通过 + 类型检查**

Run: `npx vitest run src/components/proto/ServiceFormModal.spec.ts && npx vue-tsc --noEmit`
Expected: PASS（3 tests）

- [ ] **Step 5: Commit**

```bash
git add console/frontend/src/components/proto/ServiceFormModal.vue console/frontend/src/components/proto/ServiceFormModal.spec.ts
git commit -m "feat(console): add service form modal with agent verification"
```

---

### Task 7: `ServicesView.vue` 按原型重写

**Files:**
- Modify: `console/frontend/src/views/ServicesView.vue`（整文件重写）
- Test: `console/frontend/src/views/ServicesView.spec.ts`（新建，照抄 `settingsView.spec.ts` 的 createApp 手挂模式）

**Interfaces:**
- Consumes: Task 4/5/6 的全部导出、`useAuthStore`、`useMachineStore`、`useToast`。

- [ ] **Step 1: 写失败测试（结构 + 权限 + 空态）**

```typescript
describe('services view', () => {
  it('renders prototype blocks', () => {
    expect(root.querySelectorAll('.kpi').length).toBe(4)
    expect(root.querySelectorAll('.chip').length).toBe(6)
    expect(root.querySelectorAll('.tbl thead th').length).toBe(10)
    expect(root.querySelector('.card h3 .hint')).toBeTruthy()
    expect(root.querySelector('p.note')).toBeTruthy()
  })
  it('hides all write actions for operator', () => {
    // hasPermission → false
    expect(root.querySelector('[data-act="add-service"]')).toBeNull()
    expect(root.querySelector('[data-act="verify-all"]')).toBeNull()
    expect(root.querySelector('[data-act="collect"]')).toBeNull()
    expect(root.querySelector('[data-act="verify-one"]')).toBeNull()
  })
  it('renders a single colspan=10 cell for an empty table', () => {
    expect(root.querySelector('tbody td')?.getAttribute('colspan')).toBe('10')
  })
})
```

- [ ] **Step 2: 运行确认失败**

Run: `npx vitest run src/views/ServicesView.spec.ts`
Expected: FAIL（结构不符）

- [ ] **Step 3: 重写页面**

按设计文档的页面结构树实现：`.page-head`（h1 + p）→ `.grid.g4` 四张 `.kpi` → `.card`（h3: title + hint + spacer + 三个按钮；`.chips` 六个 chip；`.tscroll > table.tbl` 10 列；`p.note`）。表格 10 列与 tag class 严格照 `renderServices()` `:4966-4977`；机器/模型用 `<router-link>`。挂载 `ServiceFormModal`，按钮 `data-act` 用测试里的名字。onMounted 调 `store.load()` + `machinesStore.fetch()`。

- [ ] **Step 4: 运行确认通过 + 类型检查**

Run: `npx vitest run src/views/ServicesView.spec.ts src/i18n/i18n.spec.ts && npx vue-tsc --noEmit`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add console/frontend/src/views/ServicesView.vue console/frontend/src/views/ServicesView.spec.ts
git commit -m "feat(console): align services view with prototype"
```

---

### Task 8: 浏览器验收与全量验证

**Files:** 无代码改动（仅截图与测试报告）

**Interfaces:** Consumes: Task 1-7 全部产物。

- [ ] **Step 1: 后端全量测试**

Run: `cd console/backend && python -m pytest tests/unit tests/integration -q`
Expected: 0 failures（既有失败需与基线区分并记录）

- [ ] **Step 2: 前端全量测试与构建**

Run: `cd console/frontend && npm test -- --run && npm run build`
Expected: 0 failures；`vue-tsc` 无新错误

- [ ] **Step 3: 浏览器比对**

登录 admin → `http://localhost:3000/console/services`，与 `file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/design/console-refactor-demo.html#/services` 同尺寸截图并排比对：KPI 4、chip 6、表头 10 列、tag 配色、按钮位置与状态、note 文案。记录任何偏差。

- [ ] **Step 4: 交互验收**

依次验证：类型筛选；单条验证（本机无 Agent 应真实失败标红）；全部验证（串行、无 409）；从 Agent 采集（刷新 collectedAt）；新增服务（非法 port → `.ferr`；合法 → 验证失败时不能保存；验证通过 → 落库且刷新仍在）；编辑服务（serviceId 只读、字段保留）。

- [ ] **Step 5: 最终提交（如有验收修复）**

```bash
git add -A && git commit -m "fix(console): services alignment acceptance fixes"
```

只在 Step 3/4 发现并修复偏差时执行。
