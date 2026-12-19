<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { AppError } from '@/api/client'
import { fetchVoicePreview } from '@/api/voices'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import ErrorBanner from '@/components/ErrorBanner.vue'
import MetadataDictionaryPanel from '@/components/MetadataDictionaryPanel.vue'
import VoiceCreateDialog from '@/components/VoiceCreateDialog.vue'
import VoiceDetailDialog from '@/components/VoiceDetailDialog.vue'
import VoiceEditDialog from '@/components/VoiceEditDialog.vue'
import VoiceLibraryTable from '@/components/VoiceLibraryTable.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useVoicesStore } from '@/stores/voices'
import type { VoiceFilter, VoiceRow, VoiceSource } from '@/types/voice-library'
import { describeInUse, sourceLabel } from '@/utils/voice-text'

const { t } = useI18n()
const store = useVoicesStore()
const {
  open: confirmOpen,
  title: confirmTitle,
  content: confirmContent,
  ask: askConfirm,
  answer: answerConfirm
} = useConfirm()

const activeTab = ref<'voices' | 'dictionary'>('voices')
const filter = ref<VoiceFilter>({})
const dialogOpen = ref(false)
const createBackend = ref('')
const editRow = ref<VoiceRow | null>(null)
const auditionRow = ref<VoiceRow | null>(null)
const auditionUrl = ref('')
const auditionLoading = ref(false)
const auditionError = ref<AppError | null>(null)
const notice = ref('')
const deleteError = ref<AppError | null>(null)
const detailRow = ref<VoiceRow | null>(null)

const backendOptions = computed(() =>
  store.catalogued.map((item) => ({ value: item.backend, label: item.backend }))
)

const createSources = computed<VoiceSource[]>(
  () => store.catalogued.find((item) => item.backend === createBackend.value)?.sources ?? []
)

const filterCount = computed(() => Object.values(filter.value).filter((value) => value).length)

/** pickable = ready + backend 在 catalogued 里（原型 deploy.pick.voice 的语义）。 */
const pickableCount = computed(() => store.ready.filter((r) => store.catalogued.some((b) => b.backend === r.backend)).length)
const hasExternal = computed(() => store.kpis.external > 0)

async function reload(): Promise<void> {
  await store.load({ ...filter.value })
}

/** 默认优先选第一个支持「克隆」的后端，否则退回第一个目录化后端。
 *  否则（如 kokoro 排第一）弹窗里只会出现「内置」一个来源。 */
function defaultCreateBackend(): string {
  const list = store.catalogued
  const cloneable = list.find((item) => item.sources.includes('clone'))
  return cloneable?.backend ?? list[0]?.backend ?? ''
}

onMounted(async () => {
  await Promise.all([store.loadBackends(), store.loadModels(), store.load({})])
  createBackend.value = defaultCreateBackend()
})

function applyFilter(patch: Partial<VoiceFilter>): void {
  filter.value = { ...filter.value, ...patch }
  void reload()
}

function clearFilter(): void {
  filter.value = {}
  void reload()
}

async function audition(row: VoiceRow): Promise<void> {
  closeAudition()
  auditionRow.value = row
  auditionLoading.value = true
  try {
    auditionUrl.value = await fetchVoicePreview(row.id)
  } catch (caught) {
    auditionError.value = caught instanceof AppError ? caught : new AppError('unknown', t('voices.list.auditionFailed'))
  } finally {
    auditionLoading.value = false
  }
}

function closeAudition(): void {
  if (auditionUrl.value) URL.revokeObjectURL(auditionUrl.value)
  auditionUrl.value = ''
  auditionRow.value = null
  auditionError.value = null
  auditionLoading.value = false
}

async function duplicate(row: VoiceRow): Promise<void> {
  notice.value = ''
  deleteError.value = null
  if (await store.duplicate(row.id)) notice.value = t('voices.list.duplicated', { name: row.name })
  else deleteError.value = store.error
}

async function remove(row: VoiceRow): Promise<void> {
  notice.value = ''
  deleteError.value = null
  const confirmed = await askConfirm({
    title: t('voices.list.deleteTitle'),
    content: t('voices.list.deleteConfirm', { name: row.name })
  })
  if (!confirmed) return
  if (await store.remove(row.id)) {
    notice.value = t('voices.list.deleted', { name: row.name })
    return
  }
  // 409 的 detail 是唯一可信的引用计数来源，原样翻成那一句固定文案。
  deleteError.value =
    store.error?.code === 'voice_in_use'
      ? new AppError('voice_in_use', describeInUse(row.name, store.error.detail))
      : store.error
}

async function retryVoice(row: VoiceRow): Promise<void> {
  notice.value = ''
  deleteError.value = null
  const confirmed = await askConfirm({
    title: t('voices.list.retryTitle'),
    content: t('voices.list.retryConfirm', { name: row.name })
  })
  if (!confirmed) return
  if (await store.retry(row.id)) notice.value = t('voices.list.retried', { name: row.name })
  else deleteError.value = store.error
}

function onCreated(): void {
  dialogOpen.value = false
  notice.value = t('voices.list.created')
  void reload()
}

function edit(row: VoiceRow): void {
  notice.value = ''
  deleteError.value = null
  editRow.value = row
}

function viewDetail(row: VoiceRow): void {
  detailRow.value = row
}

function onDetailEdit(row: VoiceRow): void {
  // 详情页点"去编辑" → 关闭详情，打开编辑
  detailRow.value = null
  editRow.value = row
}

function onUpdated(voice: VoiceRow): void {
  editRow.value = null
  notice.value = t('voices.list.updated', { name: voice.name })
  void reload()
}
</script>

<template>
  <div class="voices">
    <!-- 顶部标题 + 描述（原型 head 函数） -->
    <div class="voices__head">
      <h2>{{ t('nav.voices') }}</h2>
      <p class="voices__head-desc">{{ t('voices.desc') }}</p>
    </div>

    <!-- 原型 note：外部后端提示 -->
    <p v-if="hasExternal" class="voices__note">{{ t('voices.noteExternal') }}</p>

    <a-tabs v-model:activeKey="activeTab" class="voices__tabs">
      <a-tab-pane key="voices" :tab="t('voices.tabs.voices')">
    <!-- 原型 4 个 KPI 卡片 -->
    <div class="voices__kpis">
      <div class="voices__kpi">
        <div class="voices__kpi-label">{{ t('voices.kpi.total') }}</div>
        <div class="voices__kpi-value">{{ store.kpis.total }}</div>
        <div class="voices__kpi-sub">{{ t('voices.kpi.ready') }}: {{ store.kpis.ready }}</div>
      </div>
      <div class="voices__kpi">
        <div class="voices__kpi-label">{{ t('voices.kpi.external') }}</div>
        <div class="voices__kpi-value">{{ store.kpis.external }}</div>
        <div class="voices__kpi-sub">PocketTTS</div>
      </div>
      <div class="voices__kpi">
        <div class="voices__kpi-label">{{ t('voices.kpi.training') }}</div>
        <div class="voices__kpi-value">{{ store.kpis.training }}</div>
        <div class="voices__kpi-sub">aria</div>
      </div>
      <div class="voices__kpi">
        <div class="voices__kpi-label">{{ t('voices.kpi.sessions') }}</div>
        <div class="voices__kpi-value">{{ store.kpis.sessions }}</div>
        <div class="voices__kpi-sub">{{ t('voices.kpi.usage') }}</div>
      </div>
    </div>

    <!-- 卡片：工具栏 + 表格 -->
    <div class="voices__card">
      <div class="voices__card-head">
        <h3>{{ t('nav.voices') }}
          <span class="voices__pickable">{{ t('voices.pickVoice') }} · {{ pickableCount }}</span>
        </h3>
        <span class="voices__spacer" />
        <a-select
          v-model:value="createBackend"
          :options="backendOptions"
          :placeholder="t('voices.filters.backend')"
          class="voices__filter"
        />
        <a-button size="small" :disabled="!createBackend">{{ t('voices.actions.import') }}</a-button>
        <a-button size="small" type="primary" @click="dialogOpen = true">{{ t('voices.actions.new') }}</a-button>
      </div>
      <p class="voices__hint">{{ t('voices.qwen3Note') }}</p>

      <!-- 筛选工具栏（原型没有显式 chips，保留现有筛选增强） -->
      <div class="voices__toolbar">
        <a-select
          :value="filter.backend ?? undefined"
          :options="backendOptions"
          :placeholder="t('voices.filters.backend')"
          allow-clear
          class="voices__filter"
          @change="(value: unknown) => applyFilter({ backend: value ? String(value) : undefined })"
        />
        <a-select
          :value="filter.source ?? undefined"
          :options="(['builtin', 'clone', 'design'] as VoiceSource[]).map((value) => ({ value, label: sourceLabel(value) }))"
          :placeholder="t('voices.filters.source')"
          allow-clear
          class="voices__filter"
          @change="(value: unknown) => applyFilter({ source: value ? String(value) : undefined })"
        />
        <a-select
          :value="filter.status ?? undefined"
          :options="[
            { value: 'ready', label: t('voices.status.ready') },
            { value: 'precomputing', label: t('voices.status.precomputing') },
            { value: 'failed', label: t('voices.status.failed') },
            { value: 'draft', label: t('voices.status.draft') }
          ]"
          :placeholder="t('voices.filters.status')"
          allow-clear
          class="voices__filter"
          @change="(value: unknown) => applyFilter({ status: value ? String(value) : undefined })"
        />
        <a-input-search
          :value="filter.q ?? ''"
          :placeholder="t('voices.filters.search')"
          allow-clear
          class="voices__search"
          @search="(value: string) => applyFilter({ q: value || undefined })"
        />
        <a-button v-if="filterCount > 0" type="link" @click="clearFilter">{{ t('voices.filters.clear') }}</a-button>
      </div>

      <a-alert v-if="notice" type="success" show-icon :message="notice" />
      <ErrorBanner :error="deleteError" />
      <ErrorBanner :error="store.error?.code === 'voice_in_use' ? null : store.error" />

      <VoiceLibraryTable
        :rows="store.enrichedRows"
        :loading="store.loading"
        @view="viewDetail"
        @audition="audition"
        @edit="edit"
        @duplicate="duplicate"
        @retry="retryVoice"
        @remove="remove"
      />

      <a-empty
        v-if="!store.loading && store.rows.length === 0"
        :description="t('voices.list.empty')"
      />
    </div>
      </a-tab-pane>

      <a-tab-pane key="dictionary" :tab="t('voices.tabs.dictionary')">
        <div class="voices__card">
          <MetadataDictionaryPanel />
        </div>
      </a-tab-pane>
    </a-tabs>

    <VoiceCreateDialog
      :open="dialogOpen"
      :backend="createBackend"
      :sources="createSources"
      @update:open="(open: boolean) => (dialogOpen = open)"
      @created="onCreated"
    />

    <VoiceEditDialog
      :open="editRow !== null"
      :voice="editRow"
      @update:open="(open: boolean) => { if (!open) editRow = null }"
      @updated="onUpdated"
    />

    <VoiceDetailDialog
      :open="detailRow !== null"
      :voice="detailRow"
      @update:open="(open: boolean) => { if (!open) detailRow = null }"
      @edit="onDetailEdit"
    />

    <a-modal
      :open="auditionRow !== null"
      :title="auditionRow ? t('voices.list.auditionTitle', { name: auditionRow.name }) : t('voices.list.audition')"
      :footer="null"
      :width="520"
      @cancel="closeAudition"
    >
      <ErrorBanner :error="auditionError" />
      <a-spin v-if="auditionLoading" :tip="t('voices.list.auditionLoading')" />
      <audio v-if="auditionUrl" :src="auditionUrl" controls autoplay preload="auto" class="voices__player" />
      <p class="voices__player-hint">
        {{ t('voices.list.auditionHint') }}
      </p>
    </a-modal>

    <ConfirmDialog
      :open="confirmOpen"
      :title="confirmTitle"
      :content="confirmContent"
      danger
      @answer="answerConfirm"
    />
  </div>
</template>

<style scoped lang="less">
.voices {
  display: flex;
  flex-direction: column;
  gap: 16px;

  &__head {
    h2 { margin: 0; font-size: 18px; font-weight: 600; }
    &-desc { margin: 4px 0 0; font-size: 13px; color: var(--s2s-color-faint, rgba(245,246,250,0.42)); }
  }

  &__note {
    margin: 0; padding: 8px 12px; border-radius: 6px;
    background: rgba(250, 140, 22, 0.12); border: 1px solid rgba(250, 140, 22, 0.35);
    color: var(--s2s-color-text); font-size: 12.5px; line-height: 1.5;
  }

  /* 原型 grid g4 四栏 KPI 卡片 */
  &__kpis {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 16px;
  }
  &__kpi {
    background: var(--s2s-color-bg-elevated, rgba(255,255,255,0.04));
    border: 1px solid var(--s2s-color-border-subtle, rgba(255,255,255,0.08));
    border-radius: 8px;
    padding: 14px 16px;
  }
  &__kpi-label { font-size: 12px; color: var(--s2s-color-faint, rgba(245,246,250,0.42)); }
  &__kpi-value { font-size: 24px; font-weight: 680; margin-top: 6px; font-variant-numeric: tabular-nums; }
  &__kpi-sub { font-size: 11px; color: var(--s2s-color-faint, rgba(245,246,250,0.42)); margin-top: 4px; }

  &__tabs { margin-top: 4px; }

  &__card {
    background: var(--s2s-color-bg-elevated, rgba(255,255,255,0.04));
    border: 1px solid var(--s2s-color-border-subtle, rgba(255,255,255,0.08));
    border-radius: 8px;
    padding: 16px;
  }
  &__card-head {
    display: flex; align-items: center; gap: 12px;
    h3 { margin: 0; font-size: 14px; font-weight: 600; }
  }
  &__pickable {
    margin-left: 10px; font-size: 12px; font-weight: 400;
    color: var(--s2s-color-faint, rgba(245,246,250,0.42));
  }
  &__spacer { flex: 1; }
  &__hint {
    margin: 8px 0 12px; font-size: 12px;
    color: var(--s2s-color-faint, rgba(245,246,250,0.42));
  }

  &__toolbar {
    display: flex; flex-wrap: wrap; gap: 8px;
    align-items: center; margin-bottom: 12px;
  }
  &__filter { width: 140px; }
  &__search { width: 200px; }

  &__player { width: 100%; }
  &__player-hint { color: var(--s2s-color-faint, rgba(245,246,250,0.42)); font-size: 12px; margin: 8px 0 0; }
}
</style>
