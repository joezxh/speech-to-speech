export type MetaCatalogSource = 'parameters' | 'console'

export interface MetaCatalogEntryBase {
  id: number
  catalog_version: string
  stage: string
  name: string
  key: string
  param_type: string
  default_value: string | null
  choices_json: unknown[]
  is_required: boolean
  source_priority: string[]
  effect: string
  exposure: string
  impact: string
  change_cost: string
  risk: string | null
  source_ref: string
  what: string
  created_at: string
  updated_at: string
  is_deleted: boolean
  deleted_at: string | null
}

export interface ParametersEntry extends MetaCatalogEntryBase {
  backend: string | null
  scope: string
  anchor: string
  product_baseline: unknown | null
}

export interface ConsoleEntry extends MetaCatalogEntryBase {
  env_name: string
  minimum: number | null
  maximum: number | null
}

export interface MetaCatalogListResponse<T> {
  source: MetaCatalogSource
  items: T[]
  total: number
  page: number
  pageSize: number
}

export interface MetaCatalogListQuery {
  source: MetaCatalogSource
  stage?: string
  backend?: string
  exposure?: string
  q?: string
  include_deleted?: boolean
  page?: number
  page_size?: number
}
