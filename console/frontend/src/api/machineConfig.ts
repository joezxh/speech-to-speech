import { api } from './client'

export interface MachineParamRow {
  key: string
  stage?: string
  backend?: string | null
  expected: string | null
  actual: string | null
  drift: boolean
  source: string
  effect: string
  exposure: string
  risk: string
  anchor: string
  // 目录元数据（config_view 补齐，供部署页参数表与模板面板/智能设置共用）。
  default?: unknown
  what?: string
  type?: string
  choices?: string[]
  scope?: string
  impact?: string
  changeCost?: string
  sourceRef?: string
  draft?: string | null
}

export interface PullPipelineResult {
  ok: boolean
  degraded: boolean
  reason?: string
  command_id?: string
  result?: {
    connectivity?: Record<string, unknown>
    pipeline?: {
      models: Record<string, string>
      params: Record<string, unknown>
      vram_gb: number | null
      ok: boolean
    }
    deployment?: {
      runtime: Record<string, unknown>
      declared: Record<string, unknown>
      ok: boolean
    }
    resources?: Record<string, unknown>
    errors?: Record<string, string>
  } | null
  snapshot?: {
    pipeline_version?: string
    digest?: string
    generated_at?: string | null
    state?: string
  } | null
}

export interface AgentSyncPipeline {
  id: string
  engine: string | null
  model: string | null
  port: number | null
  state: string | null
  vramGb: number | null
  params: string[]
}

export interface AgentSyncModel {
  modelId: string
  inRegistry: boolean
  kind: string
  name: string
  services: string[]
}

export interface AgentSyncService {
  serviceId: string
  inRegistry: boolean
  kind?: string
  engine?: string
  modelId?: string
  state?: string | null
  port?: number | null
}

export interface AgentSyncAssociations {
  machineId: string
  pipelines: AgentSyncPipeline[]
  models: AgentSyncModel[]
  services: AgentSyncService[]
  params: Array<{ key: string; inCatalog: boolean; scope: string; hasActual?: boolean }>
  snapshot: {
    pipelineVersion: string | null
    digest: string
    state: string | null
    generatedAt: string | null
  } | null
}

export interface AgentSyncRun {
  id: number
  machineId: string
  status: 'ok' | 'partial' | 'failed'
  actor: string
  summary: {
    pipelines: number
    models: number
    services: number
    params: number
    catalogTotal?: number
    uncoveredCatalog?: number
    driftCount?: number
    persistWritten?: number
    persistStaleDeleted?: number
    missing: { unregisteredModels: number; unregisteredServices: number; unmappedParams: number; uncoveredCatalog?: number }
    modelSync: { added: string[]; changed: string[]; drift: number }
  }
  associations: AgentSyncAssociations
  missing: {
    unregisteredModels: string[]
    unregisteredServices: string[]
    unmappedParams: string[]
    uncoveredCatalog?: string[]
  }
  degraded: {
    pipelineInspect: string | null
    modelSync: string | null
    machineDiagnose: string | null
  }
  errors: string[]
  startedAt: string | null
  finishedAt: string | null
  createdAt: string | null
}

export type AgentSyncStage = 'pipeline_inspect' | 'model_sync' | 'machine_diagnose' | 'persist'

export interface OpsMachineCommandIssue {
  kind: string
  serviceId?: string
  payload?: Record<string, unknown>
}

/** P0-b：渲染预检/partial 拉取中被拒绝的草稿键（与后端 refused 元素同形）。 */
export interface DraftRefusedKey {
  key: string
  reason: string
  backend?: string
}

export interface DraftRenderCheck {
  valid: boolean
  profile: string
  refused: DraftRefusedKey[]
  applied_keys: string[]
  draft_key_count: number
}

export interface DraftState {
  version: number
  values: Record<string, string>
  /** remove-keys 端点回显实际删除的键。 */
  removed?: string[]
}

export interface OpsMachineCommandResult {
  command_id: string
  machine_id: string
  kind: string
  status: 'pending' | 'dispatched' | 'succeeded' | 'failed' | 'expired'
  actor: string | null
  payload: Record<string, unknown>
  result: Record<string, unknown> | null
  error: string | null
  created_at: string
  dispatched_at: string | null
  result_at: string | null
  expires_at: string | null
}

export interface AgentSyncProgressItem {
  stage: AgentSyncStage
  ok: boolean
  at: string
  data: Record<string, unknown>
}

export interface AgentSyncProgress {
  machineId: string
  status: 'running' | 'done' | 'failed'
  stage: string | null
  percent: number
  startedAt: string | null
  updatedAt: string | null
  stages: Record<string, 'pending' | 'running' | 'done' | 'failed'>
  items: AgentSyncProgressItem[]
  error: { stage: string; message: string } | null
  runId: number | null
}

export const machineConfigApi = {
  view: (machineId: string) => api.get<{ rows: MachineParamRow[] }>(`/machines/${machineId}/config`),
  drift: (machineId: string) => api.get<{ drift_count: number; rows: MachineParamRow[] }>(`/machines/${machineId}/drift`),
  draft: (machineId: string) => api.get<DraftState>(`/machines/${machineId}/draft`),
  putDraft: (machineId: string, patch: Record<string, string>, baseVersion: number) =>
    api.put<DraftState>(`/machines/${machineId}/draft`, { patch, base_version: baseVersion }),
  clearDraft: (machineId: string) => api.delete(`/machines/${machineId}/draft`),
  /** P0-b：草稿渲染预检（不落库、不递增版本），返回 refused 键清单。 */
  renderCheckDraft: (machineId: string) =>
    api.get<DraftRenderCheck>(`/machines/${machineId}/draft/render-check`),
  /** P0-b：批量删除草稿中的不兼容键；baseVersion 为草稿乐观锁版本。 */
  removeDraftKeys: (machineId: string, keys: string[], baseVersion: number) =>
    api.post<DraftState>(`/machines/${machineId}/draft/remove-keys`, {
      keys,
      base_version: baseVersion,
    }),
  deploy: (machineId: string, mode: 'push' | 'rollback', confirmWord = '', rows?: string[]) =>
    api.post(`/machines/${machineId}/deploy`, { mode, rows, confirm_word: confirmWord }),
  pullPipeline: (machineId: string, instanceId: string) =>
    api.post<PullPipelineResult>(`/machines/${machineId}/pipelines/${instanceId}/pull`),
  // 采集为长请求（三段拉取各最长 timeoutSec），需覆盖默认 30s 的 axios 超时。
  agentSync: (machineId: string, timeoutSec = 45) =>
    api.post<AgentSyncRun>(`/machines/${machineId}/agent-sync?timeoutSec=${timeoutSec}`, undefined, {
      timeout: 180_000
    }),
  agentSyncLatest: (machineId: string) =>
    api.get<AgentSyncRun | null>(`/machines/${machineId}/agent-sync/latest`),
  agentSyncProgress: (machineId: string) =>
    api.get<AgentSyncProgress | null>(`/machines/${machineId}/agent-sync/progress`),
  // ===== agent 命令下发 =====
  issueCommand: (machineId: string, command: OpsMachineCommandIssue) =>
    api.post<OpsMachineCommandResult>(`/machines/${machineId}/commands`, command),
  listCommands: (machineId: string, limit = 20) =>
    api.get<OpsMachineCommandResult[]>(`/machines/${machineId}/commands`, { params: { limit } }),
  /** 热更新参数 → sessions_update 命令（对话态热更，不重启） */
  sessionsUpdate: (machineId: string, params?: Record<string, unknown>) =>
    api.post<OpsMachineCommandResult>(`/machines/${machineId}/commands`, {
      kind: 'sessions_update',
      payload: params ? { patches: params } : undefined,
    }),
  /** 运维参数生效 → reboot 命令（重启 agent 进程） */
  rebootAgent: (machineId: string) =>
    api.post<OpsMachineCommandResult>(`/machines/${machineId}/commands`, {
      kind: 'reboot',
    }),
  /** 模型参数生效 → model_reload 命令（重建模型） */
  modelReload: (machineId: string, modules?: string[]) =>
    api.post<OpsMachineCommandResult>(`/machines/${machineId}/commands`, {
      kind: 'model_reload',
      payload: { modules: modules ?? ['tts'], scope: 'all' },
    }),
}
