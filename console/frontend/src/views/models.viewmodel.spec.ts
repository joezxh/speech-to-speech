import { describe, expect, it } from 'vitest'

import type { BackendDetail, ModelCard, SyncResult } from '@/api/models'
import type { ServiceRow } from '@/api/services'
import {
  agentStateOf,
  agentTagClass,
  backendOptionsOf,
  buildDeployments,
  capabilitiesOf,
  collectOptionsOf,
  collectSummaryOf,
  DEPLOYMENT_OPTIONS,
  defaultLoadRows,
  deploymentTagClass,
  formatSyncTime,
  editDraftOf,
  filterModels,
  formatVram,
  KIND_FILTERS,
  kindCounts,
  kindTagClass,
  kindsOf,
  lastSyncOf,
  managedOf,
  managedTagClass,
  metadataPayloadOf,
  modelOptions,
  schemaRows,
  statusTagClass,
  stringify,
  syncDetailRows,
  syncTotals,
  syncViewStatus,
  syncSummary,
  validateEditDraft
} from './models.viewmodel'

function card(overrides: Partial<ModelCard> = {}): ModelCard {
  return {
    modelId: 'qwen3-asr-1.7b-hf',
    name: 'Qwen3 ASR 1.7B (HF)',
    kind: 'stt',
    kinds: ['stt'],
    version: '1.7b',
    provider: 'Qwen',
    providerId: 'self',
    providerName: 'Local Self-Hosted',
    providerType: 'self',
    repoId: 'Qwen/Qwen3-ASR-1.7B-hf',
    backendName: 'qwen3-asr',
    weightFormat: 'safetensors',
    defaultLoadParams: { qwen3_asr_model_name: '0.6B-hf' },
    minVramGb: 6,
    license: 'Apache-2.0',
    status: 'available',
    notes: '',
    modelNames: '',
    modelFileNames: '',
    deployment: 'local',
    managedStatus: 'enabled',
    managedNotes: '',
    serviceTags: ['asr', 'realtime'],
    source: 'agent',
    syncedAt: '2026-11-30T10:00:00Z',
    ...overrides
  }
}

function service(overrides: Partial<ServiceRow> = {}): ServiceRow {
  return {
    serviceId: 'node-b01',
    serviceKey: 'node-b01',
    source: 'manual',
    machineId: 'gpu-01',
    kind: 'stt',
    engine: 'qwen3-asr',
    port: 8765,
    endpoint: 'http://gpu-01:8765',
    state: 'running',
    regInfo: { qwen3_asr_model_name: '0.6B-hf', modelCardId: 'qwen3-asr-1.7b-hf' },
    modelCardId: 'qwen3-asr-1.7b-hf',
    modelName: null,
    createdAt: null,
    updatedAt: null,
    ...overrides
  }
}

function deployment(overrides: Record<string, unknown> = {}): any {
  return {
    machineId: 'gpu-01',
    modelId: 'qwen3-asr-1.7b-hf',
    modelName: 'Qwen3-ASR-0.6B',
    serviceId: 'node-b01',
    params: { qwen3_asr_model_name: '0.6B-hf' },
    collectedAt: '2026-12-20 10:00',
    agentState: 'online',
    verifiedAt: null,
    ...overrides
  }
}

describe('models viewmodel', () => {
  it('筛选支持 all 与关键字，选项与旧调用保持兼容', () => {
    const rows = [card(), card({ modelId: 'voxcpm2-2b', name: 'VoxCPM 2 2B', kind: 'tts' })]
    expect(filterModels(rows, { kind: 'all', search: '', providerId: 'all' })).toHaveLength(2)
    expect(filterModels(rows, { kind: 'tts', search: '', providerId: 'all' })).toHaveLength(1)
    expect(filterModels(rows, { kind: 'all', search: 'Qwen3', providerId: 'all' })).toHaveLength(1)
    expect(filterModels([card({ modelNames: 'gpt-4o-transcribe;whisper-1' })], { kind: 'all', search: 'whisper-1', providerId: 'all' })).toHaveLength(1)
    expect(modelOptions(rows)[1].label).toBe('VoxCPM 2 2B · 1.7b')
  })

  it('本地权重别名在工作台草稿与提交载荷中往返保留', () => {
    const draft = editDraftOf(card({ modelFileNames: 'qwen3-asr-0.6b-hf;asr-1.7b' }))
    expect(draft.modelFileNames).toBe('qwen3-asr-0.6b-hf;asr-1.7b')
    expect(metadataPayloadOf(draft).modelFileNames).toBe('qwen3-asr-0.6b-hf;asr-1.7b')
  })

  it('chip 计数支持一个模型多类别与旧数据回退', () => {
    const rows = [
      card(),
      card({ modelId: 'tts-1', kind: 'tts', kinds: ['tts', 'vision'] }),
      card({ modelId: 'llm-1', kind: 'llm', kinds: [] })
    ]
    expect(kindCounts(rows)).toMatchObject({ all: 3, stt: 1, llm: 1, tts: 1, vision: 1 })
    expect(kindCounts(rows).image).toBe(0)
    expect(kindsOf(rows[2])).toEqual(['llm'])
    expect(KIND_FILTERS).toContain('omni')
  })

  it('按多类别筛选可命中非主类型', () => {
    const rows = [card({ modelId: 'qwen3.5-2b', kind: 'llm', kinds: ['llm', 'vision'] }), card()]
    expect(filterModels(rows, { kind: 'vision', search: '', providerId: 'all' }).map((row) => row.modelId)).toEqual(['qwen3.5-2b'])
    expect(filterModels(rows, { kind: 'llm', search: '', providerId: 'all' })).toHaveLength(1)
  })

  it('徽标样式与受管状态取值对齐原型', () => {
    expect(kindTagClass('stt')).toBe('accent')
    expect(kindTagClass('tts')).toBe('ok')
    expect(kindTagClass('llm')).toBe('ok')
    expect(kindTagClass('vision')).toBe('accent')
    expect(kindTagClass('other')).toBe('warn')
    expect(statusTagClass('planned')).toBe('warn')
    expect(statusTagClass('deprecated')).toBe('bad')
    expect(managedOf(card())).toBe(true)
    expect(managedOf(card({ managedStatus: 'disabled' }))).toBe(false)
    expect(managedTagClass(false)).toBe('bad')
    expect(agentTagClass(agentStateOf('running'))).toBe('ok')
    expect(agentStateOf('')).toBe('unregistered')
    expect(agentStateOf('unknown')).toBe('offline')
    expect(deploymentTagClass('cloud')).toBe('accent')
    expect(deploymentTagClass('local')).toBe('')
  })

  it('详情表字段按原型的 JSON 展示规则格式化', () => {
    expect(formatVram(6)).toBe('6 GB')
    expect(formatVram(null)).toBe('—')
    expect(stringify('0.6B-hf')).toBe('"0.6B-hf"')
    expect(stringify(256)).toBe('256')
    expect(defaultLoadRows(card())).toEqual([{ field: 'qwen3_asr_model_name', value: '"0.6B-hf"' }])
  })

  it('能力列表兼容字符串数组与布尔映射', () => {
    expect(capabilitiesOf({ capabilities: ['transcribe', 1] } as unknown as BackendDetail)).toEqual(['transcribe'])
    expect(capabilitiesOf({ capabilities: { transcribe: true, stream: false } } as unknown as BackendDetail)).toEqual(['transcribe'])
    expect(capabilitiesOf(null)).toEqual([])
  })

  it('参数 schema 转 5 列表，缺省值走 — 占位', () => {
    const backend: BackendDetail = {
      backendKey: 'qwen3-asr',
      kind: 'stt',
      vramMb: 6144,
      capabilities: ['transcribe'],
      paramSchema: {
        'stt.qwen3_asr_model_name': { type: 'string', def: '0.6B-hf', help: 'HF model id' },
        'stt.qwen3_asr_language': { type: 'string', choices: ['auto', 'zh', 'en'], def: 'auto' }
      }
    }
    expect(schemaRows(backend)).toEqual([
      {
        field: 'stt.qwen3_asr_model_name',
        type: 'string',
        def: '"0.6B-hf"',
        choices: '—',
        help: 'HF model id'
      },
      {
        field: 'stt.qwen3_asr_language',
        type: 'string',
        def: '"auto"',
        choices: 'auto | zh | en',
        help: ''
      }
    ])
    expect(schemaRows(null)).toEqual([])
  })

  it('部署段按关联模型过滤且不泄漏服务主键', () => {
    const rows = buildDeployments([service(), service({ serviceId: 'other', modelCardId: 'other-model' })], 'qwen3-asr-1.7b-hf', 'just now')
    expect(rows).toHaveLength(1)
    expect(rows[0].state).toBe('running')
    expect(rows[0].collectedAt).toBe('just now')
    expect(rows[0].params).toEqual([{ field: 'qwen3_asr_model_name', value: '"0.6B-hf"' }])
  })

  it('优先使用 ServiceDeploymentRow：ServiceRow.modelCardId 为 null 时仍可归属模型', () => {
    const services = [service({ serviceId: 'svc-dep', modelCardId: null, state: 'registered' })]
    const rows = buildDeployments(services, 'qwen3-asr-1.7b-hf', 'fallback-time', [
      deployment({ serviceId: 'svc-dep', collectedAt: '2026-12-20 10:00' })
    ])
    expect(rows).toHaveLength(1)
    expect(rows[0]).toMatchObject({
      machineId: 'gpu-01',
      serviceId: 'svc-dep',
      state: 'registered',
      collectedAt: '2026-12-20 10:00'
    })
    expect(rows[0].params).toEqual([{ field: 'qwen3_asr_model_name', value: '"0.6B-hf"' }])
  })

  it('deployment.params 为空时回退 ServiceRow.regInfo，并继续过滤主键字段', () => {
    const services = [service({
      serviceId: 'svc-dep',
      regInfo: { modelCardId: 'x', serviceId: 'svc-dep', machineId: 'gpu-01', keep: 1 }
    })]
    const rows = buildDeployments(services, 'qwen3-asr-1.7b-hf', 'now', [
      deployment({ serviceId: 'svc-dep', params: {}, collectedAt: null, agentState: '' })
    ])
    expect(rows).toHaveLength(1)
    expect(rows[0].collectedAt).toBe('now')
    expect(rows[0].params).toEqual([{ field: 'keep', value: '1' }])
  })

  it('deployments 已加载但无该模型时返回空，不回退 ServiceRow 派生口径', () => {
    const rows = buildDeployments([service()], 'qwen3-asr-1.7b-hf', '', [
      deployment({ modelId: 'some-other-card' })
    ])
    expect(rows).toEqual([])
  })

  it('只有 ServiceRow（无 deployments 参数）时沿用后端派生 modelCardId 的旧语义', () => {
    const rows = buildDeployments([
      service(),
      service({ serviceId: 'node-b02', modelCardId: null })
    ], 'qwen3-asr-1.7b-hf')
    expect(rows.map((row) => row.serviceId)).toEqual(['node-b01'])
  })

  it('最近同步取最大时间戳，同步摘要保留原型字段', () => {
    expect(lastSyncOf([card(), card({ modelId: 'b', syncedAt: '2026-11-30T11:00:00Z' })])).toBe('2026-11-30T11:00:00Z')
    expect(lastSyncOf([card({ syncedAt: null })])).toBe('')
    const result: SyncResult = {
      ok: true,
      status: 'ok',
      scope: 'all',
      startedAt: '2026-11-30T11:00:00Z',
      finishedAt: '2026-11-30T11:00:02Z',
      total: 3,
      changedTotal: 2,
      details: [],
      machines: [],
      degraded: [],
      summary: { added: ['a'], removed: [], changed: ['c'], drift: [], ok_machines: ['m1'] }
    }
    expect(syncSummary(result)).toContain('+1')
    expect(syncSummary(null)).toBe('')
  })

  it('同步结果视图区分成功、部分成功、失败与空状态', () => {
    const result: SyncResult = {
      ok: false,
      status: 'partial',
      scope: 'agents',
      startedAt: '2026-11-30T11:00:00Z',
      finishedAt: '2026-11-30T11:00:12.500Z',
      total: 4,
      changedTotal: 2,
      details: [
        { action: 'added', modelId: 'm1', name: 'New model', version: '1', kind: 'llm', kinds: ['llm'], source: 'agent:node1', syncedAt: '2026-11-30T11:00:10Z' }
      ],
      machines: [
        { machineId: 'node1', state: 'ok', cards: 4, backends: 12, reportedAt: '2026-11-30T11:00:11Z', error: '' },
        { machineId: 'node2', state: 'degraded', cards: 0, backends: 0, reportedAt: '2026-11-30T11:00:12Z', error: 'timeout' }
      ],
      degraded: ['node2'],
      summary: { added: ['m1'], removed: [], changed: ['m2'], drift: [], ok_machines: ['node1'] }
    }
    expect(syncViewStatus(result)).toBe('partial')
    expect(syncViewStatus(result, 'network down')).toBe('failed')
    expect(syncViewStatus(null)).toBe('empty')
    expect(syncTotals(result)).toEqual({
      total: 4, changed: 2, added: 1, updated: 1, removed: 0, drift: 0, ok: 1, degraded: 1
    })
    expect(syncDetailRows(result)[0]).toMatchObject({
      action: 'added', modelId: 'm1', source: 'agent:node1', syncedAt: '2026-11-30 11:00:10 UTC'
    })
    expect(syncDetailRows(null)).toEqual([])
    expect(formatSyncTime(null)).toBe('—')
    expect(formatSyncTime('2026-11-30 09:48:23.210331+00:00')).toBe('2026-11-30 09:48:23 UTC')
  })

  it('编辑草稿覆盖全部元数据并保留空显存', () => {
    const draft = editDraftOf(card({ minVramGb: null }))
    expect(draft).toMatchObject({
      name: 'Qwen3 ASR 1.7B (HF)',
      kind: 'stt',
      backendName: 'qwen3-asr',
      license: 'Apache-2.0',
      deployment: 'local',
      minVramGb: ''
    })
    draft.name = '  Renamed  '
    draft.minVramGb = '7.5'
    const payload = metadataPayloadOf(draft)
    expect(payload).toMatchObject({
      name: 'Renamed',
      minVramGb: 7.5,
      modelNames: '',
      deployment: 'local',
      kinds: ['stt']
    })
    expect(payload).not.toHaveProperty('backendName')
    expect(payload).not.toHaveProperty('status')
    expect(metadataPayloadOf({ ...editDraftOf(card()), kinds: ['vision'] }).kinds).toEqual(['stt', 'vision'])
    expect(metadataPayloadOf(editDraftOf(card({ minVramGb: null }))).minVramGb).toBeNull()
    const nullable = { ...card(), license: null as unknown as string, notes: null as unknown as string }
    expect(editDraftOf(nullable).license).toBe('')
    expect(metadataPayloadOf(editDraftOf(nullable)).notes).toBe('')
  })

  it('编辑必填与显存校验给出字段级错误键', () => {
    const draft = editDraftOf(card())
    expect(validateEditDraft(draft)).toEqual({})
    expect(validateEditDraft({ ...draft, name: '  ', minVramGb: '-1' })).toEqual({
      name: 'models.err.required',
      minVramGb: 'models.err.vram'
    })
    expect(validateEditDraft({ ...draft, kind: '', backendName: '' })).toEqual({
      kind: 'models.err.required'
    })
    const numericVram = { ...draft, minVramGb: 7 as unknown as string }
    expect(validateEditDraft(numericVram)).toEqual({})
    expect(metadataPayloadOf(numericVram).minVramGb).toBe(7)
  })

  it('后端候选去重，枚举候选由视图模型提供', () => {
    expect(backendOptionsOf([card(), card({ modelId: 'b', backendName: 'tts.qwen' })])).toEqual([
      'qwen3-asr',
      'tts.qwen'
    ])
    expect(DEPLOYMENT_OPTIONS).toEqual(['local', 'cloud'])
  })

  it('采集候选按当前集群过滤，摘要只统计所选机器', () => {
    const options = collectOptionsOf(
      [
        { machineId: 'n1', clusterId: 'c1', state: 'online', addr: '10.0.0.1' },
        { machineId: 'n2', clusterId: 'c2', state: 'online' },
        { machineId: 'n3', clusterId: 'c1', state: 'offline' }
      ],
      'c1'
    )
    expect(options).toHaveLength(2)
    expect(options[0]).toMatchObject({ machineId: 'n1', online: true, label: 'n1 · 10.0.0.1' })
    expect(options[1].online).toBe(false)

    const result: SyncResult = {
      ok: false,
      status: 'partial',
      scope: 'agents',
      startedAt: '2026-11-30T11:00:00Z',
      finishedAt: '2026-11-30T11:00:12Z',
      total: 3,
      changedTotal: 2,
      details: [],
      machines: [],
      degraded: ['n3'],
      summary: { added: ['m1'], removed: [], changed: ['m2'], drift: [], ok_machines: ['n1'] }
    }
    expect(collectSummaryOf(result, ['n1', 'n3'])).toEqual({
      ok: 1,
      degraded: ['n3'],
      added: 1,
      changed: 1
    })
    expect(collectSummaryOf(result, ['n1']).degraded).toEqual([])
  })
})