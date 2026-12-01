import { describe, expect, it } from 'vitest'

import type { ServiceRow } from '@/api/services'
import type { MachineRow } from './machines.viewmodel'
import {
  KIND_GROUPS,
  SERVICE_KINDS,
  SERVICE_KIND_VALUES,
  agentStateOf,
  checkKey,
  countByKind,
  enginesForKind,
  filterByKind,
  pageRange,
  pageSlice,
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

describe('services categories and paging', () => {
  const rows = [
    { serviceId: 's1', kind: 'stt', machineId: 'n1' },
    { serviceId: 's2', kind: 'tts', machineId: 'n1' },
    { serviceId: 's3', kind: 'llm', machineId: 'n1' },
    { serviceId: 's4', kind: 'endpoint', machineId: 'n2' },
    { serviceId: 's5', kind: 'pipeline', machineId: 'n2' }
  ] as ServiceRow[]

  it('groups speech, decision and vision kinds', () => {
    expect(filterByKind(rows, 'speech').map((r) => r.serviceId)).toEqual(['s1', 's2'])
    expect(filterByKind(rows, 'decision').map((r) => r.serviceId)).toEqual(['s3', 's4'])
    expect(filterByKind(rows, 'vision')).toEqual([])
    expect(filterByKind(rows, 'llm').map((r) => r.serviceId)).toEqual(['s3'])
    expect(filterByKind(rows, 'all')).toHaveLength(5)
  })

  it('counts by the same grouping as the filter', () => {
    expect(countByKind(rows, 'speech')).toBe(2)
    expect(countByKind(rows, 'decision')).toBe(2)
    expect(countByKind(rows, 'vision')).toBe(0)
    expect(countByKind(rows, 'all')).toBe(5)
  })

  it('slices pages and clamps the range', () => {
    expect(pageSlice(rows, 2, 2).map((r) => r.serviceId)).toEqual(['s3', 's4'])
    expect(pageSlice(rows, 3, 2).map((r) => r.serviceId)).toEqual(['s5'])
    expect(pageRange(2, 2, 5)).toEqual({ from: 3, to: 4, totalPages: 3 })
    expect(pageRange(1, 10, 0)).toEqual({ from: 0, to: 0, totalPages: 1 })
  })
})

describe('service kind registry', () => {
  it('exposes every category, legacy kind and the three new kinds', () => {
    for (const kind of [
      'pipeline', 'llm', 'embed', 'jepa', 'video', 'speech', 'decision', 'vision',
      'music', 'digital_human', 'image_gen', 'stt', 'tts', 'vad', 'ser', 'voiceprint', 'endpoint'
    ]) {
      expect(SERVICE_KIND_VALUES).toContain(kind)
      expect(enginesForKind(kind).length).toBeGreaterThan(0)
    }
    expect(SERVICE_KINDS).toHaveLength(17)
  })

  it('keeps category groups inclusive of their own value', () => {
    for (const kind of ['speech', 'decision', 'vision', 'music', 'digital_human', 'image_gen']) {
      expect(KIND_GROUPS[kind]).toContain(kind)
      expect(filterByKind([{ serviceId: 'x', kind, machineId: 'n' } as ServiceRow], kind)).toHaveLength(1)
    }
    expect(KIND_GROUPS.speech).toEqual(expect.arrayContaining(['stt', 'tts', 'vad', 'ser', 'voiceprint']))
  })
})
