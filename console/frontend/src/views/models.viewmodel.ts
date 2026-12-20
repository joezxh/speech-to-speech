import type { BackendDetail, ModelCard, ModelMetaUpdatePayload, SyncResult } from '@/api/models'
import type { ServiceDeploymentRow, ServiceRow } from '@/api/services'

export interface ModelFilter {
  kind: string
  search: string
  providerId: string
}

export interface SchemaField {
  type: string
  def?: unknown
  choices?: string[]
  help?: string
}

export interface LoadRow {
  field: string
  value: string
}

export interface SchemaRow {
  field: string
  type: string
  def: string
  choices: string
  help: string
}

export interface DeploymentRow {
  machineId: string
  serviceId: string
  state: string
  params: Array<{ field: string; value: string }>
  collectedAt: string
}

export function kindsOf(row: ModelCard): string[] {
  const listed = Array.isArray(row.kinds) ? row.kinds.filter((kind): kind is string => Boolean(kind)) : []
  return row.kind && !listed.includes(row.kind) ? [row.kind, ...listed] : listed
}

export function filterModels(rows: ModelCard[], filter: ModelFilter): ModelCard[] {
  const term = filter.search.trim().toLowerCase()
  const kind = filter.kind === 'all' ? '' : filter.kind
  const providerId = filter.providerId === 'all' ? '' : filter.providerId
  return rows.filter(
    (row) =>
      (!kind || kindsOf(row).includes(kind)) &&
      (!providerId || (row.providerId ?? 'self') === providerId) &&
      (!term || `${row.name} ${row.modelId} ${row.providerName ?? row.providerId ?? ''} ${row.modelNames ?? ''}`.toLowerCase().includes(term))
  )
}

export function modelOptions(rows: ModelCard[]): Array<{ value: string; label: string }> {
  return rows.map((row) => ({ value: row.modelId, label: `${row.name} · ${row.version}` }))
}

export function syncSummary(result: SyncResult | null): string {
  if (!result) return ''
  const { added, removed, changed, drift } = result.summary
  return [
    `+${added.length}`,
    `-${removed.length}`,
    `~${changed.length}`,
    `drift ${drift.length}`,
    `degraded ${result.degraded.length}`,
    result.ok ? '' : 'partial'
  ]
    .filter(Boolean)
    .join(' · ')
}

export type SyncViewStatus = 'ok' | 'partial' | 'failed' | 'empty'

export function syncViewStatus(result: SyncResult | null, error = ''): SyncViewStatus {
  if (error) return 'failed'
  if (!result) return 'empty'
  if (result.status === 'ok' || result.status === 'partial' || result.status === 'failed') return result.status
  return result.ok ? 'ok' : 'partial'
}

export function formatSyncTime(value: string | null | undefined): string {
  if (!value) return '—'
  const normalized = value.replace('T', ' ')
  const utc = normalized.match(/^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})(?:\.\d+)?(?:Z|\+00:00)?$/)
  if (utc) return `${utc[1]} UTC`
  return normalized.replace(/\.\d+Z$/, ' UTC').replace(/Z$/, ' UTC')
}

export function syncDetailRows(result: SyncResult | null): Array<{
  key: string
  action: string
  modelId: string
  name: string
  version: string
  source: string
  syncedAt: string
}> {
  if (!result) return []
  return result.details.map((detail, index) => ({
    key: `${detail.action}:${detail.modelId}:${index}`,
    action: detail.action,
    modelId: detail.modelId,
    name: detail.name || detail.modelId,
    version: detail.version || '—',
    source: detail.source || '—',
    syncedAt: formatSyncTime(detail.syncedAt)
  }))
}

export function syncTotals(result: SyncResult | null): {
  total: number
  changed: number
  added: number
  updated: number
  removed: number
  drift: number
  ok: number
  degraded: number
} {
  if (!result) return { total: 0, changed: 0, added: 0, updated: 0, removed: 0, drift: 0, ok: 0, degraded: 0 }
  return {
    total: result.total ?? 0,
    changed: result.changedTotal ?? result.details?.length ?? 0,
    added: result.summary?.added?.length ?? 0,
    updated: result.summary?.changed?.length ?? 0,
    removed: result.summary?.removed?.length ?? 0,
    drift: result.summary?.drift?.length ?? 0,
    ok: result.machines?.filter((machine) => machine.state === 'ok').length ?? 0,
    degraded: result.degraded?.length ?? 0
  }
}

export function kindCounts(rows: ModelCard[]): Record<string, number> {
  const result: Record<string, number> = { all: rows.length }
  for (const kind of KIND_OPTIONS) result[kind] = 0
  for (const row of rows) {
    for (const kind of new Set(kindsOf(row))) {
      if (kind in result) result[kind] += 1
    }
  }
  return result
}

export function managedOf(row: ModelCard): boolean {
  return row.managedStatus !== 'disabled'
}

export function kindTagClass(kind: string): string {
  if (['stt', 'vision', 'image'].includes(kind)) return 'accent'
  if (['llm', 'tts', 'video', 'embedding'].includes(kind)) return 'ok'
  return 'warn'
}

export function statusTagClass(status: string): string {
  return status === 'available' ? 'ok' : status === 'planned' ? 'warn' : 'bad'
}

export function managedTagClass(managed: boolean): string {
  return managed ? 'ok' : 'bad'
}

export function deploymentTagClass(deployment: string): string {
  return deployment === 'cloud' ? 'accent' : ''
}

export function agentStateOf(state: string): string {
  if (['ok', 'running', 'ready', 'online'].includes(state)) return 'online'
  if (['degraded', 'draining'].includes(state)) return state
  if (!state) return 'unregistered'
  return 'offline'
}

export function agentTagClass(state: string): string {
  return state === 'online' ? 'ok' : state === 'degraded' || state === 'draining' ? 'warn' : 'bad'
}

export function formatVram(vramGb: number | null | undefined): string {
  return vramGb ? `${vramGb} GB` : '—'
}

export function stringify(value: unknown): string {
  return value === undefined || value === null ? '—' : JSON.stringify(value)
}

export function defaultLoadRows(row: ModelCard): LoadRow[] {
  return Object.entries(row.defaultLoadParams ?? {}).map(([field, value]) => ({
    field,
    value: stringify(value)
  }))
}

export function capabilitiesOf(backend: BackendDetail | null): string[] {
  const raw = backend?.capabilities
  if (Array.isArray(raw)) return raw.filter((item): item is string => typeof item === 'string')
  if (raw && typeof raw === 'object') {
    return Object.entries(raw as Record<string, unknown>)
      .filter(([, enabled]) => Boolean(enabled))
      .map(([name]) => name)
  }
  return []
}

export function schemaRows(backend: BackendDetail | null): SchemaRow[] {
  const schema = (backend?.paramSchema ?? {}) as Record<string, SchemaField>
  return Object.entries(schema).map(([field, spec]) => ({
    field,
    type: spec?.type ?? '—',
    def: stringify(spec?.def),
    choices: spec?.choices?.join(' | ') || '—',
    help: spec?.help ?? ''
  }))
}

/** 部署参数转 {field,value} 行；服务主键与冗余外键不进入展示参数。 */
function deploymentParamRows(params: Record<string, unknown> | undefined): Array<{ field: string; value: string }> {
  return Object.entries(params ?? {})
    .filter(([key]) => !['modelCardId', 'serviceId', 'machineId'].includes(key))
    .map(([field, value]) => ({ field, value: stringify(value) }))
}

/**
 * 模型 → 部署列表。
 * 优先使用 GET /services/deployments 的 ServiceDeploymentRow（权威部署关联，
 * modelId 可空、带 modelName/collectedAt/startup params）；当调用方只有 ServiceRow[]
 * （例如旧调用或部署接口缺省）时，回退使用后端从 deployment 派生的 service.modelCardId。
 */
export function buildDeployments(
  services: ServiceRow[],
  modelId: string,
  collectedAt = '',
  deployments: ServiceDeploymentRow[] = []
): DeploymentRow[] {
  if (deployments.length > 0) {
    const serviceById = new Map(services.map((service) => [service.serviceId, service]))
    return deployments
      .filter((deployment) => deployment.modelId === modelId)
      .map((deployment) => {
        const service = serviceById.get(deployment.serviceId)
        return {
          machineId: deployment.machineId,
          serviceId: deployment.serviceId,
          state: service?.state ?? deployment.agentState ?? '',
          collectedAt: deployment.collectedAt ?? collectedAt,
          params: Object.keys(deployment.params ?? {}).length
            ? deploymentParamRows(deployment.params)
            : deploymentParamRows(service?.regInfo)
        }
      })
  }
  return services
    .filter((service) => service.modelCardId === modelId)
    .map((service) => ({
      machineId: service.machineId,
      serviceId: service.serviceId,
      state: service.state,
      collectedAt,
      params: deploymentParamRows(service.regInfo)
    }))
}

export function lastSyncOf(rows: ModelCard[]): string {
  const stamps = rows.map((row) => row.syncedAt).filter((stamp): stamp is string => Boolean(stamp))
  return stamps.sort().at(-1) ?? ''
}

export interface ModelEditDraft {
  name: string
  kind: string
  kinds: string[]
  version: string
  provider: string
  repoId: string
  backendName: string
  weightFormat: string
  minVramGb: string
  license: string
  status: string
  notes: string
  modelNames: string
  modelFileNames: string
  deployment: string
  /** kind=tts 时生效：默认音色（逗号/换行分隔），保存后写入音色表。 */
  defaultVoices: string
  defaultVoiceLanguage: string
}

export const KIND_OPTIONS = [
  'stt', 'llm', 'tts', 'vad', 'vision', 'omni', 'image', 'video', 'embedding', 'decision', 'other'
]
export const KIND_FILTERS = ['all', ...KIND_OPTIONS]
export const WEIGHT_FORMAT_OPTIONS = ['safetensors', 'gguf', 'onnx', 'pytorch', 'remote']
export const LICENSE_OPTIONS = ['Apache-2.0', 'MIT', 'BSD-3-Clause', 'GPL-3.0', 'commercial API', 'proprietary']
export const STATUS_OPTIONS = ['available', 'planned', 'deprecated']
export const DEPLOYMENT_OPTIONS = ['local', 'cloud']

function asText(value: unknown): string {
  return value === null || value === undefined ? '' : String(value)
}

export function editDraftOf(row: ModelCard): ModelEditDraft {
  return {
    name: asText(row.name),
    kind: asText(row.kind),
    kinds: kindsOf(row),
    version: asText(row.version),
    provider: asText(row.provider),
    repoId: asText(row.repoId),
    backendName: asText(row.backendName),
    weightFormat: asText(row.weightFormat),
    minVramGb: asText(row.minVramGb),
    license: asText(row.license),
    status: asText(row.status),
    notes: asText(row.notes),
    modelNames: asText(row.modelNames),
    modelFileNames: asText(row.modelFileNames),
    deployment: asText(row.deployment),
    // 模型卡不返回默认音色，留空；用户在保存时填写或保持不填。
    defaultVoices: '',
    defaultVoiceLanguage: 'auto'
  }
}

export function backendOptionsOf(rows: ModelCard[]): string[] {
  return [...new Set(rows.map((row) => row.backendName).filter(Boolean))].sort()
}

export function validateEditDraft(draft: ModelEditDraft): Partial<Record<keyof ModelEditDraft, string>> {
  const errors: Partial<Record<keyof ModelEditDraft, string>> = {}
  if (!asText(draft.name).trim()) errors.name = 'models.err.required'
  if (!asText(draft.kind).trim()) errors.kind = 'models.err.required'
  const vramRaw = asText(draft.minVramGb).trim()
  if (vramRaw) {
    const vram = Number(vramRaw)
    if (!Number.isFinite(vram) || vram < 0) errors.minVramGb = 'models.err.vram'
  }
  return errors
}

export function metadataPayloadOf(draft: ModelEditDraft): ModelMetaUpdatePayload {
  const kinds = [...new Set([asText(draft.kind).trim(), ...(draft.kinds ?? [])].filter(Boolean))]
  const payload: ModelMetaUpdatePayload = {
    name: asText(draft.name).trim(),
    kind: asText(draft.kind).trim(),
    kinds,
    version: asText(draft.version).trim(),
    provider: asText(draft.provider).trim(),
    repoId: asText(draft.repoId).trim(),
    weightFormat: asText(draft.weightFormat).trim(),
    minVramGb: asText(draft.minVramGb).trim() ? Number(asText(draft.minVramGb).trim()) : null,
    license: asText(draft.license).trim(),
    notes: asText(draft.notes),
    modelNames: asText(draft.modelNames).trim(),
    modelFileNames: asText(draft.modelFileNames).trim(),
    deployment: asText(draft.deployment).trim()
  }
  // 只有语音模型才携带默认音色，避免非 tts 卡片误触发音色写入。
  if (kinds.includes('tts')) {
    payload.defaultVoices = splitVoiceNames(asText(draft.defaultVoices))
    payload.defaultVoiceLanguage = asText(draft.defaultVoiceLanguage).trim() || 'auto'
  }
  return payload
}

/** 默认音色输入：逗号（中英文）、分号、换行均可分隔，去空去重。 */
export function splitVoiceNames(raw: string): string[] {
  return [...new Set(raw.split(/[,，;；\n\r]+/).map((item) => item.trim()).filter(Boolean))]
}

export interface CollectMachine {
  machineId: string
  clusterId: string
  state: string
  addr?: string
}

export interface CollectOption {
  machineId: string
  label: string
  online: boolean
  state: string
}

export function collectOptionsOf(machines: CollectMachine[], clusterId: string): CollectOption[] {
  return machines
    .filter((machine) => machine.clusterId === clusterId)
    .map((machine) => ({
      machineId: machine.machineId,
      label: machine.addr ? `${machine.machineId} · ${machine.addr}` : machine.machineId,
      state: machine.state,
      online: ['online', 'ok', 'running'].includes(machine.state)
    }))
}

export function collectSummaryOf(result: SyncResult, selected: string[]): {
  ok: number
  degraded: string[]
  added: number
  changed: number
} {
  const degraded = result.degraded.filter((id) => selected.includes(id))
  return {
    ok: Math.max(0, selected.length - degraded.length),
    degraded,
    added: result.summary.added.length,
    changed: result.summary.changed.length
  }
}