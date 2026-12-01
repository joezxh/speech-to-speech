<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'

import MachinePager from '@/components/deploy/MachinePager.vue'
import DeployPipelineTab from '@/components/deploy/DeployPipelineTab.vue'
import DeployServicesTab from '@/components/deploy/DeployServicesTab.vue'
import DeployModelsTab from '@/components/deploy/DeployModelsTab.vue'
import SmartSettingsPanel from '@/components/proto/SmartSettingsPanel.vue'
import TemplatePanel from '@/components/proto/TemplatePanel.vue'
import { machineConfigApi, type AgentSyncRun, type MachineParamRow, type PullPipelineResult } from '@/api/machineConfig'
import { useMachineStore as useMachinesStore } from '@/stores/machine'
import { useAuthStore } from '@/stores/auth'
import { DASH } from '@/utils/format'
import { SCENES } from './scenes'
import {
  deployDetailRows,
  deployKpis,
  deployStack,
  groupChips,
  rowTone,
  serviceRows as serviceRowsVm,
  modelRowsFromPull,
  pullMultiInstanceHint,
  type ModelRow,
  type ParamRow,
  type ServiceRow,
} from './deploy.viewmodel'

const { t, te } = useI18n()
const route = useRoute()
const router = useRouter()
const machinesStore = useMachinesStore()
const auth = useAuthStore()

// ===== 基础状态 =====
const selectedMachine = ref(String(route.query.machine ?? ''))
const tab = ref<string>(String(route.query.tab ?? 'pipeline'))
const profile = ref<string>(String(route.query.pipeline ?? 'prod'))
const rows = ref<MachineParamRow[]>([])
const driftCount = ref(0)
const patch = ref<Record<string, string>>({})
const draftVersion = ref(0)
const notice = ref('')
const scenes = SCENES
const selectedScene = ref('')
const group = ref('ALL')

// ===== 参数作用域（默认 global） =====
const activeScope = ref<'global' | 'pipeline' | 'model' | 'service'>('global')
const PARAM_SCOPES = ['global', 'pipeline', 'model', 'service'] as const
const scopeOf = (row: MachineParamRow): 'global' | 'pipeline' | 'model' | 'service' =>
  (PARAM_SCOPES as readonly string[]).includes(row.scope ?? '')
    ? (row.scope as 'global' | 'pipeline' | 'model' | 'service')
    : 'global'
const scopeCount = (s: string) => rows.value.filter((r) => scopeOf(r) === s).length

// ===== agent 拉取状态 =====
const pulling = ref(false)
const pullResult = ref<PullPipelineResult | null>(null)
const pulledAt = ref<string | null>(null)

// ===== 跨 tab 参数下钻 + Agent 同步 =====
const selectedObject = ref<{ type: 'pipeline' | 'model' | 'service'; id: string; name: string } | null>(null)
const syncing = ref(false)
const syncResult = ref<AgentSyncRun | null>(null)
const canSync = computed(() => auth.hasPermission('console:machine:operate'))
const scopedRows = computed(() => rows.value.filter((r) => scopeOf(r) === activeScope.value))

// ===== 分页 =====
const currentPage = ref<number>(machinesStore.page || 1)
const currentPageSize = ref<number>(machinesStore.pageSize || 0)

const machine = computed(() =>
  machinesStore.machines.find((m) => m.machineId === selectedMachine.value) ?? null
)

// ===== 数据派生 =====
const grouped = computed(() => {
  const map = new Map<string, ParamRow[]>()
  for (const row of scopedRows.value) {
    const stage = row.key.split('.')[0] || 'other'
    if (!map.has(stage)) map.set(stage, [])
    map.get(stage)!.push(row)
  }
  return [...map.entries()]
})
const visibleGroups = computed(() =>
  group.value === 'ALL' ? grouped.value : grouped.value.filter(([stage]) => stage === group.value)
)
const kpis = computed(() => deployKpis(rows.value, driftCount.value, selectedScene.value))
const chips = computed(() => groupChips(scopedRows.value))
const stack = computed(() => deployStack(scopedRows.value))
const detailRows = computed(() =>
  deployDetailRows({
    machineId: machine.value?.machineId ?? '',
    addr: machine.value?.addr ?? '',
    state: machine.value?.state ?? '',
    version: machine.value?.version ?? null,
    deployedAt: machine.value?.deployedAt ?? null,
    configSource: machine.value?.configSource ?? null,
    gpu: machine.value?.gpu ?? null,
    gpuUtilPct: machine.value?.gpuUtilPct ?? null,
    lastPushAt: machine.value?.lastPushAt ?? null,
    lastPushBy: machine.value?.lastPushBy ?? '',
  })
)
const draftKeyCount = computed(() => Object.keys(patch.value).length)

// ===== 四 Tab 数据 =====
const pipelineInstances = computed(() =>
  ((machine.value?.runtime as any)?.pipeline_instances ?? []).map((i: any) => ({
    instanceId: i.instance_id ?? i.machineId,
    state: i.state ?? 'unknown',
    baseUrl: i.base_url,
    drift: false,
  }))
)
const multiInstanceHint = computed(() => pullMultiInstanceHint(pipelineInstances.value))
const pipelineSnapshot = computed(() => pullResult.value?.snapshot ?? null)
const serviceRows = computed<ServiceRow[]>(() => serviceRowsVm([], [], {}))

const modelWorkloads = ref<ModelRow[]>([])
async function loadWorkloadsFor(machineId: string): Promise<void> {
  try {
    const ws = await machinesStore.loadWorkloads(machineId)
    modelWorkloads.value = ws.map((w) => ({
      serviceId: w.kind,
      modelId: w.model,
      modelType: w.engine,
      modelParams: w.params ? JSON.stringify(w.params) : undefined,
      collectedAt: null,
      checkStatus: undefined,
      canEdit: false,
    }))
  } catch {
    modelWorkloads.value = []
  }
}
const displayedModels = computed<ModelRow[]>(() => {
  if (pullResult.value?.ok) {
    const fromAgent = modelRowsFromPull(pullResult.value)
    if (fromAgent.length) return fromAgent
  }
  return modelWorkloads.value
})

// ===== 加载 & 事件 =====
async function load(): Promise<void> {
  await machinesStore.fetch({ page: currentPage.value, pageSize: currentPageSize.value })
  if (!selectedMachine.value && machinesStore.machines.length) {
    selectedMachine.value = machinesStore.machines[0].machineId
  }
  if (!selectedMachine.value) return
  activeScope.value = 'global'
  selectedObject.value = null
  syncResult.value = null
  void loadWorkloadsFor(selectedMachine.value)
  void loadSyncLatest()
  const [view, drift, draft] = await Promise.all([
    machineConfigApi.view(selectedMachine.value),
    machineConfigApi.drift(selectedMachine.value),
    machineConfigApi.draft(selectedMachine.value),
  ])
  rows.value = view.rows
  driftCount.value = drift.drift_count
  patch.value = draft.values
  draftVersion.value = draft.version
}

watch(
  () => route.query.machine,
  (v) => {
    if (!v) return
    selectedMachine.value = String(v)
    void load()
  }
)
watch(
  () => route.query.tab,
  (v) => { if (v) tab.value = String(v) }
)
watch(tab, (v) => {
  if (route.query.tab !== v) void router.push({ query: { ...route.query, tab: v } })
})
watch(
  () => route.query.pipeline,
  (v) => { if (v) profile.value = String(v) }
)
watch(profile, (v) => {
  if (route.query.pipeline !== v) void router.push({ query: { ...route.query, pipeline: v } })
})

function applyTemplate(values: Record<string, string>): void {
  Object.assign(patch.value, values)
  notice.value = t('templates.panel.applyNote')
}

async function deploy(mode: 'push' | 'rollback'): Promise<void> {
  if (!selectedMachine.value) return
  // 下发前先把当前草稿（含 SmartSettings / 模板 / 行内编辑）持久化，与原型「写入草稿即生效」一致
  if (mode === 'push') {
    await machineConfigApi.putDraft(selectedMachine.value, patch.value, draftVersion.value)
  }
  await machineConfigApi.deploy(selectedMachine.value, mode)
  notice.value = mode === 'push' ? t('deploy.noticePublished') : t('deploy.noticeRollback')
  await load()
}

// 编辑器不支持 node 深链，行内跳转降级为无操作
function goEditor(_nodeId: string, _profile?: string): void { /* no-op */ }

async function doPull(instanceId: string): Promise<void> {
  if (!selectedMachine.value) return
  pulling.value = true
  notice.value = ''
  try {
    const result = await machineConfigApi.pullPipeline(selectedMachine.value, instanceId)
    pullResult.value = result
    pulledAt.value = new Date().toISOString()
    if (result.ok && !result.degraded) {
      notice.value = t('agent.fetched', { time: new Date().toLocaleString() })
    } else if (result.degraded) {
      notice.value = t('agent.degraded', { reason: result.reason ?? 'unknown' })
    }
    const [view, drift] = await Promise.all([
      machineConfigApi.view(selectedMachine.value),
      machineConfigApi.drift(selectedMachine.value),
    ])
    rows.value = view.rows
    driftCount.value = drift.drift_count
  } finally {
    pulling.value = false
  }
}

// ===== 跨 tab 下钻：选中 pipeline/model/service 后跳到 params 对应作用域 =====
const SCOPE_BY_OBJECT: Record<string, 'global' | 'pipeline' | 'model' | 'service'> = {
  pipeline: 'pipeline',
  model: 'model',
  service: 'service',
}
function selectObject(type: 'pipeline' | 'model' | 'service', id: string, name?: string): void {
  selectedObject.value = { type, id, name: name || id }
  activeScope.value = SCOPE_BY_OBJECT[type]
  group.value = 'ALL'
  tab.value = 'params'
}
function clearSelectedObject(): void {
  selectedObject.value = null
}

// ===== Agent 同步 =====
async function loadSyncLatest(): Promise<void> {
  if (!selectedMachine.value) {
    syncResult.value = null
    return
  }
  try {
    syncResult.value = await machineConfigApi.agentSyncLatest(selectedMachine.value)
  } catch {
    syncResult.value = null
  }
}
async function doAgentSync(): Promise<void> {
  if (!selectedMachine.value || !canSync.value) return
  syncing.value = true
  notice.value = ''
  try {
    const run = await machineConfigApi.agentSync(selectedMachine.value, 30)
    syncResult.value = run
    notice.value = t('deploy.agentSync.success')
    const [view, drift] = await Promise.all([
      machineConfigApi.view(selectedMachine.value),
      machineConfigApi.drift(selectedMachine.value),
    ])
    rows.value = view.rows
    driftCount.value = drift.drift_count
  } catch (e: any) {
    notice.value = t('deploy.agentSync.failed', { message: e?.message ?? 'unknown' })
  } finally {
    syncing.value = false
  }
}

// ===== 模板确认应用到机器（应用草稿 + 下发 push） =====
async function confirmApplyTemplate(values: Record<string, string>): Promise<void> {
  Object.assign(patch.value, values)
  try {
    await deploy('push')
    notice.value = t('deploy.template.applied')
  } catch (e: any) {
    notice.value = t('deploy.template.appliedFailed', { message: e?.message ?? 'unknown' })
  }
}

function onPagerPageChange(v: number): void {
  currentPage.value = v
  void machinesStore.fetch({ page: v, pageSize: currentPageSize.value })
}
function onPagerPageSizeChange(v: number): void {
  currentPageSize.value = v
  currentPage.value = 1
  void machinesStore.fetch({ page: 1, pageSize: v })
}

// ===== 参数表辅助 =====
function onParamInput(key: string, value: string): void {
  patch.value = { ...patch.value, [key]: value }
}
function resetParam(row: ParamRow): void {
  patch.value = { ...patch.value, [row.key]: row.expected ?? '' }
}
function rowToneClass(row: ParamRow): string {
  const tone = rowTone({ ...row, draft: patch.value[row.key] })
  if (tone === 'ops') return 'opsrow'
  return tone ?? ''
}
function rowTitle(row: ParamRow): string {
  return [row.what, row.impact, row.changeCost, row.sourceRef].filter(Boolean).join(' · ')
}
function effectTagClass(eff: string): string {
  if (eff === 'hot') return 'ok'
  if (eff === 'both') return 'accent'
  return eff ? 'warn' : ''
}
function effectLabel(eff: string): string {
  if (eff === 'hot') return t('deploy.effect.hot')
  if (eff === 'both') return t('deploy.effect.startupHot')
  if (eff === 'startup' || eff === 'restart') return t('deploy.effect.startup')
  return ''
}
function exposureLabel(exp: string): string {
  const key = `deploy.exposure.${exp}`
  return te(key) ? t(key) : exp
}
function riskLabel(rk: string): string {
  const key = `deploy.risk.${rk}`
  return te(key) ? t(key) : rk
}
function sceneLabel(name: string): string {
  const found = scenes.find((s) => s.name === name)
  return found ? found.note : ''
}

onMounted(() => {
  void load()
})
</script>

<template>
  <section class="deploy-page">
    <!-- 页首 -->
    <div class="page-head">
      <h1>{{ t('deploy.pageTitle') }}</h1>
      <p>{{ t('deploy.pageDesc') }}</p>
    </div>

    <!-- 机器选择条 -->
    <MachinePager
      :items="machinesStore.machines.map((m) => ({
        machineId: m.machineId,
        state: m.state,
        platform: m.platform || 'gpu',
      }))"
      :total="machinesStore.total"
      :page="machinesStore.page || currentPage"
      :page-size="machinesStore.pageSize || currentPageSize"
      :selected-id="selectedMachine"
      @update:selected-id="(v) => { selectedMachine = v; void machinesStore.fetch({ page: currentPage, pageSize: currentPageSize }); void load() }"
      @update:page="onPagerPageChange"
      @update:page-size="onPagerPageSizeChange"
    />

    <!-- 离线提示 -->
    <p v-if="machine && machine.state === 'bad'" class="note">
      {{ t('deploy.offline', { machine: machine.machineId }) }}
    </p>
    <p v-if="notice" class="note">{{ notice }}</p>

    <!-- 统计行：4 个统计 + AI 故障分析 + Agent 同步，共 6 个圆角面板 -->
    <div class="grid top-stats-grid">
      <div class="kpi">
        <div class="label">{{ t('deploy.paramsTitle') }}</div>
        <div class="value" :style="kpis.drift ? { color: 'var(--s2s-color-warning)' } : {}">{{ kpis.params }}</div>
        <div class="sub">{{ t('deploy.kpi.drift') }}: {{ kpis.drift }}</div>
      </div>
      <div class="kpi">
        <div class="label">{{ t('deploy.kpi.ops') }}</div>
        <div class="value" style="color: var(--s2s-color-danger)">{{ kpis.ops }}</div>
        <div class="sub">{{ t('deploy.kpi.opsHint') }}</div>
      </div>
      <div class="kpi">
        <div class="label">{{ t('deploy.kpi.hot') }}</div>
        <div class="value" style="color: var(--s2s-color-cyan)">{{ kpis.hot }}</div>
        <div class="sub">{{ t('deploy.kpi.hotHint') }}</div>
      </div>
      <div class="kpi">
        <div class="label">{{ t('deploy.kpi.scene') }}</div>
        <div class="value">{{ kpis.scene ? sceneLabel(kpis.scene) : t('deploy.scene.none') }}</div>
        <div class="sub">{{ t('deploy.scene.title') }}</div>
      </div>
      <SmartSettingsPanel
        v-if="machine"
        :machine-id="machine.machineId"
        mode="deploy"
        @apply="(key, value) => applyTemplate({ [key]: value })"
      />
      <div class="card sync-card" v-if="machine">
        <div class="rowline" style="justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 8px">
          <h3 style="margin: 0">{{ t('deploy.agentSync.title') }}</h3>
          <button v-if="canSync" class="btn primary btn--sized" :disabled="syncing" @click="doAgentSync">
            {{ syncing ? t('deploy.agentSync.syncing') : t('deploy.agentSync.button') }}
          </button>
        </div>
        <template v-if="syncResult">
          <div class="rowline" style="gap: 12px; flex-wrap: wrap">
            <span class="tag" :class="syncResult.status === 'ok' ? 'ok' : syncResult.status === 'partial' ? 'accent' : 'warn'">
              {{ t(`deploy.agentSync.status.${syncResult.status}`) }}
            </span>
            <span class="hint">{{ t('deploy.agentSync.started', { time: syncResult.startedAt || DASH }) }}</span>
            <span v-if="syncResult.finishedAt" class="hint">{{ t('deploy.agentSync.finished', { time: syncResult.finishedAt }) }}</span>
            <span v-if="syncResult.actor" class="hint">{{ t('deploy.agentSync.by', { actor: syncResult.actor }) }}</span>
          </div>
          <div class="rowline sync-row" style="gap: 12px; margin-top: 6px; flex-wrap: wrap; align-items: center">
            <!-- Summary 紧凑预览 + tooltip -->
            <span class="hint">{{ t('deploy.agentSync.summary.pipelines') }} <b>{{ syncResult.summary?.pipelines ?? 0 }}</b> · {{ t('deploy.agentSync.summary.models') }} <b>{{ syncResult.summary?.models ?? 0 }}</b> · {{ t('deploy.agentSync.summary.services') }} <b>{{ syncResult.summary?.services ?? 0 }}</b> · {{ t('deploy.agentSync.summary.params') }} <b>{{ syncResult.summary?.params ?? 0 }}</b></span>
            <span class="tip" tabindex="0" role="tooltip">ⓘ
              <span class="tip-box">
                <b>{{ t('deploy.agentSync.title') }}</b>
                <br/>{{ t('deploy.agentSync.summary.pipelines') }}: <b>{{ syncResult.summary?.pipelines ?? 0 }}</b>
                <br/>{{ t('deploy.agentSync.summary.models') }}: <b>{{ syncResult.summary?.models ?? 0 }}</b>
                <br/>{{ t('deploy.agentSync.summary.services') }}: <b>{{ syncResult.summary?.services ?? 0 }}</b>
                <br/>{{ t('deploy.agentSync.summary.params') }}: <b>{{ syncResult.summary?.params ?? 0 }}</b>
              </span>
            </span>
            <!-- Missing tooltip -->
            <template v-if="syncResult.missing && (syncResult.missing.unregisteredModels?.length || syncResult.missing.unregisteredServices?.length || syncResult.missing.unmappedParams?.length)">
              <span class="tag warn" style="margin-left: auto">{{ t('deploy.agentSync.missing.title') }}</span>
              <span class="tip tip-warn" tabindex="0" role="tooltip">ⓘ
                <span class="tip-box">
                  <b>{{ t('deploy.agentSync.missing.title') }}</b>
                  <ul>
                    <li v-if="syncResult.missing.unregisteredModels?.length">{{ t('deploy.agentSync.missing.unregisteredModels') }}: {{ syncResult.missing.unregisteredModels.join(', ') }}</li>
                    <li v-if="syncResult.missing.unregisteredServices?.length">{{ t('deploy.agentSync.missing.unregisteredServices') }}: {{ syncResult.missing.unregisteredServices.join(', ') }}</li>
                    <li v-if="syncResult.missing.unmappedParams?.length">{{ t('deploy.agentSync.missing.unmappedParams') }}: {{ syncResult.missing.unmappedParams.join(', ') }}</li>
                  </ul>
                </span>
              </span>
            </template>
            <!-- Degraded tooltip -->
            <template v-if="syncResult.degraded && (syncResult.degraded.pipelineInspect || syncResult.degraded.modelSync || syncResult.degraded.machineDiagnose)">
              <span class="tag accent">{{ t('deploy.agentSync.degraded.title') }}</span>
              <span class="tip tip-accent" tabindex="0" role="tooltip">ⓘ
                <span class="tip-box">
                  <b>{{ t('deploy.agentSync.degraded.title') }}</b>
                  <ul>
                    <li v-if="syncResult.degraded.pipelineInspect">{{ t('deploy.agentSync.degraded.pipelineInspect') }}: {{ syncResult.degraded.pipelineInspect }}</li>
                    <li v-if="syncResult.degraded.modelSync">{{ t('deploy.agentSync.degraded.modelSync') }}: {{ syncResult.degraded.modelSync }}</li>
                    <li v-if="syncResult.degraded.machineDiagnose">{{ t('deploy.agentSync.degraded.machineDiagnose') }}: {{ syncResult.degraded.machineDiagnose }}</li>
                  </ul>
                </span>
              </span>
            </template>
          </div>
        </template>
        <p v-else class="hint" style="margin: 0">{{ t('deploy.agentSync.empty') }}</p>
      </div>
    </div>

    <!-- 四 Tab 切换条 -->
    <div class="tabbar" role="tablist">
      <button class="tabbtn" :class="{ active: tab === 'pipeline' }" role="tab" @click="tab = 'pipeline'">{{ t('deploy.tab.pipeline') }}</button>
      <button class="tabbtn" :class="{ active: tab === 'services' }" role="tab" @click="tab = 'services'">{{ t('deploy.tab.services') }}</button>
      <button class="tabbtn" :class="{ active: tab === 'models' }" role="tab" @click="tab = 'models'">{{ t('deploy.tab.models') }}</button>
      <button class="tabbtn" :class="{ active: tab === 'params' }" role="tab" @click="tab = 'params'">{{ t('deploy.tab.params') }}</button>
    </div>

    <!-- Pipeline Tab -->
    <template v-if="tab === 'pipeline'">
      <p v-if="multiInstanceHint" class="note warn">{{ multiInstanceHint }}</p>
      <DeployPipelineTab
        :machine-id="machine?.machineId ?? ''"
        :profile="profile"
        :instances="pipelineInstances"
        :snapshot="pipelineSnapshot"
        :selected-id="selectedObject?.type === 'pipeline' ? selectedObject.id : ''"
        @goto-editor="(inst, p) => goEditor(inst, p)"
        @goto-params="() => { tab = 'params' }"
        @select="(id) => selectObject('pipeline', id, id)"
      />
    </template>

    <!-- Services Tab -->
    <template v-if="tab === 'services'">
      <p v-if="multiInstanceHint" class="note warn">{{ multiInstanceHint }}</p>
      <DeployServicesTab
        :rows="serviceRows"
        :node-states="{}"
        :selected-id="selectedObject?.type === 'service' ? selectedObject.id : ''"
        @goto-editor="(node) => goEditor(node)"
        @goto-params="() => { tab = 'params' }"
        @select="(id) => selectObject('service', id, id)"
      />
    </template>

    <!-- Models Tab -->
    <template v-if="tab === 'models'">
      <p v-if="multiInstanceHint" class="note warn">{{ multiInstanceHint }}</p>
      <DeployModelsTab
        :workloads="displayedModels"
        :pull-result="pullResult"
        :pulling="pulling"
        :pulled-at="pulledAt"
        :selected-id="selectedObject?.type === 'model' ? selectedObject.id : ''"
        @pull="() => selectedMachine && doPull(selectedMachine)"
        @select="(id) => selectObject('model', id, id)"
      />
    </template>

    <!-- Params Tab -->
    <template v-if="tab === 'params'">
      <!-- 1. 模板 -->
      <TemplatePanel
        v-if="machine"
        :machine="{ machineId: machine.machineId, platform: machine.platform || 'gpu', driver: machine.driver || '', gpuTotalGb: machine.gpuTotalGb }"
        :rows="rows"
        :patch="patch"
        @apply="applyTemplate"
        @confirm-apply="confirmApplyTemplate"
      />

      <!-- 3. 场景（简洁卡片） -->
      <div class="card">
        <h3>{{ t('deploy.scene.title') }} <span class="hint">{{ t('deploy.kpi.scene') }}: {{ kpis.scene ? sceneLabel(kpis.scene) : t('deploy.scene.none') }}</span></h3>
        <div class="scenebar">
          <button class="chip" :class="{ active: selectedScene === '' }" @click="selectedScene = ''">{{ t('deploy.scene.none') }}</button>
          <button
            v-for="s in scenes"
            :key="s.name"
            class="chip"
            :class="{ active: selectedScene === s.name }"
            @click="selectedScene = s.name"
          >{{ s.note }}</button>
        </div>
        <p class="note">{{ t('deploy.scene.tplNote') }}</p>
        <div v-if="draftKeyCount" class="draftbar" style="margin-top: 12px">
          {{ t('deploy.scene.draftNote', { n: draftKeyCount, machine: selectedMachine }) }}
        </div>
      </div>

      <!-- 4. 部署栈 + 按组统计 + 运行时参数（同一行均分） -->
      <div class="grid g3">
        <div class="card">
          <h3>{{ t('deploy.stack') }}</h3>
          <dl class="kv">
            <template v-for="row in detailRows" :key="row.labelKey">
              <dt>{{ t(row.labelKey) }}</dt>
              <dd :class="{ mono: row.mono }">
                <span v-if="row.tagClass" class="tag" :class="row.tagClass">{{ row.value || DASH }}</span>
                <span v-else-if="row.statusRow && row.value">{{ t(`machines.status.${row.value}`) }}</span>
                <span v-else-if="row.valueKey && row.params">{{ t(row.valueKey, row.params) }}</span>
                <span v-else-if="row.labelKey === 'deploy.field.configSource' && row.value === 'console'">{{ t('deploy.source.console') }}</span>
                <span v-else>{{ row.value || DASH }}</span>
              </dd>
            </template>
          </dl>
          <div class="rowline">
            <button class="btn primary" @click="deploy('push')">{{ t('deploy.push') }}</button>
            <button class="btn" @click="deploy('rollback')">{{ t('deploy.rollback') }}</button>
          </div>
        </div>

        <div class="card">
          <h3>{{ t('deploy.byGroup') }} <span class="hint">{{ t('deploy.groupCount') }}</span></h3>
          <p class="note">{{ t('deploy.groupNote') }}</p>
          <table class="tbl">
            <thead>
              <tr>
                <th>{{ t('deploy.byGroup') }}</th>
                <th>{{ t('deploy.group.current') }}</th>
                <th>{{ t('deploy.groupCount') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in stack" :key="item.group">
                <td>{{ item.group }}</td>
                <td class="mono">{{ DASH }}</td>
                <td class="mono">{{ item.count }}</td>
              </tr>
              <tr v-if="!stack.length"><td colspan="3" class="hint">{{ DASH }}</td></tr>
            </tbody>
          </table>
          <p class="note">{{ t('deploy.effect.legend') }}</p>
        </div>

        <div class="card">
          <h3>{{ t('deploy.paramsTitle') }} <span class="hint">{{ t('deploy.col.actual') }} · {{ selectedMachine || DASH }}</span></h3>
          <div v-if="selectedObject" class="rowline" style="margin-bottom: 8px; gap: 8px; flex-wrap: wrap; align-items: center">
            <span class="tag accent">{{ t('deploy.paramsFor', { name: selectedObject.name }) }}</span>
            <button class="btn sm" @click="clearSelectedObject">{{ t('common.cancel') }}</button>
            <span v-if="!scopedRows.length" class="hint">{{ t('deploy.noObjectParams') }}</span>
          </div>
          <div v-else class="hint" style="margin-bottom: 8px">{{ t('deploy.selectObjectHint') }}</div>
          <div class="rowline" style="margin-bottom: 10px; gap: 8px; flex-wrap: wrap">
            <span class="tag accent">{{ t('deploy.scope.profile') }}: {{ profile }}</span>
            <select v-model="profile" class="pv">
              <option value="prod">prod</option>
              <option value="canary">canary</option>
            </select>
            <span class="muted" style="font-size: 12px">{{ t('deploy.scope.hint') }}</span>
          </div>
          <!-- 参数作用域子 tab：默认 global，点击切换过滤范围 -->
          <div class="tabbar" role="tablist" style="margin-bottom: 8px">
            <button
              v-for="s in PARAM_SCOPES"
              :key="s"
              class="tabbtn"
              :class="{ active: activeScope === s }"
              role="tab"
              @click="activeScope = s"
            >{{ t(`deploy.paramScope.${s}`) }} · {{ t('deploy.paramScope.count', { n: scopeCount(s) }) }}</button>
          </div>
          <p v-if="!scopedRows.length && !selectedObject" class="hint">{{ t('deploy.paramScope.count', { n: 0 }) }}</p>
          <div class="chips">
            <button
              v-for="item in chips"
              :key="item.group"
              class="chip"
              :class="{ active: group === item.group }"
              @click="group = item.group"
            >{{ item.group === 'ALL' ? t('deploy.all') : item.group }} ({{ item.count }})</button>
          </div>
          <p class="note">
            <span class="tag orange">{{ t('deploy.acc.ro') }}</span> {{ t('deploy.acc.roHint') }}
            &nbsp; <span class="tag accent">{{ t('deploy.acc.edit') }}</span> {{ t('deploy.acc.editHint') }}
            &nbsp; <span class="tag warn">{{ t('deploy.acc.publish') }}</span> {{ t('deploy.acc.publishHint') }}
            &nbsp; <span class="tag warn">{{ t('deploy.effect.startup') }}</span> {{ t('deploy.acc.restartHint') }}
            &nbsp; <span class="tag ok">{{ t('deploy.effect.hot') }}</span> {{ t('deploy.acc.hotHint') }}
          </p>
        </div>

      </div>

      <!-- 6. 漂移提示 -->
      <p v-if="driftCount" class="note warn">
        {{ t('deploy.drift.note', { n: driftCount, machine: selectedMachine }) }}
      </p>

      <!-- 7. 每个参数分组一张卡 -->
      <div v-for="[stage, stageRows] in visibleGroups" :key="stage" class="card">
        <h3>{{ stage }} <span class="hint">{{ t('deploy.group.countHint', { n: stageRows.length }) }}</span></h3>
        <div class="tscroll">
          <table class="tbl ptbl">
            <thead>
              <tr>
                <th class="c-param">{{ t('deploy.col.param') }}</th>
                <th class="c-exp2">{{ t('deploy.group.current') }}</th>
                <th class="c-def">{{ t('deploy.col.default') }}</th>
                <th class="c-src">{{ t('deploy.col.source') }}</th>
                <th class="c-eff">{{ t('deploy.col.effect') }}</th>
                <th class="c-exp">{{ t('deploy.col.exposure') }}</th>
                <th class="c-risk">{{ t('deploy.col.risk') }}</th>
                <th class="c-act">{{ t('common.actions') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="row in stageRows"
                :key="row.key"
                :class="rowToneClass(row)"
                :title="rowTitle(row)"
              >
                <td class="c-param">
                  <div class="mono">{{ row.key }}</div>
                  <div v-if="row.what" class="p-what">{{ row.what }}</div>
                </td>
                <td class="c-exp2">
                  <input
                    class="pv"
                    :class="{ isdrift: row.drift }"
                    :value="patch[row.key] ?? row.actual ?? ''"
                    @input="onParamInput(row.key, ($event.target as HTMLInputElement).value)"
                  />
                </td>
                <td class="c-def"><span class="mono">{{ row.expected ?? DASH }}</span></td>
                <td class="c-src">{{ row.source || DASH }}</td>
                <td class="c-eff">
                  <span v-if="row.effect" class="tag" :class="effectTagClass(row.effect)">{{ effectLabel(row.effect) }}</span>
                  <span v-else class="muted">{{ DASH }}</span>
                </td>
                <td class="c-exp">
                  <span v-if="row.exposure" class="badge exp" :class="row.exposure">{{ exposureLabel(row.exposure) }}</span>
                  <span v-else class="muted">{{ DASH }}</span>
                </td>
                <td class="c-risk">
                  <span v-if="row.risk" class="badge risk">{{ riskLabel(row.risk) }}</span>
                  <span v-else class="muted">{{ DASH }}</span>
                </td>
                <td class="c-act">
                  <button class="btn sm" @click="resetParam(row)">{{ t('deploy.restoreDefault') }}</button>
                </td>
              </tr>
              <tr v-if="!stageRows.length"><td colspan="8" class="hint">{{ DASH }}</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </section>
</template>

<style scoped lang="less">
.deploy-page {
  display: block;
}
.hint {
  color: var(--s2s-color-faint);
  font-size: 12px;
  font-weight: 400;
}
.top-stats-grid {
  inline-size: 100%;
  grid-template-columns: repeat(4, minmax(0, 1fr)) minmax(0, 1.6fr) minmax(0, 1.6fr);
  align-items: stretch;
  > * {
    min-inline-size: 0;
    min-block-size: 112px;
    margin-block-end: 0;
    box-sizing: border-box;
  }
  .kpi .label {
    font-size: 14px;
    color: var(--s2s-color-text);
    font-weight: 700;
  }
}
.sync-card {
  ul {
    overflow-wrap: anywhere;
  }
}
.sync-row {
  position: relative;
}
/* Tooltip 容器：内联，hover/focus 时弹出 tip-box */
.tip {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  line-height: 1;
  border-radius: 50%;
  font-size: 12px;
  color: var(--s2s-color-faint);
  cursor: help;
  user-select: none;
  flex-shrink: 0;

  &:hover,
  &:focus-visible {
    color: var(--s2s-color-text);
  }

  .tip-box {
    position: absolute;
    top: calc(100% + 6px);
    left: 50%;
    transform: translateX(-50%);
    z-index: 10;
    min-width: 220px;
    max-width: 380px;
    padding: 8px 10px;
    border-radius: 6px;
    background: var(--s2s-color-bg-elevated, rgba(0, 0, 0, 0.85));
    color: var(--s2s-color-text);
    font-size: 12px;
    font-weight: 400;
    line-height: 1.5;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.25);
    border: 1px solid var(--s2s-color-border-subtle, rgba(255, 255, 255, 0.08));
    white-space: normal;
    display: none;

    b {
      font-weight: 600;
    }
    ul {
      margin: 4px 0 0;
      padding-left: 16px;
    }
    li {
      margin: 2px 0;
      overflow-wrap: anywhere;
    }
    /* 上方小三角 */
    &::before {
      content: '';
      position: absolute;
      top: -4px;
      left: 50%;
      transform: translateX(-50%) rotate(45deg);
      width: 8px;
      height: 8px;
      background: inherit;
      border-left: 1px solid var(--s2s-color-border-subtle, rgba(255, 255, 255, 0.08));
      border-top: 1px solid var(--s2s-color-border-subtle, rgba(255, 255, 255, 0.08));
    }
  }

  &:hover .tip-box,
  &:focus-visible .tip-box {
    display: block;
  }
}
.tip-warn {
  color: var(--s2s-color-warn, #fa8c16);
}
.tip-accent {
  color: var(--s2s-color-accent, #1677ff);
}
</style>
