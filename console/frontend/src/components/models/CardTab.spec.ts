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
vi.mock('@/composables/useToast', () => ({ useToast: () => ({ push: vi.fn() }) }))
const { dictApi } = vi.hoisted(() => {
  const data: {
    locale: 'en-US'
    groups: Record<string, Array<{ code: string; label: string; sortOrder: number }>>
  } = {
    locale: 'en-US',
    groups: {
      voice: [{ code: 'Aiden', label: 'Aiden', sortOrder: 10 }],
      emotion: [{ code: 'happy', label: 'Happy', sortOrder: 10 }],
      language: [{ code: 'zh-CN', label: 'Chinese', sortOrder: 10 }],
      dialect: [{ code: 'zh-CN:mandarin', label: 'Mandarin', sortOrder: 10 }],
      speed: [{ code: '1', label: '1x', sortOrder: 10 }, { code: '1.5', label: '1.5x', sortOrder: 20 }],
    },
  }
  return {
    dictApi: {
      list: vi.fn(async () => data),
      create: vi.fn(async (payload: { category: string; code: string; label: string }) => {
        data.groups[payload.category]?.push({ code: payload.code, label: payload.label, sortOrder: 100 })
        return { id: 1, ...payload }
      }),
    },
  }
})
vi.mock('@/api/metadataDictionary', () => ({ metadataDictionaryApi: dictApi }))
vi.mock('@/api/models', () => ({ previewModel: vi.fn() }))

import { resetMetadataDictionaryCache } from '@/composables/useMetadataDictionary'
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
  resetMetadataDictionaryCache()
  vi.clearAllMocks()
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
      .find((item) => item.textContent?.includes('models.card.create')) as HTMLDialogElement
    expect(dialog).not.toBeNull()
    expect(dialog.querySelectorAll('select[data-field="providerId"] option')).toHaveLength(3)
    expect(dialog.querySelectorAll('select[data-field="backendName"] option')).toHaveLength(3)
  })

  it('uses dictionary options for capability dropdowns and supports inline metadata creation', async () => {
    mount()
    await nextTick()
    ;(root?.querySelector('[data-action="create-card"]') as HTMLButtonElement).click()
    await nextTick()
    ;(root?.querySelector('select[data-field="kind"]') as HTMLSelectElement).value = 'tts'
    ;(root?.querySelector('select[data-field="kind"]') as HTMLSelectElement).dispatchEvent(new Event('change'))
    await nextTick()
    ;(root?.querySelector('[data-action="next-step"]') as HTMLButtonElement).click()
    await nextTick()
    await nextTick()

    const speedRow = [...(root?.querySelectorAll('.cap-row') || [])]
      .find((row) => row.textContent?.includes('语速')) as HTMLElement
    expect(speedRow?.querySelector('select.cap-list')?.querySelectorAll('option')).toHaveLength(2)
    expect(speedRow?.textContent).toContain('1.5x')

    // 新增语速元数据后，应写字典并把新 code 加入候选项。
    ;(speedRow?.querySelector('button') as HTMLButtonElement).click()
    await nextTick()
    const metaDialog = [...(root?.querySelectorAll('dialog') || [])]
      .find((item) => item.querySelector('[data-action="save-metadata"]')) as HTMLDialogElement
    expect(metaDialog).toBeTruthy()
    const inputs = metaDialog.querySelectorAll('input')
    ;(inputs[0] as HTMLInputElement).value = '3'
    ;(inputs[0] as HTMLInputElement).dispatchEvent(new Event('input'))
    ;(inputs[1] as HTMLInputElement).value = '3x'
    ;(inputs[1] as HTMLInputElement).dispatchEvent(new Event('input'))
    await nextTick()
    ;(metaDialog.querySelector('[data-action="save-metadata"]') as HTMLButtonElement).click()
    await nextTick()
    await nextTick()
    await nextTick()
    expect(dictApi.create).toHaveBeenCalledWith(expect.objectContaining({ category: 'speed', code: '3', label: '3x' }))
  })
})
