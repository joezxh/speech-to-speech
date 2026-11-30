// @vitest-environment jsdom
// 服务注册页对齐原型（2026-11-30）：4 KPI + 6 chip + 10 列 + operator 无写按钮。
import { createApp, defineComponent, h } from 'vue'
import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'

import i18n from '@/i18n'
import ServicesView from './ServicesView.vue'

const stubs = vi.hoisted(() => ({
  services: {
    rows: [] as any[], deployments: [] as any[], checks: {} as Record<string, any>, lastCollectAt: null,
    selected: '', loading: false, error: '', current: null as any,
    load: vi.fn(), verifyOne: vi.fn(), verifyAll: vi.fn(), collect: vi.fn(), save: vi.fn(), remove: vi.fn()
  },
  machine: { machines: [] as any[], fetch: vi.fn() },
  auth: { hasPermission: vi.fn(() => false) }
}))

vi.mock('@/stores/services', () => ({ useServicesStore: () => stubs.services }))
vi.mock('@/stores/machine', () => ({ useMachineStore: () => stubs.machine }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => stubs.auth }))

function mount(): HTMLElement {
  const root = document.createElement('div')
  document.body.appendChild(root)
  const app = createApp(defineComponent({ render: () => h(ServicesView) }))
  app.use(createPinia())
  app.use(i18n)
  app.mount(root)
  return root
}

describe('services view', () => {
  it('renders prototype blocks', () => {
    const root = mount()
    expect(root.querySelectorAll('.kpi').length).toBe(4)
    expect(root.querySelectorAll('.chip').length).toBe(6)
    expect(root.querySelectorAll('.tbl thead th').length).toBe(10)
    expect(root.querySelector('.card h3 .hint')).toBeTruthy()
    expect(root.querySelector('p.note')).toBeTruthy()
  })

  it('hides all write actions for operator', () => {
    const root = mount()
    expect(root.querySelector('[data-act="add-service"]')).toBeNull()
    expect(root.querySelector('[data-act="verify-all"]')).toBeNull()
    expect(root.querySelector('[data-act="collect"]')).toBeNull()
    expect(root.querySelector('[data-act="verify-one"]')).toBeNull()
  })

  it('shows all write actions for admin', () => {
    stubs.auth.hasPermission.mockReturnValue(true)
    const root = mount()
    expect(root.querySelector('[data-act="add-service"]')).toBeTruthy()
    expect(root.querySelector('[data-act="verify-all"]')).toBeTruthy()
    expect(root.querySelector('[data-act="collect"]')).toBeTruthy()
    stubs.auth.hasPermission.mockReturnValue(false)
  })

  it('renders a single colspan=10 cell for an empty table', () => {
    const root = mount()
    expect(root.querySelector('tbody td')?.getAttribute('colspan')).toBe('10')
  })

  it('shows a numeric sublabel on each KPI card', () => {
    stubs.services.rows = [{
      serviceId: 'svc-1', machineId: 'node-a01', kind: 'pipeline', port: 8765,
      engine: '', endpoint: '', state: 'registered', regInfo: {}, modelCardId: null
    }]
    stubs.machine.machines = [{ machineId: 'node-a01', state: 'ok' }]
    const root = mount()
    const subs = [...root.querySelectorAll('.kpi .sub')].map((el) => el.textContent ?? '')
    expect(subs.length).toBe(4)
    for (const sub of subs) expect(sub).toMatch(/\d/)
    stubs.services.rows = []
    stubs.machine.machines = []
  })

  it('shows the raw kind when it is not one of the six prototype kinds', () => {
    stubs.services.rows = [{
      serviceId: 'svc-x', machineId: 'node-a01', kind: 'stt.sense-voice', port: 8765,
      engine: 'sensevoice', endpoint: '', state: 'registered',
      regInfo: { raw: 'x'.repeat(200) }, modelCardId: null
    }]
    const root = mount()
    const body = root.querySelector('tbody')?.textContent ?? ''
    expect(body).toContain('stt.sense-voice')
    expect(body).not.toContain('services.kind.')
    expect(root.querySelector('tbody .reg-cell')).toBeTruthy()
    stubs.services.rows = []
  })
})
