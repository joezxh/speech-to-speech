import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

import * as sessionRecordsApi from '@/api/sessionRecords'
import { callContextOf, decidePostSave, useSessionRecordsStore, toSavePayload, usableEntriesOf } from '@/stores/sessionRecords'
import type { SessionRecordRow } from '@/api/sessionRecords'
import type { TranscriptEntry } from '@/features/voice/types'

vi.mock('@/api/sessionRecords', () => ({
  listSessionRecords: vi.fn(),
  sessionRecordStats: vi.fn(),
  getSessionRecord: vi.fn(),
  saveSessionRecord: vi.fn(),
  updateSessionRecord: vi.fn(),
  deleteSessionRecord: vi.fn(),
  deleteSessionRecords: vi.fn(),
  updateSessionMessage: vi.fn(),
  deleteSessionMessage: vi.fn(),
  clearSessionMessages: vi.fn(),
  listRouteLogs: vi.fn(),
  listSessionRecordInstances: vi.fn()
}))

const entry = (overrides: Partial<TranscriptEntry>): TranscriptEntry => ({
  key: 'a:1',
  role: 'assistant',
  text: '',
  partial: false,
  ...overrides
})

const row = (overrides: Partial<SessionRecordRow>): SessionRecordRow => ({
  id: 1,
  userId: 'alice',
  title: '未命名会话',
  note: '',
  pipelineSessionId: 'sess-1',
  instanceId: '',
  node: 'pipe-a',
  state: 'done',
  turns: 2,
  durationMs: 15000,
  ttfaMs: 660,
  createdAt: '2026-11-28T10:00:00Z',
  updatedAt: '2026-11-28T10:00:00Z',
  messageCount: 3,
  excerpt: '你好 · 你好，有什么可以帮你？ · search(...)',
  ...overrides
})

const latency = (e2eS: number) => ({
  version: 1,
  turn_id: null,
  turn_revision: 1,
  response_key: 'r1',
  status: 'ok',
  stt_s: 0.4,
  llm_s: 0.6,
  tts_ttfa_s: 0.66,
  e2e_s: e2eS
})

describe('toSavePayload', () => {
  it('keeps stt/tts failure rows and derives status/durationMs', () => {
    const payload = toSavePayload([
      entry({ key: 'u:1', role: 'user', text: '', audio: { url: 'blob:x', durationMs: 3800, truncated: false } }),
      entry({ key: 'a:1', role: 'assistant', text: '好', latency: latency(1.8) }),
      entry({ key: 'a:2', role: 'assistant', text: '', interrupted: true, latency: latency(0.5) }),
      entry({ key: 't:1', role: 'tool', text: 'search()' }),
      entry({ key: 'u:2', role: 'user', text: '  ' })
    ])
    expect(payload.messages).toHaveLength(4)
    expect(payload.messages[0]).toMatchObject({ role: 'user', status: 'fail', durationMs: 3800 })
    expect(payload.messages[1]).toMatchObject({ role: 'assistant', status: 'ok', durationMs: 1800 })
    expect(payload.messages[2]).toMatchObject({ role: 'assistant', status: 'fail', durationMs: 500 })
    expect(payload.messages[3]).toMatchObject({ role: 'tool', status: 'ok', durationMs: 0 })
    expect(payload.turns).toBe(2)
  })

  it('drops empty lines, counts assistant turns and converts TTFA s→ms', () => {
    const payload = toSavePayload(
      [
        entry({ key: 'u:1', role: 'user', text: '你好' }),
        entry({ key: 'a:1', role: 'assistant', text: '你好', latency: { version: 1, turn_id: null, turn_revision: 1, response_key: 'r1', status: 'ok', stt_s: 0.4, llm_s: 0.6, tts_ttfa_s: 0.66, e2e_s: 1.8 } }),
        entry({ key: 'u:2', role: 'user', text: '  ' }),
        entry({ key: 't:1', role: 'tool', text: 'search()', interrupted: false })
      ],
      { pipelineSessionId: 's1', durationMs: 1500.6 }
    )
    expect(payload.messages).toHaveLength(3)
    expect(payload.turns).toBe(1)
    expect(payload.ttfaMs).toBe(660)
    expect(payload.durationMs).toBe(1501)
    expect(payload.pipelineSessionId).toBe('s1')
    expect(payload.state).toBe('done')
  })

  it('marks state failed and keeps interrupted flag', () => {
    const payload = toSavePayload([entry({ text: 'partial', interrupted: true })], { state: 'failed' })
    expect(payload.state).toBe('failed')
    expect(payload.messages[0].interrupted).toBe(true)
  })

  it('usableEntriesOf aligns 1:1 with toSavePayload messages (clip ordinal contract)', () => {
    const entries = [
      entry({ key: 'u:1', role: 'user', text: '', audio: { url: 'blob:x', durationMs: 3800, truncated: false } }),
      entry({ key: 'a:1', role: 'assistant', text: '好', latency: latency(1.8) }),
      entry({ key: 't:1', role: 'tool', text: 'search()' }),
      entry({ key: 'u:2', role: 'user', text: '  ' })
    ]
    const usable = usableEntriesOf(entries)
    const payload = toSavePayload(entries)
    expect(usable).toHaveLength(payload.messages.length)
    usable.forEach((item, index) => {
      expect(item.role).toBe(payload.messages[index].role)
    })
  })
})

describe('callContextOf（直连模式无 grant 也要能保存）', () => {
  const rest = { instanceId: '', node: 'pipe-a', state: 'done' as const, durationMs: 1200 }

  it('grant 为空时用直连会话 ID，不返回 null', () => {
    const context = callContextOf(null, 'direct-uuid-1', rest)
    expect(context).not.toBeNull()
    expect(context?.pipelineSessionId).toBe('direct-uuid-1')
  })

  it('有 grant 时优先用网关会话 ID', () => {
    const context = callContextOf({ sessionId: 'psid-9' }, 'direct-uuid-1', rest)
    expect(context?.pipelineSessionId).toBe('psid-9')
  })
})

describe('decidePostSave（保存后 live 卡处置）', () => {
  it('保存成功且 pipelineSessionId 非空 → merge（与后端记录合并去重）', () => {
    expect(decidePostSave('psid-1', true)).toBe('merge')
  })

  it('保存成功但 pipelineSessionId 为空 → drop（直接移除 live 卡，不做合并）', () => {
    expect(decidePostSave('', true)).toBe('drop')
  })

  it('保存失败 → keep-unsaved（保留卡与内存转写，标注未保存）', () => {
    expect(decidePostSave('psid-1', false)).toBe('keep-unsaved')
    expect(decidePostSave('', false)).toBe('keep-unsaved')
  })
})

describe('sessionRecords store', () => {
  const api = vi.mocked(sessionRecordsApi, true)

  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    api.listSessionRecords.mockResolvedValue({ list: [row({}), row({ id: 2, title: '周一调解' })], total: 2, page: 1, pageSize: 20 })
    api.sessionRecordStats.mockResolvedValue({ total: 2, done: 2, failed: 0, turns: 4, avgDurationMs: 15000, avgTtfaMs: 660 })
    api.getSessionRecord.mockResolvedValue(row({ messages: [{ id: 11, ordinal: 0, role: 'user', type: 'audio', content: '你好', interrupted: false, status: 'ok', durationMs: 3800, createdAt: 't' }] }))
    api.saveSessionRecord.mockResolvedValue(row({ id: 9 }))
    api.listSessionRecordInstances.mockResolvedValue([{ instanceId: 'pipe-a', node: 'n1' }])
  })

  it('loads list + stats and applies filters', async () => {
    const store = useSessionRecordsStore()
    store.filters.state = 'failed'
    await store.load()
    expect(store.rows).toHaveLength(2)
    expect(api.listSessionRecords).toHaveBeenCalledWith(expect.objectContaining({ state: 'failed', page: 1, pageSize: 20 }))
    await store.loadStats()
    expect(store.stats?.total).toBe(2)
  })

  it('sends inst/range filters and loads instances list', async () => {
    const store = useSessionRecordsStore()
    store.filters.inst = 'pipe-a'
    store.filters.range = '7d'
    await store.load()
    expect(api.listSessionRecords).toHaveBeenCalledWith(expect.objectContaining({ inst: 'pipe-a', range: '7d' }))
    await store.loadInstances()
    expect(store.instances).toEqual([{ instanceId: 'pipe-a', node: 'n1' }])
  })

  it('maps date filters to backend from_date/to_date params', async () => {
    const store = useSessionRecordsStore()
    store.filters.from = '2026-11-01'
    store.filters.to = '2026-11-28'
    await store.load()
    expect(api.listSessionRecords).toHaveBeenCalledWith(
      expect.objectContaining({ from_date: '2026-11-01', to_date: '2026-11-28' })
    )
    expect(api.listSessionRecords).not.toHaveBeenCalledWith(expect.objectContaining({ from: '2026-11-01' }))
  })

  it('removeMessage updates detail and row messageCount', async () => {
    const store = useSessionRecordsStore()
    await store.load()
    await store.openDetail(1)
    await store.removeMessage(1, 11)
    expect(api.deleteSessionMessage).toHaveBeenCalledWith(1, 11)
    expect(store.detail?.messages).toHaveLength(0)
    expect(store.rows[0].messageCount).toBe(2)
  })

  it('saveFromCall refreshes first page and keeps detail empty until opened', async () => {
    const store = useSessionRecordsStore()
    const saved = await store.saveFromCall({ title: '', messages: [{ role: 'user', type: 'text', content: 'hi' }] })
    expect(saved.id).toBe(9)
    expect(api.saveSessionRecord).toHaveBeenCalledTimes(1)
    expect(store.rows).toHaveLength(2)
  })

  it('openDetail loads messages; patchRecord updates list row in place', async () => {
    const store = useSessionRecordsStore()
    await store.load()
    await store.openDetail(1)
    expect(store.detail?.messages).toHaveLength(1)
    api.updateSessionRecord.mockResolvedValue(row({ title: '新标题' }))
    await store.patchRecord(1, { title: '新标题' })
    expect(store.rows[0].title).toBe('新标题')
  })

  it('removeMany drops rows, shrinks total and reloads stats', async () => {
    const store = useSessionRecordsStore()
    await store.load()
    await store.loadStats()
    api.deleteSessionRecords.mockResolvedValue({ deleted: 1 })
    await store.removeMany([1])
    expect(store.rows).toHaveLength(1)
    expect(store.total).toBe(1)
    expect(api.sessionRecordStats).toHaveBeenCalledTimes(2)
  })

  it('load failure keeps error and empties rows', async () => {
    const store = useSessionRecordsStore()
    api.listSessionRecords.mockRejectedValueOnce(new Error('boom'))
    await store.load()
    expect(store.error).toBe('boom')
    expect(store.rows).toEqual([])
  })
})
