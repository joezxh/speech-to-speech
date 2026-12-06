/**
 * 管线管理页 viewmodel（设计 2026-12-01 §5.2/§5.3）。
 * 纯函数，vitest 直测；组件只做装载与事件。
 */
import type {
  PipelineRowSummary,
  TemplateSummary,
  TemplateValidateResponse
} from '@/features/pipeline/api/pipelineManage'

import type { MachinePipelineOverview } from '@/api/machines'

// 类型再导出：spec 与组件统一从 viewmodel 取行类型。
export type { PipelineRowSummary, TemplateSummary, MachinePipelineOverview }

export type PipelineTab = 'pipelines' | 'templates'

/** 快照四态：与后端 machine_relation_status.PipelineCompare 一一对应。 */
export type PipelineSnapshotState = 'match' | 'drift' | 'offline' | 'unknown'

/** 参数生效方式：hot=热更新，restart=重启，unknown=目录未标注。 */
export type ParamEffectTone = 'hot' | 'restart' | 'unknown'

export interface PipelineRowVm extends PipelineRowSummary {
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
    sourceKind: r.templateId ? 'template' : r.templateId === null ? 'direct' : null
  }))
}

export function mapTemplateRows(rows: TemplateSummary[]): TemplateRowVm[] {
  return rows.map((r) => ({
    ...r,
    usageKind: r.usage.profiles.length > 0 ? 'referenced' : 'none'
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

/** 左列表搜索：名称 + profile，大小写不敏感；空白查询返回全部。 */
export function filterPipelineRows(rows: PipelineRowVm[], q: string): PipelineRowVm[] {
  const needle = q.trim().toLowerCase()
  if (!needle) return rows
  return rows.filter(
    (row) =>
      row.name.toLowerCase().includes(needle) ||
      (row.profile ?? '').toLowerCase().includes(needle)
  )
}

/** 快照四态聚合：offline > drift > match > unknown；空列表未知，绝不伪装正常。 */
export function aggregateSnapshot(states: PipelineSnapshotState[]): PipelineSnapshotState {
  if (states.includes('offline')) return 'offline'
  if (states.includes('drift')) return 'drift'
  if (states.includes('match')) return 'match'
  return 'unknown'
}

/** 工作台 KPI：行数（全局）/ 机器与漂移（选中行归属）/ 草稿是否待处理。 */
export function pipelineKpis(
  rows: PipelineRowVm[],
  overs: MachinePipelineOverview[],
  selectedId: number | null,
  dirty: boolean
): { rows: number; machines: number; drift: number; pending: number } {
  const scoped = selectedId === null ? [] : overs.filter((over) => over.pipeline.pipelineId === selectedId)
  return {
    rows: rows.length,
    machines: scoped.length,
    drift: scoped.filter((over) => over.snapshotCompare === 'drift').length,
    pending: dirty ? 1 : 0
  }
}

/** 参数生效方式 → UI tone；目录未标注时显式 unknown，不猜"重启"。 */
export function effectTone(effect: string): ParamEffectTone {
  const value = effect.toLowerCase()
  if (value === 'hot') return 'hot'
  if (['process', 'pipeline', 'start', 'container', 'restart'].includes(value)) return 'restart'
  return 'unknown'
}
