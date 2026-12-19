import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { AppError } from '@/api/client'
import * as voicesApi from '@/api/voices'
import i18n from '@/i18n'
import type { CreateVoiceForm, UpdateVoiceForm, VoiceBackend, VoiceFilter, VoiceRow } from '@/types/voice-library'

/** 从 backends 注册表派生每个 backend 对应的“模型名”。后端没存更细粒度的模型版本，
 *  这里用 backend 名本身作为展示原型列「模型」的近似值。 */
function _modelOf(backends: VoiceBackend[], backend: string): string {
  const hit = backends.find((b) => b.backend === backend)
  if (!hit) return backend
  // 如果后端 notes 里带模型版本号，优先用它（例如 qwen3-tts-1.7b）
  const m = hit.notes?.match(/\b([a-z0-9][\w.-]*)\b/i)?.[0]
  return m || backend
}

/** 音色的「模型」列：后端返回的模型名优先；没有时再按 modelId/后端派生。 */
function _modelLabelOf(
  row: VoiceRow,
  models: voicesApi.VoiceModelOption[],
  backends: VoiceBackend[]
): string {
  if (row.model) return row.model
  if (row.modelId) {
    const hit = models.find((item) => item.modelId === row.modelId)
    return hit?.name || row.modelId
  }
  return row.source === 'builtin' ? row.name : _modelOf(backends, row.backend)
}

/** 非 catalogued 的 backend 视为 external（原型 PocketTTS 即此类）。 */
function _isExternal(backends: VoiceBackend[], backend: string): boolean {
  const hit = backends.find((b) => b.backend === backend)
  return hit ? !hit.catalogued : false
}

export const useVoicesStore = defineStore('voices', () => {
  const rows = ref<VoiceRow[]>([])
  const backends = ref<VoiceBackend[]>([])
  /** 可绑定的语音模型（模型注册表 kind=tts），供创建/编辑下拉。 */
  const models = ref<voicesApi.VoiceModelOption[]>([])
  const total = ref(0)
  const filter = ref<VoiceFilter>({})
  const loading = ref(false)
  const saving = ref(false)
  /** `voice_in_use` 的 `detail` 原样留在这里，表格据此渲染「被 prod、v12 引用」。 */
  const error = ref<AppError | null>(null)

  /** 只有 `ready` 的音色能被参数页选中（§3.11.2 步骤 5）。 */
  const ready = computed(() => rows.value.filter((row) => row.status === 'ready'))
  const catalogued = computed(() => backends.value.filter((item) => item.catalogued))
  const uncatalogued = computed(() => backends.value.filter((item) => !item.catalogued))

  /** 带原型派生字段的增强行：model + external。 */
  const enrichedRows = computed(() =>
    rows.value.map((row) => ({
      ...row,
      // 「模型」列优先用后端返回的 model 展示名（见 _modelLabelOf）。
      model: _modelLabelOf(row, models.value, backends.value),
      external: _isExternal(backends.value, row.backend)
    }))
  )

  /** 原型 KPI 4 指标。 */
  const kpis = computed(() => {
    const all = rows.value
    const readyCount = all.filter((r) => r.status === 'ready').length
    const externalCount = all.filter((r) => _isExternal(backends.value, r.backend)).length
    const trainingCount = all.filter((r) => r.status === 'precomputing' || r.status === 'draft').length
    const sessions = all.reduce((acc, r) => acc + (r.refCount || 0), 0)
    return { total: all.length, ready: readyCount, external: externalCount, training: trainingCount, sessions }
  })

  async function load(next: VoiceFilter = filter.value): Promise<void> {
    filter.value = next
    loading.value = true
    error.value = null
    try {
      const data = await voicesApi.listVoices(next)
      rows.value = data.list
      total.value = data.total
    } catch (caught) {
      error.value = caught instanceof AppError ? caught : new AppError('unknown', i18n.global.t('errors.load.voiceLibrary'))
      rows.value = []
      total.value = 0
    } finally {
      loading.value = false
    }
  }

  async function loadBackends(): Promise<void> {
    try {
      backends.value = (await voicesApi.listVoiceBackends()).list
    } catch (caught) {
      error.value = caught instanceof AppError ? caught : new AppError('unknown', i18n.global.t('errors.load.backendManifest'))
    }
  }

  /** 语音模型下拉（模型注册表 kind=tts）。失败不阻塞页面，只是下拉为空。 */
  async function loadModels(): Promise<void> {
    try {
      models.value = await voicesApi.listVoiceModels()
    } catch {
      models.value = []
    }
  }

  async function create(form: CreateVoiceForm): Promise<VoiceRow | null> {
    saving.value = true
    error.value = null
    try {
      const created = await voicesApi.createVoice(form)
      await load()
      return (await voicesApi.getVoice(created.id)) as VoiceRow
    } catch (caught) {
      error.value = caught instanceof AppError ? caught : new AppError('unknown', i18n.global.t('errors.load.upload'))
      return null
    } finally {
      saving.value = false
    }
  }

  async function update(id: string, form: UpdateVoiceForm): Promise<VoiceRow | null> {
    saving.value = true
    error.value = null
    try {
      const updated = await voicesApi.updateVoice(id, form)
      await load()
      return updated
    } catch (caught) {
      error.value = caught instanceof AppError ? caught : new AppError('unknown', i18n.global.t('errors.load.update'))
      return null
    } finally {
      saving.value = false
    }
  }

  async function duplicate(id: string): Promise<boolean> {
    saving.value = true
    error.value = null
    try {
      await voicesApi.duplicateVoice(id)
      await load()
      return true
    } catch (caught) {
      error.value = caught instanceof AppError ? caught : new AppError('unknown', i18n.global.t('errors.load.clone'))
      return false
    } finally {
      saving.value = false
    }
  }

  async function remove(id: string): Promise<boolean> {
    saving.value = true
    error.value = null
    try {
      await voicesApi.deleteVoice(id)
      await load()
      return true
    } catch (caught) {
      // 409 的 `detail` 是 [{field:"profiles",value:[…]},{field:"versions",value:N}]，
      // 不在这里翻译，交给 `describeInUse` 统一成一句固定文案。
      error.value = caught instanceof AppError ? caught : new AppError('unknown', i18n.global.t('errors.load.delete'))
      return false
    } finally {
      saving.value = false
    }
  }

  /** 对 failed 状态的音色重新执行预计算（后端先把状态切回 precomputing，再后台跑）。 */
  async function retry(id: string): Promise<boolean> {
    saving.value = true
    error.value = null
    try {
      await voicesApi.retryVoice(id)
      await load()
      return true
    } catch (caught) {
      error.value = caught instanceof AppError ? caught : new AppError('unknown', i18n.global.t('errors.load.retry'))
      return false
    } finally {
      saving.value = false
    }
  }

  /** 预计算进度轮询用：单行、不打整张表。 */
  async function refreshOne(id: string): Promise<VoiceRow | null> {
    try {
      const row = await voicesApi.getVoice(id)
      const index = rows.value.findIndex((item) => item.id === id)
      if (index >= 0) rows.value[index] = row
      return row
    } catch (caught) {
      error.value = caught instanceof AppError ? caught : new AppError('unknown', i18n.global.t('errors.load.voiceDetail'))
      return null
    }
  }

  return {
    rows,
    backends,
    models,
    total,
    filter,
    loading,
    saving,
    error,
    ready,
    catalogued,
    uncatalogued,
    enrichedRows,
    kpis,
    load,
    loadBackends,
    loadModels,
    create,
    update,
    duplicate,
    remove,
    retry,
    refreshOne
  }
})
