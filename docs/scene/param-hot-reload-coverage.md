# 参数热更覆盖清单（149 条分级）

> 生成：`python scripts/gen_coverage_doc.py`（数据源 parameter-catalog.yaml v3 的 effect 字段）。
> 勿手改表格；修正分级请改 catalog effect 字段后重新生成。

## 口径

「覆盖」= 改了配置 → 参数能生效，分三级：

| 级别 | 含义 | 链路 | 中断 |
| --- | --- | --- | --- |
| hot（进程内热更） | 运行中 pipeline 立即生效，不重启 | agent → `POST /internal/config/patch`（handler.apply_config_update）；会话协议字段 → `/internal/sessions/update`；console → `POST /api/v1/sessions/update` 的 `params` 通道 | 否 |
| restart（自动重启生效） | agent 落盘新 YAML 后 supervisor 自动重启 pipeline，重读配置生效 | agent `sync_config` 分段并行：hot 桶先即时下发、restart 桶随后重启 | 是（语音中断，窗口期可自愈） |
| container（未覆盖） | import 期读 `os.environ`，只有容器重建才生效；agent 如实告警「container recreate required」 | 运维按 compose 流程处理 | 是 |

值域校验：hot 键在 agent 发送前按 `param_effects.validate_stage_patch`（类型）校验，
P0 patch 端点在拿到 handler 后按 `validate_backend_patch`（该后端的 choices/min/max）精确校验，
handler 白名单（`hot_reloadable` metadata）兜底；非法值拒绝并回报 `failed`。

## 覆盖率


- **覆盖 143/149（96%）**：hot 20 + restart 123；未覆盖 container 6。

## 分级清单

### blocks（35 条）

| catalog 键 | 生效方式 | 备注 |
| --- | --- | --- |
| `blocks.llm.backend` | 自动重启生效 | 切后端需重启 |
| `blocks.llm.kind` | 自动重启生效 | 结构键 |
| `blocks.llm.settings.api_key` | 进程内热更 | 仅远程后端，重建 client |
| `blocks.llm.settings.base_url` | 进程内热更 | 仅远程后端，重建 client |
| `blocks.llm.settings.enable_lang_prompt` | 进程内热更 |  |
| `blocks.llm.settings.init_chat_prompt` | 进程内热更 | 构造期快照，影响新会话 |
| `blocks.llm.settings.init_chat_role` | 进程内热更 |  |
| `blocks.llm.settings.model_name` | 进程内热更 | 仅远程后端；本地后端 restart |
| `blocks.llm.settings.reasoning_effort` | 进程内热更 | chat-completions |
| `blocks.llm.settings.stream` | 进程内热更 | responses-api |
| `blocks.llm.settings.stream_batch_sentences` | 进程内热更 |  |
| `blocks.stt.backend` | 自动重启生效 | 切后端需重启 |
| `blocks.stt.kind` | 自动重启生效 | 结构键 |
| `blocks.stt.settings.stt_device` | 自动重启生效 |  |
| `blocks.stt.settings.stt_language` | 进程内热更 |  |
| `blocks.stt.settings.stt_model_name` | 进程内热更 | 仅 openai 系远程；本地 restart |
| `blocks.tts.backend` | 自动重启生效 | 切后端需重启 |
| `blocks.tts.kind` | 自动重启生效 | 结构键 |
| `blocks.tts.settings.qwen3_tts_backend` | 自动重启生效 | ggml/torch |
| `blocks.tts.settings.qwen3_tts_non_streaming_mode` | 进程内热更 | 推理期读取 |
| `blocks.tts.settings.qwen3_tts_streaming_chunk_size` | 进程内热更 | 推理期读取 |
| `blocks.tts.settings.tts_device` | 自动重启生效 |  |
| `blocks.tts.settings.tts_language` | 进程内热更 |  |
| `blocks.tts.settings.tts_model_name` | 自动重启生效 |  |
| `blocks.vad.backend` | 自动重启生效 | silero/firered |
| `blocks.vad.kind` | 自动重启生效 | 结构键 |
| `blocks.vad.settings.min_silence_ms` | 进程内热更 |  |
| `blocks.vad.settings.min_speech_ms` | 进程内热更 | 含派生字段重算 |
| `blocks.vad.settings.short_segment_merge_ms` | 进程内热更 |  |
| `blocks.vad.settings.smart_turn` | 自动重启生效 | analyzer 构造期创建 |
| `blocks.vad.settings.smart_turn_model_path` | 自动重启生效 |  |
| `blocks.vad.settings.speculative_reopen_ms` | 进程内热更 | 含派生字段重算 |
| `blocks.vad.settings.thresh` | 进程内热更 |  |
| `blocks.vad.settings.unanswered_reopen_ms` | 进程内热更 | 含派生字段重算 |
| `blocks.vad.settings.vad_firered_model_dir` | 自动重启生效 |  |

### deployment（4 条）

| catalog 键 | 生效方式 | 备注 |
| --- | --- | --- |
| `deployment.external_console.allocator_mode` | 自动重启生效 |  |
| `deployment.external_console.console_lb_mode` | 自动重启生效 |  |
| `deployment.external_console.instances_seed_path` | 自动重启生效 |  |
| `deployment.external_console.speech_to_speech_url` | 自动重启生效 |  |

### evals（11 条）

| catalog 键 | 生效方式 | 备注 |
| --- | --- | --- |
| `evals.big_bench_audio.api_key` | 自动重启生效 |  |
| `evals.big_bench_audio.eval_args` | 自动重启生效 |  |
| `evals.big_bench_audio.job_id` | 自动重启生效 |  |
| `evals.big_bench_audio.label` | 自动重启生效 |  |
| `evals.big_bench_audio.llm_base_url` | 自动重启生效 |  |
| `evals.big_bench_audio.llm_model` | 自动重启生效 |  |
| `evals.big_bench_audio.push_to_hub` | 自动重启生效 |  |
| `evals.big_bench_audio.report_dir` | 自动重启生效 |  |
| `evals.big_bench_audio.serve_args` | 自动重启生效 |  |
| `evals.big_bench_audio.source_revision` | 自动重启生效 |  |
| `evals.big_bench_audio.subset` | 自动重启生效 |  |

### integrations（39 条）

| catalog 键 | 生效方式 | 备注 |
| --- | --- | --- |
| `integrations.callback.console_config_url` | 自动重启生效 |  |
| `integrations.callback.java_base` | 自动重启生效 |  |
| `integrations.callback.meeting_internal_token` | 自动重启生效 |  |
| `integrations.callback.meeting_tenant_id` | 自动重启生效 |  |
| `integrations.internal.admin_token` | 自动重启生效 |  |
| `integrations.internal.token` | 自动重启生效 |  |
| `integrations.observability.duplex_kv_bridge_url` | 自动重启生效 |  |
| `integrations.observability.metrics_log` | 自动重启生效 |  |
| `integrations.observability.metrics_log_backups` | 自动重启生效 |  |
| `integrations.observability.metrics_log_max_bytes` | 自动重启生效 |  |
| `integrations.paths.qwen3_tts_model_path` | 自动重启生效 |  |
| `integrations.paths.qwen3_tts_repo` | 自动重启生效 |  |
| `integrations.paths.silero_vad_repo_path` | 自动重启生效 |  |
| `integrations.providers.anthropic_api_key` | 自动重启生效 |  |
| `integrations.providers.audio_llm_api_key` | 自动重启生效 |  |
| `integrations.providers.dashscope_api_key` | 自动重启生效 |  |
| `integrations.providers.drama3_api_key` | 自动重启生效 |  |
| `integrations.providers.hf_token` | 自动重启生效 |  |
| `integrations.providers.minimax_api_key` | 自动重启生效 |  |
| `integrations.providers.openai_api_key` | 自动重启生效 |  |
| `integrations.ser.api_key` | 自动重启生效 |  |
| `integrations.ser.base_url` | 自动重启生效 |  |
| `integrations.ser.max_inflight` | 自动重启生效 |  |
| `integrations.ser.min_confidence` | 自动重启生效 |  |
| `integrations.ser.min_margin` | 自动重启生效 |  |
| `integrations.ser.provider` | 自动重启生效 |  |
| `integrations.ser.silence_rms_floor` | 自动重启生效 |  |
| `integrations.ser.timeout_ms` | 自动重启生效 |  |
| `integrations.ser.wait_timeout_s` | 自动重启生效 |  |
| `integrations.voiceprint.api_key` | 自动重启生效 |  |
| `integrations.voiceprint.device` | 自动重启生效 |  |
| `integrations.voiceprint.encoder_dir` | 自动重启生效 |  |
| `integrations.voiceprint.infer_timeout_ms` | 自动重启生效 |  |
| `integrations.voiceprint.max_audio_ms` | 自动重启生效 |  |
| `integrations.voiceprint.max_bytes` | 自动重启生效 |  |
| `integrations.voiceprint.max_concurrency` | 自动重启生效 |  |
| `integrations.voiceprint.min_speech_ms` | 自动重启生效 |  |
| `integrations.voiceprint.model` | 自动重启生效 |  |
| `integrations.voiceprint.queue_capacity` | 自动重启生效 |  |

### pipelines（12 条）

| catalog 键 | 生效方式 | 备注 |
| --- | --- | --- |
| `pipelines.prod.num_pipelines` | 自动重启生效 |  |
| `pipelines.prod.options.diarization` | 自动重启生效 |  |
| `pipelines.prod.options.diarization_dtype` | 自动重启生效 |  |
| `pipelines.prod.options.diarization_model_name` | 自动重启生效 |  |
| `pipelines.prod.options.enable_live_transcription` | 自动重启生效 |  |
| `pipelines.prod.options.enable_visemes` | 自动重启生效 |  |
| `pipelines.prod.options.stv_device` | 自动重启生效 |  |
| `pipelines.prod.options.stv_model_name` | 自动重启生效 |  |
| `pipelines.prod.stages.llm` | 自动重启生效 |  |
| `pipelines.prod.stages.stt` | 自动重启生效 |  |
| `pipelines.prod.stages.tts` | 自动重启生效 |  |
| `pipelines.prod.stages.vad` | 自动重启生效 |  |

### runtime（48 条）

| catalog 键 | 生效方式 | 备注 |
| --- | --- | --- |
| `runtime.agent.console_url` | 自动重启生效 |  |
| `runtime.agent.declaration_file` | 自动重启生效 |  |
| `runtime.agent.deployment_manifest` | 自动重启生效 |  |
| `runtime.agent.enabled` | 自动重启生效 |  |
| `runtime.agent.heartbeat_s` | 自动重启生效 |  |
| `runtime.agent.log_max_lines` | 自动重启生效 |  |
| `runtime.agent.machine_id` | 自动重启生效 |  |
| `runtime.agent.pipeline_host` | 自动重启生效 |  |
| `runtime.agent.pipeline_log` | 自动重启生效 |  |
| `runtime.agent.pipeline_port` | 自动重启生效 |  |
| `runtime.agent.register_code` | 自动重启生效 |  |
| `runtime.agent.supervisor_program` | 自动重启生效 |  |
| `runtime.agent.supervisor_socket` | 自动重启生效 |  |
| `runtime.agent.target_env` | 自动重启生效 |  |
| `runtime.agent.target_yaml` | 自动重启生效 |  |
| `runtime.agent.token_file` | 自动重启生效 |  |
| `runtime.instance.id` | 自动重启生效 |  |
| `runtime.livekit_worker.agent_name` | 自动重启生效 |  |
| `runtime.livekit_worker.api_key` | 自动重启生效 |  |
| `runtime.livekit_worker.api_secret` | 自动重启生效 |  |
| `runtime.livekit_worker.asr_base_url` | 自动重启生效 |  |
| `runtime.livekit_worker.asr_max_attempts` | 自动重启生效 |  |
| `runtime.livekit_worker.asr_max_segment_sec` | 自动重启生效 |  |
| `runtime.livekit_worker.asr_mode` | 自动重启生效 |  |
| `runtime.livekit_worker.diarization_base_url` | 自动重启生效 |  |
| `runtime.livekit_worker.diarization_max_subsegments` | 自动重启生效 |  |
| `runtime.livekit_worker.diarization_min_sub_sec` | 自动重启生效 |  |
| `runtime.livekit_worker.diarization_timeout_sec` | 自动重启生效 |  |
| `runtime.livekit_worker.health_port` | 自动重启生效 |  |
| `runtime.livekit_worker.load_threshold` | 自动重启生效 |  |
| `runtime.livekit_worker.max_speech_sec` | 自动重启生效 |  |
| `runtime.livekit_worker.ser_gateway_base_url` | 自动重启生效 |  |
| `runtime.livekit_worker.ser_health_path` | 自动重启生效 |  |
| `runtime.livekit_worker.url` | 自动重启生效 |  |
| `runtime.livekit_worker.vad_min_silence_sec` | 自动重启生效 |  |
| `runtime.livekit_worker.vad_min_speech_sec` | 自动重启生效 |  |
| `runtime.livekit_worker.vad_prefix_padding_sec` | 自动重启生效 |  |
| `runtime.livekit_worker.voice_asr_model` | 自动重启生效 |  |
| `runtime.livekit_worker.voice_gateway_base_url` | 自动重启生效 |  |
| `runtime.process_env.hf_hub_offline` | 容器重建（未覆盖） | import 期投影 env |
| `runtime.process_env.nltk_data` | 容器重建（未覆盖） | import 期路径投影 |
| `runtime.process_env.parakeet_cuda_graphs` | 容器重建（未覆盖） | import 期投影 env |
| `runtime.process_env.pytorch_cuda_alloc_conf` | 容器重建（未覆盖） | import 期投影 env |
| `runtime.process_env.tokenizers_parallelism` | 容器重建（未覆盖） | import 期投影 env |
| `runtime.process_env.transformers_offline` | 容器重建（未覆盖） | import 期投影 env |
| `runtime.server.host` | 自动重启生效 | 重启窗口期连接可自愈 |
| `runtime.server.ice_servers` | 自动重启生效 |  |
| `runtime.server.port` | 自动重启生效 | 重启窗口期连接可自愈 |


## 未覆盖项（6 条）与原因

| 参数 | 原因 |
| --- | --- |
| `runtime.process_env.hf_hub_offline` | import 期读 `os.environ`，YAML 落盘与进程重启都无法投影到运行时环境 | 
| `runtime.process_env.nltk_data` | import 期读 `os.environ`，YAML 落盘与进程重启都无法投影到运行时环境 | 
| `runtime.process_env.parakeet_cuda_graphs` | import 期读 `os.environ`，YAML 落盘与进程重启都无法投影到运行时环境 | 
| `runtime.process_env.pytorch_cuda_alloc_conf` | import 期读 `os.environ`，YAML 落盘与进程重启都无法投影到运行时环境 | 
| `runtime.process_env.tokenizers_parallelism` | import 期读 `os.environ`，YAML 落盘与进程重启都无法投影到运行时环境 | 
| `runtime.process_env.transformers_offline` | import 期读 `os.environ`，YAML 落盘与进程重启都无法投影到运行时环境 | 

## 已知注意事项

- `blocks.llm.settings.model_name / api_key / base_url / blocks.stt.settings.stt_model_name`：
  仅远程 openai 兼容后端（responses-api / chat-completions / openai 系）为 hot——
  `apply_config_update` 会重建 client；本地后端（transformers/mlx-lm 等）metadata
  `hot_reloadable=False`，实际按 restart 生效（agent 侧 P0 patch 会回执
  `failed`，随后随 restart 桶重启生效）。
- `blocks.llm.settings.init_chat_prompt`：handler 构造期用默认值生成初始对话快照，
  热更只影响**新会话**的 prompt 组装，已存会话历史不回溯。
- `blocks.vad.settings.min_speech_ms / speculative_reopen_ms`：热更时重算派生字段
  （`min_speech_continuation_ms` / `unanswered_reopen_ms` 下限），与 setup 语义一致。
- `blocks.vad.settings.smart_turn`：analyzer 在 setup 构造期创建，标注 restart；
  热更请求会回执 `handler_rejected`。
- model_reload（asr/llm/tts 模块原地重建）**复用内存配置、不重读 YAML**，故
  catalog 分级不使用 reload 级；模型类参数统一走 restart（重启重读新 YAML）。
  若未来需要「不重启换模型」，需先给 StageRebuilder 增加重读 YAML 重建 selection
  的能力，再把相关键升级为 reload。
- 混批分段并行：一批改动同时含 hot 与 restart 键时，agent 先下发 hot 桶
  （立即生效），再执行 restart 重启（新 YAML 已含 hot 键新值，语义一致），
  不再出现旧版「含 start 键就跳过全部 hot 下发」的整批静默跳过。

## 三方一致性

catalog v3（effect 单一真源）× dataclass metadata（hot_reloadable/min/max）
× param_schema.json（default/choices）三方由 `scripts/gen_param_effects.py` 生成期校对：
跨后端类型冲突报错、hot 键缺运行时 apply 路径报错。已知设计性差异（不视为漂移）：
各后端支持的 device/language 选项不同（qwen3 的 tts_device 含 mlx、kitten 仅 cpu 等），
per-backend 取值范围完整保留在 `param_effects.BACKEND_FIELD_SPECS` 供端点精确校验。
