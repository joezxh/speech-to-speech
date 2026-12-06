<template>
  <div class="pp">
    <table v-if="pane === 'pipeline'" class="ptbl">
      <thead><tr>
        <th>role</th><th>block</th><th>backend / kind</th><th>enabled</th>
      </tr></thead>
      <tbody>
        <tr v-for="block in blocks" :key="block.id">
          <td class="mono">{{ block.role }}</td>
          <td class="mono">{{ block.id }}</td>
          <td class="mono">{{ block.backend }}</td>
          <td><a-tag :color="block.enabled ? 'green' : 'orange'">{{ block.enabled ? 'on' : 'off' }}</a-tag></td>
        </tr>
        <tr v-if="!blocks.length"><td colspan="4" class="empty">{{ t('pipelineManage.plm.empty.pipeline') }}</td></tr>
      </tbody>
    </table>
    <p v-if="pane === 'pipeline'" class="pp__foot">{{ nodeCount }} nodes · {{ t('pipelineManage.plm.hint.pipeline') }}</p>

    <table v-else-if="pane === 'globals'" class="ptbl">
      <thead><tr>
        <th>{{ t('pipelineManage.plm.col.param') }}</th>
        <th>{{ t('pipelineManage.plm.col.expected') }}</th>
        <th>{{ t('pipelineManage.plm.col.actual') }}</th>
        <th>{{ t('pipelineManage.plm.col.draft') }}</th>
        <th>{{ t('pipelineManage.plm.col.effect') }}</th>
        <th>{{ t('pipelineManage.plm.col.drift') }}</th>
      </tr></thead>
      <tbody>
        <tr v-for="param in paramRows" :key="param.key">
          <td class="mono">{{ param.key }}</td>
          <td class="mono">{{ param.expected ?? '—' }}</td>
          <td class="mono">{{ param.actual ?? '—' }}</td>
          <td class="mono">{{ param.draft ?? '—' }}</td>
          <td><a-tag :color="effectTone(param.effect) === 'hot' ? 'blue' : 'orange'">
            {{ t(`pipelineManage.plm.effect.${effectTone(param.effect)}`) }}
          </a-tag></td>
          <td><a-tag v-if="param.drift" color="orange">{{ t('pipelineManage.plm.col.drift') }}</a-tag><span v-else>—</span></td>
        </tr>
        <tr v-if="!paramRows.length"><td colspan="6" class="empty">{{ t('pipelineManage.plm.empty.params') }}</td></tr>
      </tbody>
    </table>

    <table v-else-if="pane === 'models'" class="ptbl">
      <thead><tr>
        <th>{{ t('pipelineManage.plm.col.model') }}</th>
        <th>{{ t('pipelineManage.plm.col.drift') }}</th>
      </tr></thead>
      <tbody>
        <tr v-for="model in modelRows" :key="model"><td class="mono">{{ model }}</td><td>—</td></tr>
        <tr v-if="!modelRows.length"><td colspan="2" class="empty">{{ t('pipelineManage.plm.empty.models') }}</td></tr>
      </tbody>
    </table>

    <table v-else-if="pane === 'services'" class="ptbl">
      <thead><tr><th>{{ t('pipelineManage.plm.col.service') }}</th></tr></thead>
      <tbody>
        <tr v-for="service in serviceRows" :key="service"><td class="mono">{{ service }}</td></tr>
        <tr v-if="!serviceRows.length"><td colspan="1" class="empty">{{ t('pipelineManage.plm.empty.services') }}</td></tr>
      </tbody>
    </table>

    <table v-else-if="pane === 'doc'" class="ptbl">
      <thead><tr><th>field</th><th>value</th></tr></thead>
      <tbody>
        <tr v-for="[key, value] in docPairs" :key="key"><td class="mono">{{ key }}</td><td class="mono">{{ value }}</td></tr>
      </tbody>
    </table>

    <table v-else class="ptbl">
      <thead><tr>
        <th>{{ t('pipelineManage.plm.col.machine') }}</th>
        <th>state</th><th>{{ t('pipelineManage.plm.col.snapshot') }}</th>
        <th>{{ t('pipelineManage.plm.col.lastReport') }}</th>
      </tr></thead>
      <tbody>
        <tr v-for="over in overs" :key="over.machineId">
          <td class="mono">{{ over.machineId }}</td>
          <td><a-tag :color="over.state === 'ok' ? 'green' : 'red'">{{ over.state }}</a-tag></td>
          <td><a-tag :color="SNAPSHOT_TAG[over.snapshotCompare]">{{ t(`pipelineManage.plm.snapshot.${over.snapshotCompare}`) }}</a-tag></td>
          <td class="mono">{{ over.lastReportAt ?? '—' }}</td>
        </tr>
        <tr v-if="!overs.length"><td colspan="4" class="empty">{{ t('pipelineManage.plm.empty.machines') }}</td></tr>
      </tbody>
    </table>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { MachinePipelineOverview, MachineParamRow } from '@/api/machines'
import { effectTone, type PipelineRowVm, type PipelineSnapshotState } from '@/views/pipeline-manage.viewmodel'

const props = defineProps<{
  pane: string
  row: PipelineRowVm | null
  overs: MachinePipelineOverview[]
  document: Record<string, unknown> | null
}>()

const { t } = useI18n()
const SNAPSHOT_TAG: Record<PipelineSnapshotState, string> = {
  match: 'green', drift: 'orange', offline: 'red', unknown: 'default'
}

const blocks = computed(() => {
  const raw = (props.document?.blocks ?? {}) as Record<string, Record<string, unknown>>
  const stages = (props.document?.pipelines ?? {}) as Record<string, { stages?: Record<string, string> }>
  return Object.entries(raw).map(([id, block]) => {
    let role = '—'
    for (const pipe of Object.values(stages)) {
      const matched = Object.entries(pipe.stages ?? {}).find(([, blockId]) => blockId === id)
      if (matched) { role = matched[0]; break }
    }
    return { id, role, backend: String(block.backend ?? block.kind ?? '—'), enabled: block.enabled !== false }
  })
})

const paramRows = computed<MachineParamRow[]>(() => {
  const seen = new Set<string>()
  const rows: MachineParamRow[] = []
  for (const over of props.overs) {
    for (const param of over.paramsSummary?.rows ?? []) {
      if (seen.has(param.key)) continue
      seen.add(param.key)
      rows.push(param)
    }
  }
  return rows
})

const nodeCount = computed(() => Object.keys((props.document?.nodes ?? {}) as Record<string, unknown>).length)
const modelRows = computed(() => [...new Set(props.overs.flatMap((o) => o.modelsSummary ?? []))])
const serviceRows = computed(() => [...new Set(props.overs.flatMap((o) => o.servicesSummary ?? []))])
const docPairs = computed<[string, string][]>(() => [
  ['schema_version', `v${props.row?.schemaVersion ?? '—'}`],
  ['revision', `r${props.row?.revision ?? '—'}`],
  ['spec_hash', props.overs.find((o) => o.specHash)?.specHash ?? '—'],
  ['last_ack', props.overs.find((o) => o.lastReportAt)?.lastReportAt ?? '—'],
  ['published_status', `${t('pipelineManage.plm.pub.none2')} (${t('pipelineManage.plm.pub.unsupported')})`]
])
</script>

<style scoped>
.pp { overflow-x: auto; }
.ptbl { width: 100%; border-collapse: collapse; font-size: 12px; }
.ptbl th {
  text-align: left; font-weight: 500; color: var(--s2s-color-muted);
  padding: 8px 10px; border-bottom: 1px solid var(--s2s-color-border); white-space: nowrap;
}
.ptbl td { padding: 8px 10px; border-bottom: 1px solid var(--s2s-color-border); color: var(--s2s-color-text); }
.ptbl tr:hover td { background: var(--s2s-color-surface-2); }
.mono { font-family: var(--s2s-font-mono); }
.empty { color: var(--s2s-color-muted); font-style: italic; text-align: center; }
.pp__foot { font-size: 11px; color: var(--s2s-color-muted); margin: 10px 0 0; }
</style>
