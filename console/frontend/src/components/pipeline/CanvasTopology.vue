<script setup lang="ts">
import { computed, markRaw } from 'vue'
import { VueFlow } from '@vue-flow/core'
import type { Edge, Node } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/core/dist/theme-default.css'
import '@vue-flow/controls/dist/style.css'

import PipelineNode from './PipelineNode.vue'
import { pathToNodeField, type CanvasGraph, type CanvasNode } from '@/features/pipeline/pipeline.viewmodel'
import type { Diagnostic } from '@/features/pipeline/model/types'

const props = defineProps<{
  graph: CanvasGraph
  positions: Record<string, { x: number; y: number }>
  diagnostics?: Diagnostic[]
  selectedId?: string | null
}>()

const emit = defineEmits<{ select: [nodeId: string] }>()

// eslint-disable-next-line @typescript-eslint/no-explicit-any
const nodeTypes: any = { pipeline: markRaw(PipelineNode) }

const errorNodeIds = computed(() => {
  const ids = new Set<string>()
  for (const d of props.diagnostics ?? []) {
    if (d.level === 'error') {
      const target = pathToNodeField(d.path)
      if (target.nodeId) ids.add(target.nodeId)
    }
  }
  return ids
})

const CARRIES_STYLE: Record<string, { stroke: string; animated: boolean }> = {
  audio: { stroke: '#1677ff', animated: false },
  text: { stroke: '#52c41a', animated: false },
  event: { stroke: '#faad14', animated: true },
  control: { stroke: '#bfbfbf', animated: false }
}

const nodes = computed<Node[]>(() =>
  props.graph.nodes.map((n: CanvasNode) => {
    const hasError = errorNodeIds.value.has(n.id)
    return {
      id: n.id,
      type: 'pipeline',
      position: props.positions[n.id] ?? { x: 0, y: 0 },
      data: { node: n, onSelect: () => emit('select', n.id) },
      style: hasError ? { outline: '2px solid #ff4d4f', outlineOffset: '2px' } : undefined,
      selected: props.selectedId === n.id
    }
  })
)

const edges = computed<Edge[]>(() =>
  props.graph.edges.map((e) => {
    const style = CARRIES_STYLE[e.carries] ?? CARRIES_STYLE.text
    return {
      id: e.id,
      source: e.source,
      target: e.target,
      type: 'smoothstep',
      animated: style.animated,
      style: { stroke: style.stroke, strokeWidth: 2 }
    }
  })
)
</script>

<template>
  <VueFlow
    :nodes="nodes"
    :edges="edges"
    :node-types="nodeTypes"
    fit-view-on-init
    @node-click="(e: any) => emit('select', e.node.id)"
  >
    <Background />
    <Controls position="bottom-right" />
  </VueFlow>
</template>

<style scoped>
:deep(.vue-flow__node) {
  padding: 0;
}
</style>
