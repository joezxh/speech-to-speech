import type { Component } from 'vue'

const VoiceView = () => import('@/views/VoiceView.vue')
const HistoryView = () => import('@/views/HistoryView.vue')
const ToolsView = () => import('@/views/ToolsView.vue')
const SettingsView = () => import('@/views/SettingsView.vue')
const OverviewView = () => import('@/views/OverviewView.vue')
const TrafficView = () => import('@/views/TrafficView.vue')
const MachinesView = () => import('@/views/InstancesView.vue')
const DeployView = () => import('@/views/DeployView.vue')
const TemplatesView = () => import('@/views/TemplatesView.vue')
const ModelsView = () => import('@/views/ModelsView.vue')
const ServicesView = () => import('@/views/ServicesView.vue')
const PipelineView = () => import('@/views/PipelineView.vue')
// 管线管理落地页（设计 2026-12-01 §5.2）：标签页外壳按 route.name 解析视图，
// 新路由必须同时在 router/index.ts 与本 map 注册，否则 shell__content 渲染为空。
const PipelineManageView = () => import('@/views/PipelineManageView.vue')
const DeployProfileView = () => import('@/views/ParamsView.vue')
const VoicesView = () => import('@/views/VoicesView.vue')
const AuditView = () => import('@/views/AuditView.vue')
const CallbacksView = () => import('@/views/CallbacksView.vue')

const viewMap: Record<string, () => Promise<Component>> = {
  voice: VoiceView,
  history: HistoryView,
  tools: ToolsView,
  settings: SettingsView,
  overview: OverviewView,
  traffic: TrafficView,
  machines: MachinesView,
  deploy: DeployView,
  templates: TemplatesView,
  models: ModelsView,
  services: ServicesView,
  pipeline: PipelineView,
  'pipeline-manage': PipelineManageView,
  'deploy-profile': DeployProfileView,
  voices: VoicesView,
  audit: AuditView,
  callbacks: CallbacksView
}

export function resolveView(name: string): (() => Promise<Component>) | undefined {
  return viewMap[name]
}

export function hasView(name: string): boolean {
  return name in viewMap
}

export const NAV_TAB_ROUTES = Object.keys(viewMap).filter((n) => n !== 'deploy-profile')