<script setup lang="ts">
// 模型注册页壳：三标签页（供应商 / 后端 / 模型卡片），对齐 console/design/console-refactor-demo.html。
// KPI 与页面级采集/同步操作在此；各 Tab 的 CRUD 由 components/models/* 自足管理。
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import PKpi from '@/components/proto/PKpi.vue'
import MachineCollectDialog from '@/components/proto/MachineCollectDialog.vue'
import SyncResultDialog from '@/components/proto/SyncResultDialog.vue'
import ProviderTab from '@/components/models/ProviderTab.vue'
import BackendTab from '@/components/models/BackendTab.vue'
import CardTab from '@/components/models/CardTab.vue'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { useClusterStore } from '@/stores/cluster'
import { useMachineStore } from '@/stores/machine'
import { useModelsStore } from '@/stores/models'
import { collectOptionsOf, collectSummaryOf } from './models.viewmodel'

const { t } = useI18n()
const toast = useToast()
const auth = useAuthStore()
const store = useModelsStore()
const clusterStore = useClusterStore()
const machineStore = useMachineStore()

const activeTab = ref<'providers' | 'backends' | 'cards'>('cards')
const canSync = computed(() => auth.hasPermission('console:model:sync'))
const collectDialog = ref<InstanceType<typeof MachineCollectDialog> | null>(null)
const resultDialog = ref<InstanceType<typeof SyncResultDialog> | null>(null)
const collectBusy = ref(false)

const availableCount = computed(() => store.rows.filter((row) => row.status === 'available').length)
const plannedCount = computed(() => store.rows.filter((row) => row.status === 'planned').length)
const backendCount = computed(() => store.backends.length)
const schemaBackends = computed(() => store.backends.filter((item) => Object.keys(item.paramSchema ?? {}).length).length)
const collectOptions = computed(() => collectOptionsOf(machineStore.machines, clusterStore.current))

const tabs = computed((): Array<{ key: 'providers' | 'backends' | 'cards'; label: string; count: number }> => [
  { key: 'providers', label: t('models.tabs.providers'), count: store.providers.length },
  { key: 'backends', label: t('models.tabs.backends'), count: backendCount.value },
  { key: 'cards', label: t('models.tabs.cards'), count: store.rows.length }
])

onMounted(() => {
  void store.load()
  void store.collect()
  void (async () => {
    await clusterStore.load()
    await machineStore.fetch(clusterStore.current)
  })()
})

async function sync(): Promise<void> {
  const result = await store.sync()
  if (result) {
    toast.push(t('models.toast.synced', {
      a: result.summary.added.length,
      b: result.summary.changed.length,
      c: result.summary.removed.length
    }))
  } else {
    toast.push(t('models.syncResult.error', { message: store.lastSyncError || store.error }), 'bad')
  }
  resultDialog.value?.show()
}

function openSyncResult(): void {
  resultDialog.value?.show()
}

async function openCollect(): Promise<void> {
  await clusterStore.load()
  await machineStore.fetch(clusterStore.current)
  collectDialog.value?.show()
}

async function runCollect(machineIds: string[]): Promise<void> {
  collectBusy.value = true
  const result = await store.syncFromMachines(machineIds)
  collectBusy.value = false
  if (!result) {
    toast.push(t('models.collect.failed', { message: store.lastSyncError || store.error }), 'bad')
    collectDialog.value?.setError(store.lastSyncError || store.error)
    return
  }
  collectDialog.value?.setResult(result)
  const summary = collectSummaryOf(result, machineIds)
  toast.push(t('models.collect.result', {
    ok: summary.ok,
    bad: summary.degraded.length,
    added: summary.added,
    changed: summary.changed
  }))
}
</script>

<template>
  <div class="sv-page">
    <header class="page-head">
      <h1>{{ t('nav.models') }}</h1>
      <p>{{ t('models.desc') }}</p>
    </header>

    <div class="grid g4">
      <PKpi :label="t('models.kpi.cards')" :value="store.rows.length" :sub="`${t('models.kpi.available')}: ${availableCount}`" />
      <PKpi :label="t('models.kpi.backends')" :value="backendCount" :sub="`${t('models.kpi.schemas')}: ${schemaBackends}`" />
      <PKpi :label="t('models.kpi.planned')" :value="plannedCount" :sub="t('models.status.planned')" />
      <PKpi :label="t('models.synced')" :value="store.lastSyncedAt || t('models.never')" :sub="t('models.syncHint')" />
    </div>

    <div class="card" style="margin-top: 16px">
      <div class="mt-tabs" role="tablist">
        <button v-for="item in tabs" :key="item.key" class="mt-tab" :class="{ active: activeTab === item.key }"
          role="tab" :aria-selected="activeTab === item.key" type="button" @click="activeTab = item.key">
          {{ item.label }} ({{ item.count }})
        </button>
      </div>
      <!-- 采集/同步只属于后端 Tab：同步的是后端承载的模型数据；供应商与卡片 Tab 不显示、不触发 -->
      <div v-if="canSync && activeTab === 'backends'" class="rowline" data-model-sync-actions
        style="justify-content: flex-end; margin-bottom: 12px">
        <button class="btn sm" data-action="agent-collect" type="button" :disabled="collectBusy || store.loading" @click="openCollect">{{ t('models.agent.collect') }}</button>
        <button class="btn sm" data-action="sync-result" type="button" :disabled="store.loading" @click="openSyncResult">{{ t('models.syncResult.open') }}</button>
        <button class="btn sm" data-action="full-sync" type="button" :disabled="store.loading" @click="sync">{{ t('models.sync') }}</button>
      </div>

      <ProviderTab v-show="activeTab === 'providers'" />
      <BackendTab v-show="activeTab === 'backends'" />
      <CardTab v-show="activeTab === 'cards'" />
    </div>

    <MachineCollectDialog ref="collectDialog" :options="collectOptions" :cluster="clusterStore.current"
      :busy="collectBusy" @collect="runCollect" />
    <SyncResultDialog ref="resultDialog" :result="store.lastSyncResult" :error="store.lastSyncError"
      :scope="store.lastSyncScope" />
  </div>
</template>

<style scoped>
.mt-tabs { display: flex; gap: 10px; margin-bottom: 12px; }
.mt-tab { padding: 6px 16px; border-radius: 999px; border: 1px solid var(--s2s-color-border-strong); background: transparent; color: var(--s2s-color-muted); font: inherit; font-size: 13px; cursor: pointer; }
.mt-tab.active { background: color-mix(in srgb, var(--s2s-color-accent) 16%, transparent); border-color: var(--s2s-color-accent); color: var(--s2s-color-accent); }
</style>
