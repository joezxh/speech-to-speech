<script setup lang="ts">
/**
 * 模板管理 ·「管线模板」Tab 宿主。
 *
 * PipelineTemplateWorkspace 工作台 + 「用作草稿」「删除守卫」两个宿主弹窗
 * + 模板/管线行数据加载。与「参数模板」Tab 共用同一菜单入口。
 */
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import PipelineTemplateWorkspace from '@/components/pipeline/PipelineTemplateWorkspace.vue'
import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import {
  extractInUseDetail,
  isSchemaMismatch,
  pipelineManageApi
} from '@/features/pipeline/api/pipelineManage'
import {
  mapPipelineRows,
  mapTemplateRows,
  templateDeletable,
  toEditorQuery,
  type PipelineRowVm,
  type TemplateRowVm
} from '@/views/pipeline-manage.viewmodel'

const { t } = useI18n()
const router = useRouter()
const toast = useToast()
const auth = useAuthStore()

const loading = ref(false)
const loadError = ref<string | null>(null)
const pipelineRows = ref<PipelineRowVm[]>([])
const templateRows = ref<TemplateRowVm[]>([])

const canWrite = computed(() => auth.hasPermission('console:pipeline-template:write'))

async function load(): Promise<void> {
  loading.value = true
  loadError.value = null
  try {
    const [rows, tpls] = await Promise.all([
      pipelineManageApi.listPipelineRows(),
      pipelineManageApi.listTemplates()
    ])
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
    } else {
      applyError.value = err instanceof Error ? err.message : String(err)
    }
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

// ── 工作台事件 ────────────────────────────────────────────────────────────
const workspaceRef = ref<InstanceType<typeof PipelineTemplateWorkspace> | null>(null)

function openCreate(): void {
  workspaceRef.value?.openCreate()
}

defineExpose({ openCreate, reload: load })
</script>

<template>
  <div class="pt-tab">
    <p class="pt-tab__hint">
      <span>{{ t('templates.tabHint.pipeline') }}</span>
    </p>

    <a-alert v-if="loadError" type="error" :message="loadError" show-icon class="pt-tab__alert" />

    <PipelineTemplateWorkspace
      ref="workspaceRef"
      :templates="templateRows"
      :can-write="canWrite"
      :loading="loading"
      @apply-draft="openApply"
      @delete="onDelete"
      @refresh="load"
    />

    <!-- 用作草稿 -->
    <a-modal v-model:open="applyOpen" :title="t('pipelineManage.apply.title')" @ok="submitApply">
      <p class="muted small">{{ applyForm.templateName }}</p>
      <a-select
        v-model:value="applyForm.profile"
        :options="profileOptions"
        :placeholder="t('pipelineManage.apply.profile')"
        class="pt-tab__field"
      />
      <a-alert
        v-if="applyError"
        type="error"
        :message="applyError"
        show-icon
        class="pt-tab__alert"
      />
      <p class="muted small">{{ t('pipelineManage.apply.confirmOverwrite') }}</p>
    </a-modal>

    <!-- 删除守卫：被引用即拒，展示明细与解除指引 -->
    <a-modal v-model:open="deleteGuard.open" :title="t('pipelineManage.del.title')">
      <template #footer>
        <a-button @click="deleteGuard.open = false">{{ t('common.cancel') }}</a-button>
      </template>
      <a-alert type="error" :message="t('pipelineManage.del.inUse')" show-icon />
      <ul class="pt-tab__refs">
        <li v-for="v in deleteGuard.versions" :key="v.version" class="mono small">
          v{{ v.version }} · {{ v.profile }} · {{ v.status }}
        </li>
      </ul>
      <p class="muted small">{{ t('pipelineManage.del.guide') }}</p>
    </a-modal>
  </div>
</template>

<style scoped>
.pt-tab {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

/* 提示条样式与模板管理其它 Tab 保持一致 */
.pt-tab__hint {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 8px;
  font-size: 12px;
  color: var(--s2s-color-warning, #b7791f);
  background: rgba(232, 179, 57, 0.08);
  border: 1px solid rgba(232, 179, 57, 0.35);
  border-radius: var(--s2s-radius-sm, 6px);
  padding: 8px 12px;
  margin: 0;
}

.pt-tab__field {
  display: block;
  margin-bottom: 8px;
}

.pt-tab__alert {
  margin-top: 8px;
}

.pt-tab__refs {
  margin: 8px 0;
  padding-left: 18px;
}

.mono {
  font-family: var(--font-mono, monospace);
}

.small {
  font-size: 12px;
}

.muted {
  color: var(--ant-color-text-secondary, #888);
}
</style>
