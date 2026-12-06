// views/machines.viewmodel.ts — 机器页视图模型（Task 12，可测纯函数）。
import type { ModelCard } from '@/api/models'

export interface WorkloadRow {
  kind: string
  engine: string
  model: string
  port: number | null
  listen: string
  publicAddr: string
  vramGb: number | null
  healthPath: string
  healthIntervalS: number
  note: string
  // agent 从生效配置采集的模型与全部参数（密钥已掩码）。
  params?: Record<string, unknown>
}

type NodeMetricInput = Pick<
  MachineRow,
  'cpuPct' | 'memUsedGb' | 'memTotalGb' | 'memPct' | 'gpuUtilPct' | 'gpuMemUsedGb' | 'collectedAt'
>

export function nodeMetricSummary(machine: Partial<NodeMetricInput>): Array<{ key: string; value: string }> {
  const dash = '—'
  return [
    { key: 'cpu', value: machine.cpuPct == null ? dash : `${machine.cpuPct}%` },
    {
      key: 'mem',
      value: machine.memUsedGb == null ? dash
        : `${machine.memUsedGb} / ${machine.memTotalGb ?? dash} GB (${machine.memPct ?? dash}%)`
    },
    { key: 'gpu', value: machine.gpuUtilPct == null ? dash : `${machine.gpuUtilPct}%` },
    { key: 'gpuMem', value: machine.gpuMemUsedGb == null ? dash : `${machine.gpuMemUsedGb} GB` },
    { key: 'collectedAt', value: machine.collectedAt || dash }
  ]
}

export function workloadParamEntries(
  params: Record<string, unknown> | undefined
): Array<{ key: string; value: string }> {
  if (!params) return []
  return Object.entries(params)
    .map(([key, value]) => ({
      key,
      value: typeof value === 'object' && value !== null ? JSON.stringify(value) : String(value)
    }))
    .sort((a, b) => a.key.localeCompare(b.key))
}

export type ModelAliasSource = Pick<ModelCard, 'modelId' | 'name'> &
  Partial<Pick<ModelCard, 'repoId' | 'modelFileNames'>>

function modelBasename(value: string): string {
  const text = value.trim().replace(/\\/g, '/').replace(/\/+$/, '')
  return text.split('/').pop() || ''
}

/** 本地权重文件名/注册 ID/仓库末段 → 注册模型名（大小写不敏感）。 */
export function buildModelAliases(cards: ModelAliasSource[]): Map<string, string> {
  const aliases = new Map<string, string>()
  for (const card of cards) {
    const label = card.name || card.modelId
    if (!label) continue
    const candidates = [
      ...(card.modelFileNames || '').split(';'),
      card.modelId,
      card.name,
      card.repoId ? modelBasename(card.repoId) : ''
    ]
    for (const candidate of candidates) {
      const key = candidate.trim().toLowerCase()
      if (key) aliases.set(key, label)
    }
  }
  return aliases
}

/** 把 agent 上报的“ · ”拼接模型串映射为注册名；未命中的段只保留文件名。 */
export function resolveModelLabel(model: string, aliases: Map<string, string>): string {
  if (!model) return ''
  return model
    .split('·')
    .map((part) => {
      const raw = part.trim()
      if (!raw) return ''
      const basename = modelBasename(raw)
      return aliases.get(raw.toLowerCase()) || aliases.get(basename.toLowerCase()) || basename
    })
    .filter(Boolean)
    .join(' · ')
}

/** 参数单元格行内只显示关键参数 port；缺失显示破折号。 */
export function workloadParamPort(
  params: Record<string, unknown> | undefined,
  fallback: number | null | undefined
): string {
  const value = params?.port ?? fallback
  return value === null || value === undefined || value === '' ? '—' : String(value)
}

export interface MachineRow {
  machineId: string
  clusterId: string
  profile: string | null
  addr: string
  role: string
  gpu: string
  gpuTotalGb: number | null
  // 平台类型与驱动描述（模板硬件校验展示用；旧 agent 未上报时 platform 为推断值）。
  platform: string
  driver: string
  version: string
  state: string
  registryMode: string
  agentVersion: string
  protocolVersion: number | null
  lastSeen: string | null
  workloads: WorkloadRow[]
  // 节点资源与部署详情（agent 心跳上报，缺失为 null/空）
  gpuUtilPct?: number | null
  cpuPct?: number | null
  loadAvg?: number[]
  memTotalGb?: number | null
  memUsedGb?: number | null
  memPct?: number | null
  gpuMemUsedGb?: number | null
  gpuMemTotalGb?: number | null
  pipelineVramGb?: number | null
  collectedAt?: string | null
  deployment?: { runtime?: Record<string, unknown>; declared?: Record<string, unknown> }
  deployedAt?: string | null
  configSource?: string | null
  lastPushAt?: string | null
  lastPushBy?: string
}

export interface TestStepIn {
  key: string
  label: string
  state: 'pass' | 'pending' | 'fail'
  detail?: Record<string, unknown>
}

export interface TestStepView {
  key: string
  label: string
  state: 'ok' | 'running' | 'fail'
}

/** 机器测试诊断详情（后端 machine_test_service.diagnostic_detail 的 camelCase 契约）。 */
export interface MachineDiagnosticDetail {
  connectivity: { ok: boolean; reachable: boolean | null; error: string }
  models: Record<string, string>
  paramsCount: number
  vramGb: number | null
  resources: Record<string, unknown>
  deploymentCounts: { runtime: number; declared: number }
  logs: { sources: string[]; lines: number; bytes: number; uploaded: number }
  digest: string
  reportedKinds: string[]
  errors: Record<string, string>
}

export interface SummaryRow {
  key: string
  value: string
}

const _dash = '—'
const _fmt = (value: unknown): string => (value == null || value === '' ? _dash : String(value))

/** 诊断详情 → 面板摘要行；缺字段一律显示破折号，绝不伪造 0。 */
export function diagnosticSummary(detail: MachineDiagnosticDetail | null): SummaryRow[] {
  if (!detail) return []
  const resources = detail.resources ?? {}
  const cpu = resources['cpu_pct']
  const mem = resources['mem_pct']
  const gpu = resources['gpu_util_pct']
  const vram = resources['pipeline_vram_gb'] ?? detail.vramGb
  const resourceParts = [
    cpu == null ? null : `CPU ${_fmt(cpu)}%`,
    mem == null ? null : `MEM ${_fmt(mem)}%`,
    gpu == null ? null : `GPU ${_fmt(gpu)}%`,
    vram == null ? null : `VRAM ${_fmt(vram)}GB`
  ].filter((part): part is string => part !== null)
  const models = Object.keys(detail.models ?? {}).length
  return [
    { key: 'connectivity', value: detail.connectivity?.ok === true ? 'ok' : 'fail' },
    { key: 'models', value: `${models}` },
    { key: 'params', value: `${detail.paramsCount ?? 0}` },
    { key: 'resources', value: resourceParts.length ? resourceParts.join(' · ') : _dash },
    {
      key: 'deployment',
      value: `${detail.deploymentCounts?.runtime ?? 0} / ${detail.deploymentCounts?.declared ?? 0}`
    },
    {
      key: 'logs',
      value: `${detail.logs?.uploaded ?? 0} / ${detail.logs?.lines ?? 0}`
    },
    { key: 'digest', value: detail.digest || _dash }
  ]
}

/** 局部采集失败单独列出，固定按 key 排序便于比对。 */
export function diagnosticErrors(detail: MachineDiagnosticDetail | null): SummaryRow[] {
  if (!detail?.errors) return []
  return Object.entries(detail.errors)
    .map(([key, value]) => ({ key, value: _fmt(value) }))
    .sort((a, b) => a.key.localeCompare(b.key))
}

export function filterMachines(rows: MachineRow[], q: string): MachineRow[] {
  const needle = q.trim().toLowerCase()
  if (!needle) return rows
  return rows.filter(
    (row) => row.machineId.toLowerCase().includes(needle) || row.addr.toLowerCase().includes(needle)
  )
}

export function vramSummary(
  rows: WorkloadRow[],
  machineTotalGb: number | null
): { usedGb: number; totalGb: number; pct: number } {
  const usedGb = Math.round(rows.reduce((sum, w) => sum + (w.vramGb ?? 0), 0) * 10) / 10
  const totalGb = machineTotalGb ?? 0
  const pct = totalGb > 0 ? Math.round((usedGb / totalGb) * 1000) / 10 : 0
  return { usedGb, totalGb, pct }
}

/** 心跳采集的节点显存水位（used/total + 百分比）；缺任一真值返回 null，不伪装 0。 */
export function vramWatermark(
  machine: Pick<MachineRow, 'gpuMemUsedGb' | 'gpuMemTotalGb' | 'gpuTotalGb'>
): { usedGb: number; totalGb: number; pct: number } | null {
  const usedGb = machine.gpuMemUsedGb
  const totalGb = machine.gpuMemTotalGb ?? machine.gpuTotalGb
  if (usedGb == null || totalGb == null || totalGb <= 0) return null
  return { usedGb, totalGb, pct: Math.round((usedGb / totalGb) * 1000) / 10 }
}

const _BEIJING_TIME_PARTS: Intl.DateTimeFormatOptions = {
  timeZone: 'Asia/Shanghai',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
  hourCycle: 'h23'
}

/** 最后心跳 → 北京时间（UTC+8）到秒；空值/解析失败返回破折号，绝不本地化猜测。 */
export function formatLastSeen(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  const parts = new Intl.DateTimeFormat('en-CA', _BEIJING_TIME_PARTS).formatToParts(date)
  const get = (type: Intl.DateTimeFormatPartTypes): string =>
    parts.find((part) => part.type === type)?.value ?? ''
  return `${get('year')}-${get('month')}-${get('day')} ${get('hour')}:${get('minute')}:${get('second')}`
}

export function workloadTags(rows: WorkloadRow[]): { kind: string; count: number }[] {
  const counts = new Map<string, number>()
  for (const row of rows) counts.set(row.kind, (counts.get(row.kind) ?? 0) + 1)
  return [...counts.entries()].map(([kind, count]) => ({ kind, count }))
}

export interface ClusterOption {
  value: string
  label: string
}

/** 机器表单的集群下拉选项：集群表全量 + 当前值兜底（软关联：旧值必须可选）。 */
export function clusterOptions(
  clusters: Array<{ name: string }>,
  current: string
): ClusterOption[] {
  const values = clusters.map((cluster) => cluster.name)
  if (current && !values.includes(current)) values.push(current)
  return values.map((value) => ({ value, label: value }))
}

/** 命令状态展示：accepted/progress 视为进行中，expired 单独提示。 */
export function commandStatusView(status: string): 'pending' | 'running' | 'done' | 'failed' | 'expired' {
  if (status === 'succeeded') return 'done'
  if (status === 'failed') return 'failed'
  if (status === 'expired') return 'expired'
  if (status === 'dispatched' || status === 'accepted' || status === 'progress') return 'running'
  return 'pending'
}

export interface MachineCommandView {
  commandId: string
  machineId: string
  kind: string
  status: string
  payload: Record<string, unknown>
  result: Record<string, unknown> | null
  error: string
  expiresAt: string | null
  dispatchedAt: string | null
  finishedAt: string | null
  createdAt: string | null
}

export type CommandKind = 'reboot' | 'health_check' | 'model_reload' | 'sessions_update'

export const RELOAD_MODULES = ['asr', 'llm', 'tts'] as const
export type ReloadModule = (typeof RELOAD_MODULES)[number]

/** 去重并按 asr→llm→tts 规范顺序返回；非法模块忽略。 */
export function normalizeReloadModules(modules: string[]): ReloadModule[] {
  const selected = new Set(modules.filter((m): m is ReloadModule => RELOAD_MODULES.includes(m as ReloadModule)))
  return RELOAD_MODULES.filter((m) => selected.has(m))
}

/** 构造 model_reload 命令 payload（camelCase，路由层原样持久化）。 */
export function buildReloadPayload(
  modules: string[],
  options: { scope?: 'all' | 'unit'; unitIndex?: number | null; drain?: boolean; drainTimeoutMs?: number } = {}
): Record<string, unknown> {
  return {
    modules: normalizeReloadModules(modules),
    scope: options.scope ?? 'all',
    unitIndex: options.unitIndex ?? null,
    drain: options.drain ?? true,
    drainTimeoutMs: options.drainTimeoutMs ?? 5000
  }
}

/** 机器操作：统一返回 reboot，支持时追加 model_reload。 */
export function commandActions(
  _state: string,
  activeKinds: string[],
  supportsModelReload = false
): Array<{ kind: CommandKind; labelKey: string; disabled: boolean }> {
  const kinds: CommandKind[] = ['reboot']
  if (supportsModelReload) {
    kinds.push('model_reload')
  }
  return kinds.map((kind) => ({
    kind,
    labelKey: `machines.action.${kind}`,
    disabled: activeKinds.includes(kind)
  }))
}

/** agent 端 _service_matches 接受 kind 或 kind:port，这里生成同一个稳定 ID。 */
export function serviceIdOf(workload: WorkloadRow): string {
  return workload.port == null ? workload.kind : `${workload.kind}:${workload.port}`
}

export function latestHealth(
  commands: MachineCommandView[],
  serviceId: string
): MachineCommandView | undefined {
  return commands
    .filter(
      (command) =>
        command.kind === 'health_check' && command.payload?.service_id === serviceId
    )
    .sort((a, b) => String(b.createdAt ?? '').localeCompare(String(a.createdAt ?? '')))[0]
}

/** 检查结果四态：无命令=unknown，进行中=checking，真结果=ok/bad。 */
export function healthState(
  command: MachineCommandView | undefined
): 'unknown' | 'checking' | 'ok' | 'bad' {
  if (!command) return 'unknown'
  if (command.status === 'pending' || command.status === 'dispatched') return 'checking'
  if (command.result?.reachable === true && command.status === 'succeeded') return 'ok'
  if (command.result?.reachable === false || command.status === 'failed') return 'bad'
  return 'unknown'
}

/** 后端 pass/pending/fail → 面板 ok/running/fail（三步测试的点色状态机）。 */
export function testStepsToView(steps: TestStepIn[]): TestStepView[] {
  return steps.map((step) => ({
    key: step.key,
    label: step.label,
    state: step.state === 'pass' ? 'ok' : step.state === 'fail' ? 'fail' : 'running'
  }))
}

// ── 机器关联视图（2026-12-03）：契约类型与纯函数 ─────────────────────────────
// 状态枚举与后端 machine_relation_status.py 一一对应；缺数据一律 offline/unknown，不填默认值。

export type SnapshotState = 'online' | 'stale' | 'offline' | 'unknown'
export type PipelineCompare = 'match' | 'drift' | 'offline' | 'unknown'
export type ConfigState = 'clean' | 'drift' | 'pending' | 'unknown'
export type ApplyMode = 'hot' | 'restart' | 'unknown'

export interface RelationBadge {
  key: string
  reason: string
}

export interface MachineRelationRow {
  machineId: string
  addr: string
  role: string
  state: string
  gpu: string
  gpuTotalGb: number | null
  platform: string
  driver: string
  version: string
  agentVersion: string
  registryMode: string
  lastSeenAt: string | null
  clusterId: string
  profile: string
  instances: { count: number; ids: string[] }
  pipeline: {
    name: string
    pipelineId: number | null
    profile: string
    schemaVersion: number | null
    revision: number | null
    templateId: number | null
    templateName: string | null
    source: string
  }
  snapshot: {
    state: SnapshotState
    digest: string
    specHash: string
    reportedAt: string | null
    generatedAt: string
    pipelineVersion: string
    hasCatalog: boolean
    hasGraph: boolean
    hasEngineInfo: boolean
  }
  pipelineCompare: PipelineCompare
  models: { count: number; ids: string[] }
  services: { count: number; ids: string[] }
  params: { driftCount: number; pendingCount: number }
  cluster: {
    name: string
    registry: string
    baselineProfile: string
    memberCount: number
  }
  badges: RelationBadge[]
}

export interface RelationMachine {
  machineId: string
  addr: string
  role: string
  state: string
  gpu: string
  gpuTotalGb: number | null
  platform: string
  driver: string
  version: string
  agentVersion: string
  registryMode: string
  lastSeenAt: string | null
  profile: string
  profileSource: string
  pipelineVramGb: number | null
  memUsedGb: number | null
  memTotalGb: number | null
  gpuMemUsedGb: number | null
  gpuMemTotalGb: number | null
  collectedAt: string | null
}

export interface RelationInstance {
  instanceId: string
  baseUrl: string
  clusterId: string
  enabled: boolean
  drainRequested: boolean
  weight: number
  labels: Record<string, unknown>
  note: string
}

export interface RelationParam {
  key: string
  expected: string | null
  actual: string | null
  draft: string | null
  state: ConfigState
  source: string
  effect: string
  applyMode: ApplyMode
  scope: string
  type: string
  what: string
  drift: boolean
}

export interface RelationCatalog {
  engineVersion: string
  nodeTypeCount: number
  nodeTypes: string[]
  backendCount: number
  backends: string[]
  constraints: unknown[]
}

export interface RelationGraph {
  specHash: string
  bootId: string
  schemaVersion: number | null
  nodeCount: number
  edgeCount: number
  nodes: Array<{ id: string; type: string; backend: string; enabled: boolean; state: unknown }>
  edges: unknown[]
}

export interface RelationEngineInfo {
  pipelines: unknown[]
  poolSize: number | null
  pool: unknown
}

export interface MachineRelationDetail {
  machine: RelationMachine
  instances: RelationInstance[]
  pipeline: MachineRelationRow['pipeline'] & { compare: PipelineCompare; publishedUnsupported: boolean }
  snapshot: {
    state: SnapshotState
    digest: string
    payloadDigest: string
    pipelineVersion: string
    generatedAt: string
    reportedAt: string | null
    updatedAt: string | null
    catalog: RelationCatalog
    graph: RelationGraph
    engineInfo: RelationEngineInfo
  }
  models: Array<{
    modelId: string
    name: string
    kind: string
    version: string
    backendName: string
    minVramGb: number | null
    status: string
    deployment: string
    inRegistry: boolean
    services: string[]
    startupParams: Record<string, unknown>
    agentState: string
    verifiedAt: string | null
  }>
  services: Array<{
    serviceId: string
    kind: string
    engine: string
    port: number | null
    endpoint: string
    state: string
    registered: boolean
    modelCardId: string
    modelName: string
    agentState: string
    verifiedAt: string | null
    startupParams: Record<string, unknown>
    regInfo: Record<string, unknown>
  }>
  workloads: RelationWorkload[]
  params: {
    driftCount: number
    pendingCount: number
    total: number
    shown: number
    rows: RelationParam[]
  }
  cluster: {
    name: string
    registry: string
    baselineProfile: string
    policy: string
    note: string
    memberCount: number
  }
  badges: RelationBadge[]
}

export interface RelationWorkload {
  kind: string
  engine: string
  model: string
  port: number | null
  listenAddr: string
  publicAddr: string
  vramGb: number | null
  healthPath: string
  state: string
  params: Record<string, unknown>
  readOnly: true
}

export interface RelationFilterState {
  q: string
  cluster: string
  role: string
  state: string
  profile: string
  pipeline: string
  model: string
  service: string
  drift: '' | 'yes' | 'no'
  snapshotState: '' | SnapshotState
}

export const EMPTY_RELATION_FILTERS: RelationFilterState = {
  q: '',
  cluster: '',
  role: '',
  state: '',
  profile: '',
  pipeline: '',
  model: '',
  service: '',
  drift: '',
  snapshotState: ''
}

export type RelationSortKey =
  | 'machineId' | 'cluster' | 'role' | 'state' | 'profile' | 'pipeline'
  | 'snapshot' | 'models' | 'services' | 'drift' | 'lastSeenAt'

export interface RelationSort {
  key: RelationSortKey
  dir: 'asc' | 'desc'
}

const _relLower = (value: unknown): string => (value == null ? '' : String(value).toLowerCase())

/** 多维筛选 + 排序：与后端状态枚举一致，可编辑/只读筛选不混入。 */
export function filterMachineRelations(
  rows: MachineRelationRow[],
  filters: Partial<RelationFilterState>,
  sort?: RelationSort | null
): MachineRelationRow[] {
  const f = { ...EMPTY_RELATION_FILTERS, ...filters }
  const needle = f.q.trim().toLowerCase()
  const out = rows.filter((row) => {
    if (needle) {
      const hay = [
        row.machineId, row.addr, row.clusterId, row.cluster.name, row.profile,
        row.pipeline.name, ...row.models.ids, ...row.services.ids
      ].join(' ').toLowerCase()
      if (!hay.includes(needle)) return false
    }
    if (f.cluster && row.clusterId !== f.cluster && row.cluster.name !== f.cluster) return false
    if (f.role && row.role !== f.role) return false
    if (f.state && row.state !== f.state) return false
    if (f.profile && row.profile !== f.profile) return false
    if (f.pipeline && !_relLower(row.pipeline.name).includes(f.pipeline.toLowerCase())) return false
    if (f.model && !row.models.ids.some((id) => id.toLowerCase().includes(f.model.toLowerCase()))) return false
    if (f.service && !row.services.ids.some((id) => id.toLowerCase().includes(f.service.toLowerCase()))) return false
    const hasDrift = row.params.driftCount > 0 || row.pipelineCompare === 'drift'
    if (f.drift === 'yes' && !hasDrift) return false
    if (f.drift === 'no' && hasDrift) return false
    if (f.snapshotState && row.snapshot.state !== f.snapshotState) return false
    return true
  })
  if (!sort) return out
  const valueOf = (row: MachineRelationRow): string | number => {
    switch (sort.key) {
      case 'machineId': return row.machineId
      case 'cluster': return row.cluster.name || row.clusterId
      case 'role': return row.role
      case 'state': return row.state
      case 'profile': return row.profile
      case 'pipeline': return row.pipeline.name
      case 'snapshot': return row.snapshot.state
      case 'models': return row.models.count
      case 'services': return row.services.count
      case 'drift': return row.params.driftCount
      case 'lastSeenAt': return row.lastSeenAt ?? ''
      default: return row.machineId
    }
  }
  return [...out].sort((a, b) => {
    const av = valueOf(a)
    const bv = valueOf(b)
    const cmp = typeof av === 'number' && typeof bv === 'number'
      ? av - bv
      : String(av).localeCompare(String(bv))
    return sort.dir === 'desc' ? -cmp : cmp
  })
}

export type BadgeTone = 'ok' | 'warn' | 'bad' | 'accent' | 'orange' | 'hot' | 'both'
  | 'container' | 'start' | 'fixed' | 'ro' | 'draft' | 'equal' | 'diff'

export const SNAPSHOT_STATE_TONE: Record<SnapshotState, BadgeTone> = {
  online: 'ok', stale: 'orange', offline: 'bad', unknown: 'warn'
}
export const PIPELINE_COMPARE_TONE: Record<PipelineCompare, BadgeTone> = {
  match: 'ok', drift: 'orange', offline: 'bad', unknown: 'warn'
}
export const CONFIG_STATE_TONE: Record<ConfigState, BadgeTone> = {
  clean: 'ok', drift: 'orange', pending: 'warn', unknown: 'warn'
}
export const APPLY_MODE_TONE: Record<ApplyMode, BadgeTone> = {
  hot: 'hot', restart: 'start', unknown: 'warn'
}
const RELATION_BADGE_TONE: Record<string, BadgeTone> = {
  unregistered: 'warn',
  snapshot_offline: 'bad',
  snapshot_stale: 'orange',
  snapshot_unknown: 'warn',
  pipeline_drift: 'orange',
  config_drift: 'orange',
  config_pending: 'warn',
  service_unverified: 'warn',
  model_unlinked: 'accent'
}

/** 后端徽标 key → 展示色；未知 key 保守用 warn，不吞掉异常。 */
export function relationBadgeTone(key: string): BadgeTone {
  return RELATION_BADGE_TONE[key] ?? 'warn'
}

/** 生效方式文案键：热更新/重启/未知，供 i18n 映射。 */
export function applyModeLabelKey(mode: ApplyMode): string {
  return `machines.relation.applyMode.${mode}`
}