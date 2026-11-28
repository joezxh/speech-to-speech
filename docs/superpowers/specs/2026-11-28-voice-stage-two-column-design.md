# 语音舞台双侧会话布局（短设计）

## 意图

用户看原型 `#/conversation` 后要求：会话消息以语音球为视觉中轴分成左右两侧（助手居左、来电人居右），但**不做三栏**；语音球移到顶部并缩小到原型尺寸；消息**最新在顶部、历史向下堆积**；右侧「会话记录 / 访问路由」面板宽度稍微加大，记录列表同样最新在顶部。

## 目标

- 舞台保持单个转写流，靠角色左右对齐形成"两侧对话"观感，DOM 顺序仍是一条流（可访问性、保存契约不变）。
- 语音球颜色/尺寸/顶部间距严格复刻原型 `.orb` 与 `.v-stage` 的对应值。
- 右栏宽度从 360px 适度增加到 400px；两个 tab 共用同一列宽。
- 会话卡片列表：live/待保存卡置顶，其后的后端记录按 `createdAt` 倒序（最新在上）。

## 非目标 / 反目标

- 不做三栏 grid（助手列 | 球 | 来电人列），不改右侧面板的 tab 结构与路由行。
- 不改 store 的 `entries` 顺序、保存 payload、`messageOrdinal` 与片段对齐契约。
- 不修并行会话未提交的 tool/calendar WIP 引起的构建/棘轮失败。

## 约束

- 当前工作树含并行会话未提交改动：只改本设计列出的前端文件；提交只用显式路径清单。
- 右栏 400px 在 ≤1100px 断点仍回退单列。
- 消息倒序渲染使用 `key` 稳定的 computed，不修改 `store.entries` 本身。

## 方案（Approaches）

- **A（选定）**：`StageTranscript.vue` 内部按 `role` 做 `align-self`（user 右、assistant/tool 左），渲染时 `entries` 倒序（最新顶部，旧消息向下）；`OrbStage` 球体样式改为原型 128×128 + `radial-gradient(circle at 35% 30%, #2a3350, #12141d 70%)`，状态色沿用原型 listening/thinking/speaking；舞台 `align-content: start`、padding 对齐原型 26px 顶部间距，球 `margin: 0 auto 16px`；右栏 360→400px。改动集中在 3 个前端文件，保留所有现有行为。
- **B**：只改球体样式与间距、不动转写顺序和分侧——不满足"最新在顶部 / 两侧"。
- **C**：三栏 grid + 球居中——用户已明确否决，且窄屏与长文本更难处理。

## 已定细节

- 转写列表：`const newestFirst = computed(() => [...props.entries].reverse())`，仍按 `item.key` 渲染；`user` 右紫、`assistant`/`tool` 左灰，meta 提示置顶。
- 语音球：固定 128×128（小屏不放大），`aspect-ratio: 1`，原型 idle/listening/thinking/speaking 四态背景与光晕直接复刻；内部指示器尺寸按百分比缩放，保留现有可访问标签与禁用态。
- 舞台：`align-content: start`（去掉垂直居中），`padding: 26px 18px 20px`，球下外边距 16px；转写容器 `max-height: 300px; overflow-y: auto; scrollbar-gutter: stable`，新消息出现在顶部可视区。
- 右栏：`.voice-grid { grid-template-columns: 1fr 400px }`，≤1100px 单列不变。
- 卡片流：`SessionCards` 接收的 `cards` 中 saved 行按 `createdAt` 倒序排（live 卡仍置顶），不重复请求后端。

## 留给实施者

- 测试：StageTranscript 倒序/分侧；SessionLogPanel 卡片倒序；vue-tsc / vitest 全绿。
- 布局核对以原型 CSS 行 271–287 为基准；窄屏（≤1100px）手工检查单列回退。
