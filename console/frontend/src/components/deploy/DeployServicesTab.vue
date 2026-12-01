<template>
  <div class="card">
    <h3>{{ t('deploy.tab.services') }} <span class="hint">{{ t('deploy.machineLevel') }} · {{ t('deploy.servicesHint') }}</span></h3>

    <div class="tscroll">
      <table class="tbl">
        <thead>
          <tr>
            <th>{{ t('deploy.col.role') }}</th>
            <th>{{ t('deploy.col.node') }}</th>
            <th>{{ t('deploy.col.backend') }}</th>
            <th>{{ t('deploy.col.hook') }}</th>
            <th>{{ t('deploy.col.lifecycle') }}</th>
            <th>{{ t('deploy.col.params') }}</th>
            <th>{{ t('deploy.col.model') }}</th>
            <th>{{ t('deploy.col.runtime') }}</th>
            <th>{{ t('deploy.col.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in rows"
            :key="row.nodeId"
            :class="{ attach: row.role === 'attach', sel: selectedId === row.nodeId }"
            @click="$emit('select', row.nodeId)"
          >
            <td><span class="tag" :class="row.role === 'trunk' ? 'accent' : ''">{{ row.role === 'trunk' ? t('deploy.trunk') : t('deploy.attach') }}</span></td>
            <td class="mono">{{ row.nodeId }}</td>
            <td class="mono">{{ row.backend || DASH }}</td>
            <td class="mono">{{ row.hook || DASH }}</td>
            <td class="mono">{{ row.lifecycle || DASH }}</td>
            <td>{{ row.paramCount ?? DASH }}</td>
            <td class="mono">{{ row.modelName || DASH }}</td>
            <td>
              <span v-if="nodeStates[row.nodeId]" class="tag ok">{{ nodeStates[row.nodeId] }}</span>
              <span v-else class="hint">{{ t('deploy.runtimeNotInstantiated') }}</span>
            </td>
            <td>
              <button class="btn sm" @click="$emit('gotoEditor', row.nodeId)">{{ t('deploy.openNodeInEditor') }}</button>
              <button class="btn sm" @click="$emit('gotoParams', row.nodeId)">{{ t('deploy.viewParams') }}</button>
            </td>
          </tr>
          <tr v-if="!rows.length"><td colspan="9" class="hint">{{ DASH }}</td></tr>
        </tbody>
      </table>
    </div>

    <div class="rowline legend">
      <small class="hint">{{ t('deploy.node.levelHint') }}：</small>
      <span class="chip" v-for="lvl in levels" :key="lvl.key">{{ t(lvl.labelKey) }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { DASH } from '@/utils/format'
import { useI18n } from 'vue-i18n'

export interface ServiceRow {
  nodeId: string
  role: 'trunk' | 'attach'
  backend?: string
  hook?: string
  lifecycle?: string
  paramCount?: number
  modelName?: string
}

const props = defineProps<{
  rows: ServiceRow[]
  nodeStates: Record<string, string>
  selectedId?: string
}>()
defineEmits<{
  (e: 'gotoEditor', nodeId: string): void
  (e: 'gotoParams', nodeId: string): void
  (e: 'select', nodeId: string): void
}>()
const { t } = useI18n()
void props

const levels = computed(() => [
  { key: 'read_only', labelKey: 'deploy.level.readOnly' },
  { key: 'configurable', labelKey: 'deploy.level.configurable' },
  { key: 'restart_required', labelKey: 'deploy.level.restartRequired' },
  { key: 'hot_reloadable', labelKey: 'deploy.level.hotReloadable' }
])
</script>

<style scoped lang="less">
tr.attach td {
  background: var(--s2s-color-surface-2);
}
tr.sel td {
  background: color-mix(in srgb, var(--s2s-color-primary) 14%, transparent);
}
tbody tr {
  cursor: pointer;
}
.legend {
  margin-top: 12px;
}
.hint {
  color: var(--s2s-color-faint);
  font-size: 12px;
  font-weight: 400;
}
</style>
