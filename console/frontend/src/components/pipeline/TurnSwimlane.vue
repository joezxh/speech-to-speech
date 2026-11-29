<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { usePipelineEvents } from '@/features/pipeline/composables/usePipelineEvents'
import {
  classifyTurnPhase,
  turnFramesToLanes,
  type PipelineFrame,
  type TurnFrame
} from '@/features/pipeline/model/metrics'

const props = withDefaults(
  defineProps<{
    /** Realtime mode: subscribe to this instance's engine stream. */
    instanceId?: string
    /** Replay mode: render these frames directly (no SSE). */
    frames?: PipelineFrame[]
  }>(),
  { instanceId: undefined, frames: undefined }
)

const { t } = useI18n()

const selectedFrameKey = ref<string | null>(null)
const containerEl = ref<HTMLElement | null>(null)

// ── frame source ───────────────────────────────────────────────────────────

const isRealtime = computed(() => !!props.instanceId)

const { state: rtState, subscribe, unsubscribe } = usePipelineEvents()

const frames = computed<PipelineFrame[]>(() => {
  if (props.frames) return props.frames
  return rtState.frames
})

const timeline = computed(() => turnFramesToLanes(frames.value))

// Subscribe to realtime stream when instanceId arrives.
watch(
  () => props.instanceId,
  (id) => {
    if (!id) return
    void subscribe(id)
  },
  { immediate: true }
)
onBeforeUnmount(unsubscribe)

// ── rendering helpers ──────────────────────────────────────────────────────

const phaseLabelMap: Record<string, string> = {
  LISTENING: 'pipeline.swimlane.phase.listening',
  SOFT_ENDED: 'pipeline.swimlane.phase.softEnded',
  ANSWERING: 'pipeline.swimlane.phase.answering',
  CLOSED: 'pipeline.swimlane.phase.closed',
  FAILED: 'pipeline.swimlane.phase.failed'
}
function phaseLabel(phase: string) {
  return t(phaseLabelMap[phase] ?? phase)
}
function phaseClass(phase: string) {
  return `swimlane--phase-${phase.toLowerCase()}`
}

const KIND_LABEL_MAP: Record<string, string> = {
  speech_started: 'pipeline.swimlane.kind.speechStarted',
  speech_stopped: 'pipeline.swimlane.kind.speechStopped',
  partial_transcription: 'pipeline.swimlane.kind.partialTranscription',
  stt_final: 'pipeline.swimlane.kind.sttFinal',
  stt_failed: 'pipeline.swimlane.kind.sttFailed',
  audio_input_completed: 'pipeline.swimlane.kind.audioInputCompleted',
  response_done: 'pipeline.swimlane.kind.responseDone',
  tool_call_ready: 'pipeline.swimlane.kind.toolCallReady',
  response_failed: 'pipeline.swimlane.kind.responseFailed',
  barge_in: 'pipeline.swimlane.kind.bargeIn',
  cancel: 'pipeline.swimlane.kind.cancel',
  llm_first_token: 'pipeline.swimlane.kind.llmFirstToken',
  tts_first_audio: 'pipeline.swimlane.kind.ttsFirstAudio',
  vad_decision: 'pipeline.swimlane.kind.vadDecision',
  drop_stale: 'pipeline.swimlane.kind.dropStale',
  node_error: 'pipeline.swimlane.kind.nodeError'
}
function kindLabel(kind: string) {
  return t(KIND_LABEL_MAP[kind] ?? kind)
}

/** Deferred kinds rendered as a "未采集" placeholder line. */
const DEFERRED_KINDS = new Set([
  'llm_first_token', 'tts_first_audio', 'vad_decision', 'drop_stale', 'node_error'
])

function frameKey(f: TurnFrame): string {
  return `${f.seq ?? 0}-${f.turn_id ?? 'anon'}-${f.kind}`
}

/** Barge-in scissors marker: absolute position on lane timeline. */
const bargeIns = computed(() => {
  const out: { laneIndex: number; xPct: number; responseKey: string }[] = []
  timeline.value.lanes.forEach((lane, li) => {
    const totalFrames = lane.frames.length
    lane.frames.forEach((f, fi) => {
      if (f.kind === 'barge_in') {
        out.push({
          laneIndex: li,
          xPct: totalFrames > 1 ? (fi / (totalFrames - 1)) * 100 : 50,
          responseKey: f.response_key ?? ''
        })
      }
    })
  })
  return out
})

// ── keyboard navigation ────────────────────────────────────────────────────

const flatFrameEntries = computed(() => {
  const out: { laneIndex: number; frame: TurnFrame; key: string }[] = []
  timeline.value.lanes.forEach((lane, li) => {
    lane.frames.forEach(f => out.push({ laneIndex: li, frame: f, key: frameKey(f) }))
  })
  return out
})

function focusPrev() { moveSelection(-1) }
function focusNext() { moveSelection(1) }
function moveSelection(dir: number) {
  if (flatFrameEntries.value.length === 0) return
  const keys = flatFrameEntries.value.map(e => e.key)
  const currentIdx = selectedFrameKey.value ? keys.indexOf(selectedFrameKey.value) : -1
  const nextIdx = (currentIdx + dir + keys.length) % keys.length
  selectedFrameKey.value = keys[nextIdx]
}
function onKeydown(e: KeyboardEvent) {
  switch (e.key) {
    case 'ArrowLeft':
    case 'ArrowUp': e.preventDefault(); focusPrev(); break
    case 'ArrowRight':
    case 'ArrowDown': e.preventDefault(); focusNext(); break
    case 'Home': e.preventDefault(); if (flatFrameEntries.value.length) selectedFrameKey.value = flatFrameEntries.value[0].key; break
    case 'End': e.preventDefault(); if (flatFrameEntries.value.length) selectedFrameKey.value = flatFrameEntries.value[flatFrameEntries.value.length - 1].key; break
  }
}
</script>

<template>
  <section
    ref="containerEl"
    class="swimlane"
    :class="{ 'swimlane--realtime': isRealtime }"
    :aria-label="t('pipeline.swimlane.aria.region')"
    role="region"
    tabindex="0"
    @keydown="onKeydown"
  >
    <header class="swimlane__hdr">
      <span class="swimlane__title">{{ t('pipeline.swimlane.title') }}</span>
      <template v-if="isRealtime">
        <span
          class="swimlane__conn"
          :class="rtState.connected ? 'swimlane__conn--up' : 'swimlane__conn--down'"
          :aria-label="t(rtState.connected ? 'pipeline.swimlane.aria.connected' : 'pipeline.swimlane.aria.disconnected')"
        >
          {{ t(rtState.connected ? 'pipeline.swimlane.connected' : 'pipeline.swimlane.disconnected') }}
        </span>
        <span v-if="rtState.lastSeq" class="swimlane__meta">seq {{ rtState.lastSeq }}</span>
        <span v-if="rtState.error" class="swimlane__err">{{ rtState.error }}</span>
      </template>
      <template v-else>
        <span class="swimlane__meta">{{ frames?.length ?? 0 }} {{ t('pipeline.swimlane.frames') }}</span>
      </template>
    </header>

    <!-- Gap/missing-count banner (M5 §6.3 backpressure) -->
    <div
      v-if="timeline.missing_count > 0"
      class="swimlane__gap-banner"
      role="status"
      :aria-label="t('pipeline.swimlane.aria.missing', { n: timeline.missing_count })"
    >
      {{ t('pipeline.swimlane.missing', { n: timeline.missing_count }) }}
    </div>

    <!-- Empty state -->
    <div v-if="timeline.lanes.length === 0" class="swimlane__empty" role="status">
      {{ t(isRealtime ? 'pipeline.swimlane.waiting' : 'pipeline.swimlane.noFrames') }}
    </div>

    <!-- Swimlane grid: one row per turn·rev -->
    <ul
      v-else
      class="swimlane__grid"
      role="listbox"
      :aria-label="t('pipeline.swimlane.aria.lanes')"
    >
      <li
        v-for="(lane, li) in timeline.lanes"
        :key="`${lane.turn_id}#${lane.rev}`"
        class="swimlane__lane"
        :class="[phaseClass(classifyTurnPhase(lane.frames)), { 'swimlane__lane--forked': lane.rev > 1 }]"
        role="group"
        :aria-label="t('pipeline.swimlane.aria.lane', { id: lane.turn_id, rev: lane.rev })"
      >
        <header class="swimlane__lane-hdr">
          <span class="swimlane__turn-id">{{ lane.turn_id }}</span>
          <span v-if="lane.rev > 1" class="swimlane__rev" :title="t('pipeline.swimlane.reopen')">
            rev {{ lane.rev }} ↻
          </span>
          <span class="swimlane__phase">{{ phaseLabel(classifyTurnPhase(lane.frames)) }}</span>
        </header>
        <div class="swimlane__track">
          <!-- Time axis baseline -->
          <div class="swimlane__baseline" aria-hidden="true" />

          <!-- Deferred-kind placeholder line (drawn above track; spec "未采集") -->
          <div
            v-for="kind in ['llm_first_token', 'tts_first_audio', 'vad_decision', 'drop_stale', 'node_error']"
            :key="`${lane.turn_id}-${kind}`"
            class="swimlane__not-sampled"
            :title="t('pipeline.swimlane.notSampled')"
          >
            {{ t('pipeline.swimlane.notSampled') }}
          </div>

          <!-- Each frame as a pill -->
          <button
            v-for="(f, fi) in lane.frames"
            :key="frameKey(f)"
            type="button"
            class="swimlane__pill"
            :class="`swimlane__pill--${f.kind}`"
            :style="{ left: lane.frames.length > 1 ? (fi / (lane.frames.length - 1)) * 100 + '%' : '50%' }"
            :aria-label="
              t('pipeline.swimlane.aria.frame', {
                kind: kindLabel(f.kind),
                seq: f.seq ?? '?',
                node: f.node_id ?? ''
              })
            "
            :aria-selected="selectedFrameKey === frameKey(f)"
            :data-kbd="`${frameKey(f)}`"
            @click="selectedFrameKey = frameKey(f)"
          >
            <span class="swimlane__pill-label">{{ kindLabel(f.kind) }}</span>
            <span v-if="f.reason" class="swimlane__pill-reason">({{ f.reason }})</span>
            <span v-if="DEFERRED_KINDS.has(f.kind)" class="swimlane__pill-placeholder">{{ t('pipeline.swimlane.notSampled') }}</span>
          </button>

          <!-- Barge-in scissors marker -->
          <span
            v-for="bi in bargeIns.filter(b => b.laneIndex === li)"
            :key="`bi-${bi.responseKey}-${bi.xPct}`"
            class="swimlane__barge"
            :style="{ left: bi.xPct + '%' }"
            role="img"
            :aria-label="t('pipeline.swimlane.aria.barge')"
          >✂</span>
        </div>
      </li>
    </ul>

    <!-- Summary footer -->
    <footer v-if="timeline.lanes.length > 0" class="swimlane__footer">
      <span>{{ t('pipeline.swimlane.totalLanes', { n: timeline.lanes.length }) }}</span>
      <span>{{ t('pipeline.swimlane.totalFrames', { n: timeline.frame_count }) }}</span>
      <span v-if="timeline.reopen_points.length">{{ t('pipeline.swimlane.reopens', { n: timeline.reopen_points.length }) }}</span>
    </footer>
  </section>
</template>

<style scoped>
.swimlane {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 16px;
  height: 100%;
  overflow: hidden;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
}
.swimlane:focus {
  outline: 2px solid #1677ff;
  outline-offset: 2px;
}
.swimlane__hdr {
  display: flex;
  align-items: center;
  gap: 12px;
}
.swimlane__title {
  font-size: 14px;
  font-weight: 600;
  color: #1f1f1f;
}
.swimlane__conn {
  font-size: 11px;
  padding: 1px 6px;
  border-radius: 10px;
  border: 1px solid #d9d9d9;
}
.swimlane__conn--up { border-color: #52c41a; color: #389e0d; }
.swimlane__conn--down { border-color: #ff4d4f; color: #cf1322; }
.swimlane__meta { font-size: 11px; color: #8c8c8c; }
.swimlane__err { font-size: 11px; color: #cf1322; }

.swimlane__gap-banner {
  background: #fff2e8;
  border: 1px solid #ffbb96;
  color: #d46b08;
  padding: 4px 10px;
  border-radius: 4px;
  font-size: 12px;
}

.swimlane__empty {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #bfbfbf;
  font-size: 13px;
}

.swimlane__grid {
  list-style: none;
  margin: 0;
  padding: 0;
  flex: 1;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.swimlane__lane {
  border: 1px solid #f0f0f0;
  border-radius: 6px;
  padding: 6px 10px;
  background: #fafafa;
}
.swimlane__lane--forked { border-style: dashed; border-color: #d9d9d9; }
.swimlane--phase-listening   { background: #e6f4ff; border-color: #91caff; }
.swimlane--phase-soft_ended  { background: #fff7e6; border-color: #ffd591; }
.swimlane--phase-answering   { background: #f9f0ff; border-color: #d3adf7; }
.swimlane--phase-closed      { background: #f6ffed; border-color: #b7eb8f; }
.swimlane--phase-failed      { background: #fff1f0; border-color: #ffa39e; }

.swimlane__lane-hdr {
  display: flex;
  gap: 8px;
  align-items: baseline;
  font-size: 11px;
  color: #595959;
  margin-bottom: 4px;
}
.swimlane__turn-id { font-weight: 600; color: #262626; }
.swimlane__rev { color: #d46b08; }
.swimlane__phase { margin-left: auto; font-style: italic; }

.swimlane__track {
  position: relative;
  height: 32px;
  min-width: 120px;
}
.swimlane__baseline {
  position: absolute;
  top: 50%;
  left: 8px; right: 8px;
  height: 1px;
  background: #d9d9d9;
}
.swimlane__pill {
  position: absolute;
  top: 2px;
  transform: translateX(-50%);
  border: 1px solid #bfbfbf;
  border-radius: 10px;
  padding: 1px 8px;
  font-size: 11px;
  background: #ffffff;
  cursor: pointer;
  white-space: nowrap;
}
.swimlane__pill:hover { box-shadow: 0 1px 3px rgba(0,0,0,.12); }
.swimlane__pill:focus { outline: 2px solid #1677ff; outline-offset: 1px; z-index: 1; }
.swimlane__pill--speech_started      { border-color: #1677ff; color: #0958d9; }
.swimlane__pill--speech_stopped      { border-color: #1677ff; color: #0958d9; }
.swimlane__pill--partial_transcription { border-color: #722ed1; color: #531dab; }
.swimlane__pill--stt_final           { border-color: #389e0d; color: #135200; }
.swimlane__pill--stt_failed          { border-color: #cf1322; color: #cf1322; background: #fff1f0; }
.swimlane__pill--response_done       { border-color: #389e0d; color: #135200; background: #f6ffed; }
.swimlane__pill--response_failed     { border-color: #cf1322; color: #cf1322; background: #fff1f0; }
.swimlane__pill--barge_in            { border-color: #d46b08; color: #d46b08; background: #fff7e6; }
.swimlane__pill--cancel              { border-color: #595959; color: #262626; background: #f5f5f5; }
.swimlane__pill-label { font-weight: 500; }
.swimlane__pill-reason { color: #8c8c8c; font-size: 10px; margin-left: 3px; }
.swimlane__pill-placeholder { color: #bfbfbf; font-style: italic; margin-left: 3px; font-size: 10px; }

.swimlane__not-sampled {
  position: absolute;
  top: -2px;
  left: 8px;
  right: 8px;
  height: 10px;
  border-top: 1px dashed #d9d9d9;
  font-size: 9px;
  color: #bfbfbf;
  display: flex;
  justify-content: center;
}

.swimlane__barge {
  position: absolute;
  top: 8px;
  transform: translateX(-50%);
  color: #d46b08;
  font-size: 14px;
  pointer-events: none;
}

.swimlane__footer {
  display: flex;
  gap: 16px;
  font-size: 11px;
  color: #8c8c8c;
  border-top: 1px solid #f0f0f0;
  padding-top: 6px;
}
</style>
