# DeployParamsModal 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新建 DeployParamsModal 组件，取代 DeployParamsTab 成为唯一的参数编辑入口，支持类型感知编辑控件（input/input-number/select）、左侧 stage 导航树、顶部 category 筛选器、底部三类生效按钮。

**Architecture:** Modal 容器（1200×720），左侧固定 180px stage 导航树（9 个 stage 固定顺序 + 修改计数 badge），右侧参数编辑面板（按 stage × 筛选器过滤 rows），顶部筛选 radio-group + 搜索框，底部三个 apply 按钮 + 导出/重置辅助按钮。参数控件根据 `ParamRow.type` + `row.choices` 选择 renderControl。Patch 写入复用现有 `categoryOf` → `_setPatch` 路由逻辑。apply 函数定义留在 DeployView.vue，Modal 通过 props 引用调用。

**Tech Stack:** Vue 3 `<script setup>` + TypeScript + Ant Design Vue (`a-modal` / `a-input` / `a-input-number` / `a-select` / `a-radio-group` / `a-button` / `a-tooltip` / `a-badge`) + vue-i18n

---

## 文件结构

| 文件 | 责任 |
|---|---|
| `src/components/deploy/DeployParamsModal.vue` | **新建** Modal 容器 + stage 树 + 筛选器 + 参数列表 + 底部按钮 + ParamValueEditor 内联实现 |
| `src/views/DeployView.vue` | **修改** 引入并打开 DeployParamsModal、传入 rows / patches / apply 函数引用、替换 DeployParamsTab tab-pane、移除已废弃的 DeployParamsTab 使用 |
| `src/i18n/locales/zh-CN/deploy.ts` | **修改** 补 deploy.modal.* 键 |
| `src/i18n/locales/en-US/deploy.ts` | **修改** 补 deploy.modal.* 键 |
| `src/components/deploy/DeployParamsTab.vue` | **删除** 完成迁移后移除 |

---

## Task 1: 补全 i18n 键

**Files:**
- Modify: `src/i18n/locales/zh-CN/deploy.ts`
- Modify: `src/i18n/locales/en-US/deploy.ts`

- [ ] **Step 1: 在 zh-CN/deploy.ts 的 deploy 对象末尾追加 modal 命名空间**

在 `deploy.params` 同级位置追加（位置：文件末尾 deploy 对象闭合 `}` 前）：

```ts
modal: {
  title: '参数设置',
  modifiedCount: '已修改 {hot}/{model}/{ops}',
  filter: {
    all: '全部',
    modified: '仅已修改',
    hot: '热更新',
    model: '模型重载',
    ops: '重启更新',
  },
  search: '搜索参数 key',
  exportPatch: '导出 patch',
  resetModified: '重置已修改',
  resetConfirm: '确认清空当前筛选的所有草稿修改？',
  empty: '当前筛选条件下没有参数。',
  emptyStage: '该阶段暂无参数。',
  noModifyEmpty: '当前没有任何参数被修改，可直接编辑上方控件。',
  booleanOpt: { true: 'true', false: 'false' },
  applied: '已下发到机器',
  applyFailed: '下发失败',
  loading: '下发中…',
},
```

- [ ] **Step 2: 在 en-US/deploy.ts 对应位置追加**

```ts
modal: {
  title: 'Parameter settings',
  modifiedCount: 'Modified {hot}/{model}/{ops}',
  filter: {
    all: 'All',
    modified: 'Only modified',
    hot: 'Hot update',
    model: 'Model reload',
    ops: 'Restart',
  },
  search: 'Search parameter key',
  exportPatch: 'Export patch',
  resetModified: 'Reset modified',
  resetConfirm: 'Clear all draft modifications matching current filter?',
  empty: 'No parameters match current filter.',
  emptyStage: 'This stage has no parameters.',
  noModifyEmpty: 'No parameters have been modified yet. Edit controls above.',
  booleanOpt: { true: 'true', false: 'false' },
  applied: 'Dispatched to machine',
  applyFailed: 'Dispatch failed',
  loading: 'Dispatching…',
},
```

- [ ] **Step 3: Run type check to confirm no typos**

```bash
npx vue-tsc --noEmit
```
Expected: PASS（此处只改了 TS 对象字面量）

---

## Task 2: 创建 DeployParamsModal.vue（核心组件）

**Files:**
- Create: `src/components/deploy/DeployParamsModal.vue`

- [ ] **Step 1: 写入组件完整实现**

组件完整代码（单文件 ~400 行，包含 template + script setup + scoped style + 非 scoped tooltip style）：

```vue
<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { DASH } from '@/utils/format'
import { useI18n } from 'vue-i18n'
import { categoryOf, type ParamRow } from '@/views/deploy.viewmodel'

/** 九个 stage 固定顺序（与 Pipeline 流程图一致） */
const STAGE_ORDER = [
  'env', 'runtime', 'deploy',
  'vad', 'stt', 'llm', 'tts',
  'server', 'client',
]

type FilterKind = 'all' | 'modified' | 'hot' | 'model' | 'ops'

interface BooleanOption { value: 'true' | 'false'; label: string }

const BOOLEAN_OPTIONS: BooleanOption[] = [
  { value: 'true', label: 'true' },
  { value: 'false', label: 'false' },
]

const props = defineProps<{
  open: boolean
  machineId: string
  profile?: string
  rows: ParamRow[]
  hotPatch: Record<string, string>
  modelPatch: Record<string, string>
  opsPatch: Record<string, string>
  defaultStage?: string
  applyHot: () => Promise<void>
  applyModel: () => Promise<void>
  applyOps: () => Promise<void>
  hotLoading: boolean
  modelLoading: boolean
  opsLoading: boolean
  hotError?: string
  modelError?: string
  opsError?: string
  hotNotice?: string
  modelNotice?: string
  opsNotice?: string
}>()

const emit = defineEmits<{
  (e: 'update:open', v: boolean): void
  (e: 'setValue', key: string, value: string): void
  (e: 'resetParam', key: string): void
}>()

const { t } = useI18n()

// —— 本地 state ——
const selectedStage = ref<string>('vad')
const filter = ref<FilterKind>('all')
const searchQuery = ref('')

// Modal 打开时若有 defaultStage，切换到它
watch(
  () => props.open,
  (v) => {
    if (v) {
      selectedStage.value = props.defaultStage ?? selectedStage.value
      filter.value = 'all'
      searchQuery.value = ''
    }
  }
)

// —— computed 派生 ——

/** 合并 patch（草稿优先读取） */
const allPatch = computed<Record<string, string>>(() => ({
  ...props.hotPatch,
  ...props.modelPatch,
  ...props.opsPatch,
}))

/** 各 stage 修改计数（badge 用） */
function modifiedCountOf(stage: string): number {
  return STAGE_ORDER
    .filter((s) => s === stage)
    .reduce((acc) => {
      const count = props.rows.filter(
        (r) => r.stage === stage && allPatch.value[r.key] !== undefined
      ).length
      return acc + count
    }, 0)
}

/** 某 row 当前展示值：草稿 → actual → expected → default → '' */
function displayValue(row: ParamRow): string {
  const d = allPatch.value[row.key]
  if (d !== undefined && d !== '') return d
  if (row.actual !== null && row.actual !== undefined) return row.actual
  if (row.expected !== null && row.expected !== undefined) return row.expected
  if (row.default !== undefined && row.default !== null) return String(row.default)
  return ''
}

/** 筛选 + stage + 搜索 过滤后的 rows */
const filteredRows = computed<ParamRow[]>(() => {
  let r = props.rows.filter((x) => x.stage === selectedStage.value)
  // category 筛选
  if (filter.value === 'modified') {
    r = r.filter((x) => allPatch.value[x.key] !== undefined)
  } else if (filter.value === 'hot' || filter.value === 'model' || filter.value === 'ops') {
    r = r.filter((x) => categoryOf(x) === filter.value)
  }
  // 搜索（按 key 子串匹配，忽略大小写）
  const q = searchQuery.value.trim().toLowerCase()
  if (q) {
    r = r.filter((x) => x.key.toLowerCase().includes(q))
  }
  return r
})

/** 某 stage 是否有任何 rows（用于 stage 树灰色化） */
function stageHasRows(stage: string): boolean {
  return props.rows.some((r) => r.stage === stage)
}

/** 某 stage 当前是否有参数在筛选内（用于 stage 树是否可点击） */
function stageVisible(stage: string): boolean {
  if (!stageHasRows(stage)) return false
  if (filter.value === 'modified') return modifiedCountOf(stage) > 0
  if (filter.value === 'hot' || filter.value === 'model' || filter.value === 'ops') {
    return props.rows.some((r) => r.stage === stage && categoryOf(r) === filter.value)
  }
  return true
}

// —— 值写入 ——

/** 向父组件请求写值（由父组件 categoryOf 路由到对应 patch） */
function commitValue(key: string, value: string): void {
  emit('setValue', key, value)
}

// —— 控件选择器 ——

type ControlKind = 'select-choices' | 'select-boolean' | 'input-number' | 'input'

function controlKindOf(row: ParamRow): ControlKind {
  if (row.choices && row.choices.length > 0) return 'select-choices'
  if ((row.type ?? '').toLowerCase() === 'boolean') return 'select-boolean'
  if (['integer', 'int', 'number', 'float'].includes((row.type ?? '').toLowerCase())) return 'input-number'
  return 'input'
}

function inputStepOf(row: ParamRow): number | undefined {
  const t = (row.type ?? '').toLowerCase()
  if (t === 'integer' || t === 'int') return 1
  return undefined
}

function inputPrecisionOf(row: ParamRow): number | undefined {
  const t = (row.type ?? '').toLowerCase()
  if (t === 'float' || t === 'number') return 4
  return undefined
}

// —— 校验 ——

function validateNumber(row: ParamRow, rawValue: string): string | null {
  if (rawValue === '') return null
  const n = Number(rawValue)
  if (!Number.isFinite(n)) return t('deploy.modal.invalidNumber')
  if ((row.type ?? '').toLowerCase() === 'integer' || (row.type ?? '').toLowerCase() === 'int') {
    if (!Number.isInteger(n)) return t('deploy.modal.invalidInteger')
  }
  return null
}

// —— 辅助 ——

function stageLabel(stage: string): string {
  // 复用 STAGE_MEANINGS 的短名（直接用英文 stage code 展示，或导入 catalogMeanings）
  return stage.toUpperCase()
}

function close(): void { emit('update:open', false) }
</script>
```

然后是 template 部分（继续追加到同一文件的 `<template>` 标签内）：

```html
<template>
  <a-modal
    :open="open"
    :title="t('deploy.modal.title') + ' — ' + machineId"
    width="1200px"
    :footer="null"
    @cancel="close"
    :mask-closable="false"
    destroy-on-close
  >
    <div class="dpm-header">
      <div class="dpm-counts">
        <span class="dpm-count hot">{{ hotPatchCount }}</span>
        <span class="dpm-count model">{{ modelPatchCount }}</span>
        <span class="dpm-count ops">{{ opsPatchCount }}</span>
        <span v-if="totalModified" class="dpm-count total">{{ totalModified }} / {{ rows.length }}</span>
      </div>
      <div class="dpm-filters">
        <a-radio-group v-model:value="filter" size="small">
          <a-radio-button value="all">{{ t('deploy.modal.filter.all') }}</a-radio-button>
          <a-radio-button value="modified">{{ t('deploy.modal.filter.modified') }}</a-radio-button>
          <a-radio-button value="hot">{{ t('deploy.modal.filter.hot') }}</a-radio-button>
          <a-radio-button value="model">{{ t('deploy.modal.filter.model') }}</a-radio-button>
          <a-radio-button value="ops">{{ t('deploy.modal.filter.ops') }}</a-radio-button>
        </a-radio-group>
        <a-input-search
          v-model:value="searchQuery"
          :placeholder="t('deploy.modal.search')"
          size="small"
          style="width: 220px"
          allow-clear
        />
      </div>
    </div>

    <div class="dpm-body">
      <!-- 左侧 stage 树 -->
      <aside class="dpm-tree">
        <div
          v-for="s in STAGE_ORDER"
          :key="s"
          class="dpm-tree-item"
          :class="{
            selected: selectedStage === s,
            dim: !stageVisible(s),
            hasrows: stageHasRows(s),
          }"
          @click="stageVisible(s) && (selectedStage = s)"
        >
          <span class="dpm-tree-label">{{ stageLabel(s) }}</span>
          <span v-if="stageHasRows(s)" class="dpm-tree-count">{{ modifiedCountOf(s) }}</span>
          <span v-else class="dpm-tree-count dim">—</span>
        </div>
      </aside>

      <!-- 右侧参数列表 -->
      <section class="dpm-params">
        <div v-if="filteredRows.length === 0" class="dpm-empty">
          {{ searchQuery ? t('deploy.modal.empty') : t('deploy.modal.emptyStage') }}
        </div>
        <div v-else class="dpm-rows">
          <div v-for="row in filteredRows" :key="row.key" class="dpm-row" :class="{ modified: allPatch[row.key] !== undefined }">
            <div class="dpm-row-head">
              <code class="dpm-row-key">{{ row.key }}</code>
              <span class="dpm-row-tone" :class="categoryOf(row)">{{ categoryOf(row) }}</span>
              <span v-if="row.type" class="dpm-row-type">{{ row.type }}</span>
            </div>
            <div class="dpm-row-edit">
              <!-- a) select (choices) -->
              <a-select
                v-if="controlKindOf(row) === 'select-choices'"
                :value="displayValue(row)"
                :options="(row.choices ?? []).map((v) => ({ value: v, label: v }))"
                size="small"
                style="width: 220px"
                @update:value="(v: string) => commitValue(row.key, v)"
              />
              <!-- b) select (boolean) -->
              <a-select
                v-else-if="controlKindOf(row) === 'select-boolean'"
                :value="displayValue(row)"
                :options="BOOLEAN_OPTIONS"
                size="small"
                style="width: 120px"
                @update:value="(v: string) => commitValue(row.key, v)"
              />
              <!-- c) input-number (integer/float) -->
              <a-input-number
                v-else-if="controlKindOf(row) === 'input-number'"
                :value="displayValue(row) ? Number(displayValue(row)) : null"
                :step="inputStepOf(row) ?? 1"
                :precision="inputPrecisionOf(row)"
                size="small"
                style="width: 180px"
                @change="(v: number | null) => commitValue(row.key, v == null ? '' : String(v))"
              />
              <!-- d) default input -->
              <a-input
                v-else
                :value="displayValue(row)"
                size="small"
                style="width: 220px"
                @change="(e) => commitValue(row.key, (e.target as HTMLInputElement).value)"
              />
              <a-button size="small" type="link" v-if="allPatch[row.key] !== undefined" @click="emit('resetParam', row.key)">
                ↺
              </a-button>
              <span v-if="allPatch[row.key] !== undefined" class="dpm-row-from">
                was {{ row.actual ?? row.expected ?? DASH }}
              </span>
            </div>
          </div>
        </div>
      </section>
    </div>

    <!-- 底部按钮 -->
    <div class="dpm-footer">
      <div class="dpm-footer-left">
        <a-button size="small" @click="exportPatch">{{ t('deploy.modal.exportPatch') }}</a-button>
        <a-popconfirm :title="t('deploy.modal.resetConfirm')" @confirm="resetFiltered">
          <a-button size="small" :disabled="!resetCandidates.length">{{ t('deploy.modal.resetModified') }}</a-button>
        </a-popconfirm>
      </div>
      <div class="dpm-footer-right">
        <a-button
          size="small"
          :type="hotPatchCount ? 'primary' : 'default'"
          :disabled="!hotPatchCount || hotLoading"
          :loading="hotLoading"
          @click="applyHot"
        >{{ t('deploy.params.hotApply') }} ({{ hotPatchCount }})</a-button>
        <a-button
          size="small"
          :type="modelPatchCount ? 'primary' : 'default'"
          :disabled="!modelPatchCount || modelLoading"
          :loading="modelLoading"
          @click="applyModel"
        >{{ t('deploy.params.modelApply') }} ({{ modelPatchCount }})</a-button>
        <a-button
          size="small"
          :type="opsPatchCount ? 'primary' : 'default'"
          :disabled="!opsPatchCount || opsLoading"
          :loading="opsLoading"
          @click="applyOps"
        >{{ t('deploy.params.opsApply') }} ({{ opsPatchCount }})</a-button>
      </div>
    </div>
  </a-modal>
</template>
```

script 里还需要补几个 computed + 方法：

```ts
// 补到 script setup 里
const hotPatchCount = computed(() => Object.keys(props.hotPatch).length)
const modelPatchCount = computed(() => Object.keys(props.modelPatch).length)
const opsPatchCount = computed(() => Object.keys(props.opsPatch).length)
const totalModified = computed(() => hotPatchCount.value + modelPatchCount.value + opsPatchCount.value)

/** 当前筛选下可 reset 的 keys */
const resetCandidates = computed<string[]>(() => filteredRows.value
  .map((r) => r.key)
  .filter((k) => allPatch.value[k] !== undefined))

function resetFiltered(): void {
  for (const k of resetCandidates.value) {
    emit('resetParam', k)
  }
}

function exportPatch(): void {
  const blob = new Blob([JSON.stringify(allPatch.value, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `params-patch-${props.machineId}-${Date.now()}.json`
  a.click()
  URL.revokeObjectURL(url)
}
```

- [ ] **Step 2: 写 scoped 样式块**

追加到同文件末尾 `<style scoped lang="less">`：

```less
.dpm-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  padding: 8px 12px;
  background: rgba(15, 23, 42, 0.5);
  border-radius: 6px;
  border: 1px solid rgba(148, 163, 184, 0.15);
}
.dpm-counts { display: flex; gap: 10px; align-items: center; }
.dpm-count {
  font-size: 11px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 10px;
  letter-spacing: 0.3px;
}
.dpm-count.hot { background: rgba(34, 197, 94, 0.18); color: #4ade80; }
.dpm-count.model { background: rgba(59, 130, 246, 0.18); color: #60a5fa; }
.dpm-count.ops { background: rgba(251, 146, 60, 0.18); color: #fb923c; }
.dpm-count.total { background: rgba(148, 163, 184, 0.18); color: #94a3b8; }
.dpm-filters { display: flex; gap: 10px; align-items: center; }

.dpm-body {
  display: flex;
  gap: 12px;
  height: 480px;
}
.dpm-tree {
  width: 160px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
  background: rgba(15, 23, 42, 0.4);
  border-radius: 6px;
  padding: 8px 6px;
  border: 1px solid rgba(148, 163, 184, 0.1);
}
.dpm-tree-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 6px 10px;
  border-radius: 4px;
  cursor: pointer;
  font-size: 12px;
  color: #e2e8f0;
  transition: background 0.15s;
}
.dpm-tree-item:hover { background: rgba(59, 130, 246, 0.15); }
.dpm-tree-item.selected {
  background: rgba(59, 130, 246, 0.3);
  border: 1px solid rgba(59, 130, 246, 0.5);
}
.dpm-tree-item.dim {
  opacity: 0.35;
  cursor: not-allowed;
}
.dpm-tree-item.dim.selected { opacity: 0.35; }
.dpm-tree-count {
  font-size: 10px;
  background: rgba(0, 0, 0, 0.3);
  padding: 0 5px;
  border-radius: 6px;
  min-width: 18px;
  text-align: center;
}
.dpm-tree-count.dim { background: transparent; }

.dpm-params {
  flex: 1;
  overflow-y: auto;
  border-radius: 6px;
  background: rgba(15, 23, 42, 0.3);
  border: 1px solid rgba(148, 163, 184, 0.1);
  padding: 4px 8px;
}
.dpm-empty {
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #64748b;
  font-size: 13px;
}
.dpm-row {
  padding: 8px 10px;
  border-bottom: 1px dashed rgba(148, 163, 184, 0.1);
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.dpm-row:last-child { border-bottom: none; }
.dpm-row.modified { background: rgba(251, 191, 36, 0.06); }
.dpm-row-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.dpm-row-key {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
  color: #e2e8f0;
}
.dpm-row-tone {
  font-size: 10px;
  font-weight: 700;
  padding: 1px 5px;
  border-radius: 3px;
  letter-spacing: 0.3px;
}
.dpm-row-tone.hot { background: rgba(34, 197, 94, 0.15); color: #4ade80; }
.dpm-row-tone.model { background: rgba(59, 130, 246, 0.15); color: #60a5fa; }
.dpm-row-tone.ops { background: rgba(251, 146, 60, 0.15); color: #fb923c; }
.dpm-row-type {
  font-size: 10px;
  color: #64748b;
}
.dpm-row-edit {
  display: flex;
  align-items: center;
  gap: 6px;
}
.dpm-row-from {
  font-size: 10px;
  color: #94a3b8;
  font-style: italic;
}

.dpm-footer {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid rgba(148, 163, 184, 0.15);
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.dpm-footer-left { display: flex; gap: 8px; }
.dpm-footer-right { display: flex; gap: 8px; }
```

- [ ] **Step 3: 验证组件可以独立编译**

```bash
npx vue-tsc --noEmit
```
Expected: PASS（此时 Modal 已创建但未被引用，不会影响其他组件）

---

## Task 3: 在 DeployView.vue 中集成 DeployParamsModal

**Files:**
- Modify: `src/views/DeployView.vue`

- [ ] **Step 1: 添加 import + 组件声明**

在 imports 区域追加：

```ts
import DeployParamsModal from '@/components/deploy/DeployParamsModal.vue'
```

在 `<script setup>` 的顶层追加 ref：

```ts
// Modal 控制
const paramsModalOpen = ref(false)
const paramsModalStage = ref<string | undefined>(undefined)
function openParamsModal(stage?: string): void {
  paramsModalStage.value = stage
  paramsModalOpen.value = true
}
```

- [ ] **Step 2: Modal 打开入口接到 DeployPipelineTab 的 gotoParams**

找到 DeployPipelineTab 的使用处（模板内 `<DeployPipelineTab ...>`），在现有 props 后追加：

```html
<DeployPipelineTab
  ...existing-props...
  @gotoParams="(_instId, _profile) => openParamsModal()"
  @openParams="(stage) => openParamsModal(stage)"
/>
```

并确保 DeployPipelineTab 新增 emit `openParams`（如果还没有的话）— 但这是后续 Task 4 的事，先接入入口函数。

- [ ] **Step 3: 在 DeployView 模板里挂载 DeployParamsModal**

找一个合适位置（DeployPipelineTab 下方 / 或文件末尾的 close-to-body 位置）追加：

```html
<DeployParamsModal
  v-if="paramsModalOpen"
  v-model:open="paramsModalOpen"
  :machine-id="selectedMachine"
  :profile="profile"
  :rows="rows"
  :hot-patch="hotPatch"
  :model-patch="modelPatch"
  :ops-patch="opsPatch"
  :default-stage="paramsModalStage"
  :apply-hot="applyHotParams"
  :apply-model="applyModelParams"
  :apply-ops="applyOpsParams"
  :hot-loading="hotLoading"
  :model-loading="modelLoading"
  :ops-loading="opsLoading"
  :hot-error="hotError"
  :model-error="modelError"
  :ops-error="opsError"
  :hot-notice="hotNotice"
  :model-notice="modelNotice"
  :ops-notice="opsNotice"
  @setValue="onParamInput"
  @resetParam="resetParam"
/>
```

注意 `onParamInput` 和 `resetParam` **已经存在**，直接引用即可（Task 1 里已确认签名）。

- [ ] **Step 4: 保留 DeployParamsTab 暂时并存（先不删），运行 tsc 验证**

```bash
npx vue-tsc --noEmit
```
Expected: PASS

---

## Task 4: 连接 DeployPipelineTab 入口按钮

**Files:**
- Modify: `src/components/deploy/DeployPipelineTab.vue`
- Modify: `src/views/DeployView.vue` (template)

- [ ] **Step 1: DeployPipelineTab 模板三处 row 的每个 button 追加 params 设置按钮**

在三处 `pipeline-node-wrapper` 内，已有 `<button class="pipeline-node ... @click="selectedStage = stage">` 后追加：

```html
<a-button
  type="link"
  size="small"
  class="pipeline-node-goto"
  @click.stop="emit('openParams', stage)"
>
  ⚙ {{ t('deploy.modal.title') }}
</a-button>
```

同时在 emit 定义里追加（如果还没）：

```ts
(e: 'openParams', stage: string): void
```

- [ ] **Step 2: 运行 tsc + vite build 验证**

```bash
npx vue-tsc --noEmit && npx vite build
```
Expected: PASS + build 成功

---

## Task 5: 删除 DeployParamsTab.vue

**Files:**
- Modify: `src/views/DeployView.vue`（移除 tab-pane）
- Delete: `src/components/deploy/DeployParamsTab.vue`

- [ ] **Step 1: 从 DeployView.vue 模板里移除 DeployParamsTab 的 tab-pane 整块**

定位 DeployParamsTab 在 `params` tab 下的整块使用代码（包括 param-subtab-bar 及 engine/console 子 tab），整块删除。保留其他 tab（pipeline / services / models）不变。

- [ ] **Step 2: 移除 DeployParamsTab 的 import 语句**

从 imports 区域删掉 `import DeployParamsTab from ...` 这一行。

- [ ] **Step 3: 运行 tsc + vite build 验证**

```bash
npx vue-tsc --noEmit && npx vite build
```
Expected: PASS + build 成功

- [ ] **Step 4: 删除文件**

```bash
rm src/components/deploy/DeployParamsTab.vue
```

（在 PowerShell 里用 `Remove-Item -LiteralPath src\components\deploy\DeployParamsTab.vue`）

---

## Task 6: 验证与打磨

**Files:** 无新增/修改

- [ ] **Step 1: 全量类型检查 + build**

```bash
npx vue-tsc --noEmit && npx vite build
```
Expected: 零错误

- [ ] **Step 2: 浏览器手动验证**
  - 启动 dev server，登录，选机器
  - Pipeline tab：9 stage 节点全显示，点击 params 设置按钮 → Modal 打开并定位到该 stage
  - Modal 左侧树：9 stage 都显示，有参数的有计数 badge
  - 切换筛选器：全部 / 仅已修改 / 热 / 模型 / 重启
  - 切换搜索框：按 key 过滤
  - 编辑不同 type：boolean → select, integer → input-number, choices → select, 默认 → input
  - 修改值后 stage 计数 badge +1，patch 顶部计数增加
  - 重置单个 / 批量重置
  - 导出 patch JSON 下载成功
  - 三个 apply 按钮：空 patch 时 disabled，非空时可点

- [ ] **Step 3: commit**

```bash
git add .
git commit -m "feat: unified DeployParamsModal replacing DeployParamsTab"
```
