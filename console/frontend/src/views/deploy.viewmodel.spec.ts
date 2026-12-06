/** Task 5: deploy.viewmodel 扩展函数单测。 */
import { describe, expect, it } from 'vitest'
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
