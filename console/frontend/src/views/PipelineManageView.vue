<script setup lang="ts">
/**
 * 管线管理落地页（设计 2026-12-01 §5.2/§5.3）：双 Tab——管线（非模板行）与模板。
 * 模板 Tab 为工作台（PipelineTemplateWorkspace）：可视化编排/全局参数/关联模型/
 * 关联服务/文档；另存为模板/用作草稿/删除守卫仍由本页承载。
 */
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import PipelineTemplateWorkspace from '@/components/pipeline/PipelineTemplateWorkspace.vue'
import PipelineRowWorkspace from '@/components/pipeline/PipelineRowWorkspace.vue'
import PipelineRowDispatchModal from '@/components/pipeline/PipelineRowDispatchModal.vue'
import { listMachinePipelineOverviews } from '@/api/machines'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import {
  extractInUseDetail,
  isNameConflict,
  isSchemaMismatch,
  pipelineManageApi
} from '@/features/pipeline/api/pipelineManage'
import {
  mapPipelineRows,
  mapTemplateRows,
  templateDeletable,
  toEditorQuery,
  type MachinePipelineOverview,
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
const machineOverviews = ref<MachinePipelineOverview[]>([])

const canWrite = computed(() => auth.hasPermission('console:pipeline-template:write'))

async function load(): Promise<void> {
  loading.value = true
  loadError.value = null
  try {
    const [rows, tpls, overs] = await Promise.all([
      pipelineManageApi.listPipelineRows(),
      pipelineManageApi.listTemplates(),
      listMachinePipelineOverviews().catch(() => [] as MachinePipelineOverview[])
    ])
    pipelineRows.value = mapPipelineRows(rows)
    templateRows.value = mapTemplateRows(tpls)
    machineOverviews.value = overs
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

async function onValidateRow(row: PipelineRowVm): Promise<void> {
  try {
    const detail = await pipelineManageApi.getPipelineRow(row.id)
    const result = await pipelineManageApi.validateTemplate({ document: detail.document ?? {} })
    if (result.ok) toast.push(t('pipelineManage.plm.validate.ok'))
    else toast.push(t('pipelineManage.plm.validate.fail', { count: result.diagnostics.length }))
  } catch (err) {
    toast.push(err instanceof Error ? err.message : String(err))
  }
}

function onSaveDraft(row: PipelineRowVm): void {
  openEditor(row)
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

// ── 模板工作台 ────────────────────────────────────────────────────────────
const workspaceRef = ref<InstanceType<typeof PipelineTemplateWorkspace> | null>(null)

function openCreate(): void {
  activeTab.value = 'templates'
  // Tab 面板懒渲染：等工作台挂载后再打开新增模态框。
  void nextTick(() => workspaceRef.value?.openCreate())
}

function onWorkspaceApply(row: TemplateRowVm): void {
  openApply(row)
}

function onWorkspaceDelete(row: TemplateRowVm): void {
  void onDelete(row)
}

const dispatchOpen = ref(false)
const dispatchRow = ref<PipelineRowVm | null>(null)
const dispatchOvers = ref<MachinePipelineOverview[]>([])

function onDispatchRow(row: PipelineRowVm, machineId?: string): void {
  dispatchRow.value = row
  dispatchOvers.value = machineId
    ? machineOverviews.value.filter((o) => o.machineId === machineId)
    : machineOverviews.value.filter((o) => o.pipeline.pipelineId === row.id)
  dispatchOpen.value = true
}

function onDeployed(): void {
  toast.push(t('pipelineManage.plm.dispatch.ok'))
  void load()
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
        <p class="pm__note">{{ t('pipelineManage.tabHint.pipelines') }}</p>
        <a-spin :spinning="loading">
          <PipelineRowWorkspace
            :rows="pipelineRows"
            :overs="machineOverviews"
            :templates="templateRows"
            :can-write="canWrite"
            @validate="onValidateRow"
            @save-as="openSaveAs"
            @save-draft="onSaveDraft"
            @dispatch="onDispatchRow"
            @edit="openEditor"
          />
        </a-spin>
      </a-tab-pane>

      <a-tab-pane key="templates" :tab="t('pipelineManage.tabs.templates')">
        <a-alert v-if="loadError" type="error" :message="loadError" show-icon class="pm__alert" />
        <p class="pm__note">{{ t('pipelineManage.tabHint.templates') }}</p>
        <PipelineTemplateWorkspace
          ref="workspaceRef"
          :templates="templateRows"
          :can-write="canWrite"
          :loading="loading"
          @apply-draft="onWorkspaceApply"
          @delete="onWorkspaceDelete"
          @refresh="load"
        />
      </a-tab-pane>
    </a-tabs>

    <PipelineRowDispatchModal
      :open="dispatchOpen"
      :row="dispatchRow"
      :overs="dispatchOvers"
      @close="dispatchOpen = false"
      @deployed="onDeployed"
    />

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
  </div>
</template>

<style scoped>
.pm__head { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 18px; }
.pm__head h2 { margin: 0 0 6px; font-size: 20px; }
.pm__head p { margin: 0; font-size: 13px; color: var(--s2s-color-muted); }
/* 原型 .note（console-refactor-demo.html L110）：warning 色提示条 */
.pm__note { font-size: 12px; color: var(--s2s-color-warning); background: rgba(232, 179, 57, 0.08); border: 1px solid rgba(232, 179, 57, 0.35); border-radius: var(--s2s-radius-sm); padding: 8px 12px; margin: 0 0 14px; }
.pm__field { margin-bottom: 8px; display: block; }
.pm__alert { margin-top: 8px; }
.pm__refs { margin: 8px 0; padding-left: 18px; }
.mono { font-family: var(--font-mono, monospace); }
.small { font-size: 12px; }
.muted { color: var(--text-muted, #888); }
</style>
