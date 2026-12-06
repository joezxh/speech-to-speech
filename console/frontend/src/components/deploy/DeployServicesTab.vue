<template>
  <div class="card">
    <h3>{{ t('deploy.tab.services') }} <span class="hint">{{ t('deploy.machineLevel') }} · {{ t('deploy.servicesHint') }}</span></h3>

    <div class="tscroll">
      <table class="tbl">
        <thead>
          <tr>
            <th>{{ t('deploy.col.role') }}</th>
            <th>{{ t('deploy.col.node') }}</th>
            <th>{{ t('deploy.col.backend') }}</th>
            <th>{{ t('deploy.col.interface') }}</th>
            <th>{{ t('deploy.col.params') }}</th>
            <th>{{ t('deploy.col.model') }}</th>
            <th>{{ t('deploy.col.runtime') }}</th>
            <th>{{ t('deploy.col.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in rows"
            :key="row.nodeId"
            :class="{ attach: row.role === 'attach', sel: selectedId === row.nodeId }"
            @click="$emit('select', row.nodeId)"
          >
            <td><span class="tag" :class="row.role === 'trunk' ? 'accent' : ''">{{ row.role === 'trunk' ? t('deploy.trunk') : t('deploy.attach') }}</span></td>
            <td class="mono">{{ row.nodeId }}</td>
            <td class="mono">{{ row.backend || DASH }}</td>
            <td class="mono">{{ row.endpoint || DASH }}</td>
            <td>
              <span v-if="row.interfaceParams" class="tip" tabindex="0" role="tooltip">
                {{ paramSummary(row.interfaceParams) }}
                <span class="tip-box"><b>{{ t('deploy.col.params') }}</b><pre>{{ row.interfaceParams }}</pre></span>
              </span>
              <span v-else class="hint">{{ DASH }}</span>
            </td>
            <td class="mono">{{ row.modelName || DASH }}</td>
            <td>
              <span v-if="row.runtime || nodeStates[row.nodeId]" class="tag ok">{{ row.runtime || nodeStates[row.nodeId] }}</span>
              <span v-else class="hint">{{ t('deploy.runtimeNotInstantiated') }}</span>
            </td>
            <td>
              <button class="btn sm" @click="$emit('gotoEditor', row.nodeId)">{{ t('deploy.openNodeInEditor') }}</button>
              <button class="btn sm" @click="$emit('gotoParams', row.nodeId)">{{ t('deploy.viewParams') }}</button>
            </td>
          </tr>
          <tr v-if="!rows.length"><td colspan="8" class="hint">{{ DASH }}</td></tr>
        </tbody>
      </table>
    </div>

    <div class="rowline svc-pager" v-if="total > (pageSize || 0)">
      <button class="pager-arrow" type="button" :disabled="page <= 1" :aria-label="t('deploy.pager.prev')" @click="$emit('update:page', page - 1)">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 18 9 12l6-6" /></svg>
      </button>
      <span class="hint">{{ page }} / {{ totalPages }}</span>
      <button class="pager-arrow" type="button" :disabled="page >= totalPages" :aria-label="t('deploy.pager.next')" @click="$emit('update:page', page + 1)">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 18l6-6-6-6" /></svg>
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { DASH } from '@/utils/format'
import { useI18n } from 'vue-i18n'

export interface ServiceRow {
  nodeId: string
  role: 'trunk' | 'attach'
  backend?: string
  endpoint?: string
  interfaceParams?: string
  modelName?: string
  runtime?: string
}

const props = defineProps<{
  rows: ServiceRow[]
  nodeStates: Record<string, string>
  selectedId?: string
  page: number
  pageSize: number
  total: number
}>()
defineEmits<{
  (e: 'gotoEditor', nodeId: string): void
  (e: 'gotoParams', nodeId: string): void
  (e: 'select', nodeId: string): void
  (e: 'update:page', v: number): void
}>()
const { t } = useI18n()
void props

const totalPages = computed(() => {
  const size = props.pageSize || 1
  return Math.max(1, Math.ceil((props.total ?? 0) / size))
})

function paramSummary(raw: string): string {
  try {
    const parsed = JSON.parse(raw)
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return Object.keys(parsed).slice(0, 3).join(', ')
    }
  } catch { /* 非 JSON 直接截断显示 */ }
  return raw.length > 48 ? `${raw.slice(0, 48)}…` : raw
}
</script>

<style scoped lang="less">
tr.attach td {
  background: var(--s2s-color-surface-2);
}
tr.sel td {
  background: color-mix(in srgb, var(--s2s-color-primary) 14%, transparent);
}
tbody tr {
  cursor: pointer;
}
.legend {
  margin-top: 12px;
}
.svc-pager {
  justify-content: center;
  align-items: center;
  gap: 10px;
  margin-top: 12px;
}
.pager-arrow {
  inline-size: 28px;
  block-size: 28px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border-radius: 6px;
  border: 1px solid var(--s2s-color-border-subtle, rgba(255, 255, 255, 0.08));
  background: transparent;
  color: var(--s2s-color-text);
  cursor: pointer;

  svg {
    inline-size: 16px;
    block-size: 16px;
    fill: none;
    stroke: currentColor;
    stroke-width: 2;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  &:hover:not(:disabled) {
    color: var(--s2s-color-primary);
    border-color: var(--s2s-color-primary);
  }
  &:disabled {
    opacity: 0.35;
    cursor: not-allowed;
  }
}
.tip {
  position: relative;
  display: inline-block;
  max-inline-size: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: help;
  vertical-align: bottom;

  .tip-box {
    display: none;
    position: absolute;
    top: calc(100% + 6px);
    left: 0;
    z-index: 10;
    min-inline-size: 240px;
    max-inline-size: 420px;
    padding: 8px 10px;
    border-radius: 6px;
    background: var(--s2s-color-bg-elevated, rgba(0, 0, 0, 0.85));
    border: 1px solid var(--s2s-color-border-subtle, rgba(255, 255, 255, 0.08));
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.25);
    color: var(--s2s-color-text);
    white-space: normal;

    pre {
      margin: 6px 0 0;
      max-block-size: 240px;
      overflow: auto;
      font-size: 12px;
      line-height: 1.5;
      overflow-wrap: anywhere;
    }
  }
  &:hover .tip-box,
  &:focus-visible .tip-box {
    display: block;
  }
}
.hint {
  color: var(--s2s-color-faint);
  font-size: 12px;
  font-weight: 400;
}
</style>
