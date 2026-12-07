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
import LabelledSelect from '@/components/deploy/LabelledSelect.vue'
import {
  BACKEND_MEANINGS,
  BACKENDS_BY_STAGE,
  EXPOSURE_MEANINGS,
  STAGE_MEANINGS,
} from '@/components/deploy/catalogMeanings'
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

// ===== 参数 Tab：子 Tab + 完整过滤 =====
const PARAM_SUB_TABS = ['engine', 'console'] as const
type ParamSubTab = (typeof PARAM_SUB_TABS)[number]
const paramSubTab = ref<ParamSubTab>('engine')

// 引擎阶段（有 backend 的 stage）与控制台阶段
const ENGINE_STAGES_SET = new Set(['vad', 'stt', 'llm', 'tts', 'runtime'])
function _classifyRowIntoSubTab(row: ParamRow): ParamSubTab {
  const cat = categoryOf(row)
  if (cat === 'model') return 'engine'
  if (cat === 'hot') return 'engine'
  if (row.stage && ENGINE_STAGES_SET.has(row.stage) && row.backend) return 'engine'
  return 'console'
}
const engineRows = computed(() => rows.value.filter((r) => _classifyRowIntoSubTab(r)))
const consoleRows = computed(() => rows.value.filter((r) => _classifyRowIntoSubTab(r) === 'console'))

// 过滤状态
const pQ = ref('')
const pStage = ref('')
const pBackend = ref('')
const pExposure = ref('')
const pService = ref('')
const pModel = ref('')

// —— 过滤下拉的枚举（全部复用 catalogMeanings.ts，确保与 DeployCatalogTab 完全对齐）——
// stage：与 DeployCatalogTab 的 STAGES['parameters'] 完全一致（保持原始顺序）
const PARAM_STAGES: ReadonlyArray<string> = [
  'client', 'deploy', 'env', 'llm', 'runtime', 'server', 'stt', 'tts', 'vad',
]
// exposure：后端 EXPOSURE_LEVELS 顺序（basic→advanced→expert→ops，累计含义）
const PARAM_EXPOSURES: ReadonlyArray<string> = ['basic', 'advanced', 'expert', 'ops']
// backend 全集：所有 stage 下的 backend 展开
const PARAM_BACKENDS: ReadonlyArray<string> = [
  ...BACKENDS_BY_STAGE.vad,
  ...BACKENDS_BY_STAGE.llm,
  ...BACKENDS_BY_STAGE.stt,
  ...BACKENDS_BY_STAGE.tts,
]
const pStageOptions = computed<string[]>(() => [...PARAM_STAGES])
const pBackendOptions = computed<string[]>(() => [...PARAM_BACKENDS])
const pExposureOptions = computed<string[]>(() => [...PARAM_EXPOSURES])
const pServiceOptions = computed<string[]>(() => {
  // 与 "部署参数 · 服务" Tab 完全同数据源：allServiceRows 是该机器的全部服务行
  const set = new Set<string>()
  for (const s of allServiceRows.value) if (s.nodeId) set.add(s.nodeId)
  return [...set].sort()
})
const pModelOptions = computed<string[]>(() => {
  // 与 "部署参数 · 模型" Tab 完全同数据源：displayedModels 就是传入 DeployModelsTab 的 workloads
  const set = new Set<string>()
  for (const m of displayedModels.value) if (m.modelId) set.add(m.modelId)
  return [...set].sort()
})

// 过滤后行
function _matchParamFilters(r: ParamRow): boolean {
  if (pQ.value) {
    const q = pQ.value.toLowerCase()
    const haystack = [
      r.key, r.stage ?? '', r.backend ?? '', r.what ?? '',
      r.source ?? '', r.exposure ?? '', r.effect ?? '',
    ].join(' ').toLowerCase()
    if (!haystack.includes(q)) return false
  }
  if (pStage.value && r.stage !== pStage.value) return false
  if (pBackend.value && r.backend !== pBackend.value) return false
  if (pExposure.value && r.exposure !== pExposure.value) return false
  if (pService.value) {
    if (!(
      r.scope === 'service' && r.key.includes(pService.value)
    ) && !(
      (syncResult.value?.associations?.services ?? []).some((s) => s.serviceId === pService.value)
    )) return false
  }
  if (pModel.value) {
    if (categoryOf(r) !== 'model') {
      // 非 model 类参数要通过 stage 或 backend 来关联模型
      const prefix = r.key.split('.')[0]
      if (prefix !== pModel.value) return false
    }
  }
  return true
}
const filteredEngineRows = computed(() => engineRows.value.filter(_matchParamFilters))
const filteredConsoleRows = computed(() => consoleRows.value.filter(_matchParamFilters))

// 当前值展示优先级：draft patch > 机器上报 actual > 目录 expected（系统默认）
function _displayedValue(row: ParamRow): { value: string; isDefault: boolean } {
  const draftVal = _draftOf(row as ParamRow)
  if (draftVal !== undefined && draftVal !== '') {
    return { value: draftVal, isDefault: false }
  }
  if (row.actual != null && row.actual !== '') {
    return { value: row.actual, isDefault: false }
  }
  const fallback = row.expected ?? (row.default != null ? String(row.default) : null)
  if (fallback != null && fallback !== '') {
    return { value: fallback, isDefault: true }
  }
  return { value: '', isDefault: true }
}
function _resetParamFilters(): void {
  pQ.value = ''
  pStage.value = ''
  pBackend.value = ''
  pExposure.value = ''
  pService.value = ''
  pModel.value = ''
}

// ===== 参数模板（按 effect 自动分引擎/控制台两类）=====
const templates = ref<TemplateRow[]>([])
const templateLoading = ref(false)
const selectedEngineTemplate = ref<number | null>(null)
const selectedConsoleTemplate = ref<number | null>(null)

// 运行时生效 → 引擎参数模板；重启生效 → 控制台参数模板
const engineTemplates = computed<TemplateRow[]>(() =>
  templates.value.filter((t) => t.effect === 'runtime'),
)
const consoleTemplates = computed<TemplateRow[]>(() =>
  templates.value.filter((t) => t.effect === 'restart'),
)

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

function applyTemplateToPatch(tpl: TemplateRow): void {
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
}
function applyEngineTemplate(): void {
  if (!selectedEngineTemplate.value) return
  const tpl = templates.value.find((t) => t.id === selectedEngineTemplate.value)
  if (!tpl) return
  applyTemplateToPatch(tpl)
  selectedEngineTemplate.value = null
}
function applyConsoleTemplate(): void {
  if (!selectedConsoleTemplate.value) return
  const tpl = templates.value.find((t) => t.id === selectedConsoleTemplate.value)
  if (!tpl) return
  applyTemplateToPatch(tpl)
  selectedConsoleTemplate.value = null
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
                <span class="hint">{{ t('deploy.agentSync.summary.pipelines') }} <b>{{ syncResult.summary?.pipelines ?? 0 }}</b> · {{ t('deploy.agentSync.summary.models') }} <b>{{ syncResult.summary?.models ?? 0 }}</b> · {{ t('deploy.agentSync.summary.services') }} <b>{{ syncResult.summary?.services ?? 0 }}</b> · {{ t('deploy.agentSync.summary.params') }} <b>{{ syncResult.summary?.params ?? 0 }}</b> · {{ t('deploy.agentSync.summary.catalogTotal') }} <b>{{ syncResult.summary?.catalogTotal ?? 0 }}</b> · {{ t('deploy.agentSync.summary.uncovered') }} <b>{{ syncResult.summary?.uncoveredCatalog ?? 0 }}</b> · {{ t('deploy.agentSync.summary.drift') }} <b>{{ syncResult.summary?.driftCount ?? 0 }}</b></span>
                <span class="tip" tabindex="0" role="tooltip">ⓘ
                  <span class="tip-box">
                    <b>{{ t('deploy.agentSync.title') }}</b>
                    <br/>{{ t('deploy.agentSync.summary.pipelines') }}: <b>{{ syncResult.summary?.pipelines ?? 0 }}</b>
                    <br/>{{ t('deploy.agentSync.summary.models') }}: <b>{{ syncResult.summary?.models ?? 0 }}</b>
                    <br/>{{ t('deploy.agentSync.summary.services') }}: <b>{{ syncResult.summary?.services ?? 0 }}</b>
                    <br/>{{ t('deploy.agentSync.summary.params') }}: <b>{{ syncResult.summary?.params ?? 0 }}</b>
                    <hr style="margin: 6px 0; border: none; border-top: 1px solid var(--s2s-color-border-subtle)"/>
                    <br/>{{ t('deploy.agentSync.summary.catalogTotal') }}: <b>{{ syncResult.summary?.catalogTotal ?? 0 }}</b>
                    <br/>{{ t('deploy.agentSync.summary.uncovered') }}: <b>{{ syncResult.summary?.uncoveredCatalog ?? 0 }}</b>
                    <br/>{{ t('deploy.agentSync.summary.drift') }}: <b>{{ syncResult.summary?.driftCount ?? 0 }}</b>
                    <br v-if="(syncResult.summary?.persistWritten ?? 0) > 0"/>
                    <span v-if="(syncResult.summary?.persistWritten ?? 0) > 0" class="hint">{{ t('deploy.agentSync.summary.persistWritten') }}: <b>{{ syncResult.summary?.persistWritten }}</b>{{ syncResult.summary?.persistStaleDeleted ? ` · ${t('deploy.agentSync.summary.persistStaleDeleted')} <b>${syncResult.summary?.persistStaleDeleted}</b>` : '' }}</span>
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
                <!-- Uncovered catalog tooltip -->
                <template v-if="syncResult.missing?.uncoveredCatalog?.length">
                  <span class="tag warn">{{ t('deploy.agentSync.summary.uncovered') }}</span>
                  <span class="tip tip-warn" tabindex="0" role="tooltip">ⓘ
                    <span class="tip-box">
                      <b>{{ t('deploy.agentSync.missing.uncoveredCatalog') }}</b>
                      <ul>
                        <li v-for="k in syncResult.missing.uncoveredCatalog.slice(0, 20)" :key="k">{{ k }}</li>
                        <li v-if="syncResult.missing.uncoveredCatalog.length > 20" class="hint">... +{{ syncResult.missing.uncoveredCatalog.length - 20 }}</li>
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
                <!-- Drift jump link -->
                <span v-if="(syncResult.summary?.driftCount ?? 0) > 0"
                      class="hint drift-link"
                      style="cursor: pointer; color: var(--s2s-color-warning)"
                      @click="tab = 'params'">
                  ⚠ {{ t('deploy.agentSync.summary.drift') }} {{ syncResult.summary?.driftCount }} →
                </span>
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
        :rows="rows"
        :hot-patch="hotPatch"
        :model-patch="modelPatch"
        :ops-patch="opsPatch"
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
      <!-- 子 Tab + 过滤 + 表格 -->
      <div class="card" style="padding: 0">
        <div class="param-subtab-bar">
          <button
            v-for="sub in PARAM_SUB_TABS"
            :key="sub"
            class="param-subtab"
            :class="{ active: paramSubTab === sub }"
            @click="paramSubTab = sub"
          >
            {{ t(`deploy.params.subTab.${sub}`) }}
            <span class="count-badge">
              {{ sub === 'engine' ? filteredEngineRows.length : filteredConsoleRows.length }}
            </span>
          </button>
          <span class="grow" />
          <span class="hint" v-if="paramSubTab === 'engine'">{{ t('deploy.params.subTab.engineHint') }}</span>
          <span class="hint" v-else>{{ t('deploy.params.subTab.consoleHint') }}</span>
        </div>

        <!-- 过滤条 -->
        <div class="param-filters">
          <input
            v-model="pQ"
            class="inp search"
            :placeholder="t('deploy.params.filter.searchPlaceholder')"
          />
          <LabelledSelect
            v-model="pStage"
            :options="pStageOptions"
            :meanings="STAGE_MEANINGS"
            :group-label="t('deploy.params.filter.stage')"
            :null-label="t('deploy.params.filter.allStages')"
          />
          <LabelledSelect
            v-model="pBackend"
            :options="pBackendOptions"
            :meanings="BACKEND_MEANINGS"
            :group-label="t('deploy.params.filter.backend')"
            :null-label="t('deploy.params.filter.allBackends')"
          />
          <LabelledSelect
            v-model="pExposure"
            :options="pExposureOptions"
            :meanings="EXPOSURE_MEANINGS"
            :group-label="t('deploy.params.filter.exposure')"
            :null-label="t('deploy.params.filter.allExposures')"
          />
          <LabelledSelect
            v-model="pService"
            :options="pServiceOptions"
            :group-label="t('deploy.params.filter.service')"
            :null-label="t('deploy.params.filter.allServices')"
          />
          <LabelledSelect
            v-model="pModel"
            :options="pModelOptions"
            :group-label="t('deploy.params.filter.model')"
            :null-label="t('deploy.params.filter.allModels')"
          />
          <button v-if="pQ || pStage || pBackend || pExposure || pService || pModel" class="btn sm" @click="_resetParamFilters">
            {{ t('deploy.params.filter.reset') }}
          </button>

          <!-- 模板选择：跟随当前子 tab 自动切换 engine / console 模板 -->
          <span class="filter-sep" />
          <span class="filter-tpl-label">
            {{ paramSubTab === 'engine'
              ? t('deploy.params.filter.templateLabel.engine')
              : t('deploy.params.filter.templateLabel.console') }}
          </span>
          <select
            class="inp filter-tpl-select"
            :value="(paramSubTab === 'engine' ? selectedEngineTemplate : selectedConsoleTemplate) ?? ''"
            :disabled="templateLoading || !machine || (paramSubTab === 'engine' ? !engineTemplates.length : !consoleTemplates.length)"
            @change="(e) => {
              const id = Number((e.target as HTMLSelectElement).value) || null
              if (paramSubTab === 'engine') selectedEngineTemplate = id
              else selectedConsoleTemplate = id
            }"
          >
            <option value="" disabled>
              {{ templateLoading ? t('common.loading') : (
                (paramSubTab === 'engine' ? engineTemplates : consoleTemplates).length
                  ? (paramSubTab === 'engine' ? t('deploy.params.filter.templatePlaceholder.engine') : t('deploy.params.filter.templatePlaceholder.console'))
                  : t('deploy.params.filter.noTemplates')
              ) }}
            </option>
            <option
              v-for="tpl in (paramSubTab === 'engine' ? engineTemplates : consoleTemplates)"
              :key="tpl.id"
              :value="tpl.id"
            >
              {{ tpl.name }}{{ tpl.desc ? ` — ${tpl.desc}` : '' }}
            </option>
          </select>
          <button
            class="btn primary btn--sized filter-tpl-btn"
            :disabled="paramSubTab === 'engine' ? !selectedEngineTemplate : !selectedConsoleTemplate"
            @click="paramSubTab === 'engine' ? applyEngineTemplate() : applyConsoleTemplate()"
          >{{ t('deploy.params.template.apply') }}</button>
        </div>

        <!-- 引擎参数 -->
        <div v-if="paramSubTab === 'engine'" style="padding: 12px">
          <div class="rowline" style="justify-content: space-between; margin-bottom: 8px; flex-wrap: wrap; gap: 8px">
            <div class="rowline" style="gap: 8px; flex-wrap: wrap">
              <span class="tag accent">
                {{ t('deploy.params.hot.title') }} · {{ hotRows.filter(_matchParamFilters).length }}
                <span v-if="Object.keys(hotPatch).length" class="badge-inline">{{ t('deploy.params.draft', { n: Object.keys(hotPatch).length }) }}</span>
              </span>
              <span class="tag accent">
                {{ t('deploy.params.model.title') }} · {{ modelRows.filter(_matchParamFilters).length }}
                <span v-if="Object.keys(modelPatch).length" class="badge-inline">{{ t('deploy.params.draft', { n: Object.keys(modelPatch).length }) }}</span>
              </span>
            </div>
            <div class="rowline" style="gap: 8px">
              <button
                class="btn primary btn--sized"
                :disabled="hotLoading || !Object.keys(hotPatch).length"
                @click="applyHotParams"
              >{{ hotLoading ? t('common.applying') : t('deploy.params.hot.apply') }}</button>
              <button
                class="btn primary btn--sized"
                :disabled="modelLoading || !Object.keys(modelPatch).length"
                @click="applyModelParams"
              >{{ modelLoading ? t('common.applying') : t('deploy.params.model.apply') }}</button>
            </div>
          </div>
          <p v-if="hotNotice" class="note">{{ hotNotice }}</p>
          <p v-if="hotError" class="note warn">{{ hotError }}</p>
          <p v-if="modelNotice" class="note">{{ modelNotice }}</p>
          <p v-if="modelError" class="note warn">{{ modelError }}</p>
          <div class="tscroll">
            <table class="tbl ptbl">
              <thead>
                <tr>
                  <th class="c-param">{{ t('deploy.col.param') }}</th>
                  <th class="c-meta">阶段</th>
                  <th class="c-meta">后端</th>
                  <th class="c-exp2">{{ t('deploy.group.current') }}</th>
                  <th class="c-def">{{ t('deploy.col.default') }}</th>
                  <th class="c-src">{{ t('deploy.col.source') }}</th>
                  <th class="c-eff">{{ t('deploy.col.effect') }}</th>
                  <th class="c-act">{{ t('common.actions') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in filteredEngineRows" :key="row.key" :class="rowToneClass(row)">
                  <td class="c-param">
                    <div class="mono">{{ row.key }}</div>
                    <div v-if="row.what" class="p-what">{{ row.what }}</div>
                  </td>
                  <td class="c-meta"><span class="tag">{{ row.stage ?? DASH }}</span></td>
                  <td class="c-meta"><span v-if="row.backend" class="tag accent">{{ row.backend }}</span><span v-else class="muted">{{ DASH }}</span></td>
                  <td class="c-exp2">
                    <input class="pv" :class="{ isdrift: row.drift }" :value="_draftOf(row) ?? row.actual ?? ''"
                      @input="onParamInput(row.key, ($event.target as HTMLInputElement).value)" />
                    <span v-if="!_draftOf(row) && row.actual == null && (_displayedValue(row).isDefault || row.expected != null)" class="default-marker">{{ t('deploy.params.defaultTag') }}</span>
                  </td>
                  <td class="c-def">
                    <span class="mono">{{ row.expected ?? DASH }}</span>
                    <span v-if="row.default != null && String(row.default) !== String(row.expected)" class="hint"> · 目录 {{ row.default }}</span>
                  </td>
                  <td class="c-src">{{ row.source || DASH }}</td>
                  <td class="c-eff">
                    <span v-if="row.effect" class="tag accent">{{ row.effect }}</span>
                    <span v-else class="muted">{{ DASH }}</span>
                  </td>
                  <td class="c-act"><button class="btn sm" @click="resetParam(row)">{{ t('deploy.restoreDefault') }}</button></td>
                </tr>
                <tr v-if="!filteredEngineRows.length"><td colspan="8" class="hint">{{ t('deploy.params.none') }}</td></tr>
              </tbody>
            </table>
          </div>
        </div>

        <!-- 控制台参数 -->
        <div v-if="paramSubTab === 'console'" style="padding: 12px">
          <div class="rowline" style="justify-content: space-between; margin-bottom: 8px; flex-wrap: wrap; gap: 8px">
            <div class="rowline" style="gap: 8px">
              <span class="tag warn">
                {{ t('deploy.params.ops.title') }} · {{ opsRows.filter(_matchParamFilters).length }}
                <span v-if="Object.keys(opsPatch).length" class="badge-inline">{{ t('deploy.params.draft', { n: Object.keys(opsPatch).length }) }}</span>
              </span>
            </div>
            <div class="rowline" style="gap: 8px">
              <button
                class="btn primary btn--sized"
                :disabled="opsLoading || !Object.keys(opsPatch).length"
                @click="applyOpsParams"
              >{{ opsLoading ? t('common.applying') : t('deploy.params.ops.apply') }}</button>
            </div>
          </div>
          <p v-if="opsNotice" class="note">{{ opsNotice }}</p>
          <p v-if="opsError" class="note warn">{{ opsError }}</p>
          <div class="tscroll">
            <table class="tbl ptbl">
              <thead>
                <tr>
                  <th class="c-param">{{ t('deploy.col.param') }}</th>
                  <th class="c-meta">阶段</th>
                  <th class="c-meta">后端</th>
                  <th class="c-exp2">{{ t('deploy.group.current') }}</th>
                  <th class="c-def">{{ t('deploy.col.default') }}</th>
                  <th class="c-src">{{ t('deploy.col.source') }}</th>
                  <th class="c-eff">{{ t('deploy.col.effect') }}</th>
                  <th class="c-act">{{ t('common.actions') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in filteredConsoleRows" :key="row.key" :class="rowToneClass(row)">
                  <td class="c-param">
                    <div class="mono">{{ row.key }}</div>
                    <div v-if="row.what" class="p-what">{{ row.what }}</div>
                  </td>
                  <td class="c-meta"><span class="tag">{{ row.stage ?? DASH }}</span></td>
                  <td class="c-meta"><span v-if="row.backend" class="tag accent">{{ row.backend }}</span><span v-else class="muted">{{ DASH }}</span></td>
                  <td class="c-exp2">
                    <input class="pv" :class="{ isdrift: row.drift }" :value="_draftOf(row) ?? row.actual ?? ''"
                      @input="onParamInput(row.key, ($event.target as HTMLInputElement).value)" />
                    <span v-if="!_draftOf(row) && row.actual == null && (_displayedValue(row).isDefault || row.expected != null)" class="default-marker">{{ t('deploy.params.defaultTag') }}</span>
                  </td>
                  <td class="c-def">
                    <span class="mono">{{ row.expected ?? DASH }}</span>
                    <span v-if="row.default != null && String(row.default) !== String(row.expected)" class="hint"> · 目录 {{ row.default }}</span>
                  </td>
                  <td class="c-src">{{ row.source || DASH }}</td>
                  <td class="c-eff">
                    <span v-if="row.effect" class="tag accent">{{ row.effect }}</span>
                    <span v-else class="muted">{{ DASH }}</span>
                  </td>
                  <td class="c-act"><button class="btn sm" @click="resetParam(row)">{{ t('deploy.restoreDefault') }}</button></td>
                </tr>
                <tr v-if="!filteredConsoleRows.length"><td colspan="8" class="hint">{{ t('deploy.params.none') }}</td></tr>
              </tbody>
            </table>
          </div>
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
.param-subtab-bar {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 10px 12px;
  border-bottom: 1px solid var(--line, #2b3040);
  background: var(--s2s-color-bg-elevated, rgba(0, 0, 0, 0.5));
}
.param-subtab {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 12px;
  font-size: 13px;
  font-weight: 600;
  border-radius: 6px 6px 0 0;
  border: 1px solid transparent;
  background: transparent;
  color: var(--s2s-color-faint);
  cursor: pointer;
  transition: color 0.15s, background 0.15s, border-color 0.15s;

  &:hover {
    color: var(--s2s-color-text);
    background: rgba(59, 130, 246, 0.08);
  }
  &.active {
    color: var(--s2s-color-text);
    background: rgba(59, 130, 246, 0.15);
    border-color: var(--line, #2b3040);
    border-bottom-color: transparent;
  }
}
.count-badge {
  display: inline-block;
  min-width: 18px;
  height: 18px;
  padding: 0 5px;
  line-height: 18px;
  text-align: center;
  font-size: 11px;
  font-weight: 700;
  border-radius: 9px;
  background: var(--s2s-color-bg-elevated, rgba(0, 0, 0, 0.4));
  color: var(--s2s-color-faint);
  border: 1px solid var(--line, #2b3040);
}
.param-subtab.active .count-badge {
  color: #60a5fa;
  border-color: rgba(96, 165, 250, 0.4);
  background: rgba(59, 130, 246, 0.12);
}
.grow {
  flex: 1;
}
.param-filters {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 10px 12px;
  border-bottom: 1px solid var(--line, #2b3040);
  background: var(--s2s-color-bg-elevated, rgba(0, 0, 0, 0.25));
  align-items: center;
}
.param-filters .inp {
  /* 与 .labelled-select 统一尺寸：一行文字、等高 */
  padding: 5px 8px;
  font-size: 12px;
  line-height: 1.3;
  min-height: 28px;
  box-sizing: border-box;
  border: 1px solid rgba(148, 163, 184, 0.25);
  border-radius: 4px;
  color: #e2e8f0;
  background-color: rgba(17, 24, 39, 0.85);
}
.param-filters .inp::placeholder {
  color: #64748b;
}
.param-filters .inp:focus {
  outline: none;
  border-color: rgba(59, 130, 246, 0.8);
  box-shadow: 0 0 0 2px rgba(59, 130, 246, 0.25);
}
.param-filters .inp.search {
  flex: 1;
  min-width: 200px;
}
.param-filters .btn.sm {
  padding: 4px 10px;
  font-size: 12px;
  white-space: nowrap;
}
/* 过滤栏末尾的模板选择 —— 与 LabelledSelect 同高同色，紧跟 reset 按钮 */
.filter-sep {
  width: 1px;
  height: 20px;
  background: rgba(148, 163, 184, 0.25);
  margin: 0 4px;
  flex-shrink: 0;
}
.filter-tpl-label {
  font-size: 12px;
  font-weight: 600;
  color: #93c5fd;
  white-space: nowrap;
  padding-right: 2px;
}
.filter-tpl-select {
  min-width: 200px;
  max-width: 360px;
}
.filter-tpl-btn {
  white-space: nowrap;
  font-size: 12px;
  padding: 5px 14px;
  min-height: 28px;
  border-radius: 4px;
}
.default-marker {
  display: inline-block;
  margin-left: 6px;
  padding: 1px 6px;
  font-size: 10px;
  font-weight: 600;
  border-radius: 8px;
  background: rgba(139, 147, 167, 0.18);
  color: var(--s2s-color-faint);
  vertical-align: middle;
  letter-spacing: 0.3px;
}
.badge-inline {
  margin-left: 6px;
}
.muted {
  color: var(--s2s-color-faint);
}
.c-meta {
  min-width: 90px;
  font-size: 12px;
  color: var(--s2s-color-faint);
}
.c-meta .tag {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 8px;
  background: rgba(139, 147, 167, 0.15);
  color: var(--s2s-color-faint);
  text-decoration: none;
  display: inline-block;
}
.c-meta .tag.accent {
  background: rgba(59, 130, 246, 0.15);
  color: #60a5fa;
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
/* 详情区域：默认隐藏，hover/focus 时作为浮层在上层弹出，不撑开原 panel */
.sync-detail {
  position: absolute;
  top: calc(100% + 8px);
  left: 0;
  min-width: calc(100% - 24px);
  max-width: 440px;
  z-index: 100;
  opacity: 0;
  transform: translateY(-4px);
  pointer-events: none;
  background: var(--s2s-color-bg-elevated, rgba(24, 24, 28, 0.96));
  border: 1px solid var(--s2s-color-border-subtle, rgba(255, 255, 255, 0.08));
  border-radius: 8px;
  padding: 12px 14px;
  box-shadow: 0 8px 28px rgba(0, 0, 0, 0.35);
  backdrop-filter: blur(10px);
  display: block;
  overflow: visible;
  max-height: none;
  white-space: normal;
  transition: opacity 0.22s ease, transform 0.22s ease;
}
.sync-card:hover .sync-detail,
.sync-card:focus-within .sync-detail {
  opacity: 1;
  transform: translateY(0);
  pointer-events: auto;
}
.sync-detail-inner {
  padding: 0;
}
/* 浮层上方小三角，指向 sync-card */
.sync-detail::before {
  content: '';
  position: absolute;
  top: -4px;
  left: 16px;
  width: 8px;
  height: 8px;
  background: var(--s2s-color-bg-elevated, rgba(24, 24, 28, 0.96));
  border-left: 1px solid var(--s2s-color-border-subtle, rgba(255, 255, 255, 0.08));
  border-top: 1px solid var(--s2s-color-border-subtle, rgba(255, 255, 255, 0.08));
  transform: rotate(45deg);
}
.sync-row {
  position: relative;
}
.drift-link {
  font-size: 11px;
  margin-left: auto;
}
.drift-link:hover {
  text-decoration: underline;
  text-underline-offset: 2px;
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