// views/settings.viewmodel.ts — 设置页的纯函数（可测，不碰网络与 DOM）。
import type { FrontField, FrontSettingValue } from '@/api/settings'
import type { MachineParamRow } from '@/api/machineConfig'

/** 实时值只需要机器行里的三列。 */
export type ParamRow = Pick<MachineParamRow, 'key' | 'actual' | 'expected'>

/** 表单初值：已存值优先，缺的回落字段默认值。 */
export function initialValues(
  fields: FrontField[],
  values: Record<string, FrontSettingValue>
): Record<string, FrontSettingValue> {
  const out: Record<string, FrontSettingValue> = {}
  for (const field of fields) out[field.key] = values[field.key] ?? field.default
  return out
}

/** 按所选机器的平台过滤字段（原型 `renderSettings` 的 platform 过滤）。 */
export function visibleFields(fields: FrontField[], platform: string): FrontField[] {
  return fields.filter((field) => !field.platform.length || field.platform.includes(platform || 'gpu'))
}

/** 音色下拉：只留 ready 的音色 id。 */
export function voiceOptions(voices: Array<{ id: string; status: string }>): string[] {
  return voices.filter((voice) => voice.status === 'ready').map((voice) => voice.id)
}

/** 提示词长度上限（与后端 front_setting_catalog.TEXTAREA_MAX 一致）。 */
export const TEXTAREA_MAX = 2000

/**
 * 任一 textarea 字段超长就拦下。
 *
 * 后端会 400，但 api/client 的拦截器只保留机器码、丢掉服务端的具体文案，
 * 所以超长提示必须在拦在本地，否则用户只看到笼统的「请求不合法」。
 */
export function overTextareaLimit(
  fields: FrontField[],
  values: Record<string, FrontSettingValue>
): boolean {
  return fields.some(
    (field) =>
      field.type === 'textarea' &&
      String(values[field.key] ?? '').length > TEXTAREA_MAX
  )
}

/** 实时值：机器实际值 → 机器期望值 → 已存设置 → 默认值。 */
export function liveValue(
  field: FrontField,
  rows: ParamRow[],
  saved: FrontSettingValue
): FrontSettingValue {
  const suffix = field.catalogKey.split('.').pop() ?? field.catalogKey
  const row =
    rows.find((item) => item.key === field.catalogKey) ??
    rows.find((item) => item.key === suffix || item.key.endsWith(`.${suffix}`))
  const actual = row?.actual ?? row?.expected
  if (actual !== undefined && actual !== null && actual !== '') return actual
  return saved
}