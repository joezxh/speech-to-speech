<template>
  <section class="tab-card">
    <header>
      <h2>{{ t('deploy.tab.models') }}</h2>
      <div class="pull-bar">
        <button class="btn sm" :disabled="pulling" @click="$emit('pull')">
          {{ pulling ? t('agent.collecting') : t('agent.collect') }}
        </button>
        <small v-if="pullResult?.command_id" class="hint">· {{ pullResult?.degraded ? t('agent.degraded', { reason: pullResult.reason }) : t('agent.fetched', { time: pulledAt || '' }) }}</small>
      </div>
    </header>

    <p v-if="pullResult?.degraded" class="alert warn">
      {{ t('agent.degraded', { reason: pullResult.reason }) }} — {{ t('agent.keepInitialWorkloads') }}
    </p>

    <p v-if="!workloads.length && !pullResult" class="hint">{{ t('deploy.noWorkloads') }}</p>

    <div class="table-wrapper">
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
          <tr v-for="row in merged" :key="`${row.serviceId}/${row.modelId}`">
            <td class="mono">{{ row.serviceId }}</td>
            <td class="mono">{{ row.modelId }}</td>
            <td>{{ row.modelType || DASH }}</td>
            <td class="mono wrap">{{ row.modelParams || DASH }}</td>
            <td>{{ row.collectedAt || DASH }}</td>
            <td>
              <span v-if="row.checkStatus" class="tag" :class="row.checkStatus === 'ok' ? 'ok' : 'warn'">{{ row.checkStatus }}</span>
              <span v-else class="hint">{{ DASH }}</span>
            </td>
            <td>
              <button v-if="row.canEdit" class="link" @click="$emit('edit', row.modelId)">{{ t('deploy.edit') }}</button>
              <span v-else class="hint">{{ t('deploy.readOnly') }}</span>
            </td>
          </tr>
          <tr v-if="!merged.length"><td colspan="7" class="hint">{{ DASH }}</td></tr>
        </tbody>
      </table>
    </div>
  </section>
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
}>()
defineEmits<{
  (e: 'pull'): void
  (e: 'edit', modelId: string): void
}>()
const { t } = useI18n()

// 骨架阶段：直接透传 workloads；Task 6 接线 pullResult 覆盖只读列。
const merged = computed(() => props.workloads)
</script>

<style scoped lang="less">
.tab-card { display: grid; gap: 12px; }
header { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }
.pull-bar { display: flex; gap: 8px; align-items: center; }
.btn.sm { padding: 4px 10px; border-radius: 4px; }
.alert.warn { background: var(--warn-soft); color: var(--warn-text); padding: 6px 10px; border-radius: 4px; }
</style>
