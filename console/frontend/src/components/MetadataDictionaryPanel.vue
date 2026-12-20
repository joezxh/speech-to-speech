<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { metadataDictionaryApi } from '@/api/metadataDictionary'
import { listModels } from '@/api/models'
import { AppError } from '@/api/client'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import ErrorBanner from '@/components/ErrorBanner.vue'
import { asrTtsModelsOnly, toMetadataLocale } from '@/composables/useMetadataDictionary'
import { useConfirm } from '@/composables/useConfirm'
import type {
  MetadataCategory,
  MetadataDictionaryRow,
  MetadataDictionaryWrite,
  MetadataLocale,
} from '@/types/metadataDictionary'

const { t, locale } = useI18n()
const { open: confirmOpen, title: confirmTitle, content: confirmContent, ask: askConfirm, answer: answerConfirm } = useConfirm()

const CATEGORIES: MetadataCategory[] = ['voice', 'language', 'emotion', 'dialect', 'speed']
const LOCALES: MetadataLocale[] = ['zh-CN', 'en-US']
/** 筛选下拉的哨兵值：只看 model_id = '' 的通用条目；'' 本身表示不过滤。 */
const GLOBAL_MODEL = '__global__'

const rows = ref<MetadataDictionaryRow[]>([])
const total = ref(0)
const loading = ref(false)
const error = ref<AppError | null>(null)
const notice = ref('')
const query = reactive({
  category: '' as MetadataCategory | '', locale: toMetadataLocale(locale.value) as MetadataLocale | '',
  modelId: '', q: '', page: 1, pageSize: 10,
})
const modelOptions = ref<Array<{ value: string; label: string }>>([])

const formOpen = ref(false)
const editingId = ref<number | null>(null)
const form = reactive<MetadataDictionaryWrite>({
  category: 'language', code: '', locale: 'zh-CN', modelId: '', label: '', sortOrder: 0, enabled: true, description: '',
})
const saving = ref(false)
const formError = ref('')

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / query.pageSize)))

const categoryOptions = computed(() => [
  { value: '', label: t('voices.dict.allCategories') },
  ...CATEGORIES.map((v) => ({ value: v, label: t(`voices.dict.category.${v}`) })),
])
const localeOptions = computed(() => [
  { value: '', label: t('voices.dict.allLocales') },
  ...LOCALES.map((v) => ({ value: v, label: t(`voices.dict.localeNames.${v}`) })),
])

const modelFilterOptions = computed(() => [
  { value: '', label: t('voices.dict.allModels') },
  { value: GLOBAL_MODEL, label: t('voices.dict.globalModel') },
  ...modelOptions.value,
])
const formModelOptions = computed(() => [
  { value: '', label: t('voices.dict.globalModel') },
  ...modelOptions.value,
])

function localeLabelOf(code: string): string {
  return LOCALES.includes(code as MetadataLocale) ? t(`voices.dict.localeNames.${code}`) : code
}

function modelLabelOf(modelId: string): string {
  if (!modelId) return t('voices.dict.globalModel')
  return modelOptions.value.find((item) => item.value === modelId)?.label ?? modelId
}

async function loadModels(): Promise<void> {
  try {
    const page = await listModels()
    modelOptions.value = asrTtsModelsOnly(page.items)
      .map((item) => ({ value: item.modelId, label: item.name || item.modelId }))
  } catch {
    modelOptions.value = []
  }
}

async function load(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    const page = await metadataDictionaryApi.listPage({
      category: query.category || undefined,
      locale: query.locale || undefined,
      modelId: query.modelId === GLOBAL_MODEL ? '' : (query.modelId || undefined),
      q: query.q || undefined,
      page: query.page,
      pageSize: query.pageSize,
    })
    rows.value = page.list
    total.value = page.total
  } catch (caught) {
    error.value = caught instanceof AppError ? caught : new AppError('unknown', String(caught))
  } finally {
    loading.value = false
  }
}

function resetQuery(): void {
  query.category = ''
  query.locale = toMetadataLocale(locale.value)
  query.modelId = ''
  query.q = ''
  query.page = 1
  void load()
}

function changePage(page: number): void {
  if (page < 1 || page > totalPages.value) return
  query.page = page
  void load()
}

function openCreate(): void {
  editingId.value = null
  form.category = 'language'
  form.code = ''
  form.locale = toMetadataLocale(locale.value)
  form.modelId = ''
  form.label = ''
  form.sortOrder = 0
  form.enabled = true
  form.description = ''
  formError.value = ''
  formOpen.value = true
}

function openEdit(row: MetadataDictionaryRow): void {
  editingId.value = row.id
  form.category = row.category
  form.code = row.code
  form.locale = row.locale
  form.modelId = row.modelId ?? ''
  form.label = row.label
  form.sortOrder = row.sortOrder
  form.enabled = row.enabled
  form.description = row.description ?? ''
  formError.value = ''
  formOpen.value = true
}

async function save(): Promise<void> {
  if (!form.code.trim() || !form.label.trim()) {
    formError.value = t('voices.dict.required')
    return
  }
  saving.value = true
  formError.value = ''
  const payload: MetadataDictionaryWrite = { ...form, code: form.code.trim(), label: form.label.trim() }
  try {
    if (editingId.value === null) await metadataDictionaryApi.create(payload)
    else await metadataDictionaryApi.update(editingId.value, payload)
    formOpen.value = false
    notice.value = t('voices.dict.saved')
    await load()
  } catch (caught) {
    formError.value = caught instanceof AppError ? caught.message : String(caught)
  } finally {
    saving.value = false
  }
}

async function remove(row: MetadataDictionaryRow): Promise<void> {
  const confirmed = await askConfirm({
    title: t('voices.dict.deleteTitle'),
    content: t('voices.dict.deleteConfirm', { label: row.label }),
  })
  if (!confirmed) return
  try {
    await metadataDictionaryApi.remove(row.id)
    notice.value = t('voices.dict.deleted')
    await load()
  } catch (caught) {
    error.value = caught instanceof AppError ? caught : new AppError('unknown', String(caught))
  }
}

watch(locale, (value) => {
  query.locale = toMetadataLocale(value)
  query.page = 1
  void load()
})

onMounted(() => {
  void loadModels()
  void load()
})
</script>

<template>
  <div class="dict-panel">
    <div class="dict-panel__toolbar">
      <a-select v-model:value="query.category" :options="categoryOptions" class="dict-panel__filter" @change="() => { query.page = 1; load() }" />
      <a-select v-model:value="query.locale" :options="localeOptions" class="dict-panel__filter" @change="() => { query.page = 1; load() }" />
      <a-tooltip :title="t('voices.dict.modelHint')">
        <a-select v-model:value="query.modelId" :options="modelFilterOptions" class="dict-panel__filter-model" @change="() => { query.page = 1; load() }" />
      </a-tooltip>
      <a-input-search v-model:value="query.q" :placeholder="t('voices.dict.search')" allow-clear class="dict-panel__search" @search="() => { query.page = 1; load() }" />
      <a-button v-if="query.category || query.locale || query.modelId || query.q" type="link" @click="resetQuery">{{ t('voices.filters.clear') }}</a-button>
      <span class="dict-panel__spacer" />
      <a-button type="primary" size="small" @click="openCreate">{{ t('voices.dict.new') }}</a-button>
    </div>

    <a-alert v-if="notice" type="success" show-icon :message="notice" closable @close="notice = ''" />
    <ErrorBanner :error="error" />

    <div class="dict-panel__table-wrap">
      <table class="dict-panel__table">
        <thead>
          <tr>
            <th>{{ t('voices.dict.categoryLabel') }}</th>
            <th>{{ t('voices.dict.model') }}</th>
            <th>{{ t('voices.dict.code') }}</th>
            <th>{{ t('voices.dict.locale') }}</th>
            <th>{{ t('voices.dict.label') }}</th>
            <th>{{ t('voices.dict.sortOrder') }}</th>
            <th>{{ t('voices.dict.enabled') }}</th>
            <th>{{ t('voices.columns.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.id">
            <td>{{ t(`voices.dict.category.${row.category}`) }}</td>
            <td>{{ modelLabelOf(row.modelId) }}</td>
            <td class="mono">{{ row.code }}</td>
            <td>{{ localeLabelOf(row.locale) }}</td>
            <td>{{ row.label }}</td>
            <td>{{ row.sortOrder }}</td>
            <td>
              <span :class="row.enabled ? 'dict-panel__yes' : 'dict-panel__no'">
                {{ row.enabled ? t('voices.detail.yes') : t('voices.detail.no') }}
              </span>
            </td>
            <td>
              <a-button type="link" size="small" @click="openEdit(row)">{{ t('voices.actions.edit') }}</a-button>
              <a-button type="link" size="small" danger @click="remove(row)">{{ t('voices.actions.remove') }}</a-button>
            </td>
          </tr>
          <tr v-if="!loading && rows.length === 0">
            <td colspan="8" class="dict-panel__empty">{{ t('voices.dict.empty') }}</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="dict-panel__pager">
      <span>{{ t('voices.dict.total', { total }) }}</span>
      <a-button size="small" :disabled="query.page <= 1" @click="changePage(query.page - 1)">{{ t('voices.dict.prev') }}</a-button>
      <span>{{ query.page }} / {{ totalPages }}</span>
      <a-button size="small" :disabled="query.page >= totalPages" @click="changePage(query.page + 1)">{{ t('voices.dict.next') }}</a-button>
    </div>

    <a-modal v-model:open="formOpen" :title="editingId === null ? t('voices.dict.new') : t('voices.actions.edit')" :confirm-loading="saving" @ok="save">
      <ErrorBanner :error="formError ? new AppError('invalid', formError) : null" />
      <div class="dict-panel__form">
        <label>{{ t('voices.dict.categoryLabel') }}</label>
        <a-select v-model:value="form.category" :options="CATEGORIES.map((v) => ({ value: v, label: t(`voices.dict.category.${v}`) }))" />

        <label>{{ t('voices.dict.model') }}</label>
        <a-select v-model:value="form.modelId" :options="formModelOptions" />

        <label>{{ t('voices.dict.code') }}</label>
        <a-input v-model:value="form.code" :placeholder="t('voices.dict.codeHint')" />

        <label>{{ t('voices.dict.locale') }}</label>
        <a-select v-model:value="form.locale" :options="LOCALES.map((v) => ({ value: v, label: t(`voices.dict.localeNames.${v}`) }))" />

        <label>{{ t('voices.dict.label') }}</label>
        <a-input v-model:value="form.label" />

        <label>{{ t('voices.dict.sortOrder') }}</label>
        <a-input-number v-model:value="form.sortOrder" :min="0" style="width: 100%" />

        <label>{{ t('voices.dict.description') }}</label>
        <a-input v-model:value="form.description" />

        <label class="dict-panel__switch-row">
          <span>{{ t('voices.dict.enabled') }}</span>
          <a-switch v-model:checked="form.enabled" />
        </label>
      </div>
    </a-modal>

    <ConfirmDialog :open="confirmOpen" :title="confirmTitle" :content="confirmContent" danger @answer="answerConfirm" />
  </div>
</template>

<style scoped lang="less">
.dict-panel {
  display: flex;
  flex-direction: column;
  gap: 12px;

  &__toolbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  &__filter { width: 150px; }
  &__filter-model { width: 180px; }
  &__search { width: 220px; }
  &__spacer { flex: 1; }

  &__table-wrap { overflow-x: auto; }
  &__table {
    width: 100%; border-collapse: collapse; font-size: 13px;
    th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--s2s-color-border-subtle, rgba(255,255,255,0.08)); }
    th { font-weight: 600; color: var(--s2s-color-faint, rgba(245,246,250,0.42)); }
    .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  }
  &__empty { text-align: center; color: var(--s2s-color-faint, rgba(245,246,250,0.42)); padding: 24px 0 !important; }
  &__yes { color: #52c41a; }
  &__no { color: #d4380d; }

  &__pager { display: flex; align-items: center; gap: 10px; justify-content: flex-end; font-size: 12px; color: var(--s2s-color-faint, rgba(245,246,250,0.42)); }

  &__form { display: grid; grid-template-columns: 100px 1fr; gap: 10px 12px; align-items: center; }
  &__switch-row { display: flex; align-items: center; justify-content: space-between; }
}
</style>
