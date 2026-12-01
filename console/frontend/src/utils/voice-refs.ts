import { shallowRef } from 'vue'

import { listVoiceBackends } from '@/api/voices'
import type { VoiceBackend, VoiceRow, VoiceSource } from '@/types/voice-library'

export type Values = Record<string, unknown>

export interface Conflict {
  field: string
  with?: string
  reason?: string
}

export type VoiceSlot = 'builtin' | 'clone' | 'design'

/**
 * 运行时注册表派生的音色绑定表（spec §6）。模块级缓存，首次 import 时
 * fire-and-forget 拉取；`shallowRef` 让渲染期的 `bindings()` / `voiceSlot()`
 * 在数据到达后自动重算。缓存为空时所有查找返回 `null`/空，不抛错。
 */
const backendsCache = shallowRef<VoiceBackend[] | null>(null)
let loading: Promise<VoiceBackend[]> | null = null

/** 拉取并缓存 `/voices/backends`；已加载时直接返回，`force` 强制刷新。 */
export async function ensureBackends(force = false): Promise<VoiceBackend[]> {
  if (backendsCache.value && !force) return backendsCache.value
  if (!loading || force) {
    loading = (async () => {
      try {
        const res = await listVoiceBackends()
        backendsCache.value = res?.list ?? []
      } catch {
        // 拉取失败不抛：缓存保持已有值或空数组，调用方拿到 null 优雅降级。
        backendsCache.value = backendsCache.value ?? []
      }
      return backendsCache.value ?? []
    })()
  }
  return loading
}

// 模块加载即触发，页面首次渲染前大概率已就绪；未就绪时绑定控件暂时为空。
void ensureBackends()

function backendRow(backend: string): VoiceBackend | undefined {
  return backendsCache.value?.find((row) => row.backend === backend)
}

/**
 * 某个来源在某个后端上写哪些字段。返回 `null` 表示「该后端不支持该来源 /
 * 缓存尚未加载」——与历史硬编码表的空值语义一致，调用方据此不渲染控件。
 */
export function bindings(source: VoiceSource, backend: string): Record<string, string> | null {
  return backendRow(backend)?.bindings?.[source] ?? null
}

/**
 * 选中音色 → 草稿 patch。`cacheDir` 由调用方从 catalog 的 `qwen3_tts_ref_cache_dir`
 * 取（缺省 `/app/data/voices`），前端不内置绝对路径之外的任何东西。切到 clone 时
 * 顺手清掉的内置 speaker 字段来自注册表 `clearSpeakerOnClone`（§3.11.4 的 4 键形状）。
 */
export function bindPatch(voice: VoiceRow, fields: Record<string, string>, cacheDir: string): Values {
  const base = `${cacheDir.replace(/\/+$/, '')}/${voice.id}`
  switch (voice.source) {
    case 'builtin':
      return { [fields.speaker]: voice.name }
    case 'clone': {
      // 克隆与内置互斥：speaker 必须显式置空，不然旧 speaker 会留着一起下发
      // （§3.11.4 的 4 键形状）。与后端 `_build_config_patch` 同口径：仅当
      // 后端为该来源声明了 refSpk（如 qwen3）且预计算完成时才走 spk/rvq；
      // firered 等只声明 refAudio 的后端即便 ready 也必须退回 refAudio，否则
      // 会发出 `{undefined: ...}` 并漏设 ref_audio，运行时抛 ModelWeightsMissingError。
      const speaker = backendRow(voice.backend)?.clearSpeakerOnClone ?? null
      const cleared = speaker ? { [speaker]: null } : {}
      if (voice.status === 'ready' && Object.prototype.hasOwnProperty.call(fields, 'refSpk')) {
        return {
          ...cleared,
          [fields.refSpk]: `${base}/spk.npy`,
          [fields.refRvq]: `${base}/rvq.npy`,
          [fields.refText]: voice.refText ?? ''
        }
      }
      return {
        ...cleared,
        [fields.refAudio]: `${base}/ref.wav`,
        [fields.refText]: voice.refText ?? ''
      }
    }
    case 'design':
      return { [fields.instruct]: voice.instruct ?? '' }
    default:
      return {}
  }
}

/** 与后端 `voice_service.conflicts` 同口径：先在草稿层拦住（§3.11.4）。 */
export function conflicts(patch: Values): Conflict[] {
  const errors: Conflict[] = []
  const has = (name: string) => Object.prototype.hasOwnProperty.call(patch, name)
  if (has('qwen3_tts_ref_audio') && has('qwen3_tts_ref_spk')) {
    errors.push({ field: 'qwen3_tts_ref_spk', with: 'qwen3_tts_ref_audio' })
  }
  if (has('qwen3_tts_ref_rvq') && !(has('qwen3_tts_ref_spk') && has('qwen3_tts_ref_text'))) {
    errors.push({ field: 'qwen3_tts_ref_rvq', reason: 'requires_spk_and_text' })
  }
  return errors
}

/** 参数字段下挂的音色池：只列该后端、且已 `ready` 的（A.18 固定文案）。 */
export function selectable(voices: VoiceRow[], backend: string): VoiceRow[] {
  return voices.filter((voice) => voice.backend === backend && voice.status === 'ready')
}

/**
 * 一条音色字段属于哪个控件位。从缓存的 per-source bindings 反查；同一个 backend
 * 只有三个位置（builtin / clone / design），所以字段不会渲染成一堆选择器；
 * `qwen3_tts_ref_cache_dir` 等非绑定字段返回 null，仍由普通输入框渲染。
 */
export function voiceSlot(name: string): VoiceSlot | null {
  for (const row of backendsCache.value ?? []) {
    for (const [source, fields] of Object.entries(row.bindings ?? {})) {
      if (Object.values(fields).includes(name)) {
        return source as VoiceSlot
      }
    }
  }
  return null
}

/** 槽位去重：`direct` 与 `folded` 各自只渲染每个槽位的第一个字段。 */
export function slotKey(backend: string | null, name: string): string | null {
  const slot = voiceSlot(name)
  return slot === null || backend === null ? null : `${backend}::${slot}`
}

/**
 * 从字段值里反查音色 id：值形如 `<ref_cache_dir>/<id>/spk.npy`。绑定字段可以由
 * 用户手改路径，所以找不到就返回 `null`，不能猜。
 */
export function voiceIdIn(value: unknown): string | null {
  if (typeof value !== 'string') return null
  const parts = value.split(/[\\/]+/)
  const index = parts.indexOf('voices')
  return index >= 0 && index + 1 < parts.length ? parts[index + 1] : null
}
