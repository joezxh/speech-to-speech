<script setup lang="ts">
/**
 * W7 统计卡行：事件总数 / LCP 命中率 / P50 / P95 / 错误数 / 最近决策。
 * 纯展示组件，数据全部来自 props；null 指标统一显示破折号。
 */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { KvProbeStats } from '@/api/kvProbe'
import { decisionTagColor, formatMs, formatPercent } from './kvprobe-format'

const props = defineProps<{
  stats: KvProbeStats | null
  /** 最近一条事件的置信度（0–1），由视图从 events 首行透传；缺失时回退到概率分布。 */
  lastConfidence?: number | null
}>()

const { t } = useI18n()

const DECISION_KEYS = ['WAIT', 'BACKCHANNEL', 'SPEAK', 'INTERRUPT', 'CONTINUE', 'YIELD'] as const

const total = computed(() => props.stats?.total_count ?? 0)
const hitRate = computed(() => formatPercent(props.stats?.lcp_hit_rate ?? null, 1))
const p50 = computed(() => formatMs(props.stats?.probe_ms_p50 ?? null))
const p95 = computed(() => formatMs(props.stats?.probe_ms_p95 ?? null))
const errors = computed(() => props.stats?.error_count ?? 0)
const decision = computed(() => props.stats?.last_decision ?? null)

const confidence = computed<number | null>(() => {
  if (typeof props.lastConfidence === 'number' && Number.isFinite(props.lastConfidence)) {
    return props.lastConfidence
  }
  const d = decision.value
  const probs = props.stats?.last_probabilities
  if (d && probs) {
    const key = ({ WAIT: 'w', BACKCHANNEL: 'b', SPEAK: 's', INTERRUPT: 'i', CONTINUE: 'c', YIELD: 'y' } as const)[
      d as 'WAIT' | 'BACKCHANNEL' | 'SPEAK' | 'INTERRUPT' | 'CONTINUE' | 'YIELD'
    ]
    const v = key ? probs[key] : undefined
    if (typeof v === 'number' && Number.isFinite(v)) return v
  }
  return null
})

function decisionLabel(value: string): string {
  return (DECISION_KEYS as readonly string[]).includes(value) ? t(`kvprobe.decision.${value}`) : value
}
</script>

<template>
  <div class="kvp-stats">
    <article class="kvp-stat" data-testid="stat-total">
      <span class="kvp-stat__label">{{ t('kvprobe.stat.total') }}</span>
      <span class="kvp-stat__value kvp-mono">{{ total }}</span>
    </article>

    <article class="kvp-stat" data-testid="stat-lcp">
      <span class="kvp-stat__label">{{ t('kvprobe.stat.lcpHitRate') }}</span>
      <span class="kvp-stat__value kvp-mono" :class="{ 'is-empty': hitRate === '—' }">{{ hitRate }}</span>
    </article>

    <article class="kvp-stat" data-testid="stat-p50">
      <span class="kvp-stat__label">{{ t('kvprobe.stat.p50') }}</span>
      <span class="kvp-stat__value kvp-mono" :class="{ 'is-empty': p50 === '—' }">{{ p50 }}</span>
    </article>

    <article class="kvp-stat" data-testid="stat-p95">
      <span class="kvp-stat__label">{{ t('kvprobe.stat.p95') }}</span>
      <span class="kvp-stat__value kvp-mono" :class="{ 'is-empty': p95 === '—' }">{{ p95 }}</span>
    </article>

    <article class="kvp-stat" data-testid="stat-errors" :class="{ 'kvp-stat--danger': errors > 0 }">
      <span class="kvp-stat__label">{{ t('kvprobe.stat.errors') }}</span>
      <span class="kvp-stat__value kvp-mono">{{ errors }}</span>
    </article>

    <article class="kvp-stat kvp-stat--decision" data-testid="stat-decision">
      <span class="kvp-stat__label">{{ t('kvprobe.stat.lastDecision') }}</span>
      <span class="kvp-stat__decision-row">
        <a-tag v-if="decision" :color="decisionTagColor(decision)" class="kvp-decision-tag">
          {{ decisionLabel(decision) }}
          <em class="kvp-decision-tag__raw">{{ decision }}</em>
        </a-tag>
        <span v-else class="kvp-stat__empty">{{ t('kvprobe.stat.noDecision') }}</span>
        <span
          v-if="confidence !== null"
          class="kvp-stat__conf kvp-mono"
          :title="t('kvprobe.stat.confidence')"
        >{{ formatPercent(confidence, 0) }}</span>
      </span>
    </article>
  </div>
</template>

<style scoped>
.kvp-stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(158px, 1fr));
  gap: 12px;
}

.kvp-stat {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 14px;
  background: var(--s2s-color-surface-2, #1a2138);
  border: 1px solid var(--s2s-color-border, #232b45);
  border-radius: var(--s2s-radius-md, 10px);
  min-width: 0;
}

.kvp-stat--danger {
  border-color: color-mix(in srgb, var(--s2s-color-danger, #f0655c) 55%, var(--s2s-color-border, #232b45));
}

.kvp-stat__label {
  font-size: 12px;
  line-height: 1.3;
  color: var(--s2s-color-muted, #8b93a7);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.kvp-stat__value {
  font-size: 22px;
  font-weight: 650;
  line-height: 1.15;
  color: var(--s2s-color-text, #e6e8f0);
}

.kvp-stat__value.is-empty,
.kvp-stat__empty {
  color: var(--s2s-color-faint, #5b6478);
}

.kvp-stat--danger .kvp-stat__value {
  color: var(--s2s-color-danger, #f0655c);
}

.kvp-stat__decision-row {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 26px;
  flex-wrap: wrap;
}

.kvp-decision-tag {
  margin-inline-end: 0;
  font-size: 12px;
  line-height: 18px;
  padding: 0 8px;
  white-space: nowrap;
}

.kvp-decision-tag__raw {
  font-style: normal;
  opacity: 0.72;
  margin-left: 4px;
  font-family: var(--s2s-font-mono, ui-monospace, Consolas, monospace);
  font-size: 11px;
}

.kvp-stat__conf {
  font-size: 13px;
  font-weight: 600;
  color: var(--s2s-color-accent, #5b8cff);
}

.kvp-mono {
  font-family: var(--s2s-font-mono, ui-monospace, Consolas, 'Courier New', monospace);
  font-variant-numeric: tabular-nums;
}
</style>
