# Console 服务注册页分页 + 类别扩展 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 给 `/console/services` 列表加本地分页，并把类别筛选 chip 从 6 个扩到 9 个（新增语音类型/决策类型/视觉理解，按 `KIND_GROUPS` 映射现有 service kind）。

**Architecture:** 全部改动在 console 前端。映射与分页都是纯函数放 `services.viewmodel.ts`，`ServicesView.vue` 只做接线与本地状态，分页用 prototype.less 新增的 `.pager` 样式（照原型 `console-refactor-demo.html:347`）。后端零改动。

**Tech Stack:** Vue 3 + TypeScript + Vitest + vue-i18n + Less。

**Spec:** `docs/superpowers/specs/2026-11-30-console-services-pagination-categories-design.md`

## Global Constraints

- 后端零改动：`GET /services` 仍全量返回，42 条本地切片。
- 不新增 service kind 枚举；注册表单 kind 下拉保持原 5 项不变。
- 表格「类型」列继续显示服务具体 kind，不显示筛选类别。
- 类别是筛选视角、不互斥：`llm` 同时属于 `llm` 与 `decision` chip，各自计数。
- `KIND_GROUPS` 是筛选与计数的唯一口径，`filterByKind` 与 `countOf` 必须共用。
- i18n en/zh 的 key 集合必须逐字相同（`i18n.spec.ts:19-28`）。
- 继续遵守上一轮约束：写操作按钮仅 `console:service:write` 可见；跨页链接用 `<router-link>`。
- `prototype.less` 已有并发未提交改动，只做增量补丁，不整文件覆盖。

## Review Focus

1. **切类别后页码不重置**：从 42 条第 4 页切到只有 3 条的「语音类型」，会停在空白第 4 页。Task 3 的 `watch(selectedKind)` 重置 + `watch(totalPages)` 收敛测试钉住。
2. **筛选与计数口径漂移**：chip 计数用旧精确匹配、筛选用新分组，显示 `(5)` 却筛出 12 条。Task 1 的 `filterByKind` + `countByKind` 共用 `KIND_GROUPS` 测试钉住。
3. **视觉理解筛不到东西时崩溃**：`KIND_GROUPS.vision` 当前无匹配服务，表格必须走 colspan=10 空态而非报错。Task 1 的空结果测试 + Task 3 空态测试钉住。
4. **未知 kind 泄漏 i18n key**：`kindLabel('stt')` 不能显示 `services.kind.stt`。Task 3 沿用已有 `knownKinds` 回退测试（现有 5 passed 之一）。
5. **每页条数切换后越界**：从 50 条/页切到 10 条/页，页码 5 必须收敛到 totalPages。Task 3 的 `watch(totalPages)` 测试钉住。

---

### Task 1: 类别映射与分页纯函数

**Files:**
- Modify: `console/frontend/src/views/services.viewmodel.ts:76-78`
- Test: `console/frontend/src/views/services.viewmodel.spec.ts`

**Interfaces:**
- Produces（供 Task 3 使用）：
  - `export const KIND_GROUPS: Record<string, string[]>`，键为 9 个筛选类别（含 `all`），值为 service kind 数组；`all` 为 `[]` 表示放行全部。
  - `export function filterByKind(rows: ServiceRow[], kind: string): ServiceRow[]`（改分组匹配）
  - `export function countByKind(rows: ServiceRow[], kind: string): number`
  - `export function pageSlice<T>(rows: T[], page: number, pageSize: number): T[]`
  - `export function pageRange(page: number, pageSize: number, total: number): { from: number; to: number; totalPages: number }`

- [ ] **Step 1: 写失败测试**

在 `services.viewmodel.spec.ts` 的 import 里加 `countByKind, filterByKind, pageRange, pageSlice`，并追加：

```typescript
describe('services categories and paging', () => {
  const rows = [
    { serviceId: 's1', kind: 'stt', machineId: 'n1' },
    { serviceId: 's2', kind: 'tts', machineId: 'n1' },
    { serviceId: 's3', kind: 'llm', machineId: 'n1' },
    { serviceId: 's4', kind: 'endpoint', machineId: 'n2' },
    { serviceId: 's5', kind: 'pipeline', machineId: 'n2' }
  ] as ServiceRow[]

  it('groups speech, decision and vision kinds', () => {
    expect(filterByKind(rows, 'speech').map((r) => r.serviceId)).toEqual(['s1', 's2'])
    expect(filterByKind(rows, 'decision').map((r) => r.serviceId)).toEqual(['s3', 's4'])
    expect(filterByKind(rows, 'vision')).toEqual([])
    expect(filterByKind(rows, 'llm').map((r) => r.serviceId)).toEqual(['s3'])
    expect(filterByKind(rows, 'all')).toHaveLength(5)
  })

  it('counts by the same grouping as the filter', () => {
    expect(countByKind(rows, 'speech')).toBe(2)
    expect(countByKind(rows, 'decision')).toBe(2)
    expect(countByKind(rows, 'vision')).toBe(0)
    expect(countByKind(rows, 'all')).toBe(5)
  })

  it('slices pages and clamps the range', () => {
    expect(pageSlice(rows, 2, 2).map((r) => r.serviceId)).toEqual(['s3', 's4'])
    expect(pageSlice(rows, 3, 2).map((r) => r.serviceId)).toEqual(['s5'])
    expect(pageRange(2, 2, 5)).toEqual({ from: 3, to: 4, totalPages: 3 })
    expect(pageRange(1, 10, 0)).toEqual({ from: 0, to: 0, totalPages: 1 })
  })
})
```

- [ ] **Step 2: 运行确认失败**

Run: `cd console/frontend && npx vitest run src/views/services.viewmodel.spec.ts`
Expected: FAIL（导出不存在）

- [ ] **Step 3: 实现纯函数**

在 `services.viewmodel.ts` 定义 `KIND_GROUPS`（映射见 spec 表格；`all: []`）并替换 `filterByKind` 为：
`kind === 'all' ? rows : rows.filter(row => (KIND_GROUPS[kind] ?? [kind]).includes(row.kind))`。
`countByKind` 复用 `filterByKind(rows, kind).length`。
`pageSlice` 用 `(page-1)*pageSize` 起点切片；`pageRange` 的 `totalPages = Math.max(1, Math.ceil(total/pageSize))`，
空数据时 `from=0,to=0`。

- [ ] **Step 4: 运行确认通过 + 类型检查**

Run: `npx vitest run src/views/services.viewmodel.spec.ts && npx vue-tsc --noEmit`
Expected: 8 passed；本次文件无 TS 错误

- [ ] **Step 5: Commit**

```bash
git add console/frontend/src/views/services.viewmodel.ts console/frontend/src/views/services.viewmodel.spec.ts
git commit -m "feat(console): add services category groups and paging helpers"
```

---

### Task 2: i18n 新增类别与分页文案

**Files:**
- Modify: `console/frontend/src/i18n/locales/zh-CN/services.ts:22-25`
- Modify: `console/frontend/src/i18n/locales/en-US/services.ts:22-25`
- Test: `console/frontend/src/i18n/i18n.spec.ts:49-64`（追加断言）

**Interfaces:**
- Produces: `services.kind.speech/decision/vision`、`services.pager.range/size/prev/next`，供 Task 3 使用。

- [ ] **Step 1: 写失败测试**

在 `i18n.spec.ts` 追加：

```typescript
for (const key of [
  'services.kind.speech', 'services.kind.decision', 'services.kind.vision',
  'services.pager.range', 'services.pager.size', 'services.pager.prev', 'services.pager.next'
]) {
  expect(zh).toHaveProperty(key)
  expect(en).toHaveProperty(key)
}
```

- [ ] **Step 2: 运行确认失败**

Run: `npx vitest run src/i18n/i18n.spec.ts`
Expected: FAIL

- [ ] **Step 3: 加双语 key**

两侧 `kind` 对象加 `speech:'语音类型'/'Speech'`、`decision:'决策类型'/'Decision'`、
`vision:'视觉理解'/'Vision'`；新增 `pager` 对象：
`range:'{from}-{to} / {total}'`（照 `models.pager.range` 的占位符风格）、
`size:'每页'`、`prev:'上一页'`、`next:'下一页'`（vue-i18n 占位符用单花括号 `{from}/{to}/{total}`）。

- [ ] **Step 4: 运行确认通过**

Run: `npx vitest run src/i18n/i18n.spec.ts`
Expected: 5 passed（含 parity）

- [ ] **Step 5: Commit**

```bash
git add console/frontend/src/i18n/locales/zh-CN/services.ts console/frontend/src/i18n/locales/en-US/services.ts console/frontend/src/i18n/i18n.spec.ts
git commit -m "feat(console): add services category and pager i18n"
```

---

### Task 3: 页面接线（9 chip + 分页栏）

**Files:**
- Modify: `console/frontend/src/views/ServicesView.vue:27-56,155-162,164-218`
- Modify: `console/frontend/src/styles/prototype.less`（`.mono` 块后增量加 `.pager`）
- Test: `console/frontend/src/views/ServicesView.spec.ts`

**Interfaces:**
- Consumes: Task 1 的 `KIND_GROUPS/countByKind/pageSlice/pageRange`、Task 2 的 `services.kind.*` 与 `services.pager.*`。

- [ ] **Step 1: 写失败测试**

在 `ServicesView.spec.ts` 追加：

```typescript
it('renders nine category chips including the three new groups', () => {
  const root = mount()
  expect(root.querySelectorAll('.chip').length).toBe(9)
  const labels = [...root.querySelectorAll('.chip')].map((el) => el.textContent ?? '')
  expect(labels.some((s) => s.includes('语音类型'))).toBe(true)
  expect(labels.some((s) => s.includes('决策类型'))).toBe(true)
  expect(labels.some((s) => s.includes('视觉理解'))).toBe(true)
})

it('renders a pager with prev/next and clamps the page', async () => {
  stubs.services.rows = Array.from({ length: 25 }, (_, i) => ({
    serviceId: `svc-${i}`, machineId: 'node-a01', kind: 'llm', port: 8000 + i,
    engine: '', endpoint: '', state: 'registered', regInfo: {}, modelCardId: null
  }))
  const root = mount()
  expect(root.querySelector('.pager')).toBeTruthy()
  const range = root.querySelector('.pager .muted')?.textContent ?? ''
  expect(range).toContain('10')
  expect(range).toContain('25')
  const prev = root.querySelector('[data-act="page-prev"]') as HTMLButtonElement
  const next = root.querySelector('[data-act="page-next"]') as HTMLButtonElement
  expect(prev.disabled).toBe(true)
  next.click()
  await nextTick()
  expect(prev.disabled).toBe(false)
  stubs.services.rows = []
})
```

- [ ] **Step 2: 运行确认失败**

Run: `npx vitest run src/views/ServicesView.spec.ts`
Expected: FAIL（chip 仍是 6、无 `.pager`）

- [ ] **Step 3: 接线页面**

`ServicesView.vue`：
- `kinds` 改为 `Object.keys(KIND_GROUPS)`；`knownKinds` 仍取 `kinds.slice(1)`。
- 新增 `page = ref(1)`、`pageSize = ref(10)`；`filtered = filterByKind(store.rows, selectedKind.value)`；
  `paged = computed(() => pageSlice(filtered.value, page.value, pageSize.value))`；
  `range = computed(() => pageRange(page.value, pageSize.value, filtered.value.length))`。
- `watch(selectedKind, () => { page.value = 1 })`；`watch(() => range.value.totalPages, (v) => { if (page.value > v) page.value = v })`。
- `countOf(kind)` 改为 `countByKind(store.rows, kind)`。
- 表格 `v-for` 改渲染 `paged`；空态判断仍用 `!filtered.length`。
- 表格后、`p.note` 前插入：
  `<div class="pager"><span class="muted">{{ t('services.pager.range', range) }}</span>
   <span class="spacer"></span><label class="muted" for="svc-page-size">{{ t('services.pager.size') }}</label>
   <select id="svc-page-size" v-model.number="pageSize" class="fin" style="width:auto">
   <option :value="10">10</option><option :value="20">20</option><option :value="50">50</option></select>
   <button class="btn sm" data-act="page-prev" :disabled="page <= 1" @click="page--">{{ t('services.pager.prev') }}</button>
   <span class="muted mono">{{ page }} / {{ range.totalPages }}</span>
   <button class="btn sm" data-act="page-next" :disabled="page >= range.totalPages" @click="page++">{{ t('services.pager.next') }}</button></div>`
- `prototype.less` 在 `.mono` 块后加：
  `.pager { display: flex; align-items: center; justify-content: flex-end; gap: 10px; margin-top: 12px; font-size: 12.5px; color: var(--s2s-color-muted); }`

- [ ] **Step 4: 运行确认通过 + 类型检查**

Run: `npx vitest run src/views/ServicesView.spec.ts src/i18n/i18n.spec.ts && npx vue-tsc --noEmit`
Expected: 7 passed；本次文件无 TS 错误

- [ ] **Step 5: Commit**

```bash
git add console/frontend/src/views/ServicesView.vue console/frontend/src/views/ServicesView.spec.ts console/frontend/src/styles/prototype.less
git commit -m "feat(console): add services paging and category chips"
```

---

### Task 4: 浏览器验收

**Files:** 无代码改动（仅截图与测试报告）

- [ ] **Step 1: 相关测试全绿**

Run: `npx vitest run src/views/services.viewmodel.spec.ts src/views/ServicesView.spec.ts src/i18n/i18n.spec.ts`
Expected: 0 failures

- [ ] **Step 2: 浏览器验收**

登录 admin → `/console/services`：
- 默认每页 10 条，分页栏显示 `1-10 / 42`；点下一页显示 `11-20 / 42`，上一页可用。
- 每页条数切到 50，回到第 1 页且显示 `1-42 / 42`。
- 点「语音类型」，页码回 1，列出 stt/tts/vad/ser/voiceprint 服务；点「决策类型」列出 llm/endpoint；点「视觉理解」显示 0 条与空态。
- 表格类型列仍显示 `stt`/`llm` 原文，没有 `services.kind.stt` 泄漏。

- [ ] **Step 3: 最终提交（如有验收修复）**

```bash
git add -A && git commit -m "fix(console): services paging acceptance fixes"
```

只在发现并修复偏差时执行。
