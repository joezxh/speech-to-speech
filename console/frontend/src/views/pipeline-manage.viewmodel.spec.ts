import { describe, expect, it } from 'vitest'

import {
  aggregateSnapshot,
  buildManageTabs,
  effectTone,
  filterPipelineRows,
  mapPipelineRows,
  mapTemplateRows,
  mapValidation,
  pipelineKpis,
  templateDeletable,
  toEditorQuery,
  type MachinePipelineOverview,
  type PipelineRowSummary,
  type PipelineRowVm,
  type TemplateSummary
} from './pipeline-manage.viewmodel'

describe('pipeline-manage.viewmodel', () => {
  it('buildManageTabs 双 Tab（管线/模板）', () => {
    const tabs = buildManageTabs((key) => key)
    expect(tabs.map((x) => x.key)).toEqual(['pipelines', 'templates'])
    expect(tabs[0].label).toBe('pipelineManage.tabs.pipelines')
  })

  it('mapPipelineRows：来源模板映射', () => {
    const row = {
      id: 1,
      name: 'prod',
      profile: 'prod',
      isTemplate: false,
      templateId: 3,
      schemaVersion: 2,
      revision: 7,
      nodeCount: 5,
      published: null,
      machineCount: 4,
      updatedAt: null
    } as unknown as PipelineRowSummary
    const [vm] = mapPipelineRows([row])
    expect(vm.sourceKind).toBe('template')

    const [direct] = mapPipelineRows([
      { ...row, templateId: null } as unknown as PipelineRowSummary
    ])
    expect(direct.sourceKind).toBe('direct')
  })

  it('toEditorQuery：非模板行带 profile，模板行只带 pipeline_id', () => {
    expect(toEditorQuery({ id: 101, profile: 'prod', isTemplate: false })).toEqual({
      pipeline_id: '101',
      profile: 'prod'
    })
    expect(toEditorQuery({ id: 3, profile: null, isTemplate: true })).toEqual({ pipeline_id: '3' })
  })

  it('mapTemplateRows：引用徽标两形态', () => {
    const base = {
      id: 3,
      name: 'tpl',
      description: '',
      schemaVersion: 2,
      nodeCount: 5,
      usage: { referencedVersions: 4, profiles: ['prod'], machineCount: 4, lastPublishedAt: null },
      createdAt: null,
      updatedAt: null
    } as unknown as TemplateSummary
    expect(mapTemplateRows([base])[0].usageKind).toBe('referenced')
    expect(
      mapTemplateRows([{ ...base, usage: { ...base.usage, profiles: [] } }])[0].usageKind
    ).toBe('none')
  })

  it('templateDeletable：任何引用都阻断删除（从严口径）', () => {
    const base = {
      id: 3,
      name: 'tpl',
      description: '',
      schemaVersion: 2,
      nodeCount: 5,
      usage: { referencedVersions: 1, profiles: ['prod'], machineCount: 1, lastPublishedAt: null },
      createdAt: null,
      updatedAt: null
    } as unknown as TemplateSummary
    expect(templateDeletable(mapTemplateRows([base])[0])).toBe(false)
    expect(templateDeletable(mapTemplateRows([{ ...base, usage: { ...base.usage, profiles: [] } }])[0])).toBe(true)
  })

  it('mapValidation：structural 降级标注与错误/警告计数', () => {
    const result = mapValidation({
      ok: false,
      mode: 'structural',
      profileUsed: 'prod',
      diagnostics: [
        { level: 'error', message: 'a' },
        { level: 'error', message: 'b' },
        { level: 'warning', message: 'c' }
      ]
    })
    expect(result.ok).toBe(false)
    expect(result.structural).toBe(true)
    expect(result.modeKey).toBe('pipelineManage.validate.mode.structural')
    expect(result.errors).toBe(2)
    expect(result.warnings).toBe(1)

    const engine = mapValidation({ ok: true, mode: 'engine', profileUsed: 'prod', diagnostics: [] })
    expect(engine.structural).toBe(false)
    expect(engine.ok).toBe(true)
  })
})

describe('pipeline-manage.viewmodel — 管线工作台', () => {
  const rows = [
    { id: 1, name: 'prod-pipe', profile: 'prod' },
    { id: 2, name: 'dev-pipe', profile: 'dev' }
  ] as unknown as PipelineRowVm[]

  it('filterPipelineRows：按名称与 profile 过滤（大小写不敏感）', () => {
    expect(filterPipelineRows(rows, 'PROD').map((r) => r.id)).toEqual([1])
    expect(filterPipelineRows(rows, 'dev').map((r) => r.id)).toEqual([2])
    expect(filterPipelineRows(rows, '  ').map((r) => r.id)).toEqual([1, 2])
    expect(filterPipelineRows(rows, 'missing')).toEqual([])
  })

  it('aggregateSnapshot：offline > drift > match > unknown，空为 unknown', () => {
    expect(aggregateSnapshot(['match', 'drift', 'offline', 'unknown'])).toBe('offline')
    expect(aggregateSnapshot(['unknown', 'match', 'drift'])).toBe('drift')
    expect(aggregateSnapshot(['unknown', 'match'])).toBe('match')
    expect(aggregateSnapshot(['unknown'])).toBe('unknown')
    expect(aggregateSnapshot([])).toBe('unknown')
  })

  it('pipelineKpis：行数/机器数/漂移数/待处理数来自真值', () => {
    const overs = [
      { pipeline: { pipelineId: 1 }, snapshotCompare: 'match' },
      { pipeline: { pipelineId: 1 }, snapshotCompare: 'drift' },
      { pipeline: { pipelineId: 2 }, snapshotCompare: 'offline' }
    ] as unknown as MachinePipelineOverview[]
    expect(pipelineKpis(rows, overs, 1, false)).toEqual({ rows: 2, machines: 2, drift: 1, pending: 0 })
    expect(pipelineKpis(rows, overs, 1, true)).toEqual({ rows: 2, machines: 2, drift: 1, pending: 1 })
  })

  it('pipelineKpis：机器/漂移按选中管线归属，未关联管线的机器不计数', () => {
    const overs = [
      { pipeline: { pipelineId: 1 }, snapshotCompare: 'drift' },
      { pipeline: { pipelineId: null }, snapshotCompare: 'drift' }
    ] as unknown as MachinePipelineOverview[]
    const kpis = pipelineKpis(rows, overs, 1, false)
    expect(kpis.machines).toBe(1)
    expect(kpis.drift).toBe(1)
    expect(pipelineKpis(rows, overs, 2, false).machines).toBe(0)
  })

  it('effectTone：hot 生效与重启生效映射', () => {
    expect(effectTone('hot')).toBe('hot')
    expect(effectTone('process')).toBe('restart')
    expect(effectTone('pipeline')).toBe('restart')
    expect(effectTone('container')).toBe('restart')
    expect(effectTone('unknown')).toBe('unknown')
  })
})
