/**
 * HTTP client for the pipeline editor (M4), wrapping M3's console backend
 * routes under `/api/v1/pipeline/*` (see `console/backend/app/routers/pipeline.py`).
 *
 * The shared `api` client unwraps the `{code,message,data}` envelope and
 * injects the Bearer token, so callers only see `data`. 409s from draft CAS
 * conflicts surface as `AppError` with `.code` `base_version_conflict` /
 * `draft_revision_conflict`.
 */
import { api } from '@/api/client'

import type {
  CatalogResponse,
  DiffBody,
  DiffResponse,
  DiscardResponse,
  DraftPutBody,
  DraftResponse,
  DraftSaveResponse,
  GraphResponse,
  MergeParamResponse,
  PublishBody,
  PublishResponse,
  UpgradePreviewResponse,
  ValidateBody,
  ValidateResponse
} from '../model/types'

const draft = (profile: string) => `/pipeline/${encodeURIComponent(profile)}/draft`

export const pipelineApi = {
  // ── catalog / live graph ────────────────────────────────────────────────
  getCatalog: (): Promise<CatalogResponse> => api.get<CatalogResponse>('/pipeline/catalog'),

  getGraph: (profile: string): Promise<GraphResponse> =>
    api.get<GraphResponse>(`/pipeline/${encodeURIComponent(profile)}/graph`),

  // ── draft lifecycle (R3 revision CAS) ───────────────────────────────────
  getDraft: (profile: string): Promise<DraftResponse> => api.get<DraftResponse>(draft(profile)),

  putDraft: (profile: string, body: DraftPutBody): Promise<DraftSaveResponse> =>
    api.put<DraftSaveResponse>(draft(profile), body),

  discardDraft: (profile: string): Promise<DiscardResponse> =>
    api.post<DiscardResponse>(`${draft(profile)}/discard`),

  // ── R4 dual-draft merge ─────────────────────────────────────────────────
  mergeParamDraft: (profile: string): Promise<MergeParamResponse> =>
    api.post<MergeParamResponse>('/pipeline/draft/merge-param', { profile }),

  // ── validate / diff / upgrade ───────────────────────────────────────────
  validate: (profile: string, body: ValidateBody): Promise<ValidateResponse> =>
    api.post<ValidateResponse>(`/pipeline/${encodeURIComponent(profile)}/validate`, body),

  diff: (profile: string, body: DiffBody): Promise<DiffResponse> =>
    api.post<DiffResponse>(`/pipeline/${encodeURIComponent(profile)}/diff`, body),

  upgradePreview: (profile: string): Promise<UpgradePreviewResponse> =>
    api.post<UpgradePreviewResponse>(`/pipeline/${encodeURIComponent(profile)}/upgrade/preview`),

  // ── publish (admin only) ────────────────────────────────────────────────
  publish: (profile: string, body: PublishBody): Promise<PublishResponse> =>
    api.post<PublishResponse>(`/pipeline/${encodeURIComponent(profile)}/publish`, body),

  // ── M6 replay / dry-run ──────────────────────────────────────────────────
  getArchive: (p: {
    instance_id: string
    seq_from?: number
    seq_to?: number
    turn_id?: string
    kind?: string
    limit?: number
    cursor?: string | null
  }): Promise<{ frames: unknown[]; next_cursor: string | null; total: number; limit: number }> => {
    const params = new URLSearchParams({ instance_id: p.instance_id })
    if (p.seq_from != null) params.set('seq_from', String(p.seq_from))
    if (p.seq_to != null) params.set('seq_to', String(p.seq_to))
    if (p.turn_id) params.set('turn_id', p.turn_id)
    if (p.kind) params.set('kind', p.kind)
    if (p.limit != null) params.set('limit', String(p.limit))
    if (p.cursor) params.set('cursor', p.cursor)
    return api.get(`/pipeline/events/archive?${params.toString()}`)
  },

  postReplayStep: (p: {
    instance_id: string
    turn_id: string
    last_seq?: number
    seq_target?: number
  }): Promise<{ frame: unknown | null; remaining: number; latest_seq: number }> =>
    api.post('/pipeline/events/replay-step', {
      instance_id: p.instance_id,
      turn_id: p.turn_id,
      last_seq: p.last_seq ?? null,
      seq_target: p.seq_target ?? null
    })
}
