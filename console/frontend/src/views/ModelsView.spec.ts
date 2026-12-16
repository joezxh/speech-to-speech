// @vitest-environment jsdom
// 同步按钮只属于后端 Tab；供应商/模型卡片 Tab 不显示、不触发同步（用户 2026-12-16 要求）。
import { createApp, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  load: vi.fn(async () => {}),
  collect: vi.fn(async () => []),
  sync: vi.fn(async () => null),
  syncFromMachines: vi.fn(async () => null),
  hasPermission: vi.fn(() => true)
}))

const store = {
  rows: [{ modelId: 'm1', backendName: 'llm.transformers' }],
  providers: [{ providerId: 'self' }],
  backends: [{ backendKey: 'llm.transformers' }],
  loading: false,
  lastSyncedAt: null,
  lastSyncResult: null,
  lastSyncError: '',
  lastSyncScope: 'all' as const,
  load: mocks.load,
  collect: mocks.collect,
  sync: mocks.sync,
  syncFromMachines: mocks.syncFromMachines,
  loadBackends: vi.fn(async () => {}),
  loadProviders: vi.fn(async () => {})
}

vi.mock('@/stores/models', () => ({ useModelsStore: () => store }))
vi.mock('@/stores/auth', () => ({ useAuthStore: () => ({ hasPermission: mocks.hasPermission }) }))
vi.mock('@/stores/cluster', () => ({
  useClusterStore: () => ({ current: 'c1', load: vi.fn(async () => {}) })
}))
vi.mock('@/stores/machine', () => ({
  useMachineStore: () => ({ machines: [], fetch: vi.fn(async () => {}) })
}))
vi.mock('@/composables/useToast', () => ({ useToast: () => ({ push: vi.fn(), state: {} }) }))
vi.mock('vue-i18n', () => ({ useI18n: () => ({ t: (key: string) => key }) }))

vi.mock('@/components/proto/PKpi.vue', async () => {
  const { h } = await import('vue')
  return { default: { setup: () => () => h('div', { class: 'stub' }) } }
})
vi.mock('@/components/models/ProviderTab.vue', async () => {
  const { h } = await import('vue')
  return { default: { setup: () => () => h('div', { class: 'stub' }) } }
})
vi.mock('@/components/models/BackendTab.vue', async () => {
  const { h } = await import('vue')
  return { default: { setup: () => () => h('div', { class: 'stub' }) } }
})
vi.mock('@/components/models/CardTab.vue', async () => {
  const { h } = await import('vue')
  return { default: { setup: () => () => h('div', { class: 'stub' }) } }
})
vi.mock('@/components/proto/MachineCollectDialog.vue', async () => {
  const { h } = await import('vue')
  return { default: { setup: () => () => h('div', { class: 'stub' }) } }
})
vi.mock('@/components/proto/SyncResultDialog.vue', async () => {
  const { h } = await import('vue')
  return { default: { setup: () => () => h('div', { class: 'stub' }) } }
})

import ModelsView from './ModelsView.vue'

let app: ReturnType<typeof createApp> | null = null
let root: HTMLDivElement | null = null

function mount() {
  root = document.createElement('div')
  document.body.appendChild(root)
  app = createApp(ModelsView)
  app.mount(root)
}

afterEach(() => {
  app?.unmount(); root?.remove(); app = null; root = null
  vi.clearAllMocks()
  mocks.hasPermission.mockReturnValue(true)
})

describe('ModelsView sync action visibility', () => {
  it('shows sync actions only on the backends tab', async () => {
    mount()
    await nextTick(); await nextTick()
    const tabs = root?.querySelectorAll('.mt-tab')
    expect(tabs).toHaveLength(3)
    // 默认停在模型卡片 Tab
    expect(root?.querySelector('[data-model-sync-actions]')).toBeNull()

    ;(tabs?.[0] as HTMLButtonElement).click(); await nextTick()
    expect(root?.querySelector('[data-model-sync-actions]')).toBeNull()

    ;(tabs?.[1] as HTMLButtonElement).click(); await nextTick()
    expect(root?.querySelector('[data-model-sync-actions]')).not.toBeNull()
    expect(root?.querySelectorAll('[data-model-sync-actions] button')).toHaveLength(3)

    ;(tabs?.[2] as HTMLButtonElement).click(); await nextTick()
    expect(root?.querySelector('[data-model-sync-actions]')).toBeNull()
  })

  it('hides sync actions without console:model:sync permission', async () => {
    mocks.hasPermission.mockReturnValue(false)
    mount(); await nextTick(); await nextTick()
    ;(root?.querySelectorAll('.mt-tab')[1] as HTMLButtonElement).click(); await nextTick()
    expect(root?.querySelector('[data-model-sync-actions]')).toBeNull()
  })
})
