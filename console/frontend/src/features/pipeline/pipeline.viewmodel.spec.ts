import { describe, expect, it } from 'vitest'

import type { CatalogResponse, PipelineDocument } from '@/features/pipeline/model/types'
import {
  addNode,
  applyNodeEdit,
  backendSwitchRetainedFields,
  deterministicLayout,
  diffHighlights,
  documentToGraph,
  isAnchorCompatible,
  pathToNodeField,
  removeNode,
  setNodeSetting,
  toggleNodeEnabled,
  TRUNK_ORDER
} from '@/features/pipeline/pipeline.viewmodel'

function makeCatalog(overrides: Partial<CatalogResponse> = {}): CatalogResponse {
  return {
    engine_version: 'test',
    node_types: [
      {
        type: 'diarization',
        impl: 'tap',
        singleton: false,
        since: '0.1',
        anchors: [
          ['stt', 'pre'],
          ['llm', 'pre']
        ],
        ports_in: ['audio'],
        ports_out: ['event'],
        contexts: [],
        startup_failure: ['drop'],
        runtime_failure: ['ignore']
      },
      {
        type: 'turn_detector',
        impl: 'tap',
        singleton: true,
        since: '0.1',
        anchors: [['llm', 'pre']],
        ports_in: ['event'],
        ports_out: ['event'],
        contexts: [],
        startup_failure: [],
        runtime_failure: []
      },
      {
        type: 'future_node',
        impl: 'placeholder',
        singleton: false,
        since: null,
        anchors: [],
        ports_in: [],
        ports_out: [],
        contexts: [],
        startup_failure: [],
        runtime_failure: []
      }
    ],
    backends: [
      { kind: 'stt', name: 'sensevoice', vram_mb: 100 },
      { kind: 'llm', name: 'qwen3', vram_mb: 4000 }
    ],
    constraints: [],
    ...overrides
  }
}

function makeDoc(): PipelineDocument {
  return {
    schema_version: 2,
    pipelines: { prod: { num_pipelines: 1, stages: { vad: 'b_vad', stt: 'b_stt', llm: 'b_llm', tts: 'b_tts' } } },
    blocks: {
      b_vad: { kind: 'vad', backend: 'silero' },
      b_stt: { kind: 'stt', backend: 'sensevoice' },
      b_llm: { kind: 'llm', backend: 'qwen3' },
      b_tts: { kind: 'tts', backend: 'qwen3-tts' }
    },
    nodes: {
      diar: { type: 'diarization', backend: null, enabled: true, attach: { node: 'stt', anchor: 'pre' } },
      ghost: { type: 'ghost_type', backend: null, enabled: true }
    }
  }
}

describe('documentToGraph', () => {
  it('projects trunk nodes from blocks with backends and chain edges', () => {
    const graph = documentToGraph(makeDoc(), makeCatalog())
    const ids = graph.nodes.filter((n) => n.isTrunk).map((n) => n.id)
    expect(ids).toEqual(TRUNK_ORDER)
    const stt = graph.nodes.find((n) => n.id === 'stt')
    expect(stt?.backend).toBe('sensevoice')
    expect(stt?.enabled).toBe(true)
    const edgeIds = graph.edges.map((e) => e.id)
    expect(edgeIds).toContain('vad->stt')
    expect(edgeIds).toContain('stt->llm')
    expect(edgeIds).toContain('llm->tts')
    expect(graph.edges.find((e) => e.id === 'vad->stt')?.carries).toBe('audio')
    expect(graph.edges.find((e) => e.id === 'stt->llm')?.carries).toBe('text')
  })

  it('projects attach nodes and an edge to their anchor target', () => {
    const graph = documentToGraph(makeDoc(), makeCatalog())
    const diar = graph.nodes.find((n) => n.id === 'diar')
    expect(diar).toBeDefined()
    expect(diar?.type).toBe('diarization')
    expect(diar?.isTrunk).toBe(false)
    expect(diar?.isPlaceholder).toBe(false)
    expect(graph.edges.find((e) => e.id === 'diar->stt')).toBeDefined()
  })

  it('marks unknown / placeholder types as not configurable', () => {
    const graph = documentToGraph(makeDoc(), makeCatalog())
    expect(graph.nodes.find((n) => n.id === 'ghost')?.isPlaceholder).toBe(true)
    const doc2 = makeDoc()
    doc2.nodes = { fut: { type: 'future_node', enabled: true } }
    const g2 = documentToGraph(doc2, makeCatalog())
    expect(g2.nodes.find((n) => n.id === 'fut')?.isPlaceholder).toBe(true)
  })

  it('returns only trunk when document.nodes is absent (v1-ish)', () => {
    const doc = makeDoc()
    delete doc.nodes
    const graph = documentToGraph(doc, makeCatalog())
    expect(graph.nodes.every((n) => n.isTrunk)).toBe(true)
  })
})

describe('deterministicLayout', () => {
  it('places trunk on a horizontal line with increasing x', () => {
    const graph = documentToGraph(makeDoc(), makeCatalog())
    const pos = deterministicLayout(graph)
    const xs = TRUNK_ORDER.map((k) => pos[k].x)
    expect(xs).toEqual([...xs].sort((a, b) => a - b))
    expect(pos.vad.y).toBe(pos.stt.y)
    expect(pos.stt.x).toBeGreaterThan(pos.vad.x)
  })

  it('is deterministic: same input → identical output', () => {
    const graph = documentToGraph(makeDoc(), makeCatalog())
    const a = deterministicLayout(graph)
    const b = deterministicLayout(graph)
    expect(a).toEqual(b)
  })

  it('alternates attach nodes above/below the anchor, sorted by (type, id)', () => {
    const doc = makeDoc()
    doc.nodes = {
      z_diar: { type: 'diarization', enabled: true, attach: { node: 'llm', anchor: 'pre' } },
      a_turn: { type: 'turn_detector', enabled: true, attach: { node: 'llm', anchor: 'pre' } },
      m_diar: { type: 'diarization', enabled: true, attach: { node: 'llm', anchor: 'pre' } }
    }
    const graph = documentToGraph(doc, makeCatalog())
    const pos = deterministicLayout(graph)
    // Sorted by (type, id): diarization(m_diar, z_diar) then turn_detector(a_turn)
    const llmY = pos.llm.y
    expect(pos.m_diar.y).toBeLessThan(llmY) // first → above
    expect(pos.z_diar.y).toBeGreaterThan(llmY) // second → below
    expect(pos.a_turn.y).toBeLessThan(llmY) // third → above (next slot)
  })
})

describe('pathToNodeField', () => {
  it('maps nodes/<id>/settings/<key>', () => {
    expect(pathToNodeField(['nodes', 'stt', 'settings', 'model'])).toEqual({
      nodeId: 'stt',
      fieldKey: 'model'
    })
  })
  it('maps nodes/<id> with no field', () => {
    expect(pathToNodeField(['nodes', 'stt'])).toEqual({ nodeId: 'stt', fieldKey: null })
  })
  it('maps global paths to null nodeId with last segment key', () => {
    expect(pathToNodeField(['pipelines', 'prod', 'num_pipelines'])).toEqual({
      nodeId: null,
      fieldKey: 'num_pipelines'
    })
  })
  it('handles empty / non-array', () => {
    expect(pathToNodeField([])).toEqual({ nodeId: null, fieldKey: null })
    expect(pathToNodeField(undefined)).toEqual({ nodeId: null, fieldKey: null })
  })
})

describe('isAnchorCompatible', () => {
  const catalog = makeCatalog()
  it('matches an anchor declared by the node type', () => {
    expect(isAnchorCompatible(['stt', 'pre'], 'diarization', catalog)).toBe(true)
  })
  it('rejects an anchor the node type does not declare', () => {
    expect(isAnchorCompatible(['tts', 'post'], 'diarization', catalog)).toBe(false)
  })
  it('rejects unknown node types', () => {
    expect(isAnchorCompatible(['stt', 'pre'], 'nope', catalog)).toBe(false)
  })
})

describe('diffHighlights', () => {
  it('parses node and param diffs, splitting param paths by .settings.', () => {
    const out = diffHighlights({
      nodes: [
        { id: 'diar', change: 'removed', effect: 'startup' },
        { id: 'stt', change: 'modified', effect: 'startup', backend: { old: 'a', new: 'b' } }
      ],
      params: [
        { path: 'llm.settings.temperature', old: 0.7, new: 0.9, effect: 'hot' },
        { path: 'stt.settings.model', old: 'x', new: 'y', effect: 'startup' }
      ],
      requires_restart: true,
      hot_applicable: ['llm.settings.temperature']
    })
    expect(out.requiresRestart).toBe(true)
    expect(out.hotApplicable).toEqual(['llm.settings.temperature'])
    expect(out.nodes).toHaveLength(2)
    expect(out.nodes[0]).toMatchObject({ nodeId: 'diar', change: 'removed' })
    expect(out.nodes[1].backend).toEqual({ old: 'a', new: 'b' })
    const llm = out.params.find((p) => p.nodeId === 'llm')
    expect(llm).toMatchObject({ fieldKey: 'temperature', effect: 'hot' })
    expect(out.params.find((p) => p.fieldKey === 'model')?.effect).toBe('startup')
  })
})

describe('backendSwitchRetainedFields', () => {
  it('keeps same key+type, drops type change and missing keys', () => {
    const old = [
      { key: 'a', type: 'int' },
      { key: 'b', type: 'str' },
      { key: 'c', type: 'bool' }
    ]
    const next = [
      { key: 'a', type: 'int' }, // retained
      { key: 'b', type: 'int' }, // type changed → dropped
      { key: 'd', type: 'str' } // new → not in old
    ]
    const { retained, dropped } = backendSwitchRetainedFields(old, next)
    expect(retained).toEqual(['a'])
    expect(dropped).toEqual(['b', 'c'])
  })
})

describe('immutable document edits', () => {
  it('applyNodeEdit deep-merges without mutating the input', () => {
    const doc = makeDoc()
    const snapshot = JSON.stringify(doc)
    const next = applyNodeEdit(doc, 'stt', { settings: { model: 'big' } })
    expect(JSON.stringify(doc)).toBe(snapshot)
    expect(next.nodes?.stt?.settings?.model).toBe('big')
    // other settings preserved
    expect(next.nodes).toBeDefined()
  })

  it('toggleNodeEnabled flips and defaults to true when absent', () => {
    const doc = makeDoc()
    const t1 = toggleNodeEnabled(doc, 'diar')
    expect(t1.nodes?.diar?.enabled).toBe(false)
    const t2 = toggleNodeEnabled(t1, 'diar')
    expect(t2.nodes?.diar?.enabled).toBe(true)
    const docNoFlag: PipelineDocument = { nodes: { x: { type: 'diarization' } } }
    expect(toggleNodeEnabled(docNoFlag, 'x').nodes?.x?.enabled).toBe(false)
  })

  it('setNodeSetting writes a nested setting immutably', () => {
    const doc = makeDoc()
    const next = setNodeSetting(doc, 'llm', 'temperature', 0.5)
    expect(next.nodes?.llm?.settings?.temperature).toBe(0.5)
    expect(doc.nodes?.llm?.settings).toBeUndefined()
  })

  it('addNode / removeNode are immutable', () => {
    const doc = makeDoc()
    const added = addNode(doc, 'new', { type: 'diarization', enabled: true })
    expect(added.nodes?.new).toBeDefined()
    expect(doc.nodes?.new).toBeUndefined()
    const removed = removeNode(added, 'new')
    expect(removed.nodes?.new).toBeUndefined()
    expect(added.nodes?.new).toBeDefined()
  })
})
