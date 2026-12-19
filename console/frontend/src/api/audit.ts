import { api } from './client'

export type AuditRow = AuditPage['items'][number]

export interface AuditQuery {
  actor?: string
  action?: string
  result?: string
  field?: string
  category?: string
  profile?: string
  page?: number
  pageSize?: number
}

/** 后端 `/api/v1/audit` 返回 `{ items, total, page, pageSize }`。 */
export interface AuditPage {
  items: Array<{
    id: number
    at: string
    actor: string
    role: string
    action: string
    category: string
    profile: string
    fields: string[]
    result: string
    error_code?: string | null
  }>
  total: number
  page: number
  pageSize: number
}

/** 统一使用全局审计端点；旧的 profile draft 门面已退役。 */
export const getAudit = (query: AuditQuery = {}): Promise<AuditPage> =>
  api.get<AuditPage>('/audit', { params: query })
