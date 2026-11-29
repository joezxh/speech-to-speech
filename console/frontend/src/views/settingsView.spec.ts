// @vitest-environment jsdom
// 设置页对齐原型（2026-11-28）：7 块结构 + operator 看不到「保存为模板」。
// 挂载手法沿用 HistoryView.spec.ts（createApp 手挂 + i18n + pinia）。
import { createApp, defineComponent, h } from 'vue'
import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'

import i18n from '@/i18n'
import SettingsView from './SettingsView.vue'

const stubs = vi.hoisted(() => {
  const field = (over: Record<string, unknown>) => ({
    key: 'thresh', group: 'vad', type: 'number', hot: true,
    patch: 'audio.input.turn_detection.threshold', catalogKey: 'vad.thresh',
    src: '§2.2', default: 0.6, min: 0, max: 1, step: 0.05, opts: null,
    labelKey: 'tpl.field.thresh.label', hintKey: 'tpl.field.thresh.hint',
    platform: ['gpu', 'npu', 'amd', 'cpu'], patchOwner: 'thresh',
    ...over
  })
  const fields = [
    field({}),
    field({ key: 'min_silence_ms', type: 'number', hot: true, default: 450, patch: 'audio.input.turn_detection.silence_duration_ms' }),
    field({ key: 'qwen3_asr_language', type: 'select', hot: true, default: 'auto', opts: ['auto', 'zh', 'en'], patch: 'audio.input.transcription.language' }),
    field({ key: 'init_chat_prompt', type: 'textarea', hot: true, default: '', patch: 'instructions' }),
    field({ key: 'instructions', type: 'textarea', hot: true, default: '', patch: 'instructions' }),
    field({ key: 'qwen3_tts_speaker', type: 'select', hot: false, default: '', opts: 'voices', patch: 'audio.output.voice' }),
    field({ key: 'voice', type: 'select', hot: false, default: '', opts: 'voices', patch: 'audio.output.voice' })
  ]
  const values: Record<string, string | number | boolean> = { thresh: 0.6 }
  return {
    fields,
    values,
    settings: {
      fields,
      values,
      defaults: { thresh: 0.6 },
      updatedAt: null,
      updatedBy: null,
      loading: false,
      saving: false,
      error: null,
      load: vi.fn(),
      save: vi.fn(),
      reset: vi.fn()
    },
    machine: {
      machines: [{ machineId: 'node-a01', platform: 'gpu', state: 'ok' }],
      fetch: vi.fn()
    },
    auth: { hasPermission: vi.fn(() => false) },
    updateSessions: vi.fn(),
    createTemplate: vi.fn(),
    listVoices: vi.fn(async () => ({ list: [], total: 0, page: 1, pageSize: 0 })),
    viewMachineConfig: vi.fn(async () => ({ rows: [] }))
  }
})

vi.mock('@/stores/settings', () => ({ useFrontSettingsStore: () => stubs.settings }))
vi.mock('@/stores/machine', () => ({ useMachineStore: () => stubs.machine }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => stubs.auth }))
vi.mock('@/api/sessions', () => ({ updateSessions: stubs.updateSessions }))
vi.mock('@/api/templates', () => ({ templatesApi: { create: stubs.createTemplate } }))
vi.mock('@/api/voices', () => ({ listVoices: stubs.listVoices }))
vi.mock('@/api/machineConfig', () => ({ machineConfigApi: { view: stubs.viewMachineConfig } }))
vi.mock('vue-router', () => ({ useRoute: () => ({ query: {} }), useRouter: () => ({ push: vi.fn() }) }))

const AModalStub = defineComponent({
  props: { open: { type: Boolean, default: false }, title: { type: String, default: '' } },
  setup(props, { slots }) {
    return () => (props.open ? h('div', { class: 'stub-modal' }, slots.default?.()) : null)
  }
})
const AButtonStub = defineComponent({
  inheritAttrs: false,
  setup(_, { attrs, slots }) {
    return () => h('button', { ...attrs, type: 'button' }, slots.default?.())
  }
})

function mount(): HTMLElement {
  const root = document.createElement('div')
  document.body.appendChild(root)
  const app = createApp(defineComponent({ render: () => h(SettingsView) }))
  app.use(createPinia())
  app.use(i18n)
  app.component('a-modal', AModalStub)
  app.component('a-button', AButtonStub)
  app.mount(root)
  return root
}

describe('settings view', () => {
  it('renders the seven prototype blocks', () => {
    const root = mount()
    expect(root.querySelector('.page-head')).toBeTruthy()
    expect(root.querySelector('.card--bar .chips')).toBeTruthy()
    expect(root.querySelector('.tpl-banner')).toBeTruthy()
    expect(root.querySelector('.set-grid')).toBeTruthy()
    expect(root.querySelector('.set-actions')).toBeTruthy()
    expect(root.querySelectorAll('.sfield').length).toBe(7)
  })

  it('hides the save-as-template button without the create permission', () => {
    const root = mount()
    expect(root.querySelector('[data-act="save-as-template"]')).toBeNull()
  })
})