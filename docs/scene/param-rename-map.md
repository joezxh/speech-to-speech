# 参数名通用化权威映射表（param-rename-map）

> 状态：改造唯一真源。迁移脚本 `scripts/rename_params.py` 的 RENAME_MAP 与本表同步。
> 依据：2026-12-22 全仓盘点（backend_registry BackendSpec × arguments_classes dataclass × handler setup 签名 × 全部硬编码点）。
> 决策：Q1 共享参数统一 / Q2 硬切+迁移 / Q3 DB 自动迁移 / Q4 LLM 一并通用化。

## 1. 目标命名规范

- **引擎层键 = dataclass 字段名 = YAML settings 键 = CLI flag**：
  - STT 共享字段：`stt_model_name / stt_device / stt_language / stt_base_url / stt_api_key`
  - TTS 共享字段：`tts_model_name / tts_device / tts_language / tts_base_url / tts_api_key`
  - LLM 共享字段（裸名，不与其他 stage 冲突）：`api_key / base_url / stream / reasoning_effort / disable_thinking / request_timeout_s`
  - 必须带 stage 前缀的原因：HfArgumentParser 同时注册 stt/llm/tts 三个已选后端 dataclass（s2s_pipeline.py:304-309），STT/TTS 裸 `model_name` 会与 LLM 基类裸 `model_name` CLI 冲突；LLM 用裸名无冲突且避免误剥基类 `llm_current_date/llm_timezone`。
- **catalog 展示键 = 去 stage 前缀**：`stt.model_name` / `tts.model_name` / `llm.api_key` / `llm.base_url`（yaml_path 仍为 `blocks.stt.settings.stt_model_name` 等）。
- **handler kwargs 不变**（裸名 model_name/device/language/base_url/api_key…），由 normalize 层显式 stage 字段映射保证。

## 2. STT 改名表（stage 前缀 `stt_`）

| 后端 | 旧字段 → 新字段 | 特有保留（不动） |
|---|---|---|
| whisper | 已是规范锚点（`stt_model_name`/`stt_device`/`stt_torch_dtype`/`stt_compile_mode`/`stt_gen_*`）；裸 `language` 保留 | — |
| sense-voice | `sense_voice_stt_model_name`→`stt_model_name`；`sense_voice_stt_device`→`stt_device`；`sense_voice_stt_language`→`stt_language` | — |
| qwen3-asr | `qwen3_asr_model_name`→`stt_model_name`；`qwen3_asr_device`→`stt_device`；`qwen3_asr_language`→`stt_language` | `qwen3_asr_revision/torch_dtype/prompt/gen_max_new_tokens/gen_num_beams` |
| parakeet-tdt | `parakeet_tdt_model_name/device/language` → `stt_model_name/device/language` | — |
| parakeet-unified | `parakeet_unified_model_name/device/language` → 同上 | — |
| nemotron-streaming | `nemotron_streaming_model_name/device/language` → 同上 | — |
| orukeet | `orukeet_model_name/device/language` → 同上 | `orukeet_checkpoint_filename/checkpoint_revision` |
| paraformer | `paraformer_stt_model_name/device` → `stt_model_name/device` | — |
| firered-asr2-aed | `firered_asr2_aed_model_name/device/language` → 同上 | `firered_asr2_aed_use_half/max_utterance_s` |
| faster-whisper | `faster_whisper_stt_model_name/device` → `stt_model_name/device` | `faster_whisper_stt_compute_type/gen_*`（gen_language 走 gen_kwargs 通道） |
| mlx-audio-whisper | `mlx_audio_whisper_model_name`→`stt_model_name` | 裸 `language` 已通用；`mlx_audio_whisper_gen_kwargs` 保留 |
| openai | `openai_stt_base_url`→`stt_base_url`；`openai_stt_api_key`→`stt_api_key`；`openai_stt_model`→`stt_model_name`；`openai_stt_language`→`stt_language` | `openai_stt_response_format/timeout/max_window_s/profile/instruction/recognition_context/context_terms/drop_filler_only/max_output_tokens` |
| openai-realtime | `openai_realtime_stt_base_url/api_key/model/language` → `stt_base_url/stt_api_key/stt_model_name/stt_language` | `openai_realtime_stt_audio_sample_rate/connect_timeout/final_timeout` |
| vllm-realtime | `vllm_realtime_stt_base_url/api_key/model` → `stt_base_url/stt_api_key/stt_model_name` | `vllm_realtime_stt_audio_sample_rate/connect_timeout/final_timeout` |
| dashscope (STT) | `dashscope_stt_model_name/language/api_key/base_url` → `stt_model_name/stt_language/stt_api_key/stt_base_url` | `dashscope_stt_enable_itn/stream/request_timeout_s/sample_rate` |
| zerogpu (STT) | `zerogpu_stt_model_name`→`stt_model_name` | — |
| 全部 mixin | `hotwords`/`instruction` 裸名保留 | — |

清理：删除未引用遗留文件 `arguments_classes/sensevoice_stt_arguments.py`。

## 3. TTS 改名表（stage 前缀 `tts_`）

| 后端 | 旧字段 → 新字段 | 特有保留（不动） |
|---|---|---|
| qwen3 | `qwen3_tts_model_name`→`tts_model_name`；`qwen3_tts_device`→`tts_device`；`qwen3_tts_language`→`tts_language` | `qwen3_tts_backend`（ggml/torch 引擎实现，≠ blocks.tts.backend）/`non_streaming_mode`/`streaming_chunk_size`/`dtype`/`attn_implementation`/`ggml_quantization`/`gguf_talker_path`/`gguf_codec_path`/`ref_cache_dir`/`ref_audio`/`ref_spk`/`ref_rvq`/`ref_text`/`speaker`/`instruct`/`xvec_only`/`parity_mode`/`mlx_quantization`/`max_new_tokens`/`blocksize` |
| firered-tts3 | `firered_tts3_model_name/device/language` → `tts_model_name/device/language` | `firered_tts3_use_half/ref_audio/ref_text/language_detect/text_normalize/n_timesteps/inference_cfg/seed` |
| kokoro | `kokoro_model_name/device` → `tts_model_name/device` | `kokoro_lang_code`（voice 绑定语义）/`kokoro_voice/speed/blocksize` |
| kitten | `kitten_model_name/device` → `tts_model_name/device` | `kitten_voice` |
| cosyvoice2 | `cosyvoice_tts_model_name/device` → 同上 | `cosyvoice_tts_speaker/instruct/stream/load_jit/load_trt/fp16/chunk_size` |
| facebookMMS | `facebook_mms_model_name`→`tts_model_name`；`facebook_mms_device`→`tts_device` | 裸 `tts_language`（normalize stage 映射 tts_language→language）/`facebook_mms_torch_dtype` |
| omnivoice | `omnivoice_model_name/device/language` → `tts_model_name/device/language` | `omnivoice_dtype/ref_audio/ref_text/voice_clone_prompt/ref_voices_dir/instruct/num_steps/speed/blocksize` |
| phonon | `phonon_tts_model_name`→`tts_model_name` | `phonon_tts_language`（文本规范化语种，特异）/`revision/voice/quant/blocksize/num_threads/max_trailing_silence_ms` |
| pocket | `pocket_tts_model_name`→`tts_model_name`；`pocket_tts_device`→`tts_device` | `pocket_tts_language`（加载哪种语言模型，特异）/`voice/sample_rate/blocksize/max_tokens/temperature/eos_threshold` |
| openai (TTS) | `openai_tts_base_url`→`tts_base_url`；`openai_tts_api_key`→`tts_api_key`；`openai_tts_model`→`tts_model_name`；`openai_tts_language`→`tts_language` | `openai_tts_voice/voice_override/task_type/instructions/response_format/sample_rate/speed/stream/timeout/blocksize` |
| dashscope (TTS) | `dashscope_tts_model`→`tts_model_name`；`dashscope_tts_api_key`→`tts_api_key`；`dashscope_tts_base_url`→`tts_base_url` | `dashscope_tts_voice/speed/stream` |
| minimax | `minimax_tts_model`→`tts_model_name`；`minimax_tts_api_key`→`tts_api_key`；`minimax_tts_base_url`→`tts_base_url` | `minimax_tts_voice/speed/vol/pitch/blocksize/timeout` |
| drama3 | `drama3_model`→`tts_model_name`；`drama3_base_url`→`tts_base_url` | `drama3_api_key`（⚠️ 与 integrations.providers.drama3_api_key 键名歧义，保留原前缀）/`ref_audio/ref_text/timeout/blocksize/gen_*` |
| irodori | `irodori_model_name/device` → `tts_model_name/device` | `irodori_caption/ref_audio/num_steps/blocksize` |
| voxcpm | `voxcpm_tts_model_name/device` → `tts_model_name/device` | `voxcpm_tts_denoise/cfg_value/inference_timesteps/start_silence_s/prompt_text` |
| zerogpu (TTS) | `zerogpu_tts_model_name/language` → `tts_model_name/language` | `zerogpu_tts_backend/voice` |
| chatTTS | `chat_tts_device`→`tts_device` | `chat_tts_stream/chunk_size`；无 model_name 字段 |
| supertonic | 无共享字段 | 全部保留（`supertonic_tts_lang` 特异枚举） |
| mixin | `pronunciation_dict`/`tts_instruction` 裸名保留 | — |

## 4. LLM 改名表（共享字段用裸名）

| 后端 | 旧字段 → 新字段 | 特有保留（不动） |
|---|---|---|
| 基类（全部继承） | `model_name` 已是通用裸名（目标态） | `user_role/init_chat_role/init_chat_prompt/chat_size/stream_batch_sentences/enable_lang_prompt/compact_history/llm_current_date/llm_timezone/persona_*/default_tools/tool_auto_detect/max_tool_rounds` |
| transformers/mlx-lm | `llm_device`/`llm_torch_dtype` 等已通用（prefix=llm 剥后为 device 等） | — |
| responses-api | `responses_api_api_key`→`api_key`；`responses_api_base_url`→`base_url`；`responses_api_stream`→`stream`；`responses_api_reasoning_effort`→`reasoning_effort`；`responses_api_disable_thinking`→`disable_thinking`；`responses_api_request_timeout_s`→`request_timeout_s` | `responses_api_audio_max_tokens/audio_temperature/audio_content_type/audio_history_turns/provider_unavailable_message`（config_prefix=responses_api 不变） |
| chat-completions | 无自有字段（继承随父类改名）；config_prefix 复用 responses_api 不变 | — |
| dashscope (LLM) | `dashscope_llm_model_name`→重声明 `model_name`；`dashscope_llm_api_key/base_url/stream`→重声明 `api_key/base_url/stream`；`dashscope_llm_request_timeout_s`→重声明 `request_timeout_s` | — |
| anthropic | `anthropic_llm_model_name`→重声明 `model_name`；`anthropic_llm_api_key/stream`→重声明 `api_key/stream`；`anthropic_llm_request_timeout_s`→重声明 `request_timeout_s`；继承的裸 `base_url` anthropic 不消费 → normalize drop `base_url` | — |
| audio-llm | `audio_llm_model_name`→重声明 `model_name`；`audio_llm_base_url/stream`→重声明 `base_url/stream` | `audio_llm_api_key`（⚠️ 与 integrations.providers.audio_llm_api_key 键名歧义，保留原前缀）/`protocol/sample_rate/audio_in/audio_out` |
| moshi | `moshi_llm_model_name`→重声明 `model_name`；`moshi_llm_device`→重声明 `llm_device`（normalize renames llm_device→device） | `moshi_llm_torch_dtype/backend/max_audio_length/sample_rate/enable_thinking/compile_mode` |
| duplex-kv / gemma4-mmproj | 字段全裸名、prefix=None | 全部保留 |
| zerogpu (LLM) | 继承基类 | `zerogpu_llm_gen_*` |

## 5. normalize 层设计（handler kwargs 零变更的保障）

新增通用构造器（backend_registry.py），替换各 BackendSpec 的 normalize_config：

```python
STT_STAGE_FIELDS = {"stt_model_name": "model_name", "stt_device": "device", "stt_language": "language",
                    "stt_base_url": "base_url", "stt_api_key": "api_key"}
TTS_STAGE_FIELDS = {"tts_model_name": "model_name", "tts_device": "device", "tts_language": "language",
                    "tts_base_url": "base_url", "tts_api_key": "api_key"}

def make_stage_normalizer(prefix, stage_fields, *, drop=(), renames=None):
    # 每字段：stage_fields 显式映射优先 → 否则剥 {prefix}_ → renames → gen_ 归集 → drop
```

- STT 各后端：`make_stage_normalizer("<原config_prefix>", STT_STAGE_FIELDS)`
- TTS 各后端：`make_stage_normalizer("<原config_prefix>", TTS_STAGE_FIELDS)`；fbMMS 的裸 `tts_language` 由 TTS_STAGE_FIELDS 命中（替换旧 `_normalize_facebook_mms_config`）
- LLM：responses-api/chat-completions 保持 `config_prefix="responses_api"` 默认 normalize（共享字段裸名透传）；anthropic 加 `drop={"base_url"}`；moshi 加 `renames={"llm_device": "device"}`
- `gen_*` 归集 gen_kwargs 逻辑保留；config_prefix 字段保留原值（catalog/展示仍可用）
- 注意顺序：stage 映射优先于 backend 前缀剥离（特有字段如 `pocket_tts_language` 不在 stage_fields，走前缀剥离，与现状一致）

## 6. handler setup() 需同步改形参的点（形参 `model` → `model_name`）

共享字段统一后剥前缀 kwarg=`model_name`，以下 handler 形参叫 `model`，必须改形参+内部引用：
1. `STT/openai_compatible_handler.py:277-295`（openai STT；dashscope STT 经继承+映射）
2. `STT/streaming_handler.py:936-948`（openai-realtime / vllm-realtime 共用）
3. `TTS/openai_compatible_handler.py:367-390`（openai TTS；dashscope TTS 经继承）
4. `TTS/minimax_tts_handler.py:46-63`
5. `TTS/drama3_handler.py:23-38`
同时核对 `STT/dashscope_compatible_handler.py:21-32`、`TTS/dashscope_compatible_tts_handler.py` 的继承映射。

## 7. 全部硬编码适配点

### src/
- `LLM/base_openai_compatible_language_model.py:1733` `client_keys` → `{"api_key", "base_url"}`（旧 responses_api_* 两键移除）；`:1751-1752` patch.get 同步
- `config.py:80-97` `_PATH_FIELDS`：`firered_asr2_aed_model_name`→`stt_model_name`、`firered_tts3_model_name`→`tts_model_name`
- `s2s_pipeline.py:121-128` Mac 默认：删 `paraformer_stt_device`（并入已有 `stt_device`）；`facebook_mms_device`→`tts_device`；`qwen3_tts_device`→`tts_device`
- `voice_precompute.py:123` `blocks.tts.settings.qwen3_tts_model_name` → `blocks.tts.settings.tts_model_name`
- `models/builtin.py:81,313` defaultLoadParams/文案键名
- 报错文案：`STT/nemo_asr_handler.py:77`（parakeet_unified_language→stt_language）、`TTS/firered_tts_handler.py:5,78,84`、`STT/firered_asr2_handler.py:76`（批量替换已覆盖）
- evals：`evals/tool_conversations/__main__.py`、`evals/big_bench_audio/job.py`（--responses_api_base_url→--api_base_url? 否：LLM 裸名 → `--base_url`；qwen3_tts_backend 特有保留）
- src 内 README（STT/TTS/LLM/api/openai_realtime）：批量替换已覆盖

### 配置/工件
- `config/local/prod.yaml`、`prod.env`、`prod.duplex-kv.yaml`、`config/duplex-kv/prod.yaml`、`config/gemma4-mmproj/prod.yaml`：批量替换已覆盖；⚠️ `integrations.providers` 段的 `drama3_api_key`/`audio_llm_api_key` 不属参数改名（provider 密钥键，误替换已回滚）
- 根目录 `param_schema.json`：由 `scripts/export_param_schema.py` 重新生成
- `.run/backup-*` 历史备份不动

### console/
- seed：`app/seed_data/parameter_catalog.json`/`parameter-catalog.yaml`/`param_schemas.json`/`model_cards.json` → 重新生成或脚本改写
- alembic：新增数据迁移改写 DB 旧键；`0053_sync_parameter_catalog.py` 播种随新 seed 生效
- `tests/fixtures/parameter-catalog.min.yaml` 同步

### console 前端
- `deploy.viewmodel.ts`：`modelConfigPatchFor`/`providerConfigPatchFor` 无键硬编码、自动跟随 catalog；`isStageModelConfigKey`(:550-561) 旧兼容键 `llm.BASE_URL`/`llm.API_KEY`(:556) 清理；vitest 同步

### docs
批量替换已覆盖 36 个文档；`docs/scene/parameter-catalog.{yaml,md,seed.sql}` 需按新名+新展示键规则复核；本文件（param-rename-map.md）与迁移脚本已豁免批量替换。

### tests（根目录 tests/）
`test_backend_registry.py`、`test_config.py`、`test_cli_defaults.py`、`test_agent_collection.py`、`test_spec_document.py`、`test_qwen3_asr_transcription_events.py`、`tests/evals/*`、`tests/openai_realtime/test_llm_proxy.py`、`tests/install_smoke.py`（批量替换已覆盖，跑 pytest 验证）

## 8. 已定夺的边界决策

1. openai-realtime / vllm-realtime STT：与 openai STT 同构 → 共享改名
2. `request_timeout_s`：responses-api/dashscope/anthropic 同语义 → 裸名 `request_timeout_s`
3. chatTTS `chat_tts_device`→`tts_device`；moshi `moshi_llm_device`→重声明 `llm_device`
4. anthropic 继承裸 `base_url` 不消费 → normalize `drop={"base_url"}`，行为与现状一致
5. phonon/pocket 的 language、kokoro_lang_code、supertonic_tts_lang：语义特异，保留原前缀
6. **歧义键保留原名**：`drama3_api_key`、`audio_llm_api_key`（与 integrations.providers.* 密钥键同名，避免跨命名空间混淆）
7. 范围外不动：vad 段全部（含 `vad_firered_model_dir`）、runtime/integrations/pipelines/deployment/evals 段配置键、livekit_worker.*、SESSION_HOT_FIELDS 会话字段、环境变量名（S2S_SENSEVOICE_MODEL_DIR 等）
