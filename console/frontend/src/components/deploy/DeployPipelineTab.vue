<template>
  <div class="card">
    <h3>{{ t('deploy.tab.pipeline') }} <span class="hint">{{ t('deploy.machineLevel') }} · {{ machineId }}</span></h3>

    <p v-if="instances.length > 1" class="note warn">
      {{ t('deploy.multiInstanceHint', { n: instances.length }) }}
    </p>

    <div class="tscroll">
      <table class="tbl">
        <thead>
          <tr>
            <th>{{ t('deploy.field.instanceId') }}</th>
            <th>{{ t('deploy.field.state') }}</th>
            <th>{{ t('deploy.field.profile') }}</th>
            <th>{{ t('deploy.field.baseUrl') }}</th>
            <th>{{ t('deploy.field.engineVersion') }}</th>
            <th>{{ t('deploy.field.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in instances"
            :key="row.instanceId"
            :class="{ sel: selectedId === row.instanceId }"
            @click="$emit('select', row.instanceId)"
          >
            <td class="mono">{{ row.instanceId }}</td>
            <td><span class="tag" :class="row.state === 'ok' ? 'ok' : 'warn'">{{ row.state }}</span></td>
            <td class="mono">{{ profile }}</td>
            <td class="mono">{{ row.baseUrl || DASH }}</td>
            <td class="mono">{{ row.engineVersion || snapshot?.pipeline_version || DASH }}</td>
            <td>
              <button class="btn sm" @click="$emit('gotoParams', row.instanceId, profile)">{{ t('deploy.viewParams') }}</button>
            </td>
          </tr>
          <tr v-if="!instances.length"><td colspan="6" class="hint">{{ DASH }}</td></tr>
        </tbody>
      </table>
    </div>
  </div>

  <div class="card" v-if="snapshot">
    <h3>{{ t('deploy.pipelineDoc') }} <span class="hint">{{ t('deploy.acc.ro') }}</span></h3>
    <dl class="kv">
      <dt>{{ t('deploy.field.state') }}</dt>
      <dd>
        <span
          v-if="snapshot.state"
          class="tag"
          :class="stateClass(snapshot.state)"
        >{{ snapshot.state }}</span>
        <span v-else class="hint">{{ DASH }}</span>
      </dd>
      <dt>{{ t('deploy.field.version') }}</dt><dd class="mono">{{ snapshot.pipeline_version || DASH }}</dd>
      <dt>{{ t('deploy.field.digest') }}</dt><dd class="mono">{{ snapshot.digest || DASH }}</dd>
      <dt>{{ t('deploy.field.generatedAt') }}</dt>
      <dd>
        {{ snapshot.generated_at || snapshot.reported_at || DASH }}
        <span
          v-if="!snapshot.generated_at && snapshot.reported_at"
          class="hint small"
          :title="t('deploy.pipelineGeneratedAtFallback')"
        >（reported）</span>
      </dd>
    </dl>
    <p class="note">{{ t('deploy.pipelineDocNote') }}</p>
  </div>
</template>

<script setup lang="ts">
import { DASH } from '@/utils/format'
import { useI18n } from 'vue-i18n'

const props = defineProps<{
  machineId: string
  profile: string
  instances: { instanceId: string; state: string; baseUrl?: string; engineVersion?: string }[]
  snapshot?: {
    pipeline_version?: string | null
    digest?: string | null
    generated_at?: string | null
    reported_at?: string | null
    state?: string | null
  } | null
  selectedId?: string
}>()
defineEmits<{
  (e: 'gotoParams', instanceId: string, profile: string): void
  (e: 'select', instanceId: string): void
}>()
const { t } = useI18n()
void props

/** snapshot.state → tag 颜色映射（与 machines.ts L86 的枚举对齐）。 */
function stateClass(state: string): string {
  switch (state) {
    case 'online': return 'ok'
    case 'stale': return 'warn'
    case 'offline': return 'err'
    default: return 'hint'
  }
}
</script>

<style scoped lang="less">
tr.sel td {
  background: color-mix(in srgb, var(--s2s-color-primary) 14%, transparent);
  cursor: pointer;
}
tbody tr {
  cursor: pointer;
}
</style>
