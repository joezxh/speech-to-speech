import { api, client } from './client'
import type { Page } from '@/types/api'
import type {
  BindTarget,
  CreateVoiceForm,
  CreateVoiceResult,
  UpdateVoiceForm,
  VoiceBackend,
  VoiceBindResult,
  VoiceFilter,
  VoiceRow
} from '@/types/voice-library'

/** 列表与 A.0 的分页包络同形（`{list,total,page,pageSize}`）。 */
export function listVoices(filter: VoiceFilter = {}): Promise<Page<VoiceRow>> {
  return api.get<Page<VoiceRow>>('/voices', { params: filter })
}

export function listVoiceBackends(): Promise<{ list: VoiceBackend[] }> {
  return api.get<{ list: VoiceBackend[] }>('/voices/backends')
}

export function getVoice(id: string): Promise<VoiceRow> {
  return api.get<VoiceRow>(`/voices/${id}`)
}

/**
 * 上传必须是 `FormData`：`client` 没有默认 `Content-Type`，axios 才会自己补上
 * 带 boundary 的 `multipart/form-data`。`consent` 由这一层固定写入，界面不再
 * 提供授权勾选（§3.11.5 的生物特征授权在调用即视为已确认）。
 */
export function createVoice(form: CreateVoiceForm): Promise<CreateVoiceResult> {
  const body = new FormData()
  for (const [key, value] of Object.entries(form)) {
    if (value === undefined || value === null) continue
    body.append(key, value instanceof Blob ? value : String(value))
  }
  body.append('consent', 'biometric-ack')
  return api.post<CreateVoiceResult>('/voices', body)
}

/**
 * `PATCH /voices/{id}`：create 的子集（multipart）。`source` / `backend` /
 * `consent` 不可变，这里不发；`audio` 缺省时只更新元数据。返回详情行。
 */
export function updateVoice(id: string, form: UpdateVoiceForm): Promise<VoiceRow> {
  const body = new FormData()
  for (const [key, value] of Object.entries(form)) {
    if (value === undefined || value === null) continue
    body.append(key, value instanceof Blob ? value : String(value))
  }
  // Audio re-upload re-runs precompute inline (up to voice_precompute_timeout_s);
  // give this call a budget above that cap instead of the client default 30 s.
  return api.patch<VoiceRow>(`/voices/${id}`, body, { timeout: 320_000 })
}

/**
 * `POST /voices/{id}/bind`：把一个音色解析成草稿 patch 和/或会话参数
 * （spec §6.3/§6.4）。纯读、幂等；`target` 决定 `compatible` 的判定模式。
 */
export function bindVoice(
  id: string,
  payload: { backend: string; target?: BindTarget; cacheDir?: string }
): Promise<VoiceBindResult> {
  return api.post<VoiceBindResult>(`/voices/${id}/bind`, {
    backend: payload.backend,
    target: payload.target ?? 'draft',
    cacheDir: payload.cacheDir ?? '/app/data/voices'
  })
}

export function duplicateVoice(id: string, name?: string): Promise<{ id: string; name: string; status: string }> {
  return api.post<{ id: string; name: string; status: string }>(`/voices/${id}/duplicate`, { name: name ?? '' })
}

export function deleteVoice(id: string): Promise<{ deleted: boolean }> {
  return api.delete<{ deleted: boolean }>(`/voices/${id}`)
}

/** 对 failed 状态的音色重新执行预计算。 */
export function retryVoice(id: string): Promise<{ id: string; status: string; jobId: string }> {
  return api.post<{ id: string; status: string; jobId: string }>(`/voices/${id}/retry`)
}

export function voiceAudioUrl(id: string): string {
  return `/api/v1/voices/${id}/audio`
}

/** 统一试听地址：有参考音频回放它，内置音色由后端现场合成。 */
export function voicePreviewUrl(id: string): string {
  return `/api/v1/voices/${id}/preview`
}

export interface VoiceModelOption {
  modelId: string
  name: string
  backend: string
}

/** 可绑定到音色的语音模型（模型注册表 kind=tts）。 */
export async function listVoiceModels(): Promise<VoiceModelOption[]> {
  const data = await api.get<{ items: VoiceModelOption[] }>('/voices/models')
  return data.items ?? []
}

/**
 * `<audio src>` 带不上 `Authorization`，所以先 fetch 成 blob URL：既保住鉴权，
 * 也不新增契约。调用方负责 `URL.revokeObjectURL`。
 */
export async function fetchVoiceAudio(id: string): Promise<string> {
  const response = await client.get(voiceAudioUrl(id), { responseType: 'blob' })
  return URL.createObjectURL(response.data as Blob)
}

/**
 * 统一试听：有参考音频就回放它，没有（内置音色）由后端用固定示例文本现场合成。
 * 后端可能较慢（TTS 推理），给一个高于默认 30 s 的预算。
 */
export async function fetchVoicePreview(id: string): Promise<string> {
  const response = await client.get(voicePreviewUrl(id), {
    responseType: 'blob',
    timeout: 120_000
  })
  return URL.createObjectURL(response.data as Blob)
}
