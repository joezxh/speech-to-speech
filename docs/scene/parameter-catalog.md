# 参数目录结构化清单

> 来源: `parameter-catalog.yaml`（由 `src/speech_to_speech` 代码扫描生成）
> 提取字段: `stage` 阶段 / `backend` 后端实现 / `scope` 影响范围 / `含义` / `代码引用`

> **2026-12-22 重生成。** 仅保留 `src/speech_to_speech` 代码实际消费的参数。
> **合计 149 条有效参数。**
> **2026-12-22 补充：** 全部参数增加「生效方式」列，并新增第六章说明 agent 热更新机制与第三方模型参数的约束。
> **2026-12-23 升级 v3：** catalog yaml 每条增加 `effect` 字段（hot / restart / container）作为生效方式单一真源，
> 机器可读投影见 `src/speech_to_speech/agent/param_effects.py`（`scripts/gen_param_effects.py` 生成）。
> **逐条分级覆盖清单与未覆盖项原因见 `param-hot-reload-coverage.md`（覆盖 143/149）。**
> 本文的「生效方式」列为叙述性标注；与 v3 `effect` 冲突时以 catalog yaml / coverage 文档为准。

**生效方式图例**（详见第六章）：

| 标注 | 含义 |
|------|------|
| `会话热更` | agent `config_sync` 的 `hot` 路径可下发到 `/internal/sessions/update`（仅 13 个会话字段白名单） |
| `P0热更` | 仅 `POST /internal/config/patch` 可改（`hot_reloadable=True`），**agent 不驱动此路径** |
| `P0热更†` | P0 可改字段，但默认值在 pipeline 构造期读取；新会话要用新默认值仍需重启 |
| `重启` | 必须重启 pipeline 进程（agent `start` effect / console `config_restart`）；内嵌 agent 无法自重启 |
| `重建容器` | 必须重建容器（`.env` / `process_env` 只在进程启动期读取） |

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

| yaml_path | backend | 含义 | 生效方式 | 代码引用 |
|-----------|---------|------|---------|---------|
| blocks.llm.backend | llm | 后端实现选择 | 重启 | config.py:pipeline 文档解析 |
| blocks.llm.kind | llm | 引擎类型标识 | 重启 | config.py:pipeline 文档解析 |
| blocks.llm.settings.enable_lang_prompt | llm | 语言提示开关 | P0热更 | config.py:pipeline 文档解析 |
| blocks.llm.settings.init_chat_prompt | llm | 初始聊天提示词 | P0热更† | config.py:pipeline 文档解析 |
| blocks.llm.settings.init_chat_role | llm | 初始聊天角色 | P0热更 | config.py:pipeline 文档解析 |
| blocks.llm.settings.model_name | llm | 模型名称 | P0热更（远程）/ 重启（本地后端） | config.py:pipeline 文档解析 |
| blocks.llm.settings.api_key | llm | Responses API 密钥 | P0热更 | config.py:pipeline 文档解析 |
| blocks.llm.settings.base_url | llm | Responses API 地址 | P0热更 | config.py:pipeline 文档解析 |
| blocks.llm.settings.reasoning_effort | llm | 推理力度 | P0热更 | config.py:pipeline 文档解析 |
| blocks.llm.settings.stream | llm | 流式输出开关 | P0热更 | config.py:pipeline 文档解析 |
| blocks.llm.settings.stream_batch_sentences | llm | 流式批处理句子数 | P0热更 | config.py:pipeline 文档解析 |
| blocks.stt.backend | stt | 后端实现选择 | 重启 | config.py:pipeline 文档解析 |
| blocks.stt.kind | stt | 引擎类型标识 | 重启 | config.py:pipeline 文档解析 |
| blocks.stt.settings.stt_device | stt | SenseVoice STT 设备 | 重启 | config.py:pipeline 文档解析 |
| blocks.stt.settings.stt_language | stt | SenseVoice STT 语言 | P0热更 | config.py:pipeline 文档解析 |
| blocks.stt.settings.stt_model_name | stt | SenseVoice STT 模型名 | 重启 | config.py:pipeline 文档解析 |
| blocks.tts.backend | tts | 后端实现选择 | 重启 | config.py:pipeline 文档解析 |
| blocks.tts.kind | tts | 引擎类型标识 | 重启 | config.py:pipeline 文档解析 |
| blocks.tts.settings.qwen3_tts_backend | tts | Qwen3 TTS 后端 | 重启 | config.py:pipeline 文档解析 |
| blocks.tts.settings.tts_device | tts | Qwen3 TTS 设备 | 重启 | config.py:pipeline 文档解析 |
| blocks.tts.settings.tts_language | tts | Qwen3 TTS 语言 | P0热更 | config.py:pipeline 文档解析 |
| blocks.tts.settings.tts_model_name | tts | Qwen3 TTS 模型名 | 重启 | voice_precompute.py:123 |
| blocks.tts.settings.qwen3_tts_non_streaming_mode | tts | Qwen3 TTS 非流式模式 | P0热更 | config.py:pipeline 文档解析 |
| blocks.tts.settings.qwen3_tts_streaming_chunk_size | tts | Qwen3 TTS 流式块大小 | P0热更 | config.py:pipeline 文档解析 |
| blocks.vad.backend | vad | 后端实现选择 | 重启 | config.py:pipeline 文档解析 |
| blocks.vad.kind | vad | 引擎类型标识 | 重启 | config.py:pipeline 文档解析 |
| blocks.vad.settings.min_silence_ms | vad | 最小静音毫秒 | P0热更 | config.py:pipeline 文档解析 |
| blocks.vad.settings.min_speech_ms | vad | 最小语音毫秒 | P0热更 | config.py:pipeline 文档解析 |
| blocks.vad.settings.short_segment_merge_ms | vad | 短段合并毫秒 | P0热更 | config.py:pipeline 文档解析 |
| blocks.vad.settings.smart_turn | vad | 智能打断开关 | P0热更 | config.py:pipeline 文档解析 |
| blocks.vad.settings.smart_turn_model_path | vad | 智能打断模型路径 | 重启 | config.py:pipeline 文档解析 |
| blocks.vad.settings.speculative_reopen_ms | vad | 推测重开毫秒 | P0热更 | config.py:pipeline 文档解析 |
| blocks.vad.settings.thresh | vad | VAD 阈值 | P0热更 | config.py:pipeline 文档解析 |
| blocks.vad.settings.unanswered_reopen_ms | vad | 未应答重开毫秒 | P0热更 | config.py:pipeline 文档解析 |
| blocks.vad.settings.vad_firered_model_dir | vad | FireRed VAD 模型目录 | 重启 | config.py:pipeline 文档解析 |

### runtime（48 条）

| yaml_path | scope | 含义 | 生效方式 | 代码引用 |
|-----------|-------|------|---------|---------|
| runtime.agent.console_url | pipeline | 控制台接入地址 | 重启 | agent/settings.py:50 |
| runtime.agent.declaration_file | pipeline | 声明文件路径 | 重启 | agent/settings.py:62 |
| runtime.agent.deployment_manifest | pipeline | 部署清单路径 | 重启 | agent/settings.py:67 |
| runtime.agent.enabled | pipeline | 功能开关 | 重启 | agent_integration.py:58 |
| runtime.agent.heartbeat_s | pipeline | 心跳间隔秒 | 重启 | agent/settings.py:54 |
| runtime.agent.log_max_lines | pipeline | 日志最大行数 | 重启 | — |
| runtime.agent.machine_id | pipeline | 机器标识 | 重启 | agent/settings.py:53 |
| runtime.agent.pipeline_host | pipeline | 管线主机地址 | 重启 | agent/config_sync.py:186 |
| runtime.agent.pipeline_log | pipeline | 管线日志路径 | 重启 | agent/settings.py:55 |
| runtime.agent.pipeline_port | pipeline | 管线端口 | 重启 | agent/config_sync.py:187 |
| runtime.agent.register_code | pipeline | 注册码 | 重启 | agent/settings.py:51 |
| runtime.agent.supervisor_program | pipeline | 监督程序路径 | 重启 | agent/pipeline_inspect.py:117 |
| runtime.agent.supervisor_socket | pipeline | 监督套接字路径 | 重启 | agent/pipeline_inspect.py:116 |
| runtime.agent.target_env | pipeline | 目标环境文件 | 重启 | agent/settings.py:46 |
| runtime.agent.target_yaml | pipeline | 目标配置文件 | 重启 | agent/settings.py:45 |
| runtime.agent.token_file | pipeline | 令牌文件路径 | 重启 | agent/settings.py:52 |
| runtime.instance.id | pipeline | 实例标识 | 重启 | api/openai_realtime/websocket_router.py:1283 |
| runtime.livekit_worker.agent_name | service | Agent 名称 | 重启 | livekit_worker/worker.py:64 |
| runtime.livekit_worker.api_key | service | API 密钥 | 重启 | livekit_worker/__init__.py:143 |
| runtime.livekit_worker.api_secret | service | API 密钥 | 重启 | livekit_worker/__init__.py:144 |
| runtime.livekit_worker.asr_base_url | service | ASR 服务地址 | 重启 | livekit_worker/asr_provider.py:48 |
| runtime.livekit_worker.asr_max_attempts | service | ASR 最大重试次数 | 重启 | livekit_worker/worker.py:83 |
| runtime.livekit_worker.asr_max_segment_sec | service | ASR 最大分段秒 | 重启 | livekit_worker/worker.py:81 |
| runtime.livekit_worker.asr_mode | service | ASR 模式 (local/gateway) | 重启 | s2s_pipeline.py:458 |
| runtime.livekit_worker.diarization_base_url | service | 声纹分离服务地址 | 重启 | livekit_worker/diarization_provider.py:199 |
| runtime.livekit_worker.diarization_max_subsegments | service | 声纹分离最大子段数 | 重启 | livekit_worker/diarization_provider.py:206 |
| runtime.livekit_worker.diarization_min_sub_sec | service | 声纹分离最小子段秒 | 重启 | livekit_worker/diarization_provider.py:205 |
| runtime.livekit_worker.diarization_timeout_sec | service | 声纹分离超时秒 | 重启 | livekit_worker/diarization_provider.py:204 |
| runtime.livekit_worker.health_port | service | 健康检查端口 | 重启 | livekit_worker/worker.py:60 |
| runtime.livekit_worker.load_threshold | service | 负载阈值 | 重启 | livekit_worker/worker.py:68 |
| runtime.livekit_worker.max_speech_sec | service | 最大语音时长秒 | 重启 | livekit_worker/worker.py:87 |
| runtime.livekit_worker.ser_gateway_base_url | service | SER 网关地址 | 重启 | livekit_worker/ser_provider.py:149 |
| runtime.livekit_worker.ser_health_path | service | SER 健康检查路径 | 重启 | livekit_worker/ser_provider.py:159 |
| runtime.livekit_worker.url | service | 服务地址 | 重启 | livekit_worker/__init__.py:139 |
| runtime.livekit_worker.vad_min_silence_sec | service | VAD 最小静音秒 | 重启 | livekit_worker/worker.py:76 |
| runtime.livekit_worker.vad_min_speech_sec | service | VAD 最小语音秒 | 重启 | livekit_worker/worker.py:77 |
| runtime.livekit_worker.vad_prefix_padding_sec | service | VAD 前缀填充秒 | 重启 | livekit_worker/worker.py:78 |
| runtime.livekit_worker.voice_asr_model | service | 语音 ASR 模型 | 重启 | livekit_worker/asr_provider.py:52 |
| runtime.livekit_worker.voice_gateway_base_url | service | 语音网关地址 | 重启 | worker_integration.py:134 |
| runtime.process_env.hf_hub_offline | process | HF Hub 离线模式 | 重建容器 | unified_settings.py:39 |
| runtime.process_env.nltk_data | process | NLTK 数据路径 | 重建容器 | s2s_pipeline.py:76 |
| runtime.process_env.parakeet_cuda_graphs | process | Parakeet CUDA Graphs 设置 | 重建容器 | zerogpu/_model_stt.py:46 |
| runtime.process_env.pytorch_cuda_alloc_conf | process | PyTorch CUDA 分配配置 | 重建容器 | unified_settings.py:42 |
| runtime.process_env.tokenizers_parallelism | process | Tokenizers 并行设置 | 重建容器 | unified_settings.py:41 |
| runtime.process_env.transformers_offline | process | Transformers 离线模式 | 重建容器 | unified_settings.py:40 |
| runtime.server.host | service | 监听地址 | 重启 | — |
| runtime.server.ice_servers | service | WebRTC ICE 服务器配置 | 重启 | api/openai_realtime/webrtc_session.py:68 |
| runtime.server.port | service | 监听端口 | 重启 | — |

### integrations（39 条）

| yaml_path | scope | 含义 | 生效方式 | 代码引用 |
|-----------|-------|------|---------|---------|
| integrations.callback.console_config_url | service | console_config_url | 重启 | callback/dispatcher.py:428 |
| integrations.callback.java_base | service | Java 回调地址 | 重启 | callback/dispatcher.py:83 |
| integrations.callback.meeting_internal_token | service | 会议内部令牌 | 重启 | callback/dispatcher.py:85 |
| integrations.callback.meeting_tenant_id | service | 会议租户 ID | 重启 | callback/dispatcher.py:86 |
| integrations.internal.admin_token | service | 管理员令牌 | 重启 | api/openai_realtime/agent_routes.py:94 |
| integrations.internal.token | service | 内部鉴权令牌 | 重启 | agent/config_sync.py:188 |
| integrations.observability.duplex_kv_bridge_url | service | Duplex KV Bridge 地址 | 重启 | pipeline/kv_probe_manager.py:929 |
| integrations.observability.metrics_log | service | 指标日志路径 | 重启 | utils/model_monitor.py:51 |
| integrations.observability.metrics_log_backups | service | 指标日志备份数 | 重启 | utils/model_monitor.py:53 |
| integrations.observability.metrics_log_max_bytes | service | 指标日志最大字节 | 重启 | utils/model_monitor.py:52 |
| integrations.paths.qwen3_tts_model_path | service | Qwen3 TTS 模型路径 | 重启 | voice_precompute.py:124 |
| integrations.paths.qwen3_tts_repo | service | Qwen3 TTS 仓库路径 | 重启 | voice_precompute.py:125 |
| integrations.paths.silero_vad_repo_path | service | Silero VAD 仓库路径 | 重启 | VAD/vad_handler.py:193 |
| integrations.providers.anthropic_api_key | service | Anthropic 密钥 | 重启 | LLM/anthropic_compatible_llm_handler.py:34 |
| integrations.providers.audio_llm_api_key | service | Audio LLM 密钥 | 重启 | LLM/audio_llm_handler.py:43 |
| integrations.providers.dashscope_api_key | service | DashScope 密钥 | 重启 | LLM/dashscope_compatible_llm_handler.py:30 |
| integrations.providers.drama3_api_key | service | Drama3 密钥 | 重启 | TTS/drama3_handler.py:52 |
| integrations.providers.hf_token | service | HF Token | 重启 | evals/big_bench_audio/job.py:23 |
| integrations.providers.minimax_api_key | service | MiniMax 密钥 | 重启 | TTS/minimax_tts_handler.py:64 |
| integrations.providers.openai_api_key | service | OpenAI 密钥 | 重启 | evals/big_bench_audio/__main__.py:232 |
| integrations.ser.api_key | service | API 密钥 | 重启 | api/openai_realtime/emotion_routes.py:53 |
| integrations.ser.base_url | service | 服务地址 | 重启 | api/openai_realtime/emotion_routes.py:52 |
| integrations.ser.max_inflight | service | 最大并发请求数 | 重启 | api/openai_realtime/emotion_local_service.py:47 |
| integrations.ser.min_confidence | service | 最小置信度 | 重启 | api/openai_realtime/emotion_local_service.py:44 |
| integrations.ser.min_margin | service | 最小余量 | 重启 | api/openai_realtime/emotion_local_service.py:45 |
| integrations.ser.provider | service | 供应商选择 | 重启 | api/openai_realtime/emotion_local_service.py:125 |
| integrations.ser.silence_rms_floor | service | 静音 RMS 底噪 | 重启 | api/openai_realtime/emotion_local_service.py:46 |
| integrations.ser.timeout_ms | service | 超时毫秒 | 重启 | api/openai_realtime/emotion_routes.py:60 |
| integrations.ser.wait_timeout_s | service | 等待超时秒 | 重启 | api/openai_realtime/emotion_local_service.py:48 |
| integrations.voiceprint.api_key | service | API 密钥 | 重启 | api/openai_realtime/voiceprint_routes.py:88 |
| integrations.voiceprint.device | service | 运行设备 (cpu/cuda) | 重启 | api/openai_realtime/voiceprint_routes.py:97 |
| integrations.voiceprint.encoder_dir | service | 编码器目录 | 重启 | api/openai_realtime/voiceprint_routes.py:99 |
| integrations.voiceprint.infer_timeout_ms | service | 推理超时毫秒 | 重启 | api/openai_realtime/voiceprint_routes.py:96 |
| integrations.voiceprint.max_audio_ms | service | 最大音频时长毫秒 | 重启 | api/openai_realtime/voiceprint_routes.py:90 |
| integrations.voiceprint.max_bytes | service | 最大字节数 | 重启 | api/openai_realtime/voiceprint_routes.py:91 |
| integrations.voiceprint.max_concurrency | service | 最大并发数 | 重启 | api/openai_realtime/voiceprint_routes.py:95 |
| integrations.voiceprint.min_speech_ms | service | 最小语音毫秒 | 重启 | api/openai_realtime/voiceprint_routes.py:92 |
| integrations.voiceprint.model | service | model | 重启 | api/openai_realtime/voiceprint_routes.py:89 |
| integrations.voiceprint.queue_capacity | service | 队列容量 | 重启 | api/openai_realtime/voiceprint_routes.py:94 |

### pipelines（12 条）

| yaml_path | scope | 含义 | 生效方式 | 代码引用 |
|-----------|-------|------|---------|---------|
| pipelines.prod.num_pipelines | pipeline | 管线实例数 | 重启 | config.py:pipeline 文档解析 |
| pipelines.prod.options.diarization | pipeline | 声纹分离开关 | 重启 | config.py:pipeline 文档解析 |
| pipelines.prod.options.diarization_dtype | pipeline | 声纹分离数据类型 | 重启 | config.py:pipeline 文档解析 |
| pipelines.prod.options.diarization_model_name | pipeline | 声纹分离模型名 | 重启 | config.py:pipeline 文档解析 |
| pipelines.prod.options.enable_live_transcription | pipeline | 实时转写开关 | 重启 | config.py:pipeline 文档解析 |
| pipelines.prod.options.enable_visemes | pipeline | 视素开关 | 重启 | config.py:pipeline 文档解析 |
| pipelines.prod.options.stv_device | pipeline | STV 设备 | 重启 | config.py:pipeline 文档解析 |
| pipelines.prod.options.stv_model_name | pipeline | STV 模型名 | 重启 | config.py:pipeline 文档解析 |
| pipelines.prod.stages.llm | pipeline | LLM stage 引用 | 重启 | config.py:pipeline 文档解析 |
| pipelines.prod.stages.stt | pipeline | STT stage 引用 | 重启 | config.py:pipeline 文档解析 |
| pipelines.prod.stages.tts | pipeline | TTS stage 引用 | 重启 | config.py:pipeline 文档解析 |
| pipelines.prod.stages.vad | pipeline | VAD stage 引用 | 重启 | config.py:pipeline 文档解析 |

### deployment（4 条）

| yaml_path | scope | 含义 | 生效方式 | 代码引用 |
|-----------|-------|------|---------|---------|
| deployment.external_console.allocator_mode | global | 分配器模式 | 重启（console-backend） | config.py:pipeline 文档解析 |
| deployment.external_console.console_lb_mode | global | 控制台负载均衡模式 | 重启（console-backend） | config.py:pipeline 文档解析 |
| deployment.external_console.instances_seed_path | global | 实例种子路径 | 重启（console-backend） | config.py:pipeline 文档解析 |
| deployment.external_console.speech_to_speech_url | global | 语音转语音服务地址 | 重启（console-backend） | config.py:pipeline 文档解析 |

### evals（11 条）

| yaml_path | scope | 含义 | 生效方式 | 代码引用 |
|-----------|-------|------|---------|---------|
| evals.big_bench_audio.api_key | global | API 密钥 | 重启（评测作业） | evals/big_bench_audio/__main__.py:197 |
| evals.big_bench_audio.eval_args | global | 评测参数 | 重启（评测作业） | evals/big_bench_audio/job.py:58 |
| evals.big_bench_audio.job_id | global | 任务 ID | 重启（评测作业） | evals/big_bench_audio/job.py:18 |
| evals.big_bench_audio.label | global | 标签 | 重启（评测作业） | evals/big_bench_audio/job.py:18 |
| evals.big_bench_audio.llm_base_url | global | 评测 LLM 地址 | 重启（评测作业） | evals/big_bench_audio/job.py:36 |
| evals.big_bench_audio.llm_model | global | 评测 LLM 模型 | 重启（评测作业） | evals/big_bench_audio/job.py:34 |
| evals.big_bench_audio.push_to_hub | global | 推送至 Hub | 重启（评测作业） | evals/big_bench_audio/job.py:74 |
| evals.big_bench_audio.report_dir | global | 评测报告目录 | 重启（评测作业） | evals/big_bench_audio/job.py:16 |
| evals.big_bench_audio.serve_args | global | 服务参数 | 重启（评测作业） | evals/big_bench_audio/job.py:59 |
| evals.big_bench_audio.source_revision | global | 源码版本 | 重启（评测作业） | evals/big_bench_audio/__main__.py:80 |
| evals.big_bench_audio.subset | global | 评测子集 | 重启（评测作业） | evals/big_bench_audio/job.py:44 |

---

## 六、参数生效方式：热更新 vs 重启

### 6.1 三条互不相同的生效路径

| 路径 | 入口 | 作用对象 | 是否 agent 驱动 | 持久化 |
|------|------|---------|----------------|--------|
| **A. agent 配置同步** | `POST /v1/agent/config/sync` 或心跳轮询 → `agent/config_sync.py:sync_config` | 先原子写 `target_yaml` / `target_env`，再按 `effects` 分流 | ✅ | 写 YAML（下次启动用）；会话变更不持久化 |
| **B. P0 进程内热更新** | `POST /internal/config/patch`（`S2S_INTERNAL_TOKEN` Bearer） | `handler.apply_config_update(patch)`，按 `hot_reloadable=True` 白名单 `setattr` | ❌ **agent 无此命令** | 否（仅内存） |
| **C. 模型重载** | agent 命令 `kind=model_reload` | 进程内重建 asr/llm/tts handler/client | ✅ | 否 |

**路径 A 的 `effects` 分流**（`agent/config_sync.py:3-7, 314-342`）：

- `hot` → `hot_update()` → `POST /internal/sessions/update`，只下发 `SESSION_HOT_FIELDS` 白名单字段；
- `start` → supervisor XML-RPC 重启 pipeline；
- `container` → 只更新声明，运维按 compose 处理。

`SESSION_HOT_FIELDS` 的完整 13 项（`agent/config_sync.py:38-54`）全部是**会话字段**，不含任何模型连接参数：

```
instructions, voice, modalities, temperature, max_response_output_tokens,
turn_detection, input_audio_format, output_audio_format, input_audio_transcription,
truncation, response_format, tool_choice, include
```

`hot_session_payload()` 用末段键名匹配：任何 `model_name` / `base_url` / `api_key` 之类落入 `unmapped`，**只记一条 warning，不下发、不报错、不重试**（`agent/config_sync.py:57-72, 221-226`）。

**关键分支约束**：`if start_keys: ... elif hot_values:`（`agent/config_sync.py:321-333`）——只要声明里混入**任意一个** `start` 参数，整个 hot 下发被跳过。内嵌 agent（`allow_restart=False`）连 `start` 重启也不做，只告警。

### 6.2 对第三方服务器模型参数的直接结论

> **问题**：`config/local/prod.yaml` 里走第三方服务器的 STT / LLM / TTS 参数，能否不经 pipeline 重启、通过 agent 机制热更新生效？
>
> **答案：不能。** 当前 agent 机制无法让这些参数生效。理由有三：

1. **白名单不匹配**：LLM 的 `model_name` / `base_url` / `api_key` / `stream` / `reasoning_effort` / `stream_batch_sentences` / `init_chat_role` / `enable_lang_prompt` 末段键名都不在 `SESSION_HOT_FIELDS` 中，必然进 `unmapped` 被吞掉（`agent/config_sync.py:38-72`）。
2. **本机声明未启用 hot**：当前 `.run/agent.yaml` 只有 `pipeline_port` 和 `workloads`，**没有 `effects:` 映射**，`declared_effects()` 返回 `{}`，因此 `hot_keys` / `start_keys` 均为空——agent 配置同步只原子写文件 + 上报，既不热更也不重启（`agent/config_sync.py:113-125, 314-333`）。
3. **读取侧是构造期快照**：handler 在构造期把值读入 `self.model_name` / `_connection_kwargs` / `self.endpoint_url` 等属性，运行期读的是这些固定属性，没有每请求重读 YAML 的逻辑（`LLM/base_openai_compatible_language_model.py:311, 344-350`；`STT/openai_compatible_handler.py:323-324`）。

**唯一能在进程内改这些参数的路径是 B（P0 端点），但它不是 agent 驱动的**：`agent/commands.py:391-434` 的命令族只有 `model_reload` / `reboot` / `sessions_update` / `pipeline_inspect` 等，**没有 config_patch 命令**。

### 6.3 第三方模型参数可热更性分类（以 P0 端点为准）

**LLM — `chat-completions` / `responses-api`（当前 prod 的 LLM 后端）**

| 参数 | P0 可改 | 生效细节 |
|------|---------|---------|
| `model_name` | ✅ | 远程后端 `hot_reloadable=True`（`responses_api_language_model_arguments.py:33-41`） |
| `base_url` | ✅ | `hot_reloadable=True`；`apply_config_update` 检测到变化会 `reconfigure()` 重建 client（`base_openai_compatible_language_model.py:1733-1752`） |
| `api_key` | ✅ | 同上，重建 client |
| `stream` | ✅ | `hot_reloadable=True`（`:54-59`） |
| `reasoning_effort` | ✅ | `hot_reloadable=True`（`:66-71`）；`reconfigure` 重建 `_extra_body` |
| `stream_batch_sentences` | ✅ | 基类 `hot_reloadable=True`（`language_model_base_arguments.py:61-69`） |
| `init_chat_role` / `enable_lang_prompt` | ✅ | 基类 `hot_reloadable=True`（`:41-51, 70-74`） |
| `init_chat_prompt` | ⚠️ 部分 | 标 `hot=True`，但**默认值在 pipeline 构造期读取**（`s2s_pipeline.py:744-745`），P0 改 handler 属性不影响新会话默认人设；会话级 `instructions` 另走路径 A 的 `session.update`，可热更 |
| `backend` | ❌ | 构造期决定 handler 类型，必须重启 |

**STT — `openai_compatible`（第三方 ASR 服务器）**

`stt_base_url` / `api_key` / `model` / `language` / `response_format` / `timeout` / `max_window_s` / `profile` / `instruction` / `recognition_context` / `context_terms` / `drop_filler_only` / `max_output_tokens` 在 `openai_stt_arguments.py:28-139` 全部标 `hot=True`。

⚠️ **约束**：`OpenAICompatibleSTTHandler` 未 override `apply_config_update`，走基类默认实现（只 `setattr`，`STT/base_stt_handler.py:399-419`）。而 `setup()` 时由 `base_url` 派生的 `self.endpoint_url`（`STT/openai_compatible_handler.py:323-324, 346`）**不会重算**，实际请求仍用旧 `endpoint_url`（`:164`）。因此改 `base_url` 需重启；其余纯值字段（language / model / timeout 等）可 P0 热更。

**TTS — `openai_compatible`（第三方 TTS 服务器）**

`tts_base_url` / `api_key` / `voice` / `voice_override` / `language` / `task_type` / `instructions` / `response_format` / `speed` / `timeout` / `blocksize` 标 `hot=True`；`tts_model_name`（模型 ID）/ `sample_rate` / `stream` 标 `hot=False, apply="restart"`（`openai_tts_arguments.py:27-140`），**必须重启**。同样注意基类 `apply_config_update` 不重建 client、不重算派生字段，改 `base_url` 不可靠。

**必须重启 / 重建容器的通用项**：所有 `backend` / `kind` 切换、本地模型路径（`stt_model_name`、`tts_model_name`、`vad_firered_model_dir`、`smart_turn_model_path`）、`runtime.process_env.*`（import 期读 `os.environ` → 重建容器）、`runtime.server.host/port`、`integrations.internal.token`、`.env` 绑定参数（`config_sync.py:247-266, 335-342` 明确「container recreate is required」）。

### 6.4 `model_reload` 命令的边界

`model_reload` 支持 `asr` / `llm` / `tts`（`agent/commands.py:21-22` 的 `RELOAD_MODULES`），流程为 `MaintenanceSet → drain → cleanup_* → rebuild_* → ready`，重建失败 fail-closed。但 `docs/agent-api-CN.md:455-456` 明确规定：

> 首期严格复用**当前内存配置**（用途：恢复卡死/损坏模型、换权重文件后不重启），**不应用新配置**；若需变更模型参数或后端类型，仍走 `config_restart`。

所以换 model_name / base_url / api_key **不能**靠 `model_reload`；它只解决「换权重文件后不重启」和「恢复卡死 handler」。

### 6.5 实操建议

| 目标 | 可行做法 |
|------|---------|
| 改 LLM model_name / base_url / api_key / stream / reasoning_effort / 批处理句数 | 直接 `POST /internal/config/patch`（带 `S2S_INTERNAL_TOKEN`），stage=`llm`；base_url/key 会自动重建 client。**agent 无法代劳** |
| 改会话人设（instructions） | `POST /internal/sessions/update`（agent `sessions_update` 命令或 `hot` effect），即时对活跃会话生效 |
| 改 init_chat_prompt 默认值 | 改 YAML + 重启 pipeline；会话级用 `instructions` 热更 |
| 切换 backend / 改本地模型路径 / 改 process_env | 改 YAML + 重启 pipeline / 重建容器 |
| 恢复卡死 ASR/LLM/TTS、换权重文件 | agent `model_reload` 命令（复用当前内存配置） |

---

## 七、关键结论

1. **唯一真源是 `config/local/prod.yaml`**：代码直接 `get_str("yaml.path")`，无映射层。
2. **149 条参数覆盖全部运行时需求**：引擎切换（blocks）、运行时（runtime）、集成（integrations）、管线（pipelines）、部署（deployment）、评测（evals）。
3. **Scope 简化为 5 类**：model / pipeline / service / process / global。
4. **控制台独立**：console 段参数不在本目录，由外部 console 数据库管理。
5. **agent 热更新只覆盖会话字段**：13 个 `SESSION_HOT_FIELDS`；第三方模型参数必须走 P0 `/internal/config/patch`（非 agent）或重启，详见第六章。
