<template>
  <div class="draft-editor">
    <div class="draft-bar">
      <span class="muted">{{ t('machines.relation.draft.hint') }}</span>
      <span class="spacer"></span>
      <button type="button" class="btn sm" :disabled="saving || deploying" @click="saveDraft">
        {{ saving ? t('machines.relation.draft.saving') : t('machines.relation.action.saveDraft') }}
      </button>
      <input
        v-model="confirmWord"
        class="fin confirm"
        :placeholder="t('machines.relation.draft.confirm', { id: machineId })"
      />
      <button type="button" class="btn sm primary" :disabled="saving || deploying" @click="deploy">
        {{ deploying ? t('machines.relation.draft.deploying') : t('machines.relation.action.deployConfig') }}
      </button>
    </div>
    <div v-if="message" class="draft-msg" :class="failed ? 'bad' : 'ok'">{{ message }}</div>
    <table class="tbl">
      <thead>
        <tr>
          <th>{{ t('machines.relation.columns.pipeline') }}</th>
          <th>{{ t('machines.relation.field.expected') }}</th>
          <th>{{ t('machines.relation.field.actual') }}</th>
          <th>{{ t('machines.relation.field.draft') }}</th>
          <th>{{ t('machines.relation.configState.clean') }}</th>
          <th>{{ t('machines.relation.field.effect') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="param in params" :key="param.key">
          <td class="mono">{{ param.key }}</td>
          <td class="mono">{{ param.expected ?? '—' }}</td>
          <td class="mono muted">
            {{ param.actual ?? '—' }}
            <small v-if="param.actual !== null">({{ t('machines.relation.field.readOnly') }})</small>
          </td>
          <td><input v-model="edits[param.key]" class="fin draft-input" /></td>
          <td>
            <PBadge :kind="CONFIG_STATE_TONE[param.state]" :text="t(`machines.relation.configState.${param.state}`)" />
          </td>
          <td>
            <PBadge :kind="APPLY_MODE_TONE[param.applyMode]" :text="t(applyModeLabelKey(param.applyMode))" />
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import PBadge from '@/components/proto/PBadge.vue'
import { machineConfigApi } from '@/api/machineConfig'
import {
  APPLY_MODE_TONE,
  applyModeLabelKey,
  CONFIG_STATE_TONE,
  type RelationParam
} from '@/views/machines.viewmodel'

const props = defineProps<{ machineId: string; params: RelationParam[] }>()
const emit = defineEmits<{
  (e: 'changed'): void
  (e: 'error', message: string): void
}>()

const { t } = useI18n()
const edits = ref<Record<string, string>>({})
const confirmWord = ref('')
const saving = ref(false)
const deploying = ref(false)
const message = ref('')
const failed = ref(false)

watch(
  () => props.params,
  (rows) => {
    const next: Record<string, string> = {}
    for (const row of rows) next[row.key] = row.draft ?? row.expected ?? ''
    edits.value = next
  },
  { immediate: true, deep: true }
)

function errorText(caught: unknown): string {
  return caught instanceof Error ? caught.message : String(caught)
}

function report(text: string, bad: boolean): void {
  message.value = text
  failed.value = bad
  if (bad) emit('error', text)
}

async function saveDraft(): Promise<void> {
  saving.value = true
  message.value = ''
  try {
    const current = await machineConfigApi.draft(props.machineId)
    const patch: Record<string, string> = {}
    for (const [key, value] of Object.entries(edits.value)) {
      const original = props.params.find((row) => row.key === key)?.draft ?? ''
      if (String(value) !== String(original)) patch[key] = String(value)
    }
    if (!Object.keys(patch).length) {
      report(t('machines.relation.draft.noChanges'), false)
      return
    }
    await machineConfigApi.putDraft(props.machineId, patch, current.version)
    report(t('machines.relation.draft.saved'), false)
    emit('changed')
  } catch (caught) {
    report(errorText(caught), true)
  } finally {
    saving.value = false
  }
}

async function deploy(): Promise<void> {
  message.value = ''
  if (confirmWord.value.trim() !== props.machineId) {
    report(t('machines.relation.draft.confirmMismatch'), true)
    return
  }
  deploying.value = true
  try {
    await machineConfigApi.deploy(props.machineId, 'push', confirmWord.value.trim())
    report(t('machines.relation.draft.deployed'), false)
    emit('changed')
  } catch (caught) {
    report(errorText(caught), true)
  } finally {
    deploying.value = false
  }
}
</script>

<style scoped lang="less">
.draft-editor { display: flex; flex-direction: column; gap: 8px; }
.draft-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.confirm { min-width: 180px; }
.draft-input { width: 100%; min-width: 120px; }
.draft-msg { font-size: 11px; padding: 6px 8px; border-radius: 4px; }
.draft-msg.ok { color: var(--s2s-color-success); background: var(--s2s-color-surface-2); }
.draft-msg.bad { color: var(--s2s-color-danger); background: var(--s2s-color-surface-2); }
.spacer { flex: 1; }
.muted { color: var(--s2s-color-muted); }
</style>
