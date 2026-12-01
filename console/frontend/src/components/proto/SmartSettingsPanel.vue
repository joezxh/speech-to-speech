<script setup lang="ts">
// 原型 smartPanel（前台/运维共用）：agent 拉取当前参数与日志 + AI 故障分析 + 逐条应用。
// 结构逐字对齐 console/design/console-refactor-demo.html 的 smartPanel(m, mode)。
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import type { FrontField } from '@/api/settings'
import { useFrontSettingsStore } from '@/stores/settings'
import { useSmartSettingsStore } from '@/stores/smartSettings'

const props = defineProps<{ machineId: string; mode: 'live' | 'deploy' }>()
const emit = defineEmits<{ apply: [key: string, value: string] }>()
const { t } = useI18n()
const store = useSmartSettingsStore()
const frontStore = useFrontSettingsStore()

const fault = ref('')

watch(
  () => props.machineId,
  (value, previous) => {
    if (value && value !== previous) {
      store.reset()
      void store.fetch(value)
    }
  },
  { immediate: true }
)

function analyze(): void {
  void store.analyze(props.machineId, fault.value)
}

function apply(key: string, value: string): void {
  emit('apply', key, value)
}

/** 前台字段目录（后端目录真源）。live 模式用它归一推荐项；deploy 模式保持原键。 */
const frontFields = computed<FrontField[]>(() => frontStore.fields ?? [])

interface RecRow {
  key: string
  label: string
  from: string
  to: string
  reason: string
  applicable: boolean
}

/** 推荐条目的 key 先按别名、再按后缀归一到前台字段；归一不到的一律只读。 */
function normalizeRec(key: string): FrontField | undefined {
  const suffix = key.split('.').pop() ?? key
  return frontFields.value.find(
    (field) =>
      field.key === key ||
      field.catalogKey === key ||
      field.key === suffix ||
      field.catalogKey === suffix ||
      field.catalogKey.endsWith(`.${suffix}`)
  )
}

const recRows = computed<RecRow[]>(() => {
  const recs = store.data.analysis?.recommendations ?? []
  return recs.map((rec) => {
    const field = props.mode === 'live' ? normalizeRec(rec.key) : undefined
    return {
      key: field?.key ?? rec.key,
      label: field?.key ?? rec.key,
      from: rec.from,
      to: rec.to,
      reason: rec.reason,
      applicable: props.mode !== 'live' || field !== undefined
    }
  })
})
</script>

<template>
  <div class="card">
    <h3 style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap">
      {{ t('smart.title') }}
      <span class="tag accent">AI</span>

      <span style="margin-inline-start: auto; display: inline-flex; align-items: center; gap: 8px">
        <span v-if="store.data.error">{{ store.data.error.message }}</span>
        <span v-if="store.data.analyzing" class="muted">{{ t('smart.busy') }}</span>
       <button class="btn primary sm" :disabled="store.data.analyzing || !machineId" @click="analyze">
        {{ t('smart.analyze') }}
        </button>
      </span>
    </h3>


    <textarea
      v-model="fault"
      class="fin fault-input"
      rows="1"
      :aria-label="t('smart.fault')"
      :placeholder="t('smart.faultPlaceholder')"
    ></textarea>

    <div v-if="store.data.analysis" style="margin-top: 12px">
      <p class="note">{{ store.data.analysis.summary }}</p>
      <p v-if="store.data.analysis.source === 'rules'" class="note">{{ t('smart.rulesNote') }}</p>
      <div v-for="rec in recRows" :key="rec.key" class="rec">
        <div class="rec-top">
          <span class="rname mono">{{ rec.label }}</span>
          <span class="mono">{{ rec.from || '—' }} → <b>{{ rec.to }}</b></span>
          <button v-if="rec.applicable" class="btn sm" @click="apply(rec.key, rec.to)">
            {{ t('smart.apply') }}
          </button>
        </div>
        <div class="p-risk">{{ rec.reason }}</div>
      </div>
    </div>
  </div>
</template>

<style scoped lang="less">
textarea.fault-input {
  min-height: 0;
  resize: none;
  line-height: 1.4;
}
</style>