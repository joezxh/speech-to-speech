// Task 12（2026-11-17 原型对齐计划）——机器页视图模型纯函数。
import { describe, expect, it } from 'vitest'

import {
  buildModelAliases,
  buildReloadPayload,
  clusterOptions,
  commandActions,
  commandStatusView,
  diagnosticErrors,
  diagnosticSummary,
  filterMachines,
  formatLastSeen,
  healthState,
  latestHealth,
  normalizeReloadModules,
  nodeMetricSummary,
  resolveModelLabel,
  serviceIdOf,
  testStepsToView,
  vramSummary,
  vramWatermark,
  workloadTags,
  workloadParamEntries,
  workloadParamPort,
  applyModeLabelKey,
  filterMachineRelations,
  PIPELINE_COMPARE_TONE,
  relationBadgeTone,
  SNAPSHOT_STATE_TONE,
  type MachineCommandView,
  type MachineDiagnosticDetail,
  type MachineRelationRow,
  type MachineRow,
  type WorkloadRow
} from './machines.viewmodel'

const machine = (over: Partial<MachineRow>): MachineRow => ({
  machineId: 'node-a01',
  addr: '10.12.0.31',
  role: 'agent',
  gpu: 'L40S',
  state: 'ok',
  clusterId: 'default',
  profile: null,
  gpuTotalGb: null,
  platform: 'gpu',
  driver: '',
  version: '',
  registryMode: 'manual',
  agentVersion: '',
  protocolVersion: 1,
  lastSeen: null,
  workloads: [],
  ...over
})

const workload = (over: Partial<WorkloadRow>): WorkloadRow => ({
  kind: 'pipeline',
  engine: 'speech-to-speech-pipeline',
  model: '',
  port: 8765,
  listen: '127.0.0.1:8765',
  publicAddr: '10.12.0.31:8765',
  vramGb: null,
  healthPath: '/v1/pool',
  healthIntervalS: 5,
  note: '',
  ...over
})

describe('workload model display', () => {
  const cards = [
    {
      modelId: 'qwen3-asr-1.7b-hf', name: 'Qwen3-ASR-1.7B',
      modelFileNames: 'qwen3-asr-0.6b-hf;qwen3-asr-model-hf', repoId: 'Qwen/Qwen3-ASR-1.7B-hf'
    },
    { modelId: 'qwen3.5-4b-transformers', name: 'Qwen3.5-4B', modelFileNames: 'qwen3.5-2b' }
  ]

  it('把 agent 上报的本地路径映射为注册模型名', () => {
    const aliases = buildModelAliases(cards)
    expect(resolveModelLabel('D:/work/cache/qwen3-asr-0.6b-hf · qwen3.5-2b', aliases))
      .toBe('Qwen3-ASR-1.7B · Qwen3.5-4B')
    expect(resolveModelLabel('C:\\models\\QWEN3.5-2B', aliases)).toBe('Qwen3.5-4B')
  })

  it('别名空白被忽略，未注册模型回退为文件名且不带目录', () => {
    const aliases = buildModelAliases([{ ...cards[0], modelFileNames: ' qwen3-asr-0.6b-hf ; ' }])
    expect(resolveModelLabel(' qwen3-asr-0.6b-hf ', aliases)).toBe('Qwen3-ASR-1.7B')
    expect(resolveModelLabel('cache/smart-turn-v3.2-cpu.onnx', aliases))
      .toBe('smart-turn-v3.2-cpu.onnx')
    expect(resolveModelLabel('', aliases)).toBe('')
  })

  it('端口摘要缺失时显示破折号', () => {
    expect(workloadParamPort({ port: 8765 }, null)).toBe('8765')
    expect(workloadParamPort({}, null)).toBe('—')
    expect(workloadParamPort(undefined, 8011)).toBe('8011')
  })
})

describe('filterMachines', () => {
  const rows = [
    machine({ machineId: 'node-a01', addr: '10.12.0.31' }),
    machine({ machineId: 'node-b02', addr: '10.12.0.32', gpu: 'L20' })
  ]

  it('matches on machine id', () => {
    expect(filterMachines(rows, 'a01').map((m) => m.machineId)).toEqual(['node-a01'])
  })

  it('matches on addr', () => {
    expect(filterMachines(rows, '10.12.0.32').map((m) => m.machineId)).toEqual(['node-b02'])
  })

  it('empty query returns all; no hit returns empty', () => {
    expect(filterMachines(rows, '')).toHaveLength(2)
    expect(filterMachines(rows, 'ghost')).toHaveLength(0)
  })
})

describe('vramSummary', () => {
  it('sums declared vram and computes usage against the machine total', () => {
    const rows = [
      workload({ vramGb: 9.5 }),
      workload({ kind: 'llm', vramGb: 6.5 }),
      workload({ kind: 'embed', vramGb: null })
    ]
    expect(vramSummary(rows, 48)).toEqual({ usedGb: 16, totalGb: 48, pct: 33.3 })
  })

  it('without a machine total pct stays 0', () => {
    expect(vramSummary([workload({ vramGb: 8 })], null)).toEqual({ usedGb: 8, totalGb: 0, pct: 0 })
  })
})

describe('vramWatermark', () => {
  it('prefers the heartbeat watermark and computes pct', () => {
    expect(
      vramWatermark(machine({ gpuMemUsedGb: 6.4, gpuMemTotalGb: 24, gpuTotalGb: 48 }))
    ).toEqual({ usedGb: 6.4, totalGb: 24, pct: 26.7 })
  })

  it('falls back to gpuTotalGb when gpuMemTotalGb is missing', () => {
    expect(vramWatermark(machine({ gpuMemUsedGb: 12, gpuMemTotalGb: null, gpuTotalGb: 48 }))).toEqual({
      usedGb: 12,
      totalGb: 48,
      pct: 25
    })
  })

  it('returns null without a real used/total pair', () => {
    expect(vramWatermark(machine({ gpuMemUsedGb: null, gpuMemTotalGb: 24, gpuTotalGb: 48 }))).toBeNull()
    expect(vramWatermark(machine({ gpuMemUsedGb: 0, gpuMemTotalGb: null, gpuTotalGb: null }))).toBeNull()
  })
})

describe('formatLastSeen', () => {
  it('renders a UTC instant as Beijing time (UTC+8) with seconds', () => {
    // UTC 16:00:05 → 北京时间次日 00:00:05（跨日边界）。
    expect(formatLastSeen('2026-12-01T16:00:05Z')).toBe('2026-12-02 00:00:05')
    expect(formatLastSeen('2026-12-01T08:30:09Z')).toBe('2026-12-01 16:30:09')
  })

  it('handles offsets and returns dash for missing/invalid values', () => {
    expect(formatLastSeen('2026-12-01T16:00:05+00:00')).toBe('2026-12-02 00:00:05')
    expect(formatLastSeen(null)).toBe('—')
    expect(formatLastSeen('')).toBe('—')
    expect(formatLastSeen('not-a-date')).toBe('—')
  })
})

describe('workloadTags', () => {
  it('groups by kind with counts, preserving first-seen order', () => {
    const rows = [
      workload({ kind: 'pipeline' }),
      workload({ kind: 'llm' }),
      workload({ kind: 'pipeline' })
    ]
    expect(workloadTags(rows)).toEqual([
      { kind: 'pipeline', count: 2 },
      { kind: 'llm', count: 1 }
    ])
  })
})

describe('testStepsToView', () => {
  it('projects backend steps onto key/label/state and marks simulate failures', () => {
    const view = testStepsToView([
      { key: 'step1', label: '向注册中心登记', state: 'pass', detail: {} },
      { key: 'step2', label: '已下发注册指令 —— 等待机器端 Agent 上报', state: 'fail', detail: {} },
      { key: 'step3', label: 'Agent 握手 · 心跳 · 版本上报', state: 'pending', detail: {} }
    ])
    expect(view).toEqual([
      { key: 'step1', label: '向注册中心登记', state: 'ok' },
      { key: 'step2', label: '已下发注册指令 —— 等待机器端 Agent 上报', state: 'fail' },
      { key: 'step3', label: 'Agent 握手 · 心跳 · 版本上报', state: 'running' }
    ])
  })
})

describe('clusterOptions', () => {
  it('lists cluster names and keeps the current value even when absent from the table', () => {
    const options = clusterOptions(
      [{ name: 'default' }, { name: 'edge' }],
      'staging'
    )
    expect(options.map((o) => o.value)).toEqual(['default', 'edge', 'staging'])
  })

  it('does not duplicate the current value when it exists in the table', () => {
    const options = clusterOptions(
      [{ name: 'default' }],
      'default'
    )
    expect(options).toHaveLength(1)
    expect(options[0].value).toBe('default')
  })
})

const command = (over: Partial<MachineCommandView>): MachineCommandView => ({
  commandId: 'c1',
  machineId: 'node-a01',
  kind: 'health_check',
  status: 'succeeded',
  payload: {},
  result: null,
  error: '',
  expiresAt: null,
  dispatchedAt: null,
  finishedAt: null,
  createdAt: null,
  ...over
})

describe('commandActions (prototype machine row actions)', () => {
  it('always offers reboot regardless of machine state', () => {
    expect(commandActions('ok', []).map((a) => a.kind)).toEqual(['reboot'])
    expect(commandActions('draining', []).map((a) => a.kind)).toEqual(['reboot'])
    expect(commandActions('unreachable', []).map((a) => a.kind)).toEqual(['reboot'])
    expect(commandActions('bad', []).map((a) => a.kind)).toEqual(['reboot'])
    expect(commandActions('offline', []).map((a) => a.kind)).toEqual(['reboot'])
  })

  it('disables reboot when an in-flight reboot command exists', () => {
    expect(commandActions('ok', ['reboot'])).toEqual([
      { kind: 'reboot', labelKey: 'machines.action.reboot', disabled: true }
    ])
  })
})

describe('model_reload command (phase 1)', () => {
  it('normalizes modules in canonical order and drops unknown values', () => {
    expect(normalizeReloadModules(['tts', 'asr', 'tts', 'gpu'])).toEqual(['asr', 'tts'])
  })

  it('builds a camelCase payload with defaults', () => {
    expect(buildReloadPayload(['llm', 'asr'])).toEqual({
      modules: ['asr', 'llm'],
      scope: 'all',
      unitIndex: null,
      drain: true,
      drainTimeoutMs: 5000
    })
  })

  it('maps progress and expired command states', () => {
    expect(commandStatusView('dispatched')).toBe('running')
    expect(commandStatusView('progress')).toBe('running')
    expect(commandStatusView('expired')).toBe('expired')
    expect(commandStatusView('failed')).toBe('failed')
  })

  it('offers the reload action only when the agent declares the capability', () => {
    expect(commandActions('ok', [], false).map((a) => a.kind)).not.toContain('model_reload')
    expect(commandActions('ok', [], true).map((a) => a.kind)).toContain('model_reload')
    expect(commandActions('ok', ['model_reload'], true).find((a) => a.kind === 'model_reload')?.disabled).toBe(true)
  })
})

describe('nodeMetricSummary', () => {
  it('formats real node metrics and keeps missing values as dash', () => {
    expect(nodeMetricSummary({
      cpuPct: 12.5, memUsedGb: 20, memTotalGb: 64, memPct: 31.2,
      gpuUtilPct: 64, gpuMemUsedGb: 20.5, collectedAt: '2026-11-17T12:00:00Z'
    })).toEqual([
      { key: 'cpu', value: '12.5%' },
      { key: 'mem', value: '20 / 64 GB (31.2%)' },
      { key: 'gpu', value: '64%' },
      { key: 'gpuMem', value: '20.5 GB' },
      { key: 'collectedAt', value: '2026-11-17T12:00:00Z' }
    ])
    expect(nodeMetricSummary({})).toEqual([
      { key: 'cpu', value: '—' }, { key: 'mem', value: '—' }, { key: 'gpu', value: '—' },
      { key: 'gpuMem', value: '—' }, { key: 'collectedAt', value: '—' }
    ])
  })
})

describe('workloadParamEntries', () => {
  it('renders collected pipeline params in stable order without inventing values', () => {
    expect(
      workloadParamEntries({
        'tts.qwen3_tts_streaming_chunk_size': 4,
        'llm.model_name': 'qwen3.8-27b',
        'llm.responses_api_api_key': '***'
      })
    ).toEqual([
      { key: 'llm.model_name', value: 'qwen3.8-27b' },
      { key: 'llm.responses_api_api_key', value: '***' },
      { key: 'tts.qwen3_tts_streaming_chunk_size', value: '4' }
    ])
    expect(workloadParamEntries(undefined)).toEqual([])
  })
})

describe('service checks', () => {
  it('builds a stable service id from kind and port', () => {
    expect(serviceIdOf(workload({ kind: 'asr', port: 8011 }))).toBe('asr:8011')
    expect(serviceIdOf(workload({ kind: 'asr', port: null }))).toBe('asr')
  })

  it('picks the latest check command for a service', () => {
    const rows = [
      command({ commandId: 'c1', payload: { service_id: 'asr:8011' }, createdAt: '2026-01-01T00:00:00Z' }),
      command({ commandId: 'c2', kind: 'drain' }),
      command({ commandId: 'c3', payload: { service_id: 'asr:8011' }, createdAt: '2026-01-02T00:00:00Z' })
    ]
    expect(latestHealth(rows, 'asr:8011')?.commandId).toBe('c3')
    expect(latestHealth(rows, 'llm:8000')).toBeUndefined()
  })

  it('maps real check results to ok/bad/checking/unknown without fabrication', () => {
    expect(healthState(undefined)).toBe('unknown')
    expect(healthState(command({ status: 'pending' }))).toBe('checking')
    expect(healthState(command({ result: { reachable: true } }))).toBe('ok')
    expect(healthState(command({ status: 'failed', result: { reachable: false } }))).toBe('bad')
    expect(healthState(command({ result: { reachable: null } }))).toBe('unknown')
  })
})

describe('diagnostic summary', () => {
  const detail: MachineDiagnosticDetail = {
    connectivity: { ok: true, reachable: true, error: '' },
    models: { stt: 'qwen3-asr', tts: 'qwen3-tts' },
    paramsCount: 12,
    vramGb: 4.2,
    resources: { cpu_pct: 31.5, mem_pct: 60, gpu_util_pct: 72, pipeline_vram_gb: 4.2 },
    deploymentCounts: { runtime: 8, declared: 3 },
    logs: { sources: ['stdout'], lines: 40, bytes: 800, uploaded: 40 },
    digest: 'digest16',
    reportedKinds: ['catalog'],
    errors: { logs: 'log rotated', engine_info: 'token missing' }
  }

  it('returns no rows without a report', () => {
    expect(diagnosticSummary(null)).toEqual([])
    expect(diagnosticErrors(null)).toEqual([])
  })

  it('summarizes connectivity, models, params, resources, logs and digest', () => {
    const rows = Object.fromEntries(diagnosticSummary(detail).map((row) => [row.key, row.value]))
    expect(rows.connectivity).toBe('ok')
    expect(rows.models).toBe('2')
    expect(rows.params).toBe('12')
    expect(rows.resources).toContain('CPU 31.5%')
    expect(rows.resources).toContain('VRAM 4.2GB')
    expect(rows.deployment).toBe('8 / 3')
    expect(rows.logs).toBe('40 / 40')
    expect(rows.digest).toBe('digest16')
  })

  it('shows dashes instead of fabricated zeros when resources are missing', () => {
    const rows = Object.fromEntries(
      diagnosticSummary({ ...detail, resources: {}, vramGb: null }).map((row) => [row.key, row.value])
    )
    expect(rows.resources).toBe('—')
  })

  it('sorts partial failures by key', () => {
    expect(diagnosticErrors(detail).map((row) => row.key)).toEqual(['engine_info', 'logs'])
  })
})

// ── 机器关联视图（2026-12-03）──────────────────────────────────────────────

const relRow = (over: Partial<MachineRelationRow>): MachineRelationRow => ({
  machineId: 'node-a01',
  addr: '10.12.0.31',
  role: 'agent',
  state: 'ok',
  gpu: 'L40S',
  gpuTotalGb: 48,
  platform: 'gpu',
  driver: 'CUDA 13.0',
  version: '1.0',
  agentVersion: '1.2.0',
  registryMode: 'auto',
  lastSeenAt: '2026-12-03T10:00:00Z',
  clusterId: 'c1',
  profile: 'prod',
  instances: { count: 1, ids: ['inst-1'] },
  pipeline: {
    name: 'speech', pipelineId: 1, profile: 'prod', schemaVersion: 2,
    revision: 5, templateId: null, templateName: null, source: 'profile'
  },
  snapshot: {
    state: 'online', digest: 'd1', specHash: 'h1', reportedAt: '2026-12-03T09:59:00Z',
    generatedAt: '', pipelineVersion: '', hasCatalog: true, hasGraph: true, hasEngineInfo: true
  },
  pipelineCompare: 'match',
  models: { count: 1, ids: ['qwen3-asr'] },
  services: { count: 1, ids: ['asr:8011'] },
  params: { driftCount: 0, pendingCount: 0 },
  cluster: { name: 'default', registry: 'local', baselineProfile: 'prod', memberCount: 2 },
  badges: [],
  ...over
})

describe('filterMachineRelations', () => {
  const rows = [
    relRow({ machineId: 'node-a01' }),
    relRow({
      machineId: 'node-b02',
      clusterId: 'c2',
      cluster: { name: 'edge', registry: 'remote', baselineProfile: 'edge', memberCount: 1 },
      role: 'worker',
      state: 'unreachable',
      profile: 'edge',
      pipeline: { ...relRow({}).pipeline, name: 'asr-only', profile: 'edge' },
      snapshot: { ...relRow({}).snapshot, state: 'offline' },
      pipelineCompare: 'drift',
      models: { count: 0, ids: [] },
      services: { count: 0, ids: [] },
      params: { driftCount: 2, pendingCount: 1 }
    })
  ]

  it('search covers machine, pipeline, model and service', () => {
    expect(filterMachineRelations(rows, { q: 'node-b02' }).map((r) => r.machineId)).toEqual(['node-b02'])
    expect(filterMachineRelations(rows, { q: 'asr-only' }).map((r) => r.machineId)).toEqual(['node-b02'])
    expect(filterMachineRelations(rows, { q: 'qwen3-asr' }).map((r) => r.machineId)).toEqual(['node-a01'])
    expect(filterMachineRelations(rows, { q: 'asr:8011' }).map((r) => r.machineId)).toEqual(['node-a01'])
  })

  it('filters by cluster, role, state, profile and snapshot state', () => {
    expect(filterMachineRelations(rows, { cluster: 'edge' }).map((r) => r.machineId)).toEqual(['node-b02'])
    expect(filterMachineRelations(rows, { role: 'agent' }).map((r) => r.machineId)).toEqual(['node-a01'])
    expect(filterMachineRelations(rows, { state: 'unreachable' }).map((r) => r.machineId)).toEqual(['node-b02'])
    expect(filterMachineRelations(rows, { profile: 'prod' }).map((r) => r.machineId)).toEqual(['node-a01'])
    expect(filterMachineRelations(rows, { snapshotState: 'offline' }).map((r) => r.machineId)).toEqual(['node-b02'])
  })

  it('drift filter includes parameter drift and pipeline drift', () => {
    expect(filterMachineRelations(rows, { drift: 'yes' }).map((r) => r.machineId)).toEqual(['node-b02'])
    expect(filterMachineRelations(rows, { drift: 'no' }).map((r) => r.machineId)).toEqual(['node-a01'])
  })

  it('sorts ascending and descending, including numeric columns', () => {
    expect(filterMachineRelations(rows, {}, { key: 'machineId', dir: 'asc' }).map((r) => r.machineId))
      .toEqual(['node-a01', 'node-b02'])
    expect(filterMachineRelations(rows, {}, { key: 'machineId', dir: 'desc' }).map((r) => r.machineId))
      .toEqual(['node-b02', 'node-a01'])
    expect(filterMachineRelations(rows, {}, { key: 'models', dir: 'desc' }).map((r) => r.machineId))
      .toEqual(['node-a01', 'node-b02'])
  })

  it('empty filters return all rows without mutating the input', () => {
    const before = rows.map((r) => r.machineId)
    expect(filterMachineRelations(rows, {})).toHaveLength(2)
    expect(rows.map((r) => r.machineId)).toEqual(before)
  })
})

describe('relation badge tone mapping', () => {
  it('maps snapshot, compare and badge keys to the proto palette', () => {
    expect(SNAPSHOT_STATE_TONE.offline).toBe('bad')
    expect(SNAPSHOT_STATE_TONE.stale).toBe('orange')
    expect(PIPELINE_COMPARE_TONE.match).toBe('ok')
    expect(PIPELINE_COMPARE_TONE.drift).toBe('orange')
    expect(relationBadgeTone('config_pending')).toBe('warn')
    expect(relationBadgeTone('model_unlinked')).toBe('accent')
    expect(relationBadgeTone('future_badge')).toBe('warn')
  })

  it('builds the i18n key for apply mode', () => {
    expect(applyModeLabelKey('hot')).toBe('machines.relation.applyMode.hot')
    expect(applyModeLabelKey('restart')).toBe('machines.relation.applyMode.restart')
  })
})