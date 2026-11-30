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

export function filterByKind(rows: ServiceRow[], kind: string): ServiceRow[] {
  return kind === 'all' ? rows : rows.filter((row) => row.kind === kind)
}

export interface ServiceDeploymentRow {
  machineId: string
  modelId: string
  serviceId: string
  params: Record<string, unknown>
  collectedAt: string | null
  agentState: string
  verifiedAt: string | null
}

export interface ServiceCheck {
  ok: boolean
  at: string
  status: string
  error: string
}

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
  const onlineMachines = new Set(
    machines.filter((m) => agentStateOf(m) === 'online').map((m) => m.machineId)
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
