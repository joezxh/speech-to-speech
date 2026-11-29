import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import * as api from '@/api/models'
import type { BackendDetail, ModelCard, SyncResult } from '@/api/models'

export const useModelsStore = defineStore('models', () => {
  const rows = ref<ModelCard[]>([])
  const backend = ref<BackendDetail | null>(null)
  const filter = ref<{ kind: string; search: string }>({ kind: '', search: '' })
  const loading = ref(false)
  const error = ref('')

  const kinds = computed(() => [...new Set(rows.value.map((row) => row.kind))].sort())
  const visible = computed(() =>
    rows.value.filter(
      (row) =>
        (!filter.value.kind || row.kind === filter.value.kind) &&
        (!filter.value.search || `${row.name} ${row.modelId}`.toLowerCase().includes(filter.value.search.toLowerCase()))
    )
  )

  async function load(): Promise<void> {
    loading.value = true
    error.value = ''
    try {
      rows.value = (await api.listModels(filter.value)).items
    } catch (caught) {
      error.value = caught instanceof Error ? caught.message : String(caught)
      rows.value = []
    } finally {
      loading.value = false
    }
  }

  async function loadBackend(key: string): Promise<void> {
    backend.value = await api.getBackend(key)
  }

  async function saveManaged(modelId: string, body: { managedStatus?: string; managedNotes?: string }): Promise<boolean> {
    try {
      const updated = await api.updateModel(modelId, body)
      const index = rows.value.findIndex((row) => row.modelId === modelId)
      if (index >= 0) rows.value[index] = updated
      return true
    } catch (caught) {
      error.value = caught instanceof Error ? caught.message : String(caught)
      return false
    }
  }

  async function sync(): Promise<SyncResult | null> {
    try {
      return await api.syncModels()
    } catch (caught) {
      error.value = caught instanceof Error ? caught.message : String(caught)
      return null
    }
  }

  return { rows, backend, filter, loading, error, kinds, visible, load, loadBackend, saveManaged, sync }
})
