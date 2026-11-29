import type { ServiceRow } from '@/api/services'

export interface DetailRow {
  label: string
  value: string
}

export function serviceDetail(row: ServiceRow | null): DetailRow[] {
  if (!row) return []
  return [
    { label: 'serviceId', value: row.serviceId },
    { label: 'machineId', value: row.machineId || '—' },
    { label: 'kind', value: row.kind },
    { label: 'engine', value: row.engine || '—' },
    { label: 'port', value: row.port == null ? '—' : String(row.port) },
    { label: 'state', value: row.state },
    { label: 'modelCardId', value: row.modelCardId || '—' }
  ]
}

export function serviceOptions(rows: ServiceRow[]): Array<{ value: string; label: string }> {
  return rows.map((row) => ({ value: row.serviceId, label: `${row.serviceId} · ${row.state}` }))
}
