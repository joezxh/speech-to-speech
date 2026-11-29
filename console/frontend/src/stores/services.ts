import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import * as api from '@/api/services'
import type { ServiceInput, ServiceRow } from '@/api/services'

export const useServicesStore = defineStore('services', () => {
  const rows = ref<ServiceRow[]>([])
  const selected = ref<string>('')
  const loading = ref(false)
  const error = ref('')

  const current = computed(() => rows.value.find((row) => row.serviceId === selected.value) ?? null)

  async function load(): Promise<void> {
    loading.value = true
    error.value = ''
    try {
      rows.value = (await api.listServices()).items
      if (!rows.value.some((row) => row.serviceId === selected.value)) {
        selected.value = rows.value[0]?.serviceId ?? ''
      }
    } catch (caught) {
      error.value = caught instanceof Error ? caught.message : String(caught)
      rows.value = []
    } finally {
      loading.value = false
    }
  }

  async function create(body: ServiceInput): Promise<boolean> {
    try {
      await api.createService(body)
      await load()
      return true
    } catch (caught) {
      error.value = caught instanceof Error ? caught.message : String(caught)
      return false
    }
  }

  async function update(serviceId: string, body: Partial<ServiceInput>): Promise<boolean> {
    try {
      await api.updateService(serviceId, body)
      await load()
      return true
    } catch (caught) {
      error.value = caught instanceof Error ? caught.message : String(caught)
      return false
    }
  }

  async function remove(serviceId: string): Promise<boolean> {
    try {
      await api.deleteService(serviceId)
      await load()
      return true
    } catch (caught) {
      error.value = caught instanceof Error ? caught.message : String(caught)
      return false
    }
  }

  return { rows, selected, loading, error, current, load, create, update, remove }
})
