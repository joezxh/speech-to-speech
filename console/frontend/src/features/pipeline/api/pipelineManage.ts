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
  scene?: string | null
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
  scene?: string | null
}

// ── 模板工作台绑定（pipe_pipeline_model / pipe_pipeline_service，2026-12-03）──

export interface BindingField {
  key: string
  rk: string
  type: 'int' | 'float' | 'bool' | 'string'
  choices: string[] | null
  default: unknown
  help: string
}

export interface BindingCard {
  modelId: string
  name: string
  backendName: string
  minVramGb: number | null
  defaultLoadParams: Record<string, unknown>
  status: string
}

export interface ModelBinding {
  blockId: string
  kind: string
  backend: string
  backendKey: string
  modelId: string | null
  card: BindingCard | null
  params: Record<string, unknown>
  recommended: Record<string, unknown>
  reason: string
  fields: BindingField[]
  offCount: number
  /** 环节连通状态（启动期采集）：online / offline */
  status?: string
  capabilities?: Record<string, unknown> | null
  capabilitySnapshot?: Record<string, unknown>
  modelMetadataVersion?: number
  stale?: boolean
  validation?: { ok: boolean; code?: string; message?: string; detail?: unknown[] }
}

export interface ServiceRef {
  serviceId: string
  machineId: string
  kind: string
  engine: string
  port: number | null
  endpoint: string | null
  state: string
  modelCardId: string | null
}

export interface ServiceBinding {
  target: string
  serviceId: string | null
  service: ServiceRef | null
  params: Record<string, unknown>
  recommended: Record<string, unknown>
  reason: string
  offCount: number
  candidates: ServiceRef[]
}

export interface GlobalParam {
  key: string
  group: 'process' | 'server' | 'worker' | 'pipeline' | 'instances'
  path: string[]
  type: 'int' | 'float' | 'bool' | 'string'
  choices: string[] | null
  default: unknown
  recommended: unknown
  current: unknown
  effect: 'process' | 'pipeline'
  compute: boolean
  off: boolean
}

export interface TemplateBindings {
  revision: number
  scene: string | null
  models: ModelBinding[]
  services: ServiceBinding[]
  globals: GlobalParam[]
  vram: { totalGb: number; budgetGb: number }
  offCount: number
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
    api.post<PipelineRowSummary>(`/pipeline/templates/${id}/apply-draft`, body),

  // ── 模板工作台：绑定 + 推荐参数 ──────────────────────────────────────────
  getBindings: (id: number): Promise<TemplateBindings> =>
    api.get<TemplateBindings>(`/pipeline/templates/${id}/bindings`),

  putModelBinding: (
    id: number,
    blockId: string,
    body: { modelId: string | null; params: Record<string, unknown>; revision: number }
  ): Promise<TemplateBindings> =>
    api.put<TemplateBindings>(`/pipeline/templates/${id}/bindings/models/${encodeURIComponent(blockId)}`, body),

  putServiceBinding: (
    id: number,
    target: string,
    body: { serviceId: string | null; params: Record<string, unknown> }
  ): Promise<TemplateBindings> =>
    api.put<TemplateBindings>(`/pipeline/templates/${id}/bindings/services/${encodeURIComponent(target)}`, body),

  applyRecommended: (id: number, body: { ctx: string; revision?: number }): Promise<TemplateBindings> =>
    api.post<TemplateBindings>(`/pipeline/templates/${id}/bindings/apply-recommended`, body)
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

export function isRevisionConflict(err: unknown): boolean {
  return err instanceof AppError && err.code === 'revision_conflict'
}
