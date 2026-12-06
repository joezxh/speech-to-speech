<template>
  <div class="prw">
    <div class="prw__kpis">
      <div class="prw__kpi">
        <div class="prw__label">{{ t('pipelineManage.plm.kpi.rows') }}</div>
        <div class="prw__value">{{ kpis.rows }}</div>
        <div class="prw__sub">{{ t('pipelineManage.plm.tab.pipelines') }}</div>
      </div>
      <div class="prw__kpi">
        <div class="prw__label">{{ t('pipelineManage.plm.kpi.machines') }}</div>
        <div class="prw__value">{{ kpis.machines }}</div>
        <div class="prw__sub">{{ t('pipelineManage.plm.kpi.machinesSub') }}</div>
      </div>
      <div class="prw__kpi warn">
        <div class="prw__label">{{ t('pipelineManage.plm.kpi.drift') }}</div>
        <div class="prw__value">{{ kpis.drift }}</div>
        <div class="prw__sub">{{ t('pipelineManage.plm.kpi.driftSub') }}</div>
      </div>
      <div class="prw__kpi orange">
        <div class="prw__label">{{ t('pipelineManage.plm.kpi.pending') }}</div>
        <div class="prw__value">{{ kpis.pending }}</div>
        <div class="prw__sub">{{ t('pipelineManage.plm.kpi.pendingSub') }}</div>
      </div>
    </div>
    <div class="prw__wrap">
      <PipelineRowList
        :rows="rows"
        :selected-id="selectedId"
        :q="q"
        :snapshot-by-row="snapshotByRow"
        :template-name="templateName"
        @update:q="q = $event"
        @select="selectedId = $event"
      />
      <PipelineRowDetail
        :row="selectedRow"
        :snapshot="selectedSnapshot"
        :template-name="selectedTemplateName"
        :can-write="canWrite"
        @validate="(row) => emit('validate', row)"
        @save-as="(row) => emit('save-as', row)"
        @save-draft="(row) => emit('save-draft', row)"
        @dispatch="(row, machineId) => emit('dispatch', row, machineId)"
        @edit="(row) => emit('edit', row)"
      >
        <template #pane="{ pane }">
          <PipelineRowPanes :pane="pane" :row="selectedRow" :overs="selectedOvers" :document="selectedDocument" />
        </template>
      </PipelineRowDetail>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import PipelineRowList from '@/components/pipeline/PipelineRowList.vue'
import PipelineRowDetail from '@/components/pipeline/PipelineRowDetail.vue'
import PipelineRowPanes from '@/components/pipeline/PipelineRowPanes.vue'
import { pipelineManageApi } from '@/features/pipeline/api/pipelineManage'
import {
  aggregateSnapshot,
  pipelineKpis,
  type MachinePipelineOverview,
  type PipelineRowVm,
  type PipelineSnapshotState,
  type TemplateRowVm
} from '@/views/pipeline-manage.viewmodel'

const props = defineProps<{
  rows: PipelineRowVm[]
  overs: MachinePipelineOverview[]
  templates: TemplateRowVm[]
  canWrite: boolean
}>()
const emit = defineEmits<{
  (e: 'validate', row: PipelineRowVm): void
  (e: 'save-as', row: PipelineRowVm): void
  (e: 'save-draft', row: PipelineRowVm): void
  (e: 'dispatch', row: PipelineRowVm, machineId?: string): void
  (e: 'edit', row: PipelineRowVm): void
}>()

const { t } = useI18n()
const q = ref('')
const selectedId = ref<number | null>(props.rows[0]?.id ?? null)

watch(() => props.rows.map((row) => row.id).join(','), () => {
  if (!props.rows.some((row) => row.id === selectedId.value)) {
    selectedId.value = props.rows[0]?.id ?? null
  }
})

const templateName = (id: number): string => props.templates.find((tpl) => tpl.id === id)?.name ?? `template#${id}`

const oversFor = (pipelineId: number | null): MachinePipelineOverview[] =>
  pipelineId === null ? [] : props.overs.filter((over) => over.pipeline.pipelineId === pipelineId)

const snapshotByRow = computed<Record<number, PipelineSnapshotState>>(() =>
  Object.fromEntries(props.rows.map((row) => [row.id, aggregateSnapshot(oversFor(row.id).map((o) => o.snapshotCompare))]))
)

const selectedDocument = ref<Record<string, unknown> | null>(null)
watch(selectedId, (id) => {
  if (id === null) { selectedDocument.value = null; return }
  void pipelineManageApi.getPipelineRow(id)
    .then((detail) => { selectedDocument.value = detail.document })
    .catch((error: unknown) => {
      console.error(error)
      selectedDocument.value = null
    })
}, { immediate: true })

const selectedRow = computed(() => props.rows.find((row) => row.id === selectedId.value) ?? null)
const selectedOvers = computed(() => oversFor(selectedRow.value?.id ?? null))
const selectedSnapshot = computed(() => aggregateSnapshot(selectedOvers.value.map((o) => o.snapshotCompare)))
const selectedTemplateName = computed(() => {
  const id = selectedRow.value?.templateId
  return id === null || id === undefined ? null : templateName(id)
})
const kpis = computed(() => pipelineKpis(props.rows, props.overs, selectedId.value, false))
</script>

<style scoped>
/* 与 PipelineTemplateWorkspace 的 .pt__kpis 对齐：4 列、14px 间距、24px 数值。 */
.prw__kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 14px; }
.prw__kpi {
  background: var(--s2s-color-surface); border: 1px solid var(--s2s-color-border);
  border-radius: var(--s2s-radius-md); padding: 14px 16px; line-height: 1.6154;
}
.prw__label { font-size: 12px; color: var(--s2s-color-muted); }
.prw__value { font-size: 24px; font-weight: 680; margin-top: 6px; font-variant-numeric: tabular-nums; }
.prw__sub { font-size: 11px; color: var(--s2s-color-faint); margin-top: 4px; }
.prw__kpi.warn .prw__value { color: var(--s2s-color-warning); }
.prw__kpi.orange .prw__value { color: var(--s2s-color-accent); }
.prw__wrap { display: grid; grid-template-columns: minmax(260px, 330px) minmax(0, 1fr); gap: 14px; align-items: start; }
@media (max-width: 1100px) { .prw__wrap { grid-template-columns: 1fr; } .prw__kpis { grid-template-columns: repeat(2, 1fr); } }
</style>
