<script setup lang="ts">
// Task 12（2026-11-17 原型对齐计划）：机器管理页按原型重写（§4.5）。
// 告警条 / 搜索+两按钮 / 12 列机器表（mtbl）/ 内联展开负载清单（svcrow，含模型/参数/显存）/
// 新增两步模态 + 三步测试面板 / 编辑模态。原型外的运行时/日志观测面板已移除。
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import PBadge from '@/components/proto/PBadge.vue'
import PDot from '@/components/proto/PDot.vue'
import type { PColumn } from '@/components/proto/PTable.vue'
import MachineFormModal from '@/components/proto/MachineFormModal.vue'
import ErrorBanner from '@/components/ErrorBanner.vue'
import { AppError } from '@/api/client'
import { listModels, type ModelCard } from '@/api/models'
import {
  getMachineRelation,
  issueMachineCommand,
  listMachineCommands,
  listMachineRelations
} from '@/api/machines'
import { machineConfigApi, type AgentSyncRun } from '@/api/machineConfig'
import MachineRelationDrawer from '@/components/machines/MachineRelationDrawer.vue'
import MachineRelationFilters from '@/components/machines/MachineRelationFilters.vue'
import MachineRelationRowDetail from '@/components/machines/MachineRelationRowDetail.vue'
import type {
  MachineCommandView,
  MachineRelationDetail,
  MachineRelationRow,
  MachineRow,
  CommandKind,
  RelationFilterState,
  RelationSort,
  RelationSortKey,
  WorkloadRow
} from '@/views/machines.viewmodel'
import {
  buildReloadPayload,
  EMPTY_RELATION_FILTERS,
  filterMachineRelations,
  PIPELINE_COMPARE_TONE,
  RELOAD_MODULES,
  SNAPSHOT_STATE_TONE,
  type ReloadModule
} from '@/views/machines.viewmodel'
import { useLogsStore } from '@/stores/logs'
import { useMachineStore } from '@/stores/machine'
import { useAuthStore } from '@/stores/auth'
import {
  commandActions,
  healthState,
  latestHealth,
  nodeMetricSummary,
  buildModelAliases,
  resolveModelLabel,
  workloadParamPort,
  serviceIdOf,
  formatLastSeen,
  vramSummary,
  vramWatermark,
  workloadParamEntries
} from './machines.viewmodel'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const store = useMachineStore()
const logsStore = useLogsStore()
const auth = useAuthStore()

// 拓扑下钻（?host=）映射为筛选器搜索词：host 命中机器 ID / 地址 / 管线 / 模型 / 服务。
const filters = ref<RelationFilterState>({ ...EMPTY_RELATION_FILTERS, q: String(route.query.host ?? '') })
watch(
  () => route.query.host,
  (host) => {
    if (host) filters.value = { ...filters.value, q: String(host) }
  }
)
const sort = ref<RelationSort>({ key: 'machineId', dir: 'asc' })
const error = ref('')
const notice = ref('')
const commands = ref<Record<string, MachineCommandView[]>>({})
const expanded = ref<string | null>(null)
// 关联摘要（5s 轮询）与详情（按需拉取）分离，避免大 JSON 反复传输。
const relationRows = ref<MachineRelationRow[]>([])
const relationLoaded = ref(false)
const details = ref<Record<string, MachineRelationDetail | null>>({})
const drawerOpen = ref(false)
const drawerId = ref('')
const drawerLoading = ref(false)
const formOpen = ref(false)
const formMode = ref<'create' | 'edit'>('create')
const formTarget = ref<MachineRow | null>(null)
const reloadModules = ref<ReloadModule[]>([...RELOAD_MODULES])
const modelCards = ref<ModelCard[]>([])
const modelAliases = computed(() => buildModelAliases(modelCards.value))

// 采集：触发机器端 Agent 拉取当前配置运行的 pipeline，并由后端幂等同步
// pipeline / 模型 / 参数 / 服务及关联关系（POST /machines/{id}/agent-sync）。
const collecting = ref<Record<string, boolean>>({})
const collectResult = ref<Record<string, AgentSyncRun | null>>({})
const canCollect = computed(() => auth.hasPermission('console:machine:operate'))

function collectNotice(run: AgentSyncRun): string {
  const s = run.summary ?? {}
  const counts = t('machines.admin.collect.counts', {
    pipelines: s.pipelines ?? 0,
    models: s.models ?? 0,
    services: s.services ?? 0,
    params: s.params ?? 0
  })
  if (run.status === 'failed') {
    return (
      t('machines.admin.collect.failed') +
      '：' +
      ((run.errors ?? []).join('; ') || t('machines.admin.collect.unknown'))
    )
  }
  const base =
    run.status === 'partial'
      ? t('machines.admin.collect.partial')
      : t('machines.admin.collect.success')
  const parts: string[] = [counts]
  const ms = s.modelSync
  if (ms && ((ms.added ?? []).length || (ms.changed ?? []).length)) {
    parts.push(
      t('machines.admin.collect.modelSync', {
        added: (ms.added ?? []).length,
        changed: (ms.changed ?? []).length
      })
    )
  }
  const m = run.missing ?? {}
  const missModels = (m.unregisteredModels ?? []).length
  const missServices = (m.unregisteredServices ?? []).length
  const missParams = (m.unmappedParams ?? []).length
  if (missModels || missServices || missParams) {
    parts.push(
      t('machines.admin.collect.missing', {
        models: missModels,
        services: missServices,
        params: missParams
      })
    )
  }
  return base + ' ' + parts.join(' · ')
}

function collectNoticeFor(machineId: string): string {
  const run = collectResult.value[machineId]
  return run ? collectNotice(run) : ''
}

function collectStatusClass(status: string): string {
  return status === 'ok' ? 'ok' : status === 'partial' ? 'accent' : 'bad'
}

async function collect(target: MachineRow | MachineRelationRow): Promise<void> {
  const machine = 'workloads' in target ? target : machineById.value.get(target.machineId)
  if (!machine || collecting.value[machine.machineId] || !canCollect.value) return
  error.value = ''
  notice.value = ''
  collecting.value[machine.machineId] = true
  try {
    const run = await machineConfigApi.agentSync(machine.machineId, 30)
    collectResult.value[machine.machineId] = run
    notice.value = collectNotice(run)
    // 采集后刷新列表与命令回执，使最新状态可见。
    await store.fetch()
    commands.value[machine.machineId] = await listMachineCommands(machine.machineId)
  } catch (caught) {
    collectResult.value[machine.machineId] = null
    error.value = caught instanceof AppError ? caught.message : t('machines.admin.collect.failed')
  } finally {
    collecting.value[machine.machineId] = false
  }
}

const DOT_STATE: Record<string, 'ok' | 'warn' | 'draining' | 'bad'> = {
  ok: 'ok',
  pending_register: 'warn',
  draining: 'draining',
  unreachable: 'bad'
}
const dotState = (state: string): 'ok' | 'warn' | 'draining' | 'bad' => DOT_STATE[state] ?? 'warn'

const rows = computed(() => filterMachineRelations(relationRows.value, filters.value, sort.value))
const machineById = computed(() => new Map(store.machines.map((m) => [m.machineId, m])))
const detailFor = (machineId: string): MachineRelationDetail | null => details.value[machineId] ?? null

// 筛选选项从关联摘要推导：没有数据的维度不出现在下拉，绝不伪造"正常"值。
const filterOptions = computed(() => {
  const uniq = (values: string[]): string[] => [...new Set(values.filter(Boolean))].sort()
  const list = relationRows.value
  return {
    clusters: uniq(list.flatMap((r) => [r.clusterId, r.cluster.name])),
    roles: uniq(list.map((r) => r.role)),
    states: uniq(list.map((r) => r.state)),
    profiles: uniq(list.map((r) => r.profile)),
    pipelines: uniq(list.map((r) => r.pipeline.name)),
    models: uniq(list.flatMap((r) => r.models.ids)),
    services: uniq(list.flatMap((r) => r.services.ids))
  }
})

const kpi = computed(() => ({
  total: relationRows.value.length,
  online: relationRows.value.filter((r) => r.snapshot.state === 'online').length,
  drift: relationRows.value.filter(
    (r) => r.params.driftCount > 0 || r.pipelineCompare === 'drift'
  ).length,
  offline: relationRows.value.filter((r) => r.snapshot.state === 'offline').length
}))

const SORTABLE: RelationSortKey[] = [
  'machineId', 'cluster', 'state', 'profile', 'pipeline',
  'snapshot', 'models', 'services', 'drift', 'lastSeenAt'
]

function sortByKey(key: string): void {
  if (!(SORTABLE as string[]).includes(key)) return
  const typed = key as RelationSortKey
  sort.value = sort.value.key === typed
    ? { key: typed, dir: sort.value.dir === 'asc' ? 'desc' : 'asc' }
    : { key: typed, dir: 'asc' }
}

// 详情按需拉取：展开行与抽屉共用缓存；刷新时强制重取（不伪造缺失数据）。
async function loadDetail(machineId: string, force = false): Promise<void> {
  if (!force && details.value[machineId]) return
  drawerLoading.value = true
  try {
    details.value[machineId] = await getMachineRelation(machineId)
  } catch (caught) {
    details.value[machineId] = null
    error.value = caught instanceof AppError ? caught.message : t('machines.relation.detailFailed')
  } finally {
    drawerLoading.value = false
  }
}

function openDrawer(row: MachineRelationRow): void {
  drawerId.value = row.machineId
  drawerOpen.value = true
  void loadDetail(row.machineId)
}

function goPipelineEditor(row: MachineRelationRow): void {
  const detail = detailFor(row.machineId)
  void router.push({
    name: 'pipeline',
    query: {
      machine_id: row.machineId,
      pipeline_id: String(row.pipeline.pipelineId ?? ''),
      instance_id: detail?.instances[0]?.instanceId ?? row.instances.ids[0] ?? '',
      service_id: detail?.services[0]?.serviceId ?? row.services.ids[0] ?? '',
      profile: row.profile,
      sel: 'vad'
    }
  })
}

function goPipelineEditorDetail(detail: MachineRelationDetail): void {
  const row = relationRows.value.find((r) => r.machineId === detail.machine.machineId)
  if (row) goPipelineEditor(row)
}

// 详情里的机器可能尚未出现在基础列表（store 未刷新），用详情字段兜底构造操作目标。
function machineFor(detail: MachineRelationDetail): MachineRow {
  const base = machineById.value.get(detail.machine.machineId)
  if (base) return base
  return {
    machineId: detail.machine.machineId,
    addr: detail.machine.addr,
    role: detail.machine.role,
    gpu: detail.machine.gpu,
    gpuTotalGb: detail.machine.gpuTotalGb,
    platform: detail.machine.platform,
    driver: detail.machine.driver,
    version: detail.machine.version,
    state: detail.machine.state,
    registryMode: detail.machine.registryMode,
    agentVersion: detail.machine.agentVersion,
    protocolVersion: null,
    lastSeen: detail.machine.lastSeenAt,
    clusterId: '',
    profile: detail.machine.profile || null,
    workloads: []
  }
}

const baseOf = (row: MachineRelationRow): MachineRow | undefined => machineById.value.get(row.machineId)
const vramOf = (row: MachineRelationRow) => {
  const base = baseOf(row)
  return base ? vramWatermark(base) : null
}
const workloadVramOf = (row: MachineRelationRow) => {
  const base = baseOf(row)
  return base ? vramSummary(base.workloads, base.gpuTotalGb) : { usedGb: 0, totalGb: 0, pct: 0 }
}

function goDeployRow(row: MachineRelationRow): void {
  const base = baseOf(row)
  if (base) goDeploy(base)
  else void router.push({ name: 'deploy', query: { machine: row.machineId } })
}

function verifyRow(row: MachineRelationRow): void {
  const base = baseOf(row)
  if (!base) return
  const serviceId = detailFor(row.machineId)?.services[0]?.serviceId ?? row.services.ids[0] ?? ''
  void issue(base, 'health_check', serviceId)
}

function refreshDetail(target: MachineRelationRow | MachineRelationDetail): void {
  const id = 'machine' in target ? target.machine.machineId : target.machineId
  void loadDetail(id, true)
}

function onParamsChanged(detail: MachineRelationDetail): void {
  error.value = ''
  notice.value = t('machines.relation.draft.changed')
  void loadDetail(detail.machine.machineId, true).then(() => poll())
}

async function onAllParams(detail: MachineRelationDetail): Promise<void> {
  const id = detail.machine.machineId
  drawerLoading.value = true
  try {
    details.value[id] = await getMachineRelation(id, true)
  } catch (caught) {
    error.value = caught instanceof AppError ? caught.message : t('machines.relation.detailFailed')
  } finally {
    drawerLoading.value = false
  }
}

async function drawerAction(
  kind: 'collect' | 'deploy' | 'sessions-update' | 'reboot' | 'verify',
  detail: MachineRelationDetail
): Promise<void> {
  const base = machineFor(detail)
  if (kind === 'collect') {
    await collect(base)
  } else if (kind === 'deploy') {
    goDeploy(base)
  } else if (kind === 'verify') {
    await issue(base, 'health_check', detail.services[0]?.serviceId ?? '')
  } else {
    await issue(base, kind === 'reboot' ? 'reboot' : 'sessions_update')
  }
}

// 告警条：心跳超时（>60s 无 last_seen 更新）与未绑定实例提示由后端字段推导。
const staleMachines = computed(() =>
  store.machines.filter((m) => {
    if (!m.lastSeen) return true
    return Date.now() - new Date(m.lastSeen).getTime() > 60_000
  })
)

const columns: PColumn[] = [
  { key: 'machineId', label: t('machines.admin.columns.machine'), width: 200, sticky: 'start', cls: 'mono' },
  { key: 'role', label: t('machines.admin.columns.role'), width: 80 },
  { key: 'state', label: t('machines.admin.columns.state'), width: 110 },
  { key: 'profile', label: t('machines.relation.columns.profile'), width: 100 },
  { key: 'cluster', label: t('machines.relation.columns.cluster'), width: 110 },
  { key: 'pipeline', label: t('machines.relation.columns.pipeline'), width: 170 },
  { key: 'snapshot', label: t('machines.relation.columns.snapshot'), width: 100 },
  { key: 'compare', label: t('machines.relation.columns.compare'), width: 100 },
  { key: 'models', label: t('machines.relation.columns.models'), width: 70 },
  { key: 'services', label: t('machines.relation.columns.services'), width: 70 },
  { key: 'drift', label: t('machines.relation.columns.drift'), width: 80 },
  { key: 'vram', label: t('machines.admin.columns.vram'), width: 170 },
  { key: 'agentVersion', label: t('machines.admin.columns.agentVersion'), width: 100, cls: 'mono' },
  { key: 'lastSeenAt', label: t('machines.admin.columns.lastSeen'), width: 150 },
  { key: 'actions', label: t('machines.admin.columns.actions'), width: 300, sticky: 'end' }
]

function toggleExpand(id: string): void {
  expanded.value = expanded.value === id ? null : id
  if (expanded.value === id) void loadDetail(id)
}

function openCreate(): void {
  formMode.value = 'create'
  formTarget.value = null
  formOpen.value = true
}

function openEdit(target: MachineRow | MachineRelationRow): void {
  const machine = 'workloads' in target ? target : machineById.value.get(target.machineId)
  if (!machine) return
  formMode.value = 'edit'
  formTarget.value = machine
  formOpen.value = true
}

async function remove(target: MachineRow | MachineRelationRow): Promise<void> {
  if (!window.confirm(t('machines.admin.confirmDelete', { id: target.machineId }))) return
  try {
    await store.remove(target.machineId)
  } catch (caught) {
    error.value = caught instanceof AppError ? caught.message : t('machines.admin.deleteFailed')
  }
}

const activeKinds = (machineId: string): string[] =>
  (commands.value[machineId] ?? [])
    .filter((command) => command.status === 'pending' || command.status === 'dispatched')
    .map((command) => command.kind)
const actionsFor = (machine: MachineRow) => commandActions(machine.state, activeKinds(machine.machineId), true)

async function issue(machine: MachineRow, kind: CommandKind, serviceId = ''): Promise<void> {
  error.value = ''
  notice.value = ''
  try {
    const payload = kind === 'model_reload' ? buildReloadPayload(reloadModules.value) : undefined
    await issueMachineCommand(machine.machineId, kind, serviceId, payload)
    notice.value = t('machines.action.issued', { kind: t(`machines.action.${kind}`), id: machine.machineId })
    commands.value[machine.machineId] = await listMachineCommands(machine.machineId)
  } catch (caught) {
    error.value = caught instanceof AppError ? caught.message : t('machines.action.failed')
  }
}

const checkState = (machine: MachineRow, workload: WorkloadRow) =>
  healthState(latestHealth(commands.value[machine.machineId] ?? [], serviceIdOf(workload)))
const checkService = (machine: MachineRow, workload: WorkloadRow) =>
  issue(machine, 'health_check', serviceIdOf(workload))

function goDeploy(machine: MachineRow): void {
  void router.push({ name: 'deploy', query: { machine: machine.machineId } })
}

const deploymentCounts = (machine: MachineRow) => ({
  runtime: Object.keys(machine.deployment?.runtime ?? {}).length,
  declared: Object.keys(machine.deployment?.declared ?? {}).length
})

function goLogs(machine: MachineRow): void {
  logsStore.filters.process = ['pipeline']
  logsStore.filters.q = machine.machineId
  void logsStore.reload()
  void logsStore.analyze()
  goDeploy(machine)
}

async function poll(): Promise<void> {
  // 列表 5s 只刷摘要；快照三段全文在展开/抽屉打开时按需拉，避免轮询放大流量。
  const [rel] = await Promise.allSettled([listMachineRelations(), store.fetch()])
  if (rel.status === 'fulfilled') {
    relationRows.value = rel.value
    relationLoaded.value = true
  } else {
    relationLoaded.value = false
  }
  await Promise.allSettled(
    store.machines.map(async (machine) => {
      commands.value[machine.machineId] = await listMachineCommands(machine.machineId)
    })
  )
}

async function loadModelCards(): Promise<void> {
  try {
    modelCards.value = (await listModels()).items
  } catch {
    modelCards.value = []
  }
}

void poll()
void loadModelCards()
const pollTimer = setInterval(poll, 5000)
onBeforeUnmount(() => clearInterval(pollTimer))
</script>

<template>
  <div class="machines-page">
    <!-- 告警条 -->
    <div v-if="staleMachines.length" class="note">
      {{ t('machines.admin.alertStale', { ids: staleMachines.map((m) => m.machineId).join(', ') }) }}
    </div>

    <!-- 关联 KPI + 多维筛选（摘要数据，5s 轮询） -->
    <div class="rel-kpis">
      <div class="rel-kpi">
        <div class="rel-kpi-label">{{ t('machines.relation.kpi.total') }}</div>
        <div class="rel-kpi-value">{{ kpi.total }}</div>
        <div class="rel-kpi-sub">{{ t('machines.relation.kpi.totalSub') }}</div>
      </div>
      <div class="rel-kpi">
        <div class="rel-kpi-label">{{ t('machines.relation.kpi.online') }}</div>
        <div class="rel-kpi-value">{{ kpi.online }}</div>
        <div class="rel-kpi-sub">{{ t('machines.relation.kpi.onlineSub') }}</div>
      </div>
      <div class="rel-kpi warn">
        <div class="rel-kpi-label">{{ t('machines.relation.kpi.drift') }}</div>
        <div class="rel-kpi-value">{{ kpi.drift }}</div>
        <div class="rel-kpi-sub">{{ t('machines.relation.kpi.driftSub') }}</div>
      </div>
      <div class="rel-kpi bad">
        <div class="rel-kpi-label">{{ t('machines.relation.kpi.offline') }}</div>
        <div class="rel-kpi-value">{{ kpi.offline }}</div>
        <div class="rel-kpi-sub">{{ t('machines.relation.kpi.offlineSub') }}</div>
      </div>
    </div>
    <MachineRelationFilters v-model="filters" :options="filterOptions" />
    <div class="rowline">
      <span class="muted">{{ relationLoaded ? t('machines.poll.every5s') : t('machines.relation.loadFailed') }}</span>
      <span class="spacer"></span>
      <button type="button" class="btn primary" @click="openCreate">{{ t('machines.admin.newMachine') }}</button>
    </div>

    <ErrorBanner v-if="store.error" :error="new AppError('unknown', store.error)" />
    <ErrorBanner v-if="error" :error="new AppError('unknown', error)" />
    <div v-if="notice" class="note">{{ notice }}</div>

    <!-- 12 列机器表（mtbl）；单击展开负载，双击下钻部署页 -->
    <div class="tscroll">
      <table class="tbl mtbl">
        <thead>
          <tr>
            <th
              v-for="col in columns"
              :key="col.key"
              :class="[col.cls, (SORTABLE as string[]).includes(col.key) ? 'sortable' : '']"
              :style="col.width ? { width: col.width + 'px' } : {}"
              @click="sortByKey(col.key)"
            >
              {{ col.label }}<span v-if="sort.key === col.key" class="sort-mark">{{ sort.dir === 'asc' ? ' ▲' : ' ▼' }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <template v-for="row in rows" :key="row.machineId">
            <tr
              class="clickable"
              :data-machine="row.machineId"
              @click="toggleExpand(row.machineId)"
              @dblclick="goDeployRow(row)"
            >
              <td class="mono">
                <PDot :state="dotState(row.state)" />
                {{ row.machineId }}
                <small class="addr">{{ row.addr }}</small>
              </td>
              <td>{{ row.role }}</td>
              <td><PBadge kind="equal" :text="t(`machines.status.${row.state}`)" /></td>
              <td>{{ row.profile }}</td>
              <td>{{ row.cluster.name || row.clusterId || '—' }}</td>
              <td class="mono" @click.stop @dblclick.stop>
                <a
                  v-if="row.pipeline.pipelineId"
                  href="#"
                  class="pipe-link"
                  @click.prevent="goPipelineEditor(row)"
                >
                  {{ row.pipeline.name || row.pipeline.templateName || row.profile }}
                </a>
                <span v-else>—</span>
              </td>
              <td>
                <PBadge
                  :kind="SNAPSHOT_STATE_TONE[row.snapshot.state]"
                  :text="t(`machines.relation.snapshotState.${row.snapshot.state}`)"
                />
              </td>
              <td>
                <PBadge
                  :kind="PIPELINE_COMPARE_TONE[row.pipelineCompare]"
                  :text="t(`machines.relation.compare.${row.pipelineCompare}`)"
                />
              </td>
              <td>{{ row.models.count }}</td>
              <td>{{ row.services.count }}</td>
              <td>{{ row.params.driftCount }}</td>
              <td>
                <template v-if="vramOf(row)">
                  <div class="bar"><i :style="{ width: Math.min(100, vramOf(row)!.pct) + '%' }"></i></div>
                  <small class="mono">
                    {{ vramOf(row)!.usedGb }} / {{ vramOf(row)!.totalGb }} GB ({{ vramOf(row)!.pct }}%)
                  </small>
                </template>
                <template v-else-if="workloadVramOf(row).totalGb > 0">
                  <div class="bar"><i :style="{ width: Math.min(100, workloadVramOf(row).pct) + '%' }"></i></div>
                  <small>{{ workloadVramOf(row).usedGb }} / {{ workloadVramOf(row).totalGb }} GB</small>
                </template>
                <template v-else>—</template>
              </td>
              <td>{{ row.agentVersion || '—' }}</td>
              <td>{{ formatLastSeen(row.lastSeenAt) }}</td>
              <td class="actions-cell" @click.stop @dblclick.stop>
                <button type="button" class="btn sm primary" @click="openDrawer(row)">
                  {{ t('machines.relation.action.openRelation') }}
                </button>
                <button
                  type="button"
                  class="btn sm"
                  :disabled="!canCollect || !!collecting[row.machineId]"
                  @click="collect(row)"
                >
                  {{ collecting[row.machineId] ? t('machines.admin.collect.busy') : t('machines.admin.collect.button') }}
                </button>
                <button type="button" class="btn sm" @click="openEdit(row)">{{ t('machines.form.edit') }}</button>
                <button type="button" class="btn sm ghost" @click="remove(row)">{{ t('machines.form.delete') }}</button>
              </td>
            </tr>
            <!-- 行展开：关联摘要组件 + 原有负载/运维明细（数据来自基础机器行） -->
            <tr v-if="expanded === row.machineId" class="svcrow">
              <td :colspan="columns.length">
                <MachineRelationRowDetail
                  :row="row"
                  :machine="baseOf(row) ?? null"
                  :detail="detailFor(row.machineId)"
                  @open-drawer="openDrawer"
                  @open-editor="goPipelineEditor"
                  @collect="collect"
                  @deploy="goDeployRow"
                  @verify="verifyRow"
                  @refresh="refreshDetail"
                />
                <template v-for="base in [baseOf(row)]" :key="base?.machineId ?? row.machineId">
                  <template v-if="base">
                    <div class="svc-sum">
                      <span>{{ t('machines.admin.workloadSum', { n: base.workloads.length, used: vramSummary(base.workloads, base.gpuTotalGb).usedGb, total: base.gpuTotalGb ?? 0 }) }}</span>
                    </div>
                    <div class="svc-sum">
                      <strong>{{ t('machines.admin.opsTitle') }}</strong>
                      <button
                        v-for="action in actionsFor(base)"
                        :key="action.kind"
                        type="button"
                        class="btn sm"
                        :data-action="action.kind"
                        :disabled="action.disabled"
                        @click.stop="issue(base, action.kind)"
                      >
                        {{ t(action.labelKey) }}
                      </button>
                      <label v-for="module in RELOAD_MODULES" :key="module">
                        <input v-model="reloadModules" type="checkbox" :value="module" /> {{ t(`machines.action.reloadModule.${module}`) }}
                      </label>
                    </div>
                    <div v-if="collectResult[row.machineId]" class="svc-sum">
                      <strong>{{ t('machines.admin.collect.lastTitle') }}</strong>
                      <span class="tag" :class="collectStatusClass(collectResult[row.machineId]?.status ?? '')">
                        {{ t(`machines.admin.collect.status.${collectResult[row.machineId]?.status ?? 'failed'}`) }}
                      </span>
                      <span>{{ collectNoticeFor(row.machineId) }}</span>
                    </div>
                    <div class="svc-sum">
                      <strong>{{ t('machines.admin.nodeTitle') }}</strong>
                      <span v-for="metric in nodeMetricSummary(base)" :key="metric.key">
                        {{ t(`machines.admin.nodeMetric.${metric.key}`) }}: {{ metric.value }}
                      </span>
                    </div>
                    <div class="svc-sum">
                      <strong>{{ t('machines.admin.deploySummary') }}</strong>
                      <span>{{ t('machines.admin.deployCounts', deploymentCounts(base)) }}</span>
                      <button type="button" class="btn sm" @click.stop="goDeploy(base)">{{ t('machines.admin.deployAction') }}</button>
                      <button type="button" class="btn sm" @click.stop="goLogs(base)">{{ t('machines.admin.logsAction') }}</button>
                    </div>
                    <table class="tbl">
                      <thead>
                        <tr>
                          <th>{{ t('machines.admin.workloadCols.kind') }}</th>
                          <th>{{ t('machines.admin.workloadCols.engine') }}</th>
                          <th>{{ t('machines.admin.workloadCols.model') }}</th>
                          <th>{{ t('machines.admin.workloadCols.port') }}</th>
                          <th>{{ t('machines.admin.workloadCols.listen') }}</th>
                          <th>{{ t('machines.admin.workloadCols.healthPath') }}</th>
                          <th>{{ t('machines.admin.workloadCols.vramGb') }}</th>
                          <th>{{ t('machines.admin.workloadCols.params') }}</th>
                          <th>{{ t('machines.admin.workloadCols.check') }}</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr v-for="wl in base.workloads" :key="`${wl.kind}-${wl.port}`">
                          <td><span class="tag" :class="`wl-${wl.kind}`">{{ wl.kind }}</span></td>
                          <td class="mono">{{ wl.engine || '—' }}</td>
                          <td class="mono">{{ resolveModelLabel(wl.model, modelAliases) || '—' }}</td>
                          <td class="mono">{{ wl.port ?? '—' }}</td>
                          <td class="mono">{{ wl.listen || '—' }}</td>
                          <td class="mono">{{ wl.healthPath || '—' }}</td>
                          <td>{{ wl.vramGb != null ? `${wl.vramGb} GB` : '—' }}</td>
                          <td>
                            <a-tooltip>
                              <template #title>
                                <div class="param-tip">
                                  <strong>{{ t('machines.admin.paramsCount', { n: workloadParamEntries(wl.params).length }) }}</strong>
                                  <pre class="param-list">{{ workloadParamEntries(wl.params).map((p) => `${p.key} = ${p.value}`).join('\n') || '—' }}</pre>
                                </div>
                              </template>
                              <span class="param-port" tabindex="0" @click.stop>port = {{ workloadParamPort(wl.params, wl.port) }}</span>
                            </a-tooltip>
                          </td>
                          <td>
                            <div class="check-cell">
                              <span class="mono" :data-check="serviceIdOf(wl)">
                                {{ t(`machines.checkResult.${checkState(base, wl)}`) }}
                              </span>
                              <button
                                type="button"
                                class="btn sm"
                                :data-svc-check="serviceIdOf(wl)"
                                @click.stop="checkService(base, wl)"
                              >
                                {{ t('machines.action.health_check') }}
                              </button>
                            </div>
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </template>
                </template>
              </td>
            </tr>
          </template>
          <tr v-if="!rows.length">
            <td :colspan="columns.length" class="empty-cell">
              {{ t('machines.admin.empty') }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <!-- 新增/编辑两步模态 -->
    <MachineFormModal :open="formOpen" :mode="formMode" :machine="formTarget" @close="formOpen = false" />

    <!-- 机器关联详情抽屉：七分区按需加载，操作复用既有命令与下发链路 -->
    <MachineRelationDrawer
      :open="drawerOpen"
      :machine-id="drawerId"
      :detail="detailFor(drawerId)"
      :loading="drawerLoading"
      @close="drawerOpen = false"
      @collect="drawerAction('collect', $event)"
      @deploy="drawerAction('deploy', $event)"
      @sessions-update="drawerAction('sessions-update', $event)"
      @reboot="drawerAction('reboot', $event)"
      @verify="drawerAction('verify', $event)"
      @open-pipeline="goPipelineEditorDetail"
      @all-params="onAllParams"
      @params-changed="onParamsChanged"
      @notice="(text: string) => (error = text)"
      @refresh="refreshDetail"
    />
  </div>
</template>

<style scoped lang="less">
.machines-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.empty-cell { text-align: center; opacity: 0.65; }
/* 列表行所有单元格不换行（展开行 svcrow 除外，内嵌负载表仍按自身规则换行）。 */
.mtbl tbody tr:not(.svcrow) > td,
.mtbl thead th { white-space: nowrap; }
.mtbl td.actions-cell .btn { white-space: nowrap; margin-right: 6px; }
.pipe-link { color: inherit; }
/* 内嵌负载表检查列：结果与按钮单行排列，不覆盖、不换行。 */
.check-cell {
  display: flex;
  align-items: center;
  gap: 8px;
  white-space: nowrap;
}
.param-port { cursor: help; white-space: nowrap; }
.param-tip strong { display: block; margin-bottom: 4px; }
.param-tip .param-list {
  max-height: 260px;
  max-width: 420px;
  margin: 0;
  color: inherit;
}
.param-list {
  max-height: 220px;
  max-width: 520px;
  overflow: auto;
  margin: 6px 0 0;
  font-size: 11px;
  line-height: 1.5;
  white-space: pre-wrap;
  word-break: break-all;
}
/* 机器关联视图：KPI / 可排序表头 / 机器号下的地址副行 */
/* 与 PipelineTemplateWorkspace 的 .pt__kpis 对齐：4 列 grid、14px/16px 内距、24px 数值。 */
.rel-kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; }
@media (max-width: 1100px) { .rel-kpis { grid-template-columns: repeat(2, 1fr); } }
.rel-kpi {
  background: var(--s2s-color-surface);
  border: 1px solid var(--s2s-color-border);
  border-radius: var(--s2s-radius-md);
  padding: 14px 16px;
  line-height: 1.6154;
}
.rel-kpi-label { font-size: 12px; color: var(--s2s-color-muted); }
.rel-kpi-value { font-size: 24px; font-weight: 680; margin-top: 6px; font-variant-numeric: tabular-nums; }
.rel-kpi-sub { font-size: 11px; color: var(--s2s-color-faint); margin-top: 4px; }
.rel-kpi.warn .rel-kpi-value { color: var(--s2s-color-warning); }
.rel-kpi.bad .rel-kpi-value { color: var(--s2s-color-danger); }
.addr { display: block; font-size: 10px; color: var(--s2s-color-muted); }
.sortable { cursor: pointer; user-select: none; }
.sort-mark { color: var(--s2s-color-accent); font-size: 9px; }
.muted { color: var(--s2s-color-muted); font-size: 11px; }
</style>