/**
 * Fetch-based SSE composable for /api/v1/pipeline/events (M5 §6.4).
 *
 * Uses `fetch` (not `EventSource`) because the route requires an
 * `Authorization: Bearer` header — EventSource cannot set headers. The Bearer
 * comes from `readToken()`; a 401 from the console backend triggers the
 * client interceptor's refresh flow and a redirect-to-login, so this
 * composable only retries on network failures.
 *
 * Reconnect with `Last-Event-ID` sent as a query param (the console backend
 * SSE route currently doesn't honour it — that's M6 replay scope — but we
 * send it anyway so reconnects skip old frames once the backend is upgraded).
 *
 * Backpressure buffer (frames LRU):
 *   - New frames always accepted (array.push).
 *   - If buffer exceeds MAX_FRAMES, we drop the OLDEST stats frames first,
 *     then the oldest non-ping frame. The UI reads live from refs, so missed
 *     frames only hurt the timeline; turning off the component reconnects
 *     cleanly.
 */
import { computed, onBeforeUnmount, reactive, type ComputedRef } from 'vue'

import { readToken } from '@/utils/storage'

import {
  parseFrame,
  SseParser,
  turnFramesToLanes,
  type PipelineFrame,
  type TurnFrame
} from '../model/metrics'

const MAX_FRAMES = 500
const RECONNECT_BASE_MS = 500
const RECONNECT_MAX_MS = 30_000

export interface PipelineEventsState {
  connected: boolean
  frames: PipelineFrame[]
  turnFrames: TurnFrame[]
  lastSeq: number
  bootId: string | null
  error: string | null
}

export interface UsePipelineEventsReturn {
  state: PipelineEventsState
  subscribe: (instanceId: string, opts?: { profile?: string }) => Promise<void>
  unsubscribe: () => void
  /** Projection of the current frame log → swimlane viewmodel data. */
  timeline: ComputedRef<ReturnType<typeof import('../model/metrics').turnFramesToLanes>>
}

export function usePipelineEvents(): UsePipelineEventsReturn {
  const state = reactive<PipelineEventsState>({
    connected: false,
    frames: [],
    turnFrames: [],
    lastSeq: 0,
    bootId: null,
    error: null
  })

  let controller: AbortController | null = null
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null
  let running = false
  let attempt = 0
  let currentInstance = ''
  let currentProfile: string | undefined

  const timeline = computed(() => turnFramesToLanes(state.frames))

  function scheduleReconnect(): void {
    if (!currentInstance) return
    const delay = Math.min(RECONNECT_BASE_MS * (1 << attempt), RECONNECT_MAX_MS)
    attempt++
    reconnectTimer = setTimeout(() => {
      void subscribe(currentInstance, { profile: currentProfile })
    }, delay)
  }

  async function subscribe(instanceId: string, opts?: { profile?: string }): Promise<void> {
    if (running) return
    currentInstance = instanceId
    currentProfile = opts?.profile
    running = true

    if (reconnectTimer) { clearTimeout(reconnectTimer); reconnectTimer = null }

    const token = readToken()
    if (!token) {
      state.error = 'no_token'
      running = false
      return
    }

    const params = new URLSearchParams({ instance_id: instanceId })
    if (currentProfile) params.set('profile', currentProfile)
    if (state.lastSeq > 0) params.set('Last-Event-ID', String(state.lastSeq))

    controller = new AbortController()
    const url = `/api/v1/pipeline/events?${params.toString()}`

    try {
      const resp = await fetch(url, {
        headers: { Authorization: `Bearer ${token}` },
        signal: controller.signal,
        cache: 'no-store'
      })
      if (!resp.ok || !resp.body) {
        state.connected = false
        state.error = `http_${resp.status}`
        scheduleReconnect()
        running = false
        return
      }
      state.connected = true
      state.error = null
      attempt = 0

      const parser = new SseParser()
      const reader = resp.body.getReader()
      const decoder = new TextDecoder()

      let reading = true
      while (reading) {
        const { value, done } = await reader.read()
        if (done) { reading = false; break }
        const text = decoder.decode(value, { stream: true })
        const blocks = parser.feed(text)
        for (const block of blocks) {
          const frame = parseFrame(block)
          if (!frame) continue
          pushFrame(frame)
        }
      }
      // Reached EOF — server closed the stream. Resume if we weren't cancelled.
      state.connected = false
      running = false
      if (!controller.signal.aborted) scheduleReconnect()
    } catch (err) {
      if ((err as { name?: string })?.name === 'AbortError') {
        state.connected = false
        running = false
        return
      }
      state.connected = false
      state.error = 'network'
      running = false
      scheduleReconnect()
    }
  }

  function unsubscribe(): void {
    running = false
    if (reconnectTimer) { clearTimeout(reconnectTimer); reconnectTimer = null }
    controller?.abort()
    controller = null
    state.connected = false
  }

  function pushFrame(frame: PipelineFrame): void {
    // Track boot_id from first hello so UI can detect instance swap.
    if (frame.type === 'hello') {
      if (!state.bootId) state.bootId = frame.boot_id
      else if (state.bootId !== frame.boot_id) {
        // Instance restarted — purge old frames.
        state.frames = []
        state.turnFrames = []
        state.lastSeq = 0
        state.bootId = frame.boot_id
      }
      return // hello isn't a turn frame; don't push to the lane log.
    }

    const seq = (frame as { seq?: unknown }).seq
    if (typeof seq === 'number') {
      if (seq <= state.lastSeq && frame.type !== 'gap') {
        // Late or out-of-order frame — drop (hub guarantees monotonic).
        return
      }
      state.lastSeq = seq
    }

    state.frames.push(frame)
    if (frame.type === 'turn') state.turnFrames.push(frame as TurnFrame)

    // Backpressure: LRU drop once over MAX_FRAMES.
    if (state.frames.length > MAX_FRAMES) {
      // Drop stats frames first (least useful for replay).
      const statsIdx = state.frames.findIndex(f => f.type === 'stats')
      if (statsIdx !== -1) {
        state.frames.splice(statsIdx, 1)
      } else {
        const oldest = state.frames.findIndex(f => f.type !== 'ping')
        if (oldest !== -1) {
          const removed = state.frames.splice(oldest, 1)[0]
          if (removed.type === 'turn') {
            const tfIdx = state.turnFrames.indexOf(removed as TurnFrame)
            if (tfIdx !== -1) state.turnFrames.splice(tfIdx, 1)
          }
        }
      }
    }
  }

  onBeforeUnmount(unsubscribe)

  return { state, subscribe, unsubscribe, timeline }
}
