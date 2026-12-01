<template>
  <dialog
    ref="dialogRef"
    class="modal collect-dialog"
    aria-labelledby="collect-title"
    closedby="any"
    @click="onDialogClick"
    @close="emit('cancel')"
  >
    <div class="modal-head">
      <h1 id="collect-title">{{ t('models.collect.title') }}</h1>
      <button class="x-btn" type="button" autofocus aria-label="Close" data-modal-close @click="close">✕</button>
    </div>
    <div class="modal-body">
      <p class="fhint" style="margin: 4px 0 12px">{{ t('models.collect.desc') }}</p>
      <div class="rowline">
        <span class="tag accent">{{ t('models.collect.cluster') }} · <b>{{ cluster || '—' }}</b></span>
        <span class="spacer"></span>
        <button class="btn sm" type="button" @click="selectAll">{{ t('models.collect.all') }}</button>
        <button class="btn sm" type="button" @click="clear">{{ t('models.collect.clear') }}</button>
      </div>

      <p v-if="!options.length" class="note">{{ t('models.collect.none') }}</p>
      <div v-else class="machine-list" role="group" :aria-label="t('models.collect.title')">
        <label v-for="option in options" :key="option.machineId" class="machine-item">
          <input v-model="selected" type="checkbox" :value="option.machineId" :disabled="!option.online" />
          <span class="mono machine-id">{{ option.machineId }}</span>
          <span class="muted item-label">{{ option.label }}</span>
          <span class="tag" :class="agentTagClass(agentStateOf(option.state))">
            {{ t(`models.agent.${agentStateOf(option.state)}`) }}
          </span>
        </label>
      </div>

      <p v-if="collectError" class="note collect-error" role="alert">
        {{ t('models.syncResult.error', { message: collectError }) }}
      </p>
      <p v-if="summary" class="note summary-note" role="status">
        {{
          t('models.collect.result', {
            ok: summary.ok,
            bad: summary.degraded.length,
            added: summary.added,
            changed: summary.changed
          })
        }}
      </p>
      <p v-if="summary?.degraded.length" class="note">
        {{ t('models.collect.degraded', { ids: summary.degraded.join(', ') }) }}
      </p>

      <div class="rowline" style="margin-top: 14px">
        <span class="muted">{{ t('models.collect.count', { n: selected.length }) }}</span>
        <span class="spacer"></span>
        <button class="btn" type="button" @click="close">{{ t('common.cancel') }}</button>
        <button class="btn primary" type="button" :disabled="busy || !selected.length" @click="start">
          {{ busy ? t('models.collect.busy') : t('models.collect.start') }}
        </button>
      </div>
    </div>
  </dialog>
</template>

<script setup lang="ts">
import { nextTick, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import type { SyncResult } from '@/api/models'
import { agentStateOf, agentTagClass, collectSummaryOf } from '@/views/models.viewmodel'
import type { CollectOption } from '@/views/models.viewmodel'

const props = defineProps<{ options: CollectOption[]; cluster: string; busy: boolean }>()
const emit = defineEmits<{
  (e: 'collect', machineIds: string[]): void
  (e: 'cancel'): void
}>()

const { t } = useI18n()
const dialogRef = ref<HTMLDialogElement | null>(null)
const selected = ref<string[]>([])
const summary = ref<ReturnType<typeof collectSummaryOf> | null>(null)
const collectError = ref('')

function show(): void {
  selected.value = props.options.filter((option) => option.online).map((option) => option.machineId)
  summary.value = null
  collectError.value = ''
  void nextTick(() => dialogRef.value?.showModal())
}

function setResult(result: SyncResult): void {
  collectError.value = ''
  summary.value = collectSummaryOf(result, selected.value)
}

function setError(message: string): void {
  collectError.value = message
}

function close(): void {
  dialogRef.value?.close()
}

function selectAll(): void {
  selected.value = props.options.filter((option) => option.online).map((option) => option.machineId)
}

function clear(): void {
  selected.value = []
}

function start(): void {
  if (!selected.value.length || props.busy) return
  emit('collect', [...selected.value])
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

defineExpose({ show, setResult, setError, close })
</script>

<style scoped>
.collect-dialog {
  position: fixed;
  inset: 50% auto auto 50%;
  width: min(720px, 94vw);
  max-height: 86vh;
  margin: 0;
  opacity: 1;
  pointer-events: auto;
  transform: translate(-50%, -50%);
  color: var(--s2s-color-text);
}
.collect-dialog .modal-head h1 {
  margin: 0;
  font-size: 15px;
  font-weight: 700;
}
.collect-dialog .modal-body {
  color: var(--s2s-color-text);
}
.machine-list {
  max-height: 320px;
  overflow-y: auto;
  border: 1px solid var(--s2s-color-border);
  border-radius: var(--s2s-radius-sm);
  background: var(--s2s-color-surface-2);
  margin-top: 10px;
}
.machine-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--s2s-color-border);
  color: var(--s2s-color-text);
  font-size: 12.5px;
  cursor: pointer;
}
.machine-item:last-child {
  border-bottom: 0;
}
.machine-item input {
  accent-color: var(--s2s-color-accent);
  width: auto;
}
.machine-item .machine-id {
  min-width: 120px;
}
.machine-item .item-label {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.collect-error {
  color: var(--s2s-color-danger);
  border-color: color-mix(in srgb, var(--s2s-color-danger) 35%, transparent);
  background: color-mix(in srgb, var(--s2s-color-danger) 8%, transparent);
}
.summary-note {
  color: var(--s2s-color-success);
  border-color: color-mix(in srgb, var(--s2s-color-success) 35%, transparent);
  background: color-mix(in srgb, var(--s2s-color-success) 8%, transparent);
}
</style>
