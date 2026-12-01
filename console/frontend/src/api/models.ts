import { api } from './client'

export interface ModelCard {
  modelId: string
  name: string
  kind: string
  kinds: string[]
  version: string
  provider: string
  repoId: string
  backendName: string
  weightFormat: string
  defaultLoadParams: Record<string, unknown>
  minVramGb: number | null
  license: string
  status: string
  notes: string
  modelNames: string
  deployment: string
  managedStatus: string
  managedNotes: string
  serviceTags: string[]
  source: string
  syncedAt: string | null
}

export interface BackendDetail {
  backendKey: string
  kind: string
  vramMb: number | null
  capabilities: string[]
  paramSchema: Record<string, unknown>
}

export interface ModelList {
  items: ModelCard[]
  total: number
}

export interface SyncDetail {
  action: 'added' | 'changed' | 'removed' | 'drift'
  modelId: string
  name: string
  version: string
  kind: string
  kinds: string[]
  source: string
  syncedAt: string | null
  versions?: string[]
}

export interface SyncMachine {
  machineId: string
  state: 'ok' | 'degraded'
  cards: number
  reportedAt: string
  error: string
}

export interface SyncResult {
  ok: boolean
  status: 'ok' | 'partial' | 'failed'
  scope: 'all' | 'agents'
  startedAt: string
  finishedAt: string
  total: number
  changedTotal: number
  details: SyncDetail[]
  machines: SyncMachine[]
  degraded: string[]
  summary: {
    added: string[]
    removed: string[]
    changed: string[]
    drift: Array<{ model_id: string; versions: string[] }>
    ok_machines: string[]
  }
}

export interface ModelMetaUpdatePayload {
  name?: string
  kind?: string
  kinds?: string[]
  version?: string
  provider?: string
  repoId?: string
  weightFormat?: string
  minVramGb?: number | null
  license?: string
  notes?: string
  modelNames?: string
  deployment?: string
  managedStatus?: string
  managedNotes?: string
}

export interface SyncModelsPayload {
  machineIds?: string[]
  timeoutSec?: number
}

export function listModels(params: { kind?: string; search?: string } = {}): Promise<ModelList> {
  return api.get<ModelList>('/models', { params })
}

export function getBackend(key: string): Promise<BackendDetail> {
  return api.get<BackendDetail>(`/models/backends/${encodeURIComponent(key)}`)
}

export function updateModel(modelId: string, body: ModelMetaUpdatePayload): Promise<ModelCard> {
  return api.put<ModelCard>(`/models/${encodeURIComponent(modelId)}`, body)
}

export function syncModels(payload: SyncModelsPayload = {}): Promise<SyncResult> {
  return api.post<SyncResult>('/models/sync', payload)
}
