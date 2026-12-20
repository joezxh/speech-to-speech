// @vitest-environment jsdom
import { createApp, defineComponent, h, nextTick, reactive, ref, type Component } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

const toastMock = vi.hoisted(() => vi.fn())
const tMock = vi.hoisted(() => vi.fn((key: string, vars?: Record<string, unknown>) =>
  vars ? Object.entries(vars).reduce((s, [k, v]) => s.replaceAll(`{${k}}`, String(v)), key) : key
))

const store = reactive({
  providers: Array.from({ length: 12 }, (_, i) => ({
    providerId: `p${i}`, name: `Provider ${i}`, type: 'custom', baseurl: '', timeoutSec: 30, notes: ''
  })),
  backends: Array.from({ length: 12 }, (_, i) => ({
    backendKey: `llm.b${i}`, name: `b${i}`, kind: 'llm', configPrefix: 'llm', vramMb: null,
    capabilities: {}, requiredExtra: null, paramSchema: {}, displayName: '', description: '',
    notes: '', status: 'implemented', docUrl: null, source: 'user', syncedAt: null
  })),
  rows: Array.from({ length: 12 }, (_, i) => ({
    modelId: `m${i}`, name: `Model ${i}`, kind: 'llm', kinds: ['llm'], providerId: 'p0', provider: 'p0',
    backendName: 'llm.b0', weightFormat: 'safetensors', minVramGb: null, license: '',
    status: 'available', managedStatus: 'enabled', serviceTags: [], defaultLoadParams: {}, notes: ''
  })),
  error: '',
  createProvider: vi.fn(async () => null as never),
  updateProvider: vi.fn(async () => null as never),
  removeProvider: vi.fn(async () => false),
  createBackend: vi.fn(async () => null as never),
  updateBackend: vi.fn(async () => null as never),
  removeBackend: vi.fn(async () => false),
  createModel: vi.fn(async () => null as never),
  toggleManaged: vi.fn(async () => true)
})
vi.mock('@/stores/models', () => ({ useModelsStore: () => store }))
vi.mock('vue-i18n', () => ({ useI18n: () => ({ t: tMock, locale: { value: 'en' } }) }))
vi.mock('@/composables/useToast', () => ({ useToast: () => ({ push: toastMock }) }))
vi.mock('@/api/metadataDictionary', () => ({
  metadataDictionaryApi: { list: vi.fn(async () => ({ locale: 'en-US', groups: {} })), create: vi.fn() },
}))
vi.mock('@/api/models', () => ({ previewModel: vi.fn() }))

import ProviderTab from './ProviderTab.vue'
import BackendTab from './BackendTab.vue'
import CardTab from './CardTab.vue'
import { usePagedRows } from './usePagedRows'

let app: ReturnType<typeof createApp> | null = null
let root: HTMLDivElement | null = null

async function mountTab(component: Component) {
  root = document.createElement('div')
  document.body.appendChild(root)
  app = createApp(defineComponent({ render: () => h(component) }))
  app.mount(root)
  await nextTick()
}

afterEach(() => {
  app?.unmount()
  root?.remove()
  app = null
  root = null
  toastMock.mockClear()
  tMock.mockClear()
})

describe('three-tab list pagination', () => {
  it('usePagedRows defaults to 10 per page, clamps out-of-range pages and re-clamps on data shrink', async () => {
    const rows = ref(Array.from({ length: 12 }, (_, i) => i))
    const pager = usePagedRows(rows)
    expect(pager.pageSize.value).toBe(10)
    expect(pager.totalPages.value).toBe(2)
    expect(pager.pagedRows.value).toHaveLength(10)
    expect(pager.from.value).toBe(1)
    expect(pager.to.value).toBe(10)
    pager.go(2)
    expect(pager.pagedRows.value).toEqual([10, 11])
    expect(pager.to.value).toBe(12)
    pager.go(99)
    expect(pager.page.value).toBe(2)
    rows.value = [1, 2, 3]
    await nextTick()
    expect(pager.page.value).toBe(1)
    expect(pager.pagedRows.value).toEqual([1, 2, 3])
  })

  for (const [name, component] of [['ProviderTab', ProviderTab], ['BackendTab', BackendTab], ['CardTab', CardTab]] as const) {
    it(`${name} renders 10 rows on page 1 and the rest on page 2`, async () => {
      await mountTab(component)
      const rows = () => root!.querySelectorAll('tbody tr')
      expect(rows()).toHaveLength(10)
      const prev = root!.querySelector('[data-action="page-prev"]') as HTMLButtonElement
      const next = root!.querySelector('[data-action="page-next"]') as HTMLButtonElement
      expect(prev.disabled).toBe(true)
      expect(next.disabled).toBe(false)
      next.click()
      await nextTick()
      expect(rows()).toHaveLength(2)
      expect((root!.querySelector('[data-action="page-next"]') as HTMLButtonElement).disabled).toBe(true)
    })
  }
})
