import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import * as api from '@/api/models'
import type { BackendCreatePayload, BackendDetail, BackendRow, BackendUpdatePayload, ModelCard, ModelConfigResult, ModelCreatePayload, ModelMetaUpdatePayload, Provider, ProviderCreatePayload, ProviderUpdatePayload, SyncModelsPayload, SyncResult } from '@/api/models'
import { listServices } from '@/api/services'
import type { ServiceRow } from '@/api/services'
import { filterModels, lastSyncOf } from '@/views/models.viewmodel'

export const useModelsStore = defineStore('models', () => {
  const rows = ref<ModelCard[]>([])
  const providers = ref<Provider[]>([])
  const backends = ref<BackendRow[]>([])
  const services = ref<ServiceRow[]>([])
  const filter = ref<{ kind: string; search: string; providerId: string }>({
    kind: 'all',
    search: '',
    providerId: 'all'
  })
  const loading = ref(false)
  const error = ref('')
  const lastSyncResult = ref<SyncResult | null>(null)
  const lastSyncScope = ref<'all' | 'agents'>('all')
  const lastSyncError = ref('')

  const kinds = computed(() => [...new Set(rows.value.map((row) => row.kind))].sort())
  const visible = computed(() => filterModels(rows.value, filter.value))
  const lastSyncedAt = computed(() => lastSyncOf(rows.value))
  const backendByName = computed(() =>
    backends.value.reduce<Record<string, BackendRow>>((map, item) => {
      map[item.backendKey] = item
      return map
    }, {})
  )
  const providerCounts = computed(() => {
    const map: Record<string, number> = { all: rows.value.length }
    for (const row of rows.value) {
      const key = row.providerId ?? 'self'
      map[key] = (map[key] ?? 0) + 1
    }
    return map
  })

  function messageOf(caught: unknown): string {
    return caught instanceof Error ? caught.message : String(caught)
  }

  async function loadProviders(): Promise<void> {
    try {
      providers.value = (await api.listProviders()).items
    } catch (caught) {
      error.value = messageOf(caught)
      providers.value = []
    }
  }

  async function loadBackends(): Promise<void> {
    try {
      backends.value = (await api.listBackends()).items
    } catch (caught) {
      error.value = messageOf(caught)
      backends.value = []
    }
  }

  async function load(): Promise<void> {
    loading.value = true
    error.value = ''
    try {
      rows.value = (await api.listModels()).items
      await Promise.all([loadBackends(), loadProviders()])
    } catch (caught) {
      error.value = messageOf(caught)
      rows.value = []
      backends.value = []
      providers.value = []
    } finally {
      loading.value = false
    }
  }

  async function loadBackend(key: string): Promise<BackendDetail | null> {
    try {
      return await api.getBackend(key)
    } catch (caught) {
      error.value = messageOf(caught)
      return null
    }
  }

  const modelConfigCache = new Map<string, ModelConfigResult>()

  async function resolveModelConfig(
    modelId: string,
    stage: string
  ): Promise<ModelConfigResult | null> {
    const cacheKey = `${stage}:${modelId}`
    const cached = modelConfigCache.get(cacheKey)
    if (cached) return cached
    try {
      const result = await api.getModelConfigParams(modelId, stage)
      modelConfigCache.set(cacheKey, result)
      return result
    } catch (caught) {
      error.value = messageOf(caught)
      return null
    }
  }

  async function createModel(payload: ModelCreatePayload): Promise<ModelCard | null> {
    try {
      const created = await api.createModel(payload)
      rows.value = [created, ...rows.value]
      return created
    } catch (caught) {
      error.value = messageOf(caught)
      return null
    }
  }

  async function saveManaged(
    modelId: string,
    body: { managedStatus?: string; managedNotes?: string }
  ): Promise<boolean> {
    try {
      const updated = await api.updateModel(modelId, body)
      const index = rows.value.findIndex((row) => row.modelId === modelId)
      if (index >= 0) rows.value[index] = updated
      return true
    } catch (caught) {
      error.value = messageOf(caught)
      return false
    }
  }

  async function toggleManaged(modelId: string, managed: boolean): Promise<boolean> {
    return saveManaged(modelId, { managedStatus: managed ? 'enabled' : 'disabled' })
  }

  async function saveMetadata(modelId: string, body: ModelMetaUpdatePayload): Promise<boolean> {
    return saveManaged(modelId, body)
  }

  async function sync(payload: SyncModelsPayload = {}): Promise<SyncResult | null> {
    loading.value = true
    lastSyncScope.value = payload.machineIds?.length ? 'agents' : 'all'
    lastSyncError.value = ''
    try {
      const result = await api.syncModels(payload)
      lastSyncResult.value = result
      await load()
      return result
    } catch (caught) {
      lastSyncResult.value = null
      lastSyncError.value = messageOf(caught)
      error.value = lastSyncError.value
      return null
    } finally {
      loading.value = false
    }
  }

  async function syncFromMachines(machineIds: string[]): Promise<SyncResult | null> {
    return sync({ machineIds })
  }

  async function collect(): Promise<ServiceRow[]> {
    try {
      services.value = (await listServices()).items
      return services.value
    } catch (caught) {
      error.value = messageOf(caught)
      return []
    }
  }

  async function createBackend(payload: BackendCreatePayload): Promise<BackendRow | null> {
    try {
      const created = await api.createBackend(payload)
      backends.value.push(created)
      return created
    } catch (caught) {
      error.value = messageOf(caught)
      return null
    }
  }

  async function updateBackend(key: string, payload: BackendUpdatePayload): Promise<BackendRow | null> {
    try {
      const updated = await api.updateBackend(key, payload)
      const idx = backends.value.findIndex((b) => b.backendKey === key)
      if (idx >= 0) backends.value[idx] = updated
      return updated
    } catch (caught) {
      error.value = messageOf(caught)
      return null
    }
  }

  async function removeBackend(key: string): Promise<boolean> {
    try {
      await api.deleteBackend(key)
      backends.value = backends.value.filter((b) => b.backendKey !== key)
      return true
    } catch (caught) {
      error.value = messageOf(caught)
      return false
    }
  }

  async function createProvider(payload: ProviderCreatePayload): Promise<Provider | null> {
    try {
      const created = await api.createProvider(payload)
      const idx = providers.value.findIndex((p) => p.providerId === created.providerId)
      if (idx >= 0) providers.value[idx] = created
      else providers.value.push(created)
      return created
    } catch (caught) {
      error.value = messageOf(caught)
      return null
    }
  }

  async function updateProvider(providerId: string, payload: ProviderUpdatePayload): Promise<Provider | null> {
    try {
      const updated = await api.updateProvider(providerId, payload)
      const idx = providers.value.findIndex((p) => p.providerId === providerId)
      if (idx >= 0) providers.value[idx] = updated
      return updated
    } catch (caught) {
      error.value = messageOf(caught)
      return null
    }
  }

  async function removeProvider(providerId: string): Promise<boolean> {
    try {
      await api.deleteProvider(providerId)
      providers.value = providers.value.filter((p) => p.providerId !== providerId)
      if (filter.value.providerId === providerId) filter.value.providerId = 'all'
      return true
    } catch (caught) {
      error.value = messageOf(caught)
      return false
    }
  }

  return {
    rows,
    providers,
    backends,
    services,
    filter,
    loading,
    error,
    lastSyncResult,
    lastSyncScope,
    lastSyncError,
    kinds,
    visible,
    lastSyncedAt,
    backendByName,
    providerCounts,
    load,
    loadProviders,
    loadBackend,
    resolveModelConfig,
    createModel,
    saveManaged,
    saveMetadata,
    toggleManaged,
    sync,
    syncFromMachines,
    collect,
    createBackend,
    updateBackend,
    removeBackend,
    createProvider,
    updateProvider,
    removeProvider
  }
})