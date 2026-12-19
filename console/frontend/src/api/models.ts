import { api, client } from './client'

export interface VoiceCapabilities {
  supported: boolean
  modes: string[]
  defaultMode: string | null
  defaultVoiceId: string | null
  voiceIds: string[]
  allowUserVoice: boolean
  previewRequired?: boolean
}

export interface EmotionCapabilities {
  supported: boolean
  modes: string[]
  defaultMode: string | null
  emotions: string[]
  defaultEmotion: string | null
  intensity: { min: number; max: number; step: number; default: number } | null
  paramKey?: string | null
  intensityParamKey?: string | null
  referenceAudioSupported?: boolean
}

export interface LanguageCapabilities {
  supported: boolean
  defaultLanguage: string | null
  languages: string[]
  autoDetect: boolean
  codeStandard?: string
}

export interface DialectCapabilities {
  supported: boolean
  defaultDialect: string | null
  dialects: Array<{ code: string; label: string; language: string }>
}

export interface SpeedCapabilities {
  supported: boolean
  default: number | null
  min: number | null
  max: number | null
  step: number | null
  unit?: string
  paramKey?: string | null
  affectsPitch?: boolean
}

export interface ModelCapabilities {
  metadataSchemaVersion?: number
  voice: VoiceCapabilities
  emotion: EmotionCapabilities
  language: LanguageCapabilities
  dialect: DialectCapabilities
  speed: SpeedCapabilities
}

export interface ModelCard {
  modelId: string
  name: string
  kind: string
  kinds: string[]
  version: string
  provider: string
  providerId: string | null
  providerName: string | null
  providerType: string | null
  /** provider 接入配置明文（console:model:query 口径；仅用于按模型联动接入参数，不得落仓） */
  providerBaseurl?: string | null
  providerApikey?: string | null
  repoId: string
  backendName: string
  weightFormat: string
  defaultLoadParams: Record<string, unknown>
  minVramGb: number | null
  license: string
  status: string
  notes: string
  modelNames: string
  modelFileNames: string
  deployment: string
  managedStatus: string
  managedNotes: string
  serviceTags: string[]
  source: string
  metadataSchemaVersion?: number
  voiceCapabilities?: VoiceCapabilities
  emotionCapabilities?: EmotionCapabilities
  languageCapabilities?: LanguageCapabilities
  dialectCapabilities?: DialectCapabilities
  speedCapabilities?: SpeedCapabilities
  capabilitySource?: string
  capabilityUpdatedAt?: string | null
  syncedAt: string | null
}

export interface BackendDetail {
  backendKey: string
  kind: string
  vramMb: number | null
  capabilities: string[]
  paramSchema: Record<string, unknown>
}

export interface BackendRow {
  backendKey: string
  name: string
  kind: string
  configPrefix: string
  vramMb: number | null
  capabilities: Record<string, unknown>
  requiredExtra: string | null
  paramSchema: Record<string, unknown>
  displayName: string
  description: string
  notes: string
  status: string
  docUrl: string | null
  source: string
  syncedAt: string | null
}

export interface BackendCreatePayload {
  backendName: string
  kind: 'stt' | 'llm' | 'tts' | 'vad'
  displayName?: string
  description?: string
  configPrefix?: string
  vramMb?: number | null
  capabilities?: Record<string, unknown>
  requiredExtra?: string | null
  paramSchema?: Record<string, unknown>
  status?: string
  docUrl?: string | null
  notes?: string
}

export type BackendUpdatePayload = Omit<Partial<BackendCreatePayload>, 'backendName'>

export interface BackendList {
  items: BackendRow[]
  total: number
}

export interface ModelConfigParam {
  key: string
  stage: string
  backend: string | null
  name: string
  type: string
  default: unknown
  choices: string[]
  required: boolean
  effect: string
  exposure: string
  scope: string
  impact: string
  changeCost: string
  risk: string
  what: string
  sourceRef: string
  capabilityKey?: string | null
  valueSource?: string
  dependsOn?: unknown[]
  mutexGroup?: string | null
  defaultPolicy?: string
  unit?: string | null
  step?: number | null
  uiGroup?: string | null
  capabilityOrder?: number
}

export interface ModelConfigResult {
  modelId: string
  stage: string
  backend: string
  backendName: string
  providerId: string | null
  capabilities?: ModelCapabilities
  params: ModelConfigParam[]
  defaults: Record<string, string>
}

export interface ModelList {
  items: ModelCard[]
  total: number
  providerId?: string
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
  backends: number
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
  providerId?: string
  repoId?: string
  weightFormat?: string
  minVramGb?: number | null
  license?: string
  notes?: string
  modelNames?: string
  modelFileNames?: string
  deployment?: string
  managedStatus?: string
  managedNotes?: string
  defaultVoices?: string[]
  defaultVoiceLanguage?: string
  metadataSchemaVersion?: number
  voiceCapabilities?: VoiceCapabilities
  emotionCapabilities?: EmotionCapabilities
  languageCapabilities?: LanguageCapabilities
  dialectCapabilities?: DialectCapabilities
  speedCapabilities?: SpeedCapabilities
}

export interface ModelCreatePayload {
  modelId: string
  name?: string | null
  kind?: string | null
  kinds?: string[] | null
  version?: string | null
  providerId?: string | null
  repoId?: string | null
  backendName?: string | null
  weightFormat?: string | null
  minVramGb?: number | null
  license?: string | null
  notes?: string | null
  modelNames?: string | null
  modelFileNames?: string | null
  deployment?: string | null
  metadataSchemaVersion?: number
  voiceCapabilities?: VoiceCapabilities
  emotionCapabilities?: EmotionCapabilities
  languageCapabilities?: LanguageCapabilities
  dialectCapabilities?: DialectCapabilities
  speedCapabilities?: SpeedCapabilities
}

export interface SyncModelsPayload {
  machineIds?: string[]
  timeoutSec?: number
}

export type ProviderType = 'self' | 'openai' | 'bailian' | 'azure' | 'anthropic' | 'custom'

export interface Provider {
  id: number
  providerId: string
  name: string
  type: ProviderType
  apikey: string | null
  baseurl: string | null
  timeoutSec: number | null
  retryPolicy: Record<string, unknown>
  extraConfig: Record<string, unknown>
  notes: string
  source: string
  createdAt: string | null
  updatedAt: string | null
}

export interface ProviderList {
  items: Provider[]
  total: number
}

export interface ProviderCreatePayload {
  providerId: string
  name?: string
  type?: ProviderType
  apikey?: string | null
  baseurl?: string | null
  timeoutSec?: number | null
  retryPolicy?: Record<string, unknown>
  extraConfig?: Record<string, unknown>
  notes?: string
}

export interface ProviderUpdatePayload {
  name?: string
  type?: ProviderType
  apikey?: string | null
  baseurl?: string | null
  timeoutSec?: number | null
  retryPolicy?: Record<string, unknown>
  extraConfig?: Record<string, unknown>
  notes?: string
}

export function listModels(
  params: {
    kind?: string; search?: string; provider_id?: string
    language?: string; dialect?: string; emotion?: string
    voice_mode?: string; supports_speed?: boolean
  } = {}
): Promise<ModelList> {
  const q: Record<string, unknown> = {}
  if (params.kind) q.kind = params.kind
  if (params.search) q.search = params.search
  if (params.provider_id) q.provider_id = params.provider_id
  if (params.language) q.language = params.language
  if (params.dialect) q.dialect = params.dialect
  if (params.emotion) q.emotion = params.emotion
  if (params.voice_mode) q.voice_mode = params.voice_mode
  if (params.supports_speed !== undefined) q.supports_speed = params.supports_speed
  return api.get<ModelList>('/models', { params: q })
}

export function getBackend(key: string): Promise<BackendDetail> {
  return api.get<BackendDetail>(`/models/backends/${encodeURIComponent(key)}`)
}

export function getModelConfigParams(modelId: string, stage: string): Promise<ModelConfigResult> {
  return api.get<ModelConfigResult>(`/models/${encodeURIComponent(modelId)}/config-params`, {
    params: { stage },
  })
}

export function listBackends(kind?: string): Promise<BackendList> {
  return api.get<BackendList>('/backends', { params: kind ? { kind } : {} })
}

export function createBackend(body: BackendCreatePayload): Promise<BackendRow> {
  return api.post<BackendRow>('/backends', body)
}

export function updateBackend(key: string, body: BackendUpdatePayload): Promise<BackendRow> {
  return api.put<BackendRow>(`/backends/${encodeURIComponent(key)}`, body)
}

export function deleteBackend(key: string): Promise<{ deleted: boolean; backendKey: string }> {
  return api.delete<{ deleted: boolean; backendKey: string }>(`/backends/${encodeURIComponent(key)}`)
}

export function updateModel(modelId: string, body: ModelMetaUpdatePayload): Promise<ModelCard> {
  return api.put<ModelCard>(`/models/${encodeURIComponent(modelId)}`, body)
}

export function createModel(body: ModelCreatePayload): Promise<ModelCard> {
  return api.post<ModelCard>('/models', body)
}

export interface ModelPreviewRequest {
  text?: string
  stage?: string
  language?: string | null
  dialect?: string | null
  voiceMode?: string | null
  voiceId?: string | null
  emotionMode?: string | null
  emotion?: string | null
  emotionIntensity?: number | null
  speed?: number | null
}

export async function previewModel(modelId: string, body: ModelPreviewRequest): Promise<Blob> {
  const response = await client.post(`/models/${encodeURIComponent(modelId)}/preview`, body, {
    responseType: 'blob',
  })
  return response.data as Blob
}

export function syncModels(payload: SyncModelsPayload = {}): Promise<SyncResult> {
  return api.post<SyncResult>('/models/sync', payload)
}

export function listProviders(): Promise<ProviderList> {
  return api.get<ProviderList>('/providers')
}

export function getProvider(providerId: string): Promise<Provider> {
  return api.get<Provider>(`/providers/${encodeURIComponent(providerId)}`)
}

export function createProvider(body: ProviderCreatePayload): Promise<Provider> {
  return api.post<Provider>('/providers', body)
}

export function updateProvider(providerId: string, body: ProviderUpdatePayload): Promise<Provider> {
  return api.put<Provider>(`/providers/${encodeURIComponent(providerId)}`, body)
}

export function deleteProvider(providerId: string): Promise<{ deleted: boolean; providerId: string }> {
  return api.delete<{ deleted: boolean; providerId: string }>(`/providers/${encodeURIComponent(providerId)}`)
}