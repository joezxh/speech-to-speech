# DeployParamsModal — 统一参数编辑模态窗体 设计文档

**日期**: 2026-12-08
**状态**: 已批准
**关联**: DeployView.vue、DeployPipelineTab.vue、MachineParamRow 元数据

## 1. 背景

DeployView 当前有两处参数编辑入口：
- DeployParamsTab（控制台 → 参数 sub-tab）：纯 `<input>` 表格，无类型感知
- DeployPipelineTab 流程图：4 个引擎 stage 有模型下拉，9 个 stage 底部只读参数列表

痛点：
1. 参数类型感知缺失（boolean / enum / integer 全部走 input）
2. 无法区分已修改 vs 未修改
3. 修改后生效链路分散
4. Pipeline 视图无法直接编辑参数

## 2. 目标

新建 DeployParamsModal 组件（AntD a-modal 1200×720），**取代** DeployParamsTab 作为参数编辑的唯一入口。两个入口触发：

| 入口 | 来源 | 默认行为 |
|---|---|---|
| A) 流程图表格「参数设置」按钮 | DeployPipelineTab emit('gotoParams') | 左侧树高亮 VAD，右侧显示全部参数，可筛选 |
| B) 流程图节点下方模型下拉旁的快捷按钮（可选） | DeployPipelineTab emit('openParams', stage) | 左侧树定位到该 stage，右侧直接展示 |

## 3. 整体布局

```
  a-modal (1200×720)
  ┌──────────────────────────────────────────────────────────────┐
  │ 机器 {machineId} · 参数设置           修改计数 hot[2] model[1]│
  ├─────────┬────────────────────────────────────────────────────┤
  │ 左侧树   │ 顶部筛选：                                          │
  │          │  ○ 全部  ○ 仅已修改  ○ 热  ○ 模型  ○ 重启          │
  │  ENV(0)  │  搜索 [__________________________]                 │
  │  RUNTIME(1)│                                                   │
  │  DEPLOY(0)│ ┌─────────────────────────────────────────────────┐│
  │  VAD(0)   │ │ runtime.llm.model_name                    │gpt-4o▼││
  │  STT(1)   │ │ runtime.llm.api_key                       │sk-*abe*││
  │  LLM(1)   │ │ stt.backend                               │firered│ │
  │  TTS(0)   │ │ vad.frame_size                            │20 ⌨   ││
  │  SERVER(0)│ └─────────────────────────────────────────────────┘│
  │  CLIENT(0)│ 已缓存 12 项 / 共 147 项                         │
  ├─────────┴────────────────────────────────────────────────────┤
  │  [导出 patch] [重置已修改]  [应用热更新] [模型重载] [应用&重启] │
  └──────────────────────────────────────────────────────────────┘
```

**9 stage 固定顺序**：ENV → RUNTIME → DEPLOY → VAD → STT → LLM → TTS → SERVER → CLIENT
**无参数的 stage 在左侧树中灰色保留**（保持导航稳定，不隐藏）。

## 4. 参数编辑控件选择器

**纯函数** `renderControl(row)` 或模板内 `v-if` 分支：

| `row.type` | 其他条件 | 控件 | 值存储 |
|---|---|---|---|
| `'boolean'` | — | `<a-select :options="BOOLEAN_OPTIONS">` (true/false) | patch 里存 `'true'` / `'false'` |
| `'integer'` / `'int'` | — | `<a-input-number :step="1">` | change 回调里 `String(v)` 写入 patch |
| `'number'` / `'float'` | — | `<a-input-number>` | 同上 |
| **任意 type** | `row.choices?.length > 0` | `<a-select :options="row.choices.map((v)=>({value:v,label:v}))">` | 存 string |
| 其他 | — | `<a-input>` | 直接输入 |

**值读取优先级**（与现有 resolveDraft 一致）：`patch[key]` → `row.actual` → `row.expected` → `row.default`

**值写入**：统一写到三个隔离 patch 字典之一，由 `categoryOf(row)` 路由（`hot` / `model` / `ops`）。

**校验**：
- `integer` / `number`：`Number.isFinite(parsed)`，非法值控件标红 + tooltip "请输入有效数字"
- `choices` 限定型：`select` 自带校验
- 其他：无硬校验，只在空值非 default 时给软提示

## 5. 左侧 stage 树

数据源：固定数组，顺序 `[ENV, RUNTIME, DEPLOY, VAD, STT, LLM, TTS, SERVER, CLIENT]`

每个节点旁显示 `修改计数` badge = 当前筛选下该 stage 的 patch keys 数量。

点击左侧 stage → 右侧参数列表切换到该 stage + 当前筛选的子集。

## 6. 顶部筛选器

radio-group：全部 / 仅已修改 / 热更新 / 模型重载 / 重启

筛选依据：
- "仅已修改"：`patch[key] !== undefined`
- "热更新"：`categoryOf(row) === 'hot'`
- "模型重载"：`categoryOf(row) === 'model'`
- "重启"：`categoryOf(row) === 'ops'`

当筛选结果为空时，右侧显示空态提示 + 左侧所有无匹配 stage 灰色。

## 7. 底部生效按钮（复用现有 apply 函数）

三个按钮**并排显示**：

| 按钮 | 对应函数 | API | disabled 条件 |
|---|---|---|---|
| 应用热更新 | `applyHotParams()` | `sessionsUpdate(hotPatch)` | `Object.keys(hotPatch).length === 0` |
| 模型重载 | `applyModelParams()` | `modelReload(modelPatch)` | `Object.keys(modelPatch).length === 0` |
| 应用 & 重启 | `applyOpsParams()` | `rebootAgent()` | `Object.keys(opsPatch).length === 0` |

按钮 loading → 变 spin；成功 → 自动刷新 + 清空已应用 patch；失败 → toast + 按钮微红色。

再加两个辅助按钮：
- **导出 patch**：下载当前三个 patch 合并的 JSON
- **重置已修改**：清空 `hotPatch ∪ modelPatch ∪ opsPatch` 中当前筛选子集的 key

## 8. 与 DeployView 的接口契约

```ts
// DeployParamsModal 接收
defineProps<{
  open: boolean
  machineId: string
  profile: string
  rows: ParamRow[]        // 全部 147 个参数元数据行
  hotPatch: Record<string, string>
  modelPatch: Record<string, string>
  opsPatch: Record<string, string>
  defaultStage?: string   // 可选，打开时默认高亮 stage
  // 三个 apply 函数引用，Modal 直接调用
  applyHot: () => Promise<void>
  applyModel: () => Promise<void>
  applyOps: () => Promise<void>
}>()

// 触发回写（值变化 → 路由到正确的 patch）
const emit = defineEmits<{
  (e: 'update:open', v: boolean): void
  (e: 'setValue', key: string, value: string): void
  (e: 'resetKeys', keys: string[]): void
}>()
```

DeployView 侧：`setValue` handler 里 `categoryOf(row)` 决定写入哪个 patch；`resetKeys` 里从对应 patch 里 delete。

## 9. 迁移 DeployParamsTab

1. 新建 DeployParamsModal.vue，完整实现上述功能
2. DeployView.vue 模板里用 `<DeployParamsModal>` 替换 `<DeployParamsTab>` 的 tab-pane
3. 删除 DeployParamsTab.vue 文件
4. `applyHotParams` / `applyModelParams` / `applyOpsParams` 三个函数**保留**在 DeployView.vue 里（Modal 通过 props 引用调用）
5. i18n 键 **复用** `deploy.params.*` 命名空间（modal 和 params tab 共享文案）

## 10. 组件结构拆分建议

| 子组件 | 职责 |
|---|---|
| `DeployParamsModal.vue` | 整体 modal 容器 + 状态管理（筛选 / 选中 stage / 搜索） |
| 内联 stage 树 | 左侧 `<div>` 实现，简单列表 + badge，不需要 AntD Tree |
| 内联 params 列表 | 右侧 `<div>` 实现，按筛选 + stage 过滤 rows 后 v-for |
| 内联 value editor | 模板内 v-if 分支（switch type），或抽成 `ParamValueEditor.vue` 小组件（推荐，便于复用/测试） |

推荐把 value editor 抽成独立组件 `ParamValueEditor.vue`，接收 ParamRow + modelValue，emit updateValue，内部按 row.type / row.choices 渲染不同控件。单文件 ~60 行，易于单元测试。

## 11. 风险与处理

| 风险 | 处理 |
|---|---|
| 147 个参数全部渲染可能卡顿 | 按需渲染：右侧每次只渲染当前选中 stage × 筛选器的子集（最多 ~20-30 行） |
| a-input-number 写入 patch 时 value 可能是 undefined/null | change 回调里 `String(v ?? '')` 兜底 |
| 三 patch 同时更新时 Modal 和 DeployView 里的值可能不同步 | patch 是 DeployView 的顶层响应式 ref，Modal 通过 props 引用，天然同步 |
| reset 操作要精确知道该删哪个 patch | `categoryOf(row)` 路由到对应 patch，delete |

## 12. 不在本设计范围内

- 后端 API 变更（完全复用现有 sessionsUpdate / modelReload / rebootAgent）
- i18n 文案重新设计（复用现 deploy.params.* 命名空间，缺的补键）
- 参数目录元数据编辑（CatalogEntryDrawer 已经独立实现，不碰）
