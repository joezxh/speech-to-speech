// views/machines.viewmodel.ts — 机器页视图模型（Task 12，可测纯函数）。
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

export type CommandKind = 'drain' | 'resume' | 'reboot' | 'config_restart' | 'recover' | 'health_check' | 'model_reload'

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

/** 原型机器行动作：排空中→恢复，不可达/故障→拉起，其他→排空+重启。 */
export function commandActions(
  state: string,
  activeKinds: string[],
  supportsModelReload = false
): Array<{ kind: CommandKind; labelKey: string; disabled: boolean }> {
  const kinds: CommandKind[] =
    state === 'draining'
      ? ['resume']
      : state === 'unreachable' || state === 'bad' || state === 'offline'
        ? ['recover']
        : ['drain', 'reboot', 'config_restart']
  if (supportsModelReload && state !== 'draining' && state !== 'unreachable' && state !== 'bad' && state !== 'offline') {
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
