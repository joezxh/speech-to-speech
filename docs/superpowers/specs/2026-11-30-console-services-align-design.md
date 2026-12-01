# 设计：console 服务注册页对齐原型（console-refactor-demo.html#/services）

日期：2026-11-30 · 范围：console 前端 + console 后端 · 状态：**已批准**（用户拍板方案 B：全真打通）

## 意图与动机

`/console/services`（路由 `console/frontend/src/router/index.ts:68-69`）当前是最小可用 CRUD 页：
内联 4 输入框 + 6 列表格 + 详情侧栏，只能建服务、改 state、删除。
原型 `console/design/console-refactor-demo.html#/services`（`renderServices()`，`:4953-4998`）则是
4 张 KPI 卡 + 10 列表格 + 6 个类型筛选 chip + 单条/全部 Agent 验证 + 从 Agent 采集。

差距不是"少几块卡片"，而是**整页的数据链与交互语义都不存在**：

- 表格的 Agent 状态、关联模型、启动参数、验证状态在后端有底表（`mdl_deployment`，
  `console/backend/app/models/mdl_service.py:42-69`），但**没有用户侧读接口**。
- 原型的验证/采集是 localStorage 模拟（`verifyAgent()` `:4999-5010`）；真实系统已有
  `verify_service` / `refresh_model_deployments` 命令类型和下发/回执接口
  （`machine_command_service.py:22-39`、`bas_machines.py:228-273`），但服务页没接。
- 服务信息编辑弹窗原型里**不在 `/services` 页**，而在「新增机器」弹窗
  （`svcFormHtml()` `:6118-6149`、`readSvcForm()` `:6150-6175`）+ 三步 Agent 注册测试
  （`machineTestHtml()` `:6204-6222`、`runMachineTest()` `:6252-6288`）。用户明确要求把这两块
  合并到服务注册页的"添加/编辑服务信息"弹窗中。

本设计把该页**逐像素对齐原型**，并把验证/采集/编辑接通真实后端，不留模拟数据。

## 目标 / 非目标 / 反目标

**目标**

1. `/console/services` 的结构、间距、配色、tag/chip/btn 状态与原型一致（复用 `prototype.less`
   的原型同名 class，不新增页面私有大段 CSS），≤1100px 时 KPI 两列塌落。
2. 表格 10 列都有真实数据：服务 ID、类型、机器、Agent 状态、模型 ID、启动参数数/采集时间、
   状态、注册信息、验证状态/时间、操作。
3. 类型筛选、单条验证、全部验证、从 Agent 采集全部可用，且都走真实机器命令 + 回执轮询。
4. "添加/编辑服务"弹窗具备原型同款字段结构（勾选、engine 下拉、model、port、vram）、
   同款控件 class（`.field/.fin/.fhint/.ferr/.svcbox/.svcgrid/.test-steps/.tstep`）、
   同款校验反馈（端口 2–5 位、model 必填、同机端口重复、只报第一条错误、非法值保留回显），
   保存走真实 `POST/PUT /services`，保存前必须通过 Agent 验证。
5. 中英双语文案 key 齐全（i18n parity 测试强制）。

**非目标**

- 不改 pipeline 与 WS 协议；不新增 Agent 命令类型（现有 `verify_service`、`refresh_model_deployments` 够用）。
- 不实现原型里的"模拟结果下拉"（`machine.test.sim`，`:6192-6194`）：它是 demo-only 开关，
  全真方案下保留会误导用户。
- 不实现原型 localStorage 的 `audit()` / `toast()` 存储：审计由后端命令下发自动记
  （`machine_command_service._audit()` `:98-106`），提示走前端 `useToast`。
- 不改模型注册页/机器管理页；`mdl_deployment` 的写入链路保持不变。
- 不新增前端依赖，不新增数据库迁移（表已存在）。

**反目标**

- 不用本地假数据把验证/采集"做绿"——本机没有在线 Agent 时验证失败是正确结果，应红着显示。
- 不靠硬编码 KPI 数字（14/8/4/0）——全部从真实列表实时计算。
- 不绕过机器命令的 in-flight 去重（`machine_command_service.issue()` `:126-127`）：
  "全部验证"必须逐条串行等回执，不能并发下发同机同类型命令。

## 已定决策（用户拍板）

1. **方案 B 全真打通**：前端严格照原型重写；补 `GET /services/deployments` 读接口；
   验证/采集走真实机器命令 + 轮询回执；编辑弹窗走真实 `PUT /services`。
2. **编辑弹窗归并**：把原型「新增机器」弹窗里的服务字段区 + 三步 Agent 注册测试搬到服务页，
   合成一个"添加/编辑服务"弹窗。这是用户点名要的入口，原型本页没有对应按钮，
   因此对原型做**最小且唯一的一处结构增量**：卡片标题栏多一个普通 `.btn sm`「新增服务」按钮，
   表格 Actions 列在「Verify via agent」旁多一个 `.btn sm`「编辑」按钮。
   两者沿用原型同款 class，不引入新视觉语言。
3. **验证通过才允许保存**（照搬原型 `startMachineTest()` → `addMachineManual()` 的门禁）：
   弹窗内三步验证失败时 `.test-note-bad` 阻断提交，不写入服务表。
4. **权限沿用现表**：`console:service:query`（admin+operator）可读；
   `console:service:write` 与 `console:machine:operate` 均 admin-only
   （`permissions.py:72-73,31`），因此 operator 看不到新增/编辑/验证/采集按钮。
5. **服务 ID 编辑时只读**：它是 `mdl_service.service_id` 唯一键（`mdl_service.py:15`），
   新建可填、编辑锁定；其余字段照原型服务字段区映射。

## 方案取舍（Approaches）

- **A 纯前端对齐**：只重写 `ServicesView.vue`，部署/验证数据用现有字段推导或本地模拟。
  视觉 100% 像原型但"验证"不真下发。用户明确否决。
- **B 全真打通（选定）**：新增一个读接口 + 复用现成命令通道 + 真实 CRUD。
  代价：多改后端与测试；本机无在线 Agent 时验证真实失败（正确行为）。
- **C 混合**：验证失败时回退模拟展示。界面不会红，但与原型语义不一致（原型失败就标 failed），
  否决。

## 约束

- 前端样式走 `src/styles/prototype.less` 与 `--s2s-*` token；`hex-ban.spec.ts` 禁止裸 hex。
  所需的 `.card/.grid.g4/.kpi/.tbl/.tag.wl-*/.btn/.chips/.chip/.note/.tscroll/.mono/.muted/
  .svcbox/.svcgrid/.field/.fin/.fhint/.ferr/.test-steps/.tstep/.test-note-*` **均已存在**
  （`prototype.less:7-305,686-729,951-1101,1214`），本设计原则上不改样式表。
- i18n：`src/i18n/i18n.spec.ts:19-28` 断言 zh/en 扁平 key 集合完全一致 → 新增 key 两语言同步。
- 后端成功信封 `{code,message,data}`（`app/schemas/common.py:18`）；
  审计只记命令 ID/类型，不记 payload 大对象。
- 路由是 history 模式（`router/index.ts:2`）：表格里的机器/模型链接用 `<router-link>`
  指向 `/console/machines`、`/console/models`，不用 `#/...`。
- 验证/采集命令的 payload 必须是 `{ service_id: <探针键> }`（探针键 = `kind:port` 或 `kind`，
  见「构建者复核后的实现判断」）：`bas_machines.py:237-241` 只给 `health_check` 做
  `serviceId→service_id` 映射，`verify_service` 走 `payload` 原样透传；Agent 侧读
  `payload.service_id`（`src/speech_to_speech/agent/commands.py:237-242`）。

## 构建者复核后的实现判断（我的决定，非用户拍板）

独立构建者复核提出 4 个会改变实现的问题，全部可在不改用户可见行为的前提下自行收敛：

1. **`verify_service` 的 `service_id` 用什么**：Agent 侧 `_service_matches()`
   （`src/speech_to_speech/agent/commands.py:145-149`）只认 `kind` 或 `kind:port`，
   不认注册表的 `svc-a01-pipe` 这类 ID。直接用注册表 ID 会导致新建服务**永远验证失败、无法落库**。
   **决定**：前端从表单的 `kind`/`port` 派生探针键 `kind:port`（无 port 时用 `kind`），
   作为 `payload.service_id` 下发；同时写入 `regInfo.probeKey` 便于复查。不改 Agent。
2. **Agent 状态权威字段**：`BasMachine` 只有 `state`（`ok/warn/draining/bad/pending_register`），
   `MdlDeployment.agent_state` 只有 `online/unregistered`。
   **决定**：以 `BasMachine.state` 为主映射：`ok→online`、`warn→degraded`、`draining→draining`、
   `bad/pending_register→offline`；机器行缺失时回退 `MdlDeployment.agent_state`。
   KPI「Agent 在线」按派生结果 distinct machine 计数。
3. **验证状态以谁为准**：`verifiedAt` 来自 Agent 心跳，`checks` 来自 `verify_service` 命令回执，
   二者可能不一致。原型用的是 `st.checks`（demo `:4974-4979`）。
   **决定**：验证列与「已验证关联」KPI 一律以 `checks` 为准，`verifiedAt` 仅作为接口附带信息，不驱动 UI。
4. **端口重复校验的数据源**：原型有硬编码 `PIPE_PORT=8765`（demo `:6092`），真实后端没有全局常量。
   **决定**：从已加载的全量 `GET /services` 按 `machineId` 过滤取同机服务；pipeline 自身端口取
   `kind === 'pipeline'` 那条的 `port`，不硬编码 8765。

## 后端设计（console/backend）

### 唯一新增接口：`GET /api/v1/services/deployments`

权限 `console:service:query`（admin+operator）。一次返回服务页需要的全部"关联"数据，
避免前端按机器逐个拉命令历史：

```ts
{
  items: Array<{
    machineId: string
    modelId: string
    serviceId: string
    params: Record<string, unknown>   // mdl_deployment.startup_params
    collectedAt: string | null        // 采集时间
    agentState: string                // online/degraded/draining/offline/unregistered
    verifiedAt: string | null
  }>
  checks: Record<string, {
    ok: boolean
    at: string                        // finishedAt ?? createdAt
    status: string                    // succeeded/failed/expired
    error: string
  }>
  lastCollectAt: string | null        // max(collectedAt)
}
```

`checks` 的 key 用 `service:<serviceId>:<machineId>` / `model:<modelId>:<machineId>`，
与原型 `agentCheckKey = (kind, id, machine) => kind + ':' + id + ':' + machine`
（demo `:1942`）**字面同形**，便于以后模型页复用。

实现要点：

- 新增 service 函数（建议放 `app/services/mdl_deployment_service.py`）：
  查询 `MdlDeployment` 全表并关联 `BasMachine.state`（**不是 `agent_state`——该字段只存在于
  `MdlDeployment`，`BasMachine` 的状态字段叫 `state`**，见 `bas_machine.py:58`），
  序列化为 camelCase。Agent 状态派生规则见下方「构建者复核后的实现判断」。
- `checks`：查询 `OpsMachineCommand` 中 `kind == 'verify_service'` 的记录，
  从 `payload.service_id` 取服务 ID，按 `(machine_id, service_id)` 分组取最新一条
  （表小，Python 侧去重即可），`ok = status == 'succeeded'`。
- `lastCollectAt` 取 `max(collectedAt)`；无记录返回 `null`（原型显示 `Never`）。
- 路由加在 `app/routers/mdl_services.py`，**必须放在 `/services/{service_id}` 之前**
  （FastAPI 路由顺序，`/services/deployments` 否则会被当成 service_id）。
- 不新增迁移：`mdl_deployment` 已由 `0030_normalize_schema.py:44-45` 建成。

### 验证/采集（不新增接口）

- 单条验证：前端 `POST /machines/{machineId}/commands`
  `{kind:'verify_service', payload:{service_id}}` →
  `GET /machines/{machineId}/commands?limit=100` 轮询按 `commandId` 找终态。
- 全部验证：按服务顺序逐条串行（同机同类型 in-flight 去重），每条等终态后进下一条；
  结束统一 toast + 重新拉 `GET /services/deployments` 刷新 checks。
- 从 Agent 采集：对每台有部署的机器下发一次 `refresh_model_deployments`（天然每机一条，
  不冲突），轮询终态后重新拉部署接口，toast 报告采集条数。
- 轮询上限 15 s（命令 TTL 默认 120 s，但页面不能干等）；超时按 failed 处理并标红。

## 前端设计（console/frontend）

### 页面结构（严格对应 `renderServices()`）

```
.page-head            h1=t(nav.services) + p=t(services.desc)
.grid.g4              4× .kpi（已注册服务/机器数、机器-模型关联/部署机器数、
                      Agent 在线/online、已验证关联/unverified）
.card
  h3                  t(nav.services) + span.hint=t(services.hint) + span.spacer
                      + button.btn.sm[全部验证] + button.btn.primary.sm[从 Agent 采集]
                      (+ button.btn.sm[新增服务] —— 用户要求的最小增量)
  .chips              6× .chip：All (n) / Conversation pipeline / LLM inference /
                      Embedding / RAG / JEPA world model / Video generation
  .tscroll > table.tbl
    10 列：Service ID(.mono) / Kind(.tag.wl-*) / Machine(router-link.mono) /
    Agent(.tag.ok|warn|bad) / Model ID(.mono link) / Startup params(n · time) /
    Status(.tag) / Registration(.mono) / Verification(.tag + time.muted) /
    Actions(.btn.sm 验证 + .btn.sm 编辑)
  p.note              t(services.note) + lastCollectAt ?? t(models.never)
```

- 机器 Agent 状态映射：`BasMachine.state` / `MdlDeployment.agent_state` →
  `online/degraded/draining/offline/unregistered`，tag class 同原型 `agentTag()` `:4951`。
- 服务状态映射：`registered → ok`、`draining → orange`、`其他 → warn`，
  tag class 同原型 `statusTag()` `:3053`。
- 空表格用 `<td colspan="10">` 显示空态文案。

### 服务信息编辑弹窗（用户点名）

新建 `src/components/proto/ServiceFormModal.vue`，沿用原型弹窗壳
（`.modal/.modal-head/.modal-body/.x-btn` 已存在）。

**字段结构**（与原型 `svcFormHtml()` + 机器表单同构）：

| 字段 | 控件 | 原型对应 | 落库 |
|---|---|---|---|
| Service ID | `.fin`，编辑时 disabled | `machine.form.id` | `serviceId` |
| Machine | `.fin` select，选项来自 `GET /machines` | `machine.form.addr` 位置 | `machineId` |
| 负载类型 | `.fin` select（pipeline/llm/embed/jepa/video） | `.svc-on` 勾选的 kind | `kind` |
| 启用 | checkbox（pipeline 与 LB 绑定，勾选后 disabled） | `svcFormHtml` `:6123-6127` | `state`: registered/draining |
| Engine | `.fin` select，按 kind 给预设 | `machine.form.svc.engine` | `engine` |
| Model | `.fin` text，必填 | `machine.form.svc.model` | `modelCardId` |
| Port | `.fin.mono` text，2–5 位 | `machine.form.svc.port` | `port` |
| VRAM (G) | `.fin` number step 0.1 min 0 | `machine.form.svc.vram` | `regInfo.vramGb` |

字段排布用 `.grid.g2` + `.field`；负载字段区用 `.svcbox/.svcgrid` 以贴合原型。

**校验**（照搬 `readSvcForm()` `:6150-6175`，只报第一条，非法值保留回显）：

1. port 不匹配 `/^\d{2,5}$/` → `machine.form.svc.bad.port`
2. model 空 → `machine.form.svc.bad.model`
3. port 与同机其他服务（含 pipeline 自身端口，从已加载服务列表按 `machineId` 取，
   不硬编码 8765）重复 → `machine.form.svc.bad.dup`
4. 错误写入 `.ferr.show` 红条；通过后进入 Agent 验证步骤面板。

**Agent 验证步骤**（照搬 `machineTestHtml()` + `runMachineTest()` 的 `.test-steps/.tstep`）：

- 步骤 1 注册中心可达性（机器存在且 agent 在线）→ 步骤 2 下发 `verify_service` →
  步骤 3 Agent 回执；每步 `.running/.ok/.fail` 与 `.tstat` 文案同原型。
- 成功 `.test-note-ok`，失败 `.test-note-bad` 并阻断保存。
- 通过后调用 `POST/PUT /services`；新建/编辑成功后关闭弹窗并刷新列表 + 部署快照。

### 文件清单

- 重写 `src/views/ServicesView.vue`
- 重写 `src/views/services.viewmodel.ts`（纯函数：KPI 汇总、筛选、状态映射、校验、check key）
- 新增 `src/views/services.viewmodel.spec.ts`、`src/views/ServicesView.spec.ts`
- 新增 `src/components/proto/ServiceFormModal.vue`
- 扩展 `src/api/services.ts`（`listServiceDeployments`）、`src/stores/services.ts`（部署/checks/动作）
- 新增 `src/i18n/locales/{en-US,zh-CN}/services.ts` 并在这两个 `index.ts` 注册
- 样式表不改（所需 class 已具备）

### 后端文件清单

- 新增 `app/services/mdl_deployment_service.py`
- `app/routers/mdl_services.py` 增加 `GET /services/deployments`（注意路由顺序）
- 新增 `tests/unit/test_service_deployments.py`

## 测试与验收

1. 后端单测：部署列表字段完整、`checks` 取最新命令、路由顺序、`console:service:query` 门禁。
2. 前端纯函数单测：筛选计数、KPI 计算、三种状态映射、校验三条错误优先级。
3. 前端页面结构单测（仿 `settingsView.spec.ts`）：KPI 4 张、chip 6 个、表头 10 列、
   operator 看不到写按钮、空态 colspan=10。
4. 浏览器验收：登录 admin → `/console/services`，与原型同屏截图比对；
   点单条验证（本机无 Agent 应真实失败标红）、全部验证、从 Agent 采集；
   新增/编辑服务走完校验错误 → 修正 → Agent 验证 → 落库 → 刷新仍在。
5. `npm run build` 与 `npx vitest run` 相关 spec 通过；后端 `pytest` 相关 spec 通过。

## 留给实现者的判断

- KPI 的"部署机器数"按部署快照里 distinct `machineId` 取；若部署表为空显示 0。
- 弹窗里 service id / machine / kind / engine / model / port / vram 的 i18n key
  复用 `machines.*` 与新增 `services.*` 的混合；文案以原型中文为准。
- 轮询间隔 1 s、最多 15 次；实现者可按命令 TTL 微调，但不得把超时伪装成成功。
