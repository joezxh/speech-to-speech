<script setup lang="ts">
// 前台「设置」页（原型 #/settings）：机器条 + 模板横幅 + 智能设置 + 热更只读表 +
// 热更字段编辑 + 动作条。结构逐字对齐 console/design/console-refactor-demo.html 的 renderSettings()。
import { computed, onMounted, ref, watch, watchEffect } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import ConfirmDialog from '@/components/ConfirmDialog.vue'
import PDot from '@/components/proto/PDot.vue'
import SettingField from '@/components/proto/SettingField.vue'
import SmartSettingsPanel from '@/components/proto/SmartSettingsPanel.vue'
import { machineConfigApi } from '@/api/machineConfig'
import { listVoices } from '@/api/voices'
import { updateSessions } from '@/api/sessions'
import { templatesApi } from '@/api/templates'
import type { FrontField } from '@/api/settings'
import { useLanguageOptions } from '@/composables/useMetadataDictionary'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { useMachineStore } from '@/stores/machine'
import { buildSessionPatch } from '@/utils/hotParams'
import {
  initialValues,
  liveValue,
  overTextareaLimit,
  voiceOptions,
  type ParamRow
} from '@/views/settings.viewmodel'

const { t, locale } = useI18n()
const route = useRoute()
const toast = useToast()
const auth = useAuthStore()
const machinesStore = useMachineStore()

const selectedMachine = ref(String(route.query.machine ?? ''))
const draft = ref<Record<string, string | number | boolean>>({})
const liveRows = ref<ParamRow[]>([])
const voiceIds = ref<string[]>([])
const resetOpen = ref(false)
const templateOpen = ref(false)
const templateName = ref('')

const machine = computed(
  () => machinesStore.machines.find((item) => item.machineId === selectedMachine.value) ?? null
)
const platform = computed(() => machine.value?.platform || 'gpu')
/** ASR 语言可选项：来自字典 language 类别（短码），缺项回退 auto/zh/en。 */
const asrLanguageOptions = useLanguageOptions(
  () => ['auto', 'zh', 'en'].map((code) => ({ value: code, label: code })),
  () => String(locale.value),
)
const asrLanguageOpts = computed(() => asrLanguageOptions.value.map((o) => o.value))
const fields = computed<FrontField[]>(() => [
  { key: 'thresh', group: 'vad', type: 'number', hot: true, patch: 'audio.input.turn_detection.threshold', catalogKey: 'vad.thresh', src: '§2.2', default: 0.6, min: 0, max: 1, step: 0.05, opts: null, labelKey: 'tpl.field.thresh.label', hintKey: 'tpl.field.thresh.hint', platform: [], patchOwner: 'thresh' },
  { key: 'min_silence_ms', group: 'vad', type: 'number', hot: true, patch: 'audio.input.turn_detection.silence_duration_ms', catalogKey: 'vad.min_silence_ms', src: '§2.7', default: 450, min: 0, max: 5000, step: 50, opts: null, labelKey: 'tpl.field.min_silence_ms.label', hintKey: 'tpl.field.min_silence_ms.hint', platform: [], patchOwner: 'min_silence_ms' },
  { key: 'qwen3_asr_language', group: 'stt', type: 'select', hot: true, patch: 'audio.input.transcription.language', catalogKey: 'stt.qwen3_asr_language', src: '§3.2', default: 'auto', min: null, max: null, step: null, opts: asrLanguageOpts.value, labelKey: 'tpl.field.qwen3_asr_language.label', hintKey: 'tpl.field.qwen3_asr_language.hint', platform: [], patchOwner: 'qwen3_asr_language' },
  { key: 'init_chat_prompt', group: 'llm', type: 'textarea', hot: true, patch: 'instructions', catalogKey: 'llm.init_chat_prompt', src: '§4.2', default: '', min: null, max: null, step: null, opts: null, labelKey: 'tpl.field.init_chat_prompt.label', hintKey: 'tpl.field.init_chat_prompt.label', platform: [], patchOwner: 'init_chat_prompt' },
  { key: 'instructions', group: 'llm', type: 'textarea', hot: false, patch: 'instructions', catalogKey: 'llm.instructions', src: '§4.2', default: '', min: null, max: null, step: null, opts: null, labelKey: 'tpl.field.instructions.label', hintKey: 'tpl.field.instructions.label', platform: [], patchOwner: 'instructions' },
  { key: 'qwen3_tts_speaker', group: 'tts', type: 'select', hot: false, patch: 'audio.output.voice', catalogKey: 'tts.qwen3_tts_speaker', src: '§5.2', default: '', min: null, max: null, step: null, opts: 'voices', labelKey: 'tpl.field.qwen3_tts_speaker.label', hintKey: 'tpl.field.qwen3_tts_speaker.hint', platform: [], patchOwner: 'qwen3_tts_speaker' },
  { key: 'voice', group: 'tts', type: 'select', hot: false, patch: 'audio.output.voice', catalogKey: 'tts.voice', src: '§5.2', default: '', min: null, max: null, step: null, opts: 'voices', labelKey: 'tpl.field.voice.label', hintKey: 'tpl.field.voice.label', platform: [], patchOwner: 'voice' },
])
const hotFields = computed(() => fields.value.filter((field) => field.hot))
const nonHotFields = computed(() => fields.value.filter((field) => !field.hot))

function messageOf(caught: unknown): string {
  return caught instanceof Error ? caught.message : String(caught)
}

function fieldName(key: string): string {
  const field = fields.value.find((item) => item.key === key)
  return field ? String(t(field.labelKey)) : key
}

/** 表单初值：已存值优先，缺的回落字段默认值。 */
function syncDraft(): void {
  draft.value = initialValues(fields.value, {})
}

watchEffect(syncDraft)

async function loadMachines(): Promise<void> {
  await machinesStore.fetch()
  if (!selectedMachine.value && machinesStore.machines.length) {
    selectedMachine.value = machinesStore.machines[0].machineId
  }
}

async function loadLiveRows(machineId: string): Promise<void> {
  if (!machineId) {
    liveRows.value = []
    return
  }
  try {
    const payload = await machineConfigApi.view(machineId)
    liveRows.value = payload.rows
  } catch {
    liveRows.value = []
  }
}

async function loadVoices(): Promise<void> {
  try {
    const page = await listVoices({ status: 'ready', pageSize: 200 })
    voiceIds.value = voiceOptions(page.list)
  } catch {
    voiceIds.value = []
  }
}

watch(selectedMachine, (value) => void loadLiveRows(value))
watch(
  () => route.query.machine,
  (value) => {
    if (!value) return
    selectedMachine.value = String(value)
    void loadMachines()
  }
)

onMounted(async () => {
  await Promise.all([loadMachines(), loadVoices()])
})

/** 智能推荐 → 只写表单，不下发（避免误操作）。 */
function applySmart(key: string, value: string): void {
  const field = fields.value.find((item) => item.key === key)
  const next: string | number | boolean = field?.type === 'number' ? Number(value) : value
  draft.value = { ...draft.value, [key]: next }
}

function countLeaves(node: unknown): number {
  if (node && typeof node === 'object') {
    const values = Object.values(node as Record<string, unknown>)
    return values.reduce<number>((sum, value) => sum + countLeaves(value), 0)
  }
  return 1
}

/**
 * 主按钮：落库 + 下发串联。
 * 下发失败不回滚已落库的值 —— 两件事分开提示。
 */
async function applyHot(): Promise<void> {
  toast.push(t('set.retired'), 'warn')
}

/** 直推分区：只组装 hot 字段，不写库；与落库分区互不污染。 */
async function pushHot(): Promise<void> {
  if (overTextareaLimit(fields.value, draft.value)) {
    toast.push(t('set.err.prompt'), 'bad')
    return
  }
  const { patch, rejected, overridden } = buildSessionPatch(hotFields.value, draft.value)
  const count = countLeaves(patch)
  if (!count) {
    toast.push(t('settings.hotRejected', { names: rejected.join('、') || '-' }), 'warn')
    return
  }
  try {
    await updateSessions({ scope: 'all', session: patch })
    toast.push(t('tpl.toast.hot', { n: count }))
  } catch (caught) {
    toast.push(t('set.toast.pushFailed', { message: messageOf(caught) }), 'bad')
  }
  if (overridden.length) {
    toast.push(t('set.toast.overridden', { names: overridden.join('、') }), 'warn')
  }
}

async function confirmReset(confirmed: boolean): Promise<void> {
  resetOpen.value = false
  if (confirmed) toast.push(t('set.retired'), 'warn')
}

async function saveAsTemplate(): Promise<void> {
  const name = templateName.value.trim()
  if (!name) return
  try {
    await templatesApi.create({
      name,
      effect: 'runtime',
      platform: platform.value,
      status: 'draft',
      scene: '',
      minVramGb: null,
      fields: fields.value.map((field) => ({
        key: field.key,
        value: String(draft.value[field.key] ?? field.default),
        patch: field.patch
      })),
      desc: t('tpl.saveAs.desc', { source: t('tpl.source'), n: fields.value.length })
    })
    templateOpen.value = false
    templateName.value = ''
    toast.push(t('templates.toast.saved'))
  } catch (caught) {
    toast.push(messageOf(caught), 'bad')
  }
}
</script>

<template>
  <section class="sv-page">
    <header class="page-head">
      <h1>{{ t('nav.settings') }}</h1>
      <p>{{ t('set.page.desc') }}</p>
    </header>

    <div class="card card--bar">
      <div class="chips">
        <button
          v-for="item in machinesStore.machines"
          :key="item.machineId"
          class="chip"
          :class="{ active: selectedMachine === item.machineId }"
          @click="selectedMachine = item.machineId"
        >
          <PDot :state="item.state === 'ok' ? 'ok' : item.state === 'draining' ? 'draining' : 'bad'" />
          {{ item.machineId }}
          <small class="muted">{{ t(`tpl.plat.${item.platform || 'gpu'}`) }}</small>
        </button>
      </div>
    </div>

    <div class="card tpl-banner">
      <div>
        <strong>{{ t('tpl.title') }}</strong>
        <p class="muted">{{ t('tpl.desc') }}</p>
      </div>
      <span class="tag ok">{{ t('tpl.source') }}</span>
    </div>

    <SmartSettingsPanel :machine-id="selectedMachine" mode="live" @apply="applySmart" />

    <div class="card">
      <h3>
        {{ t('tpl.live.title') }}
        <span class="hint">{{ t('tpl.live.hint', { n: hotFields.length }) }}</span>
        <span class="tag ok">{{ t('tpl.effectRuntime') }}</span>
      </h3>
      <div v-if="!selectedMachine" class="note">{{ t('settings.pickMachine') }}</div>
      <template v-else>
        <div class="tscroll">
          <table class="tbl">
            <thead>
              <tr>
                <th>{{ t('tpl.live.col.field') }}</th>
                <th>{{ t('tpl.live.col.value') }}</th>
                <th>{{ t('tpl.live.col.patch') }}</th>
                <th>{{ t('tpl.live.col.src') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="field in hotFields" :key="field.key">
                <td class="mono">{{ field.key }}</td>
                <td class="mono">{{ liveValue(field, liveRows, draft[field.key] ?? field.default) }}</td>
                <td class="mono">{{ field.patch || '—' }}</td>
                <td class="mono">{{ field.src }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="note">{{ t('tpl.live.note') }}</p>
      </template>
    </div>

    <div class="card">
      <h3>
        {{ t('tpl.live.edit.label') }}
        <span class="hint">{{ t('tpl.live.edit.hint') }}</span>
      </h3>
      <div v-if="nonHotFields.length" class="note warn">
        {{ t('set.notApplied.hint', { names: nonHotFields.map((field) => fieldName(field.key)).join('、') }) }}
      </div>
      <div class="set-grid">
        <SettingField
          v-for="field in fields"
          :key="field.key"
          :field="field"
          :voice-ids="voiceIds"
          :model-value="draft[field.key] ?? field.default"
          @update:model-value="(value) => (draft = { ...draft, [field.key]: value })"
        />
      </div>
    </div>

    <div class="card set-actions">
      <span class="muted">{{ t('tpl.save.hint') }}</span>
      <span class="spacer"></span>

      <div v-if="templateOpen" class="field">
        <label>{{ t('templates.form.name') }}</label>
        <input v-model="templateName" class="fin" type="text" />
        <div class="rowline">
          <button class="btn sm" @click="templateOpen = false">{{ t('common.cancel') }}</button>
          <button class="btn primary sm" @click="saveAsTemplate">{{ t('tpl.saveAs.label') }}</button>
        </div>
      </div>

      <button
        v-if="auth.hasPermission('console:template:create')"
        class="btn"
        data-act="save-as-template"
        @click="templateOpen = !templateOpen"
      >
        {{ t('tpl.saveAs.label') }}
      </button>
      <button class="btn" @click="resetOpen = true">{{ t('set.reset.label') }}</button>
      <button class="btn" data-act="push-hot" @click="pushHot">仅推送到会话</button>
      <button class="btn primary" @click="applyHot">{{ t('tpl.save.label') }}</button>
    </div>

    <ConfirmDialog
      :open="resetOpen"
      :title="t('set.reset.label')"
      :content="t('set.reset.body')"
      @answer="confirmReset"
    />
  </section>
</template>
