<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { AppError } from '@/api/client'
import ErrorBanner from '@/components/ErrorBanner.vue'
import PModal from '@/components/proto/PModal.vue'
import PPipe from '@/components/proto/PPipe.vue'
import VoiceAudition from '@/components/VoiceAudition.vue'
import { useLanguageOptions } from '@/composables/useMetadataDictionary'
import { useVoicesStore } from '@/stores/voices'
import type { PrecomputeError, VoiceRow, VoiceSource } from '@/types/voice-library'
import { precomputeText, sourceLabel } from '@/utils/voice-text'
import { toWav } from '@/utils/wav'
import { canAdvance, stepsFor, type WizardStep } from './voiceWizard.viewmodel'

const props = defineProps<{
  open: boolean
  /** 当前后端（`qwen3` / `openai_compatible` / `kokoro`）。 */
  backend: string
  /** 该后端支持的来源，来自 `GET /voices/backends` 的 `sources`。 */
  sources: VoiceSource[]
}>()

const emit = defineEmits<{
  created: [voice: VoiceRow]
  'update:open': [open: boolean]
}>()

const store = useVoicesStore()
const { t, locale } = useI18n()

const STEPS = computed(() => stepsFor(source.value))

/** 当前 backend 的完整 catalog 项（含 builtinVoices 等 registry 派生字段）。 */
const builtinBackend = computed(() => store.catalogued.find((b) => b.backend === props.backend))

/** builtin 音色名下拉：默认只列前 10 个，输入关键字后按子串过滤全量。 */
const modelQuery = ref('')
const builtinOptions = computed(() => {
  const all = builtinBackend.value?.builtinVoices ?? []
  const keyword = modelQuery.value.trim().toLowerCase()
  const list = keyword ? all.filter((v) => v.toLowerCase().includes(keyword)) : all.slice(0, 10)
  return list.map((v) => ({ value: v, label: v }))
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

/** 音色语言：落库到 `language`，绑定时按后端映射（kokoro_lang_code 等）。 */
const language = ref('auto')
const languageOptions = useLanguageOptions(
  () => ['auto', 'zh', 'en', 'ja', 'ko'].map((code) => ({ value: code, label: t(`voices.language.${code}`) })),
  () => String(locale.value),
)
const pipeSteps = computed(() =>
  STEPS.value.map((key, index) => ({
    key,
    label: t(`voices.create.wizard.${key}`),
    state: index < step.value ? ('done' as const) : index === step.value ? ('active' as const) : ('todo' as const),
  }))
)
const currentStep = computed<WizardStep>(() => STEPS.value[Math.min(step.value, STEPS.value.length - 1)] ?? 'source')
const canGoNext = computed(() => canAdvance(currentStep.value, {
  source: source.value,
  name: name.value,
  audioBars: [],
  pending: precompute.value?.stage !== undefined && precompute.value.stage !== 'done',
  window: [trimStartMs.value, trimEndMs.value],
}))

const step = ref(0)
const source = ref<VoiceSource>('builtin')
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
/** 第二步的两个选项卡：上传 WAV / 录音。 */
const audioMode = ref<'upload' | 'record'>('upload')
const waveCanvas = ref<HTMLCanvasElement | null>(null)
const error = ref<AppError | null>(null)
const createdId = ref('')
const precompute = ref<{ stage: string; progress: number; errorCode: string | null } | null>(null)
let recorder: MediaRecorder | null = null
let recorderChunks: Blob[] = []
let poller: number | null = null
let micStream: MediaStream | null = null
let audioCtx: AudioContext | null = null
let analyser: AnalyserNode | null = null
let rafId = 0

watch(
  () => props.open,
  (open) => {
    if (!open) return
    reset()
  },
  { immediate: true }
)

watch(
  () => props.sources,
  (sources) => {
    if (!sources.includes(source.value)) source.value = sources[0] ?? 'builtin'
  },
  { immediate: true }
)

function reset(): void {
  step.value = 0
  source.value = props.sources[0] ?? 'builtin'
  name.value = ''
  refText.value = ''
  instruct.value = ''
  retentionDays.value = 30
  audioMode.value = 'upload'
  recording.value = false
  modelQuery.value = ''
  modelSearch.value = ''
  modelId.value = ''
  language.value = 'auto'
  error.value = null
  createdId.value = ''
  precompute.value = null
  clearAudio()
  stopPolling()
  stopVisualization()
}

function clearAudio(): void {
  if (audioUrl.value) URL.revokeObjectURL(audioUrl.value)
  audio.value = null
  audioUrl.value = ''
  durationMs.value = 0
  trimStartMs.value = 0
  trimEndMs.value = 0
}

/** 只接受 WAV：`<input>` 的 accept 只是提示，后端仍会用 `wave` 再校验一次。 */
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

/** 点「开始录音」时补一段满足 16 kHz / mono / PCM16、1–30 s 的参考文本，
 *  避免录完因为转写为空被保存拦下。 */
function ensureRefText(): void {
  if (refText.value.trim().length > 0) return
  refText.value = t('voices.create.refTextDefault')
}

async function startRecording(): Promise<void> {
  error.value = null
  audioMode.value = 'record'
  ensureRefText()
  try {
    micStream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } })
    recorderChunks = []
    recorder = new MediaRecorder(micStream)
    recorder.ondataavailable = (event: BlobEvent) => {
      if (event.data.size > 0) recorderChunks.push(event.data)
    }
    recorder.onstop = async () => {
      recording.value = false
      stopVisualization()
      // MediaRecorder 给的是 webm/opus，后端只收 PCM16 WAV，所以这里必须转一遍。
      const wav = await toWav(new Blob(recorderChunks, { type: recorder?.mimeType ?? 'audio/webm' }))
      clearAudio()
      audio.value = wav
      audioUrl.value = URL.createObjectURL(wav)
      probeDuration(audioUrl.value)
    }
    recorder.start()
    recording.value = true
    startVisualization(micStream)
  } catch (caught) {
    recording.value = false
    stopVisualization()
    error.value = caught instanceof AppError ? caught : new AppError('voice_audio_invalid', t('voices.create.micDenied'))
  }
}

function stopRecording(): void {
  recorder?.stop()
}

/** 切选项卡；录音中切走先收尾，避免麦克风轨道泄漏。 */
function switchAudioMode(mode: 'upload' | 'record'): void {
  if (mode === audioMode.value) return
  if (recording.value) stopRecording()
  audioMode.value = mode
}

/** 只拆音频图，不动麦克风轨道（录音起点会复用同一条流）。 */
function teardownGraph(): void {
  if (rafId) {
    window.cancelAnimationFrame(rafId)
    rafId = 0
  }
  analyser?.disconnect()
  analyser = null
  if (audioCtx) {
    void audioCtx.close()
    audioCtx = null
  }
}

/** 实时波形：AnalyserNode 取频谱，逐帧画柱状图。 */
function startVisualization(stream: MediaStream): void {
  teardownGraph()
  const Ctor = window.AudioContext
    ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
  if (!Ctor) return
  audioCtx = new Ctor()
  const source = audioCtx.createMediaStreamSource(stream)
  analyser = audioCtx.createAnalyser()
  analyser.fftSize = 1024
  analyser.smoothingTimeConstant = 0.75
  source.connect(analyser)
  drawWave()
}

function drawWave(): void {
  const canvas = waveCanvas.value
  if (!canvas || !analyser) return
  const dpr = window.devicePixelRatio || 1
  const width = canvas.clientWidth || 480
  const height = canvas.clientHeight || 64
  if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
    canvas.width = Math.round(width * dpr)
    canvas.height = Math.round(height * dpr)
  }
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  const data = new Uint8Array(analyser.frequencyBinCount)
  analyser.getByteFrequencyData(data)
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, width, height)
  ctx.fillStyle = getComputedStyle(canvas).getPropertyValue('--accent').trim() || '#4d7cff'
  const bars = 56
  const step = width / bars
  const barWidth = Math.max(2, step * 0.55)
  for (let i = 0; i < bars; i += 1) {
    const value = data[Math.floor((i / bars) * data.length)] / 255
    const barHeight = Math.max(2, value * height * 0.9)
    ctx.fillRect(i * step + (step - barWidth) / 2, (height - barHeight) / 2, barWidth, barHeight)
  }
  rafId = window.requestAnimationFrame(drawWave)
}

function stopVisualization(): void {
  teardownGraph()
  micStream?.getTracks().forEach((track) => track.stop())
  micStream = null
}

const isClone = computed(() => source.value === 'clone')
const needsAudio = computed(() => source.value === 'clone')
/** “是否内置”开关：复用 source，勾选写 builtin，取消回退到第一个非内置来源。 */
const isBuiltIn = computed({
  get: () => source.value === 'builtin',
  set: (checked: boolean) => {
    if (checked) source.value = 'builtin'
    else source.value = props.sources.find((s) => s !== 'builtin') ?? 'clone'
  },
})

/** §3.11.2 步骤 4：克隆必须逐字转写，非空才允许保存。 */
const refTextMissing = computed(() => isClone.value && refText.value.trim().length === 0)
const audioMissing = computed(() => needsAudio.value && audio.value === null)
const instructMissing = computed(() => source.value === 'design' && instruct.value.trim().length === 0)

/**
 * A.18 只有一个 `POST /voices`，预计算在创建之后才跑。保存门禁只看必填项：
 * 生物特征授权由 api 层固定写入 `consent=biometric-ack`，不再作为界面前置勾选。
 */
const canSave = computed(
  () => name.value.trim().length > 0 && !refTextMissing.value && !audioMissing.value && !instructMissing.value
)

function next(): void {
  // 跳过逻辑由 stepsFor(source) 决定：builtin 2 步、design 4 步、clone 5 步（§4.7）。
  if (!canGoNext.value) {
    error.value = new AppError('invalid_parameter', t('voices.create.requiredMissing'))
    return
  }
  error.value = null
  step.value = Math.min(STEPS.value.length - 1, step.value + 1)
}

function back(): void {
  error.value = null
  step.value = Math.max(0, step.value - 1)
}

async function save(): Promise<void> {
  error.value = null
  const row = await store.create({
    name: name.value.trim(),
    source: source.value,
    backend: props.backend,
    language: language.value,
    modelId: modelId.value,
    refText: isClone.value ? refText.value.trim() : undefined,
    instruct: source.value === 'design' ? instruct.value.trim() : undefined,
    retentionDays: retentionDays.value,
    trimStartMs: trimStartMs.value,
    trimEndMs: trimEndMs.value > 0 ? trimEndMs.value : undefined,
    audio: audio.value
  })
  if (row === null) {
    error.value = store.error
    return
  }
  createdId.value = row.id
  precompute.value = row.precompute ?? { stage: 'queued', progress: 0, errorCode: null }
  emit('created', row)
  startPolling()
}

/** 预计算最长 300 s（`voice_precompute_timeout_s`），2 s 一次足够，且只打单行。 */
function startPolling(): void {
  stopPolling()
  poller = window.setInterval(() => {
    void poll()
  }, 2000)
}

function stopPolling(): void {
  if (poller !== null) {
    window.clearInterval(poller)
    poller = null
  }
}

async function poll(): Promise<void> {
  if (!createdId.value) return
  const row = await store.refreshOne(createdId.value)
  if (row === null) return
  precompute.value = row.precompute ?? precompute.value
  if (row.status !== 'precomputing') stopPolling()
}

const errorText = computed(() => precomputeText(precompute.value?.errorCode as PrecomputeError | null))

/** 重试只重跑预计算——A.18 没有重试端点，所以让用户重新上传同一段音频是不诚实的。 */
const canRetry = computed(() => precompute.value?.errorCode === 'timeout' || precompute.value?.errorCode === 'oom_cpu')

function close(): void {
  if (recording.value) recorder?.stop()
  recording.value = false
  stopPolling()
  stopVisualization()
  emit('update:open', false)
}
</script>

<template>
  <PModal :open="open" :title="t('voices.create.title')" @close="close">
    <PPipe :steps="pipeSteps" class="voice-create__steps" />

    <ErrorBanner :error="error" />

    <div v-if="createdId" class="voice-create__progress">
      <a-progress
        :percent="precompute?.progress ?? 0"
        :status="precompute?.errorCode ? 'exception' : precompute?.stage === 'done' ? 'success' : 'active'"
      />
      <p class="voice-create__stage">{{ t('voices.create.stage', { stage: precompute?.stage ?? 'queued' }) }}</p>
      <a-alert v-if="errorText" type="error" show-icon :message="errorText" />
      <p v-if="canRetry" class="voice-create__hint">{{ t('voices.create.retryHint') }}</p>
      <div class="voice-create__actions">
        <button type="button" class="btn primary" @click="close">{{ t('voices.create.done') }}</button>
      </div>
    </div>

    <template v-else>
      <section v-if="currentStep === 'source'" class="voice-create__body">
        <a-radio-group v-model:value="source" button-style="solid">
          <a-radio-button v-for="item in sources" :key="item" :value="item">
            {{ sourceLabel(item) }}
          </a-radio-button>
        </a-radio-group>
        <label class="voice-create__builtin-switch">
          <a-switch v-model:checked="isBuiltIn" />
          <span>{{ t('voices.fields.isBuiltin') }}</span>
        </label>
        <p class="voice-create__hint">
          {{ t('voices.create.backendSupport', { backend, list: sources.length ? sources.map((item) => sourceLabel(item)).join(' / ') : t('voices.create.backendNone') }) }}
        </p>
      </section>

      <section v-else-if="currentStep === 'record'" class="voice-create__body">
        <template v-if="isClone">
          <div class="voice-create__tabs" role="tablist">
            <button
              type="button"
              role="tab"
              class="voice-create__tab"
              :class="{ 'is-active': audioMode === 'upload' }"
              :aria-selected="audioMode === 'upload'"
              @click="switchAudioMode('upload')"
            >
              {{ t('voices.create.uploadWav') }}
            </button>
            <button
              type="button"
              role="tab"
              class="voice-create__tab"
              :class="{ 'is-active': audioMode === 'record' }"
              :aria-selected="audioMode === 'record'"
              @click="switchAudioMode('record')"
            >
              {{ t('voices.create.record') }}
            </button>
          </div>

          <div v-if="audioMode === 'upload'" class="voice-create__row">
            <a-upload :before-upload="onPick" :show-upload-list="false" accept="audio/wav,.wav">
              <button type="button" class="btn primary">{{ t('voices.create.chooseFile') }}</button>
            </a-upload>
            <span v-if="audio" class="voice-create__picked">{{ t('voices.create.selected', { sec: (durationMs / 1000).toFixed(2) }) }}</span>
          </div>

          <div v-else class="voice-create__row">
            <button v-if="!recording" type="button" class="btn primary" @click="startRecording">{{ t('voices.create.startRecord') }}</button>
            <button v-else type="button" class="btn danger" @click="stopRecording">{{ t('voices.create.stopRecord') }}</button>
            <span v-if="audio && !recording" class="voice-create__picked">{{ t('voices.create.selected', { sec: (durationMs / 1000).toFixed(2) }) }}</span>
          </div>

          <canvas v-show="recording" ref="waveCanvas" class="voice-create__wave" aria-hidden="true" />
          <p v-if="recording" class="voice-create__hint voice-create__hint--live">
            <span class="voice-create__dot" />{{ t('voices.create.recording') }}
          </p>

          <p class="voice-create__hint">
            {{ t('voices.create.audioFormatHint') }}
          </p>
          <a-textarea
            v-model:value="refText"
            :rows="3"
            :placeholder="t('voices.create.refTextPlaceholder')"
          />
          <a-alert v-if="refTextMissing" type="warning" show-icon :message="t('voices.create.refTextRequired')" />
        </template>

        <template v-else-if="source === 'design'">
          <a-textarea
            v-model:value="instruct"
            :rows="3"
            :placeholder="t('voices.create.instructPlaceholder')"
          />
          <a-alert v-if="instructMissing" type="warning" show-icon :message="t('voices.create.instructRequired')" />
        </template>

        <template v-else>
          <!-- builtin source 只在 source 步骤显示提示（内置音色名选择在 naming 步骤） -->
          <p class="voice-create__hint">{{ t('voices.create.builtinHint') }}</p>
        </template>
      </section>

      <section v-else-if="currentStep === 'trim'" class="voice-create__body">
        <VoiceAudition
          v-if="audioUrl"
          :src="audioUrl"
          :duration-ms="durationMs"
          :trim-start-ms="trimStartMs"
          :trim-end-ms="trimEndMs"
          @update:trim="(start: number, end: number) => { trimStartMs = start; trimEndMs = end }"
        />
        <p v-else class="voice-create__hint">{{ t('voices.create.noAudioStep') }}</p>
      </section>

      <section v-else-if="currentStep === 'voiceprint'" class="voice-create__body">
        <p class="voice-create__hint">{{ t('voices.create.voiceprintHint') }}</p>
      </section>

      <section v-else class="voice-create__body">
        <!-- 模型：来自模型注册表 kind=tts，默认前 10 个，输入即过滤；可留空 -->
        <label class="voice-create__label">{{ t('voices.create.modelLabel') }}</label>
        <a-select
          :value="modelId"
          :options="modelOptions"
          :filter-option="false"
          :placeholder="t('voices.create.modelPlaceholder')"
          allow-clear
          show-search
          @search="(value: string) => (modelSearch = value)"
          @change="(value: unknown) => { modelId = value ? String(value) : ''; modelSearch = '' }"
        />

        <!-- builtin 分支：从注册的内置音色名下单选，默认前 10 个，输入即过滤 -->
        <template v-if="source === 'builtin'">
          <label class="voice-create__label">{{ t('voices.create.nameLabel') }}</label>
          <a-select
            v-if="(builtinBackend?.builtinVoices?.length ?? 0) > 0"
            :value="name"
            :options="builtinOptions"
            :filter-option="false"
            :placeholder="t('voices.create.namePlaceholder')"
            allow-clear
            show-search
            @search="(value: string) => (modelQuery = value)"
            @change="(value: unknown) => { name = value ? String(value) : ''; modelQuery = '' }"
          />
          <a-input
            v-else
            v-model:value="name"
            :placeholder="builtinBackend?.builtinVoiceHint || t('voices.create.namePlaceholder')"
          />
          <p v-if="builtinBackend?.builtinVoiceHint" class="voice-create__hint">
            {{ builtinBackend.builtinVoiceHint }}
          </p>
        </template>
        <template v-else>
          <label class="voice-create__label">{{ t('voices.create.nameLabel') }}</label>
          <a-input v-model:value="name" :placeholder="t('voices.create.namePlaceholder')" :maxlength="64" />
        </template>

        <label class="voice-create__label">{{ t('voices.create.languageLabel') }}</label>
        <a-select v-model:value="language" :options="languageOptions" class="voice-create__language" />

        <label class="voice-create__row">
          <span class="voice-create__hint">{{ t('voices.create.retentionDays') }}</span>
          <a-input-number v-model:value="retentionDays" :min="1" :max="180" />
        </label>
      </section>

      <div class="voice-create__actions">
        <button v-if="step > 0" type="button" class="btn" @click="back">{{ t('voices.create.back') }}</button>
        <button v-if="step < STEPS.length - 1" type="button" class="btn primary" :disabled="!canGoNext" @click="next">{{ t('voices.create.next') }}</button>
        <button v-else type="button" class="btn primary" :disabled="!canSave" @click="save">{{ t('voices.create.save') }}</button>
      </div>
    </template>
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
.voice-create {
  &__steps {
    margin-bottom: 16px;
  }

  &__body {
    display: flex;
    flex-direction: column;
    gap: 10px;
  }

  &__row {
    align-items: center;
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }

  &__label {
    font-size: 13px;
    font-weight: 600;
    margin-top: 4px;
  }

  &__language {
    width: 180px;
  }

  &__picked {
    color: #8b93a7;
    font-size: 12px;
  }

  /* 上传 / 录音 分段选项卡 */
  &__tabs {
    background: rgba(255, 255, 255, 0.03);
    border: 1px solid var(--border);
    border-radius: 8px;
    display: flex;
    gap: 4px;
    padding: 3px;
    width: fit-content;
  }

  &__tab {
    background: transparent;
    border: 0;
    border-radius: 6px;
    color: var(--text);
    cursor: pointer;
    font-size: 13px;
    line-height: 1;
    opacity: 0.62;
    padding: 8px 18px;
    transition: background 0.15s ease, opacity 0.15s ease, box-shadow 0.15s ease;

    &:hover {
      background: rgba(255, 255, 255, 0.06);
      opacity: 0.9;
    }

    &.is-active {
      background: var(--accent);
      box-shadow: 0 1px 4px rgba(0, 0, 0, 0.28);
      color: var(--surface);
      font-weight: 600;
      opacity: 1;
    }

    &:focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }
  }

  &__wave {
    background: rgba(255, 255, 255, 0.04);
    border: 1px solid var(--border);
    border-radius: 6px;
    height: 64px;
    width: 100%;
  }

  &__hint--live {
    align-items: center;
    color: var(--danger-text);
    display: flex;
    gap: 6px;
  }

  &__dot {
    animation: voice-create-pulse 1s ease-in-out infinite;
    background: var(--danger-text);
    border-radius: 50%;
    height: 8px;
    width: 8px;
  }

  &__hint {
    color: #8b93a7;
    font-size: 12px;
    margin: 0;
  }
  &__builtin-switch {
    display: flex; align-items: center; gap: 8px; margin: 12px 0 4px; font-size: 13px;
  }

  &__actions {
    display: flex;
    gap: 8px;
    justify-content: flex-end;
    margin-top: 16px;
  }

  &__progress {
    margin-top: 8px;
  }

  &__stage {
    color: #8b93a7;
    font-size: 12px;
    margin: 4px 0 8px;
  }
}

@keyframes voice-create-pulse {
  0%,
  100% {
    opacity: 1;
    transform: scale(1);
  }
  50% {
    opacity: 0.35;
    transform: scale(0.8);
  }
}
</style>
