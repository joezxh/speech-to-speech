/**
 * Pure view-model layer for the pipeline editor (M4, spec §5.5).
 *
 * Everything here is a plain function with no Vue, no network, no DOM:
 * document ↔ canvas projection, deterministic anchor layout, diagnostic
 * path mapping, anchor compatibility, diff highlighting, backend-switch
 * field retention, and immutable document edits. Vitest covers this layer;
 * the Vue Flow canvas only renders its output and feeds edits back in.
 */
import type {
  CatalogNodeType,
  CatalogResponse,
  DiffResponse,
  PipelineDocument,
  PipelineNodeDef
} from './model/types'

// ── projection types ────────────────────────────────────────────────────────

export type EdgeCarries = 'audio' | 'text' | 'event' | 'control'

export interface CanvasNode {
  id: string
  type: string | null
  backend: string | null
  impl: string | null
  enabled: boolean
  label: string
  isTrunk: boolean
  /** Unknown type or `impl: 'placeholder'` → greyed out, not configurable. */
  isPlaceholder: boolean
}

export interface CanvasEdge {
  id: string
  source: string
  target: string
  carries: EdgeCarries
}

export interface CanvasGraph {
  nodes: CanvasNode[]
  edges: CanvasEdge[]
}

/** Fixed backbone order (spec §3.1): every assembled pipeline chains these. */
export const TRUNK_ORDER = ['vad', 'stt', 'llm', 'tts'] as const
export type TrunkKind = (typeof TRUNK_ORDER)[number]

const TRUNK_CARRIES: Record<string, EdgeCarries> = {
  'vad->stt': 'audio',
  'stt->llm': 'text',
  'llm->tts': 'text'
}

function clone<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T
}

function nodeSpec(catalog: CatalogResponse, type: string | null | undefined): CatalogNodeType | undefined {
  if (!type) return undefined
  return catalog.node_types.find((t) => t.type === type)
}

function carriesFromPorts(spec: CatalogNodeType | undefined): EdgeCarries {
  const out = spec?.ports_out ?? []
  if (out.includes('audio')) return 'audio'
  if (out.includes('text')) return 'text'
  if (out.includes('control')) return 'control'
  return 'event'
}

// ── document → graph ────────────────────────────────────────────────────────

export function documentToGraph(document: PipelineDocument, catalog: CatalogResponse): CanvasGraph {
  const nodes: CanvasNode[] = []
  const edges: CanvasEdge[] = []
  const seen = new Set<string>()

  const pipelines = document.pipelines ?? {}
  const blocks = document.blocks ?? {}

  // Trunk backbone: union of stages present across pipelines, ordered.
  const presentTrunk = TRUNK_ORDER.filter((kind) =>
    Object.values(pipelines).some((p) => p?.stages?.[kind])
  )
  for (const kind of presentTrunk) {
    if (seen.has(kind)) continue
    seen.add(kind)
    const blockId = Object.values(pipelines).find((p) => p?.stages?.[kind])?.stages?.[kind]
    const block = typeof blockId === 'string' ? blocks[blockId] : undefined
    const backend = block?.backend ?? null
    nodes.push({
      id: kind,
      type: kind,
      backend,
      impl: backend,
      enabled: true,
      label: kind,
      isTrunk: true,
      isPlaceholder: false
    })
  }
  for (let i = 0; i < presentTrunk.length - 1; i++) {
    const source = presentTrunk[i]
    const target = presentTrunk[i + 1]
    edges.push({
      id: `${source}->${target}`,
      source,
      target,
      carries: TRUNK_CARRIES[`${source}->${target}`] ?? 'text'
    })
  }

  // Attach nodes from `document.nodes`.
  const attachNodes = document.nodes ?? {}
  for (const [nodeId, def] of Object.entries(attachNodes)) {
    const type = def.type ?? null
    const spec = nodeSpec(catalog, type)
    nodes.push({
      id: nodeId,
      type,
      backend: def.backend ?? null,
      impl: spec?.impl ?? null,
      enabled: def.enabled ?? true,
      label: nodeId,
      isTrunk: false,
      isPlaceholder: !spec || spec.impl === 'placeholder'
    })
    const target = def.attach?.node
    if (target) {
      edges.push({
        id: `${nodeId}->${target}`,
        source: nodeId,
        target,
        carries: carriesFromPorts(spec)
      })
    }
  }

  return { nodes, edges }
}

// ── deterministic layout (spec §5.1) ────────────────────────────────────────

export const LAYOUT = {
  trunkX: 260,
  trunkY: 160,
  attachGapY: 90,
  attachOffsetX: 0
} as const

export function deterministicLayout(graph: CanvasGraph): Record<string, { x: number; y: number }> {
  const positions: Record<string, { x: number; y: number }> = {}
  const byId = new Map(graph.nodes.map((n) => [n.id, n]))

  const trunk = graph.nodes.filter((n) => n.isTrunk).map((n) => n.id)
  // Order trunk by TRUNK_ORDER even if projection emitted them differently.
  trunk.sort((a, b) => TRUNK_ORDER.indexOf(a as TrunkKind) - TRUNK_ORDER.indexOf(b as TrunkKind))
  trunk.forEach((id, i) => {
    positions[id] = { x: i * LAYOUT.trunkX + 40, y: LAYOUT.trunkY }
  })

  // Group attach nodes by their edge target (anchor node), sort by (type, id),
  // alternate above/below the anchor. Same input → same output in any browser.
  const attachByTarget = new Map<string, string[]>()
  for (const edge of graph.edges) {
    if (byId.get(edge.source)?.isTrunk) continue
    const arr = attachByTarget.get(edge.target) ?? []
    arr.push(edge.source)
    attachByTarget.set(edge.target, arr)
  }
  for (const [target, ids] of attachByTarget) {
    const targetPos = positions[target] ?? { x: 0, y: 0 }
    const sorted = [...ids].sort((a, b) => {
      const na = byId.get(a)
      const nb = byId.get(b)
      const ta = na?.type ?? ''
      const tb = nb?.type ?? ''
      return ta === tb ? a.localeCompare(b) : ta.localeCompare(tb)
    })
    sorted.forEach((id, i) => {
      const side = i % 2 === 0 ? -1 : 1
      const slot = Math.floor(i / 2) + 1
      positions[id] = {
        x: targetPos.x + LAYOUT.attachOffsetX,
        y: targetPos.y + side * slot * LAYOUT.attachGapY
      }
    })
  }

  // Any node without a position (orphan attach with no edge) defaults below trunk.
  let orphanIndex = 0
  for (const node of graph.nodes) {
    if (!positions[node.id]) {
      positions[node.id] = { x: 40, y: LAYOUT.trunkY + 220 + orphanIndex * 80 }
      orphanIndex++
    }
  }
  return positions
}

// ── diagnostic path → node/field (spec §5.4) ────────────────────────────────

export interface PathTarget {
  nodeId: string | null
  fieldKey: string | null
}

export function pathToNodeField(path: unknown[] | undefined): PathTarget {
  if (!Array.isArray(path) || path.length === 0) {
    return { nodeId: null, fieldKey: null }
  }
  const [head, second, third, fourth] = path
  if (head === 'nodes' && typeof second === 'string') {
    if (third === 'settings' && fourth != null) {
      return { nodeId: second, fieldKey: String(fourth) }
    }
    return { nodeId: second, fieldKey: third != null ? String(third) : null }
  }
  // Global (pipelines / blocks / top-level): last segment is the field key.
  const last = path[path.length - 1]
  return { nodeId: null, fieldKey: last != null ? String(last) : null }
}

// ── anchor compatibility (spec §3.2 / §5.1) ─────────────────────────────────

export function isAnchorCompatible(
  anchor: readonly [string, string] | string[],
  nodeType: string,
  catalog: CatalogResponse
): boolean {
  const spec = nodeSpec(catalog, nodeType)
  if (!spec) return false
  return spec.anchors.some((a) => a[0] === anchor[0] && a[1] === anchor[1])
}

// ── diff → canvas/list highlights (spec §5.4 / §3.5) ────────────────────────

export type DiffChange = 'added' | 'removed' | 'modified'
export type DiffEffect = 'startup' | 'hot'

export interface NodeDiffHighlight {
  nodeId: string
  change: DiffChange
  effect: DiffEffect
  backend?: { old: unknown; new: unknown } | unknown
  enabled?: { old: unknown; new: unknown } | unknown
}

export interface ParamDiffHighlight {
  path: string
  nodeId: string
  fieldKey: string
  effect: DiffEffect
  old: unknown
  new: unknown
}

export interface DiffHighlights {
  nodes: NodeDiffHighlight[]
  params: ParamDiffHighlight[]
  requiresRestart: boolean
  hotApplicable: string[]
}

const SETTINGS_SEP = '.settings.'

export function diffHighlights(diff: DiffResponse): DiffHighlights {
  const nodes: NodeDiffHighlight[] = (diff.nodes ?? []).map((raw) => {
    const item = raw as Record<string, unknown>
    const change = (item.change as DiffChange) ?? 'modified'
    const effect = (item.effect as DiffEffect) ?? 'startup'
    const highlight: NodeDiffHighlight = {
      nodeId: String(item.id ?? ''),
      change,
      effect
    }
    if (typeof item.backend === 'object' && item.backend !== null) {
      highlight.backend = item.backend as { old: unknown; new: unknown }
    } else if ('backend' in item) {
      highlight.backend = item.backend
    }
    if (typeof item.enabled === 'object' && item.enabled !== null) {
      highlight.enabled = item.enabled as { old: unknown; new: unknown }
    } else if ('enabled' in item) {
      highlight.enabled = item.enabled
    }
    return highlight
  })

  const params: ParamDiffHighlight[] = (diff.params ?? []).map((raw) => {
    const item = raw as Record<string, unknown>
    const path = String(item.path ?? '')
    const idx = path.indexOf(SETTINGS_SEP)
    const nodeId = idx === -1 ? path : path.slice(0, idx)
    const fieldKey = idx === -1 ? path : path.slice(idx + SETTINGS_SEP.length)
    return {
      path,
      nodeId,
      fieldKey,
      effect: (item.effect as DiffEffect) ?? 'startup',
      old: item.old,
      new: item.new
    }
  })

  return {
    nodes,
    params,
    requiresRestart: Boolean(diff.requires_restart),
    hotApplicable: Array.isArray(diff.hot_applicable) ? diff.hot_applicable.map(String) : []
  }
}

// ── backend switch: retained / dropped fields (spec §5.3) ───────────────────

export interface FieldDef {
  key: string
  type: string
}

export interface BackendSwitchResult {
  retained: string[]
  dropped: string[]
}

export function backendSwitchRetainedFields(
  oldFields: FieldDef[],
  newFields: FieldDef[]
): BackendSwitchResult {
  const newByKey = new Map(newFields.map((f) => [f.key, f]))
  const retained: string[] = []
  const dropped: string[] = []
  for (const field of oldFields) {
    const match = newByKey.get(field.key)
    if (match && match.type === field.type) {
      retained.push(field.key)
    } else {
      dropped.push(field.key)
    }
  }
  return { retained, dropped }
}

// ── immutable document edits ────────────────────────────────────────────────

function deepMerge(target: Record<string, unknown>, patch: Record<string, unknown>): void {
  for (const [key, value] of Object.entries(patch)) {
    if (
      value !== null &&
      typeof value === 'object' &&
      !Array.isArray(value) &&
      target[key] !== null &&
      typeof target[key] === 'object' &&
      !Array.isArray(target[key])
    ) {
      deepMerge(target[key] as Record<string, unknown>, value as Record<string, unknown>)
    } else {
      target[key] = value
    }
  }
}

export function applyNodeEdit(
  document: PipelineDocument,
  nodeId: string,
  patch: Record<string, unknown>
): PipelineDocument {
  const next = clone(document)
  const nodes = (next.nodes ??= {}) as Record<string, PipelineNodeDef>
  const current = (nodes[nodeId] ??= {}) as Record<string, unknown>
  deepMerge(current, patch)
  return next
}

export function toggleNodeEnabled(document: PipelineDocument, nodeId: string): PipelineDocument {
  const nodes = document.nodes ?? {}
  const current = nodes[nodeId]
  return applyNodeEdit(document, nodeId, { enabled: !(current?.enabled ?? true) })
}

export function addNode(
  document: PipelineDocument,
  nodeId: string,
  def: PipelineNodeDef
): PipelineDocument {
  const next = clone(document)
  const nodes = (next.nodes ??= {}) as Record<string, PipelineNodeDef>
  nodes[nodeId] = clone(def)
  return next
}

export function removeNode(document: PipelineDocument, nodeId: string): PipelineDocument {
  const next = clone(document)
  if (next.nodes) {
    delete next.nodes[nodeId]
  }
  return next
}

export function setNodeSetting(
  document: PipelineDocument,
  nodeId: string,
  key: string,
  value: unknown
): PipelineDocument {
  return applyNodeEdit(document, nodeId, { settings: { [key]: value } })
}
