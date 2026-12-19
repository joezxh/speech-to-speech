import { api } from './client'
import type { AuditRow, DraftResponse, DiscardResponse } from '@/types/profile'
import type { Page } from '@/types/api'

export const getDraft = (profile: string): Promise<DraftResponse> =>
  api.get<DraftResponse>(`/profiles/${profile}/draft`)

export const discardDraft = (profile: string): Promise<DiscardResponse> =>
  api.delete<DiscardResponse>(`/profiles/${profile}/draft`)

export interface AuditQuery {
  actor?: string
  action?: string
  result?: string
  field?: string
  category?: string
  from?: string
  to?: string
  page?: number
  pageSize?: number
}

export const getAudit = (profile: string, query: AuditQuery = {}): Promise<Page<AuditRow>> =>
  api.get<Page<AuditRow>>(`/profiles/${profile}/audit`, { params: query })
