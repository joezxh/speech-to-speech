<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import type { BackendCreatePayload, BackendRow, BackendUpdatePayload } from '@/api/models'
import { useToast } from '@/composables/useToast'
import { useModelsStore } from '@/stores/models'
import './tabCommon.css'

const { t } = useI18n()
const { toast } = useToast()
const store = useModelsStore()

const kind = ref('all')
const showForm = ref(false)
const editingKey = ref('')
const isUserOwned = ref(false)
const formError = ref('')
const initial = ref<Record<string, unknown>>({})
const form = ref({
  backendKey: '', kind: 'llm', displayName: '', status: 'implemented', configPrefix: '', vramMb: null as number | null,
  description: '', capabilities: '{}', paramSchema: '{}', docUrl: '', notes: ''
})

const SYNC_FIELDS = ['kind', 'configPrefix', 'vramMb', 'capabilities', 'paramSchema']
const filtered = computed(() => store.backends.filter((b) => kind.value === 'all' || b.kind === kind.value))
const refsOf = (key: string) => (store.rows || []).filter((row) => row.backendName === key).length

function openCreate() {
  editingKey.value = ''
  isUserOwned.value = true
  initial.value = {}
  form.value = {
    backendKey: '', kind: 'llm', displayName: '', status: 'implemented', configPrefix: '', vramMb: null,
    description: '', capabilities: '{}', paramSchema: '{}', docUrl: '', notes: ''
  }
  formError.value = ''
  showForm.value = true
}

function openEdit(row: BackendRow) {
  editingKey.value = row.backendKey
  isUserOwned.value = row.source === 'user'
  form.value = {
    backendKey: row.backendKey, kind: row.kind, displayName: row.displayName || '', status: row.status,
    configPrefix: row.configPrefix || '', vramMb: row.vramMb,
    description: row.description || '', capabilities: JSON.stringify(row.capabilities || {}, null, 2),
    paramSchema: JSON.stringify(row.paramSchema || {}, null, 2), docUrl: row.docUrl || '', notes: row.notes || ''
  }
  initial.value = { ...form.value }
  formError.value = ''
  showForm.value = true
}

function parseJson(text: string, field: string): Record<string, unknown> | null {
  try {
    const parsed = JSON.parse(text || '{}')
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('not object')
    return parsed as Record<string, unknown>
  } catch {
    formError.value = t('backend.badJson', { field })
    return null
  }
}

function changedPayload(): BackendUpdatePayload | null {
  const payload: Record<string, unknown> = {}
  const fields = ['displayName', 'status', 'description', 'docUrl', 'notes', ...(isUserOwned.value ? SYNC_FIELDS : [])]
  for (const field of fields) {
    if (form.value[field as keyof typeof form.value] !== initial.value[field]) {
      payload[field] = form.value[field as keyof typeof form.value]
    }
  }
  if (isUserOwned.value) {
    const caps = parseJson(form.value.capabilities, 'capabilities')
    const schema = parseJson(form.value.paramSchema, 'paramSchema')
    if (!caps || !schema) return null
    if (caps && JSON.stringify(caps) !== initial.value.capabilities) payload.capabilities = caps
    if (schema && JSON.stringify(schema) !== initial.value.paramSchema) payload.paramSchema = schema
  }
  return payload as BackendUpdatePayload
}

async function save() {
  if (!editingKey.value && !form.value.backendKey.trim()) {
    formError.value = t('err.required')
    return
  }
  formError.value = ''
  let ok: unknown
  if (editingKey.value) {
    const payload = changedPayload()
    if (!payload) return
    ok = await store.updateBackend(editingKey.value, payload)
  } else {
    const caps = parseJson(form.value.capabilities, 'capabilities')
    const schema = parseJson(form.value.paramSchema, 'paramSchema')
    if (!caps || !schema) return
    const payload: BackendCreatePayload = {
      backendName: form.value.backendKey.trim(), kind: form.value.kind as BackendCreatePayload['kind'],
      displayName: form.value.displayName, status: form.value.status, configPrefix: form.value.configPrefix,
      vramMb: form.value.vramMb, description: form.value.description, docUrl: form.value.docUrl || null,
      notes: form.value.notes, capabilities: caps, paramSchema: schema
    }
    ok = await store.createBackend(payload)
  }
  if (!ok) {
    formError.value = store.error || t('err.required')
    return
  }
  toast(editingKey.value ? t('backend.updated') : t('backend.created'))
  showForm.value = false
}

function remove(row: BackendRow) {
  const count = refsOf(row.backendKey)
  if (count) {
    toast(t('backend.referenced', { count }), 'error')
    return
  }
  store.removeBackend(row.backendKey).then((ok) => {
    toast(ok ? t('backend.deleted') : store.error || t('err.required'), ok ? 'success' : 'error')
  })
}
</script>

<template>
  <div>
    <div class="mt-row" style="justify-content: flex-end; margin-bottom: 10px">
      <button class="mt-btn primary" data-action="create-backend" @click="openCreate">＋ {{ t('backend.create') }}</button>
    </div>
    <div class="mt-chips">
      <button v-for="item in ['all', 'stt', 'llm', 'tts', 'vad']" :key="item" class="mt-chip" :class="{ active: kind === item }" @click="kind = item">
        {{ item === 'all' ? t('all') : item.toUpperCase() }} ({{ item === 'all' ? store.backends.length : store.backends.filter((b) => b.kind === item).length }})
      </button>
    </div>
    <div class="mt-tscroll">
      <table class="mt-tbl">
        <thead>
          <tr>
            <th>{{ t('backend.fields.backendKey') }}</th><th>{{ t('backend.fields.display') }}</th>
            <th>{{ t('backend.fields.kind') }}</th><th>{{ t('backend.fields.status') }}</th>
            <th class="mt-num">{{ t('backend.fields.vramMb') }}</th><th class="mt-num">{{ t('backend.fields.params') }}</th>
            <th>{{ t('backend.fields.source') }}</th><th>{{ t('backend.fields.syncedAt') }}</th><th>{{ t('actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in filtered" :key="row.backendKey">
            <td class="mt-mono">{{ row.backendKey }}</td>
            <td>{{ row.displayName || '—' }}</td>
            <td><span class="mt-tag ok">{{ (row.kind || '').toUpperCase() }}</span></td>
            <td>{{ row.status }}</td>
            <td class="mt-num mt-mono">{{ row.vramMb ?? '—' }}</td>
            <td class="mt-num mt-mono">{{ Object.keys(row.paramSchema || {}).length }}</td>
            <td><span class="mt-tag" :class="row.source === 'user' ? 'ok' : ''">{{ row.source }}</span></td>
            <td class="mt-faint">{{ row.syncedAt || '—' }}</td>
            <td>
              <button class="mt-btn" data-action="edit-backend" @click="openEdit(row)">{{ t('common.edit') }}</button>
              <button class="mt-btn danger" data-action="delete-backend" @click="remove(row)">{{ t('common.delete') }}</button>
            </td>
          </tr>
          <tr v-if="!filtered.length"><td colspan="9" class="mt-faint">{{ t('tplmgr.empty') }}</td></tr>
        </tbody>
      </table>
    </div>
    <p class="mt-note">🔒 {{ t('backend.readonly') }}</p>

    <dialog class="mt-dialog wide" :open="showForm" @close="showForm = false">
      <div class="mt-head"><h3>{{ editingKey ? t('backend.edit') : t('backend.create') }}</h3>
        <button class="mt-btn" data-action="close-form" @click="showForm = false">✕</button></div>
      <div class="mt-body">
        <div class="mt-band">{{ isUserOwned ? t('backend.userOwned') : t('backend.readonly') }}</div>
        <div class="mt-grid">
          <label class="mt-field"><span>{{ t('backend.fields.backendKey') }}<em>*</em></span>
            <input v-model="form.backendKey" data-field="backendKey" :disabled="!!editingKey" /></label>
          <label class="mt-field"><span>{{ t('backend.fields.kind') }}<em>*</em></span>
            <select v-model="form.kind" data-field="kind" :disabled="!!editingKey && !isUserOwned">
              <option v-for="item in ['stt', 'llm', 'tts', 'vad']" :key="item" :value="item">{{ item.toUpperCase() }}</option>
            </select></label>
          <label class="mt-field"><span>{{ t('backend.fields.display') }}</span>
            <input v-model="form.displayName" data-field="displayName" /></label>
          <label class="mt-field"><span>{{ t('backend.fields.status') }}</span>
            <select v-model="form.status" data-field="status">
              <option v-for="item in ['implemented', 'planned', 'deprecated']" :key="item" :value="item">{{ item }}</option>
            </select></label>
          <label class="mt-field"><span>{{ t('backend.fields.configPrefix') }}</span>
            <input v-model="form.configPrefix" data-field="configPrefix" :disabled="!!editingKey && !isUserOwned" /></label>
          <label class="mt-field"><span>{{ t('backend.fields.vramMb') }}</span>
            <input v-model.number="form.vramMb" data-field="vramMb" type="number" min="0" :disabled="!!editingKey && !isUserOwned" /></label>
          <label class="mt-field wide"><span>{{ t('backend.fields.description') }}</span>
            <input v-model="form.description" data-field="description" /></label>
          <label class="mt-field wide"><span>{{ t('backend.fields.capabilities') }}</span>
            <textarea v-model="form.capabilities" data-field="capabilities" rows="3" :disabled="!!editingKey && !isUserOwned" /></label>
          <label class="mt-field wide"><span>{{ t('backend.fields.paramSchema') }}</span>
            <textarea v-model="form.paramSchema" data-field="paramSchema" rows="6" :disabled="!!editingKey && !isUserOwned" /></label>
          <label class="mt-field"><span>{{ t('backend.fields.docUrl') }}</span>
            <input v-model="form.docUrl" data-field="docUrl" /></label>
          <label class="mt-field"><span>{{ t('backend.fields.notes') }}</span>
            <input v-model="form.notes" data-field="notes" /></label>
        </div>
        <div v-if="formError" class="mt-error">{{ formError }}</div>
      </div>
      <div class="mt-actions">
        <button class="mt-btn" @click="showForm = false">{{ t('common.cancel') }}</button>
        <button class="mt-btn primary" data-action="save-backend" @click="save">{{ t('common.save') }}</button>
      </div>
    </dialog>
  </div>
</template>
