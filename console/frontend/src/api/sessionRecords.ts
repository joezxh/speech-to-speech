import { api, client } from './client'
import type { Page } from '@/types/api'
import { readToken } from '@/utils/storage'

/**
 * `/api/v1/session-records`：会话记录管理（一次通话 = 一条记录 + 逐行消息）。
 * 保存入口在通话结束（stop()）时由前端调用，带 JWT；行字段 camelCase。
 */
export interface SessionMessageRow {
  id: number
  ordinal: number
  role: 'user' | 'assistant' | 'tool'
  type: 'text' | 'audio'
  content: string
  interrupted: boolean
  /** ok | fail —— 用户行=STT 结果，助手行=TTS 结果。 */
  status: 'ok' | 'fail'
  /** 该条语音时长（毫秒）；无音频来源时为 0，展示层显示 —。 */
  durationMs: number
  createdAt: string
}

export interface SessionRecordRow {
  id: number
  userId: string
  title: string
  note: string
  pipelineSessionId: string
  instanceId: string
  node: string
  state: 'done' | 'failed'
  turns: number
  durationMs: number
  ttfaMs: number | null
  createdAt: string
  updatedAt: string
  /** 列表/详情行始终带（原型历史页列：消息数 + 转写摘录）。 */
  messageCount: number
  excerpt: string
  messages?: SessionMessageRow[]
  /** 详情才带：音频片段概要（不含字节），按 messageOrdinal 对齐消息行。 */
  clips?: SessionClipRow[]
}

export interface SessionClipRow {
  id: number
  role: 'user' | 'assistant'
  itemRef: string
  messageOrdinal: number
  durationMs: number
  sizeBytes: number
}

export interface SessionRecordStats {
  total: number
  done: number
  failed: number
  turns: number
  avgDurationMs: number
  avgTtfaMs: number
}

export interface SessionRecordQuery {
  q?: string
  state?: string
  inst?: string
  range?: string
  from_date?: string
  to_date?: string
  page?: number
  pageSize?: number
}

export interface SessionSavePayload {
  title: string
  note?: string
  pipelineSessionId?: string
  instanceId?: string
  node?: string
  state?: 'done' | 'failed'
  turns?: number
  durationMs?: number
  ttfaMs?: number | null
  messages: Array<{
    role: string
    type: string
    content: string
    interrupted?: boolean
    status?: 'ok' | 'fail'
    durationMs?: number
  }>
}

export const listSessionRecords = (query: SessionRecordQuery = {}): Promise<Page<SessionRecordRow>> =>
  api.get<Page<SessionRecordRow>>('/session-records', { params: query })

/** 实例下拉数据源（历史页筛选卡）：非空 (instanceId, node) 对去重。 */
export const listSessionRecordInstances = (): Promise<Array<{ instanceId: string; node: string }>> =>
  api.get<Array<{ instanceId: string; node: string }>>('/session-records/instances')

/** LB 路由决策行（对话页「访问路由」tab）。 */
export interface RouteLogRow {
  at: string
  sessionKey: string
  ruleId: number | null
  matched: boolean
  instanceId: string | null
  stickyHit: boolean
  isCanary: boolean
  inputTokens: number
  outputTokens: number
}

export const listRouteLogs = (limit = 50): Promise<RouteLogRow[]> =>
  api.get<RouteLogRow[]>('/session-records/route-logs', { params: { limit } })

export const sessionRecordStats = (): Promise<SessionRecordStats> =>
  api.get<SessionRecordStats>('/session-records/stats')

export const getSessionRecord = (id: number): Promise<SessionRecordRow> =>
  api.get<SessionRecordRow>(`/session-records/${id}`)

export const saveSessionRecord = (payload: SessionSavePayload): Promise<SessionRecordRow> =>
  api.post<SessionRecordRow>('/session-records', payload)

/**
 * 页面刷新/关闭时 axios 请求会被取消；用原生 fetch + keepalive 把消息记录送出去。
 * 音频片段走不到这里（浏览器 keepalive body 限额），由显式结束通话的 stop() 路径上传。
 */
export const saveSessionRecordKeepalive = async (payload: SessionSavePayload): Promise<void> => {
  const token = readToken()
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (token) headers.Authorization = `Bearer ${token}`
  const response = await fetch('/api/v1/session-records', {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
    keepalive: true
  })
  if (!response.ok) throw new Error(`save on unload failed: ${response.status}`)
}

export const updateSessionRecord = (
  id: number,
  patch: { title?: string; note?: string }
): Promise<SessionRecordRow> => api.patch<SessionRecordRow>(`/session-records/${id}`, patch)

export const deleteSessionRecord = (id: number): Promise<void> =>
  api.delete<undefined>(`/session-records/${id}`).then(() => undefined)

export const deleteSessionRecords = (ids: number[]): Promise<{ deleted: number }> =>
  api.post<{ deleted: number }>('/session-records/batch-delete', { ids })

export const updateSessionMessage = (
  recordId: number,
  messageId: number,
  content: string
): Promise<SessionMessageRow> =>
  api.patch<SessionMessageRow>(`/session-records/${recordId}/messages/${messageId}`, { content })

export const deleteSessionMessage = (recordId: number, messageId: number): Promise<void> =>
  api.delete<undefined>(`/session-records/${recordId}/messages/${messageId}`).then(() => undefined)

export const clearSessionMessages = (recordId: number): Promise<{ cleared: number }> =>
  api.post<{ cleared: number }>(`/session-records/${recordId}/messages/clear`)

/** 上传一段会话音频（multipart，snake_case 表单字段与后端 Form 参数一致）。 */
export const uploadSessionClip = (
  recordId: number,
  clip: {
    role: 'user' | 'assistant'
    itemRef: string
    messageOrdinal: number
    sampleRate: number
    durationMs: number
    blob: Blob
  }
): Promise<SessionClipRow> => {
  const form = new FormData()
  form.append('file', new File([clip.blob], 'clip.wav', { type: 'audio/wav' }))
  form.append('message_ordinal', String(clip.messageOrdinal))
  form.append('role', clip.role)
  form.append('item_ref', clip.itemRef)
  form.append('sample_rate', String(clip.sampleRate))
  form.append('duration_ms', String(clip.durationMs))
  return api.post<SessionClipRow>(`/session-records/${recordId}/clips`, form)
}

/** 回放已保存片段：取字节 → objectURL（调用方负责 revokeObjectURL）。
 *  字节端点不走 `{code,data}` envelope，必须用原始 client（api.get 会错误解包 Blob）。 */
export const fetchSessionClipUrl = (recordId: number, clipId: number): Promise<string> =>
  client
    .get<Blob>(`/api/v1/session-records/${recordId}/clips/${clipId}`, { responseType: 'blob' })
    .then((response) => URL.createObjectURL(response.data))
