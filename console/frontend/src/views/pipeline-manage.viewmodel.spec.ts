import { describe, expect, it } from 'vitest'

import {
  buildManageTabs,
  mapPipelineRows,
  mapTemplateRows,
  mapValidation,
  templateDeletable,
  toEditorQuery,
  type PipelineRowSummary,
  type TemplateSummary
} from './pipeline-manage.viewmodel'

describe('pipeline-manage.viewmodel', () => {
  it('buildManageTabs 双 Tab（管线/模板）', () => {
    const tabs = buildManageTabs((key) => key)
    expect(tabs.map((x) => x.key)).toEqual(['pipelines', 'templates'])
    expect(tabs[0].label).toBe('pipelineManage.tabs.pipelines')
  })

  it('mapPipelineRows：发布状态/来源模板映射', () => {
    const row = {
      id: 1,
      name: 'prod',
      profile: 'prod',
      isTemplate: false,
      templateId: 3,
      schemaVersion: 2,
      revision: 7,
      nodeCount: 5,
      published: { version: 12, status: 'live', createdAt: '2026-11-28T10:00:00Z' },
      machineCount: 4,
      updatedAt: null
    } as unknown as PipelineRowSummary
    const [vm] = mapPipelineRows([row])
    expect(vm.statusKey).toBe('pipelineManage.published.live')
    expect(vm.sourceKind).toBe('template')

    const [never] = mapPipelineRows([
      { ...row, published: null, templateId: null } as unknown as PipelineRowSummary
    ])
    expect(never.statusKey).toBe(null)
    expect(never.sourceKind).toBe('direct')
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
      mapTemplateRows([{ ...base, usage: { ...base.usage, referencedVersions: 0 } }])[0].usageKind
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
    expect(templateDeletable(mapTemplateRows([{ ...base, usage: { ...base.usage, referencedVersions: 0 } }])[0])).toBe(true)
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
