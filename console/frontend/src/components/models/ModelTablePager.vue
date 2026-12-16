<script setup lang="ts">
import { useI18n } from 'vue-i18n'

const props = defineProps<{
  page: number
  pageSize: number
  total: number
  totalPages: number
  from: number
  to: number
}>()
const emit = defineEmits<{ (e: 'update:page', value: number): void }>()
const { t } = useI18n()

function go(value: number): void {
  if (value >= 1 && value <= props.totalPages) emit('update:page', value)
}
</script>

<template>
  <div class="mt-pager">
    <button class="mt-btn" data-action="page-prev" type="button" :disabled="page <= 1" @click="go(page - 1)">
      ‹ {{ t('models.pager.prev') }}
    </button>
    <span class="mt-faint">{{ t('models.pager.range', { from, to, total }) }}</span>
    <span class="mt-faint">{{ t('models.pager.size') }} {{ pageSize }}</span>
    <button class="mt-btn" data-action="page-next" type="button" :disabled="page >= totalPages" @click="go(page + 1)">
      {{ t('models.pager.next') }} ›
    </button>
  </div>
</template>

<style scoped>
.mt-pager { display: flex; align-items: center; justify-content: flex-end; gap: 10px; margin-top: 12px; }
</style>
