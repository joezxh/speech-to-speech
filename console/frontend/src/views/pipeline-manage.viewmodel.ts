/**
 * 管线管理页 viewmodel（设计 2026-12-01 §5.2/§5.3）。
 * 纯函数，vitest 直测；组件只做装载与事件。
 */
import type {
  PipelineRowSummary,
  TemplateSummary,
  TemplateValidateResponse
} from '@/features/pipeline/api/pipelineManage'

// 类型再导出：spec 与组件统一从 viewmodel 取行类型。
export type { PipelineRowSummary, TemplateSummary }

export type PipelineTab = 'pipelines' | 'templates'

export interface PipelineRowVm extends PipelineRowSummary {
  statusKey: string | null // plm.published.{status} / null=从未发布
  sourceKind: 'template' | 'direct' | null
}

export interface TemplateRowVm extends TemplateSummary {
  usageKind: 'none' | 'referenced'
}

export function buildManageTabs(t: (key: string) => string): Array<{ key: PipelineTab; label: string }> {
  return [
    { key: 'pipelines', label: t('pipelineManage.tabs.pipelines') },
    { key: 'templates', label: t('pipelineManage.tabs.templates') }
  ]
}

export function mapPipelineRows(rows: PipelineRowSummary[]): PipelineRowVm[] {
  return rows.map((r) => ({
    ...r,
    statusKey: r.published ? `pipelineManage.published.${r.published.status}` : null,
    sourceKind: r.templateId ? 'template' : r.templateId === null ? 'direct' : null
  }))
}

export function mapTemplateRows(rows: TemplateSummary[]): TemplateRowVm[] {
  return rows.map((r) => ({
    ...r,
    usageKind: r.usage.referencedVersions > 0 ? 'referenced' : 'none'
  }))
}

/** 行点击 → 编辑器路由 query（Task 10 编辑页按 pipeline_id 定位）。 */
export function toEditorQuery(row: { id: number; profile: string | null; isTemplate: boolean }): Record<string, string> {
  const q: Record<string, string> = { pipeline_id: String(row.id) }
  if (!row.isTemplate && row.profile) q.profile = row.profile
  return q
}

/** 校验结果 → 展示模型（降级标注 structural）。 */
export function mapValidation(result: TemplateValidateResponse): {
  ok: boolean
  modeKey: string
  structural: boolean
  errors: number
  warnings: number
} {
  const errors = result.diagnostics.filter((d) => d.level === 'error').length
  const warnings = result.diagnostics.length - errors
  return {
    ok: result.ok,
    modeKey: `pipelineManage.validate.mode.${result.mode}`,
    structural: result.mode === 'structural',
    errors,
    warnings
  }
}

/** 已发布版本引用（status 任意）都阻断删除（从严口径）。 */
export function templateDeletable(row: TemplateRowVm): boolean {
  return row.usageKind === 'none'
}
