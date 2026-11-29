/**
 * Thin wrapper around the archive API for replay mode (M6 §6.4).
 *
 * Kept intentionally minimal: one method pulls the archive once (no cursor
 * pagination yet — the full turn usually fits under 2000 frames, and cursor
 * pagination lives in the backend for when it doesn't). The archive frames
 * are shaped identically to realtime frames (backend's row_to_frame_dict
 * projects to the same SSE-compatible shape) so TurnSwimlane.vue renders them
 * without a dual-schema branch.
 */
import { ref } from 'vue'

import { pipelineApi } from '@/features/pipeline/api/pipeline'
import type { PipelineFrame } from '@/features/pipeline/model/metrics'

export function usePipelineReplay() {
  const frames = ref<PipelineFrame[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)
  const total = ref(0)

  async function load(opts: { instance_id: string; turn_id?: string; limit?: number }) {
    loading.value = true
    error.value = null
    try {
      const res = await pipelineApi.getArchive({
        instance_id: opts.instance_id,
        turn_id: opts.turn_id,
        limit: opts.limit ?? 2000
      })
      frames.value = res.frames as PipelineFrame[]
      total.value = res.total
    } catch (err) {
      error.value = err instanceof Error ? err.message : 'load_failed'
      frames.value = []
    } finally {
      loading.value = false
    }
  }

  function clear() {
    frames.value = []
    error.value = null
    total.value = 0
  }

  return { frames, loading, error, total, load, clear }
}
