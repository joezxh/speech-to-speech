<template>
  <PModal :open="open" :title="mode === 'create' ? t('services.form.titleCreate') : t('services.form.titleEdit')" @close="emit('close')">
    <p class="fhint">{{ t('services.form.testHint') }}</p>

    <div class="field">
      <label>{{ t('services.form.serviceId') }}</label>
      <input v-model="form.serviceId" data-field="serviceId" class="fin mono" :disabled="mode === 'edit'" />
      <div class="fhint">{{ t('services.form.serviceIdHint') }}</div>
    </div>
    <div class="grid g2" style="gap: 12px">
      <div class="field">
        <label>{{ t('services.form.machine') }}</label>
        <select v-model="form.machineId" data-field="machine" class="fin">
          <option v-for="m in machines" :key="m.machineId" :value="m.machineId">{{ m.machineId }}</option>
        </select>
      </div>
      <div class="field">
        <label>{{ t('services.form.kind') }}</label>
        <select v-model="form.kind" data-field="kind" class="fin">
          <option v-for="k in kinds" :key="k" :value="k">{{ t(`services.kind.${k}`) }}</option>
        </select>
      </div>
    </div>

    <div class="field">
      <label>{{ t('services.form.svcTitle') }}</label>
      <div class="fhint">{{ t('services.form.svcHint') }}</div>
      <div class="svcbox" style="margin-top: 8px">
        <div class="svcitem">
          <label class="cbr">
            <input type="checkbox" checked disabled />
            <span>{{ t('services.kind.pipeline') }}</span>
          </label>
          <div class="fhint">{{ t('services.form.locked') }}</div>
        </div>
      </div>
    </div>

    <div class="svcbox" style="margin-top: 8px">
      <div class="svcitem">
        <label class="cbr">
          <input v-model="form.enabled" type="checkbox" />
          <span>{{ t('services.form.enabled') }}</span>
        </label>
        <div class="svcgrid">
          <div>
            <div class="k">{{ t('services.form.engine') }}</div>
            <select v-model="form.engine" data-field="engine" class="fin">
              <option v-for="e in engineOptions" :key="e" :value="e">{{ e }}</option>
            </select>
          </div>
          <div>
            <div class="k">{{ t('services.form.model') }}</div>
            <input v-model="form.model" data-field="model" class="fin" />
          </div>
          <div>
            <div class="k">{{ t('services.form.port') }}</div>
            <input v-model="form.portText" data-field="port" class="fin mono" />
          </div>
          <div>
            <div class="k">{{ t('services.form.vram') }}</div>
            <input v-model.number="form.vram" data-field="vram" class="fin" type="number" step="0.1" min="0" />
          </div>
        </div>
      </div>
    </div>

    <div v-if="verifyState !== 'idle'" class="test-steps">
      <div v-for="(step, i) in steps" :key="step" class="tstep" :class="stepClass(i)">
        <span class="tdot"></span>
        <span>{{ t(step, { machine: form.machineId }) }}</span>
        <span class="tstat">{{ stepStat(i) }}</span>
      </div>
    </div>
    <div v-if="verifyState === 'ok'" class="test-note-ok">{{ t('services.test.pass', { id: form.serviceId }) }}</div>
    <div v-if="verifyState === 'fail'" class="test-note-bad">{{ t('services.test.failed', { machine: form.machineId, id: form.serviceId }) }}</div>
    <div class="ferr" :class="{ show: !!errorKey }">{{ errorKey ? t(errorKey, { kind: t(`services.kind.${form.kind}`), port: form.portText }) : '' }}</div>

    <div class="rowline" style="margin-top: 14px">
      <button type="button" class="btn" @click="emit('close')">{{ t('services.cancel') }}</button>
      <button v-if="verifyState === 'fail'" type="button" class="btn" data-act="retry-verify" @click="verifyState = 'idle'">
        {{ t('services.test.run') }}
      </button>
      <span class="spacer"></span>
      <button type="button" class="btn primary" data-act="verify-and-save" :disabled="busy || verifyState === 'fail'" @click="submit">
        {{ t('services.verify') }} · {{ t('services.save') }}
      </button>
    </div>
  </PModal>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import PModal from './PModal.vue'
import { useServicesStore } from '@/stores/services'
import type { ServiceRow } from '@/api/services'
import type { MachineRow } from '@/views/machines.viewmodel'
import { probeKeyFor, validateServiceForm, type ServiceFormState } from '@/views/services.viewmodel'

const props = defineProps<{
  open: boolean
  mode: 'create' | 'edit'
  service: ServiceRow | null
  machines: MachineRow[]
  rows: ServiceRow[]
}>()
const emit = defineEmits<{ (e: 'close'): void; (e: 'saved'): void }>()
const { t } = useI18n()
const store = useServicesStore()

const kinds = ['pipeline', 'llm', 'embed', 'jepa', 'video']
const enginePresets: Record<string, string[]> = {
  pipeline: ['speech-to-speech-pipeline'],
  llm: ['vllm', 'llama.cpp', 'gpustack'],
  embed: ['tei'],
  jepa: ['jepa-infer'],
  video: ['diffusers']
}
const steps = ['services.test.step1', 'services.test.step2', 'services.test.step3']
const verifyState = ref<'idle' | 'running' | 'ok' | 'fail'>('idle')
const errorKey = ref('')
const busy = ref(false)

const form = reactive<ServiceFormState>({
  serviceId: '', machineId: '', kind: 'pipeline', engine: '', model: '', portText: '', vram: 0, enabled: true
})

const engineOptions = computed(() => enginePresets[form.kind] || [])

watch(
  () => [props.open, props.service] as const,
  () => {
    if (!props.open) return
    const row = props.service
    form.serviceId = row?.serviceId ?? ''
    form.machineId = row?.machineId ?? props.machines[0]?.machineId ?? ''
    form.kind = row?.kind ?? 'pipeline'
    form.engine = row?.engine ?? enginePresets[form.kind]?.[0] ?? ''
    form.model = row?.modelCardId ?? ''
    form.portText = row?.port == null ? '' : String(row.port)
    form.vram = Number((row?.regInfo as { vramGb?: number } | undefined)?.vramGb ?? 0)
    form.enabled = row?.state !== 'draining'
    verifyState.value = 'idle'
    errorKey.value = ''
  },
  { immediate: true }
)

function stepClass(i: number): string {
  if (verifyState.value === 'idle') return ''
  if (verifyState.value === 'running') return i === 0 ? 'ok' : i === 1 ? 'running' : ''
  if (verifyState.value === 'ok') return 'ok'
  return i === 2 ? 'fail' : 'ok'
}

function stepStat(i: number): string {
  if (verifyState.value === 'idle') return ''
  if (verifyState.value === 'running') return i === 0 ? t('services.test.ok') : i === 1 ? t('services.test.running') : ''
  if (verifyState.value === 'ok') return t('services.test.ok')
  return i === 2 ? t('services.test.fail') : t('services.test.ok')
}

async function submit(): Promise<void> {
  errorKey.value = validateServiceForm(form, props.rows, props.mode === 'edit' ? form.serviceId : '')
  if (errorKey.value) return

  busy.value = true
  verifyState.value = 'running'
  try {
    const ok = await store.verifyOne(form.serviceId, form.machineId, form.kind, Number(form.portText))
    verifyState.value = ok ? 'ok' : 'fail'
    if (!ok) return
    const saved = await store.save(
      { ...form, regInfo: { vramGb: form.vram, probeKey: probeKeyFor(form.kind, Number(form.portText)) } },
      props.mode
    )
    if (saved) {
      emit('saved')
      emit('close')
    } else {
      errorKey.value = 'services.validation.saveFailed'
      verifyState.value = 'fail'
    }
  } finally {
    busy.value = false
  }
}
</script>
