/** deploy 页纯视图模型（Task 23，11 列宽表/场景顾问/行级下发）。 */

export interface ParamRow {
  key: string
  stage?: string
  backend?: string | null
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
  default?: unknown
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

// ===== 按生效方式分类（部署页参数筛选与统计的唯一口径） =====

export const PARAM_SCOPES = ['global', 'pipeline', 'model', 'service'] as const
export type ParamScope = (typeof PARAM_SCOPES)[number]

/** 与后端 cfg_param_scope.resolve_scope 同口径；目录未填 scope 时一律 global。 */
export function scopeOf(row: ParamRow): ParamScope {
  return (PARAM_SCOPES as readonly string[]).includes(row.scope ?? '')
    ? (row.scope as ParamScope)
    : 'global'
}

export const PARAM_CATEGORIES = ['all', 'hot', 'ops', 'model'] as const
export type ParamCategory = (typeof PARAM_CATEGORIES)[number]
export type EffectCategory = Exclude<ParamCategory, 'all'>

/**
 * 参数按生效方式三分类，且三类互斥：
 * 1. model —— scope=model（catalog stage llm/stt/tts/vad），改模型需重载；
 * 2. hot —— effect=hot/both，会话内秒级生效；
 * 3. ops —— 其余，重启进程才生效。
 * 模型归属优先于 hot：模型参数即使标 hot，真正生效仍要走模型重载链路。
 */
export function categoryOf(row: ParamRow): EffectCategory {
  if (scopeOf(row) === 'model') return 'model'
  if (row.effect === 'hot' || row.effect === 'both') return 'hot'
  return 'ops'
}

export function categoryRows(rows: ParamRow[], category: ParamCategory): ParamRow[] {
  return category === 'all' ? rows : rows.filter((row) => categoryOf(row) === category)
}

export function categoryCount(rows: ParamRow[], category: ParamCategory): number {
  return categoryRows(rows, category).length
}

/** 原型 g4 KPI 全部由真实参数目录字段推导，没有来源的场景名显式沿用当前选择。 */
export function deployKpis(
  rows: ParamRow[],
  driftCount: number,
  sceneName: string
): { params: number; drift: number; ops: number; hot: number; model: number; scene: string } {
  return {
    params: rows.length,
    drift: driftCount,
    ops: categoryCount(rows, 'ops'),
    hot: categoryCount(rows, 'hot'),
    model: categoryCount(rows, 'model'),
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
  /** 服务接口地址（来自服务注册表 endpoint / 机器上报 publicAddr）。 */
  endpoint?: string
  /** 接口参数信息：原样 JSON，用于列内摘要与 hover 面板。 */
  interfaceParams?: string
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

/**
 * console 的 pull 端点把 command_waiter 的完整回执放进 result：
 * `{ok, result: <agent payload>, error, status}`；测试/旧回执可能直接是 agent payload。
 * 这里统一取出真正的 agent payload，两种形状都兼容。
 */
export function pullAgentPayload(pull: PullPipelineResult): Record<string, any> {
  const outer = pull as any
  return (outer?.result?.result ?? outer?.result ?? {}) as Record<string, any>
}

/** 从 agent pull 回执里投影模型行：pipeline.models = {block: modelName}，参数按 block 前缀切出。 */
export function modelRowsFromPull(pull: PullPipelineResult): ModelRow[] {
  if (!pull.ok || !pull.result) return []
  const payload = pullAgentPayload(pull)
  const models = payload.pipeline?.models ?? {}
  const params = payload.pipeline?.params ?? {}
  return Object.entries(models).map(([block, model]) => {
    const runtimePrefix = `runtime.${block}.`
    const sharedPrefix = `${block}.`
    const modelParams = Object.entries(params)
      .filter(([key]) => key.startsWith(runtimePrefix) || key.startsWith(sharedPrefix))
      .map(([key, value]) => `${key}=${value == null ? '' : String(value)}`)
      .join('\n')
    return {
      serviceId: block,
      modelId: String(model),
      modelParams: modelParams || undefined,
      collectedAt: payload.connectivity ? new Date().toISOString() : null,
      fromAgent: true,
      canEdit: false,
    }
  })
}

/** pipeline 参数集：pipelines.* 与 runtime.* 平铺键。 */
export function pipelineParamsFromPull(pull: PullPipelineResult): ParamRow[] {
  const params = pullAgentPayload(pull).pipeline?.params ?? {}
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
  const params = pullAgentPayload(pull).pipeline?.params ?? {}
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
  const params = pullAgentPayload(pull).pipeline?.params ?? {}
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

// ===== 按模型配置（模型下拉 → backend 过滤参数视图 → 精确 model_reload） =====

import type { ModelCard, ModelConfigResult } from '@/api/models'
import type { OpsMachineCommandResult } from '@/api/machineConfig'

/** 引擎 stage → model_reload 模块；console/agent 白名单只有 asr/llm/tts，vad 无热重载。 */
export const STAGE_RELOAD_MODULE: Record<string, string | null> = {
  vad: null,
  stt: 'asr',
  llm: 'llm',
  tts: 'tts',
}

/** 历史控制台/目录标签 → 代码注册表 backend 名。 */
export const BACKEND_ALIASES: Record<string, string> = {
  openai_compatible: 'openai',
  voxcpm2: 'voxcpm',
}

/** 归一 backend 裸名，兼容旧模型卡/旧目录标签。 */
export function canonicalBackend(value: string | null | undefined): string | null {
  if (!value) return null
  return BACKEND_ALIASES[value] ?? value
}

/** 注册卡 backendName（形如 stt.qwen3-asr）→ 目录 backend 裸名（qwen3-asr）。 */
export function plainBackend(backendName: string | null | undefined): string | null {
  if (!backendName) return null
  const parts = backendName.split('.')
  return canonicalBackend(parts[parts.length - 1] || null)
}

/**
 * 参数行是否属于当前所选模型的 backend：
 * backend 未解析出（未选模型/模型不在注册表）或行本身无 backend（stage 共享参数）时恒显示。
 */
export function paramVisibleForModel(row: ParamRow, backend: string | null | undefined): boolean {
  if (!backend) return true
  if (!row.backend) return true
  return canonicalBackend(row.backend) === canonicalBackend(backend)
}

/** 当前模型 ID → 注册卡的 backend 裸名；找不到注册卡返回 null（参数视图不过滤）。 */
export function modelBackendOf(
  cards: Array<Pick<ModelCard, 'modelId' | 'backendName'>>,
  currentModelId: string | null | undefined
): string | null {
  if (!currentModelId) return null
  const card = cards.find((c) => c.modelId === currentModelId)
  return card ? plainBackend(card.backendName) : null
}

/** 模型卡 defaultLoadParams 里找某目录 key 的默认值：按 key 段后缀匹配
 * （defaultLoadParams 存短名如 model_name，目录 key 是 stt.stt_model_name / llm.model_name）。
 */
export function modelDefaultFor(
  card: Pick<ModelCard, 'defaultLoadParams'> | null | undefined,
  rowKey: string
): string | undefined {
  if (!card?.defaultLoadParams) return undefined
  for (const [name, value] of Object.entries(card.defaultLoadParams)) {
    if (value === null || value === undefined) continue
    if (rowKey === name || rowKey.endsWith(`.${name}`)) return String(value)
  }
  return undefined
}

/**
 * 选择某模型卡后应写入草稿的**真实 catalog 配置键**（键形如 llm.model_name /
 * stt.stt_model_name / vad.backend——注意没有 runtime.* 前缀，catalog 外的键
 * 会被后端 putDraft 校验 400 拒绝）：
 * - `{stage}.backend` = 裸后端名（qwen3-asr / chat-completions / silero…）
 * - 该 stage 目录中的 `*model_name` 行：值优先取卡 defaultLoadParams 对应短名，
 *   其次 repoId（本地权重 HF id），再次 modelNames 分号列表第一项（API 卡）。
 */
export function modelConfigPatchFor(
  stage: string,
  card: {
    backendName?: string | null
    defaultLoadParams?: Record<string, unknown> | null
    repoId?: string | null
    modelNames?: string | null
  } | null | undefined,
  catalogRows: Array<Pick<ParamRow, 'key' | 'stage' | 'backend'>>
): Record<string, string> {
  if (!card) return {}
  const backend = plainBackend(card.backendName)
  const out: Record<string, string> = { [`${stage}.backend`]: backend || '' }
  // 目录展示名（stt.model_name）→ 引擎字段名（stt_model_name）：
  // defaultLoadParams 的键是引擎字段名，展示名查不到时补 stage 前缀兜底
  // （与 backend_registry 的 STT/TTS_STAGE_FIELDS、layout_service.DISPLAY_NAME_FIELDS 同源）。
  const engineFieldPrefix = stage === 'stt' || stage === 'tts' ? `${stage}_` : ''
  const fromCard =
    (name: string): string | undefined => {
      const engineName = engineFieldPrefix ? `${engineFieldPrefix}${name}` : name
      const dl = card.defaultLoadParams?.[name] ?? card.defaultLoadParams?.[engineName]
      if (dl !== null && dl !== undefined && dl !== '') return String(dl)
      if (card.repoId) return card.repoId
      const first = (card.modelNames || '')
        .split(';')
        .map((s) => s.trim())
        .filter(Boolean)[0]
      return first || undefined
    }
  for (const row of catalogRows) {
    if (row.stage !== stage) continue
    if (!row.key.endsWith('model_name')) continue
    // 只写属于该卡后端的行（backend=null/缺省 = stage 通用行，如 llm.model_name），
    // 避免把其它后端的模型名也改掉
    if (row.backend && canonicalBackend(row.backend) !== canonicalBackend(backend)) continue
    const short = row.key.slice(stage.length + 1)
    const value = fromCard(short)
    if (value !== undefined) out[row.key] = value
  }
  return out
}

function isBaseUrlKey(leaf: string): boolean {
  const low = leaf.toLowerCase()
  return low === 'base_url' || low === 'baseurl' || low === 'api_base' || low === 'endpoint' || low === 'url'
    || low.endsWith('_base_url') || low.endsWith('_baseurl')
}

function isApiKeyKey(leaf: string): boolean {
  const low = leaf.toLowerCase()
  return low === 'api_key' || low === 'apikey' || low.endsWith('_api_key') || low.endsWith('_apikey')
}

/**
 * 模型卡关联 provider（服务接入配置）应写入草稿的键：
 * 兼容旧 llm.BASE_URL / llm.API_KEY，也覆盖 STT/TTS/LLM 的 *_base_url / *_api_key 字段。
 */
export function providerConfigPatchFor(
  stage: string,
  provider: { baseurl?: string | null; apikey?: string | null } | null | undefined,
  catalogRows: Array<Pick<ParamRow, 'key' | 'stage'>>
): Record<string, string> {
  if (!provider) return {}
  const out: Record<string, string> = {}
  for (const row of catalogRows) {
    if (row.stage !== stage) continue
    const leaf = row.key.slice(stage.length + 1)
    if (isBaseUrlKey(leaf) && provider.baseurl) out[row.key] = provider.baseurl
    if (isApiKeyKey(leaf) && provider.apikey) out[row.key] = provider.apikey
  }
  return out
}

/** 接口返回的 defaults → 目录 key → 字符串值。 */
export function modelDefaultsFromConfig(
  result: Pick<ModelConfigResult, 'defaults'> | null | undefined
): Record<string, string> {
  if (!result?.defaults) return {}
  return { ...result.defaults }
}

/** 接口返回的完整参数列表 → 弹窗行形态（用于补全目录缺失项）。 */
export function resolvedParamsAsRows(
  result: Pick<ModelConfigResult, 'params'> | null | undefined
): Array<ParamRow & { type?: string; choices?: string[] }> {
  if (!result?.params) return []
  return result.params.map((param) => ({
    key: param.key,
    stage: param.stage,
    backend: canonicalBackend(param.backend),
    expected: null,
    actual: null,
    drift: false,
    source: 'model',
    effect: param.effect,
    exposure: param.exposure,
    risk: param.risk,
    anchor: param.sourceRef,
    what: param.what,
    scope: param.scope,
    impact: param.impact,
    changeCost: param.changeCost,
    sourceRef: param.sourceRef,
    default: param.default,
    type: param.type,
    choices: param.choices,
  }))
}

/** 该模型配置涉及的草稿键（切换模型时用于清理旧值）。 */
export function modelDerivedKeys(
  stage: string,
  result: Pick<ModelConfigResult, 'defaults' | 'params'> | null | undefined
): string[] {
  const keys = new Set<string>([`${stage}.backend`])
  for (const key of Object.keys(result?.defaults ?? {})) keys.add(key)
  for (const param of result?.params ?? []) {
    if (param.backend) keys.add(param.key)
  }
  return [...keys]
}

/** 判断某 patch 键是否属于指定 stage 的模型派生键（backend 键 / *model_name 行 / llm.BASE_URL / llm.API_KEY）。 */
export function isStageModelConfigKey(
  key: string,
  stage: string,
  stageOfKey: (k: string) => string | undefined
): boolean {
  if (key === `${stage}.backend`) return true
  if (stage === 'llm' && (key === 'llm.BASE_URL' || key === 'llm.API_KEY')) {
    return true
  }
  if (!key.endsWith('model_name')) return false
  return stageOfKey(key) === stage || key.startsWith(`${stage}.`)
}

/**
 * 从模型草稿 patch 反推某 stage 当前选中的模型卡：
 * 对每张候选卡按 modelConfigPatchFor 同口径计算「选中该卡会写入的派生键」，
 * 与 patch 中该 stage 的键值比对打分，唯一最高分者即为选中模型。
 * patch 不含该 stage 的模型派生键、或命中歧义时返回 null
 * （由页面沿用 agent 上报/负载兜底，避免把不确定的模型强塞回下拉）。
 */
export function stageModelIdFromPatch(
  stage: string,
  patch: Record<string, string>,
  cards: Array<
    Pick<
      ModelCard,
      'modelId' | 'kind' | 'kinds' | 'backendName' | 'defaultLoadParams' | 'repoId' | 'modelNames'
    >
  >,
  catalogRows: Array<Pick<ParamRow, 'key' | 'stage' | 'backend'>>
): string | null {
  if (patch[`${stage}.backend`] === undefined) return null
  let bestId: string | null = null
  let bestScore = 0
  let tied = false
  for (const card of cards) {
    if (card.kind !== stage && !(card.kinds ?? []).includes(stage)) continue
    const derived = modelConfigPatchFor(stage, card, catalogRows)
    if (!Object.keys(derived).length) continue
    let score = 0
    for (const [key, value] of Object.entries(derived)) {
      if (patch[key] === value) score += 1
    }
    if (!score) continue
    if (score > bestScore) {
      bestId = card.modelId
      bestScore = score
      tied = false
    } else if (score === bestScore) {
      tied = true
    }
  }
  return tied ? null : bestId
}

export interface ReloadPlan {
  /** 需要下发 model_reload 的模块（白名单内） */
  modules: string[]
  /** 含 VAD 改动 → model_reload 不支持，需附带重启 */
  needsRestart: boolean
}

/** 由模型草稿 patch 精确推断 reload 计划：按目录行的 stage 映射模块，vad 转 restart。 */
export function reloadPlanForPatch(
  patch: Record<string, string>,
  rows: Array<Pick<ParamRow, 'key' | 'stage'>>
): ReloadPlan {
  const modules = new Set<string>()
  let needsRestart = false
  for (const key of Object.keys(patch)) {
    const stage = rows.find((r) => r.key === key)?.stage ?? ''
    const mod = STAGE_RELOAD_MODULE[stage]
    if (mod) {
      modules.add(mod)
    } else if (stage === 'vad') {
      needsRestart = true
    } else {
      // key 不在目录里（罕见）：按前缀兜底，与旧逻辑口径一致
      const lower = key.toLowerCase()
      if (lower.includes('asr') || lower.startsWith('stt.')) modules.add('asr')
      else if (lower.startsWith('llm.')) modules.add('llm')
      else if (lower.startsWith('tts.')) modules.add('tts')
    }
  }
  return { modules: [...modules], needsRestart }
}

export type CommandTerminalStatus = 'succeeded' | 'failed' | 'expired'

export interface CommandWaitResult {
  status: CommandTerminalStatus | 'timeout'
  command?: OpsMachineCommandResult
}

/**
 * 轮询命令列表直到目标命令进入终态（succeeded/failed/expired）或超时。
 * fetchCommands 由调用方注入（便于测试）；单次拉取失败按网络抖动处理继续轮询。
 */
export async function waitForCommandResult(
  fetchCommands: () => Promise<OpsMachineCommandResult[]>,
  commandId: string,
  opts: { timeoutMs?: number; intervalMs?: number } = {}
): Promise<CommandWaitResult> {
  const timeoutMs = opts.timeoutMs ?? 180_000
  const intervalMs = opts.intervalMs ?? 2_000
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    try {
      const list = await fetchCommands()
      const command = list.find((c) => c.command_id === commandId)
      if (
        command &&
        (command.status === 'succeeded' || command.status === 'failed' || command.status === 'expired')
      ) {
        return { status: command.status, command }
      }
    } catch {
      // 网络抖动 / 后端瞬时不可达：继续轮询直到超时
    }
    await new Promise((resolve) => setTimeout(resolve, intervalMs))
  }
  return { status: 'timeout' }
}