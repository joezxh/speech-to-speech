import type { Component } from 'vue'

const VoiceView = () => import('@/views/VoiceView.vue')
const HistoryView = () => import('@/views/HistoryView.vue')
const ToolsView = () => import('@/views/ToolsView.vue')
const OverviewView = () => import('@/views/OverviewView.vue')
const TrafficView = () => import('@/views/TrafficView.vue')
const MachinesView = () => import('@/views/InstancesView.vue')
const DeployView = () => import('@/views/DeployView.vue')
const TemplatesView = () => import('@/views/TemplatesView.vue')
const ModelsView = () => import('@/views/ModelsView.vue')
const ServicesView = () => import('@/views/ServicesView.vue')
const PipelineView = () => import('@/views/PipelineView.vue')
const VoicesView = () => import('@/views/VoicesView.vue')
const AuditView = () => import('@/views/AuditView.vue')
const CallbacksView = () => import('@/views/CallbacksView.vue')
// W7：KV 探测调试（路由 name 为 KvProbe，键必须与 router/index.ts 的 name 完全一致）。
const KvProbeView = () => import('@/views/KvProbeView.vue')

const viewMap: Record<string, () => Promise<Component>> = {
  voice: VoiceView,
  history: HistoryView,
  tools: ToolsView,
  overview: OverviewView,
  traffic: TrafficView,
  machines: MachinesView,
  deploy: DeployView,
  templates: TemplatesView,
  models: ModelsView,
  services: ServicesView,
  pipeline: PipelineView,
  voices: VoicesView,
  audit: AuditView,
  callbacks: CallbacksView,
  KvProbe: KvProbeView
}

export function resolveView(name: string): (() => Promise<Component>) | undefined {
  return viewMap[name]
}

export function hasView(name: string): boolean {
  return name in viewMap
}
export const NAV_TAB_ROUTES = Object.keys(viewMap)
