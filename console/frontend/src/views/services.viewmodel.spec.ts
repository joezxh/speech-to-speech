import { describe, expect, it } from 'vitest'

import type { ServiceRow } from '@/api/services'
import type { MachineRow } from './machines.viewmodel'
import {
  agentStateOf,
  checkKey,
  probeKeyFor,
  servicesKpi,
  validateServiceForm
} from './services.viewmodel'

describe('services viewmodel', () => {
  it('probeKeyFor uses kind:port and falls back to kind', () => {
    expect(probeKeyFor('pipeline', 8765)).toBe('pipeline:8765')
    expect(probeKeyFor('llm', null)).toBe('llm')
  })

  it('agentStateOf maps machine state', () => {
    expect(agentStateOf({ state: 'ok' } as MachineRow)).toBe('online')
    expect(agentStateOf({ state: 'warn' } as MachineRow)).toBe('degraded')
    expect(agentStateOf({ state: 'draining' } as MachineRow)).toBe('draining')
    expect(agentStateOf({ state: 'bad' } as MachineRow)).toBe('offline')
    expect(agentStateOf(undefined, 'online')).toBe('online')
  })

  it('validateServiceForm reports port, model, duplicate in that order', () => {
    const rows = [{ serviceId: 'other', machineId: 'node-a01', kind: 'pipeline', port: 8765 } as ServiceRow]
    const base = {
      serviceId: 'x', machineId: 'node-a01', kind: 'llm', engine: 'vllm',
      model: 'qwen', portText: '8040', vram: 0, enabled: true
    }
    expect(validateServiceForm({ ...base, portText: '12a' }, rows, '')).toBe('services.validation.badPort')
    expect(validateServiceForm({ ...base, model: '' }, rows, '')).toBe('services.validation.badModel')
    expect(validateServiceForm({ ...base, portText: '8765' }, rows, '')).toBe('services.validation.dupPort')
    expect(validateServiceForm(base, rows, '')).toBe('')
  })

  it('checkKey matches prototype colon form', () => {
    expect(checkKey('svc-1', 'node-a01')).toBe('service:svc-1:node-a01')
  })

  it('servicesKpi counts services, nodes, links, online agents and verified checks', () => {
    const rows = [
      { serviceId: 'svc-1', machineId: 'node-a01', kind: 'pipeline', port: 8765 } as ServiceRow,
      { serviceId: 'svc-2', machineId: 'node-a01', kind: 'llm', port: 8040 } as ServiceRow,
      { serviceId: 'svc-3', machineId: 'node-b02', kind: 'embed', port: 8040 } as ServiceRow
    ]
    const machines = [
      { machineId: 'node-a01', state: 'ok' } as MachineRow,
      { machineId: 'node-b02', state: 'bad' } as MachineRow
    ]
    const deployments = [
      { machineId: 'node-a01', serviceId: 'svc-1', modelId: 'm1', params: {}, collectedAt: null, agentState: 'online', verifiedAt: null },
      { machineId: 'node-a01', serviceId: 'svc-2', modelId: 'm2', params: {}, collectedAt: null, agentState: 'online', verifiedAt: null }
    ]
    const checks = { 'service:svc-1:node-a01': { ok: true, at: '', status: 'succeeded', error: '' } }
    const kpi = servicesKpi(rows, deployments, checks, machines)
    expect(kpi.services).toBe(3)
    expect(kpi.nodes).toBe(2)
    expect(kpi.linked).toBe(2)
    expect(kpi.deployed).toBe(1)
    expect(kpi.online).toBe(1)
    expect(kpi.verified).toBe(1)
  })
})
