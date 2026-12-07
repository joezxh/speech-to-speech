// @vitest-environment jsdom
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import CatalogEntryDrawer from './CatalogEntryDrawer.vue'
import zhCN from '@/i18n/locales/zh-CN/deploy'

const i18n = createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': { deploy: zhCN } } })

const DrawerStub = { template: '<div><slot /><slot name="footer" /></div>' }

function mountDrawer(props: Record<string, unknown>) {
  return mount(CatalogEntryDrawer, {
    props: { open: true, mode: 'create', source: 'parameters', ...props },
    global: { plugins: [i18n], stubs: { 'a-drawer': DrawerStub } },
  })
}

describe('CatalogEntryDrawer', () => {
  it('参数段引擎层 stage 显示 backend 下拉，不显示 env', () => {
    const wrapper = mountDrawer({ initial: { stage: 'tts' } })
    expect(wrapper.find('[data-test="field-backend"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="field-env_name"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="field-minimum"]').exists()).toBe(false)
  })

  it('参数段基础设施层 stage 不显示 backend（backend=null）', () => {
    const wrapper = mountDrawer({ initial: { stage: 'client' } })
    expect(wrapper.find('[data-test="field-backend"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="field-name"]').exists()).toBe(true)
  })

  it('console 段渲染 env_name 与 minimum/maximum，不渲染 backend', () => {
    const wrapper = mountDrawer({ source: 'console' })
    expect(wrapper.find('[data-test="field-env_name"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="field-minimum"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="field-maximum"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="field-backend"]').exists()).toBe(false)
  })

  it('只读字段不渲染输入框', () => {
    const wrapper = mountDrawer({})
    expect(wrapper.find('[data-test="field-catalog_version"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="field-generated_from"]').exists()).toBe(false)
  })

  it('edit 模式回填初始值', () => {
    const wrapper = mountDrawer({
      mode: 'edit',
      initial: { stage: 'llm', name: 'model_name', backend: 'qwen3', param_type: 'string' },
    })
    expect((wrapper.find('[data-test="field-name"]').element as HTMLInputElement).value).toBe('model_name')
  })

  it('必填缺失时不提交并显示错误', async () => {
    const wrapper = mountDrawer({})
    await wrapper.find('[data-test="submit"]').trigger('click')
    expect(wrapper.emitted('submit')).toBeUndefined()
    expect(wrapper.find('[data-test="error"]').exists()).toBe(true)
  })

  it('console 段 env_name 缺失时不提交', async () => {
    const wrapper = mountDrawer({
      source: 'console',
      initial: { stage: 'console', name: 'lb_mode', param_type: 'string', effect: 'hot', exposure: 'basic' },
    })
    await wrapper.find('[data-test="submit"]').trigger('click')
    expect(wrapper.emitted('submit')).toBeUndefined()
  })

  it('提交时 choices 与 source_priority 转成数组', async () => {
    const wrapper = mountDrawer({
      initial: {
        stage: 'llm',
        name: 'model_name',
        backend: 'qwen3',
        param_type: 'string',
        effect: 'hot',
        exposure: 'basic',
        choices_json: ['a', 'b'],
        source_priority: ['db', 'env'],
      },
    })
    await wrapper.find('[data-test="submit"]').trigger('click')
    const payload = wrapper.emitted('submit')?.[0]?.[0] as Record<string, unknown>
    expect(payload.choices_json).toEqual(['a', 'b'])
    expect(payload.source_priority).toEqual(['db', 'env'])
  })

  it('提交时剔除只读字段', async () => {
    const wrapper = mountDrawer({
      mode: 'edit',
      initial: {
        id: 7,
        stage: 'llm',
        name: 'model_name',
        backend: 'qwen3',
        param_type: 'string',
        effect: 'hot',
        exposure: 'basic',
        catalog_version: 's2s-parameter-catalog-v1',
        generated_from: 'x',
        created_at: '2026-12-07T00:00:00Z',
        updated_at: '2026-12-07T00:00:00Z',
        is_deleted: false,
      },
    })
    await wrapper.find('[data-test="submit"]').trigger('click')
    const payload = wrapper.emitted('submit')?.[0]?.[0] as Record<string, unknown>
    expect(payload).not.toHaveProperty('id')
    expect(payload).not.toHaveProperty('catalog_version')
    expect(payload).not.toHaveProperty('created_at')
    expect(payload).not.toHaveProperty('is_deleted')
  })

  it('cancel 发出 close 事件', async () => {
    const wrapper = mountDrawer({})
    await wrapper.find('[data-test="cancel"]').trigger('click')
    expect(wrapper.emitted('close')).toBeTruthy()
  })
})
