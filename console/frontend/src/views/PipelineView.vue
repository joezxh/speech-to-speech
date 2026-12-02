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
import { pipelineManageApi, type TemplateSummary } from '@/features/pipeline/api/pipelineManage'
import { getCatalog } from '@/api/catalog'
import type { CatalogEntry } from '@/types/catalog'
import { machineConfigApi } from '@/api/machineConfig'
import { getMachinePipelineOverview, type MachinePipelineOverview } from '@/api/machines'

const route = useRoute()
const { t } = useI18n()

const profile = computed(() => (route.query.profile as string) || 'prod')
const instanceId = computed(() => (route.query.instance_id as string) || '')
// 管线管理上下文（设计 2026-12-01 §5.5/§5.6）：pipeline_id（非模板行或模板行）、
// machine_id（下发入口 + 机器上下文卡）、sel（节点自动定位）。全部由 URL 恢复。
const pipelineIdQ = computed(() => {
  const raw = route.query.pipeline_id as string | undefined
  const n = raw ? Number(raw) : NaN
  return Number.isFinite(n) ? n : null
})
const machineId = computed(() => (route.query.machine_id as string) || '')
const selQ = computed(() => (route.query.sel as string) || '')

const editingTemplate = ref<TemplateSummary | null>(null)
const sourceTemplateName = ref<string | null>(null)
const machineOverview = ref<MachinePipelineOverview | null>(null)
const dispatchOpen = ref(false)
const dispatching = ref(false)
const dispatchError = ref<string | null>(null)

/** 参数目录（effect 分组数据源）：逐机下发确认弹窗用（§5.6 链路①）。 */
const paramCatalog = ref<CatalogEntry[]>([])

/**
 * 参数目录 effect 分组（§5.6 链路①）：目录内 key 按 effect 分 hot/restart，
 * 目录外 key 明确列为"不可逐机下发、需走 profile 发布"，不静默丢弃。
 */
function splitByEffect(): { hot: string[]; restart: string[]; outside: string[] } {
  const hot: string[] = []
  const restart: string[] = []
  const outside: string[] = []
  const effectOf = (shortKey: string): string | null => {
    // 复审 P2：整 key 精确优先；短 key 命中多个目录项视为歧义 → 归 outside，不猜。
    const exact = paramCatalog.value.find((e) => e.key === shortKey)
    if (exact) return exact.effect
    const hits = paramCatalog.value.filter((e) => (e.key.split('.').pop() ?? '') === shortKey)
    return hits.length === 1 ? hits[0]!.effect : null
  }
  for (const [id, blk] of Object.entries(document.value.blocks ?? {})) {
    for (const k of Object.keys(blk.settings ?? {})) {
      const eff = effectOf(k)
      if (eff === null) outside.push(`${id}.${k}`)
      else if (eff === 'hot') hot.push(`${id}.${k}`)
      else restart.push(`${id}.${k}`)
    }
  }
  for (const [id, nd] of Object.entries(document.value.nodes ?? {})) {
    for (const k of Object.keys(nd.settings ?? {})) {
      const eff = effectOf(k)
      if (eff === null) outside.push(`${id}.${k}`)
      else if (eff === 'hot') hot.push(`${id}.${k}`)
      else restart.push(`${id}.${k}`)
    }
  }
  return { hot, restart, outside }
}
const dispatchSplit = computed(() => splitByEffect())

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
    // 管线管理上下文优先：pipeline_id 指向模板行 → 编辑即改模板（发布须先"用作草稿"）。
    if (pipelineIdQ.value !== null) {
      const row = await pipelineManageApi.getPipelineRow(pipelineIdQ.value)
      if (row.isTemplate) {
        const tpl = await pipelineManageApi.getTemplate(row.id)
        editingTemplate.value = tpl
        catalog.value = await pipelineApi.getCatalog()
        document.value = (tpl.document ?? {}) as PipelineDocument
        baseVersion.value = 0
        draftRevision.value = null
        selectedId.value = selQ.value || null
        loading.value = false
        return
      }
    }
    editingTemplate.value = null

    const [cat, draft, params] = await Promise.all([
      pipelineApi.getCatalog(),
      pipelineApi.getDraft(profile.value),
      getCatalog().catch(() => null)
    ])
    catalog.value = cat
    paramCatalog.value = params?.parameters ?? []
    document.value = draft.document
    baseVersion.value = draft.baseVersion
    draftRevision.value = draft.draftRevision
    selectedId.value = selQ.value || null
    // 来源模板徽标（§5.5）：草稿行 templateId → 模板名。
    sourceTemplateName.value = null
    if (draft.templateId) {
      try {
        const tpls = await pipelineManageApi.listTemplates()
        sourceTemplateName.value = tpls.find((x) => x.id === draft.templateId)?.name ?? `#${draft.templateId}`
      } catch {
        sourceTemplateName.value = `#${draft.templateId}`
      }
    }
    // 机器上下文（§5.4/§5.6）：machine_id → 机器 pipeline 概览（下发入口数据源）。
    machineOverview.value = null
    if (machineId.value) {
      try {
        machineOverview.value = await getMachinePipelineOverview(machineId.value)
      } catch {
        machineOverview.value = null
      }
    }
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

// ── 模板模式保存（Task 10）：更新模板行（revision CAS），不触碰 profile 草稿 ──
async function saveTemplate(): Promise<void> {
  const tpl = editingTemplate.value
  if (!tpl) return
  saving.value = true
  try {
    const res = await pipelineManageApi.updateTemplate(tpl.id, {
      name: tpl.name,
      description: tpl.description,
      document: document.value,
      revision: tpl.revision
    })
    editingTemplate.value = { ...tpl, revision: res.revision }
    dirty.value = false
    message.success(t('pipelineManage.saveAs.ok', { name: tpl.name }))
  } catch (e) {
    message.error(e instanceof Error ? e.message : String(e))
  } finally {
    saving.value = false
  }
}

// ── 逐机下发（§5.6 链路①）：目录内 key → cfg_machine_draft patch（字符串值）
//    → 既有 putDraft + deploy('push')（agent-sync 回执可追踪）；目录外 key 不下发。
async function dispatchToMachine(): Promise<void> {
  if (!machineId.value) return
  dispatching.value = true
  dispatchError.value = null
  try {
    const patch: Record<string, string> = {}
    const findEntry = (shortKey: string) =>
      paramCatalog.value.find((e) => (e.key.split('.').pop() ?? '') === shortKey || e.key === shortKey)
    for (const blk of Object.values(document.value.blocks ?? {})) {
      for (const [k, v] of Object.entries(blk.settings ?? {})) {
        const entry = findEntry(k)
        if (entry) patch[entry.key] = String(v)
      }
    }
    for (const nd of Object.values(document.value.nodes ?? {})) {
      for (const [k, v] of Object.entries(nd.settings ?? {})) {
        const entry = findEntry(k)
        if (entry) patch[entry.key] = String(v)
      }
    }
    if (Object.keys(patch).length > 0) {
      const cur = await machineConfigApi.draft(machineId.value)
      await machineConfigApi.putDraft(machineId.value, patch, cur.version)
      await machineConfigApi.deploy(machineId.value, 'push')
    }
    dispatchOpen.value = false
    message.success(t('pipelineManage.dispatch.ok', { id: machineId.value }))
    machineOverview.value = await getMachinePipelineOverview(machineId.value)
  } catch (e) {
    dispatchError.value = e instanceof Error ? e.message : String(e)
  } finally {
    dispatching.value = false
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
      <!-- 管线管理上下文（设计 2026-12-01 §5.5）：模板行模式=保存即改模板，发布隐藏；
           非模板行显示来源模板徽标；machine_id 启用"下发到机器"。 -->
      <a-tag v-if="editingTemplate" color="purple">{{ t('pipelineManage.ctx.tplRow') }}</a-tag>
      <a-tag v-else-if="sourceTemplateName" color="geekblue">
        {{ t('pipelineManage.ctx.template', { name: sourceTemplateName }) }}
      </a-tag>
      <template v-if="editingTemplate">
        <a-button type="primary" :loading="saving" @click="saveTemplate">{{ t('pipelineManage.form.save') }}</a-button>
      </template>
      <template v-else>
        <a-button type="primary" @click="openPublish">{{ t('pipeline.actions.publish') }}</a-button>
        <a-button danger @click="discardCanvasDraft">{{ t('pipeline.actions.discard') }}</a-button>
      </template>
      <a-button
        v-if="machineId"
        :disabled="!machineOverview"
        type="primary"
        ghost
        @click="dispatchOpen = true"
      >
        {{ t('pipelineManage.dispatch.btn') }}
      </a-button>
    </header>

    <!-- 机器上下文卡（§5.4）：生效 profile / 快照对比 / 最近上报与下发；未知/离线不伪装 -->
    <div v-if="machineOverview" class="pipeline-view__machcard">
      <a-tag>{{ t('pipelineManage.mach.card') }}</a-tag>
      <span class="mono">{{ machineOverview.machineId }}</span>
      <span class="muted">{{ t('pipelineManage.mach.profile') }}: <b>{{ machineOverview.profile }}</b></span>
      <a-tag :color="machineOverview.snapshotCompare === 'match' ? 'green' : machineOverview.snapshotCompare === 'drift' ? 'orange' : 'red'">
        {{ t(`pipelineManage.snapshot.${machineOverview.snapshotCompare}`) }}
      </a-tag>
      <span class="muted small">
        {{ t('pipelineManage.mach.lastReport') }}: {{ machineOverview.lastReportAt ?? '—' }}
        <template v-if="machineOverview.lastCommand">
          · {{ t('pipelineManage.mach.lastCommand') }}: {{ machineOverview.lastCommand.kind }} · {{ machineOverview.lastCommand.status }}
        </template>
      </span>
    </div>

    <!-- 逐机下发确认弹窗（§5.6 链路①）：目录内按 effect 分组，目录外明示走发布 -->
    <a-modal v-model:open="dispatchOpen" :title="t('pipelineManage.dispatch.title', { machine: machineId })" :confirm-loading="dispatching" @ok="dispatchToMachine">
      <p class="muted small">
        {{ t('pipelineManage.col.profile') }}: <b>{{ machineOverview?.profile ?? profile }}</b>
        <template v-if="machineOverview">
          · {{ t('pipelineManage.mach.snapshot') }}:
          <a-tag :color="machineOverview.snapshotCompare === 'match' ? 'green' : machineOverview.snapshotCompare === 'drift' ? 'orange' : 'red'">
            {{ t(`pipelineManage.snapshot.${machineOverview.snapshotCompare}`) }}
          </a-tag>
        </template>
      </p>
      <h4>{{ t('pipelineManage.dispatch.hot') }} ({{ dispatchSplit.hot.length }})</h4>
      <ul class="mono small pm-dispatch__list"><li v-for="k in dispatchSplit.hot" :key="k">{{ k }}</li></ul>
      <h4>{{ t('pipelineManage.dispatch.restart') }} ({{ dispatchSplit.restart.length }})</h4>
      <ul class="mono small pm-dispatch__list"><li v-for="k in dispatchSplit.restart" :key="k">{{ k }}</li></ul>
      <a-alert
        v-if="dispatchSplit.restart.length > 0"
        type="warning"
        :message="t('pipelineManage.dispatch.warning')"
        show-icon
        class="pm-dispatch__warn"
      />
      <h4>{{ t('pipelineManage.dispatch.outside') }} ({{ dispatchSplit.outside.length }})</h4>
      <ul class="mono small pm-dispatch__list"><li v-for="k in dispatchSplit.outside" :key="k">{{ k }}</li></ul>
      <a-alert v-if="dispatchError" type="error" :message="dispatchError" show-icon />
    </a-modal>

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
