<template>
  <form ref="formRef" class="model-edit-form" @submit.prevent="submit">
    <div class="model-edit-grid">
      <div class="field">
        <label :for="ids.name">{{ t('models.col.name') }}<span aria-hidden="true"> *</span></label>
        <input
          :id="ids.name"
          v-model="draft.name"
          class="fin"
          type="text"
          required
          maxlength="128"
          :aria-invalid="errors.name ? 'true' : 'false'"
          autocomplete="off"
          spellcheck="false"
        />
        <div v-if="errors.name" class="field-error">{{ t(errors.name) }}</div>
      </div>
      <div class="field">
        <label :for="ids.version">{{ t('common.version') }}</label>
        <input :id="ids.version" v-model="draft.version" class="fin" type="text" maxlength="64" autocomplete="off" />
      </div>

      <ComboField
        :model-value="draft.kind"
        :label="t('models.edit.primaryKind')"
        :input-id="ids.kind"
        :options="KIND_OPTIONS"
        :error="errors.kind ? t(errors.kind) : ''"
        required
        @update:model-value="setPrimaryKind($event)"
      />
      <div class="field wide kind-picker">
        <label :for="`${ids.kinds}-stt`">{{ t('models.col.kind') }}</label>
        <div class="kind-options">
          <label v-for="kind in KIND_OPTIONS" :key="kind" class="kind-option">
            <input
              :id="`${ids.kinds}-${kind}`"
              type="checkbox"
              :checked="draft.kinds.includes(kind)"
              @change="toggleKind(kind, ($event.target as HTMLInputElement).checked)"
            />
            <span>{{ t(`models.kind.${kind}`, kind) }}</span>
          </label>
        </div>
        <div class="fhint">{{ t('models.edit.kindsHint') }}</div>
      </div>
      <div class="field">
        <label :for="ids.backendName">{{ t('models.edit.backend') }}</label>
        <input
          :id="ids.backendName"
          class="fin readonly-input"
          type="text"
          :value="draft.backendName"
          readonly
          aria-readonly="true"
        />
        <div class="fhint">{{ t('models.edit.locked') }}</div>
      </div>

      <div class="field">
        <label :for="ids.provider">{{ t('models.col.provider') }}</label>
        <input :id="ids.provider" v-model="draft.provider" class="fin" type="text" maxlength="128" autocomplete="off" />
      </div>
      <div class="field">
        <label :for="ids.repoId">{{ t('models.col.repo') }}</label>
        <input :id="ids.repoId" v-model="draft.repoId" class="fin" type="text" maxlength="256" autocomplete="off" spellcheck="false" />
      </div>

      <ComboField
        :model-value="draft.weightFormat"
        :label="t('models.col.weight')"
        :input-id="ids.weightFormat"
        :options="WEIGHT_FORMAT_OPTIONS"
        @update:model-value="draft.weightFormat = $event"
      />
      <div class="field">
        <label :for="ids.minVramGb">{{ t('models.col.vram') }} (GB)</label>
        <input
          :id="ids.minVramGb"
          class="fin"
          type="number"
          min="0"
          step="0.1"
          :value="draft.minVramGb"
          :aria-invalid="errors.minVramGb ? 'true' : 'false'"
          @input="draft.minVramGb = ($event.target as HTMLInputElement).value"
        />
        <div v-if="errors.minVramGb" class="field-error">{{ t(errors.minVramGb) }}</div>
      </div>

      <ComboField
        :model-value="draft.license"
        :label="t('models.col.license')"
        :input-id="ids.license"
        :options="LICENSE_OPTIONS"
        @update:model-value="draft.license = $event"
      />
      <div class="field">
        <label :for="ids.status">{{ t('models.col.status') }}</label>
        <input
          :id="ids.status"
          class="fin readonly-input"
          type="text"
          :value="t(`models.status.${draft.status}`, draft.status)"
          readonly
          aria-readonly="true"
        />
        <div class="fhint">{{ t('models.edit.locked') }}</div>
      </div>
      <ComboField
        :model-value="draft.deployment"
        :label="t('models.col.deployment')"
        :input-id="ids.deployment"
        :options="DEPLOYMENT_OPTIONS"
        :hint="t('models.edit.hint')"
        @update:model-value="draft.deployment = $event"
      />

      <div class="field wide">
        <label :for="ids.modelNames">{{ t('models.col.modelNames') }}</label>
        <input
          :id="ids.modelNames"
          v-model="draft.modelNames"
          class="fin"
          type="text"
          maxlength="2048"
          autocomplete="off"
        />
        <div class="fhint">{{ t('models.edit.modelNamesHint') }}</div>
      </div>
      <div class="field wide">
        <label :for="ids.modelFileNames">{{ t('models.col.modelFileNames') }}</label>
        <input
          :id="ids.modelFileNames"
          v-model="draft.modelFileNames"
          class="fin"
          type="text"
          maxlength="512"
          autocomplete="off"
        />
        <div class="fhint">{{ t('models.edit.modelFileNamesHint') }}</div>
      </div>
      <div class="field wide">
        <label :for="ids.notes">{{ t('models.col.notes') }}</label>
        <textarea :id="ids.notes" v-model="draft.notes" class="fin" rows="3" maxlength="2048"></textarea>
      </div> 
      <template v-if="showDefaultVoices">
        <div class="field wide">
          <label :for="ids.defaultVoices">{{ t('models.edit.defaultVoices') }}</label>
          <textarea
            :id="ids.defaultVoices"
            v-model="draft.defaultVoices"
            class="fin"
            rows="2"
            maxlength="2048"
            :placeholder="t('models.edit.defaultVoicesPlaceholder')"
          ></textarea>
          <div class="fhint">{{ t('models.edit.defaultVoicesHint') }}</div>
        </div>
        <ComboField
          :model-value="draft.defaultVoiceLanguage"
          :label="t('models.edit.defaultVoiceLanguage')"
          :input-id="ids.defaultVoiceLanguage"
          :options="VOICE_LANGUAGE_OPTIONS"
          @update:model-value="draft.defaultVoiceLanguage = $event"
        />
      </template>
    </div>

    <div class="edit-actions">
      <button class="btn" type="button" :disabled="saving" data-modal-close @click="emit('cancel')">{{ t('common.cancel') }}</button>
      <button class="btn primary" type="submit" :disabled="saving">{{ saving ? t('models.edit.saving') : t('models.edit.save') }}</button>
    </div>
  </form>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import ComboField from './ComboField.vue'
import type { ModelCard, ModelMetaUpdatePayload } from '@/api/models'
import {
  DEPLOYMENT_OPTIONS,
  KIND_OPTIONS,
  LICENSE_OPTIONS,
  WEIGHT_FORMAT_OPTIONS,
  editDraftOf,
  metadataPayloadOf,
  validateEditDraft
} from '@/views/models.viewmodel'
import type { ModelEditDraft } from '@/views/models.viewmodel'

const props = defineProps<{ model: ModelCard; saving: boolean }>()
const emit = defineEmits<{
  (e: 'save', payload: ModelMetaUpdatePayload): void
  (e: 'cancel'): void
}>()

const { t } = useI18n()
const formRef = ref<HTMLFormElement | null>(null)
const draft = ref<ModelEditDraft>(editDraftOf(props.model))
const errors = ref<Partial<Record<keyof ModelEditDraft, string>>>({})

const ids: Record<keyof ModelEditDraft, string> = {
  name: 'model-edit-name',
  kind: 'model-edit-kind',
  kinds: 'model-edit-kinds',
  version: 'model-edit-version',
  provider: 'model-edit-provider',
  repoId: 'model-edit-repo',
  backendName: 'model-edit-backend',
  weightFormat: 'model-edit-weight',
  minVramGb: 'model-edit-vram',
  license: 'model-edit-license',
  status: 'model-edit-status',
  notes: 'model-edit-notes',
  modelNames: 'model-edit-models',
  modelFileNames: 'model-edit-file-names',
  deployment: 'model-edit-deployment',
  defaultVoices: 'model-edit-default-voices',
  defaultVoiceLanguage: 'model-edit-default-voice-language'
}

/** 只有语音模型才需要「默认音色」配置。 */
const showDefaultVoices = computed(
  () => draft.value.kind === 'tts' || draft.value.kinds.includes('tts')
)

const VOICE_LANGUAGE_OPTIONS = ['auto', 'zh', 'en', 'ja', 'ko']

watch(
  () => props.model.modelId,
  () => {
    draft.value = editDraftOf(props.model)
    errors.value = {}
  }
)

function setPrimaryKind(kind: string): void {
  draft.value.kind = kind
  if (kind && !draft.value.kinds.includes(kind)) draft.value.kinds = [kind, ...draft.value.kinds]
}

function toggleKind(kind: string, checked: boolean): void {
  draft.value.kinds = checked
    ? [...new Set([...draft.value.kinds, kind])]
    : draft.value.kinds.filter((item) => item !== kind)
}

function submit(): void {
  const form = formRef.value
  if (!form || !form.reportValidity()) return
  const found = validateEditDraft(draft.value)
  errors.value = found
  const first = Object.keys(found)[0] as keyof ModelEditDraft | undefined
  if (first) {
    document.getElementById(ids[first])?.focus()
    return
  }
  emit('save', metadataPayloadOf(draft.value))
}
</script>

<style scoped>
.model-edit-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 2px 14px;
}
.model-edit-grid > .wide {
  grid-column: 1 / -1;
}
.model-edit-grid .field {
  min-width: 0;
  margin: 6px 0;
}
.model-edit-grid .field label {
  font-size: 12px;
  margin-bottom: 4px;
}
.model-edit-grid input.fin,
.model-edit-grid textarea.fin {
  font-size: 12.5px;
  padding: 5px 8px;
  min-height: 30px;
}
.model-edit-grid textarea.fin {
  min-height: 54px;
  line-height: 1.5;
}
.model-edit-grid input.fin.readonly-input {
  color: var(--s2s-color-muted);
  background: var(--s2s-color-surface-2);
  cursor: default;
}
.kind-options {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 14px;
}
.kind-option {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-bottom: 0;
  color: var(--s2s-color-text);
  cursor: pointer;
}
.kind-option input {
  accent-color: var(--s2s-color-accent);
  cursor: pointer;
}
.field-error {
  color: var(--s2s-color-danger);
  font-size: 11.5px;
  margin-top: 4px;
}
.edit-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 12px;
}
@media (max-width: 760px) {
  .model-edit-grid {
    grid-template-columns: 1fr;
  }
  .model-edit-grid > .wide {
    grid-column: auto;
  }
}
</style>
