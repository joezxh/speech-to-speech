<template>
  <section class="tab-card">
    <header>
      <h2>{{ t('deploy.tab.services') }}</h2>
      <small class="hint">{{ t('deploy.machineLevel') }} · {{ t('deploy.servicesHint') }}</small>
    </header>

    <!-- 主干 + 挂接行合并表（与原型 assoc.of 同构） -->
    <div class="table-wrapper">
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
          <template v-for="row in rows" :key="row.nodeId">
            <tr :class="{ attach: row.role === 'attach' }">
              <td><span class="chip" :class="row.role">{{ row.role === 'trunk' ? t('deploy.trunk') : t('deploy.attach') }}</span></td>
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
                <button class="link" @click="$emit('gotoEditor', row.nodeId)">{{ t('deploy.openNodeInEditor') }}</button>
                ·
                <button class="link" @click="$emit('gotoParams', row.nodeId)">{{ t('deploy.viewParams') }}</button>
              </td>
            </tr>
          </template>
          <tr v-if="!rows.length"><td colspan="9" class="hint">{{ DASH }}</td></tr>
        </tbody>
      </table>
    </div>

    <!-- 读写边界图例（与原型一致） -->
    <div class="legend">
      <small class="hint">{{ t('deploy.node.levelHint') }}：</small>
      <span class="chip border" v-for="lvl in levels" :key="lvl.key">{{ t(lvl.labelKey) }}</span>
    </div>
  </section>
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
}>()
defineEmits<{
  (e: 'gotoEditor', nodeId: string): void
  (e: 'gotoParams', nodeId: string): void
}>()
const { t } = useI18n()
void props

// 骨架阶段硬编码；Task 5 viewmodel 接线时替换
const levels = computed(() => [
  { key: 'read_only', labelKey: 'deploy.level.readOnly' },
  { key: 'configurable', labelKey: 'deploy.level.configurable' },
  { key: 'restart_required', labelKey: 'deploy.level.restartRequired' },
  { key: 'hot_reloadable', labelKey: 'deploy.level.hotReloadable' }
])
</script>

<style scoped lang="less">
.tab-card { display: grid; gap: 12px; }
header { display: flex; justify-content: space-between; align-items: baseline; }
.chip.attach { opacity: .7; }
tr.attach td { background: var(--surface-muted, transparent); }
.legend { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
.legend .chip.border { border: 1px solid var(--border); padding: 2px 8px; border-radius: 999px; background: transparent; font-size: 12px; }
</style>
