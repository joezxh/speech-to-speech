<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'

import MachinePager from '@/components/deploy/MachinePager.vue'
import DeployPipelineTab from '@/components/deploy/DeployPipelineTab.vue'
import DeployServicesTab from '@/components/deploy/DeployServicesTab.vue'
import DeployModelsTab from '@/components/deploy/DeployModelsTab.vue'
import SmartSettingsPanel from '@/components/proto/SmartSettingsPanel.vue'
import DeployCatalogTab from '@/components/deploy/DeployCatalogTab.vue'
import { machineConfigApi, type AgentSyncRun, type MachineParamRow, type PullPipelineResult } from '@/api/machineConfig'
import { listServiceDeployments, listServices, type ServiceRow as RegistryServiceRow } from '@/api/services'
import { templatesApi, type TemplateRow } from '@/api/templates'
import { useMachineStore as useMachinesStore } from '@/stores/machine'
import { useAuthStore } from '@/stores/auth'
import { DASH, formatTime } from '@/utils/format'
import { SCENES } from './scenes'
import {
  categoryOf,
  deployKpis,
  modelRowsFromPull,
  pullMultiInstanceHint,
  rowTone,
  type ModelRow,
  type ParamRow,
  type ServiceRow,
} from './deploy.viewmodel'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const machinesStore = useMachinesStore()
const auth = useAuthStore()
const role = computed<'admin' | 'operator'>(() => (auth.user?.role === 'admin' ? 'admin' : 'operator'))

// ===== 基础状态 =====
const selectedMachine = ref(String(route.query.machine ?? ''))
const tab = ref<string>(String(route.query.tab ?? 'pipeline'))
const profile = ref<string>(String(route.query.pipeline ?? 'prod'))
const rows = ref<MachineParamRow[]>([])
const driftCount = ref(0)
// 三类参数隔离存储草稿 —— 互不干扰
const hotPatch = ref<Record<string, string>>({})
const opsPatch = ref<Record<string, string>>({})
const modelPatch = ref<Record<string, string>>({})
// 合并后的统一 patch（给 deploy('push') 用）
const patch = computed<Record<string, string>>(() => ({
  ...hotPatch.value,
  ...opsPatch.value,
  ...modelPatch.value,
}))
// 三类参数各自过滤的 rows（params tab 重构后按 categoryOf 直出）
const hotRows = computed(() => rows.value.filter((r) => categoryOf(r) === 'hot'))
const opsRows = computed(() => rows.value.filter((r) => categoryOf(r) === 'ops'))
const modelRows = computed(() => rows.value.filter((r) => categoryOf(r) === 'model'))
const draftVersion = ref(0)
const notice = ref('')
const scenes = SCENES
const selectedScene = ref('')

// ===== 参数模板下拉选择 =====
const templates = ref<TemplateRow[]>([])
const templateLoading = ref(false)
const selectedTemplate = ref<number | null>(null)

async function loadTemplates(): Promise<void> {
  templateLoading.value = true
  try {
    const res = await templatesApi.list()
    templates.value = res.templates ?? []
  } catch {
    templates.value = []
  } finally {
    templateLoading.value = false
  }
}
function applySelectedTemplate(): void {
  if (!selectedTemplate.value) return
  const tpl = templates.value.find((t) => t.id === selectedTemplate.value)
  if (!tpl || !tpl.fields?.length) return
  // fields[{key, patch, value}] 路由到三个隔离 patch
  for (const f of tpl.fields) {
    const row = rows.value.find((r) => r.key === f.key)
    const target = row ? categoryOf(row) : (tpl.effect === 'runtime' ? 'hot' : 'ops')
    const value = f.patch ?? f.value
    if (target === 'hot') hotPatch.value = { ...hotPatch.value, [f.key]: value }
    else if (target === 'model') modelPatch.value = { ...modelPatch.value, [f.key]: value }
    else opsPatch.value = { ...opsPatch.value, [f.key]: value }
  }
  notice.value = t('deploy.template.applied')
  selectedTemplate.value = null
}

// ===== agent 拉取状态 =====
const pulling = ref(false)
const pullResult = ref<PullPipelineResult | null>(null)
const pulledAt = ref<string | null>(null)

// ===== 跨 tab 参数下钻 + Agent 同步 =====
const selectedObject = ref<{ type: 'pipeline' | 'model' | 'service'; id: string; name: string } | null>(null)
const syncing = ref(false)
const syncResult = ref<AgentSyncRun | null>(null)
const canSync = computed(() => auth.hasPermission('console:machine:operate'))

// ===== 分页 =====
const currentPage = ref<number>(machinesStore.page || 1)
// store 默认 0（全量）时图标翻页不会生效，部署页固定每页 20 台。
const currentPageSize = ref<number>(machinesStore.pageSize || 20)

const machine = computed(() =>
  machinesStore.machines.find((m) => m.machineId === selectedMachine.value) ?? null
)

// ===== 数据派生 =====
const kpis = computed(() => deployKpis(rows.value, driftCount.value, selectedScene.value))

// ===== 四 Tab 数据（agent 同步关联优先，机器上报兜底，绝不编造） =====
// 服务注册表：endpoint 作为「接口」列真源；regInfo / 部署参数作为接口参数信息。
const serviceRegistry = ref<RegistryServiceRow[]>([])
const serviceParams = ref<Record<string, string>>({})
async function loadServiceRegistry(): Promise<void> {
  try {
    const [services, deployments] = await Promise.all([listServices(), listServiceDeployments()])
    serviceRegistry.value = services.items ?? []
    const params: Record<string, string> = {}
    for (const row of deployments.items ?? []) {
      params[row.serviceId] = JSON.stringify(row.params ?? {})
    }
    serviceParams.value = params
  } catch {
    serviceRegistry.value = []
    serviceParams.value = {}
  }
}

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

const assoc = computed(() => syncResult.value?.associations ?? null)

// 引擎版本真源：agent 拉取快照 → agent 同步快照（机器级，非实例级，绝不伪造逐实例值）。
// 两个来源的 snapshot 字段命名风格不同（pullResult 是 snake_case，assoc 是 camelCase），
// 在此统一成 snake_case 供组件层消费，避免每个消费者都写 fallback。
const pipelineSnapshot = computed(() => {
  const raw = (pullResult.value?.snapshot ?? assoc.value?.snapshot) as any | null
  if (!raw) return null
  return {
    pipeline_version: raw.pipeline_version ?? raw.pipelineVersion ?? null,
    digest: raw.digest ?? null,
    generated_at: raw.generated_at ?? raw.generatedAt ?? null,
    reported_at: raw.reported_at ?? raw.reportedAt ?? null,
    state: raw.state ?? null, // online | stale | offline | unknown | ok
  }
})
const engineVersion = computed(() => pipelineSnapshot.value?.pipeline_version ?? null)

// 管线：机器上报实例 + agent 同步实例，按 instanceId 去重。
const pipelineInstances = computed(() => {
  const fromRuntime = ((machine.value?.runtime as any)?.pipeline_instances ?? []).map((i: any) => ({
    instanceId: i.instance_id ?? i.machineId,
    state: i.state ?? 'unknown',
    baseUrl: i.base_url as string | undefined,
    engineVersion: engineVersion.value ?? undefined,
  }))
  const fromSync = (assoc.value?.pipelines ?? []).map((p) => ({
    instanceId: p.id,
    state: p.state ?? 'unknown',
    baseUrl: p.port ? `http://localhost:${p.port}` : undefined,
    engineVersion: engineVersion.value ?? undefined,
  }))
  const seen = new Set<string>()
  return [...fromRuntime, ...fromSync].filter((i) => {
    if (seen.has(i.instanceId)) return false
    seen.add(i.instanceId)
    return true
  })
})
const multiInstanceHint = computed(() => pullMultiInstanceHint(pipelineInstances.value))

// 服务：agent 同步的机器级服务清单；未同步过时用机器上报负载行兜底。
function registryOf(nodeId: string): RegistryServiceRow | undefined {
  return serviceRegistry.value.find((s) => s.serviceId === nodeId || s.serviceId.endsWith(nodeId))
}
function interfaceParamsOf(nodeId: string): string | undefined {
  const regInfo = registryOf(nodeId)?.regInfo
  const fromRegistry = regInfo && Object.keys(regInfo).length ? JSON.stringify(regInfo) : undefined
  return serviceParams.value[nodeId] ?? fromRegistry ?? undefined
}
const allServiceRows = computed<ServiceRow[]>(() => {
  const fromSync = (assoc.value?.services ?? []).map((s) => ({
    nodeId: s.serviceId,
    role: (s.kind === 'vad' || s.kind === 'attach' ? 'attach' : 'trunk') as ServiceRow['role'],
    backend: s.engine || s.kind,
    endpoint: registryOf(s.serviceId)?.endpoint,
    interfaceParams: interfaceParamsOf(s.serviceId),
    modelName: s.modelId,
    runtime: s.state ?? undefined,
  }))
  if (fromSync.length) return fromSync
  return modelWorkloads.value.map((w) => ({
    nodeId: w.serviceId,
    role: 'trunk' as const,
    backend: w.modelType,
    endpoint: registryOf(w.serviceId)?.endpoint,
    interfaceParams: serviceParams.value[w.serviceId] ?? w.modelParams,
    modelName: w.modelId,
    runtime: undefined,
  }))
})
const SERVICE_PAGE_SIZE = 10
const servicePage = ref(1)
watch(allServiceRows, () => { servicePage.value = 1 })
const pagedServiceRows = computed(() =>
  allServiceRows.value.slice((servicePage.value - 1) * SERVICE_PAGE_SIZE, servicePage.value * SERVICE_PAGE_SIZE)
)

// 模型：agent 拉取 → agent 同步关联 → 机器上报负载，优先级由真源强度决定。
const displayedModels = computed<ModelRow[]>(() => {
  if (pullResult.value?.ok) {
    const fromAgent = modelRowsFromPull(pullResult.value)
    if (fromAgent.length) return fromAgent
  }
  const fromSync = (assoc.value?.models ?? []).map((m) => ({
    serviceId: m.services.join(', ') || m.kind,
    modelId: m.modelId,
    modelType: m.kind,
    collectedAt: null,
    checkStatus: m.inRegistry ? 'ok' : undefined,
    canEdit: false,
  }))
  if (fromSync.length) return fromSync
  return modelWorkloads.value
})

// ===== 加载 & 事件 =====
async function load(): Promise<void> {
  await machinesStore.fetch({ page: currentPage.value, pageSize: currentPageSize.value })
  if (!selectedMachine.value && machinesStore.machines.length) {
    selectedMachine.value = machinesStore.machines[0].machineId
  }
  if (!selectedMachine.value) return
  selectedObject.value = null
  syncResult.value = null
  pullResult.value = null
  pulledAt.value = null
  servicePage.value = 1
  void loadWorkloadsFor(selectedMachine.value)
  void loadServiceRegistry()
  void loadSyncLatest()
  const [view, drift, draft] = await Promise.all([
    machineConfigApi.view(selectedMachine.value),
    machineConfigApi.drift(selectedMachine.value),
    machineConfigApi.draft(selectedMachine.value),
  ])
  rows.value = view.rows
  driftCount.value = drift.drift_count
  // 后端 draft 合并 → 按 categoryOf 拆回三个隔离 patch
  const d = draft.values
  hotPatch.value = {}
  opsPatch.value = {}
  modelPatch.value = {}
  for (const [key, value] of Object.entries(d)) {
    const row = rows.value.find((r) => r.key === key)
    const target = row ? categoryOf(row) : 'ops'
    if (target === 'hot') hotPatch.value[key] = value
    else if (target === 'model') modelPatch.value[key] = value
    else opsPatch.value[key] = value
  }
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
  // 按 categoryOf 路由到三个隔离 patch
  for (const [key, value] of Object.entries(values)) {
    const row = rows.value.find((r) => r.key === key)
    const target = row ? categoryOf(row) : 'ops'
    if (target === 'hot') hotPatch.value = { ...hotPatch.value, [key]: value }
    else if (target === 'model') modelPatch.value = { ...modelPatch.value, [key]: value }
    else opsPatch.value = { ...opsPatch.value, [key]: value }
  }
  notice.value = t('templates.panel.applyNote')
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
      notice.value = t('deploy.agent.fetched', { time: new Date().toLocaleString() })
    } else if (result.degraded) {
      notice.value = t('deploy.agent.degraded', { reason: result.reason ?? 'unknown' })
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

// ===== 跨 tab 下钻：选中 pipeline/model/service 后跳到 params 对应分类 =====
function selectObject(type: 'pipeline' | 'model' | 'service', id: string, name?: string): void {
  selectedObject.value = { type, id, name: name || id }
  tab.value = 'params'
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


function onPagerPageChange(v: number): void {
  currentPage.value = v
  void machinesStore.fetch({ page: v, pageSize: currentPageSize.value })
}

// ===== 参数表辅助 — 路由到隔离 patch =====
function _patchFor(row: ParamRow): Record<string, string> {
  const cat = categoryOf(row)
  return cat === 'hot' ? hotPatch.value : cat === 'model' ? modelPatch.value : opsPatch.value
}
function _setPatch(row: ParamRow, next: Record<string, string>): void {
  const cat = categoryOf(row)
  if (cat === 'hot') hotPatch.value = next
  else if (cat === 'model') modelPatch.value = next
  else opsPatch.value = next
}
function _draftOf(row: ParamRow): string | undefined {
  return _patchFor(row)[row.key] ?? row.draft ?? undefined
}
function onParamInput(key: string, value: string): void {
  const row = rows.value.find((r) => r.key === key)
  if (!row) {
    opsPatch.value = { ...opsPatch.value, [key]: value }
    return
  }
  _setPatch(row, { ..._patchFor(row), [key]: value })
}
function resetParam(row: ParamRow): void {
  _setPatch(row, { ..._patchFor(row), [row.key]: row.expected ?? '' })
}
function rowToneClass(row: ParamRow): string {
  const tone = rowTone({ ...row, draft: _draftOf(row) })
  if (tone === 'ops') return 'opsrow'
  return tone ?? ''
}
function sceneLabel(name: string): string {
  const found = scenes.find((s) => s.name === name)
  return found ? found.note : ''
}

// ===== 三类参数各自的生效状态（隔离） =====
const hotLoading = ref(false)
const hotNotice = ref('')
const hotError = ref('')
const opsLoading = ref(false)
const opsNotice = ref('')
const opsError = ref('')
const modelLoading = ref(false)
const modelNotice = ref('')
const modelError = ref('')

async function applyHotParams(): Promise<void> {
  if (!selectedMachine.value) return
  if (!Object.keys(hotPatch.value).length) {
    hotError.value = t('deploy.params.emptyPatch')
    return
  }
  hotLoading.value = true
  hotNotice.value = ''
  hotError.value = ''
  try {
    // 先持久化 draft，再下发 sessions_update 命令
    await machineConfigApi.putDraft(selectedMachine.value, patch.value, draftVersion.value)
    await machineConfigApi.sessionsUpdate(selectedMachine.value, hotPatch.value)
    hotNotice.value = t('deploy.params.hotApplied')
    await load()
  } catch (e: any) {
    hotError.value = e?.message ?? t('deploy.params.applyFailed')
  } finally {
    hotLoading.value = false
  }
}
async function applyOpsParams(): Promise<void> {
  if (!selectedMachine.value) return
  if (!Object.keys(opsPatch.value).length) {
    opsError.value = t('deploy.params.emptyPatch')
    return
  }
  opsLoading.value = true
  opsNotice.value = ''
  opsError.value = ''
  try {
    await machineConfigApi.putDraft(selectedMachine.value, patch.value, draftVersion.value)
    await machineConfigApi.rebootAgent(selectedMachine.value)
    opsNotice.value = t('deploy.params.opsApplied')
    await load()
  } catch (e: any) {
    opsError.value = e?.message ?? t('deploy.params.applyFailed')
  } finally {
    opsLoading.value = false
  }
}
async function applyModelParams(): Promise<void> {
  if (!selectedMachine.value) return
  if (!Object.keys(modelPatch.value).length) {
    modelError.value = t('deploy.params.emptyPatch')
    return
  }
  modelLoading.value = true
  modelNotice.value = ''
  modelError.value = ''
  try {
    await machineConfigApi.putDraft(selectedMachine.value, patch.value, draftVersion.value)
    const reloadModules = _affectedModelModules()
    await machineConfigApi.modelReload(selectedMachine.value, reloadModules)
    modelNotice.value = t('deploy.params.modelApplied')
    await load()
  } catch (e: any) {
    modelError.value = e?.message ?? t('deploy.params.applyFailed')
  } finally {
    modelLoading.value = false
  }
}
function _affectedModelModules(): string[] {
  // 从模型参数 key 里推断影响的模块（asr / llm / tts）
  const keys = Object.keys(modelPatch.value)
  const modules = new Set<string>()
  for (const k of keys) {
    const lower = k.toLowerCase()
    if (lower.includes('asr')) modules.add('asr')
    if (lower.includes('llm') || lower.includes('embedding')) modules.add('llm')
    if (lower.includes('tts') || lower.includes('tts_model')) modules.add('tts')
  }
  return modules.size ? [...modules] : ['tts']
}

onMounted(() => {
  void load()
  void loadTemplates()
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
      :page-size="currentPageSize"
      :selected-id="selectedMachine"
      @update:selected-id="(v) => { selectedMachine = v; void load() }"
      @update:page="onPagerPageChange"
    />

    <!-- 离线提示 -->
    <p v-if="machine && machine.state === 'bad'" class="note">
      {{ t('deploy.offline', { machine: machine.machineId }) }}
    </p>
    <p v-if="notice" class="note">{{ notice }}</p>

    <!-- 统计行：5 个统计 + AI 故障分析 + Agent 同步，共 7 个圆角面板 -->
    <div class="grid top-stats-grid">
      <div class="kpi">
        <div class="label">{{ t('deploy.kpi.params') }}</div>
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
        <div class="label">{{ t('deploy.kpi.model') }}</div>
        <div class="value" style="color: var(--s2s-color-accent)">{{ kpis.model }}</div>
        <div class="sub">{{ t('deploy.kpi.modelHint') }}</div>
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
            <span class="hint sync-hint-icon" title="Hover 查看完整同步详情">▸ {{ t('deploy.agentSync.expandHint') }}</span>
          </div>
          <div class="sync-detail">
            <div class="sync-detail-inner">
              <div class="rowline" style="gap: 12px; flex-wrap: wrap">
                <span class="hint">{{ t('deploy.agentSync.started', { time: formatTime(syncResult.startedAt) }) }}</span>
                <span v-if="syncResult.finishedAt" class="hint">{{ t('deploy.agentSync.finished', { time: formatTime(syncResult.finishedAt) }) }}</span>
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
            </div>
          </div>
        </template>
        <p v-else class="hint" style="margin: 0">{{ t('deploy.agentSync.empty') }}</p>
      </div>
    </div>

    <!-- 五 Tab 切换条 -->
    <div class="tabbar" role="tablist">
      <button class="tabbtn" :class="{ active: tab === 'pipeline' }" role="tab" @click="tab = 'pipeline'">{{ t('deploy.tab.pipeline') }}</button>
      <button class="tabbtn" :class="{ active: tab === 'services' }" role="tab" @click="tab = 'services'">{{ t('deploy.tab.services') }}</button>
      <button class="tabbtn" :class="{ active: tab === 'models' }" role="tab" @click="tab = 'models'">{{ t('deploy.tab.models') }}</button>
      <button class="tabbtn" :class="{ active: tab === 'params' }" role="tab" @click="tab = 'params'">{{ t('deploy.tab.params') }}</button>
      <button class="tabbtn" :class="{ active: tab === 'catalog' }" role="tab" @click="tab = 'catalog'">{{ t('deploy.tab.catalog') }}</button>
    </div>

    <!-- Pipeline Tab -->
    <div v-show="tab === 'pipeline'">
      <p v-if="multiInstanceHint" class="note warn">{{ multiInstanceHint }}</p>
      <DeployPipelineTab
        :machine-id="machine?.machineId ?? ''"
        :profile="profile"
        :instances="pipelineInstances"
        :snapshot="pipelineSnapshot"
        :selected-id="selectedObject?.type === 'pipeline' ? selectedObject.id : ''"
        @goto-params="() => { tab = 'params' }"
        @select="(id) => selectObject('pipeline', id, id)"
      />
    </div>

    <!-- Services Tab -->
    <div v-show="tab === 'services'">
      <p v-if="multiInstanceHint" class="note warn">{{ multiInstanceHint }}</p>
      <DeployServicesTab
        :rows="pagedServiceRows"
        :node-states="{}"
        :selected-id="selectedObject?.type === 'service' ? selectedObject.id : ''"
        :page="servicePage"
        :page-size="SERVICE_PAGE_SIZE"
        :total="allServiceRows.length"
        @update:page="(v) => { servicePage = v }"
        @goto-editor="(node) => goEditor(node)"
        @goto-params="() => { tab = 'params' }"
        @select="(id) => selectObject('service', id, id)"
      />
    </div>

    <!-- Models Tab -->
    <div v-show="tab === 'models'">
      <p v-if="multiInstanceHint" class="note warn">{{ multiInstanceHint }}</p>
      <DeployModelsTab
        :workloads="displayedModels"
        :pull-result="pullResult"
        :pulling="pulling"
        :pulled-at="pulledAt"
        :selected-id="selectedObject?.type === 'model' ? selectedObject.id : ''"
        @pull="() => selectedMachine && doPull(pipelineInstances[0]?.instanceId ?? selectedMachine)"
        @select="(id) => selectObject('model', id, id)"
      />
    </div>

    <!-- Params Tab -->
    <div v-show="tab === 'params'">
      <!-- 模板下拉选择 -->
      <div class="card">
        <div class="rowline" style="justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap">
          <h3 style="margin: 0">{{ t('deploy.params.template.title') }}</h3>
          <div class="rowline" style="gap: 8px; flex-wrap: wrap">
            <select
              class="pv"
              style="min-width: 220px"
              :value="selectedTemplate ?? ''"
              :disabled="templateLoading || !machine"
              @change="(e) => selectedTemplate = Number((e.target as HTMLSelectElement).value) || null"
            >
              <option value="" disabled>{{ templateLoading ? t('common.loading') : t('deploy.params.template.placeholder') }}</option>
              <option v-for="tpl in templates" :key="tpl.id" :value="tpl.id">
                {{ tpl.name }} · {{ tpl.effect === 'runtime' ? t('deploy.params.template.runtime') : t('deploy.params.template.restart') }}
              </option>
            </select>
            <button
              class="btn primary btn--sized"
              :disabled="!selectedTemplate || !machine"
              @click="applySelectedTemplate"
            >{{ t('deploy.params.template.apply') }}</button>
          </div>
        </div>
        <p class="note" style="margin-top: 8px">{{ t('deploy.params.template.hint') }}</p>
      </div>

      <!-- 热更新参数 -->
      <div class="card">
        <div class="rowline" style="justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap">
          <h3 style="margin: 0">
            {{ t('deploy.params.hot.title') }}
            <span class="hint">· {{ hotRows.length }} {{ t('deploy.params.count') }}</span>
            <span v-if="Object.keys(hotPatch).length" class="tag ok">{{ t('deploy.params.draft', { n: Object.keys(hotPatch).length }) }}</span>
          </h3>
          <div class="rowline" style="gap: 8px">
            <button
              class="btn primary btn--sized"
              :disabled="hotLoading || !Object.keys(hotPatch).length"
              @click="applyHotParams"
            >{{ hotLoading ? t('common.applying') : t('deploy.params.hot.apply') }}</button>
          </div>
        </div>
        <p class="hint" style="margin: 6px 0 10px">{{ t('deploy.params.hot.hint') }}</p>
        <p v-if="hotNotice" class="note">{{ hotNotice }}</p>
        <p v-if="hotError" class="note warn">{{ hotError }}</p>
        <div class="tscroll">
          <table class="tbl ptbl">
            <thead>
              <tr>
                <th class="c-param">{{ t('deploy.col.param') }}</th>
                <th class="c-exp2">{{ t('deploy.group.current') }}</th>
                <th class="c-def">{{ t('deploy.col.default') }}</th>
                <th class="c-src">{{ t('deploy.col.source') }}</th>
                <th class="c-act">{{ t('common.actions') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in hotRows" :key="row.key" :class="rowToneClass(row)">
                <td class="c-param">
                  <div class="mono">{{ row.key }}</div>
                  <div v-if="row.what" class="p-what">{{ row.what }}</div>
                </td>
                <td class="c-exp2">
                  <input class="pv" :class="{ isdrift: row.drift }" :value="_draftOf(row) ?? row.actual ?? ''"
                    @input="onParamInput(row.key, ($event.target as HTMLInputElement).value)" />
                </td>
                <td class="c-def"><span class="mono">{{ row.expected ?? DASH }}</span></td>
                <td class="c-src">{{ row.source || DASH }}</td>
                <td class="c-act"><button class="btn sm" @click="resetParam(row)">{{ t('deploy.restoreDefault') }}</button></td>
              </tr>
              <tr v-if="!hotRows.length"><td colspan="5" class="hint">{{ t('deploy.params.none') }}</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 运维参数 -->
      <div class="card">
        <div class="rowline" style="justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap">
          <h3 style="margin: 0">
            {{ t('deploy.params.ops.title') }}
            <span class="hint">· {{ opsRows.length }} {{ t('deploy.params.count') }}</span>
            <span v-if="Object.keys(opsPatch).length" class="tag warn">{{ t('deploy.params.draft', { n: Object.keys(opsPatch).length }) }}</span>
          </h3>
          <div class="rowline" style="gap: 8px">
            <button
              class="btn primary btn--sized"
              :disabled="opsLoading || !Object.keys(opsPatch).length"
              @click="applyOpsParams"
            >{{ opsLoading ? t('common.applying') : t('deploy.params.ops.apply') }}</button>
          </div>
        </div>
        <p class="hint" style="margin: 6px 0 10px">{{ t('deploy.params.ops.hint') }}</p>
        <p v-if="opsNotice" class="note">{{ opsNotice }}</p>
        <p v-if="opsError" class="note warn">{{ opsError }}</p>
        <div class="tscroll">
          <table class="tbl ptbl">
            <thead>
              <tr>
                <th class="c-param">{{ t('deploy.col.param') }}</th>
                <th class="c-exp2">{{ t('deploy.group.current') }}</th>
                <th class="c-def">{{ t('deploy.col.default') }}</th>
                <th class="c-src">{{ t('deploy.col.source') }}</th>
                <th class="c-eff">{{ t('deploy.col.effect') }}</th>
                <th class="c-act">{{ t('common.actions') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in opsRows" :key="row.key" :class="rowToneClass(row)">
                <td class="c-param">
                  <div class="mono">{{ row.key }}</div>
                  <div v-if="row.what" class="p-what">{{ row.what }}</div>
                </td>
                <td class="c-exp2">
                  <input class="pv" :class="{ isdrift: row.drift }" :value="_draftOf(row) ?? row.actual ?? ''"
                    @input="onParamInput(row.key, ($event.target as HTMLInputElement).value)" />
                </td>
                <td class="c-def"><span class="mono">{{ row.expected ?? DASH }}</span></td>
                <td class="c-src">{{ row.source || DASH }}</td>
                <td class="c-eff">
                  <span v-if="row.effect" class="tag accent">{{ row.effect }}</span>
                  <span v-else class="muted">{{ DASH }}</span>
                </td>
                <td class="c-act"><button class="btn sm" @click="resetParam(row)">{{ t('deploy.restoreDefault') }}</button></td>
              </tr>
              <tr v-if="!opsRows.length"><td colspan="6" class="hint">{{ t('deploy.params.none') }}</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 模型参数 -->
      <div class="card">
        <div class="rowline" style="justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap">
          <h3 style="margin: 0">
            {{ t('deploy.params.model.title') }}
            <span class="hint">· {{ modelRows.length }} {{ t('deploy.params.count') }}</span>
            <span v-if="Object.keys(modelPatch).length" class="tag accent">{{ t('deploy.params.draft', { n: Object.keys(modelPatch).length }) }}</span>
          </h3>
          <div class="rowline" style="gap: 8px">
            <button
              class="btn primary btn--sized"
              :disabled="modelLoading || !Object.keys(modelPatch).length"
              @click="applyModelParams"
            >{{ modelLoading ? t('common.applying') : t('deploy.params.model.apply') }}</button>
          </div>
        </div>
        <p class="hint" style="margin: 6px 0 10px">{{ t('deploy.params.model.hint') }}</p>
        <p v-if="modelNotice" class="note">{{ modelNotice }}</p>
        <p v-if="modelError" class="note warn">{{ modelError }}</p>
        <div class="tscroll">
          <table class="tbl ptbl">
            <thead>
              <tr>
                <th class="c-param">{{ t('deploy.col.param') }}</th>
                <th class="c-exp2">{{ t('deploy.group.current') }}</th>
                <th class="c-def">{{ t('deploy.col.default') }}</th>
                <th class="c-src">{{ t('deploy.col.source') }}</th>
                <th class="c-act">{{ t('common.actions') }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in modelRows" :key="row.key" :class="rowToneClass(row)">
                <td class="c-param">
                  <div class="mono">{{ row.key }}</div>
                  <div v-if="row.what" class="p-what">{{ row.what }}</div>
                </td>
                <td class="c-exp2">
                  <input class="pv" :class="{ isdrift: row.drift }" :value="_draftOf(row) ?? row.actual ?? ''"
                    @input="onParamInput(row.key, ($event.target as HTMLInputElement).value)" />
                </td>
                <td class="c-def"><span class="mono">{{ row.expected ?? DASH }}</span></td>
                <td class="c-src">{{ row.source || DASH }}</td>
                <td class="c-act"><button class="btn sm" @click="resetParam(row)">{{ t('deploy.restoreDefault') }}</button></td>
              </tr>
              <tr v-if="!modelRows.length"><td colspan="5" class="hint">{{ t('deploy.params.none') }}</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 漂移提示 -->
      <p v-if="driftCount" class="note warn" style="margin-top: 12px">
        {{ t('deploy.drift.note', { n: driftCount, machine: selectedMachine }) }}
      </p>
    </div>

    <!-- Catalog Tab -->
    <div v-show="tab === 'catalog'">
      <DeployCatalogTab :role="role" />
    </div>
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
  grid-template-columns: repeat(5, minmax(0, 1fr)) minmax(0, 1.6fr) minmax(0, 1.6fr);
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
  position: relative;
  cursor: default;

  ul {
    overflow-wrap: anywhere;
  }
}
.sync-hint-icon {
  color: var(--s2s-color-faint);
  opacity: 0.7;
  font-size: 11px;
  margin-left: auto;
  transition: opacity 0.2s ease, color 0.2s ease;
}
.sync-card:hover .sync-hint-icon,
.sync-card:focus-within .sync-hint-icon {
  opacity: 1;
  color: var(--s2s-color-text);
}
/* 详情区域默认折叠 —— hover 卡片或聚焦内部元素时平滑展开 */
.sync-detail {
  max-height: 0;
  opacity: 0;
  overflow: hidden;
  transition: max-height 0.32s cubic-bezier(0.4, 0, 0.2, 1),
              opacity 0.22s ease;
  will-change: max-height, opacity;
}
.sync-card:hover .sync-detail,
.sync-card:focus-within .sync-detail {
  max-height: 600px;
  opacity: 1;
}
/* inner 容器用于承接展开后所需的间距 */
.sync-detail-inner {
  padding-top: 6px;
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