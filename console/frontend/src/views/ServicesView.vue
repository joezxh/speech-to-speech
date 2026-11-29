<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { useServicesStore } from '@/stores/services'
import { serviceDetail } from './services.viewmodel'

const { t } = useI18n()
const toast = useToast()
const auth = useAuthStore()
const store = useServicesStore()
const canWrite = computed(() => auth.hasPermission('console:service:write'))

const form = reactive({ serviceId: '', machineId: '', kind: 'pipeline', engine: '', port: 8765 })
const details = computed(() => serviceDetail(store.current))

onMounted(() => store.load())

async function create(): Promise<void> {
  if (!form.serviceId) return
  const ok = await store.create({
    serviceId: form.serviceId,
    machineId: form.machineId,
    kind: form.kind,
    engine: form.engine,
    port: form.port
  })
  toast.push(ok ? '已创建服务' : store.error, ok ? 'ok' : 'bad')
  if (ok) form.serviceId = ''
}

async function setState(state: string): Promise<void> {
  if (!store.current) return
  const ok = await store.update(store.current.serviceId, { state })
  toast.push(ok ? '已更新状态' : store.error, ok ? 'ok' : 'bad')
}

async function remove(): Promise<void> {
  if (!store.current) return
  const ok = await store.remove(store.current.serviceId)
  toast.push(ok ? '已删除服务' : store.error, ok ? 'ok' : 'bad')
}
</script>

<template>
  <section class="page">
    <header class="page-head"><h1>{{ t('nav.services') }}</h1></header>

    <div v-if="canWrite" class="filters">
      <input v-model="form.serviceId" placeholder="serviceId" />
      <input v-model="form.machineId" placeholder="machineId" />
      <input v-model="form.engine" placeholder="engine" />
      <input v-model.number="form.port" type="number" />
      <button class="btn" @click="create">新建</button>
    </div>

    <p v-if="store.error" class="error">{{ store.error }}</p>

    <table class="grid">
      <thead><tr><th>serviceId</th><th>机器</th><th>类型</th><th>引擎</th><th>端口</th><th>状态</th></tr></thead>
      <tbody>
        <tr v-for="row in store.rows" :key="row.serviceId" :class="{ active: row.serviceId === store.selected }" @click="store.selected = row.serviceId">
          <td>{{ row.serviceId }}</td><td>{{ row.machineId || '—' }}</td><td>{{ row.kind }}</td>
          <td>{{ row.engine || '—' }}</td><td>{{ row.port ?? '—' }}</td><td>{{ row.state }}</td>
        </tr>
      </tbody>
    </table>

    <aside v-if="store.current" class="detail">
      <h2>{{ store.current.serviceId }}</h2>
      <p v-for="row in details" :key="row.label">{{ row.label }}：{{ row.value }}</p>
      <div v-if="canWrite">
        <button class="btn" @click="setState('registered')">置为 registered</button>
        <button class="btn" @click="setState('draining')">置为 draining</button>
        <button class="btn danger" @click="remove">删除</button>
      </div>
    </aside>
  </section>
</template>
