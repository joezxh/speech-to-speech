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

  it('部署参数页四个 Tab 的列名与操作文案在双语下都有真实文案', () => {
    for (const key of [
      'deploy.field.instanceId', 'deploy.field.state', 'deploy.field.profile',
      'deploy.field.baseUrl', 'deploy.field.engineVersion', 'deploy.field.drift',
      'deploy.field.actions', 'deploy.field.digest', 'deploy.field.generatedAt',
      'deploy.col.role', 'deploy.col.node', 'deploy.col.backend', 'deploy.col.hook',
      'deploy.col.lifecycle', 'deploy.col.params', 'deploy.col.model', 'deploy.col.runtime',
      'deploy.col.actions', 'deploy.col.service', 'deploy.col.modelType',
      'deploy.col.modelParams', 'deploy.col.checkTime', 'deploy.col.checkStatus',
      'deploy.node.levelHint', 'deploy.level.readOnly', 'deploy.level.configurable',
      'deploy.level.restartRequired', 'deploy.level.hotReloadable',
      'deploy.trunk', 'deploy.attach', 'deploy.servicesHint', 'deploy.runtimeNotInstantiated',
      'deploy.openNodeInEditor', 'deploy.viewParams', 'deploy.editInEditor',
      'deploy.pipelineDoc', 'deploy.pipelineDocNote', 'deploy.noWorkloads',
      'deploy.acc.ro', 'deploy.agent.collect', 'deploy.agent.collecting',
      'deploy.agent.fetched', 'deploy.agent.degraded', 'deploy.agent.keepInitialWorkloads'
    ]) {
      expect(zh).toHaveProperty(key)
      expect(en).toHaveProperty(key)
      expect(typeof resolveKey(zh as never, key)).toBe('string')
      expect((resolveKey(zh as never, key) as string).length).toBeGreaterThan(0)
    }
  })

  it('管线管理：编辑页标题为"管线设置"，无"管线编辑器"残留', () => {
    const zhDump = JSON.stringify(zh)
    expect(zhDump).not.toContain('管线编辑器')
    expect(resolveKey(zh as never, 'pipeline.title')).toBe('管线设置')
    expect(resolveKey(en as never, 'pipeline.title')).toBe('Pipeline Settings')
  })

  it('管线管理：双语核心键（nav 入口/Tab/模板操作/校验降级）', () => {
    for (const key of [
      'pipelineManage.title',
      'pipelineManage.tabs.pipelines',
      'pipelineManage.tabs.templates',
      'pipelineManage.action.saveAsTemplate',
      'pipelineManage.action.applyDraft',
      'pipelineManage.del.inUse',
      'pipelineManage.validate.mode.structural',
      'pipelineManage.validate.structuralNote',
      'pipelineManage.apply.schemaMismatch',
      'pipelineManage.usage.unreferenced',
      'pipelineManage.source.direct',
      'pipelineManage.action.edit'
    ]) {
      expect(zh).toHaveProperty(key)
      expect(en).toHaveProperty(key)
    }
    expect(resolveKey(zh as never, 'nav.pipelines')).toBe('管线管理')
    expect(resolveKey(en as never, 'nav.pipelines')).toBe('Pipeline Management')
    expect(resolveKey(zh as never, 'nav.pipeline')).toBe('管线管理')
    expect(resolveKey(zh as never, 'pipeline.title')).toBe('管线设置')
    expect(resolveKey(en as never, 'pipeline.title')).toBe('Pipeline Settings')
  })
})
