<template>
  <a-modal
    :open="open"
    :title="t('pipelineManage.plm.dispatch.title')"
    :confirm-loading="busy"
    :ok-text="t('pipelineManage.plm.dispatch.confirm')"
    :cancel-text="t('common.cancel')"
    @cancel="emit('close')"
    @ok="onConfirm"
  >
    <p class="pd__desc">{{ t('pipelineManage.plm.dispatch.desc', { name: row?.name ?? '' }) }}</p>
    <div class="pd__steps">
      <span
        v-for="(step, index) in STEPS"
        :key="step"
        class="pd__step"
        :class="{ done: index < currentStep, active: index === currentStep }"
      >
        {{ index + 1 }}. {{ t(`pipelineManage.plm.dispatch.step.${step}`) }}
      </span>
    </div>
    <div class="pd__machines">
      <label v-for="over in overs" :key="over.machineId" class="pd__machine">
        <input v-model="selected" type="checkbox" :value="over.machineId" />
        <span class="mono">{{ over.machineId }}</span>
        <a-tag :color="SNAPSHOT_TAG[over.snapshotCompare]">
          {{ t(`pipelineManage.plm.snapshot.${over.snapshotCompare}`) }}
        </a-tag>
      </label>
      <p v-if="!overs.length" class="pd__empty">{{ t('pipelineManage.plm.empty.machines') }}</p>
    </div>
    <p v-if="error" class="pd__error">{{ error }}</p>
    <p class="pd__hint">{{ t('pipelineManage.plm.dispatch.hintFull') }}</p>
  </a-modal>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { machineConfigApi } from '@/api/machineConfig'
import type { MachinePipelineOverview } from '@/api/machines'
import type { PipelineRowVm, PipelineSnapshotState } from '@/views/pipeline-manage.viewmodel'

const props = defineProps<{
  open: boolean
  row: PipelineRowVm | null
  overs: MachinePipelineOverview[]
}>()
const emit = defineEmits<{
  (e: 'close'): void
  (e: 'deployed'): void
}>()

const { t } = useI18n()
const STEPS = ['deploy', 'agentPull', 'ack', 'report', 'driftRecheck'] as const
const SNAPSHOT_TAG: Record<PipelineSnapshotState, string> = {
  match: 'green', drift: 'orange', offline: 'red', unknown: 'default'
}

const selected = ref<string[]>([])
const busy = ref(false)
const currentStep = ref(-1)
const error = ref('')

watch(() => props.open, (open) => {
  if (!open) return
  selected.value = props.overs.map((o) => o.machineId)
  busy.value = false
  currentStep.value = -1
  error.value = ''
})

async function onConfirm(): Promise<void> {
  error.value = ''
  if (!selected.value.length) {
    error.value = t('pipelineManage.plm.dispatch.noMachine')
    return
  }
  busy.value = true
  currentStep.value = 0
  try {
    for (const machineId of selected.value) {
      await machineConfigApi.deploy(machineId, 'push', machineId)
    }
    // 命令已入队；后续 agent pull / ack / report 由 agent 异步回执，不伪装成功。
    currentStep.value = 1
    emit('deployed')
    emit('close')
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.pd__desc { font-size: 13px; color: var(--s2s-color-text); }
.pd__steps { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0 14px; }
.pd__step {
  font-size: 11px; padding: 4px 8px; border-radius: var(--s2s-radius-sm);
  border: 1px solid var(--s2s-color-border); color: var(--s2s-color-muted);
}
.pd__step.done { color: var(--s2s-color-success); border-color: var(--s2s-color-success); }
.pd__step.active { color: var(--s2s-color-accent); border-color: var(--s2s-color-accent); }
.pd__machines { display: flex; flex-direction: column; gap: 6px; }
.pd__machine { display: flex; align-items: center; gap: 8px; font-size: 12px; cursor: pointer; }
.pd__empty, .pd__hint { font-size: 11px; color: var(--s2s-color-muted); }
.pd__error { font-size: 12px; color: var(--s2s-color-danger); }
.mono { font-family: var(--s2s-font-mono); }
</style>
