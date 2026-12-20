# Streaming KV Probe / DuplexKit 对接部署与验收指南

> 对应技术方案：[`docs/scene/duplexkit-kv-analysis-and-s2s-optimization-CN.md`](./scene/duplexkit-kv-analysis-and-s2s-optimization-CN.md)
> （规格 A `duplex-kv` 后端 §4.7、规格 B `gemma4-mmproj` 后端 §4.8、规格 C token 级 LCP §4.9、Phase 0–3、附录 B 阈值）。
>
> **本指南描述的全部新能力默认关闭、纯增量、可回退**：不显式开启时，语音主链路、默认 `chat-completions` LLM、控制台既有页面与 demo 原有行为均不变。

---

## 1. 架构与两条数据链

本次落地不改动 S2S 主队列/主响应逻辑，而是在主管线旁挂一条**只读探测与观测面**，并以两个显式选择的新 LLM 后端对接 DuplexKit 进程隔离桥接服务。

```text
麦克风/浏览器
     │ PCM / WebRTC / WebSocket
     ▼
speech-to-speech pipeline（VAD→STT→Chat→LLM Proxy→TTS）
     │
     ├─(1) 旁路监听（异常隔离，绝不阻塞主队列）
     │      PartialTranscription / TranscriptionCompleted /
     │      SpeechStarted / SpeechStopped / Chat 历史失效
     │      ▼
     │  KVProbeManager（节流、epoch/session、LCP 统计、热更新）
     │      ├──► KVProbeEvent（pipeline 事件总线）
     │      │      ├──► 机器日志行  KV_PROBE <紧凑 JSON>
     │      │      │      └──► console indexer（5s 游标轮询）
     │      │      │             └──► ops_kv_probe_event 表（迁移 0059）
     │      │      │                    └──► /api/v1/ops/kv-probe/*
     │      │      │                           └──► 控制台「KV 探测调试」页
     │      │      └──► WS kv_probe 帧 / SSE /internal/kv-probe/stream
     │      │             └──► demo 右下角 KV 面板
     │      └──► DuplexKit bridge client（HTTP/SSE，127.0.0.1:8080）
     │             └──► duplex_kit.llm.streaming_kv_server（Gemma4 E4B/mmproj）
     │
     └─(2) 显式选择的 LLM 后端（默认不加载）
            ├── chat-completions / responses-api（默认；Route B 仅附加观测头）
            ├── duplex-kv        （文本/工具 → DuplexKit /v1/duplex/*）
            └── gemma4-mmproj    （音频块直喂 + TEXT_ONLY 降级）
```

### 1.1 数据链一：落库与控制台（运维/调试）

`KVProbeEvent` → logger `speech_to_speech.pipeline.kv_probe` 输出前缀精确为 `KV_PROBE ` 的单行 JSON → console 后端 `ops_kv_probe_indexer` 以 inode+offset 游标增量读取 `pipeline-stdout.log` → 写入 `ops_kv_probe_event`（迁移 `0059_ops_kv_probe_event`）→ `/api/v1/ops/kv-probe/events|stats` 与引擎实时代理 `/state|/config` → 控制台页面 5 秒轮询渲染。

### 1.2 数据链二：实时推送（demo / 调试）

`KVProbeEvent` → 进程内 `ProbeBroker`（有界队列，满时丢最旧）→ 引擎 WebSocket 按 `session_id` 过滤后以 `kv_probe` 帧转发；也可经 SSE `GET /internal/kv-probe/stream` 订阅。demo 的 `s2s-realtime-client.js` 识别 `kv_probe`/`kv-probe` 帧并派发 `kv-probe` CustomEvent，由 `demo/kv-probe.js` 渲染。

### 1.3 机器日志事件契约

- logger 名：`speech_to_speech.pipeline.kv_probe`；INFO 级；行前缀：`KV_PROBE `（后接 `ensure_ascii=False`、`separators=(',',':')` 的紧凑 JSON，允许日志系统在前面叠加时间戳）。
- 信封键：`version=1`、`type="kv_probe"`、`event_type`、`session_id`、`turn_id`、`turn_revision`、`ts`、`lcp`、`probe_ms`、`decision`、`probabilities{W,B,S,I}`、`bridge{...}`。
- `event_type` 取值：`partial_probe`、`final_probe`、`decision`、`error`、`lcp_invalidate`、`overlap_probe`、`lcp_headers`。
- `lcp` 键：`mode`（注入真实 tokenizer 后为 token 模式；未注入时为 `char_fallback` Unicode 码点模式）、`prefix_id`、`version`、`kept_tokens`、`tail_tokens`、`fully_hit`、`n_reused`、`n_decoded`。

### 1.4 两个设置的区别：观测旁路开关 vs 生成后端选择

交付后最容易混淆的是两个相互独立的设置，它们位于完全不同的层面：**`--enable_streaming_kv_probe` 是"观测旁路开关"，`--llm_backend duplex-kv|gemma4-mmproj` 是"替换生成引擎的后端选择"**。默认配置下两者都不启用，链路与改动前完全一致。

**设置一：`--enable_streaming_kv_probe`（仪表盘 / 影子探针，不接管生成）**

- 代码门控在 `src/speech_to_speech/pipeline/kv_probe_manager.py` 的 `install_kv_probe_manager()`：不显式开启时直接返回 `None`，不注册监听器、不起线程、不改队列；环境变量 `DUPLEX_KV_BRIDGE_URL` 只能覆盖 bridge 地址，不能代替开启。
- 开启后挂载一条 **Phase 1 只读观测/探测旁路**：订阅临时/最终转写、说话起止、音频帧、话轮取消、历史失效等观察缝；计算 Token LCP（规格 C，无真实 tokenizer 时退化为 `char_fallback`）；按节流参数（默认 `kv_probe_throttle_ms=240`、`kv_probe_min_interval_ms=120`）向 bridge `/v1/duplex/turn/push_probe` 发影子探测，取得 W/B/S/I 概率。
- 数据经 `KV_PROBE ` 机器日志、RingBuffer、SSE Broker、`/internal/kv-probe/*` 端点流向 Console「KV 探测调试」页与 demo 面板（Console 索引器可落库，迁移 0059）。
- **明确不做**：`controls_turn_active` 恒为 `false`，不接管话轮、不发 `bridge.cancel`、不改写 LLM 请求/响应；`kv_probe_controls_turn`、`kv_probe_prefetch_hint` 是 Phase 2 预留字段，当前被忽略；音频转发、overlap 探测、suffix-only 改写默认全关（suffix-only 还需 host 命中 `kv_lcp_allowed_hosts` 双闸）。
- 除主开关外的 13 个字段支持 `PATCH /internal/kv-probe/config` 热更新；bridge 不可达只产生 `error` 观测事件并被异常隔离，不影响正常通话。

**设置二：`--llm_backend duplex-kv` / `gemma4-mmproj`（直接更换生成回复的 LLM 后端）**

- 这不是功能开关，而是 LLM 阶段的**启动期后端选型**（默认仍是原有 `chat-completions` 等后端），通过 CLI 或 YAML `stages.llm.backend` 确定，不支持热切换。
- `duplex-kv`（`supports_audio_input=False`，文本全双工）：多轮历史压平为 persona → `reset` 建会话 → 末条用户文本 `push_probe(text=...)` → `speak_stream` SSE 的 token 转 `LLMResponseChunk` → 复用现有分句/TTS 出声；取消联动 `/v1/duplex/turn/cancel`。
- `gemma4-mmproj`（`supports_audio_input=True`，多模态）：PCM 按 `chunk_ms`（默认 240ms）切成小端 float32-base64 块逐块直喂；仅当 bridge 返回 400/415/501 且响应体含音频能力标记时，按 `text_only_fallback=true` 一次性降级文本。**当前不重采样**，现场须保证上游 PCM 采样率与 mmproj profile（约 24kHz）一致，详见 §6.4。
- 需要独立运行的 DuplexKit `streaming_kv_server` 与 GPU/原生库资产，可用 `scripts/check_duplex_kv_env.py` 自检；当前这两个后端**不发 `KV_PROBE` 事件**，bridge 不返回 usage（无 `TokenUsage`），`tool_call` 事件仅记日志（`enable_tools` 默认 `false`）。

**组合矩阵**

| 组合 | 谁生成回复 | KV 观测 / Console 页 | 适用场景 |
|---|---|---|---|
| 两个都不设 | 原 LLM 后端，完全原链路 | 无 | 生产默认、回退态 |
| 仅 `--enable_streaming_kv_probe` | 仍是原 LLM | 有：LCP 统计 + 对 bridge 的影子 W/B/S/I 探测 + 全套面板/日志 | 灰度量化优化收益（Phase 0/1），风险最低 |
| 仅 `--llm_backend duplex-kv/gemma4-mmproj` | DuplexKit bridge | 无管理器，Console KV 页为 `enabled=false` 空态；看 s2s/bridge 双侧日志 | 真机验证 DuplexKit 全双工生成与打断 |
| 两者同时开 | DuplexKit | 管理器对同一 bridge 再发一路探测 | 能启动但**未做联合验证**：会话键体系不同（管理器用传输 `conn_id`，handler 优先 `trace_session_id` 否则 uuid），会产生两路独立 `push_probe` 负载与两套 KV 状态，不建议现场这样用，二选一即可；详见 §6.4「观测面边界与避免双路探测」 |

一句话类比：**`enable_streaming_kv_probe` 是给现有车辆装行车记录仪和副驾仪表（只看、只做影子测算，不碰方向盘）；`--llm_backend duplex-kv/gemma4-mmproj` 是直接换一台 DuplexKit 发动机来驱动整车。**

---

## 2. 新增组件清单

### 2.1 引擎（`src/speech_to_speech/`）

| 文件 | 职责 |
|---|---|
| `LLM/lcp_diff.py` | 纯函数 `compute_lcp` / `diff_tokens` / `LcpDiff` |
| `LLM/lcp_session_state.py` | 每会话前缀版本、复用/解码计数、假设应用与失效（线程安全） |
| `LLM/duplex_kv_bridge_client.py` | DuplexKit bridge 的 httpx 客户端（`trust_env=False`，SSE 解析，异常体系） |
| `pipeline/kv_probe_observability.py` | `KV_PROBE` 机器行、有界 `RingBuffer`、`ProbeBroker` 单例与 `summarize` |
| `pipeline/kv_probe_manager.py` | `KVProbeManager`、进程单例、安装/绑定助手、管线事件监听映射 |
| `arguments_classes/streaming_kv_probe_arguments.py` | 14 个配置字段、`KV_PROBE_FIELD_NAMES`、`kv_probe_default_config()` |
| `LLM/duplex_kv_language_model_handler.py`、`arguments_classes/duplex_kv_language_model_arguments.py` | 规格 A 后端（显式 `--llm_backend duplex-kv`） |
| `LLM/gemma4_mmproj_language_model_handler.py`、`arguments_classes/gemma4_mmproj_language_model_arguments.py` | 规格 B 后端（显式 `--llm_backend gemma4-mmproj`） |
| `backend_registry.py` | 注册上述两个 `BackendSpec`（`duplex-kv` 不支持音频直喂；`gemma4-mmproj` 支持，二者均 `supports_llm_proxy=False`） |
| `models/builtin.py`、`tests/test_model_registry.py` | 新增 2 张 `status=planned` 模型卡（`duplex-kv-default`、`gemma4-mmproj-default`）并同步目录计数测试 |
| `config/duplex-kv/prod.yaml`、`config/gemma4-mmproj/prod.yaml` | 可直接 `-f` 加载的最小 pipeline profile（各含单条 pipeline `primary`；**不修改** `config/split-2b/prod.yaml`），VAD/STT/TTS 沿用 silero/openai 骨架；完整生产配置可从 `config/local/prod.yaml` 复制后仅替换 `llm` block |
| `scripts/check_duplex_kv_env.py` | bridge `/health` + `/v1/duplex/profile` 探测（loopback 绕过系统代理）、`DUPLEX_KV_SHIM_PATH`/本地 DuplexKit 检出下原生库咨询式查找与平台构建指引；参数 `--bridge-url/--timeout/--warn-only`，bridge 不可达退出码 2 |

对存量文件的修改均为附加式：`LLM/chat.py`（历史监听器通知，异常隔离）、`api/openai_realtime/llm_proxy.py`（默认只加观测请求头/只读响应头）、`api/openai_realtime/service.py`（会话绑定/解绑）、`api/openai_realtime/websocket_router.py`（4 个 internal 端点 + WS 帧转发）、`pipeline/events.py`、`pipeline/observe/hooks.py`、`config.py`、`configured_runtime.py`、`s2s_pipeline.py`。

### 2.2 控制台后端（`console/backend/`）

- 迁移：`alembic/versions/0059_ops_kv_probe_event.py`（`down_revision="0058_metadata_dictionary_model"`，表 `ops_kv_probe_event`，17 列 + 4 索引；sqlite/postgresql 兼容；升降级在临时 sqlite 实测通过），并重新生成 `alembic/sql/init-sqlite.sql`、`init-postgresql.sql`。
- model / repository / schema / service / indexer / router：`app/**/ops_kv_probe*.py`。
- 路由前缀：`/api/v1/ops/kv-probe`，全部需要控制台登录态（`Depends(require_user)`），成功信封 `{"code":200,"message":"success","data":...}`。
- 入口注册：`core/router_registry.py`、`models/__init__.py`、`main.py` lifespan（启动 indexer 后台任务、关闭时 cancel/await）。

### 2.3 控制台前端（`console/frontend/`）

- 页面：`src/views/KvProbeView.vue`（路由 `/console/kv-probe`，导航分组「运维」，名称「KV 探测调试 / KV Probe Debug」）。
- 组件：`src/components/kvprobe/`（StatCards、ProbabilityBars、EventTable、ConfigDrawer、格式化工具）。
- API：`src/api/kvProbe.ts`；中英文 i18n 同构命名空间 `kvprobe`；`routeViews.ts` 已注册异步组件（ConsoleLayout 不走 router-view）。
- 5 秒轮询 + 手动刷新 + 页面 hidden 时暂停。

### 2.4 Demo（`demo/`）

- `demo/kv-probe.js`：`createKvProbePanel(options?)`、`handleKvProbeMessage(rawEnvelope)`、`resetKvProbePanel()`、`extractKvProbeEvent()`、`escapeHtml()`；纯 `createElement`/`textContent` 防注入；W/B/S/I 条、LCP 命中率、最近 20 条事件、折叠状态记忆（`localStorage["s2s.kvProbe.collapsed"]`，异常时内存兜底）。
- `index.html` 挂载点 `#kv-probe-panel`；`main.js` 挂载并监听 `kv-probe` CustomEvent；`s2s-realtime-client.js` 新增 `kv_probe`/`kv-probe` 帧分派（未知帧行为不变）；`style.css` 追加 `.kv-probe-*` 暗色样式。

---

## 3. 配置项总表（14 项，五属性约定）

配置键在三处同名：YAML `pipelines.<name>.options.<key>`、控制台 PATCH body、引擎 dataclass 字段。默认值即「关闭/保守」值。

| 名称 | 类型 | 可选值 / 约束 | 默认 | 生效方式 |
|---|---|---|---|---|
| `enable_streaming_kv_probe` | bool | `true`/`false` | `false` | **重启生效**：无 manager 时 PATCH 仅入进程 pending store 并对该键返回 `restart_required`；YAML/启动参数开启后安装 manager 与监听 |
| `kv_probe_bridge_url` | str | `http(s)://host:port` | `http://127.0.0.1:8080` | 热更新（manager 重建 client）；环境变量 `DUPLEX_KV_BRIDGE_URL` 可作部署覆盖 |
| `kv_probe_bridge_timeout_ms` | int | 正整数（毫秒） | `1500` | 热更新，下一次 bridge 调用生效 |
| `kv_probe_throttle_ms` | int | 非负整数（毫秒） | `240` | 热更新；同 session 两次 partial probe 的最小间隔，过近假设丢弃但保留最新文本 |
| `kv_probe_min_interval_ms` | int | 非负整数（毫秒） | `120` | 热更新；出站调用硬间隔下限 |
| `kv_probe_enable_audio` | bool | `true`/`false` | `false` | 热更新；关闭时仅文本 probe，不聚合/转发 PCM |
| `kv_probe_overlap_enabled` | bool | `true`/`false` | `false` | 热更新；是否调用 `/v1/duplex/overlap/*` |
| `kv_probe_controls_turn` | bool | `true`/`false` | `false` | **Phase 1 保留**：管理器只读，快照恒为 `controls_turn_active=false`；Phase 2 才允许决策驱动话轮 |
| `kv_probe_prefetch_hint` | bool | `true`/`false` | `false` | 保留：输出首句预取提示，当前不改变响应创建 |
| `kv_lcp_enabled` | bool | `true`/`false` | `true` | 热更新；关闭后不计算 LCP 统计 |
| `kv_lcp_suffix_only` | bool | `true`/`false` | `false` | 实验门控：仅当为 `true` **且**目标 host 命中 `kv_lcp_allowed_hosts` 时才允许代理改写请求体；默认只加可忽略请求头 |
| `kv_lcp_allowed_hosts` | str | 逗号分隔 host 白名单 | `""`（无 host 被允许） | 热更新；双闸之一，空名单即彻底关闭 body 改写 |
| `kv_backchannel_threshold` | float | 0–1 | `0.92` | 热更新；超过该概率才给出 backchannel 候选 |
| `kv_probe_ring_size` | int | 正整数 | `1000` | 重启生效（进程内有界 ring 容量在安装时确定） |

> 配置校验：YAML 经 `config.py` 的 `_split_pipeline_kv_options` 从 pipeline `options` 中分流这 14 键并用 `StreamingKVProbeArguments` 校验；未知键仍走原 `ModuleArguments` 诊断，不会被静默吞掉。

---

## 4. 内部 HTTP / SSE / WebSocket 契约

引擎在 Realtime 同一 HTTP 服务（默认控制台代理指向 `http://127.0.0.1:8765`）上暴露：

| 方法/路径 | 说明 |
|---|---|
| `GET /internal/kv-probe/state?session_id=&limit=` | `limit` 钳制 1–1000。无 manager 时返回 **200**：`{enabled:false, controls_turn_active:false, config:<默认配置>, stats:null, events:[], sessions:[]}` |
| `GET /internal/kv-probe/config` | 返回当前生效配置（无 manager 时返回默认/pending 合并态） |
| `PATCH /internal/kv-probe/config` | 兼容扁平 body 或 `{"kv_probe":{...}}`；返回 `{applied:[...], failed:[{field,reason}]}`；未知/非法字段进 `failed` 而不是整体 400 |
| `GET /internal/kv-probe/stream?session_id=` | SSE：首帧注释 `: connected`，之后每事件 `data: <json>\n\n` |

鉴权（fail-closed）：

- 所有 internal 端点要求 `Authorization: Bearer <S2S_INTERNAL_TOKEN>`；
- 引擎未设置 `S2S_INTERNAL_TOKEN` 环境变量 → **503 `internal_token_missing`**；
- token 错误 → **401**。

WebSocket：客户端在现有 Realtime WS 上发送/接收 `{"type":"kv_probe","event":{...}}`；服务端只转发 `event.session_id == 当前连接 id` 的事件，发送在传输层 `_send_lock` 内完成，断连即取消订阅。

---

## 5. 启用路径一：Route B（现有 OpenAI 兼容端点，零新后端）

适用：继续使用 `chat-completions`/`responses-api` 与任意 OpenAI 兼容 LLM（含 DuplexKit 之外的网关），只启用观测与 token 前缀复用统计。

1. 在引擎进程设置内部 token（控制台代理与 internal 端点共用）：

   ```powershell
   $env:S2S_INTERNAL_TOKEN = "<生成一段随机长令牌>"
   ```

2. 在 YAML 的 pipeline `options` 中开启（示例片段，合并进现有配置，不要替换整个文件）：

   ```yaml
   pipelines:
     prod:
       options:
         enable_streaming_kv_probe: true
         kv_probe_bridge_url: "http://127.0.0.1:8080"  # 无 bridge 时探测事件记 error 并自动降级，不影响对话
         kv_lcp_enabled: true
         # 以下两项保持默认即“只观测、不改写请求体”：
         kv_lcp_suffix_only: false
         kv_lcp_allowed_hosts: ""
   ```

3. 以文件模式启动（仓库当前主路径，见 §10 已知问题）：

   ```powershell
   speech-to-speech serve -f config/split-2b/prod.yaml --name prod
   ```

默认行为下，LLM Proxy 仅向上游请求附加 `x-s2s-prefix-id`（可为空）、`x-s2s-session-id` 两个请求头，并只读观测响应头 `x-s2s-lcp-*` 产出 `lcp_headers` 事件；**请求体逐字节不变**，现有工具调用/历史/模板链路不受影响。

Suffix-only 实验（默认关闭）：只有同时满足 `kv_lcp_suffix_only=true` 与目标 host 命中 `kv_lcp_allowed_hosts`（逗号分隔、精确 host）才会进入请求体改写门控；当前版本该门控为骨架实现，不满足双闸时绝不改写。

---

## 6. 启用路径二/三：DuplexKit `duplex-kv` 与 `gemma4-mmproj` 后端

> 本节命令以 DuplexKit 仓库 `d:\projects\llm-runtime\DuplexKit`（部署机上的实际路径为准）与 `scripts/check_duplex_kv_env.py`、两份 `config/<backend>/prod.yaml` 落地内容为最终准绳；若本节与落地脚本 `--help` 输出有差异，以 `--help` 为准并回馈修订本文档。

### 6.1 启动 DuplexKit Streaming-KV bridge（独立进程，推荐形态 D1）

在 **DuplexKit 仓库根目录**：

```powershell
# Windows + ROCm 原生栈（Gemma 4 E4B Q8_0 + BF16 mmproj，默认路径）
python -m duplex_kit.llm.streaming_kv_server `
  --host 127.0.0.1 --port 8080 `
  --model-size 4B --profile gemma4

# 纯文本 GGUF / 无 mmproj（TEXT_ONLY；可挂 SenseVoice ONNX 做 ASR）
python -m duplex_kit.llm.streaming_kv_server `
  --host 127.0.0.1 --port 8080 --text-only `
  --model "$env:LOCALAPPDATA\DuplexKit\models\Qwen3-8B-Q4_K_M.gguf" `
  --asr-model-dir "<SenseVoice ONNX 目录>"
```

服务端实际参数（以 `--help` 为准）：`--host`（默认 127.0.0.1）、`--port`（8080）、`--model-size {4B,12B}`、`--model`、`--mmproj`、`--text-only`、`--asr-model-dir`、`--llama-dir`、`--n-ctx`（默认 6144）、`--profile {auto,gemma4,qwen_omni,ultravox,generic_chatml}`、`--profile-json`、`--shim-path`、`--no-c-shim`、`--verbose`。

HTTP 路由（自定义 JSON/SSE，**不是** OpenAI 协议）：

- `GET /health`、`GET /v1/duplex/profile`
- `POST /v1/duplex/reset`（`persona_prompt`/`step_ms`/`tools`）
- `POST /v1/duplex/turn/push_probe`（`text` 或 `pcm_f32_b64`、`generate_bc`）
- `POST /v1/duplex/turn/gen_bc`、`/turn/prefetch_first_clause`、`/turn/cancel`、`/turn/sync_interrupt`、`/turn/speak_stream`（SSE）、`/turn/tool_result_stream`
- `POST /v1/duplex/overlap/begin|push_probe|steer_stream|end`

健康检查：

```powershell
curl http://127.0.0.1:8080/health
```

### 6.2 环境自检脚本

```powershell
# 在 speech-to-speech 仓库根目录（使用装有 httpx 的解释器，如 .venv）
python scripts/check_duplex_kv_env.py                            # 默认探测 http://127.0.0.1:8080
python scripts/check_duplex_kv_env.py --bridge-url http://127.0.0.1:8080 --timeout 2.0
python scripts/check_duplex_kv_env.py --warn-only                # 只告警，退出码恒为 0（CI/无硬件开发机）
```

退出码：`0` = `/health` 正常；`2` = bridge 不可达或健康检查失败（参数错误按 argparse 惯例同样为 `2`）；`--warn-only` 恒为 `0`。bridge 地址也可用环境变量 `DUPLEX_KV_BRIDGE_URL` 提供；探测客户端对 loopback 禁用系统代理（`trust_env=False`），避免 Windows 系统代理/黑洞地址干扰。

检查内容：`GET /health`（决定退出码）与 `GET /v1/duplex/profile`（仅告警，不影响退出码）；通过 `DUPLEX_KV_SHIM_PATH`（文件或目录）与本机 DuplexKit 检出目录**咨询式**查找 shim/llama/mtmd 共享库（`duplex.dll`/`libduplex.so`/`libduplex.dylib`、`llama.dll`、`mtmd.dll`、`ggml-*.dll` 等，找不到只提示不失败）；识别平台（Windows/ROCm 与 Linux/CUDA 差异）并打印构建指引。注意：**shim 的实际加载路径由 DuplexKit `streaming_kv_server` 侧的 `DUPLEX_KV_SHIM_PATH` / `--shim-path` / `../duplex.cpp/build/` 自动探测决定**，本脚本只做现场咨询检查，不代表 s2s 进程会加载这些库（分进程部署时 s2s 只通过 HTTP 访问 bridge）。**该脚本不下载、不修改任何硬件资产。**

### 6.3 硬件/原生库现场准备（本机不具备，需现场执行）

依据 DuplexKit `README-CN.md`：

1. 构建 `duplex.cpp`：将 [pic-jpn/duplex.cpp](https://github.com/pic-jpn/duplex.cpp) 放在 DuplexKit 同级目录（`../duplex.cpp`）并完成构建，产物 `../duplex.cpp/build/duplex.dll`（或 `libduplex.so` / `libduplex.dylib`）会被自动检测；其他位置用 `DUPLEX_KV_SHIM_PATH` 或 `--shim-path` 指定。
2. Windows + ROCm 默认资产目录 `%LOCALAPPDATA%\DuplexKit\`（可用 `DUPLEX_LLAMA_DIR` / `DUPLEX_MODEL_4B` / `DUPLEX_MMPROJ_4B` 覆盖）：
   - `llama-rocm\`：`llama.dll`、`mtmd.dll`、`ggml-*.dll` 等；
   - `models\gemma-4-E4B-it-Q8_0.gguf`（约 7.7 GB，建议 16 GB VRAM）与 `mmproj-gemma-4-E4B-it-BF16.gguf`（约 946 MB）；8–12 GB VRAM 改用 Q4_K_M。
3. 推荐 bridge 与 s2s **分进程**部署（本方案 D1），可规避同进程 numpy/PyTorch 与 `duplex.dll` 的 OpenMP 冲突；若必须同进程，设置 `KMP_DUPLICATE_LIB_OK=TRUE`。
4. **Linux + CUDA 注意**：现有 `duplex.cpp` 原生栈主要面向 Windows + ROCm；在 Linux CUDA 现场需要重新构建/适配 `libduplex.so`（相同 C ABI），这是现场硬件门控中风险最高的一项，未完成适配前请使用 Windows/ROCm 一体机或走 §5 Route B。

### 6.4 speech-to-speech 侧启用

仓库已提供两份可直接 `-f` 加载的最小 profile（各含单条 pipeline `primary`；文件模式下只有一条 pipeline 时 `--name` 可省略，多条时才必须用 `--name primary` 选择）。其中 VAD/STT/TTS 沿用 `silero`/`openai` 骨架，现场需提供相应供应商凭据（如 `OPENAI_API_KEY`）；完整生产配置建议复制 `config/local/prod.yaml`，仅替换其中 `llm` block 为下文 `backend: duplex-kv` / `gemma4-mmproj` 的 `settings`。

```powershell
$env:S2S_INTERNAL_TOKEN = "<与控制台一致的随机令牌>"
speech-to-speech serve -f config/duplex-kv/prod.yaml
# 或
speech-to-speech serve -f config/gemma4-mmproj/prod.yaml
# 仅当文件内含多条 pipeline 时才追加：--name primary
```

也可走 legacy flag 路径（与 `-f` 二选一）：`--llm_backend duplex-kv`（或 `gemma4-mmproj`）配合 `--bridge_url` 等参数；`speech-to-speech serve --help` 的 `--llm_backend` choices 已包含这两个后端名，参数覆盖经 `parse_arguments` 验证可正确归一化。

两个后端只在显式选择时加载，不会改变默认 `chat-completions`。handler 复用现有 API 型 LLM 的队列/进程模型：`process(request)` 为生成器，由 `BaseHandler` 从 `queue_in` 取 `GenerateResponseRequest` 并把 yield 的 `LLMResponseChunk` / `EndOfResponse` 投回 `queue_out`，handler 自身不起消费线程。取消会在每个事件/push 前检查 `CancelScope` 与 `stop_event`，并 best-effort 联动 `/v1/duplex/turn/cancel`；bridge 不可达时错误信息包含 bridge URL、自检脚本与本文档位置。**当前 bridge SSE `done` 事件不携带 usage，因此这两个后端不产生 `TokenUsage` 计费/统计事件；`tool_call` 事件仅写日志（`enable_tools` 默认 `false`，未接入工具执行器）。**

- `duplex-kv`：文本型全双工后端，system/developer 与历史消息在 handler 内压平为单个 `persona_prompt`（`system`/`developer` 前置，历史转 `User:`/`Assistant:`/`Tool:`，默认排除末条 user——它经 `push_probe(text=...)` 单独发送），`tools` 配置随 `reset` 透传；`speak_stream` 的自定义 SSE `token` 事件转为 `LLMResponseChunk`，接入既有分句/TTS 路径。
- `gemma4-mmproj`：当 `GenerateResponseRequest.audio` 存在时，按 `chunk_ms`（默认 240 ms）把 PCM 切为小端 float32 base64 块，逐块 `push_probe(pcm_f32_b64=...)`；音频块发送后不再补发同名文本，以免双喂 server feeder。**采样率现场风险（必须在硬件联调时确认）**：handler **不做重采样**，分块与样本率取自 `request.audio_sample_rate`（为 0 时才回退到配置 `input_sample_rate=24000`），而 mmproj profile 预期约 24 kHz。若上游 PCM 实际为 16 kHz（`GenerateResponseRequest` 的常见默认率），块时长切分仍正确，但服务端按 24 kHz 解释这些样本会产生音调/语速失真——现场需在音频入口把 PCM 统一到 24 kHz，或让 bridge profile 适配实际采样率。仅当 bridge 返回 400/415/501 且响应体含 `audio`/`mmproj`/`pcm`/`multimodal`/`wav` 等能力标记时，才按 `text_only_fallback=true` 在该 handler 实例内**一次性**降级为标准文本路径并记录 warning；其他错误照常抛出。该后端是独立 LLM 选项（`stt_enabled` 默认 `false`），不改动 STT 旁路、声纹、情感链路及其接口。

> 环境变量样例见仓库根新增的 `.env.example`（`DUPLEX_KV_BRIDGE_URL`、`DUPLEX_KV_SHIM_PATH`，默认注释态）。

> **观测面边界与避免双路探测（现场必读）**：W3 的 `KVProbeManager`（`enable_streaming_kv_probe`，默认 `false`）与本节两个 W4 后端是**两条可选路径**。前者在默认 `chat-completions` 链路旁做旁路/候选式探测，产出 `KV_PROBE` 机器事件（即控制台「KV 探测调试」页与 demo 面板的数据源）；后者是直接接管话轮生成的 LLM 后端，`reset/push_probe/speak_stream` 由 handler 在话轮内驱动，**当前不发 `KV_PROBE` 事件**（计划 W4 未包含该埋点）。因此：
> - 使用 `duplex-kv` / `gemma4-mmproj` 后端时，控制台 KV 页默认呈现 manager `enabled=false` 的空态；bridge 健康与模型 profile 用 `scripts/check_duplex_kv_env.py` 或 `GET /health`、`GET /v1/duplex/profile` 检查，话轮级诊断看 s2s 与 bridge 两侧日志。
> - **不要在同一 bridge 上同时开启 W4 后端与 `KVProbeManager` 后就假设二者共享会话**：manager 的会话键取自传输 `conn_id`，W4 handler 优先取 `runtime_config.trace_session_id`、否则 uuid 兜底，两者通常是 bridge 上的不同 session；同开后会对同一 bridge 产生两路独立 `push_probe` 负载与两套 KV 状态，属于未测试组合，现场应二选一部署。
> - 若后续要求 Route A 也接入控制台观测，增量做法是在 W4 handler 的 `push_probe` 响应（含 W/B/S/I）与 `speak_stream` 事件处调用 `emit_kv_probe(...)`，并让 manager 检测到 W4 后端时自动让位；该增强不在本次批准范围内，需另开任务。

---

## 7. 控制台「KV 探测调试」页

### 7.1 数据库迁移

```powershell
cd console/backend
.\.venv\Scripts\python.exe -m alembic upgrade head     # 应用到 0059
# 回滚本次迁移（仅在确认无需保留 KV 历史时）：
.\.venv\Scripts\python.exe -m alembic downgrade 0058
```

容器/离线部署可使用随迁移重新生成的 `alembic/sql/init-sqlite.sql` 或 `init-postgresql.sql`（仅初始化新库；存量库仍走 alembic）。

### 7.2 控制台后端环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `PIPELINE_BASE_URL` | `http://127.0.0.1:8765` | 引擎 internal API 基址（pydantic-settings 大小写不敏感） |
| `S2S_INTERNAL_TOKEN` | 空 | 与引擎相同的 Bearer 令牌；未配置时实时代理返回 503 `internal_token_missing`，历史查询仍可用 |
| `LOG_DIR` | `/var/log/supervisor` | 索引器读取 `$LOG_DIR/pipeline-stdout.log` |
| `DATA_DIR` | `/app/data` | 游标文件 `kv_probe.cursor.json` 所在目录（需可写） |

索引器行为：每 5 秒一轮、每轮最多 2000 行（余量下轮继续，不丢）；按 inode+offset 续读，日志轮转/截断自动重置；坏行/坏 JSON 只计数不致命；每个 `KV_PROBE ` 行独立追加（不 upsert）。

### 7.3 HTTP API（控制台登录态）

- `GET /api/v1/ops/kv-probe/events?page=1&page_size=50&session_id=&event_type=&since=&until=`：`page≤1e7`、`page_size 1..200`，返回 `{items,total,page,page_size}`。
- `GET /api/v1/ops/kv-probe/stats?session_id=&window_s=3600`：`window_s 1..2592000`，统计键 `event_count/by_type/probe_p50_ms/probe_p95_ms`（Python 侧最多取 10000 行计算）。
- `GET /api/v1/ops/kv-probe/state?session_id=&limit=100`、`GET /config`、`PUT|PATCH /config`：引擎实时代理；引擎不可达时 `state` 降级为 `{enabled:false, engine_reachable:false, ...}` 而不是 500；配置 PATCH 失败返回字段级 `failed` 列表。
- 未迁移到 0059 的库：历史接口返回 **503 `kv_probe_unavailable`**，执行迁移后恢复。

### 7.4 前端

```powershell
cd console/frontend
npm install
npm run dev      # 开发
npm run build    # 类型检查 + 生产构建（本次已验证 vue-tsc 0 错、build 成功）
```

导航：运维分组 →「KV 探测调试」（路由 `/console/kv-probe`）。页面提供：引擎连接标记与自动/手动刷新、统计卡片、W/B/S/I 概率条、事件表（时间/session/类型/LCP/probe_ms/决策）、配置抽屉（桥地址、节流、阈值、音频/overlap/suffix-only/allowlist 等，「保存并热更新」）。

---

## 8. Demo KV 面板

1. 按原方式启动引擎与静态 demo（`demo/index.html`）。
2. 建立 Realtime 连接后，页面右下角出现可折叠的 KV 面板：W/B/S/I 最近决策与置信度、LCP 命中率（`kept/(kept+tail)`，缺失时回退 `n_reused/(n_reused+n_decoded)`）、bridge 状态、最近 20 条事件。
3. 面板对未知/缺字段事件静默降级，不影响麦克风、音频播放与原有对话 UI；折叠偏好保存在浏览器 localStorage。

---

## 9. 回退方案

所有新能力均为增量，按影响面从小到大回退：

1. **只停探测/落库展示**：控制台配置抽屉关闭 `enable_streaming_kv_probe` 并保存；若运行中的版本要求重启（无 manager 时该键为 `restart_required`），重启引擎进程。停止后 manager 不安装、不订阅事件、不调用 bridge；控制台历史数据保留，页面显示 disabled/引擎不可达降级态。
2. **停用控制台索引/页面**：在 console 后端 lifespan 移除/停掉 `ops_kv_probe_indexer` 任务（或不部署该路由）；已落库数据不影响其他模块。需要彻底撤表时执行 `alembic downgrade 0058`（会删除 `ops_kv_probe_event` 表）。
3. **切回默认 LLM**：YAML 中移除 `--llm_backend duplex-kv|gemma4-mmproj` 选择（默认即 `chat-completions`），重启；两个新后端只有显式选择才会加载，不涉及数据迁移。
4. **Route B 观测头**：默认附加的 `x-s2s-prefix-id`/`x-s2s-session-id` 为标准可忽略自定义头；如上游网关有严格头白名单，关闭 `enable_streaming_kv_probe` 即不再发送。Suffix-only 默认关闭，未命中双闸不会改请求体。
5. **demo 面板**：删除 `#kv-probe-panel` 挂载或不加载 `kv-probe.js` 即可；WS 侧新增的是独立 `case` 分支，移除面板不影响信令。

---

## 10. 本机验证结果与已知环境限制（如实记录）

### 10.1 已在 Windows 工作区执行并通过

| 验证对象 | 命令（仓库根，除注明外使用 `.venv` Python 3.14） | 结果 |
|---|---|---|
| 引擎 LCP/会话/bridge client/manager/internal 端点/Chat 监听 | `.\.venv\Scripts\python.exe -m pytest tests/test_lcp_diff.py tests/test_lcp_session_state.py tests/test_kv_probe_manager.py tests/test_duplex_kv_bridge_client.py tests/test_kv_probe_internal_endpoints.py tests/test_chat_history_listeners.py -q` | **49 passed** |
| Console 后端索引器 + API | `cd console/backend; .\.venv\Scripts\python.exe -m pytest tests/test_kv_probe_indexer.py tests/test_ops_kv_probe_api.py -q` | **24 passed** |
| Demo 面板纯函数/渲染 | `cd demo; node --test tests/kv-probe.test.mjs` | **10 passed** |
| YAML 主路径配置解析 | `load_config('config/split-2b/prod.yaml')` + `resolve_config`（为 `{env: ...}` 引用填 dummy 值） | 默认 14 键齐全且 `enable=false`；注入 `enable_streaming_kv_probe:true` 与自定义节流后解析为启用态 |
| Legacy CLI flag 路径（本次修复后） | `python -m speech_to_speech.cli serve --help`；`parse_arguments([...KV flags...])`；`pytest tests/test_backend_registry.py` | help 退出 0 且列出全部 KV 参数与 `duplex-kv`/`gemma4-mmproj` 两个 choices；KV flag 与 `--llm_backend duplex-kv --bridge_url ...` 覆盖解析/归一化正确；registry **126 passed / 16 存量失败**（W4 新增 2 个参数化节点通过；HEAD+同 shim 对照的 16 个失败完全一致，见 §10.2-1） |
| W4 两个 LLM 后端、模型卡与自检脚本 | `pytest tests/test_duplex_kv_backend.py tests/test_gemma4_mmproj_backend.py tests/test_model_registry.py tests/test_model_cards_export.py -q`；两份 YAML `load_config→resolve_config`；`python scripts/check_duplex_kv_env.py` 对空端口实测 | **53 passed**（duplex 14 + gemma 12 + registry/export 27）；两份 YAML 均解析出单条 `primary` pipeline 且 backend 正确；脚本不可达 rc=2、`--warn-only` rc=0；计划 §6.1 九文件汇总回归 **201 passed / 16 failed**，16 个失败全部是 §10.2-1 的 STT/TTS 存量漂移，无一个属于 KV/W4 |
| Console 前端 | `vitest run src/views/KvProbeView.spec.ts`、nav/router/i18n 相关 spec、`vue-tsc --noEmit`、`npm run build` | 新 spec 7/7、关联 16/16、类型检查 0 错、构建成功（前端代理执行） |
| 迁移 | 临时 sqlite 上 `alembic upgrade head` / `downgrade 0058` | 成功 |

### 10.2 已知存量/环境问题（非本次需求引入，不在本次擅自修改范围）

1. **Legacy flag CLI 的 dataclass metadata 兼容问题（本次已附带修复）**：
   现象（修复前）：`speech-to-speech serve --help`（以及 `parse_arguments()` 构造 `HfArgumentParser`）在本机两个解释器（全局 Python 3.11 + transformers 4.46.3、仓库 `.venv` Python 3.14 + transformers 5.18.0，后者即 `pyproject.toml` 的声明约束）均报
   `TypeError: _StoreAction.__init__() got an unexpected keyword argument 'hot_reloadable'`。
   根因：HEAD 提交 `e2a426fb` 起，存量 `ModuleArguments`、`VADHandlerArguments` 等 dataclass 的 metadata 携带 `hot_reloadable/apply_target/scope/ui_hints` 等控制台/UI 键，而 stock `HfArgumentParser._parse_dataclass_field` 会把 `field.metadata` 原样作为 argparse kwargs 透传，现代 argparse 拒绝未知 Action 参数。**这是 HEAD 已存在的问题，不是新增 `StreamingKVProbeArguments` 引入**（解析在第一个存量类处即崩溃）。
   修复：`s2s_pipeline.py` 新增 `MetadataSafeHfArgumentParser`（`HfArgumentParser` 子类），在 parser 边界按当前 `argparse.Action` 签名动态过滤非 argparse 键（保留 `action` 等由 `add_argument` 自身消费的键）；dataclass metadata 本身不改动，控制台目录/UI 自省与 YAML 校验不受影响；两处 parser 构造（主解析器与 inactive-backend 兼容解析器）均已切换。
   验证（同一 `.venv`）：`python -m speech_to_speech.cli serve --help` 退出码 0 且帮助中含全部 KV 参数；`parse_arguments(["--enable_streaming_kv_probe","--kv_probe_throttle_ms","300","--kv_lcp_allowed_hosts","api.example.com"])` 正确得到 `kv_probe_kwargs`；`tests/test_backend_registry.py` 从修复前的 **109 failed / 31 passed** 变为 **16 failed / 124 passed**。为排除"修复改变存量行为"的疑虑，曾用临时 git worktree 取纯净 HEAD、仅施加同一 shim 后运行同一文件，结果同为 **16 failed / 124 passed 且失败用例完全一致**，证明这 16 个是被 parser 崩溃掩盖的存量测试漂移（如 `hotwords` 被透传到 `setup()`、归一化字典多出 `pronunciation_*`/`hotwords` 等键、faster-whisper 语言控件的 SystemExit 2），与本次 KV 改动无关，应另行开任务对齐测试与实现。W4 注册两个新 LLM 后端参数化节点后，该文件最终为 **16 failed / 126 passed**：新增的 `...[llm-duplex-kv]`、`...[llm-gemma4-mmproj]` 两个节点通过，16 个失败用例集合不变。
   主启动路径 `speech-to-speech serve -f <YAML>` 走 `config.py`/`configured_runtime.py`，本就不经该 HfArgumentParser；本次新增配置在该路径验证可解析、可启用。
2. **Console 后端存量迁移/目录守卫测试失败**：`pytest -k "turn_latency or router or migration or kv_probe"` 中 11 个失败全部位于旧迁移（0056 downgrade 引用未定义 `_column_exists`、0026 多余表、0034 改名、0050 内置后端行数 47≠期望 41 等）与旧 RENAME 映射守卫；0059 自身升降级与 KV 24 个测试通过。
3. **Demo 全量 `npm run test:ui`**：5 个存量套件因缺 `@playwright/test`（仓库根与 demo 均无 node_modules 该依赖）报 `ERR_MODULE_NOT_FOUND`，改动前基线相同；新增 `kv-probe.test.mjs` 不依赖 Playwright，10/10 通过。引用 `s2s-realtime-client.js` 的部分 node 套件缺 `@openai/agents` 未能在本机运行；本次对该文件仅新增独立 `switch case`，`node --check` 与编辑器诊断通过。
4. **引擎存量环境失败**：`test_unreachable_upstream_fails_cleanly_within_connect_timeout` 在 HEAD 同样受 Windows 系统代理/黑洞地址影响；2 个 `_persona_text` 失败源于未改动的测试桩缺属性；1 个 FireRed 模型绝对路径问题；全局 Python 3.11 缺 scipy 等重依赖（重依赖测试使用仓库 `.venv`）。
5. **硬件资产缺失 / W4 未真机联调项**：本机（Windows 工作区）无 `duplex.cpp` 构建产物、`duplex.dll/libduplex.so`、`llama.dll/mtmd.dll`、Gemma4 E4B/mmproj 权重，也无 ROCm/CUDA 工具链证据，因此 §6 的真实 bridge 对话、打断/附和、音频直喂与附录 B 性能指标**均未在本机实测**；W4 两个后端的验证全部基于 `FakeBridge`、进程内 HTTP/SSE 桩与 YAML/CLI 解析。遗留待现场确认：① mmproj 音频采样率错配风险（见 §6.4，handler 不重采样）；② 多轮历史压平为单个 `persona_prompt` 的实际模型效果；③ bridge 不返回 usage，故无 `TokenUsage` 事件；④ `tool_call` SSE 事件当前仅记录日志、不执行工具。本文档不声称任何性能达标。
6. **模型目录快照测试存量漂移**：`tests/test_model_config_overrides.py::test_models_list_json_contains_status_counts` 断言目录计数 `available==7 / planned==6 / unregistered==30`，而 `git show HEAD:src/speech_to_speech/models/builtin.py` 实际已是 `available=15 / planned=6`（HEAD 即不满足第一个断言）；本次 W4 仅在工作树纯追加 2 张 `planned` 卡（工作树源码计数 15/8，`speech-to-speech models list --json` 归一化输出 `available=15 / planned=8 / unregistered=32`，共 55 行）。`tests/test_config.py::test_registry_equivalence_and_scope_coverage` 的失败同样是第 1 条所述 `hotwords` / `pronunciation_*` 归一化字典漂移（合跑这两个文件为 **106 passed / 2 failed**）。本次只同步了 W4 直接改变的 `tests/test_model_registry.py` 计数；过期的 `test_model_config_overrides.py` 快照属模型目录维护债务，建议由目录负责人统一刷新，未在本次擅自修改断言。

---

## 11. Phase 0 基线采样与附录 B 验收记录表（现场填写）

### 11.1 采样方法

1. **先冻结基线**：在同一台现场机、同一 GPU/驱动/ROCm 或 CUDA 版本、同一网络与同一套麦克风/扬声器（或固定音频注入）下，用**未开启**本特性的 `main` 构建跑一轮基线，再部署候选构建跑实验轮；除被测开关/后端外，STT/TTS/模型/话术/音量保持一致。
2. **样本量**：每条固定话术至少 **50 次冷启动/冷会话**（每轮新建 session、清空前缀）与 **50 次热会话**（同一会话连续多轮、存在修订/打断），并记录轮次序号；冷、热分开统计，不得合并。
3. **固定话术**：覆盖①短指令（开关灯/计时器）、②带城市/参数的工具调用（天气）、③长句叙述（易产生 partial 修订）、④重叠/打断场景（用户在 assistant 说话时插入）、⑤附和场景（「嗯」「然后呢」）；话术文本与音频文件固化并归档。
4. **指标口径**：
   - **TTFT（Time To First Token）**：从引擎发出 LLM 请求（或 bridge `speak_stream` 建连）到收到第一个可消费文本 token 的墙钟时间；热会话需同时记录 LCP `kept_tokens/tail_tokens/fully_hit` 与 `n_reused/n_decoded`。
   - **TTFA（Time To First Audio）**：从用户端点（VAD 判定 end-of-speech 或打断时刻，按场景定义并在报告中注明）到 TTS 产出首块可播放音频；TTS 分段/流式口径对齐 [`docs/response-latency.md`](./response-latency.md) 中各 TTS 后端的 TTFA 结束点定义。
   - **LCP 命中率**：`Σkept_tokens / Σ(kept_tokens + tail_tokens)`，并附 `fully_hit` 会话占比与 char/token 模式标记（仅 token 模式可作为规格 C 验收依据）。
   - **误打断率/误附和率**：由标注员按回放判定，口径与 Smart Turn 基线一致；同时记录 bridge `decision` 与 W/B/S/I 概率分布。
   - **回退稳定性**：灰度关闭新开关/切回 `chat-completions` 后，核心延迟与成功率相对基线波动应在 ±5% 内（样本量不足时用置信区间而非点值判定）。
5. **证据留存**：保存每轮 `KV_PROBE` JSONL、console 导出的 events/stats、引擎与 bridge 日志、硬件/GPU 占用、版本号（s2s commit、DuplexKit commit、shim 与权重文件名/哈希）。所有阈值验收必须可回溯到原始记录，禁止用本机或 Mock 数据填写现场指标。

### 11.2 附录 B 阈值验收记录表（留空待现场实测）

| 指标（附录 B） | 阈值 | 基线实测（main） | 候选实测（本方案） | 样本数 冷/热 | 结论（达标/未达/豁免） | 证据位置 |
|---|---|---|---|---|---|---|
| 端到端 TTFA p50 | < 0.8 s（现场网络/硬件口径） |  |  | 50/50 |  |  |
| LCP 命中时 TTFT p50 | < 200 ms（命中样本子集） |  |  | 50/50 |  |  |
| 前缀 LCP 命中率（token 模式） | ≥ 80% |  |  | 50/50 |  |  |
| 误打断率 | 不高于 Smart Turn 基线 |  |  | 固定场景集 |  |  |
| 误附和率（backchannel） | 不高于基线/产品设定 |  |  | 固定场景集 |  |  |
| 灰度关闭回退 | 核心指标波动 ±5% 内 |  |  | 同口径两轮 |  |  |
| bridge 可用性/取消时延 | cancel 后无残余音频/无僵尸流（定性 + 时间记录） |  |  | ≥20 次打断 |  |  |
| `gemma4-mmproj` TEXT_ONLY 降级 | mmproj 故障时自动降级且对话不中断 |  |  | 故障注入 ≥10 |  |  |

> 表中阈值摘自技术方案附录 B 的**设计目标**；若现场硬件（如 8–12 GB VRAM 用 Q4 量化）导致口径变化，需在报告中显式记录偏差与获批的修订阈值，不得直接改数。

---

## 12. Tool-use Conversation Eval 门控（待执行）

按仓库 `AGENTS.md`：本次改动涉及 conversation history（`LLM/chat.py` 监听器）与 LLM 后端（新增两个 backend、`llm_proxy.py`），合入前应运行 tool-use conversation eval 并与 `main` 对比。该 eval 的 text-only 形态只需真实 LLM（STT/TTS 由 `fake-speech` 替代），但需要外部 OpenAI 兼容模型凭据。

**本机现状：环境中未检测到 `HF_TOKEN`/`OPENAI_API_KEY`/`DASHSCOPE_API_KEY` 等凭据，eval 未运行，不得记为通过。** 现场/CI 有凭据时按 [`docs/vibe-checks.md` §Tool-use conversations](./vibe-checks.md#tool-use-conversations) 执行：

```powershell
# 终端 1：fake STT/TTS
python -m speech_to_speech.evals.tool_conversations fake-speech --port 8090

# 生成指向任意 OpenAI 兼容模型的配置（示例为 HF Router 的 Gemma）
python -m speech_to_speech.evals.tool_conversations server-config --out cfg.json `
  --backend chat-completions --model google/gemma-4-31B-it `
  --base-url https://router.huggingface.co/v1 --api-key-env HF_TOKEN

# 终端 2：分别用 main 与本次改动启动服务（不同端口或不同配置）
speech-to-speech serve cfg.json

# 采集（同一 set、同一 reps、同一并发）
python -m speech_to_speech.evals.tool_conversations run --out main.json --label main --reps 20
python -m speech_to_speech.evals.tool_conversations run --out change.json --label change --reps 20
python -m speech_to_speech.evals.tool_conversations compare main.json change.json
```

判定：重点关注 Right tool called、Schema-valid arguments、Expected argument values matched、Spoke before calling、Call markup in spoken text、Late result spoken 等指标的 Fisher 精确检验；百例以内数个差异通常不显著，需加大 `--reps` 并人工核查差异 turn。新增后端还应在 `--llm_backend duplex-kv|gemma4-mmproj`（bridge 就绪）下各跑一次同一 set，报告中注明 bridge/模型版本与是否 TEXT_ONLY。

---

## 13. 部署上线检查单

- [ ] 引擎 `S2S_INTERNAL_TOKEN` 已设置且与 console `S2S_INTERNAL_TOKEN` 一致；未暴露 internal 端点到公网。
- [ ] console 已 `alembic upgrade head` 到 0059；`LOG_DIR/pipeline-stdout.log` 存在且 console 对其可读、`DATA_DIR` 可写。
- [ ] `PIPELINE_BASE_URL` 指向引擎；控制台「KV 探测调试」页能看到 `engine_reachable` 正常（或明确接受仅历史模式）。
- [ ] `config/<selected>/prod.yaml` 中 `enable_streaming_kv_probe` 与 bridge URL 正确；`python scripts/check_duplex_kv_env.py` 在硬件机通过（使用 duplex-kv/gemma4-mmproj 时）。
- [ ] 已用 §11 方法完成 Phase 0 基线/候选采样并填写验收表，证据（JSONL/日志/版本哈希）归档。
- [ ] 已按 §12 完成 tool-use conversation eval 对比（或在发布记录中登记为未完成门控与责任人）。
- [ ] 回退步骤 §9 已在运维手册/发布单中链接；默认配置（不开启、不选择新后端）启动冒烟通过。

---

## 14. 附录：交付报告（W0–W9 完成快照，2026-12-20）

> 本节为计划 `.trae/documents/duplexkit-kv-s2s-impl_plan.md` 全部工作包完成时的直接交付结果归档；操作细节以正文 §1–§13 为准，§10 记录了同一批验证数字与归因。**未执行任何 git add/commit/push**；所有新能力默认关闭、纯增量、可回退；未伪造任何 GPU/性能数据。

### 14.1 交付内容

**（1）端到端 S2S 核心链路（引擎侧）**

- 规格 C — Token LCP：[`../src/speech_to_speech/LLM/lcp_diff.py`](../src/speech_to_speech/LLM/lcp_diff.py)（前缀差分）、[`../src/speech_to_speech/LLM/lcp_session_state.py`](../src/speech_to_speech/LLM/lcp_session_state.py)（每会话前缀版本/复用计数/失效）。
- DuplexKit bridge 客户端：[`../src/speech_to_speech/LLM/duplex_kv_bridge_client.py`](../src/speech_to_speech/LLM/duplex_kv_bridge_client.py)（httpx `trust_env=False`、SSE 分帧、统一异常体系）。
- 观测/配置/管理器：[`../src/speech_to_speech/pipeline/kv_probe_observability.py`](../src/speech_to_speech/pipeline/kv_probe_observability.py)（`KV_PROBE ` 机器 JSON 行、有界 RingBuffer、SSE Broker、聚合）、[`../src/speech_to_speech/pipeline/kv_probe_manager.py`](../src/speech_to_speech/pipeline/kv_probe_manager.py)（节流/epoch/会话隔离/热更新/异常隔离，关闭时零订阅）、[`../src/speech_to_speech/arguments_classes/streaming_kv_probe_arguments.py`](../src/speech_to_speech/arguments_classes/streaming_kv_probe_arguments.py)（14 字段，默认全关）。
- 内部端点：[`../src/speech_to_speech/api/openai_realtime/websocket_router.py`](../src/speech_to_speech/api/openai_realtime/websocket_router.py) 新增 `GET /internal/kv-probe/state|config`、`PATCH /config`、`GET /stream`（Bearer `S2S_INTERNAL_TOKEN`，未配置返回 503），以及 WS `kv_probe` 帧按会话过滤转发。
- Chat 失效监听 + Route B 代理增强：[`../src/speech_to_speech/LLM/chat.py`](../src/speech_to_speech/LLM/chat.py)（三个失效点附加监听器，异常隔离）、[`../src/speech_to_speech/api/openai_realtime/llm_proxy.py`](../src/speech_to_speech/api/openai_realtime/llm_proxy.py)（默认仅附加无害观测头，suffix-only 双闸默认关闭）。
- 规格 A/B 两个新 LLM 后端（显式选择才加载）：
  - [`duplex_kv_language_model_handler.py`](../src/speech_to_speech/LLM/duplex_kv_language_model_handler.py) + [`duplex_kv_language_model_arguments.py`](../src/speech_to_speech/arguments_classes/duplex_kv_language_model_arguments.py)：队列生成器契约、persona 压平、`reset→push_probe→speak_stream`、取消联动 `/turn/cancel`。
  - [`gemma4_mmproj_language_model_handler.py`](../src/speech_to_speech/LLM/gemma4_mmproj_language_model_handler.py) + [`gemma4_mmproj_language_model_arguments.py`](../src/speech_to_speech/arguments_classes/gemma4_mmproj_language_model_arguments.py)：240ms float32-LE PCM base64 分块直喂，能力错误一次性文本降级。
  - 注册：[`backend_registry.py`](../src/speech_to_speech/backend_registry.py)（`duplex-kv` 不支持音频；`gemma4-mmproj` 支持；均 `supports_llm_proxy=False`），[`models/builtin.py`](../src/speech_to_speech/models/builtin.py) 新增 2 张 `status=planned` 模型卡。
  - 可直接加载的最小 profile：[`../config/duplex-kv/prod.yaml`](../config/duplex-kv/prod.yaml)、[`../config/gemma4-mmproj/prod.yaml`](../config/gemma4-mmproj/prod.yaml)；自检脚本 [`../scripts/check_duplex_kv_env.py`](../scripts/check_duplex_kv_env.py)；[`../.env.example`](../.env.example)。

**（2）Console 管理与调试面**

- 后端：迁移 [`0059_ops_kv_probe_event.py`](../console/backend/alembic/versions/0059_ops_kv_probe_event.py)（17 列 4 索引，sqlite/PG 兼容，临时库升降级实测通过）+ model/repo/schema/service/[indexer](../console/backend/app/services/ops_kv_probe_indexer.py)（5s 游标解析 `KV_PROBE ` 机器行，轮转/坏行不致命）+ [router](../console/backend/app/routers/ops_kv_probe.py)（`/api/v1/ops/kv-probe` 事件/统计/状态/配置，全部登录态，引擎不可达时降级信封）。
- 前端：[`KvProbeView.vue`](../console/frontend/src/views/KvProbeView.vue) + [`kvprobe` 组件目录](../console/frontend/src/components/kvprobe)（统计卡、W/B/S/I 概率条、事件表、配置热更新抽屉），路由 `/console/kv-probe`、中英文 i18n、5s 轮询且页面隐藏暂停。

**（3）Demo 交互界面**

- [`demo/kv-probe.js`](../demo/kv-probe.js) 探测面板（概率/决策/LCP/最近 20 事件/折叠记忆，纯 `textContent` 防注入）；[`s2s-realtime-client.js`](../demo/s2s-realtime-client.js) 新增独立 `kv_probe` 帧分派；[`demo/index.html`](../demo/index.html) 挂载点与 [`demo/style.css`](../demo/style.css) 暗色样式。

**（4）计划外附带修复（HEAD 存量阻断）**

- [`s2s_pipeline.py`](../src/speech_to_speech/s2s_pipeline.py) 新增 `MetadataSafeHfArgumentParser`：stock `HfArgumentParser` 会把 `hot_reloadable` 等控制台 metadata 透传给 argparse，导致 **HEAD 上 `serve --help` 与整个 legacy CLI 路径在 parser 构造期崩溃**（首个存量类即触发，与本次新类无关）。shim 仅在 parser 边界过滤非法 Action 参数，metadata 原样保留给 YAML/控制台。经临时纯净 HEAD worktree + 同一 shim 对照，剩余失败与工作区完全一致，证明修复未改变存量行为。

### 14.2 测试与验证结果（Windows 工作区实际执行）

| 范围 | 命令要点 | 结果 |
|---|---|---|
| 引擎 KV 六模块 | `pytest tests/test_lcp_diff.py test_lcp_session_state.py test_kv_probe_manager.py test_duplex_kv_bridge_client.py test_kv_probe_internal_endpoints.py test_chat_history_listeners.py` | **49 passed** |
| W4 两后端+模型卡 | `pytest tests/test_duplex_kv_backend.py test_gemma4_mmproj_backend.py test_model_registry.py test_model_cards_export.py` | **53 passed** |
| 计划 §6.1 九文件汇总 | 含 `test_backend_registry.py` | **201 passed / 16 failed**，16 个全部是 STT/TTS 存量漂移，无一个 KV/W4 用例 |
| Console 后端 | `cd console/backend; pytest tests/test_kv_probe_indexer.py tests/test_ops_kv_probe_api.py` | **24 passed** |
| Demo | `cd demo; node --test tests/kv-probe.test.mjs` | **10 passed**（退出码 0） |
| Console 前端 | `vitest run src/views/KvProbeView.spec.ts` | **7/7 passed**；此前已验 nav/router/i18n 16/16、`vue-tsc` 0 错、`npm run build` 成功 |
| 配置/CLI | 三份 YAML `load_config→resolve_config`；`--llm_backend duplex-kv/gemma4-mmproj` 覆盖解析；`serve --help` choices 含两者 | 全部正确；check 脚本空端口实测 **rc=2**、`--warn-only` **rc=0** |
| 静态诊断 | 全工作区 GetDiagnostics | **0** |

**如实记录的存量/环境失败（非本次引入，未擅自改其断言/实现）**：

1. `test_backend_registry.py` **16 failed**：`hotwords` 透传到 `setup()`、归一化字典多出 `pronunciation_*`/`hotwords` 键、faster-whisper 语言控件 SystemExit 2。纯净 HEAD + 同一 parser shim 对照为同一批失败；W4 新增的 2 个参数化后端节点通过，最终计数 126 passed / 16 failed。
2. `test_model_config_overrides.py` + `test_config.py` **106 passed / 2 failed**：模型卡快照期望 `available=7`，而 `git show HEAD:src/speech_to_speech/models/builtin.py` 已是 15（HEAD 即失败）；另一例同为 hotwords 归一化漂移。W4 仅同步了自己改动的 `test_model_registry.py` 计数（当前 CLI 实测 15 available / 8 planned / 32 unregistered，共 55 行）。
3. Console 旧迁移/守卫 11 个失败（0056/0026/0034/0050 等旧债务，0059 自身通过）；demo 5 个 Playwright 套件缺 `@playwright/test`；引擎 1 个 Windows 代理黑洞超时用例（HEAD 同样失败）、2 个未改动测试桩缺属性、1 个 FireRed 绝对路径问题。

### 14.3 尚未完成的门控（必须在现场/有凭据环境补齐）

1. **Tool-use conversation eval（仓库 AGENTS.md 硬性要求，本机无法执行）**：本次改动了 LLM backend/Chat 链路，需在有模型凭据的环境按 §12 跑 `fake-speech` + `server-config`，对 `main` 与本次改动各 `run --reps 20` 后 `compare`。本机环境无 `HF_TOKEN/OPENAI_API_KEY/DASHSCOPE_API_KEY`，**该门控状态为"待执行"，不声称通过**。
2. **真机 GPU 端到端与附录 B 性能阈值**：本机无 duplex.cpp 产物、duplex/llama/mtmd 原生库、Gemma4 E4B/mmproj 权重及 ROCm/CUDA 栈，真实 bridge 对话、打断/附和、音频直喂、TTFA/TTFT/STEER 指标均未实测，§11.2 验收表留空。
3. **两个已识别的现场技术风险**（详见 §6.4）：① gemma4-mmproj **不重采样**，若上游 PCM 为 16k 而 mmproj profile 预期 24k 会产生变速/变调，现场需统一采样率；② W4 后端当前不发 `KV_PROBE` 事件，与 W3 管理器是两条可选路径，**不应在同一 bridge 上无隔离双开**（会话键体系不同，会产生两路探测负载）；后续若要让 Route A 接入 Console 观测，增量做法是在 W4 handler 的 `push_probe` 响应与 `speak_stream` 事件处调用 `emit_kv_probe(...)`，并让 manager 检测到 W4 后端时自动让位——该增强不在本次批准范围。
4. 其他未真机验证项：多轮历史压平为单个 `persona_prompt` 的效果；bridge 无 usage 故不产生 `TokenUsage`；`tool_call` 事件当前仅记录日志（`enable_tools=false`）。

### 14.4 回退方式

- 默认配置零变化：不设置 `--enable_streaming_kv_probe`、不选择新 `--llm_backend` 即完全走原链路（概念辨析见 §1.4）。
- 控制台：停用/移除 indexer 与路由注册即可；彻底撤表执行 `alembic downgrade 0058`（会删除 `ops_kv_probe_event`）。
- 前端/demo：移除路由导航项与 `#kv-probe-panel` 挂载即可，WS 新增的是独立 case 分支。
- 代码层全部为新增文件 + 附加式修改，未删除既有逻辑；需要整体撤回时按 `git status` 清单反向处理即可（交付时未提交，工作区即完整变更集）。

### 14.5 与原计划的主要偏差

- demo 导出函数实际名为 `handleKvProbeMessage`（计划草案中的 `handleKvProbeEvent` 不存在，无别名）。
- 计划 W4 的 YAML 落地为**仓库根** `config/duplex-kv/prod.yaml`、`config/gemma4-mmproj/prod.yaml`（block 格式，单 pipeline 名 `primary`，文件模式只有一条 pipeline 时无需 `--name`），正文 §6.4 已按实际路径与参数校准。
- 额外修复了阻碍 CLI 与 109 个 registry 测试的 HEAD 存量 parser 崩溃（见 §14.1（4）与 §10.2-1）。
- Console 统计接口同时提供 `probe_p50_ms/probe_p95_ms` 与双契约键，前端按实际 schema 对接。

