<template>
  <div class="machine-pager card">
    <div class="chip-row">
      <button
        v-for="item in items"
        :key="item.machineId"
        class="chip"
        :class="{ active: item.machineId === selectedId }"
        @click="$emit('update:selectedId', item.machineId)"
      >
        <PDot :state="item.state === 'ok' ? 'ok' : item.state === 'draining' ? 'draining' : 'bad'" />
        {{ item.machineId }}
        <small class="hint">{{ t(`templates.platform.${item.platform || 'gpu'}`) }}</small>
      </button>
      <span v-if="!items.length" class="hint">——</span>
    </div>
    <div class="pager-row" v-if="total > pageSize || pageSize === 0">
      <label class="hint">每页
        <select :value="effectivePageSize" @change="$emit('update:pageSize', Number(($event.target as HTMLSelectElement).value))">
          <option v-for="n in [10, 20, 50]" :key="n" :value="n">{{ n }}</option>
        </select>
      </label>
      <span class="hint">共 {{ total }} 台</span>
      <button class="link" :disabled="page <= 1" @click="$emit('update:page', page - 1)">‹ 上一页</button>
      <span class="hint">{{ page }} / {{ totalPages }}</span>
      <button class="link" :disabled="page >= totalPages" @click="$emit('update:page', page + 1)">下一页 ›</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import PDot from '@/components/proto/PDot.vue'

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
const effectivePageSize = computed(() => (props.pageSize === 0 ? 20 : props.pageSize))
const totalPages = computed(() =>
  props.total === 0 ? 1 : Math.max(1, Math.ceil(props.total / effectivePageSize.value))
)
</script>

<style scoped lang="less">
.machine-pager { padding: 12px 16px; }
.chip-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.pager-row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-top: 10px; }
.pager-row label select { margin-left: 4px; }
</style>
