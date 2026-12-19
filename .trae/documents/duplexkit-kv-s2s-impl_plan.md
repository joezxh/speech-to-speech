# DuplexKit KV 机制落地 speech-to-speech 全模块实施计划

> 制定日期：2026-12-20
> 依据文档：[duplexkit-kv-analysis-and-s2s-optimization-CN.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/scene/duplexkit-kv-analysis-and-s2s-optimization-CN.md)（含规格 A `duplex-kv` 后端 §4.7、规格 B `gemma4-mmproj` §4.8、规格 C token 级 LCP 差分 §4.9、Phase 0–3 计划 §4.4、验收阈值附录 B）
> 参照基线：`d:\projects\llm-runtime\DuplexKit\artect.md`
> 执行模式：Plan Mode 批准后一次性按序执行，中途不再发起交互提问；全部新增能力**默认关闭、纯增量、可一键回退**。

---

## 1. 仓库调研结论

### 1.1 目标文档状态

会话开始时目标文件为空，调研期间确认该文件已被写入完整技术方案（771 行，含 5 大部分 + 附录 A/B）。本计划以其为唯一需求基线；不修改该文档正文。

### 1.2 用户三大诉求与仓库现状的关系（重要）

用户诉求中的三块能力在本仓**已存在成熟实现**，本次不是从零重建，而是"核验不回归 + 增量落地 KV 优化规格"：

| 用户诉求 | 仓库现状（已存在） | 本次净新增 |
|---|---|---|
| ① 端到端 S2S 核心链路 | `src/speech_to_speech/` 完整引擎：`s2s_pipeline.py:433 _build_handlers()` 装配 VAD→STT→LLM→LMOutputProcessor→TTS；Realtime WS 入口 `api/openai_realtime/websocket_router.py:760`（`/v1/realtime`）；WebRTC、取消代际 `pipeline/cancel_scope.py`、投机话轮 `pipeline/speculative_turns.py`、prefetch 事务 `pipeline/messages.py` 均在 | 规格 C LCP 层、probe 旁路管理器、`duplex-kv` 与 `gemma4-mmproj` 两个可选 LLM 后端、内部观测/配置端点；**不重写主链路** |
| ② 控制台管理与调试 | `console/backend`（FastAPI，router 注册中心 `app/core/router_registry.py`，迁移头 `0058_metadata_dictionary_model.py`）+ `console/frontend`（Vue3 + TS + ant-design-vue，路由 `src/router/index.ts`，导航由 route meta 派生 `src/router/nav.ts`）；已有 turn-latency 观测全套（model/repo/service/indexer/router：`ops_turn_latency*.py`，indexer 每 5s 解析 `pipeline-stdout.log` 的 `TURN_LATENCY ` 机器行）、`/internal/config/patch` 热更新链、参数元数据目录 | 新增 `ops_kv_probe_event` 表/索引器/查询 API + 「KV 探测调试」视图（实时事件、概率、LCP 命中率、阈值/开关） |
| ③ 前端交互界面 | `demo/` 原生 JS 实时语音客户端（`index.html`/`main.js`/`ui/chat.js`/`turn-latency.js`），含 WS 事件分发与 node:test UI 测试 | demo 新增 KV probe 状态徽标/概率条/事件小窗（纯增量挂载，未知事件安全忽略） |

### 1.3 关键扩展锚点（已核实）

- 后端注册：[backend_registry.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/backend_registry.py#L140-L197) 的 `BackendCapabilities`（含 `supports_audio_input`/`supports_llm_proxy`）、`BackendSpec`、`_simple_handler_factory`（L294-324）、LLM 注册段 L644-682；`create_backend_handler` L272 负责可选依赖错误转换。
- Handler 上下文：`HandlerContext`（L151-167）携带 `cancel_scope/speculative_turns/queue_in/queue_out/stop_event`；LLM handler 在 `s2s_pipeline.py:585-604` 构造。
- 参数类目录：`src/speech_to_speech/arguments_classes/`（参考 `chat_completions_language_model_arguments.py`，dataclass + `hot=True`/scope metadata 模式）。
- 事件模型：`pipeline/events.py` 定义 `PipelineEvent` 及 `PartialTranscriptionEvent`/`SpeechStartedEvent`/`AssistantResponseDoneEvent` 等；观测设施在 `pipeline/observe/`（hooks/metrics/sse/mirror/sampler）。
- 延迟指标范式：`pipeline/turn_latency.py:15-43` 的 `TURN_LATENCY_METADATA_KEY` 与 `TURN_LATENCY ` 单行 JSON 机器日志；console 侧 `ops_turn_latency_indexer.py` 以 inode+offset 游标每 5s 解析 `pipeline-stdout.log`。**KV probe 观测完全复用此范式**。
- 热更新：引擎 `/internal/config/patch`（`websocket_router.py:1099-1168`）→ 各 handler `apply_config_update()`（如 `LLM/language_model.py:917-946`）；console 经现有代理链转发。
- LLM 代理：`api/openai_realtime/llm_proxy.py:140 mount_llm_proxy`、`:334 passthrough_endpoint`。
- Chat 失效点：`LLM/chat.py:1071 rollback_provisional_generation`、`:1101 compact_audio_history`、`:1712 _apply_compaction`（需加**附加式、默认 no-op** 的历史监听器，不改动既有逻辑）。
- 测试布局：引擎 `tests/`（`test_speculative_turns.py`、`openai_realtime/test_speculative_turn_protocol.py`、`test_backend_registry.py`、`test_config_patch_hot_reload.py`、`test_internal_endpoints.py`、`openai_realtime/test_llm_proxy.py` 等）；pytest 配置仅 `asyncio_mode = "auto"`（pyproject.toml:164-165）。console 后端测试在 `console/backend/tests/`（共享 conftest 播种完整 catalog，禁止最小 catalog 重灌）。前端 `vitest run` + `vue-tsc --noEmit`；demo `node --test`（package.json 已按 `test:ui`/`test:agents:*` 分组）。
- 迁移：当前头部 `0058_metadata_dictionary_model.py`，新迁移使用 `0059_` 前缀并正确链接 `down_revision`。

### 1.4 DuplexKit 可复用面（已核实，决定集成方式）

DuplexKit 的 `duplex_kit/llm/streaming_kv_server.py` 自带完整 HTTP/JSON + SSE 服务（`ThreadingHTTPServer`，默认 `127.0.0.1:8080`，L1347-1567），外部进程无需移植 ctypes 即可调用：

- `GET /health`、`GET /v1/duplex/profile`
- `POST /v1/duplex/reset`
- `POST /v1/duplex/turn/push_probe`（入参 `text` 或 `pcm_f32_b64`，返回 W/B/S/I 概率等）
- `POST /v1/duplex/turn/gen_bc`、`/turn/prefetch_first_clause`、`/turn/cancel`
- `POST /v1/duplex/turn/speak_stream`（**SSE**）、`/turn/tool_result_stream`（SSE）
- `POST /v1/duplex/turn/sync_interrupt`（STEER/YIELD 文本重写）
- `POST /v1/duplex/overlap/begin|push_probe|steer_stream(SSE)|end`

DuplexKit 侧已有 HTTP/SSE 客户端参考实现 `duplex_kit/runtime/streaming_kv_duplex.py:66-220`（`post_json`/`post_sse`/TCP_NODELAY）。

### 1.5 环境现实与诚实边界

- 当前为 Windows 工作区；仓内**不含** `duplex.cpp` 源码、`duplex.dll/llama.dll/mtmd.dll`、Gemma4 E4B+mmproj 权重，也无 ROCm/CUDA 工具链证据。规格 A/B 的**真实 GPU 端到端性能（TTFA<800ms、TTFT<200ms、STEER gap<200ms）无法在本环境实测**。
- 因此本次交付：所有软件模块**代码完整、默认关闭、可用 fake bridge/桩服务完成契约与逻辑测试**；真实 shim/Gemma 联调与性能验收作为现场部署门控写入部署文档，**不伪造性能结论**。
- 生产默认链路（`chat-completions` + 外部 OpenAI 兼容端点）保持不变；Route B（前缀键 + LCP 观测 + 非破坏式代理增强）在纯软件环境即可落地与测试。

---

## 2. 范围裁决

### 2.1 本次完整交付（批准后全部实现并自测）

1. **规格 C**：token 级 LCP 差分核心 + 每会话状态 + 版本/代际失效（纯 Python、零重依赖、完整单测）。
2. **KV probe 旁路管理器**：默认关闭；订阅已有转写/话轮观测缝，TEXT_ONLY 走 HTTP bridge；节流、epoch 作废、只产出候选事件，**不接管** CancelScope/Smart Turn 决策（Phase 1 定位）。
3. **Route A 适配层（代码完整）**：DuplexKit HTTP/SSE bridge client + `duplex-kv`、`gemma4-mmproj` 两个注册后端、参数类、模型卡片、两份增量 YAML 样例、环境自检脚本。
4. **观测与控制面**：`KV_PROBE ` 机器日志行 + 进程内 ring buffer + 引擎 `/internal/kv-probe/state|config`（复用 internal token）+ WS `kv_probe` 增量事件；console 后端迁移/模型/索引器/服务/路由/测试；console 前端「KV 探测调试」页（路由+导航+i18n+API+组件+测试）；demo 探测徽标/面板与 node 测试。
5. **Phase 2 协议脚手架（默认关闭）**：overlap probe / sync_interrupt 的 bridge 方法、管理器 overlap 分支与事件、demo 侧决策展示；**样本级音频淡出/分句拼接**仅在现有播放层确认有稳定边界时做最小实现，否则以文档门控交付，不破坏播放链路。
6. **部署说明**：新增 `docs/streaming-kv-probe-deployment-CN.md`（三路线启用、DuplexKit 服务启动、Windows/ROCm 与 Linux/CUDA 说明、console/demo 用法、回退开关、Phase 0 基线与验收方法）。
7. **回归验证**：引擎/console/前端/demo 定向测试 + 既有相关套件；按 AGENTS.md 要求尝试 tool-use conversation eval（若凭据/模型不可用则如实记录为待执行门控并给出命令）。

### 2.2 明确不做（防止范围蔓延与破坏）

- 不重写、不迁移现有 v1/v2 pipeline 配置格式；不动既有表结构（除新增 `0059` 表）；不做任何清理/删除操作（遵守项目硬约束：清理需负责人确认）。
- 不修改声纹、情感识别、TTS/STT 既有 handler 接口与配置；新增后端为独立注册项。
- 不在未实测情况下宣称达到附录 B 性能阈值；不提交 git commit（用户未要求）。
- 不把 `duplex_kv_*` ctypes ABI 原样移植进引擎进程作为主路径（见 D1）；仅保留可选 in-process 加载扩展点说明。
- 不手改 console 元数据播种 SQL/catalog 数据；新配置以独立配置面 + 引擎参数 dataclass 元数据为准，避免破坏 fail-closed 播种约束。

---

## 3. 总体设计与关键决策

### D1. Route A 集成形态：HTTP/SSE Bridge 优先，而非进程内 ctypes 移植

s2s 新增 `DuplexKVBridgeClient`（httpx，已随 openai 依赖存在；若环境无 httpx 则用 stdlib `urllib`+`http.client` 实现 SSE 读取，W0 确认依赖后定），对接 §1.4 的 DuplexKit brain server。理由：① 原生 DLL/驱动崩溃隔离在独立进程；② DuplexKit 已有稳定 HTTP 契约与参考客户端；③ 可用临时桩服务器在 Windows CI/本机完成全部契约测试；④ 满足规格 A4 "持有 StreamingKVBrain 或 in-process client" 中 client 形态。规格 A3 的"shim 绑定"由 DuplexKit 服务进程承载，s2s 侧提供 `scripts/check_duplex_kv_env.py` 做 URL 健康检查、可选 `DUPLEX_KV_SHIM_PATH`/DLL 探测与平台提示；真正的 Linux/CUDA `libduplex.so` 编译在部署文档中作为现场里程碑。

### D2. 两个新 LLM 后端的定位

- `duplex-kv`：队列契约 handler。把 s2s `GenerateResponseRequest`（system/history/user 文本）映射为 `reset`（system/tools/persona）→ `turn/push_probe(text)` 可选 → `turn/speak_stream`（SSE token）→ 复用现有 LM 输出事件形状（`AssistantOutputEvent`/文本增量/`AssistantResponseDoneEvent`）进入 `LMOutputProcessor` 与 TTS；cancel → `turn/cancel` + `CancelScope`。
- `gemma4-mmproj`：同一 bridge，差异在参数与音频通路：开启音频 tap 时把 VAD 渐进 PCM（float32、按 bridge 要求采样率，默认聚合到 ~240ms 块）base64 送入 `push_probe(pcm_f32_b64=...)`；bridge 以 `--text-only` 启动或 mmproj 缺失时自动降级 TEXT_ONLY + LCP（规格 B8）；可与 `--stt none` 组合，也可保留 STT 字幕旁路。
- 两者均 `supports_llm_proxy=False`、`supports_audio_input=True`；不替换任何默认后端。

### D3. 规格 C LCP：纯逻辑层 + 双执行路径

- `LLM/lcp_diff.py`：`compute_lcp(prev: Sequence[int], new: Sequence[int]) -> int`、`diff_tokens(...) -> LcpDiff(lcp, kept, tail, fully_hit)`；不绑定 tokenizer。
- `LLM/lcp_session_state.py`：每会话 `prefix_id/version/prev_tokens/body_start_pos/pos0/n_reused/n_decoded`；`apply_hypothesis(text, tokenizer)` 与 `invalidate(reason)`；保证连续 partial 下统计单调可解释。
- Route A：handler/manager 通过 bridge 表达 `text_sync` 语义（DuplexKit server 内部执行 `seq_rm`+decode），s2s 侧记录 `n_reused/n_decoded`。
- Route B：默认**非破坏式**——请求体仍为完整 messages，仅在 `llm_proxy` 出站请求附加 `x-s2s-prefix-id` 等观测头（对端忽略未知头）并记录 LCP/命中率；`kv_lcp_suffix_only`（默认 False）仅对显式 allowlist 的自建端点开启"只发 suffix"实验模式，且不得改变既有消息语义。
- 历史中段改写（compaction/audio compact/rollback）→ Chat 附加监听器触发 `invalidate("history_rewrite")`，`version++`、清空 `prev_tokens`，禁止部分 LCP 保留。

### D4. 旁路管理器与主链路的连接缝（不偷队列）

W0 先读 `STT/transcription_notifier.py`、`pipeline/observe/hooks.py`、`pipeline_unit.py` 确认现有观察者缝，按优先级选择：① 现有 observe hooks / 事件总线；② `TranscriptionNotifier` 的订阅者接口；③ 在 `s2s_pipeline.py` 装配处用附加回调注入。**禁止新增消费主队列消息的竞争者**。管理器输入：partial/final 转写文本、SpeechStarted/Stopped、可选 VAD 渐进 PCM；输出：`KVProbeEvent`（pipeline 事件模型 + WS 增量转发 + `KV_PROBE ` 机器日志 + ring buffer）。Phase 1 管理器**只读不决策**：不调用 cancel、不改变响应创建时机；prefetch 联动仅以"候选事件"暴露，是否接入 `ResponsePrefetchTransaction` 由显式配置 `kv_probe_prefetch_hint=False` 控制，默认关闭。

### D5. 观测链路完全复用 turn-latency 范式

引擎侧 `pipeline/kv_probe_observability.py`：
- `emit_kv_probe(payload)` 输出单行 `KV_PROBE {json}`（与 `TURN_LATENCY ` 同样的机器前缀、None 保留 null、字段版本化 `version=1`）；
- 进程内有界 ring buffer（默认 1000 条，线程安全）供 `/internal/kv-probe/state?session_id=&limit=` 与 console 实时面板；
- 统计聚合：事件计数、`lcp_hit_rate`、`probe_ms`、W/B/S/I 与 C/H/Y/T 最近概率、bridge 错误率。

console 侧新增 `ops_kv_probe_indexer.py`，复制 `ops_turn_latency_indexer.py` 的游标/轮转/坏行不致命策略，目标同为 `pipeline-stdout.log`，前缀 `KV_PROBE `，落新表 `ops_kv_probe_event`（JSON 列兼容 sqlite/postgres，索引 `ts/session_id/event_type`）。console 路由 `ops_kv_probe.py` 同时提供：① 历史分页/聚合（DB）；② 到引擎 `/internal/kv-probe/state`、`/config` 的受控代理（复用现有 internal token/代理配置与鉴权依赖）。

### D6. 配置体系

- 新增 `StreamingKVProbeArguments`（位置 W0 对照 `enable_llm_proxy`/`compact_history` 的实际声明模块，预计 `arguments_classes/module_arguments.py` + `config.py` + CLI），字段：
  `enable_streaming_kv_probe: bool=False`、`kv_probe_bridge_url: str="http://127.0.0.1:8080"`、`kv_probe_bridge_timeout_ms: int=1500`、`kv_probe_throttle_ms: int=240`、`kv_probe_min_interval_ms`、`kv_probe_enable_audio: bool=False`、`kv_probe_overlap_enabled: bool=False`、`kv_probe_controls_turn: bool=False`（Phase1 恒 false 的安全闸）、`kv_probe_prefetch_hint: bool=False`、`kv_lcp_enabled: bool=True`、`kv_lcp_suffix_only: bool=False`、`kv_lcp_allowed_hosts: str=""`、`kv_backchannel_threshold: float=0.92`、`kv_probe_ring_size: int=1000`。
- 新增 `DuplexKVLanguageModelArguments`：`bridge_url/timeout_ms/model/profile_name/n_ctx/n_seq_max/session_seq_group/reset_system_prompt/tools` 等；`Gemma4MmprojLanguageModelArguments`：`bridge_url/mmproj 由 server 侧管理、input_sample_rate=24000、chunk_ms=240、audio_open_prefix、text_only_fallback=True、stt_enabled`。
- 配置热更新：管理器配置对象实现 `apply_config_update(patch)` 并挂到 `/internal/config/patch` 的 `kv_probe` section（与现有 stage/unit_index 模式一致）；bridge URL/阈值等可热改，开关启停走同一钩子（停用时断开订阅、清空待发）。
- 两份 YAML 样例放 `config/duplex-kv/prod.yaml`、`config/gemma4-mmproj/prod.yaml`，**不修改** `config/split-2b/prod.yaml`。

### D7. Console 前端与 demo 集成约定

- Console：`router/index.ts` 在 `console` children 的 ops 段新增 `kv-probe` 路由（`navGroup:'ops'`、`navKey:'nav.kvProbe'`、`navIcon:'signal'` 或新增合法 icon union 成员并同步 `nav.ts` 类型）；新建 `views/KvProbeView.vue` + `components/kvprobe/*` + `api/kvProbe.ts` + store（如项目模式需要）；i18n 在现有 zh/en 字典文件补 `nav.kvProbe` 与页面键（W0 定位 `src/locales` 或 `src/i18n`）；所有下拉/选择器使用 `LabelledSelect` 并显式设置暗底亮字（项目硬性约定）；轮询优先（5s，与 indexer 同拍），实时段可用引擎 SSE 代理但不作为唯一数据源。
- demo：新增 `demo/kv-probe.js`（`createKvProbePanel()`、`handleKvProbeEvent()`），`index.html` 加可折叠容器与样式，`main.js` 的 WS 消息分派中对 `kv_probe`/`kv-probe` 类型调用（未知类型原本就应安全忽略，需先核实现有 default 分支）；`package.json` 的 `test:ui` 列表追加 `tests/kv-probe.test.mjs`。

### D8. 测试策略：全部以可在本环境运行为准

- 纯逻辑（LCP/状态/管理器聚合）用 pytest 直接测，无 GPU/网络依赖。
- bridge client 测试用 `http.server.ThreadingHTTPServer` 起**临时桩**（随机端口），覆盖 JSON、SSE 分帧、超时、500、连接拒绝映射。
- 两个后端 handler 用 fake client 注入，验证队列消息→bridge 调用→输出事件形状→cancel 路径；注册/卡片/参数用 `test_backend_registry.py` 同模式断言。
- console 后端测试复用 `console/backend/tests/conftest.py` 共享 client 与完整 catalog；迁移在测试库由 alembic/建表流程覆盖（遵循现有 conftest，不自行 reset 最小 catalog）。
- 前端测试遵循现有 `*.spec.ts`（Vue Test Utils + vitest + jsdom）；若 `nav.spec.ts`/`router.spec.ts` 对导航数量有精确断言，同步更新。
- demo 测试遵循现有 `tests/turn-latency-ui.test.mjs` 的 DOM 桩模式。

---

## 4. 文件与模块清单

### 4.1 新增（引擎）

| 路径 | 对应规格 | 职责 |
|---|---|---|
| `src/speech_to_speech/LLM/lcp_diff.py` | C1 | 纯 token LCP/尾部差分函数与 dataclass |
| `src/speech_to_speech/LLM/lcp_session_state.py` | C2 | 每会话 LCP/version/统计状态机 |
| `src/speech_to_speech/LLM/duplex_kv_bridge_client.py` | A3/A4/B3 | DuplexKit HTTP/JSON+SSE 客户端、异常类型、健康检查 |
| `src/speech_to_speech/LLM/duplex_kv_language_model_handler.py` | A4/A5/A7 | `duplex-kv` 队列契约 handler（reset/probe/speak/cancel） |
| `src/speech_to_speech/LLM/gemma4_mmproj_language_model_handler.py` | B3/B4/B5/B8 | 音频直喂 handler，TEXT_ONLY 降级 |
| `src/speech_to_speech/arguments_classes/duplex_kv_language_model_arguments.py` | A2 | 参数 dataclass + metadata |
| `src/speech_to_speech/arguments_classes/gemma4_mmproj_language_model_arguments.py` | B2 | 参数 dataclass + metadata |
| `src/speech_to_speech/arguments_classes/streaming_kv_probe_arguments.py` | P0-4 | 旁路/阈值/LCP/overlap 配置 |
| `src/speech_to_speech/pipeline/kv_probe_manager.py` | P1-2/P2-1 | 订阅、节流、epoch、候选事件、热更新、生命周期 |
| `src/speech_to_speech/pipeline/kv_probe_observability.py` | P3-4/C6 | `KV_PROBE ` 机器行、ring buffer、聚合快照 |
| `config/duplex-kv/prod.yaml` | A5 | 增量配置样例 |
| `config/gemma4-mmproj/prod.yaml` | B7 | 增量配置样例 |
| `scripts/check_duplex_kv_env.py` | A8 | bridge 健康检查 + shim/DLL/平台自检与构建指引 |
| `docs/streaming-kv-probe-deployment-CN.md` | 部署说明 | 启用/联调/验收/回退完整文档 |

引擎测试新增：`tests/test_lcp_diff.py`、`tests/test_lcp_session_state.py`、`tests/test_kv_probe_manager.py`、`tests/test_duplex_kv_bridge_client.py`、`tests/test_duplex_kv_backend.py`、`tests/test_gemma4_mmproj_backend.py`、`tests/test_kv_probe_internal_api.py`，并在必要时扩展 `tests/openai_realtime/test_llm_proxy.py`、`tests/test_chat.py`、`tests/test_config_patch_hot_reload.py`。

### 4.2 修改（引擎，均为附加式/默认关闭）

- `src/speech_to_speech/backend_registry.py`：LLM 注册段新增两个 `BackendSpec`（含 capabilities、models 卡片、required_extra 可选）。
- `src/speech_to_speech/s2s_pipeline.py`：构造 `KVProbeManager`（仅当开关启用）、接观察者缝、注入 HandlerContext 或 handler 工厂；关闭时零行为差异。
- `src/speech_to_speech/config.py`、`src/speech_to_speech/arguments_classes/module_arguments.py`（以 W0 实际声明位置为准）、CLI 入口：注册新参数与 `--enable_streaming_kv_probe` 等显式 flag。
- `src/speech_to_speech/pipeline/events.py`：新增 `KVProbeEvent`（及必要的 `KVProbeDecision`/`OverlapDecision` 载荷模型），保持既有事件不变。
- `src/speech_to_speech/LLM/chat.py`：新增轻量 history-change 监听接口（`add_history_listener`/移除），在三个失效点后以 try/except 保护调用；默认无监听器时零开销、零行为变化。
- `src/speech_to_speech/api/openai_realtime/llm_proxy.py`：经配置门控的 prefix-id 响应头/统计与（默认关闭的）suffix-only 实验路径。
- 引擎 internal 路由所在文件（W0 定位，预计 `websocket_router.py` 或 `agent_routes.py`/`server.py`）：新增 `/internal/kv-probe/state`、`/internal/kv-probe/config`，复用 `S2S_INTERNAL_TOKEN` 鉴权与现有 patch 聚合返回风格。
- WS 事件中继（`websocket_router.py`/`handlers/`）：把 `KVProbeEvent` 增量转发为客户端 `kv_probe` 事件（附加分支，不动既有事件）。
- `.env.example`：追加 `DUPLEX_KV_BRIDGE_URL`、`DUPLEX_KV_SHIM_PATH`（注释态）。

### 4.3 新增/修改（console 后端）

- 新增 `console/backend/alembic/versions/0059_ops_kv_probe_event.py`。
- 新增 `app/models/ops_kv_probe_event.py`、`app/repositories/ops_kv_probe_event_repository.py`、`app/schemas/ops_kv_probe.py`、`app/services/ops_kv_probe_service.py`、`app/services/ops_kv_probe_indexer.py`、`app/routers/ops_kv_probe.py`。
- 修改 `app/models/__init__.py`、`app/core/router_registry.py`（在 `ops_turn_latency.router` 后注册）。
- 测试：`console/backend/tests/test_kv_probe_indexer.py`、`test_ops_kv_probe_api.py`（命名以该目录现有约定为准）。

### 4.4 新增/修改（console 前端）

- 新增 `src/api/kvProbe.ts`、`src/views/KvProbeView.vue`、`src/components/kvprobe/KvProbeStatCards.vue`、`KvProbeEventTable.vue`、`KvProbeProbabilityBars.vue`、`KvProbeConfigDrawer.vue`（组件粒度可按实现合并）、`src/views/KvProbeView.spec.ts`。
- 修改 `src/router/index.ts`、`src/router/nav.ts`（仅当 icon union 需扩展）、i18n zh/en 字典、必要时 `src/api/client.ts` 同模式封装；如导航/路由测试有精确计数则同步。

### 4.5 修改（demo）

- 新增 `demo/kv-probe.js`、`demo/tests/kv-probe.test.mjs`；修改 `demo/index.html`、`demo/main.js`、`demo/styles*.css`（以实际样式文件为准）、`demo/package.json`（test:ui 追加）。

---

## 5. 依赖排序的实施步骤

### W0 — 基线与缝确认（先读后写，不改动）

1. 确认 Python 测试运行方式：仓库根 `uv run pytest` 或当前 `python -m pytest`（记录版本）；运行最小基线：`tests/test_backend_registry.py`、`tests/test_speculative_turns.py`、`tests/openai_realtime/test_llm_proxy.py`、`tests/test_internal_endpoints.py`、`tests/test_config_patch_hot_reload.py`，确认开工前为绿（若环境缺依赖，记录可运行子集）。
2. 精读并记录：`BaseLanguageModelHandler` 契约与一个参考 handler（chat-completions/openai）的队列循环与输出事件；`transcription_notifier.py`/`observe/hooks.py` 订阅缝；`/internal/config/patch` 路由与鉴权；WS 事件中继到客户端的分派表；`enable_llm_proxy`/`compact_history`/`enable_compaction` 的真实声明位置（全局 grep 已知 `enable_compaction` 在 src 下无命中，以 `compact_history` dataclass 字段为准，避免臆造）。
3. console：精读 `ops_turn_latency` 五件套 + `router_registry` + conftest；定位引擎 internal 代理链与 token 配置；定位前端 i18n 目录、API client、一个 ops 视图样板（TrafficView 或 turn-latency 组件，若存在）。
4. demo：精读 `main.js` WS 分派与 `tests/turn-latency-ui.test.mjs` DOM 桩模式。
5. 核对 alembic 头确为 `0058`；确认前端 `nav.spec.ts`/`router.spec.ts` 是否断言导航数量。

### W1 — 规格 C：LCP 核心（独立可测，无集成风险）

6. 实现 `lcp_diff.py` + `lcp_session_state.py`；编写完整单测（完全命中零增量、尾部新增、中文多字节 token 边界由注入 tokenizer 负责、中途改写整体失效、空序列、version 单调、统计字段）。
7. 运行新测试至全绿。

### W2 — Bridge client（DuplexKit HTTP/SSE 契约）

8. 实现 `duplex_kv_bridge_client.py`：`health/profile/reset/push_probe/gen_bc/prefetch/cancel/sync_interrupt/speak_stream/tool_result_stream/overlap_*`；统一超时、连接错误→`KVBridgeUnavailable`、非 2xx→带 body 摘要的异常；SSE 按 `data: ` 分帧解析并容忍心跳/注释行。
9. 用临时 `ThreadingHTTPServer` 桩写客户端测试（含 SSE 流式 token 序列与错误映射）。

### W3 — 观测基建 + probe 管理器 + 配置 + 引擎端点

10. 实现 `kv_probe_observability.py`（机器行 + ring + 快照聚合）与 `KVProbeEvent` 事件模型。
11. 实现 `streaming_kv_probe_arguments.py` 与配置装配（W0 定位的声明/CLI/config 链），默认关闭。
12. 实现 `kv_probe_manager.py`：订阅缝接入；partial 文本→`LcpSessionState`→节流 bridge `push_probe(text=...)`；可选音频块路径（默认关）；epoch/会话键强制含 `session_id`；cancel/compaction/final 生命周期失效；`apply_config_update` 热更新；所有外部调用 try/except 后只发 `error` 事件，绝不影响主流水线。
13. 在 `s2s_pipeline.py` 以开关装配；关闭时不创建管理器、不订阅。
14. 新增 `/internal/kv-probe/state` 与 `/config`（GET/PATCH，复用 internal 鉴权与 patch 聚合风格）；WS 增量转发 `kv_probe` 事件。
15. 写管理器/端点/热更新测试（fake bridge；断言开关关闭时无任何调用与订阅；断言 patch 阈值生效；断言会话隔离）。

### W4 — 规格 A/B：两个 LLM 后端

16. 实现 `duplex_kv_language_model_arguments.py`、`duplex_kv_language_model_handler.py`：严格按 W0 记录的 handler 契约消费队列、产出既有输出事件；system/tools 映射到 `reset`；`speak_stream` SSE token 接入既有分句/输出路径；cancel 联动 bridge 与 CancelScope；bridge 不可用时按仓库错误规范抛出可操作错误（指向 bridge URL/部署文档），支持惰性导入。
17. 实现 `gemma4_mmproj_language_model_arguments.py`、`gemma4_mmproj_language_model_handler.py`：音频块聚合（~240ms/可配采样率）、TEXT_ONLY 降级日志与切换；与 STT 旁路共存，不破坏声纹/情感链路。
18. 在 `backend_registry.py` 注册两个 `BackendSpec` 与内置 model card（遵循 `builtin.py`/model_registry 现有卡片约定；LLM 无需音色写入）；补充 `config/duplex-kv/prod.yaml`、`config/gemma4-mmproj/prod.yaml` 与 `.env.example`。
19. 写注册/卡片/参数测试与 handler fake-client 契约测试（队列输入→bridge 请求序列→输出事件→cancel）。

### W5 — Chat 失效监听 + Route B 代理增强（保守）

20. 在 `chat.py` 三个失效点加附加监听器钩子（默认 no-op、异常隔离），管理器订阅后做 `version++/invalidate`；扩展 `tests/test_chat.py` 验证监听器被调用且原行为/返回不变。
21. `llm_proxy.py` 增加门控的 prefix-id/LCP 观测（默认仅附加无害请求/响应头与机器统计）；suffix-only 路径默认关闭且要求 host allowlist；扩展 `test_llm_proxy.py` 断言默认请求体与现状字节级等价（除新增对端可忽略头外）。

### W6 — console 后端观测面

22. 新增 `0059_ops_kv_probe_event.py`（upgrade/downgrade、sqlite+postgres 兼容、索引）；model/repository/schema/service。
23. 复制 turn-latency indexer 游标模式实现 `ops_kv_probe_indexer.py`（`KV_PROBE ` 前缀、坏行计数不致命、轮转 inode 处理），并按现有 indexer 启动方式注册（W0 确认是 lifespan/调度器）。
24. 实现 `ops_kv_probe.py`：列表/详情/聚合 + 引擎 state/config 代理；鉴权依赖与 `ops_turn_latency` 一致；在 `router_registry.py` 与 `models/__init__.py` 注册。
25. 写 indexer 解析测试与 API 测试（共享 conftest；覆盖鉴权、分页、session 过滤、配置代理成功/引擎不可达的降级信封）。

### W7 — console 前端「KV 探测调试」页

26. 新增 `api/kvProbe.ts`（复用现有 axios client/信封/错误提示）；路由 + 导航 meta + zh/en i18n；如导航测试有计数断言则更新。
27. 实现 `KvProbeView.vue` 与子组件：顶部开关与 bridge 连接状态、统计卡片（事件数/命中率/p50 probe_ms/错误率）、W/B/S/I 与 C/H/Y/T 概率条、事件表（时间/session/类型/lcp/decoded/probe_ms/决策）、配置抽屉（节流/阈值/音频/overlap/suffix-only/allowlist，含「保存并热更新」）；5s 轮询 + 手动刷新；遵守暗色对比度与 LabelledSelect 约定。
28. 写视图/组件测试（mock api；渲染事件行、概率条、开关与表单校验）；运行 `vitest`、`vue-tsc --noEmit`、`eslint` 与 build。

### W8 — demo 探测面板

29. 实现 `demo/kv-probe.js`（徽标：最近 W/B/S/I 决策与置信度、LCP 命中率、bridge 状态；可折叠最近 20 条事件），`index.html`/样式挂载，`main.js` 分派 `kv_probe` 事件；确保未知事件/无字段时不报错、不影响对话与音频。
30. 新增 `demo/tests/kv-probe.test.mjs`（事件渲染、降级空态、折叠、未知事件安全），加入 `test:ui`；运行 demo 测试。

### W9 — 全量回归、文档、交付报告

31. 运行 §6 全部验证命令并修复至绿；对改动模块跑 GetDiagnostics。
32. 撰写 `docs/streaming-kv-probe-deployment-CN.md`：架构与数据流、配置项表（名称/类型/默认/取值/生效方式，遵循项目参数文档五属性约定）、三种启用路径（Route B 现有端点 / duplex-kv bridge / gemma4-mmproj）、DuplexKit server 与模型启动命令、Windows/ROCm 与 Linux/CUDA 现场构建说明、console 与 demo 用法、回退（关 flag/切回 chat-completions）、Phase 0 基线采样方法（≥50 cold+50 warm、固定话术、TTFA/TTFT 口径对齐 `docs/response-latency.md`）、附录 B 阈值的验收记录表（留空待实测）。
33. 按 AGENTS.md Evals 要求尝试 tool-use conversation eval（`python -m speech_to_speech.evals.tool_conversations` 对 main 与改动分别运行并 compare）；若因外部模型/凭据不可运行，在最终报告与部署文档中明确列为待执行门控，附命令与判定方法，不谎称通过。
34. 输出完成总结：新增/修改文件清单、测试命令与结果、已知硬件门控、回退方法。

---

## 6. 验证方案

### 6.1 引擎定向测试（Windows 本环境）

```powershell
python -m pytest tests/test_lcp_diff.py tests/test_lcp_session_state.py `
  tests/test_kv_probe_manager.py tests/test_duplex_kv_bridge_client.py `
  tests/test_duplex_kv_backend.py tests/test_gemma4_mmproj_backend.py `
  tests/test_kv_probe_internal_api.py -q
python -m pytest tests/test_backend_registry.py tests/test_config_patch_hot_reload.py `
  tests/test_chat.py tests/test_internal_endpoints.py tests/test_observe_hooks.py `
  tests/test_observe_sse.py tests/openai_realtime/test_llm_proxy.py `
  tests/openai_realtime/test_speculative_turn_protocol.py `
  tests/openai_realtime/test_cancel_and_retry.py tests/test_console_mount.py -q
```

（若仓库使用 uv，则统一改为 `uv run pytest ...`；W0 确定。）

### 6.2 console 后端

```powershell
cd console/backend
.\.venv\Scripts\python.exe -m pytest tests/test_kv_probe_indexer.py tests/test_ops_kv_probe_api.py -q
# 以及现有 turn-latency/路由注册相关回归
.\.venv\Scripts\python.exe -m pytest tests -k "turn_latency or router or migration" -q
```

### 6.3 console 前端

```powershell
cd console/frontend
npm run test
npm run lint
npm run build
```

### 6.4 demo

```powershell
cd demo
npm run test:ui
```

### 6.5 端到端与验收分层

- **本机可做**：启动引擎（默认配置）确认无配置回归、`/internal/kv-probe/state` 在开关关闭时返回 disabled；以桩 bridge 跑通"假 partial→probe 事件→WS 转发→console 索引/页面→demo 面板"全链路（可用测试夹具或本地桩进程）。
- **现场硬件门控（部署文档给步骤，不在本环境声称结果）**：Windows/ROCm 启动 DuplexKit `streaming_kv_server.py`（Gemma4 profile）→ `scripts/check_duplex_kv_env.py` 通过 → s2s 以 `duplex-kv`/`gemma4-mmproj` 启动 → 真实对话验证 cancel/打断/降级；按 Phase 0 基线与附录 B 阈值（TTFA p50<0.8s、命中 TTFT p50<200ms、命中率≥80%、误打断率不高于 Smart Turn 基线、灰度关闭回退 ±5%）采样验收。
- **Eval 门控**：涉及 LLM backend 新增与 Chat 改动，按 AGENTS.md 运行 tool-use conversation eval 对比 main。

---

## 7. 风险与缓解

| 风险 | 缓解 |
|---|---|
| 观察者缝选择不当影响主队列/主链路 | W0 先核实 notifier/hooks；只订阅不消费；管理器异常全隔离；开关默认关，关闭即无实例无订阅；回归 speculative/cancel/realtime 套件 |
| 新 LLM handler 与队列契约/输出事件不一致导致 TTS 无输出 | 严格照抄参考 handler 的事件形状；fake client 契约测试覆盖 queue_in/out 与 LMOutputProcessor 衔接；未通过契约测试不注册为可用卡片（或标记 experimental） |
| bridge 进程/硬件不可用导致后端报错不可操作 | 健康检查脚本 + 错误信息指向 bridge URL 与部署文档；后端仅在显式选择时加载，不影响默认后端；TEXT_ONLY/Route B 降级路径 |
| LCP tokenizer 不一致造成前缀误命中 | LCP 只在注入 tokenizer 的 token 序列上计算；tokenizer 缺失/编码校验失败时禁用 LCP 并退化为完整请求；禁止字符串前缀近似 |
| suffix-only 破坏 OpenAI 协议/语义 | 默认关闭；默认仅附加可忽略请求头且请求体保持完整；开启需 host allowlist 与显式配置；`test_llm_proxy.py` 断言默认请求体不变 |
| Chat 监听器钩子引入回归 | 附加式接口、try/except 隔离、默认 no-op；`test_chat.py` 断言原调用顺序与返回；不改动 compaction 本身逻辑 |
| 迁移与现有 0058 头/双库兼容冲突 | 新迁移链 0058→0059；JSON 列沿用 ops_turn_latency 兼容写法；console 测试走共享 conftest，不重灌 catalog |
| 前端导航/i18n/暗色规范破坏 | 路由 meta 派生导航；同步 nav/router spec；LabelledSelect + 显式暗底色；vue-tsc/eslint/build 全过 |
| 性能数字无法在本环境验证 | 不伪造；交付机器指标与基线采样工具/文档；阈值标注"待 Phase 0 实测冻结"；报告区分"已自测"与"现场门控" |
| 范围过大单次执行失控 | 严格按 W1→W9 批次推进，每批测试转绿再进入下一批；若某批发现架构性阻塞，保留默认关闭与测试，记录阻塞点并继续无依赖批次，最终如实汇报 |
| 多会话串话 | 所有 segment/状态/ring 键强制含 session_id；bridge 序列组映射表 + 单一锁；管理器并发测试模拟双会话 |
| 违反仓库管理约束 | 不 commit、不做未确认清理、不改默认 YAML/既有表/声纹情感接口；新增能力全部独立增量 |

---

## 8. 需求—交付对照

| 用户/文档要求 | 交付物 | 验证 |
|---|---|---|
| 端到端 S2S 核心链路低延迟高流畅（诉求①） | 主链路零改写 + 旁路 probe/LCP/两后端；默认路径行为不变 | 既有 realtime/speculative/cancel 测试 + 桩 bridge 全链路；硬件性能门控文档化 |
| 控制台运行监控/参数配置/日志（诉求②） | `ops_kv_probe_*` 全套 + 「KV 探测调试」页（实时事件、概率、命中率、热更新配置、历史查询）；复用现有日志查看 | console pytest + vitest/build |
| 前端语音输入/实时响应/交互控制（诉求③） | demo 新增 probe 面板且不破坏现有语音对话；console 调试页 | demo node:test + 手动/Playwright 可选验证 |
| 遵循文档架构/接口/性能指标 | 严格按 §4.7 A1–A8、§4.8 B1–B8、§4.9 C1–C6 与附录 B；HTTP 契约对齐 DuplexKit `streaming_kv_server.py` | 契约测试 + 部署文档验收表 |
| 模块兼容与数据流转正确 | 事件经 `KVProbeEvent→机器行/indexer→DB→API→页面` 与 `→WS→demo` 两条链；配置经 `/internal/config/patch` 热更新 | 端到端夹具测试 + 回归套件 |
| 功能联调与基础测试 | §6 全部命令；Eval 门控如实标注 | 测试输出与最终报告 |
| 可直接运行的完整代码 + 部署说明 | 全部代码落地、默认配置可启动；`docs/streaming-kv-probe-deployment-CN.md` 含启动/配置/回退/验收 | 启动冒烟 + 文档评审 |

---

## 9. 批准后执行约定

- 批准即视为授权按 W0–W9 顺序完成全部软件工作并运行验证命令；执行中仅在出现**与本计划实质冲突的架构发现**时暂停并更新计划、重新请求批准。
- 全部完成后输出：变更文件清单（带可点击链接）、测试与构建结果原文摘要、未通过/环境受限项与原因、硬件现场验收清单、回退步骤。
