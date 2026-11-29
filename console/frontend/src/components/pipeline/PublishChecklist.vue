<script setup lang="ts">
import { useI18n } from 'vue-i18n'

import type { DiffHighlights, NodeDiffHighlight } from '@/features/pipeline/pipeline.viewmodel'

defineProps<{
  open: boolean
  diff: DiffHighlights | null
  loading: boolean
}>()

const emit = defineEmits<{ confirm: []; cancel: [] }>()
const { t } = useI18n()

function changeColor(c: string): string {
  if (c === 'added') return 'green'
  if (c === 'removed') return 'red'
  return 'orange'
}

function effectColor(e: string): string {
  return e === 'hot' ? 'blue' : 'default'
}

function backendText(n: NodeDiffHighlight): string {
  if (n.backend && typeof n.backend === 'object') {
    const b = n.backend as { old: unknown; new: unknown }
    return `${String(b.old)} → ${String(b.new)}`
  }
  return ''
}
</script>

<template>
  <a-modal
    :open="open"
    :title="t('pipeline.publish.title')"
    :confirm-loading="loading"
    :ok-text="t('pipeline.publish.confirm')"
    :cancel-text="t('pipeline.publish.cancel')"
    @ok="emit('confirm')"
    @cancel="emit('cancel')"
  >
    <div v-if="diff">
      <a-alert
        v-if="diff.requiresRestart"
        :message="t('pipeline.publish.requiresRestart')"
        type="warning"
        show-icon
        style="margin-bottom: 12px"
      />
      <a-alert
        v-else
        :message="t('pipeline.publish.noStructuralChange')"
        type="success"
        show-icon
        style="margin-bottom: 12px"
      />

      <div v-if="diff.nodes.length" class="pipeline-pub__section">
        <div class="pipeline-pub__section-title">{{ t('pipeline.publish.nodeChanges', { count: diff.nodes.length }) }}</div>
        <div v-for="(n, i) in diff.nodes" :key="i" class="pipeline-pub__row">
          <a-tag :color="changeColor(n.change)">{{ n.change }}</a-tag>
          <strong>{{ n.nodeId }}</strong>
          <span v-if="n.backend && typeof n.backend === 'object'">backend: {{ backendText(n) }}</span>
        </div>
      </div>

      <div v-if="diff.params.length" class="pipeline-pub__section">
        <div class="pipeline-pub__section-title">{{ t('pipeline.publish.paramChanges', { count: diff.params.length }) }}</div>
        <div v-for="(p, i) in diff.params" :key="i" class="pipeline-pub__row">
          <a-tag :color="effectColor(p.effect)">{{ p.effect === 'hot' ? t('pipeline.publish.hotApplicable') : t('pipeline.publish.requiresRestart') }}</a-tag>
          <code>{{ p.path }}</code>
        </div>
      </div>

      <div v-if="!diff.nodes.length && !diff.params.length" class="pipeline-pub__empty">{{ t('pipeline.publish.noChange') }}</div>
    </div>
  </a-modal>
</template>

<style scoped>
.pipeline-pub__section {
  margin-bottom: 14px;
}
.pipeline-pub__section-title {
  font-weight: 600;
  margin-bottom: 6px;
  font-size: 13px;
}
.pipeline-pub__row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 3px 0;
  font-size: 12px;
}
.pipeline-pub__empty {
  color: #999;
  text-align: center;
  padding: 12px;
}
</style>
