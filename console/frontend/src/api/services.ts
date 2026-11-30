import { api } from './client'

export interface ServiceRow {
  serviceId: string
  machineId: string
  kind: string
  engine: string
  port: number | null
  endpoint: string
  state: string
  regInfo: Record<string, unknown>
  modelCardId: string | null
}

export type ServiceInput = Partial<ServiceRow> & { serviceId: string }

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
