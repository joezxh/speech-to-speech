<template>
  <div class="sfield" :class="{ sw: field.type === 'switch', 'ta-wrap': field.type === 'textarea' }">
    <span v-if="field.type === 'switch'" class="f-lbl">{{ t(field.labelKey) }}</span>
    <label v-else :for="inputId">{{ t(field.labelKey) }}</label>

    <PSwitch
      v-if="field.type === 'switch'"
      :model-value="asBoolean"
      @update:model-value="emit('update:modelValue', $event)"
    />

    <template v-else>
      <textarea
        v-if="field.type === 'textarea'"
        :id="inputId"
        class="fin"
        rows="4"
        :value="asText"
        @input="emit('update:modelValue', ($event.target as HTMLTextAreaElement).value)"
      ></textarea>
      <div v-if="field.type === 'textarea'" class="counter">{{ asText.length }}</div>

      <select
        v-else-if="field.type === 'select'"
        :id="inputId"
        class="fin"
        :value="asText"
        @change="emit('update:modelValue', ($event.target as HTMLSelectElement).value)"
      >
        <option v-for="option in options" :key="option" :value="option">{{ option }}</option>
      </select>

      <input
        v-else-if="field.type === 'number'"
        :id="inputId"
        type="number"
        class="fin"
        :value="asNumber"
        :min="field.min ?? undefined"
        :max="field.max ?? undefined"
        :step="field.step ?? undefined"
        @input="emit('update:modelValue', Number(($event.target as HTMLInputElement).value))"
      />

      <input
        v-else
        :id="inputId"
        type="text"
        class="fin"
        :value="asText"
        @input="emit('update:modelValue', ($event.target as HTMLInputElement).value)"
      />
    </template>

    <div class="fhint">
      {{ t(field.hintKey) }}
      <span v-if="field.src" class="tpl-src">{{ field.src }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { FrontField, FrontSettingValue } from '@/api/settings'

import PSwitch from './PSwitch.vue'

const props = defineProps<{
  field: FrontField
  modelValue: FrontSettingValue
  voiceIds: string[]
}>()

const emit = defineEmits<{ (e: 'update:modelValue', value: FrontSettingValue): void }>()

const { t } = useI18n()

const inputId = computed(() => `set-${props.field.key}`)

const asText = computed(() =>
  props.modelValue === null || props.modelValue === undefined ? '' : String(props.modelValue)
)
const asNumber = computed(() => Number(props.modelValue ?? 0))
const asBoolean = computed(() => Boolean(props.modelValue))
const options = computed(() => {
  if (props.field.opts === 'voices') return props.voiceIds
  if (Array.isArray(props.field.opts)) return props.field.opts
  return []
})
</script>