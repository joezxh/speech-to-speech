import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  listModels: vi.fn(async () => ({ items: [] as Array<Record<string, unknown>>, total: 0 })),
  listProviders: vi.fn(async () => ({ items: [], total: 0 })),
  listBackends: vi.fn(async () => ({ items: [] as Array<Record<string, unknown>>, total: 0 })),
  createBackend: vi.fn(async (_body: Record<string, unknown>) => ({}) as never),
  updateBackend: vi.fn(async (_key: string, _body: Record<string, unknown>) => ({}) as never),
  deleteBackend: vi.fn(async (_key: string) => ({ deleted: true, backendKey: _key }))
}))

vi.mock('@/api/models', () => ({
  listModels: mocks.listModels,
  listProviders: mocks.listProviders,
  listBackends: mocks.listBackends,
  createBackend: mocks.createBackend,
  updateBackend: mocks.updateBackend,
  deleteBackend: mocks.deleteBackend
}))
vi.mock('@/api/services', () => ({ listServices: vi.fn(async () => ({ items: [] })) }))

import { useModelsStore } from './models'

function backendRow(key: string, overrides: Record<string, unknown> = {}) {
  return {
    backendKey: key,
    name: key.split('.').at(-1) || key,
    kind: 'stt',
    configPrefix: 'stt',
    vramMb: null,
    capabilities: {},
    requiredExtra: null,
    paramSchema: {},
    displayName: '',
    description: '',
    notes: '',
    status: 'implemented',
    docUrl: null,
    source: 'builtin_seed',
    syncedAt: null,
    ...overrides
  }
}

describe('models store backend CRUD', () => {
  let store: ReturnType<typeof useModelsStore>

  beforeEach(async () => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    mocks.listModels.mockResolvedValue({ items: [], total: 0 } as never)
    mocks.listProviders.mockResolvedValue({ items: [], total: 0 } as never)
    mocks.listBackends.mockResolvedValue({ items: [backendRow('stt.seed')], total: 1 } as never)
    store = useModelsStore()
    await store.load()
  })

  it('createBackend 成功后新后端即时进入列表', async () => {
    const created = backendRow('llm.mine', { source: 'user', displayName: '自建' })
    mocks.createBackend.mockResolvedValueOnce(created as never)

    const result = await store.createBackend({ backendName: 'llm.mine', kind: 'llm' })

    expect(result).toEqual(created)
    expect(store.backends.map((b: { backendKey: string }) => b.backendKey)).toEqual(['stt.seed', 'llm.mine'])
    expect(store.error).toBe('')
  })

  it('createBackend 失败时写入错误且不改动列表', async () => {
    mocks.createBackend.mockRejectedValueOnce(new Error('409 conflict'))

    const result = await store.createBackend({ backendName: 'stt.seed', kind: 'stt' })

    expect(result).toBeNull()
    expect(store.error).toBe('409 conflict')
    expect(store.backends).toHaveLength(1)
  })

  it('updateBackend 成功后原位替换对应行', async () => {
    const updated = backendRow('stt.seed', { notes: '新备注' })
    mocks.updateBackend.mockResolvedValueOnce(updated as never)

    const result = await store.updateBackend('stt.seed', { notes: '新备注' })

    expect(result?.notes).toBe('新备注')
    expect(store.backends).toHaveLength(1)
    expect(store.backends[0]?.notes).toBe('新备注')
  })

  it('removeBackend 成功后本地移除该行', async () => {
    mocks.deleteBackend.mockResolvedValueOnce({ deleted: true, backendKey: 'stt.seed' })

    const ok = await store.removeBackend('stt.seed')

    expect(ok).toBe(true)
    expect(store.backends).toHaveLength(0)
  })
})
