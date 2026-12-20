/**
 * 管线模板共用 viewmodel：模板行映射、编辑器 query 与删除守卫。
 * 纯函数，vitest 直测；「模板管理 · 管线模板」Tab 与管线设置页共用。
 */
import type {
  PipelineRowSummary,
  TemplateSummary
} from '@/features/pipeline/api/pipelineManage'

import type { MachinePipelineOverview } from '@/api/machines'

// 类型再导出：spec 与组件统一从 viewmodel 取行类型。
export type { PipelineRowSummary, TemplateSummary, MachinePipelineOverview }

export interface PipelineRowVm extends PipelineRowSummary {
  sourceKind: 'template' | 'direct' | null
}

export interface TemplateRowVm extends TemplateSummary {
  usageKind: 'none' | 'referenced'
}

export function mapPipelineRows(rows: PipelineRowSummary[]): PipelineRowVm[] {
  return rows.map((r) => ({
    ...r,
    sourceKind: r.templateId ? 'template' : r.templateId === null ? 'direct' : null
  }))
}

export function mapTemplateRows(rows: TemplateSummary[]): TemplateRowVm[] {
  return rows.map((r) => ({
    ...r,
    usageKind: r.usage.profiles.length > 0 ? 'referenced' : 'none'
  }))
}

/** 行点击 → 编辑器路由 query：模板行只带 pipeline_id，非模板行带 profile。 */
export function toEditorQuery(row: { id: number; profile: string | null; isTemplate: boolean }): Record<string, string> {
  const q: Record<string, string> = { pipeline_id: String(row.id) }
  if (!row.isTemplate && row.profile) q.profile = row.profile
  return q
}

/** 已发布版本引用（status 任意）都阻断删除（从严口径）。 */
export function templateDeletable(row: TemplateRowVm): boolean {
  return row.usageKind === 'none'
}
