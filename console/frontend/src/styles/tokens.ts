// styles/tokens.ts — 设计 token 唯一事实来源（spec §9）。
// 值允许是 `var(--…)` 字符串，因为 voice 的别名本来就这么写。
export const shellTokens = {
  colorBg: '#0b1020',
  colorSurface: '#141a2e',
  colorSurface2: '#1a2138',
  colorSurface3: '#212a45',
  colorBorder: '#232b45',
  colorBorderStrong: '#2e3856',
  colorLine: '#2a2f3a',
  colorPrimary: '#1677ff',
  colorText: '#e6e8f0',
  colorMuted: '#8b93a7',
  colorFaint: '#5b6478',
  colorAccent: '#5b8cff',
  colorAccentSoft: 'rgba(91, 140, 255, 0.16)',
  colorSuccess: '#35c48a',
  colorWarning: '#e8b339',
  colorDanger: '#f0655c',
  colorPurple: '#a78bfa',
  colorOrange: '#f0a05c',
  colorCyan: '#22d3ee',
  radiusSm: '6px',
  radiusMd: '10px',
  radiusLg: '14px',
  font: "-apple-system, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', system-ui, sans-serif",
  fontMono: "'Geist Mono', ui-monospace, Consolas, 'Courier New', monospace"
} as const

export const voiceTokens = {
  voiceBg: '#0a0b10',
  voiceSurface: '#13151c',
  voiceSurface2: '#1b1e29',
  voiceSurfaceMix: '#2a2e3c',
  voiceSurfaceDeep: '#0d1326',
  voiceBorder: 'rgba(255, 255, 255, 0.08)',
  voiceBorderStrong: 'rgba(255, 255, 255, 0.16)',
  voiceText: '#f5f6fa',
  voiceDim: 'rgba(245, 246, 250, 0.65)',
  voiceFaint: 'rgba(245, 246, 250, 0.42)',
  voiceAccent: '#8b7dff',
  voiceListening: '#22d3ee',
  voiceProcessing: '#f59e0b',
  voiceError: '#ff6a75',
  voiceReady: '#34d399',
  voiceQueued: '#94a3b8',
  voiceConnecting: '#facd15',
  voiceUser: 'var(--voice-listening)',
  voiceAssistant: 'var(--voice-accent)',
  voiceTool: 'var(--voice-processing)',
  voiceRadius: '14px',
  // console-refactor-demo.html:275-278 的 .orb 四态渐变，逐字复刻。
  voiceProtoOrbIdleA: '#2a3350',
  voiceProtoOrbIdleB: '#12141d',
  voiceProtoOrbListenA: '#164b57',
  voiceProtoOrbListenB: '#0d1520',
  voiceProtoOrbThinkA: '#4a3a1c',
  voiceProtoOrbThinkB: '#14101c',
  voiceProtoOrbSpeakA: '#3b3170',
  voiceProtoOrbSpeakB: '#14122a'
} as const

/** hex 禁令的作用域。每完成一个子项目就把该页文件加进来，只增不减。 */
export const TOKEN_ENFORCED_GLOBS: readonly string[] = [
  'src/styles/**',
  'src/layouts/ConsoleLayout.vue',
  'src/views/LoginView.vue',
  'src/views/OverviewView.vue',
  'src/views/TrafficView.vue',
  'src/components/ClusterFormModal.vue',
  'src/components/TopoChart.vue',
  'src/components/pipeline/DiagnosticsDrawer.vue',
  'src/components/voice/SessionRecordDetail.vue',
  // Task 11（原型对齐）：proto 外观层自建立之日起禁裸 hex。
  'src/components/proto/**',
  'src/composables/useToast.ts'
]
