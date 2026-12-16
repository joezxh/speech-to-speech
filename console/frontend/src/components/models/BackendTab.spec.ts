// @vitest-environment jsdom
import { createApp, defineComponent, h, nextTick, reactive } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

const toastMock = vi.hoisted(() => vi.fn())
const tMock = vi.hoisted(() => vi.fn((key: string, vars?: Record<string, unknown>) =>
  vars ? Object.entries(vars).reduce((s, [k, v]) => s.replaceAll(`{${k}}`, String(v)), key) : key
))

function backend(key: string, source: string) {
  return {
    backendKey: key, name: key.split('.')[1], kind: 'llm', configPrefix: 'llm', vramMb: null,
    capabilities: {}, requiredExtra: null, paramSchema: {}, displayName: '', description: '',
    notes: '', status: 'implemented', docUrl: null, source, syncedAt: null
  }
}
const store = reactive({
  backends: [backend('llm.transformers', 'builtin_seed'), backend('llm.mine', 'user')],
  rows: [{ modelId: 'c1', backendName: 'llm.transformers' }],
  error: '',
  createBackend: vi.fn(async () => null as never),
  updateBackend: vi.fn(async () => null as never),
  removeBackend: vi.fn(async () => false)
})
vi.mock('@/stores/models', () => ({ useModelsStore: () => store }))
vi.mock('vue-i18n', () => ({
  useI18n: () => ({ t: tMock, locale: { value: 'en' } })
}))
vi.mock('@/composables/useToast', () => ({ useToast: () => ({ push: toastMock }) }))

import BackendTab from './BackendTab.vue'

let app: ReturnType<typeof createApp> | null = null
let root: HTMLDivElement | null = null

function mount() {
  root = document.createElement('div')
  document.body.appendChild(root)
  app = createApp(defineComponent({ render: () => h(BackendTab) }))
  app.mount(root)
}

afterEach(() => {
  app?.unmount(); root?.remove(); app = null; root = null
})

describe('BackendTab', () => {
  it('renders kind filter chips and backend rows with source hints', async () => {
    mount(); await nextTick()
    expect(root?.querySelectorAll('tbody tr')).toHaveLength(2)
    expect(root?.textContent).toContain('llm.transformers')
    expect(root?.querySelectorAll('.mt-chip').length).toBeGreaterThanOrEqual(5)
  })

  it('blocks create when backendKey is empty', async () => {
    mount(); await nextTick()
    ;(root?.querySelector('[data-action="create-backend"]') as HTMLButtonElement).click(); await nextTick()
    ;(root?.querySelector('[data-field="backendKey"]') as HTMLInputElement).value = ''
    ;(root?.querySelector('[data-action="save-backend"]') as HTMLButtonElement).click(); await nextTick()
    expect(store.createBackend).not.toHaveBeenCalled()
    expect(root?.querySelector('.mt-error')).not.toBeNull()
  })

  it('seed row disables sync fields while user row keeps them editable', async () => {
    mount(); await nextTick()
    const editButtons = root?.querySelectorAll('[data-action="edit-backend"]')
    ;(editButtons?.[0] as HTMLButtonElement).click(); await nextTick()
    expect((root?.querySelector('[data-field="kind"]') as HTMLSelectElement).disabled).toBe(true)
    expect((root?.querySelector('[data-field="notes"]') as HTMLInputElement).disabled).toBe(false)
    ;(root?.querySelector('[data-action="close-form"]') as HTMLButtonElement).click(); await nextTick()
    ;(editButtons?.[1] as HTMLButtonElement).click(); await nextTick()
    expect((root?.querySelector('[data-field="kind"]') as HTMLSelectElement).disabled).toBe(false)
  })

  it('delete blocked toast shows reference count', async () => {
    toastMock.mockClear()
    mount(); await nextTick()
    ;(root?.querySelector('[data-action="delete-backend"]') as HTMLButtonElement).click(); await nextTick()
    expect(toastMock).toHaveBeenCalled()
    expect(tMock).toHaveBeenCalledWith('models.backend.referenced', { count: 1 })
  })
})
