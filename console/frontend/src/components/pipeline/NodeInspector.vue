<script setup lang="ts">
import { computed, ref } from 'vue'
import { message } from 'ant-design-vue'
import { useI18n } from 'vue-i18n'

import { TRUNK_ORDER, type CanvasNode } from '@/features/pipeline/pipeline.viewmodel'
import type { CatalogResponse, PipelineDef, PipelineDocument } from '@/features/pipeline/model/types'

const props = defineProps<{
  nodeId: string | null
  node: CanvasNode | undefined
  document: PipelineDocument
  catalog: CatalogResponse
}>()

const emit = defineEmits<{
  backend: [nodeId: string, backend: string]
  enabled: [nodeId: string, enabled: boolean]
  settings: [nodeId: string, settings: Record<string, unknown>]
  remove: [nodeId: string]
}>()

const { t } = useI18n()

const isTrunk = computed(() => (props.nodeId ? TRUNK_ORDER.includes(props.nodeId as never) : false))

const backendOptions = computed(() => {
  const kind = props.node?.type ?? props.nodeId
  return props.catalog.backends.filter((b) => b.kind === kind)
})

const settings = computed<Record<string, unknown>>(() => {
  if (!props.nodeId) return {}
  if (isTrunk.value) {
    const blockId = trunkBlockId.value
    return (blockId ? props.document.blocks?.[blockId]?.settings : undefined) ?? {}
  }
  return props.document.nodes?.[props.nodeId]?.settings ?? {}
})

const trunkBlockId = computed<string | undefined>(() => {
  const nodeId = props.nodeId
  if (!nodeId) return undefined
  const pipelines: Record<string, PipelineDef> = props.document.pipelines ?? {}
  const def = Object.values(pipelines).find((p) => !!p.stages?.[nodeId])
  return def?.stages?.[nodeId] as string | undefined
})

// ── generic key/value settings editor ──────────────────────────────────────
const draftKey = ref('')
const draftValue = ref('')

function parseValue(raw: string): unknown {
  const trimmed = raw.trim()
  if (trimmed === '') return ''
  if (trimmed === 'true') return true
  if (trimmed === 'false') return false
  if (trimmed === 'null') return null
  const num = Number(trimmed)
  if (!Number.isNaN(num) && /^-?\d+(\.\d+)?$/.test(trimmed)) return num
  try {
    return JSON.parse(trimmed)
  } catch {
    return raw
  }
}

function updateSettings(next: Record<string, unknown>) {
  if (props.nodeId) emit('settings', props.nodeId, next)
}

function updateField(key: string, value: unknown) {
  const next = { ...settings.value, [key]: value }
  updateSettings(next)
}

function removeField(key: string) {
  const next = { ...settings.value }
  delete next[key]
  updateSettings(next)
}

function addField() {
  if (!draftKey.value.trim()) {
    message.warning(t('pipeline.inspector.keyEmpty'))
    return
  }
  if (draftKey.value in settings.value) {
    message.warning(t('pipeline.inspector.keyExists'))
    return
  }
  updateField(draftKey.value.trim(), parseValue(draftValue.value))
  draftKey.value = ''
  draftValue.value = ''
}
</script>

<template>
  <div class="pipeline-inspector">
    <template v-if="nodeId && node">
      <div class="pipeline-inspector__head">
        <strong>{{ node.label }}</strong>
        <a-tag v-if="node.isTrunk" color="blue">trunk</a-tag>
        <a-tag v-if="node.isPlaceholder" color="default">{{ t('pipeline.inspector.placeholder') }}</a-tag>
      </div>

      <div class="pipeline-inspector__row">
        <label>{{ t('pipeline.inspector.backend') }}</label>
        <a-select
          :value="node.backend ?? undefined"
          :options="backendOptions.map((b) => ({ value: b.name, label: b.name }))"
          :placeholder="t('pipeline.inspector.backendPlaceholder')"
          style="width: 100%"
          allow-clear
          @update:value="(v: string | undefined) => emit('backend', nodeId!, v ?? '')"
        />
      </div>

      <div class="pipeline-inspector__row">
        <label>{{ t('pipeline.inspector.enabled') }}</label>
        <a-switch :checked="node.enabled" @update:checked="(v: boolean) => emit('enabled', nodeId!, v)" />
      </div>

      <div class="pipeline-inspector__section">
        <div class="pipeline-inspector__section-title">{{ t('pipeline.inspector.settings') }}</div>
        <div v-for="(val, key) in settings" :key="key" class="pipeline-inspector__field">
          <span class="pipeline-inspector__field-key">{{ key }}</span>
          <a-input
            :value="String(val)"
            style="flex: 1"
            @update:value="(v: string) => updateField(key as string, parseValue(v))"
          />
          <a-button size="small" danger @click="removeField(key as string)">×</a-button>
        </div>
        <div class="pipeline-inspector__add">
          <a-input v-model:value="draftKey" :placeholder="t('pipeline.inspector.key')" />
          <a-input v-model:value="draftValue" :placeholder="t('pipeline.inspector.value')" />
          <a-button type="primary" size="small" @click="addField">{{ t('pipeline.inspector.addField') }}</a-button>
        </div>
      </div>

      <a-button v-if="!isTrunk" block danger style="margin-top: 12px" @click="emit('remove', nodeId!)">
        {{ t('pipeline.inspector.removeNode') }}
      </a-button>
    </template>
    <div v-else class="pipeline-inspector__empty">{{ t('pipeline.inspector.empty') }}</div>
  </div>
</template>

<style scoped>
.pipeline-inspector {
  padding: 12px;
  height: 100%;
  overflow: auto;
}
.pipeline-inspector__head {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 12px;
}
.pipeline-inspector__row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}
.pipeline-inspector__row label {
  width: 64px;
  color: #666;
  font-size: 12px;
}
.pipeline-inspector__section {
  margin-top: 12px;
  border-top: 1px solid #f0f0f0;
  padding-top: 10px;
}
.pipeline-inspector__section-title {
  font-size: 12px;
  color: #888;
  margin-bottom: 8px;
}
.pipeline-inspector__field {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 6px;
}
.pipeline-inspector__field-key {
  width: 90px;
  font-size: 12px;
  color: #444;
  overflow: hidden;
  text-overflow: ellipsis;
}
.pipeline-inspector__add {
  display: flex;
  gap: 6px;
  margin-top: 8px;
}
.pipeline-inspector__empty {
  padding: 24px;
  color: #999;
  text-align: center;
}
</style>
