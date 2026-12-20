<script setup lang="ts">
/**
 * 最近事件 / stats.last_probabilities 的概率条区。
 * 主四键 W/B/S/I 固定展示（有概率对象时），扩展四键 C/H/Y/T 仅在存在时出现。
 */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { KvProbeProbabilities } from '@/api/kvProbe'
import { formatProb } from './kvprobe-format'

interface ProbBar {
  key: string
  label: string
  value: number | undefined
  tone: string
  extended: boolean
}

const props = defineProps<{ probabilities: KvProbeProbabilities | null | undefined }>()
const { t } = useI18n()

const PRIMARY: Array<{ key: 'w' | 'b' | 's' | 'i'; labelKey: string; tone: string }> = [
  { key: 'w', labelKey: 'kvprobe.prob.w', tone: 'is-w' },
  { key: 'b', labelKey: 'kvprobe.prob.b', tone: 'is-b' },
  { key: 's', labelKey: 'kvprobe.prob.s', tone: 'is-s' },
  { key: 'i', labelKey: 'kvprobe.prob.i', tone: 'is-i' }
]

const EXTENDED: Array<{ key: 'c' | 'h' | 'y' | 't'; labelKey: string; tone: string }> = [
  { key: 'c', labelKey: 'kvprobe.prob.c', tone: 'is-c' },
  { key: 'h', labelKey: 'kvprobe.prob.h', tone: 'is-h' },
  { key: 'y', labelKey: 'kvprobe.prob.y', tone: 'is-y' },
  { key: 't', labelKey: 'kvprobe.prob.t', tone: 'is-t' }
]

function isFiniteNumber(v: unknown): v is number {
  return typeof v === 'number' && Number.isFinite(v)
}

const hasAny = computed(() => {
  const p = props.probabilities
  if (!p) return false
  return [...PRIMARY, ...EXTENDED].some(({ key }) => isFiniteNumber(p[key]))
})

const bars = computed<ProbBar[]>(() => {
  const p = props.probabilities
  if (!p) return []
  const primary: ProbBar[] = PRIMARY.map((d) => ({
    key: d.key,
    label: t(d.labelKey),
    value: isFiniteNumber(p[d.key]) ? (p[d.key] as number) : undefined,
    tone: d.tone,
    extended: false
  }))
  const extended: ProbBar[] = EXTENDED.filter((d) => isFiniteNumber(p[d.key])).map((d) => ({
    key: d.key,
    label: t(d.labelKey),
    value: p[d.key] as number,
    tone: d.tone,
    extended: true
  }))
  return [...primary, ...extended]
})

function widthPct(value: number | undefined): string {
  if (!isFiniteNumber(value)) return '0%'
  return `${Math.max(0, Math.min(1, value)) * 100}%`
}
</script>

<template>
  <div class="kvp-prob" data-testid="prob-bars">
    <p v-if="!hasAny" class="kvp-prob__empty">{{ t('kvprobe.prob.empty') }}</p>
    <div v-else class="kvp-prob__grid">
      <div v-for="bar in bars" :key="bar.key" class="kvp-prob__row" :data-extended="bar.extended || undefined">
        <span class="kvp-prob__label">
          <em class="kvp-prob__key kvp-mono">{{ bar.key.toUpperCase() }}</em>
          {{ bar.label }}
        </span>
        <div
          class="kvp-prob__track"
          role="progressbar"
          :aria-valuenow="bar.value ?? 0"
          aria-valuemin="0"
          aria-valuemax="1"
        >
          <div class="kvp-prob__fill" :class="bar.tone" :style="{ width: widthPct(bar.value) }" />
        </div>
        <span class="kvp-prob__num kvp-mono">{{ formatProb(bar.value) }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.kvp-prob__grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 8px 24px;
}

.kvp-prob__row {
  display: grid;
  grid-template-columns: 118px 1fr 44px;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.kvp-prob__row[data-extended='true'] {
  opacity: 0.92;
}

.kvp-prob__label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--s2s-color-text, #e6e8f0);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.kvp-prob__key {
  font-style: normal;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.4px;
  color: var(--s2s-color-muted, #8b93a7);
  border: 1px solid var(--s2s-color-border-strong, #2e3856);
  border-radius: 4px;
  padding: 1px 4px;
}

.kvp-prob__track {
  position: relative;
  height: 8px;
  border-radius: 999px;
  background: var(--s2s-color-bg, #0b1020);
  border: 1px solid var(--s2s-color-border, #232b45);
  overflow: hidden;
}

.kvp-prob__fill {
  position: absolute;
  inset: 0 auto 0 0;
  border-radius: 999px;
  transition: width 0.25s ease;
  min-width: 2px;
}

.kvp-prob__fill.is-w { background: var(--s2s-color-warning, #e8b339); }
.kvp-prob__fill.is-b { background: var(--s2s-color-cyan, #22d3ee); }
.kvp-prob__fill.is-s { background: var(--s2s-color-success, #35c48a); }
.kvp-prob__fill.is-i { background: var(--s2s-color-danger, #f0655c); }
.kvp-prob__fill.is-c { background: var(--s2s-color-accent, #5b8cff); }
.kvp-prob__fill.is-h { background: var(--s2s-color-purple, #a78bfa); }
.kvp-prob__fill.is-y { background: var(--s2s-color-orange, #f0a05c); }
.kvp-prob__fill.is-t { background: var(--s2s-color-primary, #1677ff); }

.kvp-prob__num {
  font-size: 12px;
  text-align: right;
  color: var(--s2s-color-text, #e6e8f0);
  font-variant-numeric: tabular-nums;
}

.kvp-prob__empty {
  margin: 4px 0;
  font-size: 12px;
  color: var(--s2s-color-faint, #5b6478);
}

.kvp-mono {
  font-family: var(--s2s-font-mono, ui-monospace, Consolas, 'Courier New', monospace);
}
</style>
