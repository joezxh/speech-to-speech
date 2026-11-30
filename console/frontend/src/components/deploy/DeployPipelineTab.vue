<template>
  <section class="tab-card">
    <header>
      <h2>{{ t('deploy.tab.pipeline') }}</h2>
      <small class="hint">{{ t('deploy.machineLevel') }} · {{ machineId }}</small>
    </header>

    <p v-if="instances.length > 1" class="note warn">
      {{ t('deploy.multiInstanceHint', { n: instances.length }) }}
    </p>

    <!-- 实例表：只展示机器上已注册的 BasInstance 行（只读） -->
    <div class="table-wrapper">
      <table class="tbl">
        <thead>
          <tr>
            <th>{{ t('deploy.field.instanceId') }}</th>
            <th>{{ t('deploy.field.state') }}</th>
            <th>{{ t('deploy.field.profile') }}</th>
            <th>{{ t('deploy.field.baseUrl') }}</th>
            <th>{{ t('deploy.field.engineVersion') }}</th>
            <th>{{ t('deploy.field.drift') }}</th>
            <th>{{ t('deploy.field.actions') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in instances" :key="row.instanceId">
            <td class="mono">{{ row.instanceId }}</td>
            <td><span class="tag" :class="row.state === 'ok' ? 'ok' : 'warn'">{{ row.state }}</span></td>
            <td class="mono">{{ profile }}</td>
            <td class="mono wrap">{{ row.baseUrl || DASH }}</td>
            <td class="mono">{{ snapshot?.pipeline_version || DASH }}</td>
            <td>{{ row.drift ? '⚠' : DASH }}</td>
            <td>
              <button class="link" @click="$emit('gotoEditor', row.instanceId, profile)">{{ t('deploy.editInEditor') }}</button>
              ·
              <button class="link" @click="$emit('gotoParams', row.instanceId, profile)">{{ t('deploy.viewParams') }}</button>
            </td>
          </tr>
          <tr v-if="!instances.length"><td colspan="7" class="hint">{{ DASH }}</td></tr>
        </tbody>
      </table>
    </div>

    <!-- Pipeline 文档结构卡（trunk/attach） -->
    <div class="pipeline-doc" v-if="snapshot">
      <h3>{{ t('deploy.pipelineDoc') }}</h3>
      <dl class="kv">
        <dt>{{ t('deploy.field.version') }}</dt><dd class="mono">{{ snapshot.pipeline_version || DASH }}</dd>
        <dt>{{ t('deploy.field.digest') }}</dt><dd class="mono">{{ snapshot.digest || DASH }}</dd>
        <dt>{{ t('deploy.field.generatedAt') }}</dt><dd>{{ snapshot.generated_at || DASH }}</dd>
      </dl>
      <p class="hint">{{ t('deploy.pipelineDocNote') }}</p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { DASH } from '@/utils/format'
import { useI18n } from 'vue-i18n'

const props = defineProps<{
  machineId: string
  profile: string
  instances: { instanceId: string; state: string; baseUrl?: string; drift?: boolean }[]
  snapshot?: { pipeline_version?: string; digest?: string; generated_at?: string | null } | null
}>()
defineEmits<{
  (e: 'gotoEditor', instanceId: string, profile: string): void
  (e: 'gotoParams', instanceId: string, profile: string): void
}>()
const { t } = useI18n()
void props // 骨架阶段抑制 unused
</script>

<style scoped lang="less">
.tab-card { display: grid; gap: 12px; }
header { display: flex; justify-content: space-between; align-items: baseline; }
.warn { color: var(--warn-text); }
.pipeline-doc dl { display: grid; grid-template-columns: 130px 1fr; gap: 4px 12px; }
.pipeline-doc dt { color: var(--muted); }
</style>
