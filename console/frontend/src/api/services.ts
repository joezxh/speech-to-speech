import { api } from './client'

/**
 * 服务注册行（契约 2026-12-20 service-registry-contract-alignment）。
 * modelCardId/modelName 为后端从 mdl_deployment 派生的只读字段；
 * serviceKey/source/createdAt/updatedAt 同样由服务端维护。
 */
export interface ServiceRow {
  serviceId: string
  /** 机器本地稳定身份键；创建缺省等于 serviceId，编辑态只读。 */
  serviceKey: string
  /** manual | agent | seed | 未知来源原样保留。 */
  source: string
  /** DB NULL 由 API 兼容输出为 ""。 */
  machineId: string
  kind: string
  engine: string
  /** null 或 1–65535；禁止 0。 */
  port: number | null
  /** 人工维护的 canonical endpoint（http/https/ws/wss），可空。 */
  endpoint: string
  /** registered | draining | 未知状态原样保留。 */
  state: string
  /** 不再包含 probeKey/vramGb（后端保存时也会剥离）。 */
  regInfo: Record<string, unknown>
  /** 只读：后端从 (machineId, serviceId) 的部署关联派生。 */
  modelCardId: string | null
  /** 只读：最近部署上报的原始模型名（未知模型字符串）。 */
  modelName: string | null
  createdAt: string | null
  updatedAt: string | null
}

/** POST/PUT /services 写入体：服务端字段（source/时间戳/派生模型名）不在其中。 */
export interface ServiceInput {
  serviceId: string
  machineId?: string
  kind?: string
  engine?: string
  port?: number | null
  endpoint?: string
  state?: string
  regInfo?: Record<string, unknown>
  /** 提交后由后端 upsert 到 (machine_id, service_id) 的部署关联。 */
  modelCardId?: string | null
  /** 仅创建时可传；编辑态普通 update 不允许修改稳定身份键。 */
  serviceKey?: string
}

export interface ServiceDeploymentRow {
  machineId: string
  /** 已登记模型卡 ID；Agent 上报的未知模型为 null，此时看 modelName。 */
  modelId: string | null
  /** Agent 上报的原始模型字符串。 */
  modelName?: string
  serviceId: string
  params: Record<string, unknown>
  collectedAt: string | null
  agentState: string
  verifiedAt: string | null
  serviceKey?: string
  source?: string
  endpoint?: string
  port?: number | null
  kind?: string
  createdAt?: string | null
  updatedAt?: string | null
}

export interface ServiceCheck {
  ok: boolean
  at: string
  status: string
  error: string
  /** 回执来源命令类型：新链路 health_check，旧 Agent 仍可能是 verify_service。 */
  commandKind?: string
  commandId?: string
}

export interface ServiceOverview {
  items: ServiceDeploymentRow[]
  checks: Record<string, ServiceCheck>
  lastCollectAt: string | null
}

export function listServiceDeployments(): Promise<ServiceOverview> {
  return api.get<ServiceOverview>('/services/deployments')
}

export function listServices(): Promise<{ items: ServiceRow[] }> {
  return api.get<{ items: ServiceRow[] }>('/services')
}

export function getService(serviceId: string): Promise<ServiceRow> {
  return api.get<ServiceRow>(`/services/${encodeURIComponent(serviceId)}`)
}

export function createService(body: ServiceInput): Promise<ServiceRow> {
  return api.post<ServiceRow>('/services', body)
}

export function updateService(serviceId: string, body: Partial<ServiceInput>): Promise<ServiceRow> {
  return api.put<ServiceRow>(`/services/${encodeURIComponent(serviceId)}`, body)
}

export function deleteService(serviceId: string): Promise<{ serviceId: string; deleted: boolean }> {
  return api.delete<{ serviceId: string; deleted: boolean }>(`/services/${encodeURIComponent(serviceId)}`)
}
