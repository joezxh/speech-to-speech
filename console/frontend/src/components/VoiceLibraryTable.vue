<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { VoiceRow } from '@/types/voice-library'
import { sourceText, statusText } from '@/utils/voice-text'

const { t } = useI18n()
const props = defineProps<{
  rows: (VoiceRow & { external?: boolean })[]
  loading?: boolean
}>()

const emit = defineEmits<{
  view: [row: VoiceRow]
  audition: [row: VoiceRow]
  edit: [row: VoiceRow]
  duplicate: [row: VoiceRow]
  retry: [row: VoiceRow]
  remove: [row: VoiceRow]
}>()

const STATUS_COLOR: Record<string, string> = {
  ready: 'green',
  precomputing: 'blue',
  failed: 'red',
  draft: 'default'
}

/** 有参考音频（任何状态，含 failed）都能回放；内置音色没有音频，由后端现场合成示例。 */
function canAudition(row: VoiceRow): boolean {
  if (row.source === 'builtin') return true
  return row.hasAudio === true || Number(row.audioSeconds ?? 0) > 0
}

const columns = computed(() => [
  { title: t('voices.columns.model'), key: 'model', width: 160 },
  { title: t('voices.columns.name'), dataIndex: 'name', key: 'name' },
  { title: t('voices.columns.source'), key: 'source', width: 96 },
  { title: t('voices.columns.language'), dataIndex: 'language', key: 'language', width: 100 },
  { title: t('voices.columns.duration'), key: 'duration', width: 110 },
  { title: t('voices.columns.status'), key: 'status', width: 140 },
  { title: t('voices.columns.actions'), key: 'actions', width: 340 }
])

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
        <a-tag v-if="record.source === 'builtin'" color="blue" style="margin-left: 4px">{{ t('voices.picker.builtinTag') }}</a-tag>
        <a-tag v-if="record.external" color="orange" style="margin-left: 4px">{{ t('external') }}</a-tag>
      </template>

      <template v-else-if="column.key === 'source'">{{ sourceText(record.source) }}</template>

      <template v-else-if="column.key === 'model'">{{ record.model || record.backend }}</template>

      <template v-else-if="column.key === 'duration'">
        <span v-if="record.audioSeconds">{{ record.audioSeconds }}s</span>
        <span v-else class="voice-table__faint">—</span>
      </template>

      <template v-else-if="column.key === 'status'">
        <a-tag :color="STATUS_COLOR[String(record.status)] ?? 'default'">{{ statusText(record.status) }}</a-tag>
        <span v-if="progressOf(record) !== null" class="voice-table__progress">{{ progressOf(record) }}%</span>
        <a-tooltip v-if="errorOf(record)" :title="errorOf(record)">
          <span class="voice-table__error">{{ errorOf(record) }}</span>
        </a-tooltip>
      </template>

      <template v-else-if="column.key === 'actions'">
        <a-space size="small">
          <a-button type="link" size="small" @click="emit('view', props.rows[index])">{{ t('voices.actions.view') }}</a-button>
          <a-button
            type="link"
            size="small"
            :disabled="!canAudition(record)"
            @click="emit('audition', props.rows[index])"
          >
            {{ t('voices.actions.audition') }}
          </a-button>
          <a-button type="link" size="small" @click="emit('edit', props.rows[index])">{{ t('voices.actions.edit') }}</a-button>
          <a-button type="link" size="small" @click="emit('duplicate', props.rows[index])">{{ t('voices.actions.duplicate') }}</a-button>
          <a-button
            v-if="record.status === 'failed'"
            type="link"
            size="small"
            @click="emit('retry', props.rows[index])"
          >{{ t('voices.actions.retry') }}</a-button>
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

  &__faint {
    color: var(--s2s-color-faint, rgba(245,246,250,0.42));
  }
}
</style>
