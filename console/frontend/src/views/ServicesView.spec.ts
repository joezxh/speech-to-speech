// @vitest-environment jsdom
// 服务注册页对齐原型（2026-11-30）：4 KPI + 6 chip + 10 列 + operator 无写按钮。
import { createApp, defineComponent, h } from 'vue'
import { createPinia } from 'pinia'
import { describe, expect, it, vi } from 'vitest'

import i18n from '@/i18n'
import ServicesView from './ServicesView.vue'

const stubs = vi.hoisted(() => ({
  services: {
    rows: [], deployments: [], checks: {}, lastCollectAt: null,
    selected: '', loading: false, error: '', current: null,
    load: vi.fn(), verifyOne: vi.fn(), verifyAll: vi.fn(), collect: vi.fn(), save: vi.fn(), remove: vi.fn()
  },
  machine: { machines: [], fetch: vi.fn() },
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

  it('renders a single colspan=10 cell for an empty table', () => {
    const root = mount()
    expect(root.querySelector('tbody td')?.getAttribute('colspan')).toBe('10')
  })
})
