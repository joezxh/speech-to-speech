// @vitest-environment jsdom
import { createApp, defineComponent, h } from 'vue'
import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'

import i18n from '@/i18n'
import SmartSettingsPanel from './SmartSettingsPanel.vue'

const state = {
  data: {
    machineId: '', fetched: null, analysis: null, loading: false, analyzing: false, error: null
  },
  reset: vi.fn(),
  fetch: vi.fn(),
  analyze: vi.fn()
}

vi.mock('@/stores/smartSettings', () => ({ useSmartSettingsStore: () => state }))

function mount(props: Record<string, unknown>): HTMLElement {
  const root = document.createElement('div')
  document.body.appendChild(root)
  const app = createApp(defineComponent({ render: () => h(SmartSettingsPanel as never, props) }))
  app.use(createPinia())
  app.use(i18n)
  app.mount(root)
  return root
}

describe('smart settings panel follows the prototype card', () => {
  it('renders the card with the prototype class names', () => {
    const root = mount({ machineId: 'node-a01', mode: 'live' })
    expect(root.querySelector('.card')).toBeTruthy()
    expect(root.querySelector('.card h3 .tag.accent')?.textContent).toBe('AI')
    expect(root.querySelector('.btn.sm')).toBeTruthy()
    expect(root.querySelector('textarea.fin')).toBeTruthy()
    expect(root.querySelector('.btn.primary.sm')).toBeTruthy()
  })
})