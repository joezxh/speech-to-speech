// api/machines.ts — M1–M9（spec 2026-11-17 §7.2.2）。
import { api } from './client'
import type {
  MachineCommandView,
  MachineDiagnosticDetail,
  MachineRelationDetail,
  MachineRelationRow,
  MachineRow,
  TestStepIn,
  WorkloadRow
} from '@/views/machines.viewmodel'

export interface MachineDetail extends MachineRow {
  instanceIds: string[]
  runtime: Array<Record<string, unknown>>
}

export interface RegisterTestResult {
  steps: TestStepIn[]
  ok: boolean
  // M8 重签/新建时返回；snake_case 是后端 service dict 的原样透出。
  register_code?: string
}

export interface MachineTestResult extends RegisterTestResult {
  commandId: string
  error: string
  diagnostics: MachineDiagnosticDetail | null
}

export interface ListMachinesParams {
  cluster?: string
  page?: number
  pageSize?: number
}

/** 机器 ↔ 管线关联聚合（设计 2026-12-01 §5.4）。 */
export interface MachineParamRow {
  key: string
  expected: string | null
  actual: string | null
  draft: string | null
  drift: boolean
  source: string
  effect: string
  exposure: string
  risk: string
  anchor: string | null
  default: unknown
  what: string
  type: string
  choices: string[]
  scope: string
  impact: string
  changeCost: string
  sourceRef: string
}

export interface MachineParamSummary {
  drift_count: number
  rows: MachineParamRow[]
}

export interface MachinePipelineOverview {
  machineId: string
  name: string
  role: string
  state: string
  profile: string
  pipeline: {
    name: string
    pipelineId: number | null
    /** 发布台账已下线：version/status/publishedAt 恒为 null，真值看 revision + 对比。 */
    version: number | null
    status: string | null
    revision: number | null
    publishedUnsupported: boolean
    schemaVersion: number | null
    publishedAt: string | null
    templateId: number | null
    templateName: string | null
    source: 'template' | 'direct' | null
  }
  snapshotCompare: 'match' | 'drift' | 'offline' | 'unknown'
  pipelineCompare: 'match' | 'drift' | 'offline' | 'unknown'
  snapshotState: 'online' | 'stale' | 'offline' | 'unknown'
  specHash: string | null
  modelsSummary: string[] | null
  servicesSummary: string[] | null
  paramsSummary: MachineParamSummary | null
  lastReportAt: string | null
  lastCommand: {
    commandId: string
    kind: string
    status: string
    error: string | null
    createdAt: string | null
  } | null
}

export const listMachinePipelineOverviews = (): Promise<MachinePipelineOverview[]> =>
  api.get<MachinePipelineOverview[]>('/machines/pipeline-overview')

export const getMachinePipelineOverview = (machineId: string): Promise<MachinePipelineOverview> =>
  api.get<MachinePipelineOverview>(`/machines/${encodeURIComponent(machineId)}/pipeline-overview`)

/** 机器关联视图（2026-12-03）：列表只回摘要，详情按需拉取快照三段全文。 */
export const listMachineRelations = (): Promise<MachineRelationRow[]> =>
  api.get<MachineRelationRow[]>('/machines/relation')

export const getMachineRelation = (
  machineId: string,
  allParams = false
): Promise<MachineRelationDetail> =>
  api.get<MachineRelationDetail>(
    `/machines/${encodeURIComponent(machineId)}/relation`,
    allParams ? { params: { all_params: true } } : undefined
  )

export const listMachines = (
  params: ListMachinesParams = {}
): Promise<{ machines: MachineDetail[]; total: number; page: number; page_size: number }> => {
  const { cluster, page, pageSize } = params
  const query: Record<string, string | number> = {}
  if (cluster) query.cluster = cluster
  if (page !== undefined) query.page = page
  if (pageSize !== undefined) query.page_size = pageSize
  return api.get<{ machines: MachineDetail[]; total: number; page: number; page_size: number }>('/machines', { params: query })
}

export const getMachine = (id: string): Promise<MachineDetail> => api.get<MachineDetail>(`/machines/${id}`)

export const createMachine = (payload: {
  machineId: string
  addr?: string
  role?: string
  gpu?: string
  gpuTotalGb?: number | null
  platform?: string
  driver?: string
  clusterId?: string
  profile?: string | null
}): Promise<{ machine: Record<string, unknown>; registerCode: string }> =>
  api.post<{ machine: Record<string, unknown>; registerCode: string }>('/machines', payload)

export const updateMachine = (id: string, payload: Partial<MachineDetail>): Promise<MachineDetail> =>
  api.put<MachineDetail>(`/machines/${id}`, payload)

export const deleteMachine = (id: string): Promise<void> => api.delete(`/machines/${id}`)

export const issueMachineCommand = (
  machineId: string,
  kind: string,
  serviceId = '',
  payload?: Record<string, unknown>
): Promise<MachineCommandView> =>
  api.post<MachineCommandView>(`/machines/${machineId}/commands`, { kind, serviceId, payload })

export const listMachineCommands = (machineId: string, limit?: number): Promise<MachineCommandView[]> =>
  api.get<MachineCommandView[]>(
    `/machines/${machineId}/commands`,
    limit ? { params: { limit } } : undefined
  )

export const getWorkloads = (id: string): Promise<{ workloads: WorkloadRow[] }> =>
  api.get<{ workloads: WorkloadRow[] }>(`/machines/${id}/workloads`)

export const putWorkloads = (id: string, workloads: WorkloadRow[]): Promise<{ workloads: WorkloadRow[] }> =>
  api.put<{ workloads: WorkloadRow[] }>(`/machines/${id}/workloads`, { workloads })

export const registerTest = (payload: {
  machineId: string
  addr?: string
  clusterId?: string
  simulate?: boolean
}): Promise<RegisterTestResult> => api.post<RegisterTestResult>('/machines/register-test', payload)

export const machineTest = (
  machineId: string,
  payload: { simulate?: boolean; timeoutMs?: number } = {}
): Promise<MachineTestResult> =>
  api.post<MachineTestResult>(`/machines/${machineId}/test`, payload)
