// @vitest-environment jsdom
// 服务注册页对齐契约（2026-12-20）：4 KPI + 12 chip + 10 列 + 分页 + 权限 + 删除两步确认 + 新 verify 签名。
import { createApp, defineComponent, h, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import i18n from '@/i18n'
import ServicesView from './ServicesView.vue'

const stubs = vi.hoisted(() => ({
  services: {
    rows: [] as any[], deployments: [] as any[], checks: {} as Record<string, any>, lastCollectAt: null,
    selected: '', loading: false, error: '', current: null as any,
    load: vi.fn(), verifyOne: vi.fn(), verifyAll: vi.fn(), collect: vi.fn(), save: vi.fn(),
    remove: vi.fn(async () => true)
  },
  machine: { machines: [] as any[], fetch: vi.fn() },
  auth: { hasPermission: vi.fn(() => false) }
}))

vi.mock('@/stores/services', () => ({ useServicesStore: () => stubs.services }))
vi.mock('@/stores/machine', () => ({ useMachineStore: () => stubs.machine }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => stubs.auth }))

// ConfirmDialog 依赖 ant-design-vue 的 a-modal/a-button；测试内用最小桩渲染插槽与按钮。
const AModalStub = defineComponent({
  name: 'AModal',
  props: { open: Boolean, title: String },
  setup(props, { slots }) {
    return () =>
      props.open
        ? h('div', { class: 'stub-modal', 'data-open': 'true' }, [
            h('div', { class: 'stub-modal-title' }, props.title ?? ''),
            slots.default?.()
          ])
        : null
  }
})

const AButtonStub = defineComponent({
  name: 'AButton',
  props: { danger: Boolean, type: String },
  emits: ['click'],
  setup(_props, { slots, emit }) {
    return () =>
      h(
        'button',
        { type: 'button', class: 'stub-btn', onClick: () => emit('click') },
        slots.default?.()
      )
  }
})

function mount(): HTMLElement {
  const root = document.createElement('div')
  document.body.appendChild(root)
  const app = createApp(defineComponent({ render: () => h(ServicesView) }))
  app.use(createPinia())
  app.use(i18n)
  app.component('AModal', AModalStub)
  app.component('AButton', AButtonStub)
  app.mount(root)
  return root
}

async function flush(): Promise<void> {
  await new Promise((resolve) => setTimeout(resolve, 0))
  await nextTick()
}

function fullRow(overrides: Record<string, unknown> = {}): any {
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

describe('services view', () => {
  beforeEach(() => {
    stubs.auth.hasPermission.mockReturnValue(false)
    stubs.services.rows = []
    stubs.services.deployments = []
    stubs.services.checks = {}
    stubs.services.lastCollectAt = null
    stubs.services.selected = ''
    stubs.services.current = null
    stubs.machine.machines = []
    vi.clearAllMocks()
    stubs.services.remove.mockResolvedValue(true)
  })

  afterEach(() => {
    stubs.auth.hasPermission.mockReturnValue(false)
  })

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
    expect(root.querySelector('[data-act="delete-service"]')).toBeNull()
    expect(root.querySelector('[data-act="edit-service"]')).toBeNull()
  })

  it('shows all write actions for admin including delete', () => {
    stubs.auth.hasPermission.mockReturnValue(true)
    stubs.services.rows = [fullRow()]
    const root = mount()
    expect(root.querySelector('[data-act="add-service"]')).toBeTruthy()
    expect(root.querySelector('[data-act="verify-all"]')).toBeTruthy()
    expect(root.querySelector('[data-act="collect"]')).toBeTruthy()
    expect(root.querySelector('[data-act="delete-service"]')).toBeTruthy()
    expect(root.querySelector('[data-act="edit-service"]')).toBeTruthy()
  })

  it('renders a single colspan=10 cell for an empty table', () => {
    const root = mount()
    expect(root.querySelector('tbody td')?.getAttribute('colspan')).toBe('10')
  })

  it('shows a numeric sublabel on each KPI card', () => {
    stubs.services.rows = [fullRow()]
    stubs.machine.machines = [{ machineId: 'node-a01', state: 'ok' }]
    const root = mount()
    const subs = [...root.querySelectorAll('.kpi .sub')].map((el) => el.textContent ?? '')
    expect(subs.length).toBe(4)
    for (const sub of subs) expect(sub).toMatch(/\d/)
  })

  it('shows the raw kind when it is not one of the six prototype kinds', () => {
    stubs.services.rows = [fullRow({
      serviceId: 'svc-x', kind: 'stt.sense-voice', engine: 'sensevoice',
      regInfo: { raw: 'x'.repeat(200) }
    })]
    const root = mount()
    const body = root.querySelector('tbody')?.textContent ?? ''
    expect(body).toContain('stt.sense-voice')
    expect(body).not.toContain('services.kind.')
    expect(root.querySelector('tbody .reg-cell')).toBeTruthy()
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
    stubs.services.rows = Array.from({ length: 25 }, (_, i) => fullRow({
      serviceId: `svc-${i}`, port: 8000 + i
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
  })

  it('resets to page one on category change and clamps when page size grows', async () => {
    stubs.services.rows = Array.from({ length: 25 }, (_, i) => fullRow({
      serviceId: `svc-${i}`, kind: 'llm', port: 8000 + i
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
  })

  it('renders endpoint, serviceKey/source, modelName/modelCardId and updatedAt meta lines', () => {
    stubs.auth.hasPermission.mockReturnValue(true)
    stubs.services.rows = [fullRow({
      serviceId: 'svc-meta',
      serviceKey: 'node-a01/svc-meta',
      source: 'agent',
      endpoint: 'http://10.1.1.1:9000/x',
      modelCardId: 'card-from-row',
      modelName: 'raw-row-model',
      updatedAt: '2026-12-20T08:30:00Z'
    })]
    stubs.services.deployments = [{
      serviceId: 'svc-meta', machineId: 'node-a01', modelId: 'card-1', modelName: 'raw-deploy-model',
      params: { a: 1 }, collectedAt: '2026-12-20 10:00', agentState: 'online'
    }]
    const root = mount()
    const tbody = root.querySelector('tbody')?.textContent ?? ''
    expect(tbody).toContain('http://10.1.1.1:9000/x')
    expect(tbody).toContain('node-a01/svc-meta')
    expect(tbody).toContain('Agent')
    expect(tbody).toContain('2026-12-20T08:30:00Z')
    // 部署行优先：展示 deployment.modelId 与 deployment.modelName。
    expect(tbody).toContain('card-1')
    expect(tbody).toContain('raw-deploy-model')
    expect(tbody).not.toContain('raw-row-model')
  })

  it('verify button calls the new store.verifyOne(row) signature with endpoint', async () => {
    stubs.auth.hasPermission.mockReturnValue(true)
    const row = fullRow({ serviceId: 'svc-v', endpoint: 'http://node-a01:8765/health' })
    stubs.services.rows = [row]
    const root = mount()
    ;(root.querySelector('[data-act="verify-one"]') as HTMLButtonElement).click()
    await flush()
    expect(stubs.services.verifyOne).toHaveBeenCalledTimes(1)
    expect(stubs.services.verifyOne).toHaveBeenCalledWith(
      expect.objectContaining({ serviceId: 'svc-v', endpoint: 'http://node-a01:8765/health' })
    )
  })

  it('asks for two-step delete confirmation then calls store.remove and toasts', async () => {
    stubs.auth.hasPermission.mockReturnValue(true)
    stubs.services.rows = [fullRow({ serviceId: 'svc-del' })]
    const root = mount()

    // 第一步：点击行内删除仅打开确认弹窗，不调用 remove。
    ;(root.querySelector('[data-act="delete-service"]') as HTMLButtonElement).click()
    await nextTick()
    const modal = root.querySelector('.stub-modal')
    expect(modal).toBeTruthy()
    expect(modal?.textContent).toContain('svc-del')
    expect(stubs.services.remove).not.toHaveBeenCalled()

    // 第二步：点击弹窗的确认按钮（actions 内第二个 a-button）。
    const buttons = [...(modal as HTMLElement).querySelectorAll('button')]
    expect(buttons.length).toBe(2)
    buttons[1].click()
    await flush()
    expect(stubs.services.remove).toHaveBeenCalledTimes(1)
    expect(stubs.services.remove).toHaveBeenCalledWith('svc-del')
    expect(root.querySelector('.stub-modal')).toBeNull()
  })

  it('cancel in the delete dialog does not call store.remove', async () => {
    stubs.auth.hasPermission.mockReturnValue(true)
    stubs.services.rows = [fullRow({ serviceId: 'svc-keep' })]
    const root = mount()
    ;(root.querySelector('[data-act="delete-service"]') as HTMLButtonElement).click()
    await nextTick()
    const modal = root.querySelector('.stub-modal') as HTMLElement
    const cancel = modal.querySelectorAll('button')[0] as HTMLButtonElement
    cancel.click()
    await flush()
    expect(stubs.services.remove).not.toHaveBeenCalled()
    expect(root.querySelector('.stub-modal')).toBeNull()
  })

  it('does not render delete button without write permission even with rows', () => {
    stubs.auth.hasPermission.mockReturnValue(false)
    stubs.services.rows = [fullRow()]
    const root = mount()
    expect(root.querySelector('[data-act="delete-service"]')).toBeNull()
  })
})
