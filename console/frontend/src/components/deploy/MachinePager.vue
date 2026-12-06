<template>
  <div class="card pager-panel">
    <button
      class="pager-arrow"
      type="button"
      :disabled="page <= 1"
      :aria-label="t('deploy.pager.prev')"
      :title="t('deploy.pager.prev')"
      @click="$emit('update:page', page - 1)"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 18 9 12l6-6" /></svg>
    </button>

    <div class="chips machine-chips">
      <button
        v-for="item in items"
        :key="item.machineId"
        class="chip"
        :class="{ active: item.machineId === selectedId }"
        @click="$emit('update:selectedId', item.machineId)"
      >
        <span class="dot" :class="dotState(item.state)"></span><b>{{ item.machineId }}</b>
        <small class="hint">{{ t(`templates.platform.${item.platform || 'gpu'}`) }}</small>
      </button>
      <span v-if="!items.length" class="hint">{{ DASH }}</span>
    </div>

    <button
      class="pager-arrow"
      type="button"
      :disabled="page >= totalPages"
      :aria-label="t('deploy.pager.next')"
      :title="t('deploy.pager.next')"
      @click="$emit('update:page', page + 1)"
    >
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 18l6-6-6-6" /></svg>
    </button>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { DASH } from '@/utils/format'

export interface MachineItem {
  machineId: string
  state: 'ok' | 'draining' | 'bad' | string
  platform?: string
}

const props = defineProps<{
  items: MachineItem[]
  total: number
  page: number
  pageSize: number
  selectedId: string
}>()
defineEmits<{
  (e: 'update:selectedId', v: string): void
  (e: 'update:page', v: number): void
}>()

const { t } = useI18n()
const effectivePageSize = computed(() => (props.pageSize === 0 ? 20 : props.pageSize))
const totalPages = computed(() =>
  props.total === 0 ? 1 : Math.max(1, Math.ceil(props.total / effectivePageSize.value))
)
function dotState(state: string): string {
  if (state === 'ok') return 'ok'
  if (state === 'draining' || state === 'warn') return 'warn'
  return 'bad'
}
</script>

<style scoped lang="less">
.pager-panel {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
}
.machine-chips {
  flex: 1 1 auto;
  min-inline-size: 0;
}
.pager-arrow {
  flex: 0 0 28px;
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
.hint {
  color: var(--s2s-color-faint);
  font-size: 12px;
  font-weight: 400;
}
</style>
