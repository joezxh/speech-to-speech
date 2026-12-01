// @vitest-environment jsdom
// 服务注册页对齐原型（2026-11-30）：4 KPI + 9 chip + 10 列 + 分页 + operator 无写按钮。
import { createApp, defineComponent, h, nextTick } from 'vue'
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
    expect(root.querySelectorAll('.chip').length).toBe(12)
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

  it('renders nine category chips including the three new groups', () => {
    const root = mount()
    expect(root.querySelectorAll('.chip').length).toBe(12)
    const labels = [...root.querySelectorAll('.chip')].map((el) => el.textContent ?? '')
    expect(labels.some((s) => s.includes('语音类型'))).toBe(true)
    expect(labels.some((s) => s.includes('决策类型'))).toBe(true)
    expect(labels.some((s) => s.includes('视觉理解'))).toBe(true)
    expect(labels.some((s) => s.includes('音乐生成'))).toBe(true)
    expect(labels.some((s) => s.includes('数字人'))).toBe(true)
    expect(labels.some((s) => s.includes('图片生成'))).toBe(true)
  })

  it('renders a pager with prev/next and clamps the page', async () => {
    stubs.services.rows = Array.from({ length: 25 }, (_, i) => ({
      serviceId: `svc-${i}`, machineId: 'node-a01', kind: 'llm', port: 8000 + i,
      engine: '', endpoint: '', state: 'registered', regInfo: {}, modelCardId: null
    }))
    const root = mount()
    expect(root.querySelector('.pager')).toBeTruthy()
    const range = root.querySelector('.pager .muted')?.textContent ?? ''
    expect(range).toContain('10')
    expect(range).toContain('25')
    const prev = root.querySelector('[data-act="page-prev"]') as HTMLButtonElement
    const next = root.querySelector('[data-act="page-next"]') as HTMLButtonElement
    expect(prev.disabled).toBe(true)
    next.click()
    await nextTick()
    expect(prev.disabled).toBe(false)
    stubs.services.rows = []
  })

  it('resets to page one on category change and clamps when page size grows', async () => {
    stubs.services.rows = Array.from({ length: 25 }, (_, i) => ({
      serviceId: `svc-${i}`, machineId: 'node-a01', kind: 'llm', port: 8000 + i,
      engine: '', endpoint: '', state: 'registered', regInfo: {}, modelCardId: null
    }))
    const root = mount()
    const next = root.querySelector('[data-act="page-next"]') as HTMLButtonElement
    next.click()
    next.click()
    await nextTick()
    expect(root.querySelector('.pager')?.textContent).toContain('21-25 / 25')

    const speech = [...root.querySelectorAll('.chip')].find((el) => (el.textContent ?? '').includes('语音类型')) as HTMLButtonElement
    speech.click()
    await nextTick()
    expect(root.querySelector('[data-act="page-prev"]')?.hasAttribute('disabled')).toBe(true)
    expect(root.querySelector('tbody td')?.getAttribute('colspan')).toBe('10')

    const all = [...root.querySelectorAll('.chip')].find((el) => (el.textContent ?? '').includes('all')) as HTMLButtonElement
    all.click()
    await nextTick()
    expect(root.querySelector('.pager')?.textContent).toContain('1-10 / 25')

    const select = root.querySelector('.pager select') as HTMLSelectElement
    select.value = '50'
    select.dispatchEvent(new Event('change'))
    await nextTick()
    expect(root.querySelector('.pager')?.textContent).toContain('1-25 / 25')
    stubs.services.rows = []
  })
})
