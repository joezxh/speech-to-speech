import type { ModelCard, SyncResult } from '@/api/models'

export interface ModelFilter {
  kind: string
  search: string
}

export function filterModels(rows: ModelCard[], filter: ModelFilter): ModelCard[] {
  const term = filter.search.trim().toLowerCase()
  return rows.filter(
    (row) =>
      (!filter.kind || row.kind === filter.kind) &&
      (!term || `${row.name} ${row.modelId} ${row.provider}`.toLowerCase().includes(term))
  )
}

export function modelOptions(rows: ModelCard[]): Array<{ value: string; label: string }> {
  return rows.map((row) => ({ value: row.modelId, label: `${row.name} · ${row.version}` }))
}

export function syncSummary(result: SyncResult | null): string {
  if (!result) return ''
  const { added, removed, changed, drift, degraded } = result.summary
  return [
    `+${added.length}`,
    `-${removed.length}`,
    `~${changed.length}`,
    `drift ${drift.length}`,
    `degraded ${degraded.length}`,
    result.ok ? '' : 'partial'
  ]
    .filter(Boolean)
    .join(' · ')
}
