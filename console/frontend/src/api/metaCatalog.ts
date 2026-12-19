import { api } from './client'
import type {
  ParametersEntry,
  MetaCatalogListQuery,
  MetaCatalogListResponse,
  MetaCatalogSource,
} from '@/types/metaCatalog'

function toQuery(query: MetaCatalogListQuery): string {
  const params = new URLSearchParams()
  params.set('source', query.source)
  for (const [key, value] of Object.entries(query)) {
    if (key === 'source' || value === undefined || value === null || value === '') continue
    params.set(key, String(value))
  }
  return `?${params.toString()}`
}

export const metaCatalogApi = {
  list: <T = ParametersEntry>(query: MetaCatalogListQuery) =>
    api.get<MetaCatalogListResponse<T>>(`/meta-catalog/entries${toQuery(query)}`),

  get: <T = ParametersEntry>(source: MetaCatalogSource, id: number) =>
    api.get<T>(`/meta-catalog/entries/${id}?source=${source}`),

  create: <T = ParametersEntry>(source: MetaCatalogSource, body: Record<string, unknown>) =>
    api.post<T>(`/meta-catalog/entries?source=${source}`, body),

  update: <T = ParametersEntry>(
    source: MetaCatalogSource,
    id: number,
    body: Record<string, unknown>,
  ) => api.put<T>(`/meta-catalog/entries/${id}?source=${source}`, body),

  remove: (source: MetaCatalogSource, id: number) =>
    api.delete<{ id: number; is_deleted: boolean }>(`/meta-catalog/entries/${id}?source=${source}`),

  restore: <T = ParametersEntry>(source: MetaCatalogSource, id: number) =>
    api.post<T>(`/meta-catalog/entries/${id}/restore?source=${source}`, {}),

  exportYaml: (source?: MetaCatalogSource) =>
    api.get<string>(`/meta-catalog/export${source ? `?source=${source}` : ''}`),
}
