# 把 KV Cache 搬进全双工语音链路：DuplexKit 在 S2S 工程中的落地复盘

> 技术复盘 / 公众号稿
>
> 适用读者：语音工程、LLM 推理、后端架构与性能优化方向的技术开发者
>
> 口径说明：本文把「已落地」「待实测」和「方案目标」严格分开。代码层面已落地的优化给出源码锚点；性能数字凡未经过本仓库统一 baseline 实测复现的，均标注为**目标值/上游参考值**。读者不要把目标值当成压测结论。

---

## 一、为什么要引入 DuplexKit：改造前的三个硬瓶颈

我们维护的 speech-to-speech（下称 S2S）是一个典型的级联式全双工语音系统：

```
WebSocket / WebRTC → VAD → STT → LLM（chat-completions） → TTS → 流式播放
```

这套链路稳定、可运维，但在真实对话里会遇到三类结构性问题。

### 1.1 LLM 在「用户说完」之后才启动，TTFA 被串行链路锁死

仓库的延迟日志给出过一条典型记录（`docs/response-latency.md:8`）：

```
Turn turn_3 rev=0 latency: stt=0.18s llm=1.24s llm_first_tts=0.42s
tts_ttfa=0.12s e2e=2.01s vad_settle=0.61s vad_decision=0.36s ...
```

注意两点：LLM 阶段耗时 1.24s，占整个 e2e 2.01s 的大头；VAD settle 又有 0.61s。原因是：**LLM 请求要等 VAD finalize 后才发起**，每一轮都以整包 chat history 重新请求。用户在说话、犹豫、补话的这段时间里，推理资源是空闲的。

### 1.2 每轮整包重发，前缀复用完全交给黑盒 provider

LLM 走的是外部 OpenAI 兼容端点（`config/split-2b/prod.yaml:74-78`，生产为 chat-completions + qwen3-32b）。历史序列化在 `Chat.to_transformers_chat`（`LLM/chat.py:1352`）和 `_to_responses_api_chat_locked`（`:1260`）完成，每轮重新组织消息、重新 prefill。

是否命中 prefix cache、命中多少、何时失效， pipeline 侧完全不可见；一旦 `Chat._apply_compaction`（`chat.py:1712`）或 `compact_audio_history`（`:1101`）改写了历史中段，前缀就断了。

### 1.3 话轮控制依赖静音定时器与外挂判决模型，缺少上下文级信号

VAD 侧默认 `min_silence_ms=64`，生产 profile 为 450/500ms（`config/split-2b/prod.yaml:29`）；另有 Smart Turn ONNX 模型（`VAD/smart_turn.py:34`）做语义判决。这是一套「计时器 + 外挂模型」的组合：

- 必须对静音时长做权衡：短了容易被犹豫打断，长了用户感觉 AI 反应慢；
- barge-in 只能整段 `CancelScope.cancel()`（`api/openai_realtime/websocket_router.py:1810`），AI 已经说出去的内容无法优雅地「边说边改」；
- 没有 backchannel（附和）能力，用户说长句时 AI 只能沉默等待。

DuplexKit 给出的答案很直接：**不要只在文本层做级联，把 KV 生命周期本身变成可编程对象**。它在 llama.cpp 之上用 `seq_rm` 做部分回滚、用位置记账做增量追加、用 logit probe 做上下文内判决。我们做的工程工作，是把这套能力沉淀成 S2S 可选择、可灰度、可回滚的后端与旁路。

---

## 二、DuplexKit 的 KV 机制：先讲清楚我们迁移的是什么

### 2.1 它不是 RadixAttention，而是「应用层的 KV 生命周期编排」

先纠正常见误解：DuplexKit 自身没有实现 KV 缓存池、前缀哈希树或块级 LRU。真正的 KV 张量存在 llama.cpp 的 `llama_memory` 中。DuplexKit 的核心在三个东西：

1. **位置记账**：`pos0_sys / pos0_turn_start / pos0_ai_start / pos0` 和 `pos1_sys / pos1`（`streaming_kv_server.py:480-492`），所有追加与回滚以位置为锚。
2. **部分回滚**：`llama_memory_seq_rm`，两条绑定路径分别是 `duplex_kv_seq_rm`（`kv_driver.py:482`）和直连 ctypes（`:1040`）。
3. **能力探测与失败快速**：启动时检查 `supports_partial_rollback`，不满足直接抛错（`streaming_kv_server.py:415-420`）——这是不可退让的前提。

所谓「命中」，在这里是位置连续：下一步的 `start_pos` 就是上一步的 `pos0`；文本模式下通过 token 级 LCP 算出可保留前缀，只对尾部 `seq_rm` 并重新 decode（`kv_driver.py:177-210`）。

### 2.2 Probe 的核心套路：临时写入 → 读 logits → 立即回滚

每一次话轮探测（`turn_push_probe`，`streaming_kv_server.py:637`）做同一件事：

```python
pos_before_probe = self.pos0
pos_after_probe = self.driver.decode_tokens(
    self.probe_tokens, pos_before_probe, seq_id=self._seq_main, need_last_logit=True
)
logits_map = self.driver.get_logits_subset(list(self.turn_tags.values()))
# ... 读 W/B/S/I 四类 tag 的概率 ...
self.driver.seq_rm(self._seq_main, pos_before_probe, -1)
self.pos0 = pos_before_probe
```

probe 产生的临时 KV 被立刻删除，正式会话上下文保持干净。附和生成（`turn_generate_backchannel`，`:735`）、首分句预取（`turn_prefetch_first_clause`，`:787`）使用相同模式：投机生成 → 命中则采用，用户继续说话则 epoch 作废并回滚。

完整的生命周期（初始化 → 触发 → 查询/命中 → 追加 → probe → 回滚/提交 → 压缩回收 → 会话重置）我们画在了方案文档的 Mermaid 图里（`docs/scene/duplexkit-kv-analysis-and-s2s-optimization-CN.md` 第 1.6 节）。

---

## 三、S2S 工程落地：五个模块，逐项拆解

> 提交基线：`aeb10ea4 feat(llm): 新增 duplex-kv 和 gemma4-mmproj LLM 后端支持`（2026-12-21）。该提交落地了后端注册、bridge 客户端、LCP 状态层、probe manager、事件模型与控制台页面等；下述「已落地」均以此为准。

### 3.1 模块一：两个新 LLM 后端（`duplex-kv` / `gemma4-mmproj`）

**改造前问题**：S2S 只有 chat-completions / transformers / MLX 等文本历史后端，LLM 在外部黑盒服务里，工程侧没有 KV 控制接口。

**改造方案**：注册两个新后端（提交锚点 `src/speech_to_speech/backend_registry.py`，对应参数类 `arguments_classes/duplex_kv_language_model_arguments.py` 与 `gemma4_mmproj_language_model_arguments.py`）：

- `duplex-kv`：通过 HTTP+SSE 连接外部 `streaming_kv_server` 的 `/v1/duplex/*` 接口。handler 见 `LLM/duplex_kv_language_model_handler.py`，bridge 客户端见 `LLM/duplex_kv_bridge_client.py`。配置样例 `config/duplex-kv/prod.yaml`。
- `gemma4-mmproj`：在前者基础上增加 PCM 推送能力，`--audio_enabled` 开启后把音频块以 `pcm_f32_b64` 形式推给 bridge 的 `turn/push_probe`，对应 DuplexKit 的 `AUDIO_STREAM` 路径。handler 见 `LLM/gemma4_mmproj_language_model_handler.py`，配置样例 `config/gemma4-mmproj/prod.yaml`。

**实现逻辑要点**：

- 参数分两组：bridge 连接参数（`bridge_url`、`bridge_timeout_ms`、`request_timeout_s`）与会话参数（`n_ctx`、`n_seq_max`、`session_seq_group`、`reset_system_prompt` 等）。`n_ctx`/`n_seq_max` 只是客户端声明，**服务端实际加载值优先**，避免虚假承诺。
- 新后端默认不生效：不显式指定 `--llm_backend duplex-kv|gemma4-mmproj` 时，原有链路上任何行为都不变。
- `gemma4-mmproj` 的 `--text_only_fallback=True` 是重要的降级护栏：bridge 报 mmproj/audio 能力错误时，本轮自动回退文本路径，不让通话失败。
- 配置与环境变量约定：全局 KV 参数 13 个、`duplex-kv` 参数 12 个、`gemma4-mmproj` 新增/覆盖 7 个，环境变量只有 `DUPLEX_KV_BRIDGE_URL`（仅覆盖 URL，不翻转 enable 开关）。完整清单见方案文档附录 C。

### 3.2 模块二：只读 KV Probe 旁路（`KVProbeManager`）

**改造前问题**：VAD partial 帧与 ASR partial hypothesis 只用于字幕与最终请求，推理阶段拿不到「用户还在说话时模型怎么想」的信号。

**改造方案**：新增进程级 `KVProbeManager`（`src/speech_to_speech/pipeline/kv_probe_manager.py`，约 981 行），通过 `--enable_streaming_kv_probe` 显式开启。它挂在引擎的观察者锚点上：transcription / speech / audio / history-invalidation 回调，不进入主队列。

**实现逻辑要点**（源码模块 docstring `kv_probe_manager.py:1-27` 写得很清楚）：

1. **只读**：不碰 turn control、response queue、cancel scope、response creation；`kv_probe_controls_turn` 参数虽然接受并可热更新，但 `snapshot()` 永远返回 `controls_turn_active=False`，直到 Phase 2。
2. **永不向主链路抛异常**：所有公开回调吞掉异常并转成 `event_type="error"` 事件——旁路故障不能拖垮通话。
3. **三路 sink**：每个事件写入有界 RingBuffer、进程内 `ProbeBroker`（WS/SSE 扇出）、以及一条 `KV_PROBE` 机器日志。
4. **按 session 隔离**：LCP 状态与节流状态都按 `session_id` 存储；`kv_probe_throttle_ms=240`、`kv_probe_min_interval_ms=120` 控制出站频率。
5. **热更新与降级**：内部接口 `GET/PATCH /internal/kv-probe/config`（`websocket_router.py:1358/1376`）允许白名单字段热更新；启动未开启但收到 PATCH 时走 pending-config 降级路径，不会丢弃配置。

### 3.3 模块三：token 级 LCP 差分层

**改造前问题**：ASR partial hypothesis 反复修订（"明天天气…呃…北京明天天气"），文本层若按字符串前缀近似判断，中文多字节分词边界很容易误命中；整包重发则完全浪费已算过的 token。

**改造方案**：新增 `LLM/lcp_diff.py` 与 `LLM/lcp_session_state.py`（提交中分别 70/119 行），实现与 DuplexKit `kv_driver.py:177-210` 等价的逐 token LCP：

```
prev_tokens 与 new_tokens 逐项比较 → lcp
lcp == len(prev) == len(new) 且位置未变 → n_decoded=0，零增量
否则 keep_end_pos = body_start + lcp
  Route A（可 seq_rm）：seq_rm(keep_end_pos, -1) + decode_tokens(tail)
  Route B（无 seq_rm）：version++ 标记旧 segment stale，只发 suffix 或完整消息 + prefix_id
```

**实现逻辑要点**：

- 逐 token 而不是逐字符；tokenizer 由调用方注入，模块本身不绑定具体模型。
- `Chat` 新增历史变更监听器（`LLM/chat.py`，提交中 +55 行）：在 rollback、audio compaction、`_apply_compaction` 等修改历史的位置触发观察者通知，probe manager 收到后发 `lcp_invalidate` 事件并重置前缀状态。这解决了「历史中段改写不能做部分 LCP 保留」的正确性问题。
- `--kv_lcp_enabled` 默认 True（只做统计，不改变主链路）；`--kv_lcp_suffix_only` 默认 False 且有 host 白名单 `kv_lcp_allowed_hosts` 双重护栏。当前构建中 suffix 变换尚未启用（`llm_proxy.py:252-259` 明确记录 body unchanged）——这是**已实现开关、未实现改写**的诚实状态，不做夸大。

### 3.4 模块四：事件模型与全链路可观测

**改造前问题**：只有 turn latency 日志（`docs/response-latency.md`）能看到 STT/LLM/TTS 阶段耗时，看不到 probe 是否命中、LCP 命中多少 token、何时失效。

**改造方案**：

- 新增 `OpsKVProbeEvent` 事件模型（`console/backend/app/models/ops_kv_probe_event.py`）、迁移脚本 `0059_ops_kv_probe_event.py`、仓储层与索引服务（`ops_kv_probe_indexer.py`，291 行）。
- 后端提供 `ops_kv_probe` 路由（177 行）与 service（257 行）；前端新增 KV probe 配置抽屉、事件表、概率条、统计卡片等组件（`console/frontend/src/components/kvprobe/*`）。
- pipeline 侧 `pipeline/events.py` 增加 KV 事件类型，`pipeline/observe/hooks.py` 增加事件总线钩子。

**实现逻辑要点**：观测分三层——进程内 RingBuffer（`kv_probe_ring_size=1000`）用于实时状态页；`ProbeBroker` 用于 WS/SSE 推送；持久化事件入库供控制台查询历史。三层共享同一事件 vocabulary（`partial_probe / final_probe / decision / error / lcp_invalidate / overlap_probe`），保证「一次 probe」在日志、状态页、数据库里是同一个概念。

### 3.5 模块五：配置体系与灰度开关

**改造前问题**：任何 KV 相关改动如果直接作用于主链路，风险不可控；生产 configuration 需要「可复制、可回滚、默认关闭」。

**改造方案**：

- 三组参数数据类全部按仓库既有 `help / hot_reloadable / apply_target / scope / ui_hints` 约定定义（probe 组走元数据字典，后端组仅保留 `help` 以兼容 HfArgumentParser——详见 `duplex_kv_language_model_arguments.py:9-17` 的注释）。
- 新增 `config/duplex-kv/prod.yaml`（35 行）、`config/gemma4-mmproj/prod.yaml`（40 行）、`config/local/prod.duplex-kv.yaml`（163 行）三套样例；不改动既有 `split-2b/prod.yaml` 等业务配置。
- `.env.example` 增加 `DUPLEX_KV_BRIDGE_URL` 说明（提交中 +2 行）。
- 前端能力元数据字典新增后端选项（`models/builtin.py`，提交中 +40 行），CardTab 改为基于元数据字典的下拉多选组件，并补了单元测试（`CardTab.spec.ts`）。

**实现逻辑要点**：从配置解析层 `config.py:360-363` 把 KV 字段从核心字段中分流，交给 `KVProbeManager` 消费；`maybe_start` 在 `enable_streaming_kv_probe` 为 false 时直接返回 None（`kv_probe_manager.py:925-930`），做到真正的默认关闭。

---

## 四、量化呈现：性能优化成果怎么看

这一章需要特别说明口径。我们把数据分成三档，请读者对号入座：

- **A 档｜已实测**：来自仓库日志/文档的真实探测值；
- **B 档｜上游参考**：来自 DuplexKit 文档的实测值，硬件与模型不同，**不能直接当作本工程的压测结论**；
- **C 档｜方案目标**：以 A 档为基线、依据机制推算的验收目标，待 Phase 0 基线复测后冻结。

### 4.1 延迟类指标

| 指标 | 改造前（A 档） | 改造后（B 档，DuplexKit 参考） | 改造后（C 档，本工程目标） | 主要贡献模块 |
|---|---|---|---|---|
| 端到端 TTFA（用户说完→AI 首声） | 2.01s（`docs/response-latency.md:8`） | 282–485ms（Route-B） | Phase 1 <800ms；Phase 2 <500ms | 新后端 + probe 前置 + prefetch |
| LLM 阶段耗时 / TTFT | 1.24s（`response-latency.md:8`） | 54–67ms（Route-B 参考） | 命中样本 <200ms | 前缀复用 + LCP 增量 |
| 发声中打断 → 新轨首块 gap | 整段 cancel 后重发（约 1.5–2.0s） | ~80ms（STEER 参考） | <200ms | overlap probe + 分句级 STEER（Phase 2） |
| 单次 probe 总耗时 | 无对应能力（静音窗 450–500ms） | 58–66ms | 以 probe 事件实测分布为准 | logit probe + 回滚 |
| 附和生成 | 无此能力 | 74–98ms | 新能力，阈值 `--kv_backchannel_threshold=0.92` | backchannel + 回滚 |

### 4.2 内存与容量类指标

| 维度 | 改造前 | 改造后 | 口径 |
|---|---|---|---|
| KV 上下文增长 | 每轮整包重发，历史 token 随轮数线性增长 | 位置连续追加 + LCP 命中零增量；超阈值触发文本化 compaction（`seq_rm(pos0_sys,-1)` + 最近 4/6 轮文本重 prefill） | 机制已落地于 DuplexKit；S2S 侧对应的会话级回收为 Phase 3 目标 |
| RingBuffer 内存上界 | 无 probe 事件缓冲 | `--kv_probe_ring_size=1000`，有界环形缓冲，可动态 resize | 已落地（`kv_probe_manager.py:248-249`） |
| 会话隔离 | 每 unit 一会话，池满拒绝 | `session_seq_group` + 按 session_id 的 LCP/节流状态 | 已落地（配置/状态层） |
| GPU 显存总量 | 单模型；生产 40.30 GPU1 实测 13393 MiB（`docs/gpus.md:79`，既有模型形态） | 不新增模型权重；bridge 模式共享 DuplexKit 服务端的一块模型 | 架构性结论，非实测对比 |

### 4.3 前端/console 侧指标

公众号读者常问「首屏加载、渲染流畅度」这类指标，这里给出**诚实回答**：

- 本次 DuplexKit 落地的 **console 前端改动集中在 KV probe 观测页面**（`KvProbeEventTable.vue` 363 行、`KvProbeConfigDrawer.vue` 407 行、概率条与统计卡片等）与模型能力多选组件改造（`CardTab.vue`）。这些是**新增能力页面**，不是对既有首屏的加载优化。
- 仓库中没有公开的「首屏加载耗时」或「FPS」前后对比数据集。我们不编造这类数字。工程上把 probe 事件放在有界 RingBuffer + 分页/限量的状态接口（`GET /internal/kv-probe/state?limit=100`，上限 1000），目的是让高频事件不会拖垮渲染；`kv_probe_throttle_ms=240` 从源头控制事件产生速率。
- 可验证的「响应能力提升」体现在 API 侧：probe 配置 GET/PATCH 走内部接口，热更新白名单字段（`KV_PROBE_FIELD_NAMES`）无需重启进程；未启用时状态接口仍返回 200 + 默认配置，前端可稳定渲染空状态（`websocket_router.py:1320-1356`）。这是确定的工程收益，但没有「从 X ms 降到 Y ms」的实测对照。

**一句话总结量化结论**：延迟指标的改进方向与目标清晰（TTFA 2.01s → <500ms、LLM TTFT 1.24s → <200ms），其中 2.01s/1.24s 是本仓库真实日志、参考值是 DuplexKit 上游数据；前端首屏/FPS 不在本次优化范围内，不做虚假承诺。所有 C 档目标必须以 Phase 0 的 ≥50 cold + 50 warm 采样冻结后才可对外引用。

---

## 五、业务价值与工程长期收益

### 5.1 用户可感知的业务价值

- **响应更快**：对话从「等用户说完再想」变成「边听边判断」，TTFA 目标从 2s 级压到 sub-second；用户不再盯着沉默等回复。
- **打断更像人**：barge-in 从整段 cancel 升级为 CONTINUE / HOLD / YIELD / STEER 四类决策；AI 能在当前文节读完后再切轨，而不是把说了一半的句子硬切断。
- **长对话不衰减**：位置连续 + LCP 前缀复用 + 文本化 compaction，让历史长度不再线性推高 TTFT（目标层面；Phase 3 完成多会话扩展后覆盖全部会话）。
- **新交互能力**：附和（backchannel）、首分句预取、犹豫等待——这些是旧链路结构上做不出来的体验。

### 5.2 工程长期收益

1. **KV 从黑盒变成可控资源**：以前「provider 缓存命中率」是外部系统的内部指标；现在 `n_reused/n_decoded`、probe 决策、LCP 命中/失效都进入统一事件体系，可诊断、可回归。
2. **可灰度和零影响回退**：所有开关默认关闭或未显式选择；关闭后回到原有级联链路，指标应在基线 ±5% 内（验收项）。
3. **多后端共存而非替换**：`chat-completions / responses-api / transformers / mlx-lm / duplex-kv / gemma4-mmproj` 并存，按场景路由；Linux/CUDA 的 shim 重编译是独立里程碑，不阻塞已有生产流量。
4. **正确的抽象边界**：只读旁路先上（Phase 1），话轮控制权后交（Phase 2）；复杂度和风险被切成可验收的阶段。这种「先观测、再决策」的拆分对任何实时系统改造都适用。
5. **可复制的方法论**：位置记账、投机回滚、代际 epoch、前缀版本键——这些模式不只服务语音场景，也可迁移到任何有长上下文复用需求的高并发推理系统。

---

## 六、写在最后：哪些坑值得我们再聊

回顾这次落地，最值得交流的不是某行代码，而是几个判断：

- **不要迷信「缓存命中率」数字**：LCP 命中率是前缀命中，不等于回答正确；tokenizer 不一致时的误命中比不命中更危险。
- **先做只读旁路再动控制流**：probe 初期只给候选，Smart Turn 保留最终决策权，这个保守选择让整个改造可回滚。
- **区分「已实现开关」和「已实现能力」**：`--kv_lcp_suffix_only` 已实现开关与白名单，但 suffix 改写本身在当前构建中未启用；技术文章必须讲清楚这条边界。
- **前端体验优化要有真实数据**：KV 改造解决的是后端延迟与可观测，没有首屏/FPS 的实测对照就不要写进成果清单。

如果你也在做实时语音、LLM 推理缓存或多会话 KV 隔离，欢迎在评论区交流：你们在上海量级下如何权衡 probe 频率与误判率？prefix cache 失效时怎么保证上下文不被污染？后续我会继续整理 Linux/CUDA shim 重编译与 Phase 2 双序列 overlap 的实战记录。

---

## 参考锚点（方便读者按图索骥）

- 方案文档：`speech-to-speech-src/docs/scene/duplexkit-kv-analysis-and-s2s-optimization-CN.md`
- 参数清单：同上，附录 C
- 核心源码：`src/speech_to_speech/pipeline/kv_probe_manager.py`、`LLM/lcp_diff.py`、`LLM/lcp_session_state.py`、`LLM/duplex_kv_language_model_handler.py`、`LLM/gemma4_mmproj_language_model_handler.py`
- 基线日志：`docs/response-latency.md:8,23`
- 落地提交：`aeb10ea4`（2026-12-21）
