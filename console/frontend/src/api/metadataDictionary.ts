import { api } from './client'
import type { Page } from '@/types/api'
import type {
  MetadataCategory,
  MetadataDictionaryData,
  MetadataDictionaryListQuery,
  MetadataDictionaryPatch,
  MetadataDictionaryRow,
  MetadataDictionaryWrite,
  MetadataLocale,
} from '@/types/metadataDictionary'

/** 模型能力元数据字典（只读下拉）：一次拉取全部类别，按 locale 取展示名。 */
function list(locale: MetadataLocale = 'zh-CN', category?: MetadataCategory, modelId?: string) {
  const params = new URLSearchParams({ locale })
  if (category) params.set('category', category)
  if (modelId !== undefined) params.set('model_id', modelId)
  return api.get<MetadataDictionaryData>(`/metadata-dictionary?${params.toString()}`)
}

/** 管理端分页列表（服务端分页）。 */
function listPage(query: MetadataDictionaryListQuery = {}) {
  const params = new URLSearchParams()
  if (query.category) params.set('category', query.category)
  if (query.locale) params.set('locale', query.locale)
  if (query.modelId !== undefined) params.set('model_id', query.modelId)
  if (query.q) params.set('q', query.q)
  if (query.includeDeleted) params.set('include_deleted', 'true')
  params.set('page', String(query.page ?? 1))
  params.set('page_size', String(query.pageSize ?? 20))
  return api.get<Page<MetadataDictionaryRow>>(`/metadata-dictionary/entries?${params.toString()}`)
}

function get(id: number) {
  return api.get<MetadataDictionaryRow>(`/metadata-dictionary/entries/${id}`)
}

function create(body: MetadataDictionaryWrite) {
  return api.post<MetadataDictionaryRow>('/metadata-dictionary/entries', body)
}

function update(id: number, body: MetadataDictionaryPatch) {
  return api.put<MetadataDictionaryRow>(`/metadata-dictionary/entries/${id}`, body)
}

function remove(id: number) {
  return api.delete<{ id: number; isDeleted: boolean }>(`/metadata-dictionary/entries/${id}`)
}

export const metadataDictionaryApi = { list, listPage, get, create, update, remove }
