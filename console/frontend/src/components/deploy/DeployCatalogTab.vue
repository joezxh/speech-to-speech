<template>
  <section class="catalog">
    <div class="srcbar">
      <button
        class="pill"
        :class="{ on: src === 'parameters' }"
        data-test="src-parameters"
        @click="switchSource('parameters')"
      >
        {{ t('deploy.catalog.sourceParameters') }}
      </button>
      <button
        class="pill"
        :class="{ on: src === 'console' }"
        data-test="src-console"
        @click="switchSource('console')"
      >
        {{ t('deploy.catalog.sourceConsole') }}
      </button>
      <span class="grow" />
      <span class="tip">{{ total }} 条</span>
      <button v-if="canWrite" class="btn" data-test="export" @click="onExport">
        {{ t('deploy.catalog.export') }}
      </button>
      <button v-if="canWrite" class="btn primary" data-test="add" @click="openCreate">
        {{ t('deploy.catalog.add') }}
      </button>
    </div>

    <div class="filters">
      <input
        v-model="q"
        class="inp search"
        :placeholder="t('deploy.catalog.searchPlaceholder')"
        data-test="filter-q"
      />
      <LabelledSelect
        v-model="stage"
        :options="stageOptions"
        :meanings="STAGE_MEANINGS"
        :group-label="t('deploy.catalog.stage')"
        :null-label="t('deploy.catalog.allStages')"
        data-test="filter-stage"
      />
      <LabelledSelect
        v-if="showBackendFilter"
        v-model="backend"
        :options="backendOptions"
        :meanings="BACKEND_MEANINGS"
        :group-label="t('deploy.catalog.backend')"
        :null-label="t('deploy.catalog.allBackends')"
        data-test="filter-backend"
      />
      <LabelledSelect
        v-model="exposure"
        :options="EXPOSURES"
        :meanings="EXPOSURE_MEANINGS"
        :group-label="t('deploy.catalog.exposure')"
        :null-label="t('deploy.catalog.allExposures')"
        data-test="filter-exposure"
      />
      <label class="chk">
        <input v-model="includeDeleted" type="checkbox" data-test="toggle-deleted" />
        <span>{{ t('deploy.catalog.showDeleted') }}</span>
      </label>
    </div>

    <div v-if="loadError" class="tip error" data-test="load-error">{{ loadError }}</div>

    <table class="tbl">
      <thead>
        <tr>
          <th>{{ t('deploy.catalog.col.stage') }}</th>
          <th v-if="src === 'parameters'">{{ t('deploy.catalog.col.backend') }}</th>
          <th>{{ t('deploy.catalog.col.name') }}</th>
          <th v-if="src === 'console'">{{ t('deploy.catalog.col.env') }}</th>
          <th>{{ t('deploy.catalog.col.type') }}</th>
          <th>{{ t('deploy.catalog.col.effect') }}</th>
          <th>{{ t('deploy.catalog.col.exposure') }}</th>
          <th v-if="src === 'parameters'">{{ t('deploy.catalog.col.changeCost') }}</th>
          <th v-if="canWrite">{{ t('deploy.catalog.col.actions') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.id" :class="{ sel: row.is_deleted }">
          <td>{{ row.stage }}</td>
          <td v-if="src === 'parameters'">{{ row.backend ?? '—' }}</td>
          <td>
            {{ row.name }}
            <span class="key">{{ row.key }}</span>
            <span v-if="row.is_deleted" class="tag">{{ t('deploy.catalog.deletedTag') }}</span>
          </td>
          <td v-if="src === 'console'">{{ row.env_name }}</td>
          <td>{{ row.param_type }}</td>
          <td>{{ row.effect }}</td>
          <td>{{ row.exposure }}</td>
          <td v-if="src === 'parameters'">{{ row.change_cost || '—' }}</td>
          <td v-if="canWrite" class="ops">
            <template v-if="row.is_deleted">
              <a class="link" :data-test="`restore-${row.id}`" @click="onRestore(row)">
                {{ t('deploy.catalog.restore') }}
              </a>
            </template>
            <template v-else>
              <a class="link" :data-test="`edit-${row.id}`" @click="openEdit(row)">
                {{ t('deploy.catalog.edit') }}
              </a>
              <a class="link danger" :data-test="`delete-${row.id}`" @click="onDelete(row)">
                {{ t('deploy.catalog.delete') }}
              </a>
            </template>
          </td>
        </tr>
        <tr v-if="!rows.length && !loading">
          <td :colspan="colSpan" class="empty">{{ t('deploy.catalog.empty') }}</td>
        </tr>
      </tbody>
    </table>

    <div class="pager">
      <button class="btn" :disabled="page <= 1" data-test="prev" @click="page--">‹</button>
      <span class="tip">{{ page }} / {{ pageCount }}</span>
      <button class="btn" :disabled="page >= pageCount" data-test="next" @click="page++">›</button>
    </div>

    <CatalogEntryDrawer
      :open="drawerOpen"
      :mode="drawerMode"
      :source="src"
      :initial="drawerInitial"
      @close="drawerOpen = false"
      @submit="onSubmit"
    />
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { message } from 'ant-design-vue'
import { metaCatalogApi } from '@/api/metaCatalog'
import CatalogEntryDrawer from './CatalogEntryDrawer.vue'
import LabelledSelect from './LabelledSelect.vue'
import type { MetaCatalogSource } from '@/types/metaCatalog'
import { BACKEND_MEANINGS, EXPOSURE_MEANINGS, STAGE_MEANINGS } from './catalogMeanings'

const EXPOSURES = ['basic', 'advanced', 'expert', 'ops']
const PAGE_SIZE = 10
const STAGES = {
  parameters: ['client', 'deploy', 'env', 'llm', 'runtime', 'server', 'stt', 'tts', 'vad'],
  console: ['allocator', 'console', 'demo', 'app', 'bootstrap'],
}
// backend 候选集：仅引擎层 stage 有，且按 stage 精确分组。
// 数据来源 docs/scene/parameter-catalog.yaml（228 条 parameters 段）。
const ENGINE_STAGES = ['vad', 'stt', 'llm', 'tts']
const BACKENDS_BY_STAGE: Record<string, string[]> = {
  vad: ['firered'],
  llm: ['chat-completions', 'responses-api', 'transformers'],
  stt: ['firered-asr2-aed', 'openai_compatible', 'parakeet-tdt', 'qwen3-asr'],
  tts: ['voxcpm2', 'openai_compatible', 'qwen3', 'firered-tts3', 'kokoro'],
}

const props = defineProps<{ role: string }>()

const { t } = useI18n()

const src = ref<MetaCatalogSource>('parameters')
const q = ref('')
const stage = ref('')
const backend = ref('')
const exposure = ref('')
const includeDeleted = ref(false)
const page = ref(1)
const rows = ref<any[]>([])
const total = ref(0)
const loading = ref(false)
const loadError = ref('')

const drawerOpen = ref(false)
const drawerMode = ref<'create' | 'edit'>('create')
const drawerInitial = ref<Record<string, unknown> | undefined>(undefined)
const editingId = ref<number | null>(null)

const canWrite = computed(() => props.role === 'admin')
const stageOptions = computed(() => STAGES[src.value])
const backendOptions = computed(() => BACKENDS_BY_STAGE[stage.value] ?? [])
const showBackendFilter = computed(
  () => src.value === 'parameters' && ENGINE_STAGES.includes(stage.value),
)
const pageCount = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))
const colSpan = computed(() => {
  let count = 6 // stage / name / type / effect / exposure + 操作或补位
  if (src.value === 'parameters') count += 2
  if (src.value === 'console') count += 1
  if (!canWrite.value) count -= 1
  return count
})

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const res = await metaCatalogApi.list<any>({
      source: src.value,
      stage: stage.value || undefined,
      // backend 仅在引擎层 stage 有意义；其他 stage 永远 backend=null，
      // 传给后端会意外拦截掉所有行（WHERE backend = '' 匹配不到 NULL）。
      backend: showBackendFilter.value ? backend.value || undefined : undefined,
      exposure: exposure.value || undefined,
      q: q.value || undefined,
      include_deleted: includeDeleted.value,
      page: page.value,
      page_size: PAGE_SIZE,
    })
    rows.value = res.items
    total.value = res.total
  } catch (err) {
    loadError.value = `${t('deploy.catalog.loadFailed')}：${(err as Error).message}`
    rows.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function switchSource(next: MetaCatalogSource) {
  if (src.value === next) return
  src.value = next
  stage.value = ''
  backend.value = ''
  page.value = 1
}

// stage 切换时，如果当前 backend 不属于新 stage 候选，自动清空
watch(stage, (nextStage, prevStage) => {
  if (nextStage === prevStage) return
  const allowed = BACKENDS_BY_STAGE[nextStage]
  if (allowed && backend.value && !allowed.includes(backend.value)) {
    backend.value = ''
  }
})

let qTimer: ReturnType<typeof setTimeout> | undefined
watch(q, () => {
  clearTimeout(qTimer)
  qTimer = setTimeout(() => {
    page.value = 1
    load()
  }, 300)
})

watch([src, stage, backend, exposure, includeDeleted, page], load, { immediate: true })

function openCreate() {
  drawerMode.value = 'create'
  editingId.value = null
  drawerInitial.value = undefined
  drawerOpen.value = true
}

function openEdit(row: any) {
  drawerMode.value = 'edit'
  editingId.value = row.id
  drawerInitial.value = row
  drawerOpen.value = true
}

async function onSubmit(payload: Record<string, unknown>) {
  try {
    if (drawerMode.value === 'create') {
      await metaCatalogApi.create(src.value, payload)
      message.success(t('deploy.catalog.created'))
    } else if (editingId.value !== null) {
      await metaCatalogApi.update(src.value, editingId.value, payload)
      message.success(t('deploy.catalog.updated'))
    }
    drawerOpen.value = false
    await load()
  } catch (err) {
    message.error((err as Error).message)
  }
}

async function onDelete(row: any) {
  if (!window.confirm(t('deploy.catalog.deleteConfirm', { key: row.key }))) return
  try {
    await metaCatalogApi.remove(src.value, row.id)
    message.success(t('deploy.catalog.deleted'))
    await load()
  } catch (err) {
    message.error((err as Error).message)
  }
}

async function onRestore(row: any) {
  try {
    await metaCatalogApi.restore(src.value, row.id)
    message.success(t('deploy.catalog.restored'))
    await load()
  } catch (err) {
    message.error((err as Error).message)
  }
}

async function onExport() {
  try {
    const text = await metaCatalogApi.exportYaml(src.value)
    const blob = new Blob([text], { type: 'application/x-yaml' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `parameter-catalog-${src.value}.yaml`
    link.click()
    URL.revokeObjectURL(url)
  } catch (err) {
    message.error(`${t('deploy.catalog.exportFailed')}：${(err as Error).message}`)
  }
}
</script>

<style scoped>
.catalog {
  padding: 12px 0;
}
.srcbar {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}
.pill {
  padding: 4px 14px;
  font-size: 12px;
  border-radius: 12px;
  border: 1px solid var(--line, #2b3040);
  background: transparent;
  color: inherit;
  cursor: pointer;
}
.pill.on {
  border-color: #3b82f6;
  color: #60a5fa;
}
.grow {
  flex: 1;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 12px;
}
.inp {
  padding: 5px 8px;
  font-size: 12px;
  border: 1px solid var(--line, #2b3040);
  border-radius: 4px;
  background: var(--s2s-color-bg-elevated, rgba(0, 0, 0, 0.85));
  color: var(--s2s-color-text, #e5e7eb);
}

.inp option {
  background: var(--s2s-color-bg-elevated, rgba(0, 0, 0, 0.95));
  color: var(--s2s-color-text, #e5e7eb);
}
.inp.search {
  flex: 1;
  min-width: 180px;
}
.chk {
  display: flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
}
.tbl {
  width: 100%;
  border-collapse: collapse;
  font-size: 12px;
}
.tbl th,
.tbl td {
  text-align: left;
  padding: 6px 8px;
  border-bottom: 1px solid var(--line, #232735);
}
.tbl th {
  color: var(--muted, #8b93a7);
  font-weight: 500;
}
.tbl tr.sel td {
  text-decoration: line-through;
  opacity: 0.6;
}
.key {
  display: block;
  margin-top: 2px;
  font-size: 10px;
  color: var(--muted, #8b93a7);
}
.tag {
  margin-left: 6px;
  padding: 1px 6px;
  font-size: 10px;
  border-radius: 8px;
  background: rgba(239, 68, 68, 0.15);
  color: #f87171;
  text-decoration: none;
  display: inline-block;
}
.ops {
  display: flex;
  gap: 10px;
}
.link {
  color: #60a5fa;
  cursor: pointer;
  text-decoration: none;
}
.link.danger {
  color: #f87171;
}
.empty {
  text-align: center;
  color: var(--muted, #8b93a7);
  padding: 24px 0;
}
.pager {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 12px;
}
.btn {
  padding: 4px 12px;
  font-size: 12px;
  border-radius: 4px;
  border: 1px solid var(--line, #2b3040);
  background: transparent;
  color: inherit;
  cursor: pointer;
}
.btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.btn.primary {
  background: #3b82f6;
  border-color: #3b82f6;
  color: #fff;
}
</style>
