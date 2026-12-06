/**
 * 模板工作台 viewmodel（/console/pipelines 模板 Tab，2026-12-03）。
 * 纯函数，vitest 直测；组件只做装载与事件。
 * 交互语义对齐原型 console/design/console-refactor-demo.html 的 pt.* 区块。
 */
import type {
  GlobalParam,
  TemplateBindings,
  TemplateSummary
} from '@/features/pipeline/api/pipelineManage'
import type { CatalogResponse, PipelineDocument } from '@/features/pipeline/model/types'

export const PT_SCENES = ['meeting', 'edge', 'visual', 'exp'] as const
export type PtScene = (typeof PT_SCENES)[number]

export const GLOBAL_GROUPS = ['process', 'server', 'worker', 'pipeline', 'instances'] as const

export const TRUNK_ORDER = ['vad', 'stt', 'llm', 'tts'] as const

export function jsonEqual(a: unknown, b: unknown): boolean {
  return JSON.stringify(a) === JSON.stringify(b)
}

export function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T
}

// ── 文档路径（'*' 解析为 pipelines 第一个键，与后端 _path_get/_path_set 一致）──

export function firstPipelineName(doc: PipelineDocument): string | null {
  const keys = Object.keys(doc.pipelines ?? {})
  return keys.length ? keys[0] : null
}

function resolvePath(doc: PipelineDocument, path: string[]): string[] | null {
  const out: string[] = []
  for (const part of path) {
    if (part === '*') {
      const name = firstPipelineName(doc)
      if (name === null) return null
      out.push(name)
    } else out.push(part)
  }
  return out
}

export function pathGet(doc: PipelineDocument, path: string[]): unknown {
  const parts = resolvePath(doc, path)
  if (!parts) return undefined
  let node: unknown = doc
  for (const part of parts) {
    if (!node || typeof node !== 'object') return undefined
    node = (node as Record<string, unknown>)[part]
  }
  return node
}

export function pathSet(doc: PipelineDocument, path: string[], value: unknown): void {
  const parts = resolvePath(doc, path)
  if (!parts || !parts.length) return
  let node = doc as Record<string, unknown>
  for (const part of parts.slice(0, -1)) {
    const child = node[part]
    if (!child || typeof child !== 'object') node[part] = {}
    node = node[part] as Record<string, unknown>
  }
  node[parts[parts.length - 1]] = value
}

// ── 值处理 ──────────────────────────────────────────────────────────────────

export function coerce(val: string, type: string): unknown {
  if (val === '') return null
  if (type === 'int' && /^-?\d+$/.test(val)) return parseInt(val, 10)
  if (type === 'float' && !isNaN(Number(val))) return Number(val)
  if (type === 'bool') return val === 'true'
  return val
}

/** 展示值：null/undefined → '—'；env 占位 → {env:X}。 */
export function displayVal(v: unknown): string {
  if (v === undefined || v === null) return '—'
  if (typeof v === 'object' && v !== null && 'env' in (v as Record<string, unknown>)) {
    return `{env:${String((v as Record<string, unknown>).env)}}`
  }
  return String(v)
}

export function isEnvValue(v: unknown): boolean {
  return typeof v === 'object' && v !== null && Object.keys(v as Record<string, unknown>).join() === 'env'
}

// ── 画布投影 ────────────────────────────────────────────────────────────────

export function stageMap(doc: PipelineDocument): Record<string, string> {
  const name = firstPipelineName(doc)
  const stages = (name ? doc.pipelines?.[name]?.stages : undefined) ?? {}
  const out: Record<string, string> = {}
  for (const [role, bid] of Object.entries(stages)) {
    if (typeof bid === 'string') out[role] = bid
  }
  return out
}

export function blockRole(doc: PipelineDocument, blockId: string): string {
  const sg = stageMap(doc)
  return Object.keys(sg).find((r) => sg[r] === blockId) ?? ''
}

export function targetLabel(doc: PipelineDocument, target: string): string {
  if (target === '@process') return '@process'
  const block = doc.blocks?.[target]
  if (block) return `${target} · ${String(block.kind ?? '')}`
  const node = doc.nodes?.[target]
  if (node) return `${target} · ${String(node.type ?? '')}`
  return target
}

export function attachedNodes(doc: PipelineDocument, blockId: string): Array<{ id: string; type: string; enabled: boolean }> {
  return Object.entries(doc.nodes ?? {})
    .filter(([, n]) => (n.attach as { node?: string } | undefined)?.node === blockId)
    .map(([id, n]) => ({ id, type: String(n.type ?? ''), enabled: n.enabled !== false }))
}

export function suggestNodeId(type: string, doc: PipelineDocument): string {
  const nodes = doc.nodes ?? {}
  if (!(type in nodes)) return type
  let i = 2
  while (`${type}_${i}` in nodes) i += 1
  return `${type}_${i}`
}

export function nodeSpec(catalog: CatalogResponse | null, type: string) {
  return catalog?.node_types.find((n) => n.type === type) ?? null
}

export function backendOptions(catalog: CatalogResponse | null, kind: string): Array<{ name: string; vramMb: number | null }> {
  return (catalog?.backends ?? []).filter((b) => b.kind === kind).map((b) => ({ name: b.name, vramMb: b.vram_mb }))
}

/** 可挂接到某主干角色的节点类型目录。 */
export function addableNodeTypes(catalog: CatalogResponse | null, role: string) {
  return (catalog?.node_types ?? []).filter((n) => n.anchors.some((a) => a[0] === role))
}

// ── 列表 / KPI ──────────────────────────────────────────────────────────────

export function filterTemplates<T extends TemplateSummary>(rows: T[], q: string, scene: string): T[] {
  const needle = q.trim().toLowerCase()
  return rows.filter(
    (x) =>
      (scene === 'all' || x.scene === scene) &&
      (!needle || `${x.name} ${x.description}`.toLowerCase().includes(needle))
  )
}

export interface PtKpis {
  templates: number
  scenes: number
  models: number
  services: number
  drift: number
}

export function kpiSummary(rows: TemplateSummary[], bindingsById: Record<number, TemplateBindings>): PtKpis {
  let models = 0
  let services = 0
  let drift = 0
  const scenes = new Set<string>()
  for (const row of rows) {
    if (row.scene) scenes.add(row.scene)
    const b = bindingsById[row.id]
    if (!b) continue
    models += b.models.filter((m) => m.modelId).length
    services += b.services.filter((s) => s.serviceId).length
    drift += b.offCount
  }
  return { templates: rows.length, scenes: scenes.size, models, services, drift }
}

/** 应用推荐前的偏离计数（用于 toast 的 {n}）。 */
export function countCtxOff(bindings: TemplateBindings | null, ctx: string): number {
  if (!bindings) return 0
  if (ctx === 'model:*') return bindings.models.reduce((n, m) => n + m.offCount, 0)
  if (ctx === 'service:*') return bindings.services.reduce((n, s) => n + s.offCount, 0)
  if (ctx === 'global:*') return bindings.globals.filter((g) => g.off).length
  if (ctx.startsWith('model:')) return bindings.models.find((m) => m.blockId === ctx.slice(6))?.offCount ?? 0
  if (ctx.startsWith('service:')) return bindings.services.find((s) => s.target === ctx.slice(8))?.offCount ?? 0
  return 0
}

/** 绑定响应回写本地文档：模型 params → blocks[bid].settings；全局 current → 文档路径。 */
export function syncBindingsToDoc(doc: PipelineDocument, bindings: TemplateBindings): PipelineDocument {
  const next = clone(doc)
  for (const m of bindings.models) {
    const block = next.blocks?.[m.blockId]
    if (block) block.settings = clone(m.params)
  }
  for (const g of bindings.globals) {
    pathSet(next, g.path, clone(g.current))
  }
  return next
}

/** 全局参数按组分区（保持 GLOBAL_GROUPS 顺序）。 */
export function groupGlobals(globals: GlobalParam[]): Array<{ group: string; rows: GlobalParam[] }> {
  return GLOBAL_GROUPS.map((group) => ({ group, rows: globals.filter((g) => g.group === group) })).filter(
    (g) => g.rows.length > 0
  )
}

// ── 新建模板的空白基线（PipelineSpec v2，与原型 ptDefaultDoc 同形）──────────

export function defaultDoc(): PipelineDocument {
  return {
    schema_version: 2,
    models: {},
    blocks: {
      vad: { kind: 'vad', backend: 'silero', settings: { min_silence_ms: 700, thresh: 0.5 } },
      stt: { kind: 'stt', backend: 'qwen3-asr', settings: { qwen3_asr_model_name: 'Qwen/Qwen3-ASR-1.7B-hf', qwen3_asr_language: 'zh' } },
      llm: { kind: 'llm', backend: 'transformers', settings: { model_name: 'Qwen/Qwen3.5-4B', torch_dtype: 'bfloat16' } },
      tts: { kind: 'tts', backend: 'voxcpm', settings: { voxcpm_tts_model_name: 'voxcpm2-2b', stream_batch_sentences: 1 } }
    },
    nodes: {},
    runtime: { log_level: 'info', log_transcripts: false, server: { host: '0.0.0.0', port: 8765 }, livekit_worker: { enabled: true } },
    pipelines: {
      prod: {
        stages: { vad: 'vad', stt: 'stt', llm: 'llm', tts: 'tts' },
        num_pipelines: 1,
        options: {
          device: null,
          enable_live_transcription: false,
          live_transcription_update_interval: 0.5,
          enable_llm_proxy: false,
          llm_proxy_connect_timeout_s: 10,
          detect_llm_output_language: true
        }
      }
    }
  }
}

/** JSON 编辑模态框的形状守卫：必须含 blocks / pipelines / nodes 三个映射。 */
export function docShapeOk(doc: unknown): doc is PipelineDocument {
  if (!doc || typeof doc !== 'object') return false
  const d = doc as Record<string, unknown>
  return (
    !!d.blocks && typeof d.blocks === 'object' &&
    !!d.pipelines && typeof d.pipelines === 'object' &&
    !!d.nodes && typeof d.nodes === 'object'
  )
}