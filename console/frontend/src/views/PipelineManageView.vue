<script setup lang="ts">
/**
 * 管线管理落地页（设计 2026-12-01 §5.2/§5.3）：双 Tab——管线（非模板行）与模板。
 * 模板 CRUD/另存为模板/用作草稿/删除守卫；行点击进编辑器（pipeline_id 上下文）。
 */
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { formatTime } from '@/utils/format'
import {
  extractInUseDetail,
  isNameConflict,
  isSchemaMismatch,
  pipelineManageApi,
  type PipelineRowDetail,
  type TemplateValidateResponse
} from '@/features/pipeline/api/pipelineManage'
import {
  mapPipelineRows,
  mapTemplateRows,
  templateDeletable,
  toEditorQuery,
  type PipelineRowVm,
  type PipelineTab,
  type TemplateRowVm
} from '@/views/pipeline-manage.viewmodel'

const { t } = useI18n()
const router = useRouter()
const toast = useToast()
const auth = useAuthStore()

const activeTab = ref<PipelineTab>('pipelines')
const loading = ref(false)
const loadError = ref<string | null>(null)
const pipelineRows = ref<PipelineRowVm[]>([])
const templateRows = ref<TemplateRowVm[]>([])

const canWrite = computed(() => auth.hasPermission('console:pipeline-template:write'))

async function load(): Promise<void> {
  loading.value = true
  loadError.value = null
  try {
    const [rows, tpls] = await Promise.all([pipelineManageApi.listPipelineRows(), pipelineManageApi.listTemplates()])
    pipelineRows.value = mapPipelineRows(rows)
    templateRows.value = mapTemplateRows(tpls)
  } catch (err) {
    loadError.value = t('pipelineManage.error.load', { msg: err instanceof Error ? err.message : String(err) })
  } finally {
    loading.value = false
  }
}
onMounted(load)

function openEditor(row: { id: number; profile: string | null; isTemplate: boolean }): void {
  void router.push({ name: 'pipeline', query: toEditorQuery(row) })
}

// ── 另存为模板 ────────────────────────────────────────────────────────────
const saveAsOpen = ref(false)
const saveAsForm = reactive({ pipelineId: 0, name: '', description: '', sourceName: '' })

function openSaveAs(row: PipelineRowVm): void {
  if (!canWrite.value) return
  saveAsForm.pipelineId = row.id
  saveAsForm.sourceName = row.name
  saveAsForm.name = `${row.name} template`
  saveAsForm.description = ''
  saveAsOpen.value = true
}

async function submitSaveAs(): Promise<void> {
  try {
    const tpl = await pipelineManageApi.saveAsTemplate(saveAsForm.pipelineId, {
      name: saveAsForm.name,
      description: saveAsForm.description
    })
    saveAsOpen.value = false
    toast.push(t('pipelineManage.saveAs.ok', { name: tpl.name }))
    activeTab.value = 'templates'
    await load()
  } catch (err) {
    if (isNameConflict(err)) toast.push(t('pipelineManage.error.nameConflict'))
    else toast.push(err instanceof Error ? err.message : String(err))
  }
}

// ── 用作草稿 ──────────────────────────────────────────────────────────────
const applyOpen = ref(false)
const applyForm = reactive({ templateId: 0, templateName: '', profile: '' })
const applyError = ref<string | null>(null)

const profileOptions = computed(() =>
  pipelineRows.value.map((r) => ({ value: r.profile ?? '', label: r.profile ?? '' }))
)

function openApply(row: TemplateRowVm): void {
  if (!canWrite.value) return
  applyForm.templateId = row.id
  applyForm.templateName = row.name
  applyForm.profile = profileOptions.value[0]?.value ?? ''
  applyError.value = null
  applyOpen.value = true
}

async function submitApply(): Promise<void> {
  applyError.value = null
  try {
    const row = await pipelineManageApi.applyDraft(applyForm.templateId, { profile: applyForm.profile })
    applyOpen.value = false
    toast.push(t('pipelineManage.apply.ok', { t: applyForm.templateName, p: row.profile ?? '' }))
    await load()
    openEditor(row)
  } catch (err) {
    if (isSchemaMismatch(err)) {
      // 后端 409 detail 携带 templateSchema/draftSchema（pipe_template_service.apply_draft）。
      const detail = (err as unknown as { detail?: Array<Record<string, unknown>> }).detail ?? []
      const meta = detail.find((d) => 'templateSchema' in d) as { templateSchema?: number; draftSchema?: number } | undefined
      applyError.value = t('pipelineManage.apply.schemaMismatch', {
        t: meta?.templateSchema ?? '?',
        p: meta?.draftSchema ?? '?'
      })
    } else applyError.value = err instanceof Error ? err.message : String(err)
  }
}

// ── 删除守卫（从严：任何状态引用即拒） ────────────────────────────────────
const deleteGuard = reactive({
  open: false,
  row: null as TemplateRowVm | null,
  versions: [] as Array<{ version: number; profile: string; status: string }>
})

async function onDelete(row: TemplateRowVm): Promise<void> {
  if (!canWrite.value || !templateDeletable(row)) return
  try {
    await pipelineManageApi.deleteTemplate(row.id)
    toast.push(t('pipelineManage.del.ok'))
    await load()
  } catch (err) {
    const inUse = extractInUseDetail(err)
    if (inUse) {
      deleteGuard.row = row
      deleteGuard.versions = inUse.versions
      deleteGuard.open = true
    } else {
      toast.push(err instanceof Error ? err.message : String(err))
    }
  }
}

// ── 模板新增/编辑抽屉 ────────────────────────────────────────────────────
const formOpen = ref(false)
const form = reactive({
  id: null as number | null,
  name: '',
  description: '',
  docText: '',
  revision: undefined as number | undefined
})
const formError = ref<string | null>(null)
const validating = ref(false)
const validationResult = ref<TemplateValidateResponse | null>(null)
// 校验摘要（错误/警告计数）在 setup 侧算好，模板不做 TS 表达式。
const validationSummary = computed(() => {
  const result = validationResult.value
  if (!result) return null
  const errors = result.diagnostics.filter((d) => d.level === 'error').length
  return { errors, warnings: result.diagnostics.length - errors, ok: result.ok, mode: result.mode }
})

function openCreate(): void {
  form.id = null
  form.name = ''
  form.description = ''
  form.docText = ''
  form.revision = undefined
  validationResult.value = null
  formError.value = null
  formOpen.value = true
}

async function openEdit(row: TemplateRowVm): Promise<void> {
  const detail = await pipelineManageApi.getTemplate(row.id)
  form.id = row.id
  form.name = detail.name
  form.description = detail.description
  form.docText = JSON.stringify(detail.document ?? {}, null, 2)
  form.revision = undefined
  validationResult.value = null
  formError.value = null
  formOpen.value = true
}

function parsedDoc(): Record<string, unknown> | null {
  try {
    return JSON.parse(form.docText) as Record<string, unknown>
  } catch (err) {
    formError.value = t('pipelineManage.form.docInvalid', { msg: err instanceof Error ? err.message : String(err) })
    return null
  }
}

async function runValidate(): Promise<void> {
  const doc = parsedDoc()
  if (!doc) return
  validating.value = true
  formError.value = null
  try {
    validationResult.value = await pipelineManageApi.validateTemplate({ document: doc })
  } catch (err) {
    formError.value = err instanceof Error ? err.message : String(err)
  } finally {
    validating.value = false
  }
}

async function submitForm(): Promise<void> {
  const doc = parsedDoc()
  if (!doc) return
  try {
    if (form.id === null) await pipelineManageApi.createTemplate({ name: form.name, description: form.description, document: doc })
    else await pipelineManageApi.updateTemplate(form.id, { name: form.name, description: form.description, document: doc, revision: form.revision })
    formOpen.value = false
    toast.push(t('pipelineManage.saveAs.ok', { name: form.name }))
    activeTab.value = 'templates'
    await load()
  } catch (err) {
    if (isNameConflict(err)) formError.value = t('pipelineManage.error.nameConflict')
    else formError.value = err instanceof Error ? err.message : String(err)
  }
}

async function loadDocFromRow(profile: string): Promise<void> {
  const rows = await pipelineManageApi.listPipelineRows()
  const row = rows.find((r) => r.profile === profile)
  if (!row) return
  const detail: PipelineRowDetail = await pipelineManageApi.getPipelineRow(row.id)
  form.docText = JSON.stringify(detail.document ?? {}, null, 2)
  validationResult.value = null
}

function templateNameById(id: number): string {
  const tpl = templateRows.value.find((r) => r.id === id)
  return tpl ? tpl.name : `#${id}`
}
</script>

<template>
  <div class="pm">
    <header class="pm__head">
      <div>
        <h2>{{ t('pipelineManage.title') }}</h2>
        <p class="muted">{{ t('pipelineManage.desc') }}</p>
      </div>
      <a-button v-if="canWrite" type="primary" @click="openCreate">
        {{ t('pipelineManage.action.newTemplate') }}
      </a-button>
    </header>

    <a-tabs v-model:active-key="activeTab">
      <a-tab-pane key="pipelines" :tab="t('pipelineManage.tabs.pipelines')">
        <a-alert v-if="loadError" type="error" :message="loadError" show-icon class="pm__alert" />
        <p class="muted small">{{ t('pipelineManage.tabHint.pipelines') }}</p>
        <a-table
          :data-source="pipelineRows"
          :loading="loading"
          :row-key="(r: PipelineRowVm) => r.id"
          size="middle"
          :pagination="{ pageSize: 10 }"
        >
          <a-table-column :title="t('pipelineManage.col.pipeline')" data-index="name">
            <template #default="{ record }">
              <a @click.prevent="openEditor(record)" href="#">{{ record.name }}</a>
            </template>
          </a-table-column>
          <a-table-column :title="t('pipelineManage.col.profile')" data-index="profile" width="110">
            <template #default="{ record }">
              <a-tag :color="record.profile === 'prod' ? 'green' : 'orange'">{{ record.profile }}</a-tag>
            </template>
          </a-table-column>
          <a-table-column :title="t('pipelineManage.col.published')" width="160">
            <template #default="{ record }">
              <template v-if="record.published">
                <b>v{{ record.published.version }}</b>
                <a-tag>{{ t(record.statusKey!) }}</a-tag>
              </template>
              <span v-else class="muted">{{ t('pipelineManage.published.none') }}</span>
            </template>
          </a-table-column>
          <a-table-column :title="t('pipelineManage.col.schema')" width="90">
            <template #default="{ record }">
              <a-tag :color="record.schemaVersion === 2 ? 'default' : 'red'">v{{ record.schemaVersion }}</a-tag>
            </template>
          </a-table-column>
          <a-table-column :title="t('pipelineManage.col.nodes')" data-index="nodeCount" width="90" />
          <a-table-column :title="t('pipelineManage.col.rev')" data-index="revision" width="100" />
          <a-table-column :title="t('pipelineManage.col.template')" width="180">
            <template #default="{ record }">
              <span v-if="record.templateId">{{ templateNameById(record.templateId) }}</span>
              <a-tag v-else color="cyan">{{ t('pipelineManage.source.direct') }}</a-tag>
            </template>
          </a-table-column>
          <a-table-column :title="t('pipelineManage.col.machines')" data-index="machineCount" width="100" />
          <a-table-column :title="t('pipelineManage.col.updatedAt')" width="150">
            <template #default="{ record }">{{ formatTime(record.updatedAt) }}</template>
          </a-table-column>
          <a-table-column :title="t('common.actions')" width="200">
            <template #default="{ record }">
              <a-button size="small" type="link" @click="openEditor(record)">{{ t('pipelineManage.action.edit') }}</a-button>
              <a-button v-if="canWrite" size="small" type="link" @click="openSaveAs(record)">
                {{ t('pipelineManage.action.saveAsTemplate') }}
              </a-button>
            </template>
          </a-table-column>
        </a-table>
      </a-tab-pane>

      <a-tab-pane key="templates" :tab="t('pipelineManage.tabs.templates')">
        <a-alert v-if="loadError" type="error" :message="loadError" show-icon class="pm__alert" />
        <p class="muted small">{{ t('pipelineManage.tabHint.templates') }}</p>
        <a-table
          :data-source="templateRows"
          :loading="loading"
          :row-key="(r: TemplateRowVm) => r.id"
          size="middle"
          :pagination="{ pageSize: 10 }"
        >
          <a-table-column :title="t('pipelineManage.col.pipeline')" data-index="name">
            <template #default="{ record }">
              <a @click.prevent="openEditor(record)" href="#"><b>{{ record.name }}</b></a>
              <div class="muted small">{{ record.description }}</div>
            </template>
          </a-table-column>
          <a-table-column :title="t('pipelineManage.col.schema')" width="90">
            <template #default="{ record }">
              <a-tag :color="record.schemaVersion === 2 ? 'default' : 'red'">v{{ record.schemaVersion }}</a-tag>
            </template>
          </a-table-column>
          <a-table-column :title="t('pipelineManage.col.nodes')" data-index="nodeCount" width="90" />
          <a-table-column :title="t('pipelineManage.col.usage')" width="200">
            <template #default="{ record }">
              <a-tag v-if="record.usageKind === 'referenced'" color="blue">
                {{ t('pipelineManage.usage.versions', { v: record.usage.referencedVersions, m: record.usage.machineCount }) }}
              </a-tag>
              <a-tag v-else color="red">{{ t('pipelineManage.usage.unreferenced') }}</a-tag>
            </template>
          </a-table-column>
          <a-table-column :title="t('pipelineManage.col.lastPublished')" width="150">
            <template #default="{ record }">{{ formatTime(record.usage.lastPublishedAt) }}</template>
          </a-table-column>
          <a-table-column :title="t('pipelineManage.col.updatedAt')" width="150">
            <template #default="{ record }">{{ formatTime(record.updatedAt) }}</template>
          </a-table-column>
          <a-table-column :title="t('common.actions')" width="240">
            <template #default="{ record }">
              <a-button size="small" type="link" @click="openEdit(record)">{{ t('pipelineManage.action.edit') }}</a-button>
              <a-button v-if="canWrite" size="small" type="link" @click="openApply(record)">
                {{ t('pipelineManage.action.applyDraft') }}
              </a-button>
              <a-button
                v-if="canWrite"
                size="small"
                type="link"
                danger
                :disabled="!templateDeletable(record)"
                @click="onDelete(record)"
              >
                {{ t('common.delete') }}
              </a-button>
            </template>
          </a-table-column>
        </a-table>
      </a-tab-pane>
    </a-tabs>

    <!-- 另存为模板 -->
    <a-modal v-model:open="saveAsOpen" :title="t('pipelineManage.saveAs.title')" @ok="submitSaveAs">
      <p class="muted small">{{ t('pipelineManage.col.pipeline') }}: {{ saveAsForm.sourceName }}</p>
      <a-input v-model:value="saveAsForm.name" :placeholder="t('pipelineManage.saveAs.name')" class="pm__field" />
      <a-input v-model:value="saveAsForm.description" :placeholder="t('pipelineManage.saveAs.desc')" class="pm__field" />
    </a-modal>

    <!-- 用作草稿 -->
    <a-modal v-model:open="applyOpen" :title="t('pipelineManage.apply.title')" @ok="submitApply">
      <p class="muted small">{{ applyForm.templateName }}</p>
      <a-select
        v-model:value="applyForm.profile"
        :options="profileOptions"
        :placeholder="t('pipelineManage.apply.profile')"
        class="pm__field"
      />
      <a-alert
        v-if="applyError"
        type="error"
        :message="applyError"
        show-icon
        class="pm__alert"
      />
      <p class="muted small">{{ t('pipelineManage.apply.confirmOverwrite') }}</p>
    </a-modal>

    <!-- 删除守卫：被引用即拒，展示明细与解除指引 -->
    <a-modal v-model:open="deleteGuard.open" :title="t('pipelineManage.del.title')">
      <template #footer>
        <a-button @click="deleteGuard.open = false">{{ t('common.cancel') }}</a-button>
      </template>
      <a-alert type="error" :message="t('pipelineManage.del.inUse')" show-icon />
      <ul class="pm__refs">
        <li v-for="v in deleteGuard.versions" :key="v.version" class="mono small">
          v{{ v.version }} · {{ v.profile }} · {{ v.status }}
        </li>
      </ul>
      <p class="muted small">{{ t('pipelineManage.del.guide') }}</p>
    </a-modal>

    <!-- 模板新增/编辑 -->
    <a-modal v-model:open="formOpen" :title="form.id === null ? t('pipelineManage.form.newTitle') : t('pipelineManage.form.editTitle', { name: form.name })" width="720px" @ok="submitForm">
      <a-input v-model:value="form.name" :placeholder="t('pipelineManage.form.name')" class="pm__field" />
      <a-input v-model:value="form.description" :placeholder="t('pipelineManage.form.desc')" class="pm__field" />
      <a-select
        :placeholder="t('pipelineManage.form.loadFromRow')"
        :options="profileOptions"
        class="pm__field"
        @change="(v: unknown) => loadDocFromRow(String(v))"
      />
      <a-textarea v-model:value="form.docText" :rows="12" class="pm__doc mono" />
      <div v-if="validationResult" class="pm__check">
        <a-tag :color="validationResult.mode === 'engine' ? 'green' : validationResult.mode === 'runtime' ? 'blue' : 'orange'">
          {{ t(`pipelineManage.validate.mode.${validationResult.mode}`) }}
        </a-tag>
        <span v-if="validationSummary?.ok">{{ t('pipelineManage.validate.ok') }}</span>
        <span v-else>{{ t('pipelineManage.validate.failed', { n: validationSummary?.errors ?? 0, w: validationSummary?.warnings ?? 0 }) }}</span>
        <a-tag v-if="validationResult.mode === 'structural'" color="orange">{{ t('pipelineManage.validate.structuralNote') }}</a-tag>
        <ul class="pm__diag">
          <li v-for="(d, i) in validationResult.diagnostics" :key="i" :class="d.level === 'error' ? 'pm__diag-err' : 'pm__diag-warn'">
            {{ d.message }}
          </li>
        </ul>
      </div>
      <a-alert v-if="formError" type="error" :message="formError" show-icon class="pm__alert" />
      <template #footer>
        <a-button :loading="validating" @click="runValidate">{{ t('pipelineManage.form.validate') }}</a-button>
        <a-button @click="formOpen = false">{{ t('common.cancel') }}</a-button>
        <a-button type="primary" @click="submitForm">{{ t('pipelineManage.form.save') }}</a-button>
      </template>
    </a-modal>
  </div>
</template>

<style scoped>
.pm__head { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 12px; }
.pm__field { margin-bottom: 8px; display: block; }
.pm__alert { margin-top: 8px; }
.pm__refs { margin: 8px 0; padding-left: 18px; }
.pm__doc { font-family: var(--font-mono, monospace); }
.pm__check { margin-top: 8px; }
.pm__diag { margin: 6px 0 0; padding-left: 18px; }
.pm__diag-err { color: #cf1322; }
.pm__diag-warn { color: #d46b08; }
.mono { font-family: var(--font-mono, monospace); }
.small { font-size: 12px; }
.muted { color: var(--text-muted, #888); }
</style>
