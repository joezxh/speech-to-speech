/**
 * HTTP client for 管线管理（设计 2026-12-01 §5.2/§5.3）：
 * 统一管线表行（管线/模板同表，is_template 区分）与模板 CRUD/动作。
 *
 * 后端端点：
 * - GET  /api/v1/pipeline/pipelines            非模板行（每 profile 一条）
 * - GET  /api/v1/pipeline/pipelines/{id}       行详情（含 document）
 * - POST /api/v1/pipeline/pipelines/{id}/save-as-template
 * - GET/POST /api/v1/pipeline/templates        模板列表/创建
 * - GET/PUT/DELETE /api/v1/pipeline/templates/{id}
 * - POST /api/v1/pipeline/templates/validate
 * - POST /api/v1/pipeline/templates/{id}/apply-draft
 */
import { api, AppError } from '@/api/client'

export interface PipelineRowSummary {
  id: number
  name: string
  profile: string | null
  isTemplate: boolean
  templateId: number | null
  schemaVersion: number
  revision: number
  nodeCount: number
  published: { version: number; status: string; createdAt: string | null } | null
  machineCount: number
  updatedAt: string | null
}

export interface PipelineRowDetail extends PipelineRowSummary {
  document: Record<string, unknown> | null
  createdBy?: string
}

export interface TemplateUsage {
  referencedVersions: number
  profiles: string[]
  machineCount: number
  lastPublishedAt: string | null
}

export interface TemplateSummary {
  id: number
  name: string
  description: string
  schemaVersion: number
  nodeCount: number
  revision: number
  usage: TemplateUsage
  createdAt: string | null
  updatedAt: string | null
}

export interface TemplateDetail extends TemplateSummary {
  document: Record<string, unknown> | null
}

export interface TemplateBody {
  name: string
  description?: string
  document: Record<string, unknown>
  revision?: number
}

export interface ValidateDiag {
  level: string
  code?: string
  message: string
  path?: string[]
}

export interface TemplateValidateResponse {
  ok: boolean
  mode: 'engine' | 'runtime' | 'structural'
  diagnostics: ValidateDiag[]
  profileUsed: string
}

export const pipelineManageApi = {
  // ── 统一管线表：非模板行 ────────────────────────────────────────────────
  listPipelineRows: (): Promise<PipelineRowSummary[]> =>
    api.get<PipelineRowSummary[]>('/pipeline/pipelines'),

  getPipelineRow: (id: number): Promise<PipelineRowDetail> =>
    api.get<PipelineRowDetail>(`/pipeline/pipelines/${id}`),

  saveAsTemplate: (id: number, body: { name: string; description?: string }): Promise<TemplateSummary> =>
    api.post<TemplateSummary>(`/pipeline/pipelines/${id}/save-as-template`, body),

  // ── 模板 ────────────────────────────────────────────────────────────────
  listTemplates: (): Promise<TemplateSummary[]> => api.get<TemplateSummary[]>('/pipeline/templates'),

  getTemplate: (id: number): Promise<TemplateDetail> => api.get<TemplateDetail>(`/pipeline/templates/${id}`),

  createTemplate: (body: TemplateBody): Promise<TemplateSummary> =>
    api.post<TemplateSummary>('/pipeline/templates', body),

  updateTemplate: (id: number, body: TemplateBody): Promise<TemplateSummary> =>
    api.put<TemplateSummary>(`/pipeline/templates/${id}`, body),

  deleteTemplate: (id: number): Promise<{ deleted: boolean }> =>
    api.delete<{ deleted: boolean }>(`/pipeline/templates/${id}`),

  validateTemplate: (body: { document: Record<string, unknown> }): Promise<TemplateValidateResponse> =>
    api.post<TemplateValidateResponse>('/pipeline/templates/validate', body),

  applyDraft: (id: number, body: { profile: string }): Promise<PipelineRowSummary> =>
    api.post<PipelineRowSummary>(`/pipeline/templates/${id}/apply-draft`, body)
}

/** 删除被引用模板时后端返回 409 template_in_use，detail 携带引用版本明细。 */
export function extractInUseDetail(err: unknown): { versions: Array<{ version: number; profile: string; status: string }> } | null {
  if (err instanceof AppError && err.code === 'template_in_use') {
    const rows = Array.isArray(err.detail) ? err.detail : []
    return {
      versions: rows
        .filter((r): r is Record<string, unknown> => typeof r === 'object' && r !== null)
        .map((r) => ({
          version: Number(r.version),
          profile: String(r.profile ?? ''),
          status: String(r.status ?? '')
        }))
    }
  }
  return null
}

export function isNameConflict(err: unknown): boolean {
  return err instanceof AppError && err.code === 'name_conflict'
}

export function isSchemaMismatch(err: unknown): boolean {
  return err instanceof AppError && err.code === 'schema_mismatch'
}
