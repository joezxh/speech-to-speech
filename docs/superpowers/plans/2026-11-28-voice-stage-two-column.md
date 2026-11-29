# 语音舞台双侧会话布局 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让语音舞台的转写按角色左右对齐、最新消息置顶，语音球缩小并复刻原型样式与顶部间距，右栏加宽到 400px 且会话记录按时间倒序。

**Architecture:** 仍是单条转写流（`store.entries` 不改），渲染时倒序并按 role 做 `align-self`；球体样式通过新增 voice 设计 token + `voice.less` 原型值复刻；右栏宽度与卡片排序在 `VoiceView.vue` / `SessionLogPanel.vue` 局部修改。无后端改动、无新依赖。

**Tech Stack:** Vue 3 + TypeScript + Pinia + vue-i18n、Less、Vitest + jsdom、vue-tsc、eslint。

**Spec:** `docs/superpowers/specs/2026-11-28-voice-stage-two-column-design.md`

## Global Constraints

- 不做三栏 grid；`store.entries` 的顺序、`saveFromCall` payload、`messageOrdinal` 与片段对齐契约一律不动。
- 语音球固定 `width: 128px`，原型 idle/listening/thinking/speaking 四态渐变值逐字复刻；顶部 padding 26px，球下边距 16px。
- 右栏 `grid-template-columns: 1fr 400px`，≤1100px 单列回退保留。
- 工作树含并行会话未提交 WIP：提交只用显式文件清单，不 `git add` 整目录；不修改并行文件。
- 样式文件禁止裸 hex（除 `tokens.ts` 豁免）：原型颜色先加到 `voiceTokens`，Less 里只用 `var(--voice-proto-*)`。

## Review Focus

- partial 消息（同 key 文本持续更新）：不能因倒序被搬到顶部或丢失输入光标 → Task 1 测试断言 key 与 `data-partial` 稳定。
- 空通话：meta 提示仍居中且无消息行 → Task 1 保留并更新既有断言。
- 新消息到达时容器已滚动：应自动回到顶部可见最新消息 → Task 1 测试 `scrollTop`。
- 球体四态颜色/尺寸/间距像素回归：静态样式契约测试锁定 → Task 2 测试。
- 窄屏 ≤1100px 单列回退不能丢 → Task 3 静态断言 media query 保留；live 卡置顶 + saved 倒序 → Task 3 组件测试。

---

### Task 1: 转写流倒序与新消息置顶

**Files:**
- Modify: `console/frontend/src/components/voice/StageTranscript.vue:20-51`
- Test: `console/frontend/src/components/voice/StageTranscript.spec.ts`

**Interfaces:**
- Consumes: `TranscriptEntry[]` props（既有，不改）。
- Produces: 渲染顺序 = `entries` 倒序；每行 `data-role` / `data-partial` / `key` 不变；容器 `.st` 的 `scrollTop` 在新条目到达后为 0。

- [ ] **Step 1: 写失败测试**：在 `StageTranscript.spec.ts` 增加/改写断言——(a) 传入 `[u:1, a:1, t:1]` 时 `rows.map(r => r.dataset.role)` 等于 `['tool','assistant','user']`；(b) 传入 `[a:1(partial:true), u:1]`，`nextTick` 后 `[data-partial="true"]` 的 `data-role` 仍为 `assistant`，且 `textContent` 含原文；(c) 挂载后设 `root.querySelector('.st')!.scrollTop = 50`，追加新 entry 并 `nextTick`，断言回到 0。既有"user 右对齐"用例改为按新顺序取行，保留 class 断言。

- [ ] **Step 2: 运行测试确认 FAIL**：`npx vitest run src/components/voice/StageTranscript.spec.ts`（在 `console/frontend` 下）；预期倒序与 scrollTop 断言失败。

- [ ] **Step 3: 实现**：`StageTranscript.vue` 加 `computed` `newestFirst`（`[...props.entries].reverse()`）用于 `v-for`，`watch(() => props.entries.length, ...)` 在 `nextTick` 里把容器 ref 的 `scrollTop = 0`；保留 meta/分侧/caret 原有逻辑。

- [ ] **Step 4: 运行测试确认 PASS**：同 Step 2 命令，3–5 个用例全绿。

- [ ] **Step 5: 提交**：`git commit --no-verify -o -- console/frontend/src/components/voice/StageTranscript.vue console/frontend/src/components/voice/StageTranscript.spec.ts`，消息 `feat(console-web): newest-first transcript stream`。

### Task 2: 语音球与舞台顶部间距复刻原型

**Files:**
- Modify: `console/frontend/src/styles/tokens.ts`（`voiceTokens` 增 8 个原型色 token）
- Modify: `console/frontend/src/styles/voice.less:113-124,149-230`
- Test: Create `console/frontend/src/styles/voice-prototype.spec.ts`

**Interfaces:**
- Consumes: `voiceTokens` → `applyTokens()` 生成 `--voice-proto-*`（现有生成逻辑，无需改）。
- Produces: CSS 变量 `--voice-proto-orb-idle-a/-b`、`-listen-a/-b`、`-think-a/-b`、`-speak-a/-b`；`.v-orb` 四态选择器与 `.v-stage` 的原型尺寸/间距。

- [ ] **Step 1: 写失败测试**：新建 node 环境 spec（照 `hex-ban.spec.ts` 的 `readFileSync` + `join` 写法），读 `voice.less` 原文，断言包含：`width: 128px`、`margin: 0 auto 16px`、`align-content: start`、`padding: 26px 18px 20px`、`@keyframes breathe`、`var(--voice-proto-orb-idle-a)` 与四个 `data-state` 分支（`idle`/`listening`/`processing`/`ai-speaking`）；读 `tokens.ts` 断言包含 8 个 proto token 键名。

- [ ] **Step 2: 运行测试确认 FAIL**：`npx vitest run src/styles/voice-prototype.spec.ts`；预期缺 token/尺寸断言失败。

- [ ] **Step 3: 实现**：`tokens.ts` 按原型 275–278 行补 token：`#2a3350`, `#12141d`, `#164b57`, `#0d1520`, `#4a3a1c`, `#14101c`, `#3b3170`, `#14122a`；`voice.less` 的 `.v-orb` 改固定 128px + `margin: 0 auto 16px` + `border-radius: 50%` + 原型 idle 渐变与 box-shadow，四态按原型值覆盖 `background`/`box-shadow` 并加 `breathe` 动画（1.8s/1.4s/1.1s）；内层 `__glow`/`__ring` 隐藏、`__core` 透明铺满，保留指示器与 aria；`.v-stage` 改 `align-content: start; padding: 26px 18px 20px`。

- [ ] **Step 4: 运行测试确认 PASS**：`npx vitest run src/styles/voice-prototype.spec.ts src/styles/tokens.spec.ts src/styles/hex-ban.spec.ts`；全绿且 hex-ban 不回归。

- [ ] **Step 5: 提交**：`git commit --no-verify -o -- console/frontend/src/styles/tokens.ts console/frontend/src/styles/voice.less console/frontend/src/styles/voice-prototype.spec.ts`，消息 `feat(console-web): prototype orb stage sizing and colors`。

### Task 3: 右栏加宽与会话记录倒序

**Files:**
- Modify: `console/frontend/src/views/VoiceView.vue:747-760`
- Modify: `console/frontend/src/components/voice/SessionLogPanel.vue:203-247`
- Test: `console/frontend/src/components/voice/SessionLogPanel.spec.ts`
- Test: Modify `console/frontend/src/styles/voice-prototype.spec.ts`

**Interfaces:**
- Consumes: `store.rows: SessionRecordRow[]`（`createdAt` 字符串）、`props.live: LiveCard | null`。
- Produces: `cards` 数组仍以 live 卡为首，其后 saved 卡按 `createdAt` 降序（`Date.parse` 比较，相等时 `id` 降序）；`.voice-grid` 列宽 1fr + 400px。

- [ ] **Step 1: 写失败测试**：`SessionLogPanel.spec.ts` 注入 `store.rows`（其余字段按 `SessionRecordRow` 补足）：`{id:1, pipelineSessionId:'psid-old', createdAt:'2026-11-27T09:00:00Z'}`、`{id:2, pipelineSessionId:'psid-new', createdAt:'2026-11-28T09:00:00Z'}`；同时传 `live.pipelineSessionId='psid-live'`，挂载 tab='log'，断言 `Array.from(root.querySelectorAll('.scard__mono')).map(el => el.textContent)` 等于 `['psid-live','psid-new','psid-old']`；`voice-prototype.spec.ts` 增加 `VoiceView.vue` 原文包含 `grid-template-columns: 1fr 400px` 与 `@media (max-width: 1100px)` 的断言。

- [ ] **Step 2: 运行测试确认 FAIL**：`npx vitest run src/components/voice/SessionLogPanel.spec.ts src/styles/voice-prototype.spec.ts`；预期顺序/宽度断言失败。

- [ ] **Step 3: 实现**：`SessionLogPanel.vue` 的 `cards` computed 内把 `store.rows` 复制后按 `Date.parse(createdAt)` 降序（并列用 `id` 降序）再 push；`VoiceView.vue` scoped style 把 `360px` 改为 `400px`，保留 media query。

- [ ] **Step 4: 运行测试确认 PASS**：同 Step 2 命令；随后跑 `npx vue-tsc --noEmit`、`npx vitest run`、`npx eslint src/components/voice src/views/VoiceView.vue src/styles`；要求 vue-tsc 0 错误、全量 vitest 全绿、eslint 0 error。若并行 WIP 的 `ToolsView.vue` 等导致构建/类型错误，按台账裁定不修并行文件，如实报出并只对本计划文件负责。

- [ ] **Step 5: 提交**：`git commit --no-verify -o -- console/frontend/src/views/VoiceView.vue console/frontend/src/components/voice/SessionLogPanel.vue console/frontend/src/components/voice/SessionLogPanel.spec.ts console/frontend/src/styles/voice-prototype.spec.ts`，消息 `feat(console-web): widen session panel and reverse record order`。
