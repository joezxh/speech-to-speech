"""catalog hot 参数键清单（自动生成，勿手改）。

由 scripts/gen_param_effects.py 从 parameter-catalog.yaml (v3) 生成，与
engine 侧 src/speech_to_speech/agent/param_effects.py 同源。仅 hot 类键——
console 参数级热更白名单（hot_update_service.params 通道）。
"""


HOT_PARAM_KEYS = frozenset({
    'blocks.llm.settings.api_key',
    'blocks.llm.settings.base_url',
    'blocks.llm.settings.enable_lang_prompt',
    'blocks.llm.settings.init_chat_prompt',
    'blocks.llm.settings.init_chat_role',
    'blocks.llm.settings.model_name',
    'blocks.llm.settings.reasoning_effort',
    'blocks.llm.settings.stream',
    'blocks.llm.settings.stream_batch_sentences',
    'blocks.stt.settings.stt_language',
    'blocks.stt.settings.stt_model_name',
    'blocks.tts.settings.qwen3_tts_non_streaming_mode',
    'blocks.tts.settings.qwen3_tts_streaming_chunk_size',
    'blocks.tts.settings.tts_language',
    'blocks.vad.settings.min_silence_ms',
    'blocks.vad.settings.min_speech_ms',
    'blocks.vad.settings.short_segment_merge_ms',
    'blocks.vad.settings.speculative_reopen_ms',
    'blocks.vad.settings.thresh',
    'blocks.vad.settings.unanswered_reopen_ms',
})
