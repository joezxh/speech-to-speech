<script setup lang="ts">
/**
 * W7 / D7 —「KV 探测调试」页面。
 *
 * 数据编排：
 * - 首屏并发拉 config / state / stats / 第一页 events；
 * - 自动刷新默认开启，每 5s 静默轮询 state + stats + 当前页 events；
 * - document.hidden 时暂停定时器，可见时恢复；onBeforeUnmount 必定清理；
 * - state.engine_reachable === false 或 state 请求失败 → 顶部显示「引擎不可达」，
 *   但 events 历史表使用独立请求与错误兜底，不被引擎状态阻塞。
 */
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { message } from 'ant-design-vue'

import {
  getKvProbeConfig,
  getKvProbeState,
  getKvProbeStats,
  listKvProbeEvents,
  saveKvProbeConfig,
  type KvProbeConfig,
  type KvProbeConfigFailure,
  type KvProbeEvent,
  type KvProbeProbabilities,
  type KvProbeState,
  type KvProbeStats
} from '@/api/kvProbe'
import LabelledSelect from '@/components/deploy/LabelledSelect.vue'
import KvProbeConfigDrawer from '@/components/kvprobe/KvProbeConfigDrawer.vue'
import KvProbeEventTable from '@/components/kvprobe/KvProbeEventTable.vue'
import KvProbeProbabilityBars from '@/components/kvprobe/KvProbeProbabilityBars.vue'
import KvProbeStatCards from '@/components/kvprobe/KvProbeStatCards.vue'

const POLL_INTERVAL_MS = 5000

const EVENT_TYPES = [
  'partial_probe',
  'final_probe',
  'decision',
  'error',
  'lcp_invalidate',
  'overlap_probe'
] as const

const { t } = useI18n()

/* ---------------------------------- 筛选 ---------------------------------- */

const form = reactive<{ sessionId: string; eventType: string | null }>({
  sessionId: '',
  eventType: null
})

/** 已提交的筛选条件；轮询与查询都读它，避免输入中触发请求。 */
const activeQuery = ref<{ session_id?: string; event_type?: string }>({})

const eventTypeOptions = computed<string[]>(() => [...EVENT_TYPES])
const eventTypeMeanings = computed<Record<string, string>>(() =>
  Object.fromEntries(EVENT_TYPES.map((key) => [key, t(`kvprobe.eventType.${key}`)]))
)

function commitFilters(): void {
  activeQuery.value = {
    session_id: form.sessionId.trim() || undefined,
    event_type: form.eventType || undefined
  }
  page.value = 1
  void loadEvents()
  void loadStats(true)
  void loadState(true)
}

function resetFilters(): void {
  form.sessionId = ''
  form.eventType = null
  activeQuery.value = {}
  page.value = 1
  void loadEvents()
  void loadStats(true)
  void loadState(true)
}

/* ---------------------------------- 数据 ---------------------------------- */

const events = ref<KvProbeEvent[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = ref(50)
const eventsLoading = ref(false)

const stats = ref<KvProbeStats | null>(null)
const statsLoading = ref(false)
/** `/state` 代理透传的引擎 ring 富统计（lcp_hit_rate / last_decision / 概率）。 */
const engineStats = ref<KvProbeStats | null>(null)

const state = ref<KvProbeState | null>(null)
const stateLoading = ref(false)
const engineReachable = ref<boolean | null>(null)

const config = ref<KvProbeConfig | null>(null)

const refreshing = computed(
  () => eventsLoading.value || statsLoading.value || stateLoading.value
)

async function loadEvents(silent = false): Promise<void> {
  if (!silent) eventsLoading.value = true
  try {
    const result = await listKvProbeEvents({
      page: page.value,
      page_size: pageSize.value,
      session_id: activeQuery.value.session_id,
      event_type: activeQuery.value.event_type
    })
    events.value = Array.isArray(result.items) ? result.items : []
    total.value = Number.isFinite(result.total) ? result.total : 0
    if (Number.isFinite(result.page) && result.page > 0) page.value = result.page
    if (Number.isFinite(result.page_size) && result.page_size > 0) pageSize.value = result.page_size
  } catch {
    // 历史表独立兜底：接口未就绪 / 引擎离线时清空表格但不抛到渲染层。
    events.value = []
    total.value = 0
  } finally {
    if (!silent) eventsLoading.value = false
  }
}

async function loadStats(silent = false): Promise<void> {
  if (!silent) statsLoading.value = true
  try {
    stats.value = await getKvProbeStats({ session_id: activeQuery.value.session_id })
  } catch {
    if (state.value?.stats) stats.value = state.value.stats
  } finally {
    if (!silent) statsLoading.value = false
  }
}

async function loadState(silent = false): Promise<void> {
  if (!silent) stateLoading.value = true
  try {
    const next = await getKvProbeState({ session_id: activeQuery.value.session_id, limit: 100 })
    state.value = next
    engineReachable.value = next.engine_reachable === false ? false : true
    if (next.config) config.value = next.config
    // 引擎 ring 富统计单独存放，cardStats 再与 DB 聚合做字段级归一回退。
    engineStats.value = next.stats ?? null
  } catch {
    // 契约：state 请求失败同样展示引擎不可达警告，但不阻塞 events 表。
    engineReachable.value = false
  } finally {
    if (!silent) stateLoading.value = false
  }
}

async function loadConfig(): Promise<void> {
  try {
    config.value = await getKvProbeConfig()
  } catch {
    config.value = null
  }
}

async function refreshAll(): Promise<void> {
  await Promise.allSettled([loadState(), loadStats(), loadEvents()])
}

/* ------------------------------ 概率 / 置信度 ------------------------------ */

/** 概率分布可能在事件顶层（引擎 ring）或 payload 原始 JSON 内（历史表行）。 */
function eventProbabilities(event: KvProbeEvent): KvProbeProbabilities | null {
  if (event.probabilities && Object.keys(event.probabilities).length > 0) return event.probabilities
  const fromPayload = event.payload?.probabilities
  if (fromPayload && typeof fromPayload === 'object') {
    return fromPayload as unknown as KvProbeProbabilities
  }
  return null
}

/** 当前页内有 LCP 差分的事件中，kept>0 或 fully_hit 的占比（后端 /stats 暂无该聚合）。 */
function deriveLcpHitRate(): number | null {
  const candidates = events.value.filter((event) => {
    const kept = event.lcp_kept ?? event.lcp?.kept_tokens
    return kept !== undefined && kept !== null
  })
  if (candidates.length === 0) return null
  const hits = candidates.filter((event) => {
    const kept = event.lcp_kept ?? event.lcp?.kept_tokens ?? 0
    return Number(kept) > 0 || event.lcp?.fully_hit === true
  }).length
  return hits / candidates.length
}

function deriveLastDecision(): string | null {
  const found = events.value.find((event) => typeof event.decision === 'string' && event.decision)
  return found?.decision ?? null
}

function deriveLastProbabilities(): KvProbeProbabilities | null {
  for (const event of events.value) {
    const probs = eventProbabilities(event)
    if (probs) return probs
  }
  return null
}

/**
 * 统计卡视图模型：把 W6 `/stats` 的 DB 聚合（event_count / by_type /
 * probe_p50_ms …）与引擎 `/state.stats` 的富字段（lcp_hit_rate /
 * last_decision / last_probabilities）归一到 StatCards 读取的键名；
 * 富字段缺失时用当前页事件推导，保证只接真实后端时卡片也不留白。
 */
const cardStats = computed<KvProbeStats | null>(() => {
  const db = stats.value
  const engine = engineStats.value
  if (!db && !engine) return null
  const merged: KvProbeStats = { ...(engine ?? {}), ...(db ?? {}) }
  merged.total_count = db?.total_count ?? db?.event_count ?? engine?.total_count
  merged.event_type_counts = db?.event_type_counts ?? db?.by_type ?? engine?.event_type_counts
  merged.probe_ms_p50 = db?.probe_ms_p50 ?? db?.probe_p50_ms ?? engine?.probe_ms_p50
  merged.probe_ms_p95 = db?.probe_ms_p95 ?? db?.probe_p95_ms ?? engine?.probe_ms_p95
  merged.error_count =
    db?.error_count ?? db?.by_type?.error ?? db?.event_type_counts?.error ?? engine?.error_count
  merged.lcp_hit_rate = db?.lcp_hit_rate ?? engine?.lcp_hit_rate ?? deriveLcpHitRate()
  merged.last_decision = db?.last_decision ?? engine?.last_decision ?? deriveLastDecision()
  merged.last_probabilities =
    db?.last_probabilities ?? engine?.last_probabilities ?? deriveLastProbabilities()
  return merged
})

const latestProbabilities = computed<KvProbeProbabilities | null>(
  () => cardStats.value?.last_probabilities ?? deriveLastProbabilities()
)

const lastConfidence = computed<number | null>(() => {
  const withConfidence = events.value.find(
    (event) => typeof event.confidence === 'number' && Number.isFinite(event.confidence)
  )
  return typeof withConfidence?.confidence === 'number' ? withConfidence.confidence : null
})

/* -------------------------------- 轮询控制 -------------------------------- */

const autoRefresh = ref(true)
let timer: ReturnType<typeof setInterval> | null = null

function stopTimer(): void {
  if (timer !== null) {
    clearInterval(timer)
    timer = null
  }
}

function startTimer(): void {
  stopTimer()
  timer = setInterval(() => {
    if (!document.hidden) void refreshSilently()
  }, POLL_INTERVAL_MS)
}

async function refreshSilently(): Promise<void> {
  await Promise.allSettled([loadState(true), loadStats(true), loadEvents(true)])
}

function onVisibilityChange(): void {
  if (document.hidden) {
    stopTimer()
  } else if (autoRefresh.value) {
    startTimer()
    void refreshSilently()
  }
}

watch(autoRefresh, (enabled) => {
  if (enabled) {
    startTimer()
    void refreshSilently()
  } else {
    stopTimer()
  }
})

onMounted(() => {
  document.addEventListener('visibilitychange', onVisibilityChange)
  void Promise.allSettled([loadConfig(), loadState(), loadStats(), loadEvents()]).then(() => {
    if (autoRefresh.value) startTimer()
  })
})

onBeforeUnmount(() => {
  stopTimer()
  document.removeEventListener('visibilitychange', onVisibilityChange)
})

/* --------------------------------- 分页 ----------------------------------- */

function onPageChange(nextPage: number, nextPageSize: number): void {
  page.value = nextPage
  pageSize.value = nextPageSize
  void loadEvents()
}

/* ------------------------------ 配置抽屉保存 ------------------------------ */

const configOpen = ref(false)
const saving = ref(false)

async function openConfig(): Promise<void> {
  configOpen.value = true
  if (!config.value) await loadConfig()
}

function describeError(error: unknown, fallback: string): string {
  if (error && typeof error === 'object') {
    const maybe = error as {
      message?: unknown
      response?: { data?: { message?: unknown; detail?: unknown } }
    }
    const serverMessage = maybe.response?.data?.message ?? maybe.response?.data?.detail
    if (typeof serverMessage === 'string' && serverMessage.trim()) return serverMessage
    if (typeof maybe.message === 'string' && maybe.message.trim()) return maybe.message
  }
  return fallback
}

/** failed 项在引擎/代理两侧形状不一，统一成可渲染的 field/reason 字符串。 */
function describeFailure(failure: KvProbeConfigFailure): { field: string; reason: string } {
  const field = typeof failure.field === 'string' && failure.field.trim() ? failure.field : '*'
  let reason = typeof failure.reason === 'string' ? failure.reason : ''
  if (!reason) {
    try {
      reason = JSON.stringify(failure)
    } catch {
      reason = 'unknown failure'
    }
  }
  return { field, reason }
}

async function onSaveConfig(patch: Partial<KvProbeConfig>): Promise<void> {
  saving.value = true
  try {
    const result = await saveKvProbeConfig(patch)
    const applied = Array.isArray(result?.applied) ? result.applied : []
    const failed = Array.isArray(result?.failed) ? result.failed : []

    if (applied.length > 0) {
      message.success(`${t('kvprobe.drawer.saved')}：${applied.join(', ')}`)
    }
    if (failed.length > 0) {
      for (const failure of failed) {
        const { field, reason } = describeFailure(failure)
        const needsRestart =
          field === 'enable_streaming_kv_probe' || /restart_required|restart/i.test(reason)
        message.warning(
          `${field}: ${reason}` + (needsRestart ? ` — ${t('kvprobe.drawer.restartHint')}` : '')
        )
      }
    } else if (applied.length === 0) {
      message.success(t('kvprobe.drawer.saved'))
    }

    if (failed.length === 0) configOpen.value = false
    // 保存后刷新 config/state，让抽屉回显与引擎状态追上热更新结果。
    await Promise.allSettled([loadConfig(), loadState(true)])
  } catch (error) {
    message.error(describeError(error, t('kvprobe.drawer.saveFailed')))
  } finally {
    saving.value = false
  }
}

/* ------------------------------ Payload 详情 ------------------------------ */

const detailOpen = ref(false)
const detailEvent = ref<KvProbeEvent | null>(null)
const detailJson = computed(() => (detailEvent.value ? JSON.stringify(detailEvent.value, null, 2) : ''))

function showDetail(event: KvProbeEvent): void {
  detailEvent.value = event
  detailOpen.value = true
}

/* ------------------------------ 引擎 tag 文案 ------------------------------ */

const engineTagColor = computed(() => {
  if (engineReachable.value === true) return 'success'
  if (engineReachable.value === false) return 'error'
  return 'default'
})

const engineTagText = computed(() => {
  if (engineReachable.value === true) return t('kvprobe.engine.reachable')
  if (engineReachable.value === false) return t('kvprobe.engine.unreachable')
  return t('kvprobe.engine.unknown')
})
</script>

<template>
  <div class="kvp-page" data-testid="kv-probe-view">
    <header class="kvp-header">
      <div class="kvp-header__titles">
        <h2 class="kvp-title">{{ t('kvprobe.title') }}</h2>
        <p class="kvp-subtitle">{{ t('kvprobe.subtitle') }}</p>
      </div>
      <div class="kvp-header__actions">
        <a-tag :color="engineTagColor" class="kvp-engine-tag" data-testid="engine-tag">
          <span
            class="kvp-engine-dot"
            :class="{
              'is-ok': engineReachable === true,
              'is-bad': engineReachable === false
            }"
          />
          {{ engineTagText }}
        </a-tag>

        <label class="kvp-auto">
          <a-switch v-model:checked="autoRefresh" size="small" data-testid="auto-switch" />
          <span>{{ t('kvprobe.autoRefresh') }}</span>
        </label>

        <button
          type="button"
          class="kvp-btn"
          :disabled="refreshing"
          data-testid="refresh-btn"
          @click="refreshAll"
        >
          {{ t('kvprobe.refresh') }}
        </button>
        <button type="button" class="kvp-btn kvp-btn--primary" data-testid="open-config" @click="openConfig">
          {{ t('kvprobe.config') }}
        </button>
      </div>
    </header>

    <KvProbeStatCards :stats="cardStats" :last-confidence="lastConfidence" />

    <section class="kvp-panel">
      <h3 class="kvp-panel__title">{{ t('kvprobe.prob.title') }}</h3>
      <KvProbeProbabilityBars :probabilities="latestProbabilities" />
    </section>

    <section class="kvp-filters" data-testid="filter-bar">
      <div class="kvp-filter">
        <label class="kvp-filter__label" for="kvp-session-input">{{ t('kvprobe.filter.sessionId') }}</label>
        <input
          id="kvp-session-input"
          v-model="form.sessionId"
          type="text"
          class="inp kvp-filter__input"
          :placeholder="t('kvprobe.filter.sessionPlaceholder')"
          data-testid="session-input"
          @keyup.enter="commitFilters"
        />
      </div>

      <div class="kvp-filter">
        <label id="kvp-event-type-label" class="kvp-filter__label">{{ t('kvprobe.filter.eventType') }}</label>
        <LabelledSelect
          v-model="form.eventType"
          class="kvp-filter__type"
          :options="eventTypeOptions"
          :meanings="eventTypeMeanings"
          :null-label="t('kvprobe.filter.all')"
          meaning-first
          aria-labelledby="kvp-event-type-label"
          data-testid="event-type-select"
        />
      </div>

      <div class="kvp-filter__buttons">
        <button type="button" class="kvp-btn kvp-btn--primary" data-testid="filter-query" @click="commitFilters">
          {{ t('kvprobe.filter.query') }}
        </button>
        <button type="button" class="kvp-btn" data-testid="filter-reset" @click="resetFilters">
          {{ t('kvprobe.filter.reset') }}
        </button>
      </div>
    </section>

    <KvProbeEventTable
      :events="events"
      :loading="eventsLoading"
      :total="total"
      :page="page"
      :page-size="pageSize"
      @page-change="onPageChange"
      @detail="showDetail"
    />

    <KvProbeConfigDrawer
      v-model:open="configOpen"
      :config="config"
      :saving="saving"
      @save="onSaveConfig"
    />

    <a-drawer
      v-model:open="detailOpen"
      :title="t('kvprobe.detail.title')"
      placement="right"
      :width="640"
      data-testid="detail-drawer"
    >
      <pre v-if="detailJson" class="kvp-json">{{ detailJson }}</pre>
      <a-empty v-else :description="t('kvprobe.detail.empty')" />
    </a-drawer>
  </div>
</template>

<style scoped>
.kvp-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-width: 0;
  color: var(--s2s-color-text, #e6e8f0);
  font-size: 13px;
}

.kvp-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.kvp-header__titles {
  min-width: 0;
}

.kvp-title {
  margin: 0;
  font-size: 18px;
  font-weight: 700;
  line-height: 1.3;
  color: var(--s2s-color-text, #f1f5f9);
}

.kvp-subtitle {
  margin: 4px 0 0;
  font-size: 12px;
  color: var(--s2s-color-muted, #8b93a7);
}

.kvp-header__actions {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.kvp-engine-tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-inline-end: 0;
  font-size: 12px;
  line-height: 20px;
  padding: 0 10px;
  height: 24px;
}

.kvp-engine-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--s2s-color-faint, #5b6478);
}

.kvp-engine-dot.is-ok {
  background: var(--s2s-color-success, #35c48a);
  box-shadow: 0 0 6px color-mix(in srgb, var(--s2s-color-success, #35c48a) 70%, transparent);
}

.kvp-engine-dot.is-bad {
  background: var(--s2s-color-danger, #f0655c);
  box-shadow: 0 0 6px color-mix(in srgb, var(--s2s-color-danger, #f0655c) 70%, transparent);
}

.kvp-auto {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--s2s-color-muted, #aab2c8);
  cursor: pointer;
  white-space: nowrap;
}

.kvp-btn {
  height: 28px;
  padding: 0 12px;
  font-size: 12px;
  line-height: 1;
  color: var(--s2s-color-text, #e2e8f0);
  background: var(--s2s-color-surface-2, #1a2138);
  border: 1px solid var(--s2s-color-border-strong, #2e3856);
  border-radius: 6px;
  cursor: pointer;
  white-space: nowrap;
  transition: border-color 0.15s ease, color 0.15s ease, background 0.15s ease;
}

.kvp-btn:hover:not(:disabled) {
  border-color: var(--s2s-color-accent, #5b8cff);
  color: var(--s2s-color-accent, #8ab0ff);
}

.kvp-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.kvp-btn--primary {
  color: #fff;
  background: var(--s2s-color-primary, #1677ff);
  border-color: var(--s2s-color-primary, #1677ff);
}

.kvp-btn--primary:hover:not(:disabled) {
  color: #fff;
  background: color-mix(in srgb, var(--s2s-color-primary, #1677ff) 86%, #ffffff);
  border-color: color-mix(in srgb, var(--s2s-color-primary, #1677ff) 86%, #ffffff);
}

.kvp-panel {
  background: var(--s2s-color-surface, #141a2e);
  border: 1px solid var(--s2s-color-border, #232b45);
  border-radius: var(--s2s-radius-md, 10px);
  padding: 12px 14px;
  min-width: 0;
}

.kvp-panel__title {
  margin: 0 0 10px;
  font-size: 13px;
  font-weight: 600;
  color: var(--s2s-color-text, #e6e8f0);
}

.kvp-filters {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  padding: 10px 12px;
  background: var(--s2s-color-surface, #141a2e);
  border: 1px solid var(--s2s-color-border, #232b45);
  border-radius: var(--s2s-radius-md, 10px);
}

.kvp-filter {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.kvp-filter__label {
  font-size: 12px;
  color: var(--s2s-color-muted, #8b93a7);
  white-space: nowrap;
}

.kvp-filter__input {
  width: 210px;
  height: 28px;
  box-sizing: border-box;
  padding: 5px 8px;
  font-size: 12px;
  line-height: 1.3;
  color: #e2e8f0;
  background-color: rgba(17, 24, 39, 0.85);
  border: 1px solid rgba(148, 163, 184, 0.25);
  border-radius: 4px;
}

.kvp-filter__input::placeholder {
  color: var(--s2s-color-faint, #5b6478);
}

.kvp-filter__input:focus {
  outline: none;
  border-color: rgba(59, 130, 246, 0.8);
  box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.22);
}

.kvp-filter__type {
  width: 200px;
  flex: 0 0 auto;
}

.kvp-filter__buttons {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-left: auto;
}

.kvp-json {
  margin: 0;
  padding: 12px;
  max-height: 72vh;
  overflow: auto;
  background: var(--s2s-color-bg, #0b1020);
  border: 1px solid var(--s2s-color-border, #232b45);
  border-radius: var(--s2s-radius-sm, 6px);
  color: var(--s2s-color-text, #dbe2f2);
  font-family: var(--s2s-font-mono, ui-monospace, Consolas, 'Courier New', monospace);
  font-size: 11.5px;
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-word;
}

/* antd 抽屉暗色兜底（详情抽屉在本组件内）。 */
.kvp-page :deep(.ant-drawer-content) {
  background: var(--s2s-color-surface, #141a2e);
}

.kvp-page :deep(.ant-drawer-header) {
  background: var(--s2s-color-surface-2, #1a2138);
  border-bottom: 1px solid var(--s2s-color-border, #232b45);
}

.kvp-page :deep(.ant-drawer-title) {
  color: var(--s2s-color-text, #e6e8f0);
  font-size: 14px;
}

.kvp-page :deep(.ant-drawer-close) {
  color: var(--s2s-color-muted, #8b93a7);
}

.kvp-page :deep(.ant-empty-description) {
  color: var(--s2s-color-faint, #5b6478);
  font-size: 12px;
}
</style>
