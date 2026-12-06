<template>
  <div class="prl">
    <div class="prl__head">
      <a-input
        :value="q"
        :placeholder="t('pipelineManage.plm.search')"
        allow-clear
        class="prl__search"
        @update:value="(value: string) => emit('update:q', value)"
      />
    </div>
    <p v-if="!visible.length" class="prl__empty">{{ t('pipelineManage.plm.empty.pipelines') }}</p>
    <div
      v-for="row in visible"
      :key="row.id"
      class="prl__item"
      :class="{ sel: row.id === selectedId }"
      role="button"
      tabindex="0"
      @click="emit('select', row.id)"
      @keydown.enter="emit('select', row.id)"
    >
      <div class="prl__nm mono">{{ row.name }}</div>
      <div class="prl__ds">{{ t('pipelineManage.col.profile') }}: {{ row.profile || '—' }}</div>
      <div class="prl__mt">
        <a-tag :color="row.schemaVersion === 2 ? 'default' : 'orange'">v{{ row.schemaVersion }}</a-tag>
        <a-tag>rev {{ row.revision }}</a-tag>
        <a-tag :color="row.sourceKind === 'template' ? 'blue' : 'orange'">
          {{ row.sourceKind === 'template' ? t('pipelineManage.plm.ctx.template', { name: templateName(row.templateId!) }) : t('pipelineManage.plm.src.direct') }}
        </a-tag>
        <a-tag :color="SNAPSHOT_TAG[snapshotByRow[row.id] ?? 'unknown']">
          {{ t(`pipelineManage.plm.snapshot.${snapshotByRow[row.id] ?? 'unknown'}`) }}
        </a-tag>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { filterPipelineRows, type PipelineRowVm, type PipelineSnapshotState } from '@/views/pipeline-manage.viewmodel'

const props = defineProps<{
  rows: PipelineRowVm[]
  selectedId: number | null
  q: string
  snapshotByRow: Record<number, PipelineSnapshotState>
  templateName: (id: number) => string
}>()
const emit = defineEmits<{
  (e: 'update:q', value: string): void
  (e: 'select', id: number): void
}>()

const { t } = useI18n()
const visible = computed(() => filterPipelineRows(props.rows, props.q))

const SNAPSHOT_TAG: Record<PipelineSnapshotState, string> = {
  match: 'green', drift: 'orange', offline: 'red', unknown: 'default'
}
</script>

<style scoped>
.prl__head { display: flex; gap: 10px; margin-bottom: 12px; }
.prl__search { flex: 1; min-width: 140px; }
.prl__empty { font-size: 12px; color: var(--s2s-color-muted); padding: 12px; margin: 0; }
.prl__item {
  padding: 12px 14px; margin-bottom: 8px; cursor: pointer;
  background: var(--s2s-color-surface); border: 1px solid var(--s2s-color-border);
  border-radius: var(--s2s-radius-md);
  transition: border-color 120ms ease, background-color 120ms ease;
}
.prl__item:hover { border-color: var(--s2s-color-accent); }
.prl__item.sel { border-color: var(--s2s-color-accent); background: var(--s2s-color-surface-2); }
.prl__nm { font-size: 13px; font-weight: 600; color: var(--s2s-color-text); }
.prl__ds { font-size: 11px; color: var(--s2s-color-muted); margin-top: 4px; }
.prl__mt { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 8px; }
.mono { font-family: var(--s2s-font-mono); }
</style>
