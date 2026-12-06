import { describe, expect, it } from 'vitest'

import type { TemplateBindings, TemplateSummary } from '@/features/pipeline/api/pipelineManage'
import type { PipelineDocument } from '@/features/pipeline/model/types'
import {
  attachedNodes,
  blockRole,
  coerce,
  countCtxOff,
  defaultDoc,
  displayVal,
  docShapeOk,
  filterTemplates,
  firstPipelineName,
  groupGlobals,
  isEnvValue,
  jsonEqual,
  kpiSummary,
  pathGet,
  pathSet,
  stageMap,
  suggestNodeId,
  syncBindingsToDoc,
  targetLabel
} from './pipeline-template.viewmodel'

function tpl(partial: Partial<TemplateSummary>): TemplateSummary {
  return {
    id: 1,
    name: 't',
    description: '',
    schemaVersion: 2,
    nodeCount: 4,
    revision: 1,
    usage: { referencedVersions: 0, profiles: [], machineCount: 0, lastPublishedAt: null },
    createdAt: null,
    updatedAt: null,
    ...partial
  }
}

function bindings(partial: Partial<TemplateBindings>): TemplateBindings {
  return {
    revision: 1,
    scene: null,
    models: [],
    services: [],
    globals: [],
    vram: { totalGb: 0, budgetGb: 80 },
    offCount: 0,
    ...partial
  }
}

describe('pipeline-template.viewmodel', () => {
  it('pathGet/pathSet：* 解析为首个 pipeline 键', () => {
    const doc = defaultDoc()
    expect(firstPipelineName(doc)).toBe('prod')
    expect(pathGet(doc, ['pipelines', '*', 'num_pipelines'])).toBe(1)
    pathSet(doc, ['pipelines', '*', 'options', 'device'], 'cuda')
    expect(pathGet(doc, ['pipelines', '*', 'options', 'device'])).toBe('cuda')
    expect((doc.pipelines?.prod?.options as Record<string, unknown>).device).toBe('cuda')
  })

  it('pathSet：缺失中间层自动建对象；无 pipeline 时 * 路径不写入', () => {
    const doc: PipelineDocument = { schema_version: 2, blocks: {}, nodes: {}, pipelines: {} }
    pathSet(doc, ['runtime', 'server', 'port'], 9000)
    expect(pathGet(doc, ['runtime', 'server', 'port'])).toBe(9000)
    pathSet(doc, ['pipelines', '*', 'num_pipelines'], 3)
    expect(doc.pipelines).toEqual({})
  })

  it('coerce：int/float/bool/空串', () => {
    expect(coerce('42', 'int')).toBe(42)
    expect(coerce('0.5', 'float')).toBe(0.5)
    expect(coerce('true', 'bool')).toBe(true)
    expect(coerce('false', 'bool')).toBe(false)
    expect(coerce('', 'int')).toBeNull()
    expect(coerce('zh', 'string')).toBe('zh')
    expect(coerce('abc', 'int')).toBe('abc')
  })

  it('displayVal / isEnvValue', () => {
    expect(displayVal(null)).toBe('—')
    expect(displayVal(undefined)).toBe('—')
    expect(displayVal({ env: 'GPUSTACK_MODEL' })).toBe('{env:GPUSTACK_MODEL}')
    expect(displayVal(false)).toBe('false')
    expect(isEnvValue({ env: 'X' })).toBe(true)
    expect(isEnvValue({ env: 'X', other: 1 })).toBe(false)
    expect(isEnvValue('x')).toBe(false)
  })

  it('stageMap / blockRole / targetLabel / attachedNodes', () => {
    const doc = defaultDoc()
    doc.nodes = {
      visemes: { type: 'lipsync', enabled: true, attach: { node: 'tts', point: 'inline_post' } },
      offNode: { type: 'frame_extractor', enabled: false, attach: { node: 'vad', point: 'post' } }
    }
    expect(stageMap(doc)).toEqual({ vad: 'vad', stt: 'stt', llm: 'llm', tts: 'tts' })
    expect(blockRole(doc, 'tts')).toBe('tts')
    expect(blockRole(doc, 'nope')).toBe('')
    expect(targetLabel(doc, '@process')).toBe('@process')
    expect(targetLabel(doc, 'vad')).toBe('vad · vad')
    expect(targetLabel(doc, 'visemes')).toBe('visemes · lipsync')
    expect(attachedNodes(doc, 'tts')).toEqual([{ id: 'visemes', type: 'lipsync', enabled: true }])
    expect(attachedNodes(doc, 'vad')[0].enabled).toBe(false)
  })

  it('suggestNodeId：单例冲突加序号', () => {
    const doc = defaultDoc()
    expect(suggestNodeId('lipsync', doc)).toBe('lipsync')
    doc.nodes = { lipsync: { type: 'lipsync' } }
    expect(suggestNodeId('lipsync', doc)).toBe('lipsync_2')
    doc.nodes.lipsync_2 = { type: 'lipsync' }
    expect(suggestNodeId('lipsync', doc)).toBe('lipsync_3')
  })

  it('filterTemplates：场景 + 关键词', () => {
    const rows = [
      tpl({ id: 1, name: 'Meeting baseline', scene: 'meeting' }),
      tpl({ id: 2, name: 'Edge', description: 'low latency', scene: 'edge' })
    ]
    expect(filterTemplates(rows, '', 'all').map((r) => r.id)).toEqual([1, 2])
    expect(filterTemplates(rows, '', 'edge').map((r) => r.id)).toEqual([2])
    expect(filterTemplates(rows, 'LATENCY', 'all').map((r) => r.id)).toEqual([2])
    expect(filterTemplates(rows, 'none', 'all')).toEqual([])
  })

  it('kpiSummary：聚合绑定与偏离', () => {
    const rows = [tpl({ id: 1, scene: 'meeting' }), tpl({ id: 2, scene: 'meeting' }), tpl({ id: 3, scene: 'edge' })]
    const map: Record<number, TemplateBindings> = {
      1: bindings({
        models: [
          { blockId: 'vad', kind: 'vad', backend: 'silero', backendKey: 'vad.silero', modelId: null, card: null, params: {}, recommended: {}, reason: 'default', fields: [], offCount: 1 },
          { blockId: 'stt', kind: 'stt', backend: 'sense-voice', backendKey: 'stt.sense-voice', modelId: 'm1', card: null, params: {}, recommended: {}, reason: 'default', fields: [], offCount: 0 }
        ],
        services: [
          { target: '@process', serviceId: 's1', service: null, params: {}, recommended: {}, reason: 'default', offCount: 2, candidates: [] }
        ],
        offCount: 3
      }),
      2: bindings({ offCount: 4 })
    }
    expect(kpiSummary(rows, map)).toEqual({ templates: 3, scenes: 2, models: 1, services: 1, drift: 7 })
  })

  it('countCtxOff：按 ctx 汇总偏离', () => {
    const b = bindings({
      models: [
        { blockId: 'vad', kind: 'vad', backend: 'silero', backendKey: 'vad.silero', modelId: null, card: null, params: {}, recommended: {}, reason: 'default', fields: [], offCount: 2 },
        { blockId: 'stt', kind: 'stt', backend: 'x', backendKey: 'stt.x', modelId: null, card: null, params: {}, recommended: {}, reason: 'default', fields: [], offCount: 3 }
      ],
      services: [
        { target: 'vad', serviceId: 's', service: null, params: {}, recommended: {}, reason: 'default', offCount: 1, candidates: [] }
      ],
      globals: [
        { key: 'log_level', group: 'process', path: ['runtime', 'log_level'], type: 'string', choices: null, default: 'info', recommended: 'info', current: 'debug', effect: 'process', compute: false, off: true },
        { key: 'port', group: 'server', path: ['runtime', 'server', 'port'], type: 'int', choices: null, default: 8765, recommended: 8765, current: 8765, effect: 'process', compute: false, off: false }
      ]
    })
    expect(countCtxOff(b, 'model:*')).toBe(5)
    expect(countCtxOff(b, 'model:vad')).toBe(2)
    expect(countCtxOff(b, 'service:*')).toBe(1)
    expect(countCtxOff(b, 'service:vad')).toBe(1)
    expect(countCtxOff(b, 'global:*')).toBe(1)
    expect(countCtxOff(null, 'model:*')).toBe(0)
  })

  it('syncBindingsToDoc：模型 params 与全局 current 回写', () => {
    const doc = defaultDoc()
    const b = bindings({
      models: [
        { blockId: 'vad', kind: 'vad', backend: 'silero', backendKey: 'vad.silero', modelId: null, card: null, params: { min_silence_ms: 450 }, recommended: {}, reason: 'default', fields: [], offCount: 0 }
      ],
      globals: [
        { key: 'log_level', group: 'process', path: ['runtime', 'log_level'], type: 'string', choices: null, default: 'info', recommended: 'info', current: 'warning', effect: 'process', compute: false, off: true },
        { key: 'num_pipelines', group: 'instances', path: ['pipelines', '*', 'num_pipelines'], type: 'int', choices: null, default: 1, recommended: 2, current: 2, effect: 'process', compute: true, off: false }
      ]
    })
    const next = syncBindingsToDoc(doc, b)
    expect(next.blocks?.vad?.settings).toEqual({ min_silence_ms: 450 })
    expect(pathGet(next, ['runtime', 'log_level'])).toBe('warning')
    expect(pathGet(next, ['pipelines', '*', 'num_pipelines'])).toBe(2)
    // 原 doc 不被修改
    expect(doc.blocks?.vad?.settings).toEqual({ min_silence_ms: 700, thresh: 0.5 })
  })

  it('groupGlobals：按目录顺序分区', () => {
    const g = (key: string, group: 'process' | 'server') => ({
      key, group, path: [key], type: 'string' as const, choices: null,
      default: null, recommended: null, current: null, effect: 'process' as const, compute: false, off: false
    })
    const groups = groupGlobals([g('port', 'server'), g('log_level', 'process')])
    expect(groups.map((x) => x.group)).toEqual(['process', 'server'])
  })

  it('defaultDoc / docShapeOk / jsonEqual', () => {
    const doc = defaultDoc()
    expect(doc.schema_version).toBe(2)
    expect(docShapeOk(doc)).toBe(true)
    expect(docShapeOk({ blocks: {} })).toBe(false)
    expect(docShapeOk(null)).toBe(false)
    expect(jsonEqual({ a: 1 }, { a: 1 })).toBe(true)
    expect(jsonEqual({ env: 'X' }, { env: 'Y' })).toBe(false)
  })
})