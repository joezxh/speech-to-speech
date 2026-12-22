/**
 * 控制台参数目录 —— 枚举值含义字典
 *
 * 数据来源：参数目录数据集（console 库 mdl_parameter_catalog 与 docs/scene 下参数文档）
 * 各枚举含义表。
 * 每个枚举值 → 一个中文含义短语，直接用作 LabelledSelect 的 option label 后缀：
 *   <option> qwen3（通义千问 3 系列 TTS 模型） </option>
 *
 * 重要：这些含义不是随意写的，是从参数目录条目的描述 / 注释 /
 * 典型样例归纳得出的"一句话说明书"，让运营人员在下拉框里就能看懂每个选项。
 *
 * 维护约定：
 * - 新增枚举值 → 同时更新本文件 + docs/scene 下 parameter-catalog 文档对应章节含义表
 * - 含义短语控制在 25 字以内，避免在原生 <select> 里超出可见宽度
 * - 含义里不要出现 Markdown 语法（不会渲染）
 */

export const STAGE_MEANINGS: Record<string, string> = {
  client: '桌面/浏览器客户端配置（API Key、麦克风、本地缓存）',
  deploy: '部署/运维参数（镜像、端口、日志级别、节点注册）',
  env: '进程级环境变量兜底（DB/YAML 未配置时回退）',
  llm: '大语言模型层（多实现并存：OpenAI / HuggingFace）',
  runtime: 'Python 运行时本身（事件环、日志、指标上报）',
  server: 'WebSocket / LiveKit 服务端参数（host / port）',
  stt: '语音识别引擎（多实现并存：FireRed / OpenAI / NVIDIA）',
  tts: '文本转语音引擎（多实现并存：VCPM v2 / 通义千问 / FireRed）',
  vad: '语音活动检测（仅 FireRed 一个实现，无切换）',
}

export const BACKEND_MEANINGS: Record<string, string> = {
  // vad（1 个）
  firered: 'FireRed 自研 VAD（语音活动检测）',
  // llm（3 个）
  'chat-completions': 'OpenAI Chat Completions 协议',
  'responses-api': 'OpenAI Responses API 协议（2025 新）',
  transformers: 'HuggingFace Transformers 本地推理',
  // stt（4 个）
  'firered-asr2-aed': 'FireRed ASR v2，内置 AED（声学端点检测）',
  openai_compatible: 'OpenAI /v1 协议兼容层（任何厂商）',
  'parakeet-tdt': 'NVIDIA Parakeet 轻量 ASR 框架',
  'qwen3-asr': '通义千问 3 ASR 模型',
  // tts（5 个）
  'firered-tts3': 'FireRed 自研 TTS v3',
  kokoro: 'Kokoro 轻量 TTS（本地/边缘部署）',
  qwen3: '通义千问 3 系列 TTS 模型',
  voxcpm2: 'VCPM v2 声码器（流式、高质量）',
}

export const SCOPE_MEANINGS: Record<string, string> = {
  // 与 stage 同名（9 个）
  client: '客户端侧专属参数',
  deploy: '部署/容器参数',
  env: '环境变量兜底层',
  llm: 'LLM 层专属参数',
  runtime: '运行时专属参数',
  server: '服务端专属参数',
  stt: 'STT 专属参数',
  tts: 'TTS 专属参数',
  vad: 'VAD 专属参数',
  // 额外（2 个）
  global: '跨 backend 通用，切换后端不改变语义',
  model: 'TTS 模型实例级（同一 backend 多模型配置不同）',
}

export const EXPOSURE_MEANINGS: Record<string, string> = {
  basic: '基础 — 控制台默认展示，运营可直接改',
  advanced: '进阶 — 折叠在高级设置区，需展开/切换专家模式',
  expert: '专家 — 控制台不暴露，只能通过 API 或环境变量修改',
  ops: '运维 — 启动级配置，改了要重启进程或重建容器',
}

export const EFFECT_MEANINGS: Record<string, string> = {
  startup: '启动级 — 进程/pipeline 初始化时读取，改了要重启',
  hot: '热更新 — pipeline 运行中可动态替换，无需重启',
  both: '双模式 — 首次启动用 startup，运行中 hot 会覆盖',
}

export const PARAM_TYPES: Record<string, string> = {
  string: '字符串',
  integer: '整数',
  float: '浮点数',
  boolean: '布尔值（true/false）',
  array: '数组（JSON 列表）',
  object: '对象（JSON 字典）',
  fixed: '固定值（不可编辑）',
  list: '列表（有 choices 约束）',
}

// —— 联动逻辑常量（stage → backend / scope）———————————————

// 需要 backend 的引擎层 stage
export const ENGINE_STAGES: ReadonlyArray<string> = ['vad', 'stt', 'llm', 'tts']

// backend 在同一 stage 下的唯一候选集（从 parameter-catalog.yaml 228 条 parameters 段统计）
export const BACKENDS_BY_STAGE: Readonly<Record<string, ReadonlyArray<string>>> = {
  vad: ['firered'],
  llm: ['chat-completions', 'responses-api', 'transformers'],
  stt: ['firered-asr2-aed', 'openai_compatible', 'parakeet-tdt', 'qwen3-asr'],
  tts: ['voxcpm2', 'openai_compatible', 'qwen3', 'firered-tts3', 'kokoro'],
}

// scope 默认 = stage；部分 stage 额外提供 global / model
export const SCOPE_EXTRAS: Readonly<Record<string, ReadonlyArray<string>>> = {
  llm: ['global'],
  stt: ['global'],
  tts: ['global', 'model'],
  vad: ['global'],
}
