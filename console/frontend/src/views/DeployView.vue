<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'

import MachinePager from '@/components/deploy/MachinePager.vue'
import DeployPipelineTab from '@/components/deploy/DeployPipelineTab.vue'
import DeployParamsModal from '@/components/deploy/DeployParamsModal.vue'
import DeployServicesTab from '@/components/deploy/DeployServicesTab.vue'
import DeployModelsTab from '@/components/deploy/DeployModelsTab.vue'
import SmartSettingsPanel from '@/components/proto/SmartSettingsPanel.vue'
import DeployCatalogTab from '@/components/deploy/DeployCatalogTab.vue'


import { machineConfigApi, type AgentSyncRun, type DraftRefusedKey, type MachineParamRow, type PullPipelineResult } from '@/api/machineConfig'
import type { ModelConfigResult } from '@/api/models'
import { listServiceDeployments, listServices, type ServiceRow as RegistryServiceRow } from '@/api/services'

import { useMachineStore as useMachinesStore } from '@/stores/machine'
import { useModelsStore } from '@/stores/models'
import { useAuthStore } from '@/stores/auth'
import { formatTime } from '@/utils/format'
import { SCENES } from './scenes'
import {
  categoryOf,
  deployKpis,
  isStageModelConfigKey,
  modelBackendOf,
  modelConfigPatchFor,
  modelDefaultFor,
  modelDefaultsFromConfig,
  modelDerivedKeys,
  modelRowsFromPull,
  providerConfigPatchFor,
  resolvedParamsAsRows,
  stageModelIdFromPatch,
  pullMultiInstanceHint,
  reloadPlanForPatch,
  waitForCommandResult,
  type ModelRow,
  type ParamRow,
  type ServiceRow,
} from './deploy.viewmodel'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const machinesStore = useMachinesStore()
const modelsStore = useModelsStore()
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
const draftVersion = ref(0)
const notice = ref('')
const scenes = SCENES
const selectedScene = ref('')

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

// ===== 四 Tab 数据（agent 同步关动优先，机器上报兜底，绝不编造） =====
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

// 模型：agent 拉取 → agent 同步关动 → 机器上报负载，优先级由真源强度决定。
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

// —— Pipeline 流程图模型下拉 ——

/** ENGINE_STAGES 常量，从 catalogMeanings 重导出一次方便使用。 */
const _ENGINE_STAGES = ['vad', 'stt', 'llm', 'tts'] as const

/**
 * 用户在模型下拉里选择的模型 ID（stage → modelId 的 UI 选择态）。
 * 选中后按模型卡派生**真实 catalog 键**写入 modelPatch：
 * `{stage}.backend` + 该 stage 的 `*model_name` 行（llm.model_name / stt.qwen3_asr_model_name /
 * tts.qwen3_tts_model_name …）。键不存在 `runtime.*` 形态——catalog 外的键 putDraft 会 400。
 */
const stageSelectedModel = ref<Record<string, string>>({})
/** 每个引擎 stage 最近一次解析出的完整模型参数与默认值 */
const resolvedModelConfigs = ref<Record<string, ModelConfigResult | null>>({})
const modelConfigLoading = ref<Record<string, boolean>>({})
const modelConfigError = ref<Record<string, string>>({})

/**
 * 每个阶段当前使用的模型 ID（下拉/弹窗回显口径）：
 * 用户选择态优先，其次 displayedModels（agent 同步 / 负载上报）。
 */
const stageModels = computed<Record<string, string | null>>(() => {
  const map: Record<string, string | null> = {}
  for (const stage of _ENGINE_STAGES) {
    const selected = stageSelectedModel.value[stage]
    if (selected) {
      map[stage] = selected
      continue
    }
    const row = displayedModels.value.find((m) => m.serviceId === stage)
    map[stage] = row?.modelId ?? null
  }
  return map
})

/** 每个阶段的可选模型列表：从 modelsStore.rows 按 kind/kinds 过滤后去重。 */
const stageModelOptions = computed<Record<string, Array<{ value: string; label: string }>>>(() => {
  const result: Record<string, Array<{ value: string; label: string }>> = {}
  for (const stage of _ENGINE_STAGES) {
    const seen = new Set<string>()
    const options: Array<{ value: string; label: string }> = []
    for (const card of modelsStore.rows) {
      const matches = card.kind === stage || (card.kinds && card.kinds.includes(stage))
      if (!matches) continue
      if (seen.has(card.modelId)) continue
      seen.add(card.modelId)
      const label = card.name && card.name !== card.modelId
        ? `${card.modelId} · ${card.name}`
        : card.modelId
      options.push({ value: card.modelId, label })
    }
    result[stage] = options
  }
  return result
})

/**
 * 处理模型下拉变更（主界面与参数弹窗共用）：
 * - 记录选择态（回显用）
 * - 清掉该 stage 旧的模型派生键（backend 键 + 该 stage 全部 *model_name / llm.GPUSTACK_* 草稿键）
 * - 按所选模型卡派生真实 catalog 键写入 modelPatch；clear 时只清不写（回退运行值）
 * - llm：卡关联 provider 的接入配置（baseurl/apikey 随 /models 明文返回）联动 llm.BASE_URL / llm.API_KEY
 */
async function onStageModelChange(stage: string, modelId: string): Promise<void> {
  const nextSelected = { ...stageSelectedModel.value }
  if (modelId) nextSelected[stage] = modelId
  else delete nextSelected[stage]
  stageSelectedModel.value = nextSelected

  const stageOfKey = (key: string): string | undefined =>
    rows.value.find((r) => r.key === key)?.stage
  const next = { ...modelPatch.value }
  const previous = resolvedModelConfigs.value[stage]
  const oldKeys = new Set<string>([
    ...modelDerivedKeys(stage, previous),
    ...Object.keys(next).filter((key) => isStageModelConfigKey(key, stage, stageOfKey)),
  ])
  for (const key of oldKeys) delete next[key]
  modelConfigError.value = { ...modelConfigError.value, [stage]: '' }

  if (!modelId) {
    resolvedModelConfigs.value = { ...resolvedModelConfigs.value, [stage]: null }
    modelPatch.value = next
    return
  }

  modelConfigLoading.value = { ...modelConfigLoading.value, [stage]: true }
  try {
    const resolved = await modelsStore.resolveModelConfig(modelId, stage)
    if (stageSelectedModel.value[stage] !== modelId) return
    if (resolved) {
      resolvedModelConfigs.value = { ...resolvedModelConfigs.value, [stage]: resolved }
      Object.assign(next, modelDefaultsFromConfig(resolved))
    } else {
      const card = modelsStore.rows.find((c) => c.modelId === modelId)
      Object.assign(next, modelConfigPatchFor(stage, card, rows.value))
      Object.assign(
        next,
        providerConfigPatchFor(
          stage,
          card ? { baseurl: card.providerBaseurl, apikey: card.providerApikey } : null,
          rows.value
        )
      )
      modelConfigError.value = {
        ...modelConfigError.value,
        [stage]: t('deploy.params.model.resolveFailed'),
      }
    }
  } catch (e: any) {
    if (stageSelectedModel.value[stage] !== modelId) return
    const card = modelsStore.rows.find((c) => c.modelId === modelId)
    Object.assign(next, modelConfigPatchFor(stage, card, rows.value))
    Object.assign(
      next,
      providerConfigPatchFor(
        stage,
        card ? { baseurl: card.providerBaseurl, apikey: card.providerApikey } : null,
        rows.value
      )
    )
    modelConfigError.value = {
      ...modelConfigError.value,
      [stage]: e?.message ?? t('deploy.params.model.resolveFailed'),
    }
  } finally {
    if (stageSelectedModel.value[stage] === modelId) {
      modelConfigLoading.value = { ...modelConfigLoading.value, [stage]: false }
      modelPatch.value = { ...modelPatch.value, ...next }
    }
  }
}

/** 弹窗打开/切换 stage 时，若当前模型尚未解析则补齐解析；只补缺失默认值，不覆盖已有草稿。 */
async function ensureStageModelConfig(stage: string): Promise<void> {
  if (!(_ENGINE_STAGES as readonly string[]).includes(stage)) return
  const modelId = stageModels.value[stage]
  if (!modelId || resolvedModelConfigs.value[stage] || modelConfigLoading.value[stage]) return
  modelConfigLoading.value = { ...modelConfigLoading.value, [stage]: true }
  try {
    const resolved = await modelsStore.resolveModelConfig(modelId, stage)
    if (resolved && stageModels.value[stage] === modelId) {
      resolvedModelConfigs.value = { ...resolvedModelConfigs.value, [stage]: resolved }
      const next = { ...modelPatch.value }
      for (const [key, value] of Object.entries(modelDefaultsFromConfig(resolved))) {
        if (next[key] === undefined) next[key] = value
      }
      modelPatch.value = next
    }
  } finally {
    if (stageModels.value[stage] === modelId) {
      modelConfigLoading.value = { ...modelConfigLoading.value, [stage]: false }
    }
  }
}

// ===== 按模型配置：backend 过滤参数视图 + defaultLoadParams 兜底 =====

/** 某引擎 stage 当前生效的模型 ID（stageModels 已含草稿 patch 优先级）。 */
function currentStageModel(stage: string): string | null {
  return stageModels.value[stage] ?? null
}

/** 每个引擎 stage 当前模型的 backend 裸名（供参数视图按 backend 过滤）；null = 不过滤。 */
const stageModelBackends = computed<Record<string, string | null>>(() => {
  const map: Record<string, string | null> = {}
  for (const stage of _ENGINE_STAGES) {
    const resolved = resolvedModelConfigs.value[stage]
    map[stage] = resolved?.backend
      ? resolved.backend
      : modelBackendOf(modelsStore.rows, currentStageModel(stage))
  }
  return map
})

/** 当前模型解析结果 / defaultLoadParams 折算成目录 key → 显示兜底值。 */
const modelDefaults = computed<Record<string, string>>(() => {
  const out: Record<string, string> = {}
  for (const stage of _ENGINE_STAGES) {
    const mid = currentStageModel(stage)
    const card = mid ? modelsStore.rows.find((c) => c.modelId === mid) : undefined
    const resolved = resolvedModelConfigs.value[stage]
    if (resolved) {
      Object.assign(out, modelDefaultsFromConfig(resolved))
      continue
    }
    if (!card?.defaultLoadParams) continue
    for (const row of rows.value) {
      if (row.stage !== stage) continue
      const value = modelDefaultFor(card, row.key)
      if (value !== undefined) out[row.key] = value
    }
  }
  return out
})



// ===== 加载 & 事件 =====
/** 只刷新参数行/漂移/草稿与版本；保留模型解析态，供「仅保存」后继续编辑。 */
async function reloadParams(): Promise<void> {
  if (!selectedMachine.value) return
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
  // 回显模型下拉：从草稿中该 stage 的模型派生键反推出选中的模型卡，
  // 否则保存/刷新后 stageSelectedModel 丢失，下拉会回退到 agent 上报的旧模型。
  const nextSelected: Record<string, string> = {}
  for (const stage of _ENGINE_STAGES) {
    const mid = stageModelIdFromPatch(stage, modelPatch.value, modelsStore.rows, rows.value)
    if (mid) nextSelected[stage] = mid
  }
  stageSelectedModel.value = nextSelected
  draftVersion.value = draft.version
}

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
  resolvedModelConfigs.value = {}
  modelConfigLoading.value = {}
  modelConfigError.value = {}
  draftNotice.value = ''
  draftError.value = ''
  draftRefused.value = []
  void loadWorkloadsFor(selectedMachine.value)
  void loadServiceRegistry()
  void loadSyncLatest()
  await reloadParams()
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

// ===== 跨 tab 下钻：选中 pipeline/model/service 后打开参数 Modal =====
function selectObject(type: 'pipeline' | 'model' | 'service', id: string, name?: string): void {
  selectedObject.value = { type, id, name: name || id }
  openParamsModal()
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
const draftSaving = ref(false)
const draftNotice = ref('')
const draftError = ref('')
/** P0-b：渲染预检 refused 键（模态框内展示 + 一键移除）。 */
const draftRefused = ref<DraftRefusedKey[]>([])
const renderChecking = ref(false)
const removingRefused = ref(false)

/** 拉取草稿渲染预检；预检接口自身失败不应阻断保存/生效主流程。 */
async function refreshRenderCheck(): Promise<void> {
  if (!selectedMachine.value) {
    draftRefused.value = []
    return
  }
  renderChecking.value = true
  try {
    const result = await machineConfigApi.renderCheckDraft(selectedMachine.value)
    draftRefused.value = result.refused ?? []
  } catch {
    draftRefused.value = []
  } finally {
    renderChecking.value = false
  }
}

/** 一键移除预检拒绝的全部草稿键：以服务端返回的新版本为准，再刷新与预检。 */
async function removeRefusedKeys(): Promise<void> {
  if (!selectedMachine.value || !draftRefused.value.length || removingRefused.value) return
  const keys = draftRefused.value.map((item) => item.key)
  removingRefused.value = true
  draftError.value = ''
  draftNotice.value = ''
  try {
    const updated = await machineConfigApi.removeDraftKeys(
      selectedMachine.value,
      keys,
      draftVersion.value
    )
    // 服务端回包是唯一真相源（乐观锁版本以它为准）
    draftVersion.value = updated.version
    draftNotice.value = t('deploy.modal.refusedRemoved', { count: keys.length })
    await reloadParams()
    await refreshRenderCheck()
  } catch (e: any) {
    draftError.value = e?.message ?? t('deploy.modal.refusedRemoveFailed')
  } finally {
    removingRefused.value = false
  }
}

/** 三类 patch 共用同一条落库路径：变更先写入 cfg_machine_draft，再考虑生效方式。 */
async function persistDraft(): Promise<void> {
  if (!selectedMachine.value) return
  const values = patch.value
  if (!Object.keys(values).length) {
    throw new Error(t('deploy.params.emptyPatch'))
  }
  const saved = await machineConfigApi.putDraft(selectedMachine.value, values, draftVersion.value)
  // 以后端返回版本为准，避免连续保存时乐观锁版本漂移
  if (typeof saved?.version === 'number') draftVersion.value = saved.version
  // 保存后立即预检：refused 键在模态框内可见，不阻断后续命令通道（P0-a/b 解耦）
  await refreshRenderCheck()
}

/** 仅保存草稿：不调用任何 agent 命令，刷新草稿版本后可继续选择生效方式。 */
async function saveParams(): Promise<void> {
  if (!selectedMachine.value) return
  draftSaving.value = true
  draftNotice.value = ''
  draftError.value = ''
  try {
    await persistDraft()
    draftNotice.value = t('deploy.modal.saved')
    await reloadParams()
  } catch (e: any) {
    draftError.value = e?.message ?? t('deploy.modal.saveFailed')
  } finally {
    draftSaving.value = false
  }
}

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
    await persistDraft()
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
    await persistDraft()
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
  // 由改动 key 的 stage 精确推断 reload 计划：stt→asr / llm→llm / tts→tts；vad 无热重载 → 重启
  const plan = reloadPlanForPatch(modelPatch.value, rows.value)
  if (!plan.modules.length && !plan.needsRestart) {
    modelError.value = t('deploy.params.model.noModule')
    return
  }
  modelLoading.value = true
  modelNotice.value = ''
  modelError.value = ''
  try {
    // 先持久化 draft，再按计划下发模型重载 / 重启命令
    await persistDraft()
    const parts: string[] = []
    if (plan.modules.length) {
      const issued = await machineConfigApi.modelReload(selectedMachine.value, plan.modules)
      const wait = await waitForCommandResult(
        () => machineConfigApi.listCommands(selectedMachine.value!, 50),
        issued.command_id
      )
      if (wait.status === 'succeeded') {
        parts.push(t('deploy.params.model.appliedOk', { modules: plan.modules.join('/') }))
      } else if (wait.status === 'failed') {
        modelError.value = t('deploy.params.model.appliedFailed', {
          error: wait.command?.error || 'unknown',
        })
        return
      } else {
        parts.push(t('deploy.params.model.appliedTimeout'))
      }
    }
    if (plan.needsRestart) {
      // VAD 参数不支持热重载：附带重启使配置生效，并明示差异
      const issued = await machineConfigApi.rebootAgent(selectedMachine.value)
      const wait = await waitForCommandResult(
        () => machineConfigApi.listCommands(selectedMachine.value!, 50),
        issued.command_id,
        { timeoutMs: 120_000 }
      )
      if (wait.status === 'succeeded') {
        parts.push(t('deploy.params.model.restartOk'))
      } else if (wait.status === 'failed') {
        parts.push(t('deploy.params.model.restartFailed', { error: wait.command?.error || 'unknown' }))
      } else {
        parts.push(t('deploy.params.model.restartTimeout'))
      }
    }
    modelNotice.value = parts.join(' · ')
    await load()
  } catch (e: any) {
    modelError.value = e?.message ?? t('deploy.params.applyFailed')
  } finally {
    modelLoading.value = false
  }
}

// ===== DeployParamsModal 控制 =====
const paramsModalOpen = ref(false)
const paramsModalStage = ref<string | undefined>(undefined)
/** 各引擎 stage 的模型完整参数行（补全目录缺失项）。 */
const modalModelResolvedParams = computed<
  Record<string, Array<ParamRow & { type?: string; choices?: string[] }>>
>(() => {
  const map: Record<string, Array<ParamRow & { type?: string; choices?: string[] }>> = {}
  for (const stage of _ENGINE_STAGES) {
    map[stage] = resolvedParamsAsRows(resolvedModelConfigs.value[stage])
  }
  return map
})
function openParamsModal(stage?: string): void {
  paramsModalStage.value = stage
  paramsModalOpen.value = true
  if (stage) ensureStageModelConfig(stage)
}
watch([paramsModalOpen, paramsModalStage], ([open, stage]) => {
  if (open && stage) ensureStageModelConfig(stage)
  // 打开弹窗即预检当前草稿：历史遗留的 refused 键（如 29 个无落点键）直接可见
  if (open) void refreshRenderCheck()
})
// Modal emit resetParam(key: string)，现有 resetParam(row: ParamRow) 签名不匹配，加 wrapper
function resetParamKey(key: string): void {
  const row = rows.value.find((r) => r.key === key)
  if (row) resetParam(row)
}

onMounted(() => {
  void load()
  void modelsStore.load()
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
                <!-- Drift jump link → 打开参数 Modal 让用户看到漂移参数 -->
                <span v-if="(syncResult.summary?.driftCount ?? 0) > 0"
                      class="hint drift-link"
                      style="cursor: pointer; color: var(--s2s-color-warning)"
                      @click="openParamsModal()">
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
        :stage-models="stageModels"
        :stage-model-options="stageModelOptions"
        :stage-model-backends="stageModelBackends"
        @goto-params="() => openParamsModal()"
        @open-params="openParamsModal"
        @select="(id) => selectObject('pipeline', id, id)"
        @model-change="(stage, modelId) => onStageModelChange(stage, modelId)"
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
        @goto-params="() => openParamsModal()"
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

    <!-- Catalog Tab -->
    <div v-show="tab === 'catalog'">
      <DeployCatalogTab :role="role" />
    </div>

    <!-- DeployParamsModal -->
    <DeployParamsModal
      v-if="paramsModalOpen"
      v-model:open="paramsModalOpen"
      :machine-id="selectedMachine"
      :profile="profile"
      :rows="rows"
      :hot-patch="hotPatch"
      :model-patch="modelPatch"
      :ops-patch="opsPatch"
      :default-stage="paramsModalStage"
      :stage-models="stageModels"
      :stage-model-backends="stageModelBackends"
      :stage-model-options="stageModelOptions"
      :model-defaults="modelDefaults"
      :model-resolved-params="modalModelResolvedParams"
      :model-config-loading="modelConfigLoading"
      :model-config-error="modelConfigError"
      :apply-hot="applyHotParams"
      :apply-model="applyModelParams"
      :apply-ops="applyOpsParams"
      :save-draft="saveParams"
      :draft-saving="draftSaving"
      :hot-loading="hotLoading"
      :model-loading="modelLoading"
      :ops-loading="opsLoading"
      :hot-error="hotError"
      :model-error="modelError"
      :ops-error="opsError"
      :draft-error="draftError"
      :hot-notice="hotNotice"
      :model-notice="modelNotice"
      :ops-notice="opsNotice"
      :draft-notice="draftNotice"
      :refused-keys="draftRefused"
      :render-checking="renderChecking"
      :removing-refused="removingRefused"
      @setValue="onParamInput"
      @resetParam="resetParamKey"
      @remove-refused="removeRefusedKeys"
      @stage-change="ensureStageModelConfig"
      @model-change="(stage, modelId) => onStageModelChange(stage, modelId)"
    />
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
/* Tooltip 容器：内动，hover/focus 时弹出 tip-box */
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