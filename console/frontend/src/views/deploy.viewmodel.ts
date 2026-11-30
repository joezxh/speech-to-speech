/** deploy 页纯视图模型（Task 23，11 列宽表/场景顾问/行级下发）。 */

export interface ParamRow {
  key: string
  expected: string | null
  actual: string | null
  drift: boolean
  source: string
  effect: string
  exposure: string
  risk: string
  anchor: string
  // config_view 现在带目录元数据与草稿值（draft 为 null 表示无草稿）。
  draft?: string | null
  what?: string
  scope?: string
  impact?: string
  changeCost?: string
  sourceRef?: string
}

export interface Scene {
  name: string
  patches: Record<string, string>
  note: string
  why: string
  gain: string
  cost: string
  risk: string
}

export type RowTone = 'drift' | 'ro' | 'ops' | 'draft' | null

export function rowTone(r: ParamRow): RowTone {
  if (r.drift) return 'drift'
  if (r.exposure === 'ops') return 'ops'
  if (r.effect === 'startup' || r.effect === 'restart') return 'ro'
  if (r.draft !== undefined && r.draft !== r.expected) return 'draft'
  return null
}

export function applyScenario(scene: Scene, patch: Record<string, string>): Record<string, string> {
  const next = { ...patch }
  for (const [key, value] of Object.entries(scene.patches)) {
    // 只写与当前值不同的键（相同值不制造伪草稿行）。
    if (next[key] !== value) next[key] = value
  }
  return next
}

export interface DeployDetailMachine {
  machineId: string
  addr: string
  state: string
  version: string | null
  deployedAt: string | null
  configSource: string | null
  gpu: string | null
  gpuUtilPct: number | null
  lastPushAt: string | null
  lastPushBy: string
}

export interface DeployDetailRow {
  labelKey: string
  value: string | null
  valueKey?: string
  params?: Record<string, string>
  tagClass?: 'ok' | 'warn' | 'bad' | 'orange'
  mono?: boolean
  statusRow?: boolean
}

/** 原型 renderDeploy() 2521-2529 行：字段顺序/格式是该卡片的唯一契约。 */
export function deployDetailRows(machine: DeployDetailMachine): DeployDetailRow[] {
  const statusTag = (): 'ok' | 'warn' | 'bad' | 'orange' =>
    machine.state === 'ok' ? 'ok'
      : machine.state === 'warn' ? 'warn'
        : machine.state === 'bad' || !machine.state ? 'bad' : 'orange'
  return [
    {
      labelKey: 'machines.admin.columns.machine',
      value: machine.machineId && machine.addr ? `${machine.machineId} · ${machine.addr}` : null,
      mono: true
    },
    {
      labelKey: 'deploy.field.version',
      value: machine.version || null,
      tagClass: statusTag()
    },
    { labelKey: 'deploy.field.deployedAt', value: machine.deployedAt, mono: true },
    { labelKey: 'deploy.field.configSource', value: machine.configSource },
    {
      labelKey: 'deploy.field.gpu',
      value: machine.gpu
        ? `${machine.gpu}${machine.gpuUtilPct == null ? '' : ` · ${machine.gpuUtilPct}%`}`
        : null
    },
    { labelKey: 'deploy.field.status', value: machine.state || null, statusRow: true },
    machine.lastPushAt && machine.lastPushBy
      ? {
          labelKey: 'deploy.field.lastPush',
          value: null,
          valueKey: 'deploy.lastPush',
          params: { pushed: machine.lastPushAt, by: machine.lastPushBy },
          mono: true
        }
      : { labelKey: 'deploy.field.lastPush', value: null, mono: true }
  ]
}

export const stageOf = (row: ParamRow): string => row.key.split('.')[0] || 'other'

/** 原型 g4 KPI 全部由真实参数目录字段推导，没有来源的场景名显式沿用当前选择。 */
export function deployKpis(
  rows: ParamRow[],
  driftCount: number,
  sceneName: string
): { params: number; drift: number; ops: number; hot: number; scene: string } {
  return {
    params: rows.length,
    drift: driftCount,
    ops: rows.filter((r) => r.exposure === 'ops').length,
    hot: rows.filter((r) => r.effect === 'hot' || r.effect === 'both').length,
    scene: sceneName
  }
}

export function groupChips(rows: ParamRow[]): Array<{ group: string; count: number }> {
  const counts = new Map<string, number>()
  for (const row of rows) {
    const stage = stageOf(row)
    counts.set(stage, (counts.get(stage) ?? 0) + 1)
  }
  return [
    { group: 'ALL', count: rows.length },
    ...[...counts.entries()].map(([group, count]) => ({ group, count }))
  ]
}

export function groupRows(rows: ParamRow[], group: string): ParamRow[] {
  return group === 'ALL' ? rows : rows.filter((row) => stageOf(row) === group)
}

/** 原型的“当前版本”无真源（backend 不下发 group 版本），显式 null 由页面显示 —。 */
export function deployStack(rows: ParamRow[]): Array<{ group: string; count: number; version: null }> {
  return groupChips(rows)
    .filter((chip) => chip.group !== 'ALL')
    .map((chip) => ({ group: chip.group, count: chip.count, version: null }))
}

export interface DiffRow {
  key: string
  current: string
  suggested: string
  state: 'same' | 'diff'
}

export function diffRows(scene: Scene, actual: Record<string, string>): DiffRow[] {
  return Object.entries(scene.patches).map(([key, suggested]) => ({
    key, suggested, current: actual[key] ?? '',
    state: (actual[key] ?? '') === suggested ? 'same' : 'diff',
  }))
}

// ===== Task 5: 四 Tab 数据映射（pipeline 文档 → 服务节点，agent 回执 → 模型/参数） =====

export interface ServiceRow {
  nodeId: string
  role: 'trunk' | 'attach'
  backend?: string
  hook?: string
  lifecycle?: string
  paramCount?: number
  modelName?: string
  runtime?: string
}

export interface ModelRow {
  serviceId: string
  modelId: string
  modelType?: string
  modelParams?: string
  collectedAt?: string | null
  checkStatus?: string
  canEdit?: boolean
  /** 标记该模型是否来自 agent 拉取（vs 初始 workloads） */
  fromAgent?: boolean
}

/** 把 pipeline 文档 trunk + attach 投影出的节点合并为 ServiceRow[]。 */
export function serviceRows(
  trunk: Array<{ nodeId: string; backend?: string; hook?: string }>,
  attach: Array<{ nodeId: string; backend?: string; lifecycle?: string }>,
  nodeStates: Record<string, string>
): ServiceRow[] {
  const rows: ServiceRow[] = []
  for (const n of trunk) {
    rows.push({
      nodeId: n.nodeId,
      role: 'trunk',
      backend: n.backend,
      hook: n.hook,
      runtime: nodeStates[n.nodeId],
    })
  }
  for (const n of attach) {
    rows.push({
      nodeId: n.nodeId,
      role: 'attach',
      backend: n.backend,
      lifecycle: n.lifecycle,
      runtime: nodeStates[n.nodeId],
    })
  }
  return rows
}

import type { PullPipelineResult } from '@/api/machineConfig'

/** 从 agent pull 回执里投影模型行：pipeline.models = {block: modelName}。 */
export function modelRowsFromPull(pull: PullPipelineResult): ModelRow[] {
  if (!pull.ok || !pull.result) return []
  const models = pull.result.pipeline?.models ?? {}
  return Object.entries(models).map(([block, model]) => ({
    serviceId: block,
    modelId: model,
    collectedAt: pull.result?.connectivity ? new Date().toISOString() : null,
    fromAgent: true,
    canEdit: false,
  }))
}

/** pipeline 参数集：pipelines.* 与 runtime.* 平铺键。 */
export function pipelineParamsFromPull(pull: PullPipelineResult): ParamRow[] {
  const params = pull?.result?.pipeline?.params ?? {}
  return Object.entries(params).map(([key, value]) => ({
    key,
    expected: value == null ? null : String(value),
    actual: value == null ? null : String(value),
    drift: false,
    source: 'agent',
    effect: '',
    exposure: '',
    risk: '',
    anchor: '',
  }))
}

/** 取指定 block 前缀下的参数（runtime.${blockKey}.*）。 */
export function modelParamsFromPull(pull: PullPipelineResult, blockKey: string): ParamRow[] {
  const params = pull?.result?.pipeline?.params ?? {}
  const prefix = `runtime.${blockKey}.`
  const sharedPrefix = `${blockKey}.`
  const all: ParamRow[] = []
  for (const [key, value] of Object.entries(params)) {
    if (key.startsWith(prefix) || key.startsWith(sharedPrefix)) {
      all.push({
        key,
        expected: value == null ? null : String(value),
        actual: value == null ? null : String(value),
        drift: false,
        source: 'agent',
        effect: '',
        exposure: '',
        risk: '',
        anchor: '',
      })
    }
  }
  return all
}

/** 找到出现在 pipeline params 里、又被某个 block params 引用的"共享"参数段名（split('.') 最后一段）。 */
export function sharedParamKeysFromPull(pull: PullPipelineResult): string[] {
  const params = pull?.result?.pipeline?.params ?? {}
  // key 的"段" = 最后一个 '.' 之后的部分
  const segments = Object.keys(params).map((k) => k.split('.').pop()!)
  const counts = new Map<string, number>()
  for (const s of segments) counts.set(s, (counts.get(s) ?? 0) + 1)
  // 出现 ≥ 2 次：意味着同一个段名在多个前缀（pipeline / 不同 block）下都有
  return [...counts.entries()].filter(([, c]) => c >= 2).map(([k]) => k)
}

/** 多实例机器级采集提示——长度 ≤ 1 返回 null。 */
export function pullMultiInstanceHint(
  instances: Array<{ instanceId?: string }>
): string | null {
  if (instances.length <= 1) return null
  return `机器级采集，本机挂 ${instances.length} 个 pipeline 实例共享`
}
