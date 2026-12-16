// 守卫：三标签页组件里所有 t('…') 键必须在中英文词典中真实存在（禁止只渲染出键名）。
import { describe, expect, it } from 'vitest'

import i18n from '@/i18n'
import ProviderTabSource from './ProviderTab.vue?raw'
import BackendTabSource from './BackendTab.vue?raw'
import CardTabSource from './CardTab.vue?raw'
import ModelTablePagerSource from './ModelTablePager.vue?raw'
import ModelsViewSource from '../../views/ModelsView.vue?raw'

const SOURCES: Record<string, string> = {
  ProviderTab: ProviderTabSource,
  BackendTab: BackendTabSource,
  CardTab: CardTabSource,
  ModelTablePager: ModelTablePagerSource,
  ModelsView: ModelsViewSource
}

function keysIn(source: string): string[] {
  return [...new Set([...source.matchAll(/\bt\('([^']+)'/g)].map((m) => m[1]))]
}

describe('model registry i18n keys', () => {
  it('tab titles have real translations (not fallback)', () => {
    i18n.global.locale.value = 'zh-CN'
    expect([1, 2, 3].map((i) => i18n.global.t(`models.tabs.${['providers', 'backends', 'cards'][i - 1]}`)))
      .toEqual(['供应商', '后端', '模型卡片'])
    i18n.global.locale.value = 'en-US'
    expect([1, 2, 3].map((i) => i18n.global.t(`models.tabs.${['providers', 'backends', 'cards'][i - 1]}`)))
      .toEqual(['Providers', 'Backends', 'Model cards'])
  })

  for (const [name, source] of Object.entries(SOURCES)) {
    it(`${name} keys resolve in zh-CN and en-US`, () => {
      const keys = keysIn(source)
      expect(keys.length).toBeGreaterThan(0)
      for (const locale of ['zh-CN', 'en-US'] as const) {
        i18n.global.locale.value = locale
        const missing = keys.filter((key) => i18n.global.t(key) === key)
        expect(missing, `${name} / ${locale}`).toEqual([])
      }
    })
  }
})
