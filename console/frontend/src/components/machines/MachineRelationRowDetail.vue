<template>
  <div class="rel-row-detail">
    <div class="rel-line">
      <strong>{{ t('machines.relation.section.pipeline') }}</strong>
      <a v-if="row.pipeline.pipelineId" href="#" class="pipe-link" @click.prevent="emit('open-editor', row)">
        {{ row.pipeline.name || row.pipeline.templateName || row.profile }}
      </a>
      <span v-else class="muted">—</span>
      <PBadge :kind="PIPELINE_COMPARE_TONE[row.pipelineCompare]" :text="t(`machines.relation.compare.${row.pipelineCompare}`)" />
      <span class="muted mono">r{{ row.pipeline.revision ?? '—' }} · {{ row.pipeline.schemaVersion ?? '—' }}</span>
      <span class="grow"></span>
      <button type="button" class="btn sm" @click="emit('open-drawer', row)">
        {{ t('machines.relation.action.openRelation') }}
      </button>
    </div>

    <div class="rel-line">
      <strong>{{ t('machines.relation.section.snapshot') }}</strong>
      <PBadge :kind="SNAPSHOT_STATE_TONE[row.snapshot.state]" :text="t(`machines.relation.snapshotState.${row.snapshot.state}`)" />
      <span class="muted mono">{{ row.snapshot.digest || '—' }}</span>
      <span class="muted mono">spec {{ row.snapshot.specHash || '—' }}</span>
      <span class="muted">{{ formatLastSeen(row.snapshot.reportedAt) }}</span>
    </div>

    <div v-if="row.badges.length" class="rel-line badges">
      <PBadge
        v-for="badge in row.badges"
        :key="badge.key"
        :kind="relationBadgeTone(badge.key)"
        :text="t(`machines.relation.badge.${badge.key}`)"
        :title="badge.reason"
      />
    </div>

    <div class="rel-line rel-summary">
      <span>{{ t('machines.relation.columns.instances') }}: {{ row.instances.count }}</span>
      <span>{{ t('machines.relation.columns.models') }}: {{ row.models.count }}</span>
      <span>{{ t('machines.relation.columns.services') }}: {{ row.services.count }}</span>
      <span>{{ t('machines.relation.columns.drift') }}: {{ row.params.driftCount }}</span>
      <span>{{ t('machines.relation.filters.drift') }}: {{ row.params.pendingCount }}</span>
    </div>

    <table v-if="workloads.length" class="tbl rel-wl">
      <thead>
        <tr>
          <th>{{ t('machines.admin.workloadCols.kind') }}</th>
          <th>{{ t('machines.admin.workloadCols.engine') }}</th>
          <th>{{ t('machines.admin.workloadCols.model') }}</th>
          <th>{{ t('machines.admin.workloadCols.port') }}</th>
          <th>{{ t('machines.admin.workloadCols.vramGb') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(wl, idx) in workloads" :key="`${wl.kind}-${wl.port ?? idx}`">
          <td><span class="tag">{{ wl.kind }}</span></td>
          <td class="mono">{{ wl.engine || '—' }}</td>
          <td class="mono">{{ wl.model || '—' }}</td>
          <td class="mono">{{ wl.port ?? '—' }}</td>
          <td>{{ wl.vramGb == null ? '—' : `${wl.vramGb} GB` }}</td>
        </tr>
      </tbody>
    </table>

    <div class="rel-line actions">
      <button type="button" class="btn sm" @click="emit('refresh', row)">{{ t('machines.relation.action.refresh') }}</button>
      <button type="button" class="btn sm" @click="emit('collect', row)">{{ t('machines.relation.action.collect') }}</button>
      <button type="button" class="btn sm" @click="emit('deploy', row)">{{ t('machines.relation.action.deploy') }}</button>
      <button type="button" class="btn sm" @click="emit('verify', row)">{{ t('machines.relation.action.verify') }}</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import PBadge from '@/components/proto/PBadge.vue'
import {
  formatLastSeen,
  PIPELINE_COMPARE_TONE,
  relationBadgeTone,
  SNAPSHOT_STATE_TONE,
  type MachineRelationDetail,
  type MachineRelationRow,
  type MachineRow
} from '@/views/machines.viewmodel'

const props = defineProps<{
  row: MachineRelationRow
  machine: MachineRow | null
  detail?: MachineRelationDetail | null
  loading?: boolean
}>()

const emit = defineEmits<{
  (e: 'open-drawer', row: MachineRelationRow): void
  (e: 'open-editor', row: MachineRelationRow): void
  (e: 'collect', row: MachineRelationRow): void
  (e: 'deploy', row: MachineRelationRow): void
  (e: 'verify', row: MachineRelationRow): void
  (e: 'refresh', row: MachineRelationRow): void
}>()

const { t } = useI18n()

const workloads = computed(() => props.detail?.workloads ?? props.machine?.workloads ?? [])
</script>

<style scoped lang="less">
.rel-row-detail { display: flex; flex-direction: column; gap: 8px; padding: 10px 14px; }
.rel-line { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 12px; }
.rel-line strong { font-weight: 600; }
.rel-line.badges { gap: 6px; }
.rel-summary { color: var(--s2s-color-muted); }
.rel-wl { margin-top: 4px; }
.grow { flex: 1; }
.muted { color: var(--s2s-color-muted); }
.pipe-link { color: var(--s2s-color-primary); }
.actions { padding-top: 4px; }
</style>
