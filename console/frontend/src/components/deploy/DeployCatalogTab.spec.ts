// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createI18n } from 'vue-i18n'
import { createPinia, setActivePinia } from 'pinia'
import DeployCatalogTab from './DeployCatalogTab.vue'
import zhCN from '@/i18n/locales/zh-CN/deploy'
import { metaCatalogApi } from '@/api/metaCatalog'

vi.mock('@/api/metaCatalog', () => ({
  metaCatalogApi: {
    list: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
    restore: vi.fn(),
    exportYaml: vi.fn(),
  },
}))

const i18n = createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': { deploy: zhCN } } })

const PARAMS_ROWS = [
  { id: 1, stage: 'llm', backend: 'qwen3', name: 'model_name', key: 'llm.model_name', param_type: 'string', effect: 'hot', exposure: 'basic', change_cost: 'low', is_deleted: false },
]
const CONSOLE_ROWS = [
  { id: 2, stage: 'console', name: 'lb_mode', key: 'console.lb_mode', env_name: 'LB_MODE', param_type: 'string', effect: 'hot', exposure: 'basic', is_deleted: false },
]

function mountTab(role = 'admin') {
  const pinia = createPinia()
  setActivePinia(pinia)
  return mount(DeployCatalogTab, {
    global: { plugins: [i18n, pinia], stubs: { CatalogEntryDrawer: true } },
    props: { role },
  })
}

describe('DeployCatalogTab', () => {
  beforeEach(() => {
    vi.mocked(metaCatalogApi.list).mockImplementation(async (query: any) => ({
      source: query.source,
      items: query.source === 'parameters' ? PARAMS_ROWS : CONSOLE_ROWS,
      total: 1,
      page: 1,
      pageSize: 50,
    }))
  })

  it('默认加载 parameters 段', async () => {
    const wrapper = mountTab()
    await flushPromises()
    expect(metaCatalogApi.list).toHaveBeenCalledWith(expect.objectContaining({ source: 'parameters' }))
    expect(wrapper.text()).toContain('llm.model_name')
  })

  it('parameters 段表头含 backend 不含 env', async () => {
    const wrapper = mountTab()
    await flushPromises()
    const headers = wrapper.findAll('th').map((th) => th.text())
    expect(headers).toContain('后端')
    expect(headers).not.toContain('环境变量')
  })

  it('切到 console 段后表头含 env 不含 backend', async () => {
    const wrapper = mountTab()
    await flushPromises()
    await wrapper.find('[data-test="src-console"]').trigger('click')
    await flushPromises()
    const headers = wrapper.findAll('th').map((th) => th.text())
    expect(headers).toContain('环境变量')
    expect(headers).not.toContain('后端')
    expect(wrapper.text()).toContain('console.lb_mode')
  })

  it('admin 渲染新增与行内写按钮', async () => {
    const wrapper = mountTab('admin')
    await flushPromises()
    expect(wrapper.find('[data-test="add"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="edit-1"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="delete-1"]').exists()).toBe(true)
  })

  it('operator 不渲染写按钮', async () => {
    const wrapper = mountTab('operator')
    await flushPromises()
    expect(wrapper.find('[data-test="add"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="edit-1"]').exists()).toBe(false)
    expect(wrapper.find('[data-test="delete-1"]').exists()).toBe(false)
  })

  it('筛选 stage 触发重新查询', async () => {
    const wrapper = mountTab()
    await flushPromises()
    vi.mocked(metaCatalogApi.list).mockClear()
    await wrapper.find('[data-test="filter-stage"]').setValue('tts')
    await flushPromises()
    expect(metaCatalogApi.list).toHaveBeenCalledWith(expect.objectContaining({ stage: 'tts' }))
  })

  it('搜索框防抖后触发查询', async () => {
    vi.useFakeTimers()
    const wrapper = mountTab()
    await flushPromises()
    vi.mocked(metaCatalogApi.list).mockClear()
    await wrapper.find('[data-test="filter-q"]').setValue('model')
    vi.advanceTimersByTime(400)
    await flushPromises()
    expect(metaCatalogApi.list).toHaveBeenCalledWith(expect.objectContaining({ q: 'model' }))
    vi.useRealTimers()
  })

  it('打开已删除开关后 include_deleted 传 true', async () => {
    const wrapper = mountTab()
    await flushPromises()
    vi.mocked(metaCatalogApi.list).mockClear()
    await wrapper.find('[data-test="toggle-deleted"]').setValue(true)
    await flushPromises()
    expect(metaCatalogApi.list).toHaveBeenCalledWith(expect.objectContaining({ include_deleted: true }))
  })

  it('软删行渲染恢复按钮而非编辑删除', async () => {
    vi.mocked(metaCatalogApi.list).mockResolvedValue({
      source: 'parameters',
      items: [{ ...PARAMS_ROWS[0], is_deleted: true }],
      total: 1,
      page: 1,
      pageSize: 50,
    } as any)
    const wrapper = mountTab()
    await flushPromises()
    expect(wrapper.find('[data-test="restore-1"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="edit-1"]').exists()).toBe(false)
  })

  it('点击删除触发 remove 并刷新', async () => {
    vi.mocked(metaCatalogApi.remove).mockResolvedValue({ id: 1, is_deleted: true } as any)
    const wrapper = mountTab()
    await flushPromises()
    vi.mocked(metaCatalogApi.list).mockClear()
    vi.stubGlobal('confirm', () => true)
    await wrapper.find('[data-test="delete-1"]').trigger('click')
    await flushPromises()
    expect(metaCatalogApi.remove).toHaveBeenCalledWith('parameters', 1)
    expect(metaCatalogApi.list).toHaveBeenCalled()
    vi.unstubAllGlobals()
  })

  it('点击恢复触发 restore 并刷新', async () => {
    vi.mocked(metaCatalogApi.list).mockResolvedValue({
      source: 'parameters',
      items: [{ ...PARAMS_ROWS[0], is_deleted: true }],
      total: 1,
      page: 1,
      pageSize: 50,
    } as any)
    vi.mocked(metaCatalogApi.restore).mockResolvedValue(PARAMS_ROWS[0] as any)
    const wrapper = mountTab()
    await flushPromises()
    await wrapper.find('[data-test="restore-1"]').trigger('click')
    await flushPromises()
    expect(metaCatalogApi.restore).toHaveBeenCalledWith('parameters', 1)
  })

  it('新增成功后刷新列表', async () => {
    vi.mocked(metaCatalogApi.create).mockResolvedValue(PARAMS_ROWS[0] as any)
    const wrapper = mountTab()
    await flushPromises()
    await wrapper.find('[data-test="add"]').trigger('click')
    const drawer = wrapper.findComponent({ name: 'CatalogEntryDrawer' })
    await drawer.vm.$emit('submit', { stage: 'llm', name: 'x', param_type: 'string', effect: 'hot', exposure: 'basic' })
    await flushPromises()
    expect(metaCatalogApi.create).toHaveBeenCalledWith('parameters', expect.objectContaining({ name: 'x' }))
  })

  it('接口失败时显示错误提示', async () => {
    vi.mocked(metaCatalogApi.list).mockRejectedValue(new Error('boom'))
    const wrapper = mountTab()
    await flushPromises()
    expect(wrapper.find('[data-test="load-error"]').exists()).toBe(true)
  })
})
