export default {
  title: '统一参数模板',
  desc: '前台设置与运维部署共用同一份目录驱动模板。热更项即时作用于当前 runtime，其余需发布并重启。',
  source: '来源：参数目录',
  sourceFront: '前台热更设置',
  effectRuntime: '对话态热更',
  hot: '热更',
  restart: '需重启',
  plat: { gpu: 'GPU', npu: 'NPU', amd: 'AMD', cpu: 'CPU' },
  col: { field: '字段', actual: '实际值', effect: '生效方式' },
  live: {
    title: '对话态热更参数',
    hint: '{n} 项可动态更新参数',
    note: '这些值只作用于当前会话（热更白名单）；发布前新连接仍读 YAML 默认值。',
    edit: { label: '编辑对话态热更参数', hint: '修改即时作用于当前 runtime' },
    col: {
      field: '参数',
      value: '当前值',
      patch: 'session.update 路径',
      src: '目录溯源'
    }
  },
  field: {
    thresh: {
      label: 'VAD 语音判定阈值',
      hint: '§7.5 热更：turn_detection.threshold；0–1，默认 0.6。'
    },
    min_silence_ms: {
      label: '句末静音时长（ms）',
      hint: '§7.5 热更：turn_detection.silence_duration_ms；生产 450 ms。'
    },
    qwen3_asr_language: {
      label: '转写语言',
      hint: '§7.5 热更：transcription.language；需通过后端语言能力校验。'
    },
    init_chat_prompt: { label: '系统人设提示词' },
    instructions: { label: '指令（客户端首帧）' },
    qwen3_tts_speaker: {
      label: 'TTS 音色',
      hint: '§7.5 热更：audio.output.voice；仅 qwen3 支持列表内音色生效。'
    },
    voice: { label: '音色（客户端首帧）' }
  },
  save: { label: '应用热更', hint: '仅热更字段推送到活跃会话（热更白名单），其余留在运维侧。' },
  saveAs: {
    label: '保存为模板',
    hint: '用当前参数创建可复用模板',
    desc: '来自 {source} 的快照 —— 将采集 {n} 个参数。'
  },
  group: { hint: '{hot} 项热更 · {cold} 项需重启' },
  cold: { note: '当前 runtime 不支持修改 ——', link: '到运维台配置' },
  toast: { hot: '已向当前 runtime 下发 {n} 项热更参数' }
}