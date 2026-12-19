// stores/settings.ts — 前台设置字段的只读视图模型。
// 原 /settings/front 读写入口已下线；基础配置统一在控制台配置模块维护。
import { defineStore } from 'pinia'
import { ref } from 'vue'

import type { FrontField, FrontSettingValue } from '@/api/settings'

export const useFrontSettingsStore = defineStore('frontSettings', () => {
  const fields = ref<FrontField[]>([])
  const values = ref<Record<string, FrontSettingValue>>({})
  const defaults = ref<Record<string, FrontSettingValue>>({})
  const updatedAt = ref<string | null>(null)
  const updatedBy = ref<string | null>(null)
  const loading = ref(false)

  function apply(snapshot: {
    fields?: FrontField[]
    values: Record<string, FrontSettingValue>
    defaults?: Record<string, FrontSettingValue>
    updatedAt?: string | null
    updatedBy?: string | null
  }): void {
    if (snapshot.fields) fields.value = snapshot.fields
    values.value = snapshot.values
    if (snapshot.defaults) defaults.value = snapshot.defaults
    if (snapshot.updatedAt !== undefined) updatedAt.value = snapshot.updatedAt
    if (snapshot.updatedBy !== undefined) updatedBy.value = snapshot.updatedBy
  }

  return { fields, values, defaults, updatedAt, updatedBy, loading, apply }
})
