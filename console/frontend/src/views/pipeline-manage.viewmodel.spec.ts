import { describe, expect, it } from 'vitest'

import {
  mapPipelineRows,
  mapTemplateRows,
  templateDeletable,
  toEditorQuery,
  type PipelineRowSummary,
  type TemplateSummary
} from './pipeline-manage.viewmodel'

describe('pipeline-manage.viewmodel', () => {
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
})
