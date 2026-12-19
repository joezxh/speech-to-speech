<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { getVoice } from '@/api/voices'
import { AppError } from '@/api/client'
import ErrorBanner from '@/components/ErrorBanner.vue'
import PModal from '@/components/proto/PModal.vue'
import VoiceAudition from '@/components/VoiceAudition.vue'
import { useLanguageOptions } from '@/composables/useMetadataDictionary'
import { useVoicesStore } from '@/stores/voices'
import type { UpdateVoiceForm, VoiceRow, VoiceSource } from '@/types/voice-library'
import { sourceLabel } from '@/utils/voice-text'
import { toWav } from '@/utils/wav'

const props = defineProps<{
  open: boolean
  voice: VoiceRow | null
}>()

const emit = defineEmits<{
  updated: [voice: VoiceRow]
  'update:open': [open: boolean]
}>()

const store = useVoicesStore()
const { t, locale } = useI18n()

const detail = ref<VoiceRow | null>(null)
const name = ref('')
const refText = ref('')
const instruct = ref('')
const retentionDays = ref(30)
const audio = ref<Blob | null>(null)
const audioUrl = ref('')
const durationMs = ref(0)
const trimStartMs = ref(0)
const trimEndMs = ref(0)
const recording = ref(false)
const error = ref<AppError | null>(null)
const loading = ref(false)
let recorder: MediaRecorder | null = null
let recorderChunks: Blob[] = []

/** 来源 / 后端在创建后不可变，仅展示。 */
const source = computed<VoiceSource>(() => props.voice?.source ?? 'builtin')
const backend = computed(() => props.voice?.backend ?? '')
const isClone = computed(() => source.value === 'clone')
const isDesign = computed(() => source.value === 'design')

const STATUS_COLOR: Record<string, string> = {
  ready: 'green',
  precomputing: 'blue',
  failed: 'red',
  draft: 'default'
}

function formatDate(iso?: string): string {
  if (!iso) return '—'
  try { return new Date(iso).toLocaleString() } catch { return iso }
}

/** 只读元信息行（表格状：label + value） */
const metaFields = computed(() => {
  if (!detail.value) return []
  const d = detail.value
  return [
    { label: t('voices.fields.id'), value: d.id, mono: true },
    { label: t('voices.fields.status'), value: d.status },
    { label: t('voices.fields.backend'), value: d.backend },
    { label: t('voices.fields.source'), value: sourceLabel(d.source) },
    { label: t('voices.fields.isBuiltin'), value: d.source === 'builtin' ? t('voices.detail.yes') : t('voices.detail.no') },
    { label: t('voices.fields.createdAt'), value: formatDate(d.createdAt) },
    { label: t('voices.fields.createdBy'), value: d.createdBy || '—' },
    { label: t('voices.fields.refCount'), value: String(d.refCount ?? 0) },
    { label: t('voices.fields.audioSeconds'), value: d.audioSeconds ? `${d.audioSeconds}s` : '—' },
  ]
})

/** 内置音色的可选模型（= 该后端注册的内置音色名）；默认前 10 个，输入即过滤。 */
const builtinVoices = computed(
  () => store.catalogued.find((item) => item.backend === backend.value)?.builtinVoices ?? []
)
const modelQuery = ref('')
const builtinOptions = computed(() => {
  const keyword = modelQuery.value.trim().toLowerCase()
  const list = keyword
    ? builtinVoices.value.filter((voice) => voice.toLowerCase().includes(keyword))
    : builtinVoices.value.slice(0, 10)
  return list.map((voice) => ({ value: voice, label: voice }))
})

/** 可绑定的语音模型（模型注册表 kind=tts）：默认前 10 个，输入即过滤。 */
const modelId = ref('')
const modelSearch = ref('')
const modelOptions = computed(() => {
  const keyword = modelSearch.value.trim().toLowerCase()
  const matched = keyword
    ? store.models.filter((item) => `${item.name} ${item.modelId}`.toLowerCase().includes(keyword))
    : store.models
  return (keyword ? matched : matched.slice(0, 10)).map((item) => ({ value: item.modelId, label: item.name }))
})

/** 音色语言，落库到 `language`。 */
const language = ref('auto')
const languageOptions = useLanguageOptions(
  () => ['auto', 'zh', 'en', 'ja', 'ko'].map((code) => ({ value: code, label: t(`voices.language.${code}`) })),
  () => String(locale.value),
)

const canSave = computed(() => {
  if (!detail.value) return false
  if (name.value.trim().length === 0) return false
  if (isClone.value && refText.value.trim().length === 0) return false
  if (isDesign.value && instruct.value.trim().length === 0) return false
  return true
})

watch(
  () => props.open,
  async (open) => {
    if (!open || !props.voice) {
      detail.value = null
      return
    }
    error.value = null
    loading.value = true
    clearAudio()
    try {
      // 列表行缺详情字段（refText / instruct / trim…），先拉详情回填。
      const row = await getVoice(props.voice.id)
      detail.value = row
      name.value = row.name
      modelId.value = row.modelId ?? ''
      modelSearch.value = ''
      language.value = row.language || 'auto'
      modelQuery.value = ''
      refText.value = row.refText ?? ''
      instruct.value = row.instruct ?? ''
      retentionDays.value = row.retentionDays ?? 30
      trimStartMs.value = row.trimStartMs ?? 0
      trimEndMs.value = row.trimEndMs ?? 0
    } catch (caught) {
      detail.value = null
      error.value = caught instanceof AppError ? caught : new AppError('unknown', t('errors.load.voiceDetail'))
    } finally {
      loading.value = false
    }
  }
)

function clearAudio(): void {
  if (audioUrl.value) URL.revokeObjectURL(audioUrl.value)
  audio.value = null
  audioUrl.value = ''
  durationMs.value = 0
  trimStartMs.value = 0
  trimEndMs.value = 0
}

function onPick(file: File): boolean {
  clearAudio()
  audio.value = file
  audioUrl.value = URL.createObjectURL(file)
  void probeDuration(audioUrl.value)
  return false
}

function probeDuration(url: string): void {
  const element = new Audio()
  element.addEventListener('loadedmetadata', () => {
    durationMs.value = Number.isFinite(element.duration) ? Math.round(element.duration * 1000) : 0
    trimEndMs.value = durationMs.value
  })
  element.src = url
}

async function startRecording(): Promise<void> {
  error.value = null
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } })
    recorderChunks = []
    recorder = new MediaRecorder(stream)
    recorder.ondataavailable = (event: BlobEvent) => {
      if (event.data.size > 0) recorderChunks.push(event.data)
    }
    recorder.onstop = async () => {
      stream.getTracks().forEach((track) => track.stop())
      recording.value = false
      // MediaRecorder 给的是 webm/opus，后端只收 PCM16 WAV。
      const wav = await toWav(new Blob(recorderChunks, { type: recorder?.mimeType ?? 'audio/webm' }))
      clearAudio()
      audio.value = wav
      audioUrl.value = URL.createObjectURL(wav)
      probeDuration(audioUrl.value)
    }
    recorder.start()
    recording.value = true
  } catch {
    error.value = new AppError('voice_audio_invalid', t('voices.create.micDenied'))
  }
}

function stopRecording(): void {
  recorder?.stop()
}

async function submit(): Promise<void> {
  if (!props.voice) return
  error.value = null
  const form: UpdateVoiceForm = {
    name: name.value.trim(),
    language: language.value,
    modelId: modelId.value,
    retentionDays: retentionDays.value,
  }
  if (!modelId.value) form.clearModel = true
  if (isClone.value) {
    form.refText = refText.value.trim()
    if (audio.value) {
      form.audio = audio.value
      form.trimStartMs = trimStartMs.value
      if (trimEndMs.value > 0) form.trimEndMs = trimEndMs.value
    }
  } else if (isDesign.value) {
    form.instruct = instruct.value.trim()
  }
  const updated = await store.update(props.voice.id, form)
  if (updated === null) {
    error.value = store.error
    return
  }
  emit('updated', updated)
  close()
}

function close(): void {
  emit('update:open', false)
}
</script>

<template>
  <PModal :open="open" :title="t('voices.edit.title')" @close="close">
    <ErrorBanner :error="error" />
    <a-spin :spinning="loading">
      <div v-if="detail" class="voice-edit">
        <p class="voice-edit__hint">{{ t('voices.edit.readonlyHint') }}</p>

        <!-- 只读元信息表格 -->
        <div class="voice-edit__meta">
          <div
            v-for="field in metaFields"
            :key="field.label"
            class="voice-edit__meta-row"
          >
            <span class="voice-edit__meta-label">{{ field.label }}</span>
            <span
              class="voice-edit__meta-value"
              :class="{ 'voice-edit__meta-value--mono': field.mono }"
            >{{ field.value }}</span>
          </div>
        </div>

        <!-- 预计算进度 -->
        <template v-if="detail.precompute">
          <div class="voice-edit__precompute">
            <a-progress
              :percent="detail.precompute.progress"
              :status="detail.status === 'failed' ? 'exception' : detail.status === 'ready' ? 'success' : 'active'"
              size="small"
            />
            <span v-if="detail.precompute.errorCode" class="voice-edit__precompute-error">
              {{ detail.precompute.errorCode }}
            </span>
          </div>
        </template>

        <div class="voice-edit__row">
          <a-tag>{{ sourceLabel(source) }}</a-tag>
          <a-tag>{{ backend }}</a-tag>
          <a-tag :color="STATUS_COLOR[detail.status] ?? 'default'">{{ detail.status }}</a-tag>
        </div>

        <label class="voice-edit__label">{{ t('voices.edit.model') }}</label>
        <a-select
          :value="modelId"
          :options="modelOptions"
          :filter-option="false"
          :placeholder="t('voices.edit.modelPlaceholder')"
          allow-clear
          show-search
          @search="(value: string) => (modelSearch = value)"
          @change="(value: unknown) => { modelId = value ? String(value) : ''; modelSearch = '' }"
        />

        <template v-if="source === 'builtin'">
          <label class="voice-edit__label">{{ t('voices.edit.builtinVoice') }}</label>
          <a-select
            v-if="builtinVoices.length > 0"
            :value="name"
            :options="builtinOptions"
            :filter-option="false"
            allow-clear
            show-search
            @search="(value: string) => (modelQuery = value)"
            @change="(value: unknown) => { name = value ? String(value) : ''; modelQuery = '' }"
          />
          <a-input v-else v-model:value="name" :maxlength="64" />
        </template>
        <template v-else>
          <label class="voice-edit__label">{{ t('voices.edit.namePlaceholder') }}</label>
          <a-input v-model:value="name" :maxlength="64" />
        </template>

        <label class="voice-edit__label">{{ t('voices.edit.language') }}</label>
        <a-select v-model:value="language" :options="languageOptions" class="voice-edit__language" />

        <label class="voice-edit__label">{{ t('voices.edit.retentionDays') }}</label>
        <a-input-number v-model:value="retentionDays" :min="1" :max="180" />

        <template v-if="isClone">
          <label class="voice-edit__label">{{ t('voices.create.refTextPlaceholder') }}</label>
          <a-textarea v-model:value="refText" :rows="3" :placeholder="t('voices.edit.refTextPlaceholder')" />
          <a-alert v-if="refText.trim().length === 0" type="warning" show-icon :message="t('voices.edit.refTextRequired')" />

          <div class="voice-edit__section">
            <label class="voice-edit__label">{{ t('voices.edit.audioTitle') }}</label>
            <p class="voice-edit__hint">{{ t('voices.edit.audioHint') }}</p>
            <div class="voice-edit__row">
              <a-upload :before-upload="onPick" :show-upload-list="false" accept="audio/wav,.wav">
                <button type="button" class="btn">{{ t('voices.edit.uploadWav') }}</button>
              </a-upload>
              <button v-if="!recording" type="button" class="btn" @click="startRecording">{{ t('voices.edit.record') }}</button>
              <button v-else type="button" class="btn danger" @click="stopRecording">{{ t('voices.edit.stopRecord') }}</button>
              <span v-if="audio" class="voice-edit__picked">{{ t('voices.edit.selected', { sec: (durationMs / 1000).toFixed(2) }) }}</span>
            </div>
            <p class="voice-edit__hint">{{ t('voices.edit.audioFormatHint') }}</p>
            <VoiceAudition
              v-if="audioUrl"
              :src="audioUrl"
              :duration-ms="durationMs"
              :trim-start-ms="trimStartMs"
              :trim-end-ms="trimEndMs"
              @update:trim="(start: number, end: number) => { trimStartMs = start; trimEndMs = end }"
            />
            <p v-else class="voice-edit__hint">{{ t('voices.edit.noAudioStep') }}</p>
          </div>
        </template>

        <template v-else-if="isDesign">
          <label class="voice-edit__label">{{ t('voices.create.instructPlaceholder') }}</label>
          <a-textarea v-model:value="instruct" :rows="3" :placeholder="t('voices.edit.instructPlaceholder')" />
          <a-alert v-if="instruct.trim().length === 0" type="warning" show-icon :message="t('voices.edit.instructRequired')" />
        </template>

        <div class="voice-edit__actions">
          <button type="button" class="btn" @click="close">{{ t('voices.edit.cancel') }}</button>
          <button type="button" class="btn primary" :disabled="!canSave || store.saving" @click="submit">{{ t('voices.edit.save') }}</button>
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
.btn.danger { color: var(--danger-text); border-color: var(--danger-text); }
.btn:disabled { opacity: 0.5; cursor: not-allowed; }
.voice-edit {
  display: flex;
  flex-direction: column;
  gap: 10px;

  &__label {
    font-size: 13px;
    font-weight: 600;
    margin-top: 4px;
  }

  &__row {
    align-items: center;
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  &__section {
    display: flex;
    flex-direction: column;
    gap: 8px;
    margin-top: 4px;
    padding: 10px;
    border: 1px dashed var(--border);
    border-radius: 4px;
  }

  &__picked {
    color: #8b93a7;
    font-size: 12px;
  }

  &__language {
    width: 180px;
  }

  &__hint {
    color: #8b93a7;
    font-size: 12px;
    margin: 0;
  }

  &__meta {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    gap: 4px 16px;
    padding: 10px 12px;
    background: rgba(255,255,255,0.02);
    border: 1px solid var(--border, rgba(255,255,255,0.06));
    border-radius: 4px;
    font-size: 12px;
  }
  &__meta-row {
    display: flex;
    gap: 8px;
    min-width: 0;
  }
  &__meta-label {
    flex: 0 0 80px;
    color: var(--s2s-color-faint, rgba(245,246,250,0.42));
  }
  &__meta-value {
    flex: 1;
    word-break: break-all;
    color: var(--text);
    &--mono {
      font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      font-size: 11px;
    }
  }

  &__precompute {
    padding: 8px 12px;
    border: 1px dashed var(--border);
    border-radius: 4px;
  }
  &__precompute-error {
    display: block;
    margin-top: 6px;
    color: #d4380d;
    font-size: 12px;
  }

  &__actions {
    display: flex;
    gap: 8px;
    justify-content: flex-end;
    margin-top: 16px;
  }
}
</style>
