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
import type { ServiceFormState } from '@/views/services.viewmodel'

function command(commandId: string, status: string, result: unknown = null) {
  return {
    commandId, machineId: 'node-a01', kind: 'health_check', status,
    payload: {}, result, error: '', expiresAt: null,
    dispatchedAt: null, finishedAt: status === 'succeeded' ? '2026-12-20T10:00:00Z' : null,
    createdAt: '2026-12-20T09:59:00Z'
  }
}

function form(overrides: Partial<ServiceFormState> = {}): ServiceFormState {
  return {
    serviceId: 'svc-new',
    machineId: 'node-a01',
    kind: 'pipeline',
    engine: 'pipeline',
    model: '',
    portText: '8765',
    endpoint: 'http://node-a01:8765',
    regInfoText: '{}',
    enabled: true,
    serviceKey: '',
    source: 'manual',
    createdAt: null,
    updatedAt: null,
    ...overrides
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

  it('verifyOne issues health_check with probe service_id plus endpoint/url when endpoint exists', async () => {
    mocks.issueMachineCommand.mockResolvedValue({ commandId: 'cmd-1' } as never)
    mocks.listMachineCommands.mockResolvedValue([command('cmd-1', 'succeeded', { ok: true })] as never)

    const ok = await store.verifyOne({
      serviceId: 'svc-a01-pipe', machineId: 'node-a01', kind: 'pipeline', port: 8765,
      endpoint: 'http://node-a01:8765/health'
    })

    expect(ok).toBe(true)
    expect(mocks.issueMachineCommand).toHaveBeenCalledWith(
      'node-a01', 'health_check', '', {
        service_id: 'pipeline:8765',
        endpoint: 'http://node-a01:8765/health',
        url: 'http://node-a01:8765/health'
      }
    )
    expect(store.checks['service:svc-a01-pipe:node-a01'].ok).toBe(true)
    expect(store.checks['service:svc-a01-pipe:node-a01'].commandKind).toBe('health_check')
  })

  it('verifyOne omits endpoint/url keys when the row has no endpoint', async () => {
    mocks.issueMachineCommand.mockResolvedValue({ commandId: 'cmd-noep' } as never)
    mocks.listMachineCommands.mockResolvedValue([command('cmd-noep', 'succeeded')] as never)

    const ok = await store.verifyOne({
      serviceId: 'svc-a01-pipe', machineId: 'node-a01', kind: 'pipeline', port: 8765, endpoint: ''
    })

    expect(ok).toBe(true)
    expect(mocks.issueMachineCommand).toHaveBeenCalledWith(
      'node-a01', 'health_check', '', { service_id: 'pipeline:8765' }
    )
  })

  it('verifyOne treats succeeded command with result.ok === false as failed', async () => {
    mocks.issueMachineCommand.mockResolvedValue({ commandId: 'cmd-bad' } as never)
    mocks.listMachineCommands.mockResolvedValue([
      command('cmd-bad', 'succeeded', { ok: false, error: 'connection refused' })
    ] as never)

    const ok = await store.verifyOne({
      serviceId: 'svc-x', machineId: 'node-a01', kind: 'llm', port: 8040, endpoint: 'http://x:8040'
    })

    expect(ok).toBe(false)
    expect(store.checks['service:svc-x:node-a01'].ok).toBe(false)
  })

  it('verifyOne marks the check failed after the polling window expires', async () => {
    vi.useFakeTimers()
    mocks.issueMachineCommand.mockResolvedValue({ commandId: 'cmd-timeout' } as never)
    mocks.listMachineCommands.mockResolvedValue([command('cmd-timeout', 'dispatched')] as never)
    const running = store.verifyOne({
      serviceId: 'svc-x', machineId: 'node-a01', kind: 'llm', port: 8040, endpoint: ''
    })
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
        { serviceId: 'svc-a', serviceKey: 'svc-a', source: 'manual', machineId: 'node-a01', kind: 'pipeline', port: 8765, engine: '', endpoint: 'http://a:8765', state: 'registered', regInfo: {}, modelCardId: null, modelName: null, createdAt: null, updatedAt: null },
        { serviceId: 'svc-b', serviceKey: 'svc-b', source: 'agent', machineId: 'node-b02', kind: 'llm', port: 8040, engine: '', endpoint: '', state: 'registered', regInfo: {}, modelCardId: null, modelName: null, createdAt: null, updatedAt: null }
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
    // 新链路统一使用 health_check 命令类型。
    expect(mocks.issueMachineCommand.mock.calls[0]?.[1]).toBe('health_check')
  })

  it('save create submits explicit endpoint, null for empty port, sanitized regInfo and modelCardId', async () => {
    const ok = await store.save(
      form({
        portText: '   ',
        endpoint: '  http://node-a01:9000/x  ',
        model: '   ',
        regInfoText: JSON.stringify({
          group: 'g1',
          description: 'd',
          probeKey: 'pipeline:9000',
          vramGb: 24,
          settings: { a: 1 }
        })
      }),
      'create'
    )

    expect(ok).toBe(true)
    expect(mocks.createService).toHaveBeenCalledTimes(1)
    const body = mocks.createService.mock.calls[0]?.[0] as Record<string, unknown>
    expect(body).toMatchObject({
      serviceId: 'svc-new',
      machineId: 'node-a01',
      kind: 'pipeline',
      port: null,
      endpoint: 'http://node-a01:9000/x',
      state: 'registered',
      modelCardId: null
    })
    expect(body.regInfo).toEqual({ group: 'g1', description: 'd', settings: { a: 1 } })
    expect(body.regInfo).not.toHaveProperty('probeKey')
    expect(body.regInfo).not.toHaveProperty('vramGb')
    expect(body).not.toHaveProperty('serviceKey')
  })

  it('save create keeps a filled numeric port as number (no Number("")=0)', async () => {
    const ok = await store.save(form({ portText: '8040', model: 'qwen3-asr-1.7b' }), 'create')
    expect(ok).toBe(true)
    const body = mocks.createService.mock.calls[0]?.[0] as Record<string, unknown>
    expect(body.port).toBe(8040)
    expect(body.modelCardId).toBe('qwen3-asr-1.7b')
  })

  it('save edit calls updateService with the id and does not call createService', async () => {
    const ok = await store.save(form({ serviceId: 'svc-edit', portText: '' }), 'edit')
    expect(ok).toBe(true)
    expect(mocks.updateService).toHaveBeenCalledTimes(1)
    expect(mocks.updateService).toHaveBeenCalledWith(
      'svc-edit',
      expect.objectContaining({ serviceId: 'svc-edit', port: null, endpoint: 'http://node-a01:8765' })
    )
    expect(mocks.createService).not.toHaveBeenCalled()
  })

  it('save returns false and never calls the API when regInfo JSON is invalid', async () => {
    const ok = await store.save(form({ regInfoText: '{not-json' }), 'create')
    expect(ok).toBe(false)
    expect(mocks.createService).not.toHaveBeenCalled()
    expect(store.error).toBeTruthy()
  })

  it('remove deletes via DELETE /services/{id}, clears selection and reloads', async () => {
    mocks.listServices.mockResolvedValue({ items: [] as never })
    store.selected = 'svc-gone'
    const ok = await store.remove('svc-gone')
    expect(ok).toBe(true)
    expect(mocks.deleteService).toHaveBeenCalledWith('svc-gone')
    expect(store.selected).toBe('')
    expect(mocks.listServices).toHaveBeenCalled()
  })

  it('remove surfaces failure and keeps state when DELETE rejects', async () => {
    mocks.deleteService.mockRejectedValueOnce(new Error('403'))
    store.selected = 'svc-keep'
    const ok = await store.remove('svc-keep')
    expect(ok).toBe(false)
    expect(store.error).toContain('403')
    expect(store.selected).toBe('svc-keep')
  })
})
