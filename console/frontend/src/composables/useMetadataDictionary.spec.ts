import { describe, expect, it } from 'vitest'

import type { MetadataDictionaryData } from '@/types/metadataDictionary'
import { asrTtsModelsOnly, bcp47ToShort, languageOptionsFromDictionary } from './useMetadataDictionary'

const fallback = [
  { value: 'auto', label: '自动识别' },
  { value: 'zh', label: '中文' },
  { value: 'en', label: '英文' },
]

describe('bcp47ToShort', () => {
  it('maps BCP-47 language codes to the short codes stored on voices', () => {
    expect(bcp47ToShort('zh-CN')).toBe('zh')
    expect(bcp47ToShort('en-US')).toBe('en')
    expect(bcp47ToShort('ja-JP')).toBe('ja')
    expect(bcp47ToShort('auto')).toBe('auto')
    expect(bcp47ToShort('unknown')).toBe('unknown')
  })
})

describe('asrTtsModelsOnly', () => {
  it('keeps stt/tts models (including multi-stage cards) and drops llm/vad', () => {
    const models = [
      { modelId: 'asr', kind: 'stt', kinds: ['stt'] },
      { modelId: 'tts', kind: 'tts', kinds: ['tts'] },
      { modelId: 'dual', kind: 'tts', kinds: ['stt', 'tts'] },
      { modelId: 'llm', kind: 'llm', kinds: ['llm'] },
      { modelId: 'vad', kind: 'vad', kinds: ['vad'] },
    ]
    expect(asrTtsModelsOnly(models).map((m) => m.modelId)).toEqual(['asr', 'tts', 'dual'])
  })
})

describe('languageOptionsFromDictionary', () => {
  it('falls back to hardcoded options when the dictionary is empty', () => {
    expect(languageOptionsFromDictionary(null, fallback)).toEqual(fallback)
    expect(languageOptionsFromDictionary({ locale: 'zh-CN', groups: {} }, fallback)).toEqual(fallback)
  })

  it('uses dictionary labels but keeps short-code values', () => {
    const data: MetadataDictionaryData = {
      locale: 'zh-CN',
      groups: {
        language: [
          { code: 'auto', label: '自动检测', sortOrder: 10 },
          { code: 'zh-CN', label: '中文（普通话）', sortOrder: 20 },
          { code: 'en-US', label: '英语', sortOrder: 30 },
        ],
      },
    }
    expect(languageOptionsFromDictionary(data, fallback)).toEqual([
      { value: 'auto', label: '自动检测' },
      { value: 'zh', label: '中文（普通话）' },
      { value: 'en', label: '英语' },
    ])
  })

  it('dedupes codes that collapse to the same short code', () => {
    const data: MetadataDictionaryData = {
      locale: 'zh-CN',
      groups: {
        language: [
          { code: 'zh', label: '中文', sortOrder: 10 },
          { code: 'zh-CN', label: '普通话', sortOrder: 20 },
        ],
      },
    }
    expect(languageOptionsFromDictionary(data, fallback)).toEqual([{ value: 'zh', label: '中文' }])
  })
})
