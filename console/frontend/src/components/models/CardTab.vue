<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import type { ModelCard, ModelCreatePayload } from '@/api/models'
import { useToast } from '@/composables/useToast'
import { useModelsStore } from '@/stores/models'
import { useModalDialog } from './useModalDialog'
import { usePagedRows } from './usePagedRows'
import ModelTablePager from './ModelTablePager.vue'
import './tabCommon.css'

const { t } = useI18n()
const { push: toast } = useToast()
const store = useModelsStore()

const kind = ref('all')
const provider = ref('all')
const showCreate = ref(false)
const detail = ref<ModelCard | null>(null)
const detailDialog = useModalDialog(detail)
const createDialog = useModalDialog(showCreate)
const formError = ref('')
const form = ref({
  modelId: '', name: '', kind: '', version: '', providerId: '', backendName: '',
  repoId: '', minVramGb: null as number | null, deployment: 'local', notes: ''
})

const filtered = computed(() =>
  store.rows.filter((row) =>
    (kind.value === 'all' || row.kind === kind.value) &&
    (provider.value === 'all' || row.providerId === provider.value || row.provider === provider.value)
  )
)
const pager = usePagedRows(filtered)

function openCreate() {
  formError.value = ''
  form.value = {
    modelId: '', name: '', kind: '', version: '', providerId: '', backendName: '',
    repoId: '', minVramGb: null, deployment: 'local', notes: ''
  }
  showCreate.value = true
}

async function save() {
  if (!form.value.modelId.trim()) {
    formError.value = t('models.card.err.id')
    return
  }
  if (!form.value.kind) {
    formError.value = t('models.card.err.kind')
    return
  }
  const payload: ModelCreatePayload = {
    modelId: form.value.modelId.trim(), name: form.value.name.trim() || form.value.modelId.trim(),
    kind: form.value.kind, version: form.value.version.trim() || null,
    providerId: form.value.providerId || null, backendName: form.value.backendName || null,
    repoId: form.value.repoId.trim() || null,
    minVramGb: form.value.minVramGb, deployment: form.value.deployment, notes: form.value.notes.trim() || null
  }
  const created = await store.createModel(payload)
  if (!created) {
    formError.value = store.error || t('models.err.required')
    return
  }
  toast(t('models.card.created'))
  showCreate.value = false
}

async function toggle(row: ModelCard) {
  const managed = row.managedStatus !== 'enabled'
  const ok = await store.toggleManaged(row.modelId, managed)
  if (ok) toast(managed ? t('models.managed.enable') : t('models.managed.disable'))
  else toast(store.error || t('models.err.required'), 'bad')
}
</script>

<template>
  <div>
    <div class="mt-row" style="justify-content: flex-end; margin-bottom: 10px">
      <button class="mt-btn primary" data-action="create-card" @click="openCreate">＋ {{ t('models.card.create') }}</button>
    </div>
    <div class="mt-chips">
      <button v-for="item in ['all', 'stt', 'llm', 'tts']" :key="item" class="mt-chip"
        :class="{ active: kind === item }" @click="kind = item">
        {{ item === 'all' ? t('common.all') : item.toUpperCase() }} ({{ item === 'all' ? store.rows.length : store.rows.filter((r) => r.kind === item).length }})
      </button>
    </div>
    <div class="mt-chips">
      <span class="mt-muted" style="padding-top: 4px">{{ t('models.col.provider') }}</span>
      <button class="mt-chip" :class="{ active: provider === 'all' }" @click="provider = 'all'">{{ t('common.all') }}</button>
      <button v-for="item in store.providers" :key="item.providerId" class="mt-chip"
        :class="{ active: provider === item.providerId }" @click="provider = item.providerId">
        {{ item.name }}
      </button>
    </div>
    <div class="mt-tscroll">
      <table class="mt-tbl">
        <thead>
          <tr>
            <th v-for="key in ['models.col.id', 'models.col.name', 'models.col.provider', 'models.col.kind', 'models.col.backend', 'models.col.weight', 'models.col.vram', 'models.col.license', 'models.col.status', 'models.col.managed', 'actions']" :key="key">{{ t(key) }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in pager.pagedRows.value" :key="row.modelId">
            <td class="mt-mono">{{ row.modelId }}</td>
            <td>{{ row.name }}</td>
            <td>{{ row.providerName || row.provider || '—' }}</td>
            <td><span class="mt-tag ok">{{ row.kind.toUpperCase() }}</span></td>
            <td class="mt-mono">{{ row.backendName || '—' }}</td>
            <td class="mt-mono">{{ row.weightFormat || '—' }}</td>
            <td class="mt-num mt-mono">{{ row.minVramGb ?? '—' }}</td>
            <td class="mt-mono">{{ row.license || '—' }}</td>
            <td>{{ row.status }}</td>
            <td>{{ row.managedStatus === 'enabled' ? t('models.managed.on') : t('models.managed.off') }}</td>
            <td>
              <button class="mt-btn" @click="detail = row">{{ t('common.detail') }}</button>
              <button class="mt-btn" @click="toggle(row)">{{ row.managedStatus === 'enabled' ? t('models.managed.disable') : t('models.managed.enable') }}</button>
            </td>
          </tr>
          <tr v-if="!filtered.length"><td colspan="11" class="mt-faint">{{ t('models.empty') }}</td></tr>
        </tbody>
      </table>
    </div>
    <ModelTablePager
      :page="pager.page.value"
      :page-size="pager.pageSize.value"
      :total="filtered.length"
      :total-pages="pager.totalPages.value"
      :from="pager.from.value"
      :to="pager.to.value"
      @update:page="pager.go"
    />
    <p class="mt-note">{{ t('models.note') }}</p>

    <dialog ref="detailDialog" class="mt-dialog wide" @close="detail = null">
      <div class="mt-head"><h3>{{ detail?.name || detail?.modelId }}</h3>
        <button class="mt-btn" @click="detail = null">✕</button></div>
      <div class="mt-body">
        <p class="mt-faint">{{ t('models.card.readonlyBackend') }}</p>
        <dl class="mt-grid">
          <template v-for="field in ['modelId', 'kind', 'provider', 'backendName', 'version', 'repoId', 'weightFormat', 'minVramGb', 'license', 'status', 'deployment', 'managedStatus']" :key="field">
            <dt class="mt-muted">{{ field }}</dt><dd class="mt-mono">{{ (detail as unknown as Record<string, unknown>)?.[field] ?? '—' }}</dd>
          </template>
        </dl>
        <h4>{{ t('models.detail.load') }}</h4>
        <pre class="mt-faint">{{ JSON.stringify(detail?.defaultLoadParams || {}, null, 2) }}</pre>
      </div>
      <div class="mt-actions"><button class="mt-btn" @click="detail = null">{{ t('common.close') }}</button></div>
    </dialog>

    <dialog ref="createDialog" class="mt-dialog wide" @close="showCreate = false">
      <div class="mt-head"><h3>{{ t('models.card.create') }}</h3>
        <button class="mt-btn" @click="showCreate = false">✕</button></div>
      <div class="mt-body">
        <div class="mt-grid">
          <label class="mt-field"><span>{{ t('models.col.id') }}<em>*</em></span>
            <input v-model="form.modelId" data-field="modelId" maxlength="128" /></label>
          <label class="mt-field"><span>{{ t('models.col.name') }}</span>
            <input v-model="form.name" maxlength="128" /></label>
          <label class="mt-field"><span>{{ t('models.col.provider') }}</span>
            <select v-model="form.providerId" data-field="providerId">
              <option value="">—</option>
              <option v-for="item in store.providers" :key="item.providerId" :value="item.providerId">{{ item.name }}</option>
            </select></label>
          <label class="mt-field"><span>{{ t('models.col.backend') }}</span>
            <select v-model="form.backendName" data-field="backendName">
              <option value="">—</option>
              <option v-for="item in store.backends" :key="item.backendKey" :value="item.backendKey">
                {{ item.backendKey }}{{ item.displayName ? ' · ' + item.displayName : '' }}
              </option>
            </select></label>
          <label class="mt-field"><span>{{ t('models.col.kind') }}<em>*</em></span>
            <select v-model="form.kind"><option value=""></option>
              <option v-for="item in ['stt', 'llm', 'tts', 'vad']" :key="item" :value="item">{{ item.toUpperCase() }}</option>
            </select></label>
          <label class="mt-field"><span>{{ t('models.card.fields.version') }}</span>
            <input v-model="form.version" maxlength="64" /></label>
          <label class="mt-field"><span>{{ t('models.card.fields.deployment') }}</span>
            <select v-model="form.deployment"><option value="local">local</option><option value="cloud">cloud</option></select></label>
          <label class="mt-field"><span>{{ t('models.card.fields.vram') }}</span>
            <input v-model.number="form.minVramGb" type="number" min="0" step="0.1" /></label>
          <label class="mt-field wide"><span>{{ t('models.card.fields.repoId') }}</span>
            <input v-model="form.repoId" maxlength="256" /></label>
          <label class="mt-field wide"><span>{{ t('models.col.notes') }}</span>
            <textarea v-model="form.notes" rows="2" /></label>
        </div>
        <div v-if="formError" class="mt-error">{{ formError }}</div>
      </div>
      <div class="mt-actions">
        <button class="mt-btn" @click="showCreate = false">{{ t('common.cancel') }}</button>
        <button class="mt-btn primary" data-action="save-card" @click="save">{{ t('common.save') }}</button>
      </div>
    </dialog>
  </div>
</template>
