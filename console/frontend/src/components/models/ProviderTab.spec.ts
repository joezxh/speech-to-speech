// @vitest-environment jsdom
import { createApp, defineComponent, h, nextTick, reactive } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const store = reactive({
  providers: [
    { providerId: 'self', name: 'Local Self-Hosted', type: 'self', baseUrl: '', timeoutSec: 30, apiKeyMask: '', notes: 'built-in' },
    { providerId: 'bailian', name: '百炼', type: 'bailian', baseUrl: 'https://dashscope.aliyuncs.com/compatible-mode/v1', timeoutSec: 30, apiKeyMask: 'sk-****abcd', notes: '' }
  ],
  error: '',
  createProvider: vi.fn(async () => null as never),
  updateProvider: vi.fn(async () => null as never),
  removeProvider: vi.fn(async () => false)
})
vi.mock('@/stores/models', () => ({ useModelsStore: () => store }))
vi.mock('vue-i18n', () => ({ useI18n: () => ({ t: (key: string) => key, locale: { value: 'en' } }) }))
vi.mock('@/composables/useToast', () => ({ useToast: () => ({ push: vi.fn() }) }))

import ProviderTab from './ProviderTab.vue'

let root: HTMLDivElement | null = null

function mount() {
  root = document.createElement('div')
  document.body.appendChild(root)
  const app = createApp(defineComponent({ render: () => h(ProviderTab) }))
  app.mount(root)
  return app
}

afterEach(() => {
  ;(root as never as { __vue_app__?: { unmount: () => void } } | null)?.__vue_app__?.unmount()
  root?.remove()
  root = null
})

describe('ProviderTab', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    store.error = ''
  })

  it('renders providers as a table with row actions', async () => {
    const app = mount()
    await nextTick()
    expect(root?.textContent).toContain('bailian')
    expect(root?.querySelectorAll('tbody tr')).toHaveLength(2)
    const edits = root?.querySelectorAll('[data-action="edit"]')
    expect(edits).toHaveLength(2)
    expect((edits?.[0] as HTMLButtonElement).disabled).toBe(true)
    expect((edits?.[1] as HTMLButtonElement).disabled).toBe(false)
    app.unmount()
  })

  it('opens the form as a modal dialog (showModal, not inline :open)', async () => {
    const proto = HTMLDialogElement.prototype as unknown as { showModal: () => void }
    const original = proto.showModal
    const spy = vi.fn(function (this: HTMLDialogElement) { this.setAttribute('open', '') })
    proto.showModal = spy as typeof proto.showModal
    try {
      mount()
      await nextTick()
      ;(root?.querySelector('[data-action="create"]') as HTMLButtonElement).click()
      await nextTick()
      await nextTick()
      expect(spy).toHaveBeenCalled()
    } finally {
      proto.showModal = original
    }
  })

  it('blocks submit when providerId is empty', async () => {
    mount()
    await nextTick()
    ;(root?.querySelector('[data-action="create"]') as HTMLButtonElement).click()
    await nextTick()
    ;(root?.querySelector('[data-field="providerId"]') as HTMLInputElement).value = ''
    ;(root?.querySelector('[data-action="save"]') as HTMLButtonElement).click()
    await nextTick()
    expect(store.createProvider).not.toHaveBeenCalled()
    expect(root?.querySelector('.mt-error')).not.toBeNull()
  })
})
