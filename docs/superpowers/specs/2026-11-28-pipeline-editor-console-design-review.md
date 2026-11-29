# Pipeline 编辑控制台设计方案：评审报告

> 评审对象：`docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md` 的初版（qwen3.8-flash 生成）。
> 评审方法：逐条对照引擎源码（`src/speech_to_speech/`）与 console 源码（`console/backend`、`console/frontend`）核实。
> 状态：**已确认并合并**。6 项决策确认后，优化方案已合并进原设计文件，以该文件为准；
> 本文只保留评审报告（问题清单与证据），不再包含设计方案。
> 约定：文中"原方案 §x"指初版设计的章节，与现行设计文件的章节号不对应；代码证据写成 `文件:行号`，
> 行号为评审当时的快照。

### 1. 结论

原方案的**方向和骨架是对的**：固定主干 + 可插挂接节点（不做任意 DAG）、spec 单一事实源、节点身份贯穿、`impl`/`contexts` 抽象、发布复用现有版本链、观测与数据面隔离。这些都应保留。

问题集中在三类：

| 类别 | 数量 | 性质 |
|---|---|---|
| 现状梳理与代码不符 | 10 | 会导致拓扑投影错误、方案无法按描述实现 |
| 逻辑漏洞与内部矛盾 | 14 | 含冗余事实源、数据模型丢字段、观测数据源不存在 |
| 可扩展性 / 体验 / 工程风险 | 7 | 多实例、时钟对齐、热路径成本、i18n 等 |

其中 6 项必须在动工前修正，否则会造成返工或线上行为变化：

1. **STV 口型被误判为旁路节点**，实际是主干内联 handler（F1）。
2. **`blocks` 改名 `nodes` 会波及草稿/目录/审计/agent 同步的全部点路径寻址**，"约 100 行映射"严重低估（L3）。
3. **节点目录放在 console 才读的文档 YAML 里，引擎装配器却要依赖它**（F9）。
4. **草稿表结构不存在**，且与"每 profile 一个补丁草稿"的既有决策冲突（F5）。
5. **泳道图声称的若干事件没有数据源**，`_times` 也算不出滑窗分位数（F7、F8）。
6. **v2 示例丢失 `models`、`runtime.server/client` 等字段的落点**（L2）。

---

### 2. 核心优势与可复用设计点

| # | 设计点 | 为什么合理 | 优化方案中的处置 |
|---|---|---|---|
| S1 | 固定主干 `vad→(stt\|audio_input)→llm→tts` + 挂接节点，不做任意 DAG | 与引擎实际可执行能力对齐；全双工时序可校验；画布表达力 ⊆ 引擎能力 | **保留** |
| S2 | spec 是单一事实源，不存画布坐标 | 避免坐标漂移产生假 diff 污染版本链 | **保留**，补充确定性布局规则 |
| S3 | `node_id` 贯穿 spec → handler → 事件 → 观测帧 | 现状事件只有 turn_id/rev，无法按节点归因 | **保留** |
| S4 | `impl` 四形态 + `contexts` 声明式注入 | 把 `HandlerContext` 的固定字段注入变成可校验接口；打断/轮次语义不再是私有约定 | **保留**，目录改放引擎代码 |
| S5 | 校验权在引擎，console 不复制规则；结构化路径回显到节点/字段 | 防止校验与加载两套规则漂移 | **保留**，改为三模式并带版本标识 |
| S6 | 发布复用 draft→validate→publish→重启版本链，etag 防回写，diff 预览后确认 | 针对历史上平台渲染版覆盖手工项的事故 | **保留** |
| S7 | 观测与数据面隔离：独立内网端点、非阻塞镜像、满则丢弃并计数 | 观测不能拖慢实时音频 | **保留**，修正"零开销"表述 |
| S8 | 泳道图只投影既有事件词汇，不重绘状态机；回放与实时共用渲染组件 | 降低引擎风险 | **保留**，补齐缺失的数据源 |
| S9 | 单步调试分级：A 档纯前端回放，不做进程内真断点 | 进程内断点在全双工场景下结果不可信 | **保留** |
| S10 | mock run 验证拓扑而非模型；用独立 `pipeline_index` 隔离 | 定位准确 | **保留**，改走子进程 |
| S11 | 视频能力先定契约、占位后实装；占位转实装只换 `impl` 值 | spec 与画布零迁移 | **保留**，修正锚点与能力归属 |
| S12 | 前端 viewmodel 纯函数层 + vitest；画布交互靠浏览器验收 | 与现有 `*.viewmodel.spec.ts` 约定一致 | **保留** |
| S13 | 行为保持重构：先让 v1 归约路径跑通全部测试再切新装配 | P0 最大风险的正确缓解方式 | **保留**，并拆成独立里程碑 |
| S14 | 风险表与取舍声明明确 | 便于评审 | **保留** |

---

### 3. 问题清单

严重度：**P0** = 动工前必须修正；**P1** = 影响正确性或可维护性；**P2** = 改进项。

#### 3.1 现状梳理与代码不符

**F1（P0）STV 口型是主干内联 handler，不是旁路 sidecar**

- 证据：[s2s_pipeline.py:596](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/s2s_pipeline.py#L596) `tts_output_queue = Queue() if module_kwargs.enable_visemes else send_audio_chunks_queue`；[s2s_pipeline.py:606-621](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/s2s_pipeline.py#L606-L621) 把 `Wav2Vec2STVHandler` 以 `queue_in=tts_output_queue, queue_out=send_audio_chunks_queue` 串在 TTS 与发送循环之间；[w2v_stv_handler.py:31](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/STV/w2v_stv_handler.py#L31) 类型为 `BaseHandler[AudioOutItem, AudioOutItem]`。
- 原方案：§1.2 称 STV"不进主链"；§4.2/§4.3 定义 `lipsync: impl: sidecar_sink, anchors: [tts.post], failure: disable_node`。
- 影响：画布把它画成挂接节点，实际每个音频块都经过它（多一次线程切换，内部还有 0.5 s 缓冲）。按图装配若照 sidecar 装配，会改变音频路径的延迟与行为。`disable_node` 也与现状不符：现状模型缺失时 `skip=True`，但线程仍在链上透传。

**F2（P1）VLM / 图像输入不是空白**

- 证据：[backend_registry.py:343-351](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/backend_registry.py#L343-L351) `is_vlm` → `VisionLanguageModelHandler`；[language_model_arguments.py:52](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/arguments_classes/language_model_arguments.py#L52) `llm_is_vlm`；[LLM/chat.py:1288](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/LLM/chat.py#L1288) 与 [chat_completions_language_model.py:126](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/LLM/chat_completions_language_model.py#L126) 已处理 `input_image`；前端已有 [camera.ts](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/features/voice/tools/camera.ts) 与 [VoiceView.vue:234](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/VoiceView.vue#L234) 的快照链路。
- 原方案：§1.5 "无视频输入/帧抽取/VLM 节点"。
- 影响：P3 从零起步会重复建设；原方案另设 `vlm` 节点并称"替换/前置 llm 节点"，既与"固定主干"矛盾，也与现有 `llm_is_vlm`（backend 参数）冲突。

**F3（P1）视频占位节点锚点前后不一致**

- §3.1 `frame_extractor: attach: llm`；§4.2 目录 `anchors: [llm.pre]`；§7 P3 "VAD 锚点，on_speech_start 抽帧"。三处三个说法，契约无法固定。

**F4（P1）`resource_ledger` 被误读为显存估算表**

- 证据：[s2s_pipeline.py:452-623](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/s2s_pipeline.py#L452-L623) 中它是启动失败时用于回滚的已加载资源清单；catalog 里没有按 backend 的显存数据；console 现有显存预算是常数 `DEFAULT_PIPELINE_VRAM_GB = 4.6`（[validator_service.py:36](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/validator_service.py#L36)）。
- 原方案 §4.4："对 resource_ledger 选中 backend 求显存/依赖和"。该计算无法实现。

**F5（P0）草稿表结构不存在，且与既有决策冲突**

- 证据：[param_draft.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/param_draft.py) 只有 `profile(unique) / base_version / patch`，注释明确 "a patch, never a whole config"；[param_version.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/param_version.py) 存 `yaml_text` 整文件快照。没有 `content`、`kind` 列。
- 原方案 §3.5："spec 全文 JSON 存 `param_draft.content`（`kind='pipeline'`）"。
- 影响：`profile` 唯一约束下，画布草稿与 ParamsView 的补丁草稿会互相覆盖；"全文"与"补丁"两种语义混在一张表。

**F6（P1）校验现状误判，且会回退现有保证**

- 证据：[validator_service.py:58-69](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/validator_service.py#L58-L69) 与 [:340-372](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/validator_service.py#L340-L372) 显示 console 已在进程内导入 `speech_to_speech.config` 做运行时校验（runtime / structural 双模式），并且会解析 `{env: NAME}`（合并渲染后的 `.env`），在发布前暴露缺失变量。
- 原方案：(a) 把"引擎侧校验"当作新增收益，形成第三条校验路径；(b) §3.4 "`{env:NAME}` 只查语法不查值"是现有保证的回退。
- 附带发现：console 的结构校验与引擎已经漂移——引擎允许顶层 `models:`（[config.py:450](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/config.py#L450)），console `TOP_LEVEL_KEYS` 不允许（[validator_service.py:31](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/validator_service.py#L31)）。原方案未处理，v2 会放大。

**F7（P0）泳道图声称的若干事件没有数据源**

- 证据：[pipeline/events.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/pipeline/events.py) 的事件类型只有 `speech_started/stopped`、`partial_transcription`、`transcription_completed/failed`、`audio_input_completed`、`assistant_text`、`assistant_tool_call_ready`、`token_usage`、`assistant_response_done`、`response_generation_done`、`response_failed`。没有 `speech_reopen`（只有 `SpeechStartedEvent.reopened` 布尔位）、cancel、barge-in、stale 丢弃、`llm_first_token`、`tts_first_audio`。`llm_ttft_s` 也不进 metadata（[turn_latency.py:234-262](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/pipeline/turn_latency.py#L234-L262)）。
- stale 丢弃发生在 handler 内部的 `should_process_input`（[baseHandler.py:74-99](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/baseHandler.py#L74-L99)），到不了 `dispatch_pipeline_event` 入口。原方案"在 dispatch 入口挂观察者"看不到 `cancel_gen` 丢弃，§5.2 示意图里的"tts 残留音频丢弃"无法由所述数据源得到。
- 原方案 §5.2："数据源为现有事件流 + TURN_LATENCY metadata，无需新埋点"。不成立。

**F8（P0）观测成本自相矛盾，`_times` 不支持所述计算**

- 证据：[baseHandler.py:66](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/baseHandler.py#L66) 与 [:217](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/baseHandler.py#L217)：`_times` 是无界 `list`，只在 emit 输出时追加耗时，没有时间戳，长期运行会持续增长。[:229-230](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/baseHandler.py#L229-L230)：`process()` 异常被 `log_exception` 吞掉，既无计数也无事件。
- 原方案 §6.1 一边说"能不改热路径就不改""零 per-item 开销"，一边要 `p50/p95(滑窗)` 和 `error_count`。两者都不能由现有数据得到。

**F9（P0）节点目录放错了位置**

- 证据：`docs/parameter-catalog.yaml` 只被 console 读取（[catalog_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/catalog_service.py)，容器路径 `/app/catalog/`），引擎 `src/` 不读它。该文件是生成物（头部 `generated_from`），CI 有 schema 漂移测试（`test_catalog_schema_drift.py`、`test_catalog_extra_fields.py`）。
- 原方案 §4.1/§4.2：把 `impl / ports / contexts / failure` 写进该 YAML，装配器据此装配。
- 影响：引擎运行时依赖 console 镜像里的文档文件；`impl`、`contexts` 本质是代码事实，不该放文档。

**F10（P2）配置路径与 `.env` 耦合未覆盖**

- 证据：不存在 `config/prod.yaml`；实际是 `config/<profile>/prod.yaml` + `<profile>.env`（如 [config/split-2b/prod.yaml](file:///d:/work/qwen-audio-agent/speech-to-speech-src/config/split-2b/prod.yaml)；[publish_flow_service.py:48-59](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/publish_flow_service.py#L48-L59)）。`stage: env` 类参数渲染到 `.env`（[renderer_service.py:61-79](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/renderer_service.py#L61-L79)）。
- 原方案 v2 模型未提 `.env`，检视器里的 env 类参数没有落点。

#### 3.2 逻辑漏洞与内部矛盾

**L1（P1）`edges` 是冗余事实源**

§3.1："可省略；省略时自动推导；手动连线序列化后必须与默认推导一致，否则校验报冗余/冲突边"。一个只允许等于推导结果的人工可编辑字段，只可能产生假冲突，不会带来表达力。应从持久化中删除。

**L2（P0）v2 示例自身矛盾，且丢字段**

- 示例写 `pipelines.prod.spec.{num_pipelines, options}`，正文写"`pipelines.<id>.overrides` 可覆盖"，v1 实际是 `num_pipelines` / `options` 直接在 pipeline 下。三处不一致。
- 示例 `runtime: {}`，但 v1 的 `runtime.server / client / livekit_worker` 与进程级参数（`log_level` 等）在 v2 中没有落点。
- v1 允许的顶层 `models:`（模型卡 `repo_id` / `default_load_params` 覆盖）在 v2 中完全消失。按原方案迁移即丢配置。

**L3（P0）`blocks` 改名 `nodes` 的影响面被严重低估**

- v1 中 block 可被多个 pipeline 共享（[layout_service.py:95](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/layout_service.py#L95)），改成每 pipeline 一份 `nodes` 后共享语义丢失。
- 草稿补丁键、布局定位、目录、审计 diff、agent 配置同步全部以 `blocks.<id>.settings.<param>` 点路径寻址：[layout_service.py:52-89](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/layout_service.py#L52-L89)、[agent/config_sync.py:70-81](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/agent/config_sync.py#L70-L81)。
- 原方案称"纯映射，约 100 行"。实际要同步改动上述全部模块及其测试。

**L4（P1）失败策略混合了启动期与运行期**

`abort_pipeline`（依赖缺失即启动失败）是启动期语义，`drop_turn` 是运行期语义，不在一个维度。并且没有定义主干节点在运行期失败时谁来收尾 response——现状是 `process()` 异常后条目被吞，response 可能悬挂。

**L5（P1）占位节点被启用时会静默跳过**

§4.3 "装配时跳过并标灰"，但没有"启用未实装节点 → 校验失败"的规则。用户打开开关后以为视频已生效。

**L6（P1）校验权威与版本偏斜**

`/internal/validate` 在目标实例进程内执行是正确方向，但实例未启动、多实例版本不一致、console 镜像内包版本不同的情况没有降级策略，结果里也没有引擎版本标识。

**L7（P2）吸附槽位布局不确定**

多个旁路节点吸附同一锚点时的上下分布与排序没有规则，同一 spec 在不同浏览器可能布局不同。应提供确定性布局函数。

**L8（P1）发布 = 重启，但未处理在途会话与生效方式**

catalog 的 `effect` 取值是 `startup / hot / both`。原方案徽标写"启动生效 / 会话热更 / 需重启 / 有风险"："需重启"不是 catalog 值，且与"启动生效"重复。也没有把热更参数与现有的免重启应用流程（[hot_update_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/hot_update_service.py) → `/internal/sessions/update`）接起来，发布清单里没有在途会话提示。

**L9（P1）运行态三方漂移缺失**

草稿、已发布版本、实际运行（手改文件、热更、模型重载之后）三者没有对账。`graph` 帧只有 `spec_version`，无法发现"文件被改了但没重启"。

**L10（P0）回放的时钟对齐缺少锚点**

`speech_stopped_at_s` 与 TURN_LATENCY 基于 `perf_counter()`（进程内单调钟），clip 是浏览器端采集的。原方案 §6.3 "单调时钟对齐到 clip 毫秒轴"没有锚点交换协议，无法实现。

**L11（P1）mock run 在 pipeline 进程内执行会干扰在线会话**

与实时音频会话争用 GIL 与线程，"不占真实会话槽"不能消除延迟干扰。mock unit 还共享全局 `get_model_monitor()`（[baseHandler.py:57](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/baseHandler.py#L57)），会污染模型监控指标。

**L12（P1）SSE 断线语义不完整**

"turn 帧带 seq，断线用存档回补"：存档写入 console DB 是异步的，重连窗口内的帧既不在 DB 也已丢失。缺 `Last-Event-ID` 重放、心跳、背压下的丢弃优先级。

**L13（P1）内部端点鉴权未统一**

现有模式是 `S2S_INTERNAL_TOKEN` fail-closed（[websocket_router.py:999-1011](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/api/openai_realtime/websocket_router.py#L999-L1011)）。原方案新增 4 个 `/internal/*` 端点加一个 B 档注入端点，只说"控制台专用 token"，没有复用现有模式，也没有对应现有的 operator / admin 权限划分。

**L14（P0）装配器重构范围低估**

`_build_handlers` 中存在大量隐式耦合，原方案 P0 未纳入：

- 属性回注：`vad.streaming_stt_sink`、`vad.diarization_worker`、`vad.transcription_window_samples`。
- 按列表位置取 handler：`tts_index = -2 if enable_visemes else -1`（[s2s_pipeline.py:736-745](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/s2s_pipeline.py#L736-L745)）。
- LiveKit local ASR 用 `isinstance` 扫描 handlers（[s2s_pipeline.py:875-879](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/s2s_pipeline.py#L875-L879)）。
- 模型重载用类名后缀定位 handler（[stage_rebuild.py:17-23](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/stage_rebuild.py#L17-L23)），并通过 `getattr(unit, "lm_processed_queue")` 取队列（[stage_rebuild.py:103-108](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/stage_rebuild.py#L103-L108)），而 `PipelineUnit` 并未声明这些字段（[pipeline_unit.py:116-147](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/api/openai_realtime/pipeline_unit.py#L116-L147)）。**需单测确认**：重载后的 handler 可能接到一个新建的空队列。

#### 3.3 可扩展性、体验与工程风险

**E1（P2）跨节点约束没有前置到画布**。如 diarization 要求 STT 存在、采样率与 VAD 一致（[s2s_pipeline.py:504-505](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/s2s_pipeline.py#L504-L505)）。目前只在引擎校验时报错，画布不禁用不兼容选项。

**E2（P2）后端切换时未识别字段一律"将丢弃"**。同名同类型字段可以自动保留。

**E3（P2）未提 i18n、键盘操作、窄屏降级**。console 有 zh-CN / en-US 双语约定；画布在窄屏不可用。

**E4（P1）多实例 / 多机场景缺失**。console 管理多实例，观测帧未带 `instance_id`，画布没有实例选择，发布目标是 profile 而不是实例。

**E5（P2）回放数据无保留策略与隐私开关**。`pipeline_turn_event` 没有量级估算、TTL；payload 含转写文本，应沿用 `log_transcripts` 的门控。

**E6（P2）P0 把引擎重构、配置迁移、编辑器、发布闭环捆在一个里程碑**。风险集中，任何一个环节出问题都会阻塞整条链。

**E7（P2）未覆盖其他接入端**。LiveKit worker（local ASR 直接复用 STT handler）、嵌入式 agent、本地音频客户端都绕过 RealtimeService，直接依赖 `unit.handlers` 的列表结构。

---

## 确认结果

| # | 决策 | 结果 | 落在设计文件的位置 |
|---|---|---|---|
| 1 | D1 v2 改为"v1 + `nodes:`"的增量扩展 | 确认 | §0、§3 |
| 2 | D4 草稿用新表 `pipeline_draft` | 确认 | §3.5、§8.4 |
| 3 | D11 不设独立 `vlm` 节点，视觉作为 llm backend 能力位 | 确认 | §4.2 |
| 4 | D8 干跑改走子进程 | 确认 | §6.5 |
| 5 | 泳道图钩子 | 全部在 M5 交付；`drop_stale` / `node_error` 计数器随 M0 落地 | §6.1、§6.3 |
| 6 | emotion / voiceprint | 首期不进节点目录，待核实挂接关系后再评估 | §4.2、§17 |

设计正文见 `2026-11-28-pipeline-editor-console-design.md`。

---

## 二轮评审（R1–R10，2026-11-28，针对已合并修订版）

一轮评审的 31 项问题（F1–F10、L1–L14、E1–E7）逐项核对均已正确落地，无回退。
二轮对修订版独立评审（核实 `baseHandler.py:201-230`、`publish_flow_service.py` 发布链、
`ResponseFailedEvent` 全部现有发射点），新发现 10 项残留问题，经用户确认全部修入设计文件
（见设计文件 §0.1 修订表）：

| # | 严重度 | 问题 | 修正落点 |
|---|---|---|---|
| R1 | P1 | 发布门禁三处矛盾：§10 离线禁发布 vs §5.4 仅 structural 禁发布；现有发布链的重启步骤正是拉起离线实例的手段，离线禁发布回退现有能力 | 设计 §5.4、§10：structural 禁发布，runtime（含离线）允许发布并标注版本偏斜 |
| R2 | P1 | `fail_turn` 缺实现契约：基类无法从泛型 InT 提取 response 身份；失败事件进 `queue_out` 违反下游类型（如 VAD 下游期望 VADAudio）；运行期强制未归属里程碑 | 设计 §4.4：`response_context_for()` 钩子 + 失败事件走 `text_output_queue` 旁路；v1 保持现状、v2 启用强制归 M1，eval 覆盖 |
| R3 | P1 | `pipeline_draft` 只有 base_version，拦不住草稿对草稿的并发覆盖 | 设计 §8.1/§8.4：`revision` 列 + `draft_revision` 不匹配 409 |
| R4 | P1 | 双草稿并存"发布前必须处理"的动作未定义，可能漏应用/双重应用补丁 | 设计 §9.1：进入画布弹窗合并（原子清空 param_draft 记审计）或丢弃；两渲染路径共用 key 规范化 |
| R5 | P1 | 视频锚点混淆触发源与数据源（frame_extractor 锚 vad.post 但输入是客户端视频）；挂接节点之间的边（frame_extractor→vision_captioner）在 attach 模型中无法表达 | 设计 §3.2/§4.2：NodeSpec 增 `data_in`（anchor_tap/client_track/<node_id>），M1 冻结语义 |
| R6 | P2 | 干跑传输口径不一致（console 临时文件 split 部署下引擎不可见）；供数回放 clip 传输未定义 | 设计 §6.5/§8.2：引擎收 yaml_text 自写临时文件；clip 经 `clip_audio_b64` 传入，8 MB 上限 |
| R7 | P2 | 时钟锚点 client_t0 只有 console 会话上报，外部客户端无法音画对齐 | 设计 §6.4：外部会话仅事件轴回放 |
| R8 | P2 | 三方 spec_hash 对账把热更/模型重载的合法分歧误报为漂移 | 设计 §6.2/§9.2：`expected_divergence`（原因+审计引用），徽标与告警区分 |
| R9 | P2 | 引擎重启 seq 归零、重放缓冲清空，Last-Event-ID 跨重启语义歧义 | 设计 §6.2：`boot_id`，重放仅同 boot 内有效 |
| R10 | P2 | 存量 block 键可能不匹配 node_id 正则，lift_v1_to_v2 卡死 | 设计 §3.3：lift 校验键名，不合规给改名预览（含 stages 引用同步） |

二轮结论：方案达到可进入实现计划的质量；R1–R10 修入后无已知 P0/P1 残留。
