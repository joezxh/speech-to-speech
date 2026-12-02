/**
 * TypeScript contracts for the pipeline editor (M4).
 *
 * Field naming mirrors the live HTTP contract from M3's console backend
 * (`console/backend/app/routers/pipeline.py`) and the engine introspection
 * module (`src/speech_to_speech/pipeline/spec/introspection.py`):
 *
 * - draft lifecycle routes build camelCase payloads in the router
 *   (`baseVersion`, `draftRevision`, `schemaVersion`, `fromDraft`, `auditId`).
 * - validate / diff / catalog / graph / upgrade-preview pass the engine
 *   payload through unchanged, so their keys are snake_case
 *   (`engine_version`, `requires_restart`, `hot_applicable`, …).
 *
 * Do not "normalize" the casing here — the `api` client does not transform
 * keys, so types must match the wire exactly.
 */

// ── Pipeline v2 document (spec §3.1) ────────────────────────────────────────

export interface PipelineBlock {
  kind?: string
  backend?: string
  settings?: Record<string, unknown>
  [key: string]: unknown
}

export interface PipelineNodeAttach {
  node?: string
  anchor?: string
  [key: string]: unknown
}

export interface PipelineNodeDef {
  type?: string
  backend?: string | null
  enabled?: boolean
  attach?: PipelineNodeAttach | null
  settings?: Record<string, unknown>
  [key: string]: unknown
}

export interface PipelineStageMap {
  vad?: string
  stt?: string
  llm?: string
  tts?: string
  [key: string]: unknown
}

export interface PipelineDef {
  num_pipelines?: number
  stages?: PipelineStageMap
  [key: string]: unknown
}

export interface PipelineDocument {
  schema_version?: number
  pipelines?: Record<string, PipelineDef>
  blocks?: Record<string, PipelineBlock>
  nodes?: Record<string, PipelineNodeDef>
  [key: string]: unknown
}

// ── Catalog (engine `build_catalog`, spec §8.2) ─────────────────────────────

export interface CatalogNodeType {
  type: string
  impl: string | null
  singleton: boolean
  since: string | null
  /** `[anchorKind, anchorRole]` pairs this node type may attach to. */
  anchors: string[][]
  ports_in: string[]
  ports_out: string[]
  contexts: string[]
  startup_failure: string[]
  runtime_failure: string[]
}

export interface CatalogBackend {
  kind: string
  name: string
  vram_mb: number | null
}

export interface CatalogConstraint {
  kind: string
  value: unknown
}

export interface CatalogResponse {
  engine_version: string
  node_types: CatalogNodeType[]
  backends: CatalogBackend[]
  constraints: CatalogConstraint[]
}

// ── Draft lifecycle (camelCase) ─────────────────────────────────────────────

export interface DraftResponse {
  document: PipelineDocument
  baseVersion: number
  draftRevision: number | null
  schemaVersion: number
  fromDraft: boolean
  // 统一管线表溯源（设计 2026-12-01 §5.3）：草稿行 id 与来源模板。
  pipelineId?: number
  templateId?: number | null
  isTemplate?: boolean
}

export interface DraftSaveResponse {
  document: PipelineDocument
  baseVersion: number
  draftRevision: number
  schemaVersion: number
}

export interface DraftPutBody {
  document: PipelineDocument
  baseVersion: number
  draftRevision?: number | null
}

export interface MergeParamResponse {
  merged: boolean
  reason?: string
  document?: PipelineDocument
  baseVersion?: number
  draftRevision?: number
  auditId: number | null
}

export interface DiscardResponse {
  discarded: boolean
}

// ── Validate / diff / upgrade (snake_case, engine passthrough) ──────────────

export type DiagnosticLevel = 'error' | 'warning' | 'info'

export interface Diagnostic {
  level: DiagnosticLevel
  code: string
  message: string
  /** YAML/JSON path segments, e.g. `['nodes','stt','settings','k']`. */
  path?: unknown[]
  params?: Record<string, unknown>
}

export type ValidateMode = 'engine' | 'runtime' | 'structural'

export interface ValidateResponse {
  ok: boolean
  engine_version: string | null
  supported_schema: number[]
  diagnostics: Diagnostic[]
  mode: ValidateMode
}

export interface ValidateBody {
  document?: PipelineDocument | null
  environ?: Record<string, string> | null
  mode?: ValidateMode | null
}

export interface DiffRef {
  document?: PipelineDocument
  version?: number
}

export interface DiffBody {
  source: DiffRef
  target: DiffRef
}

export interface DiffResponse {
  nodes: unknown[]
  params: unknown[]
  requires_restart: boolean
  hot_applicable: unknown[]
}

export interface UpgradeChange {
  type: string
  [key: string]: unknown
}

export interface UpgradePreviewResponse {
  document: PipelineDocument
  changes: UpgradeChange[]
}

// ── Publish ─────────────────────────────────────────────────────────────────

export interface PublishBody {
  baseVersion?: number | null
  note?: string
}

export interface PublishResponse {
  status: string
  version: number
  [key: string]: unknown
}

// ── Live graph (engine `/internal/graph` passthrough, spec §8.2) ────────────

export interface GraphNodeState {
  status: string
  [key: string]: unknown
}

export interface GraphNode {
  id: string
  type: string | null
  impl: string | null
  backend: string | null
  enabled: boolean
  state: GraphNodeState
}

export interface GraphEdge {
  from: string
  to: string
}

export interface GraphResponse {
  spec_hash: string
  boot_id: string
  schema_version: number
  nodes: GraphNode[]
  edges: GraphEdge[]
  expected_divergence: boolean
  drift?: unknown
  instance_id?: string
}
