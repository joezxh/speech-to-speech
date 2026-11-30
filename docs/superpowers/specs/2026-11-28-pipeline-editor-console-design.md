# Pipeline 编辑控制台设计（speech-to-speech）

> 状态：设计已确认（2026-11-28 评审修订，6 项决策已确认；同日二轮评审 R1–R10 已修入）。
> 范围：在现有 console（`console/backend` + `console/frontend`）中扩展 pipeline 可视化编辑、
> 校验、发布与观测能力；定义 PipelineSpec v2 数据模型与节点目录；规划 M0–M7 落地路径。
> 决策记录：控制台定位=扩展现有 console；拓扑能力=固定主干+可插挂接节点（非任意 DAG）；
> 视频能力=协议预留+占位节点（M7 实装）；观测深度=含回放/干跑/单步调试（分期交付）；
> 契约形态=schema\_version 2 单一事实源（增量扩展 v1）。
> 评审记录：问题清单与证据见 `2026-11-28-pipeline-editor-console-design-review.md`。

***

## 0. 评审修订记录

本版在初版基础上逐条对照引擎与 console 源码评审后修订。保留下来的内核：固定主干 +
挂接节点、spec 单一事实源且不存画布坐标、`node_id` 贯穿、`impl`/`contexts` 抽象、
校验权在引擎、发布复用现有版本链、观测与数据面隔离、泳道图只投影既有事件词汇、
单步调试分级、行为保持重构。

| #   | 初版                                               | 本版                                                                                             | 解决的问题                                                      |
| --- | ------------------------------------------------ | ---------------------------------------------------------------------------------------------- | ---------------------------------------------------------- |
| D1  | v2 把 `blocks` 重命名为 `nodes`，v1→v2 归一化             | v2 是 v1 的增量扩展：保留 `blocks`/`stages`/`runtime`/`models`，新增顶层 `nodes:`                            | 改名波及草稿、目录、审计、agent 同步的全部点路径；初版示例丢失 `models` 与 `runtime` 子项 |
| D2  | 节点目录写在 `parameter-catalog.yaml` 的 `nodes:` 段     | 节点目录放引擎代码，经 `/internal/catalog` 导出；catalog 只放展示元数据                                             | 该 YAML 只有 console 读取，引擎不读                                  |
| D3  | `edges` 可选持久化，须等于默认推导                            | `edges` 不持久化，恒由目录推导                                                                            | 只能等于推导结果的可编辑字段是冗余事实源                                       |
| D4  | spec 全文存 `param_draft.content`                   | 新表 `pipeline_draft` 存全文文档；发布仍落 `param_version`/`param_audit`                                   | `param_draft` 没有 `content`/`kind` 列，且每 profile 只有一个补丁草稿    |
| D5  | 校验只在 `/internal/validate`；`{env}` 只查语法           | 三模式：engine / runtime / structural；结果带 `engine_version`；`{env}` 保持发布前解析                         | console 已有进程内校验；初版会回退缺失变量的发布前检查                            |
| D6  | 失败三级 `abort_pipeline / drop_turn / disable_node` | 按生命周期分：启动期 `abort_startup / disable_node / pass_through`；运行期 `fail_turn / skip / pass_through` | 初版混合了启动期与运行期语义                                             |
| D7  | 占位节点启用时静默跳过                                      | 占位节点 `enabled: true` → 校验错误                                                                    | 用户以为能力已生效                                                  |
| D8  | 干跑在 pipeline 进程内跑 mock unit                      | 干跑走子进程，带硬超时                                                                                    | 避免与在线会话争用 GIL、污染全局模型监控                                     |
| D9  | "零 per-item 开销"的有界指标                             | 有界环形缓冲 + 计数器 + 显式钩子；热路径改动点逐项列出                                                                 | `_times` 是无界列表且无时间戳                                        |
| D10 | 控制台专用 token                                      | 复用 `S2S_INTERNAL_TOKEN` fail-closed；写端点默认关闭                                                    | 与现有内部端点模式一致                                                |
| D11 | 视频为独立 `vlm` 节点                                   | 视觉是 llm backend 的能力位；节点只保留 `frame_extractor` 与可选 `vision_captioner`                            | 引擎已有 `llm_is_vlm`；初版锚点三处不一致                                |
| D12 | —                                                | 内部端点、装配器、重载统一走 `PortRegistry` + 角色查找                                                           | 现有装配存在属性回注与按位置取 handler 的隐式耦合                              |

已确认的 6 项：D1（增量扩展）、D4（新表）、D11（无独立 vlm 节点）、D8（子进程干跑）、
泳道图钩子全部在 M5 交付（`drop_stale`/`node_error` 的计数器随 M0 落地）、
emotion / voiceprint 首期不进节点目录（待核实挂接关系后再评估）。

### 0.1 二轮评审修订（R1–R10，2026-11-28）

对修订版的独立二轮评审（对照 `baseHandler.py`、`publish_flow_service.py` 与
`ResponseFailedEvent` 全部现有发射点核实）发现 10 项残留问题，全部修入本版：

| #   | 问题                                                                                  | 修订                                                                                        |
| --- | ----------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| R1  | 发布门禁三处矛盾（§10 离线禁发布 vs §5.4 仅 structural 禁发布 vs 现有发布链靠重启拉起离线实例）                      | 统一为 structural 禁发布；离线允许 runtime 模式发布并提示版本偏斜（§5.4、§10）                                     |
| R2  | `fail_turn` 缺实现契约（基类无法从泛型 item 提取 response 身份；失败事件进 `queue_out` 违反下游类型）；运行期强制未归属里程碑 | `response_context_for()` 钩子 + 失败事件走 `text_output_queue` 旁路；v1 保持现状、v2 启用强制，归 M1（§4.4、§14） |
| R3  | 草稿并发无防护：`base_version` 拦不住草稿对草稿的覆盖                                                  | `pipeline_draft.revision` + `PUT /draft` 携带 `draft_revision`，不匹配 409（§8.1、§8.4）           |
| R4  | 双草稿并存时"发布前必须处理"的动作未定义                                                               | 进入画布时弹窗确认：补丁 merge 进文档并原子清空 `param_draft`（记审计），或丢弃补丁；两条渲染路径共用 key 规范化（§9.1）               |
| R5  | 视频锚点混淆触发源与数据源；挂接节点之间的边无法表达                                                          | NodeSpec 增加 `data_in`；`frame_extractor` 触发=vad.post、数据=客户端视频轨；允许目录声明的节点→节点边（§3.2、§4.2）    |
| R6  | 干跑传输口径不一致（console 临时文件引擎不可见）；供数回放的 clip 传输未定义                                       | 统一为引擎收 `yaml_text` 自写临时文件；clip 音频经请求体 base64 传入（§6.5、§8.2）                                |
| R7  | 时钟锚点只覆盖 console 会话                                                                  | 明示外部 WS/WebRTC 会话只做事件轴回放（§6.4）                                                            |
| R8  | 三方对账把热更/模型重载的合法分歧误报为漂移                                                              | `graph` 帧带 `expected_divergence`，前端区分徽标与告警（§6.2、§9.2）                                     |
| R9  | 引擎重启后 seq 归零，`Last-Event-ID` 重放语义歧义                                                 | `hello` 帧带 `boot_id`，重放仅同 boot 内有效（§6.2）                                                  |
| R10 | 存量 block 键可能不匹配 node\_id 正则，lift 卡死                                                 | lift 校验键名，不合规给改名预览（§3.3）                                                                  |

### 0.2 三轮修订（R11–R23，2026-11-29）：基于 node 节点的编辑与 Agent 链路

> 修订全文（差距证据、接口与数据结构、逐文件改动清单、验收场景）见
> `2026-11-29-pipeline-editor-node-based-revision-design.md`。
> 本节只追加修订记录，除 R16 为经确认的原条款改名外，正文原条款一律不改写；
> 与正文冲突处以修订条款为准。

三轮评审把编辑器明确定位为**基于 PipelineSpec v2 `nodes` 结构的节点级 pipeline 定制工具**，
并对照 `PipelineView.vue` 原型与 `features/pipeline/*` 实现核实了 12 处落差（下表 G 列）：

| #   | 问题                                                      | 修订                                                                        | 对应正文           |
| --- | ------------------------------------------------------- | ------------------------------------------------------------------------- | -------------- |
| R11 | （G1）原型 `attach` 写作 `{node, anchor}`，引擎为 `{node, point}` | 前端统一为 `point`                                                             | §3.1           |
| R12 | （G2）主干顺序与连线在前端硬编码（`TRUNK_ORDER`/`TRUNK_CARRIES`）        | 目录下发 `trunk_order`/`trunk_wiring`，边恒由目录与文档推导，前端零硬编码                       | §3.2、§5.1      |
| R13 | （G3）NodeSpec 的 `ports_in/ports_out` 被固定置空，目录无参数 schema  | 引擎填充端口并导出 `param_schema`/`settings_schema`（目录 v2）                         | §4.1、§4.2      |
| R14 | （G4）引擎尚未把 `nodes:` 装配进运行时，编辑器无提示                        | 目录下发 `assembles_nodes` 能力位；已启用但未装配的节点出 warning `NODE_NOT_ASSEMBLED`       | §3.2、§5.4      |
| R15 | （G5）目录/运行图/engine 校验由 console 直连引擎                      | **全部经 agent**：采集走 agent 上报快照，校验走 `pipeline_validate` 命令；console 直连退役      | §2、§8.2        |
| R16 | （G10）§3.4 诊断码 `NODE_NEEDS_STT` 与引擎已实现名不一致               | **保留已实现名 `COMPOSITION_DIARIZATION_NEEDS_STT`**（本表外另改 §3.4 两处）；其余未实现码由引擎补齐 | §3.4           |
| R17 | （G6）漂移检测以 `boot_id` 变化为代理                               | 落实 `spec_hash` 三方对账与 `expected_divergence`                                | §6.2、§9.2      |
| R18 | （G7）切换 backend 只改字段、旧 settings 残留                       | 切换前给出保留/将丢弃/补默认值清单并确认                                                     | §5.3           |
| R19 | （G8）添加节点为全局下拉，默认锚点硬编码                                   | 从锚点 ➕ 添加并按目录过滤；节点 id 确定性生成                                                | §5.1、§3.1      |
| R20 | （G9）检视器为通用 key/value 编辑器，未接入注册信息                        | 面板 v2：schema 驱动表单，接入已注册模型、参数模板、展示元数据                                      | §5.3           |
| R21 | （G11）（G12）升级预览未接入界面；多 pipeline 时编辑到错误的 block            | v1 profile 进入即提示升级；画布增加 pipeline 名称选择器                                    | §3.3、§9.4、§3.1 |
| R22 | SSE 指标流原为由 console 直连订阅引擎                               | **SSE 亦必须经 agent 批量转发**；帧协议、重连、重放、`gap` 语义不变                              | §6.2、§8.2      |
| R23 | 运行态信息来源未明确到目标实例                                         | 目录、运行图、引擎版本按实例经 agent 拉取并落快照（`pipeline_engine_snapshot`）                  | §4.1、§8.1      |

### 0.3 四轮修订（R24–R27，2026-11-29）：关联链路「机器管理 → Pipeline 编辑器 → 部署参数 → 服务/模型/参数」

> 与 §0.2 同一规则：只追加修订记录，正文原条款不改写；新增条款集中写在 **§5.6**，与正文冲突处以本节为准。
> 落地清单与验收见 `2026-11-29-pipeline-editor-node-based-revision-design.md` §4.4、§6.6、§7（S11–S14）。

四轮评审把编辑器放回它在运维链路中的位置：**编辑器不是孤立页面**，它是
「机器管理列表 → Pipeline 编辑器 → 部署参数页 → 服务/模型/参数」这条链路的中间环节。
此前三个页面各自持有一份上下文（机器、实例、pipeline、节点），互相之间只能靠用户记住再重选。

| #   | 问题                                                                                                | 修订                                                                                                                                 | 对应正文      |
| --- | ------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- | --------- |
| R24 | 机器管理列表的实例列只有一个数字，无法直达某台机器/某个实例的 pipeline；编辑器的上下文（机器 / 实例 / pipeline / profile）靠页面内选择器隐式持有，跨页跳转即丢失 | 实例列改为 **node 实例链接**，行级增加 **「会话 pipeline」** 按钮；跳转以路由查询串显式携带上下文 `node` / `pipeline` / `inst` / `sel` / `profile`；**默认实例规则**见 §5.6.2  | §5.1      |
| R25 | 检视器只能编辑服务节点的 settings，看不到它关联的模型与部署参数，要改参数得自己去部署页重新定位                                              | NodeInspector 新增 **「关联」分区**（模型 / 部署参数键 / `base_url`）：「查看部署参数」原地展开，「关联部署参数」带上下文跳到部署页参数 Tab 并按服务节点过滤                                 | §5.3      |
| R26 | 部署参数页是一张单页长表单（部署栈 + 模板 + 场景 + 全部参数组），服务 / 模型 / 参数三类信息混排，与 pipeline 文档没有对应关系                       | 部署页改为 **Tab 形态：Pipeline / 服务 / 模型 / 参数**；页首**不放**关联关系图 / 跳转链路条（经确认不需要），关联信息只在各 Tab 的列与行内入口中呈现；「服务」Tab 的每一行就是 pipeline 文档投影出的一个服务节点 | §7.3      |
| R27 | 「节点 / 实例 / node / pipeline / 参数」在多份文档里各有所指；只读、可编辑、需校验发布、需重启、可热更的边界没有显式标注                          | **全仓统一术语**（§5.6.0）与 **五档读写边界**（§5.6.5）；所有关联视图共用同一份关联事实 `assocOf(machine, pipeline)`（§5.6.1），不得各自拼装                                 | §5.3、§5.5 |

***

## 1. 现状梳理

### 1.1 架构分层与运行流程

```
浏览器/客户端（OpenAI Realtime 协议）
  │ WS /v1/realtime 或 WebRTC /v1/realtime/calls
  ▼
console 后端（可选反代层，:8000）—— 票据鉴权、LB 选台、逐帧双向转发
  ▼
pipeline 服务（:8765）
  ├─ api/openai_realtime/websocket_router.py  WS 入口、unit 认领、客户端事件分派
  ├─ api/openai_realtime/service.py  RealtimeService —— 会话状态机 + 管线事件→协议事件翻译
  └─ PipelineUnit（s2s_pipeline.py:_build_pipeline_unit），每 unit 一条 handler 链：
       VAD → [STT → TranscriptionNotifier | AudioInputNotifier] → LM → LMOutputProcessor
           → TTS → [STV 口型（开启 visemes 时，内联）] → 发送循环
       另有分接：VAD 之后挂 DiarizationWorker（可选）
```

- handler 基类 `src/speech_to_speech/baseHandler.py`：每阶段一个线程，
  `queue_in → process() → queue_out`，泛型 `BaseHandler[InT, OutT]` 约束各阶段输入输出
  （`pipeline/handler_types.py`：`STTIn=VADAudio`、`LLMIn=GenerateResponseRequest`、
  `TTSIn=TTSInput|EndOfResponse` 等）。
- 双通道：音频/响应依赖事件走主队列链
  （`recv_audio_chunks → spoken_prompt → stt_output → text_prompt → lm_response → lm_processed
  → [tts_output] → send_audio_chunks`）；
  不等 TTS 的旁路事件（speech\_started/stopped、partial transcription、tool call ready）走
  `text_output_queue`（NotifyingQueue），由 `RealtimeService.dispatch_pipeline_event()` 统一消费。

### 1.2 各阶段与旁路能力

| 阶段  | 关键实现                                                                       | 职责与机制                                                                                                                                                                                                                          |
| --- | -------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| VAD | `VAD/vad_handler.py`（silero/firered）                                       | 句末静音判停（`min_silence_ms`）、Smart Turn 语义判停（可选 ONNX）、投机重开（`speculative_reopen_ms`/`unanswered_reopen_ms`）、live transcription 触发；产出 `VADAudio(mode=progressive/final)` 与 `SpeechStarted/StoppedEvent`（含 `turn_id`/`turn_revision`） |
| STT | `STT/` 12+ 后端（qwen3-asr、sense-voice、parakeet、whisper、nemotron-streaming 等） | `STT/transcription_notifier.py` 把 `PartialTranscription/Transcription/TranscriptionFailure` 翻译为协议中立事件；`BackendCapabilities.streams_audio_chunks` 决定 VAD 是否直通流式 STT                                                             |
| LLM | `LLM/`（transformers、chat-completions、responses-api、mlx、zerogpu 等）          | `chat_size` 历史窗口、`stream_batch_sentences` 攒句下传、工具调用、`TokenUsage`；`LLM/lm_output_processor.py` 维护 text/tool/audio 严格输出顺序；`llm_is_vlm` 切换到 `VisionLanguageModelHandler`，会话项支持 `input_image`                                      |
| TTS | `TTS/` 10+ 后端（voxcpm、qwen3、kokoro、cosyvoice 等）                             | 句内流式、prefetch transaction（投机预取）、`AudioOutput` 携带 `cancel_generation`/`response_key` 供发送端丢弃过期音频                                                                                                                                 |

主干之外的挂接方式（三种，互不相同）：

| 能力                      | 挂接方式                                                                                                                                                           | 证据                                                              |
| ----------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------- |
| diarization（Nemotron）   | **worker**：作为属性挂到 VAD 上（`vad.diarization_worker`），要求与 VAD 采样率一致，且要求存在 STT                                                                                      | `s2s_pipeline.py:479-517`                                       |
| STV 口型（wav2vec2）        | **内联 handler**：开启 `enable_visemes` 后，TTS 输出改接 `tts_output_queue`，STV 以 `queue_in=tts_output_queue, queue_out=send_audio_chunks_queue` 串在 TTS 与发送循环之间，每个音频块都经过它 | `s2s_pipeline.py:596-621`、`STV/w2v_stv_handler.py:31`           |
| emotion                 | 转写事件自带 `emotion` 字段；STT 不是 SenseVoice 时由内嵌 SER 单独提供                                                                                                            | `pipeline/events.py:76`、`embedded_ser.py`                       |
| voiceprint、ASR、TTS 独立端点 | 独立 HTTP 路由，不在 handler 链上                                                                                                                                       | `voiceprint_routes.py` 等                                        |
| 图像输入                    | 客户端会话项 `input_image` → LLM；console 前端已有摄像头快照                                                                                                                   | `handlers/conversation.py:110`、`features/voice/tools/camera.ts` |

生命周期与并发：

- 停止：`stop_event` + `PIPELINE_END` 哨兵级联；会话重置用软控制消息 `SESSION_END`（不清线程）；
  模型重载用 `retire()`（退线程但不发哨兵，避免级联停止）。
- 打断/barge-in：`pipeline/cancel_scope.py`（代数式 cancel\_generation，各阶段
  `should_process_input` 自行丢弃过期输入）+ `pipeline/speculative_turns.py`
  （turn\_id/revision 乐观重开、`wait_for_gate` 门控、HOLD/PROCEED 决策；`TurnPhase` 取值
  `LISTENING / SOFT_ENDED / ANSWERING / CLOSED`）。
- 背压：无显式背压——Queue 无界，靠 stale 丢弃与 prefetch transaction 的 claim/discard 做逻辑削峰。
- 异常：`BaseHandler._run_loop` 中 `process()` 异常被 `log_exception` 记录后吞掉，
  无计数、无事件（`baseHandler.py:229-230`）。
- 并发模型：每 handler 单线程 + `num_pipelines` 个隔离 unit 池（连接数超出拒绝），
  `ThreadManager` 统一托管。

装配中的隐式耦合（M0 要消除的对象）：

- 属性回注：`vad.streaming_stt_sink`、`vad.diarization_worker`、`vad.transcription_window_samples`。
- 按列表位置取 handler：`tts_index = -2 if enable_visemes else -1`。
- LiveKit local ASR 用 `isinstance` 扫描 `unit.handlers` 找 STT。
- 模型重载（`stage_rebuild.py`）用类名后缀定位 handler，用 `getattr(unit, "lm_processed_queue")`
  取队列，而 `PipelineUnit` 未声明该字段。

### 1.3 与 OpenAI Realtime API 的映射

`pipeline/events.py` 定义协议中立内部事件；`RealtimeService.dispatch_pipeline_event()`
按类型路由（`_pipeline_dispatch` 表 + `response.on_assistant_output` 等特判），翻译为标准协议事件：

| 内部事件                                                        | 协议事件                                                                   |
| ----------------------------------------------------------- | ---------------------------------------------------------------------- |
| `SpeechStarted/StoppedEvent`                                | `input_audio_buffer.speech_started/stopped`（触发 barge-in 中断当前 response） |
| `PartialTranscriptionEvent` / `TranscriptionCompletedEvent` | `conversation.item.input_audio_transcription.delta/completed`          |
| `AssistantOutputEvent` / `AssistantToolCallReadyEvent`      | `response.output_text.delta` / `response.function_call_arguments.*`    |
| `AssistantResponseDoneEvent`                                | `response.done`（metadata 携带 `TURN_LATENCY` 分阶段延迟 JSON）                 |
| `TokenUsageEvent`                                           | 计费口径 usage 累计（`GET /v1/usage`）                                         |
| `ResponseFailedEvent`                                       | `response.done(status=failed)`                                         |

stale 事件（turn revision 被超越、响应已失败、turn 被删除）在 dispatch 入口统一丢弃；
handler 内部 `should_process_input` 的丢弃则发生在更早的位置，dispatch 入口看不到。
WebRTC 走 `api/openai_realtime/webrtc_session.py`（SDP 协商 + RTP），共享同一 RealtimeService。

### 1.4 配置、加载与发布体系

- 配置文件是 `config/<profile>/prod.yaml` + `<profile>.env`（如 `config/split-2b/prod.yaml`），
  `schema_version: 1`：`blocks:`（每块 `kind: vad|stt|llm|tts` + `backend` + `settings`）+
  `pipelines:`（`stages` 固定四阶段引用 + `num_pipelines` + `options`）+ `runtime:`
  （server / client / livekit\_worker / 进程级参数）+ 可选顶层 `models:`（模型卡覆盖）。
  block 可被多个 pipeline 共享。
- `config.py:validate_config` 做结构校验（阶段必须恰好四个、kind 匹配、settings 按各后端参数类
  dataclass 字段校验、`{env:NAME}` 延迟到 resolve 时解析，缺失即报错）。错误以
  `ConfigurationError` 异常字符串形式抛出，只含第一条。
- 后端注册表 `backend_registry.py`：`BackendSpec`（name/kind/config\_type/create\_handler/
  capabilities/required\_extra/models）——"节点类型 + 参数 schema + 能力标签 + 工厂"的雏形；
  VAD 尚未入表（走 `vad_handler_kwargs` 独立参数类）。
- `docs/parameter-catalog.yaml`：全量参数元数据（默认值/范围/暴露级别/`effect: startup|hot|both`/风险）。
  **只被 console 读取**（表单渲染、类型校验、console 自身配置注册源）；引擎不读它。
- console 已有完整运营面：draft→validate→publish→restart 配置版本链
  （`param_draft` 每 profile 一个补丁、`param_version` 整文件快照、`param_audit` + alembic）、
  热更新（`hot_update_service` → pipeline `/internal/sessions/update`，`S2S_INTERNAL_TOKEN` fail-closed）、
  模型重载（`model_reload.py`，agent 命令触发）、实例注册/LB/探活、会话记录与 clip、
  turn-latency 索引、流量与日志面板、agent 配置同步（etag 防回写覆盖）。
- console 校验已双模式：runtime（进程内导入 `speech_to_speech.config`，会解析 `{env}`）与
  structural（包不可导入时只查形状与类型，并拒绝发布）。`stage: env` 类参数由渲染器写入 `.env`。
- 渲染器（`renderer_service`）不做结构发明：读现有文件、按点路径应用补丁、保序输出，保证字节稳定。
- 已知漂移：console 结构校验的顶层键白名单不含 `models`，引擎允许。
- 运行态衔接：文件模式启动的 pipeline 不热载 YAML，靠 console publish 流 + supervisor 重启生效；
  部分参数经 `RuntimeConfig` 会话级热更。

### 1.5 差距清单

已具备：后端注册表、blocks/pipelines YAML、结构化校验器、参数元数据目录、发布/版本/审计/观测链路、
图像输入（`input_image` + `llm_is_vlm` + 前端快照）。

距离可编辑、可插拔 pipeline 平台缺少：

1. 拓扑硬编码：`_build_handlers` 固定串行链，`stages` 必须恰好四个；无声明式挂接
   （`stt: none` 走 AudioInputNotifier、visemes 内联、diarization 挂 VAD 都是隐式分支）。
2. 无节点实例身份：队列在 unit 构造时写死互联，handler 不知自己在图中的位置，无法按节点路由/观测。
3. 控制消息分散：`should_listen`/`response_playing`/`CancelScope`/`SpeculativeTurnTracker`
   是共享可变对象注入，不是节点端口协议的一部分。
4. 视频链路只到"单张图片"：没有视频上行、帧抽取、音画同步；没有挂接节点契约。
5. 无统一 pipeline 观测抽象：观测逐点打桩（turn\_latency、model\_monitor 日志、`/v1/pool`、
   `/v1/usage`），无节点级队列深度/耗时/错误率面，无干跑。
6. 前端无图编辑器：ParamsView 为表单式，非拓扑视图。

***

## 2. 总体架构与数据流

新增能力全部挂在现有 console 骨架上，不新建常驻进程：

```
console 前端 /console/pipeline（新路由页，沿用 viewmodel.ts + vitest 模式）
  画布编辑器 ←→ 节点目录（只读投影） ←→ PipelineSpec v2 草稿（pipeline_draft）
       │ REST（draft/validate/diff/publish）+ SSE（事件流）
       ▼
console 后端 app/routers/pipeline.py + app/services/pipeline_*.py（新模块）
  草稿管理 · 三模式校验调度 · 结构 diff · 发布渲染 · 观测聚合与扇出 · 干跑调度
       │ HTTP + SSE（S2S_INTERNAL_TOKEN）
       ▼
pipeline :8765
  ├─ config.py            v1/v2 同源校验 + 结构化诊断
  ├─ pipeline/            spec / node_registry / ports / assemble / observe / dry_run
  └─ 新增内部端点          /internal/validate、/graph、/catalog、/metrics/stream、/mock/*
```

五条数据流：

1. **编辑流**：画布改动 → v2 文档 JSON → `pipeline_draft`（每 profile 一条，带 revision 并发防护）。
   ParamsView 的补丁草稿在进入画布时弹窗确认合并或丢弃（§9.1，R4），不允许双草稿并存进入编辑态。
2. **校验流**：draft → console 调度 → engine（实例在线，权威）/ runtime（进程内导入）/
   structural（仅形状）→ 结构化诊断回显到画布节点与字段。
3. **发布流**：校验通过 → diff 预览 → 现有 publish/版本/审计/重启链。渲染产物仍是
   `config/<profile>/prod.yaml` + `.env`，文件路径与命名不变，supervisor/挂载/agent 同步不受影响。
4. **观测流**：引擎采样器与镜像 → SSE → console 扇出给画布（节点染色、泳道）+ turn 帧入库。
5. **回放/干跑流**：回放复用 `ParamSessionClip` + turn 帧归档；干跑在独立子进程装配同一张图。

关键取舍：

- 校验以引擎为权威，但不新增第二条规则实现：实例在线时问实例，离线时用 console 现有的
  进程内导入，两者调用同一个 `collect_diagnostics`。
- spec 是单一事实源：不存画布坐标，不存 `edges`。
- 画布采用 Vue Flow（MIT，Vue3 原生），图状态是 v2 文档的投影。

***

## 3. PipelineSpec v2

### 3.1 结构定义（`schema_version: 2`，仍是 `config/<profile>/prod.yaml`）

```yaml
schema_version: 2

# ── 与 v1 完全相同的部分 ──────────────────────────────
models: {}                      # 同 v1：模型卡 repo_id / default_load_params 覆盖
blocks:                         # 同 v1：主干四阶段的参数块，可被多个 pipeline 共享
  vad:  {kind: vad,  backend: silero,          settings: {min_silence_ms: 450}}
  stt:  {kind: stt,  backend: qwen3-asr,       settings: {qwen3_asr_model_name: {env: S2S_ASR_MODEL_DIR}}}
  llm:  {kind: llm,  backend: chat-completions, settings: {model_name: {env: GPUSTACK_MODEL}}}
  tts:  {kind: tts,  backend: voxcpm,          settings: {voxcpm_tts_streaming: true}}

# ── v2 新增：挂接节点 ────────────────────────────────
nodes:
  diarization:
    type: speaker_diarization
    enabled: true
    attach: {node: vad, point: post}       # 单锚点类型可省略
    settings: {model: {env: DIAR_MODEL_DIR}, dtype: bfloat16}
    on_failure: skip
  visemes:
    type: lipsync
    enabled: true
    attach: {node: tts, point: inline_post}
    settings: {model: {env: S2S_STV_MODEL_DIR}, device: cpu}
    on_failure: pass_through
  frame_extractor:
    type: frame_extractor                  # impl: placeholder
    enabled: false
    attach: {node: vad, point: post}
    settings: {strategy: on_speech_start, max_fps: 1}

runtime:                        # 同 v1
  server: {host: 0.0.0.0, port: 8765}
  livekit_worker: {enabled: true}

pipelines:
  prod:
    stages: {vad: vad, stt: stt, llm: llm, tts: tts}
    num_pipelines: 1
    options: {enable_live_transcription: false}
```

要点：

- **多定义保留**：`blocks` 与 `nodes` 是顶层定义，`pipelines.<id>.stages` 选用主干，
  `--name prod` 选择语义不变。同步/发布仍以单文件为单位，agent config sync 的 etag 链不动。
- **v2 中 `options` 禁用已迁移键**：`enable_visemes`、`stv_model_name`、`stv_device`、
  `diarization`、`diarization_model_name`、`diarization_revision`、`diarization_device`、
  `diarization_dtype`、`diarization_streaming_mode`、`diarization_threshold`。
  这些能力在 v2 只能以节点形式出现，避免同一能力两种写法。
- **节点字段顺序固定**：`type / enabled / attach / settings / on_failure`，保证无实质改动的
  两次发布字节一致。
- **节点身份**：`node_id` 同时是画布节点 id、观测流 `node_id`、事件归档 `node_id`。
  主干四个 id 由 `stages` 指向的 block 决定；挂接节点 id 需匹配 `[A-Za-z][A-Za-z0-9_-]{0,63}`。

### 3.2 流类型与边

流的种类直接映射现有队列拓扑，不是新发明：

| carries                 | 对应现有通道                                                                                                | 允许方向                                           |
| ----------------------- | ----------------------------------------------------------------------------------------------------- | ---------------------------------------------- |
| `audio`                 | `recv_audio_chunks → spoken_prompt → stt_output → lm_processed → [tts_output] → send_audio_chunks` 主干 | 主干相邻节点                                         |
| `text`                  | `text_prompt_queue`（TranscriptionNotifier→LM 桥）                                                       | stt→llm                                        |
| `event`                 | `text_output_queue` 旁路（NotifyingQueue）                                                                | 任何节点→sink                                      |
| `video` / `image_batch` | 预留（M7）                                                                                                | 客户端→`frame_extractor`→（`vision_captioner`）→llm |
| `control`               | `should_listen`/`response_playing`/`CancelScope`/`SpeculativeTurnTracker`                             | 隐式广播，画布统一虚线表达，不逐条画                             |

锚点类型：

| point         | 含义               | 现有实例                         |
| ------------- | ---------------- | ---------------------------- |
| `post`        | 分接：复制上游输出，不阻塞主干  | `speaker_diarization` @ vad  |
| `pre`         | 前置富化：输出进入下游节点    | `vision_captioner` @ llm（预留） |
| `inline_post` | 内联：串在主干上，输出即下游输入 | `lipsync` @ tts              |

**触发源与数据源分离（R5）**：锚点只表达挂接位置与触发时机，不必然等于数据上游。
NodeSpec 以 `data_in` 声明数据来源：`anchor_tap`（默认，复制锚点上游输出）、
`client_track`（客户端上行，如视频轨）、`<node_id>`（另一挂接节点的输出）。
`frame_extractor` 的触发是 `vad.post`（speech\_started 时抽帧），数据是客户端视频轨；
`vision_captioner` 的数据是 `frame_extractor` 的输出。挂接节点之间的边同样不持久化，
由目录 `wiring` 与 `data_in` 推导；校验器检查端口 carries 匹配与无环。
M1 冻结该语义，M7 实装时不再改契约。

**边不持久化**：`edges` 恒由节点目录的 `wiring`、`attach` 与 `data_in` 推导，画布只渲染不序列化。

**归约规则**：校验器要求图可归约为唯一主干路径 `vad→(stt|audio_input)→llm→tts`；挂接节点只允许
目录白名单内的 `attach` 锚点；不允许跨主干连线、不允许环路。画布表达力 ⊆ 引擎可执行能力；
将来放开任意 DAG 只是放宽这条校验规则，不改数据模型。

### 3.3 v1 兼容与升级

- 不含 `nodes:` 的 profile 保持 `schema_version: 1`，引擎原样加载，零迁移。
- v1 → v2 升级是纯函数 `lift_v1_to_v2(document) -> (document, changes)`：把 §3.1 列出的 options
  翻成 `nodes.visemes` / `nodes.diarization`。console 提供"升级预览"，逐项列出变更，确认后才改写文件。
  lift 同时校验主干 block 键符合 node\_id 正则（R10）：不合规的键在 `changes` 中给出改名预览
  （含 `stages` 引用同步），确认后一并改写，不允许静默卡死。
- console 渲染器保留 base 文件的 `schema_version`：在 ParamsView 改一个参数不会把 v1 profile
  悄悄改写成 v2。画布编辑要求 v2，未升级时提示升级。
- v2 发布要求目标引擎声明 `supported_schema` 含 2，否则拒绝并提示升级引擎。

### 3.4 校验与诊断码

引擎加载后得到 `ResolvedGraph`：主干四节点 + 按 `attach` 挂接的节点列表。校验输出结构化诊断列表：

```
Diagnostic { level: error|warning, code: str, path: tuple[str|int,...], message: str, params: dict }
```

| 码                                               | 触发条件                                                        | 级别                         |
| ----------------------------------------------- | ----------------------------------------------------------- | -------------------------- |
| `NODE_UNKNOWN_TYPE`                             | `nodes.<id>.type` 不在目录                                      | error                      |
| `NODE_BAD_ANCHOR`                               | `attach` 不在类型允许的锚点集合                                        | error                      |
| `NODE_PLACEHOLDER_ENABLED`                      | `impl: placeholder` 且 `enabled: true`                       | error                      |
| `NODE_BAD_FAILURE_POLICY`                       | `on_failure` 不在该 impl 的允许集合                                 | error                      |
| `NODE_CONTEXT_UNAVAILABLE`                      | 节点声明的 context 引擎未提供                                         | error                      |
| `NODE_DUP_TYPE_SINGLETON`                       | 单例类型出现多次                                                    | error                      |
| `COMPOSITION_DIARIZATION_NEEDS_STT`             | `speaker_diarization` 启用但 `stt: none`                       | error                      |
| `NODE_SR_MISMATCH`                              | 节点采样率与 VAD 不一致                                              | error                      |
| `OPTIONS_KEY_MOVED`                             | v2 的 `options` 含已迁移键                                        | error                      |
| `BACKEND_VISION_REQUIRED`                       | `frame_extractor` 启用但 LLM 不支持图像输入且无 `vision_captioner`      | error                      |
| `PARAM_UNKNOWN` / `PARAM_TYPE` / `PARAM_CHOICE` | 节点或 block 的 settings 不符合参数类                                 | error                      |
| `COMPOSITION_*`                                 | 复用现有 `_check_composition` 的后端互斥规则                           | error                      |
| `ENV_MISSING`                                   | `{env: NAME}` 在合并环境中不存在                                     | error（runtime / engine 模式） |
| `DEPENDENCY_MISSING`                            | `required_extra` 未安装                                        | warning                    |
| `PLATFORM_LIVE_TRANSCRIPTION`                   | macOS 且 `num_pipelines > 1` 且开启 live transcription（引擎会强制关闭） | warning                    |

- `validate_config` 保留现有异常签名（兼容调用方），内部改为 `collect_diagnostics` 后抛出第一条。
  console 的 `_parse_error` 正则解析继续可用，并优先使用结构化结果。
- console 的结构校验（`validator_service._check_structure`）同步接受 `models`、`nodes` 与
  `schema_version` 1|2，消除已有漂移。
- `COMPOSITION_DIARIZATION_NEEDS_STT`、`NODE_BAD_ANCHOR` 的规则随目录下发，画布据此直接禁用不兼容选项。

### 3.5 存储、版本与 diff

- 草稿：`pipeline_draft`（§8.4），v2 文档全文 JSON，每 profile 一条，`base_version` 指向基线。
- 发布渲染：复用现有 `renderer_service.dump_yaml`（保序、固定表头），不按 key 重排；
  env 类参数仍写入 `.env`。
- diff：`pipeline/spec/diff.py` 计算结构级 diff——节点增删、backend 变更、settings 变更、
  `enabled` 翻转、参数值变更，并标注每项是"需重启"（`effect: startup`）还是"可热更"（`effect: hot`）。
  console 后端计算，前端按节点高亮。
- 回滚：沿用现有版本链（旧版本 `yaml_text` 重新发布为新版本，不改写历史）。
- 发布前置：`base_version == live_version`，否则 409；etag 链保留。

> 过渡期提醒：历史上发生过 agent config sync 用平台渲染版覆盖本地 `config/<profile>/prod.yaml`、
> 冲掉手工项（voxcpm/diarization/livekit\_worker）的事故。画布上线后手工项本身就是平台内
> 节点/参数，渲染版不再缺项；但发布流必须保留 base\_version + etag + diff 预览 + 明确确认，禁止静默覆盖。

***

## 4. 节点目录（NodeRegistry）

### 4.1 位置与导出

节点目录是引擎代码里的只读注册表（`src/speech_to_speech/pipeline/node_registry.py`），
经 `GET /internal/catalog` 导出，console 按实例缓存并随 `engine_version`/`spec_hash` 失效。

| 来源                                          | 提供什么                                                                                 |
| ------------------------------------------- | ------------------------------------------------------------------------------------ |
| `pipeline/node_registry.py`（新增）             | 节点类型：`impl`、锚点、端口、`contexts`、失败策略允许集合、设置类型、`since`（引擎版本）                             |
| `backend_registry.BackendSpec`（stt/llm/tts） | 后端清单、`config_type` 参数 schema、`capabilities`、`required_extra`、`models`                |
| `arguments_classes/vad_arguments.py`        | M0 改造：VAD 入注册表                                                                       |
| `docs/parameter-catalog.yaml`               | 只放展示元数据：标签、徽标文案、分组、`effect`、风险；新增 `nodes:` 展示段需同步 `validate_catalog_schema.py` 与漂移测试 |

引擎不读 catalog YAML。目录里 `impl`、`contexts` 这类代码事实只存在于代码中。

### 4.2 节点类型描述符

```python
@dataclass(frozen=True)
class NodeSpec:
    type: str                    # speaker_diarization / lipsync / frame_extractor / vision_captioner
    impl: Impl                   # handler_thread | worker | sidecar_sink | placeholder
    anchors: tuple[Anchor, ...]  # (node_role, point)
    ports_in: dict[str, str]     # 端口名 → carries
    ports_out: dict[str, str]
    contexts: frozenset[str]     # turn / cancel / text_output_queue / latency / listen
    startup_failure: frozenset[str]
    runtime_failure: frozenset[str]
    settings_type: type | None   # 参数类；None 表示无设置
    data_in: str                 # anchor_tap（默认）| client_track | <node_id>（R5）
    singleton: bool
    since: str                   # 首次支持的引擎版本；placeholder 实装后更新
```

首期节点类型：

| type                  | impl                     | 锚点                                        | 输入 → 输出                                 | contexts                     | 启动失败默认         | 运行失败默认         |
| --------------------- | ------------------------ | ----------------------------------------- | --------------------------------------- | ---------------------------- | -------------- | -------------- |
| `speaker_diarization` | `worker`                 | `vad.post`（分接）                            | 音频分接 → 富化 `TranscriptionCompletedEvent` | `cancel`                     | `disable_node` | `skip`         |
| `lipsync`             | `handler_thread`（**内联**） | `tts.inline_post`                         | `audio → audio` + viseme 事件             | `cancel`、`text_output_queue` | `pass_through` | `pass_through` |
| `frame_extractor`     | `placeholder`            | 触发 `vad.post`；`data_in: client_track`（视频） | `video → image_batch`                   | —                            | —              | —              |
| `vision_captioner`    | `placeholder`            | `llm.pre`；`data_in: frame_extractor`      | `image_batch → text`                    | —                            | —              | —              |

- `lipsync` 按真实拓扑定义为内联 handler。画布用"内联"徽标区分于分接节点。
- 视觉理解不设独立节点：`llm` backend 的 `llm_is_vlm` 已表达"模型原生看图"。
  `vision_captioner` 留给不支持多模态的 LLM（帧 → 文字描述 → 注入 prompt），M7 视需求决定是否实装。
- emotion 与 voiceprint 首期不进节点目录：转写事件已带 `emotion` 字段，声纹是独立 HTTP 端点，
  挂接关系待核实后再评估。

backend 维度差异（同 type 下 qwen3-asr vs sense-voice）留在既有 `BackendSpec`/catalog 参数层；
节点类型层只管拓扑语义，两层不混。

### 4.3 四种执行形态（impl）

| impl             | 语义                                    | 现有实例                            | 参与主干流   |
| ---------------- | ------------------------------------- | ------------------------------- | ------- |
| `handler_thread` | BaseHandler 线程；`inline_post` 锚点时串在主干上 | VAD/STT/LM/TTS/Notifier、**STV** | 是       |
| `worker`         | 独立线程消费主干分接队列，产出富化结果                   | DiarizationWorker               | 否，只富化事件 |
| `sidecar_sink`   | 订阅主干旁路输出，调外部服务或产出扩展事件                 | 首期无（emotion/voiceprint 候选）      | 否       |
| `placeholder`    | 仅目录声明，不装配                             | 视频帧抽取、视觉描述                      | 契约占位    |

`contexts` 字段解决可插拔的真实痛点：现有 `HandlerContext` 是固定字段注入
（`should_listen`/`cancel_scope`/`speculative_turns`/`text_output_queue`…），新节点声明所需上下文，
装配器只注入声明项——打断/轮次语义从私有约定变成可校验接口。不在声明清单里的上下文类型
目录校验直接拒绝，防止画出引擎表达不了的节点。

分接节点使用有界队列（`maxsize=64`、`put_nowait`，满则丢最旧并计数），永不阻塞主干。

### 4.4 失败策略（按生命周期分两段）

启动期：

| 策略              | 语义                          | 适用                           |
| --------------- | --------------------------- | ---------------------------- |
| `abort_startup` | 依赖缺失即启动失败                   | 主干节点默认                       |
| `disable_node`  | 能力整体降级 `not_ready`，其余正常启动   | `worker` / `sidecar_sink` 默认 |
| `pass_through`  | soft-fail，节点置 skip 但保持在链上透传 | 内联可选节点默认（STV 现状）             |

运行期：

| 策略             | 语义                                                                                                       | 适用                           |
| -------------- | -------------------------------------------------------------------------------------------------------- | ---------------------------- |
| `fail_turn`    | 计数，发 `node_error` 帧，发 `ResponseFailedEvent` 收尾当前 response；连续 N 次（默认 3）→ unit 标记 `degraded`，`/v1/pool` 可见 | 主干节点默认                       |
| `skip`         | 丢弃当轮结果；连续失败 → `disable_node`，`graph` 帧状态变 `disabled`                                                     | `worker` / `sidecar_sink` 默认 |
| `pass_through` | 透传当前条目，连续失败后置 skip 但保持线程在链上                                                                              | 内联可选节点默认                     |

目录声明每个 impl 的允许集合，节点可在集合内选择，校验器拒非法组合。

`fail_turn` 实现契约（R2）：

- 基类通过 `response_context_for(item) -> {response_key, turn_id, rev} | None` 钩子从当前条目
  提取 response 身份（各 handler 按自身 InT 实现；返回 None 时只计数发帧、不发收尾事件）。
- 失败事件经 `text_output_queue` 旁路发出，**不进 `queue_out`**（避免违反下游类型约定，
  如 VAD 下游期望 `VADAudio`）。声明 `fail_turn` 的节点 contexts 必须含 `text_output_queue`，
  目录校验强制。
- 强制时机：v1 profile 保持现状（吞异常 + 计数器）；v2 启用策略执行。这是 M0 行为保持之后
  的首个有意行为变更，归 M1 交付，须跑 tool\_conversations 与 Big Bench Audio eval 覆盖。

显存与依赖：console 现有显存预算是按 unit 的常数（`DEFAULT_PIPELINE_VRAM_GB`），引擎的
`resource_ledger` 是启动失败回滚用的资源清单，二者都不是按 backend 的显存表。
M1 在目录里为每个 backend 增加 `vram_mb` 预估（可选字段，缺省回落到常数预算），
发布校验据此求和并出 warning，不阻断。

### 4.5 自定义节点注册契约

新后端接入 = 一个 `BackendSpec` 条目 + catalog 一条参数元数据，入口仍是 `create_backend_handler` 工厂。
新挂接节点类型接入 = 一个 `NodeSpec` 条目 + 对应 handler/worker 实现 + catalog 展示元数据。
占位节点转实装遵循同一路径：`impl: placeholder → handler_thread/worker` 换值 + 补实现 + 更新 `since`，
spec 文件与画布布局零迁移——这是"协议预留"的实际含义。

***

## 5. 编辑器画布

### 5.1 页面结构与布局

新路由页 `PipelineView.vue`（`/console/pipeline`，`meta.navGroup='console'`，侧栏经 `buildNavGroups()` 路由派生）。
页面结构：顶栏（profile / 实例选择器、脏标记、校验、发布、版本 diff 入口、漂移提示）+
左侧画布（拓扑 / 时序两 tab）+ 右侧检视器（节点参数 / 边只读 / pipeline 全局）+
底部诊断抽屉（校验错误列表可点击定位、发布检查清单）。

> **修订指针（R24–R27，详见 §0.3 与 §5.6）**：顶栏（工具行）与画布之间**不新增任何区块**——不设上下文行、「默认实例」徽标、
> 机器管理 / 部署参数快捷按钮、跳转链路条与关联关系图（均经确认不需要）；上下文由顶栏既有的实例、pipeline、profile 选择器表达；
> 检视器增加\*\*「关联」分区\*\*；页面可由路由查询串直接定位到某机器 / 实例 / pipeline / 服务节点。
> 路由、默认实例规则与读写边界以 §5.6 为准，本节其余条款不变。

拓扑 tab（编辑态）**只允许挂到锚点，不允许自由摆放**：

- 主干四节点按目录顺序固定水平排列（vad → stt → llm → tts），不可拖动。
- 内联节点渲染在锚点右侧的主干上，带"内联"徽标。
- 分接/前置节点从锚点 ➕ 抽屉添加（目录按锚点过滤，不兼容选项禁用），落在锚点上下的吸附槽位。
- **确定性布局**：同一锚点下的节点按 `(type, node_id)` 排序，上/下交替分布；同一文档在任何浏览器得到同一布局。
- `position` 只是渲染细节，回写文档时丢弃——文档是单一事实源，不存画布坐标。

样式约定：边按 `carries` 着色（audio 实线粗 / text 实线细 / event 点线 / control 灰虚线一组）；
节点徽标显示 backend 名 + impl 形态图标 + enabled 开关；占位节点灰色不可配置，tooltip 注明
"当前引擎版本未实装"。

运行态只读拓扑（`RuntimeTopology.vue`）复用现有 `TopoChart` / `PPipe` 组件，不加载 Vue Flow。

### 5.2 全双工时序可视化（时序 tab）

原则：不重绘引擎内部状态机，把已有事件词汇表投影成图。每一类事件的数据来源见 §6.3。

**① Turn 泳道时序图（回放/实时通用）**

```
turn_7  rev0 ──●speech_started ──●speech_stopped ──────────────✕ superseded (drop_stale)
turn_7  rev1 ───●speech_started(reopen) ──●speech_stopped ──▶ stt ──▶ llm(sp1) ──▶ tts(sp3) ──▶ done
        ▲ 用户插话：barge_in → cancel(cancel_gen#12) → tts 残留音频丢弃
```

横轴时间、纵轴 turn/revision 泳道；打断点画剪刀符号（标注中断的 `response_id` 与已播放时长）；
投机重开画成分叉汇合。`drop_stale` 不逐条画，以节点上方的细线计数表示。
回放（M6）与实时（M5）共用同一渲染组件，只是事件来自归档还是 SSE。

**② 状态带与双工叠加层**

- 状态带：`LISTENING / SOFT_ENDED / ANSWERING / CLOSED`（直接读取 `TurnPhase`），
  与门控决策 `accept / drop / hold` 并列显示。
- 拓扑 tab 节点在实时染色之外，显示当前 turn 游标（该节点正在处理哪个 turn/rev、队列积压几项），
  并把"输入输出同时进行"表达为主干上两条方向相反的行进光带（audio 下行 vs 事件上行）。

### 5.3 参数面板

- 表单由 catalog items 驱动，沿用 ParamsView 既有渲染约定（范围/枚举），检视器内不跳转旧页面。
- 字段标注徽标：`启动生效`（`effect: startup`）/ `会话热更`（`effect: hot`）/
  `启动与热更皆可`（`effect: both`）/ `有风险`——均来自 catalog 现有属性。
- 后端切换（如 voxcpm↔qwen3）整体切换 `config_type` 字段集；**同名同类型字段自动保留**，
  其余未识别字段标黄提示"将丢弃"。
- env 类参数（catalog `stage: env`）在检视器中以"写入 .env"标识显示。

### 5.4 校验回显

- 错误来自结构化诊断的路径（如 `("nodes","stt","settings","qwen3_asr_gen_max_new_tokens")`），
  前端做路径→节点/字段映射：节点红框、字段红行、底部抽屉按错误排序可点击定位；warning 黄色不阻断。
- 编辑时防抖调用目录下发的本地规则（纯结构：锚点/类型/必填），远端全量校验只在手动
  "校验"与发布前触发。合法性判定以引擎为唯一权威。
- 诊断结果面板显示 `mode`（engine / runtime / structural）与 `engine_version`；
  structural 模式下发布按钮禁用。runtime 模式允许发布（含实例离线时——现有发布链的
  重启步骤正是拉起离线实例的手段），但清单标注 console 包版本与目标引擎可能偏斜（R1）。
- 发布检查清单：结构 / 参数 / 组合 / 资源 warnings / 与运行版本的节点级 diff /
  在途会话数（`/v1/pool` 的 `in_use`）/ 生效方式（需重启或可热更）。确认弹窗内直接看差异再发布。

### 5.5 前端分层与测试

沿用 viewmodel 模式：`pipeline.viewmodel.ts` 为纯函数层（文档↔画布图投影、锚点合法性、
路径映射、确定性布局、diff 高亮），Vue Flow 只做渲染；vitest 覆盖纯函数层，
画布交互不做单测，靠 M4 浏览器验收清单。

全部界面文案走 zh-CN / en-US 双语；节点、检视器、诊断抽屉支持键盘操作。

### 5.6 关联链路：机器管理 → Pipeline 编辑器 → 部署参数 → 服务/模型/参数（R24–R27）

本节是四轮修订新增的条款正文（§0.3），描述三个页面如何围绕**同一份关联事实**协作。
通信拓扑不变：console 与引擎零直连，采集走 agent 上报快照，下放走命令队列（§0.2 R15、R22）。

#### 5.6.0 术语（全仓统一）

| 术语           | 标识                                   | 含义                                                                                         | 事实来源                                                                          |
| ------------ | ------------------------------------ | ------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------- |
| **机器**       | machine，`node_id`（如 `node-a01`）      | 集群注册的一台主机；机器管理列表的一行                                                                        | `param_machine`（注册地址、角色、状态）                                                   |
| **node 实例**  | instance，`instance_id`（如 `s2s-a1-1`） | 机器上运行的**一个** speech-to-speech 进程实例；一台机器 1..n 个                                             | `param_instance`（`machine_id` 外键）、`/v1/pool` 的 `in_use`                       |
| **pipeline** | `pipeline_name`（`prod`、`canary`）     | PipelineSpec 文档中的 `pipelines.<name>`；**profile** 标识文档形态（`prod` = v2、`legacy` = v1）         | `pipeline_draft.document`、`pipeline_engine_snapshot`（实例当前加载的 profile）         |
| **服务节点**     | `<role>`（主干）或 `<node_id>`（挂接）        | pipeline 文档中的**一个节点**：主干 block（`vad`/`stt`/`llm`/`tts`）或挂接 node（`diarization`/`visemes`/…） | 文档投影 `project(document, catalog, pipeline_name)`（§5.1、R12）                    |
| **部署参数**     | `<config_prefix>.<raw_field>`        | 服务节点的**启动参数**：默认重启生效（startup）；标注 `hot` 的字段可经 `session.update` 热更                           | `parameter-catalog.yaml`（定义）+ `model_deployment.startup_params`（agent 采集的实际值） |
| **模型**       | `model_card_id`                      | 模型注册表中的一张卡片，经 `model_deployment` 关联到「服务 × 机器」                                              | `model_card`、`model_deployment`                                               |

用词约束：**「节点」单独出现时只指服务节点**；**「实例」只指 node 实例**；机器一律称「机器」，
不再使用「节点主机」「计算节点实例」等混称（`docs/scene/console-scene.md` 的菜单名「计算节点」是入口名称，保留）。
一个服务节点可关联 0..n 个模型、0..n 个部署参数；一个模型可被同一 pipeline 的多个服务节点引用（如 ASR 与 SER 共用一张 STT 卡）。

#### 5.6.1 关联事实：`assocOf(machine_id, pipeline_name)`（单一来源）

```ts
assocOf(machineId, pipelineName) → {
  node, pipeline,
  trunk, attach, nodeIds,            // = project(document, catalog, pipelineName)
  service,                           // service_registry：machine_id 对应且 kind = pipeline 的服务
  deployments,                       // model_deployment：machine_id 对应且 service_id = service
  modelsOf(nodeId),                  // 主干 → backend.models ∩ deployments；挂接 → settings.model
  paramsOf(nodeId),                  // 主干 → backend.param_schema × block.settings
                                     // 挂接 → node_type.settings_schema × node.settings，含 effect / risk
}
```

- **唯一拼装点**：后端 `services/association_service.py` 提供该纯函数（输入为四张表的已读快照，无内部 I/O），
  前端 `features/association/association.viewmodel.ts` 保持同构以便离线单测；
  编辑器检视器「关联」分区、部署页四个 Tab 中的关联列**全部只读这一份结果**，任何视图不得自行 join。
- **不新增端点**：数据复用 `GET /api/v1/pipeline/{profile}/draft`、`GET /api/v1/models`、
  `GET /api/v1/services?machine_id=`、`model_deployment` 读取（注册管理方案 §6）与机器实例列表接口；
  各 Tab 的关联列只是这些接口结果的投影。
- **关联关系图、跳转链路条、上下文行、「默认实例」徽标、快捷按钮两个页面都不设**（经确认不需要）：编辑器顶部只保留既有工具行
  （profile / pipeline / 实例选择器、刷新、校验、发布），其下直接是画布与检视器；页面之间的跳转由侧栏导航、
  部署页 Pipeline / 服务 Tab 行内「在编辑器打开」与检视器「关联」分区承担。
- 挂接节点的 `settings.model` 若不在 `model_card` 中，如实标注「未在模型注册表登记」，**不自动补卡、不阻断发布**。

#### 5.6.2 路由与上下文（显式、可刷新、可后退）

| 页面           | 路由                  | 查询参数                                                                                                   | 语义                                          |
| ------------ | ------------------- | ------------------------------------------------------------------------------------------------------ | ------------------------------------------- |
| 机器管理         | `/console/machines` | —                                                                                                      | 每行「实例数」列列出该机器全部 node 实例链接；行级「会话 pipeline」按钮 |
| Pipeline 编辑器 | `/console/pipeline` | `node` 机器 id；`pipeline` 名称；`inst` node 实例 id（空串 = 无实例）；`sel` 服务节点；`profile`（可选）                        | 进入即定位；缺省值按 **默认规则** 推导（见下）                  |
| 部署参数页        | `/console/deploy`   | `node` 机器 id；`tab` = `pipeline`/`services`/`models`/`params`；`node_id` 服务节点过滤；`inst`、`pipeline`（上下文回传） | 无查询串进入 = Pipeline Tab 全量视图                  |

规则：

1. **默认 node 实例**：`inst` 缺省时取该机器上 `state = ok` 且在途会话（`in_use`）最少的实例，并列取 `instance_id` 字典序最小者；
   无 `ok` 实例则取第一个并显示状态徽标；机器无实例时 `inst` 为空，编辑器进入 **degraded 只读**（画布可看，编辑 / 发布禁用）。
   选「ok 且最闲」是为了让随后可能的「发布 → 重启」落在影响最小的实例上。
2. **profile / pipeline 跟随实例**：未显式给出 `pipeline` / `profile` 时，取该实例 `pipeline_engine_snapshot` 上报的值；
   profile 为 `legacy`（v1）时进入即提示升级（R21）。
3. **`base_url` 只读**：来自机器注册信息，仅供对照显示。console 不以它发起任何请求，寻址始终经 agent（R2 零直连）。
4. **上下文只走查询串**：页面不从全局 store 猜测「上一次选的实例」；Tab 切换与「按服务节点过滤」同样回写查询串，
   刷新、后退、分享链接三者结果一致。
5. **陈旧链接容错**：`node_id` 不在当前 pipeline 投影中、`inst` 不属于 `node` 时忽略该参数并回到默认，不报错。

#### 5.6.3 三段跳转

```
机器管理列表 ──「会话 pipeline」/ 实例链接──▶ Pipeline 编辑器 ──检视器「关联」──▶ 部署参数页
                                                                   │                              │
                                      服务 Tab 行「在编辑器打开」 ◀──┘                              │
                                      Pipeline / 模型 Tab 行「在编辑器打开」 ──────────────────────┘
（两个页面均无跳转链路条；回机器管理一律走侧栏导航）
```

| 跳转         | 触发                                           | 携带上下文                                                   | 落点                                          |
| ---------- | -------------------------------------------- | ------------------------------------------------------- | ------------------------------------------- |
| 机器 → 编辑器   | 行级「会话 pipeline」                              | `node`、`inst` = 默认实例、`pipeline` = 该实例上报值、`sel` = `vad`  | 画布选中首主干节点；顶栏实例 / pipeline / profile 选择器即上下文 |
| 机器 → 编辑器   | 实例列中某个实例链接                                   | 同上，`inst` = 被点实例                                        | 同上；实例 profile 为 v1 时进入即提示升级                 |
| 机器 → 部署页   | 行点击（既有）；服务展开行「部署参数」                          | `node`；后者 `tab = services`                              | Pipeline Tab / 服务 Tab                       |
| 编辑器 → 部署页  | 检视器「查看部署参数」                                  | 不跳转：原地展开参数表（草稿值可编辑，实例实际值只读）                             | —                                           |
| 编辑器 → 部署页  | 检视器「关联部署参数」                                  | `node`、`tab = params`、`node_id = sel`、`inst`、`pipeline` | 参数 Tab 按**该服务节点**过滤参数组                      |
| 编辑器 → 部署页  | 检视器「服务」                                      | `tab = services`                                        | 服务 Tab                                      |
| 部署页 → 编辑器  | Pipeline / 服务 Tab 行「在编辑器打开」；模型 Tab 行「在编辑器打开」 | `node`、`inst`、`pipeline`、`sel`                          | 画布选中对应服务节点                                  |
| 部署页 → 机器管理 | 侧栏导航「机器管理」                                   | —                                                       | 机器列表                                        |
| 编辑器 → 机器管理 | 侧栏导航「机器管理」                                   | —                                                       | 机器列表                                        |

**服务节点 → 参数组映射**（参数 Tab 过滤依据）：`vad → vad`、`stt → stt`、`llm → llm`、`tts → tts`；
挂接节点按其 `data_in` 锚点归属（`visemes` → `tts`），跨组的（`diarization`、`frame_extractor`）归入平台公共组。
映射表由 `parameter-catalog.yaml` 的 `nodes:` 展示段下发，前端不硬编码。

#### 5.6.4 部署参数页 Tab 结构

页面自上而下：机器切换 chips → 漂移 / 离线提示 → KPI 四卡 → **Tab 条** → Tab 内容。
**页首不设关联卡**（关联关系图 / 跳转链路条经确认不需要）：关联关系通过 Tab 内的列与行内入口表达——
Pipeline Tab 列出 node 实例并可直达编辑器，服务 Tab 每行是一个服务节点，模型 Tab 按机器列出模型部署，参数 Tab 可按服务节点过滤。

| Tab          | 内容                                                                                                                             | 读写                                                                 | 数据                                               |
| ------------ | ------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ | ------------------------------------------------ |
| **Pipeline** | 该机器全部 node 实例表（实例 / 状态 / 在途 ÷ 容量 / pipeline / profile / `base_url` / 引擎版本 / 漂移 / 操作）+ pipeline 文档概览（pipeline 列表 / 主干顺序 / 挂接节点） | 只读；操作列「在编辑器打开」「部署参数」                                               | `param_instance`、`pipeline_engine_snapshot`、文档投影 |
| **服务**       | 服务节点表（服务节点 / 形态 主干·挂接 / backend 或 impl / 挂接锚点 / 启用 / 失败策略 / 关联模型 / 部署参数数 / 运行态 / 操作）                                           | 只读；结构修改只在编辑器进行                                                     | `assocOf` + agent 运行态快照                          |
| **模型**       | 机器 × 服务 × 模型卡片表（模型 / 服务 / 类型 / 采集时间 / 启动参数 / 验证状态 / 操作）                                                                        | 模型卡片与采集值只读；「Agent 验证」「从 Agent 采集」可操作；换模型 = 编辑器切 backend 或注册表改部署    | `model_deployment`                               |
| **参数**       | 智能设置 + 运维模板 + 场景顾问 + 部署栈卡（推送 / 回滚）+ 参数目录分组表                                                                                    | **可编辑**（draft patch）；下发后按生效方式 `config_restart` / `sessions_update` | 既有 `/api/v1/catalog`、draft、push                  |

「参数」Tab 带 `node_id` 时只显示该服务节点对应的参数组，并提供「全部服务节点」回到全量；
**机器只决定取值来源（agent 采集的实际值），服务节点决定显示哪些参数组**——两者正交，不可混为一谈。

#### 5.6.5 读写边界（五档，全站同一图例）

| 档       | 徽标        | 覆盖对象                                                               | 生效动作                                              |
| ------- | --------- | ------------------------------------------------------------------ | ------------------------------------------------- |
| 只读      | `只读`      | 注册信息（地址 / 角色）、模型卡片、服务注册、agent 采集的实例实际值、运行态与 `spec_hash`、`base_url` | 无                                                 |
| 可编辑（草稿） | `可编辑`     | pipeline 文档（节点 / 挂接 / backend / settings）、部署参数目标值                  | 保存草稿（`draft_revision` CAS）                        |
| 校验 + 发布 | `校验 + 发布` | pipeline 文档改动                                                      | `pipeline_validate`（经 agent）→ 发布；structural 模式禁发布 |
| 需重启     | `启动生效`    | 服务节点的启动参数                                                          | 发布链重启目标实例（在途会话中断，发布前清单预告）                         |
| 可热更     | `会话热更`    | `effect = hot` / `both` 的字段                                        | `sessions_update` 命令，不重启                          |

同一参数在**编辑器**里是文档草稿（走校验 + 发布），在**部署页参数 Tab**里是部署草稿（走推送）：
两条写路径最终都落到同一份生效配置，但**入口不同、生效链不同，界面必须各自标明**，不得让用户以为在部署页改完就已发布。

***

## 6. 运行时与观测

### 6.1 热路径改动点

原则：改动点全部列出，可逐项评审；全部是有界结构。

| 位置                              | 改动                                                                  | 成本                    |
| ------------------------------- | ------------------------------------------------------------------- | --------------------- |
| `BaseHandler._run_loop` emit 分支 | `_times`（无界 list、无时间戳）改为有界环形缓冲（256 槽，存耗时与单调时间戳）                     | 与现状同量级的一次写入；内存从无界变为固定 |
| `should_process_input` 返回 False | `drop_stale` 计数器 +1；每秒最多镜像 1 帧                                      | 一次整数加法                |
| `process()` 异常分支                | `node_error` 计数 +1、保存最近一条错误摘要、镜像一帧                                  | 仅异常时发生                |
| `node_id` 注入                    | 装配器为每个 handler 设置 `node_id`、`unit_index`，所有 `PipelineEvent` 与指标统一携带 | 构造期一次                 |
| 采样器                             | 进程级单线程，1 s 周期，读取各 unit 各节点快照                                        | 快照对象原子替换，与数据面无锁竞争     |
| 镜像队列                            | 有界、非阻塞 `put_nowait`                                                 | 满则丢弃并计数，不等待           |

`node_id`、有界指标、`drop_stale`/`node_error` 计数器随 M0 落地；接入镜像随 M5。

### 6.2 SSE 事件协议（`GET /internal/metrics/stream`）

与语音数据面完全隔离：独立内网端点、不进 `/v1/*` 反代路径、`S2S_INTERNAL_TOKEN` 鉴权。

```
hello    {protocol:1, engine_version, instance_id, boot_id, spec_hash, replay_buffer:512}
graph    {seq, spec_hash, schema_version, nodes[{id,type,impl,backend,enabled,state}], edges[],
          expected_divergence?{reason: hot_update|model_reload, audit_ref}}
stats    {seq, ts_mono_ms, ts_wall_ms, unit,
          nodes:[{id, q_in, q_out, last_s, p50_s, p95_s, n, err, state}],
          state: ready|drain|uneven|empty}
turn     {seq, ts_mono_ms, ts_wall_ms, unit, conn_id, node_id?,
          turn_id, rev, response_key?, kind, reason?, detail}
session  {seq, ts_mono_ms, ts_wall_ms, unit, conn_id, state, usage{tokens_in,tokens_out,audio_s}}
gap      {from_seq, to_seq}            # 重放缓冲不足时说明缺口
ping     {}
```

- 每帧带 `seq` 与 `ts_mono_ms`；`hello` 帧后引擎每 15 s 发一次 `ping`。
- `boot_id` 每次进程启动生成（R9）：seq 与重放缓冲只在同一 boot 内有效；引擎重启后
  `Last-Event-ID` 跨 boot 时不重放，直接发 `gap` 由归档补齐。
- 引擎保留最近 512 条 `turn` 帧的重放缓冲。重连带 `Last-Event-ID` 时先重放；
  超出缓冲的由 console 从归档补齐，并下发 `gap` 帧。
- `expected_divergence`（R8）：会话级热更与模型重载造成的"运行态 ≠ 发布版本"是合法分歧，
  引擎附带原因与审计引用；前端显示徽标而非漂移告警，只有无解释的 `spec_hash` 不一致才告警。
- 背压：每连接一个有界队列（256）。满时先丢 `stats`，再丢 `session`，`turn` 最后丢且计数。
- `stats` 是状态量（最新值覆盖即恢复一致），`turn` 是事件量（带 seq）。
- console 后端订阅后做扇出（同一实例的多个浏览器订阅者共用一条到引擎的连接）与归档（turn 帧入库）。
- console → 浏览器同为 SSE，响应头 `X-Accel-Buffering: no`、`Cache-Control: no-cache`。

节点状态：`stalled` 判定 = 上游持续产出但本节点队列积压且 `last_s` 超阈值；
`degraded` = 运行期连续失败达到阈值；`disabled` = 启动期降级或运行期连续失败后禁用。

### 6.3 turn 帧的 kind 与数据来源

| kind                       | 来源                                                               | 是否新增           |
| -------------------------- | ---------------------------------------------------------------- | -------------- |
| `speech_started`           | `SpeechStartedEvent`，`reopened=true` 时 reason=`reopen`           | 否              |
| `speech_stopped`           | `SpeechStoppedEvent`                                             | 否              |
| `partial_transcription`    | `PartialTranscriptionEvent`（节流后镜像）                               | 否              |
| `stt_final` / `stt_failed` | `TranscriptionCompletedEvent` / `TranscriptionFailedEvent`       | 否              |
| `audio_input_completed`    | `AudioInputCompletedEvent`                                       | 否              |
| `llm_first_token`          | `TurnLatencyTracker.record_llm_ttft`                             | 新增：回调钩子        |
| `llm_first_tts`            | `record_llm_first_tts`                                           | 新增：回调钩子        |
| `tts_first_audio`          | `TTSResponseTimer.first_provider_audio`                          | 新增：回调钩子        |
| `vad_decision`             | Smart Turn 判定处                                                   | 新增：回调钩子        |
| `tool_call_ready`          | `AssistantToolCallReadyEvent`                                    | 否              |
| `response_done`            | `AssistantResponseDoneEvent` + TURN\_LATENCY metadata            | 否              |
| `response_failed`          | `ResponseFailedEvent`                                            | 否              |
| `barge_in`                 | `RealtimeService` 处理 `speech_started` 触发打断处，带被中断的 `response_key` | 新增：钩子          |
| `cancel`                   | `handle_response_cancel`，带 `cancel_generation`                   | 新增：钩子          |
| `drop_stale`               | `BaseHandler.should_process_input` 返回 False 处                    | 新增：计数 + 采样上报   |
| `node_error`               | `BaseHandler._run_loop` 异常分支                                     | 新增：计数 + 首次错误发帧 |

全部在 M5 交付（计数器部分在 M0）。未实现的 kind 在前端显示"未采集"，不显示空白。

### 6.4 回放与时钟锚点

turn 帧归档表 `pipeline_turn_event`（§8.4）。迁移后须重新生成 `alembic/sql/init-*.sql`
（`tests/unit/test_schema_sql.py` 会校验覆盖）。

- 事件轴从该表重建，回放/实时共用 §5.2 渲染组件。
- 音频联动现有 `ParamSessionClip`：点击泳道事件跳 clip 时间点。
- **时钟锚点**：引擎延迟量基于 `perf_counter()`（进程内单调钟），clip 是浏览器端采集，二者没有共同原点。
  协议：会话建立时浏览器上报 `client_t0`；引擎在首个事件回传 `(ts_mono_ms, ts_wall_ms)`；
  前端以 `ts_wall_ms` 对齐 clip 播放轴，误差在 ±50 ms 内可接受，超出时显示"对齐不确定"。
  适用范围（R7）：只有 console 前端会话上报 `client_t0` 且有 clip；外部 WS/WebRTC 会话
  不做时钟对齐，回放仅事件轴（无音频联动）。
- 归档范围默认只存 turn 帧（KB 级/轮），stats 帧不落库。
- 保留策略：按 `ts_wall_ms` 定期清理，默认 14 天，可配置。payload 中转写文本的写入受
  `log_transcripts` 门控，关闭时只存事件骨架。

### 6.5 干跑（mock run）

按当前草稿装配同一张图，模型 handler 全部换成 mock（impl 形态、端口连线、control 广播走与生产
完全相同的装配器代码路径——验证的是拓扑而非模型）。

- **在子进程执行**（R6）：console `POST /internal/mock/run` 携带 `{yaml_text}` → 引擎把文本写入
  **引擎本机**临时文件 → `subprocess.Popen` 启动 `python -m speech_to_speech.pipeline.dry_run --spec <file>`，
  硬超时 60 s。split 部署下 console 与引擎不同机，不依赖 console 侧文件路径。
- 子进程使用独立的模型监控实例，不共享生产 unit 的全局状态。
- mock 延迟参数来自目录区间（如 `stt: 0.3–0.8s`、`tts 首音: 0.15–0.4s`）。两种驱动：
  1. **干跑**：喂内置测试音频，输出每节点收发计数 + 事件序列 + 预估轮延迟区间。
  2. **供数回放**：把 §6.4 存档事件流/音频 clip 重放到 mock 图，验证拓扑改动对时序的影响。
     clip 音频由 console 从库中读出，经请求体 base64 分片传给引擎（`clip_audio_b64` 可选字段），
     引擎解码后喂入 mock 图；超过 8 MB 拒绝并提示裁剪。
- 子进程异常退出时，报告附带 stderr 尾部 4 KB。

### 6.6 单步调试（分级）

- **A 档 · 回放单步（M6 实装）**：事件序列帧进/退/跳 turn，检视器展示选中事件完整 payload，
  双栏对照事件轴与音频波形。纯前端+存档，零引擎风险。
- **B 档 · 活体干预（仅协议预留）**：对干跑子进程暂停节点出队、手动注入
  `response.create`/barge-in/`SESSION_END`。协议：`POST /internal/mock/step {node_id, action}`。
  该端点要求 `S2S_ENABLE_MOCK_INJECT=1`，默认关闭；M6 之前返回 501。
  不做生产 unit 的进程内断点——全双工时序 bug 多在挂起等待中变形，成本极高且结果不可信。

### 6.7 错误统计与延迟分布

- 错误：`node_error` 帧 + 现有 `response_failed`/`transcription_failed` 计数入库，
  按节点/类型聚合，计入发布检查清单"运行健康"栏。
- 延迟：复用 `TURN_LATENCY` 与 console 现有 `turn_latency` 表/indexer，新增按节点拆分的可视化
  （现有为轮级），直方图/分位图画在时序 tab 标尺上，不另建指标管道。

***

## 7. 模块划分

### 7.1 引擎（`src/speech_to_speech/`）

```
pipeline/
  spec/
    document.py      PipelineSpecV2 / NodeEntry 的 Pydantic 模型；key 顺序规范化
    lift_v1.py       lift_v1_to_v2()
    graph.py         ResolvedGraph、derive_edges()、跨节点约束
    diagnostics.py   Diagnostic、collect_diagnostics()
    diff.py          结构级 diff（两份文档 → 节点增删 / backend 变更 / 参数变更）
  node_registry.py   NodeSpec 注册表
  ports.py           PortRegistry（unit 持有：命名队列、分接器 Tap）
  assemble.py        assemble_graph()：按 ResolvedGraph 构造 handlers 与连线；unit.by_role()
  observe/
    metrics.py       有界环形缓冲 + 计数器
    sampler.py       进程级采样器
    mirror.py        非阻塞镜像队列
    clock.py         单调钟 ↔ 墙钟锚点对
  dry_run/           python -m speech_to_speech.pipeline.dry_run（子进程入口）
config.py            接受 schema_version 1|2；validate/resolve 同源
baseHandler.py       node_id / unit_index / 有界指标 / 错误计数 / 钩子
stage_rebuild.py     改用 PortRegistry 与角色查找
api/openai_realtime/internal_routes.py   /internal/* 端点
```

### 7.2 console 后端（`console/backend/app/`）

```
models/pipeline_draft.py                草稿表
models/pipeline_turn_event.py           turn 帧归档表
routers/pipeline.py                     草稿 / 校验 / diff / 发布 / catalog / graph / 事件流 / 干跑
services/pipeline_document_service.py   文档读写、key 规范化、v1→v2 升级预览
services/pipeline_validate_service.py   三模式校验调度
services/pipeline_diff_service.py       调引擎 diff；标注 startup / hot
services/pipeline_metrics_service.py    订阅 SSE、扇出、归档
services/pipeline_dryrun_service.py     触发子进程干跑、收集报告
services/validator_service.py           结构校验与引擎对齐（加 models、nodes）
services/publish_flow_service.py        新增 publish_document() 入口
alembic 迁移 + 重新生成 alembic/sql/init-*.sql
```

### 7.3 console 前端（`console/frontend/src/`）

```
views/PipelineView.vue
features/pipeline/
  model/types.ts             文档、目录、诊断、diff 的 TS 类型
  pipeline.viewmodel.ts      纯函数：文档↔画布投影、锚点合法性、路径映射、确定性布局、diff 高亮
  api/pipeline.ts
components/pipeline/
  CanvasTopology.vue         编辑态画布（路由级懒加载 Vue Flow）
  RuntimeTopology.vue        运行态只读拓扑（复用 TopoChart / PPipe）
  NodeInspector.vue          参数表单（复用 ParamField）
  TurnSwimlane.vue           泳道时序图（实时 / 回放共用）
  DiagnosticsDrawer.vue      校验错误列表
  PublishChecklist.vue       发布检查清单
i18n/locales/{zh-CN,en-US}/pipeline.ts
```

***

## 8. 接口定义

### 8.1 console API（`/api/pipeline/*`，需登录）

| 方法   | 路径                           | 请求                                                  | 响应                                                                                                 |
| ---- | ---------------------------- | --------------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| GET  | `/catalog`                   | `?instance_id=`                                     | `{mode, engine_version, node_types[], backends[], constraints[]}`                                  |
| GET  | `/draft`                     | `?profile=`                                         | `{profile, schema_version, base_version, draft_revision, live_version, document, dirty}`           |
| PUT  | `/draft`                     | `{profile, base_version, draft_revision, document}` | 200 / 409 `base_version_conflict` 或 `draft_revision_conflict`                                      |
| POST | `/draft/discard`             | `{profile}`                                         | 204                                                                                                |
| POST | `/validate`                  | `{profile, document, instance_id?}`                 | `{ok, mode, engine_version, diagnostics[], checks{}}`                                              |
| POST | `/diff`                      | `{profile, from, to}`                               | `{nodes[], params[], requires_restart, hot_applicable[]}`                                          |
| POST | `/upgrade/preview`           | `{profile}`                                         | `{document, changes[]}`                                                                            |
| POST | `/publish`                   | `{profile, base_version, note, instance_ids?}`      | 现有 publish 结果                                                                                      |
| GET  | `/graph`                     | `?instance_id=`                                     | `{instance_id, boot_id, spec_hash, schema_version, nodes[], edges[], drift, expected_divergence?}` |
| GET  | `/events`                    | `?instance_id=&profile=`                            | SSE，透传引擎帧                                                                                          |
| POST | `/dry-run`                   | `{profile, document}`                               | `{run_id}`                                                                                         |
| GET  | `/dry-run/{run_id}`          | —                                                   | `{status, report?}`                                                                                |
| GET  | `/sessions/{id}/turn-events` | —                                                   | 归档 turn 帧                                                                                          |

`from` / `to` 取 `{version: int}` 或 `{document: object}`，用于"草稿 vs 运行版本"或任意两版本的对比。
权限沿用现有角色划分：operator 可编辑草稿与校验，发布与丢弃需 admin。

### 8.2 引擎内部端点（`/internal/*`）

鉴权统一：`Authorization: Bearer $S2S_INTERNAL_TOKEN`，未配置 token 时全部返回 503。

| 方法   | 路径                | 请求                             | 响应                                                                                                                 |
| ---- | ----------------- | ------------------------------ | ------------------------------------------------------------------------------------------------------------------ |
| POST | `/validate`       | `{yaml_text, environ?}`        | `{ok, engine_version, supported_schema[], diagnostics[]}`                                                          |
| GET  | `/catalog`        | —                              | `{engine_version, node_types[], backends[], constraints[]}`                                                        |
| GET  | `/graph`          | —                              | `{spec_hash, boot_id, schema_version, nodes[{id,type,impl,backend,enabled,state}], edges[], expected_divergence?}` |
| GET  | `/metrics/stream` | `Last-Event-ID` 可选             | SSE                                                                                                                |
| POST | `/mock/run`       | `{yaml_text, clip_audio_b64?}` | `{run_id}`                                                                                                         |
| POST | `/mock/step`      | `{run_id, node_id, action}`    | M6 前返回 501                                                                                                         |

`/mock/*` 额外要求 `S2S_ENABLE_MOCK_INJECT=1`，默认关闭。

### 8.3 SSE 帧协议

见 §6.2。

### 8.4 数据表

```sql
pipeline_draft (
  id             INTEGER PK,
  profile        VARCHAR(64) UNIQUE NOT NULL,
  base_version   INTEGER NOT NULL,
  revision       INTEGER NOT NULL DEFAULT 1,   -- 草稿自身版本，每次 PUT +1（R3）
  schema_version INTEGER NOT NULL,
  document       JSON NOT NULL,          -- v2 文档全文
  updated_by     VARCHAR(64) NOT NULL,
  updated_at     TIMESTAMPTZ NOT NULL
)

pipeline_turn_event (
  id                BIGSERIAL PK,
  instance_id       VARCHAR(64) NOT NULL,
  profile           VARCHAR(64) NOT NULL,
  session_record_id INTEGER NULL,
  conn_id           VARCHAR(64),
  seq               BIGINT NOT NULL,
  ts_mono_ms        BIGINT,
  ts_wall_ms        BIGINT,
  unit              INTEGER,
  node_id           VARCHAR(64),
  turn_id           VARCHAR(64),
  rev               INTEGER,
  response_key      VARCHAR(64),
  kind              VARCHAR(32),
  payload_json      JSONB
);
CREATE INDEX ON pipeline_turn_event (instance_id, seq);
CREATE INDEX ON pipeline_turn_event (session_record_id, ts_wall_ms);
```

***

## 9. 关键交互流程

### 9.1 编辑 → 校验 → 发布

1. 进入 `/console/pipeline?profile=prod`。前端加载目录与草稿；无草稿时以 `live_version` 的文档为基线。
   若存在 ParamsView 的补丁草稿，弹窗确认二选一（R4）：
   - **合并**：把补丁按点路径 merge 进基线文档，作为画布草稿保存，同事务原子清空 `param_draft`，
     记审计（合并前后的参数 diff 可查）；
   - **丢弃补丁**：以纯基线进入画布，`param_draft` 清除记审计。
     不允许双草稿并存进入编辑态，避免发布时漏应用或双重应用。两条发布路径（补丁渲染与
     全文渲染）共用同一 key 规范化函数，同一逻辑配置产出字节一致。
2. 拖入节点 / 切换 backend / 改参数。viewmodel 把改动写成文档操作，防抖 500 ms `PUT /draft`
   （携带 `draft_revision`，不匹配时 409 提示 reload，不静默覆盖他人改动，R3）；
   本地即时校验只做锚点、类型、必填三项。
3. 点"校验"：`POST /validate`。实例在线走 engine 模式；离线走 runtime；包不可导入走 structural，且禁止发布。
4. 点"发布"：先 `POST /diff`，弹窗列出节点增删、backend 变更、参数变更，并标注"需重启 / 可热更"。
5. 确认后 `POST /publish`：
   - 检查 `base_version == live_version`，否则 409。
   - 检查目标引擎 `supported_schema`。
   - 渲染文档（复用 `dump_yaml`，env 类参数写入 `.env`）。
   - 走现有 写文件 → 校验 → 重启 → 探活 → 失败回滚 流程。
   - 写入 `param_version`（`yaml_text` 快照）与 `param_audit`。
6. 仅涉及 `effect: hot` 的参数时，清单提供"免重启应用"：调用现有热更流程，并记审计。

### 9.2 运行观测与漂移对账

1. 页面选定实例后建立 SSE，`hello` 帧带回 `spec_hash` 与 `boot_id`。
2. 前端比较三方的 `spec_hash`：草稿、已发布版本、运行实例。不一致时先看 `expected_divergence`（R8）：
   有解释（热更/模型重载，带审计引用）显示徽标；无解释才显示"运行态与发布版本不一致"告警，
   点开看结构 diff。
3. `stats` 帧驱动节点染色与队列深度；`turn` 帧驱动泳道图与当前 turn 游标。

### 9.3 回放

1. 从会话记录进入，按 `session_record_id` 拉取归档 turn 帧。
2. 按 §6.4 的时钟锚点对齐 clip 播放轴。
3. 泳道组件复用；点击事件跳到 clip 对应时间。

### 9.4 v1 → v2 升级

1. `POST /upgrade/preview` 返回升级后的文档与逐项变更。
2. 确认后作为新草稿保存，走正常校验与发布流程。

***

## 10. 边界场景与容错

| 场景                                               | 处理                                                                                           |
| ------------------------------------------------ | -------------------------------------------------------------------------------------------- |
| 主干节点 `process()` 运行期异常                           | `fail_turn`：计数，发 `node_error` 帧，发 `ResponseFailedEvent` 收尾 response；连续 3 次 → unit `degraded` |
| 内联节点（lipsync）运行期异常                               | `pass_through`：透传当前条目，发 `node_error`，连续失败后 `skip=True` 但保持线程在链上                              |
| 分接节点运行期异常                                        | `skip`：丢弃当轮结果；连续失败 → `disable_node`                                                          |
| 分接节点处理慢于上游                                       | 有界队列丢最旧并计数，永不阻塞主干                                                                            |
| `SESSION_END` 到达时分接节点仍有积压                        | 分接队列清空；主线上 `SESSION_END` 按原路径级联                                                              |
| 模型重载                                             | `StageRebuilder` 通过 `PortRegistry` 取真实队列，通过角色查找取 handler；重载后校验连线完整性                          |
| 占位节点被启用                                          | 校验错误；画布禁用开关并提示"当前引擎版本未实装"                                                                    |
| 发布时存在在途会话                                        | 清单显示 `/v1/pool` 的 `in_use`；提供"有会话时阻止发布"开关（默认开）                                               |
| 目标引擎不支持 v2                                       | `/internal/validate` 返回 `supported_schema: [1]`；console 拒绝发布并提示升级引擎                          |
| 多实例版本不一致                                         | 目录按实例缓存；画布顶部显示各实例版本，不一致时告警                                                                   |
| 实例离线                                             | 观测面板显示离线；校验降级到 runtime / structural；structural 禁发布，runtime 允许发布（重启步骤拉起实例，清单标注版本偏斜，R1）        |
| SSE 中途断开                                         | 重连带 `Last-Event-ID`；同 boot 内引擎重放，跨 boot 或超出缓冲由归档补；仍缺则发 `gap`                                 |
| console 重启                                       | 草稿在 DB 中不丢；SSE 自动重连                                                                          |
| 文件被手工修改                                          | `graph` 帧的 `spec_hash` 与版本不一致且无 `expected_divergence` → 漂移提示；发布时 base\_version + etag 双重校验   |
| 两人同时编辑同一草稿                                       | `draft_revision` 不匹配 → 409 `draft_revision_conflict`，前端提示 reload，不静默覆盖（R3）                   |
| `{env: NAME}` 缺失                                 | 发布前解析失败，定位到节点字段；错误信息不回显值                                                                     |
| macOS + `num_pipelines > 1` + live transcription | 校验 warning，说明引擎会强制关闭                                                                         |
| 视频节点启用但客户端没有视频轨                                  | `frame_extractor` 进入 idle，不报错；会话事件标 `vision: inactive`                                       |
| 干跑子进程超时或崩溃                                       | 60 s 硬超时终止；报告附 stderr 尾部；不占用在线 unit                                                          |

***

## 11. 性能策略

**引擎热路径**：见 §6.1，全部为有界结构。主线队列保持无界（不改现状）；分接队列有界丢最旧。

**SSE**：每连接有界队列；`stats` 批量帧；console 对同一实例只开一条到引擎的连接。

**前端**：泳道图超过 2000 个事件时切换为聚合柱状视图；画布节点数上限 32（目录约束），不需要虚拟化；
Vue Flow 随路由懒加载。

**干跑**：子进程、硬超时，不占用在线 unit。

***

## 12. 多端适配

| 维度              | 涉及对象                                      | 处理                                                         |
| --------------- | ----------------------------------------- | ---------------------------------------------------------- |
| 客户端接入端          | WebSocket、WebRTC、本地音频客户端                  | 都经 `RealtimeService`，事件与帧来源一致                              |
| 接入端（绕过 service） | LiveKit worker local ASR、嵌入式 agent、内嵌 SER | 不再扫描 `unit.handlers` 列表，改用 `unit.by_role("stt")`；装配器保证三者一致 |
| 平台              | Linux/CUDA、macOS（MLX 全局锁）、CPU-only、NPU    | 校验 warning 反映平台特例；资源徽标按平台取值；无 `nvidia-smi` 时显存预算跳过（现有行为）   |
| 部署形态            | split（pipeline:8765 + console:8010）、单进程   | 内部端点地址由现有配置决定；单进程形态走回环                                     |
| 反向代理            | SSE 经 console 反代                          | `X-Accel-Buffering: no`；心跳 15 s 防空闲断开                      |
| 浏览器             | 桌面优先                                      | 宽度 < 1024 px 时画布降级为节点列表 + 状态徽标；泳道图横向滚动                     |
| 键盘与读屏           | 画布、检视器、诊断抽屉                               | Tab 可达全部节点；节点 `role="treeitem"`；诊断列表可点击定位                  |
| 语言              | 全部界面文案                                    | zh-CN / en-US，沿用现有 i18n 约定                                 |

***

## 13. 技术选型

| 项     | 选型                                | 理由                                                     | 放弃的备选                 |
| ----- | --------------------------------- | ------------------------------------------------------ | --------------------- |
| 画布库   | Vue Flow                          | MIT、Vue 3 原生、无重传递依赖；布局受锚点约束                            | 自绘 SVG：拖拽、缩放、连线命中要自己写 |
| 配置模型  | Pydantic v2 模型 + 现有 dataclass 参数类 | 与 `BackendSpec.config_type` 校验链一致                      | JSON Schema 文件：多一份事实源 |
| 结构化诊断 | 自定义 `Diagnostic` 列表               | 需带 YAML 路径，并与 console 现有 `{field, message}` 对接         | —                     |
| 观测传输  | SSE（引擎→console、console→浏览器）       | 单向流、过反代简单、浏览器原生重连；console 已有 `live_transcripts` SSE 先例 | WebSocket：双向能力用不上     |
| 干跑    | 子进程 + 同一装配代码                      | 隔离 GIL 与全局状态                                           | 进程内 mock unit：干扰在线会话  |
| diff  | 引擎内结构级 diff + console 现有值级 diff   | 结构与参数分开展示                                              | —                     |
| 存档    | console 现有库（PostgreSQL / SQLite）  | 不引入新存储                                                 | 时序库：量级不需要             |

***

## 14. 落地路径

每个里程碑可独立合并、独立回滚。

| 里程碑                  | 内容                                                                                                                                                   | 验收                                                                                                                                     |
| -------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| **M0 引擎内部重构（行为不变）**  | `PortRegistry`、角色查找、`StageRebuilder` 改造、有界指标、`node_id`、`drop_stale`/`node_error` 计数器、VAD 入注册表                                                        | 现有测试全绿；按 AGENTS.md 跑 Big Bench Audio eval 无回归；重载后连线完整性有单测                                                                              |
| **M1 配置模型**          | schema\_version 2 增量、`lift_v1_to_v2`（含 block 键名校验）、`collect_diagnostics`、backend `vram_mb`、v2 失败策略运行期强制（`response_context_for` 钩子，R2）；console 结构校验对齐 | v1 profile 原样加载且异常行为不变；v1→v2 升级后再按 v1 读取语义等价；v2 `fail_turn` 收尾 response 有专项测试；按 AGENTS.md 跑 tool\_conversations 与 Big Bench Audio eval |
| **M2 内部端点**          | `/internal/catalog`、`/graph`、`/validate`（token fail-closed）                                                                                          | 端点契约测试                                                                                                                                 |
| **M3 console 后端**    | `pipeline_draft`（含 revision 并发防护）、双草稿合并协议、diff、`publish_document()`、升级预览                                                                             | 仿 `tests/integration/test_drafts.py`/`test_publish.py` 的集成测试；含并发 409 与补丁合并审计用例                                                         |
| **M4 编辑器**           | 拓扑画布、检视器、诊断回显、发布清单                                                                                                                                   | 画布切换 TTS backend、关闭 diarization 节点 → 校验 → 发布重启 → `/v1/realtime` 全链路对话正常                                                                |
| **M5 实时观测 + 全双工可视化** | 采样器、镜像、SSE、泳道图、状态带、漂移对账、§6.3 全部钩子                                                                                                                    | 真实会话可见 speech\_started → reopen → barge\_in → tts\_first\_audio；节点队列深度实时变化                                                             |
| **M6 回放与干跑**         | turn 帧归档、clip 联动、A 档单步、子进程干跑                                                                                                                         | 含占位节点的草稿干跑通过；对慢会话回放可定位瓶颈段                                                                                                              |
| **M7 视频实装**          | 前端上行视频帧（Realtime 协议扩展）、`frame_extractor` 实装（`vad.post`，on\_speech\_start 抽帧）、音画同步复用 viseme 扩展事件通道                                                    | 视频 + 语音混合会话端到端；占位节点 `impl` 换值后 spec/画布零迁移                                                                                              |

初版的 P0 被拆成 M0–M4：M0 不改任何用户可见行为，先消除隐式耦合，按图装配才有安全的地基。

### 风险与缓解

| 风险                                                | 等级 | 缓解                                                                                 |
| ------------------------------------------------- | -- | ---------------------------------------------------------------------------------- |
| M0 改动全双工核心（`_build_handlers` 与 turn/cancel 语义耦合深） | 高  | 行为保持重构：先让现有路径跑通全部测试（`tests/` 含 turn 语义专项），音频路径变更按 AGENTS.md 跑 Big Bench Audio eval |
| 配置同步回写覆盖                                          | 高  | base\_version + etag 双重校验；升级 v2 需预览确认，禁止静默覆盖                                       |
| 观测拖慢热路径                                           | 中  | 改动点逐项列出；有界结构；SSE 断开不影响 pipeline                                                    |
| 引擎与 console 版本偏斜                                  | 中  | 结果带 `engine_version` 与 `supported_schema`；v2 发布要求引擎声明支持                            |
| 泳道数据源缺失                                           | 中  | §6.3 逐项列出来源；未实现的 kind 显示"未采集"                                                      |
| 模型重载接到空队列                                         | 中  | M0 用单测复现并以 `PortRegistry` 根治                                                       |
| 干跑结果误导（mock 延迟 ≠ 真模型）                             | 中  | 报告标注"仅验证拓扑"；延迟区间取真实分位数                                                             |
| Vue Flow 依赖引入                                     | 低  | MIT、无传递重依赖；布局受锚点约束                                                                 |

取舍声明：放弃任意 DAG（换全双工时序可校验）、放弃生产 unit 的进程内真断点、
`edges` 不持久化、stats 帧不落库。

***

## 15. 关键能力与接口缺口总结

| #  | 缺口                | 补齐物                                                                  | 阶段            |    |
| -- | ----------------- | -------------------------------------------------------------------- | ------------- | :- |
| 1  | 拓扑硬编码、装配存在隐式耦合    | `PortRegistry` + 角色查找 + 按图装配器                                        | M0 / M2       |    |
| 2  | VAD 游离注册表、无节点类型抽象 | VAD 入注册表 + `node_registry`（端口/锚点/impl/失败策略）                          | M0 / M1       |    |
| 3  | 无节点身份             | `node_id` 贯穿 spec→handler→事件→观测帧                                     | M0            |    |
| 4  | 校验只在启动时、错误不可定位    | `collect_diagnostics` + `/internal/validate` + `/graph` + `/catalog` | M1 / M2       |    |
| 5  | 无图编辑界面            | Vue Flow 拓扑/时序双 tab + 检视器 + 发布检查清单                                   | M4            |    |
| 6  | 观测逐点打桩、无节点级面      | 有界指标 + 采样器 + SSE + turn 帧归档表                                         | M5 / M6       |    |
| 7  | 无全双工可视化           | turn/revision 泳道图 + 状态带（barge-in/投机重开/首音锚点）                          | M5            |    |
| 8  | 运行态漂移不可见          | `spec_hash` 三方对账                                                     | M5            |    |
| 9  | 无回放/干跑基础设施        | 事件存档联动 clip 回放 + 子进程干跑 + A 档单步                                       | M6            |    |
| 10 | 视频无挂接契约           | `frame_extractor` / `vision_captioner` 占位类型 + `image_batch` 流类       | M1 契约 / M7 实装 |    |
| 11 | 发布链对图无感知          | `pipeline_draft` + 结构 diff/回滚 + 升级预览                                 | M3            |    |
| 12 | console 与引擎结构校验漂移 | 结构校验接受 `models`、`nodes`、v1                                           | v2            | M1 |

***

## 16. 参考文件索引

- 引擎：`src/speech_to_speech/{baseHandler.py, s2s_pipeline.py, config.py, backend_registry.py, stage_rebuild.py, stage_context.py}`、
  `src/speech_to_speech/pipeline/{events.py, handler_types.py, queue_types.py, messages.py,
  speculative_turns.py, cancel_scope.py, turn_latency.py}`、
  `src/speech_to_speech/api/openai_realtime/{service.py, websocket_router.py, webrtc_session.py,
  pipeline_unit.py, model_reload.py, reload_assembly.py}`
- console：`console/backend/app/{routers,services,repositories,models}`、
  `console/frontend/src/{views,features/voice,components,router}`
- 配置与文档：`config/<profile>/prod.yaml`、`docs/parameter-catalog.yaml`、`docs/model-pipeline.md`、
  `docs/full-duplex-voice-pipeline-CN.md`、`docs/console-service.md`、`docs/deployment.md`
- 评审记录：`docs/superpowers/specs/2026-11-28-pipeline-editor-console-design-review.md`

***

## 17. 待核实项

M0 动工前确认：

1. `StageRebuilder._build_context` 用 `getattr(unit, "lm_processed_queue")` 取队列，而 `PipelineUnit`
   未声明该字段——重载后是否接到新建的空队列。用单测复现。
2. `docs/parameter-catalog.yaml` 的生成脚本位置，以确认新增 `nodes:` 展示段的正确写入方式。
3. emotion / voiceprint 的实际挂接关系，决定是否进入后续节点目录。
