<template>
  <a-drawer
    :open="open"
    :title="mode === 'create' ? t('deploy.catalog.add') : t('deploy.catalog.edit')"
    width="520"
    placement="right"
    :mask-closable="false"
    @close="emit('close')"
  >
    <div v-if="error" class="tip error" data-test="error">{{ error }}</div>

    <div class="group">
      <h4>{{ t('deploy.catalog.group.basic') }}</h4>
      <label>
        <span>{{ t('deploy.catalog.field.stage') }}</span>
        <input v-model.trim="form.stage" class="inp" data-test="field-stage" />
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.name') }}</span>
        <input v-model.trim="form.name" class="inp" data-test="field-name" />
      </label>
      <label v-if="showBackend">
        <span>{{ t('deploy.catalog.field.backend') }}</span>
        <select v-model="form.backend" class="inp" data-test="field-backend">
          <option :value="null">—</option>
          <option v-for="b in backendOptions" :key="b" :value="b">{{ b }}</option>
        </select>
      </label>
      <label v-else>
        <span>{{ t('deploy.catalog.field.env') }}</span>
        <input v-model.trim="form.env_name" class="inp" data-test="field-env_name" />
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.type') }}</span>
        <select v-model="form.param_type" class="inp" data-test="field-param_type">
          <option v-for="tp in PARAM_TYPES" :key="tp" :value="tp">{{ tp }}</option>
        </select>
      </label>
    </div>

    <div class="group">
      <h4>{{ t('deploy.catalog.group.constraint') }}</h4>
      <label>
        <span>{{ t('deploy.catalog.field.default') }}</span>
        <input v-model="form.default_value" class="inp" data-test="field-default_value" />
        <em class="hint">{{ t('deploy.catalog.defaultHint') }}</em>
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.choices') }}</span>
        <input v-model="choicesText" class="inp" data-test="field-choices" placeholder="a, b, c" />
      </label>
      <template v-if="source === 'console'">
        <label>
          <span>{{ t('deploy.catalog.field.minimum') }}</span>
          <input v-model.number="form.minimum" class="inp" data-test="field-minimum" />
        </label>
        <label>
          <span>{{ t('deploy.catalog.field.maximum') }}</span>
          <input v-model.number="form.maximum" class="inp" data-test="field-maximum" />
        </label>
      </template>
      <label class="row">
        <input v-model="form.is_required" type="checkbox" data-test="field-is_required" />
        <span>{{ t('deploy.catalog.field.required') }}</span>
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.sourcePriority') }}</span>
        <input v-model="priorityText" class="inp" data-test="field-source_priority" placeholder="db, env, default" />
      </label>
    </div>

    <div class="group">
      <h4>{{ t('deploy.catalog.group.semantic') }}</h4>
      <label>
        <span>{{ t('deploy.catalog.field.effect') }}</span>
        <select v-model="form.effect" class="inp" data-test="field-effect">
          <option v-for="ef in EFFECTS" :key="ef" :value="ef">{{ ef }}</option>
        </select>
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.exposure') }}</span>
        <select v-model="form.exposure" class="inp" data-test="field-exposure">
          <option v-for="ex in EXPOSURES" :key="ex" :value="ex">{{ ex }}</option>
        </select>
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.impact') }}</span>
        <input v-model="form.impact" class="inp" data-test="field-impact" />
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.changeCost') }}</span>
        <input v-model="form.change_cost" class="inp" data-test="field-change_cost" />
      </label>
      <label>
        <span>{{ t('deploy.catalog.field.risk') }}</span>
        <textarea v-model="form.risk" class="inp" rows="2" data-test="field-risk" />
      </label>
    </div>

    <div class="group">
      <h4>{{ t('deploy.catalog.group.provenance') }}</h4>
      <label>
        <span>{{ t('deploy.catalog.field.what') }}</span>
        <input v-model="form.what" class="inp" data-test="field-what" />
      </label>
      <template v-if="source === 'parameters'">
        <label>
          <span>{{ t('deploy.catalog.field.scope') }}</span>
          <select v-model="form.scope" class="inp" data-test="field-scope">
            <option v-for="sc in scopeOptions" :key="sc" :value="sc">{{ sc }}</option>
          </select>
          <em v-if="!form.scope" class="hint">默认与 stage 同名；引擎层可切换 global / model</em>
        </label>
        <label>
          <span>{{ t('deploy.catalog.field.anchor') }}</span>
          <input v-model="form.anchor" class="inp" data-test="field-anchor" />
        </label>
      </template>
      <label>
        <span>{{ t('deploy.catalog.field.sourceRef') }}</span>
        <input v-model="form.source_ref" class="inp" data-test="field-source_ref" />
      </label>
    </div>

    <template #footer>
      <div class="foot">
        <button class="btn" data-test="cancel" @click="emit('close')">
          {{ t('deploy.catalog.cancel') }}
        </button>
        <button class="btn primary" data-test="submit" @click="submit">
          {{ t('deploy.catalog.save') }}
        </button>
      </div>
    </template>
  </a-drawer>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { MetaCatalogSource } from '@/types/metaCatalog'

const PARAM_TYPES = ['string', 'integer', 'float', 'boolean', 'array', 'object', 'fixed', 'list']
const EFFECTS = ['startup', 'hot', 'both']
const EXPOSURES = ['basic', 'advanced', 'expert', 'ops']
const READONLY = ['id', 'key', 'catalog_version', 'generated_from', 'generated_at', 'created_at', 'updated_at', 'is_deleted', 'deleted_at']

// backend / scope 候选集：从 docs/scene/parameter-catalog.yaml 统计得出
const ENGINE_STAGES = ['vad', 'stt', 'llm', 'tts']
const BACKENDS_BY_STAGE: Record<string, string[]> = {
  vad: ['firered'],
  llm: ['chat-completions', 'responses-api', 'transformers'],
  stt: ['firered-asr2-aed', 'openai_compatible', 'parakeet-tdt', 'qwen3-asr'],
  tts: ['voxcpm2', 'openai_compatible', 'qwen3', 'firered-tts3', 'kokoro'],
}
// scope 候选：默认 scope=stage；部分 stage 额外有 global / model
const SCOPE_EXTRAS: Record<string, string[]> = {
  llm: ['global'],
  stt: ['global'],
  tts: ['global', 'model'],
  vad: ['global'],
}

const props = defineProps<{
  open: boolean
  mode: 'create' | 'edit'
  source: MetaCatalogSource
  initial?: Record<string, unknown>
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'submit', payload: Record<string, unknown>): void
}>()

const { t } = useI18n()

const form = reactive<Record<string, any>>({})
const choicesText = ref('')
const priorityText = ref('')
const error = ref('')

// backend 候选集：仅引擎层 stage 有
const backendOptions = computed<string[]>(() => BACKENDS_BY_STAGE[form.stage] ?? [])
const showBackend = computed(
  () => props.source === 'parameters' && ENGINE_STAGES.includes(form.stage),
)
// scope 候选：默认 scope = 当前 stage，引擎层 stage 额外有 global / model
const scopeOptions = computed<string[]>(() => {
  const stage = form.stage
  if (!stage) return []
  const extras = SCOPE_EXTRAS[stage] ?? []
  return [stage, ...extras]
})

function reset() {
  Object.keys(form).forEach((key) => delete form[key])
  const seed = props.initial ?? {}
  for (const [key, value] of Object.entries(seed)) {
    if (!READONLY.includes(key)) form[key] = value
  }
  form.param_type ??= 'string'
  form.effect ??= 'hot'
  form.exposure ??= 'basic'
  form.is_required ??= false
  form.choices_json ??= []
  form.source_priority ??= []
  if (props.source === 'console') {
    form.env_name ??= ''
    form.minimum ??= null
    form.maximum ??= null
  } else {
    form.backend ??= null
    form.scope ??= form.stage || ''
    form.anchor ??= ''
  }
  choicesText.value = (form.choices_json as unknown[]).join(', ')
  priorityText.value = (form.source_priority as string[]).join(', ')
  error.value = ''
}

watch(() => [props.open, props.mode, props.source, props.initial], reset, { immediate: true, deep: true })

// stage 切换时的联动：backend 不属于新候选则清空；scope 不属于新候选则自动派生成新 stage
watch(
  () => form.stage,
  (nextStage, prevStage) => {
    if (nextStage === prevStage) return
    if (props.source !== 'parameters') return
    const allowedBackends = BACKENDS_BY_STAGE[nextStage]
    if (allowedBackends && form.backend && !allowedBackends.includes(form.backend)) {
      form.backend = null
    }
    const allowedScopes = scopeOptions.value
    if (allowedScopes.length && form.scope && !allowedScopes.includes(form.scope)) {
      form.scope = nextStage
    } else if (allowedScopes.length && !form.scope) {
      form.scope = nextStage
    }
  },
)

function splitText(text: string): string[] {
  return text
    .split(',')
    .map((part) => part.trim())
    .filter(Boolean)
}

function submit() {
  error.value = ''
  if (!form.stage || !form.name) {
    error.value = `${t('deploy.catalog.field.stage')} / ${t('deploy.catalog.field.name')} 必填`
    return
  }
  if (props.source === 'console' && !form.env_name) {
    error.value = `${t('deploy.catalog.field.env')} 必填`
    return
  }
  if (form.minimum != null && form.maximum != null && Number(form.minimum) > Number(form.maximum)) {
    error.value = 'minimum 不得大于 maximum'
    return
  }

  const payload: Record<string, unknown> = {}
  for (const [key, value] of Object.entries(form)) {
    if (READONLY.includes(key)) continue
    payload[key] = value
  }
  payload.choices_json = splitText(choicesText.value)
  payload.source_priority = splitText(priorityText.value)
  if (props.source === 'console') {
    payload.minimum = form.minimum === '' ? null : form.minimum
    payload.maximum = form.maximum === '' ? null : form.maximum
  } else {
    payload.backend = form.backend === '' ? null : form.backend
  }
  emit('submit', payload)
}
</script>

<style scoped>
.group {
  margin-bottom: 18px;
}
.group h4 {
  margin: 0 0 8px;
  font-size: 12px;
  color: var(--muted, #8b93a7);
  font-weight: 600;
}
.group label {
  display: block;
  margin-bottom: 10px;
}
.group label > span {
  display: block;
  font-size: 12px;
  margin-bottom: 4px;
}
.group label.row {
  display: flex;
  align-items: center;
  gap: 6px;
}
.group label.row > span {
  margin: 0;
}
.inp {
  width: 100%;
  padding: 6px 8px;
  font-size: 13px;
  border: 1px solid var(--line, #2b3040);
  border-radius: 4px;
  background: transparent;
  color: inherit;
}
.hint {
  display: block;
  margin-top: 3px;
  font-size: 11px;
  font-style: normal;
  color: var(--muted, #8b93a7);
}
.tip.error {
  padding: 8px 10px;
  margin-bottom: 12px;
  border-radius: 4px;
  font-size: 12px;
  background: rgba(239, 68, 68, 0.12);
  color: #f87171;
}
.foot {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
.btn {
  padding: 6px 14px;
  font-size: 13px;
  border-radius: 4px;
  border: 1px solid var(--line, #2b3040);
  background: transparent;
  color: inherit;
  cursor: pointer;
}
.btn.primary {
  background: #3b82f6;
  border-color: #3b82f6;
  color: #fff;
}
</style>
