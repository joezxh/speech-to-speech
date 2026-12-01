// @vitest-environment jsdom
import { createApp, defineComponent, h, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import i18n from '@/i18n'
import type { ServiceRow } from '@/api/services'
import type { MachineRow } from '@/views/machines.viewmodel'
import ServiceFormModal from './ServiceFormModal.vue'

const store = vi.hoisted(() => ({
  verifyOne: vi.fn(async () => true),
  save: vi.fn(async () => true)
}))

vi.mock('@/stores/services', () => ({ useServicesStore: () => store }))

const machines = [
  { machineId: 'node-a01', state: 'ok' }
] as MachineRow[]

const emitted: Record<string, unknown[]> = {}

function mount(mode: 'create' | 'edit' = 'create', service: ServiceRow | null = null): HTMLElement {
  const root = document.createElement('div')
  document.body.appendChild(root)
  const app = createApp(defineComponent({
    render: () => h(ServiceFormModal, {
      open: true, mode, service,
      machines, rows: [],
      onClose: () => { (emitted.close ||= []).push(true) },
      onSaved: () => { (emitted.saved ||= []).push(true) }
    })
  }))
  app.use(createPinia())
  app.use(i18n)
  app.mount(root)
  return root
}

function fill(root: HTMLElement, selector: string, value: string): void {
  const el = root.querySelector(selector) as HTMLInputElement
  el.value = value
  el.dispatchEvent(new Event('input', { bubbles: true }))
}

async function click(root: HTMLElement, selector: string): Promise<void> {
  ;(root.querySelector(selector) as HTMLButtonElement).click()
  await nextTick()
}

describe('service form modal', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    for (const key of Object.keys(emitted)) delete emitted[key]
  })

  it('shows .ferr and does not verify on invalid port', async () => {
    const root = mount()
    fill(root, '[data-field="port"]', '12a')
    await click(root, '[data-act="verify-and-save"]')
    expect(root.querySelector('.ferr.show')?.textContent).toContain('端口')
    expect(store.verifyOne).not.toHaveBeenCalled()
  })

  it('does not emit saved when agent verification fails', async () => {
    store.verifyOne.mockResolvedValue(false)
    const root = mount()
    fill(root, '[data-field="model"]', 'qwen3-8b')
    fill(root, '[data-field="port"]', '8040')
    await click(root, '[data-act="verify-and-save"]')
    await nextTick()
    expect(root.querySelector('.test-note-bad')).toBeTruthy()
    expect(root.querySelector('.test-note-ok')).toBeNull()
    expect(emitted.saved).toBeUndefined()
  })

  it('survives a failed save instead of silently claiming success', async () => {
    store.verifyOne.mockResolvedValue(true)
    store.save.mockResolvedValue(false)
    const root = mount()
    fill(root, '[data-field="model"]', 'qwen3-8b')
    fill(root, '[data-field="port"]', '8040')
    await click(root, '[data-act="verify-and-save"]')
    await nextTick()
    await nextTick()
    expect(root.querySelector('.ferr.show')?.textContent).toContain('保存失败')
    expect((root.querySelector('[data-act="verify-and-save"]') as HTMLButtonElement).disabled).toBe(true)
    expect(root.querySelector('[data-act="retry-verify"]')).toBeTruthy()
    expect(emitted.saved).toBeUndefined()
    store.save.mockResolvedValue(true)
  })

  it('saves with probeKey in regInfo after passing verification', async () => {
    store.verifyOne.mockResolvedValue(true)
    const root = mount()
    fill(root, '[data-field="model"]', 'qwen3-8b')
    fill(root, '[data-field="port"]', '8040')
    ;(root.querySelector('[data-field="kind"]') as HTMLSelectElement).value = 'llm'
    ;(root.querySelector('[data-field="kind"]') as HTMLSelectElement).dispatchEvent(new Event('change', { bubbles: true }))
    await click(root, '[data-act="verify-and-save"]')
    await nextTick()
    await nextTick()
    expect(store.save).toHaveBeenCalledWith(
      expect.objectContaining({ regInfo: expect.objectContaining({ probeKey: 'llm:8040' }) }),
      'create'
    )
  })

  it('offers every category, legacy kind and the three new kinds in the dropdown', () => {
    const root = mount()
    const options = [...root.querySelectorAll('[data-field="kind"] option')].map((el) => (el as HTMLOptionElement).value)
    expect(options).toHaveLength(17)
    for (const kind of [
      'speech', 'decision', 'vision', 'music', 'digital_human', 'image_gen',
      'stt', 'tts', 'vad', 'ser', 'voiceprint', 'endpoint'
    ]) expect(options).toContain(kind)
  })

  it('fills the engine dropdown when a new kind is selected', async () => {
    const root = mount()
    const kind = root.querySelector('[data-field="kind"]') as HTMLSelectElement
    kind.value = 'music'
    kind.dispatchEvent(new Event('change', { bubbles: true }))
    await nextTick()
    const options = [...root.querySelectorAll('[data-field="engine"] option')].map((el) => (el as HTMLOptionElement).value)
    expect(options.length).toBeGreaterThan(0)
    expect((root.querySelector('[data-field="engine"]') as HTMLSelectElement).value).toBe(options[0])
  })

  it('restores a legacy concrete kind when editing an existing service', () => {
    const root = mount('edit', {
      serviceId: 'component.stt.sense-voice', machineId: 'node-a01', kind: 'stt', port: 8765,
      engine: 'sensevoice', endpoint: '', state: 'registered', regInfo: {}, modelCardId: null
    })
    expect((root.querySelector('[data-field="kind"]') as HTMLSelectElement).value).toBe('stt')
  })
})
