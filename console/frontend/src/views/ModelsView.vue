<script setup lang="ts">
// 模型注册页：结构逐块对齐 console/design/console-refactor-demo.html 的 renderModels() / viewModel()。
// 原型详情弹窗只展示 schema 快照（只读），不提供参数编辑或校验表单。
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import PKpi from '@/components/proto/PKpi.vue'
import ModelEditForm from '@/components/proto/ModelEditForm.vue'
import MachineCollectDialog from '@/components/proto/MachineCollectDialog.vue'
import SyncResultDialog from '@/components/proto/SyncResultDialog.vue'
import { machineTest } from '@/api/machines'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { useClusterStore } from '@/stores/cluster'
import { useMachineStore } from '@/stores/machine'
import { useModelsStore } from '@/stores/models'
import type { ModelCard, ModelMetaUpdatePayload, ProviderCreatePayload, ProviderUpdatePayload } from '@/api/models'
import {
  agentStateOf,
  agentTagClass,
  buildDeployments,
  capabilitiesOf,
  collectOptionsOf,
  collectSummaryOf,
  defaultLoadRows,
  deploymentTagClass,
  formatVram,
  KIND_FILTERS,
  kindCounts,
  kindTagClass,
  kindsOf,
  managedOf,
  managedTagClass,
  schemaRows,
  statusTagClass
} from './models.viewmodel'

const { t } = useI18n()
const toast = useToast()
const auth = useAuthStore()
const store = useModelsStore()
const clusterStore = useClusterStore()
const machineStore = useMachineStore()

const detailDialog = ref<HTMLDialogElement | null>(null)
const collectDialog = ref<InstanceType<typeof MachineCollectDialog> | null>(null)
const resultDialog = ref<InstanceType<typeof SyncResultDialog> | null>(null)
const detailId = ref('')
const detailMode = ref<'view' | 'edit'>('view')
const saving = ref(false)
const collectBusy = ref(false)
const checks = ref<Record<string, { ok: boolean }>>({})
const page = ref(1)
const pageSize = ref(10)

const canWrite = computed(() => auth.hasPermission('console:model:write'))
const canSync = computed(() => auth.hasPermission('console:model:sync'))
const counts = computed(() => kindCounts(store.rows))
const visibleBackends = computed(() => new Set(store.rows.map((row) => row.backendName).filter(Boolean)).size)
const schemaBackends = computed(() => Object.values(store.backendByName).filter((item) => Object.keys(item.paramSchema ?? {}).length).length)
const availableCount = computed(() => store.rows.filter((row) => row.status === 'available').length)
const plannedCount = computed(() => store.rows.filter((row) => row.status === 'planned').length)

const current = computed(() => store.rows.find((row) => row.modelId === detailId.value) ?? null)
const backend = computed(() => (current.value ? store.backendByName[current.value.backendName] ?? null : null))
const loadRows = computed(() => (current.value ? defaultLoadRows(current.value) : []))
const schema = computed(() => schemaRows(backend.value))
const deployments = computed(() => buildDeployments(store.services, detailId.value, store.lastSyncedAt))
const collectOptions = computed(() => collectOptionsOf(machineStore.machines, clusterStore.current))

const totalPages = computed(() => Math.max(1, Math.ceil(store.visible.length / pageSize.value)))
const pagedRows = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return store.visible.slice(start, start + pageSize.value)
})
const pageFrom = computed(() => (store.visible.length ? (page.value - 1) * pageSize.value + 1 : 0))
const pageTo = computed(() => Math.min(page.value * pageSize.value, store.visible.length))

watch(
  () => [store.filter.kind, store.filter.search, store.filter.providerId],
  () => {
    page.value = 1
  }
)
watch(totalPages, (value) => {
  if (page.value > value) page.value = value
})

onMounted(() => {
  void store.load()
  void store.collect()
  void (async () => {
    await clusterStore.load()
    await machineStore.fetch(clusterStore.current)
  })()
})

function goPage(value: number): void {
  page.value = Math.min(Math.max(value, 1), totalPages.value)
}

function messageOf(caught: unknown): string {
  return caught instanceof Error ? caught.message : String(caught)
}

function deploymentsOf(modelId: string) {
  return buildDeployments(store.services, modelId, store.lastSyncedAt)
}

function openDetail(modelId: string): void {
  detailId.value = modelId
  detailMode.value = 'view'
  void nextTick(() => detailDialog.value?.showModal())
}

function openEdit(modelId: string): void {
  detailId.value = modelId
  detailMode.value = 'edit'
  void nextTick(() => {
    if (!detailDialog.value?.open) detailDialog.value?.showModal()
  })
}

function closeDetail(): void {
  detailDialog.value?.close()
}

const providerDialog = ref<HTMLDialogElement | null>(null)
const confirmDialog = ref<HTMLDialogElement | null>(null)
const providerMode = ref<'create' | 'edit'>('create')
const editingProviderId = ref('')
const providerSaving = ref(false)

const providerForm = ref<ProviderCreatePayload>({
  providerId: '',
  name: '',
  type: 'custom',
  apikey: '',
  baseurl: '',
  timeoutSec: 30,
  retryPolicy: {},
  extraConfig: {},
  notes: ''
})
const confirmPayload = ref<{ title: string; body: string; action: () => Promise<void> } | null>(null)

function resetProviderForm(): void {
  providerForm.value = {
    providerId: '',
    name: '',
    type: 'custom',
    apikey: '',
    baseurl: '',
    timeoutSec: 30,
    retryPolicy: {},
    extraConfig: {},
    notes: ''
  }
}

function openProviderCreate(): void {
  providerMode.value = 'create'
  editingProviderId.value = ''
  resetProviderForm()
  void nextTick(() => providerDialog.value?.showModal())
}

function openProviderEdit(): void {
  const p = store.providers.find((x) => x.providerId === store.filter.providerId)
  if (!p || p.providerId === 'all') {
    toast.push(t('models.provider.needSelect'), 'warn')
    return
  }
  if (p.providerId === 'self') {
    toast.push(t('models.provider.cannotEditSelf'), 'warn')
    return
  }
  providerMode.value = 'edit'
  editingProviderId.value = p.providerId
  providerForm.value = {
    providerId: p.providerId,
    name: p.name ?? '',
    type: (p.type ?? 'custom') as ProviderCreatePayload['type'],
    apikey: '',
    baseurl: p.baseurl ?? '',
    timeoutSec: p.timeoutSec ?? 30,
    retryPolicy: p.retryPolicy ?? {},
    extraConfig: p.extraConfig ?? {},
    notes: p.notes ?? ''
  }
  void nextTick(() => providerDialog.value?.showModal())
}

function closeProviderDialog(): void {
  providerDialog.value?.close()
}

async function saveProvider(): Promise<void> {
  providerSaving.value = true
  let ok = false
  if (providerMode.value === 'create') {
    ok = (await store.createProvider(providerForm.value)) !== null
  } else {
    const updatePayload: ProviderUpdatePayload = { ...providerForm.value }
    if (!updatePayload.apikey) delete updatePayload.apikey
    ok = (await store.updateProvider(editingProviderId.value, updatePayload)) !== null
  }
  providerSaving.value = false
  if (!ok) {
    toast.push(t('models.provider.saveFailed', { message: messageOf(store.error) }), 'bad')
    return
  }
  closeProviderDialog()
  toast.push(providerMode.value === 'create' ? t('models.provider.created') : t('models.provider.updated'), 'ok')
}

async function openDeleteConfirm(): Promise<void> {
  const p = store.providers.find((x) => x.providerId === store.filter.providerId)
  if (!p || p.providerId === 'all') {
    toast.push(t('models.provider.needSelect'), 'warn')
    return
  }
  if (p.providerId === 'self') {
    toast.push(t('models.provider.cannotDeleteSelf'), 'warn')
    return
  }
  const count = store.providerCounts[p.providerId] ?? 0
  confirmPayload.value = {
    title: t('models.provider.deleteTitle', { name: p.name || p.providerId }),
    body: t('models.provider.deleteBody', { name: p.name || p.providerId, count }),
    action: async () => {
      const ok = await store.removeProvider(p.providerId)
      if (ok) toast.push(t('models.provider.deleted'), 'ok')
      else toast.push(t('models.provider.deleteFailed', { message: messageOf(store.error) }), 'bad')
    }
  }
  void nextTick(() => confirmDialog.value?.showModal())
}

function closeConfirm(): void {
  confirmDialog.value?.close()
}

async function doConfirm(): Promise<void> {
  await confirmPayload.value?.action()
  closeConfirm()
  confirmPayload.value = null
}

async function saveMetadata(payload: ModelMetaUpdatePayload): Promise<void> {
  saving.value = true
  const saved = await store.saveMetadata(detailId.value, payload)
  saving.value = false
  if (!saved) {
    toast.push(t('models.edit.failed', { message: messageOf(store.error) }), 'bad')
    return
  }
  await store.load()
  detailMode.value = 'view'
  toast.push(t('models.edit.saved', { id: detailId.value }), 'ok')
}

function onDialogClick(event: MouseEvent): void {
  const dialog = detailDialog.value
  if (!dialog) return
  const rect = dialog.getBoundingClientRect()
  const outside =
    event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom
  if (outside) dialog.close()
}

async function toggleManaged(row: ModelCard): Promise<void> {
  const next = !managedOf(row)
  const ok = await store.toggleManaged(row.modelId, next)
  if (ok) toast.push(t(next ? 'models.toast.enabled' : 'models.toast.disabled', { id: row.modelId }))
  else toast.push(messageOf(store.error), 'bad')
}

async function sync(): Promise<void> {
  const result = await store.sync()
  if (result) {
    toast.push(
      t('models.toast.synced', {
        a: result.summary.added.length,
        b: result.summary.changed.length,
        c: result.summary.removed.length
      })
    )
  } else {
    toast.push(t('models.syncResult.error', { message: store.lastSyncError || store.error }), 'bad')
  }
  resultDialog.value?.show()
}

function openSyncResult(): void {
  resultDialog.value?.show()
}

async function openCollect(): Promise<void> {
  await clusterStore.load()
  await machineStore.fetch(clusterStore.current)
  collectDialog.value?.show()
}

async function runCollect(machineIds: string[]): Promise<void> {
  collectBusy.value = true
  const result = await store.syncFromMachines(machineIds)
  collectBusy.value = false
  if (!result) {
    toast.push(t('models.collect.failed', { message: store.lastSyncError || store.error }), 'bad')
    collectDialog.value?.setError(store.lastSyncError || store.error)
    return
  }
  collectDialog.value?.setResult(result)
  const summary = collectSummaryOf(result, machineIds)
  toast.push(
    t('models.collect.result', {
      ok: summary.ok,
      bad: summary.degraded.length,
      added: summary.added,
      changed: summary.changed
    }),
    result.ok ? 'ok' : 'warn'
  )
  collectDialog.value?.close()
  resultDialog.value?.show()
}

async function verify(machineId: string): Promise<void> {
  const key = `${detailId.value}|${machineId}`
  try {
    await machineTest(machineId)
    checks.value = { ...checks.value, [key]: { ok: true } }
  } catch (caught) {
    checks.value = { ...checks.value, [key]: { ok: false } }
    toast.push(t('models.err.verify', { message: messageOf(caught) }), 'bad')
  }
}
</script>

<template>
  <section class="sv-page">
    <header class="page-head">
      <h1>{{ t('nav.models') }}</h1>
      <p>{{ t('models.desc') }}</p>
    </header>

    <div class="grid g4">
      <PKpi :label="t('models.kpi.cards')" :value="store.rows.length" :sub="`${t('models.kpi.available')}: ${availableCount}`" />
      <PKpi :label="t('models.kpi.backends')" :value="visibleBackends" :sub="`${t('models.kpi.schemas')}: ${schemaBackends}`" />
      <PKpi :label="t('models.kpi.planned')" :value="plannedCount" :sub="t('models.status.planned')" />
      <PKpi :label="t('models.synced')" :value="store.lastSyncedAt || t('models.never')" :sub="t('models.syncHint')" />
    </div>

    <div class="card" style="margin-top: 16px">
      <h3>
        {{ t('nav.models') }}
        <span class="hint">{{ t('models.seed') }}</span>
        <span class="spacer"></span>
        <button
          v-if="canSync"
          class="btn sm"
          type="button"
          :data-model-collect="clusterStore.current"
          :disabled="collectBusy || store.loading"
          @click="openCollect"
        >
          {{ t('models.agent.collect') }}
        </button>
        <button
          v-if="canSync"
          class="btn sm"
          type="button"
          data-model-sync-result
          :disabled="store.loading"
          @click="openSyncResult"
        >
          {{ t('models.syncResult.open') }}
        </button>
        <button v-if="canSync" class="btn sm" type="button" :disabled="store.loading" @click="sync">{{ t('models.sync') }}</button>
      </h3>

      <div class="chips">
        <button
          v-for="kind in KIND_FILTERS"
          :key="kind"
          class="chip"
          :class="{ active: store.filter.kind === kind }"
          type="button"
          :data-model-kind="kind"
          @click="store.filter.kind = kind"
        >
          {{ kind === 'all' ? t('common.all') : t(`models.kind.${kind}`, kind) }} ({{ counts[kind] ?? 0 }})
        </button>
      </div>

      <div class="provider-toolbar">
        <div class="chips provider-chips">
          <span class="chips-label">{{ t('models.provider.label') }}</span>
          <button
            class="chip"
            :class="{ active: store.filter.providerId === 'all' }"
            type="button"
            data-provider-id="all"
            @click="store.filter.providerId = 'all'"
          >
            {{ t('common.all') }} ({{ store.providerCounts.all ?? 0 }})
          </button>
          <button
            v-for="p in store.providers"
            :key="p.providerId"
            class="chip"
            :class="{ active: store.filter.providerId === p.providerId, warn: p.type !== 'self' }"
            type="button"
            :data-provider-id="p.providerId"
            @click="store.filter.providerId = p.providerId"
          >
            <span class="provider-chip-name">{{ p.name || p.providerId }}</span>
            <span v-if="p.type !== 'self'" class="provider-chip-type tag sm">{{ p.type }}</span>
            <span class="provider-chip-count">({{ store.providerCounts[p.providerId] ?? 0 }})</span>
          </button>
        </div>
        <div v-if="canWrite" class="provider-actions">
          <button
            type="button"
            class="btn icon sm primary"
            :title="t('models.provider.create')"
            @click="openProviderCreate"
          >
            <svg class="i-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
          </button>
          <button
            type="button"
            class="btn icon sm"
            :title="t('models.provider.edit')"
            :disabled="store.filter.providerId === 'all' || store.filter.providerId === 'self'"
            @click="openProviderEdit"
          >
            <svg class="i-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20h9M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
          </button>
          <button
            type="button"
            class="btn icon sm danger"
            :title="t('models.provider.delete')"
            :disabled="store.filter.providerId === 'all' || store.filter.providerId === 'self'"
            @click="openDeleteConfirm"
          >
            <svg class="i-svg" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M6 6v14a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V6M10 11v6M14 11v6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>
          </button>
        </div>
      </div>

      <div class="tscroll">
        <table class="tbl">
          <thead>
            <tr>
              <th>{{ t('models.col.id') }}</th>
              <th>{{ t('models.col.name') }}</th>
              <th>{{ t('models.col.provider') }}</th>
              <th>{{ t('models.col.kind') }}</th>
              <th>{{ t('models.col.deployment') }}</th>
              <th>{{ t('models.col.backend') }}</th>
              <th>{{ t('models.col.weight') }}</th>
              <th>{{ t('models.col.vram') }}</th>
              <th>{{ t('models.col.license') }}</th>
              <th>{{ t('models.col.modelNames') }}</th>
              <th>{{ t('models.col.status') }}</th>
              <th>{{ t('models.col.managed') }}</th>
              <th>{{ t('models.col.deployed') }}</th>
              <th>{{ t('common.actions') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in pagedRows" :key="row.modelId">
              <td class="mono">{{ row.modelId }}</td>
              <td>{{ row.name }}</td>
              <td>
                <template v-if="row.providerName">
                  <span class="tag" :class="row.providerType !== 'self' ? 'warn' : ''">{{ row.providerName }}</span>
                </template>
                <template v-else-if="row.providerId">
                  <span class="tag">{{ row.providerId }}</span>
                </template>
                <template v-else>—</template>
              </td>
              <td>
                <span class="kind-tags">
                  <span v-for="kind in kindsOf(row)" :key="kind" class="tag" :class="kindTagClass(kind)">{{ t(`models.kind.${kind}`, kind) }}</span>
                </span>
              </td>
              <td><span class="tag" :class="deploymentTagClass(row.deployment)">{{ t(`models.deployment.${row.deployment}`, row.deployment) }}</span></td>
              <td class="mono">{{ row.backendName }}</td>
              <td class="mono">{{ row.weightFormat }}</td>
              <td class="num mono">{{ formatVram(row.minVramGb) }}</td>
              <td class="mono">{{ row.license || '—' }}</td>
              <td class="mono model-names-cell" :title="row.modelNames || undefined">{{ row.modelNames || '—' }}</td>
              <td><span class="tag" :class="statusTagClass(row.status)">{{ t(`models.status.${row.status}`, row.status) }}</span></td>
              <td><span class="tag" :class="managedTagClass(managedOf(row))">{{ t(managedOf(row) ? 'models.managed.on' : 'models.managed.off') }}</span></td>
              <td>
                <template v-if="deploymentsOf(row.modelId).length">
                  <a v-for="dep in deploymentsOf(row.modelId)" :key="dep.serviceId" href="#/services" class="mono">{{ dep.machineId }}</a>
                </template>
                <template v-else>—</template>
              </td>
              <td class="acts">
                <button class="btn sm" type="button" :data-model-view="row.modelId" @click="openDetail(row.modelId)">{{ t('common.detail') }}</button>
                <button
                  v-if="canWrite"
                  class="btn sm"
                  type="button"
                  :data-model-edit="row.modelId"
                  @click="openEdit(row.modelId)"
                >
                  {{ t('models.edit.open') }}
                </button>
                <button
                  v-if="canWrite"
                  class="btn sm"
                  :class="{ danger: managedOf(row) }"
                  type="button"
                  :data-model-toggle="row.modelId"
                  @click="toggleManaged(row)"
                >
                  {{ t(managedOf(row) ? 'models.managed.disable' : 'models.managed.enable') }}
                </button>
              </td>
            </tr>
            <tr v-if="!store.visible.length">
              <td colspan="14" class="empty-cell">{{ t('models.empty') }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="rowline model-pager">
        <span class="muted">{{ t('models.pager.range', { from: pageFrom, to: pageTo, total: store.visible.length }) }}</span>
        <span class="spacer"></span>
        <label class="muted" for="model-page-size">{{ t('models.pager.size') }}</label>
        <select id="model-page-size" v-model.number="pageSize" class="fin" style="width: auto">
          <option :value="10">10</option>
          <option :value="20">20</option>
          <option :value="50">50</option>
        </select>
        <button class="btn sm" type="button" :disabled="page <= 1" @click="goPage(page - 1)">{{ t('models.pager.prev') }}</button>
        <span class="muted mono">{{ page }} / {{ totalPages }}</span>
        <button class="btn sm" type="button" :disabled="page >= totalPages" @click="goPage(page + 1)">{{ t('models.pager.next') }}</button>
      </div>

      <p class="note">{{ t('models.note') }}</p>
    </div>

    <dialog
      ref="detailDialog"
      class="modal model-dialog"
      aria-labelledby="model-detail-title"
      closedby="any"
      @click="onDialogClick"
      @close="detailMode = 'view'"
    >
      <div class="modal-head">
        <h1 id="model-detail-title">
          {{ detailMode === 'edit' ? t('models.edit.title', { id: detailId }) : t('models.detail.title', { id: detailId }) }}
        </h1>
        <button class="x-btn" type="button" autofocus aria-label="Close" data-modal-close @click="closeDetail">✕</button>
      </div>
      <div v-if="current" class="modal-body">
        <template v-if="detailMode === 'view'">
          <div class="rowline" style="gap: 18px; flex-wrap: wrap; margin-bottom: 12px">
            <span>{{ t('models.col.kind') }} <span class="kind-tags"><span v-for="kind in kindsOf(current)" :key="kind" class="tag" :class="kindTagClass(kind)">{{ t(`models.kind.${kind}`, kind) }}</span></span></span>
            <span>{{ t('models.col.deployment') }} <span class="tag" :class="deploymentTagClass(current.deployment)">{{ t(`models.deployment.${current.deployment}`, current.deployment) }}</span></span>
            <span>{{ t('models.col.status') }} <span class="tag" :class="statusTagClass(current.status)">{{ t(`models.status.${current.status}`, current.status) }}</span></span>
            <span>{{ t('models.col.managed') }} <span class="tag" :class="managedTagClass(managedOf(current))">{{ t(managedOf(current) ? 'models.managed.on' : 'models.managed.off') }}</span></span>
            <span>{{ t('models.col.license') }} <b class="mono">{{ current.license || '—' }}</b></span>
            <span>{{ t('models.col.vram') }} <b>{{ formatVram(current.minVramGb) }}</b></span>
          </div>

          <dl class="kv">
            <dt>{{ t('models.col.repo') }}</dt>
            <dd class="mono">{{ current.repoId || '—' }}</dd>
            <dt>{{ t('models.col.provider') }}</dt>
            <dd>
              <template v-if="current.providerName">{{ current.providerName }}<span v-if="current.providerType" class="muted"> · {{ current.providerType }}</span></template>
              <template v-else-if="current.providerId" class="mono">{{ current.providerId }}</template>
              <template v-else>—</template>
            </dd>
            <dt>{{ t('common.version') }}</dt>
            <dd class="mono">{{ current.version || '—' }}</dd>
            <dt>{{ t('models.col.backend') }}</dt>
            <dd class="mono">
              {{ current.backendName }}<template v-if="backend"> · {{ t('models.detail.vram') }} {{ Math.round((backend.vramMb ?? 0) / 102.4) / 10 }} GB</template>
            </dd>
            <dt>{{ t('models.detail.caps') }}</dt>
            <dd>
              <span v-for="cap in capabilitiesOf(backend)" :key="cap" class="tag accent">{{ cap }}</span>
              <template v-if="!capabilitiesOf(backend).length">—</template>
            </dd>
            <dt>{{ t('models.detail.tags') }}</dt>
            <dd>
              <span v-for="tagName in current.serviceTags ?? []" :key="tagName" class="tag">{{ tagName }}</span>
              <template v-if="!current.serviceTags?.length">—</template>
            </dd>
            <dt v-if="current.modelNames">{{ t('models.col.modelNames') }}</dt>
            <dd v-if="current.modelNames" class="mono" :title="current.modelNames">{{ current.modelNames }}</dd>
            <dt v-if="current.notes">{{ t('models.col.notes') }}</dt>
            <dd v-if="current.notes">{{ current.notes }}</dd>
          </dl>

          <h3>{{ t('models.detail.load') }}</h3>
          <div class="tscroll nowrap-scroll" tabindex="0" role="region" :aria-label="t('models.detail.load')">
            <table class="tbl nowrap-tbl">
              <thead>
                <tr>
                  <th>{{ t('tpl.col.field') }}</th>
                  <th>{{ t('tpl.live.col.value') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in loadRows" :key="row.field">
                  <td class="mono">{{ row.field }}</td>
                  <td class="mono">{{ row.value }}</td>
                </tr>
                <tr v-if="!loadRows.length">
                  <td colspan="2" class="empty-cell">{{ t('models.detail.none') }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <h3 style="margin-top: 14px">{{ t('models.detail.schema', { backend: current.backendName }) }}</h3>
          <div
            class="tscroll nowrap-scroll"
            tabindex="0"
            role="region"
            :aria-label="t('models.detail.schema', { backend: current.backendName })"
          >
            <table class="tbl nowrap-tbl schema-tbl">
              <thead>
                <tr>
                  <th>{{ t('tpl.col.field') }}</th>
                  <th>{{ t('models.schema.type') }}</th>
                  <th>{{ t('models.schema.def') }}</th>
                  <th>{{ t('models.schema.choices') }}</th>
                  <th>{{ t('models.schema.help') }}</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in schema" :key="item.field">
                  <td class="mono">{{ item.field }}</td>
                  <td class="mono">{{ item.type }}</td>
                  <td class="mono">{{ item.def }}</td>
                  <td class="mono">{{ item.choices }}</td>
                  <td class="muted-cell">{{ item.help }}</td>
                </tr>
                <tr v-if="!schema.length">
                  <td colspan="5" class="empty-cell">{{ t('models.detail.none') }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <h3 style="margin-top: 14px">{{ t('models.detail.deployments', { n: deployments.length }) }}</h3>
          <template v-if="deployments.length">
            <div v-for="dep in deployments" :key="dep.serviceId" style="margin-top: 10px">
              <div class="rowline" style="gap: 10px; flex-wrap: wrap">
                <a href="#/machines" class="mono">{{ dep.machineId }}</a>
                <span class="muted mono">{{ dep.serviceId }}</span>
                <span class="tag" :class="agentTagClass(agentStateOf(dep.state))">{{ t(`models.agent.${agentStateOf(dep.state)}`) }}</span>
                <span class="muted" style="font-size: 11px">{{ dep.collectedAt }}</span>
                <span
                  v-if="checks[`${detailId}|${dep.machineId}`]"
                  class="tag"
                  :class="checks[`${detailId}|${dep.machineId}`].ok ? 'ok' : 'bad'"
                >
                  {{ t(checks[`${detailId}|${dep.machineId}`].ok ? 'models.agent.verified' : 'models.agent.failed') }}
                </span>
                <span v-else class="tag">{{ t('models.agent.unverified') }}</span>
                <button class="btn sm" type="button" @click="verify(dep.machineId)">{{ t('models.agent.verify') }}</button>
              </div>
              <div class="tscroll nowrap-scroll" tabindex="0" role="region" :aria-label="t('models.detail.deployments', { n: deployments.length })">
                <table class="tbl nowrap-tbl">
                  <thead>
                    <tr>
                      <th>{{ t('tpl.col.field') }}</th>
                      <th>{{ t('tpl.live.col.value') }}</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr v-for="param in dep.params" :key="param.field">
                      <td class="mono">{{ param.field }}</td>
                      <td class="mono">{{ param.value }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </template>
          <p v-else class="note">{{ t('models.detail.nodeploy') }}</p>

          <p class="note">{{ t('models.detail.readonly') }}</p>
          <div class="rowline" style="margin-top: 14px; justify-content: flex-end">
            <button
              v-if="canWrite"
              class="btn primary sm"
              type="button"
              :data-model-edit="detailId"
              @click="openEdit(detailId)"
            >
              {{ t('models.edit.open') }}
            </button>
            <button class="btn" type="button" data-modal-close @click="closeDetail">{{ t('common.cancel') }}</button>
          </div>
        </template>
        <template v-else>
          <p class="fhint" style="margin: 4px 0 10px">{{ t('models.edit.hint') }}</p>
          <ModelEditForm
            :model="current"
            :saving="saving"
            @save="saveMetadata"
            @cancel="closeDetail"
          />
        </template>
      </div>
    </dialog>

    <MachineCollectDialog
      ref="collectDialog"
      :options="collectOptions"
      :cluster="clusterStore.current"
      :busy="collectBusy"
      @collect="runCollect"
    />
    <SyncResultDialog
      ref="resultDialog"
      :result="store.lastSyncResult"
      :error="store.lastSyncError"
      :scope="store.lastSyncScope"
    />

    <dialog ref="providerDialog" class="model-dialog provider-dialog" @click.self="closeProviderDialog">
      <form method="dialog" @submit.prevent="saveProvider">
        <div class="modal-head">
          <h1>{{ providerMode === 'create' ? t('models.provider.create') : t('models.provider.edit') }}</h1>
          <button type="button" class="btn ghost sm" @click="closeProviderDialog">{{ t('common.close') }}</button>
        </div>
        <div class="modal-body">
          <div class="pf-grid">
            <label class="pf-field">
              <span class="pf-label">{{ t('models.provider.fields.providerId') }}<em v-if="providerMode === 'create'">*</em></span>
              <input
                v-model="providerForm.providerId"
                type="text"
                class="fin"
                maxlength="64"
                :placeholder="t('models.provider.fields.providerIdPlaceholder')"
                :disabled="providerMode === 'edit'"
                required
              />
            </label>
            <label class="pf-field">
              <span class="pf-label">{{ t('models.provider.fields.name') }}</span>
              <input v-model="providerForm.name" type="text" class="fin" maxlength="128" :placeholder="t('models.provider.fields.namePlaceholder')" />
            </label>
            <label class="pf-field">
              <span class="pf-label">{{ t('models.provider.fields.type') }}</span>
              <select v-model="providerForm.type" class="fin">
                <option value="self">self</option>
                <option value="openai">openai</option>
                <option value="bailian">bailian</option>
                <option value="azure">azure</option>
                <option value="anthropic">anthropic</option>
                <option value="custom">custom</option>
              </select>
            </label>
            <label class="pf-field">
              <span class="pf-label">{{ t('models.provider.fields.timeoutSec') }}</span>
              <input v-model.number="providerForm.timeoutSec" type="number" class="fin" min="0" max="600" step="1" />
            </label>
            <label class="pf-field pf-wide">
              <span class="pf-label">{{ t('models.provider.fields.baseurl') }}</span>
              <input v-model="providerForm.baseurl" type="url" class="fin" :placeholder="t('models.provider.fields.baseurlPlaceholder')" />
            </label>
            <label class="pf-field pf-wide">
              <span class="pf-label">{{ t('models.provider.fields.apikey') }}<em v-if="providerMode === 'create'">*</em><span v-if="providerMode === 'edit'" class="pf-hint">({{ t('models.provider.fields.apikeyHint') }})</span></span>
              <input v-model="providerForm.apikey" type="password" class="fin" :placeholder="t('models.provider.fields.apikeyPlaceholder')" />
            </label>
            <label class="pf-field pf-wide">
              <span class="pf-label">{{ t('models.provider.fields.notes') }}</span>
              <textarea v-model="providerForm.notes" class="fin" rows="2" maxlength="2048"></textarea>
            </label>
          </div>
          <div v-if="store.error" class="pf-error">{{ t('models.provider.saveFailed', { message: store.error }) }}</div>
        </div>
        <div class="modal-actions">
          <button type="button" class="btn ghost" @click="closeProviderDialog">{{ t('common.cancel') }}</button>
          <button type="submit" class="btn primary" :disabled="providerSaving || !providerForm.providerId.trim()">
            {{ providerSaving ? t('common.saving') : (providerMode === 'create' ? t('common.create') : t('common.save')) }}
          </button>
        </div>
      </form>
    </dialog>

    <dialog ref="confirmDialog" class="model-dialog confirm-dialog" @click.self="closeConfirm">
      <form method="dialog" @submit.prevent="doConfirm">
        <div class="modal-head">
          <h1>{{ confirmPayload?.title ?? '' }}</h1>
          <button type="button" class="btn ghost sm" @click="closeConfirm">{{ t('common.close') }}</button>
        </div>
        <div class="modal-body">
          <p class="confirm-body">{{ confirmPayload?.body ?? '' }}</p>
        </div>
        <div class="modal-actions">
          <button type="button" class="btn ghost" @click="closeConfirm">{{ t('common.cancel') }}</button>
          <button type="submit" class="btn danger">{{ t('common.confirmDelete') }}</button>
        </div>
      </form>
    </dialog>
  </section>
</template>

<style scoped>
.sv-page :is(.page-head h1, .card h3) {
  font-weight: 700;
}
.sv-page {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.model-pager {
  margin: 12px 0;
}
.model-pager select.fin {
  min-height: 28px;
}
.sv-page .kind-tags {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 3px 5px;
}
.sv-page .model-names-cell {
  max-width: 220px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--s2s-color-text);
}
.provider-toolbar {
  display: flex;
  align-items: stretch;
  justify-content: space-between;
  gap: 10px;
  margin-top: 4px;
  margin-bottom: 14px;
  border-top: 1px dashed var(--s2s-color-border);
  border-bottom: 1px dashed var(--s2s-color-border);
  padding: 10px 0;
}
.provider-chips {
  gap: 6px;
  margin: 0;
  padding: 0;
  border: none;
  flex: 1 1 auto;
  min-width: 0;
}
.provider-chips .chips-label {
  font-size: 12px;
  color: var(--s2s-color-muted);
  font-weight: 600;
  padding: 4px 6px 4px 0;
  white-space: nowrap;
}
.provider-chips .chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 10px;
  font-size: 11.5px;
}
.provider-actions {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  flex: 0 0 auto;
  padding-left: 10px;
  border-left: 1px dashed var(--s2s-color-border);
}
.btn.icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  padding: 0;
  border-radius: var(--s2s-radius-sm);
  background: var(--s2s-color-surface-2);
  border: 1px solid var(--s2s-color-border-strong);
  color: var(--s2s-color-text);
  cursor: pointer;
  transition: background 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}
.btn.icon:hover:not(:disabled) {
  background: var(--s2s-color-surface-3);
  border-color: var(--s2s-color-border-accent);
}
.btn.icon:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.btn.icon.primary {
  background: var(--s2s-color-accent);
  border-color: var(--s2s-color-accent);
  color: var(--s2s-color-bg);
}
.btn.icon.primary:hover:not(:disabled) {
  background: color-mix(in srgb, var(--s2s-color-accent) 85%, black);
  border-color: color-mix(in srgb, var(--s2s-color-accent) 85%, black);
}
.btn.icon.danger {
  color: var(--s2s-color-danger);
}
.btn.icon.danger:hover:not(:disabled) {
  background: color-mix(in srgb, var(--s2s-color-danger) 15%, transparent);
  border-color: var(--s2s-color-danger);
}
.btn.icon .i-svg {
  width: 16px;
  height: 16px;
}
.btn.ghost {
  background: transparent;
  border-color: transparent;
  color: var(--s2s-color-muted);
}
.btn.ghost:hover:not(:disabled) {
  background: var(--s2s-color-surface-3);
  border-color: var(--s2s-color-border);
  color: var(--s2s-color-text);
}
.btn.danger {
  background: transparent;
  border-color: var(--s2s-color-danger);
  color: var(--s2s-color-danger);
}
.btn.danger:hover:not(:disabled) {
  background: var(--s2s-color-danger);
  color: var(--s2s-color-bg);
}
.provider-chip-name {
  font-weight: 500;
}
.provider-chip-type.tag {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 4px;
}
.provider-chip-count {
  color: var(--s2s-color-faint);
  font-size: 11px;
}
.provider-dialog {
  width: min(560px, 94vw);
  max-height: 86vh;
}
.provider-dialog .modal-body {
  padding: 14px 18px 18px;
}
.provider-dialog .modal-head,
.confirm-dialog .modal-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 18px;
}
.confirm-dialog {
  width: min(440px, 92vw);
}
.confirm-body {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--s2s-color-text);
}
.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding: 12px 18px;
  border-top: 1px solid var(--s2s-color-border);
}
.pf-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px 14px;
}
.pf-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.pf-field.pf-wide {
  grid-column: 1 / -1;
}
.pf-label {
  font-size: 12px;
  color: var(--s2s-color-muted);
  font-weight: 600;
  line-height: 1;
}
.pf-label em {
  font-style: normal;
  color: var(--s2s-color-danger);
  margin-left: 2px;
}
.pf-label .pf-hint {
  color: var(--s2s-color-faint);
  font-weight: 400;
  font-size: 11px;
}
.pf-field .fin,
.pf-field textarea.fin {
  width: 100%;
  padding: 5px 8px;
  font-size: 12.5px;
  color: var(--s2s-color-text);
  background: var(--s2s-color-surface-2);
  border: 1px solid var(--s2s-color-border);
  border-radius: var(--s2s-radius-sm);
  font-family: inherit;
  outline: none;
  transition: border-color 0.15s ease;
  box-sizing: border-box;
}
.pf-field textarea.fin {
  resize: vertical;
}
.pf-field .fin:focus,
.pf-field textarea.fin:focus {
  border-color: var(--s2s-color-accent);
}
.pf-field .fin:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  background: var(--s2s-color-surface-1);
}
.pf-error {
  margin-top: 10px;
  color: var(--s2s-color-danger);
  font-size: 12px;
  padding: 6px 10px;
  background: color-mix(in srgb, var(--s2s-color-danger) 12%, transparent);
  border-radius: var(--s2s-radius-sm);
}
dialog.model-dialog {
  position: fixed;
  inset: 50% auto auto 50%;
  width: min(1120px, 94vw);
  max-height: 86vh;
  margin: 0;
  padding: 0;
  opacity: 1;
  pointer-events: auto;
  transform: translate(-50%, -50%);
  z-index: auto;
  background: var(--s2s-color-surface);
  color: var(--s2s-color-text);
  border: 1px solid var(--s2s-color-border-strong);
  border-radius: 14px;
  box-shadow: 0 18px 60px rgb(0 0 0 / 45%);
  font-family: var(--s2s-font);
  font-size: 12.5px;
}
dialog.model-dialog:modal {
  overscroll-behavior: contain;
}
dialog.model-dialog::backdrop {
  background: color-mix(in srgb, #000 60%, transparent);
  backdrop-filter: blur(3px);
  overflow: hidden;
  overscroll-behavior: contain;
}
dialog.model-dialog[open] {
  animation: model-modal-in 0.18s ease;
}
dialog.model-dialog .modal-head {
  padding: 12px 18px;
}
dialog.model-dialog .modal-head h1 {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  color: var(--s2s-color-text);
}
dialog.model-dialog .modal-body {
  padding: 8px 18px 18px;
  color: var(--s2s-color-text);
}
dialog.model-dialog .modal-body > span,
dialog.model-dialog .rowline > span {
  white-space: nowrap;
}
dialog.model-dialog .kv {
  gap: 4px 14px;
}
dialog.model-dialog .kv dt,
dialog.model-dialog .kv dd {
  white-space: nowrap;
  color: var(--s2s-color-text);
}
dialog.model-dialog .kv dt {
  color: var(--s2s-color-muted);
}
dialog.model-dialog .kv dd.mono {
  max-width: 640px;
  overflow: hidden;
  text-overflow: ellipsis;
}
dialog.model-dialog .rowline {
  gap: 8px 14px;
}
.nowrap-scroll {
  overflow-x: auto;
  max-width: 100%;
}
.nowrap-tbl {
  width: max-content;
  min-width: 100%;
  table-layout: auto;
}
.nowrap-tbl th,
.nowrap-tbl td {
  white-space: nowrap;
  padding: 6px 8px;
  color: var(--s2s-color-text);
}
.nowrap-tbl th {
  color: var(--s2s-color-faint);
}
.nowrap-tbl td.muted-cell {
  color: var(--s2s-color-muted);
}
.empty-cell {
  color: var(--s2s-color-faint);
}
.nowrap-tbl.schema-tbl th:nth-child(1) {
  min-width: 250px;
}
.nowrap-tbl.schema-tbl th:nth-child(5) {
  min-width: 420px;
}
.modal-body h3 {
  margin: 1em 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--s2s-color-text);
}
@keyframes model-modal-in {
  from {
    opacity: 0;
    transform: translate(-50%, calc(-50% + 8px)) scale(0.985);
  }
}
</style>