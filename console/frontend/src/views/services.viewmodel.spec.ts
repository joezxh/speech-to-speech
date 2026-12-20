import { describe, expect, it } from 'vitest'

import type { ServiceRow } from '@/api/services'
import type { MachineRow } from './machines.viewmodel'
import {
  KIND_GROUPS,
  SERVICE_KINDS,
  SERVICE_KIND_VALUES,
  agentStateOf,
  answeredDeleteConfirm,
  askingDeleteConfirm,
  checkKey,
  closedDeleteConfirm,
  countByKind,
  deleteAllowed,
  deleteConfirmParams,
  enginesForKind,
  filterByKind,
  findWorkload,
  pageRange,
  pageSlice,
  parseEndpoint,
  parsePortText,
  parseRegInfoText,
  probeKeyFor,
  sanitizeRegInfo,
  servicesKpi,
  sourceTagClass,
  validateServiceForm,
  workloadSummary,
  type ServiceFormState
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

  it('validateServiceForm allows empty model/port and reports port/endpoint/regInfo/duplicate', () => {
    const rows = [{ serviceId: 'other', machineId: 'node-a01', kind: 'pipeline', port: 8765 } as ServiceRow]
    const base: ServiceFormState = {
      serviceId: 'x', machineId: 'node-a01', kind: 'llm', engine: 'vllm',
      model: '', portText: '8040', endpoint: '', regInfoText: '{}', enabled: true
    }
    // 模型不再必填：空模型 + 合法端口通过。
    expect(validateServiceForm({ ...base, model: '' }, rows, '')).toBe('')
    // 端口可空：空串合法（提交 null）。
    expect(validateServiceForm({ ...base, portText: '' }, rows, '')).toBe('')
    // 单位数端口合法。
    expect(validateServiceForm({ ...base, portText: '1' }, rows, '')).toBe('')
    // 非法端口（非数字 / 0 / 超范围）。
    expect(validateServiceForm({ ...base, portText: '12a' }, rows, '')).toBe('services.validation.badPort')
    expect(validateServiceForm({ ...base, portText: '0' }, rows, '')).toBe('services.validation.badPort')
    expect(validateServiceForm({ ...base, portText: '65536' }, rows, '')).toBe('services.validation.badPort')
    // endpoint 校验。
    expect(validateServiceForm({ ...base, endpoint: 'not-a-url' }, rows, '')).toBe('services.validation.badEndpoint')
    expect(validateServiceForm({ ...base, endpoint: 'ftp://h' }, rows, '')).toBe('services.validation.badEndpoint')
    expect(validateServiceForm({ ...base, endpoint: 'http://node-a01:9000/health' }, rows, '')).toBe('')
    expect(validateServiceForm({ ...base, endpoint: 'wss://host:8443/ws' }, rows, '')).toBe('')
    // regInfo JSON 校验。
    expect(validateServiceForm({ ...base, regInfoText: '{bad' }, rows, '')).toBe('services.validation.badRegInfo')
    expect(validateServiceForm({ ...base, regInfoText: '[1,2]' }, rows, '')).toBe('services.validation.badRegInfo')
    // 同机端口重复（空端口不参与重复判断）。
    expect(validateServiceForm({ ...base, portText: '8765' }, rows, '')).toBe('services.validation.dupPort')
    // 编辑自身端口不判重。
    expect(validateServiceForm({ ...base, portText: '8765' }, rows, 'other')).toBe('')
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

describe('service form parsers', () => {
  it('parsePortText returns null for empty, number for valid and undefined for invalid', () => {
    expect(parsePortText('')).toBeNull()
    expect(parsePortText('   ')).toBeNull()
    expect(parsePortText('1')).toBe(1)
    expect(parsePortText(' 65535 ')).toBe(65535)
    expect(parsePortText('0')).toBeUndefined()
    expect(parsePortText('65536')).toBeUndefined()
    expect(parsePortText('80a')).toBeUndefined()
    expect(parsePortText('80.5')).toBeUndefined()
  })

  it('parseEndpoint accepts empty and http/https/ws/wss only', () => {
    expect(parseEndpoint('')).toEqual({ ok: true, value: '' })
    expect(parseEndpoint('  ')).toEqual({ ok: true, value: '' })
    expect(parseEndpoint('http://h:1/a?x=1').ok).toBe(true)
    expect(parseEndpoint('https://h').ok).toBe(true)
    expect(parseEndpoint('ws://h:9').ok).toBe(true)
    expect(parseEndpoint('wss://h/ws').ok).toBe(true)
    expect(parseEndpoint('h:8080').ok).toBe(false)
    expect(parseEndpoint('ftp://h').ok).toBe(false)
  })

  it('parseRegInfoText accepts empty/object and rejects malformed or non-object JSON', () => {
    expect(parseRegInfoText('')).toEqual({ ok: true, value: {} })
    expect(parseRegInfoText('{"a":1}')).toEqual({ ok: true, value: { a: 1 } })
    expect(parseRegInfoText('{bad').ok).toBe(false)
    expect(parseRegInfoText('[1]').ok).toBe(false)
    expect(parseRegInfoText('null').ok).toBe(false)
    expect(parseRegInfoText('"x"').ok).toBe(false)
  })

  it('sanitizeRegInfo strips probeKey/vramGb and undefined while keeping other metadata', () => {
    expect(sanitizeRegInfo({ group: 'g', probeKey: 'pipeline:1', vramGb: 24, keep: 0, skip: undefined })).toEqual({
      group: 'g',
      keep: 0
    })
  })
})

describe('workload matching and summary', () => {
  const machine = {
    machineId: 'node-a01',
    workloads: [
      { kind: 'llm', engine: 'vllm', port: 8040, publicAddr: '10.0.0.9:8040', healthPath: '/health', vramGb: 24 },
      { kind: 'pipeline', engine: 'pipeline', port: 8765, listenAddr: '0.0.0.0:8765' },
      { kind: 'stt', engine: 'funasr', listen: '127.0.0.1:10095', healthPath: '/ready' }
    ]
  } as unknown as MachineRow

  it('findWorkload matches machine workloads by port first', () => {
    const wl = findWorkload(machine, 8040, 'llm')
    expect(wl?.kind).toBe('llm')
    expect(workloadSummary(wl)?.address).toBe('10.0.0.9:8040')
    expect(workloadSummary(wl)?.healthPath).toBe('/health')
    expect(workloadSummary(wl)?.vramGb).toBe(24)
  })

  it('findWorkload falls back to kind and supports listenAddr/listen address fields', () => {
    const byKind = findWorkload(machine, null, 'stt')
    expect(byKind?.engine).toBe('funasr')
    expect(workloadSummary(byKind)?.address).toBe('127.0.0.1:10095')
    const pipe = findWorkload(machine, 9999, 'pipeline')
    expect(workloadSummary(pipe)?.address).toBe('0.0.0.0:8765')
  })

  it('findWorkload returns null without a machine or match', () => {
    expect(findWorkload(undefined, 8040)).toBeNull()
    expect(findWorkload(machine, 1, 'nope')).toBeNull()
    expect(workloadSummary(null)).toBeNull()
  })
})

describe('source labels and delete confirmation state', () => {
  it('sourceTagClass maps known sources and warns on unknown', () => {
    expect(sourceTagClass('manual')).toBe('')
    expect(sourceTagClass('agent')).toBe('accent')
    expect(sourceTagClass('seed')).toBe('ok')
    expect(sourceTagClass('weird')).toBe('warn')
    expect(sourceTagClass(undefined)).toBe('warn')
  })

  it('deleteAllowed requires write permission and a service id', () => {
    const row = { serviceId: 'svc-1' } as ServiceRow
    expect(deleteAllowed(true, row)).toBe(true)
    expect(deleteAllowed(false, row)).toBe(false)
    expect(deleteAllowed(true, null)).toBe(false)
  })

  it('deleteConfirmParams exposes id and machine fallback', () => {
    expect(deleteConfirmParams({ serviceId: 's', machineId: 'm' } as ServiceRow)).toEqual({ id: 's', machineId: 'm' })
    expect(deleteConfirmParams({ serviceId: 's', machineId: '' } as ServiceRow)).toEqual({ id: 's', machineId: '—' })
  })

  it('delete confirm state transitions closed -> asking -> closed without window.confirm', () => {
    expect(closedDeleteConfirm()).toEqual({ open: false, serviceId: '' })
    expect(askingDeleteConfirm('svc-1')).toEqual({ open: true, serviceId: 'svc-1' })
    expect(answeredDeleteConfirm()).toEqual({ open: false, serviceId: '' })
  })
})
