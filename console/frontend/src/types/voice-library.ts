/**
 * A.18 的形状。列表与详情的差别只在详情多几个字段（`trimStartMs` / `refText` /
 * `precompute` …），所以列表类型把所有详情字段标成可选，详情类型再收窄。
 */
export type VoiceSource = 'builtin' | 'clone' | 'design'

/** 四态（§3.11）：只有 `ready` 能被参数页选中。 */
export type VoiceStatus = 'draft' | 'precomputing' | 'ready' | 'failed'

export type PrecomputeStage = 'queued' | 'loading' | 'spk' | 'rvq' | 'done'

/** `errorCode` 四选一（§3.11.2 步骤 5），原样展示，不解析 `message`。 */
export type PrecomputeError = 'model_not_found' | 'audio_too_short' | 'oom_cpu' | 'timeout'

export interface VoiceUsage {
  /** 草稿里出现的 profile 名。 */
  profiles: string[]
  /** 已发布版本里出现的次数（A.18 是计数，不是列表）。 */
  versions: number
}

export interface VoiceRow {
  id: string
  name: string
  source: VoiceSource
  backend: string
  language: string
  status: VoiceStatus
  /** 所属的语音模型（模型注册表 `mdl_card.model_id`，空串表示未绑定）。 */
  modelId?: string
  /** 后端直接返回的模型展示名（由 modelId 解析），列表「模型」列优先用它。 */
  model?: string
  audioSeconds: number
  /** 磁盘上是否真的有参考音频（内置音色为 false，试听走现场合成）。 */
  hasAudio?: boolean
  createdAt: string
  createdBy: string
  /** 被多少个 profile 的草稿引用（列表列「引用」用它）。 */
  refCount: number
  usedBy: VoiceUsage
  // 以下只在 `GET /voices/{id}` 出现；列表里缺省。
  trimStartMs?: number
  trimEndMs?: number | null
  refText?: string
  instruct?: string
  consentAckAt?: string | null
  retentionDays?: number
  precompute?: {
    stage: PrecomputeStage
    progress: number
    errorCode: PrecomputeError | string | null
  }
}

export interface VoiceBackend {
  backend: string
  stage: string
  /** 本机参数目录是否包含该后端（spec §6.2）：注册表已声明但本机未目录化时为 false。 */
  catalogued: boolean
  sources: VoiceSource[]
  /** 扁平 role→后端参数字段（历史兼容）；新代码请用 `bindings` 取按来源分组。 */
  fields: Record<string, string>
  /** 按来源分组的 role→后端参数字段（registry 派生，spec §6）。 */
  bindings?: Record<string, Record<string, string>>
  /** 切到 clone 时需清空的内置 speaker 字段（registry 派生）。 */
  clearSpeakerOnClone?: string | null
  notes: string
  /** Best-effort stable list of built-in voice names; empty = runtime-enumerated (checkpoint-dependent). */
  builtinVoices?: string[]
  builtinVoiceHint?: string
}

/** `POST /voices` 的表单。`consent` 由 api 层固定填 `biometric-ack`。 */
export interface CreateVoiceForm {
  name: string
  source: VoiceSource
  backend: string
  language?: string
  /** 绑定的语音模型（模型注册表 kind=tts），空串表示不绑定。 */
  modelId?: string
  refText?: string
  instruct?: string
  retentionDays?: number
  trimStartMs?: number
  trimEndMs?: number
  audio?: Blob | null
}

export interface CreateVoiceResult {
  id: string
  status: VoiceStatus
  jobId: string
}

/**
 * `PATCH /voices/{id}` 的表单：`createVoice` 的子集。`source` / `backend` /
 * `consent` 不可变，编辑时不出现；`audio` 留空表示只改元数据。
 */
export interface UpdateVoiceForm {
  name?: string
  refText?: string
  instruct?: string
  retentionDays?: number
  language?: string
  modelId?: string
  /** 显式解绑模型：空字符串经 multipart 会被后端视为“未提供”，需要这个标志。 */
  clearModel?: boolean
  trimStartMs?: number
  trimEndMs?: number | null
  audio?: Blob | null
}

/** `POST /voices/{id}/bind` 的 target：草稿绑定 vs 每会话绑定（spec §6.3/§6.4）。 */
export type BindTarget = 'draft' | 'session'

/**
 * `POST /voices/{id}/bind` 的返回。`configPatch` / `sessionParams` 始终给出；
 * `target` 只决定 `compatible` 按哪种模式判定。`compatible=false` 时 `reason`
 * 为 `unsupported_source` / `not_ready` / `no_session_voice` 之一。
 */
export interface VoiceBindResult {
  voiceId: string
  backend: string
  source: VoiceSource
  compatible: boolean
  configPatch: Record<string, unknown>
  sessionParams: Record<string, unknown>
  reason: string | null
}

export interface VoiceFilter {
  backend?: string
  source?: string
  status?: string
  q?: string
  page?: number
  pageSize?: number
}
