<script setup lang="ts">
import { useI18n } from 'vue-i18n'

import type { CanvasNode } from '@/features/pipeline/pipeline.viewmodel'

const props = defineProps<{ data: { node: CanvasNode; onSelect: () => void } }>()
const node = props.data.node

const { t } = useI18n()
</script>

<template>
  <div
    class="pipeline-node"
    :class="{ 'pipeline-node--placeholder': node.isPlaceholder, 'pipeline-node--trunk': node.isTrunk }"
    @click.stop="data.onSelect()"
  >
    <div class="pipeline-node__label">{{ node.label }}</div>
    <div v-if="node.backend" class="pipeline-node__backend">{{ node.backend }}</div>
    <div v-if="node.impl" class="pipeline-node__impl">{{ node.impl }}</div>
    <div v-if="node.isPlaceholder" class="pipeline-node__badge">{{ t('pipeline.inspector.placeholder') }}</div>
    <div v-if="!node.enabled" class="pipeline-node__badge pipeline-node__badge--off">{{ t('pipeline.node.disabled') }}</div>
  </div>
</template>

<style scoped>
.pipeline-node {
  min-width: 120px;
  padding: 8px 10px;
  border: 1px solid #d9d9d9;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
  font-size: 12px;
  line-height: 1.4;
}
.pipeline-node--trunk {
  border-color: #1677ff;
  background: #e6f4ff;
}
.pipeline-node--placeholder {
  background: #f5f5f5;
  color: #999;
  border-style: dashed;
}
.pipeline-node__label {
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.3px;
}
.pipeline-node__backend {
  color: #1677ff;
}
.pipeline-node__impl {
  color: #888;
  font-size: 11px;
}
.pipeline-node__badge {
  display: inline-block;
  margin-top: 2px;
  padding: 0 6px;
  background: #f0f0f0;
  border-radius: 10px;
  font-size: 10px;
  color: #666;
}
.pipeline-node__badge--off {
  background: #fff1f0;
  color: #cf1322;
}
</style>
