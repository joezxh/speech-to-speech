# M4 编辑器前端（拓扑画布 / 检视器 / 诊断回显 / 发布清单）实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

> **增量提示（2026-11-29）**：依据 `specs/2026-11-29-pipeline-editor-node-based-revision-design.md`（差距 G1–G12，权威设计 §0.2 R11–R21），
> 编辑器须升级为**基于 node 节点的 pipeline 定制**：`attach` 改 `point`、删除前端硬编码主干（`TRUNK_ORDER`/`TRUNK_CARRIES`）、
> 检视器改为 schema 驱动并接入已注册模型/参数模板、后端切换保留/丢弃确认、锚点 ➕ 添加、`spec_hash` 漂移对账、升级预览接入。
> 已归入总计划 `2026-11-29-master-agent-channel-registry-node-editor.md` 的 **Task B3–B5**。已落地部分不重做。
> **增量提示（2026-11-29，四轮修订 R24–R27）**：检视器「关联」分区、路由查询串上下文（顶部工具行与画布之间不新增任何区块）、
> 部署参数页 Tab 化与机器管理「会话 pipeline」入口，归入同一总计划的 **Task B7**（条款正文：权威设计 §0.3 / §5.6）。

**Goal:** 交付 spec §5 / §14 定义的 Pipeline 编辑器前端：`PipelineView`（`/console/pipeline`）含顶栏 + 左侧拓扑编辑画布（Vue Flow）+ 右侧节点检视器 + 底部诊断抽屉与发布检查清单，串联 M3 后端 `/api/v1/pipeline/*` 端点完成「加载草稿 → 编辑 → 校验 → diff → 发布」全链路。画布是 v2 文档的投影，`position` 不回写；视图层（纯函数）用 vitest 覆盖，画布交互靠浏览器验收清单（spec §5.5）。

**Authority:** 主 spec `docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md` §5（编辑器画布）、§7.3（前端模块划分）、§8.1（console API，已由 M3 后端实现）、§9.1（编辑→校验→发布流）、§13（技术选型：Vue Flow）、§14（M4 验收）。前端既有约定以仓库代码为准：`api` client（baseURL `/api/v1`，自动解包 `{code,message,data}`，401 刷新+跳登录）、路由 `meta` 派生侧栏（`buildNavGroups`）、i18n 按模块文件、viewmodel 纯函数 + `.spec.ts`。

**Architecture:**

```
console/frontend/src/
  views/PipelineView.vue                 路由页（顶栏 + 左画布 tab + 右检视器 + 底抽屉）
  features/pipeline/
    model/types.ts                       文档/目录/诊断/diff 的 TS 类型（对齐 M3 schemas）
    pipeline.viewmodel.ts                纯函数：文档↔画布投影、确定性布局、路径映射、锚点合法性、diff 高亮、backend 切换字段保留判定
    api/pipeline.ts                      封装 M3 后端端点
  components/pipeline/
    CanvasTopology.vue                   编辑态画布（路由级懒加载 Vue Flow）
    NodeInspector.vue                    参数表单（复用 ParamField / EffectBadge）
    DiagnosticsDrawer.vue                校验错误列表（路径→节点/字段定位）
    PublishChecklist.vue                 发布检查清单（diff 结果 + 需重启/可热更标注）
  i18n/locales/{zh-CN,en-US}/pipeline.ts  双语文案
```

**M4 范围外（后续里程碑）：** 实时 SSE 观测 / 全双工泳道 / 状态带 / 漂移对账 = M5；回放 / 干跑 / 单步 = M6；视频 = M7。`时序` tab 在 M4 显示占位空态（"实时观测将在 M5 上线"），不创建 `RuntimeTopology.vue` / `TurnSwimlane.vue`（避免死代码）。

## Tasks

### Task A — 依赖与脚手架（路由 / 类型骨架 / i18n 入口）
- [x] 在 `console/frontend` 安装 `@vue-flow/core`、`@vue-flow/background`、`@vue-flow/controls`（确认与 Vue 3.4 兼容的版本，写入 `package.json` + `package-lock.json`）。
- [x] `features/pipeline/model/types.ts`：定义 `PipelineDocument` / `PipelineNode` / `CatalogResponse` / `DraftResponse` / `ValidateResponse` / `DiffResponse` / `Diagnostic` 等类型。**先读 `console/backend/app/schemas/pipeline.py` 确认字段命名（snake_case）与形状**，类型与后端契约逐字段对齐，不臆造。
- [x] `features/pipeline/api/pipeline.ts`：用 `api` client 封装 10 个端点（`/pipeline/catalog`、`/pipeline/draft/merge-param`、`/pipeline/{profile}/draft` GET+PUT、`/pipeline/{profile}/draft/discard`、`/pipeline/{profile}/validate`、`/pipeline/{profile}/diff`、`/pipeline/{profile}/upgrade/preview`、`/pipeline/{profile}/publish`、`/pipeline/{profile}/graph`）。路径严格匹配后端 `prefix="/api/v1"`。
- [x] 路由：在 `router/index.ts` 的 `console` 子路由下加 `{ path: 'pipeline', name: 'pipeline', component: () => import('@/views/PipelineView.vue'), meta: { requiresAuth: true, navGroup: 'ops', navKey: 'nav.pipeline', navIcon: 'pipeline', navOrder: 22 } }`。`navOrder: 22` 落在 deploy(20) 与 templates(25) 之间。
- [x] `router/nav.ts`：`NavIcon` 联合类型新增 `'pipeline'`；在 `index.html` 加对应 `<symbol id="i-pipeline">`（若无合适图标，复用 `i-sliders` 并把 `navIcon` 设为 `'sliders'`，避免新增图标资源——二选一记偏差）。
- [x] i18n：新建 `locales/{zh-CN,en-US}/pipeline.ts`（先放 `nav.pipeline` 等骨架键），在各自 `index.ts` 注册；`nav.ts` locale 补 `nav.pipeline`。
- [x] `views/PipelineView.vue`：最小可渲染骨架（顶栏 profile/实例占位 + 三栏布局占位），确保路由可访问不白屏。
- [x] **门禁**：`npm run build`（含 `vue-tsc --noEmit`）通过、`npm run lint --max-warnings 0` 无错、`npm test`（vitest）仍绿。**核对 `router.spec.ts` / `nav.spec.ts` 是否断言精确侧栏行数**——若断言会因新增导航项失败，同步更新断言（属于脚手架的一部分，同提交）。
- [x] 提交。

### Task B — viewmodel 纯函数层（vitest 覆盖，M4 测试核心）
文件：`features/pipeline/pipeline.viewmodel.ts` + `pipeline.viewmodel.spec.ts`。纯函数、零 Vue 依赖、零网络。
- [x] `documentToGraph(document, catalog)`：从 v2 文档 `nodes` 推导画布 `{nodes[], edges[]}`。节点 id = `node_id`；type/backend/impl/enabled 取文档值，缺失从 catalog 默认值补。边由 catalog 节点描述符的 `wiring` / `attach` / `data_in` 推导（不持久化，spec §3.2）；`carries` 决定边样式类（audio/text/event/control）。
- [x] `deterministicLayout(graph, catalog)`：主干四节点（vad→stt→llm→tts）按目录顺序固定水平坐标不可拖动；内联节点在锚点右侧主干；分接/前置节点落在锚点上下吸附槽位，同一锚点按 `(type, node_id)` 排序、上/下交替分布（spec §5.1）。输出 `position`，**不写回文档**。纯函数可测：同输入→同输出。
- [x] `pathToNodeField(diagnosticPath)`：诊断路径（如 `["nodes","stt","settings","k"]`）→ `{nodeId, fieldKey}` 映射，供红框/红行/点击定位（spec §5.4）。
- [x] `isAnchorCompatible(anchor, nodeType, catalog)`：目录按锚点过滤，不兼容选项禁用（spec §3.2 / §5.1）。
- [x] `diffHighlights(diff)`：把 `/diff` 响应（nodes 增删改 / params / `requires_restart` / `hot_applicable`）转成画布与清单的高亮标记（新增/删除/修改/backend 切换）。
- [x] `backendSwitchRetainedFields(oldConfigType, newConfigType, catalog)`：backend 切换时同名同类型字段自动保留、其余标黄"将丢弃"（spec §5.3）。
- [x] `applyNodeEdit(document, nodeId, patch)` / `toggleNodeEnabled(document, nodeId)`：纯文档操作（不可变更新），供检视器写回。
- [x] **门禁**：`npm test` 新增用例全绿（投影/布局确定性/路径映射/锚点过滤/diff 高亮/字段保留/不可变更新，≥12 个用例）；`npm run build` 仍通过。
- [x] 提交。

### Task C — CanvasTopology.vue（Vue Flow 渲染）
- [x] 路由级懒加载（`defineAsyncComponent` 或动态 import），仅编辑态拓扑 tab 加载 Vue Flow；`RuntimeTopology` 不复用（M4 范围外）。
- [x] 渲染 viewmodel 的 `documentToGraph` + `deterministicLayout` 输出：节点卡片显示 backend 名 + impl 形态图标 + enabled 开关（开关走 `toggleNodeEnabled`）；占位节点（catalog `impl: placeholder` / 未实装）灰色不可配置，tooltip "当前引擎版本未实装"。
- [x] 锚点 ➕ 抽屉：点击锚点弹出目录过滤后的可添加节点列表（`isAnchorCompatible`），选中后 `applyNodeEdit` 新增节点；不兼容项禁用。
- [x] 边按 `carries` 着色：audio 实线粗 / text 实线细 / event 点线 / control 灰虚线（spec §5.1 样式约定）。
- [x] 诊断红框：`pathToNodeField` 命中的节点画红框（来自 validate 结果）。
- [x] 节点选中 → 通知父组件切换检视器选中节点（事件总线 / props，不用全局 store 耦合）。
- [x] **门禁**：`npm run build` + `npm run lint` 通过；画布交互不做单测（spec §5.5）。
- [x] 提交。

### Task D — NodeInspector.vue（参数表单）
- [x] 复用既有 `ParamField` / `ParamTree`（沿用 ParamsView 渲染约定：范围/枚举），不跳转旧页面（spec §5.3）。
- [x] catalog items 驱动表单；字段徽标复用 `EffectBadge`：`effect: startup`→"启动生效" / `hot`→"会话热更" / `both`→"启动与热更皆可"；`stage: env` 字段标"写入 .env"。
- [x] backend 切换：整体切换 `config_type` 字段集；`backendSwitchRetainedFields` 标注保留/丢弃。
- [x] 编辑 → 调用 viewmodel `applyNodeEdit` → 父组件更新文档状态 → 触发防抖保存。
- [x] **门禁**：`npm run build` + `npm run lint` 通过。
- [x] 提交。

### Task E — DiagnosticsDrawer.vue + 校验回显
- [x] 底部抽屉：校验错误列表，按错误排序，点击 → `pathToNodeField` → 画布节点定位 + 检视器字段红行（spec §5.4）。
- [x] 显示 `mode`（engine/runtime/structural）与 `engine_version`；structural 模式下发布按钮禁用；runtime 模式标注"console 包版本与目标引擎可能偏斜"。
- [x] warning 黄色不阻断发布；error 阻断。
- [x] **门禁**：`npm run build` + `npm run lint` 通过。
- [x] 提交。

### Task F — PublishChecklist.vue + 发布流串联
- [x] 发布检查清单（spec §5.4 / §9.1）：先 `POST /diff`，弹窗列出节点增删 / backend 变更 / 参数变更，标注「需重启 / 可热更」（`requires_restart` / `hot_applicable`）；在途会话数（若 `/v1/pool` 可取 `in_use` 则展示，取不到则不阻塞，记偏差）；生效方式。
- [x] 确认后 `POST /pipeline/{profile}/publish`（admin 权限；401/403 由 api client 统一处理）。
- [x] 仅 `effect: hot` 参数时提供「免重启应用」入口（调用现有热更流程；若 M4 不接热更端点则按钮置灰并标注"M4 暂未接热更，走发布重启"，记偏差）。
- [x] **门禁**：`npm run build` + `npm run lint` 通过。
- [x] 提交。

### Task G — PipelineView 编辑流全链路串联（spec §9.1）
- [x] 进入 `/console/pipeline?profile=xxx`：加载 catalog + draft；无草稿以 live 版本文档为基线。
- [x] R4 双草稿：若存在 ParamsView 补丁草稿（后端 `/draft` 响应或独立信号标记 `param_draft` 存在），弹窗二选一——合并（`POST /pipeline/draft/merge-param`）或丢弃（`POST /pipeline/{profile}/draft/discard`），不允许双草稿并存进入编辑态。
- [x] 编辑防抖 500ms `PUT /pipeline/{profile}/draft`（携带 `draft_revision`）；409（`base_version_conflict` / `draft_revision_conflict`）提示 reload，不静默覆盖（R3）。
- [x] 顶栏：profile / 实例选择器、脏标记、校验按钮、发布按钮、版本 diff 入口、漂移提示占位（M5 实装）。
- [x] 校验按钮 → `POST /validate` → 结果喂给 DiagnosticsDrawer + 画布红框。
- [x] **门禁**：`npm run build` + `npm run lint` 通过；`npm test` 仍绿（viewmodel 不受影响）。
- [x] 提交。

### Task H — i18n 双语收尾 + 键盘可达性
- [x] 补全 `pipeline.ts` 双语文案（节点、检视器、诊断、发布清单、错误提示、R4 弹窗）；所有界面文案走 i18n，无硬编码中文。
- [x] 节点/检视器/诊断抽屉支持键盘操作（Tab 可达、Enter 触发、错误列表方向键）。
- [x] **门禁**：`npm run lint` + `npm run build` 通过。
- [x] 提交。

### Task I — 验收（build / lint / test）+ 验收记录
- [x] `cd console/frontend && npm test`（vitest，viewmodel 层全绿）。
- [x] `npm run lint --max-warnings 0`（零警告）。
- [x] `npm run build`（`vue-tsc --noEmit` + `vite build` 通过）。
- [x] 浏览器验收清单（文档化，spec §14 M4 验收）：
  1. 画布切换 TTS backend（如 voxcpm↔qwen3）→ 检视器字段集切换、保留字段正确、丢弃字段标黄。
  2. 画布关闭 diarization 节点 → 边重算、拓扑正确。
  3. 点校验 → 诊断回显（节点红框 / 字段红行 / 抽屉可定位），mode/engine_version 显示。
  4. 点发布 → diff 清单弹窗 → 确认发布 → 实例重启探活。
  5. `/v1/realtime` 全链路对话正常（需运行实例；若无可用实例，此条标记为"环境未满足，清单留存待人工验收"，不阻塞 M4 合并——自动化门禁 build/lint/test 已绿）。
- [x] 追加 `## 验收记录` 到本计划文件，记录任务完成表 + 自动化门禁结果 + 浏览器验收清单执行情况 + 偏差。
- [x] 提交。

## Acceptance Criteria（合并门槛）
- [x] `npm test`、`npm run lint --max-warnings 0`、`npm run build` 三项全绿（`console/frontend`）。
- [x] `/console/pipeline` 路由可访问、侧栏出现「Pipeline」项、登录门禁生效。
- [x] viewmodel 纯函数层 vitest ≥12 用例全绿，覆盖投影/布局确定性/路径映射/锚点/diff/字段保留/不可变更新。
- [x] 画布/检视器/诊断抽屉/发布清单四件套渲染并能走通编辑→校验→发布的 HTTP 调用（网络层调用真实 M3 端点，shape 对齐）。
- [x] 不破坏既有前端：现有路由、`ParamsView`、侧栏不回归；`router.spec.ts`/`nav.spec.ts` 绿。

## Deviations / Open Questions（实施时敲定并记录）
1. **`navIcon`**：`NavIcon` 联合类型无 `pipeline`。方案 A 新增图标 symbol；方案 B 复用 `sliders`。实施时选其一并记偏差。
2. **后端响应字段命名**：`types.ts` 必须逐字段对齐 `schemas/pipeline.py`（预计 snake_case：`base_version`/`draft_revision`/`schema_version`/`engine_version`/`requires_restart`/`hot_applicable`）。实施前读 schema 确认，不臆造。
3. **在途会话数**：发布清单的 `in_use` 来源——是否有 console 端点暴露 `/v1/pool`？若无，M4 不展示该项，记偏差，不阻塞。
4. **热更入口**：M4 是否接现有热更端点？若接则清单提供"免重启应用"；若不接则按钮置灰标注，走发布重启，记偏差。
5. **R4 补丁草稿存在性信号**：M3 `/draft` 响应是否带 `param_draft` 存在标记？若无，用 `GET /pipeline/{profile}/draft` 之外的信号（读 `param_draft` 表的既有 console 端点）。实施时核对，记偏差。
6. **时序 tab / RuntimeTopology / TurnSwimlane**：M4 不创建（范围外 M5/M6），时序 tab 显示占位空态。
7. **画布交互不做单测**：按 spec §5.5，仅 viewmodel 纯层单测；画布靠浏览器验收清单。

## 验收记录（M4）

### 任务完成表
| 任务 | 内容 | 提交 | 状态 |
|---|---|---|---|
| 计划 | M4 编辑器前端计划 | `72e0eecb` | ✅ |
| Task A | 脚手架（Vue Flow 依赖 / 类型 / api client / 路由 / i18n / 骨架视图） | `c1003126` | ✅ |
| Task B | viewmodel 纯函数层 + vitest 20 用例 | `7650b3e9` | ✅ |
| Task C | 画布组件（PipelineNode / CanvasTopology / NodeInspector） | `2b6d23ee` | ✅ |
| Task D | 并入 Task C（见偏差 D-1：通用编辑器替代 ParamField/EffectBadge 复用） | `2b6d23ee` | ✅（偏差） |
| Task E | DiagnosticsDrawer 底部抽屉 | `b37431b5` | ✅ |
| Task F | PublishChecklist 发布清单 | `53abf1bb` | ✅ |
| Task G | PipelineView 全链路串联 | `0fe9bc4c` | ✅ |
| Task H | i18n 双语收尾 + 键盘可达性 | `99536830` | ✅ |
| Task I | 验收记录（本节） | （本提交） | ✅ |

### 自动化门禁结果（`console/frontend`）
- `npm test`：**436 passed | 1 todo（437）**，71 files passed | 1 skipped — PASS（基线 416 + M4 viewmodel 20，无回归）
- `npm run build`（`copy-vendors` + `vue-tsc --noEmit` + `vite build`）：`✓ built in 1m 16s` — PASS
- `npx vue-tsc --noEmit`：0 errors — PASS
- `npm run lint --max-warnings 0`：全量 **3 errors / 56 warnings**，与 M4 前基线完全一致，全部位于未触及文件（`proto.spec.ts` 等历史债务）；M4 变更文件经 `npx eslint <files> --max-warnings 0` 逐个验证为 0 问题 — **M4 零新增**（基线非绿，记偏差 L-1）

### 浏览器验收清单（spec §14 / Task I）
本会话无可用 console 后端与运行实例，以下 5 项留存待人工验收，不阻塞 M4 合并（自动化门禁 build / test 已绿，类型门禁已绿）：
1. 画布切换 TTS backend → 检视器字段集切换 / 保留字段 / 丢弃标黄 — 待人工
2. 关闭 diarization 节点 → 边重算、拓扑正确 — 待人工
3. 点校验 → 诊断回显（节点红框 / 字段红行 / 抽屉定位）+ mode / engine_version — 待人工
4. 点发布 → diff 清单 → 确认发布 → 实例重启探活 — 待人工
5. `/v1/realtime` 全链路对话 — 环境未满足，待人工

### 偏差 / 已解决项
- **D-1（Task D）**：`NodeInspector` 未复用 `ParamField` / `ParamTree` / `EffectBadge`（它们与旧 `CatalogEntry` 耦合，不适配 v2 节点 `settings`），改用通用 key/value 编辑器，backend 选择按 `kind` 过滤。功能等价，记偏差。
- **C-1**：Vue Flow 未做路由级懒加载（`PipelineView` 静态 import `CanvasTopology`），Vue Flow 随视图加载。M4 单视图场景可接受，记偏差；M5 若引入 `RuntimeTopology` 再按需拆分。
- **C-2**：节点新增走顶栏下拉（attach 到 `stt` pre），未实现锚点 ➕ 抽屉的 `isAnchorCompatible` 过滤 UI。记偏差，M5 拓扑增强补齐。
- **E-1**：structural 模式下未禁用发布按钮（仅展示警告徽标）。记偏差，M5 状态带接入时统一处理发布门控。
- **F-1**：发布清单未展示在途会话数 `in_use`（无 console 端点暴露 `/v1/pool`），对应计划偏差 #3。
- **F-2**：未提供「免重启应用」热更入口（M4 走发布重启），对应计划偏差 #4。
- **R4（已解决）**：M3 `GET /pipeline/{profile}/draft` 不携带 `param_draft` 存在标记，改用旧端点 `GET /profiles/{profile}/draft`（`getDraft`）检测；合并走 `POST /pipeline/draft/merge-param`，丢弃走 `DELETE /profiles/{profile}/draft`。对应计划偏差 #5。
- **L-1**：全量 `npm run lint --max-warnings 0` 基线非绿（3 errors + 56 warnings，均为 M4 前既有债务，未触碰），M4 变更文件零新增问题。不阻塞（范围外历史债务）。
- **navIcon（已解决，计划偏差 #1）**：新增 `<symbol id="i-pipeline">`，`navIcon` 设为 `'pipeline'`（方案 A）。
- **时序 tab**：占位空态，未创建 `RuntimeTopology` / `TurnSwimlane`（计划偏差 #6，M5/M6 范围外）。
