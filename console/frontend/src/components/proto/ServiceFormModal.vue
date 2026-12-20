<template>
  <PModal :open="open" :title="mode === 'create' ? t('services.form.titleCreate') : t('services.form.titleEdit')" @close="emit('close')">
    <p class="fhint">{{ t('services.form.testHint') }}</p>

    <div class="field">
      <label>{{ t('services.form.serviceId') }}</label>
      <input v-model="form.serviceId" data-field="serviceId" class="fin mono" :disabled="mode === 'edit'" />
      <div class="fhint">{{ t('services.form.serviceIdHint') }}</div>
    </div>

    <!-- 编辑态只读审计字段：serviceKey / source / createdAt / updatedAt -->
    <div v-if="mode === 'edit'" class="grid g2 audit-grid">
      <div class="field">
        <label>{{ t('services.form.serviceKey') }}</label>
        <input :value="form.serviceKey || form.serviceId" data-field="serviceKey" class="fin mono" readonly />
        <div class="fhint">{{ t('services.form.serviceKeyHint') }}</div>
      </div>
      <div class="field">
        <label>{{ t('services.form.source') }}</label>
        <input :value="sourceText" data-field="source" class="fin" readonly />
      </div>
      <div class="field">
        <label>{{ t('services.form.createdAt') }}</label>
        <input :value="form.createdAt || '—'" data-field="createdAt" class="fin mono" readonly />
      </div>
      <div class="field">
        <label>{{ t('services.form.updatedAt') }}</label>
        <input :value="form.updatedAt || '—'" data-field="updatedAt" class="fin mono" readonly />
      </div>
    </div>

    <div class="grid g2" style="gap: 12px">
      <div class="field">
        <label>{{ t('services.form.machine') }}</label>
        <select v-model="form.machineId" data-field="machine" class="fin">
          <option value="">{{ t('services.form.noMachine') }}</option>
          <option v-for="m in machines" :key="m.machineId" :value="m.machineId">{{ m.machineId }}</option>
        </select>
      </div>
      <div class="field">
        <label>{{ t('services.form.kind') }}</label>
        <select v-model="form.kind" data-field="kind" class="fin" @change="onKindChange">
          <option v-for="k in kinds" :key="k" :value="k">{{ t(`services.kind.${k}`) }}</option>
        </select>
      </div>
    </div>

    <div class="field">
      <label>{{ t('services.form.endpoint') }}</label>
      <input
        v-model="form.endpoint"
        data-field="endpoint"
        class="fin mono"
        :placeholder="t('services.form.endpointPlaceholder')"
        spellcheck="false"
      />
      <div class="fhint">{{ t('services.form.endpointHint') }}</div>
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
            <input v-model="form.model" data-field="model" class="fin" list="svc-model-options" />
            <datalist id="svc-model-options">
              <option v-for="opt in modelOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
            </datalist>
          </div>
          <div>
            <div class="k">{{ t('services.form.port') }}</div>
            <input v-model="form.portText" data-field="port" class="fin mono" inputmode="numeric" placeholder="1-65535" />
          </div>
        </div>
        <div v-if="mode === 'edit' && service?.modelName" class="fhint" data-field="modelName" style="margin-top: 6px">
          {{ t('services.form.modelName') }}: <span class="mono">{{ service.modelName }}</span>
        </div>
        <div class="fhint" style="margin-top: 6px">{{ t('services.form.modelHint') }}</div>
        <div class="fhint">{{ t('services.form.portHint') }}</div>
      </div>
    </div>

    <!-- 所选机器 workload 只读摘要：按 machineId+port 匹配，兼容 publicAddr/listenAddr/healthPath/vramGb -->
    <div class="field" data-region="workload" style="margin-top: 12px">
      <label>{{ t('services.form.workloadTitle') }}</label>
      <div v-if="workloadView" class="wl-summary">
        <span class="tag" :class="sourceTagClass(workloadView.kind)">{{ workloadView.kind || form.kind }}</span>
        <span class="mono wl-item">{{ t('services.form.workloadAddress') }}: {{ workloadView.address || '—' }}</span>
        <span class="mono wl-item">{{ t('services.form.workloadHealth') }}: {{ workloadView.healthPath || '—' }}</span>
        <span class="mono wl-item">
          {{ t('services.form.workloadVram') }}: {{ workloadView.vramGb == null ? '—' : `${workloadView.vramGb} GB` }}
        </span>
      </div>
      <div v-else class="fhint">{{ t('services.form.workloadEmpty') }}</div>
    </div>

    <!-- regInfo 高级 JSON 编辑：保存时解析，绝不写入 probeKey/vramGb -->
    <div class="field" style="margin-top: 12px">
      <label>{{ t('services.form.regInfo') }}</label>
      <textarea
        v-model="form.regInfoText"
        data-field="regInfo"
        class="fin mono reginfo-area"
        rows="5"
        spellcheck="false"
      ></textarea>
      <div v-if="regParseError" class="reg-err" data-error="regInfo">
        {{ t('services.form.regInfoParseError', { error: regParseError }) }}
      </div>
      <div class="fhint">{{ t('services.form.regInfoHint') }}</div>
    </div>

    <div v-if="verifyState !== 'idle'" class="test-steps">
      <div v-for="(step, i) in steps" :key="step" class="tstep" :class="stepClass(i)">
        <span class="tdot"></span>
        <span>{{ t(step, { machine: form.machineId || '—' }) }}</span>
        <span class="tstat">{{ stepStat(i) }}</span>
      </div>
    </div>
    <div v-if="verifyState === 'ok'" class="test-note-ok">{{ t('services.test.pass', { id: form.serviceId }) }}</div>
    <div v-if="verifyState === 'fail'" class="test-note-bad">
      <span>{{ t('services.test.failed', { machine: form.machineId || '—', id: form.serviceId }) }}</span>
      <button type="button" class="btn" data-act="retry-verify" :disabled="busy" style="margin-left: 8px" @click="verifyAndSave">
        {{ t('services.test.run') }}
      </button>
    </div>
    <div class="ferr" :class="{ show: !!errorKey }">
      {{ errorKey ? t(errorKey, { kind: t(`services.kind.${form.kind}`), port: form.portText, error: regParseError }) : '' }}
    </div>

    <div class="rowline" style="margin-top: 14px">
      <button type="button" class="btn" :disabled="busy" @click="emit('close')">{{ t('services.cancel') }}</button>
      <span class="spacer"></span>
      <button type="button" class="btn" data-act="save" :disabled="busy" @click="saveOnly">
        {{ busy ? t('services.form.saveInProgress') : t('services.form.saveDirect') }}
      </button>
      <button type="button" class="btn primary" data-act="verify-and-save" :disabled="busy" @click="verifyAndSave">
        {{ t('services.form.verifySave') }}
      </button>
    </div>
  </PModal>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import PModal from './PModal.vue'
import { useServicesStore } from '@/stores/services'
import { useModelsStore } from '@/stores/models'
import type { ServiceRow } from '@/api/services'
import type { MachineRow } from '@/views/machines.viewmodel'
import {
  SERVICE_KIND_VALUES,
  enginesForKind,
  findWorkload,
  parsePortText,
  parseRegInfoText,
  sanitizeRegInfo,
  sourceTagClass,
  validateServiceForm,
  workloadSummary,
  type ServiceFormState
} from '@/views/services.viewmodel'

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
const modelsStore = useModelsStore()

const kinds = SERVICE_KIND_VALUES
const steps = ['services.test.step1', 'services.test.step2', 'services.test.step3']
const verifyState = ref<'idle' | 'running' | 'ok' | 'fail'>('idle')
const errorKey = ref('')
const regParseError = ref('')
const busy = ref(false)

const form = reactive<ServiceFormState>({
  serviceId: '',
  machineId: '',
  kind: 'pipeline',
  engine: '',
  model: '',
  portText: '',
  endpoint: '',
  regInfoText: '{}',
  enabled: true,
  serviceKey: '',
  source: '',
  createdAt: null,
  updatedAt: null
})

const engineOptions = computed(() => enginesForKind(form.kind))

const modelOptions = computed(() =>
  modelsStore.rows.map((model) => ({ value: model.modelId, label: model.name ? `${model.modelId} · ${model.name}` : model.modelId }))
)

const selectedMachine = computed(() => props.machines.find((machine) => machine.machineId === form.machineId) ?? null)
const matchedWorkload = computed(() =>
  findWorkload(selectedMachine.value, parsePortText(form.portText) ?? null, form.kind)
)
const workloadView = computed(() => workloadSummary(matchedWorkload.value))

const sourceText = computed(() => {
  const source = (form.source || '').trim()
  if (!source) return '—'
  const known = ['manual', 'agent', 'seed']
  return known.includes(source) ? t(`services.source.${source}`) : source
})

function onKindChange(): void {
  const options = engineOptions.value
  if (!options.includes(form.engine)) form.engine = options[0] ?? ''
}

watch(
  () => [props.open, props.service] as const,
  () => {
    if (!props.open) return
    const row = props.service
    // 回填时同样剥离受保护键：绝不从 regInfo.vramGb/probeKey 回填表单。
    const safeRegInfo = sanitizeRegInfo(row?.regInfo ?? {})
    form.serviceId = row?.serviceId ?? ''
    form.serviceKey = row?.serviceKey ?? row?.serviceId ?? ''
    form.source = row?.source ?? ''
    form.createdAt = row?.createdAt ?? null
    form.updatedAt = row?.updatedAt ?? null
    form.machineId = row?.machineId ?? props.machines[0]?.machineId ?? ''
    form.kind = row?.kind ?? 'pipeline'
    form.engine = row?.engine ?? engineOptions.value[0] ?? ''
    // 模型字段只回填 modelCardId（部署关联）；modelName 是只读原始名，不写入提交字段。
    form.model = row?.modelCardId ?? ''
    form.portText = row?.port == null ? '' : String(row.port)
    form.endpoint = row?.endpoint ?? ''
    form.regInfoText = JSON.stringify(safeRegInfo, null, 2)
    form.enabled = row?.state !== 'draining'
    verifyState.value = 'idle'
    errorKey.value = ''
    regParseError.value = ''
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

/** 本地校验 + regInfo 解析错误联动；不通过时不保存、不验证。 */
function validate(): boolean {
  const parsed = parseRegInfoText(form.regInfoText)
  regParseError.value = parsed.ok ? '' : parsed.error
  errorKey.value = validateServiceForm(form, props.rows, props.mode === 'edit' ? form.serviceId : '')
  return !errorKey.value
}

/** 由当前表单构造健康检查目标（与已保存内容一致；endpoint 显式传递）。 */
function verifyTargetFromForm() {
  const port = parsePortText(form.portText)
  return {
    serviceId: form.serviceId.trim(),
    machineId: form.machineId,
    kind: form.kind,
    port: port === undefined ? null : port,
    endpoint: form.endpoint.trim()
  }
}

/** 直接保存：不触发验证，成功后关闭。 */
async function saveOnly(): Promise<void> {
  if (busy.value || !validate()) return
  busy.value = true
  try {
    const saved = await store.save({ ...form }, props.mode)
    if (!saved) {
      errorKey.value = 'services.validation.saveFailed'
      return
    }
    emit('saved')
    emit('close')
  } finally {
    busy.value = false
  }
}

/**
 * 验证并保存：先持久化台账，再发 health_check。
 * 验证失败不回滚保存结果、不阻断已保存状态；仅展示失败回执与重试入口。
 */
async function verifyAndSave(): Promise<void> {
  if (busy.value || !validate()) return
  busy.value = true
  verifyState.value = 'running'
  try {
    const saved = await store.save({ ...form }, props.mode)
    if (!saved) {
      errorKey.value = 'services.validation.saveFailed'
      verifyState.value = 'idle'
      return
    }
    emit('saved')
    const ok = await store.verifyOne(verifyTargetFromForm())
    verifyState.value = ok ? 'ok' : 'fail'
    if (ok) emit('close')
  } finally {
    busy.value = false
  }
}
</script>

<style scoped>
.audit-grid {
  margin-top: 12px;
}

.reginfo-area {
  resize: vertical;
  min-height: 96px;
  font-size: 12px;
  line-height: 1.5;
}

.reg-err {
  margin-top: 6px;
  color: var(--s2s-color-danger);
  font-size: 12px;
}

.wl-summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
  margin-top: 6px;
  padding: 8px 10px;
  border: 1px solid var(--s2s-color-border);
  border-radius: var(--s2s-radius-md);
  background: var(--s2s-color-surface-2);
}

.wl-item {
  font-size: 12px;
  opacity: 0.85;
}
</style>
