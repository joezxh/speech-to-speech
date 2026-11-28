// utils/hotParams.ts — 对话态热更的白名单判定与下发 patch 组装。
// 白名单与后端 hot_update_service.WHITELIST 同源维护：instructions、extensions、
// audio.input.turn_detection、audio.input.transcription.language。字段目录本身
// （哪些字段、patch 路径、别名消歧）已移到后端 front_setting_catalog —— 前端只消费。

/** 与后端 prune 同构的路径判定：先切路径，再逐级对白名单树放行。 */
const WHITELIST: Record<string, unknown> = {
  instructions: null,
  extensions: null,
  audio: { input: { turn_detection: null, transcription: { language: null } } }
}

export function isHotPath(patch: string): boolean {
  // 叶子为 null 的含义与后端 _walk 一致：该子树整体放行（任意下级路径都算热更）。
  let node: unknown = WHITELIST
  for (const part of patch.split('.')) {
    if (node === null) return true
    if (node && typeof node === 'object' && part in (node as Record<string, unknown>)) {
      node = (node as Record<string, unknown>)[part]
    } else {
      return false
    }
  }
  // 路径必须落在 null 叶子上（整子树放行）；落在中间分支（如 transcription）不算合法终点。
  return node === null
}

/** 机器配置行里按目录键后缀匹配实际值（键可能是 vad.min_silence_ms 或 min_silence_ms）。 */
export function actualForParam(rows: Array<{ key: string; actual: string | null }>, catalogKey: string): string | null {
  const suffix = catalogKey.split('.').pop() ?? catalogKey
  const row =
    rows.find((item) => item.key === catalogKey) ??
    rows.find((item) => item.key.endsWith(`.${suffix}`) || item.key === suffix)
  return row?.actual ?? null
}

/** 下发用的字段形状：只需要 key 与 patch。 */
export interface HotFieldLike {
  key: string
  patch: string
  /** 同一条 patch 上的优先者（别名消歧）。 */
  patchOwner: string
}

/**
 * 把若干 (参数名, 值) 组装成 session.update 形状的 patch。
 *
 * - 不在白名单里的字段进 `rejected`（保存可以，推送不行）。
 * - 同一条 patch 上有多个字段时，值非空且靠前（目录顺序）的那个生效，
 *   其它被覆盖的 key 进 `overridden`（提示用，不丢数据）。
 */
export function buildSessionPatch(
  fields: HotFieldLike[],
  values: Record<string, string | number | boolean>
): { patch: Record<string, unknown>; rejected: string[]; overridden: string[] } {
  const patch: Record<string, unknown> = {}
  const rejected: string[] = []
  const overridden: string[] = []
  const byPath = new Map<string, HotFieldLike[]>()
  for (const field of fields) {
    if (!isHotPath(field.patch)) {
      rejected.push(field.key)
      continue
    }
    const bucket = byPath.get(field.patch) ?? []
    bucket.push(field)
    byPath.set(field.patch, bucket)
  }
  for (const [path, bucket] of byPath) {
    const parts = path.split('.')
    let chosen: { key: string; value: string | number | boolean } | null = null
    for (const field of bucket) {
      const raw = values[field.key]
      const text = raw === undefined || raw === null ? '' : String(raw)
      if (!text) continue
      if (chosen === null) chosen = { key: field.key, value: raw as string | number | boolean }
      else overridden.push(field.key)
    }
    if (chosen === null) continue
    let node = patch as Record<string, unknown>
    for (let index = 0; index < parts.length; index += 1) {
      const part = parts[index]
      if (index === parts.length - 1) node[part] = chosen.value
      else {
        if (typeof node[part] !== 'object' || node[part] === null) node[part] = {}
        node = node[part] as Record<string, unknown>
      }
    }
  }
  return { patch, rejected, overridden }
}