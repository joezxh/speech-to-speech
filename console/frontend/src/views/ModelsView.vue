<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { useModelsStore } from '@/stores/models'
import { filterModels, syncSummary } from './models.viewmodel'

const { t } = useI18n()
const toast = useToast()
const auth = useAuthStore()
const store = useModelsStore()

const selected = ref('')
const managedStatus = ref('auto')
const managedNotes = ref('')
const canWrite = computed(() => auth.hasPermission('console:model:write'))
const canSync = computed(() => auth.hasPermission('console:model:sync'))
const visible = computed(() => filterModels(store.rows, store.filter))
const current = computed(() => store.rows.find((row) => row.modelId === selected.value) ?? null)
const schemaKeys = computed(() => Object.keys(store.backend?.paramSchema ?? {}))

onMounted(async () => {
  await store.load()
})

async function select(modelId: string): Promise<void> {
  selected.value = modelId
  const row = current.value
  managedStatus.value = row?.managedStatus || 'auto'
  managedNotes.value = row?.managedNotes || ''
  if (row?.backendName) await store.loadBackend(row.backendName)
}

async function save(): Promise<void> {
  if (!current.value) return
  const ok = await store.saveManaged(current.value.modelId, {
    managedStatus: managedStatus.value,
    managedNotes: managedNotes.value
  })
  toast.push(ok ? '已保存受管字段' : store.error, ok ? 'ok' : 'bad')
  if (ok) await store.load()
}

async function sync(): Promise<void> {
  const result = await store.sync()
  toast.push(result ? `同步完成：${syncSummary(result)}` : store.error, result ? 'ok' : 'bad')
}
</script>

<template>
  <section class="page">
    <header class="page-head">
      <h1>{{ t('nav.models') }}</h1>
      <button v-if="canSync" class="btn" :disabled="store.loading" @click="sync">从机器同步</button>
    </header>

    <div class="filters">
      <select v-model="store.filter.kind">
        <option value="">全部类型</option>
        <option v-for="kind in store.kinds" :key="kind" :value="kind">{{ kind }}</option>
      </select>
      <input v-model="store.filter.search" placeholder="搜索模型 / 标识" @keyup.enter="store.load" />
      <button class="btn" @click="store.load">查询</button>
    </div>

    <p v-if="store.error" class="error">{{ store.error }}</p>

    <table class="grid">
      <thead>
        <tr><th>模型</th><th>类型</th><th>版本</th><th>后端</th><th>状态</th><th>受管</th><th>来源</th></tr>
      </thead>
      <tbody>
        <tr v-for="row in visible" :key="row.modelId" :class="{ active: row.modelId === selected }" @click="select(row.modelId)">
          <td>{{ row.name }} <small>{{ row.modelId }}</small></td>
          <td>{{ row.kind }}</td>
          <td>{{ row.version }}</td>
          <td>{{ row.backendName }}</td>
          <td>{{ row.status }}</td>
          <td>{{ row.managedStatus }}</td>
          <td>{{ row.source }}</td>
        </tr>
      </tbody>
    </table>

    <aside v-if="current" class="detail">
      <h2>{{ current.name }} · {{ current.version }}</h2>
      <p>{{ current.notes || '（无备注）' }}</p>
      <label>受管状态 <select v-model="managedStatus" :disabled="!canWrite"><option value="auto">auto</option><option value="enabled">enabled</option><option value="disabled">disabled</option></select></label>
      <label>受管备注 <input v-model="managedNotes" :disabled="!canWrite" /></label>
      <button v-if="canWrite" class="btn" @click="save">保存</button>
      <h3>后端参数 schema（{{ schemaKeys.length }}）</h3>
      <p>{{ schemaKeys.join(', ') || '无快照' }}</p>
    </aside>
  </section>
</template>
