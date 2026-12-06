import { api } from './client'

/** 前台设置字段目录条目（后端 `front_setting_catalog.FIELD_CATALOG` 的出参）。 */
export interface FrontField {
  key: string
  group: string
  type: 'number' | 'select' | 'textarea' | 'text' | 'switch'
  /** 能否即时下发到活跃会话（后端按热更白名单判定）。 */
  hot: boolean
  /** session.update 的下发路径。 */
  patch: string
  /** 机器配置视图里的目录键（匹配实时值用）。 */
  catalogKey: string
  /** 目录溯源（展示用）。 */
  src: string
  /** 默认值。 */
  default: string | number | boolean
  min: number | null
  max: number | null
  step: number | null
  /** 固定枚举，或 `'voices'`（音色下拉），或 null。 */
  opts: string[] | 'voices' | null
  /** i18n key（根级、嵌套可解析：tpl.* / set.* / settings.f.*）。 */
  labelKey: string
  hintKey: string
  platform: string[]
  /** 同一条 patch 上的优先者（别名消歧）。 */
  patchOwner: string
}

export type FrontSettingValue = string | number | boolean

export interface FrontSettingsSnapshot {
  fields: FrontField[]
  values: Record<string, FrontSettingValue>
  defaults: Record<string, FrontSettingValue>
  updatedAt: string | null
  updatedBy: string | null
}

export interface FrontSettingsUpdate extends FrontSettingsSnapshot {
  /** 真实 ack 成功的键（保存成功不等于生效）。 */
  applied: string[]
  /** 已落库但热更白名单外的键，需随发布重启。 */
  notApplied?: string[]
  /** 共享 patch 路径上被 owner 覆盖的别名键。 */
  overridden?: string[]
  hotUpdateError?: string | null
  hotUpdateHint?: string | null
}

/** 重置只回值与时间戳（没有字段目录，也没有 defaults）。 */
export interface FrontSettingsReset {
  values: Record<string, FrontSettingValue>
  applied: string[]
  updatedAt: string | null
  updatedBy: string | null
}

export const settingsApi = {
  getFront: () => api.get<FrontSettingsSnapshot>('/settings/front'),
  putFront: (values: Record<string, unknown>) =>
    api.put<FrontSettingsUpdate>('/settings/front', { values }),
  resetFront: () => api.post<FrontSettingsReset>('/settings/front/reset')
}