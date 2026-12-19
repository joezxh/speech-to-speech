<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { getVoice } from '@/api/voices'
import { AppError } from '@/api/client'
import ErrorBanner from '@/components/ErrorBanner.vue'
import PModal from '@/components/proto/PModal.vue'
import type { VoiceRow } from '@/types/voice-library'
import { sourceLabel, statusText } from '@/utils/voice-text'

const props = defineProps<{
  open: boolean
  voice: VoiceRow | null
}>()

const emit = defineEmits<{
  edit: [row: VoiceRow]
  'update:open': [open: boolean]
}>()

const { t } = useI18n()

const detail = ref<VoiceRow | null>(null)
const error = ref<AppError | null>(null)
const loading = ref(false)

watch(
  () => props.open,
  async (open) => {
    if (!open || !props.voice) {
      detail.value = null
      return
    }
    error.value = null
    loading.value = true
    try {
      detail.value = await getVoice(props.voice.id)
    } catch (caught) {
      detail.value = null
      error.value = caught instanceof AppError ? caught : new AppError('unknown', t('errors.load.voiceDetail'))
    } finally {
      loading.value = false
    }
  }
)

function close(): void {
  emit('update:open', false)
}

function onEdit(): void {
  if (detail.value) {
    emit('edit', detail.value)
    close()
  }
}

function formatDate(iso?: string): string {
  if (!iso) return '—'
  try {
    return new Date(iso).toLocaleString()
  } catch {
    return iso
  }
}

function usageSummary(row: VoiceRow): string {
  const refCount = row.refCount ?? 0
  const versions = row.usedBy?.versions ?? 0
  const profiles = row.usedBy?.profiles ?? []
  const parts: string[] = []
  if (refCount > 0) parts.push(`${refCount} ${t('voices.detail.refCount')}`)
  if (versions > 0) parts.push(`${versions} ${t('voices.detail.versionCount')}`)
  if (profiles.length > 0) parts.push(t('voices.detail.profiles', { list: profiles.join(', ') }))
  if (parts.length === 0) return t('voices.detail.notUsed')
  return parts.join(' · ')
}

const STATUS_COLOR: Record<string, string> = {
  ready: 'green',
  precomputing: 'blue',
  failed: 'red',
  draft: 'default'
}

/** 详情分节 */
const sections = computed(() => [
  {
    key: 'basic',
    title: t('voices.detail.sections.basic'),
    rows: [
      { label: t('voices.fields.name'), value: (d: VoiceRow) => d.name },
      { label: t('voices.fields.source'), value: (d: VoiceRow) => sourceLabel(d.source) },
      { label: t('voices.fields.isBuiltin'), value: (d: VoiceRow) => d.source === 'builtin' ? t('voices.detail.yes') : t('voices.detail.no') },
      { label: t('voices.fields.backend'), value: (d: VoiceRow) => d.backend },
      { label: t('voices.fields.model'), value: (d: VoiceRow) => d.modelId || '—' },
      { label: t('voices.fields.language'), value: (d: VoiceRow) => d.language || 'auto' },
      { label: t('voices.fields.status'), value: (d: VoiceRow) => statusText(d.status) },
      { label: t('voices.fields.id'), value: (d: VoiceRow) => d.id, mono: true },
    ]
  },
  {
    key: 'audio',
    title: t('voices.detail.sections.audio'),
    rows: [
      { label: t('voices.fields.audioSeconds'), value: (d: VoiceRow) => d.audioSeconds ? `${d.audioSeconds}s` : '—' },
      { label: t('voices.fields.hasAudio'), value: (d: VoiceRow) => d.hasAudio ? t('voices.detail.yes') : t('voices.detail.no') },
      { label: t('voices.fields.trimStartMs'), value: (d: VoiceRow) => d.trimStartMs != null ? `${d.trimStartMs} ms` : '—' },
      { label: t('voices.fields.trimEndMs'), value: (d: VoiceRow) => d.trimEndMs != null ? `${d.trimEndMs} ms` : '—' },
    ]
  },
  {
    key: 'content',
    title: t('voices.detail.sections.content'),
    rows: [
      { label: t('voices.fields.refText'), value: (d: VoiceRow) => d.refText || '—', multiline: true },
      { label: t('voices.fields.instruct'), value: (d: VoiceRow) => d.instruct || '—', multiline: true },
      { label: t('voices.fields.retentionDays'), value: (d: VoiceRow) => d.retentionDays != null ? `${d.retentionDays} ${t('voices.detail.days')}` : '—' },
    ]
  },
  {
    key: 'usage',
    title: t('voices.detail.sections.usage'),
    rows: [
      { label: t('voices.fields.refCount'), value: (d: VoiceRow) => String(d.refCount ?? 0) },
    ]
  },
  {
    key: 'meta',
    title: t('voices.detail.sections.meta'),
    rows: [
      { label: t('voices.fields.createdAt'), value: (d: VoiceRow) => formatDate(d.createdAt) },
      { label: t('voices.fields.createdBy'), value: (d: VoiceRow) => d.createdBy || '—' },
      { label: t('voices.fields.consentAckAt'), value: (d: VoiceRow) => formatDate(d.consentAckAt ?? undefined) },
    ]
  }
])
</script>

<template>
  <PModal :open="open" :title="t('voices.detail.title')" @close="close" :width="720">
    <ErrorBanner :error="error" />
    <a-spin :spinning="loading">
      <div v-if="detail" class="voice-detail">
        <!-- 顶部状态标签 -->
        <div class="voice-detail__header">
          <a-tag :color="STATUS_COLOR[detail.status] ?? 'default'">{{ statusText(detail.status) }}</a-tag>
          <a-tag>{{ sourceLabel(detail.source) }}</a-tag>
          <a-tag v-if="detail.source === 'builtin'" color="blue">{{ t('voices.picker.builtinTag') }}</a-tag>
          <a-tag color="blue">{{ detail.backend }}</a-tag>
          <a-tag v-if="detail.modelId" color="purple">{{ detail.modelId }}</a-tag>
        </div>

        <!-- 预计算进度（precomputing 状态才显示） -->
        <template v-if="detail.precompute">
          <div class="voice-detail__precompute">
            <div class="voice-detail__precompute-title">{{ t('voices.detail.precompute') }}</div>
            <a-progress
              :percent="detail.precompute.progress"
              :status="detail.status === 'failed' ? 'exception' : detail.status === 'ready' ? 'success' : 'active'"
              size="small"
            />
            <div v-if="detail.precompute.errorCode" class="voice-detail__precompute-error">
              {{ detail.precompute.errorCode }}
            </div>
          </div>
        </template>

        <!-- 分节字段 -->
        <section
          v-for="section in sections"
          :key="section.key"
          class="voice-detail__section"
        >
          <h4 class="voice-detail__section-title">{{ section.title }}</h4>
          <div
            v-for="row in section.rows"
            :key="row.label"
            class="voice-detail__field"
          >
            <span class="voice-detail__field-label">{{ row.label }}</span>
            <span
              class="voice-detail__field-value"
              :class="{
                'voice-detail__field-value--mono': (row as any).mono,
                'voice-detail__field-value--multi': (row as any).multiline
              }"
            >
              {{ row.value(detail) }}
            </span>
          </div>
        </section>

        <!-- 使用情况 summary -->
        <section class="voice-detail__section">
          <h4 class="voice-detail__section-title">{{ t('voices.detail.sections.usageSummary') }}</h4>
          <p class="voice-detail__usage">{{ usageSummary(detail) }}</p>
        </section>

        <div class="voice-detail__actions">
          <button type="button" class="btn" @click="close">{{ t('voices.detail.close') }}</button>
          <button type="button" class="btn primary" @click="onEdit">{{ t('voices.detail.goEdit') }}</button>
        </div>
      </div>
    </a-spin>
  </PModal>
</template>

<style scoped lang="less">
.btn {
  border: 1px solid var(--border);
  background: transparent;
  color: var(--text);
  border-radius: 4px;
  padding: 6px 14px;
  cursor: pointer;
}
.btn.primary { background: var(--accent); color: var(--surface); border-color: var(--accent); }
.btn:disabled { opacity: 0.5; cursor: not-allowed; }

.voice-detail {
  display: flex;
  flex-direction: column;
  gap: 16px;

  &__header {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  &__precompute {
    padding: 12px;
    border: 1px dashed var(--border);
    border-radius: 4px;
  }
  &__precompute-title {
    font-size: 12px;
    color: var(--s2s-color-faint, rgba(245,246,250,0.42));
    margin-bottom: 6px;
  }
  &__precompute-error {
    margin-top: 8px;
    color: #d4380d;
    font-size: 12px;
  }

  &__section {
    border-top: 1px solid var(--border, rgba(255,255,255,0.08));
    padding-top: 12px;

    &:first-of-type {
      border-top: none;
      padding-top: 0;
    }
  }
  &__section-title {
    margin: 0 0 8px;
    font-size: 12px;
    font-weight: 600;
    color: var(--s2s-color-faint, rgba(245,246,250,0.42));
    text-transform: uppercase;
    letter-spacing: 0.5px;
  }

  &__field {
    display: flex;
    gap: 12px;
    padding: 4px 0;
    font-size: 13px;
  }
  &__field-label {
    flex: 0 0 120px;
    color: var(--s2s-color-faint, rgba(245,246,250,0.42));
  }
  &__field-value {
    flex: 1;
    word-break: break-all;

    &--mono {
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 12px;
    }
    &--multi {
      white-space: pre-wrap;
      line-height: 1.5;
    }
  }

  &__usage {
    margin: 4px 0;
    font-size: 13px;
  }

  &__actions {
    display: flex;
    gap: 8px;
    justify-content: flex-end;
    margin-top: 8px;
  }
}
</style>
