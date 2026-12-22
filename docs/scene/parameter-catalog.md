# 参数目录结构化清单

> 来源: `parameter-catalog.yaml`（由 `src/speech_to_speech` 代码扫描生成）
> 提取字段: `stage` 阶段 / `backend` 后端实现 / `scope` 影响范围 / `含义` / `代码引用`

> **2026-12-22 重生成。** 仅保留 `src/speech_to_speech` 代码实际消费的参数。
> **合计 149 条有效参数。**

---

## 一、总览

| Section | 参数数 | 含义 |
|---------|--------|------|
| **blocks** | 35 | 引擎层（llm/stt/tts/vad）后端切换与模型参数 |
| **runtime** | 48 | Python 运行时（agent / livekit_worker / server / process_env / instance） |
| **integrations** | 39 | 外部服务集成（callback / 鉴权 / 观测 / 声纹 / SER / 备选供应商密钥） |
| **pipelines** | 12 | 管线配置（生产管线 stages / 选项 / 实例数） |
| **deployment** | 4 | 部署运维（外部 console 接入 / 负载均衡） |
| **evals** | 11 | 离线评测 big_bench_audio |
| **合计** | **149** | |

---

## 二、Stage 枚举（6 个顶层分类）

| Stage | 条目数 | Backend | Scope | 含义 |
|-------|--------|---------|-------|------|
| **blocks** | 35 | ✅ 按子段划分（llm/stt/tts/vad） | `model` | 引擎层多实现切换 |
| **runtime** | 48 | ❌ null | `pipeline` / `service` / `process` | 运行时本身配置 |
| **integrations** | 39 | ❌ null | `service` | 外部服务集成 |
| **pipelines** | 12 | ❌ null | `pipeline` | 管线生产配置 |
| **deployment** | 4 | ❌ null | `global` | 部署/运维 |
| **evals** | 11 | ❌ null | `global` | 离线评测作业 |

---

## 三、Backend（blocks 段专属，4 个引擎后端）

| Backend | 参数数 | 含义 |
|---------|--------|------|
| **llm** | 11 | 大语言模型层（含 responses_api / chat-completions） |
| **stt** | 5 | 语音识别（sense_voice / firered-asr2-aed / parakeet / openai_compatible） |
| **tts** | 8 | 文本转语音（qwen3-tts / openai_compatible / firered-tts3 / kokoro / voxcpm） |
| **vad** | 11 | 语音活动检测（firered / silero / smart_turn） |

---

## 四、Scope 枚举（5 类）

| Scope | 条目数 | 含义 |
|-------|--------|------|
| `model` | 35 | 模型/后端实例级（blocks 段全部） |
| `pipeline` | 29 | 运行期管线级（runtime.agent / runtime.instance / pipelines 全部） |
| `service` | 64 | 服务进程级（runtime.server / runtime.livekit_worker / integrations 全部） |
| `process` | 6 | 进程级（runtime.process_env 全部：HF/torch 环境变量投影） |
| `global` | 15 | 跨层通用（deployment / evals 全部） |

---

## 五、参数明细（按 stage 分组）

### blocks（35 条）

| yaml_path | backend | 含义 | 代码引用 |
|-----------|---------|------|---------|
| blocks.llm.backend | llm | 后端实现选择 | config.py:pipeline 文档解析 |
| blocks.llm.kind | llm | 引擎类型标识 | config.py:pipeline 文档解析 |
| blocks.llm.settings.enable_lang_prompt | llm | 语言提示开关 | config.py:pipeline 文档解析 |
| blocks.llm.settings.init_chat_prompt | llm | 初始聊天提示词 | config.py:pipeline 文档解析 |
| blocks.llm.settings.init_chat_role | llm | 初始聊天角色 | config.py:pipeline 文档解析 |
| blocks.llm.settings.model_name | llm | 模型名称 | config.py:pipeline 文档解析 |
| blocks.llm.settings.responses_api_api_key | llm | Responses API 密钥 | config.py:pipeline 文档解析 |
| blocks.llm.settings.responses_api_base_url | llm | Responses API 地址 | config.py:pipeline 文档解析 |
| blocks.llm.settings.responses_api_reasoning_effort | llm | 推理力度 | config.py:pipeline 文档解析 |
| blocks.llm.settings.responses_api_stream | llm | 流式输出开关 | config.py:pipeline 文档解析 |
| blocks.llm.settings.stream_batch_sentences | llm | 流式批处理句子数 | config.py:pipeline 文档解析 |
| blocks.stt.backend | stt | 后端实现选择 | config.py:pipeline 文档解析 |
| blocks.stt.kind | stt | 引擎类型标识 | config.py:pipeline 文档解析 |
| blocks.stt.settings.sense_voice_stt_device | stt | SenseVoice STT 设备 | config.py:pipeline 文档解析 |
| blocks.stt.settings.sense_voice_stt_language | stt | SenseVoice STT 语言 | config.py:pipeline 文档解析 |
| blocks.stt.settings.sense_voice_stt_model_name | stt | SenseVoice STT 模型名 | config.py:pipeline 文档解析 |
| blocks.tts.backend | tts | 后端实现选择 | config.py:pipeline 文档解析 |
| blocks.tts.kind | tts | 引擎类型标识 | config.py:pipeline 文档解析 |
| blocks.tts.settings.qwen3_tts_backend | tts | Qwen3 TTS 后端 | config.py:pipeline 文档解析 |
| blocks.tts.settings.qwen3_tts_device | tts | Qwen3 TTS 设备 | config.py:pipeline 文档解析 |
| blocks.tts.settings.qwen3_tts_language | tts | Qwen3 TTS 语言 | config.py:pipeline 文档解析 |
| blocks.tts.settings.qwen3_tts_model_name | tts | Qwen3 TTS 模型名 | voice_precompute.py:123 |
| blocks.tts.settings.qwen3_tts_non_streaming_mode | tts | Qwen3 TTS 非流式模式 | config.py:pipeline 文档解析 |
| blocks.tts.settings.qwen3_tts_streaming_chunk_size | tts | Qwen3 TTS 流式块大小 | config.py:pipeline 文档解析 |
| blocks.vad.backend | vad | 后端实现选择 | config.py:pipeline 文档解析 |
| blocks.vad.kind | vad | 引擎类型标识 | config.py:pipeline 文档解析 |
| blocks.vad.settings.min_silence_ms | vad | 最小静音毫秒 | config.py:pipeline 文档解析 |
| blocks.vad.settings.min_speech_ms | vad | 最小语音毫秒 | config.py:pipeline 文档解析 |
| blocks.vad.settings.short_segment_merge_ms | vad | 短段合并毫秒 | config.py:pipeline 文档解析 |
| blocks.vad.settings.smart_turn | vad | 智能打断开关 | config.py:pipeline 文档解析 |
| blocks.vad.settings.smart_turn_model_path | vad | 智能打断模型路径 | config.py:pipeline 文档解析 |
| blocks.vad.settings.speculative_reopen_ms | vad | 推测重开毫秒 | config.py:pipeline 文档解析 |
| blocks.vad.settings.thresh | vad | VAD 阈值 | config.py:pipeline 文档解析 |
| blocks.vad.settings.unanswered_reopen_ms | vad | 未应答重开毫秒 | config.py:pipeline 文档解析 |
| blocks.vad.settings.vad_firered_model_dir | vad | FireRed VAD 模型目录 | config.py:pipeline 文档解析 |

### runtime（48 条）

| yaml_path | scope | 含义 | 代码引用 |
|-----------|-------|------|---------|
| runtime.agent.console_url | pipeline | 控制台接入地址 | agent/settings.py:50 |
| runtime.agent.declaration_file | pipeline | 声明文件路径 | agent/settings.py:62 |
| runtime.agent.deployment_manifest | pipeline | 部署清单路径 | agent/settings.py:67 |
| runtime.agent.enabled | pipeline | 功能开关 | agent_integration.py:58 |
| runtime.agent.heartbeat_s | pipeline | 心跳间隔秒 | agent/settings.py:54 |
| runtime.agent.log_max_lines | pipeline | 日志最大行数 | — |
| runtime.agent.machine_id | pipeline | 机器标识 | agent/settings.py:53 |
| runtime.agent.pipeline_host | pipeline | 管线主机地址 | agent/config_sync.py:186 |
| runtime.agent.pipeline_log | pipeline | 管线日志路径 | agent/settings.py:55 |
| runtime.agent.pipeline_port | pipeline | 管线端口 | agent/config_sync.py:187 |
| runtime.agent.register_code | pipeline | 注册码 | agent/settings.py:51 |
| runtime.agent.supervisor_program | pipeline | 监督程序路径 | agent/pipeline_inspect.py:117 |
| runtime.agent.supervisor_socket | pipeline | 监督套接字路径 | agent/pipeline_inspect.py:116 |
| runtime.agent.target_env | pipeline | 目标环境 | agent/settings.py:46 |
| runtime.agent.target_yaml | pipeline | 目标配置文件 | agent/settings.py:45 |
| runtime.agent.token_file | pipeline | 令牌文件路径 | agent/settings.py:52 |
| runtime.instance.id | pipeline | 实例标识 | api/openai_realtime/websocket_router.py:1283 |
| runtime.livekit_worker.agent_name | service | Agent 名称 | livekit_worker/worker.py:64 |
| runtime.livekit_worker.api_key | service | API 密钥 | livekit_worker/__init__.py:143 |
| runtime.livekit_worker.api_secret | service | API 密钥 | livekit_worker/__init__.py:144 |
| runtime.livekit_worker.asr_base_url | service | ASR 服务地址 | livekit_worker/asr_provider.py:48 |
| runtime.livekit_worker.asr_max_attempts | service | ASR 最大重试次数 | livekit_worker/worker.py:83 |
| runtime.livekit_worker.asr_max_segment_sec | service | ASR 最大分段秒 | livekit_worker/worker.py:81 |
| runtime.livekit_worker.asr_mode | service | ASR 模式 (local/gateway) | s2s_pipeline.py:458 |
| runtime.livekit_worker.diarization_base_url | service | 声纹分离服务地址 | livekit_worker/diarization_provider.py:199 |
| runtime.livekit_worker.diarization_max_subsegments | service | 声纹分离最大子段数 | livekit_worker/diarization_provider.py:206 |
| runtime.livekit_worker.diarization_min_sub_sec | service | 声纹分离最小子段秒 | livekit_worker/diarization_provider.py:205 |
| runtime.livekit_worker.diarization_timeout_sec | service | 声纹分离超时秒 | livekit_worker/diarization_provider.py:204 |
| runtime.livekit_worker.health_port | service | 健康检查端口 | livekit_worker/worker.py:60 |
| runtime.livekit_worker.load_threshold | service | 负载阈值 | livekit_worker/worker.py:68 |
| runtime.livekit_worker.max_speech_sec | service | 最大语音时长秒 | livekit_worker/worker.py:87 |
| runtime.livekit_worker.ser_gateway_base_url | service | SER 网关地址 | livekit_worker/ser_provider.py:149 |
| runtime.livekit_worker.ser_health_path | service | SER 健康检查路径 | livekit_worker/ser_provider.py:159 |
| runtime.livekit_worker.url | service | 服务地址 | livekit_worker/__init__.py:139 |
| runtime.livekit_worker.vad_min_silence_sec | service | VAD 最小静音秒 | livekit_worker/worker.py:76 |
| runtime.livekit_worker.vad_min_speech_sec | service | VAD 最小语音秒 | livekit_worker/worker.py:77 |
| runtime.livekit_worker.vad_prefix_padding_sec | service | VAD 前缀填充秒 | livekit_worker/worker.py:78 |
| runtime.livekit_worker.voice_asr_model | service | 语音 ASR 模型 | livekit_worker/asr_provider.py:52 |
| runtime.livekit_worker.voice_gateway_base_url | service | 语音网关地址 | worker_integration.py:134 |
| runtime.process_env.hf_hub_offline | process | HF Hub 离线模式 | unified_settings.py:39 |
| runtime.process_env.nltk_data | process | NLTK 数据路径 | s2s_pipeline.py:76 |
| runtime.process_env.parakeet_cuda_graphs | process | Parakeet CUDA Graphs 设置 | zerogpu/_model_stt.py:46 |
| runtime.process_env.pytorch_cuda_alloc_conf | process | PyTorch CUDA 分配配置 | unified_settings.py:42 |
| runtime.process_env.tokenizers_parallelism | process | Tokenizers 并行设置 | unified_settings.py:41 |
| runtime.process_env.transformers_offline | process | Transformers 离线模式 | unified_settings.py:40 |
| runtime.server.host | service | 监听地址 | — |
| runtime.server.ice_servers | service | WebRTC ICE 服务器配置 | api/openai_realtime/webrtc_session.py:68 |
| runtime.server.port | service | 监听端口 | — |

### integrations（39 条）

| yaml_path | scope | 含义 | 代码引用 |
|-----------|-------|------|---------|
| integrations.callback.console_config_url | service | console_config_url | callback/dispatcher.py:428 |
| integrations.callback.java_base | service | Java 回调地址 | callback/dispatcher.py:83 |
| integrations.callback.meeting_internal_token | service | 会议内部令牌 | callback/dispatcher.py:85 |
| integrations.callback.meeting_tenant_id | service | 会议租户 ID | callback/dispatcher.py:86 |
| integrations.internal.admin_token | service | 管理员令牌 | api/openai_realtime/agent_routes.py:94 |
| integrations.internal.token | service | 内部鉴权令牌 | agent/config_sync.py:188 |
| integrations.observability.duplex_kv_bridge_url | service | Duplex KV Bridge 地址 | pipeline/kv_probe_manager.py:929 |
| integrations.observability.metrics_log | service | 指标日志路径 | utils/model_monitor.py:51 |
| integrations.observability.metrics_log_backups | service | 指标日志备份数 | utils/model_monitor.py:53 |
| integrations.observability.metrics_log_max_bytes | service | 指标日志最大字节 | utils/model_monitor.py:52 |
| integrations.paths.qwen3_tts_model_path | service | Qwen3 TTS 模型路径 | voice_precompute.py:124 |
| integrations.paths.qwen3_tts_repo | service | Qwen3 TTS 仓库路径 | voice_precompute.py:125 |
| integrations.paths.silero_vad_repo_path | service | Silero VAD 仓库路径 | VAD/vad_handler.py:193 |
| integrations.providers.anthropic_api_key | service | Anthropic 密钥 | LLM/anthropic_compatible_llm_handler.py:34 |
| integrations.providers.audio_llm_api_key | service | Audio LLM 密钥 | LLM/audio_llm_handler.py:43 |
| integrations.providers.dashscope_api_key | service | DashScope 密钥 | LLM/dashscope_compatible_llm_handler.py:30 |
| integrations.providers.drama3_api_key | service | Drama3 密钥 | TTS/drama3_handler.py:52 |
| integrations.providers.hf_token | service | HF Token | evals/big_bench_audio/job.py:23 |
| integrations.providers.minimax_api_key | service | MiniMax 密钥 | TTS/minimax_tts_handler.py:64 |
| integrations.providers.openai_api_key | service | OpenAI 密钥 | evals/big_bench_audio/__main__.py:232 |
| integrations.ser.api_key | service | API 密钥 | api/openai_realtime/emotion_routes.py:53 |
| integrations.ser.base_url | service | 服务地址 | api/openai_realtime/emotion_routes.py:52 |
| integrations.ser.max_inflight | service | 最大并发请求数 | api/openai_realtime/emotion_local_service.py:47 |
| integrations.ser.min_confidence | service | 最小置信度 | api/openai_realtime/emotion_local_service.py:44 |
| integrations.ser.min_margin | service | 最小余量 | api/openai_realtime/emotion_local_service.py:45 |
| integrations.ser.provider | service | 供应商选择 | api/openai_realtime/emotion_local_service.py:125 |
| integrations.ser.silence_rms_floor | service | 静音 RMS 底噪 | api/openai_realtime/emotion_local_service.py:46 |
| integrations.ser.timeout_ms | service | 超时毫秒 | api/openai_realtime/emotion_routes.py:60 |
| integrations.ser.wait_timeout_s | service | 等待超时秒 | api/openai_realtime/emotion_local_service.py:48 |
| integrations.voiceprint.api_key | service | API 密钥 | api/openai_realtime/voiceprint_routes.py:88 |
| integrations.voiceprint.device | service | 运行设备 (cpu/cuda) | api/openai_realtime/voiceprint_routes.py:97 |
| integrations.voiceprint.encoder_dir | service | 编码器目录 | api/openai_realtime/voiceprint_routes.py:99 |
| integrations.voiceprint.infer_timeout_ms | service | 推理超时毫秒 | api/openai_realtime/voiceprint_routes.py:96 |
| integrations.voiceprint.max_audio_ms | service | 最大音频时长毫秒 | api/openai_realtime/voiceprint_routes.py:90 |
| integrations.voiceprint.max_bytes | service | 最大字节数 | api/openai_realtime/voiceprint_routes.py:91 |
| integrations.voiceprint.max_concurrency | service | 最大并发数 | api/openai_realtime/voiceprint_routes.py:95 |
| integrations.voiceprint.min_speech_ms | service | 最小语音毫秒 | api/openai_realtime/voiceprint_routes.py:92 |
| integrations.voiceprint.model | service | model | api/openai_realtime/voiceprint_routes.py:89 |
| integrations.voiceprint.queue_capacity | service | 队列容量 | api/openai_realtime/voiceprint_routes.py:94 |

### pipelines（12 条）

| yaml_path | scope | 含义 | 代码引用 |
|-----------|-------|------|---------|
| pipelines.prod.num_pipelines | pipeline | 管线实例数 | config.py:pipeline 文档解析 |
| pipelines.prod.options.diarization | pipeline | 声纹分离开关 | config.py:pipeline 文档解析 |
| pipelines.prod.options.diarization_dtype | pipeline | 声纹分离数据类型 | config.py:pipeline 文档解析 |
| pipelines.prod.options.diarization_model_name | pipeline | 声纹分离模型名 | config.py:pipeline 文档解析 |
| pipelines.prod.options.enable_live_transcription | pipeline | 实时转写开关 | config.py:pipeline 文档解析 |
| pipelines.prod.options.enable_visemes | pipeline | 视素开关 | config.py:pipeline 文档解析 |
| pipelines.prod.options.stv_device | pipeline | STV 设备 | config.py:pipeline 文档解析 |
| pipelines.prod.options.stv_model_name | pipeline | STV 模型名 | config.py:pipeline 文档解析 |
| pipelines.prod.stages.llm | pipeline | LLM stage 引用 | config.py:pipeline 文档解析 |
| pipelines.prod.stages.stt | pipeline | STT stage 引用 | config.py:pipeline 文档解析 |
| pipelines.prod.stages.tts | pipeline | TTS stage 引用 | config.py:pipeline 文档解析 |
| pipelines.prod.stages.vad | pipeline | VAD stage 引用 | config.py:pipeline 文档解析 |

### deployment（4 条）

| yaml_path | scope | 含义 | 代码引用 |
|-----------|-------|------|---------|
| deployment.external_console.allocator_mode | global | 分配器模式 | config.py:pipeline 文档解析 |
| deployment.external_console.console_lb_mode | global | 控制台负载均衡模式 | config.py:pipeline 文档解析 |
| deployment.external_console.instances_seed_path | global | 实例种子路径 | config.py:pipeline 文档解析 |
| deployment.external_console.speech_to_speech_url | global | 语音转语音服务地址 | config.py:pipeline 文档解析 |

### evals（11 条）

| yaml_path | scope | 含义 | 代码引用 |
|-----------|-------|------|---------|
| evals.big_bench_audio.api_key | global | API 密钥 | evals/big_bench_audio/__main__.py:197 |
| evals.big_bench_audio.eval_args | global | 评测参数 | evals/big_bench_audio/job.py:58 |
| evals.big_bench_audio.job_id | global | 任务 ID | evals/big_bench_audio/job.py:18 |
| evals.big_bench_audio.label | global | 标签 | evals/big_bench_audio/job.py:18 |
| evals.big_bench_audio.llm_base_url | global | 评测 LLM 地址 | evals/big_bench_audio/job.py:36 |
| evals.big_bench_audio.llm_model | global | 评测 LLM 模型 | evals/big_bench_audio/job.py:34 |
| evals.big_bench_audio.push_to_hub | global | 推送至 Hub | evals/big_bench_audio/job.py:74 |
| evals.big_bench_audio.report_dir | global | 评测报告目录 | evals/big_bench_audio/job.py:16 |
| evals.big_bench_audio.serve_args | global | 服务参数 | evals/big_bench_audio/job.py:59 |
| evals.big_bench_audio.source_revision | global | 源码版本 | evals/big_bench_audio/__main__.py:80 |
| evals.big_bench_audio.subset | global | 评测子集 | evals/big_bench_audio/job.py:44 |

---

## 六、关键结论

1. **唯一真源是 `config/local/prod.yaml`**：代码直接 `get_str("yaml.path")`，无映射层。
2. **149 条参数覆盖全部运行时需求**：引擎切换（blocks）、运行时（runtime）、集成（integrations）、管线（pipelines）、部署（deployment）、评测（evals）。
3. **Scope 简化为 5 类**：model / pipeline / service / process / global。
4. **控制台独立**：console 段参数不在本目录，由外部 console 数据库管理。
