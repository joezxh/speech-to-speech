<script setup lang="ts">
// 服务注册页（原型 console-refactor-demo.html#/services renderServices()）：
// 4 KPI + 类型筛选 + 10 列表格 + Agent 验证/采集 + 服务信息编辑弹窗 + 删除确认弹窗。
import { computed, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import ConfirmDialog from '@/components/ConfirmDialog.vue'
import ServiceFormModal from '@/components/proto/ServiceFormModal.vue'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { useMachineStore } from '@/stores/machine'
import { useServicesStore } from '@/stores/services'
import type { ServiceRow } from '@/api/services'
import {
  KIND_GROUPS,
  agentStateOf,
  answeredDeleteConfirm,
  askingDeleteConfirm,
  checkKey,
  closedDeleteConfirm,
  countByKind,
  deleteAllowed,
  deleteConfirmParams,
  filterByKind,
  pageRange,
  pageSlice,
  SERVICE_KIND_VALUES,
  serviceStatusTag,
  servicesKpi,
  sourceTagClass,
  type DeleteConfirmState
} from './services.viewmodel'

const { t } = useI18n()
const toast = useToast()
const auth = useAuthStore()
const machinesStore = useMachineStore()
const store = useServicesStore()

/** 表格列数固定为 10；空态 colspan 必须与此一致。 */
const COLUMN_COUNT = 10

const kinds = Object.keys(KIND_GROUPS)
const knownKinds = new Set([...kinds.slice(1), ...SERVICE_KIND_VALUES])
const knownSources = new Set(['manual', 'agent', 'seed'])
const selectedKind = ref('all')
const page = ref(1)
const pageSize = ref(10)
const editorOpen = ref(false)
const editorMode = ref<'create' | 'edit'>('create')
const deleteState = ref<DeleteConfirmState>(closedDeleteConfirm())

const canWrite = computed(() => auth.hasPermission('console:service:write'))
const filtered = computed(() => filterByKind(store.rows, selectedKind.value))
const paged = computed(() => pageSlice(filtered.value, page.value, pageSize.value))
const range = computed(() => pageRange(page.value, pageSize.value, filtered.value.length))
const kpi = computed(() => servicesKpi(store.rows, store.deployments, store.checks, machinesStore.machines))
const editorService = computed(() => store.current)
const deleteTarget = computed(
  () => store.rows.find((row) => row.serviceId === deleteState.value.serviceId) ?? null
)
const deleteContent = computed(() => {
  const target = deleteTarget.value
  if (!target) return ''
  const params = deleteConfirmParams(target)
  return t('services.deleteConfirm.content', params)
})

watch(selectedKind, () => { page.value = 1 })
watch(() => range.value.totalPages, (value) => {
  if (page.value > value) page.value = value
})

const kpiCards = computed(() => [
  { label: t('services.kpi.services'), value: String(kpi.value.services), sub: `${t('services.kpi.nodes')}: ${kpi.value.nodes}` },
  { label: t('services.kpi.linked'), value: String(kpi.value.linked), sub: `${t('services.kpi.deployed')}: ${kpi.value.deployed}` },
  { label: t('services.kpi.online'), value: String(kpi.value.online), sub: `${kpi.value.online} ${t('services.agent.online')}` },
  { label: t('services.kpi.verified'), value: String(kpi.value.verified), sub: `${kpi.value.verified} ${t('services.kpi.unverified')}` }
])

onMounted(() => {
  store.load()
  machinesStore.fetch()
})

function countOf(kind: string): number {
  return countByKind(store.rows, kind)
}

function kindLabel(kind: string): string {
  return knownKinds.has(kind) ? t(`services.kind.${kind}`) : kind
}

function sourceLabel(source: string | null | undefined): string {
  const value = (source || '').trim()
  if (!value) return '—'
  return knownSources.has(value) ? t(`services.source.${value}`) : value
}

function machineOf(service: ServiceRow) {
  return machinesStore.machines.find((m) => m.machineId === service.machineId)
}

function agentState(service: ServiceRow): string {
  const dep = store.deployments.find((d) => d.serviceId === service.serviceId)
  return agentStateOf(machineOf(service), dep?.agentState)
}

function agentTagClass(state: string): string {
  if (state === 'online') return 'ok'
  if (state === 'degraded' || state === 'draining') return 'warn'
  return 'bad'
}

function deploymentOf(service: ServiceRow) {
  return store.deployments.find((d) => d.serviceId === service.serviceId)
}

function modelNameOf(service: ServiceRow): string {
  return deploymentOf(service)?.modelName || service.modelName || ''
}

function regText(service: ServiceRow): string {
  const reg = service.regInfo || {}
  const values = Object.values(reg).filter((v) => v !== null && v !== undefined && v !== '')
  return values.length ? values.map((v) => (typeof v === 'object' ? JSON.stringify(v) : String(v))).join(' · ') : '—'
}

function checkOf(service: ServiceRow) {
  return store.checks[checkKey(service.serviceId, service.machineId)]
}

function openCreate(): void {
  editorMode.value = 'create'
  editorOpen.value = true
}

function openEdit(service: ServiceRow): void {
  store.selected = service.serviceId
  editorMode.value = 'edit'
  editorOpen.value = true
}

/** 新签名：直接传整行（含 endpoint），store 内部构造 health_check payload。 */
async function verifyOne(service: ServiceRow): Promise<void> {
  const ok = await store.verifyOne(service)
  toast.push(
    t(ok ? 'services.toast.ok' : 'services.toast.fail', { machine: service.machineId || '—', id: service.serviceId }),
    ok ? 'ok' : 'bad'
  )
}

async function verifyAll(): Promise<void> {
  const { ok, total } = await store.verifyAll()
  toast.push(t('services.toast.allResult', { ok, total }), ok === total && total > 0 ? 'ok' : 'bad')
}

async function collect(): Promise<void> {
  const { count, ok, total } = await store.collect()
  toast.push(
    t('services.toast.collectedResult', { count, ok, total }),
    ok === total && total > 0 ? 'ok' : 'bad'
  )
}

function onSaved(): void {
  toast.push(t(editorMode.value === 'create' ? 'services.toast.created' : 'services.toast.saved'), 'ok')
}

/** 第一步：仅打开确认弹窗（纯状态），不删除。 */
function askDelete(service: ServiceRow): void {
  if (!deleteAllowed(canWrite.value, service)) return
  deleteState.value = askingDeleteConfirm(service.serviceId)
}

/** 第二步：弹窗 answer；确认后调用 store.remove 并 toast，取消则只复位状态。 */
async function onDeleteAnswer(confirmed: boolean): Promise<void> {
  const serviceId = deleteState.value.serviceId
  deleteState.value = answeredDeleteConfirm()
  if (!confirmed || !serviceId) return
  const ok = await store.remove(serviceId)
  if (ok) toast.push(t('services.toast.deleted', { id: serviceId }), 'ok')
  else toast.push(t('services.toast.deleteFailed'), 'bad')
}
</script>

<template>
  <section class="page">
    <header class="page-head">
      <h1>{{ t('nav.services') }}</h1>
      <p>{{ t('services.desc') }}</p>
    </header>

    <div class="grid g4">
      <div v-for="card in kpiCards" :key="card.label" class="kpi">
        <div class="label">{{ card.label }}</div>
        <div class="value">{{ card.value }}</div>
        <div class="sub">{{ card.sub }}</div>
      </div>
    </div>

    <div class="card" style="margin-top: 16px">
      <h3>
        {{ t('nav.services') }}
        <span class="hint">{{ t('services.hint') }}</span>
        <span class="spacer"></span>
        <button v-if="canWrite" type="button" class="btn sm" data-act="add-service" @click="openCreate">
          {{ t('services.add') }}
        </button>
        <button v-if="canWrite" type="button" class="btn sm" data-act="verify-all" @click="verifyAll">
          {{ t('services.verifyAll') }}
        </button>
        <button v-if="canWrite" type="button" class="btn primary sm" data-act="collect" @click="collect">
          {{ t('services.collect') }}
        </button>
      </h3>

      <div class="chips">
        <button
          v-for="kind in kinds" :key="kind" type="button" class="chip"
          :class="{ active: selectedKind === kind }" @click="selectedKind = kind"
        >
          {{ kindLabel(kind) }} ({{ countOf(kind) }})
        </button>
      </div>

      <div class="tscroll">
        <table class="tbl stbl">
          <thead>
            <tr>
              <th>{{ t('services.col.id') }}</th>
              <th>{{ t('services.col.kind') }}</th>
              <th>{{ t('services.col.machine') }}</th>
              <th>{{ t('services.col.agent') }}</th>
              <th>{{ t('services.col.modelId') }}</th>
              <th>{{ t('services.col.params') }}</th>
              <th>{{ t('services.col.status') }}</th>
              <th>{{ t('services.col.regInfo') }}</th>
              <th>{{ t('services.col.verify') }}</th>
              <th>{{ t('services.col.actions') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="service in paged" :key="service.serviceId">
              <td>
                <div class="mono svc-id" data-field="service-id">{{ service.serviceId }}</div>
                <div class="sub-line" data-field="endpoint">
                  <span class="sub-k">{{ t('services.field.endpoint') }}:</span>
                  <span class="mono">{{ service.endpoint || '—' }}</span>
                </div>
                <div class="sub-line" data-field="key-source">
                  <span class="mono muted">{{ service.serviceKey || service.serviceId }}</span>
                  <span class="tag" :class="sourceTagClass(service.source)" data-field="source">
                    {{ sourceLabel(service.source) }}
                  </span>
                </div>
                <div class="sub-line muted mono" data-field="updated-at">
                  {{ t('services.field.updatedAt') }}: {{ service.updatedAt || '—' }}
                </div>
              </td>
              <td><span class="tag" :class="`wl-${service.kind}`">{{ kindLabel(service.kind) }}</span></td>
              <td><router-link class="mono" to="/console/machines">{{ service.machineId || '—' }}</router-link></td>
              <td><span class="tag" :class="agentTagClass(agentState(service))">{{ t(`services.agent.${agentState(service)}`) }}</span></td>
              <td class="mono">
                <router-link v-if="deploymentOf(service)?.modelId" to="/console/models">{{ deploymentOf(service)?.modelId }}</router-link>
                <template v-else>{{ service.modelCardId || '—' }}</template>
                <div v-if="modelNameOf(service)" class="sub-line muted" data-field="model-name">{{ modelNameOf(service) }}</div>
              </td>
              <td class="mono">
                {{ deploymentOf(service)
                  ? `${Object.keys(deploymentOf(service)?.params || {}).length} · ${deploymentOf(service)?.collectedAt || '—'}`
                  : '—' }}
              </td>
              <td><span class="tag" :class="serviceStatusTag(service.state)">{{ t(`services.status.${service.state}`) }}</span></td>
              <td class="mono reg-cell" :title="regText(service)">{{ regText(service) }}</td>
              <td>
                <span v-if="checkOf(service)" class="tag" :class="checkOf(service)?.ok ? 'ok' : 'bad'">
                  {{ t(checkOf(service)?.ok ? 'services.agent.verified' : 'services.agent.failed') }}
                </span>
                <span v-else class="tag">{{ t('services.agent.unverified') }}</span>
                <span v-if="checkOf(service)" class="muted" style="font-size: 11px">{{ checkOf(service)?.at }}</span>
              </td>
              <td>
                <div class="row-actions">
                  <button v-if="canWrite" type="button" class="btn sm" data-act="verify-one" @click="verifyOne(service)">
                    {{ t('services.verify') }}
                  </button>
                  <button v-if="canWrite" type="button" class="btn sm" data-act="edit-service" @click="openEdit(service)">{{ t('services.edit') }}</button>
                  <button
                    v-if="canWrite"
                    type="button"
                    class="btn sm danger"
                    data-act="delete-service"
                    @click="askDelete(service)"
                  >
                    {{ t('services.delete') }}
                  </button>
                </div>
              </td>
            </tr>
            <tr v-if="!filtered.length">
              <td :colspan="COLUMN_COUNT" style="color: var(--s2s-color-faint)">{{ t('services.empty') }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="pager">
        <span class="muted">{{ t('services.pager.range', { ...range, total: filtered.length }) }}</span>
        <span class="spacer"></span>
        <label class="muted" for="svc-page-size">{{ t('services.pager.size') }}</label>
        <select id="svc-page-size" v-model.number="pageSize" class="fin" style="width:auto">
          <option :value="10">10</option>
          <option :value="20">20</option>
          <option :value="50">50</option>
        </select>
        <button class="btn sm" type="button" data-act="page-prev" :disabled="page <= 1" @click="page--">{{ t('services.pager.prev') }}</button>
        <span class="muted mono">{{ page }} / {{ range.totalPages }}</span>
        <button class="btn sm" type="button" data-act="page-next" :disabled="page >= range.totalPages" @click="page++">{{ t('services.pager.next') }}</button>
      </div>

      <p class="note">{{ t('services.note') }} {{ store.lastCollectAt || t('services.never') }}</p>
    </div>

    <ServiceFormModal
      :open="editorOpen"
      :mode="editorMode"
      :service="editorMode === 'edit' ? editorService : null"
      :machines="machinesStore.machines"
      :rows="store.rows"
      @close="editorOpen = false"
      @saved="onSaved"
    />

    <ConfirmDialog
      :open="deleteState.open"
      :title="t('services.deleteConfirm.title', { id: deleteState.serviceId })"
      :content="deleteContent"
      :confirm-text="t('services.deleteConfirm.confirm')"
      :cancel-text="t('services.deleteConfirm.cancel')"
      danger
      @answer="onDeleteAnswer"
    />
  </section>
</template>

<style scoped>
.svc-id {
  font-weight: 600;
}

.sub-line {
  margin-top: 2px;
  font-size: 11px;
  line-height: 1.45;
  word-break: break-all;
}

.sub-k {
  opacity: 0.65;
}

.row-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
</style>
