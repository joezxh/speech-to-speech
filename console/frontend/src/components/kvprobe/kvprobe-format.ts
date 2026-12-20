/**
 * KvProbe 调试页的纯展示工具：时间兼容格式化、比率/概率/时延格式与标签配色。
 * 单独成文件便于视图、子组件与 spec 共用同一套确定性输出。
 */
import dayjs from 'dayjs'

import type { KvProbeEvent, KvProbeProbabilities } from '@/api/kvProbe'

/** 引擎 `ts` 可能是秒级 epoch、毫秒 epoch 或 ISO 字符串，统一换算成毫秒；无法解析返回 null。 */
export function toEpochMs(value: number | string | null | undefined): number | null {
  if (value === undefined || value === null || value === '') return null
  if (typeof value === 'number' && Number.isFinite(value)) {
    return value < 1e12 ? value * 1000 : value
  }
  const raw = String(value).trim()
  if (/^-?\d+(\.\d+)?$/.test(raw)) {
    const n = Number(raw)
    if (Number.isFinite(n)) return n < 1e12 ? n * 1000 : n
  }
  const parsed = dayjs(raw)
  return parsed.isValid() ? parsed.valueOf() : null
}

/** 事件表时间列：HH:mm:ss.SSS（UTC 由 vitest TZ 固定，页面运行时取浏览器本地时区）。 */
export function formatKvEventTime(event: KvProbeEvent): string {
  const fromTs = toEpochMs(event.ts)
  const fromCreated = event.created_at ? dayjs(event.created_at).valueOf() : null
  const ms = fromTs ?? (Number.isFinite(fromCreated) ? fromCreated : null)
  if (ms === null || !Number.isFinite(ms)) return '—'
  return dayjs(ms).format('HH:mm:ss.SSS')
}

/** 0–1 比率转百分比；null/非法值显示破折号。 */
export function formatPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  return `${(value * 100).toFixed(digits)}%`
}

/** 概率保留两位小数（契约要求）；缺失显示破折号。 */
export function formatProb(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  return value.toFixed(2)
}

/** probe_ms 原样保留最多两位小数并带单位。 */
export function formatMs(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  return `${Math.round(value * 100) / 100} ms`
}

/** 概率摘要：`w 0.02 · b 0.03 · s 0.91 · i 0.04`，只拼存在的键。 */
export function probSummary(p: KvProbeProbabilities | null | undefined): string {
  if (!p) return '—'
  const order: Array<keyof KvProbeProbabilities> = ['w', 'b', 's', 'i']
  const parts = order
    .filter((k) => typeof p[k] === 'number' && Number.isFinite(p[k] as number))
    .map((k) => `${k} ${(p[k] as number).toFixed(2)}`)
  return parts.length > 0 ? parts.join(' · ') : '—'
}

const DECISION_TAG_COLORS: Record<string, string> = {
  WAIT: 'default',
  BACKCHANNEL: 'cyan',
  SPEAK: 'green',
  INTERRUPT: 'red',
  CONTINUE: 'blue',
  YIELD: 'orange'
}

export function decisionTagColor(decision: string | null | undefined): string {
  return decision ? (DECISION_TAG_COLORS[decision] ?? 'default') : 'default'
}

const EVENT_TAG_COLORS: Record<string, string> = {
  partial_probe: 'blue',
  final_probe: 'geekblue',
  decision: 'purple',
  error: 'red',
  lcp_invalidate: 'orange',
  overlap_probe: 'cyan'
}

export function eventTagColor(eventType: string | null | undefined): string {
  return eventType ? (EVENT_TAG_COLORS[eventType] ?? 'default') : 'default'
}

/** 决策键 → 对应概率键，用于在统计卡上取该决策的置信度。 */
export const DECISION_PROB_KEY: Record<string, keyof KvProbeProbabilities> = {
  WAIT: 'w',
  BACKCHANNEL: 'b',
  SPEAK: 's',
  INTERRUPT: 'i',
  CONTINUE: 'c',
  YIELD: 'y'
}
