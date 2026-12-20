import type { ServiceCheck, ServiceDeploymentRow, ServiceRow } from '@/api/services'
import type { MachineRow, WorkloadRow } from './machines.viewmodel'

export interface DetailRow {
  label: string
  value: string
}

export function serviceDetail(row: ServiceRow | null): DetailRow[] {
  if (!row) return []
  return [
    { label: 'serviceId', value: row.serviceId },
    { label: 'serviceKey', value: row.serviceKey || row.serviceId },
    { label: 'source', value: row.source || '—' },
    { label: 'machineId', value: row.machineId || '—' },
    { label: 'kind', value: row.kind },
    { label: 'engine', value: row.engine || '—' },
    { label: 'port', value: row.port == null ? '—' : String(row.port) },
    { label: 'endpoint', value: row.endpoint || '—' },
    { label: 'state', value: row.state },
    { label: 'modelCardId', value: row.modelCardId || '—' },
    { label: 'modelName', value: row.modelName || '—' },
    { label: 'updatedAt', value: row.updatedAt || '—' }
  ]
}

export function serviceOptions(rows: ServiceRow[]): Array<{ value: string; label: string }> {
  return rows.map((row) => ({ value: row.serviceId, label: `${row.serviceId} · ${row.state}` }))
}

/** Agent 侧 _service_matches() 只认 kind 或 kind:port，不是注册表 Service ID。 */
export function probeKeyFor(kind: string, port: number | null): string {
  return port == null ? kind : `${kind}:${port}`
}

/** BasMachine.state 派生原型五态；机器行缺失时回退部署快照的 agent_state。 */
export function agentStateOf(machine: MachineRow | undefined, deploymentState?: string): string {
  if (!machine) return deploymentState || 'unregistered'
  return (
    { ok: 'online', warn: 'degraded', draining: 'draining' } as Record<string, string>
  )[machine.state] || 'offline'
}

export function serviceStatusTag(state: string): string {
  if (state === 'registered') return 'ok'
  if (state === 'draining') return 'orange'
  return 'warn'
}

export function checkKey(serviceId: string, machineId: string): string {
  return `service:${serviceId}:${machineId}`
}

export interface ServiceFormState {
  serviceId: string
  machineId: string
  kind: string
  engine: string
  /** 提交为 modelCardId（映射到部署关联）；可空、可自由输入。 */
  model: string
  /** 端口文本：'' 表示空（提交 null）；填写时必须为 1–65535（允许单位数）。 */
  portText: string
  /** 人工维护的 canonical endpoint，可空。 */
  endpoint: string
  /** regInfo 的 JSON 文本（对象）；保存时解析，绝不写入 probeKey/vramGb。 */
  regInfoText: string
  enabled: boolean
  // 以下为编辑态只读回填字段，不参与 POST/PUT 写入体。
  serviceKey?: string
  source?: string
  createdAt?: string | null
  updatedAt?: string | null
}

/** regInfo 中可派生或归运行时权威表的受保护键，任何前端写入都必须剥离。 */
export const REG_INFO_PROTECTED_KEYS = ['probeKey', 'vramGb'] as const

/** 端口文本解析：空串 → null；合法 1–65535 → 数字；非法 → undefined。 */
export function parsePortText(text: string): number | null | undefined {
  const trimmed = text.trim()
  if (!trimmed) return null
  if (!/^\d{1,5}$/.test(trimmed)) return undefined
  const port = Number(trimmed)
  if (!Number.isInteger(port) || port < 1 || port > 65535) return undefined
  return port
}

/** endpoint 可空；非空时必须是 http/https/ws/wss 合法 URL（允许 path/query）。 */
export function parseEndpoint(text: string): { ok: true; value: string } | { ok: false } {
  const value = text.trim()
  if (!value) return { ok: true, value: '' }
  let url: URL
  try {
    url = new URL(value)
  } catch {
    return { ok: false }
  }
  if (!['http:', 'https:', 'ws:', 'wss:'].includes(url.protocol)) return { ok: false }
  return { ok: true, value }
}

/** regInfo 文本解析：空白 → {}；必须是 JSON object（拒绝数组/标量/null）。 */
export function parseRegInfoText(
  text: string
): { ok: true; value: Record<string, unknown> } | { ok: false; error: string } {
  const trimmed = text.trim()
  if (!trimmed) return { ok: true, value: {} }
  let parsed: unknown
  try {
    parsed = JSON.parse(trimmed)
  } catch (caught) {
    return { ok: false, error: caught instanceof Error ? caught.message : String(caught) }
  }
  if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed)) {
    return { ok: false, error: 'regInfo must be a JSON object' }
  }
  return { ok: true, value: parsed as Record<string, unknown> }
}

/** 剥离 probeKey/vramGb 与 undefined 键，避免冗余/双写口径漂移。 */
export function sanitizeRegInfo(regInfo: Record<string, unknown>): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(regInfo)) {
    if ((REG_INFO_PROTECTED_KEYS as readonly string[]).includes(key)) continue
    if (value === undefined) continue
    out[key] = value
  }
  return out
}

/**
 * 照原型 readSvcForm()：只报第一条错误，非法值由调用方保留回显。
 * 模型不再必填；端口与 endpoint 均可空；regInfo 必须是合法 JSON object。
 */
export function validateServiceForm(
  form: ServiceFormState,
  rows: ServiceRow[],
  editingId: string
): string {
  if (parsePortText(form.portText) === undefined) return 'services.validation.badPort'
  if (!parseEndpoint(form.endpoint).ok) return 'services.validation.badEndpoint'
  if (!parseRegInfoText(form.regInfoText).ok) return 'services.validation.badRegInfo'
  const port = parsePortText(form.portText)
  if (port != null) {
    const sameMachine = rows.filter(
      (row) => row.machineId === form.machineId && row.serviceId !== editingId
    )
    if (sameMachine.some((row) => row.port === port)) return 'services.validation.dupPort'
  }
  return ''
}

/** 机器 workload 的宽松结构：兼容 WorkloadRow(listen) 与 Agent/relation 口径(listenAddr)。 */
export type WorkloadLike = Pick<Partial<WorkloadRow>, 'kind' | 'engine' | 'port' | 'publicAddr' | 'vramGb' | 'healthPath'> & {
  listenAddr?: string
  listen?: string
  model?: string
  note?: string
  params?: Record<string, unknown>
}

/**
 * 按 machineId（由调用方选定 machine）+ port 关联运行时 workload；
 * 端口缺失或未命中时退化为同 kind 匹配。关联不到返回 null，由 UI 显示 —，不伪造数据。
 */
export function findWorkload(
  machine: MachineRow | undefined | null,
  port: number | null | undefined,
  kind?: string
): WorkloadRow | WorkloadLike | null {
  const workloads: WorkloadLike[] = (machine?.workloads ?? []) as WorkloadLike[]
  if (port != null) {
    const byPort = workloads.find((wl) => wl.port != null && Number(wl.port) === Number(port))
    if (byPort) return byPort
  }
  if (kind) {
    const byKind = workloads.find((wl) => wl.kind === kind)
    if (byKind) return byKind
  }
  return null
}

export interface WorkloadSummary {
  address: string
  healthPath: string
  vramGb: number | null
  kind: string
  engine: string
  model: string
}

/** 从 workload 行提取服务页需要的只读摘要，兼容 publicAddr/listenAddr/listen。 */
export function workloadSummary(workload: WorkloadLike | WorkloadRow | null | undefined): WorkloadSummary | null {
  if (!workload) return null
  const wl = workload as WorkloadLike
  return {
    address: wl.publicAddr || wl.listenAddr || wl.listen || '',
    healthPath: wl.healthPath || '',
    vramGb: wl.vramGb ?? null,
    kind: wl.kind || '',
    engine: wl.engine || '',
    model: wl.model || ''
  }
}

export const SERVICE_SOURCES = ['manual', 'agent', 'seed'] as const

/** 来源标签样式：人工中性、Agent 蓝、种子绿；未知来源给 warn 原样展示。 */
export function sourceTagClass(source: string | null | undefined): string {
  if (source === 'manual') return ''
  if (source === 'agent') return 'accent'
  if (source === 'seed') return 'ok'
  return 'warn'
}

/** 删除按钮可见/可点的纯权限判断（权限码 console:service:write 由 auth 层判定后传入）。 */
export function deleteAllowed(canWrite: boolean, service: ServiceRow | null | undefined): boolean {
  return Boolean(canWrite && service?.serviceId)
}

/** 删除确认弹窗文案参数（纯函数，便于单测；i18n 模板由视图层组装）。 */
export function deleteConfirmParams(service: ServiceRow): { id: string; machineId: string } {
  return { id: service.serviceId, machineId: service.machineId || '—' }
}

/** 删除两步确认的纯状态：closed → asking(id) → closed；不触碰 window.confirm。 */
export interface DeleteConfirmState {
  open: boolean
  serviceId: string
}

export function closedDeleteConfirm(): DeleteConfirmState {
  return { open: false, serviceId: '' }
}

export function askingDeleteConfirm(serviceId: string): DeleteConfirmState {
  return { open: true, serviceId }
}

export function answeredDeleteConfirm(): DeleteConfirmState {
  return closedDeleteConfirm()
}

/** 服务类型单一事实源：下拉、引擎预设与表格文案均由此派生。 */
export interface ServiceKindDef {
  value: string
  engines: string[]
}

export const SERVICE_KINDS: ServiceKindDef[] = [
  { value: 'pipeline', engines: ['speech-to-speech-pipeline'] },
  { value: 'llm', engines: ['vllm', 'llama.cpp', 'gpustack'] },
  { value: 'embed', engines: ['tei'] },
  { value: 'jepa', engines: ['jepa-infer'] },
  { value: 'video', engines: ['diffusers'] },
  { value: 'speech', engines: ['speech-to-speech-pipeline'] },
  { value: 'decision', engines: ['vllm', 'gpustack'] },
  { value: 'vision', engines: ['vision-infer'] },
  { value: 'music', engines: ['musicgen'] },
  { value: 'digital_human', engines: ['wav2lip'] },
  { value: 'image_gen', engines: ['diffusers'] },
  { value: 'stt', engines: ['sensevoice'] },
  { value: 'tts', engines: ['qwen3-tts'] },
  { value: 'vad', engines: ['silero-vad'] },
  { value: 'ser', engines: ['sensevoice'] },
  { value: 'voiceprint', engines: ['speaker-encoder'] },
  { value: 'endpoint', engines: ['http-endpoint'] }
]

export const SERVICE_KIND_VALUES: string[] = SERVICE_KINDS.map((kind) => kind.value)

export function enginesForKind(kind: string): string[] {
  return SERVICE_KINDS.find((def) => def.value === kind)?.engines ?? []
}

/** 类别筛选口径：all 放行全部；分类组含自身与所属具体 kind（视角可重叠）。 */
export const KIND_GROUPS: Record<string, string[]> = {
  all: [],
  pipeline: ['pipeline'],
  llm: ['llm'],
  embed: ['embed'],
  jepa: ['jepa'],
  video: ['video'],
  speech: ['speech', 'stt', 'tts', 'vad', 'ser', 'voiceprint'],
  decision: ['decision', 'llm', 'endpoint'],
  vision: ['vision', 'vlm', 'omni', 'image'],
  music: ['music'],
  digital_human: ['digital_human'],
  image_gen: ['image_gen']
}

export function filterByKind(rows: ServiceRow[], kind: string): ServiceRow[] {
  return kind === 'all' ? rows : rows.filter((row) => (KIND_GROUPS[kind] ?? [kind]).includes(row.kind))
}

export function countByKind(rows: ServiceRow[], kind: string): number {
  return filterByKind(rows, kind).length
}

export function pageSlice<T>(rows: T[], page: number, pageSize: number): T[] {
  return rows.slice((page - 1) * pageSize, page * pageSize)
}

export function pageRange(page: number, pageSize: number, total: number): { from: number; to: number; totalPages: number } {
  return {
    from: total ? (page - 1) * pageSize + 1 : 0,
    to: total ? Math.min(page * pageSize, total) : 0,
    totalPages: Math.max(1, Math.ceil(total / pageSize))
  }
}

export type { ServiceDeploymentRow, ServiceCheck } from '@/api/services'

export interface ServicesKpi {
  services: number
  nodes: number
  linked: number
  deployed: number
  online: number
  verified: number
}

export function servicesKpi(
  rows: ServiceRow[],
  deployments: ServiceDeploymentRow[],
  checks: Record<string, ServiceCheck>,
  machines: MachineRow[]
): ServicesKpi {
  const registeredMachines = new Set(rows.map((row) => row.machineId))
  const onlineMachines = new Set(
    machines
      .filter((m) => registeredMachines.has(m.machineId) && agentStateOf(m) === 'online')
      .map((m) => m.machineId)
  )
  return {
    services: rows.length,
    nodes: new Set(rows.map((row) => row.machineId)).size,
    linked: deployments.length,
    deployed: new Set(deployments.map((d) => d.machineId)).size,
    online: onlineMachines.size,
    verified: Object.values(checks).filter((check) => check.ok).length
  }
}
