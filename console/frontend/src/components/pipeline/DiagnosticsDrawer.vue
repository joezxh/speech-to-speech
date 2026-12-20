<script setup lang="ts">
import { useI18n } from 'vue-i18n'

import { pathToNodeField } from '@/features/pipeline/pipeline.viewmodel'
import type { Diagnostic, ValidateMode } from '@/features/pipeline/model/types'

defineProps<{
  open: boolean
  diagnostics: Diagnostic[]
  mode: ValidateMode | null
  engineVersion: string | null
}>()

const emit = defineEmits<{ select: [nodeId: string]; close: [] }>()
const { t } = useI18n()

function levelColor(level: string): string {
  if (level === 'error') return 'red'
  if (level === 'warning') return 'orange'
  return 'blue'
}

function jump(d: Diagnostic) {
  const target = pathToNodeField(d.path)
  if (target.nodeId) emit('select', target.nodeId)
}
</script>

<template>
  <a-drawer
    :open="open"
    :title="t('pipeline.diagnostics.title')"
    placement="bottom"
    :height="38"
    @close="emit('close')"
  >
    <div class="pipeline-diag__meta">
      <a-tag v-if="mode">mode: {{ mode }}</a-tag>
      <a-tag v-if="engineVersion">engine: {{ engineVersion }}</a-tag>
      <a-tag v-if="mode === 'structural'" color="orange">{{ t('pipeline.diagnostics.structuralWarn') }}</a-tag>
      <a-tag v-if="mode === 'runtime'" color="blue">{{ t('pipeline.diagnostics.runtimeWarn') }}</a-tag>
    </div>
    <div v-if="diagnostics.length === 0" class="pipeline-diag__empty">
      {{ t('pipeline.diagnostics.empty') }}
    </div>
    <div
      v-for="(d, i) in diagnostics"
      :key="i"
      class="pipeline-diag__row"
      role="button"
      tabindex="0"
      @click="jump(d)"
      @keydown.enter="jump(d)"
      @keydown.space.prevent="jump(d)"
    >
      <a-tag :color="levelColor(d.level)">{{ d.level }}</a-tag>
      <code>{{ d.code }}</code>
      <span class="pipeline-diag__msg">{{ d.message }}</span>
      <span v-if="d.path" class="pipeline-diag__path">{{ d.path.join('.') }}</span>
    </div>
  </a-drawer>
</template>

<style scoped>
.pipeline-diag__meta {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}
.pipeline-diag__empty {
  color: var(--s2s-color-muted);
  padding: 16px;
}
.pipeline-diag__row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding: 8px 6px;
  cursor: pointer;
  border-bottom: 1px solid var(--s2s-color-border);
  border-radius: 6px;
}
.pipeline-diag__row:hover {
  background: var(--s2s-color-surface-2);
}
.pipeline-diag__row:focus-visible {
  outline: 2px solid var(--s2s-color-accent);
  outline-offset: 2px;
}
.pipeline-diag__msg {
  flex: 1 1 240px;
  min-width: 0;
  color: var(--s2s-color-text);
}
.pipeline-diag__path {
  flex: 1 1 100%;
  color: var(--s2s-color-muted);
  font-size: 11px;
  overflow-wrap: anywhere;
}
</style>
