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
const DeployProfileView = () => import('@/views/ParamsView.vue')
const VoicesView = () => import('@/views/VoicesView.vue')
const ReleaseView = () => import('@/views/VersionsView.vue')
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
  'deploy-profile': DeployProfileView,
  voices: VoicesView,
  release: ReleaseView,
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