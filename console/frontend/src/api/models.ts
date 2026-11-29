import { api } from './client'

export interface ModelCard {
  modelId: string
  name: string
  kind: string
  version: string
  provider: string
  backendName: string
  weightFormat: string
  defaultLoadParams: Record<string, unknown>
  minVramGb: number | null
  license: string
  status: string
  notes: string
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

export interface SyncResult {
  ok: boolean
  degraded: string[]
  summary: {
    added: string[]
    removed: string[]
    changed: string[]
    drift: Array<{ model_id: string; versions: string[] }>
    ok_machines: string[]
  }
}

export function listModels(params: { kind?: string; search?: string } = {}): Promise<ModelList> {
  return api.get<ModelList>('/models', { params })
}

export function getBackend(key: string): Promise<BackendDetail> {
  return api.get<BackendDetail>(`/models/backends/${encodeURIComponent(key)}`)
}

export function updateModel(
  modelId: string,
  body: { managedStatus?: string; managedNotes?: string }
): Promise<ModelCard> {
  return api.put<ModelCard>(`/models/${encodeURIComponent(modelId)}`, body)
}

export function syncModels(): Promise<SyncResult> {
  return api.post<SyncResult>('/models/sync')
}
