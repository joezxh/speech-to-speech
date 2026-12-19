<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import type {
  DialectCapabilities,
  EmotionCapabilities,
  LanguageCapabilities,
  ModelCapabilities,
  ModelCard,
  ModelCreatePayload,
  ModelMetaUpdatePayload,
  SpeedCapabilities,
  VoiceCapabilities,
} from '@/api/models'
import { previewModel } from '@/api/models'
import { toMetadataLocale, useMetadataDictionary } from '@/composables/useMetadataDictionary'
import { useToast } from '@/composables/useToast'
import { useModelsStore } from '@/stores/models'
import { useModalDialog } from './useModalDialog'
import { usePagedRows } from './usePagedRows'
import ModelTablePager from './ModelTablePager.vue'
import './tabCommon.css'

const { t, locale } = useI18n()
const { push: toast } = useToast()
const store = useModelsStore()

const kind = ref('all')
const provider = ref('all')
const capFilter = ref('all')
const showForm = ref(false)
const editingId = ref<string | null>(null)
const formTab = ref<1 | 2 | 3>(1)
const detail = ref<ModelCard | null>(null)
const detailDialog = useModalDialog(detail)
const formDialog = useModalDialog(showForm)
const formError = ref('')
const previewLoading = ref(false)
const previewingId = ref<string | null>(null)

const defaultForm = () => ({
  modelId: '', name: '', kind: '', version: '', providerId: '', backendName: '',
  repoId: '', minVramGb: null as number | null, deployment: 'local', notes: '',
  voiceOn: true, voiceModes: 'builtin,cloned,custom', voiceDefault: '', voiceIds: '',
  emotionOn: true, emotionModes: 'preset', emotionList: 'neutral,happy,sad', emotionDefault: 'neutral',
  langOn: true, langs: 'zh-CN,en-US', langDefault: 'zh-CN',
  dialectOn: true, dialects: 'zh-CN:mandarin:普通话:zh-CN', dialectDefault: 'zh-CN:mandarin',
  speedOn: true, speedList: '0.5,0.75,1,1.25,1.5,2', speedDefault: '1'
})
const form = ref(defaultForm())

const isEdit = computed(() => !!editingId.value)
const isTts = computed(() => form.value.kind === 'tts')
const isStt = computed(() => form.value.kind === 'stt')
const showCapabilities = computed(() => isTts.value || isStt.value)

watch(showCapabilities, (show) => {
  if (!show && formTab.value === 2) formTab.value = 3
})

const voiceOptions = computed(() => csv(form.value.voiceIds))
const emotionOptions = computed(() => csv(form.value.emotionList))
const languageOptions = computed(() => csv(form.value.langs))
const dialectOptions = computed(() => dialectListOf().map((d) => d.code))
const speedOptions = computed(() => csv(form.value.speedList))

/** 字典候选（datalist）：仅作输入提示，不覆盖模型自身能力声明。 */
const dictionary = useMetadataDictionary(toMetadataLocale(locale.value))
void dictionary.ensureLoaded()
const dictEmotionCodes = computed(() => dictionary.optionsOf('emotion').map((o) => o.code))
const dictLanguageCodes = computed(() => dictionary.optionsOf('language').map((o) => o.code))
const dictDialectEntries = computed(() => {
  const langOf = new Map(dictionary.optionsOf('language').map((o) => [o.code, o.code.split('-')[0]]))
  return dictionary.optionsOf('dialect').map((o) => {
    const language = o.code.includes(':') ? o.code.split(':')[0] : (langOf.get(o.code) ?? o.code)
    return { value: `${o.code}:${o.label}:${language}`, label: `${o.label} (${o.code})` }
  })
})
const dictSpeedCodes = computed(() => dictionary.optionsOf('speed').map((o) => o.code))

function ensureDefaults() {
  const fix = (options: string[], current: string, set: (v: string) => void) => {
    if (options.length && !options.includes(current)) set(options[0])
  }
  fix(voiceOptions.value, form.value.voiceDefault, (v) => { form.value.voiceDefault = v })
  fix(emotionOptions.value, form.value.emotionDefault, (v) => { form.value.emotionDefault = v })
  fix(languageOptions.value, form.value.langDefault, (v) => { form.value.langDefault = v })
  fix(dialectOptions.value, form.value.dialectDefault, (v) => { form.value.dialectDefault = v })
  fix(speedOptions.value, form.value.speedDefault, (v) => { form.value.speedDefault = v })
}

function emptyVoice(): VoiceCapabilities {
  return { supported: false, modes: [], defaultMode: null, defaultVoiceId: null, voiceIds: [], allowUserVoice: false }
}
function emptyEmotion(): EmotionCapabilities {
  return { supported: false, modes: [], defaultMode: null, emotions: [], defaultEmotion: null, intensity: null }
}
function emptyLanguage(): LanguageCapabilities {
  return { supported: false, defaultLanguage: null, languages: [], autoDetect: false }
}
function emptyDialect(): DialectCapabilities {
  return { supported: false, defaultDialect: null, dialects: [] }
}
function emptySpeed(): SpeedCapabilities {
  return { supported: false, default: null, min: null, max: null, step: null }
}

function capOf(row: ModelCard): ModelCapabilities | null {
  if (!row.voiceCapabilities && !row.emotionCapabilities && !row.languageCapabilities && !row.dialectCapabilities && !row.speedCapabilities) return null
  return {
    metadataSchemaVersion: row.metadataSchemaVersion,
    voice: row.voiceCapabilities || emptyVoice(),
    emotion: row.emotionCapabilities || emptyEmotion(),
    language: row.languageCapabilities || emptyLanguage(),
    dialect: row.dialectCapabilities || emptyDialect(),
    speed: row.speedCapabilities || emptySpeed(),
  }
}

function capBadges(row: ModelCard): string[] {
  if (row.kind === 'llm') return []
  const cap = capOf(row)
  if (!cap) return []
  const out: string[] = []
  if (row.kind === 'tts' && cap.voice.supported) out.push(`🎙 ${cap.voice.modes.join('/')}`)
  if (cap.emotion.supported) out.push(`🎭 ${cap.emotion.emotions.length}`)
  if (cap.language.supported) out.push(`🌐 ${cap.language.languages.join('/')}`)
  if (cap.dialect.supported) out.push(`🗣 ${cap.dialect.dialects.map((d) => d.label).join('/')}`)
  if (row.kind === 'tts' && cap.speed.supported) out.push(`⏩ ${cap.speed.min}–${cap.speed.max}x`)
  return out
}

function capMatches(row: ModelCard): boolean {
  if (capFilter.value === 'all') return true
  const cap = capOf(row)
  if (!cap) return false
  if (capFilter.value === 'voice') return row.kind === 'tts' && cap.voice.supported
  if (capFilter.value === 'emotion') return cap.emotion.supported
  if (capFilter.value === 'dialect') return cap.dialect.supported
  if (capFilter.value === 'speed') return row.kind === 'tts' && cap.speed.supported
  return true
}

const detailTab = ref<1 | 2 | 3>(1)
const detailCaps = computed(() => (detail.value ? capOf(detail.value) : null))
const detailShowCapabilities = computed(() => !!detail.value && (detail.value.kind === 'tts' || detail.value.kind === 'stt'))
const detailCapRows = computed(() => {
  if (!detail.value || !detailShowCapabilities.value || !detailCaps.value) return []
  const cap = detailCaps.value
  const rows: Array<{ key: string; label: string; supported: boolean; items: string; def: string; extra: string }> = []
  if (detail.value.kind === 'tts') {
    rows.push({
      key: 'voice', label: '音色', supported: cap.voice.supported,
      items: cap.voice.voiceIds?.length ? cap.voice.voiceIds.join('、') : '—',
      def: cap.voice.defaultVoiceId || '—',
      extra: `模式：${cap.voice.modes?.join(' / ') || '—'}`,
    })
  }
  rows.push({
    key: 'emotion', label: '情感', supported: cap.emotion.supported,
    items: cap.emotion.emotions?.length ? cap.emotion.emotions.join('、') : '—',
    def: cap.emotion.defaultEmotion || '—',
    extra: `模式：${cap.emotion.modes?.join(' / ') || '—'}${cap.emotion.intensity ? ` · 强度 ${cap.emotion.intensity.min}–${cap.emotion.intensity.max}` : ''}`,
  })
  rows.push({
    key: 'language', label: '语言', supported: cap.language.supported,
    items: cap.language.languages?.length ? cap.language.languages.join('、') : '—',
    def: cap.language.defaultLanguage || '—',
    extra: `自动检测：${cap.language.autoDetect ? '开启' : '关闭'}`,
  })
  rows.push({
    key: 'dialect', label: '方言', supported: cap.dialect.supported,
    items: cap.dialect.dialects?.length ? cap.dialect.dialects.map((d) => `${d.label}(${d.code})`).join('、') : '—',
    def: cap.dialect.defaultDialect || '—',
    extra: '',
  })
  if (detail.value.kind === 'tts') {
    rows.push({
      key: 'speed', label: '语速', supported: cap.speed.supported,
      items: cap.speed.min != null && cap.speed.max != null ? `${cap.speed.min}–${cap.speed.max}x（步长 ${cap.speed.step ?? '—'}）` : '—',
      def: cap.speed.default != null ? `${cap.speed.default}x` : '—',
      extra: cap.speed.affectsPitch ? '影响音高' : '不影响音高',
    })
  }
  return rows
})
const detailLoadRows = computed(() => Object.entries(detail.value?.defaultLoadParams || {}))

function openDetail(row: ModelCard) {
  detailTab.value = 1
  detail.value = row
}

const filtered = computed(() =>
  store.rows.filter((row) =>
    (kind.value === 'all' || row.kind === kind.value) &&
    (provider.value === 'all' || row.providerId === provider.value || row.provider === provider.value) &&
    capMatches(row)
  )
)

function previewPayload(row: ModelCard) {
  const cap = capOf(row)
  return {
    stage: 'tts',
    voiceMode: cap?.voice.defaultMode || undefined,
    voiceId: cap?.voice.defaultVoiceId || undefined,
    emotionMode: cap?.emotion.defaultMode || undefined,
    emotion: cap?.emotion.defaultEmotion || undefined,
    emotionIntensity: cap?.emotion.intensity?.default,
    language: cap?.language.defaultLanguage || undefined,
    dialect: cap?.dialect.defaultDialect || undefined,
    speed: cap?.speed.default ?? undefined,
  }
}

async function playPreview(row: ModelCard) {
  if (row.kind !== 'tts') return
  previewLoading.value = true
  previewingId.value = row.modelId
  try {
    const blob = await previewModel(row.modelId, previewPayload(row))
    const url = URL.createObjectURL(blob)
    const audio = new Audio(url)
    audio.onended = () => URL.revokeObjectURL(url)
    await audio.play()
  } catch (caught) {
    toast(caught instanceof Error ? caught.message : String(caught), 'bad')
  } finally {
    previewLoading.value = false
    previewingId.value = null
  }
}

const pager = usePagedRows(filtered)

function openCreate() {
  editingId.value = null
  formError.value = ''
  formTab.value = 1
  form.value = defaultForm()
  showForm.value = true
}

function openEdit(row: ModelCard) {
  editingId.value = row.modelId
  formError.value = ''
  formTab.value = 1
  const cap = capOf(row)
  const base = defaultForm()
  form.value = {
    ...base,
    modelId: row.modelId,
    name: row.name || '',
    kind: row.kind || '',
    version: row.version || '',
    providerId: row.providerId || '',
    backendName: row.backendName || '',
    repoId: row.repoId || '',
    minVramGb: row.minVramGb ?? null,
    deployment: row.deployment || 'local',
    notes: row.notes || '',
    voiceOn: !!cap?.voice.supported,
    voiceModes: (cap?.voice.modes || []).join(',') || 'builtin,cloned',
    voiceDefault: cap?.voice.defaultVoiceId || '',
    voiceIds: (cap?.voice.voiceIds || []).join(','),
    emotionOn: !!cap?.emotion.supported,
    emotionModes: (cap?.emotion.modes || []).join(',') || 'preset',
    emotionList: (cap?.emotion.emotions || []).join(',') || 'neutral,happy,sad',
    emotionDefault: cap?.emotion.defaultEmotion || '',
    langOn: !!cap?.language.supported,
    langs: (cap?.language.languages || []).join(',') || 'zh-CN,en-US',
    langDefault: cap?.language.defaultLanguage || '',
    dialectOn: !!cap?.dialect.supported,
    dialects: (cap?.dialect.dialects || []).map((d) => `${d.code}:${d.label}:${d.language}`).join(';') || 'zh-CN:mandarin:普通话:zh-CN',
    dialectDefault: cap?.dialect.defaultDialect || '',
    speedOn: !!cap?.speed.supported,
    speedList: speedListFromCap(cap?.speed),
    speedDefault: String(cap?.speed.default ?? 1),
  }
  ensureDefaults()
  showForm.value = true
}

function speedListFromCap(speed: SpeedCapabilities | undefined): string {
  if (!speed || speed.min == null || speed.max == null) return '0.5,0.75,1,1.25,1.5,2'
  const step = speed.step && speed.step > 0 ? speed.step : (speed.max - speed.min) || 0.05
  const vals: number[] = []
  for (let v = speed.min; v <= speed.max + 1e-9 && vals.length < 20; v += step) {
    vals.push(Number(v.toFixed(2)))
  }
  return vals.length ? vals.join(',') : String(speed.default ?? 1)
}

function nextStep() {
  formError.value = ''
  if (formTab.value === 1) {
    if (!isEdit.value && !form.value.modelId.trim()) {
      formError.value = t('models.card.err.id')
      return
    }
    if (!form.value.kind) {
      formError.value = t('models.card.err.kind')
      return
    }
    formTab.value = showCapabilities.value ? 2 : 3
    return
  }
  if (formTab.value === 2) {
    if (!validateCapabilities()) return
    formTab.value = 3
  }
}

function prevStep() {
  formError.value = ''
  if (formTab.value === 3) formTab.value = showCapabilities.value ? 2 : 1
  else if (formTab.value === 2) formTab.value = 1
}

const csv = (v: string) => v.split(',').map((x) => x.trim()).filter(Boolean)

function parseDialectEntry(raw: string): DialectCapabilities['dialects'][number] | null {
  const parts = raw.split(':').map((s) => s.trim())
  if (parts.length < 3) return null
  const language = parts[parts.length - 1]
  const code = parts.length >= 4 ? `${parts[0]}:${parts[1]}` : `${parts[0]}:${parts[1] || ''}`
  const label = parts.slice(2, -1).join(':') || parts[1] || code
  return { code, label, language }
}

function dialectListOf(): DialectCapabilities['dialects'] {
  return form.value.dialects.split(';').map((x) => x.trim()).filter(Boolean)
    .map(parseDialectEntry).filter((x): x is DialectCapabilities['dialects'][number] => !!x)
}

function validateCapabilities(): boolean {
  if (!showCapabilities.value) return true
  const langs = csv(form.value.langs)
  if (form.value.langOn) {
    if (!langs.length) { formError.value = '请至少配置一种语言'; return false }
    if (!langs.includes(form.value.langDefault.trim())) { formError.value = '默认语言必须在支持的语言列表中'; return false }
  }
  if (form.value.dialectOn) {
    const dialects = dialectListOf()
    if (!dialects.length) { formError.value = '请至少配置一种方言'; return false }
    if (dialects.some((d) => form.value.langOn && !langs.includes(d.language))) {
      formError.value = '方言所属语言必须在支持的语言列表中'; return false
    }
    if (!dialects.some((d) => d.code === form.value.dialectDefault.trim())) {
      formError.value = '默认方言必须在方言列表中'; return false
    }
  }
  if (form.value.emotionOn) {
    const emotions = csv(form.value.emotionList)
    if (!emotions.length) { formError.value = '请至少配置一种情感'; return false }
    if (!emotions.includes(form.value.emotionDefault.trim())) { formError.value = '默认情感必须在情感列表中'; return false }
  }
  if (isTts.value && form.value.voiceOn) {
    const voices = csv(form.value.voiceIds)
    if (!csv(form.value.voiceModes).length) { formError.value = '请至少配置一种音色模式'; return false }
    if (voices.length && form.value.voiceDefault.trim() && !voices.includes(form.value.voiceDefault.trim())) {
      formError.value = '默认音色必须在音色列表中'; return false
    }
  }
  if (isTts.value && form.value.speedOn) {
    const values = speedOptions.value.map(Number)
    if (!values.length || values.some((v) => Number.isNaN(v) || v < 0.25 || v > 4)) {
      formError.value = '请填写 0.25–4.0 范围内的语速列表（逗号分隔）'
      return false
    }
    if (!values.includes(Number(form.value.speedDefault))) {
      formError.value = '默认语速必须在语速列表中'
      return false
    }
  }
  return true
}

function buildCapabilities() {
  if (!showCapabilities.value) {
    return {
      metadataSchemaVersion: 1,
      voiceCapabilities: emptyVoice(),
      emotionCapabilities: emptyEmotion(),
      languageCapabilities: emptyLanguage(),
      dialectCapabilities: emptyDialect(),
      speedCapabilities: emptySpeed(),
    }
  }
  const langs = csv(form.value.langs)
  const dialects = dialectListOf()
  const emotions = csv(form.value.emotionList)
  const modes = csv(form.value.emotionModes)
  const payload: Record<string, unknown> = {
    metadataSchemaVersion: 1,
    emotionCapabilities: {
      supported: form.value.emotionOn, modes,
      defaultMode: modes[0] || null,
      emotions, defaultEmotion: form.value.emotionDefault.trim() || null,
      intensity: form.value.emotionOn && isTts.value && modes.includes('intensity')
        ? { min: 0, max: 1, step: 0.1, default: 0.5 } : null,
      paramKey: isTts.value ? 'tts.emotion' : 'stt.emotion',
      intensityParamKey: isTts.value ? 'tts.emotion_intensity' : null,
      referenceAudioSupported: false,
    },
    languageCapabilities: {
      supported: form.value.langOn, languages: langs,
      defaultLanguage: form.value.langDefault.trim() || null,
      autoDetect: true, codeStandard: 'BCP-47',
    },
    dialectCapabilities: {
      supported: form.value.dialectOn, dialects,
      defaultDialect: form.value.dialectDefault.trim() || null,
    },
  }
  if (isTts.value) {
    const voiceModes = csv(form.value.voiceModes)
    payload.voiceCapabilities = {
      supported: form.value.voiceOn, modes: voiceModes,
      defaultMode: voiceModes[0] || null,
      defaultVoiceId: form.value.voiceDefault.trim() || null,
      voiceIds: csv(form.value.voiceIds), allowUserVoice: true, previewRequired: false,
    }
    const speeds = speedOptions.value.map(Number).filter((v) => !Number.isNaN(v)).sort((a, b) => a - b)
    const min = speeds[0] ?? 0.5
    const max = speeds[speeds.length - 1] ?? 2
    const diffs = speeds.slice(1).map((v, i) => v - speeds[i]).filter((d) => d > 0)
    const step = diffs.length ? Number(Math.min(...diffs).toFixed(2)) : 0.05
    payload.speedCapabilities = {
      supported: form.value.speedOn, min, max, step,
      default: Number(form.value.speedDefault), unit: 'x',
      paramKey: 'tts.speed', affectsPitch: false,
    }
  }
  return payload
}

async function save() {
  if (formTab.value < 3) return nextStep()
  formError.value = ''
  if (!validateCapabilities()) return
  const caps = buildCapabilities()
  if (isEdit.value && editingId.value) {
    const payload: ModelMetaUpdatePayload = {
      name: form.value.name.trim() || form.value.modelId.trim(),
      kind: form.value.kind,
      version: form.value.version.trim() || undefined,
      providerId: form.value.providerId || undefined,
      repoId: form.value.repoId.trim() || undefined,
      minVramGb: form.value.minVramGb,
      deployment: form.value.deployment,
      notes: form.value.notes.trim() || undefined,
      ...caps,
    } as ModelMetaUpdatePayload
    const ok = await store.saveMetadata(editingId.value, payload)
    if (!ok) {
      formError.value = store.error || t('models.err.required')
      return
    }
    toast('模型卡片已更新')
    showForm.value = false
    return
  }
  const payload: ModelCreatePayload = {
    modelId: form.value.modelId.trim(),
    name: form.value.name.trim() || form.value.modelId.trim(),
    kind: form.value.kind,
    version: form.value.version.trim() || null,
    providerId: form.value.providerId || null,
    backendName: form.value.backendName || null,
    repoId: form.value.repoId.trim() || null,
    minVramGb: form.value.minVramGb,
    deployment: form.value.deployment,
    notes: form.value.notes.trim() || null,
    ...caps,
  } as ModelCreatePayload
  const created = await store.createModel(payload)
  if (!created) {
    formError.value = store.error || t('models.err.required')
    return
  }
  toast(t('models.card.created'))
  showForm.value = false
}

async function toggle(row: ModelCard) {
  const managed = row.managedStatus !== 'enabled'
  const ok = await store.toggleManaged(row.modelId, managed)
  if (ok) toast(managed ? t('models.managed.enable') : t('models.managed.disable'))
  else toast(store.error || t('models.err.required'), 'bad')
}
</script>

<template>
  <div>
    <div class="mt-row" style="justify-content: flex-end; margin-bottom: 10px">
      <button class="mt-btn primary" data-action="create-card" @click="openCreate">＋ {{ t('models.card.create') }}</button>
    </div>
    <div class="mt-chips">
      <button v-for="item in ['all', 'stt', 'llm', 'tts']" :key="item" class="mt-chip"
        :class="{ active: kind === item }" @click="kind = item">
        {{ item === 'all' ? t('common.all') : item.toUpperCase() }} ({{ item === 'all' ? store.rows.length : store.rows.filter((r) => r.kind === item).length }})
      </button>
    </div>
    <div class="mt-chips">
      <span class="mt-muted" style="padding-top: 4px">{{ t('models.col.provider') }}</span>
      <button class="mt-chip" :class="{ active: provider === 'all' }" @click="provider = 'all'">{{ t('common.all') }}</button>
      <button v-for="item in store.providers" :key="item.providerId" class="mt-chip"
        :class="{ active: provider === item.providerId }" @click="provider = item.providerId">
        {{ item.name }}
      </button>
    </div>
    <div class="mt-chips">
      <span class="mt-muted" style="padding-top: 4px">能力筛选</span>
      <button v-for="item in ['all', 'voice', 'emotion', 'dialect', 'speed']" :key="item" class="mt-chip"
        :class="{ active: capFilter === item }" @click="capFilter = item">
        {{ item === 'all' ? t('common.all') : item }}
      </button>
    </div>
    <div class="mt-tscroll">
      <table class="mt-tbl">
        <thead>
          <tr>
            <th v-for="key in ['models.col.id', 'models.col.name', 'models.col.provider', 'models.col.kind', 'models.col.backend', 'models.col.weight', 'models.col.vram', 'models.col.license', 'models.col.status', 'models.col.managed', '能力', 'actions']" :key="key">{{ key.startsWith('models.') ? t(key) : key }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in pager.pagedRows.value" :key="row.modelId">
            <td class="mt-mono">{{ row.modelId }}</td>
            <td>{{ row.name }}</td>
            <td>{{ row.providerName || row.provider || '—' }}</td>
            <td><span class="mt-tag ok">{{ row.kind.toUpperCase() }}</span></td>
            <td class="mt-mono">{{ row.backendName || '—' }}</td>
            <td class="mt-mono">{{ row.weightFormat || '—' }}</td>
            <td class="mt-num mt-mono">{{ row.minVramGb ?? '—' }}</td>
            <td class="mt-mono">{{ row.license || '—' }}</td>
            <td>{{ row.status }}</td>
            <td>{{ row.managedStatus === 'enabled' ? t('models.managed.on') : t('models.managed.off') }}</td>
            <td>
              <span v-if="capBadges(row).length" style="display:flex;gap:4px;flex-wrap:wrap">
                <span v-for="b in capBadges(row)" :key="b" class="mt-tag">{{ b }}</span>
              </span>
              <span v-else class="mt-faint">—</span>
            </td>
            <td>
              <button class="mt-btn" @click="openDetail(row)">{{ t('common.detail') }}</button>
              <button class="mt-btn" data-action="edit-card" @click="openEdit(row)">编辑</button>
              <button v-if="row.kind === 'tts'" class="mt-btn" :disabled="previewLoading && previewingId === row.modelId"
                @click="playPreview(row)">{{ previewLoading && previewingId === row.modelId ? '合成中…' : '试听' }}</button>
              <button class="mt-btn" @click="toggle(row)">{{ row.managedStatus === 'enabled' ? t('models.managed.disable') : t('models.managed.enable') }}</button>
            </td>
          </tr>
          <tr v-if="!filtered.length"><td colspan="12" class="mt-faint">{{ t('models.empty') }}</td></tr>
        </tbody>
      </table>
    </div>
    <ModelTablePager
      :page="pager.page.value"
      :page-size="pager.pageSize.value"
      :total="filtered.length"
      :total-pages="pager.totalPages.value"
      :from="pager.from.value"
      :to="pager.to.value"
      @update:page="pager.go"
    />
    <p class="mt-note">{{ t('models.note') }}</p>

    <dialog ref="detailDialog" class="mt-dialog wide" @close="detail = null">
      <div class="mt-head"><h3>{{ detail?.name || detail?.modelId }}</h3>
        <button class="mt-btn" @click="detail = null">✕</button></div>
      <div class="mt-body">
        <div class="mt-tabs" role="tablist">
          <button class="mt-tab" :class="{ active: detailTab === 1 }" type="button" @click="detailTab = 1">1. 基本信息</button>
          <button v-if="detailShowCapabilities" class="mt-tab" :class="{ active: detailTab === 2 }" type="button" @click="detailTab = 2">2. 能力配置</button>
          <button class="mt-tab" :class="{ active: detailTab === 3 }" type="button" @click="detailTab = 3">{{ detailShowCapabilities ? '3' : '2' }}. 运行参数</button>
        </div>

        <div v-show="detailTab === 1">
          <section class="detail-section">
            <h4>标识与归属</h4>
            <dl class="detail-list">
              <div class="detail-item"><dt>模型 ID</dt><dd class="mt-mono">{{ detail?.modelId || '—' }}</dd></div>
              <div class="detail-item"><dt>名称</dt><dd>{{ detail?.name || '—' }}</dd></div>
              <div class="detail-item"><dt>类型</dt><dd><span class="mt-tag ok">{{ (detail?.kind || '—').toUpperCase() }}</span></dd></div>
              <div class="detail-item"><dt>版本</dt><dd>{{ detail?.version || '—' }}</dd></div>
              <div class="detail-item"><dt>供应商</dt><dd>{{ detail?.providerName || detail?.provider || '—' }}</dd></div>
              <div class="detail-item"><dt>仓库 ID</dt><dd class="mt-mono">{{ detail?.repoId || '—' }}</dd></div>
            </dl>
          </section>
          <section class="detail-section">
            <h4>运行配置</h4>
            <dl class="detail-list">
              <div class="detail-item"><dt>后端</dt><dd class="mt-mono">{{ detail?.backendName || '—' }}</dd></div>
              <div class="detail-item"><dt>部署方式</dt><dd>{{ detail?.deployment || '—' }}</dd></div>
              <div class="detail-item"><dt>最小显存</dt><dd>{{ detail?.minVramGb != null ? `${detail.minVramGb} GB` : '—' }}</dd></div>
              <div class="detail-item"><dt>权重格式</dt><dd class="mt-mono">{{ detail?.weightFormat || '—' }}</dd></div>
              <div class="detail-item"><dt>许可证</dt><dd>{{ detail?.license || '—' }}</dd></div>
              <div class="detail-item"><dt>状态</dt><dd>{{ detail?.status || '—' }}</dd></div>
              <div class="detail-item"><dt>托管状态</dt><dd>{{ detail?.managedStatus === 'enabled' ? t('models.managed.on') : t('models.managed.off') }}</dd></div>
              <div class="detail-item"><dt>能力来源</dt><dd>{{ detail?.capabilitySource || '—' }}</dd></div>
              <div class="detail-item"><dt>能力更新时间</dt><dd>{{ detail?.capabilityUpdatedAt || '—' }}</dd></div>
            </dl>
          </section>
          <section class="detail-section">
            <h4>备注</h4>
            <p class="detail-note">{{ detail?.notes || '暂无备注' }}</p>
          </section>
        </div>

        <div v-show="detailTab === 2 && detailShowCapabilities">
          <p class="mt-faint" style="margin-top: 0">
            {{ detail?.kind === 'stt' ? 'STT 模型固定包含情感、方言、语言 3 项能力。' : 'TTS 模型包含音色、情感、方言、语速、语言 5 项能力。' }}
          </p>
          <div class="detail-cap-grid">
            <div v-for="row in detailCapRows" :key="row.key" class="detail-cap-card">
              <div class="detail-cap-head">
                <strong>{{ row.label }}</strong>
                <span class="mt-tag" :class="row.supported ? 'ok' : ''">{{ row.supported ? '已支持' : '未声明' }}</span>
              </div>
              <dl class="detail-cap-list">
                <div><dt>可选列表</dt><dd>{{ row.items }}</dd></div>
                <div><dt>默认值</dt><dd>{{ row.def }}</dd></div>
                <div v-if="row.extra"><dt>说明</dt><dd>{{ row.extra }}</dd></div>
              </dl>
            </div>
          </div>
        </div>

        <div v-show="detailTab === 3">
          <section class="detail-section">
            <h4>{{ t('models.detail.load') }}</h4>
            <dl v-if="detailLoadRows.length" class="detail-list">
              <div v-for="[key, value] in detailLoadRows" :key="key" class="detail-item">
                <dt class="mt-mono">{{ key }}</dt>
                <dd class="mt-mono">{{ typeof value === 'object' ? JSON.stringify(value) : String(value ?? '—') }}</dd>
              </div>
            </dl>
            <p v-else class="detail-note">暂无加载参数</p>
          </section>
          <section class="detail-section">
            <h4>元数据信息</h4>
            <dl class="detail-list">
              <div class="detail-item"><dt>元数据版本</dt><dd>{{ detail?.metadataSchemaVersion ?? '—' }}</dd></div>
              <div class="detail-item"><dt>来源</dt><dd>{{ detail?.source || '—' }}</dd></div>
              <div class="detail-item"><dt>同步时间</dt><dd>{{ detail?.syncedAt || '—' }}</dd></div>
            </dl>
          </section>
        </div>
      </div>
      <div class="mt-actions">
        <button v-if="detail && detail.kind === 'tts'" class="mt-btn" :disabled="previewLoading"
          @click="playPreview(detail)">{{ previewLoading ? '合成中…' : '试听' }}</button>
        <button class="mt-btn" @click="detail = null">{{ t('common.close') }}</button>
      </div>
    </dialog>

    <dialog ref="formDialog" class="mt-dialog wide" @close="showForm = false">
      <div class="mt-head"><h3>{{ isEdit ? '编辑模型卡片' : t('models.card.create') }}</h3>
        <button class="mt-btn" @click="showForm = false">✕</button></div>
      <div class="mt-body">
        <div class="mt-tabs" role="tablist">
          <button class="mt-tab" :class="{ active: formTab === 1 }" type="button" @click="formTab = 1">1. 基本信息</button>
          <button v-if="showCapabilities" class="mt-tab" :class="{ active: formTab === 2 }" type="button" @click="formTab = 2">2. 能力配置</button>
          <button class="mt-tab" :class="{ active: formTab === 3 }" type="button" @click="formTab = 3">{{ showCapabilities ? '3' : '2' }}. 确认保存</button>
        </div>

        <div v-show="formTab === 1" class="mt-grid">
          <label class="mt-field"><span>{{ t('models.col.id') }}<em v-if="!isEdit">*</em></span>
            <input v-model="form.modelId" data-field="modelId" maxlength="128" :disabled="isEdit" /></label>
          <label class="mt-field"><span>{{ t('models.col.name') }}</span>
            <input v-model="form.name" maxlength="128" /></label>
          <label class="mt-field"><span>{{ t('models.col.provider') }}</span>
            <select v-model="form.providerId" data-field="providerId">
              <option value="">—</option>
              <option v-for="item in store.providers" :key="item.providerId" :value="item.providerId">{{ item.name }}</option>
            </select></label>
          <label class="mt-field"><span>{{ t('models.col.backend') }}</span>
            <select v-model="form.backendName" data-field="backendName" :disabled="isEdit">
              <option value="">—</option>
              <option v-for="item in store.backends" :key="item.backendKey" :value="item.backendKey">
                {{ item.backendKey }}{{ item.displayName ? ' · ' + item.displayName : '' }}
              </option>
            </select></label>
          <label class="mt-field"><span>{{ t('models.col.kind') }}<em>*</em></span>
            <select v-model="form.kind" data-field="kind"><option value=""></option>
              <option v-for="item in ['stt', 'llm', 'tts', 'vad']" :key="item" :value="item">{{ item.toUpperCase() }}</option>
            </select></label>
          <label class="mt-field"><span>{{ t('models.card.fields.version') }}</span>
            <input v-model="form.version" maxlength="64" /></label>
          <label class="mt-field"><span>{{ t('models.card.fields.deployment') }}</span>
            <select v-model="form.deployment"><option value="local">local</option><option value="cloud">cloud</option></select></label>
          <label class="mt-field"><span>{{ t('models.card.fields.vram') }}</span>
            <input v-model.number="form.minVramGb" type="number" min="0" step="0.1" /></label>
          <label class="mt-field wide"><span>{{ t('models.card.fields.repoId') }}</span>
            <input v-model="form.repoId" maxlength="256" /></label>
          <label class="mt-field wide"><span>{{ t('models.col.notes') }}</span>
            <textarea v-model="form.notes" rows="2" /></label>
        </div>

        <div v-show="formTab === 2 && showCapabilities">
          <p class="mt-faint" style="margin-top: 0">
            {{ isStt ? 'STT 模型固定包含情感、方言、语言 3 项能力。' : 'TTS 模型包含音色、情感、方言、语速、语言 5 项能力。' }}
          </p>
          <div class="cap-rows">
            <div v-if="isTts" class="cap-row">
              <label class="cap-check"><input v-model="form.voiceOn" type="checkbox" @change="ensureDefaults" /> 音色</label>
              <input v-model="form.voiceIds" class="cap-list" placeholder="音色列表，逗号分隔，如 v1,v2" @change="ensureDefaults" />
              <select v-if="form.voiceOn && voiceOptions.length" v-model="form.voiceDefault" class="cap-default">
                <option v-for="o in voiceOptions" :key="o" :value="o">{{ o }}</option>
              </select>
              <input v-else v-model="form.voiceDefault" class="cap-default" :disabled="!form.voiceOn" placeholder="默认音色" />
            </div>
            <div class="cap-row">
              <label class="cap-check"><input v-model="form.emotionOn" type="checkbox" @change="ensureDefaults" /> 情感</label>
              <input v-model="form.emotionList" class="cap-list" list="dict-emotion-options" placeholder="情感列表，逗号分隔，如 neutral,happy" @change="ensureDefaults" />
              <select v-if="form.emotionOn && emotionOptions.length" v-model="form.emotionDefault" class="cap-default">
                <option v-for="o in emotionOptions" :key="o" :value="o">{{ o }}</option>
              </select>
              <input v-else v-model="form.emotionDefault" class="cap-default" :disabled="!form.emotionOn" placeholder="默认情感" />
            </div>
            <div class="cap-row">
              <label class="cap-check"><input v-model="form.langOn" type="checkbox" @change="ensureDefaults" /> 语言</label>
              <input v-model="form.langs" class="cap-list" list="dict-language-options" placeholder="语言列表，逗号分隔，如 zh-CN,en-US" @change="ensureDefaults" />
              <select v-if="form.langOn && languageOptions.length" v-model="form.langDefault" class="cap-default">
                <option v-for="o in languageOptions" :key="o" :value="o">{{ o }}</option>
              </select>
              <input v-else v-model="form.langDefault" class="cap-default" :disabled="!form.langOn" placeholder="默认语言" />
            </div>
            <div class="cap-row">
              <label class="cap-check"><input v-model="form.dialectOn" type="checkbox" @change="ensureDefaults" /> 方言</label>
              <input v-model="form.dialects" class="cap-list" list="dict-dialect-options" placeholder="code:label:language;... 如 zh-CN:mandarin:普通话:zh-CN" @change="ensureDefaults" />
              <select v-if="form.dialectOn && dialectOptions.length" v-model="form.dialectDefault" class="cap-default">
                <option v-for="d in dialectListOf()" :key="d.code" :value="d.code">{{ d.label }} ({{ d.code }})</option>
              </select>
              <input v-else v-model="form.dialectDefault" class="cap-default" :disabled="!form.dialectOn" placeholder="默认方言 code" />
            </div>
            <div v-if="isTts" class="cap-row">
              <label class="cap-check"><input v-model="form.speedOn" type="checkbox" @change="ensureDefaults" /> 语速</label>
              <input v-model="form.speedList" class="cap-list" list="dict-speed-options" placeholder="语速列表，逗号分隔，如 0.5,0.75,1,1.25,1.5,2" @change="ensureDefaults" />
              <select v-if="form.speedOn && speedOptions.length" v-model="form.speedDefault" class="cap-default">
                <option v-for="o in speedOptions" :key="o" :value="o">{{ o }}x</option>
              </select>
              <input v-else v-model="form.speedDefault" class="cap-default" :disabled="!form.speedOn" placeholder="默认语速" />
            </div>
          </div>
          <!-- 字典候选：来自模型能力元数据字典，仅作输入提示，不自动写入 -->
          <datalist id="dict-emotion-options">
            <option v-for="o in dictEmotionCodes" :key="o" :value="o" />
          </datalist>
          <datalist id="dict-language-options">
            <option v-for="o in dictLanguageCodes" :key="o" :value="o" />
          </datalist>
          <datalist id="dict-dialect-options">
            <option v-for="o in dictDialectEntries" :key="o.value" :value="o.value" :label="o.label" />
          </datalist>
          <datalist id="dict-speed-options">
            <option v-for="o in dictSpeedCodes" :key="o" :value="o" />
          </datalist>
        </div>

        <div v-show="formTab === 3">
          <dl class="mt-grid">
            <dt class="mt-muted">模型 ID</dt><dd class="mt-mono">{{ form.modelId || '—' }}</dd>
            <dt class="mt-muted">名称</dt><dd>{{ form.name || '—' }}</dd>
            <dt class="mt-muted">类型</dt><dd>{{ (form.kind || '—').toUpperCase() }}</dd>
            <dt class="mt-muted">能力维度</dt>
            <dd>
              <template v-if="isTts">音色、情感、方言、语速、语言</template>
              <template v-else-if="isStt">情感、方言、语言</template>
              <template v-else>无</template>
            </dd>
          </dl>
        </div>

        <div v-if="formError" class="mt-error">{{ formError }}</div>
      </div>
      <div class="mt-actions">
        <button class="mt-btn" @click="showForm = false">{{ t('common.cancel') }}</button>
        <button v-if="formTab > 1" class="mt-btn" @click="prevStep">上一步</button>
        <button v-if="formTab < 3" class="mt-btn primary" data-action="next-step" @click="nextStep">下一步</button>
        <button v-else class="mt-btn primary" data-action="save-card" @click="save">{{ t('common.save') }}</button>
      </div>
    </dialog>
  </div>
</template>
