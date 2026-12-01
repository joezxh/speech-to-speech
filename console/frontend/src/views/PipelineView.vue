<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { message } from 'ant-design-vue'

import CanvasTopology from '@/components/pipeline/CanvasTopology.vue'
import NodeInspector from '@/components/pipeline/NodeInspector.vue'
import DiagnosticsDrawer from '@/components/pipeline/DiagnosticsDrawer.vue'
import PublishChecklist from '@/components/pipeline/PublishChecklist.vue'
import TurnSwimlane from '@/components/pipeline/TurnSwimlane.vue'
import { usePipelineEvents } from '@/features/pipeline/composables/usePipelineEvents'
import { usePipelineReplay } from '@/features/pipeline/composables/usePipelineReplay'
import { classifyTurnPhase } from '@/features/pipeline/model/metrics'
import { pipelineApi } from '@/features/pipeline/api/pipeline'
import { getDraft, discardDraft } from '@/api/profiles'
import {
  TRUNK_ORDER,
  addNode,
  deterministicLayout,
  diffHighlights,
  documentToGraph,
  removeNode,
  type CanvasGraph,
  type DiffHighlights
} from '@/features/pipeline/pipeline.viewmodel'
import type {
  CatalogResponse,
  Diagnostic,
  DraftSaveResponse,
  PipelineDef,
  PipelineDocument,
  ValidateMode
} from '@/features/pipeline/model/types'

const route = useRoute()
const { t } = useI18n()

const profile = computed(() => (route.query.profile as string) || 'prod')
const instanceId = computed(() => (route.query.instance_id as string) || '')

// ── M6 Task D: timeline mode (realtime vs replay) ──────────────────────────
const timelineMode = ref<'realtime' | 'replay'>('realtime')
const replayInstance = ref('')
const replayTurnId = ref('')
const replay = usePipelineReplay()
const replayFrames = computed(() => replay.frames.value)

const catalog = ref<CatalogResponse | null>(null)
const document = ref<PipelineDocument>({})
const baseVersion = ref(0)
const draftRevision = ref<number | null>(null)

const selectedId = ref<string | null>(null)
const activeTab = ref<'topology' | 'timeline'>('topology')

const diagnostics = ref<Diagnostic[]>([])
const validateMode = ref<ValidateMode | null>(null)
const engineVersion = ref<string | null>(null)
const diagOpen = ref(false)

const dirty = ref(false)
const saving = ref(false)
const validating = ref(false)
const loading = ref(false)

const r4Open = ref(false)
const publishOpen = ref(false)
const publishing = ref(false)
const diff = ref<DiffHighlights | null>(null)

const addType = ref<string>()

// ── Task I: runtime status band (only when instance_id on the URL) ────────
const { state: rtState, subscribe: rtSubscribe, unsubscribe: rtUnsubscribe } = usePipelineEvents()

const runtimeLane = computed(() => {
  if (!rtState.frames.some(f => f.type === 'turn')) return null
  const latest = [...rtState.frames]
    .filter(f => f.type === 'turn')
    .sort((a, b) => (b.seq ?? 0) - (a.seq ?? 0))[0] as { turn_id?: string } | undefined
  if (!latest?.turn_id) return null
  const laneFrames = rtState.frames
    .filter(f => f.type === 'turn' && (f as { turn_id?: string }).turn_id === latest.turn_id)
    .map(f => f as import('@/features/pipeline/model/metrics').TurnFrame)
  return { turn_id: latest.turn_id, phase: classifyTurnPhase(laneFrames), frames: laneFrames }
})

// ── Task J: spec_hash drift (boot_id stability as proxy) ────────────────────
const firstBootId = ref<string | null>(null)
const bootIdChanged = computed(
  () => firstBootId.value !== null && rtState.bootId !== null && firstBootId.value !== rtState.bootId
)
watch(
  () => rtState.bootId,
  (bid) => {
    if (bid && firstBootId.value === null) firstBootId.value = bid
  }
)

const runtimeActive = computed(() => !!instanceId.value)
const driftStatus = computed<'offline' | 'healthy' | 'restarted' | 'unattached'>(() => {
  if (!runtimeActive.value) return 'unattached'
  if (rtState.bootId === null) return 'offline'
  if (bootIdChanged.value) return 'restarted'
  return 'healthy'
})

const graph = computed<CanvasGraph>(() =>
  catalog.value ? documentToGraph(document.value, catalog.value) : { nodes: [], edges: [] }
)
const positions = computed(() => deterministicLayout(graph.value))
const selectedNode = computed(() => graph.value.nodes.find((n) => n.id === selectedId.value))
const addableTypes = computed(
  () => catalog.value?.node_types.filter((nt) => nt.impl && nt.impl !== 'placeholder') ?? []
)

// ── load ───────────────────────────────────────────────────────────────────
onMounted(load)

async function load() {
  loading.value = true
  try {
    const [cat, draft] = await Promise.all([
      pipelineApi.getCatalog(),
      pipelineApi.getDraft(profile.value)
    ])
    catalog.value = cat
    document.value = draft.document
    baseVersion.value = draft.baseVersion
    draftRevision.value = draft.draftRevision
    // R4: a pending param (patch) draft must be resolved before editing.
    try {
      const pd = await getDraft(profile.value)
      if (pd.draft && Object.keys(pd.draft).length > 0) r4Open.value = true
    } catch {
      /* no param draft */
    }
  } catch (e) {
    message.error(t('pipeline.error.loadDraft'))
  } finally {
    loading.value = false
  }
}

// ── debounced draft save (R3 revision CAS) ─────────────────────────────────
let saveTimer: number | null = null
function scheduleSave() {
  dirty.value = true
  if (saveTimer !== null) window.clearTimeout(saveTimer)
  saveTimer = window.setTimeout(saveDraft, 500)
}
// ── Task I+J: auto-subscribe runtime stream on instance_id query param ────
watch(instanceId, (id, prev) => {
  if (prev) rtUnsubscribe()
  if (id) void rtSubscribe(id)
  // Reset firstBoot tracking so a new instance starts clean.
  if (id !== prev) firstBootId.value = null
}, { immediate: true })

onBeforeUnmount(() => {
  rtUnsubscribe()
  if (saveTimer !== null) window.clearTimeout(saveTimer)
})

async function saveDraft() {
  saving.value = true
  try {
    const res: DraftSaveResponse = await pipelineApi.putDraft(profile.value, {
      document: document.value,
      baseVersion: baseVersion.value,
      draftRevision: draftRevision.value
    })
    document.value = res.document
    baseVersion.value = res.baseVersion
    draftRevision.value = res.draftRevision
    dirty.value = false
  } catch (e) {
    // 409 base_version_conflict / draft_revision_conflict → never silently overwrite.
    message.error(t('pipeline.conflict.reload'))
  } finally {
    saving.value = false
  }
}

// ── edits (trunk → blocks[stages]; attach → nodes) ─────────────────────────
function patchNode(nodeId: string, patch: Record<string, unknown>) {
  const next = JSON.parse(JSON.stringify(document.value)) as PipelineDocument
  if ((TRUNK_ORDER as readonly string[]).includes(nodeId)) {
    const pipelines: Record<string, PipelineDef> = next.pipelines ?? {}
    const def = Object.values(pipelines).find((p) => !!p.stages?.[nodeId])
    const blockId = def?.stages?.[nodeId] as string | undefined
    if (blockId) {
      next.blocks = next.blocks ?? {}
      next.blocks[blockId] = { ...(next.blocks[blockId] ?? {}), ...patch }
    }
  } else {
    next.nodes = next.nodes ?? {}
    next.nodes[nodeId] = { ...(next.nodes[nodeId] ?? {}), ...patch }
  }
  document.value = next
  scheduleSave()
}

function onBackend(nodeId: string, backend: string) {
  patchNode(nodeId, { backend: backend || null })
}
function onEnabled(nodeId: string, enabled: boolean) {
  patchNode(nodeId, { enabled })
}
function onSettings(nodeId: string, settings: Record<string, unknown>) {
  patchNode(nodeId, { settings })
}
function onRemove(nodeId: string) {
  document.value = removeNode(document.value, nodeId)
  if (selectedId.value === nodeId) selectedId.value = null
  scheduleSave()
}
function doAddNode() {
  if (!addType.value || !catalog.value) return
  const id = `${addType.value}_${Date.now().toString(36)}`
  document.value = addNode(document.value, id, {
    type: addType.value,
    enabled: true,
    attach: { node: 'stt', anchor: 'pre' }
  })
  selectedId.value = id
  addType.value = undefined
  scheduleSave()
}

// ── validate ────────────────────────────────────────────────────────────────
async function doValidate() {
  validating.value = true
  try {
    const res = await pipelineApi.validate(profile.value, { document: document.value })
    diagnostics.value = res.diagnostics
    validateMode.value = res.mode
    engineVersion.value = res.engine_version
    diagOpen.value = true
    if (res.ok) message.success(t('pipeline.actions.validatedOk'))
  } catch {
    message.error(t('pipeline.error.validate'))
  } finally {
    validating.value = false
  }
}

// ── publish (diff preflight → confirm → publish) ───────────────────────────
async function openPublish() {
  try {
    const res = await pipelineApi.diff(profile.value, {
      source: { version: baseVersion.value },
      target: { document: document.value }
    })
    diff.value = diffHighlights(res)
    publishOpen.value = true
  } catch {
    message.error(t('pipeline.error.diff'))
  }
}
async function doPublish() {
  publishing.value = true
  try {
    await pipelineApi.publish(profile.value, { baseVersion: baseVersion.value })
    message.success(t('pipeline.actions.publishedOk'))
    publishOpen.value = false
    await load()
  } catch {
    message.error(t('pipeline.error.publish'))
  } finally {
    publishing.value = false
  }
}

// ── R4 dual-draft resolution ────────────────────────────────────────────────
async function r4Merge() {
  try {
    const res = await pipelineApi.mergeParamDraft(profile.value)
    if (!res.merged) {
      message.info(res.reason ? t(`pipeline.merge.reason.${res.reason}`) : t('pipeline.merge.reason.no_param_draft'))
    }
    r4Open.value = false
    await load()
  } catch {
    message.error(t('pipeline.error.merge'))
  }
}
async function r4Discard() {
  try {
    await discardDraft(profile.value)
    r4Open.value = false
    message.success(t('pipeline.actions.patchDiscarded'))
  } catch {
    message.error(t('pipeline.error.discard'))
  }
}

async function discardCanvasDraft() {
  try {
    await pipelineApi.discardDraft(profile.value)
    await load()
    message.success(t('pipeline.actions.canvasDraftDiscarded'))
  } catch {
    message.error(t('pipeline.error.discard'))
  }
}
</script>

<template>
  <div class="pipeline-view">
    <header class="pipeline-view__bar">
      <h2 class="pipeline-view__title">{{ t('pipeline.title') }}</h2>
      <a-tag>{{ profile }}</a-tag>

      <!-- M5 Task I+J: runtime status band (only visible when instance_id on URL) -->
      <template v-if="runtimeActive">
        <span
          class="pv-runtime-pill"
          :class="
            rtState.connected
              ? 'pv-runtime-pill--up'
              : 'pv-runtime-pill--down'
          "
          :title="rtState.bootId ? `boot_id=${rtState.bootId}` : ''"
        >
          {{ rtState.connected ? t('pipeline.swimlane.connected') : t('pipeline.swimlane.disconnected') }}
        </span>
        <span
          v-if="runtimeLane"
          class="pv-runtime-pill pv-runtime-pill--phase"
          :class="`pv-runtime-pill--phase-${runtimeLane.phase.toLowerCase()}`"
        >
          {{ runtimeLane.phase }}
        </span>
        <span
          class="pv-runtime-pill pv-runtime-pill--drift"
          :class="
            driftStatus === 'healthy'
              ? 'pv-runtime-pill--healthy'
              : driftStatus === 'restarted'
                ? 'pv-runtime-pill--restarted'
                : 'pv-runtime-pill--offline'
          "
          :title="
            driftStatus === 'healthy'
              ? t('pipeline.swimlane.drift.healthy')
              : driftStatus === 'restarted'
                ? t('pipeline.swimlane.drift.restarted')
                : t('pipeline.swimlane.drift.offline')
          "
        >
          {{
            driftStatus === 'healthy'
              ? t('pipeline.swimlane.drift.healthyShort')
              : driftStatus === 'restarted'
                ? t('pipeline.swimlane.drift.restartedShort')
                : t('pipeline.swimlane.drift.offlineShort')
          }}
        </span>
      </template>

      <span class="pipeline-view__status">
        <template v-if="saving">{{ t('pipeline.status.saving') }}</template>
        <template v-else-if="dirty">{{ t('pipeline.status.dirty') }}</template>
        <template v-else>{{ t('pipeline.status.saved') }}</template>
      </span>
      <div class="pipeline-view__spacer" />
      <a-select
        v-model:value="addType"
        :placeholder="t('pipeline.actions.addNode')"
        style="width: 180px"
        :options="addableTypes.map((nt) => ({ value: nt.type, label: nt.type }))"
        @update:value="doAddNode"
      />
      <a-button :loading="validating" @click="doValidate">{{ t('pipeline.actions.validate') }}</a-button>
      <a-button type="primary" @click="openPublish">{{ t('pipeline.actions.publish') }}</a-button>
      <a-button danger @click="discardCanvasDraft">{{ t('pipeline.actions.discard') }}</a-button>
    </header>

    <a-tabs v-model:active-key="activeTab" class="pipeline-view__tabs">
      <a-tab-pane key="topology" :tab="t('pipeline.tabs.topology')">
        <div class="pipeline-view__body">
          <section class="pipeline-view__canvas">
            <div v-if="loading" class="pipeline-view__placeholder">{{ t('pipeline.status.loading') }}</div>
            <CanvasTopology
              v-else
              :graph="graph"
              :positions="positions"
              :diagnostics="diagnostics"
              :selected-id="selectedId"
              @select="(id) => (selectedId = id)"
            />
          </section>
          <aside class="pipeline-view__inspector">
            <NodeInspector
              :node-id="selectedId"
              :node="selectedNode"
              :document="document"
              :catalog="catalog ?? { engine_version: '', node_types: [], backends: [], constraints: [] }"
              @backend="onBackend"
              @enabled="onEnabled"
              @settings="onSettings"
              @remove="onRemove"
            />
          </aside>
        </div>
      </a-tab-pane>
      <a-tab-pane key="timeline" :tab="t('pipeline.tabs.timeline')">
        <div class="pv-timeline-toolbar">
          <a-radio-group v-model:value="timelineMode" size="small">
            <a-radio-button value="realtime">
              {{ t('pipeline.swimlane.mode.realtime') }}
            </a-radio-button>
            <a-radio-button value="replay">
              {{ t('pipeline.swimlane.mode.replay') }}
            </a-radio-button>
          </a-radio-group>
          <template v-if="timelineMode === 'replay'">
            <a-input
              v-model:value="replayInstance"
              :placeholder="t('pipeline.swimlane.replay.instancePlaceholder')"
              :style="{ width: 180 }"
            />
            <a-input
              v-model:value="replayTurnId"
              :placeholder="t('pipeline.swimlane.replay.turnPlaceholder')"
              :style="{ width: 140 }"
            />
            <a-button
              size="small"
              :loading="replay.loading"
              @click="
                replay.load({
                  instance_id: replayInstance,
                  turn_id: replayTurnId || undefined,
                  limit: 2000
                })
              "
            >
              {{ t('pipeline.swimlane.replay.load') }}
            </a-button>
            <span v-if="replay.total" class="pv-timeline-meta">
              {{ t('pipeline.swimlane.replay.total', { n: replay.total }) }}
            </span>
          </template>
        </div>
        <TurnSwimlane
          v-if="timelineMode === 'realtime'"
          :instance-id="instanceId || undefined"
        />
        <TurnSwimlane v-else :frames="replayFrames" />
      </a-tab-pane>
    </a-tabs>

    <DiagnosticsDrawer
      :open="diagOpen"
      :diagnostics="diagnostics"
      :mode="validateMode"
      :engine-version="engineVersion"
      @select="(id) => (selectedId = id)"
      @close="diagOpen = false"
    />

    <PublishChecklist
      :open="publishOpen"
      :diff="diff"
      :loading="publishing"
      @confirm="doPublish"
      @cancel="publishOpen = false"
    />

    <a-modal
      :open="r4Open"
      :title="t('pipeline.merge.title')"
      :footer="null"
      @cancel="r4Open = false"
    >
      <p>{{ t('pipeline.merge.desc') }}</p>
      <div class="pipeline-view__r4">
        <a-button type="primary" @click="r4Merge">{{ t('pipeline.merge.merge') }}</a-button>
        <a-button danger @click="r4Discard">{{ t('pipeline.merge.discard') }}</a-button>
      </div>
    </a-modal>
  </div>
</template>

<style scoped>
.pipeline-view {
  display: flex;
  flex-direction: column;
  height: 100%;
}
.pipeline-view__bar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--border-color, #eee);
}
.pipeline-view__title {
  margin: 0;
  font-size: 16px;
}
.pipeline-view__status {
  font-size: 12px;
  color: #888;
}
.pipeline-view__spacer {
  flex: 1;
}
.pipeline-view__tabs {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}
.pipeline-view__body {
  display: flex;
  flex: 1;
  min-height: 0;
}
.pipeline-view__canvas {
  flex: 1;
  min-height: 420px;
}
.pipeline-view__inspector {
  width: 340px;
  border-left: 1px solid var(--border-color, #eee);
  overflow: auto;
}
.pipeline-view__placeholder {
  padding: 24px;
  color: #999;
  text-align: center;
}
.pipeline-view__r4 {
  display: flex;
  gap: 10px;
  justify-content: flex-end;
  margin-top: 12px;
}

/* M5 Task I+J runtime pills */
.pv-runtime-pill {
  font-size: 11px;
  padding: 1px 8px;
  border-radius: 10px;
  border: 1px solid #d9d9d9;
  background: #fff;
  white-space: nowrap;
  cursor: default;
}
.pv-runtime-pill--up { border-color: #52c41a; color: #389e0d; background: #f6ffed; }
.pv-runtime-pill--down { border-color: #ff4d4f; color: #cf1322; background: #fff1f0; }
.pv-runtime-pill--phase { border-color: #8c8c8c; color: #262626; }
.pv-runtime-pill--phase-listening { background: #e6f4ff; border-color: #91caff; color: #0958d9; }
.pv-runtime-pill--phase-soft_ended { background: #fff7e6; border-color: #ffd591; color: #d46b08; }
.pv-runtime-pill--phase-answering { background: #f9f0ff; border-color: #d3adf7; color: #531dab; }
.pv-runtime-pill--phase-closed { background: #f6ffed; border-color: #b7eb8f; color: #389e0d; }
.pv-runtime-pill--phase-failed { background: #fff1f0; border-color: #ffa39e; color: #cf1322; }
.pv-runtime-pill--drift { font-style: italic; }
.pv-runtime-pill--healthy { border-color: #52c41a; color: #389e0d; }
.pv-runtime-pill--restarted { border-color: #faad14; color: #d46b08; background: #fffbe6; }
.pv-runtime-pill--offline { border-color: #d9d9d9; color: #8c8c8c; }

.pv-timeline-toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 0;
  margin-bottom: 6px;
  border-bottom: 1px solid #f0f0f0;
}
.pv-timeline-meta {
  font-size: 11px;
  color: #8c8c8c;
}
</style>
