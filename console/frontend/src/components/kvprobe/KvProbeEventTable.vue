<script setup lang="ts">
/**
 * KV 探测事件表：时间 / session / 类型 / 决策 / 置信度 / probe_ms / LCP / 概率摘要 / 操作。
 * 服务端分页：表格自身分页器关闭，底部用项目约定的 LabelledSelect + 原生按钮组，
 * 避免 antd 内置分页暗色弹层与原生 select 风格不一致（D7）。
 */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { TableColumnsType } from 'ant-design-vue'

import type { KvProbeEvent, KvProbeLcp, KvProbeProbabilities } from '@/api/kvProbe'
import LabelledSelect from '@/components/deploy/LabelledSelect.vue'
import {
  decisionTagColor,
  eventTagColor,
  formatKvEventTime,
  formatPercent,
  formatMs,
  probSummary
} from './kvprobe-format'

const props = defineProps<{
  events: KvProbeEvent[]
  loading?: boolean
  total: number
  page: number
  pageSize: number
}>()

const emit = defineEmits<{
  (e: 'page-change', page: number, pageSize: number): void
  (e: 'detail', event: KvProbeEvent): void
}>()

const { t } = useI18n()

const PAGE_SIZES = [20, 50, 100]

const columns = computed<TableColumnsType<KvProbeEvent>>(() => [
  { key: 'time', title: t('kvprobe.col.time'), width: 112 },
  { key: 'session', title: t('kvprobe.col.session'), width: 168, ellipsis: true },
  { key: 'event_type', title: t('kvprobe.col.type'), width: 132 },
  { key: 'decision', title: t('kvprobe.col.decision'), width: 128 },
  { key: 'confidence', title: t('kvprobe.col.confidence'), width: 84 },
  { key: 'probe_ms', title: t('kvprobe.col.probeMs'), width: 96 },
  { key: 'lcp', title: t('kvprobe.col.lcp'), width: 118 },
  { key: 'probabilities', title: t('kvprobe.col.probs'), width: 208 },
  { key: 'ops', title: t('kvprobe.col.ops'), width: 72, fixed: 'right' }
])

function rowKey(record: KvProbeEvent): string {
  if (record.id !== undefined && record.id !== null) return String(record.id)
  // 无 id 的实时 ring 事件：用业务字段组合稳定键（避免使用已废弃的 rowKey index 参数）。
  return [
    record.event_type ?? 'evt',
    record.ts ?? record.created_at ?? '',
    record.session_id ?? '',
    record.turn_id ?? ''
  ].join('-')
}

function eventTypeLabel(value: string | undefined): string {
  if (!value) return '—'
  const known = ['partial_probe', 'final_probe', 'decision', 'error', 'lcp_invalidate', 'overlap_probe']
  return known.includes(value) ? t(`kvprobe.eventType.${value}`) : value
}

function decisionLabel(value: string | null | undefined): string {
  if (!value) return '—'
  const known = ['WAIT', 'BACKCHANNEL', 'SPEAK', 'INTERRUPT', 'CONTINUE', 'YIELD']
  return known.includes(value) ? t(`kvprobe.decision.${value}`) : value
}

/** 概率分布：引擎事件顶层 probabilities，或历史行 payload 内的原始 probabilities。 */
function eventProbabilities(record: KvProbeEvent): KvProbeProbabilities | null {
  if (record.probabilities && Object.keys(record.probabilities).length > 0) {
    return record.probabilities
  }
  const fromPayload = record.payload?.probabilities
  if (fromPayload && typeof fromPayload === 'object') {
    return fromPayload as unknown as KvProbeProbabilities
  }
  return null
}

/**
 * LCP 差分按来源优先级读取：W6 扁平化列（lcp_kept/lcp_tail/n_reused）→
 * 引擎嵌套 lcp 块（kept_tokens/tail_tokens）→ payload.lcp 原始块。
 */
function lcpText(record: KvProbeEvent): string {
  const nested: KvProbeLcp | null =
    record.lcp ??
    ((record.payload?.lcp && typeof record.payload.lcp === 'object'
      ? record.payload.lcp
      : null) as KvProbeLcp | null)
  const kept =
    record.lcp_kept ?? nested?.kept_tokens ?? (nested?.kept as number | undefined) ?? null
  const tail =
    record.lcp_tail ?? nested?.tail_tokens ?? (nested?.tail as number | undefined) ?? null
  if (kept === null && tail === null) {
    const reused = record.n_reused ?? nested?.n_reused
    if (typeof reused === 'number') return `reuse ${reused}`
    return nested?.fully_hit === undefined ? '—' : nested.fully_hit ? 'full hit' : 'miss'
  }
  return `${kept ?? 0}/${tail ?? 0}`
}

function onPageSizeChange(value: string | number | null): void {
  const size = Number(value)
  if (!Number.isFinite(size) || size <= 0) return
  emit('page-change', 1, size)
}

function prevPage(): void {
  if (props.page > 1) emit('page-change', props.page - 1, props.pageSize)
}

function nextPage(): void {
  if (props.page * props.pageSize < props.total) emit('page-change', props.page + 1, props.pageSize)
}
</script>

<template>
  <section class="kvp-table-card" data-testid="event-table">
    <a-table
      :columns="columns"
      :data-source="events"
      :loading="loading"
      :pagination="false"
      :row-key="rowKey"
      size="small"
      :scroll="{ x: 1216 }"
    >
      <template #bodyCell="{ column, record }">
        <span v-if="column.key === 'time'" class="kvp-mono kvp-cell-time">
          {{ formatKvEventTime(record) }}
        </span>

        <a-tooltip v-else-if="column.key === 'session'" :title="record.session_id || '—'">
          <span class="kvp-cell-ellipsis kvp-mono">{{ record.session_id || '—' }}</span>
        </a-tooltip>

        <a-tag v-else-if="column.key === 'event_type'" :color="eventTagColor(record.event_type)">
          {{ eventTypeLabel(record.event_type) }}
        </a-tag>

        <a-tag v-else-if="column.key === 'decision'" :color="decisionTagColor(record.decision)">
          {{ decisionLabel(record.decision) }}
        </a-tag>

        <span v-else-if="column.key === 'confidence'" class="kvp-mono">
          {{ formatPercent(record.confidence, 1) }}
        </span>

        <span v-else-if="column.key === 'probe_ms'" class="kvp-mono">
          {{ formatMs(record.probe_ms) }}
        </span>

        <span
          v-else-if="column.key === 'lcp'"
          class="kvp-mono kvp-cell-lcp"
          :title="record.lcp ? JSON.stringify(record.lcp) : ''"
        >
          {{ lcpText(record) }}
        </span>

        <span v-else-if="column.key === 'probabilities'" class="kvp-mono kvp-cell-probs">
          {{ probSummary(eventProbabilities(record)) }}
        </span>

        <a-button
          v-else-if="column.key === 'ops'"
          type="link"
          size="small"
          class="kvp-detail-btn"
          @click="emit('detail', record as KvProbeEvent)"
        >
          {{ t('kvprobe.col.detail') }}
        </a-button>
      </template>
    </a-table>

    <footer class="kvp-pager">
      <span class="kvp-pager__total">{{ t('kvprobe.pager.total', { total }) }}</span>
      <div class="kvp-pager__controls">
        <span class="kvp-pager__size-label">{{ t('kvprobe.pager.size') }}</span>
        <LabelledSelect
          class="kvp-pager__size"
          :model-value="pageSize"
          :options="PAGE_SIZES"
          :show-null="false"
          @update:model-value="onPageSizeChange"
        />
        <button type="button" class="kvp-page-btn" :disabled="page <= 1" @click="prevPage">
          {{ t('kvprobe.pager.prev') }}
        </button>
        <span class="kvp-pager__current kvp-mono">{{ page }}</span>
        <button
          type="button"
          class="kvp-page-btn"
          :disabled="page * pageSize >= total"
          @click="nextPage"
        >
          {{ t('kvprobe.pager.next') }}
        </button>
      </div>
    </footer>
  </section>
</template>

<style scoped>
.kvp-table-card {
  background: var(--s2s-color-surface, #141a2e);
  border: 1px solid var(--s2s-color-border, #232b45);
  border-radius: var(--s2s-radius-md, 10px);
  padding: 10px 12px 8px;
  min-width: 0;
}

.kvp-cell-time {
  font-size: 12px;
  color: var(--s2s-color-muted, #8b93a7);
  white-space: nowrap;
}

.kvp-cell-ellipsis {
  display: inline-block;
  max-width: 150px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  color: var(--s2s-color-text, #e6e8f0);
  vertical-align: bottom;
}

.kvp-cell-lcp {
  font-size: 12px;
  color: var(--s2s-color-cyan, #22d3ee);
  white-space: nowrap;
}

.kvp-cell-probs {
  font-size: 11.5px;
  color: var(--s2s-color-muted, #aab2c8);
  white-space: nowrap;
}

.kvp-detail-btn {
  padding-inline: 4px;
  height: auto;
  font-size: 12px;
}

.kvp-pager {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-top: 10px;
  flex-wrap: wrap;
}

.kvp-pager__total {
  font-size: 12px;
  color: var(--s2s-color-muted, #8b93a7);
}

.kvp-pager__controls {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}

.kvp-pager__size-label {
  font-size: 12px;
  color: var(--s2s-color-muted, #8b93a7);
}

.kvp-pager__size {
  width: 88px;
}

.kvp-pager__size :deep(select.inp) {
  height: 28px;
  font-size: 12px;
  padding-block: 0;
}

.kvp-page-btn {
  height: 28px;
  padding: 0 10px;
  font-size: 12px;
  color: var(--s2s-color-text, #e6e8f0);
  background: var(--s2s-color-surface-2, #1a2138);
  border: 1px solid var(--s2s-color-border-strong, #2e3856);
  border-radius: var(--s2s-radius-sm, 6px);
  cursor: pointer;
  transition: border-color 0.15s ease, color 0.15s ease;
}

.kvp-page-btn:hover:not(:disabled) {
  border-color: var(--s2s-color-accent, #5b8cff);
  color: var(--s2s-color-accent, #5b8cff);
}

.kvp-page-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.kvp-pager__current {
  min-width: 20px;
  text-align: center;
  font-size: 12px;
  color: var(--s2s-color-text, #e6e8f0);
}

.kvp-mono {
  font-family: var(--s2s-font-mono, ui-monospace, Consolas, 'Courier New', monospace);
  font-variant-numeric: tabular-nums;
}

/* 暗色下让 antd 表格本体与悬浮/边框沿用 token，避免默认亮底。 */
.kvp-table-card :deep(.ant-table) {
  background: transparent;
  color: var(--s2s-color-text, #e6e8f0);
}

.kvp-table-card :deep(.ant-table-thead > tr > th) {
  background: var(--s2s-color-surface-2, #1a2138);
  color: var(--s2s-color-muted, #aab2c8);
  border-bottom: 1px solid var(--s2s-color-border-strong, #2e3856);
  font-size: 12px;
  font-weight: 600;
}

.kvp-table-card :deep(.ant-table-tbody > tr > td) {
  border-bottom: 1px solid var(--s2s-color-border, #232b45);
  font-size: 12px;
}

.kvp-table-card :deep(.ant-table-tbody > tr.ant-table-row:hover > td) {
  background: color-mix(in srgb, var(--s2s-color-accent, #5b8cff) 9%, transparent);
}

.kvp-table-card :deep(.ant-table-cell-fix-right) {
  background: var(--s2s-color-surface, #141a2e);
}

.kvp-table-card :deep(.ant-table-tbody > tr.ant-table-row:hover .ant-table-cell-fix-right) {
  background: color-mix(in srgb, var(--s2s-color-accent, #5b8cff) 12%, var(--s2s-color-surface, #141a2e));
}

.kvp-table-card :deep(.ant-spin-dot-item) {
  background: var(--s2s-color-accent, #5b8cff);
}

.kvp-table-card :deep(.ant-empty-description) {
  color: var(--s2s-color-faint, #5b6478);
  font-size: 12px;
}
</style>
