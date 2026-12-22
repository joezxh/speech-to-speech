<template>
  <a-modal
    class="dpm-modal"
    :open="open"
    :title="t('deploy.modal.title') + ' · ' + machineId"
    width="min(1200px, calc(100vw - 32px))"
    :mask-closable="false"
    destroy-on-close
    :footer="null"
    @update:open="(v: boolean) => emit('update:open', v)"
  >
    <!-- Header -->
    <div class="dpm-header">
      <div class="dpm-counts">
        <span class="dpm-count-chip hot">
          <span class="dpm-count-num">{{ modifiedHotCount }}<span class="dpm-count-total">/{{ totalHotCount }}</span></span>
          <span class="dpm-count-label">Hot</span>
        </span>
        <span class="dpm-count-chip model">
          <span class="dpm-count-num">{{ modifiedModelCount }}<span class="dpm-count-total">/{{ totalModelCount }}</span></span>
          <span class="dpm-count-label">Model</span>
        </span>
        <span class="dpm-count-chip ops">
          <span class="dpm-count-num">{{ modifiedOpsCount }}<span class="dpm-count-total">/{{ totalOpsCount }}</span></span>
          <span class="dpm-count-label">Ops</span>
        </span>
        <span class="dpm-count-chip total">
          <span class="dpm-count-num">{{ allModifiedCount }}<span class="dpm-count-total">/{{ grandTotal }}</span></span>
          <span class="dpm-count-label">Total</span>
        </span>
      </div>
      <div class="dpm-filters">
        <a-radio-group v-model:value="filter" size="small" class="dpm-filter-radio">
          <a-radio-button value="all">{{ t('deploy.modal.filter.all') }}</a-radio-button>
          <a-radio-button value="modified">{{ t('deploy.modal.filter.modified') }}</a-radio-button>
          <a-radio-button value="hot">{{ t('deploy.modal.filter.hot') }}</a-radio-button>
          <a-radio-button value="model">{{ t('deploy.modal.filter.model') }}</a-radio-button>
          <a-radio-button value="ops">{{ t('deploy.modal.filter.ops') }}</a-radio-button>
        </a-radio-group>
        <a-input-search
          v-model:value="searchQuery"
          size="small"
          :placeholder="t('deploy.modal.search')"
          :aria-label="t('deploy.modal.search')"
          allow-clear
          class="dpm-search"
        />
      </div>
    </div>

    <!-- Body: tree + params -->
    <div class="dpm-body">
      <!-- Left tree -->
      <div class="dpm-tree" role="group" :aria-label="t('deploy.modal.title')">
        <!-- "All stages" entry -->
        <button
          type="button"
          class="dpm-tree-item dpm-tree-all"
          :class="{ selected: selectedStage === ALL_STAGES_KEY }"
          :aria-pressed="selectedStage === ALL_STAGES_KEY"
          @click="selectedStage = ALL_STAGES_KEY"
        >
          <span class="dpm-tree-label">{{ t('deploy.modal.filter.all') }}</span>
          <span class="dpm-tree-badge">{{ totalModifiedCount }}<span class="dpm-badge-total">/{{ grandTotal }}</span></span>
        </button>
        <div class="dpm-tree-sep" />
        <button
          v-for="stage in STAGE_ORDER"
          :key="stage"
          type="button"
          class="dpm-tree-item"
          :class="{
            selected: selectedStage === stage,
            disabled: !stageHasParams(stage),
          }"
          :disabled="!stageHasParams(stage)"
          :aria-pressed="selectedStage === stage"
          @click="stageHasParams(stage) && (selectedStage = stage)"
        >
          <span class="dpm-tree-label">{{ stage.toUpperCase() }}</span>
          <span class="dpm-tree-badge">{{ stageModifiedCount(stage) }}<span class="dpm-badge-total">/{{ stageTotalCount(stage) }}</span></span>
        </button>
      </div>

      <!-- Right params -->
      <div class="dpm-params">
        <!-- 模型切换行：选中引擎 stage 时显示，可在此直接切换该类已注册模型并联动参数视图 -->
        <div v-if="isEngineStageSelected" class="dpm-model-line">
          <span class="dpm-model-label">{{ t('deploy.pipelineFlow.currentModel') }}</span>
          <a-select
            class="dpm-model-select"
            :value="currentStageModel"
            :options="stageModelOptions?.[selectedStage] ?? []"
            :placeholder="t('deploy.pipelineFlow.modelPlaceholder', { stage: selectedStage.toUpperCase() })"
            allow-clear
            show-search
            :filter-option="filterModelOption"
            size="small"
            @update:value="(v: string | undefined) => emit('modelChange', selectedStage, v ?? '')"
          />
          <span v-if="stageModelLine" class="hint">{{ stageModelLine.text }}</span>
          <span v-if="modelConfigLoading?.[selectedStage]" class="hint">
            {{ t('deploy.params.model.resolving') }}
          </span>
          <span v-else-if="modelConfigError?.[selectedStage]" class="dpm-model-error">
            {{ modelConfigError[selectedStage] }}
          </span>
        </div>
        <div v-if="!filteredRows.length" class="dpm-empty">
          {{ isAllStagesSelected || stageHasParams(selectedStage)
            ? t('deploy.modal.empty')
            : t('deploy.modal.emptyStage') }}
        </div>

        <div
          v-for="row in filteredRows"
          :key="row.key"
          class="dpm-row"
          :class="{ modified: isModified(row) }"
        >
          <div class="dpm-row-head">
            <span v-if="isAllStagesSelected && row.stage" class="dpm-row-stage">{{ row.stage.toUpperCase() }}</span>
            <span class="dpm-row-key">{{ row.key }}</span>
            <span class="dpm-row-tone" :class="'tone-' + categoryOf(row)">
              {{ categoryOf(row) }}
            </span>
            <span v-if="row.capabilityKey" class="dpm-row-type" :title="row.uiGroup || ''">cap:{{ row.capabilityKey }}</span>
            <span v-if="row.unit" class="dpm-row-type">{{ row.unit }}</span>
            <span v-if="row.type" class="dpm-row-type">{{ row.type }}</span>
            <span v-if="row.risk || row.what" class="dpm-row-what">{{ paramDescription(row) }}</span>
          </div>

          <div class="dpm-row-edit">
            <!-- select-choices -->
            <a-select
              v-if="controlKindOf(row) === 'select-choices'"
              :value="displayValueOf(row)"
              :options="(row.choices ?? []).map((v: string) => ({ value: v, label: v }))"
              size="small"
              allow-clear
              class="dpm-control"
              @update:value="(v: string | undefined) => commitValue(row.key, v ?? '')"
            />
            <!-- select-boolean -->
            <a-select
              v-else-if="controlKindOf(row) === 'select-boolean'"
              :value="displayValueOf(row)"
              :options="BOOLEAN_OPTIONS"
              size="small"
              allow-clear
              class="dpm-control"
              @update:value="(v: string | undefined) => commitValue(row.key, v ?? '')"
            />
            <!-- input-number -->
            <a-input-number
              v-else-if="controlKindOf(row) === 'input-number'"
              :value="displayValueOf(row) !== '' ? Number(displayValueOf(row)) : null"
              :step="row.step ?? (isIntegerRow(row) ? 1 : 0.1)"
              :precision="isIntegerRow(row) ? 0 : 4"
              :min="isIntegerRow(row) ? Number.MIN_SAFE_INTEGER : undefined"
              size="small"
              class="dpm-control"
              @change="(v: number | null) => commitValue(row.key, v == null ? '' : String(v))"
            />
            <!-- default input -->
            <a-input
              v-else
              :value="displayValueOf(row)"
              size="small"
              class="dpm-control"
              @change="(e: any) => commitValue(row.key, e.target.value)"
            />
          </div>
        </div>
      </div>
    </div>

    <!-- P0-b 渲染预检：当前 profile 下无落点的草稿键（Agent 拉取会被 400/partial 跳过） -->
    <div v-if="refusedKeys.length" class="dpm-refused" role="alert">
      <div class="dpm-refused-head">
        <span class="dpm-refused-title">
          {{ t('deploy.modal.refusedTitle', { count: refusedKeys.length }) }}
        </span>
        <a-button
          size="small"
          type="primary"
          danger
          :loading="removingRefused"
          :disabled="removingRefused"
          @click="onRemoveRefused"
        >
          {{ t('deploy.modal.refusedRemoveAll') }}
        </a-button>
      </div>
      <ul class="dpm-refused-list">
        <li v-for="item in refusedKeys" :key="item.key" class="dpm-refused-item">
          <code class="dpm-refused-key">{{ item.key }}</code>
          <span v-if="item.backend" class="dpm-refused-backend">{{ item.backend }}</span>
          <span class="dpm-refused-reason">{{ item.reason }}</span>
        </li>
      </ul>
    </div>
    <div v-else-if="renderChecking" class="dpm-refused dpm-refused-checking" aria-live="polite">
      {{ t('deploy.modal.refusedChecking') }}
    </div>

    <!-- Feedback：草稿保存 / 模型重载 / VAD 重启结果 -->
    <div v-if="draftError || modelError" class="dpm-feedback error" role="alert">
      {{ [draftError, modelError].filter(Boolean).join(' · ') }}
    </div>
    <div v-else-if="draftNotice || modelNotice" class="dpm-feedback ok" role="status">
      {{ [draftNotice, modelNotice].filter(Boolean).join(' · ') }}
    </div>

    <!-- Footer -->
    <div class="dpm-footer">
      <div class="dpm-footer-left">
        <a-button size="small" @click="handleExport">{{ t('deploy.modal.exportPatch') }}</a-button>
        <a-button size="small" :disabled="!allModifiedCount" @click="handleResetModified">
          {{ t('deploy.modal.resetModified') }}
        </a-button>
      </div>
      <div class="dpm-footer-right">
        <a-button
          size="small"
          class="dpm-save-btn"
          :disabled="draftSaving"
          :loading="draftSaving"
          @click="saveDraft?.()"
        >
          {{ t('deploy.modal.save') }}
        </a-button>
        <a-button
          size="small"
          type="primary"
          :disabled="!modifiedHotCount || hotLoading"
          :loading="hotLoading"
          @click="applyHot?.()"
        >
          {{ t('deploy.params.hot.apply') }} ({{ modifiedHotCount }})
        </a-button>
        <a-button
          size="small"
          type="primary"
          :disabled="!modifiedModelCount || modelLoading"
          :loading="modelLoading"
          @click="applyModel?.()"
        >
          {{ t('deploy.params.model.apply') }} ({{ modifiedModelCount }})
        </a-button>
        <a-button
          size="small"
          type="primary"
          :disabled="!modifiedOpsCount || opsLoading"
          :loading="opsLoading"
          @click="applyOps?.()"
        >
          {{ t('deploy.params.ops.apply') }} ({{ modifiedOpsCount }})
        </a-button>
      </div>
    </div>
  </a-modal>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { PropType } from 'vue'
import { useI18n } from 'vue-i18n'
import { categoryOf, paramVisibleForModel, type ParamRow } from '@/views/deploy.viewmodel'
import type { DraftRefusedKey } from '@/api/machineConfig'

// ========== 常量 ==========
const STAGE_ORDER = ['env', 'runtime', 'deploy', 'vad', 'stt', 'llm', 'tts', 'server', 'client'] as const
const ENGINE_STAGES = ['vad', 'stt', 'llm', 'tts'] as const
const ALL_STAGES_KEY = '__all__'

type FilterKind = 'all' | 'modified' | 'hot' | 'model' | 'ops'

const BOOLEAN_OPTIONS = [
  { value: 'true', label: 'true' },
  { value: 'false', label: 'false' },
] as const

// ========== 类型扩展 ==========
interface Row extends ParamRow {
  type?: string
  choices?: string[]
  capabilityKey?: string | null
  uiGroup?: string | null
  unit?: string | null
  step?: number | null
}

// ========== Props ==========
// 用运行时 props 声明（而非纯类型宏）：类型宏依赖 SFC 编译器对跨文件类型的解析，
// 在本工具链下会静默产出空 props，导致 :open 等绑定全部落入 $attrs、Modal 永远渲染为空。
const props = defineProps({
  open: { type: Boolean, required: true },
  machineId: { type: String, required: true },
  profile: { type: String, default: undefined },
  rows: { type: Array as PropType<Row[]>, required: true },
  hotPatch: { type: Object as PropType<Record<string, string>>, required: true },
  modelPatch: { type: Object as PropType<Record<string, string>>, required: true },
  opsPatch: { type: Object as PropType<Record<string, string>>, required: true },
  defaultStage: { type: String, default: undefined },
  /** 每个引擎 stage 当前使用的模型 ID（草稿 patch 优先），用于展示模型上下文 */
  stageModels: { type: Object as PropType<Record<string, string | null>>, default: undefined },
  /** 每个引擎 stage 当前模型的 backend 裸名；null/缺省 = 不过滤该 stage 参数 */
  stageModelBackends: { type: Object as PropType<Record<string, string | null>>, default: undefined },
  /** 每个引擎 stage 的可选模型列表（注册表，value = modelId），供弹窗内切换模型 */
  stageModelOptions: { type: Object as PropType<Record<string, Array<{ value: string; label: string }>>>, default: undefined },
  /** 当前模型 defaultLoadParams 折算的目录 key → 兜底显示值 */
  modelDefaults: { type: Object as PropType<Record<string, string>>, default: undefined },
  /** 各引擎 stage 的模型完整参数行（用于补全目录缺失项） */
  modelResolvedParams: {
    type: Object as PropType<Record<string, Array<ParamRow & { type?: string; choices?: string[] }>>>,
    default: undefined,
  },
  modelConfigLoading: { type: Object as PropType<Record<string, boolean>>, default: undefined },
  modelConfigError: { type: Object as PropType<Record<string, string>>, default: undefined },
  applyHot: { type: Function as PropType<() => Promise<void>>, default: undefined },
  applyModel: { type: Function as PropType<() => Promise<void>>, default: undefined },
  applyOps: { type: Function as PropType<() => Promise<void>>, default: undefined },
  /** 仅保存草稿（不触发 agent 命令），由父组件统一落库。 */
  saveDraft: { type: Function as PropType<() => Promise<void>>, default: undefined },
  draftSaving: { type: Boolean, default: false },
  hotLoading: { type: Boolean, default: false },
  modelLoading: { type: Boolean, default: false },
  opsLoading: { type: Boolean, default: false },
  hotError: { type: String, default: undefined },
  modelError: { type: String, default: undefined },
  opsError: { type: String, default: undefined },
  draftError: { type: String, default: undefined },
  hotNotice: { type: String, default: undefined },
  modelNotice: { type: String, default: undefined },
  opsNotice: { type: String, default: undefined },
  draftNotice: { type: String, default: undefined },
  /** P0-b：渲染预检发现的无落点草稿键（key + reason + backend）。 */
  refusedKeys: {
    type: Array as PropType<DraftRefusedKey[]>,
    default: () => [] as DraftRefusedKey[],
  },
  /** 预检请求进行中（展示轻提示，避免空白闪烁）。 */
  renderChecking: { type: Boolean, default: false },
  /** 一键移除 refused 键请求进行中。 */
  removingRefused: { type: Boolean, default: false },
})

// ========== Emits ==========
const emit = defineEmits<{
  (e: 'update:open', v: boolean): void
  (e: 'setValue', key: string, value: string): void
  (e: 'resetParam', key: string): void
  /** 弹窗内切换某引擎 stage 的模型（由父组件写 modelPatch 并联动过滤视图） */
  (e: 'modelChange', stage: string, modelId: string): void
  /** 弹窗内切换左侧 stage，父组件据此补齐模型参数解析 */
  (e: 'stageChange', stage: string): void
  /** P0-b：请求父组件批量删除 refused 草稿键并重新预检 */
  (e: 'removeRefused'): void
}>()

function onRemoveRefused(): void {
  emit('removeRefused')
}

// ========== i18n ==========
const { t } = useI18n()

// ========== 内部状态 ==========
const selectedStage = ref<string>(props.defaultStage ?? ALL_STAGES_KEY)
const filter = ref<FilterKind>('all')
const searchQuery = ref<string>('')

// Modal 打开时重置状态
watch(
  () => props.open,
  (v: boolean) => {
    if (v) {
      selectedStage.value = props.defaultStage ?? ALL_STAGES_KEY
      filter.value = 'all'
      searchQuery.value = ''
      if (selectedStage.value !== ALL_STAGES_KEY) emit('stageChange', selectedStage.value)
    }
  },
  { immediate: true }
)
watch(selectedStage, (stage) => {
  if (stage !== ALL_STAGES_KEY) emit('stageChange', stage)
})

// ========== Patch 合并 ==========
const allPatch = computed<Record<string, string>>(() => ({
  ...props.hotPatch,
  ...props.modelPatch,
  ...props.opsPatch,
}))

// ========== Modified 计数（已修改） ==========
const modifiedHotCount = computed(() =>
  props.rows.filter((r) => allPatch.value[r.key] !== undefined && categoryOf(r) === 'hot').length
)
const modifiedModelCount = computed(() =>
  props.rows.filter((r) => allPatch.value[r.key] !== undefined && categoryOf(r) === 'model').length
)
const modifiedOpsCount = computed(() =>
  props.rows.filter((r) => allPatch.value[r.key] !== undefined && categoryOf(r) === 'ops').length
)
const allModifiedCount = computed(() =>
  props.rows.filter((r) => allPatch.value[r.key] !== undefined).length
)

// ========== Total 计数（参数总数） ==========
const totalHotCount = computed(() => props.rows.filter((r) => categoryOf(r) === 'hot').length)
const totalModelCount = computed(() => props.rows.filter((r) => categoryOf(r) === 'model').length)
const totalOpsCount = computed(() => props.rows.filter((r) => categoryOf(r) === 'ops').length)
const grandTotal = computed(() => props.rows.length)

// ========== Stage 辅助 ==========
function stageHasParams(stage: string): boolean {
  return props.rows.some((r) => r.stage === stage)
}
function stageModifiedCount(stage: string): number {
  return props.rows.filter(
    (r) => r.stage === stage && visibleRow(r) && allPatch.value[r.key] !== undefined
  ).length
}
function stageTotalCount(stage: string): number {
  return props.rows.filter((r) => r.stage === stage && visibleRow(r)).length
}
const totalModifiedCount = computed(() => allModifiedCount.value)
const isAllStagesSelected = computed(() => selectedStage.value === ALL_STAGES_KEY)

// ========== 按模型 backend 过滤 ==========
/** 某 stage 当前模型的 backend 裸名；非引擎 stage 或未选模型 → null（不过滤）。 */
function backendOfStage(stage: string): string | null {
  return props.stageModelBackends?.[stage] ?? null
}
/** 参数行在当前模型视图下是否可见：引擎 stage 按所选模型 backend 过滤，其余恒显示。 */
function visibleRow(row: Row): boolean {
  if (!row.stage) return true
  if (!(ENGINE_STAGES as readonly string[]).includes(row.stage)) return true
  return paramVisibleForModel(row, backendOfStage(row.stage))
}

/** 当前选中引擎 stage 的模型上下文行（模型 ID + 过滤说明）；不适用时返回 null。 */
const stageModelLine = computed<{ model: string; text: string } | null>(() => {
  const stage = selectedStage.value
  if (!(ENGINE_STAGES as readonly string[]).includes(stage)) return null
  const model = props.stageModels?.[stage]
  if (!model) return null
  const backend = backendOfStage(stage)
  const text = backend
    ? t('deploy.params.model.filteredHint', { backend })
    : t('deploy.params.model.unfilteredHint')
  return { model, text }
})

/** 选中项是否为引擎 stage（决定是否显示模型切换行）。 */
const isEngineStageSelected = computed(() =>
  (ENGINE_STAGES as readonly string[]).includes(selectedStage.value)
)

/** 选中引擎 stage 的当前模型（草稿优先），供下拉回显。 */
const currentStageModel = computed(() => props.stageModels?.[selectedStage.value] ?? null)

/** a-select 的 filter-option：按 value / label 子串匹配（忽略大小写）。 */
function filterModelOption(input: string, option: { value: string; label: string } | null): boolean {
  if (!option) return false
  const needle = input.toLowerCase()
  return option.value.toLowerCase().includes(needle) || option.label.toLowerCase().includes(needle)
}

// ========== 合并目录行与模型解析返回的完整参数行 ==========
const mergedRows = computed<Row[]>(() => {
  const map = new Map<string, Row>()
  for (const row of props.rows) {
    const prev = map.get(row.key)
    // 同名 key 同时存在共享行与后端专属行时，优先保留后端专属行（避免重复显示）。
    if (!prev || (row.backend && !prev.backend)) map.set(row.key, row)
  }
  for (const stage of Object.keys(props.modelResolvedParams ?? {})) {
    for (const extra of props.modelResolvedParams?.[stage] ?? []) {
      const prev = map.get(extra.key)
      if (!prev) {
        map.set(extra.key, extra as Row)
      } else if (!prev.type && extra.type) {
        map.set(extra.key, { ...prev, type: extra.type, choices: extra.choices ?? prev.choices })
      }
    }
  }
  return [...map.values()]
})

// ========== Filtered rows ==========
const filteredRows = computed<Row[]>(() => {
  const q = searchQuery.value.trim().toLowerCase()
  return mergedRows.value.filter((r) => {
    // Stage 过滤：选了「全部」就跳过；否则只保留当前 stage
    if (!isAllStagesSelected.value && r.stage !== selectedStage.value) return false

    // 按所选模型 backend 过滤（引擎 stage）
    if (!visibleRow(r)) return false

    // Category 过滤
    if (filter.value === 'modified') {
      if (allPatch.value[r.key] === undefined) return false
    } else if (filter.value === 'hot') {
      if (categoryOf(r) !== 'hot') return false
    } else if (filter.value === 'model') {
      if (categoryOf(r) !== 'model') return false
    } else if (filter.value === 'ops') {
      if (categoryOf(r) !== 'ops') return false
    }

    if (q && !r.key.toLowerCase().includes(q)) return false

    return true
  })
})

// ========== Modified 判断 ==========
function isModified(row: Row): boolean {
  return allPatch.value[row.key] !== undefined
}

// ========== 参数描述合成 ==========
/** 合成可读的参数说明：优先 risk（真正的说明/风险提示），fallback what（impact 标签），
 *  再 fallback 到 impact + changeCost 兜底。 */
function paramDescription(row: Row): string {
  const risk = (row.risk ?? '').trim()
  if (risk) return risk
  const what = (row.what ?? '').trim()
  if (what) return what
  const impact = row.impact ?? ''
  const cost = row.changeCost ?? ''
  if (impact && cost) return `${impact} · ${cost}`
  return impact || cost || ''
}

// ========== 显示值 ==========
function patchOf(row: Row): string | undefined {
  const cat = categoryOf(row)
  if (cat === 'hot') return props.hotPatch[row.key]
  if (cat === 'model') return props.modelPatch[row.key]
  return props.opsPatch[row.key]
}

function displayValueOf(row: Row): string {
  const p = patchOf(row)
  if (p !== undefined) return p
  const modelDefault = props.modelDefaults?.[row.key]
  if (modelDefault != null && modelDefault !== '') return modelDefault
  if (row.actual != null && row.actual !== '') return row.actual
  if (row.expected != null && row.expected !== '') return row.expected
  if (row.default != null) return String(row.default)
  return ''
}

// ========== 控件选择器 ==========
function controlKindOf(row: Row): 'select-choices' | 'select-boolean' | 'input-number' | 'input' {
  if (row.choices && row.choices.length > 0) return 'select-choices'
  const t = (row.type ?? '').toLowerCase()
  if (t === 'boolean') return 'select-boolean'
  if (t === 'integer' || t === 'int') return 'input-number'
  if (t === 'number' || t === 'float') return 'input-number'
  return 'input'
}

function isIntegerRow(row: Row): boolean {
  const t = (row.type ?? '').toLowerCase()
  return t === 'integer' || t === 'int'
}

// ========== 值提交 ==========
function commitValue(key: string, value: string): void {
  emit('setValue', key, value)
}

// ========== 导出 patch ==========
function handleExport(): void {
  const blob = new Blob([JSON.stringify(allPatch.value, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const ts = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19)
  const a = document.createElement('a')
  a.href = url
  a.download = `params-patch-${props.machineId}-${ts}.json`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

// ========== 重置已修改 ==========
function handleResetModified(): void {
  for (const row of filteredRows.value) {
    if (allPatch.value[row.key] !== undefined) {
      emit('resetParam', row.key)
    }
  }
}
</script>

<style scoped lang="less">
.dpm-modal {
  :deep(.ant-modal) {
    top: 24px;
    max-width: calc(100vw - 32px);
    padding-bottom: 24px;
  }

  :deep(.ant-modal-content) {
    background: #0f172a;
    border: 1px solid rgba(148, 163, 184, 0.15);
    color: #e2e8f0;
  }
  :deep(.ant-modal-header) {
    background: transparent;
    border-bottom: 1px solid rgba(148, 163, 184, 0.15);
    padding: 14px 20px;
    .ant-modal-title {
      color: #e2e8f0;
      font-size: 15px;
      font-weight: 600;
    }
  }
  :deep(.ant-modal-body) {
    max-height: calc(100vh - 48px);
    overflow-y: auto;
    padding: 14px 20px;
    background: transparent;
  }
  :deep(.ant-modal-close-x) {
    color: #94a3b8;
    &:hover { color: #f1f5f9; }
  }
  :deep(.ant-btn) {
    background: rgba(30, 41, 59, 0.8);
    border: 1px solid rgba(148, 163, 184, 0.25);
    color: #cbd5e1;
    &:hover:not(:disabled) {
      background: rgba(51, 65, 85, 0.9);
      border-color: rgba(148, 163, 184, 0.45);
      color: #f1f5f9;
    }
    &:disabled { opacity: 0.45; }
    &.ant-btn-primary {
      background: rgba(59, 130, 246, 0.9);
      border-color: rgba(59, 130, 246, 0.9);
      color: #fff;
      &:hover:not(:disabled) {
        background: rgba(96, 165, 250, 1);
        border-color: rgba(96, 165, 250, 1);
      }
    }
  }
  :deep(.ant-input),
  :deep(.ant-input-number),
  :deep(.ant-input-number-input),
  :deep(.ant-select-selector) {
    background: rgba(15, 23, 42, 0.75) !important;
    border-color: rgba(148, 163, 184, 0.25) !important;
    color: #e2e8f0 !important;
  }
  :deep(.ant-input::placeholder),
  :deep(.ant-input-search input::placeholder) {
    color: #64748b !important;
  }
  :deep(.ant-input-search .ant-input-search-button) {
    background: rgba(59, 130, 246, 0.8);
    border-color: rgba(59, 130, 246, 0.8);
    color: #fff;
  }
  :deep(.ant-radio-button-wrapper) {
    background: rgba(30, 41, 59, 0.7);
    border-color: rgba(148, 163, 184, 0.25);
    color: #94a3b8;
    &.ant-radio-button-wrapper-checked {
      background: rgba(59, 130, 246, 0.9);
      border-color: rgba(59, 130, 246, 0.9);
      color: #fff;
    }
  }
}

/* ========= Header ========= */
.dpm-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.dpm-counts {
  display: flex;
  gap: 8px;
}
.dpm-count-chip {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 2px 10px;
  border-radius: 4px;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.3px;
  border: 1px solid;
}
.dpm-count-chip .dpm-count-num {
  font-size: 13px;
  font-weight: 700;
}
.dpm-count-chip .dpm-count-total {
  font-size: 11px;
  font-weight: 400;
  opacity: 0.55;
}
.dpm-count-chip.hot {
  background: rgba(74, 222, 128, 0.1);
  border-color: rgba(74, 222, 128, 0.4);
  color: #4ade80;
}
.dpm-count-chip.model {
  background: rgba(96, 165, 250, 0.1);
  border-color: rgba(96, 165, 250, 0.4);
  color: #60a5fa;
}
.dpm-count-chip.ops {
  background: rgba(251, 146, 60, 0.1);
  border-color: rgba(251, 146, 60, 0.4);
  color: #fb923c;
}
.dpm-count-chip.total {
  background: rgba(251, 191, 36, 0.1);
  border-color: rgba(251, 191, 36, 0.4);
  color: #fbbf24;
}

.dpm-filters {
  display: flex;
  align-items: center;
  gap: 10px;
}
.dpm-search {
  width: 240px;
}

/* ========= Body ========= */
.dpm-body {
  display: flex;
  gap: 12px;
  height: clamp(320px, calc(100vh - 280px), 560px);
  min-height: 320px;
}
.dpm-tree {
  width: 160px;
  flex-shrink: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
  background: rgba(15, 23, 42, 0.4);
  border-radius: 6px;
  border: 1px solid rgba(148, 163, 184, 0.12);
  padding: 8px;
  overflow-y: auto;
}
.dpm-tree-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 7px 10px;
  font-size: 12px;
  font-weight: 600;
  color: #cbd5e1;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 4px;
  cursor: pointer;
  transition: all 0.15s;
  font-family: inherit;
  letter-spacing: 0.5px;
  text-align: left;
  &:hover:not(:disabled) {
    background: rgba(51, 65, 85, 0.5);
    color: #f1f5f9;
  }
  &.selected {
    background: rgba(59, 130, 246, 0.3);
    border-color: rgba(59, 130, 246, 0.9);
    color: #fff;
  }
  &.disabled, &:disabled {
    color: #475569;
    cursor: not-allowed;
    opacity: 0.6;
  }

  &:focus-visible {
    outline: 2px solid #60a5fa;
    outline-offset: 2px;
  }
}
.dpm-tree-all {
  border: 1px dashed rgba(59, 130, 246, 0.45);
  background: rgba(59, 130, 246, 0.06);
  color: #bfdbfe;
  font-weight: 700;
  letter-spacing: 1px;
  &.selected {
    background: rgba(59, 130, 246, 0.35);
    border-color: rgba(59, 130, 246, 0.9);
    color: #fff;
  }
}
.dpm-tree-sep {
  height: 1px;
  margin: 4px 6px;
  background: rgba(148, 163, 184, 0.18);
}
.dpm-row-stage {
  display: inline-block;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.5px;
  padding: 1px 6px;
  margin-right: 6px;
  border-radius: 3px;
  background: rgba(96, 165, 250, 0.18);
  color: #93c5fd;
  border: 1px solid rgba(96, 165, 250, 0.35);
}
.dpm-tree-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 16px;
  padding: 0 5px;
  border-radius: 8px;
  font-size: 10px;
  font-weight: 700;
  background: rgba(0, 0, 0, 0.35);
  color: #e2e8f0;
}
.dpm-tree-badge .dpm-badge-total {
  font-weight: 400;
  opacity: 0.5;
}

.dpm-params {
  flex: 1;
  overflow-y: auto;
  background: rgba(15, 23, 42, 0.3);
  border-radius: 6px;
  border: 1px solid rgba(148, 163, 184, 0.12);
  padding: 8px;
}
.dpm-empty {
  color: #64748b;
  font-size: 12px;
  padding: 24px;
  text-align: center;
}

.dpm-row {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px 12px;
  border-radius: 5px;
  border: 1px solid transparent;
  transition: background 0.12s;
  &:not(:last-child) {
    margin-bottom: 2px;
  }
  &.modified {
    background: rgba(251, 191, 36, 0.06);
    border-color: rgba(251, 191, 36, 0.25);
  }
}
.dpm-row-head {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.dpm-row-key {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12.5px;
  color: #e2e8f0;
}
.dpm-row-what {
  font-size: 11.5px;
  color: #94a3b8;
  margin-left: 2px;
  line-height: 1.3;
  max-width: 420px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dpm-row-tone {
  font-size: 10px;
  font-weight: 700;
  padding: 1px 6px;
  border-radius: 3px;
  letter-spacing: 0.5px;
  &.tone-hot {
    background: rgba(74, 222, 128, 0.15);
    color: #4ade80;
  }
  &.tone-model {
    background: rgba(96, 165, 250, 0.15);
    color: #60a5fa;
  }
  &.tone-ops {
    background: rgba(251, 146, 60, 0.15);
    color: #fb923c;
  }
}
.dpm-row-type {
  font-size: 10px;
  color: #64748b;
}

.dpm-row-edit {
  display: flex;
  gap: 8px;
  align-items: center;
}
.dpm-control {
  flex: 1;
  max-width: 480px;
}

/* ========= 模型上下文行 / 反馈 ========= */
.dpm-model-error {
  color: #f87171;
  font-size: 12px;
}
.dpm-model-line {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  margin-bottom: 6px;
  border-radius: 4px;
  background: rgba(96, 165, 250, 0.08);
  border: 1px solid rgba(96, 165, 250, 0.25);
}
.dpm-model-label {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.5px;
  color: #93c5fd;
  white-space: nowrap;
  flex-shrink: 0;
}
.dpm-model-select {
  min-width: 220px;
  flex: 0 1 320px;
  font-size: 12px;
}
.dpm-feedback {
  margin-top: 10px;
  padding: 8px 12px;
  border-radius: 5px;
  font-size: 12.5px;
  line-height: 1.5;
  overflow-wrap: anywhere;
  &.ok {
    background: rgba(74, 222, 128, 0.1);
    border: 1px solid rgba(74, 222, 128, 0.35);
    color: #4ade80;
  }
  &.error {
    background: rgba(248, 113, 113, 0.1);
    border: 1px solid rgba(248, 113, 113, 0.4);
    color: #fca5a5;
  }
}

/* ========= P0-b refused keys ========= */
.dpm-refused {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: 5px;
  font-size: 12.5px;
  line-height: 1.5;
  background: rgba(251, 191, 36, 0.08);
  border: 1px solid rgba(251, 191, 36, 0.4);
  color: #fcd34d;
}
.dpm-refused-checking {
  opacity: 0.75;
}
.dpm-refused-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 6px;
}
.dpm-refused-title {
  font-weight: 600;
}
.dpm-refused-list {
  margin: 0;
  padding: 0;
  list-style: none;
  max-height: 168px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.dpm-refused-item {
  display: flex;
  align-items: baseline;
  gap: 8px;
  flex-wrap: wrap;
}
.dpm-refused-key {
  color: #fde68a;
  background: rgba(0, 0, 0, 0.3);
  border-radius: 3px;
  padding: 0 5px;
  font-size: 11.5px;
}
.dpm-refused-backend {
  flex-shrink: 0;
  font-size: 10.5px;
  line-height: 1.6;
  padding: 0 6px;
  border-radius: 8px;
  color: #1f2937;
  background: #fbbf24;
}
.dpm-refused-reason {
  color: rgba(252, 211, 77, 0.82);
  overflow-wrap: anywhere;
}

/* ========= Footer ========= */
.dpm-footer {
  position: sticky;
  bottom: -14px;
  z-index: 2;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  margin-top: 14px;
  padding: 12px 0 4px;
  border-top: 1px solid rgba(148, 163, 184, 0.15);
  background: #0f172a;
}
.dpm-footer-left {
  display: flex;
  gap: 8px;
}
.dpm-footer-right {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: flex-end;
}

@media (max-width: 900px) {
  .dpm-header {
    align-items: stretch;
  }

  .dpm-counts {
    flex-wrap: wrap;
  }

  .dpm-filters {
    width: 100%;
    flex-wrap: wrap;
  }

  .dpm-search {
    flex: 1;
    width: auto;
    min-width: 180px;
  }

  .dpm-body {
    flex-direction: column;
    height: auto;
    min-height: 0;
  }

  .dpm-tree {
    width: auto;
    max-height: 168px;
    flex-direction: row;
    align-items: center;
    overflow-x: auto;
    overflow-y: hidden;
  }

  .dpm-tree-item {
    flex: 0 0 auto;
  }

  .dpm-tree-sep {
    width: 1px;
    height: 28px;
    margin: 0 2px;
  }

  .dpm-params {
    max-height: 52vh;
  }

  .dpm-row-what {
    max-width: 100%;
    white-space: normal;
  }

  .dpm-row-edit {
    flex-wrap: wrap;
  }

  .dpm-control,
  .dpm-model-select {
    max-width: none;
    min-width: min(220px, 100%);
    width: 100%;
  }

  .dpm-footer {
    align-items: stretch;
    flex-direction: column;
  }

  .dpm-footer-left,
  .dpm-footer-right {
    width: 100%;
    flex-wrap: wrap;
  }

  .dpm-footer-right .ant-btn {
    flex: 1 1 auto;
  }
}

@media (max-width: 520px) {
  :deep(.ant-modal) {
    max-width: calc(100vw - 16px);
  }

  :deep(.ant-modal-body) {
    padding: 12px;
  }

  .dpm-count-chip {
    flex: 1 1 calc(50% - 8px);
    justify-content: center;
  }

  .dpm-filter-radio {
    width: 100%;
    overflow-x: auto;
    white-space: nowrap;
  }
}
</style>
