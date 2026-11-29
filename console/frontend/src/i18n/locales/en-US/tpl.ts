export default {
  title: 'Unified parameter template',
  desc: 'Front-office settings and ops deployment share one catalog-driven template. Hot fields apply to the live runtime; the rest require publish + restart.',
  source: 'source: parameter catalog',
  sourceFront: 'front-office hot settings',
  effectRuntime: 'Conversation hot',
  hot: 'hot',
  restart: 'restart required',
  plat: { gpu: 'GPU', npu: 'NPU', amd: 'AMD', cpu: 'CPU' },
  col: { field: 'Field', actual: 'Actual value', effect: 'Effect' },
  live: {
    title: 'Conversation hot settings',
    hint: '{n} live-updatable parameters',
    note: 'These values apply to the active session only (session.update whitelist). New connections read YAML defaults until published.',
    edit: {
      label: 'Edit conversation hot settings',
      hint: 'changes apply to the live runtime'
    },
    col: {
      field: 'Parameter',
      value: 'Current value',
      patch: 'session.update path',
      src: 'Catalog ref'
    }
  },
  field: {
    thresh: {
      label: 'VAD speech threshold',
      hint: '§7.5 hot via turn_detection.threshold; 0–1, default 0.6.'
    },
    min_silence_ms: {
      label: 'Trailing silence (ms)',
      hint: '§7.5 hot via turn_detection.silence_duration_ms; production 450 ms.'
    },
    qwen3_asr_language: {
      label: 'Transcription language',
      hint: '§7.5 hot via transcription.language; backend capability check applies.'
    },
    init_chat_prompt: { label: 'System persona prompt' },
    instructions: { label: 'Instructions (client first frame)' },
    qwen3_tts_speaker: {
      label: 'TTS speaker',
      hint: '§7.5 hot via audio.output.voice; only qwen3 supported speakers take effect.'
    },
    voice: { label: 'Voice (client first frame)' }
  },
  save: {
    label: 'Apply hot settings to runtime',
    hint: 'Only hot fields are pushed to live sessions (hot_update whitelist). Others stay on the ops side.'
  },
  saveAs: {
    label: 'Save as template',
    hint: 'Create a reusable template from current parameters',
    desc: 'Snapshot from {source} — {n} parameters will be captured.'
  },
  group: { hint: '{hot} hot · {cold} restart-required' },
  cold: { note: 'Runtime change not supported —', link: 'open in ops console' },
  toast: { hot: 'Applied {n} hot fields to the current runtime' }
}