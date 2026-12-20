// @vitest-environment jsdom
import { createApp, defineComponent, h, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import i18n from '@/i18n'
import type { ServiceRow } from '@/api/services'
import type { MachineRow } from '@/views/machines.viewmodel'
import ServiceFormModal from './ServiceFormModal.vue'

const store = vi.hoisted(() => ({
  verifyOne: vi.fn(async (_target?: unknown) => true),
  save: vi.fn(async (_form?: Record<string, unknown>, _mode?: 'create' | 'edit') => true)
}))

vi.mock('@/stores/services', () => ({ useServicesStore: () => store }))

const machines = [
  {
    machineId: 'node-a01',
    state: 'ok',
    workloads: [
      { kind: 'llm', engine: 'vllm', port: 8040, publicAddr: '10.0.0.9:8040', healthPath: '/health', vramGb: 24 },
      { kind: 'stt', engine: 'sensevoice', port: 8765, publicAddr: '10.0.0.9:8765', healthPath: '/ready' }
    ]
  }
] as unknown as MachineRow[]

const emitted: Record<string, unknown[]> = {}

function baseService(overrides: Partial<ServiceRow> = {}): ServiceRow {
  return {
    serviceId: 'svc-1',
    serviceKey: 'svc-1',
    source: 'manual',
    machineId: 'node-a01',
    kind: 'pipeline',
    engine: 'pipeline',
    port: 8765,
    endpoint: 'http://node-a01:8765',
    state: 'registered',
    regInfo: {},
    modelCardId: null,
    modelName: null,
    createdAt: '2026-12-01T00:00:00Z',
    updatedAt: '2026-12-20T00:00:00Z',
    ...overrides
  }
}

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

function select(root: HTMLElement, selector: string, value: string): void {
  const el = root.querySelector(selector) as HTMLSelectElement
  el.value = value
  el.dispatchEvent(new Event('change', { bubbles: true }))
}

async function click(root: HTMLElement, selector: string): Promise<void> {
  ;(root.querySelector(selector) as HTMLButtonElement).click()
  await flush()
}

async function flush(): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, 0))
  await nextTick()
}

describe('service form modal', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    store.save.mockResolvedValue(true)
    store.verifyOne.mockResolvedValue(true)
    for (const key of Object.keys(emitted)) delete emitted[key]
  })

  it('shows .ferr and blocks both save and verify on invalid port', async () => {
    const root = mount()
    fill(root, '[data-field="port"]', '12a')
    await click(root, '[data-act="save"]')
    expect(root.querySelector('.ferr.show')?.textContent).toContain('端口')
    expect(store.save).not.toHaveBeenCalled()
    expect(store.verifyOne).not.toHaveBeenCalled()

    await click(root, '[data-act="verify-and-save"]')
    expect(store.save).not.toHaveBeenCalled()
    expect(store.verifyOne).not.toHaveBeenCalled()
  })

  it('allows direct save with empty model and empty port, emitting saved and close', async () => {
    const root = mount()
    await click(root, '[data-act="save"]')
    expect(store.save).toHaveBeenCalledTimes(1)
    const [form, mode] = store.save.mock.calls[0]!
    expect(mode).toBe('create')
    expect(form).toMatchObject({
      machineId: 'node-a01',
      model: '',
      portText: '',
      endpoint: '',
      regInfoText: '{}'
    })
    expect(emitted.saved).toHaveLength(1)
    expect(emitted.close).toHaveLength(1)
  })

  it('submits the explicit endpoint text (no http://machineId:port composition)', async () => {
    const root = mount()
    fill(root, '[data-field="endpoint"]', 'wss://gw.example.com:9443/v1')
    await click(root, '[data-act="save"]')
    expect(store.save).toHaveBeenCalledWith(
      expect.objectContaining({ endpoint: 'wss://gw.example.com:9443/v1' }),
      'create'
    )
  })

  it('verify-and-save persists first; verification failure keeps the saved result and shows failure note', async () => {
    store.verifyOne.mockResolvedValueOnce(false)
    const root = mount()
    fill(root, '[data-field="serviceId"]', 'svc-1')
    fill(root, '[data-field="model"]', 'qwen3-8b')
    fill(root, '[data-field="port"]', '8040')
    fill(root, '[data-field="endpoint"]', 'http://node-a01:8040')
    await click(root, '[data-act="verify-and-save"]')
    expect(store.save).toHaveBeenCalledTimes(1)
    expect(store.verifyOne).toHaveBeenCalledTimes(1)
    expect(store.verifyOne).toHaveBeenCalledWith(expect.objectContaining({
      serviceId: 'svc-1',
      machineId: 'node-a01',
      kind: 'pipeline',
      port: 8040,
      endpoint: 'http://node-a01:8040'
    }))
    // 验证失败不阻断保存：saved 已上报，弹窗保留以展示失败回执。
    expect(emitted.saved).toHaveLength(1)
    expect(emitted.close).toBeUndefined()
    expect(root.querySelector('.test-note-bad')).toBeTruthy()
    expect(root.querySelector('.test-note-ok')).toBeNull()
  })

  it('verify-and-save closes only when verification passes', async () => {
    const root = mount()
    fill(root, '[data-field="port"]', '8040')
    await click(root, '[data-act="verify-and-save"]')
    expect(store.save).toHaveBeenCalledTimes(1)
    expect(store.verifyOne).toHaveBeenCalledTimes(1)
    expect(emitted.saved).toHaveLength(1)
    expect(emitted.close).toHaveLength(1)
    expect(root.querySelector('.test-note-ok')).toBeTruthy()
  })

  it('survives a failed save: shows saveFailed and never verifies', async () => {
    store.save.mockResolvedValueOnce(false)
    const root = mount()
    fill(root, '[data-field="port"]', '8040')
    await click(root, '[data-act="verify-and-save"]')
    expect(root.querySelector('.ferr.show')?.textContent).toContain('保存失败')
    expect(store.verifyOne).not.toHaveBeenCalled()
    expect(emitted.saved).toBeUndefined()
  })

  it('blocks save and shows inline parse error for invalid regInfo JSON', async () => {
    const root = mount()
    fill(root, '[data-field="regInfo"]', '{not-json')
    await click(root, '[data-act="save"]')
    expect(root.querySelector('[data-error="regInfo"]')?.textContent).toContain('regInfo')
    expect(root.querySelector('.ferr.show')?.textContent).toContain('regInfo')
    expect(store.save).not.toHaveBeenCalled()
  })

  it('edit mode backfills endpoint/serviceKey/source/audit timestamps and sanitizes regInfo', () => {
    const root = mount('edit', baseService({
      serviceId: 'component.stt.sense-voice',
      serviceKey: 'node-a01/component.stt.sense-voice',
      source: 'agent',
      kind: 'stt',
      port: 8765,
      endpoint: 'http://10.0.0.9:8765',
      modelCardId: 'sensevoice-small',
      modelName: 'SenseVoiceSmall',
      regInfo: { group: 'speech', probeKey: 'stt:8765', vramGb: 4, keep: true }
    }))

    expect((root.querySelector('[data-field="serviceId"]') as HTMLInputElement).value).toBe('component.stt.sense-voice')
    expect((root.querySelector('[data-field="endpoint"]') as HTMLInputElement).value).toBe('http://10.0.0.9:8765')
    expect((root.querySelector('[data-field="serviceKey"]') as HTMLInputElement).value).toBe('node-a01/component.stt.sense-voice')
    expect(root.querySelector('[data-field="serviceKey"]')?.hasAttribute('readonly')).toBe(true)
    expect((root.querySelector('[data-field="source"]') as HTMLInputElement).value).toBe('Agent')
    expect(root.querySelector('[data-field="source"]')?.hasAttribute('readonly')).toBe(true)
    expect((root.querySelector('[data-field="createdAt"]') as HTMLInputElement).value).toBe('2026-12-01T00:00:00Z')
    expect((root.querySelector('[data-field="updatedAt"]') as HTMLInputElement).value).toBe('2026-12-20T00:00:00Z')
    expect((root.querySelector('[data-field="model"]') as HTMLInputElement).value).toBe('sensevoice-small')
    expect(root.querySelector('[data-field="modelName"]')?.textContent).toContain('SenseVoiceSmall')

    const regText = (root.querySelector('[data-field="regInfo"]') as HTMLTextAreaElement).value
    expect(regText).toContain('"group": "speech"')
    expect(regText).toContain('"keep": true')
    expect(regText).not.toContain('probeKey')
    expect(regText).not.toContain('vramGb')
  })

  it('shows matched machine workload summary (address/health/vram) read-only', () => {
    const root = mount('edit', baseService({
      serviceId: 'svc-llm', kind: 'llm', engine: 'vllm', port: 8040, machineId: 'node-a01'
    }))
    const region = root.querySelector('[data-region="workload"]')
    expect(region?.textContent).toContain('10.0.0.9:8040')
    expect(region?.textContent).toContain('/health')
    expect(region?.textContent).toContain('24 GB')
  })

  it('shows empty workload hint when machine and port do not match', () => {
    const root = mount('edit', baseService({
      serviceId: 'svc-x', kind: 'video', engine: '', port: 6666, machineId: 'node-a01'
    }))
    expect(root.querySelector('[data-region="workload"]')?.textContent).toContain('未匹配到')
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
    select(root, '[data-field="kind"]', 'music')
    await nextTick()
    const options = [...root.querySelectorAll('[data-field="engine"] option')].map((el) => (el as HTMLOptionElement).value)
    expect(options.length).toBeGreaterThan(0)
    expect((root.querySelector('[data-field="engine"]') as HTMLSelectElement).value).toBe(options[0])
  })

  it('restores a legacy concrete kind when editing an existing service', () => {
    const root = mount('edit', baseService({
      serviceId: 'component.stt.sense-voice', kind: 'stt', port: 8765, engine: 'sensevoice'
    }))
    expect((root.querySelector('[data-field="kind"]') as HTMLSelectElement).value).toBe('stt')
  })

  it('renders an explicit empty-machine option so machineId can be cleared', () => {
    const root = mount()
    const machineSelect = root.querySelector('[data-field="machine"]') as HTMLSelectElement
    expect([...machineSelect.options].some((o) => o.value === '')).toBe(true)
  })
})
