# `config/local/prod.yaml` / `prod.env` 与 console 配置、数据库表映射（2026-12-03）

## 0. 结论

- `src/speech_to_speech` 的参数真源是 `arguments_classes/*.py` 的 dataclass 默认值 + `backend_registry.py` / `model_registry.py`；磁盘上的 `config/local/prod.yaml`、`config/local/prod.env` 是运行时输入。
- console 的**参数元数据真源**是 `docs/parameter-catalog.yaml`：`parameters` 段对应 pipeline 的 YAML/环境参数，`console_parameters` 段对应 console 自身开关。
- **目前能真正写到机器并生效的只有一条链路**：catalog 键 → `cfg_machine_draft` → `agent_config_service.render_target` → `cfg_agent_config_version` → agent `config_sync` 原子替换目标 YAML → 按 `agent.yaml effects` 分流（hot/start/container）→ `cfg_machine_value` 回报 + ack。
- 新层级「机器 → pipeline → backend → 模型 → 服务」的编辑数据落在 `pipe_pipeline` / `pipe_pipeline_model` / `pipe_pipeline_service` / `mdl_backend` / `mdl_card`，但**尚无一笔下发给 agent**，当前只用于展示、推荐值与漂移比对。
- `prod.env` 里大量服务开关（`VOICEPRINT_*` / `SER_*` / `LIVEKIT_*` / `S2S_AGENT_*` / `S2S_INTERNAL_TOKEN` / `LLM_API_KEY`）**没有任何 catalog 条目，也没有数据库表**，只能改文件并重启。

> 表名说明：代码注释与旧文档常写 `param_config`、`param_machine_config`、`param_template`、`param_front_setting`，实际 SQL 表名分别是 `cfg_config`、`cfg_machine_value` / `cfg_machine_draft`、`cfg_template`、`cfg_front_setting`。

## 1. 数据流总览

```
代码默认值  arguments_classes/*.py、backend_registry、model_registry
     ↓ 提供 schema / 默认值（展示用）
磁盘真源    config/local/prod.yaml  ←→  {env: NAME}  ←→  config/local/prod.env
     ↑ 基线读取                              ↑ 不可由 console 覆写（见 §4）
     ↓
console 元数据  docs/parameter-catalog.yaml（parameters / console_parameters）
     ↓ catalog key = <stage>.<name>，layout_service.locate 决定 YAML 路径
     ↓
数据库：
    ① 机器参数三态   cfg_machine_draft（待下发）/ cfg_machine_value（实测）/ cfg_agent_config_version（下发全文）
    ② 管线编辑态     pipe_pipeline.document + patch、pipe_pipeline_model.params、pipe_pipeline_service.params
    ③ 模型/schema    mdl_backend.param_schema、mdl_card.default_load_params
    ④ 服务快照       mdl_service、mdl_deployment.startup_params（agent 上报，只读）
    ⑤ console 自身   cfg_config（DB 优先于 env）、cfg_front_setting（会话热更）、cfg_template（旧模板，仅 CRUD）
     ↓ POST /api/v1/machines/{id}/deploy
agent 拉 YAML → 原子写 S2S_AGENT_TARGET_YAML → effects 分流 → report / ack
```

## 2. 数据库表与职责

| 表 | 存储内容 | 主要接口 / 模块 |
|---|---|---|
| `cfg_machine_draft` | 机器级待下发参数：`machine_id + param_key + value`（字符串） | `PUT/GET/DELETE /api/v1/machines/{id}/draft`，`cfg_machine_config_service.put_draft` |
| `cfg_machine_value` | agent 上报的**实际生效值**，漂移判定依据 | `agent_config_service.report_values` |
| `cfg_agent_config_version` | 下发 YAML 全文快照，`yaml_hash` 带 `ack:` 前缀表示确认成功；每机保留最近 5 版 | `render_target` / `pull` / `ack`，`POST /machines/{id}/deploy` |
| `pipe_pipeline` | 每 profile 一行的管线文档（`document`）+ 扁平补丁（`patch`）；`is_template=true` 为模板行 | `GET/PUT /pipeline/{profile}/draft`、`/pipeline/templates/*` |
| `pipe_pipeline_model` | 阶段块 ↔ 模型卡绑定；`params` 是 `document.blocks[bid].settings` 的镜像，`recommended` 为推荐快照 | `PUT /pipeline/templates/{id}/bindings/models/{block}` |
| `pipe_pipeline_service` | target(`@process`/block/node) ↔ 注册服务；`params` 是服务启动参数，**独立于文档、不触发 revision** | `PUT /pipeline/templates/{id}/bindings/services/{target}` |
| `mdl_backend` / `mdl_card` | 后端 `param_schema`（字段/类型/默认/choices）、模型卡 `default_load_params`、`min_vram_gb` | `pipe_binding_service._backend_fields` / `_model_reco`，`/api/v1/models` |
| `mdl_service` / `mdl_deployment` | 服务登记与 agent 上报的启动参数快照（`startup_params`，**只读**） | `/api/v1/services`、`/api/v1/services/deployments` |
| `bas_machine` / `bas_cluster` | `profile`、`baseline_profile` —— 决定机器关联哪个管线、渲染哪个 profile | `agent_config_service.resolve_machine_profile`、`/api/v1/machines/relation` |
| `pipe_engine_snapshot` / `ops_workload` | agent 采集的运行图/目录与实际负载参数，用于 match/drift 判定 | `machine_relation_service` |
| `cfg_config` | console 自身配置，`config_key + value`；**DB 优先，env 仅播种/兜底** | `GET/PUT /api/v1/config`，`_store.ConfigStore` |
| `cfg_front_setting` | 全局会话热更字段（`instructions`、`turn_detection`、`transcription.language` 等） | `GET/PUT /api/v1/settings/front` → `hot_update_service` |
| `cfg_template` | 旧「纯参数模板」的 `fields_json` 快照；**全仓无 apply 消费者** | `/api/v1/templates`（即 `/console/templates` 页面） |
| `ops_audit` | 只记字段名不记值 | 各写接口 |

下表中用简写表示落库位置：

- **【机器参数】** = `cfg_machine_draft`（改）+ `cfg_machine_value`（实测）+ `cfg_agent_config_version`（下发全文）；编辑侧还有 `pipe_pipeline.document` / `pipe_pipeline_model.params`，schema/默认来自 `mdl_backend.param_schema` / `mdl_card.default_load_params`。
- **【console 自身】** = `cfg_config`（DB 优先于 env）。
- **【会话热更】** = `cfg_front_setting`（有白名单，见 §5）。
- **【无表】** = 只能改 `prod.env` 并重启。

## 3. `prod.yaml` 逐项映射

### 3.1 VAD（`blocks.vad`，backend=`firered`）

| YAML 路径（本地当前值） | 代码默认 | catalog key | console 落库 | 说明 |
|---|---|---|---|---|
| `vad_firered_model_dir` = `{env: S2S_VAD_FIRERED_MODEL_DIR}` | `None` | `vad.vad_firered_model_dir` | 【机器参数】 | 从 console 改会把 `{env:...}` 占位替换成字面量路径 |
| `min_silence_ms` = `500` | `64` | `vad.min_silence_ms` | 【机器参数】 | 见范例 1 |
| `thresh` = `0.6` | `0.6` | `vad.thresh` | 【机器参数】 | |
| `min_speech_ms` = `250` | `384` | `vad.min_speech_ms` | 【机器参数】 | |
| `short_segment_merge_ms` = `800` | `0` | `vad.short_segment_merge_ms` | 【机器参数】 | |
| `speculative_reopen_ms` = `300` | `800` | `vad.speculative_reopen_ms` | 【机器参数】 | |
| `smart_turn` = `false` | `true` | `vad.smart_turn` | 【机器参数】 | |
| `smart_turn_model_path` = `cache/smart-turn-v3.2-cpu.onnx` | `None` | `vad.smart_turn_model_path` | 【机器参数】 | |
| `unanswered_reopen_ms` = `7000` | `7000` | `vad.unanswered_reopen_ms` | 【机器参数】 | |

### 3.2 STT（`blocks.stt`，backend=`sense-voice`）

| YAML 路径（本地当前值） | catalog key | console 落库 | 说明 |
|---|---|---|---|
| `sense_voice_stt_model_name` = `{env: S2S_SENSEVOICE_MODEL_DIR}` | **缺失** | 无（只能通过管线 JSON 编辑器写 `pipe_pipeline.document`，但不下发） | 目录只有 `qwen3_asr_*` 系列 |
| `sense_voice_stt_device` = `cuda` | **缺失** | 同上 | |
| `sense_voice_stt_language` = `zh` | **缺失** | 同上 | |

### 3.3 LLM（`blocks.llm`，backend=`chat-completions`）

| YAML 路径（本地当前值） | 代码默认 | catalog key | console 落库 | 说明 |
|---|---|---|---|---|
| `model_name` = `{env: GPUSTACK_MODEL}` | `Qwen/Qwen3.5-4B` | `llm.model_name` | 【机器参数】 | `mdl_card.model_names` 只做展示 |
| `responses_api_base_url` = `{env: GPUSTACK_BASE_URL}` | `None` | `llm.responses_api_base_url` | 【机器参数】* | *仅 `responses-api` 后端变体；`layout.block_for` 按 backend 过滤，当前块是 `chat-completions`，console patch 会被 refused |
| `responses_api_api_key` = `{env: GPUSTACK_API_KEY}` | `None` | `llm.responses_api_api_key` | 【机器参数】* | 同上；且密钥类不建议进表，只能改 env |
| `responses_api_stream` = `true` | `true` | `llm.responses_api_stream` | 【机器参数】* | 同上，仅 `responses-api` 变体 |
| `responses_api_reasoning_effort` = `""` | `None` / `none` | `llm.responses_api_reasoning_effort` | 【机器参数】 | 有 `chat-completions` 变体，可 patch |
| `stream_batch_sentences` = `1` | `3` | `llm.stream_batch_sentences` | 【机器参数】 | |
| `init_chat_role` = `system` | `system` | `llm.init_chat_role` | 【机器参数】 | |
| `init_chat_prompt` = 中文短提示词 | 英文默认 | `llm.init_chat_prompt` | 【机器参数】+【会话热更】 | 另见 `cfg_front_setting.init_chat_prompt` / `instructions`，两者 patch 同为 `instructions`，owner 优先 |
| `enable_lang_prompt` = `true` | `false` | `llm.enable_lang_prompt` | 【机器参数】 | |

### 3.4 TTS（`blocks.tts`，backend=`qwen3`）

| YAML 路径（本地当前值） | 代码默认 | catalog key | console 落库 |
|---|---|---|---|
| `qwen3_tts_model_name` = `{env: S2S_TTS_MODEL_DIR}` | `Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice` | `tts.qwen3_tts_model_name` | 【机器参数】 |
| `qwen3_tts_backend` = `torch` | `ggml` | `tts.qwen3_tts_backend` | 【机器参数】 |
| `qwen3_tts_device` = `cuda` | `cuda` | `tts.qwen3_tts_device` | 【机器参数】 |
| `qwen3_tts_language` = `auto` | `auto` | `tts.qwen3_tts_language` | 【机器参数】 |
| `qwen3_tts_non_streaming_mode` = `false` | `true` | `tts.qwen3_tts_non_streaming_mode` | 【机器参数】 |
| `qwen3_tts_streaming_chunk_size` = `4` | `None` | `tts.qwen3_tts_streaming_chunk_size` | 【机器参数】 |

### 3.5 管线与进程级（`pipelines.prod` / `runtime`）

| YAML 路径（本地当前值） | 代码默认 | catalog key | console 落库 | 说明 |
|---|---|---|---|---|
| `pipelines.prod.stages` | — | `runtime.stt` / `runtime.tts` / `runtime.llm_backend`（selector） | 【机器参数】 | 选择器指向 `blocks.<id>.backend` |
| `pipelines.prod.num_pipelines` = `1` | `1` | `runtime.num_pipelines` | 【机器参数】 | 推荐值由 `pipe_binding_service` 按显存预算推导 |
| `pipelines.prod.options.enable_live_transcription` = `false` | `true` | `runtime.enable_live_transcription` | 【机器参数】 | |
| `pipelines.prod.options.enable_visemes` = `false` | — | **缺失** | 无 | catalog 无 `viseme` 条目 |
| `pipelines.prod.options.stv_model_name` = `{env: S2S_STV_MODEL_DIR}` | — | **缺失** | 无 | |
| `pipelines.prod.options.stv_device` = `cpu` | — | **缺失** | 无 | |
| `pipelines.prod.options.diarization` = `false` | `false` | `runtime.diarization` | 【机器参数】 | |
| `pipelines.prod.options.diarization_model_name` = `cache/nemotron3-diarization` | `None` | `runtime.diarization_model_name` | 【机器参数】 | |
| `pipelines.prod.options.diarization_dtype` = `bfloat16` | `float32` | `runtime.diarization_dtype` | 【机器参数】 | |
| `runtime.server.host` = `0.0.0.0` | `127.0.0.1` | `server.host` | 【机器参数】 | |
| `runtime.server.port` = `8765` | `8765` | `server.port` | 【机器参数】 | 必须与 compose 端口映射一致 |
| `runtime.livekit_worker.enabled` = `true` | — | **缺失** | 无 | catalog 无 `livekit_*` 条目 |

## 4. `prod.env` 映射

### 4.1 console 自身开关（可在线改，落 `cfg_config`）

| `prod.env` 变量 | catalog key | 表 | 说明 |
|---|---|---|---|
| `CONSOLE_LB_MODE=proxy` | `console.lb_mode` | `cfg_config`（`config_key='console.lb_mode'`） | DB 优先于 env；见范例 2 |
| `ALLOCATOR_MODE=local` | `allocator.mode` | `cfg_config` | |
| `INSTANCES_SEED_PATH=/app/config/instances.yaml` | `allocator.seed_path` | `cfg_config` | |
| （未设置） | `allocator.queue_enabled` | `cfg_config` | env 名 `INSTANCE_QUEUE_ENABLED` |
| （未设置） | `console.session_record_enabled` | `cfg_config` | env 名 `SESSION_RECORD_ENABLED` |
| （未设置） | `console.voice_precompute_enabled` | `cfg_config` | env 名 `VOICE_PRECOMPUTE_ENABLED` |

接口：`GET /api/v1/config`（含 `source=db|env`）、`PUT /api/v1/config` `{"values": {"console.lb_mode": "off"}}`。DB 不可用时读路径静默回退 env，不阻断语音链路。

### 4.2 catalog 中登记为 `stage: env` 的变量（**当前 console 无法写入**）

`GPUSTACK_API_KEY`、`GPUSTACK_BASE_URL`、`GPUSTACK_MODEL`、`HF_HUB_OFFLINE`、`HF_HUB_ENABLE_PROGRESS_BARS` 等虽然在目录里有条目，但 `layout_service.UNREACHABLE` 明确返回「written to the .env file, not the YAML」；console 只展示，不落机器参数表。密钥类（`JWT_SECRET_KEY`、`S2S_*_TOKEN`、`S2S_INTERNAL_TOKEN`、`LLM_API_KEY`、`GPUSTACK_API_KEY`）按设计永不进 DB，只能改文件并重启。

### 4.3 完全不在 catalog / 无表的变量（只能改文件并重启）

`VOICEPRINT_ENABLED` / `VOICEPRINT_API_KEY` / `VOICEPRINT_MODEL` / `VOICEPRINT_MAX_AUDIO_MS` / `VOICEPRINT_*`、`SER_PROVIDER` / `SER_MIN_CONFIDENCE` / `SER_MIN_MARGIN` / `SER_ENABLED` / `SER_*`、`LIVEKIT_URL` / `LIVEKIT_API_KEY` / `LIVEKIT_API_SECRET` / `LIVEKIT_WORKER_ASR_MODE`、`S2S_AGENT_TARGET_YAML` / `S2S_AGENT_DECLARATION` / `S2S_AGENT_MACHINE_ID` / `S2S_AGENT_TOKEN_FILE` / `S2S_AGENT_AUTOSTART`、`S2S_INTERNAL_TOKEN`、`PYTORCH_CUDA_ALLOC_CONF`、`HF_HUB_OFFLINE`、`TRANSFORMERS_OFFLINE`、`TOKENIZERS_PARALLELISM`、`SPEECH_TO_SPEECH_URL`。

## 5. 范例 1：把 `vad.min_silence_ms` 从 500 改成 700

**起点**：`config/local/prod.yaml` 第 34 行 `min_silence_ms: 500`；代码默认 `src/speech_to_speech/arguments_classes/vad_arguments.py:34-35` 是 `64`；catalog 条目 `vad.min_silence_ms` default=64 / effect=startup / `source_ref: arguments_classes/vad_arguments.py:min_silence_ms`。

1. **console 写草稿**（机器 `localhost-dev-1`，profile 经 `bas_machine.profile → bas_cluster.baseline_profile → prod` 解析）：

   ```http
   PUT /api/v1/machines/localhost-dev-1/draft
   {"patch": {"vad.min_silence_ms": "700"}, "base_version": <当前版本>}
   ```

   落库：`cfg_machine_draft` 新增/更新一行 `(machine_id='localhost-dev-1', param_key='vad.min_silence_ms', value='700')`，并写 `ops_audit(action='machine.draft.set')`。

2. **下发**：

   ```http
   POST /api/v1/machines/localhost-dev-1/deploy
   {"mode": "push", "rows": ["vad.min_silence_ms"], "confirm_word": "localhost-dev-1"}
   ```

   `cfg_machine_config_service.deploy` → `agent_config_service.render_target`：读 `config/prod.yaml` 作基线，`layout.apply` 把值写到 `blocks.vad.settings.min_silence_ms = 700`，在 `cfg_agent_config_version` 插入 `(machine_id, config_version=N, yaml_text=<全文>, yaml_hash=sha256)`。

3. **agent 拉取并生效**：agent 带 `If-None-Match` 拉到 YAML → `apply_text_atomically` 原子覆盖 `S2S_AGENT_TARGET_YAML` → 读 `S2S_AGENT_DECLARATION` 的 `effects`：`hot` 走 `/internal/sessions/update`，`start` 走 supervisor 重启，`container` 只登记 → `report` 回写 `cfg_machine_value`，`ack` 给 `yaml_hash` 打 `ack:` 标记（失败则删版本行）。

4. **回查**：`GET /api/v1/machines/localhost-dev-1/relation?all_params=true` 返回该键的 `expected=700` / `actual` / `draft` / `state`（`clean|drift|pending|unknown`）与 `applyMode`。

**本机三个必须注意的断点**（来自 `config/local/prod.env` 与 `.run/agent.yaml`）：

- `S2S_AGENT_TARGET_YAML` 指向 `.run/agent-synced-prod.yaml`，**不是** `config/prod.yaml`；PyCharm 直跑的 pipeline 读的是后者，所以这条下发不会改变当前本地进程。要让平台接管，需先把 `enable_visemes` / `stv_*` / `sense_voice_stt_*` / `livekit_worker` 等补进 catalog，再把 target 改回 `config/prod.yaml`。
- `.run/agent.yaml` 没有 `effects:` 映射，`declared_effects()` 返回空 → 即使拉到 YAML 也不会重启或热更，`report` 的 `values` 为空。
- `pipe_pipeline.document` 里的 `blocks.vad.settings.min_silence_ms` 与机器草稿是两份数据；模板工作台改前者**不会**自动写进 `cfg_machine_draft`。

## 6. 范例 2：`CONSOLE_LB_MODE=proxy` 如何变成数据库里的值

1. 首次启动时，`_schema.py` 从 `console_parameters` 派生登记项 `console.lb_mode`（env 名 `CONSOLE_LB_MODE`，choices=`off|proxy`，effect=hot）；`ConfigStore` 把 env 值播种进 `cfg_config` 缺失键。
2. 落库形态：`cfg_config(config_key='console.lb_mode', value='proxy', restart_required=false)`。
3. 之后即使把 `prod.env` 改成 `off` 也不生效——读路径是 **DB 优先**，`source` 字段会返回 `db`。
4. 在线修改：

   ```http
   PUT /api/v1/config
   {"values": {"console.lb_mode": "off"}}
   ```

   `cfg_config_service.update` 校验类型/choices → 更新 `cfg_config` → 清进程内 2s TTL 缓存 → `ops_audit(action='cfg_config.update', fields=['console.lb_mode'])`；effect=hot 不需重启 console。

## 7. 已知断点与清理判断

1. **catalog 滞后**：`sense_voice_stt_*`、`enable_visemes`、`stv_*`、`livekit_worker.*` 没有条目；`llm.responses_api_*` 只有 `responses-api` 变体，而本地块是 `chat-completions`，console patch 会被 `layout.locate` 拒绝（`no 'llm' block with backend 'responses-api'`）。补齐 catalog 前，这些参数只能改 YAML 文件。
2. **层级编辑不下发**：`pipe_pipeline_model.params` / `pipe_pipeline_service.params` / `pipe_binding_service.GLOBALS` 只服务于模板工作台的展示与推荐；`PipelineRowDispatchModal` 的“下发”实际调用 `machineConfigApi.deploy`，走的仍是 catalog 链路。
3. **服务参数是只读快照**：`mdl_deployment.startup_params` 由 agent `refresh_model_deployments` 上报；console 侧无写路径。服务相关唯一热更是 `cfg_front_setting` → `sessions_update`，且 `audio.output.voice` 不在 `hot_update_service.WHITELIST` 中，会进 `notApplied`。
4. **旧模板页**：`/console/templates` → `cfg_template.fields_json` 只有 CRUD，没有 apply 消费者；`/settings` 的 `cfg_front_setting` 仍被真实链路依赖，不能一起删。
