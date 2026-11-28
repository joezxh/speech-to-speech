<script setup lang="ts">
// 原型 smartPanel（前台/运维共用）：agent 拉取当前参数与日志 + AI 故障分析 + 逐条应用。
// 结构逐字对齐 console/design/console-refactor-demo.html 的 smartPanel(m, mode)。
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import type { FrontField } from '@/api/settings'
import type { MachineParamRow } from '@/api/machineConfig'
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

/** 前台字段目录（后端目录真源）。live 模式按它裁剪表格；deploy 模式保持全部参数。 */
const frontFields = computed<FrontField[]>(() => frontStore.fields ?? [])

/** agent 行按目录键精确匹配，失败再按后缀匹配（键可能是 vad.thresh 或 thresh）。 */
function matchRow(field: FrontField, rows: MachineParamRow[]): MachineParamRow | undefined {
  const suffix = field.catalogKey.split('.').pop() ?? field.catalogKey
  return (
    rows.find((row) => row.key === field.catalogKey) ??
    rows.find((row) => row.key === field.key || row.key === suffix || row.key.endsWith(`.${suffix}`))
  )
}

interface CurrentRow {
  key: string
  actual: string
  effect: string
  src: string
}

const currentRows = computed<CurrentRow[]>(() => {
  const fetched = store.data.fetched
  if (!fetched) return []
  const rows = fetched.params
  // live 模式只列前台字段；目录还没加载出来时退回全部参数（不空表）。
  if (props.mode !== 'live' || frontFields.value.length === 0) {
    return rows.map((row) => ({
      key: row.key,
      actual: row.actual ?? row.expected ?? '—',
      effect: row.effect ?? '',
      src: row.source ?? ''
    }))
  }
  return frontFields.value.map((field) => {
    const row = matchRow(field, rows)
    return {
      key: field.key,
      actual: row?.actual ?? row?.expected ?? '—',
      effect: field.hot ? t('tpl.hot') : t('tpl.restart'),
      src: field.src ?? ''
    }
  })
})

const logText = computed(() =>
  (store.data.fetched?.logs ?? []).map((line) => (line.ts ? `[${line.ts}] ${line.text}` : line.text)).join('\n')
)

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
    <h3>
      {{ t('smart.title') }}
      <span class="hint">{{ t('smart.hint', { machine: machineId || '—' }) }}</span>
      <span class="tag accent">AI</span>
    </h3>

    <div class="rowline">
      <button class="btn sm" :disabled="store.data.loading || !machineId" @click="store.fetch(machineId)">
        {{ t('smart.fetch') }}
      </button>
      <span class="muted">{{ t('smart.fetchHint') }}</span>
      <span class="spacer"></span>
      <span v-if="store.data.fetched" class="tag ok">{{ t('smart.fetched') }}</span>
    </div>

    <p v-if="store.data.error" class="note">{{ store.data.error.message }}</p>

    <template v-if="store.data.fetched">
      <div class="tscroll">
        <table class="tbl">
          <thead>
            <tr>
              <th>{{ t('smart.currentCol.key') }}</th>
              <th>{{ t('smart.currentCol.actual') }}</th>
              <th>{{ t('smart.currentCol.effect') }}</th>
              <th>{{ t('smart.currentCol.src') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in currentRows" :key="row.key">
              <td class="mono">{{ row.key }}</td>
              <td class="mono">{{ row.actual }}</td>
              <td>{{ row.effect }}</td>
              <td class="mono">{{ row.src }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <pre v-if="logText" class="smart-log">{{ logText }}</pre>
    </template>

    <div class="field" style="margin-top: 14px">
      <label>{{ t('smart.fault') }}</label>
      <textarea v-model="fault" class="fin" rows="2" :placeholder="t('smart.faultPlaceholder')"></textarea>
    </div>

    <div class="rowline">
      <button class="btn primary sm" :disabled="store.data.analyzing" @click="analyze">
        {{ t('smart.analyze') }}
      </button>
      <span v-if="store.data.analyzing" class="muted">{{ t('smart.busy') }}</span>
    </div>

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