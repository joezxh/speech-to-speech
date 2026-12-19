/** Task 5: deploy.viewmodel 扩展函数单测。 */
import { describe, expect, it, vi, afterEach } from 'vitest'
import {
  serviceRows,
  modelRowsFromPull,
  pipelineParamsFromPull,
  modelParamsFromPull,
  sharedParamKeysFromPull,
  pullMultiInstanceHint,
  categoryCount,
  categoryOf,
  deployKpis,
  plainBackend,
  canonicalBackend,
  modelDefaultsFromConfig,
  modelDerivedKeys,
  resolvedParamsAsRows,
  paramVisibleForModel,
  modelBackendOf,
  modelDefaultFor,
  modelConfigPatchFor,
  providerConfigPatchFor,
  isStageModelConfigKey,
  reloadPlanForPatch,
  waitForCommandResult,
} from './deploy.viewmodel'
import type { ParamRow } from './deploy.viewmodel'
import type { PullPipelineResult } from '@/api/machineConfig'

function makePull(overrides: Partial<PullPipelineResult> = {}): PullPipelineResult {
  return {
    ok: true,
    degraded: false,
    result: {
      connectivity: { ok: true },
      pipeline: {
        models: { stt: 'whisper', llm: 'qwen' },
        params: {
          'pipelines.default.model_name': 'qwen',
          'runtime.stt.model_name': 'whisper',
          'runtime.stt.vad_model': 'silero',
        },
        vram_gb: 12,
        ok: true,
      },
      deployment: { runtime: {}, declared: {}, ok: true },
      resources: {},
      errors: {},
    },
    snapshot: { pipeline_version: 'v1', digest: 'abc', generated_at: null, state: 'ok' },
    command_id: 'c1',
    ...overrides,
  }
}

describe('serviceRows', () => {
  it('maps trunk + attach into a flat ServiceRow list preserving role', () => {
    const trunk = [{ nodeId: 'stt', backend: 'whisper', hook: 'on_start' } as any]
    const attach = [{ nodeId: 'tts', backend: 'azure-tts', lifecycle: 'hot_reload' } as any]
    const rows = serviceRows(trunk, attach, {})
    expect(rows.map((r) => r.role)).toEqual(['trunk', 'attach'])
    expect(rows).toHaveLength(2)
  })
  it('nodeStates state flows into each row when present', () => {
    const trunk = [{ nodeId: 'stt' } as any]
    const attach: any[] = []
    const rows = serviceRows(trunk, attach, { stt: 'running' })
    expect(rows[0].runtime).toBe('running')
  })
  it('empty inputs produce empty list', () => {
    expect(serviceRows([], [], {})).toEqual([])
  })
})

describe('modelRowsFromPull', () => {
  it('reads pull.result.pipeline.models into ModelRow per block', () => {
    const rows = modelRowsFromPull(makePull())
    // stt + llm 两个 block 各一行
    expect(rows.map((r) => r.serviceId).sort()).toEqual(['llm', 'stt'])
    expect(rows[0].modelId).toBeDefined()
  })
  it('returns empty array when pull ok=false', () => {
    const rows = modelRowsFromPull(makePull({ ok: false, degraded: true }))
    expect(rows).toEqual([])
  })
  it('returns empty array when result null', () => {
    const rows = modelRowsFromPull({ ok: true, degraded: false, result: null })
    expect(rows).toEqual([])
  })
  it('reads the real console pull shape (result nested one level deeper) with per-block params', () => {
    const flat = makePull()
    const nested = {
      ...flat,
      result: { ok: true, result: (flat as any).result, error: null, status: 'ok' },
    } as any
    const rows = modelRowsFromPull(nested)
    const stt = rows.find((r) => r.serviceId === 'stt')!
    expect(stt.modelId).toBe('whisper')
    expect(stt.modelParams).toContain('runtime.stt.model_name=whisper')
    expect(stt.modelParams).not.toContain('pipelines.default.model_name')
  })
})

describe('pipelineParamsFromPull', () => {
  it('extracts pipelines.* and runtime.* flat keys', () => {
    const rows = pipelineParamsFromPull(makePull())
    const keys = rows.map((r) => r.key)
    expect(keys).toContain('pipelines.default.model_name')
    expect(keys).toContain('runtime.stt.model_name')
    expect(keys).toContain('runtime.stt.vad_model')
  })
  it('empty when result null', () => {
    expect(pipelineParamsFromPull({ ok: true, degraded: false, result: null })).toEqual([])
  })
})

describe('modelParamsFromPull', () => {
  it('extracts params whose block prefix matches the requested block', () => {
    const rows = modelParamsFromPull(makePull(), 'stt')
    const keys = rows.map((r) => r.key)
    // stt 块应该拿到所有 runtime.stt.* 前缀
    expect(keys.every((k) => k.startsWith('runtime.stt.'))).toBe(true)
  })
})

describe('sharedParamKeysFromPull', () => {
  it('finds keys present both in pipeline params and any block params', () => {
    const p = makePull()
    // 默认 pull fixture 的 params：
    //   pipelines.default.model_name → 段名 model_name
    //   runtime.stt.model_name      → 段名 model_name
    //   runtime.stt.vad_model       → 段名 vad_model
    // model_name 出现了两次 → 共享
    const shared1 = sharedParamKeysFromPull(p)
    expect(shared1).toContain('model_name')

    // 再加：同一个段名出现在 3 个前缀下
    p.result!.pipeline!.params['runtime.shared_key'] = 'both'
    p.result!.pipeline!.params['stt.shared_key'] = 'block_side'
    const shared2 = sharedParamKeysFromPull(p)
    expect(shared2).toContain('shared_key')
    expect(shared2).toContain('model_name')
  })
})

describe('pullMultiInstanceHint', () => {
  it('returns null for 0 or 1 instance', () => {
    expect(pullMultiInstanceHint([])).toBe(null)
    expect(pullMultiInstanceHint([{ instanceId: 'i1' }] as any[])).toBe(null)
  })
  it('returns hint string for 2+ instances', () => {
    const hint = pullMultiInstanceHint([{ instanceId: 'i1' }, { instanceId: 'i2' }] as any[])
    expect(hint).toMatch(/2/)
  })
})

function makeParam(overrides: Partial<ParamRow> = {}): ParamRow {
  return {
    key: 'k',
    expected: null,
    actual: null,
    drift: false,
    source: '',
    effect: '',
    exposure: '',
    risk: '',
    anchor: '',
    ...overrides,
  }
}

describe('param effect categories', () => {
  it('model scope wins even when effect is hot', () => {
    expect(categoryOf(makeParam({ scope: 'model', effect: 'hot' }))).toBe('model')
  })
  it('hot/both are hot; startup and unknown effects are ops', () => {
    expect(categoryOf(makeParam({ effect: 'hot' }))).toBe('hot')
    expect(categoryOf(makeParam({ effect: 'both' }))).toBe('hot')
    expect(categoryOf(makeParam({ effect: 'startup' }))).toBe('ops')
    expect(categoryOf(makeParam({ effect: '' }))).toBe('ops')
  })
  it('unknown scope falls back to global, not model', () => {
    expect(categoryOf(makeParam({ scope: 'bogus', effect: 'hot' }))).toBe('hot')
  })
  it('deployKpis counts by effect category, not exposure === ops', () => {
    const rows = [
      makeParam({ key: 'a', effect: 'hot', exposure: 'ops' }),
      makeParam({ key: 'b', effect: 'startup', exposure: 'basic' }),
      makeParam({ key: 'c', scope: 'model', effect: 'both' }),
    ]
    expect(deployKpis(rows, 1, '')).toMatchObject({ params: 3, drift: 1, hot: 1, ops: 1, model: 1 })
    expect(categoryCount(rows, 'all')).toBe(3)
  })
})

// ===== 按模型配置（backend 过滤 / reload 计划 / 命令轮询） =====

describe('plainBackend', () => {
  it('strips the kind prefix from a registry backendName', () => {
    expect(plainBackend('stt.qwen3-asr')).toBe('qwen3-asr')
    expect(plainBackend('vad.silero')).toBe('silero')
  })
  it('returns the raw name when there is no prefix', () => {
    expect(plainBackend('qwen3-asr')).toBe('qwen3-asr')
  })
  it('returns null for null/empty', () => {
    expect(plainBackend(null)).toBe(null)
    expect(plainBackend('')).toBe(null)
  })
})

describe('paramVisibleForModel', () => {
  it('hides rows of another backend', () => {
    const row = makeParam({ key: 'stt.x', stage: 'stt', backend: 'sense-voice' })
    expect(paramVisibleForModel(row, 'qwen3-asr')).toBe(false)
    expect(paramVisibleForModel(row, 'sense-voice')).toBe(true)
  })
  it('always shows shared rows (no backend) and never filters when backend is null', () => {
    const shared = makeParam({ key: 'stt.shared', stage: 'stt', backend: null })
    expect(paramVisibleForModel(shared, 'qwen3-asr')).toBe(true)
    expect(paramVisibleForModel(shared, null)).toBe(true)
    const owned = makeParam({ key: 'stt.x', stage: 'stt', backend: 'sense-voice' })
    expect(paramVisibleForModel(owned, null)).toBe(true)
  })
})

describe('modelBackendOf', () => {
  const cards = [
    { modelId: 'qwen3-asr-1.7b-hf', backendName: 'stt.qwen3-asr' },
    { modelId: 'sensevoice-small', backendName: 'stt.sense-voice' },
  ]
  it('resolves model id to the plain backend name', () => {
    expect(modelBackendOf(cards, 'qwen3-asr-1.7b-hf')).toBe('qwen3-asr')
  })
  it('returns null for unknown or missing model id', () => {
    expect(modelBackendOf(cards, 'nope')).toBe(null)
    expect(modelBackendOf(cards, null)).toBe(null)
    expect(modelBackendOf(cards, undefined)).toBe(null)
  })
})

describe('modelDefaultFor', () => {
  it('matches catalog key by suffix against defaultLoadParams short names', () => {
    const card = { defaultLoadParams: { model_name: 'qwen3-asr-1.7b-hf', device: 'cuda' } }
    expect(modelDefaultFor(card, 'runtime.stt.model_name')).toBe('qwen3-asr-1.7b-hf')
    expect(modelDefaultFor(card, 'stt.device')).toBe('cuda')
    expect(modelDefaultFor(card, 'stt.unrelated')).toBeUndefined()
  })
  it('skips null/undefined values and handles missing card', () => {
    const card = { defaultLoadParams: { model_name: null } }
    expect(modelDefaultFor(card, 'stt.model_name')).toBeUndefined()
    expect(modelDefaultFor(null, 'stt.model_name')).toBeUndefined()
    expect(modelDefaultFor(undefined, 'stt.model_name')).toBeUndefined()
  })
})

describe('modelConfigPatchFor', () => {
  const catalogRows = [
    { key: 'llm.model_name', stage: 'llm', backend: null },
    { key: 'llm.backend', stage: 'llm', backend: null },
    { key: 'llm.temperature', stage: 'llm', backend: null },
    { key: 'stt.backend', stage: 'stt', backend: null },
    { key: 'stt.qwen3_asr_model_name', stage: 'stt', backend: 'qwen3-asr' },
    { key: 'stt.parakeet_tdt_model_name', stage: 'stt', backend: 'parakeet-tdt' },
    { key: 'tts.backend', stage: 'tts', backend: null },
    { key: 'tts.qwen3_tts_model_name', stage: 'tts', backend: 'qwen3' },
    { key: 'vad.backend', stage: 'vad', backend: null },
  ]

  it('writes the real catalog keys: {stage}.backend + the stage model_name rows', () => {
    const card = {
      backendName: 'stt.qwen3-asr',
      defaultLoadParams: { qwen3_asr_model_name: '0.6B-hf' },
      repoId: 'Qwen/Qwen3-ASR-1.7B-hf',
      modelNames: '',
    }
    // 只写该卡后端的 model_name 行；其它后端行（parakeet）不得被误改
    expect(modelConfigPatchFor('stt', card, catalogRows)).toEqual({
      'stt.backend': 'qwen3-asr',
      'stt.qwen3_asr_model_name': '0.6B-hf',
    })
  })

  it('prefers defaultLoadParams, then repoId, then first modelNames entry', () => {
    const dl = {
      backendName: 'llm.transformers',
      defaultLoadParams: { model_name: 'Qwen/Qwen3.5-4B' },
      repoId: 'Qwen/Qwen3-8B',
      modelNames: 'a;b',
    }
    expect(modelConfigPatchFor('llm', dl, catalogRows)).toEqual({
      'llm.backend': 'transformers',
      'llm.model_name': 'Qwen/Qwen3.5-4B',
    })
    expect(modelConfigPatchFor('llm', { ...dl, defaultLoadParams: {} }, catalogRows)['llm.model_name']).toBe('Qwen/Qwen3-8B')
    expect(
      modelConfigPatchFor('llm', { ...dl, defaultLoadParams: {}, repoId: null }, catalogRows)['llm.model_name']
    ).toBe('a')
  })

  it('vad card (no model_name rows) writes only the backend key', () => {
    const card = { backendName: 'vad.silero', defaultLoadParams: {}, repoId: null, modelNames: '' }
    expect(modelConfigPatchFor('vad', card, catalogRows)).toEqual({ 'vad.backend': 'silero' })
  })

  it('returns {} for a null card', () => {
    expect(modelConfigPatchFor('llm', null, catalogRows)).toEqual({})
  })
})

describe('isStageModelConfigKey', () => {
  const stageOfKey = (key: string): string | undefined =>
    ({ 'llm.model_name': 'llm', 'stt.qwen3_asr_model_name': 'stt' })[key]

  it('matches the backend key and same-stage model_name keys', () => {
    expect(isStageModelConfigKey('llm.backend', 'llm', stageOfKey)).toBe(true)
    expect(isStageModelConfigKey('llm.model_name', 'llm', stageOfKey)).toBe(true)
    expect(isStageModelConfigKey('stt.qwen3_asr_model_name', 'stt', stageOfKey)).toBe(true)
  })

  it('matches provider linkage keys (BASE_URL / API_KEY) only for llm', () => {
    expect(isStageModelConfigKey('llm.BASE_URL', 'llm', stageOfKey)).toBe(true)
    expect(isStageModelConfigKey('llm.API_KEY', 'llm', stageOfKey)).toBe(true)
    expect(isStageModelConfigKey('llm.API_KEY', 'stt', stageOfKey)).toBe(false)
  })

  it('does not match other stages or non-model keys', () => {
    expect(isStageModelConfigKey('llm.model_name', 'stt', stageOfKey)).toBe(false)
    expect(isStageModelConfigKey('llm.temperature', 'llm', stageOfKey)).toBe(false)
    expect(isStageModelConfigKey('unknown.model_name', 'llm', stageOfKey)).toBe(false)
  })
})

describe('providerConfigPatchFor', () => {
  const catalogRows = [
    { key: 'llm.BASE_URL', stage: 'llm' },
    { key: 'llm.API_KEY', stage: 'llm' },
    { key: 'llm.model_name', stage: 'llm' },
    { key: 'stt.backend', stage: 'stt' },
  ]

  it('writes provider baseurl/apikey into llm linkage keys', () => {
    expect(
      providerConfigPatchFor('llm', { baseurl: 'http://192.168.40.30/v1-openai', apikey: 'gsk-x' }, catalogRows)
    ).toEqual({
      'llm.BASE_URL': 'http://192.168.40.30/v1-openai',
      'llm.API_KEY': 'gsk-x',
    })
  })

  it('skips empty values (keep current / catalog default)', () => {
    expect(providerConfigPatchFor('llm', { baseurl: null, apikey: '' }, catalogRows)).toEqual({})
    expect(providerConfigPatchFor('llm', null, catalogRows)).toEqual({})
  })

  it('links provider values for stt/tts backend-specific connection keys', () => {
    const rows = [
      { key: 'stt.openai_stt_base_url', stage: 'stt' },
      { key: 'stt.openai_stt_api_key', stage: 'stt' },
      { key: 'stt.openai_stt_model', stage: 'stt' },
      { key: 'tts.openai_tts_base_url', stage: 'tts' },
      { key: 'tts.openai_tts_api_key', stage: 'tts' },
    ]
    expect(providerConfigPatchFor('stt', { baseurl: 'http://x', apikey: 'k' }, rows)).toEqual({
      'stt.openai_stt_base_url': 'http://x',
      'stt.openai_stt_api_key': 'k',
    })
    expect(providerConfigPatchFor('tts', { baseurl: 'http://y', apikey: 't' }, rows)).toEqual({
      'tts.openai_tts_base_url': 'http://y',
      'tts.openai_tts_api_key': 't',
    })
  })

  it('skips keys absent from the catalog', () => {
    expect(
      providerConfigPatchFor('llm', { baseurl: 'http://x', apikey: 'k' }, [{ key: 'llm.model_name', stage: 'llm' }])
    ).toEqual({})
  })
})

describe('模型参数解析结果适配', () => {
  const resolved = {
    modelId: 'm1',
    stage: 'stt',
    backend: 'openai',
    backendName: 'stt.openai',
    providerId: 'p1',
    params: [
      {
        key: 'stt.openai_stt_base_url', stage: 'stt', backend: 'openai', name: 'openai_stt_base_url',
        type: 'string', default: '', choices: [], required: false, effect: 'startup',
        exposure: 'advanced', scope: 'model', impact: 'pipeline', changeCost: 'restart',
        risk: '', what: '', sourceRef: '',
      },
      {
        key: 'stt.backend', stage: 'stt', backend: null, name: 'backend',
        type: 'string', default: null, choices: [], required: false, effect: 'startup',
        exposure: 'ops', scope: 'model', impact: 'pipeline', changeCost: 'restart',
        risk: '', what: '', sourceRef: '',
      },
    ],
    defaults: { 'stt.backend': 'openai', 'stt.openai_stt_base_url': 'http://x' },
  }

  it('归一历史后端别名', () => {
    expect(canonicalBackend('openai_compatible')).toBe('openai')
    expect(canonicalBackend('voxcpm2')).toBe('voxcpm')
    expect(plainBackend('stt.openai_compatible')).toBe('openai')
  })

  it('defaults 转为草稿默认值，params 补全为参数行', () => {
    expect(modelDefaultsFromConfig(resolved)).toEqual(resolved.defaults)
    const rows = resolvedParamsAsRows(resolved)
    expect(rows.map((r) => r.key)).toEqual(['stt.openai_stt_base_url', 'stt.backend'])
    expect(rows[0].backend).toBe('openai')
    expect(rows[0].type).toBe('string')
  })

  it('派生键包含默认值与后端专属参数，用于切换模型时清理', () => {
    const keys = modelDerivedKeys('stt', resolved)
    expect(keys).toContain('stt.backend')
    expect(keys).toContain('stt.openai_stt_base_url')
  })
})

describe('reloadPlanForPatch', () => {
  const rows = [
    { key: 'runtime.stt.model_name', stage: 'stt' },
    { key: 'llm_gen_temperature', stage: 'llm' },
    { key: 'qwen3_tts_speaker', stage: 'tts' },
    { key: 'vad.thresh', stage: 'vad' },
  ]
  it('maps stages to whitelist modules precisely', () => {
    const plan = reloadPlanForPatch({ 'runtime.stt.model_name': 'x', llm_gen_temperature: '0.5' }, rows)
    expect(plan).toEqual({ modules: ['asr', 'llm'], needsRestart: false })
  })
  it('vad-only patch → no modules, needsRestart=true', () => {
    expect(reloadPlanForPatch({ 'vad.thresh': '0.5' }, rows)).toEqual({ modules: [], needsRestart: true })
  })
  it('mixed vad + stt patch → reload asr and restart', () => {
    const plan = reloadPlanForPatch({ 'runtime.stt.model_name': 'x', 'vad.thresh': '0.5' }, rows)
    expect(plan.modules).toEqual(['asr'])
    expect(plan.needsRestart).toBe(true)
  })
  it('unknown keys (not in catalog rows) fall back to prefix heuristics', () => {
    const plan = reloadPlanForPatch({ 'tts.some_new_key': '1' }, rows)
    expect(plan.modules).toEqual(['tts'])
    expect(plan.needsRestart).toBe(false)
  })
})

describe('waitForCommandResult', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('returns terminal status immediately when the command is already finished', async () => {
    const fetchCommands = vi.fn().mockResolvedValue([
      { command_id: 'c1', status: 'succeeded' },
    ])
    const wait = await waitForCommandResult(fetchCommands, 'c1', { intervalMs: 1 })
    expect(wait.status).toBe('succeeded')
    expect(fetchCommands).toHaveBeenCalledTimes(1)
  })

  it('polls until the command reaches a terminal state', async () => {
    vi.useFakeTimers()
    let calls = 0
    const fetchCommands = vi.fn().mockImplementation(async () => {
      calls += 1
      return [{ command_id: 'c1', status: calls >= 3 ? 'failed' : 'dispatched', error: 'boom' }]
    })
    const pending = waitForCommandResult(fetchCommands, 'c1', { intervalMs: 10, timeoutMs: 1000 })
    await vi.advanceTimersByTimeAsync(100)
    const wait = await pending
    expect(wait.status).toBe('failed')
    expect(wait.command?.error).toBe('boom')
  })

  it('returns timeout when the command never reaches a terminal state', async () => {
    vi.useFakeTimers()
    const fetchCommands = vi.fn().mockResolvedValue([{ command_id: 'c1', status: 'pending' }])
    const pending = waitForCommandResult(fetchCommands, 'c1', { intervalMs: 10, timeoutMs: 100 })
    const promise = vi.advanceTimersByTimeAsync(200)
    await promise
    expect((await pending).status).toBe('timeout')
  })

  it('keeps polling through fetch errors', async () => {
    vi.useFakeTimers()
    let calls = 0
    const fetchCommands = vi.fn().mockImplementation(async () => {
      calls += 1
      if (calls < 3) throw new Error('network flap')
      return [{ command_id: 'c1', status: 'succeeded' }]
    })
    const pending = waitForCommandResult(fetchCommands, 'c1', { intervalMs: 10, timeoutMs: 1000 })
    await vi.advanceTimersByTimeAsync(100)
    const wait = await pending
    expect(wait.status).toBe('succeeded')
    expect(calls).toBeGreaterThanOrEqual(3)
  })
})
