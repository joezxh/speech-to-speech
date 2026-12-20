# Console Frontend Impeccable UI 优化实施计划

> 状态：待审批。审批前不修改 `console/frontend` 下任何源码；本计划文件是 Plan Mode 唯一允许的新增文件。

## 1. 计划目标

对 [console/frontend](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend) 执行一次以 **Impeccable Operate 模式**为主的界面质量优化：控制台是高密度运维工具，不做视觉世界替换，而是在现有 Vue 3 + Ant Design Vue + 暗色设计令牌体系上，提升可访问性、键盘操作、双语一致性、响应式密度、状态反馈和高频页面的视觉/交互精度。

本次工作采用 **critique → audit → prioritize → polish → verify** 的增量路径，优先处理全局 Shell 与高频运维路径，避免对 40+ 个 Vue 文件进行无差别重写。

## 2. 仓库研究结论

### 2.1 技术栈与验证命令

- 前端位于 [console/frontend](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend)，技术栈为 Vue 3.4、TypeScript、Vite 5、Pinia、Vue Router、vue-i18n、Ant Design Vue 4、Vue Flow。
- 可用脚本定义于 [package.json](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/package.json#L6-L13)：
  - `npm run dev`
  - `npm run build`：先复制 vendors，再执行 `vue-tsc --noEmit` 与 `vite build`
  - `npm run lint`：`eslint . --max-warnings 0`
  - `npm run test`：`vitest run --passWithNoTests`
  - `npm run test:e2e`：Playwright 命令，但当前 frontend 根目录未发现 `playwright.config.*`，执行前需确认配置位置。
- 本地已存在 `node_modules` 与 Vitest 可执行文件，可直接运行单元测试。

### 2.2 现有设计与质量基础

- 设计令牌集中在 [tokens.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/styles/tokens.ts#L1-L75)，包含 Shell、Voice、圆角、字体和 `TOKEN_ENFORCED_GLOBS`。
- 全局样式由 [index.less](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/styles/index.less)、[variables.less](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/styles/variables.less)、[prototype.less](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/styles/prototype.less)、[voice.less](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/styles/voice.less) 等组成。
- 已有颜色禁令测试 [hex-ban.spec.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/styles/hex-ban.spec.ts#L38-L53)，但当前只强制 `TOKEN_ENFORCED_GLOBS` 中的样式、Shell、登录、Overview、Traffic、proto 组件等范围。
- 已有中英双语 parity 测试 [i18n.spec.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/i18n/i18n.spec.ts#L19-L39)，新增文案必须同时进入 `zh-CN` 与 `en-US`。
- 已有 [ErrorBanner.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/ErrorBanner.vue)、[PModal.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/proto/PModal.vue)、[PDrawer.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/proto/PDrawer.vue)、[PToast.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/proto/PToast.vue) 等共享反馈组件。
- 项目已有大量 colocated spec，包括 [consoleLayout.viewmodel.spec.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/layouts/consoleLayout.viewmodel.spec.ts)、[KvProbeView.spec.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/KvProbeView.spec.ts) 等。

### 2.3 必须保护的未提交工作

当前工作区已有与本目录相关的未提交变更：

- 已修改：[LabelledSelect.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/deploy/LabelledSelect.vue)、中英 i18n index/nav、[routeViews.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/routeViews.ts)、[router/index.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/router/index.ts)。
- 未跟踪：[kvProbe.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/api/kvProbe.ts)、[components/kvprobe](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/kvprobe)、KvProbe 中英文案、[KvProbeView.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/KvProbeView.vue) 与其测试。
- 上一阶段生成的 [PRODUCT.md](file:///D:/work/qwen-audio-agent/speech-to-speech-src/PRODUCT.md) 也仍未跟踪。

实施时不得 reset、checkout、覆盖或格式化这些既有改动；对 KvProbe 只做表现层和可访问性修复，不改变 API、数据流或探测逻辑。最终不提交 Git。

## 3. 静态审计发现与优先级

| 优先级 | 发现 | 证据 | 用户影响 | 优化方向 |
|---|---|---|---|---|
| P0 | Shell 存在硬编码英文 `aria-label/title` 与硬编码中文菜单，未完全走 i18n | [ConsoleLayout.vue#L250-L328](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/layouts/ConsoleLayout.vue#L250-L328)、[ConsoleLayout.vue#L343-L393](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/layouts/ConsoleLayout.vue#L343-L393)、[zh-CN/shell.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/i18n/locales/zh-CN/shell.ts)、[en-US/shell.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/i18n/locales/en-US/shell.ts) | 英文界面下仍出现中文 tab 菜单；读屏名称不随语言切换 | 补齐 `shell.*` 键，模板全部改用 `t()`，保持中英键集合一致 |
| P0 | Tab 是带 `@click` 的 `div`，关闭按钮嵌套为 `role="button"`；缺少 tablist/tab/tabpanel、选中态、方向键和 Home/End 语义 | [ConsoleLayout.vue#L332-L367](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/layouts/ConsoleLayout.vue#L332-L367) | 键盘与读屏用户难以理解和操作多标签 | 重构为 `tablist > presentation wrapper > tab button + close button`，面板补 `role="tabpanel"`、id/aria 关系与键盘导航；保留现有 class 和业务事件 |
| P0 | 右键菜单通过 Teleport 渲染，但缺少 menu/menuitem 语义、焦点管理、方向键/Esc/焦点归还 | [ConsoleLayout.vue#L371-L395](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/layouts/ConsoleLayout.vue#L371-L395) | 键盘用户无法可靠关闭或操作菜单，焦点可能丢失 | 增加 `role="menu"/"menuitem"`、Esc、ArrowUp/Down、Home/End、打开聚焦与关闭归还焦点 |
| P1 | 顶部栏在 980–1440px 的中间密度区间缺少渐进式收敛；现有响应式主要只有 `max-width: 979px` | [ConsoleLayout.vue#L249-L329](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/layouts/ConsoleLayout.vue#L249-L329)、[ConsoleLayout.vue#L888-L930](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/layouts/ConsoleLayout.vue#L888-L930) | 笔记本宽度下集群、Profile、健康状态、版本、语言、用户和操作按钮容易拥挤 | 增加 1440/1280/1100 等中间断点，以隐藏次要文字而非删除功能；窄屏保持抽屉导航和可横向访问的关键控件 |
| P1 | 原生 `select` 显式 `outline: none`，但同处未提供完整 `:focus-visible` 替代；全局 reduced-motion 覆盖不完整 | [ConsoleLayout.vue#L526-L533](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/layouts/ConsoleLayout.vue#L526-L533)；全局仅少量组件处理 reduced-motion | 键盘焦点可见性不稳定，动态面板对前庭敏感用户不友好 | 为 Shell 控件补统一 focus ring；增加全局 reduced-motion 降级，保留必要状态反馈 |
| P1 | Impeccable detector 检出 3 个 side-tab accent border 警告；另一个命中位于 Less 注释，需人工判定为误报 | [SessionRecordDetail.vue#L270-L276](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/voice/SessionRecordDetail.vue#L270-L276)、[prototype.less#L455](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/styles/prototype.less#L455) | 单侧色条是常见模板化外观，状态层级也可被更清晰的完整边框/底色/图标替代 | 对真实组件改为完整语义边框、柔和状态底色或前置图标；注释命中不做无意义修改 |
| P1 | 44 个 Vue 文件中约有 656 行裸 hex/rgba 命中；现有 hex ban 只覆盖部分 enforced globs。该数字是线索，不等于 656 个违规 | [tokens.ts#L63-L75](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/styles/tokens.ts#L63-L75)、[hex-ban.spec.ts#L38-L53](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/styles/hex-ban.spec.ts#L38-L53) | 高频页面容易产生颜色漂移，暗色主题对比度和后续主题化成本增加 | 只清理本次实际触碰的语义表面；数据可视化/Canvas 分类色先审计，不做高风险全局替换；清理干净的文件再加入 enforced globs |
| P1 | 高频复杂页面的 loading/empty/error/retry 模式存在但分布不均；自定义 Modal/Drawer/Tree 仍需焦点、标签和窄屏审查 | [DeployParamsModal.vue#L1-L120](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/deploy/DeployParamsModal.vue#L1-L120)、[DeployView.vue#L53-L110](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/DeployView.vue#L53-L110)、[DeployView.vue#L1149](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/DeployView.vue#L1149) | 参数配置、Agent 同步、Pipeline 校验等高压任务中，反馈不清晰会增加误操作风险 | 统一状态文案/`role=status/alert`、焦点、错误关联、固定操作条、窄屏 Modal 宽度与内部滚动 |
| P2 | Pipeline、Voices、Observability 页面已有局部响应式规则，但断点、卡片密度、图例和状态表达仍需系统巡检 | [PipelineTemplateWorkspace.vue#L1445-L1518](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/pipeline/PipelineTemplateWorkspace.vue#L1445-L1518)、[VoiceView.vue#L786](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/VoiceView.vue#L786)、[OverviewView.vue#L450](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/OverviewView.vue#L450) | 不同页面在 1366/1280/1024/390 下的表现不一致；图表和状态可能只靠颜色区分 | 按路由做浏览器矩阵巡检，修复溢出、滚动、图例、非颜色状态提示和触控尺寸 |

## 4. 实施原则与非目标

### 4.1 实施原则

1. **Operate 模式优先**：保持专业控制台的信息密度和高效率，不做营销化、强动画或颠覆性视觉重设计。
2. **保留既有产品事实**：不改变 API、数据模型、路由名称、权限语义、发布流程、Agent 同步链路、Pipeline 草稿/发布逻辑和音色预计算逻辑。
3. **先 Shell 后页面**：先修复全局导航、标签、焦点、双语和响应式基础，再打磨 Deploy、Pipeline、Voices、Observability 高频路径。
4. **类名与测试钩子优先保留**：ARIA 重构以增补语义为主，不删除现有 class、`data-testid` 或组件 props/emit，避免破坏既有测试和用户本地习惯。
5. **令牌收敛采用棘轮方式**：每清理完一个文件/页面，再扩大 `TOKEN_ENFORCED_GLOBS`，只增不减；不进行一次性大规模颜色替换。
6. **中英双语同步**：所有新增 Shell 与页面文案同时写入 `zh-CN`、`en-US`，并通过 i18n parity 测试。
7. **浏览器验证与静态验证并重**：可访问性和响应式问题必须在真实浏览器尺寸与键盘路径中复核；后端不可用时明确记录认证页面验证受限，不绕过登录或修改数据库。
8. **UI 编辑前读取 Impeccable 工艺基线**：进入实际代码修改前先读取 `reference/craft-floor.md`，完成修改后运行 Impeccable detector 与前端验证。

### 4.2 非目标

- 不修改 FastAPI 后端、数据库迁移、部署脚本或生产配置。
- 不引入新的 UI 组件库、图表库或前端依赖，除非现有依赖明确无法满足且另行获得批准。
- 不做全量 redesign，不替换现有暗色视觉方向。
- 不把新的根级 `DESIGN.md` 或审计报告 Markdown 作为默认交付物；本次以代码、测试和验证证据为主。
- 不提交、推送、创建 PR、合并分支或执行破坏性清理。
- 不盲目重写所有裸 hex/rgba，尤其不直接改 Canvas/WebGL/图表分类色。

## 5. 涉及文件与模块

### 5.1 第一批：全局 Shell、双语、可访问性

- [ConsoleLayout.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/layouts/ConsoleLayout.vue)：Skip Link、顶栏响应式、Tab/右键菜单语义与键盘、焦点样式、reduced-motion。
- [consoleLayout.viewmodel.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/layouts/consoleLayout.viewmodel.ts)：如需要，抽取 tab DOM id、下一个 tab、菜单项移动等纯函数。
- [consoleLayout.viewmodel.spec.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/layouts/consoleLayout.viewmodel.spec.ts)：覆盖新增纯函数和边界条件。
- [zh-CN/shell.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/i18n/locales/zh-CN/shell.ts) 与 [en-US/shell.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/i18n/locales/en-US/shell.ts)：新增对称文案键。
- [styles/index.less](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/styles/index.less) 或 ConsoleLayout scoped 样式：全局 focus-visible、reduced-motion、Skip Link；优先放全局的仅限真正跨页面规则。
- [i18n.spec.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/i18n/i18n.spec.ts)：仅在新增键结构需要额外断言时扩展。

### 5.2 第二批：共享组件与设计一致性

- [SessionRecordDetail.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/voice/SessionRecordDetail.vue) 及其同目录测试：修复 Impeccable side-tab 警告。
- [LabelledSelect.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/deploy/LabelledSelect.vue)：保留当前未提交修改，只补焦点、对比度和一致性细节。
- [DeployParamsModal.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/deploy/DeployParamsModal.vue)：响应式宽度、焦点、树选择语义、滚动与底部操作区。
- [CatalogEntryDrawer.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/deploy/CatalogEntryDrawer.vue)、[KvProbeConfigDrawer.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/kvprobe/KvProbeConfigDrawer.vue)：Drawer 标题、焦点、表单错误与窄屏布局巡检。
- [ErrorBanner.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/ErrorBanner.vue)、[PModal.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/proto/PModal.vue)、[PDrawer.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/proto/PDrawer.vue)：仅在审计发现共享缺陷时修改，避免无必要抽象。
- [tokens.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/styles/tokens.ts) 与 [hex-ban.spec.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/styles/hex-ban.spec.ts)：仅在文件完成令牌收敛后扩展 enforced globs。

### 5.3 第三批：高频业务页面

- Deploy/机器与同步：[DeployView.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/DeployView.vue)、[MachinePager.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/deploy/MachinePager.vue)、[DeployPipelineTab.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/deploy/DeployPipelineTab.vue)、[DeployServicesTab.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/deploy/DeployServicesTab.vue)、[DeployModelsTab.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/deploy/DeployModelsTab.vue)、[DeployCatalogTab.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/deploy/DeployCatalogTab.vue)、[SyncResultDialog.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/proto/SyncResultDialog.vue)。
- Pipeline：[PipelineView.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/PipelineView.vue)、[PipelineTemplateWorkspace.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/pipeline/PipelineTemplateWorkspace.vue)、[PipelineRowWorkspace.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/pipeline/PipelineRowWorkspace.vue)、[CanvasTopology.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/pipeline/CanvasTopology.vue)、[PipelineNode.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/pipeline/PipelineNode.vue)、[NodeInspector.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/pipeline/NodeInspector.vue)、[DiagnosticsDrawer.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/pipeline/DiagnosticsDrawer.vue)、[TurnSwimlane.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/pipeline/TurnSwimlane.vue)。
- Voices：[VoicesView.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/VoicesView.vue)、[VoiceView.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/VoiceView.vue)、[VoiceLibraryTable.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/VoiceLibraryTable.vue)、[VoiceCreateDialog.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/VoiceCreateDialog.vue)、[VoiceEditDialog.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/VoiceEditDialog.vue)、[VoiceDetailDialog.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/VoiceDetailDialog.vue)、[VoiceAudition.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/VoiceAudition.vue)。
- Observability：[OverviewView.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/OverviewView.vue)、[TrafficView.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/TrafficView.vue)、[KvProbeView.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/KvProbeView.vue)、[components/kvprobe](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/kvprobe)、[InstanceTrendChart.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/InstanceTrendChart.vue)、[LogPanel.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/LogPanel.vue)、[LogAnalysisCard.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/LogAnalysisCard.vue)。
- 登录与前台覆盖层：[LoginView.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/LoginView.vue)、[ToolsView.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/ToolsView.vue)、[HistoryView.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/HistoryView.vue)、[SettingsView.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/SettingsView.vue)。

## 6. 依赖顺序实施步骤

### 阶段 0：基线、保护与 Impeccable 准备

1. 记录 `git status --short` 与 `git diff -- console/frontend`，确认既有 KvProbe、LabelledSelect、i18n、router 改动范围。
2. 运行现有前端测试作为基线：`npm run test`；如出现失败，区分存量失败、未提交 KvProbe 失败和环境问题，不在 UI 优化中顺手改无关逻辑。
3. 正式编辑前读取 Impeccable 的 `reference/craft-floor.md`，并按 Operate 模式约束方案。
4. 对 `console/frontend/src` 运行一次 Impeccable detector 留底；对结果按“真实问题 / 注释误报 / 数据可视化例外”分类。

### 阶段 1：全局 Shell 可访问性与双语（P0）

1. 在 [zh-CN/shell.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/i18n/locales/zh-CN/shell.ts) 与 [en-US/shell.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/i18n/locales/en-US/shell.ts) 同步新增导航、工具、历史、设置、关闭标签、关闭其它、关闭全部、右键菜单等键。
2. 替换 [ConsoleLayout.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/layouts/ConsoleLayout.vue) 中所有 Shell 硬编码英文/中文文案与 `aria-label/title`。
3. 增加跳到主内容的 Skip Link，并为 `<main>`/内容容器补充稳定 id 与可聚焦目标。
4. 重构标签结构为标准 tabs 模式：
   - 外层保留现有 `.shell__tabs` 样式与右键事件；
   - 每个标签使用 presentation wrapper + tab button + close button；
   - 补 `role="tablist"/"tab"/"tabpanel"`、`aria-selected`、`aria-controls`、`aria-labelledby`、`tabindex` 与左右/Home/End/Delete 键行为；
   - 不改变点击切换、中键或右键关闭、关闭其它/全部的业务语义。
5. 将 Teleport 右键菜单改为可键盘操作的 menu 模式，补 Esc、方向键、Home/End、打开聚焦和关闭焦点归还。
6. 为 Shell 原生 select、tab、close、汉堡、折叠按钮补统一 `:focus-visible` 样式；移除“只 `outline: none` 不替代”的焦点缺口。
7. 增加 Shell 与全局必要的 `prefers-reduced-motion` 降级，保留状态变化的颜色/文本反馈。
8. 扩展 [consoleLayout.viewmodel.spec.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/layouts/consoleLayout.viewmodel.spec.ts) 或新增聚焦组件测试，覆盖 tab id、活动 tab 索引、键盘移动边界和菜单可用项计算。

### 阶段 2：Shell 响应式与高密度顶部栏（P1）

1. 在 1440、1280、1100、979、768/390 宽度下审计顶栏、tabs、内容区内边距和抽屉导航。
2. 增加中间断点的渐进式收敛：
   - 窄于 1280px 隐藏版本号等非关键 mono 文本；
   - 窄于 1100px 弱化用户名/角色文本或集群/Profile 标签，但保留可操作控件与当前值；
   - 窄于 979px 沿用并完善现有抽屉导航、Scrim、焦点与 Esc 关闭；
   - 不通过永久隐藏集群/Profile 选择器来“解决”溢出。
3. 检查 tab 条横向滚动、滚动按钮/触控板/键盘可达性，以及关闭按钮在触摸宽度下的命中区域。
4. 验证页面级表格/代码块在窄屏使用容器内滚动，避免整页横向溢出。

### 阶段 3：共享设计质量与反馈模式（P1）

1. 修复 [SessionRecordDetail.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/voice/SessionRecordDetail.vue) 的真实 side-tab 警告，采用完整边框、状态底色或前置状态图标；同步更新受影响测试。
2. 审查 `outline: none` 命中点：[LabelledSelect.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/deploy/LabelledSelect.vue)、[KvProbeView.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/KvProbeView.vue)、[DeployView.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/DeployView.vue)、[tabCommon.css](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/models/tabCommon.css)，每个移除默认 outline 的可交互元素都必须有可见 focus 替代。
3. 对 Deploy/Pipeline/Voices/Observability 的加载、空、错误、成功反馈做一次模式收敛：
   - 加载使用 `a-spin`/skeleton 且避免页面跳动；
   - 空状态说明下一步动作；
   - 错误使用 [ErrorBanner.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/ErrorBanner.vue) 或 `a-alert`，提供重试/联系管理员等可执行动作；
   - 异步状态使用 `role="status"`，严重错误使用 `role="alert"`。
4. 优化 [DeployParamsModal.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/deploy/DeployParamsModal.vue)：
   - 宽度改为 `min(1200px, calc(100vw - 32px))` 一类响应式约束；
   - 头部、左侧 stage 树、右侧参数行和底部操作区在矮屏/窄屏可滚动且操作按钮可达；
   - stage 树补 `aria-current`/`aria-selected`、disabled 说明和清晰 focus；
   - 修改状态、Hot/Model/Ops 计数和应用/重载/重启按钮的风险层级更明确。
5. 对表单控件执行标签/错误/焦点一致性检查：输入项必须有可见 label 或 `aria-label`，错误关联 `aria-invalid` + `aria-describedby`，下拉项在暗色主题下保持对比度。
6. 每完成一个页面或共享目录的颜色清理，将对应 glob 加入 [tokens.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/styles/tokens.ts#L63-L75) 的 `TOKEN_ENFORCED_GLOBS`，并确保 hex-ban 测试通过。

### 阶段 4：高频业务页面 polish（P1/P2）

1. **Deploy / Machines**
   - 打磨 KPI 卡片、机器选择器、筛选栏、分页器、表格粘性表头/横向滚动和同步结果浮层。
   - 保留 Agent 同步结果 hover 浮层的既有视觉，但补充键盘 focus-within/点击触发与可关闭能力，避免 hover-only 信息。
   - 明确 draft/actual/expected/default 优先级、修改行淡黄状态、未保存提示和危险操作确认。
2. **Pipeline**
   - 巡检 Pipeline 列表、模板工作台、行级工作台、Vue Flow 画布、节点、Inspector、诊断抽屉和 TurnSwimlane。
   - 强化画布节点键盘焦点/选中态、Inspector 表单标签、校验/干跑结果状态、KPI/双栏 grid 在 1300/1200/1100px 的堆叠顺序。
   - 不修改画布坐标、草稿 patch、发布、模板“用作草稿”等业务逻辑。
3. **Voices**
   - 统一音色表格/卡片、筛选、试听、参考音频、状态 badge、创建/编辑/详情弹窗和预计算状态。
   - 试听按钮不因状态误禁用；音频控件提供可访问名称、键盘操作和状态文本；预计算/失败降级状态不只靠颜色。
4. **Overview / Traffic / KV Probe / Logs**
   - 统一卡片间距、标题层级、时间筛选、图表图例、空数据、错误和实时/暂停状态。
   - 图表状态增加文本/图例/图标等非颜色通道；KV Probe 未跟踪文件仅做样式与可访问性增量，不修改其 API 和数据结构。
5. **Login 与 Tools/History/Settings 覆盖层**
   - 登录表单补错误关联、loading、键盘提交和窄屏布局。
   - 检查前台覆盖层的焦点陷阱、Esc、滚动锁定、关闭后焦点归还；避免影响语音会话和音频 worklet 生命周期。

### 阶段 5：Impeccable 复检与自动化验证

1. 对所有实际修改文件运行 Impeccable detector；真实警告需修复，注释误报或数据可视化例外需在最终报告说明。
2. 运行针对性 Vitest：Shell viewmodel、i18n parity、hex-ban、SessionRecordDetail、Deploy/Pipeline/Voices/KvProbe 相关 spec。
3. 运行完整前端质量门禁：
   - `npm run lint`
   - `npx vue-tsc --noEmit`
   - `npm run test`
   - `npm run build`
4. 若存在可用 Playwright 配置和本地后端，运行 `npm run test:e2e`；否则不新建整套 E2E 基础设施，改用 Chrome DevTools MCP/浏览器手工矩阵验证。
5. 浏览器验证宽度：1440×900、1280×800、1024×768、768×1024、390×844。
6. 键盘路径至少覆盖：Skip Link、主导航、Tab 切换/关闭、右键菜单、Modal/Drawer、Deploy 参数树、表单错误、音色试听和主要表格操作。
7. 用 Chrome DevTools 检查 console/network 错误；如可用，运行 Lighthouse/Accessibility audit 并记录分数，但不以单一分数替代人工键盘验证。

## 7. 依赖与注意事项

- 所有新增 Shell 文案必须同时修改中英文两个 locale，否则 [i18n.spec.ts](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/i18n/i18n.spec.ts#L19-L28) 会失败。
- Ant Design Vue 4 的 Modal、Drawer、Select、Tabs 已内置大量焦点和键盘行为；优先通过组件 props、插槽和主题 token 调整，避免重造组件。
- Vue Flow 画布节点可能依赖鼠标事件和自定义 class，增加键盘语义时需验证拖拽、选择、连接和节点点击不受影响。
- 项目要求暗色主题下所有下拉项具备明确背景/文字色和对比度，继续复用 [LabelledSelect.vue](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/deploy/LabelledSelect.vue) 模式。
- 控制台参数页既有 28px 控件高度、12px 字体、统一过滤区和抽屉浮层等约定应保留。
- 浏览器验证认证页面需要本地 FastAPI/数据库/测试账号；若当前环境不具备，不得绕过鉴权或写入真实数据，应将认证后页面标记为 `BLOCKED`，并用组件测试、类型检查和构建结果提供替代证据。
- Impeccable 是设计质量方法，不覆盖仓库 AGENTS 规则；涉及测试、发布、PyPI、Git 安全和既有功能兼容时以仓库规则为准。

## 8. 风险与应对

| 风险 | 应对 |
|---|---|
| 范围覆盖整个 frontend，页面和状态众多 | 按 P0 Shell → 共享组件 → Deploy/Pipeline/Voices/Observability 分批；每批独立测试和复检，不做全目录格式化 |
| 工作区已有 KvProbe 等未提交改动 | 开始前记录 diff，编辑时只触碰必要行；不执行 checkout/reset/stash；最终分别报告既有改动与本次改动 |
| ARIA tab/menu 重构可能破坏现有组件测试或选择器 | 保留 class、事件和 `data-testid`，只增补角色/关系；同步更新因语义变化必需的测试断言，不删除业务断言 |
| 响应式 CSS 可能改变高密度运维页面效率 | 桌面优先、断点递进；优先隐藏非关键装饰文本而非功能；关键操作在窄屏仍可通过键盘和触摸到达 |
| 颜色令牌替换可能影响图表语义或对比度 | 先清理 Surface/Border/Text/Status 等语义样式；图表分类色、Canvas/WebGL 和 SVG 数据色单独审计，不做机械替换 |
| 浏览器认证后端不可用 | 登录页可直接验证；认证后页面使用 Vitest/jsdom、组件挂载和构建验证，并在最终报告明确未完成的浏览器项 |
| 全量 lint/test/build 暴露存量失败 | 先跑基线并记录失败；只修复本次改动引入的问题，无关存量问题单独列出，不扩大修改范围 |
| Impeccable detector 出现误报 | 结合源码上下文判定；例如 [prototype.less#L455](file:///D:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/styles/prototype.less#L455) 是说明注释时不修改代码 |
| 键盘焦点样式调整影响 Ant Design Vue 弹层 | 焦点规则限定到具体组件或使用 `:focus-visible`，避免全局 `outline: none`；弹层渲染到 body 时通过全局 token/class 处理 |

## 9. 完成定义

1. Shell 主导航、Tabs、右键菜单、Skip Link、Modal/Drawer 和核心表单可完整键盘操作，焦点可见，Esc/焦点归还行为正确。
2. Shell 与本次触碰页面的新增文案在 `zh-CN`/`en-US` 双语下均存在，i18n parity 测试通过。
3. 1440/1280/1024/768/390 宽度下无阻断性整页横向滚动；复杂表格和代码区域使用容器内滚动。
4. Impeccable detector 对本次修改文件无未处理的真实 warning；误报和例外有明确说明。
5. Deploy、Pipeline、Voices、Observability 的主路径具备一致的 loading/empty/error/status 表达，且未改变后端 API 与业务流程。
6. `npm run lint`、`npx vue-tsc --noEmit`、`npm run test`、`npm run build` 均通过；若存在存量失败或环境阻断，最终报告提供命令、结果和归因。
7. 浏览器验证记录包含宽度、键盘路径、console/network 错误和未覆盖项；不提交 Git。
