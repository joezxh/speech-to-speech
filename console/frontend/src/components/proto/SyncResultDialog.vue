<template>
  <dialog
    ref="dialogRef"
    class="modal sync-result-dialog"
    aria-labelledby="sync-result-title"
    closedby="any"
    @click="onDialogClick"
    @close="emit('close')"
  >
    <div class="modal-head">
      <h1 id="sync-result-title">
        {{ t(scope === 'agents' ? 'models.syncResult.title.agents' : 'models.syncResult.title.all') }}
      </h1>
      <button class="x-btn" type="button" autofocus aria-label="Close" data-modal-close @click="close">✕</button>
    </div>
    <div class="modal-body">
      <p class="sync-status" :class="status" role="status">
        <span class="tag" :class="statusClass">{{ t(`models.syncResult.status.${status}`) }}</span>
        <span>{{ t(`models.syncResult.statusHint.${status}`) }}</span>
        <span class="spacer"></span>
        <span class="muted mono">{{ started }} → {{ finished }}</span>
      </p>

      <p v-if="error" class="note sync-error" role="alert">
        {{ t('models.syncResult.error', { message: error }) }}
      </p>

      <div class="sync-kpis">
        <div class="sync-kpi">
          <span class="kpi-label">{{ t('models.syncResult.total') }}</span>
          <b>{{ totals.total }}</b>
        </div>
        <div class="sync-kpi">
          <span class="kpi-label">{{ t('models.syncResult.changed') }}</span>
          <b>{{ totals.changed }}</b>
        </div>
        <div class="sync-kpi">
          <span class="kpi-label">{{ t('models.syncResult.machines') }}</span>
          <b>{{ totals.ok }} / {{ totals.ok + totals.degraded }}</b>
        </div>
        <div class="sync-kpi">
          <span class="kpi-label">{{ t('models.syncResult.added') }}</span>
          <b>{{ totals.added }}</b>
        </div>
        <div class="sync-kpi">
          <span class="kpi-label">{{ t('models.syncResult.updated') }}</span>
          <b>{{ totals.updated }}</b>
        </div>
        <div class="sync-kpi">
          <span class="kpi-label">{{ t('models.syncResult.removed') }}</span>
          <b>{{ totals.removed }}</b>
        </div>
      </div>

      <h3>{{ t('models.syncResult.machineTitle') }}</h3>
      <div class="tscroll nowrap-scroll" tabindex="0" role="region" :aria-label="t('models.syncResult.machineTitle')">
        <table class="tbl nowrap-tbl">
          <thead>
            <tr>
              <th>{{ t('models.syncResult.col.machine') }}</th>
              <th>{{ t('models.syncResult.col.state') }}</th>
              <th>{{ t('models.syncResult.col.cards') }}</th>
              <th>{{ t('models.syncResult.col.backends') }}</th>
              <th>{{ t('models.syncResult.col.time') }}</th>
              <th>{{ t('models.syncResult.col.error') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="machine in machines" :key="machine.machineId">
              <td class="mono">{{ machine.machineId }}</td>
              <td>
                <span class="tag" :class="machine.state === 'ok' ? 'ok' : 'bad'">
                  {{ t(`models.syncResult.machine.${machine.state}`) }}
                </span>
              </td>
              <td class="num">{{ machine.cards }}</td>
              <td class="num">{{ machine.backends }}</td>
              <td class="mono muted">{{ formatSyncTime(machine.reportedAt) }}</td>
              <td class="muted" :class="{ 'error-text': machine.error }">{{ machine.error || '—' }}</td>
            </tr>
            <tr v-if="!machines.length">
              <td colspan="6" class="empty-cell">{{ t('models.syncResult.emptyMachine') }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <h3>{{ t('models.syncResult.detailTitle') }}</h3>
      <div class="tscroll nowrap-scroll" tabindex="0" role="region" :aria-label="t('models.syncResult.detailTitle')">
        <table class="tbl nowrap-tbl">
          <thead>
            <tr>
              <th>{{ t('models.syncResult.col.action') }}</th>
              <th>{{ t('models.syncResult.col.modelId') }}</th>
              <th>{{ t('models.syncResult.col.name') }}</th>
              <th>{{ t('models.syncResult.col.version') }}</th>
              <th>{{ t('models.syncResult.col.source') }}</th>
              <th>{{ t('models.syncResult.col.time') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in detailRows" :key="row.key">
              <td><span class="tag" :class="actionClass(row.action)">{{ t(`models.syncResult.action.${row.action}`) }}</span></td>
              <td class="mono">{{ row.modelId }}</td>
              <td>{{ row.name }}</td>
              <td class="mono">{{ row.version }}</td>
              <td class="mono muted">{{ row.source }}</td>
              <td class="mono muted">{{ row.syncedAt }}</td>
            </tr>
            <tr v-if="!detailRows.length">
              <td colspan="6" class="empty-cell">{{ t('models.syncResult.emptyDetail') }}</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div class="rowline" style="margin-top: 14px">
        <span class="spacer"></span>
        <button class="btn primary" type="button" data-modal-close @click="close">{{ t('common.close') }}</button>
      </div>
    </div>
  </dialog>
</template>

<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import type { SyncResult } from '@/api/models'
import { formatSyncTime, syncDetailRows, syncTotals, syncViewStatus } from '@/views/models.viewmodel'

const props = defineProps<{
  result: SyncResult | null
  error: string
  scope: 'all' | 'agents'
}>()
const emit = defineEmits<{ (e: 'close'): void }>()

const { t } = useI18n()
const dialogRef = ref<HTMLDialogElement | null>(null)

const status = computed(() => syncViewStatus(props.result, props.error))
const statusClass = computed(() =>
  status.value === 'ok' ? 'ok' : status.value === 'partial' ? 'warn' : status.value === 'failed' ? 'bad' : ''
)
const totals = computed(() => syncTotals(props.result))
const detailRows = computed(() => syncDetailRows(props.result))
const machines = computed(() => props.result?.machines ?? [])
const started = computed(() => formatSyncTime(props.result?.startedAt))
const finished = computed(() => formatSyncTime(props.result?.finishedAt))

function actionClass(action: string): string {
  return action === 'added' ? 'ok' : action === 'changed' ? 'accent' : action === 'removed' ? 'bad' : 'warn'
}

function show(): void {
  void nextTick(() => dialogRef.value?.showModal())
}

function close(): void {
  dialogRef.value?.close()
}

function onDialogClick(event: MouseEvent): void {
  const dialog = dialogRef.value
  if (!dialog || event.target !== dialog) return
  const rect = dialog.getBoundingClientRect()
  const inside =
    rect.left <= event.clientX &&
    event.clientX <= rect.right &&
    rect.top <= event.clientY &&
    event.clientY <= rect.bottom
  if (!inside) dialog.close()
}

defineExpose({ show })
</script>

<style scoped>
.sync-result-dialog {
  position: fixed;
  inset: 50% auto auto 50%;
  width: min(1120px, 94vw);
  max-height: 86vh;
  margin: 0;
  opacity: 1;
  pointer-events: auto;
  transform: translate(-50%, -50%);
  color: var(--s2s-color-text);
}
.sync-result-dialog::backdrop {
  background: color-mix(in srgb, #000 60%, transparent);
  backdrop-filter: blur(3px);
}
.sync-result-dialog:modal {
  overscroll-behavior: contain;
}
.sync-result-dialog .modal-head h1 {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
  color: var(--s2s-color-text);
}
.sync-result-dialog .modal-body {
  color: var(--s2s-color-text);
}
.sync-status {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 4px 0 12px;
  color: var(--s2s-color-text);
}
.sync-status.failed,
.sync-status.empty {
  color: var(--s2s-color-muted);
}
.sync-error {
  color: var(--s2s-color-danger);
  border-color: color-mix(in srgb, var(--s2s-color-danger) 35%, transparent);
  background: color-mix(in srgb, var(--s2s-color-danger) 8%, transparent);
}
.sync-kpis {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 8px;
  margin-bottom: 14px;
}
.sync-kpi {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 8px 10px;
  border: 1px solid var(--s2s-color-border);
  border-radius: var(--s2s-radius-sm);
  background: var(--s2s-color-surface-2);
}
.sync-kpi b {
  font-size: 18px;
  color: var(--s2s-color-text);
}
.kpi-label {
  font-size: 11.5px;
  color: var(--s2s-color-muted);
}
.sync-result-dialog h3 {
  margin: 14px 0 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--s2s-color-text);
}
.sync-result-dialog :is(.nowrap-tbl td, .nowrap-tbl th) {
  white-space: nowrap;
  padding: 6px 8px;
  color: var(--s2s-color-text);
}
.sync-result-dialog .muted {
  color: var(--s2s-color-muted);
}
.sync-result-dialog .error-text {
  color: var(--s2s-color-danger);
}
.empty-cell {
  color: var(--s2s-color-muted);
  text-align: center;
  padding: 14px !important;
}
@media (max-width: 760px) {
  .sync-kpis {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
