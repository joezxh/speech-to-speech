// stores/settings.ts — 前台设置的读写状态（spec 2026-11-28 §前端 6）。
import { defineStore } from 'pinia'
import { ref } from 'vue'

import { AppError } from '@/api/client'
import {
  settingsApi,
  type FrontField,
  type FrontSettingValue
} from '@/api/settings'

export const useFrontSettingsStore = defineStore('frontSettings', () => {
  const fields = ref<FrontField[]>([])
  const values = ref<Record<string, FrontSettingValue>>({})
  const defaults = ref<Record<string, FrontSettingValue>>({})
  const updatedAt = ref<string | null>(null)
  const updatedBy = ref<string | null>(null)
  const applied = ref<string[]>([])
  const notApplied = ref<string[]>([])
  const overridden = ref<string[]>([])
  const hotUpdateError = ref<string | null>(null)
  const hotUpdateHint = ref<string | null>(null)
  const loading = ref(false)
  const saving = ref(false)
  const error = ref<AppError | null>(null)

  function apply(snapshot: {
    fields?: FrontField[]
    values: Record<string, FrontSettingValue>
    defaults?: Record<string, FrontSettingValue>
    updatedAt?: string | null
    updatedBy?: string | null
    applied?: string[]
    notApplied?: string[]
    overridden?: string[]
    hotUpdateError?: string | null
    hotUpdateHint?: string | null
  }): void {
    if (snapshot.fields) fields.value = snapshot.fields
    values.value = snapshot.values
    if (snapshot.defaults) defaults.value = snapshot.defaults
    if (snapshot.updatedAt !== undefined) updatedAt.value = snapshot.updatedAt
    if (snapshot.updatedBy !== undefined) updatedBy.value = snapshot.updatedBy
    applied.value = snapshot.applied ?? []
    notApplied.value = snapshot.notApplied ?? []
    overridden.value = snapshot.overridden ?? []
    hotUpdateError.value = snapshot.hotUpdateError ?? null
    hotUpdateHint.value = snapshot.hotUpdateHint ?? null
  }

  async function load(): Promise<void> {
    loading.value = true
    error.value = null
    try {
      apply(await settingsApi.getFront())
    } catch (exc) {
      error.value = exc as AppError
    } finally {
      loading.value = false
    }
  }

  async function save(payload: Record<string, FrontSettingValue>): Promise<boolean> {
    saving.value = true
    error.value = null
    try {
      apply(await settingsApi.putFront(payload))
      return true
    } catch (exc) {
      error.value = exc as AppError
      return false
    } finally {
      saving.value = false
    }
  }

  async function reset(): Promise<boolean> {
    saving.value = true
    error.value = null
    try {
      apply(await settingsApi.resetFront())
      return true
    } catch (exc) {
      error.value = exc as AppError
      return false
    } finally {
      saving.value = false
    }
  }

  return {
    fields, values, defaults, updatedAt, updatedBy,
    applied, notApplied, overridden, hotUpdateError, hotUpdateHint,
    loading, saving, error, load, save, reset
  }
})