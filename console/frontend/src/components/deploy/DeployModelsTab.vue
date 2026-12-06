<template>
  <div class="card">
    <h3>
      {{ t('deploy.tab.models') }}
      <span class="spacer"></span>
      <button class="btn sm" :disabled="pulling" @click="$emit('pull')">
        {{ pulling ? t('deploy.agent.collecting') : t('deploy.agent.collect') }}
      </button>
      <small v-if="pullResult?.command_id" class="hint">
        · {{ pullResult?.degraded ? t('deploy.agent.degraded', { reason: pullResult.reason }) : t('deploy.agent.fetched', { time: pulledAt || '' }) }}
      </small>
    </h3>

    <p v-if="pullResult?.degraded" class="note warn">
      {{ t('deploy.agent.degraded', { reason: pullResult.reason }) }} — {{ t('deploy.agent.keepInitialWorkloads') }}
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
            <td class="mono">
              <button class="link" @click.stop="openDetail(row.modelId)">{{ row.modelId }}</button>
            </td>
            <td>{{ row.modelType || DASH }}</td>
            <td>
              <span v-if="row.modelParams" class="tip" tabindex="0" role="tooltip">
                {{ paramSummary(row.modelParams) }}
                <span class="tip-box"><b>{{ t('deploy.col.modelParams') }}</b><pre>{{ row.modelParams }}</pre></span>
              </span>
              <span v-else class="hint">{{ DASH }}</span>
            </td>
            <td>{{ row.collectedAt || DASH }}</td>
            <td>
              <span v-if="row.checkStatus" class="tag" :class="row.checkStatus === 'ok' ? 'ok' : 'warn'">{{ row.checkStatus }}</span>
              <span v-else class="hint">{{ DASH }}</span>
            </td>
            <td>
              <button class="btn sm" @click.stop="openDetail(row.modelId)">{{ t('deploy.modelDetail.title') }}</button>
            </td>
          </tr>
          <tr v-if="!merged.length"><td colspan="7" class="hint">{{ DASH }}</td></tr>
        </tbody>
      </table>
    </div>
  </div>

  <a-modal v-model:open="detailOpen" :title="t('deploy.modelDetail.title')" :footer="null" width="720px">
    <p v-if="!detailCard" class="hint">{{ t('deploy.modelDetail.noRegistry') }}</p>
    <template v-else>
      <h4>{{ t('deploy.modelDetail.registry') }} · {{ detailCard.name || detailCard.modelId }}</h4>
      <dl class="kv">
        <dt>{{ t('deploy.col.model') }}</dt><dd class="mono">{{ detailCard.modelId }}</dd>
        <dt>{{ t('deploy.modelDetail.backend') }}</dt><dd class="mono">{{ detailCard.backendName || DASH }}</dd>
        <dt>{{ t('deploy.modelDetail.provider') }}</dt><dd>{{ detailCard.provider || DASH }}</dd>
        <dt>{{ t('deploy.modelDetail.version') }}</dt><dd>{{ detailCard.version || DASH }}</dd>
        <dt>{{ t('deploy.modelDetail.status') }}</dt><dd>{{ detailCard.status || DASH }}</dd>
        <dt>{{ t('deploy.modelDetail.notes') }}</dt><dd>{{ detailCard.notes || DASH }}</dd>
      </dl>

      <h4>{{ t('deploy.modelDetail.loadParams') }}</h4>
      <table class="tbl">
        <thead><tr><th>{{ t('deploy.diffField') }}</th><th>{{ t('deploy.col.actual') }}</th></tr></thead>
        <tbody>
          <tr v-for="row in loadParamRows" :key="row.key">
            <td class="mono">{{ row.key }}</td><td class="mono">{{ row.value }}</td>
          </tr>
          <tr v-if="!loadParamRows.length"><td colspan="2" class="hint">{{ t('deploy.modelDetail.empty') }}</td></tr>
        </tbody>
      </table>

      <h4>{{ t('deploy.modelDetail.backendSchema') }}</h4>
      <table class="tbl">
        <thead><tr><th>{{ t('deploy.diffField') }}</th><th>{{ t('deploy.col.default') }}</th><th>{{ t('deploy.col.effect') }}</th></tr></thead>
        <tbody>
          <tr v-for="row in schemaRows" :key="row.key">
            <td class="mono">{{ row.key }}</td><td class="mono">{{ row.default }}</td><td>{{ row.note }}</td>
          </tr>
          <tr v-if="!schemaRows.length"><td colspan="3" class="hint">{{ t('deploy.modelDetail.empty') }}</td></tr>
        </tbody>
      </table>
    </template>
  </a-modal>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { DASH } from '@/utils/format'
import { useI18n } from 'vue-i18n'
import type { PullPipelineResult } from '@/api/machineConfig'
import type { ModelCard } from '@/api/models'
import { useModelsStore } from '@/stores/models'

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
const modelsStore = useModelsStore()

const merged = computed(() => props.workloads)

const detailOpen = ref(false)
const detailCard = ref<ModelCard | null>(null)

function findRegistryCard(id: string): ModelCard | null {
  const needle = id.toLowerCase()
  const aliases = (value: string | undefined) =>
    String(value ?? '').split(';').map((item) => item.trim().toLowerCase()).filter(Boolean)
  return modelsStore.rows.find((card) => {
    if (aliases(card.modelId).includes(needle) || aliases(card.name).includes(needle)) return true
    return [...aliases(card.modelNames), ...aliases(card.modelFileNames)].some((name) =>
      name === needle || needle.includes(name) || name.includes(needle)
    )
  }) ?? null
}

async function openDetail(modelId: string): Promise<void> {
  if (!modelsStore.rows.length) {
    try { await modelsStore.load() } catch { /* 注册表不可用按未关联展示 */ }
  }
  detailCard.value = findRegistryCard(modelId)
  if (detailCard.value?.backendName && !modelsStore.backendByName[detailCard.value.backendName]) {
    try { await modelsStore.loadBackend(detailCard.value.backendName) } catch { /* schema 不可得显示空 */ }
  }
  detailOpen.value = true
}

const loadParamRows = computed(() =>
  Object.entries(detailCard.value?.defaultLoadParams ?? {}).map(([key, value]) => ({
    key,
    value: typeof value === 'object' ? JSON.stringify(value) : String(value),
  }))
)
const schemaRows = computed(() => {
  const schema = detailCard.value?.backendName
    ? modelsStore.backendByName[detailCard.value.backendName]?.paramSchema
    : null
  return Object.entries(schema ?? {}).map(([key, spec]: [string, any]) => ({
    key,
    default: spec?.default == null ? DASH : String(spec.default),
    note: spec?.description || spec?.help || DASH,
  }))
})

function paramSummary(raw: string): string {
  const lines = raw.split('\n').filter(Boolean)
  if (!lines.length) return DASH
  const head = lines.slice(0, 2).map((line) => line.split('=')[0]).join(', ')
  return lines.length > 2 ? `${head} +${lines.length - 2}` : head
}

onMounted(() => {
  if (!modelsStore.rows.length) void modelsStore.load()
})
</script>

<style scoped lang="less">
.link {
  border: 0;
  padding: 0;
  background: transparent;
  color: var(--s2s-color-primary);
  cursor: pointer;
  font: inherit;
}
.kv {
  margin: 6px 0 12px;
}
h4 {
  margin: 14px 0 6px;
}
.tip {
  position: relative;
  display: inline-block;
  max-inline-size: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: help;
  vertical-align: bottom;

  .tip-box {
    display: none;
    position: absolute;
    top: calc(100% + 6px);
    left: 0;
    z-index: 10;
    min-inline-size: 260px;
    max-inline-size: 460px;
    padding: 8px 10px;
    border-radius: 6px;
    background: var(--s2s-color-bg-elevated, rgba(0, 0, 0, 0.85));
    border: 1px solid var(--s2s-color-border-subtle, rgba(255, 255, 255, 0.08));
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.25);
    color: var(--s2s-color-text);
    white-space: normal;

    pre {
      margin: 6px 0 0;
      max-block-size: 240px;
      overflow: auto;
      font-size: 12px;
      line-height: 1.5;
      overflow-wrap: anywhere;
    }
  }
  &:hover .tip-box,
  &:focus-visible .tip-box {
    display: block;
  }
}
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
