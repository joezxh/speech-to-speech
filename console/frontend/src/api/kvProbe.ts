/**
 * W7 — KV 探测调试页 API（D7 / §4.4 契约）。
 *
 * 与 `api/turn-latency.ts` 一样复用 `./client`：baseURL 已是 `/api/v1`，
 * 响应信封 `{ code, message, data }` 由 `request<T>()` 统一拆包，这里的类型
 * 全部描述信封内的 `data`。后端由另一代理并行实现，字段以引擎透传为准，
 * 因此事件字段大多可选，未知载荷用 `Record<string, unknown>` 承接。
 */
import { api } from './client'

const BASE = '/ops/kv-probe'

/**
 * 已知决策取值；引擎可能透传新字符串，故保留开放逃生口。
 * `string & Record<never, never>` 与 `(string & {})` 等价（保留字面量补全），
 * 但不触发 @typescript-eslint/ban-types 对裸 `{}` 的禁令。
 */
export type KvProbeDecision =
  | 'WAIT'
  | 'BACKCHANNEL'
  | 'SPEAK'
  | 'INTERRUPT'
  | 'CONTINUE'
  | 'YIELD'
  | (string & Record<never, never>)

/** 已知事件类型；同样不封死联合。 */
export type KvProbeEventType =
  | 'partial_probe'
  | 'final_probe'
  | 'decision'
  | 'error'
  | 'lcp_invalidate'
  | 'overlap_probe'
  | (string & Record<never, never>)

/** W/B/S/I（等待/附和/发言/打断）与 C/H/Y/T（继续/保持/让步/接管）。 */
export interface KvProbeProbabilities {
  w?: number
  b?: number
  s?: number
  i?: number
  c?: number
  h?: number
  y?: number
  t?: number
  [key: string]: number | undefined
}

/** LCP 前缀缓存差分信息，全部可能缺失。 */
export interface KvProbeLcp {
  lcp?: number
  kept_tokens?: number
  tail_tokens?: number
  fully_hit?: boolean
  n_reused?: number
  n_decoded?: number
  [key: string]: unknown
}

/**
 * 事件行：同时兼容两种来源。
 * - `/events` 历史表（W6 后端）：时间为 ISO 字符串，LCP 被索引器扁平化为
 *   `lcp_kept/lcp_tail/n_reused/n_decoded`，引擎原始事件（含 `probabilities`
 *   与嵌套 `lcp` 块）完整保留在 `payload`；
 * - `/state` 实时 ring 快照：引擎原始事件，可能直接带 `probabilities` 与 `lcp`。
 */
export interface KvProbeEvent {
  id?: number | string
  /** 秒级 epoch、毫秒 epoch 或 ISO 字符串，展示层做兼容格式化。 */
  ts?: number | string
  session_id?: string
  turn_id?: string | number
  event_type?: KvProbeEventType
  source?: string
  version?: number
  lcp_version?: number | null
  /** W6 历史表扁平化的 LCP 差分列。 */
  lcp_kept?: number | null
  lcp_tail?: number | null
  n_reused?: number | null
  n_decoded?: number | null
  probe_ms?: number | null
  decision?: KvProbeDecision | null
  confidence?: number | null
  /** 引擎实时事件可能在顶层直接携带概率分布。 */
  probabilities?: KvProbeProbabilities | null
  lcp?: KvProbeLcp | null
  /** 历史表行：完整引擎原始 JSON，概率/嵌套 lcp 从这里回退读取。 */
  payload?: Record<string, unknown> | null
  created_at?: string
  [key: string]: unknown
}

/**
 * 统计聚合：W6 `/stats` 的 DB 字段（event_count/by_type/probe_p50_ms…）
 * 与引擎 `/state.stats` / 早期契约的富字段（total_count/lcp_hit_rate/…）共存，
 * 视图层做归一回退。
 */
export interface KvProbeStats {
  // —— W6 console 后端 /stats 实际返回 ——
  window_s?: number
  session_id?: string | null
  event_count?: number
  by_type?: Record<string, number>
  probe_samples?: number
  probe_avg_ms?: number | null
  probe_p50_ms?: number | null
  probe_p95_ms?: number | null
  latest_event_ts?: string | null
  // —— 引擎 ring stats / 计划契约的富字段（可能缺失） ——
  total_count?: number
  event_type_counts?: Record<string, number>
  probe_ms_p50?: number | null
  probe_ms_p95?: number | null
  error_count?: number
  /** 0–1 的比率；null 表示暂无样本。 */
  lcp_hit_rate?: number | null
  last_decision?: string | null
  last_probabilities?: KvProbeProbabilities | null
  [key: string]: unknown
}

/**
 * 配置为 snake_case 原样透传。已知字段在抽屉中给出类型化表单，
 * 索引签名保证后端新增字段在 GET 回显时不被类型系统吞掉。
 */
export interface KvProbeConfig {
  enable_streaming_kv_probe?: boolean
  kv_probe_bridge_url?: string
  kv_probe_bridge_timeout_ms?: number
  kv_probe_throttle_ms?: number
  kv_probe_min_interval_ms?: number
  kv_probe_ring_size?: number
  kv_backchannel_threshold?: number
  kv_probe_enable_audio?: boolean
  kv_probe_overlap_enabled?: boolean
  kv_probe_controls_turn?: boolean
  kv_probe_prefetch_hint?: boolean
  kv_lcp_enabled?: boolean
  kv_lcp_suffix_only?: boolean
  kv_lcp_allowed_hosts?: string
  [key: string]: unknown
}

/** 字段级失败；引擎/代理可能只给 `{field:"*",reason}` 或任意附加键，故均可选。 */
export interface KvProbeConfigFailure {
  field?: string
  reason?: string
  [key: string]: unknown
}

/** PUT /config 的热更新结果：applied 为已生效字段，failed 带原因（含 restart_required）。 */
export interface KvProbeConfigResult {
  applied: string[]
  failed: KvProbeConfigFailure[]
}

export interface KvProbeEventPage {
  items: KvProbeEvent[]
  total: number
  page: number
  page_size: number
}

export interface KvProbeState {
  enabled: boolean
  /** 缺省视为可达；仅显式 false 或 state 请求失败时展示不可达警告。 */
  engine_reachable?: boolean
  /** 降级响应（引擎不可达）可能不带 config；配置抽屉另行调用 GET /config。 */
  config?: KvProbeConfig | null
  stats?: KvProbeStats | null
  events?: KvProbeEvent[]
  /** 降级时后端给出的 `code: message` 原因串。 */
  reason?: string
  [key: string]: unknown
}

export interface KvProbeEventQuery {
  page?: number
  page_size?: number
  session_id?: string
  event_type?: string
  since?: string
  until?: string
}

export interface KvProbeStatsQuery {
  session_id?: string
  window_s?: number
}

export interface KvProbeStateQuery {
  session_id?: string
  limit?: number
}

/** 拼查询串：空字符串 / null / undefined 一律不带，避免后端收到 `session_id=` 噪声。 */
function toQuery(params: Record<string, string | number | null | undefined>): string {
  const usp = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') usp.set(key, String(value))
  }
  const qs = usp.toString()
  return qs ? `?${qs}` : ''
}

export function listKvProbeEvents(query: KvProbeEventQuery = {}): Promise<KvProbeEventPage> {
  return api.get<KvProbeEventPage>(
    `${BASE}/events${toQuery({
      page: query.page,
      page_size: query.page_size,
      session_id: query.session_id,
      event_type: query.event_type,
      since: query.since,
      until: query.until
    })}`
  )
}

export function getKvProbeStats(query: KvProbeStatsQuery = {}): Promise<KvProbeStats> {
  return api.get<KvProbeStats>(
    `${BASE}/stats${toQuery({ session_id: query.session_id, window_s: query.window_s })}`
  )
}

export function getKvProbeState(query: KvProbeStateQuery = {}): Promise<KvProbeState> {
  return api.get<KvProbeState>(
    `${BASE}/state${toQuery({ session_id: query.session_id, limit: query.limit })}`
  )
}

export function getKvProbeConfig(): Promise<KvProbeConfig> {
  return api.get<KvProbeConfig>(`${BASE}/config`)
}

/** 契约要求 PUT 并兼容 PATCH；前端按主方法 PUT 发送部分配置字段。 */
export function saveKvProbeConfig(patch: Partial<KvProbeConfig>): Promise<KvProbeConfigResult> {
  return api.put<KvProbeConfigResult>(`${BASE}/config`, patch)
}
