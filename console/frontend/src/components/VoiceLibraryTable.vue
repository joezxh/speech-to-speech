<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { VoiceRow } from '@/types/voice-library'
import { sourceText, statusText } from '@/utils/voice-text'

const { t } = useI18n()
const props = defineProps<{
  rows: (VoiceRow & { model?: string; external?: boolean })[]
  loading?: boolean
}>()

const emit = defineEmits<{
  audition: [row: VoiceRow]
  edit: [row: VoiceRow]
  duplicate: [row: VoiceRow]
  remove: [row: VoiceRow]
}>()

const STATUS_COLOR: Record<string, string> = {
  ready: 'green',
  precomputing: 'blue',
  failed: 'red',
  draft: 'default'
}

const columns = computed(() => [
  { title: t('voices.columns.name'), dataIndex: 'name', key: 'name' },
  { title: t('voices.columns.backend'), dataIndex: 'backend', key: 'backend', width: 140 },
  { title: t('voices.columns.source'), key: 'source', width: 96 },
  { title: t('voices.columns.model'), key: 'model', width: 160 },
  { title: t('voices.columns.language'), dataIndex: 'language', key: 'language', width: 140 },
  { title: t('voices.columns.status'), key: 'status', width: 140 },
  { title: t('voices.columns.usage'), key: 'usage', width: 180 },
  { title: t('voices.columns.actions'), key: 'actions', width: 260 }
])

/** 用量列：refCount（profile 引用数）+ usedBy.versionCount（已发布版本数）。 */
function usageText(row: Record<string, unknown>): string {
  const refCount = typeof row.refCount === 'number' ? row.refCount : 0
  const versions = (row.usedBy as { versions?: unknown } | undefined)?.versions
  const versionCount = typeof versions === 'number' ? versions : 0
  if (refCount === 0 && versionCount === 0) return '—'
  const parts: string[] = []
  if (refCount > 0) parts.push(`${refCount} ${t('voices.usage.draftSuffix').replace('{profiles}', '')}`)
  if (versionCount > 0) parts.push(t('voices.usage.versionCount', { count: versionCount }))
  return parts.join(' · ')
}

function progressOf(row: Record<string, unknown>): number | null {
  const precompute = row.precompute as { progress?: unknown } | undefined
  return typeof precompute?.progress === 'number' ? precompute.progress : null
}

function errorOf(row: Record<string, unknown>): string {
  const precompute = row.precompute as { errorCode?: unknown } | undefined
  return typeof precompute?.errorCode === 'string' ? precompute.errorCode : ''
}
</script>

<template>
  <a-table
    size="small"
    :data-source="props.rows"
    :columns="columns"
    :loading="loading"
    :pagination="false"
    row-key="id"
  >
    <template #bodyCell="{ column, record, index }">
      <!-- 音色名：原型 id 粗体 + external 橙色 tag -->
      <template v-if="column.key === 'name'">
        <b>{{ record.name }}</b>
        <a-tag v-if="record.external" color="orange" style="margin-left: 4px">{{ t('external') }}</a-tag>
      </template>

      <template v-else-if="column.key === 'source'">{{ sourceText(record.source) }}</template>

      <template v-else-if="column.key === 'model'">{{ record.model || record.backend }}</template>

      <template v-else-if="column.key === 'status'">
        <a-tag :color="STATUS_COLOR[String(record.status)] ?? 'default'">{{ statusText(record.status) }}</a-tag>
        <span v-if="progressOf(record) !== null" class="voice-table__progress">{{ progressOf(record) }}%</span>
        <a-tooltip v-if="errorOf(record)" :title="errorOf(record)">
          <span class="voice-table__error">{{ errorOf(record) }}</span>
        </a-tooltip>
      </template>

      <template v-else-if="column.key === 'usage'">{{ usageText(record) }}</template>

      <template v-else-if="column.key === 'actions'">
        <a-space size="small">
          <a-button
            type="link"
            size="small"
            :disabled="Number(record.audioSeconds ?? 0) <= 0"
            @click="emit('audition', props.rows[index])"
          >
            {{ t('voices.actions.audition') }}
          </a-button>
          <a-button type="link" size="small" @click="emit('duplicate', props.rows[index])">{{ t('voices.actions.duplicate') }}</a-button>
          <a-button type="link" size="small" danger @click="emit('remove', props.rows[index])">{{ t('voices.actions.remove') }}</a-button>
        </a-space>
      </template>
    </template>
  </a-table>
</template>

<style scoped lang="less">
.voice-table {
  &__progress {
    color: #4d7cff;
    font-size: 12px;
    margin-left: 6px;
  }

  &__error {
    color: #d4380d;
    font-size: 12px;
    margin-left: 6px;
    text-decoration: underline dotted;
  }
}
</style>
