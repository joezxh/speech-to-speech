import { computed, ref, type ComputedRef } from 'vue'

import { metadataDictionaryApi } from '@/api/metadataDictionary'
import type {
  MetadataCategory,
  MetadataDictionaryData,
  MetadataLocale,
  MetadataOption,
} from '@/types/metadataDictionary'

const cache = new Map<string, Promise<MetadataDictionaryData>>()

const cacheKey = (locale: MetadataLocale, modelId: string): string => `${locale}|${modelId}`

/** 一次加载、全应用共享；失败时清缓存以便下次重试。 */
function loadDictionary(locale: MetadataLocale, modelId = '', force = false): Promise<MetadataDictionaryData> {
  const key = cacheKey(locale, modelId)
  let pending = force ? undefined : cache.get(key)
  if (!pending) {
    pending = metadataDictionaryApi
      .list(locale, undefined, modelId)
      .catch((err: unknown) => {
        cache.delete(key)
        throw err
      })
    cache.set(key, pending)
  }
  return pending
}

/** 供测试/异常态清缓存；新增元数据后需调用以刷新下拉。 */
export function resetMetadataDictionaryCache(locale?: MetadataLocale, modelId?: string): void {
  if (locale === undefined) {
    cache.clear()
    return
  }
  for (const key of cache.keys()) {
    const [cachedLocale, cachedModelId] = key.split('|')
    if (cachedLocale === locale && (modelId === undefined || cachedModelId === (modelId ?? ''))) {
      cache.delete(key)
    }
  }
}

/** 应用 i18n locale → 字典 locale。 */
export function toMetadataLocale(locale: string): MetadataLocale {
  return locale.toLowerCase().startsWith('zh') ? 'zh-CN' : 'en-US'
}

/** BCP-47 → 音色/ASR 短码；保留 auto 与原样短码，未知码原样返回。 */
const BCP47_TO_SHORT: Record<string, string> = {
  auto: 'auto',
  'zh-CN': 'zh',
  zh: 'zh',
  'en-US': 'en',
  en: 'en',
  'ja-JP': 'ja',
  ja: 'ja',
  'ko-KR': 'ko',
  ko: 'ko',
  'fr-FR': 'fr',
  fr: 'fr',
  'es-ES': 'es',
  es: 'es',
  'hi-IN': 'hi',
  hi: 'hi',
}

export function bcp47ToShort(code: string): string {
  return BCP47_TO_SHORT[code] ?? code
}

/** 能力元数据只服务 ASR/TTS，模型下拉过滤掉 llm/vad 等其他阶段。 */
export function asrTtsModelsOnly<T extends { kind: string; kinds?: string[] }>(items: T[]): T[] {
  const relevant = new Set(['stt', 'tts'])
  return items.filter(
    (item) => relevant.has(item.kind) || (item.kinds ?? []).some((kind) => relevant.has(kind))
  )
}

export interface ShortOption {
  value: string
  label: string
}

/**
 * 音色/ASR 语言下拉选项：来自字典 language 类别，value 转短码（保持落库语义），
 * label 用字典展示名。字典缺项时回退传入的 i18n 列表（按 value 对齐）。
 */
export function languageOptionsFromDictionary(
  data: MetadataDictionaryData | null,
  fallback: ShortOption[],
): ShortOption[] {
  const options = data?.groups.language
  if (!options?.length) return fallback
  const fallbackLabel = new Map(fallback.map((o) => [o.value, o.label]))
  const seen = new Set<string>()
  const result: ShortOption[] = []
  for (const option of options) {
    const value = bcp47ToShort(option.code)
    if (seen.has(value)) continue
    seen.add(value)
    result.push({ value, label: option.label || fallbackLabel.get(value) || option.code })
  }
  return result
}

export function useMetadataDictionary(locale: MetadataLocale = 'zh-CN', modelId = '') {
  const data = ref<MetadataDictionaryData | null>(null)
  const loading = ref(false)

  async function ensureLoaded(force = false): Promise<MetadataDictionaryData | null> {
    if (data.value && !force) return data.value
    loading.value = true
    try {
      data.value = await loadDictionary(locale, modelId, force)
      return data.value
    } catch {
      return null
    } finally {
      loading.value = false
    }
  }

  function optionsOf(category: MetadataCategory): MetadataOption[] {
    return data.value?.groups[category] ?? []
  }

  function labelOf(category: MetadataCategory, code: string): string {
    return optionsOf(category).find((o) => o.code === code)?.label ?? ''
  }

  async function reload(): Promise<MetadataDictionaryData | null> {
    resetMetadataDictionaryCache(locale, modelId)
    return ensureLoaded(true)
  }

  async function reloadInto(target: { value: MetadataDictionaryData | null }): Promise<MetadataDictionaryData | null> {
    resetMetadataDictionaryCache(locale, modelId)
    const loaded = await loadDictionary(locale, modelId, true)
    target.value = loaded
    return loaded
  }

  return { data, loading, ensureLoaded, optionsOf, labelOf, reload, reloadInto }
}

/**
 * 供音色/ASR 语言下拉直接使用：返回响应式 options，创建时即触发懒加载，
 * 字典不可用或加载中时返回 fallback（i18n）。
 */
export function useLanguageOptions(fallback: () => ShortOption[], appLocale: () => string): ComputedRef<ShortOption[]> {
  const dict = ref<MetadataDictionaryData | null>(null)
  void loadDictionary(toMetadataLocale(appLocale()))
    .then((d) => { dict.value = d })
    .catch(() => { dict.value = null })
  return computed(() => languageOptionsFromDictionary(dict.value, fallback()))
}
