<template>
  <div class="test-steps">
    <div class="rowline" style="padding: 8px 0">
      <label class="cbr">
        <input v-model="simulate" type="checkbox" />
        {{ t('machines.test.simulate') }}
      </label>
      <span class="spacer"></span>
      <button type="button" class="btn sm primary" :disabled="busy" @click="run">
        {{ t('machines.test.start') }}
      </button>
    </div>
    <div v-for="step in view" :key="step.key" class="tstep" :class="step.state">
      <span class="tdot"></span>
      <span>{{ step.label }}</span>
      <span class="tstat">
        {{ step.state === 'ok' ? t('machines.test.stepOk') : step.state === 'fail' ? t('machines.test.stepFail') : t('machines.test.stepRunning') }}
      </span>
    </div>
    <div v-if="registerCode" class="fhint">
      {{ t('machines.test.registerCode') }}: <span class="mono">{{ registerCode }}</span>
    </div>
    <div v-if="error" class="fhint">{{ error }}</div>

    <div v-if="summaryRows.length" class="test-diag">
      <div class="diag-title">{{ t('machines.test.diag.title') }}</div>
      <div v-for="row in summaryRows" :key="row.key" class="diag-row">
        <span>{{ row.label }}</span>
        <span class="mono">{{ row.value }}</span>
      </div>
      <div v-for="row in errorRows" :key="row.key" class="diag-err mono">
        {{ row.key }}: {{ row.value }}
      </div>
      <button type="button" class="btn sm" @click="emit('open-logs')">
        {{ t('machines.test.diag.logsAction') }}
      </button>
    </div>

    <div v-if="allOk" class="test-note-ok">{{ t('machines.test.ok') }}</div>
    <div v-else-if="finished" class="test-note-bad">{{ t('machines.test.bad') }}</div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import type { MachineTestResult } from '@/api/machines'
import { useMachineStore } from '@/stores/machine'
import {
  diagnosticErrors,
  diagnosticSummary,
  testStepsToView,
  type TestStepIn
} from '@/views/machines.viewmodel'

const props = defineProps<{ machineId: string; addr?: string }>()
const emit = defineEmits<{ 'open-logs': [] }>()
const { t } = useI18n()
const store = useMachineStore()

const simulate = ref(false)
const busy = ref(false)
const finished = ref(false)
const steps = ref<TestStepIn[]>([])
const registerCode = ref('')
const error = ref('')
const result = ref<MachineTestResult | null>(null)

const view = computed(() => testStepsToView(steps.value))
const allOk = computed(() => result.value?.ok === true)
const summaryRows = computed(() =>
  diagnosticSummary(result.value?.diagnostics ?? null).map((row) => ({
    ...row,
    label: t(`machines.test.diag.${row.key}`)
  }))
)
const errorRows = computed(() => diagnosticErrors(result.value?.diagnostics ?? null))

async function run(): Promise<void> {
  busy.value = true
  finished.value = false
  error.value = ''
  try {
    const next = await store.runMachineTest({
      machineId: props.machineId,
      simulate: simulate.value
    })
    result.value = next
    steps.value = next.steps
    registerCode.value = next.register_code ?? ''
    error.value = next.error ?? ''
    finished.value = true
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : String(caught)
    finished.value = true
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.test-diag {
  margin-top: 12px;
  padding: 8px 12px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: var(--surface-2);
}
.diag-title {
  font-size: 12.5px;
  color: var(--muted);
  margin-bottom: 6px;
}
.diag-row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 4px 0;
  font-size: 12.5px;
  border-bottom: 1px dashed var(--border);
}
.diag-row:last-of-type {
  border-bottom: 0;
}
.diag-err {
  margin-top: 6px;
  font-size: 11.5px;
  color: var(--danger);
}
.test-diag button {
  margin-top: 8px;
}
</style>
