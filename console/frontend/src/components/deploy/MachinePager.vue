<template>
  <div class="card" style="padding: 10px 14px">
    <div class="chips">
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
    <div class="rowline pager" v-if="total > pageSize || pageSize === 0">
      <label class="hint">每页
        <select :value="effectivePageSize" @change="$emit('update:pageSize', Number(($event.target as HTMLSelectElement).value))">
          <option v-for="n in pageSizeOptions" :key="n" :value="n">{{ n }}</option>
        </select>
      </label>
      <span class="hint">共 {{ total }} 台</span>
      <button class="btn sm" :disabled="page <= 1" @click="$emit('update:page', page - 1)">‹ 上一页</button>
      <span class="hint">{{ page }} / {{ totalPages }}</span>
      <button class="btn sm" :disabled="page >= totalPages" @click="$emit('update:page', page + 1)">下一页 ›</button>
    </div>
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
  (e: 'update:pageSize', v: number): void
}>()

const { t } = useI18n()
const pageSizeOptions = [10, 20, 50]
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
.pager {
  margin-top: 6px;
}
.pager select {
  margin-left: 4px;
}
.hint {
  color: var(--s2s-color-faint);
  font-size: 12px;
  font-weight: 400;
}
</style>
