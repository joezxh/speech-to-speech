import { describe, expect, it } from 'vitest'

import {
  SseParser,
  parseFrame,
  turnFramesToLanes,
  classifyTurnPhase,
  type PipelineFrame
} from './metrics'

// ── SSE parser ──────────────────────────────────────────────────────────────

describe('SseParser', () => {
  it('dispatches on blank line', () => {
    const p = new SseParser()
    const blocks = p.feed('event: ping\n\n')
    expect(blocks).toHaveLength(1)
    expect(blocks[0]).toEqual({ event: 'ping', data: '', id: undefined })
  })

  it('handles \\r\\n line terminators', () => {
    const p = new SseParser()
    const blocks = p.feed('event: turn\r\nid: 42\r\ndata: {"k":"v"}\r\n\r\n')
    expect(blocks[0].event).toBe('turn')
    expect(blocks[0].id).toBe('42')
    expect(blocks[0].data).toBe('{"k":"v"}')
  })

  it('skips comment lines starting with :', () => {
    const p = new SseParser()
    const blocks = p.feed(': this is a comment\nevent: ping\n\n')
    expect(blocks).toHaveLength(1)
    expect(blocks[0].event).toBe('ping')
  })

  it('joins multi-line data with \\n', () => {
    const p = new SseParser()
    const blocks = p.feed('data: a\ndata: b\ndata: c\n\n')
    expect(blocks[0].data).toBe('a\nb\nc')
  })

  it('handles split chunk mid-line', () => {
    const p = new SseParser()
    p.feed('event: turn\ndata: {"x"')
    const b = p.feed('}\n\n')
    expect(b).toHaveLength(1)
    expect(b[0].data).toBe('{"x"}')
  })

  it('empty id field becomes undefined', () => {
    const p = new SseParser()
    const blocks = p.feed('id:\ndata: x\n\n')
    expect(blocks[0].id).toBeUndefined()
  })

  it('event line defaults to "message" when omitted', () => {
    const p = new SseParser()
    const blocks = p.feed('data: hello\n\n')
    expect(blocks[0].event).toBe('message')
  })
})

describe('parseFrame', () => {
  it('ping event returns PingFrame', () => {
    expect(parseFrame({ event: 'ping', data: '' })).toEqual({ type: 'ping' })
  })

  it('turn event JSON parses into TurnFrame', () => {
    const f = parseFrame({
      event: 'turn',
      id: '5',
      data: JSON.stringify({ type: 'turn', seq: 5, kind: 'speech_started', turn_id: 't1' })
    })
    expect(f).toEqual({ type: 'turn', seq: 5, kind: 'speech_started', turn_id: 't1' })
  })

  it('malformed JSON returns null, never throws', () => {
    expect(parseFrame({ event: 'turn', data: '{bad json' })).toBeNull()
  })
})

// ── turnFramesToLanes ───────────────────────────────────────────────────────

function frame(partial: Partial<PipelineFrame> & { type: string; seq: number }): PipelineFrame {
  return partial as PipelineFrame
}

describe('turnFramesToLanes', () => {
  it('groups frames by (turn_id, rev)', () => {
    const frames: PipelineFrame[] = [
      frame({ type: 'turn', seq: 1, kind: 'speech_started', turn_id: 't1', rev: 1 }),
      frame({ type: 'turn', seq: 2, kind: 'speech_stopped', turn_id: 't1', rev: 1 }),
      frame({ type: 'turn', seq: 3, kind: 'speech_started', turn_id: 't2', rev: 1 })
    ]
    const proj = turnFramesToLanes(frames)
    expect(proj.lanes).toHaveLength(2)
    expect(proj.lanes[0].turn_id).toBe('t1')
    expect(proj.lanes[0].frames).toHaveLength(2)
    expect(proj.frame_count).toBe(3)
  })

  it('treats rev>1 as reopen point (fork)', () => {
    const frames: PipelineFrame[] = [
      frame({ type: 'turn', seq: 1, kind: 'speech_started', turn_id: 't1', rev: 1 }),
      frame({ type: 'turn', seq: 2, kind: 'speech_started', turn_id: 't1', rev: 2 })
    ]
    const proj = turnFramesToLanes(frames)
    expect(proj.lanes).toHaveLength(2)
    expect(proj.reopen_points).toEqual(['t1#2'])
  })

  it('skips non-turn frames and frames with no turn_id', () => {
    const frames: PipelineFrame[] = [
      frame({ type: 'hello', boot_id: 'b', instance_id: 'i' }),
      frame({ type: 'ping' }),
      frame({ type: 'gap', seq: 10, missing_seq: 7 }),
      frame({ type: 'turn', seq: 1, kind: 'barge_in', conn_id: 'c' }), // no turn_id
      frame({ type: 'turn', seq: 2, kind: 'speech_started', turn_id: 't1', rev: 1 })
    ]
    const proj = turnFramesToLanes(frames)
    expect(proj.lanes).toHaveLength(1)
    expect(proj.frame_count).toBe(1)
    expect(proj.missing_count).toBe(1)
    expect(proj.latest_seq).toBe(10) // gap's seq counts as latest
  })

  it('empty input yields no lanes', () => {
    expect(turnFramesToLanes([])).toEqual({
      lanes: [],
      reopen_points: [],
      frame_count: 0,
      latest_seq: 0,
      missing_count: 0
    })
  })

  it('sorts frames within a lane by seq ascending', () => {
    const frames: PipelineFrame[] = [
      frame({ type: 'turn', seq: 3, kind: 'speech_stopped', turn_id: 't1', rev: 1 }),
      frame({ type: 'turn', seq: 1, kind: 'speech_started', turn_id: 't1', rev: 1 })
    ]
    const proj = turnFramesToLanes(frames)
    expect(proj.lanes[0].frames.map(f => f.kind)).toEqual(['speech_started', 'speech_stopped'])
  })
})

// ── classifyTurnPhase ───────────────────────────────────────────────────────

describe('classifyTurnPhase', () => {
  const tf = (kind: string, partial: Record<string, unknown> = {}) =>
    ({ kind, ...partial }) as import('./model/metrics').TurnFrame

  it('FAILED on response_failed', () => {
    expect(classifyTurnPhase([tf('response_failed'), tf('speech_started')])).toBe('FAILED')
  })

  it('FAILED on stt_failed', () => {
    expect(classifyTurnPhase([tf('speech_started'), tf('stt_failed')])).toBe('FAILED')
  })

  it('CLOSED on response_done', () => {
    expect(classifyTurnPhase([tf('response_done')])).toBe('CLOSED')
  })

  it('SOFT_ENDED = speech_started + speech_stopped but no response_done yet', () => {
    expect(classifyTurnPhase([tf('speech_started'), tf('speech_stopped')])).toBe('SOFT_ENDED')
  })

  it('LISTENING = speech_started but no speech_stopped yet', () => {
    expect(classifyTurnPhase([tf('speech_started')])).toBe('LISTENING')
  })

  it('ANSWERING = response emitted without speech yet', () => {
    // No speech_started, no response_done — but partial_transcription or partial
    // would already be in this category. Default path for empty/no-speech → ANSWERING.
    expect(classifyTurnPhase([tf('partial_transcription')])).toBe('ANSWERING')
  })
})

// ── composable — tested at component level (TurnSwimlane.vue) ──────────────
// The usePipelineEvents composable wraps fetch + ReadableStream plumbing that
// couples tightly to browser/runtime primitives. We don't unit-test it here;
// SSE parser + viewmodel pure functions (above) cover the spec-critical logic,
// and TurnSwimlane.vue's own component tests will verify the integration.
