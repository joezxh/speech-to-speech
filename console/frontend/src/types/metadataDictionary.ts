/** 模型能力元数据字典类别：音色 / 语言 / 情感 / 方言 / 语速。 */
export type MetadataCategory = 'voice' | 'language' | 'emotion' | 'dialect' | 'speed'

export type MetadataLocale = 'zh-CN' | 'en-US'

export interface MetadataOption {
  code: string
  label: string
  sortOrder: number
}

export interface MetadataDictionaryData {
  locale: MetadataLocale
  groups: Partial<Record<MetadataCategory, MetadataOption[]>>
}

/** 管理端列表/详情行（后端 row_to_json 的 camelCase 契约）。 */
export interface MetadataDictionaryRow {
  id: number
  category: MetadataCategory
  code: string
  locale: MetadataLocale
  /** 所属模型 ID；空串表示通用条目（适用于所有模型）。 */
  modelId: string
  label: string
  sortOrder: number
  enabled: boolean
  description: string | null
  createdAt: string | null
  updatedAt: string | null
  isDeleted: boolean
}

/** 新增/编辑提交字段；更新时只传变更项。 */
export interface MetadataDictionaryWrite {
  category: MetadataCategory
  code: string
  locale: MetadataLocale
  modelId: string
  label: string
  sortOrder: number
  enabled: boolean
  description?: string | null
}

export type MetadataDictionaryPatch = Partial<MetadataDictionaryWrite>

export interface MetadataDictionaryListQuery {
  category?: MetadataCategory
  locale?: MetadataLocale
  /** 模型 ID；空串表示只看通用条目，undefined 表示不过滤。 */
  modelId?: string
  q?: string
  includeDeleted?: boolean
  page?: number
  pageSize?: number
}
