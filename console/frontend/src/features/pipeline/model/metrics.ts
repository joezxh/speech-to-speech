/**
 * SSE frame contracts for the pipeline metrics stream (M5 §6.3).
 *
 * Wire format (engine src/speech_to_speech/pipeline/observe/sse.py):
 *   event: <type>\n[id: <seq>\n]data: <json>\n\n
 *
 * Frame types:
 *   hello   — sent once on stream open; carries instance identity.
 *   graph   — runtime topology snapshot (seq-bearing).
 *   turn    — per-turn event frame (seq-bearing); `kind` discriminates.
 *   stats   — periodic stats snapshot (seq-bearing).
 *   gap     — gap marker, `missing_seq`.
 *   ping    — keep-alive, no id/seq.
 */

// ── frame tag union ────────────────────────────────────────────────────────

export type PipelineFrameType = 'hello' | 'graph' | 'turn' | 'stats' | 'gap' | 'ping'

export type TurnFrameKind =
  | 'speech_started'
  | 'speech_stopped'
  | 'partial_transcription'
  | 'stt_final'
  | 'stt_failed'
  | 'audio_input_completed'
  | 'response_done'
  | 'tool_call_ready'
  | 'response_failed'
  | 'llm_first_token'   // deferred (M5 §6.3 placeholder)
  | 'tts_first_audio'   // deferred
  | 'vad_decision'      // deferred
  | 'drop_stale'        // deferred
  | 'barge_in'
  | 'cancel'
  | 'node_error'        // deferred

// ── discriminators ────────────────────────────────────────────────────────

export interface HelloFrame {
  type: 'hello'
  instance_id: string
  boot_id: string
  engine_version?: string
  ts_wall_ms?: number
}

export interface GraphFrame {
  type: 'graph'
  seq: number
  instance_id: string
  boot_id: string
  nodes: unknown[]
  edges: unknown[]
  spec_hash?: string
}

export interface TurnFrame {
  type: 'turn'
  seq: number
  instance_id?: string
  conn_id?: string
  unit?: string
  kind: TurnFrameKind
  turn_id?: string
  rev?: number
  node_id?: string
  response_key?: string
  reason?: string
  detail?: Record<string, unknown>
  ts_mono_ms?: number
  ts_wall_ms?: number
}

export interface StatsFrame {
  type: 'stats'
  seq: number
  instance_id?: string
  active_connections?: number
  pending_turns?: number
  node_queue_depths?: Record<string, number>
  current_turn?: { turn_id?: string; phase?: string } | null
}

export interface GapFrame {
  type: 'gap'
  seq: number
  missing_seq: number
  instance_id?: string
}

export interface PingFrame {
  type: 'ping'
}

export type PipelineFrame =
  | HelloFrame
  | GraphFrame
  | TurnFrame
  | StatsFrame
  | GapFrame
  | PingFrame

// ── SSE parser ─────────────────────────────────────────────────────────────

/** One SSE block accumulated from a streaming fetch ReadableStream. */
export interface SseBlock {
  event: string
  id?: string
  data: string
}

/**
 * Accumulates an SSE stream line-by-line (or chunk-by-chunk split on `\n`).
 * `feed` returns completed blocks; trailing partial data stays buffered.
 *
 * Matches the MDN spec exactly:
 *   - lines ending in `\r\n`, `\r`, or `\n` are equivalent
 *   - empty line → dispatch
 *   - `:` prefix → comment, ignore
 *   - field name before `:`; value after optional space
 */
export class SseParser {
  private buf = ''
  private curEvent = 'message'
  private curId: string | undefined = undefined
  private curData = ''

  /** Feed raw text chunks; returns blocks completed in this call (0..n). */
  feed(chunk: string): SseBlock[] {
    this.buf += chunk
    const out: SseBlock[] = []
    // Split on any line terminator; keep trailing partial line.
    const lines = this.buf.split(/\r?\n|\r/)
    // Last element is either '' (ended with newline) or a partial line.
    const last = lines.pop() as string
    this.buf = last // re-buffer partial tail

    for (const line of lines) {
      if (line === '') {
        // dispatch
        if (this.curData.length > 0 || this.curEvent !== 'message' || this.curId !== undefined) {
          out.push({ event: this.curEvent, id: this.curId, data: this.curData })
        }
        this.curEvent = 'message'
        this.curId = undefined
        this.curData = ''
        continue
      }
      if (line.startsWith(':')) continue
      const idx = line.indexOf(':')
      let field: string
      let value: string
      if (idx === -1) {
        field = line
        value = ''
      } else {
        field = line.slice(0, idx)
        value = line.slice(idx + 1)
        if (value.startsWith(' ')) value = value.slice(1)
      }
      switch (field) {
        case 'event': this.curEvent = value; break
        case 'id': this.curId = value || undefined; break
        case 'data':
          this.curData += this.curData.length > 0 ? '\n' : ''
          this.curData += value
          break
        // `retry` ignored — composable uses its own backoff.
      }
    }
    return out
  }

  /** Drain any pending block (caller lost the connection mid-block). */
  drain(): SseBlock | null {
    if (this.curData.length === 0 && this.curEvent === 'message' && this.curId === undefined) return null
    const block: SseBlock = { event: this.curEvent, id: this.curId, data: this.curData }
    this.curEvent = 'message'; this.curId = undefined; this.curData = ''; this.buf = ''
    return block
  }
}

/** Parse an SSE data block into a PipelineFrame; returns null on malformed data. */
export function parseFrame(block: SseBlock): PipelineFrame | null {
  if (block.event === 'ping') return { type: 'ping' } as PingFrame
  if (block.event === 'hello') {
    try { return JSON.parse(block.data) as HelloFrame } catch { return null }
  }
  try {
    const obj = JSON.parse(block.data) as Record<string, unknown>
    // The hub re-emits frames with the engine's native `type` field already set.
    const t = obj.type as string
    if (t === 'graph') return obj as unknown as GraphFrame
    if (t === 'turn') return obj as unknown as TurnFrame
    if (t === 'stats') return obj as unknown as StatsFrame
    if (t === 'gap') return obj as unknown as GapFrame
    return obj as unknown as PipelineFrame
  } catch { return null }
}

// ── swimlane projection (pure, M5 Task G) ──────────────────────────────────

export interface TurnLane {
  turn_id: string
  rev: number
  /** Frames in chronological order for this turn·rev. */
  frames: TurnFrame[]
  /** Whether a speculative reopen created a fork — two lanes share a turn_id. */
  forked_from?: string
}

export interface SwimlaneProject {
  lanes: TurnLane[]
  /** Turn·revs where `rev>1` (reopen/forked). */
  reopen_points: string[]
  /** Total turn frames processed (excluding gap/ping). */
  frame_count: number
  /** Latest seq seen (for UI progress bars). */
  latest_seq: number
  /** Missing seq count from gap frames. */
  missing_count: number
}

/**
 * Project a flat frame log into per-turn swimlanes.
 *
 * - Frames without `turn_id` / not `TurnFrame` are skipped from lanes
 *   (hello/graph/stats/gap/ping don't belong to a turn).
 * - `speech_started` with `reopened: true` on the wire appears as
 *   kind=speech_started reason=reopen after Task C's project_pipeline_event.
 *   We treat any two frames sharing a `turn_id` but different `rev` as a fork.
 */
export function turnFramesToLanes(frames: PipelineFrame[]): SwimlaneProject {
  const lanes = new Map<string, TurnLane>()       // key = `${turn_id}#${rev}`
  const reopenPoints: string[] = []
  let latestSeq = 0
  let missingCount = 0
  let frameCount = 0

  for (const f of frames) {
    const seq = (f as { seq?: unknown }).seq
    if (typeof seq === 'number' && seq > latestSeq) latestSeq = seq

    if (f.type === 'gap') { missingCount++; continue }
    if (f.type === 'ping' || f.type === 'hello') continue

    if (f.type !== 'turn') continue
    const tf = f as TurnFrame
    if (!tf.turn_id) continue
    const rev = typeof tf.rev === 'number' ? tf.rev : 0
    const key = `${tf.turn_id}#${rev}`
    if (!lanes.has(key)) {
      lanes.set(key, { turn_id: tf.turn_id, rev, frames: [] })
      if (rev > 1) reopenPoints.push(key)
    }
    lanes.get(key)!.frames.push(tf)
    frameCount++
  }

  // Sort lanes by (turn_id lexical → rev) so concurrent turns stack deterministically.
  const sorted = Array.from(lanes.values()).sort((a, b) => {
    if (a.turn_id < b.turn_id) return -1
    if (a.turn_id > b.turn_id) return 1
    return a.rev - b.rev
  })
  for (const lane of sorted) lane.frames.sort((a, b) => (a.seq ?? 0) - (b.seq ?? 0))

  return {
    lanes: sorted,
    reopen_points: reopenPoints,
    frame_count: frameCount,
    latest_seq: latestSeq,
    missing_count: missingCount
  }
}

/** Which phase is this turn in? Drives the swimlane fill color. */
export function classifyTurnPhase(frames: TurnFrame[]): 'LISTENING' | 'SOFT_ENDED' | 'ANSWERING' | 'CLOSED' | 'FAILED' {
  if (frames.some(f => f.kind === 'response_failed' || f.kind === 'stt_failed')) return 'FAILED'
  const hasResponseDone = frames.some(f => f.kind === 'response_done')
  const hasSpeech = frames.some(f => f.kind === 'speech_started')
  const hasStopped = frames.some(f => f.kind === 'speech_stopped')
  if (hasResponseDone) return 'CLOSED'
  if (hasSpeech && hasStopped && !hasResponseDone) return 'SOFT_ENDED'
  if (hasSpeech && !hasStopped) return 'LISTENING'
  if (hasResponseDone === false && hasSpeech === false) return 'ANSWERING'
  // Default: at least speech_started means we're in listening.
  return 'LISTENING'
}
