// @vitest-environment jsdom
import { createMemoryHistory, createRouter } from 'vue-router'
import { describe, expect, it } from 'vitest'

import { routes } from '@/router/index'
import en from './locales/en-US'
import zh from './locales/zh-CN'

function flatten(obj: Record<string, unknown>, prefix = ''): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    v && typeof v === 'object' ? flatten(v as Record<string, unknown>, `${prefix}${k}.`) : [`${prefix}${k}`]
  )
}

function resolveKey(tree: Record<string, unknown>, dotted: string): unknown {
  return dotted.split('.').reduce<unknown>((acc, seg) => (acc && typeof acc === 'object' ? (acc as Record<string, unknown>)[seg] : undefined), tree)
}

describe('i18n parity', () => {
  it('zh and en flatten to identical key sets, all non-empty strings', () => {
    const zk = flatten(zh as never).sort()
    const ek = flatten(en as never).sort()
    expect(zk).toEqual(ek)
    for (const k of zk) {
      expect(typeof resolveKey(zh as never, k)).toBe('string')
      expect((resolveKey(zh as never, k) as string).length).toBeGreaterThan(0)
    }
  })

  it('every navKey from routes resolves in both locales', () => {
    const router = createRouter({ history: createMemoryHistory(), routes })
    const keys = [
      ...router.getRoutes().map((r) => (r.meta as { navKey?: string }).navKey)
    ].filter((k): k is string => Boolean(k))
    expect(keys.length).toBeGreaterThanOrEqual(12)
    for (const key of keys) {
      expect(typeof resolveKey(zh as never, key), `zh missing ${key}`).toBe('string')
      expect(typeof resolveKey(en as never, key), `en missing ${key}`).toBe('string')
    }
  })

  it('resolves common keys used by ToolsView in both locales', () => {
    for (const key of ['common.all', 'common.delete', 'tools.page.desc', 'tools.kpi.total']) {
      expect(resolveKey(zh as never, key), `zh missing ${key}`).toBeTypeOf('string')
      expect(resolveKey(en as never, key), `en missing ${key}`).toBeTypeOf('string')
    }
  })

  it('exposes the services registry copy in both locales', () => {
    for (const key of ['services.desc', 'services.kpi.services', 'services.col.verify', 'services.form.port', 'services.validation.badPort']) {
      expect(zh).toHaveProperty(key)
      expect(en).toHaveProperty(key)
    }
    for (const key of [
      'services.kind.speech', 'services.kind.decision', 'services.kind.vision',
      'services.kind.music', 'services.kind.digital_human', 'services.kind.image_gen',
      'services.kind.stt', 'services.kind.tts', 'services.kind.vad', 'services.kind.ser',
      'services.kind.voiceprint', 'services.kind.endpoint',
      'services.pager.range', 'services.pager.size', 'services.pager.prev', 'services.pager.next'
    ]) {
      expect(zh).toHaveProperty(key)
      expect(en).toHaveProperty(key)
    }
  })

  it('exposes the front-office template copy in both locales', async () => {
    const { default: zh } = await import('./locales/zh-CN')
    const { default: en } = await import('./locales/en-US')
    for (const key of [
      'tpl.title', 'tpl.desc', 'tpl.source', 'tpl.effectRuntime',
      'tpl.live.title', 'tpl.live.col.field', 'tpl.field.thresh.label',
      'tpl.field.thresh.hint', 'tpl.save.label', 'tpl.saveAs.label',
      'tpl.toast.hot',
      'set.page.desc', 'set.reset.label', 'set.reset.body',
      'set.toast.saved', 'set.toast.reset',
      'settings.f.init_chat_prompt', 'settings.f.instructions', 'settings.f.voice'
    ]) {
      expect(zh).toHaveProperty(key)
      expect(en).toHaveProperty(key)
    }
  })
})
