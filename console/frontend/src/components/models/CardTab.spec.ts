// @vitest-environment jsdom
import { createApp, defineComponent, h, nextTick, reactive } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

const store = reactive({
  rows: [
    { modelId: 'qwen3-asr', name: 'Qwen3-ASR', kind: 'stt', kinds: ['stt'], providerId: 'self', provider: 'self', backendName: 'stt.qwen3-asr', weightFormat: 'safetensors', minVramGb: null, license: 'Apache-2.0', status: 'available', managedStatus: 'enabled', serviceTags: [], defaultLoadParams: {}, notes: '' },
    { modelId: 'qwen-plus', name: 'Qwen-Plus', kind: 'llm', kinds: ['llm'], providerId: 'bailian', provider: 'bailian', backendName: 'llm.chat-completions', weightFormat: 'remote', minVramGb: null, license: '', status: 'available', managedStatus: 'disabled', serviceTags: [], defaultLoadParams: {}, notes: '' }
  ],
  providers: [{ providerId: 'self', name: 'Self', type: 'self' }, { providerId: 'bailian', name: '百炼', type: 'bailian' }],
  backends: [{ backendKey: 'stt.qwen3-asr', displayName: 'ASR', name: 'qwen3-asr', source: 'builtin_seed' }, { backendKey: 'llm.chat-completions', displayName: 'Chat', name: 'chat-completions', source: 'builtin_seed' }],
  error: '',
  createModel: vi.fn(async () => null as never),
  toggleManaged: vi.fn(async () => true)
})
vi.mock('@/stores/models', () => ({ useModelsStore: () => store }))
vi.mock('vue-i18n', () => ({ useI18n: () => ({ t: (key: string) => key, locale: { value: 'en' } }) }))
vi.mock('@/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))

import CardTab from './CardTab.vue'

let app: ReturnType<typeof createApp> | null = null
let root: HTMLDivElement | null = null

function mount() {
  root = document.createElement('div')
  document.body.appendChild(root)
  app = createApp(defineComponent({ render: () => h(CardTab) }))
  app.mount(root)
  return app
}

afterEach(() => {
  app?.unmount()
  root?.remove()
  app = null
  root = null
})

describe('CardTab', () => {
  it('renders card rows and linked filter options', async () => {
    mount()
    await nextTick()
    expect(root?.querySelectorAll('tbody tr')).toHaveLength(2)
    expect(root?.textContent).toContain('qwen-plus')
  })

  it('opens create dialog with provider and backend selects', async () => {
    mount()
    await nextTick()
    ;(root?.querySelector('[data-action="create-card"]') as HTMLButtonElement).click()
    await nextTick()
    const dialog = [...(root?.querySelectorAll('dialog') || [])]
      .find((item) => item.querySelector('[data-action="save-card"]')) as HTMLDialogElement
    expect(dialog).not.toBeNull()
    expect(dialog.querySelectorAll('select[data-field="providerId"] option')).toHaveLength(3)
    expect(dialog.querySelectorAll('select[data-field="backendName"] option')).toHaveLength(3)
  })
})
