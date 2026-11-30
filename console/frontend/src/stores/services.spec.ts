import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  listServices: vi.fn(async () => ({ items: [] as Array<Record<string, unknown>> })),
  listServiceDeployments: vi.fn(async () => ({ items: [], checks: {}, lastCollectAt: null })),
  createService: vi.fn(async (body: Record<string, unknown>) => body as never),
  updateService: vi.fn(async (_id: string, body: Record<string, unknown>) => body as never),
  deleteService: vi.fn(async () => ({ serviceId: 'x', deleted: true })),
  issueMachineCommand: vi.fn(
    async (_machine?: string, _kind?: string, _serviceId?: string, _payload?: Record<string, unknown>) => ({}) as never
  ),
  listMachineCommands: vi.fn(async (_machine?: string) => [] as never)
}))

vi.mock('@/api/services', () => ({
  listServices: mocks.listServices,
  listServiceDeployments: mocks.listServiceDeployments,
  createService: mocks.createService,
  updateService: mocks.updateService,
  deleteService: mocks.deleteService
}))
vi.mock('@/api/machines', () => ({
  issueMachineCommand: mocks.issueMachineCommand,
  listMachineCommands: mocks.listMachineCommands
}))

import { useServicesStore } from './services'

function command(commandId: string, status: string) {
  return {
    commandId, machineId: 'node-a01', kind: 'verify_service', status,
    payload: {}, result: null, error: '', expiresAt: null,
    dispatchedAt: null, finishedAt: status === 'succeeded' ? '2026-11-30T10:00:00Z' : null,
    createdAt: '2026-11-30T09:59:00Z'
  }
}

describe('services store', () => {
  let store: ReturnType<typeof useServicesStore>

  beforeEach(async () => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    mocks.listServices.mockResolvedValue({ items: [] as never })
    mocks.listServiceDeployments.mockResolvedValue({ items: [], checks: {}, lastCollectAt: null } as never)
    store = useServicesStore()
    await store.load()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('verifyOne issues verify_service with the probe key, not the registry id', async () => {
    mocks.issueMachineCommand.mockResolvedValue({ commandId: 'cmd-1' } as never)
    mocks.listMachineCommands.mockResolvedValue([command('cmd-1', 'succeeded')] as never)

    const ok = await store.verifyOne('svc-a01-pipe', 'node-a01', 'pipeline', 8765)

    expect(ok).toBe(true)
    expect(mocks.issueMachineCommand).toHaveBeenCalledWith(
      'node-a01', 'verify_service', '', { service_id: 'pipeline:8765' }
    )
    expect(store.checks['service:svc-a01-pipe:node-a01'].ok).toBe(true)
  })

  it('verifyOne marks the check failed after the polling window expires', async () => {
    vi.useFakeTimers()
    mocks.issueMachineCommand.mockResolvedValue({ commandId: 'cmd-timeout' } as never)
    mocks.listMachineCommands.mockResolvedValue([command('cmd-timeout', 'dispatched')] as never)
    const running = store.verifyOne('svc-x', 'node-a01', 'llm', 8040)
    await vi.runAllTimersAsync()
    const ok = await running
    expect(ok).toBe(false)
    expect(store.checks['service:svc-x:node-a01'].status).toBe('expired')
  })

  it('verifyAll waits for each command to finish before issuing the next', async () => {
    vi.useFakeTimers()
    const order: string[] = []
    let aPolled = false

    mocks.listServices.mockResolvedValue({
      items: [
        { serviceId: 'svc-a', machineId: 'node-a01', kind: 'pipeline', port: 8765, engine: '', endpoint: '', state: 'registered', regInfo: {}, modelCardId: null },
        { serviceId: 'svc-b', machineId: 'node-b02', kind: 'llm', port: 8040, engine: '', endpoint: '', state: 'registered', regInfo: {}, modelCardId: null }
      ]
    } as never)
    await store.load()

    mocks.issueMachineCommand.mockImplementation(async (machine?: string) => {
      order.push(`issue-${machine}`)
      return { commandId: `cmd-${machine}` } as never
    })
    mocks.listMachineCommands.mockImplementation(async (machine?: string) => {
      if (machine === 'node-a01' && !aPolled) {
        aPolled = true
        order.push('pending-A')
        return [command('cmd-node-a01', 'dispatched')] as never
      }
      order.push(`done-${machine}`)
      return [{ ...command(`cmd-${machine}`, 'succeeded'), machineId: machine }] as never
    })

    const running = store.verifyAll()
    await vi.runAllTimersAsync()
    await running

    expect(order).toEqual([
      'issue-node-a01', 'pending-A', 'done-node-a01',
      'issue-node-b02', 'done-node-b02'
    ])
  })
})
