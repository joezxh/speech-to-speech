<template>
  <div class="card">
    <h3>
      {{ t('deploy.tab.models') }}
      <span class="spacer"></span>
      <button class="btn sm" :disabled="pulling" @click="$emit('pull')">
        {{ pulling ? t('agent.collecting') : t('agent.collect') }}
      </button>
      <small v-if="pullResult?.command_id" class="hint">
        · {{ pullResult?.degraded ? t('agent.degraded', { reason: pullResult.reason }) : t('agent.fetched', { time: pulledAt || '' }) }}
      </small>
    </h3>

    <p v-if="pullResult?.degraded" class="note warn">
      {{ t('agent.degraded', { reason: pullResult.reason }) }} — {{ t('agent.keepInitialWorkloads') }}
    </p>

    <p v-if="!workloads.length && !pullResult" class="hint">{{ t('deploy.noWorkloads') }}</p>

    <div class="tscroll">
      <table class="tbl">
        <thead>
          <tr>
            <th>{{ t('deploy.col.service') }}</th>
            <th>{{ t('deploy.col.model') }}</th>
            <th>{{ t('deploy.col.modelType') }}</th>
            <th>{{ t('deploy.col.modelParams') }}</th>
            <th>{{ t('deploy.col.checkTime') }}</th>
            <th>{{ t('deploy.col.checkStatus') }}</th>
            <th>{{ t('deploy.col.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in merged"
            :key="`${row.serviceId}/${row.modelId}`"
            :class="{ sel: selectedId === row.modelId }"
            @click="$emit('select', row.modelId)"
          >
            <td class="mono">{{ row.serviceId }}</td>
            <td class="mono">{{ row.modelId }}</td>
            <td>{{ row.modelType || DASH }}</td>
            <td class="mono">{{ row.modelParams || DASH }}</td>
            <td>{{ row.collectedAt || DASH }}</td>
            <td>
              <span v-if="row.checkStatus" class="tag" :class="row.checkStatus === 'ok' ? 'ok' : 'warn'">{{ row.checkStatus }}</span>
              <span v-else class="hint">{{ DASH }}</span>
            </td>
            <td>
              <button v-if="row.canEdit" class="btn sm" @click.stop="$emit('edit', row.modelId)">{{ t('deploy.edit') }}</button>
              <span v-else class="hint">{{ t('deploy.readOnly') }}</span>
            </td>
          </tr>
          <tr v-if="!merged.length"><td colspan="7" class="hint">{{ DASH }}</td></tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { DASH } from '@/utils/format'
import { useI18n } from 'vue-i18n'
import type { PullPipelineResult } from '@/api/machineConfig'

export interface ModelRow {
  serviceId: string
  modelId: string
  modelType?: string
  modelParams?: string
  collectedAt?: string | null
  checkStatus?: string
  canEdit?: boolean
}

const props = defineProps<{
  workloads: ModelRow[]
  pullResult?: PullPipelineResult | null
  pulling: boolean
  pulledAt?: string | null
  selectedId?: string
}>()
defineEmits<{
  (e: 'pull'): void
  (e: 'edit', modelId: string): void
  (e: 'select', modelId: string): void
}>()
const { t } = useI18n()

const merged = computed(() => props.workloads)
</script>

<style scoped lang="less">
.hint {
  color: var(--s2s-color-faint);
  font-size: 12px;
  font-weight: 400;
}
tr.sel td {
  background: color-mix(in srgb, var(--s2s-color-primary) 14%, transparent);
}
tbody tr {
  cursor: pointer;
}
</style>
