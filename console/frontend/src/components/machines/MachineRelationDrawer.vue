<template>
  <PDrawer :open="open" :title="title" @close="emit('close')">
    <div v-if="loading" class="rel-hint">{{ t('machines.relation.action.refresh') }}…</div>
    <div v-else-if="!detail" class="rel-hint">{{ t('machines.relation.notFound') }}</div>
    <template v-else>
      <section class="rel-sec">
        <h4>{{ t('machines.relation.section.instances') }}</h4>
        <p class="rel-note">{{ t('machines.relation.tip.instanceNote') }}</p>
        <p v-if="!detail.instances.length" class="rel-hint">{{ t('machines.relation.empty.instances') }}</p>
        <table v-else class="tbl">
          <thead>
            <tr>
              <th>{{ t('machines.relation.field.instanceId') }}</th>
              <th>{{ t('machines.relation.field.baseUrl') }}</th>
              <th>{{ t('machines.relation.field.enabled') }}</th>
              <th>{{ t('machines.relation.field.weight') }}</th>
              <th>{{ t('machines.relation.field.labels') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="inst in detail.instances" :key="inst.instanceId">
              <td class="mono">{{ inst.instanceId }}</td>
              <td class="mono">{{ inst.baseUrl || '—' }}</td>
              <td>{{ inst.enabled ? '✓' : '—' }}{{ inst.drainRequested ? ' (drain)' : '' }}</td>
              <td>{{ inst.weight }}</td>
              <td class="mono">{{ labelText(inst.labels) }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section class="rel-sec">
        <h4>{{ t('machines.relation.section.pipeline') }}</h4>
        <p v-if="!detail.pipeline.pipelineId" class="rel-hint">{{ t('machines.relation.empty.pipeline') }}</p>
        <template v-else>
          <div class="rel-kv">
            <span>{{ t('machines.relation.field.pipelineName') }}: <b>{{ detail.pipeline.name }}</b></span>
            <span>{{ t('machines.relation.filters.profile') }}: {{ detail.pipeline.profile }}</span>
            <span>{{ t('machines.relation.field.schemaVersion') }}: {{ detail.pipeline.schemaVersion ?? '—' }}</span>
            <span>{{ t('machines.relation.field.revision') }}: r{{ detail.pipeline.revision ?? '—' }}</span>
            <span>{{ t('machines.relation.field.template') }}: {{ detail.pipeline.templateName || '—' }}</span>
            <span>{{ t('machines.relation.field.source') }}: {{ detail.pipeline.source || '—' }}</span>
            <PBadge :kind="PIPELINE_COMPARE_TONE[detail.pipeline.compare]" :text="t(`machines.relation.compare.${detail.pipeline.compare}`)" />
          </div>
          <p class="rel-note">{{ t('machines.relation.field.publishedUnsupported') }}</p>
          <button type="button" class="btn sm" @click="emit('open-pipeline', detail)">
            {{ t('machines.relation.action.openEditor') }}
          </button>
        </template>
      </section>

      <section class="rel-sec">
        <h4>
          {{ t('machines.relation.section.snapshot') }}
          <PBadge :kind="SNAPSHOT_STATE_TONE[detail.snapshot.state]" :text="t(`machines.relation.snapshotState.${detail.snapshot.state}`)" />
        </h4>
        <p v-if="detail.snapshot.state === 'offline'" class="rel-hint">{{ t('machines.relation.empty.snapshot') }}</p>
        <template v-else>
          <div class="rel-kv">
            <span>{{ t('machines.relation.field.digest') }}: <code>{{ detail.snapshot.digest || '—' }}</code></span>
            <span>{{ t('machines.relation.field.specHash') }}: <code>{{ detail.snapshot.graph.specHash || '—' }}</code></span>
            <span>{{ t('machines.relation.field.reportedAt') }}: {{ formatLastSeen(detail.snapshot.reportedAt) }}</span>
            <span>{{ t('machines.relation.field.generatedAt') }}: {{ detail.snapshot.generatedAt || '—' }}</span>
          </div>
          <div class="rel-kv">
            <span>{{ t('machines.relation.field.catalog') }}: {{ detail.snapshot.catalog.engineVersion || '—' }} ·
              {{ detail.snapshot.catalog.nodeTypeCount }} {{ t('machines.relation.field.nodeTypeCount') }} ·
              {{ detail.snapshot.catalog.backendCount }} {{ t('machines.relation.field.backendCount') }}</span>
            <span class="mono">{{ detail.snapshot.catalog.nodeTypes.join(', ') || '—' }}</span>
            <span>{{ t('machines.relation.field.graph') }}: {{ detail.snapshot.graph.nodeCount }} {{ t('machines.relation.field.nodeCount') }} ·
              {{ detail.snapshot.graph.edgeCount }} {{ t('machines.relation.field.edgeCount') }}</span>
            <span>{{ t('machines.relation.field.engineInfo') }}: {{ detail.snapshot.engineInfo.poolSize ?? '—' }} {{ t('machines.relation.field.poolSize') }}</span>
          </div>
          <div v-if="detail.snapshot.graph.nodes.length" class="rel-kv mono">
            <span v-for="node in detail.snapshot.graph.nodes.slice(0, 12)" :key="node.id">
              {{ node.id }}:{{ node.type }}({{ node.backend }}){{ node.enabled ? '' : ' [off]' }}
            </span>
          </div>
        </template>
      </section>

      <section class="rel-sec">
        <h4>{{ t('machines.relation.section.modelsServices') }}</h4>
        <p v-if="!detail.models.length" class="rel-hint">{{ t('machines.relation.empty.models') }}</p>
        <table v-else class="tbl">
          <thead>
            <tr>
              <th>{{ t('machines.relation.field.modelId') }}</th>
              <th>{{ t('machines.relation.field.name') }}</th>
              <th>{{ t('machines.relation.field.backend') }}</th>
              <th>{{ t('machines.relation.field.minVramGb') }}</th>
              <th>{{ t('machines.relation.field.serviceId') }}</th>
              <th>{{ t('machines.relation.field.agentState') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="model in detail.models" :key="model.modelId">
              <td class="mono">{{ model.modelId }}</td>
              <td>{{ model.name || '—' }}</td>
              <td>{{ model.backendName || '—' }}</td>
              <td>{{ model.minVramGb == null ? '—' : `${model.minVramGb} GB` }}</td>
              <td class="mono">{{ model.services.join(', ') || '—' }}</td>
              <td>
                <PBadge :kind="model.inRegistry ? 'ok' : 'warn'" :text="model.inRegistry ? t('machines.relation.field.inRegistry') : t('machines.relation.field.notInRegistry')" />
                <span class="muted"> {{ model.agentState || '—' }}</span>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="!detail.services.length" class="rel-hint">{{ t('machines.relation.empty.services') }}</p>
        <table v-else class="tbl">
          <thead>
            <tr>
              <th>{{ t('machines.relation.field.serviceId') }}</th>
              <th>{{ t('machines.relation.field.port') }}</th>
              <th>{{ t('machines.relation.field.endpoint') }}</th>
              <th>{{ t('machines.relation.field.state') }}</th>
              <th>{{ t('machines.relation.field.agentState') }}</th>
              <th>{{ t('machines.relation.field.startupParams') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="svc in detail.services" :key="svc.serviceId">
              <td class="mono">{{ svc.serviceId }}</td>
              <td class="mono">{{ svc.port ?? '—' }}</td>
              <td class="mono">{{ svc.endpoint || '—' }}</td>
              <td>{{ svc.state || '—' }}{{ svc.registered ? '' : ` (${t('machines.relation.field.notRegistered')})` }}</td>
              <td>{{ svc.agentState || '—' }}{{ svc.verifiedAt ? ` · ${formatLastSeen(svc.verifiedAt)}` : '' }}</td>
              <td class="mono">{{ objectText(svc.startupParams) }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section class="rel-sec">
        <h4>{{ t('machines.relation.section.params') }}</h4>
        <div class="rel-kv">
          <span>{{ t('machines.relation.columns.drift') }}: {{ detail.params.driftCount }}</span>
          <span>{{ t('machines.relation.filters.drift') }}: {{ detail.params.pendingCount }}</span>
          <span>{{ t('machines.relation.field.readOnly') }}</span>
          <button type="button" class="btn sm" @click="emit('all-params', detail)">{{ t('machines.relation.action.allParams') }}</button>
        </div>
        <p v-if="!detail.params.rows.length" class="rel-hint">{{ t('machines.relation.empty.params') }}</p>
        <MachineParamDraftEditor
          v-else
          :machine-id="detail.machine.machineId"
          :params="detail.params.rows"
          @changed="emit('params-changed', detail)"
          @error="(text: string) => emit('notice', text)"
        />
      </section>

      <section class="rel-sec">
        <h4>{{ t('machines.relation.section.cluster') }}</h4>
        <p v-if="!detail.cluster.name" class="rel-hint">{{ t('machines.relation.empty.cluster') }}</p>
        <div v-else class="rel-kv">
          <span>{{ t('machines.relation.filters.cluster') }}: <b>{{ detail.cluster.name }}</b></span>
          <span>{{ t('machines.relation.field.baselineProfile') }}: {{ detail.cluster.baselineProfile || '—' }}</span>
          <span>{{ t('machines.relation.field.memberCount') }}: {{ detail.cluster.memberCount }}</span>
          <span>{{ t('machines.relation.field.policy') }}: {{ detail.cluster.policy || '—' }}</span>
          <span>{{ t('machines.relation.field.note') }}: {{ detail.cluster.note || '—' }}</span>
          <span>{{ t('machines.relation.field.profileSource') }}: {{ profileSourceLabel(detail.machine.profileSource) }}</span>
        </div>
      </section>

      <section class="rel-sec">
        <h4>{{ t('machines.relation.section.ops') }}</h4>
        <p class="rel-note">{{ t('machines.relation.tip.deployHint') }}</p>
        <div class="rel-actions">
          <button type="button" class="btn sm" @click="emit('collect', detail)">{{ t('machines.relation.action.collect') }}</button>
          <button type="button" class="btn sm primary" @click="emit('deploy', detail)">{{ t('machines.relation.action.deploy') }}</button>
          <button type="button" class="btn sm" @click="emit('sessions-update', detail)">{{ t('machines.relation.action.sessionsUpdate') }}</button>
          <button type="button" class="btn sm" @click="emit('reboot', detail)">{{ t('machines.relation.action.reboot') }}</button>
          <button type="button" class="btn sm" @click="emit('verify', detail)">{{ t('machines.relation.action.verify') }}</button>
          <button type="button" class="btn sm ghost" @click="emit('refresh', detail)">{{ t('machines.relation.action.refresh') }}</button>
        </div>
        <p class="rel-note">{{ t('machines.relation.tip.verifyHint') }}</p>
      </section>
    </template>
  </PDrawer>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import PBadge from '@/components/proto/PBadge.vue'
import PDrawer from '@/components/proto/PDrawer.vue'
import MachineParamDraftEditor from '@/components/machines/MachineParamDraftEditor.vue'
import {
  formatLastSeen,
  PIPELINE_COMPARE_TONE,
  SNAPSHOT_STATE_TONE,
  type MachineRelationDetail
} from '@/views/machines.viewmodel'

const props = defineProps<{
  open: boolean
  machineId: string
  detail?: MachineRelationDetail | null
  loading?: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'collect', detail: MachineRelationDetail): void
  (e: 'deploy', detail: MachineRelationDetail): void
  (e: 'sessions-update', detail: MachineRelationDetail): void
  (e: 'reboot', detail: MachineRelationDetail): void
  (e: 'verify', detail: MachineRelationDetail): void
  (e: 'open-pipeline', detail: MachineRelationDetail): void
  (e: 'all-params', detail: MachineRelationDetail): void
  (e: 'params-changed', detail: MachineRelationDetail): void
  (e: 'notice', text: string): void
  (e: 'refresh', detail: MachineRelationDetail): void
}>()

const { t } = useI18n()

const title = computed(() => `${t('machines.relation.action.openRelation')} · ${props.machineId}`)

function labelText(labels: Record<string, unknown>): string {
  return Object.entries(labels ?? {}).map(([k, v]) => `${k}=${String(v)}`).join(', ') || '—'
}

function objectText(value: Record<string, unknown>): string {
  return Object.entries(value ?? {}).map(([k, v]) => `${k}=${String(v)}`).join(', ') || '—'
}

function profileSourceLabel(source: string): string {
  if (source === 'machine') return t('machines.relation.field.profileSourceMachine')
  if (source === 'cluster') return t('machines.relation.field.profileSourceCluster')
  return t('machines.relation.field.profileSourceDefault')
}
</script>

<style scoped lang="less">
.rel-sec {
  border-left: 2px solid var(--s2s-color-primary);
  padding-left: 10px;
  margin-bottom: 18px;
}
.rel-sec h4 { font-size: 13px; font-weight: 600; margin: 0 0 8px; display: flex; gap: 8px; align-items: center; }
.rel-kv { display: flex; flex-wrap: wrap; gap: 6px 14px; font-size: 12px; margin-bottom: 8px; }
.rel-kv code { font-family: var(--s2s-font-mono); }
.rel-note, .rel-hint { font-size: 11px; color: var(--s2s-color-muted); margin: 4px 0 8px; }
.rel-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.muted { color: var(--s2s-color-muted); }
</style>
