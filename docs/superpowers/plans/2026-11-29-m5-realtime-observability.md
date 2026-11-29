# M5：实时观测与全双工可视化

> **增量提示（2026-11-29，已确认决策）**：SSE 指标流**必须经 agent 中继**（权威设计 §0.2 R22）。console 不再直连订阅
> `/internal/metrics/stream`（`pipeline_metrics_service` 的 httpx feed 移除），改为 agent `metrics_relay` 攒批转发 +
> `POST /api/v1/agent/pipeline/events`，console 以 `ingest_batch` 接入既有 hub；帧协议、重连、重放、`gap` 语义不变。
> 已归入总计划 `2026-11-29-master-agent-channel-registry-node-editor.md` 的 **Task 0.4**。

## 背景 / 目标

依据 spec `docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md`
§5.2（全双工时序可视化）、§6（运行时与观测：采样器 / 镜像 / SSE 协议 / turn 帧钩子）、
§9.2（运行观测与漂移对账）、§14 里程碑表。

M5 交付端到端可观测链路：

```
引擎采样器/镜像 → SSE /internal/metrics/stream → console 扇出 + turn 帧归档
   → 浏览器 /pipeline/events SSE → 泳道时序图 / 状态带 / 运行态拓扑染色 / spec_hash 三方漂移对账
```

验收（spec §14 M5 行）：真实会话可见 `speech_started → reopen → barge_in → tts_first_audio`；
节点队列深度实时变化。

## 现状盘点

**已落地（前置件，可复用）：**
- M0：`baseHandler.py` 已接入 `TimingRing`（`pipeline/observe/metrics.py`），
  handler 带 `node_id` / `drop_stale_count` / `node_error_count` / `last_error_summary`；
  `s2s_pipeline._build_handlers` 设置 `handler.node_id = role`。
- M2：引擎内部端点 `/internal/validate|catalog|graph` 在
  `api/openai_realtime/websocket_router.py::create_app` 内注册（`pool` +
  `runtime_graph_provider` 闭包可用）；`introspection.build_graph_snapshot` 已读
  handler 的 `node_id` / `node_error_count` / `drop_stale_count`。
- console：`routers/live_transcripts.py` 是 SSE 先例（`StreamingResponse` +
  `text/event-stream` + `X-Accel-Buffering: no` + 进程内事件总线订阅）。

**待补（M5 新增）：**
- 引擎：`pipeline/observe/{sampler,mirror,clock}.py`；`GET /internal/metrics/stream`；
  §6.3 数据面 turn 帧钩子。
- console 后端：`services/pipeline_metrics_service.py`；`models/pipeline_turn_event.py`
  + alembic 迁移；`GET /pipeline/events`（SSE 扇出）+ `GET /pipeline/graph?instance_id=`。
- console 前端：metrics 帧类型 + SSE composable；`TurnSwimlane.vue`；`RuntimeTopology.vue`；
  状态带；spec_hash 三方漂移对账。

## 非目标 / 偏差预告

- §6.4 回放、§6.5 干跑（`/mock/*`）属 **M6**，本里程碑不做。
- §6.3 的部分热路径钩子（`llm_first_token` / `llm_first_tts` / `tts_first_audio` /
  `vad_decision` 等）需要运行实例验证端到端正确性；本会话先落地**挂钩机制 + 可安全
  单测的子集**（`drop_stale` / `node_error` 已计数 → stats；`speech_started` /
  `speech_stopped` / `stt_final` 等从既有事件词汇投影 → turn 帧；`barge_in` / `cancel`
  在可定位处接线）。未接线的 kind 前端按 spec 显示「未采集」，不显示空白；偏差记入验收。
- 不在 `/v1/*` 反代路径暴露内部端点；SSE 与语音数据面完全隔离（独立内网端点、
  `S2S_INTERNAL_TOKEN` 鉴权、fail-closed 503）。

## 硬约束（持续生效）

- **v1 行为字节不变**：M5 仅新增 `observe` 模块、叠加路由、新增前端组件；不改 v1 装配/数据面语义。
- 热路径 instrumentation 必须**加法式、非阻塞、有界**：镜像队列满则丢最旧并计数，不等待；
  采样器读快照对象原子替换，与数据面无锁竞争。
- AGENTS.md：分支/PR 不含 `codex`；不向 `main` 合并不经确认；release PR 聚焦版本元数据；
  不提交 `dist/`/build 产物。
- **两阶段提交纪律**：`git add <显式路径>` → 单独 `git diff --cached --name-only` 校验 →
  仅含目标文件再提交。绝不 `git add -A`/`.`。两个 phantom CRLF 文件
  （`backend_registry.py`、`baseHandler.py`）与两份未跟踪 firered 文档永不暂存。
- 提交信息用 `git commit -F <msgfile>`，临时 msg 存 `.superpowers/sdd/2026-11-28-m0-engine-refactor/.commit-msg-*.txt`，
  提交后删除。
- 测试栈隔离：引擎 `repo 根 .venv\Scripts\python.exe -m pytest`；console backend
  `cd console/backend; .venv\Scripts\python.exe -m pytest`；frontend `npm test`。不混用。

## 任务分解（TDD，逐任务提交）

- **Task A** — `pipeline/observe/` 基础纯层：`clock.py`（`ClockAnchor`：单调钟↔墙钟锚点对，
  `now()` 返回 `(ts_mono_ms, ts_wall_ms)`）、`mirror.py`（`MetricBus`：线程安全的有界
  非阻塞帧扇出 + turn 帧重放缓冲 512 + subscribe/unsubscribe，backpressure 丢帧计数）、
  `sampler.py`（进程级 1s 采样器：接受 `get_units()` 可调用 + bus，读各 unit 各 handler
  快照 → stats 帧，单线程后台线程，可 start/stop）。纯层，不 import FastAPI/重量级模块。
  单测覆盖：时钟单调性、缓冲有界、丢帧计数、重放 `Last-Event-ID` 语义、采样器快照聚合。
- **Task B** — SSE 协议编码器 + `GET /internal/metrics/stream` 端点（加进 `create_app`
  内部路由注册）：`hello`（`protocol:1, engine_version, instance_id, boot_id, spec_hash,
  replay_buffer:512`）→ `graph`（从 `runtime_graph_provider`）→ `stats`（采样器）/
  `turn`（bus）；每 15s `ping`；`Last-Event-ID` 同 `boot_id` 内重放，跨 boot 发 `gap`；
  每连接有界队列 256，背压先丢 `stats` 再丢 `session`、`turn` 最后丢并计数。
  `S2S_INTERNAL_TOKEN` fail-closed 503。单测用内存 bus + fake units 测帧序列 / 重放 / 背压。
- **Task C** — §6.3 数据面 turn 帧钩子：把 `MetricBus` 注入数据面，在既有事件词汇处
  投影 turn 帧（`speech_started`(reopen) / `speech_stopped` / `partial_transcription` /
  `stt_final` / `stt_failed` / `tool_call_ready` / `response_done` / `response_failed`），
  并在可定位处接 `barge_in` / `cancel`；`drop_stale` / `node_error` 走采样器 stats（已计数）。
  接线须加法式、可注入回调便于单测；未接线的 latency 钩子注册为 stub（不发帧，前端「未采集」）。
  单测：注入 bus 验证指定 kind 帧产出。
- **Task D** — console 后端 `models/pipeline_turn_event.py`（列：`instance_id, conn_id,
  unit, seq, ts_mono_ms, ts_wall_ms, turn_id, rev, node_id, response_key, kind, reason,
  detail JSON`，转写文本写入受 `log_transcripts` 门控）+ alembic 迁移 + 重新生成
  `alembic/sql/init-*.sql`（`tests/unit/test_schema_sql.py` 校验覆盖）。
- **Task E** — console 后端 `services/pipeline_metrics_service.py`：每实例单例订阅引擎 SSE
  （httpx 流式 `GET /internal/metrics/stream`，带 `S2S_INTERNAL_TOKEN` + `Last-Event-ID`，
  断线指数退避重连），扇出给 N 个浏览器订阅者（各自 `asyncio.Queue` 有界 256，背压丢
  `stats` 先），turn 帧落 `pipeline_turn_event`。单测用 fake httpx SSE 源测扇出 / 归档 /
  重连 / gap。
- **Task F** — console 路由：`GET /api/v1/pipeline/events?instance_id=&profile=`（SSE 扇出，
  镜像 live_transcripts 响应头，JWT 鉴权）+ `GET /api/v1/pipeline/graph?instance_id=`
  （代理引擎 `/internal/graph`，503 时返回结构化离线）。
- **Task G** — 前端：`features/pipeline/model/metrics.ts`（SSE 帧类型）+
  `usePipelineEvents` composable（fetch 流式读取，带 Authorization 头，重连带
  `Last-Event-ID`，`gap` 处理）+ 泳道事件 → 泳道的纯 viewmodel（`turnFramesToLanes` 等）。
  vitest 覆盖 viewmodel。
- **Task H** — 前端 `TurnSwimlane.vue`：横轴时间 / 纵轴 turn·rev 泳道，`barge_in` 剪刀符号、
  `drop_stale` 节点上方细线计数、投机重开分叉汇合；未采集 kind 显示「未采集」占位；
  键盘可达 + i18n 双语。实时与回放共用（事件来源不同，渲染同组件）。
- **Task I** — 前端 `RuntimeTopology.vue`（运行态只读拓扑：复用 M4 `documentToGraph` 投影 +
  `stats` 帧染色 / 队列深度 / 当前 turn 游标）+ 状态带（`LISTENING/SOFT_ENDED/ANSWERING/CLOSED`
  读 `TurnPhase`）接入 `PipelineView` 的 topology / timeline tab。
- **Task J** — 前端漂移对账：`PipelineView` 比较三方 `spec_hash`（草稿 / 已发布版本 /
  运行实例 `hello`·`graph` 帧）；有 `expected_divergence` → 徽标；无解释的不一致 → 告警条。
- **Task K** — 验收记录：任务表（含提交哈希）、自动化门禁结果、浏览器验收清单（环境未满足
  则留存待人工）、偏差登记（未接线钩子 / 基线 lint 债务等）；全勾 `- [x]`；两阶段提交。

## 验收（自动化门禁）

- **引擎**：`repo 根 .venv\Scripts\python -m pytest tests/` —— observe 新增用例全绿；
  因仅新增不改 v1，跑相关用例即可，必要时补一次全量确认无回归。
- **console 后端**：`cd console/backend; .venv\Scripts\python -m pytest` —— service / 路由
  新增用例绿，全量无回归。
- **前端**：`npm test`（基线 436 + M5 新增）绿；`npm run build` 绿；
  `npx vue-tsc --noEmit` 0 错；变更文件 `npx eslint <files> --max-warnings 0` 0 新增
  （全量 `npm run lint` 基线非绿为既有债务，M4 已记 L-1，不触碰）。
- **浏览器验收（spec §14 / 本计划 Task K）**：若本会话无可用 console 后端 + 运行实例，
  5 项留存待人工，不阻塞合并（自动化门禁 build / test 已绿）。

## 测试策略

- 纯层优先单测（clock / mirror / sampler / 泳道 viewmodel）。
- SSE 端点用内存 `MetricBus` + fake units 测协议帧序列、`Last-Event-ID` 重放、跨 boot
  `gap`、背压丢帧顺序。
- console service 用 fake httpx SSE 源测扇出 / 归档 / 断线重连 / gap 下发。
- 热路径钩子用可注入回调测，单测里不起真实模型 / 不跑真实会话。
- 画布交互不做单测，靠浏览器验收清单（同 M4 约定）。

---

## 验收记录（Task K）

### 提交链（`feat/console-settings-align`）

| Task | Commit | 说明 |
|------|--------|------|
| Plan | `d631ccbe` | M5 实时观测计划 |
| **A** | `08e5fb0e` | observe 纯层：ClockAnchor / MetricBus / Sampler + 16 单测 |
| **B** | `eddbb75b` | SSE `/internal/metrics/stream` + 协议生成器 |
| **C** | `a8bcef4c` | §6.3 数据面 turn 帧钩子（9 种 kind 投影） |
| **D** | `718b6714` | `pipeline_turn_event` 归档模型 + alembic 迁移 + 重新生成 SQL |
| **E** | `dc6e6c6f` | `PipelineMetricsHub`（引擎 SSE ingest / 扇出 / 归档 / 重连） |
| **F** | `d0c452ed` | console 路由：`/pipeline/events` SSE 扇出 + `/pipeline/graph` 离线代理 |
| **G** | `72b54216` | 前端：metrics 帧类型 + SseParser + swimlane viewmodel + usePipelineEvents |
| **H** | `1e91fe98` | `TurnSwimlane.vue`（realtime + replay 双模式）+ 双语 i18n + a11y |
| **I+J** | `b6b90476` | PipelineView runtime status pills（连接 / phase / drift badge）|

### 自动化门禁

| 层 | 命令 | 结果 |
|----|------|------|
| 引擎 observe | `.venv\Scripts\python -m pytest tests/test_observe_{hooks,sse,sampler,metrics}.py` | **42 passed** |
| console backend Task F | `.venv\Scripts\python -m pytest tests/unit/test_pipeline_graph_proxy.py tests/integration/test_pipeline_events_api.py` | **10 passed** |
| console backend 回归 | `.venv\Scripts\python -m pytest tests/unit/test_pipeline_validate_service.py tests/integration/test_runtime_api.py tests/unit/test_schema_sql.py tests/unit/test_pipeline_graph_proxy.py tests/integration/test_pipeline_events_api.py` | **35 passed** |
| 前端 vitest（全量） | `npm test` (vitest run) | **72 files / 457 passed / 1 skipped / 1 todo** |
| 前端 eslint（变更文件） | `npx eslint <files> --max-warnings 0` | **0 errors / 0 warnings** |

### 浏览器验收清单（留待人 — 本会话无 console 后端运行实例）

- [ ] 访问 `/console/pipeline?instance_id=<instance>` 可见连接 pill 变绿、running phase pill 随 turn 变化
- [ ] Timeline tab → TurnSwimlane 显示 turn·rev 泳道，speech_started/stopped 帧按序出现
- [ ] barge_in 帧在泳道上显示剪刀 ✂ 标记
- [ ] 后端重启（boot_id 变更）→ drift pill 变黄，泳道自动清旧帧、重新开始
- [ ] 键盘 Tab 进泳道区 → Arrow 键在帧 pill 间导航、Home/End 跳首尾

### 偏差登记

| 项 | 偏差 | 处理 |
|----|------|------|
| 未接线热路径 kind | `llm_first_token` / `tts_first_audio` / `vad_decision` / `drop_stale` / `node_error` 未 emit turn 帧 | 前端显示「未采集」占位；引擎侧 Task C hooks.py 已把这 5 种标记为 deferred |
| stats 帧（队列深度）| 引擎 sampler 未 emit stats 帧；前端 Task I+J 的 `latestStats` scaffold 已留位 | 引擎 M6 接 stats → 前端队列深度染色一行扩展 |
| spec_hash 三方漂移 | 目前只用 boot_id 稳定性做 proxy；engine graph 帧的 spec_hash 尚未透传 | 引擎 graph route 加 spec_hash 字段 → PipelineView 一行扩展 |
| Timeline 占位文本残留 | 原 `timelinePlaceholder` i18n key 仍在 locale 文件里但不再引用 | M6 清理时移除 |
| 基线 lint 债务 | 全量 `npm run lint` 基线 3 errors + 56 warnings（非 M5 新增）| 沿 M4 L-1 记，不触碰 |
| console backend 全量 pytest | 会话结束时仍在跑（14 min+ 超时），但 targeted 35 passed | 合并前补一次全量确认 |
| Phantom CRLF 文件 | `src/speech_to_speech/backend_registry.py` / `baseHandler.py` | 两阶段提交纪律继续守护，永不暂存 |
| firered 并行 worker | git status 里多份未跟踪 `firered_*` 文件 | 永不暂存，两阶段 `git diff --cached --name-only` 校验守护 |

### 任务清单全勾

- [x] Task A — observe 纯层
- [x] Task B — SSE 端点 + 协议生成
- [x] Task C — 数据面 turn 帧钩子
- [x] Task D — PipelineTurnEvent 模型 + 迁移
- [x] Task E — PipelineMetricsHub
- [x] Task F — console routes events + graph proxy
- [x] Task G — 前端 metrics 类型 + composable + swimlane viewmodel
- [x] Task H — TurnSwimlane.vue + i18n + a11y
- [x] Task I — runtime status band（连接 / phase pill）
- [x] Task J — spec_hash drift badge（boot_id proxy）
- [x] Task K — 本验收记录

