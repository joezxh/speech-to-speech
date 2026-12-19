# Pipeline 全阶段（9 stage）可视化扩展 — 实现计划

## 仓库调研结论

### 当前实现
- [DeployPipelineTab.vue](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/deploy/DeployPipelineTab.vue#L64-L146) 的流程图只渲染 `ENGINE_STAGES = ['vad', 'stt', 'llm', 'tts']` 四个引擎阶段，水平排列成 `vad → stt → llm → tts`
- 每个节点是矩形 `.pipeline-node`，下方可挂 AntD `<a-select>` 模型下拉
- 点击任意节点 → `selectedStage` → 底部 `.pipeline-stage-detail` 渲染该 stage 的全部参数（来自 `props.rows`）

### 数据源天然已支持 9 stage
- [DeployView.vue:L98-L100](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/DeployView.vue#L98-L100) 定义了全部 9 个 stage：`PARAM_STAGES = ['client', 'deploy', 'env', 'llm', 'runtime', 'server', 'stt', 'tts', 'vad']`
- 传给 `DeployPipelineTab` 的 `rows` prop 包含**全部 9 类**参数（按 `.stage` 过滤即可）
- `stageModels` / `stageModelOptions` 只覆盖 4 个引擎 stage，非引擎 stage 没有 entry → `currentModelOf()` 返回 null → 下拉自动隐藏，**无需改动父组件**
- STAGE_MEANINGS 已覆盖全部 9 个 stage 的中文含义

### 5 类缺失参数的性质
| Stage | 是否有 backend | 是否有模型下拉 | 用途 |
|---|---|---|---|
| `env` | ❌ 单实现 | ❌ | 环境变量兜底层 |
| `deploy` | ❌ 单实现 | ❌ | 部署/运维参数 |
| `runtime` | ❌ 单实现 | ❌ | Python 运行时本身 |
| `server` | ❌ 单实现 | ❌ | WebSocket / LiveKit 服务端 |
| `client` | ❌ 单实现 | ❌ 标注 READ-ONLY | 桌面/浏览器客户端 |

## 目标布局（3 条独立箭头链，均为横向，行与行之间互不连线）

```
┌─ 全局参数区 ──────────────────────────────────────────┐
│  ○ ENV → ○ RUNTIME → ○ DEPLOY                           │  ← 圆形节点，三色独立，箭头串联
└────────────────────────────────────────────────────────┘
┌─ 引擎管线 ─────────────────────────────────────────────┐
│  ▭ VAD → ▭ STT → ▭ LLM → ▭ TTS                        │  ← 现有矩形节点，箭头串联
└────────────────────────────────────────────────────────┘
┌─ 对外服务区 ──────────────────────────────────────────┐
│  ▭ SERVER → ▭ CLIENT (只读)                            │  ← 独立矩形配色，箭头串联
└────────────────────────────────────────────────────────┘
```

- 三条**独立箭头链**，每条内部横排串联（A→B→C），行与行之间**没有任何连线**
- Row-A（上部全局）：env → runtime → deploy，**圆形**节点，三色独立，标注"全局参数区"
- Row-B（中部引擎）：vad → stt → llm → tts，现有矩形节点，保留模型下拉
- Row-C（下部服务）：server → client，独立配色，**不关联** TTS，client 标 READ-ONLY
- 全部 9 个节点可点击 → 底部参数详情面板（`selectedStage` 现有逻辑）
- 只有 4 个引擎 stage 显示 `<a-select>` 模型下拉（stage ∈ ENGINE_STAGES）

## 要修改的文件

### 1. `src/components/deploy/DeployPipelineTab.vue`（主要改造）

**模板改动：**
- 把 `.pipeline-flow` 从单行 flex 改为纵向 flex-column，内含 3 个独立 `.pipeline-flow-row`
  - Row-A `.pipeline-flow-row-global`：渲染 `['env', 'runtime', 'deploy']`，**圆形按钮 + 箭头串联**
  - Row-B `.pipeline-flow-row-engine`：现有 `ENGINE_STAGES = ['vad', 'stt', 'llm', 'tts']`，矩形 + 箭头 + 模型下拉
  - Row-C `.pipeline-flow-row-peripheral`：`['server', 'client']`，矩形 + 箭头串联
- 圆形节点 class：`.pipeline-node-global`，圆形（`border-radius: 50%`），独立配色（env=橙、runtime=青、deploy=紫）
- 矩形节点按 row 给差异化 class：engine 用 `.pipeline-node`（保持现有蓝），peripheral 用 `.pipeline-node-peripheral`（server=深蓝、client=灰）
- client 节点加 `<span class="pipeline-node-badge readonly">只读</span>`
- 三条链**各自独立**，行与行之间无连线
- 模型下拉只在 `hasModelDropdown(stage)` 为 true 时渲染（stage ∈ ENGINE_STAGES）

**脚本改动：**
- 新增常量：`GLOBAL_STAGES = ['env', 'runtime', 'deploy']`（箭头顺序）、`PERIPHERAL_STAGES = ['server', 'client']`
- `engineStages` 保持原样（只给 Row-B 用）
- 新增 `allVisibleStages` computed，用于替换现有 `v-if="!engineStages.length"` 的空态判断（应检查三个 row 的并集）
- 新增 `hasModelDropdown(stage): boolean`
- 样式中为 `pipeline-node-wrapper` / `pipeline-node` / `pipeline-node-global` / `pipeline-node-peripheral` 增加差异化颜色类

**样式改动（scoped less）：**
- `.pipeline-flow` 改 `flex-direction: column`，`gap: 14px`
- `.pipeline-flow-row` — 横向 flex 容器，居中，带 `gap: 8px` 用于箭头
- `.pipeline-flow-row-global` — 圆形节点行，居中 gap 稍大
- `.pipeline-flow-row-peripheral` — 服务节点行，居中 gap 同 engine
- `.pipeline-node-global` — `border-radius: 50%` + 尺寸 `80×80` + 独立色系（env=橙、runtime=青、deploy=紫）
- `.pipeline-node-peripheral` — server=深蓝、client=灰 + badge 支持
- `.pipeline-node-badge.readonly` — 红色徽章（`只读`）

### 2. `src/i18n/locales/zh-CN/deploy.ts` & `en-US/deploy.ts`

新增键：
- `pipelineFlow.globalSection` = 全局参数区 / Global parameters
- `pipelineFlow.peripheralSection` = 对外服务区 / Service & Client
- `pipelineFlow.readonly` = 只读 / read-only

### 3. 无需改动的文件
- DeployView.vue — `stageModels` / `stageModelOptions` / `rows` 都已正确传递
- catalogMeanings.ts — STAGE_MEANINGS 已覆盖全部 9 个 stage

## 实施步骤（依赖顺序）

1. **先写 i18n 键**（两个 locale 各加 3 个）→ 不阻塞后续，可以并行
2. **改造 DeployPipelineTab 模板**：把现有 `.pipeline-flow` 拆成 3 row 容器，env/deploy/runtime 圆形节点 + server/client 矩形节点 + client 徽章
3. **补脚本常量 + 辅助函数**：`GLOBAL_STAGES` / `PERIPHERAL_STAGES` / `allVisibleStages` / `hasModelDropdown`
4. **补样式**：圆形 / 不同配色 / row 布局 / badge
5. **类型检查 + 构建验证**（`vue-tsc --noEmit` + `vite build`）

## 依赖与注意事项

- **props.rows 里一定要有 9 类 stage 的参数行**：已确认——后端 `parameter-catalog.yaml` 包含所有 9 个 stage 的参数段，DeployView 传给 DeployPipelineTab 的 rows 是完整参数目录
- **server 节点独立于 TTS**：server→client 单独一条链，不与 engine 链首尾连线；三条链各自独立
- **env→runtime→deploy 有箭头串联**：全局参数也按执行/初始化顺序串联成独立链
- **点击圆形节点 → 底部参数面板**：现有 `selectedStage` + `stageRows(stage)` 逻辑天然支持，无需改动

## 验证

1. `npx vue-tsc --noEmit` — 零错误
2. `npx vite build` — 零错误
3. 浏览器检查（dev server）：
   - 页面加载时三条独立横向箭头链都渲染
   - 圆形节点行：ENV → RUNTIME → DEPLOY，三色区分明显
   - 矩形引擎行：VAD → STT → LLM → TTS，保留模型下拉
   - 服务行：SERVER → CLIENT（CLIENT 有「只读」徽章），配色独立
   - 点击任意节点 → 底部参数详情面板正确展示对应 stage 的全部参数
   - 圆形和 peripheral 节点无模型下拉，engine 4 节点下拉正常
   - 三条链之间无连线，布局无重叠无交叉

## 风险与处理

| 风险 | 处理 |
|---|---|
| `.pipeline-flow` 改为 column 后，中部 engine 行的 flex-wrap 行为变化 | 给每行加独立 `.pipeline-flow-row` 容器，保持 row 内横向 flex-wrap 不变 |
| 圆形节点点击区域太小难命中 | `min-width: 80px; min-height: 80px` + button 有 hover 态放大感 |
| 新增 stage 常量与 DeployView 侧 `_ENGINE_STAGES` 重名/混淆 | 命名为 `GLOBAL_STAGES` / `PERIPHERAL_STAGES`，只在 DeployPipelineTab 内部使用 |
| 中文含义缺失导致圆形节点 tooltip 空白 | 已确认 STAGE_MEANINGS 覆盖全部 9 个 stage，直接复用 |
