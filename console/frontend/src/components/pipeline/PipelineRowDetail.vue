<template>
  <div class="prd">
    <template v-if="row">
      <div class="prd__head">
        <b class="mono">{{ row.name }}</b>
        <a-tag :color="row.profile === 'prod' ? 'green' : 'orange'">{{ row.profile || '—' }}</a-tag>
        <a-tag>v{{ row.schemaVersion }}</a-tag>
        <a-tag>rev {{ row.revision }}</a-tag>
        <a-tag color="blue">
          {{ templateName ? t('pipelineManage.plm.ctx.template', { name: templateName }) : t('pipelineManage.plm.src.direct') }}
        </a-tag>
        <a-tag color="orange">{{ t('pipelineManage.plm.pub.none2') }}</a-tag>
        <a-tag color="orange">{{ t('pipelineManage.plm.pub.unsupported') }}</a-tag>
        <a-tag :color="SNAPSHOT_TAG[snapshot]">{{ t(`pipelineManage.plm.snapshot.${snapshot}`) }}</a-tag>
        <span class="prd__spacer"></span>
        <a-button size="small" @click="emit('validate', row)">{{ t('pipelineManage.plm.act.validate') }}</a-button>
        <a-button v-if="canWrite" size="small" @click="emit('save-as', row)">{{ t('pipelineManage.plm.act.saveAsTpl') }}</a-button>
        <a-button v-if="canWrite" size="small" @click="emit('save-draft', row)">{{ t('pipelineManage.plm.act.saveDraft') }}</a-button>
        <a-button size="small" type="primary" @click="emit('dispatch', row)">{{ t('pipelineManage.plm.act.dispatch') }}</a-button>
        <a-button size="small" @click="emit('edit', row)">{{ t('pipelineManage.plm.act.edit') }}</a-button>
      </div>
      <div class="prd__tabs" role="tablist">
        <button
          v-for="tab in PANES"
          :key="tab"
          type="button"
          role="tab"
          :aria-selected="pane === tab"
          class="prd__tab"
          :class="{ active: pane === tab }"
          @click="pane = tab"
        >
          {{ t(`pipelineManage.plm.ws.${tab}`) }}
        </button>
      </div>
      <p class="prd__hint">{{ t(`pipelineManage.plm.hint.${pane}`) }}</p>
      <slot name="pane" :pane="pane" />
    </template>
    <p v-else class="prd__empty">{{ t('pipelineManage.plm.empty.pipelines') }}</p>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import type { PipelineSnapshotState, PipelineRowVm } from '@/views/pipeline-manage.viewmodel'

const props = defineProps<{
  row: PipelineRowVm | null
  snapshot: PipelineSnapshotState
  templateName: string | null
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
const PANES = ['pipeline', 'globals', 'models', 'services', 'doc', 'machines'] as const
type Pane = (typeof PANES)[number]
const pane = ref<Pane>('pipeline')

watch(() => props.row?.id, () => { pane.value = 'pipeline' })

const SNAPSHOT_TAG: Record<PipelineSnapshotState, string> = {
  match: 'green', drift: 'orange', offline: 'red', unknown: 'default'
}
</script>

<style scoped>
.prd {
  background: var(--s2s-color-surface); border: 1px solid var(--s2s-color-border);
  border-radius: var(--s2s-radius-md); padding: 16px 18px; min-width: 0;
}
.prd__head { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.prd__spacer { flex: 1; }
.prd__tabs { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 12px; border-bottom: 1px solid var(--s2s-color-border); }
.prd__tab {
  border: 0; background: transparent; color: var(--s2s-color-muted); cursor: pointer;
  font-size: 12px; padding: 8px 10px; border-bottom: 2px solid transparent;
}
.prd__tab:hover { color: var(--s2s-color-text); }
.prd__tab.active { color: var(--s2s-color-accent); border-bottom-color: var(--s2s-color-accent); }
.prd__hint { font-size: 12px; color: var(--s2s-color-warning); margin: 10px 0 12px; }
.prd__empty { font-size: 12px; color: var(--s2s-color-muted); margin: 0; }
.mono { font-family: var(--s2s-font-mono); }
</style>
