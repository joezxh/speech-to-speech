import type { ServiceRow } from '@/api/services'
import type { MachineRow } from './machines.viewmodel'

export interface DetailRow {
  label: string
  value: string
}

export function serviceDetail(row: ServiceRow | null): DetailRow[] {
  if (!row) return []
  return [
    { label: 'serviceId', value: row.serviceId },
    { label: 'machineId', value: row.machineId || '—' },
    { label: 'kind', value: row.kind },
    { label: 'engine', value: row.engine || '—' },
    { label: 'port', value: row.port == null ? '—' : String(row.port) },
    { label: 'state', value: row.state },
    { label: 'modelCardId', value: row.modelCardId || '—' }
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
  model: string
  portText: string
  vram: number
  enabled: boolean
}

/** 照原型 readSvcForm()：只报第一条错误，非法值由调用方保留回显。 */
export function validateServiceForm(
  form: ServiceFormState,
  rows: ServiceRow[],
  editingId: string
): string {
  if (!/^\d{2,5}$/.test(form.portText)) return 'services.validation.badPort'
  if (!form.model.trim()) return 'services.validation.badModel'
  const port = Number(form.portText)
  const sameMachine = rows.filter(
    (row) => row.machineId === form.machineId && row.serviceId !== editingId
  )
  if (sameMachine.some((row) => row.port === port)) return 'services.validation.dupPort'
  return ''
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
import type { ServiceDeploymentRow, ServiceCheck } from '@/api/services'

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
