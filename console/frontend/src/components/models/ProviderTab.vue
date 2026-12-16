<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import type { Provider, ProviderCreatePayload, ProviderUpdatePayload } from '@/api/models'
import { useToast } from '@/composables/useToast'
import { useModelsStore } from '@/stores/models'
import { useModalDialog } from './useModalDialog'
import { usePagedRows } from './usePagedRows'
import ModelTablePager from './ModelTablePager.vue'
import './tabCommon.css'

const { t } = useI18n()
const { push: toast } = useToast()
const store = useModelsStore()

const kinds = ['self', 'openai', 'azure', 'bailian', 'anthropic', 'custom']
const showForm = ref(false)
const editingId = ref('')
const deleting = ref<Provider | null>(null)
const formDialog = useModalDialog(showForm)
const confirmDialog = useModalDialog(deleting)
const form = ref({ providerId: '', name: '', type: 'custom', baseUrl: '', timeoutSec: 30, apiKey: '', notes: '' })
const formError = ref('')
const counts = computed(() =>
  (store.rows || []).reduce<Record<string, number>>((map, row) => {
    if (row.providerId) map[row.providerId] = (map[row.providerId] || 0) + 1
    return map
  }, {})
)
const pager = usePagedRows(() => store.providers)

function openCreate() {
  editingId.value = ''
  form.value = { providerId: '', name: '', type: 'custom', baseUrl: '', timeoutSec: 30, apiKey: '', notes: '' }
  formError.value = ''
  showForm.value = true
}

function openEdit(provider: Provider) {
  editingId.value = provider.providerId
  form.value = {
    providerId: provider.providerId, name: provider.name, type: provider.type,
    baseUrl: provider.baseurl || '', timeoutSec: provider.timeoutSec ?? 30, apiKey: '', notes: provider.notes || ''
  }
  formError.value = ''
  showForm.value = true
}

async function save() {
  const id = form.value.providerId.trim()
  if (!id) {
    formError.value = t('models.err.required')
    return
  }
  const timeout = Number(form.value.timeoutSec)
  if (!Number.isFinite(timeout) || timeout < 0 || timeout > 600) {
    formError.value = t('models.err.vram')
    return
  }
  const fields = {
    name: form.value.name.trim() || id, type: form.value.type as ProviderCreatePayload['type'], baseurl: form.value.baseUrl.trim(),
    timeoutSec: timeout, notes: form.value.notes.trim()
  }
  const ok = editingId.value
    ? await store.updateProvider(editingId.value, fields as ProviderUpdatePayload)
    : await store.createProvider({ providerId: id, ...fields, apiKey: form.value.apiKey } as ProviderCreatePayload)
  if (!ok) {
    formError.value = store.error || t('models.provider.saveFailed')
    return
  }
  toast(editingId.value ? t('models.provider.updated') : t('models.provider.created'))
  showForm.value = false
}

async function remove() {
  const provider = deleting.value
  if (!provider) return
  const ok = await store.removeProvider(provider.providerId)
  if (ok) toast(t('models.provider.deleted'))
  else toast(store.error || t('models.provider.deleteFailed'), 'bad')
  deleting.value = null
}
</script>

<template>
  <div class="mt-card">
    <div class="mt-row" style="margin-bottom: 12px">
      <h3 style="margin: 0; font-size: 14px">{{ t('models.provider.label') }}</h3>
      <span class="mt-spacer" />
      <button class="mt-btn primary" data-action="create" @click="openCreate">＋ {{ t('models.provider.create') }}</button>
    </div>
    <div class="mt-tscroll">
      <table class="mt-tbl">
        <thead>
          <tr>
            <th>{{ t('models.provider.fields.providerId') }}</th>
            <th>{{ t('models.provider.fields.name') }}</th>
            <th>{{ t('models.provider.fields.type') }}</th>
            <th>{{ t('models.provider.fields.baseurl') }}</th>
            <th class="mt-num">{{ t('models.col.vram') }}</th>
            <th class="mt-num">{{ t('models.provider.label') }}</th>
            <th>{{ t('models.provider.fields.notes') }}</th>
            <th>{{ t('common.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="provider in pager.pagedRows.value" :key="provider.providerId">
            <td class="mt-mono">{{ provider.providerId }} <span v-if="provider.type === 'self'" class="mt-tag ok">self</span></td>
            <td>{{ provider.name || '—' }}</td>
            <td><span class="mt-tag" :class="provider.type === 'self' ? 'ok' : ''">{{ provider.type }}</span></td>
            <td class="mt-mono">{{ provider.baseurl || '—' }}</td>
            <td class="mt-num mt-mono">{{ provider.timeoutSec }}</td>
            <td class="mt-num mt-mono">{{ counts[provider.providerId] || 0 }}</td>
            <td class="mt-muted">{{ provider.notes || '—' }}</td>
            <td class="acts">
              <button class="mt-btn" data-action="edit" :disabled="provider.type === 'self'" @click="openEdit(provider)">{{ t('common.edit') }}</button>
              <button class="mt-btn danger" :disabled="provider.type === 'self'" @click="deleting = provider">{{ t('common.delete') }}</button>
            </td>
          </tr>
          <tr v-if="!store.providers.length"><td colspan="8" class="mt-faint">{{ t('models.empty') }}</td></tr>
        </tbody>
      </table>
    </div>
    <ModelTablePager
      :page="pager.page.value"
      :page-size="pager.pageSize.value"
      :total="store.providers.length"
      :total-pages="pager.totalPages.value"
      :from="pager.from.value"
      :to="pager.to.value"
      @update:page="pager.go"
    />
    <p class="mt-note">{{ t('models.provider.cannotDeleteSelf') }}</p>

    <dialog ref="formDialog" class="mt-dialog" @close="showForm = false">
      <div class="mt-head"><h3>{{ editingId ? t('models.provider.edit') : t('models.provider.create') }}</h3>
        <button class="mt-btn" @click="showForm = false">✕</button></div>
      <div class="mt-body">
        <div class="mt-grid">
          <label class="mt-field"><span>{{ t('models.provider.fields.providerId') }}<em>*</em></span>
            <input v-model="form.providerId" data-field="providerId" :disabled="!!editingId" maxlength="64" /></label>
          <label class="mt-field"><span>{{ t('models.provider.fields.name') }}</span>
            <input v-model="form.name" maxlength="128" /></label>
          <label class="mt-field"><span>{{ t('models.provider.fields.type') }}</span>
            <select v-model="form.type"><option v-for="kind in kinds" :key="kind" :value="kind">{{ kind }}</option></select></label>
          <label class="mt-field"><span>{{ t('models.provider.fields.timeoutSec') }}</span>
            <input v-model.number="form.timeoutSec" type="number" min="0" max="600" /></label>
          <label class="mt-field wide"><span>{{ t('models.provider.fields.baseurl') }}</span>
            <input v-model="form.baseUrl" /></label>
          <label class="mt-field wide"><span>{{ t('models.provider.fields.apikey') }}</span>
            <input v-model="form.apiKey" type="password" :placeholder="t('models.provider.fields.apikeyHint')" /></label>
          <label class="mt-field wide"><span>{{ t('models.provider.fields.notes') }}</span>
            <textarea v-model="form.notes" rows="2" maxlength="2048" /></label>
        </div>
        <div v-if="formError" class="mt-error">{{ formError }}</div>
      </div>
      <div class="mt-actions">
        <button class="mt-btn" @click="showForm = false">{{ t('common.cancel') }}</button>
        <button class="mt-btn primary" data-action="save" @click="save">{{ t('common.save') }}</button>
      </div>
    </dialog>

    <dialog ref="confirmDialog" class="mt-dialog" @close="deleting = null">
      <div class="mt-head"><h3>{{ t('models.provider.delete') }}</h3></div>
      <div class="mt-body">
        <p>{{ t('models.provider.deleteBody', { name: deleting?.name || '', count: counts[deleting?.providerId || ''] || 0 }) }}</p>
        <div v-if="store.error" class="mt-error">{{ store.error }}</div>
      </div>
      <div class="mt-actions">
        <button class="mt-btn" @click="deleting = null">{{ t('common.cancel') }}</button>
        <button class="mt-btn danger" @click="remove">{{ t('common.delete') }}</button>
      </div>
    </dialog>
  </div>
</template>
