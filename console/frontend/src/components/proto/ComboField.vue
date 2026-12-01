<template>
  <div class="field combo-field" :class="{ invalid: Boolean(error) }">
    <label :for="fieldId">{{ label }}<span v-if="required" aria-hidden="true"> *</span></label>
    <input
      :id="fieldId"
      class="fin"
      type="text"
      :list="listId"
      :value="modelValue"
      :required="required"
      :maxlength="maxLength"
      :aria-invalid="error ? 'true' : 'false'"
      :aria-describedby="error ? errorId : hint ? hintId : undefined"
      autocomplete="off"
      autocapitalize="none"
      spellcheck="false"
      @input="onInput"
      @blur="emit('blur')"
    />
    <datalist :id="listId">
      <option v-for="option in options" :key="option" :value="option"></option>
    </datalist>
    <div v-if="hint" :id="hintId" class="fhint">{{ hint }}</div>
    <div v-if="error" :id="errorId" class="ferr visible">{{ error }}</div>
  </div>
</template>

<script lang="ts">
let comboSequence = 0
</script>

<script setup lang="ts">
const props = withDefaults(
  defineProps<{
    modelValue: string
    label: string
    options?: string[]
    hint?: string
    error?: string
    required?: boolean
    maxLength?: number
    inputId?: string
  }>(),
  { options: () => [], hint: '', error: '', required: false, maxLength: undefined, inputId: '' }
)

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
  (e: 'blur'): void
}>()

const uid = `combo-${++comboSequence}`
const fieldId = props.inputId || uid
const listId = `${fieldId}-options`
const hintId = `${fieldId}-hint`
const errorId = `${fieldId}-error`

function onInput(event: Event): void {
  emit('update:modelValue', (event.target as HTMLInputElement).value)
}
</script>

<style scoped>
.combo-field {
  min-width: 0;
  margin: 8px 0;
}
.combo-field label {
  margin-bottom: 4px;
}
.combo-field input.fin {
  font-size: 12.5px;
  padding: 5px 8px;
  min-height: 30px;
}
.combo-field .ferr.visible {
  display: block;
  margin-top: 4px;
  padding: 4px 8px;
  font-size: 11.5px;
}
.combo-field.invalid input.fin {
  border-color: var(--s2s-color-danger);
}
</style>
