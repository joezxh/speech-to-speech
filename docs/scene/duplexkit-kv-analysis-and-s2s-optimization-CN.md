# DuplexKit KV 机制分析与 speech-to-speech 场景优化方案

> 文档类型：技术分析与落地规划（纯方案设计，不含任何代码改动）
>
> 分析对象：`D:\projects\llm-runtime\DuplexKit`（下称 DuplexKit）与 `D:\work\qwen-audio-agent\speech-to-speech-src`（下称 s2s）
>
> 基线草案：`D:\projects\llm-runtime\DuplexKit\artect.md` 第三部分（适配性）与第四部分（优化方案）。本文在其基础上修正了已核实的代码锚点/数值偏差，并补全 KV 全生命周期流程图、特性能力边界与验收门槛。
>
> 证据约定：`path:line` 均为分析时点的源码行号；凡标注「文档宣称」的性能数字均**未经实测复现**，不可作为验收事实。

---

## 0. 结论摘要

1. **DuplexKit 没有自研 KV 缓存池**。它不包含 RadixAttention、前缀哈希树、块级 LRU、引用计数等数据结构；真正的 KV 张量存于 llama.cpp 的 `llama_memory`。DuplexKit 的核心贡献是**应用层的 KV 生命周期编排**：位置记账（`pos0*`/`pos1*`）+ 部分回滚（`llama_memory_seq_rm`）+ 双序列隔离 + ASR 文本 LCP 差分 + 阈值触发的文本化 compaction。
2. **“缓存命中”在这里是位置连续性，不是内容寻址**。AUDIO_STREAM 模式下一步的 `pos0` 就是下一步的 `start_pos`；TEXT_ONLY 模式下由 token LCP 算出可保留前缀长度，只对尾部 `seq_rm` + 重新 decode。`n_reused`/`n_decoded` 是这一差分的直接观测指标。
3. **投机 probe 是 KV 复用增益的核心来源**：临时 decode 1 个 probe suffix → 读 4 类 tag logits → 立即回滚（`seq_rm(p, -1)`），因此话轮判定、附和生成、首分句预取都不污染正式会话上下文。
4. **s2s 当前不具备直接复用原生 shim 的条件**：生产 LLM 是外部 OpenAI 兼容端点（`chat-completions` + `qwen3-32b`），pipeline 侧看不到 KV。可移植的是**语义**（LCP 增量、版本/epoch 作废、回滚映射、稳定前缀键），不是 `duplex_kv_*` ABI。
5. **推荐路线**：生产先走 Route B（llama.cpp/vLLM 侧的 prefix-cache/LCP 代理 + 会话版本键），本地 PoC 用 Route A（duplex.cpp shim）验证机制；按 Phase 0→3 渐进落地，probe 初期仅输出候选，最终决策权保留在现有 Smart Turn/LLM Handler。
6. **原草案已核实偏差**（必须在方案中修正）：
   - `artect.md:130-135` 的压缩阈值 `n_ctx-1536 / n_ctx-512` 与代码不符；实际为软 `n_ctx-max(1024, needed+512)`、硬 `n_ctx-max(384, needed+128)`（`streaming_kv_server.py:565-569`）：`needed=256`（`turn_push_probe` 入口）时为 `n_ctx-1024 / n_ctx-384`，`needed=512`（`turn_speak_stream` 默认）时为 `n_ctx-1536 / n_ctx-640`。
   - `artect.md:180` 把 `_TextTurnInputFeeder` 放在 `kv_driver.py`；实际类定义在 `streaming_kv_server.py:289`，LCP 循环在 `kv_driver.py:194`。
   - `artect.md:404` 把 `_TurnStateGuard` 放在 `turn_gate.py`；实际在 `native_audio_duplex.py:934`。
   - `artect.md:189` 称 `n_seq_max=2` 是硬上限；代码默认确为 2（`kv_driver.py:1293`），但 `scripts/record_ai_to_ai_demo.py:419-431` 已有 `n_seq_max=4` 的双脑共享 driver 演示，只是 `_compact_seq0_history` 仅覆盖 seq0。

---

## 第一部分 DuplexKit KV 机制深度分析

### 1.1 分层结构与职责

| 层 | 关键文件与锚点 | 职责 |
|---|---|---|
| L0 Native | `duplex.cpp`（外部仓库）/`llama.dll`/`mtmd.dll` | KV 张量实际存储、分页、注意力计算、音频编码；暴露 `duplex_kv_*` shim |
| L1 Driver | `duplex_kit/llm/kv_driver.py:69` `BaseKVDriver`；`:275` `CShimKVDriver`；`:767` `DirectCtypesKVDriver` | 统一 tokenize / decode / `seq_rm` / memory_clear / audio / text-sync / logits / sample；两条底层绑定路径 |
| L2 Profile | `duplex_kit/llm/kv_profiles.py:47` `ModelKVProfile`、`:22` `KVCalibrationConfig`、`:348` `detect_profile_name` | 模型帧格式、tag token、探针模板、阈值校准；启动时能力判定，不硬编码模型名 |
| L3 Brain | `duplex_kit/llm/streaming_kv_server.py:363` `StreamingKVBrain` | 位置记账、会话状态、probe/生成/回滚/压缩、overlap、HTTP/SSE 接口 |
| L4 Engine | `duplex_kit/runtime/streaming_kv_duplex.py:433` `StreamingKVDuplexEngine` | 80ms 非阻塞帧循环、VAD/话轮决策、probe 调度、生成/打断/overlap 编排 |

能力描述符 `KVModelCapabilities`（`kv_driver.py:50`）与三态输入模式 `KVInputMode`（`kv_driver.py:33`：`TEXT_ONLY` / `AUDIO_BATCH` / `AUDIO_STREAM`）在启动时由 C 侧能力探测推导（`kv_driver.py:64-67`）。若 `supports_partial_rollback == False`，`StreamingKVBrain` 直接抛 `RuntimeError` fail-fast（`streaming_kv_server.py:415-420`）——这说明**部分回滚是本机制不可退让的前提**，纯 SSM/Recurrent 模型不在支持范围。

### 1.2 核心状态：位置指针而非缓存表

`StreamingKVBrain` 为每个会话维护一组整数锚点（`streaming_kv_server.py:480-492`）：

```python
self.pos0_sys: int = 0
self.pos0_turn_start: int = 0
self.pos0_ai_start: int = 0
self.pos0: int = 0
self.turn_audio_open: bool = False
...
self.pos1_sys: int = 0
self.pos1: int = 0
self.overlap_active: bool = False
```

语义：
- `pos0_sys`：system 前缀结束位置（一条序列的只读基线）。
- `pos0_turn_start`：当前用户轮开始位置，`turn_cancel` 回滚目标。
- `pos0_ai_start`：AI 回答开始位置，`turn_sync_interrupt` 回滚目标。
- `pos0`：主序列当前有效 KV 末端（下一个 `decode_tokens` 的 `start_pos`）。
- `pos1_sys`/`pos1`：overlap 序列（seq_id=1）的基线与末端。

锁：`self._lock = driver_lock if driver_lock is not None else threading.RLock()`（`streaming_kv_server.py:393`）。多实例可共享同一 driver 并显式传入同一把锁（见 `scripts/record_ai_to_ai_demo.py:422-428`），实现“一份模型 + 多序列”隔离。引擎侧另有 `session.state_lock`（`native_audio_duplex.py:1081`）与 epoch 校验（`streaming_kv_duplex.py:553`、`:768-773`、`:1014`）保护异步结果不被旧代际污染。

### 1.3 三种写入路径（更新/插入）

| 模式 | 触发与写入 | 关键锚点 |
|---|---|---|
| `AUDIO_STREAM` | 因果音频编码器增量 `mtmd_audio_stream_push/step` → `_decode_embd` 追加到 KV | `kv_driver.py:1186-1195` |
| `AUDIO_BATCH` | 非因果编码器：`seq_rm(seq_id, start_pos, -1)` 清旧 embedding → 累积 PCM 全量重编码 | `kv_driver.py:1204-1205` |
| `TEXT_ONLY` | ASR partial hypothesis → token LCP → `seq_rm(keep_end_pos, -1)` → 仅 decode 新尾段 | `streaming_kv_server.py:289-350` + `kv_driver.py:177-210` |

LCP 差分的实现（`kv_driver.py:192-208`）：

```python
lcp = 0
max_common = min(len(prev_tokens), len(new_tokens))
while lcp < max_common and prev_tokens[lcp] == new_tokens[lcp]:
    lcp += 1

keep_end_pos = body_start_pos + lcp
if lcp == len(prev_tokens) and lcp == len(new_tokens) and int(current_pos) == keep_end_pos:
    return int(current_pos), lcp, 0  # 完全命中，零 decode

if int(current_pos) > keep_end_pos:
    if not self.seq_rm(seq_id, keep_end_pos, -1):
        raise RuntimeError(...)

tail = new_tokens[lcp:]
new_pos = keep_end_pos
if tail:
    new_pos = self.decode_tokens(tail, keep_end_pos, seq_id=seq_id, need_last_logit=False)
```

`_TextTurnInputFeeder.push_and_sync`（`streaming_kv_server.py:313-350`）把 ASR 累积文本喂入 `text_sync` 并返回 `n_reused`/`n_decoded`；即使 ASR 文本已稳定（`n_decoded==0`）也报告正 `n_rows` 以便继续触发 logit probe。

两种底层 `seq_rm`：
- C shim：`return bool(self._lib.duplex_kv_seq_rm(self._h, int(seq_id), int(p0), int(p1)))`（`kv_driver.py:482`）。
- 直连 ctypes：`return bool(self.llama.llama_memory_seq_rm(self.mem, int(seq_id), int(p0), int(p1)))`（`kv_driver.py:1040`）。

此外存在 `state_seq_save`/`state_seq_load` 扩展点（`kv_driver.py:96-102`、`:485-496`、`:1043-1056`），但代码注释明确标注为“未来 Hybrid SSM / Recurrent state snapshots”，当前 Brain 初始化仍要求 partial rollback，因此该扩展未启用。

### 1.4 失效/回滚的八类触发点

| # | 触发 | 回滚动作 | 锚点 |
|---|---|---|---|
| 1 | 每次 `turn_push_probe` 读完 logits（及可能的 BC 采样）后 | `seq_rm(seq0, pos_before_probe, -1)`，恢复 `pos0` | `streaming_kv_server.py:716-717` |
| 2 | `turn_generate_backchannel` 生成附和后 | `seq_rm(seq0, pos_before, -1)` | `:773` |
| 3 | `turn_prefetch_first_clause` 预取首分句后 | `seq_rm(seq0, pos_before, -1)` | `:849` |
| 4 | `turn_cancel`（用户取消/误触发） | `seq_rm(seq0, pos0_turn_start, -1)` | `:864` |
| 5 | `turn_sync_interrupt` YIELD/STEER 重写历史 | `seq_rm(seq0, pos0_ai_start, -1)` 后重新 decode 修正文本 | `:1115-1151` |
| 6 | `overlap_end` | `seq_rm(seq1, pos1_sys, -1)` | `:1330` |
| 7 | 上下文压缩（见 1.5） | `seq_rm(seq0, pos0_sys, -1)` | `:535` |
| 8 | `reset_session` | `memory_clear()` 或 `seq_rm(seq0/seq1, 0, -1)` 后重建 system 前缀 | `:600-622` |

引擎层还有“逻辑失效”而非物理回滚的代际机制：`_launch_kv_turn_probe` 在异步回调里检查 `session.closed or session.generation_epoch != epoch or not st.turn_active`（`streaming_kv_duplex.py:553`），prefetch 检查 `st.spec_prefetch_epoch != spec_epoch`（`:768-773`），overlap probe 检查 `session.generation_epoch != epoch`（`:1014`）。旧代际结果直接丢弃，避免回滚到已提交内容。

### 1.5 回收：文本化 compaction 代替 LRU

`_ensure_kv_headroom(needed=512)`（`streaming_kv_server.py:565-569`）：

```python
soft_limit = self.n_ctx - max(1024, needed + 512)
hard_limit = self.n_ctx - max(384, needed + 128)
if not self.turn_audio_open and self.pos0 >= soft_limit:
    self._compact_seq0_history(keep_recent_turns=6)
elif self.pos0 >= hard_limit:
    self._compact_seq0_history(keep_recent_turns=4)
```

`_compact_seq0_history`（`:532-562`）先整体 `seq_rm(seq0, pos0_sys, -1)`，再把最近 N 轮以**文本形式**重新 prefill，历史 token 上限 `max(256, n_ctx // 3)`。本质是“丢弃高体积音频 KV、保留低体积文本 KV”的替换式回收，而非块级淘汰。`turn_push_probe` 入口以 `needed=256` 调用（`streaming_kv_server.py:642`），`turn_speak_stream` 收尾以默认 `needed=512` 调用（`:988-993`）。

### 1.6 完整生命周期 Mermaid 流程图

```mermaid
flowchart TD
    Start(["DuplexKit 启动"]) --> CreateDriver["create_kv_driver<br/>n_ctx=6144, n_seq_max=2<br/>CShim 或 DirectCtypes"]
    CreateDriver --> CapCheck{"supports_partial_rollback?"}
    CapCheck -- "否" --> FailFast["RuntimeError fail-fast<br/>SSM 状态快照未启用"]
    CapCheck -- "是" --> ResolveProfile["resolve_model_profile<br/>gemma4 / qwen_omni / generic 等"]
    ResolveProfile --> ResetSession["reset_session<br/>memory_clear 或 seq_rm 全清"]
    ResetSession --> PrefillSys["decode system 到 seq0/seq1<br/>建立 pos0_sys / pos1_sys"]

    PrefillSys --> EngineLoop["step_waveform 80ms 帧循环<br/>chunk_frames = round(step_ms/80)"]
    EngineLoop --> Trigger{"帧判定<br/>有声 3 帧 / 静默 4 帧<br/>或 AI 发声中重叠"}
    Trigger -- "用户轮开启" --> BeginTurn["begin_turn<br/>写入 user open prefix<br/>pos0_turn_start = pos0"]
    Trigger -- "AI 发声且重叠" --> OverlapBegin["overlap_begin<br/>seq1 重置到 pos1_sys"]
    Trigger -- "无触发" --> EngineLoop

    BeginTurn --> FeedRoutine{"输入模式"}
    FeedRoutine -- "AUDIO_STREAM" --> AudioAppend["mtmd 流式编码<br/>decode_embd 追加 KV"]
    FeedRoutine -- "AUDIO_BATCH" --> AudioReencode["seq_rm 旧 embedding<br/>全量重编码"]
    FeedRoutine -- "TEXT_ONLY" --> LCPQuery["tokenize ASR partial<br/>计算 LCP 前缀"]
    LCPQuery --> LCPHit{"LCP == 全部 token<br/>且 pos0 == keep_end_pos?"}
    LCPHit -- "是" --> HitReuse["命中: n_decoded=0<br/>pos0 不变，零 decode"]
    LCPHit -- "否" --> LCPMiss["seq_rm seq0<br/>keep_end_pos..-1<br/>decode 新尾段"]
    AudioAppend --> Probe
    AudioReencode --> Probe
    HitReuse --> Probe
    LCPMiss --> Probe

    OverlapBegin --> OverlapProbe["overlap_push_probe<br/>seq1 decode + 读 C/H/Y/T logits"]
    OverlapProbe --> OverlapRollback["seq_rm seq1 pos1_before_probe..-1"]
    OverlapRollback --> OverlapDecision{"C / H / Y / T"}
    OverlapDecision -- "YIELD / STEER" --> SyncInterrupt["turn_sync_interrupt<br/>seq_rm seq0 pos0_ai_start..-1<br/>重写已说文本到 KV"]
    OverlapDecision -- "CONTINUE / HOLD" --> EngineLoop
    SyncInterrupt --> EngineLoop

    Probe["decode probe suffix<br/>读 W/B/S/I logits"] --> Speculative{"投机分支"}
    Speculative -- "pB 高" --> BcGen["backchannel 采样<br/>最多 6 token"]
    Speculative -- "pS 高且静默" --> Prefetch["prefetch_first_clause<br/>最多 28 token"]
    Speculative -- "pW / pI" --> NoGen["不生成"]
    BcGen --> ProbeRollback["seq_rm seq0 pos_before_probe..-1<br/>pos0 回退"]
    Prefetch --> ProbeRollback
    NoGen --> ProbeRollback
    ProbeRollback --> Decision{"决策<br/>SPEAK / BACKCHANNEL / WAIT / INTERRUPT"}
    Decision -- "WAIT / 继续听" --> EngineLoop
    Decision -- "INTERRUPT / turn_cancel" --> CancelRollback["seq_rm seq0 pos0_turn_start..-1<br/>turn_audio_open=False"]
    CancelRollback --> EngineLoop
    Decision -- "SPEAK" --> Commit["turn_speak_stream<br/>decode S_tag 正文<br/>pos0_ai_start = 当前位置"]
    Decision -- "BACKCHANNEL" --> CommitBc["复用 BC 文本<br/>送 TTS"]

    Commit --> StreamOut["流式 token → ThoughtStreamFilter → TTS"]
    CommitBc --> StreamOut
    StreamOut --> HeadroomCheck{"_ensure_kv_headroom<br/>pos0 >= soft/hard limit?"}
    HeadroomCheck -- "否" --> EngineLoop
    HeadroomCheck -- "是" --> Compact["_compact_seq0_history<br/>seq_rm seq0 pos0_sys..-1<br/>最近 4/6 轮文本重 prefill<br/>上限 max(256, n_ctx/3)"]
    Compact --> EngineLoop

    EngineLoop -- "会话结束/重启" --> ResetSession
    EngineLoop -- "进程退出" --> Close["close: audio_end / free sampler<br/>mtmd_free / llama_free"]
    FailFast --> Close
    ResetSession --> Close
```

### 1.7 端到端调用链与节拍

```
[启动]
StreamingKVDuplexEngine.__init__            streaming_kv_duplex.py:441
  └─ StreamingKVBrain(...)                  streaming_kv_server.py:364
       └─ create_kv_driver(...)              kv_driver.py:1285
            ├─ CShimKVDriver                kv_driver.py:275
            └─ DirectCtypesKVDriver         kv_driver.py:767
       └─ capabilities + rollback 断言      streaming_kv_server.py:415-420
       └─ reset_session(...)                streaming_kv_server.py:576

[每 80ms 帧]
step_waveform                               streaming_kv_duplex.py:1149
  └─ chunk_frames 累计（默认 3 帧≈240ms）   streaming_kv_duplex.py:457,497
       └─ _launch_kv_turn_probe             streaming_kv_duplex.py:533
            └─ turn_push_probe              streaming_kv_server.py:637
                 ├─ _ensure_kv_headroom     streaming_kv_server.py:565
                 ├─ feeder.begin_turn       streaming_kv_server.py:653
                 ├─ feeder.push_and_sync    streaming_kv_server.py:662
                 ├─ decode probe + logits   streaming_kv_server.py:679-682
                 └─ seq_rm rollback         streaming_kv_server.py:716

[响应]
_launch_kv_speak_stream                     streaming_kv_duplex.py:793
  └─ turn_speak_stream                      streaming_kv_server.py:869
       ├─ decode S_tag 前缀                 streaming_kv_server.py:904-919
       ├─ sample/stream + ThoughtStreamFilter
       └─ turn_end + headroom 检查           streaming_kv_server.py:988-993

[并发重叠]
_launch_kv_overlap_probe                    streaming_kv_duplex.py:986
  └─ overlap_begin / push_probe / end       streaming_kv_server.py:1173/1202/1325
```

### 1.8 Route-A 与 Route-B 的 cache 语义区分

- `Architecture-CN.md:10,51` 的 `llama-server -np 3 -c 3072 --cache-reuse 256` 是 **Route-A** 的 llama-server 槽级/前缀缓存，由 llama-server 自身管理，不属于 DuplexKit Python 代码。
- `streaming_kv_server.py` 的 `seq_rm`/位置记账是 **Route-B** 的显式 KV 控制。本文讨论的“KV 缓存机制”主要指 Route-B；后者才是可迁移到 s2s 的生命周期范式。

---

## 第二部分 特性与能力结构化说明

### 2.1 特性总表

| 特性 | 机制 | 代码锚点 | 增益点 | 指标来源/置信度 | 边界 |
|---|---|---|---|---|---|
| 显式位置记账 | `pos0_sys/turn_start/ai_start/pos0`、`pos1*`，所有 append/rm 以位置为锚 | `streaming_kv_server.py:480-492` | 避免整包重发 prefill；回滚目标 O(1) | 代码确认 | 位置整数依赖单一 driver/ctx，多实例需共享锁 |
| 部分回滚 `seq_rm` | `llama_memory_seq_rm(mem,seq,p0,p1)` 两条绑定 | `kv_driver.py:482,1040` | probe/投机分支零污染；取消后只补 suffix | 代码确认；**<0.1ms 为文档宣称**（`artect.md:175`） | 模型必须支持 partial rollback，否则 fail-fast（`:415-420`） |
| 三模式输入 | AUDIO_STREAM / AUDIO_BATCH / TEXT_ONLY 启动期能力判定 | `kv_driver.py:33,50,64-67` | 同一套上层逻辑覆盖音频原生/非因果/纯文本模型 | 代码确认 | AUDIO_STREAM 依赖 Gemma4 类因果 mmproj；其他模型走降级路径 |
| LCP 文本差分 | token 级最长公共前缀 + 尾部 decode | `kv_driver.py:177-210` | ASR partial 稳定后 `n_decoded=0`，零重复 prefill | `n_reused/n_decoded` 代码确认（`streaming_kv_server.py:348-349`） | 仅前缀命中；历史中段改写必须整体失效 |
| 单 token logit probe | decode probe suffix → 读 4 tag logits → 回滚 | `streaming_kv_server.py:679-716` | 无需外部Smart Turn 定时器即可判 W/B/S/I | `probe_ms` 代码确认（`:730`）；**58–66ms 为文档宣称**（`Architecture-CN.md:153`） | 需模型 chat template 支持 tag token |
| 投机 prefetch / BC | 先生成首分句或附和，再用结果或立即回滚 | `streaming_kv_server.py:735-849` | TTFA 前置；用户继续说话则 epoch 作废 | `gen_ms` 代码确认；TTFA 数字待实测 | 需规避重复附和，参数由 `KVCalibrationConfig` 控制 |
| 双序列 overlap | seq0 主会话 / seq1 overlap，分别维护 pos | `streaming_kv_server.py:390-392,480-492,1173-1330` | AI 发声中不阻塞地做 C/H/Y/T 判定 | 代码确认 | SWA 下不能用 `seq_cp`（`Architecture-CN.md:147`）；压缩仅 seq0 |
| epoch 代际作废 | `generation_epoch` / `spec_prefetch_epoch` 异步回调校验 | `streaming_kv_duplex.py:553,768-773,1014` | 旧结果不会污染新轮 KV | 代码确认 | 需所有异步入口都接入校验 |
| 文本化 compaction | 超阈值整体 rm + 最近 N 轮文本重 prefill | `streaming_kv_server.py:532-570` | 长会话 VRAM 稳定；保留语义历史 | 阈值代码确认；耗时 ~15ms 为文档宣称（`:532` docstring） | 只覆盖 seq0；`n_ctx//3` 上限会丢远 History |
| 能力 fail-fast | 启动检查 `supports_partial_rollback` | `streaming_kv_server.py:415-420` | 避免运行时才发现不可回滚 | 代码确认 | 纯 SSM/Recurrent 不支持 |
| 共享 driver 多实例 | 同一 driver + 同一 `_lock`，不同 seq 组 | `record_ai_to_ai_demo.py:413-431` | 单模型多 agent，无需多份权重 | 代码确认（`n_seq_max=4` 演示） | 默认仍为 2；压缩需按 seq 扩展 |
| 可观测性 | `probe_ms`、`ttft_ms`、`n_reused/n_decoded`、概率与 delta | `streaming_kv_server.py:348-349,725-730,1000` | 可定位 prefill/probe/TTS 瓶颈 | 字段代码确认 | 无跨进程聚合，需自行接入事件系统 |

### 2.2 能力边界汇总

1. **模型/引擎边界**：必须暴露 token 级 KV 追加与部分删除；OpenAI 兼容 HTTP API（如 s2s 生产端点）无法直接满足。
2. **序列边界**：默认 `n_ctx=6144`、`n_seq_max=2`（`kv_driver.py:1292-1293`）；`n_seq_max=4` 有演示但 compaction 未泛化。
3. **SWA 边界**：`swa_full=True`（`kv_driver.py:286`、`:814`）使 `llama_memory_seq_cp` 不可用，seq1 采用“常驻 system + `seq_rm` 重置”的替代方案（`streaming_kv_server.py:1178`）。
4. **状态快照边界**：`state_seq_save/load` 存在但未启用（`kv_driver.py:96-102`），SSM-only 模型仍 fail-fast。
5. **前缀边界**：LCP 只能复用**前缀**；`Chat` 中段改写（compaction、tool 输出重排）会使简单前缀缓存失效，需要版本键或全量失效。
6. **性能数字边界**：probe 58–66ms、TTFA 282–485ms（Route-B）、TTFA ~2.01s / LLM ~1.24s（s2s）均来自 `artect.md:175,177,225,243` 与 `README-CN.md:9`，**均为文档宣称、本文未实测**；落地前必须以统一事件体系建立基线。

### 2.3 性能增益点按机制归因

- **prefill 摊销**：位置连续追加 + LCP 命中 → 每轮只 decode ASR 新尾段，省掉整段 history 重编码。
- **TTFT/TTFA 前置**：probe 在用户仍说话时即运行；首分句 prefetch 把生成提前到 VAD finalize 之前。
- **误打断下降**：W/B/S/I 连续概率 + 静默 EMA 替代固定静音定时器，附和/犹豫/打断由上下文判定。
- **重复音频编码下降**：AUDIO_STREAM 增量编码；TEXT_ONLY 下 ASR 文本稳定后零 decode。
- **长会话 VRAM 稳定**：阈值触发文本化 compaction，避免 KV 无界增长。
- **打断后重算下降**：KV 前缀保留，仅回滚到 `pos0_turn_start`/`pos0_ai_start` 后补 suffix（文档宣称 gap ~80ms，待实测）。

---

## 第三部分 speech-to-speech 架构与适配性判断

### 3.1 现状架构与关键锚点

- 服务形态：核心 pipeline 暴露 `ws://127.0.0.1:8765/v1/realtime`（`README.md:19,364`）；Realtime 路由入口 `api/openai_realtime/websocket_router.py:760`；console 后端 FastAPI `:8000` 反代并做选台/配置管理（`console/backend/app/routers/realtime.py:187,219,251`）。
- Handler 链：`s2s_pipeline.py:433` `_build_handlers()` 装配 VAD → STT → LM → LMOutputProcessor → TTS（`:458-460`、`:621`）；每 `PipelineUnit` 独占队列与会话（`pipeline_unit.py:116-127`）。
- 生产 LLM：`config/split-2b/prod.yaml:74-78` 为 `backend: chat-completions`、`model_name: qwen3-32b`、外部 `BASE_URL`；本地/transformers 路径默认 `Qwen/Qwen3.5-4B`（`LLM/language_model.py:194`）。**本仓不含 llama.cpp/vLLM 引擎本体**。
- 历史与提示：`Chat`（`LLM/chat.py:155`）、`chat_size=30`（`arguments_classes/language_model_base_arguments.py:52-60`）、`compact_history=True`（同文件 `:85-89`）、`trim_if_needed`（`chat.py:539`）、`_snapshot_for_compaction`（`:1572`）、`_apply_compaction`（`:1712`）；system prompt 经 `_apply_instructions` 注入（`language_model.py:347-408`），序列化在 `chat.py:1352` `to_transformers_chat` 与 `:1260` `_to_responses_api_chat_locked`。
- 已有“回滚/投机”语义（**文本层，非 KV**）：`Chat.rollback_provisional_generation`（`chat.py:1071-1099`）、`SpeculativeTurnTracker`（`pipeline/speculative_turns.py:65`，`_commit_locked` `:435`）、`ResponsePrefetchTransaction.claim/discard`（`pipeline/messages.py:348,372`）、`CancelScope` 代际（`pipeline/cancel_scope.py:1-64`）、barge-in `unit.cancel_scope.cancel()`（`websocket_router.py:1810`）。
- LLM 代理入口：`api/openai_realtime/llm_proxy.py:30-32`（`/v1/chat/completions`、`/v1/responses`）、`:140` `mount_llm_proxy`、`:334` `passthrough_endpoint`；由 `s2s_pipeline.py:145` `build_llm_proxy_config` 与 `websocket_router.py:723` 挂载。
- VAD：`VAD/vad_handler.py:60,69,790`；生产 `min_silence_ms=450`（`config/split-2b/prod.yaml:29`）；Smart Turn ONNX 门控（`VAD/smart_turn.py:34`）。本仓**无 backchannel 实现**。帧长由输入决定：Silero 在 16kHz 常用 512 样本≈32ms（`VAD/vad_iterator.py:142`），音频 client `chunk_size=1024`（`api/openai_realtime/audio_client.py:75`）——不能照抄“80ms VAD 帧”表述。
- 部署：`num_pipelines` 生产为 1（`config/split-2b/prod.yaml:123`），池满拒绝（`websocket_router.py:769-778`）；GPU 绑定 `device_ids: ['0']`（`docker-compose.split.yml:75`）；pipeline 与 LLM 分离部署（`docs/model-combination-matrix-CN.md:46`）。

### 3.2 适配性矩阵（修订 `artect.md:228-240`）

| DuplexKit 能力 | 可复用程度 | 判定理由（修订说明） |
|---|---|---|
| `duplex_kv_*` native shim | **需新建适配层后实现** | 原生 shim 绑定 Windows/ROCm `llama.dll`+`mtmd.dll` ABI，不能原位复用；但 s2s 可新增 `llm.duplex-kv` 后端 + shim 跨平台构建层来承接。Linux/CUDA 需重编译 shim（Route A 前提，见 3.4/4.7） |
| 流式 Audio Encoder（mtmd） | **需新增 Gemma4 mmproj handler 后实现** | Gemma4 mmproj 与 s2s 现有 Qwen3-ASR / VoxCPM encoder 不兼容，且现有 LLM handler 走文本历史；但可新增 `gemma4-mmproj` 原生多模态后端（音频直喂 KV）对齐 DuplexKit `AUDIO_STREAM`（见 3.4/4.8） |
| LCP 文本差分 | **需实现 token 级 LCP + 尾部增量链路** | 在 s2s 内实现可移植的 LCP 差分层：ASR partial hypothesis / Chat 历史序列化后计算 token 级最长公共前缀，保留命中段、仅发送或 decode 尾部；`seq_rm` 可用时做物理回滚，不可用时退化为版本化前缀键代理（见 3.4.3/4.9） |
| 双序列 overlap | 概念可复用 | vLLM 可用多 request/slot 近似，但无 `seq_rm` 级精细控制；需自行维护 seq/session 归属表 |
| logit probe + 回滚 | 概念可移植 | 前提是有可探作的对话模板与 KV 控制接口；外部 API 无法读原始 logits 分布，只能降级为 provider 暴露的 logprobs 或候选文本 |
| 80ms 节拍 | 节奏概念可复用，参数需重算 | s2s VAD 帧长由输入决定（常见 32ms），无 80ms 硬编码；应按 chunk_frames 聚合而非照搬 |
| Speculative Turn / Prefetch | 直接映射 | `SpeculativeTurnTracker` revision 与 `ResponsePrefetchTransaction.claim/discard` 天然对应“投机前缀 + 代际作废” |
| HOLD/STEER/YIELD 声带 | 可增强 TTS 层 | s2s 当前只有整段 `CancelScope.cancel()`；可升级为分句级控制，但需处理音频拼接 |
| Smart Turn 门控 | 旁路共存 | probe 初期仅候选，Smart Turn 保留为最终门控；成熟后再切换优先级 |

### 3.3 核心差距与优化潜力

`artect.md:225,243` 记载 s2s TTFA ~2.01s、LLM 首 token ~1.24s（**文档宣称，待复测**），根因是 LLM 请求在 VAD finalize 后才发起且整包重发 chat history。优化潜力集中在三点：

1. **发起时机前置**：用户开口即开始增量喂 KV/probe，而非等静音结束。
2. **请求粒度精细化**：整包 history → 稳定前缀键 + LCP 增量尾部。
3. **打断成本降低**：代际取消 + 前缀保留，避免每次 barge-in 都全量 TTFT 重算。

### 3.4 三项新增实现需求的架构定位

用户明确要求把适配性矩阵中前三项从“不可用/概念级”升级为“在 s2s 中实际实现”。这改变了 Route A 的定位：它不再只是机制验证 PoC，而是 s2s 内需要真正落地的**原生后端能力**；LCP 文本差分也需要作为独立可测试层实现，而不是停留在概念比喻。本节给出架构定位（具体实施见 4.7/4.8/4.9）。

#### 3.4.1 s2s 绑定 `duplex_kv_*` native shim（Windows/ROCm + Linux/CUDA）

- **能力目标**：s2s 增加一个绑定 `duplex.cpp` 暴露的 `duplex_kv_*` C ABI 的 LLM 后端，使 `seq_rm`、`text_sync`、`audio_push_and_sync`、logit probe 等显式 KV 操作在 s2s 侧可调用；不再仅依赖 OpenAI 兼容端点的黑盒 prefix cache。
- **平台矩阵**：
  - Windows + ROCm：复用 DuplexKit 现有 `duplex.dll`/`llama.dll`/`mtmd.dll`，作为首个可用目标（与 DuplexKit Route-B 同环境）。
  - Linux + CUDA：需要重编译 `libduplex.so` 及对应 llama.cpp/mtmd 库；这是 Route A 的硬前提（对应 `artect.md:307` P0-1）。
  - 其他平台（macOS/MLX、ZeroGPU 等）：不纳入本能力范围，继续走 Route B。
- **s2s 侧落地边界**：

| 层 | 需要新增/扩展 | 现有锚点 |
|---|---|---|
| 后端注册 | 新增 `LLM_BACKENDS["duplex-kv"]`（`supports_llm_proxy=True` 可选、`supports_audio_input=True`） | `src/speech_to_speech/backend_registry.py:644-682` |
| 参数类 | 新增 `duplex_kv_arguments.py`：model/mmproj 路径、shim 路径、n_ctx/n_seq_max、step_ms、profile、锁与序列组 | `arguments_classes/chat_completions_language_model_arguments.py` 同模式 |
| Handler | 新增 `DuplexKVLanguageModelHandler`，封装 `StreamingKVBrain` 的 in-process client | `LLM/` 目录现有 handler 模式；`s2s_pipeline.py:433` `_build_handlers` |
| Shim 绑定 | Python 侧复用或直接移植 `BaseKVDriver` / `CShimKVDriver` | DuplexKit `kv_driver.py:69,275,482` |
| 生命周期 | 与 `Chat.rollback_provisional_generation`、`SpeculativeTurnTracker`、barge-in 对齐 | `chat.py:1071`、`speculative_turns.py:65`、`websocket_router.py:1810` |

- **并发模型**：每 `PipelineUnit` 一会话（`pipeline_unit.py:116-127`），按 `(session_id → seq_main/seq_ovl)` 映射共享同一 driver；锁沿用 DuplexKit 的 `threading.RLock`（`streaming_kv_server.py:393`）或 Python `Lock`（`native_audio_duplex.py:1081`），禁止跨会话共用 seq。

#### 3.4.2 s2s 实现 Gemma4 mmproj 的 handler/后端（音频直喂 KV）

- **能力目标**：新增 `gemma4-mmproj` 后端/handler，把 Gemma 4 E4B + mmproj 的音频编码路径接入 s2s；用户音频不再必须经 STT 文本化后才进 LLM，而是走 DuplexKit `AUDIO_STREAM` 路径（对应 `kv_driver.py:33,1186-1195`）。
- **与现有 STT 路径的关系**：

| 模式 | 输入到 LLM | STT 角色 | 适用 |
|---|---|---|---|
| 现有 `chat-completions`（默认） | 文本历史 | 主输入源 | qwen3-32b 等通用文本 LLM |
| 新增 `gemma4-mmproj` AUDIO_STREAM | 音频 embedding 直写 KV | 可关闭（`--stt none`）或保留做字幕/转写旁路 | Gemma 4 E4B + mmproj（Windows/ROCm 或 Linux/CUDA） |
| 新增 `gemma4-mmproj` TEXT_ONLY 兼容 | 文本 KV | 主输入源 | 同一 handler 在缺少 mmproj 时退化为 LCP 文本模式（复用 `gemma4` profile） |

- **s2s 侧落地边界**：

| 层 | 需要新增/扩展 | 现有锚点 |
|---|---|---|
| 后端注册 | 新增 `LLM_BACKENDS["gemma4-mmproj"]`（`supports_audio_input=True`、`supports_llm_proxy=False`） | `backend_registry.py:644-682` |
| 参数类 | 新增 `gemma4_mmproj_arguments.py`：GGUF/mmproj 路径、音频采样率、encoder step、tag template、STT 关闭开关 | `arguments_classes/` 目录 |
| Handler | 新增 `Gemma4MmprojLanguageModelHandler`：音频帧 → `audio_push_and_sync` → probe → `turn_speak_stream` | `LLM/`；`s2s_pipeline.py:433` |
| 音频接口 | VAD progressive 帧（float32 PCM）旁路喂入，保持主链路文本/字幕可用 | `VAD/vad_handler.py:790`、`api/openai_realtime/audio_client.py:75` |
| 输出 | TTS 消费流式 token；`LMOutputProcessor` 分句逻辑保留 | `LLM/lm_output_processor.py:46`、`s2s_pipeline.py:595` |
| 配置示例 | 新增 `config/gemma4-mmproj/` 示例（不修改现有 prod.yaml） | `config/split-2b/prod.yaml` 作为结构参考 |

- **约束**：该后端只适用于模型格式/chat template 匹配的 Gemma4 系模型；profile 自动识别沿用 `kv_profiles.py:348-385`；其他模型不能通过简单配置冒充 Gemma4，应继续走 Route B 或 `TEXT_ONLY`。

#### 3.4.3 s2s 实现 token 级 LCP 文本差分（两条执行路径）

- **能力目标**：在 s2s 内落地一套可独立测试的 LCP 差分层，把“整包 chat history 重发”改为“稳定前缀命中 + 仅尾部增量”。对齐 DuplexKit `kv_driver.py:177-210` 的 LCP 循环、`keep_end_pos` 回滚与新尾段 decode 语义。
- **两条执行路径**：

| 路径 | 后端条件 | 前缀命中表达 | 尾部更新方式 | 失效方式 |
|---|---|---|---|---|
| 原生 KV | `duplex-kv` / `gemma4-mmproj`（可 `seq_rm`） | 位置指针 `pos0` + `keep_end_pos`，`n_reused/n_decoded` 可观测 | `seq_rm(seq, keep_end_pos, -1)` + `decode_tokens(tail)` | 物理回滚，前缀保留 |
| 代理层 | OpenAI 兼容/vLLM（无 `seq_rm`） | `prefix_id` 稳定前缀键 + 序列化 token 序列 LCP | 请求体只携带新增 suffix；或依赖 provider prefix-cache 自动命中 | `version++` 使旧 segment 不可见，不复用陈旧前缀 |

- **输入源**：ASR partial hypothesis（STT handler 输出）与 `Chat` 历史序列化结果（`chat.py:1352` `to_transformers_chat`、`:1260` `_to_responses_api_chat_locked`）都要经过差分层；前者高频（每 240ms 量级），后者在每轮 response create / commit 时计算。
- **关键约束**：
  1. LCP 只在 token 序列上计算，不能直接用字符串前缀近似（中文/多字节分词边界会误命中）。tokenize 必须与目标模型一致；原生路径复用 driver.tokenize，代理路径由后端提供 tokenizer 或 logprobs 前缀校验。
  2. 历史中段改写（`Chat._apply_compaction`、`compact_audio_history`、tool 输出重排）不能做部分 LCP 保留，必须整体 version++ 并重建稳定前缀（对应 DuplexKit compaction 的“全清 + 文本重 prefill”）。
  3. 代理路径的“只发 suffix”必须与 OpenAI 兼容协议兼容：不能改变已有消息的语义；若 provider 不支持增量消息体，则退化为“完整消息 + 稳定前缀键”，收益来自 provider cache 命中而非请求体缩短。

---

## 第四部分 speech-to-speech 场景优化技术方案

### 4.1 目标、原则与总体架构

**目标**（目标值为估算，需实测基线确认后冻结）：TTFA 从 ~2.01s 降至 sub-second（Phase 1 目标 <800ms）、LLM TTFT <200ms；误打断率不高于现有 Smart Turn 基线；多会话无串话；长会话 VRAM 稳定。

**原则**：
1. 主流水线不中断：probe 旁路只产出候选，最终决策仍由 Smart Turn + 现有 LLM Handler 负责。
2. 可回滚：每个 Phase 有明确开关与回滚点，默认关闭，via 配置灰度。
3. 语义复用优先：先移植 LCP/epoch/版本键等与引擎无关的机制，再考虑 native ABI。

```mermaid
flowchart LR
    subgraph MainPipeline["主流水线 - 保持现状"]
        WS["WebSocket 或 WebRTC<br/>websocket_router.py:760"] --> VAD["VAD Handler<br/>vad_handler.py:60"]
        VAD --> STT["STT Handler<br/>qwen3-asr / sense-voice"]
        STT --> LM["LLM Handler<br/>chat-completions"]
        LM --> TTS["TTS Handler<br/>voxcpm / qwen3-tts"]
        TTS --> Play["流式播放 + CancelScope"]
    end

    subgraph ProbeSide["StreamingKVProbeManager - 新增旁路"]
        Tap["VAD progressive 帧 / ASR partial"] --> Key["稳定前缀键计算<br/>system+tools+persona hash"]
        Key --> Seg["会话 KV Segment<br/>seq0 主 / seq1 overlap"]
        Seg --> Inc["LCP 增量 + 尾部 append"]
        Inc --> Probe["probe 候选<br/>W/B/S/I 或 C/H/Y/T"]
        Probe --> Roll["回滚或版本递增<br/>seq_rm 或 version++"]
        Roll --> Out["candidate_decision<br/>prefetch_clause"]
    end

    VAD -. "旁路 tap，不影响主链" .-> Tap
    STT -. "partial hypothesis" .-> Inc
    Out -. "Phase 1: 候选提示" .-> LM
    Out -. "Phase 2: 门控优先级可切换" .-> Play
    ChatState["Chat + SpeculativeTurnTracker<br/>版本/代际锚点"] -. "commit/discard/compaction 事件" .-> Seg
```

### 4.2 双路线决策

| 路线 | 适用部署 | 做法 | 优点 | 风险 |
|---|---|---|---|---|
| **Route A（需实现的原生后端）** | 本地 GPU、可控 llama.cpp 模型（Windows/ROCm 优先，Linux/CUDA 需重编译 shim） | 在 s2s 新增 `duplex-kv` 后端（4.7）+ `gemma4-mmproj` handler（4.8），复用 `seq_rm`/`text_sync`/`audio_push_and_sync`/logit probe；LCP 走原生物理回滚（4.9） | 机制最完整；音频直喂 KV，增益上界最高 | ABI/平台绑定重；模型需支持 tag 模板；Linux 构建链需维护 |
| **Route B（生产默认）** | 现有 OpenAI 兼容端点（GPUStack/vLLM/llama-server） | 在 LLM 代理层实现 token 级 LCP 差分层（4.9）+ 稳定前缀键 + 会话版本；无 `seq_rm` 时用 `version++` 失效 | 不改主流水线，按配置灰度，跨后端 | 无法读原始 logits 时 probe 降级为候选文本/logprobs；provider 缓存不可显式删除 |

**决策建议**：三项能力（4.7/4.8/4.9）均为用户明确要求的实现目标，不因 Route B 更务实而取消；Route B 仍作为生产默认用于黑盒端点。Phase 0 同时对两条路线做窄 PoC，用同一基准对比；生产可按配置路由到任一后端。

### 4.3 前缀键与生命周期映射设计（纯设计）

- **稳定前缀**：`hash(system_prompt + tools_schema + persona + model_id)` → `prefix_id`。对应 DuplexKit 的 `pos0_sys`（`streaming_kv_server.py:610-622`）。
- **会话段**：`(session_id, prefix_id, turn_revision)` → KV segment / provider cache key；每会话独立 seq 或 request 槽，避免串话。
- **增量写入**：ASR partial → tokenize → LCP 保留 `keep_end_pos` → 尾部 append；对应 `kv_driver.py:194-208`。
- **候选 probe**：在 segment 尾部临时追加 probe suffix，读取候选（logits 或受控候选文本），随后 `seq_rm` 回滚或 `version++` 使候选段不可见。
- **失效事件映射**：
  - `ResponsePrefetchTransaction.discard()`（`pipeline/messages.py:372`）→ 丢弃候选 segment / `version++`。
  - `Chat.rollback_provisional_generation`（`chat.py:1071`）→ 回滚到上一已提交 revision。
  - barge-in `unit.cancel_scope.cancel()`（`websocket_router.py:1810`）→ 主 segment 标记 stale，保留稳定前缀。
  - `Chat._apply_compaction`（`chat.py:1712`）/ `compact_audio_history`（`:1101`）→ 前缀中段改写，必须整体失效并按新文本重建稳定前缀（对应 DuplexKit compaction 的“全清 + 文本重 prefill”）。
  - `session.unregister()`（`service.py:559-578`）→ 释放该会话所有 segment，对应 `reset_session`/`close`。
- **并发**：每 unit 一会话（`pipeline_unit.py:116-127`），`num_pipelines>1` 时 segment 必须按 session_id 隔离；共享 driver 场景沿用 DuplexKit 的单一锁 + seq 组模式。

### 4.4 分阶段实施计划

> 时间为 `artect.md:299-379` 的估算；实际排期以 Phase 0 基线实测后重估。每阶段结束必须做 go/no-go 评审。

#### Phase 0：基础设施与基线（估算 2–3 周）

| 任务 | 产出 | 对应锚点/验证 |
|---|---|---|
| P0-1 建立统一延迟基线事件 | probe/prefetch/TTFT/TTFA 事件接入 `docs/response-latency.md` 体系；≥50 cold + 50 warm 样本 | `docs/response-latency.md:8,23` |
| P0-2 Route A shim 可构建性 | Windows/ROCm 下 `duplex_kv_*` 可从 s2s 侧加载；Linux/CUDA 下 `libduplex.so` 编译链验证；`test_kv_adapter.py` 5 项通过 | `scripts/test_kv_adapter.py:146,167,194,239,261` |
| P0-3 Route B 代理 PoC | `llm_proxy` 内按 `prefix_id` 命中/失效的代理层原型，不改主 handler | `llm_proxy.py:140,334` |
| P0-4 配置开关 | `--enable_streaming_kv_probe`（默认 false）、`--llm_backend duplex-kv|gemma4-mmproj|chat-completions` 路线选择、阈值参数 | `s2s_pipeline.py:145`、`websocket_router.py:723` |
| P0-5 测试护栏 | 现有 speculative/cancel/realtime 测试全绿作为回归基线 | `tests/openai_realtime/test_speculative_turn_protocol.py` 等 |

**Go/No-Go**：基线可复现；至少一条路线能稳定命中前缀且无串话；Route A 的 Windows/ROCm ABI 可在 s2s 进程中成功加载（Linux/CUDA 失败可延后但不取消 4.7/4.8 的实现目标）。

#### Phase 1：核心通路（估算 4–6 周）

| 任务 | 对应 DuplexKit 能力 | s2s 集成点 |
|---|---|---|
| P1-1 稳定前缀 + token 级 LCP 差分层 | `pos0_sys` + `text_sync` 语义 | 实现 4.9 差分层；`Chat.to_transformers_chat`（`chat.py:1352`）与 `_to_responses_api_chat_locked`（`:1260`）产出 token 序列前缀差分 |
| P1-2 probe 旁路候选 | `turn_push_probe` W/B/S/I | VAD progressive 帧 tap（`vad_handler.py:790`）→ probe manager；Smart Turn 仍最终决策 |
| P1-3 首分句 prefetch | `turn_prefetch_first_clause` | 复用 `ResponsePrefetchTransaction`（`pipeline/messages.py:283`） |
| P1-4 取消/回滚映射 | `turn_cancel` + epoch | `chat.py:1071`、`messages.py:372`、`websocket_router.py:1810` |
| P1-5 压缩失效 | `_compact_seq0_history` 语义 | `chat.py:1712` `_apply_compaction` 后整体失效并重建前缀 |
| P1-6 `duplex-kv` 后端实现（Route A，4.7） | `seq_rm`/位置记账/共享 driver | `backend_registry.py:644-682` 注册、`arguments_classes/`、新 handler、`s2s_pipeline.py:433` 装配 |
| P1-7 `gemma4-mmproj` handler 实现（Route A，4.8） | `AUDIO_STREAM` `audio_push_and_sync` | VAD 音频帧旁路（`vad_handler.py:790`）→ mmproj handler → TTS；`--stt none` 或字幕旁路 |

**验收门槛**：TTFA <800ms、LLM TTFT <200ms（相对 P0 基线）；误打断率不高于 Smart Turn 基线；`duplex-kv` 与 `gemma4-mmproj` 至少一个后端完成音频/KV 全链路；回归测试全绿；灰度关闭后可完全恢复旧行为。

#### Phase 2：Overlap 与 STEER（估算 3–4 周）

| 任务 | 对应 DuplexKit 能力 | s2s 集成点 |
|---|---|---|
| P2-1 seq1 overlap probe | `overlap_begin/push_probe/end` | AI 发声中用户语音检测（barge-in 分支 `websocket_router.py:1795-1810`） |
| P2-2 HOLD/STEER/YIELD 分句级控制 | `StreamingVocalCordBuffer`（文档） | 升级 `CancelScope` 整段 cancel 为分句级；需音频淡出/边界对齐 |
| P2-3 STEER 重写同步 | `turn_sync_interrupt` | 已说文本写回 `Chat` 历史 + 新轨文本生成 |
| P2-4 自声防误触 | `is_speaking_turn` 概念 | TTS 播放状态与 VAD 输入门控联动 |

**验收门槛**：打断后新轨首块 gap <200ms（待基线确认）；无残余尾音；STEER 切换无爆音。

#### Phase 3：稳定化与多并发（估算 2–3 周）

| 任务 | 对应 DuplexKit 能力 | s2s 集成点 |
|---|---|---|
| P3-1 会话级压缩/回收 | `_ensure_kv_headroom` | 按 `chat_size`/`compact_history` 事件触发 segment 释放，替代纯文本重发 |
| P3-2 revision → epoch 全链路 | `_TurnStateGuard.turn_check_epoch` | `SpeculativeTurnTracker`（`speculative_turns.py:65`）+ `CancelScope` 代际 |
| P3-3 多会话扩展 | `n_seq_max` 泛化 | `num_pipelines>1` 时 segment 按 session_id 隔离；压缩按 seq 独立化 |
| P3-4 可观测性 | probe 指标族 | 接入 `pipeline/events.py`，形成 probe_started/hit/discard/overlap_decision/steer_completed 事件 |

**验收门槛**：多会话压测无串话；长会话（≥30 轮）VRAM 稳定；指标可在现有事件系统查询。

### 4.5 风险与缓解

| 风险 | 影响 | 缓解 |
|---|---|---|
| 引擎不暴露 `seq_rm`/原始 logits | 机制前提缺失 | Route B 降级为前缀键 + provider cache；probe 用受控候选文本/logprobs；明确记录降级后的收益上限 |
| shim 跨平台 ABI | Route A 阻塞 | Windows/ROCm 先落地（4.7），Linux/CUDA 重编译作为独立里程碑；失败不取消 Route A 实现目标，由 Route B 承接生产流量 |
| LCP tokenize 与模型不一致 | 前缀误命中，生成错误上下文 | 差分层绑定模型 tokenizer；代理路径用 logprobs 或前缀校验；不匹配时禁用 LCP，退化为完整请求 |
| 只发 suffix 与 OpenAI 协议不兼容 | 请求被拒或语义错误 | 代理路径默认“完整消息 + 稳定前缀键”，仅在自建端点开启增量 suffix 模式；见 4.9 |
| probe 与 Smart Turn 双门控冲突 | 行为不确定 | Phase 1 probe 只出候选；Phase 2 经 A/B 评估后再切优先级 |
| compaction 改写历史中段 | 前缀缓存全失效 | 按 `Chat._apply_compaction` 事件整体 version++ 并重建稳定前缀，不做部分保留 |
| STEER 音频拼接爆音 | 用户体验下降 | 分句边界对齐 + 短淡出；先在 TTS 层单测验证再灰度 |
| 指标基线不稳定 | 验收无法对齐 | Phase 0 先冻结事件定义与采样方法，≥50 cold/warm；所有目标值标注“待实测确认” |
| 多会话串话 | 严重正确性问题 | segment 键强制含 session_id；共享 driver 沿用单锁 + seq 组；压测作为 P3 门槛 |

### 4.6 交付与审核清单

- 本文档是**唯一交付物**；不修改 `artect.md`、不修改任何源码、配置或测试。
- 后续若进入实施阶段，需按仓库规范对“历史/提示/工具/LLM backend”变更运行 tool-use conversation eval（`AGENTS.md` Evals 段）并与 main 对比。
- 所有性能目标在 Phase 0 基线完成后重新冻结；本文中的数值均为引用文档的估算值。

### 4.7 实现规格 A：`duplex-kv` 后端（shim 绑定）

> 本节的“新增/修改”指后续实施阶段要落地的变更，纯方案设计；**当前不修改任何现有代码**。

**目标**：使 s2s 能把 LLM 后端切换为 `--llm_backend duplex-kv`，在进程内绑定 `duplex.cpp` 的 `duplex_kv_*` C ABI，暴露 `seq_rm`/`text_sync`/`audio_push_and_sync`/logit probe 给 handler 链。

| 步骤 | 新增/修改对象 | 设计要点 | 验证 |
|---|---|---|---|
| A1 后端注册 | `src/speech_to_speech/backend_registry.py` 增加 `LLM_BACKENDS["duplex-kv"]` | 能力位：`supports_audio_input=True`；`supports_llm_proxy=False`（首期，避免代理路径重复）；沿用 `BackendCapabilities` 结构（`:146` 附近） | 配置加载后 `llm_backend=duplex-kv` 被识别 |
| A2 参数类 | `src/speech_to_speech/arguments_classes/duplex_kv_arguments.py` | `model_path`、`mmproj_path`（可选）、`shim_path`、`llama_dir`、`n_ctx=6144`、`n_seq_max=2`、`step_ms=240`、`profile_name=auto`、`session_seq_map` 上限 | 参数序列化/UI 元数据可读取 |
| A3 Shim 绑定层 | `src/speech_to_speech/LLM/duplex_kv_driver.py`（移植/复用 DuplexKit `kv_driver.py`） | `find_c_shim_library`（DuplexKit `kv_driver.py:250-270`）、`CShimKVDriver`（`:275`）、ctypes 签名（`:390-393`）；Windows 加载 `duplex.dll`，Linux 加载 `libduplex.so` | `ctypes.CDLL` 成功；`capabilities()` 返回 `supports_partial_rollback=True` |
| A4 Handler | `src/speech_to_speech/LLM/duplex_kv_language_model_handler.py` | 实现现有 `BaseLanguageModelHandler` 接口；内部持有 `StreamingKVBrain` 或 in-process client；`generate()` 走 `turn_speak_stream`，`cancel()` 走 `turn_cancel`；支持 `probe()` 旁路方法 | 单轮对话与 cancel 可用 |
| A5 装配 | `src/speech_to_speech/s2s_pipeline.py:433` `_build_handlers()` | 按 backend 分派到新 handler；VAD/STT/TTS 链保持不变 | `python -m speech_to_speech.cli --llm_backend duplex-kv` 启动 |
| A6 序列映射 | handler 内部 `(session_id → seq_main/seq_ovl)` 表 | 共享 driver + 单一锁（`streaming_kv_server.py:393`）；池容量与 `n_seq_max` 匹配；池满拒绝沿用 `websocket_router.py:769-778` | 双并发会话无串话 |
| A7 生命周期 | `chat.py:1071`、`messages.py:372`、`websocket_router.py:1810` 事件订阅 | cancel/discard/barge-in → `turn_cancel` / epoch++；session 销毁 → `reset_session`/`driver.close` | 取消后 `pos0` 回到 `pos0_turn_start` |
| A8 平台构建 | 新增 `scripts/build_duplex_shim.py`（文档级规划） | Windows：定位 `../duplex.cpp/build/duplex.dll` 或 `DUPLEX_KV_SHIM_PATH`；Linux/CUDA：cmake 构建 `libduplex.so` 及依赖 llama/mtmd；输出 ABI 自检 | Windows/ROCm 首期通过；Linux/CUDA 独立里程碑 |

**能力边界**：首期只支持带 tag template 的模型（profile 由 `kv_profiles.py:348-385` 识别）；不支持原始 SSM（fail-fast 与 DuplexKit 一致，`:415-420`）；mmproj 缺失时自动降级为 TEXT_ONLY + LCP（走 4.9 原生路径）。

### 4.8 实现规格 B：`gemma4-mmproj` 后端/handler（音频直喂 KV）

**目标**：使 s2s 能把 LLM 后端切换为 `--llm_backend gemma4-mmproj`，把 Gemma 4 E4B + mmproj 的音频编码器作为 LLM 输入，走 DuplexKit `AUDIO_STREAM` 路径（`kv_driver.py:33,1186-1195`），不经 STT 文本化即可 probe/生成。

| 步骤 | 新增/修改对象 | 设计要点 | 验证 |
|---|---|---|---|
| B1 后端注册 | `backend_registry.py` 增 `LLM_BACKENDS["gemma4-mmproj"]` | `supports_audio_input=True`、`supports_llm_proxy=False`；与 `duplex-kv` 可共享 driver 实现但 backend 语义独立 | 配置识别 |
| B2 参数类 | `arguments_classes/gemma4_mmproj_arguments.py` | GGUF 路径、mmproj 路径、采样率（默认 24kHz，`caps.sample_rate`）、`step_ms`、tag profile、`stt_enabled`（默认 False）、`audio_open_prefix` | 参数加载 |
| B3 Handler | `LLM/gemma4_mmproj_language_model_handler.py` | 接收 VAD progressive 帧 → `driver.audio_push_and_sync` → `turn_push_probe`（W/B/S/I）→ `turn_speak_stream`；`turn_cancel`/`turn_sync_interrupt` 对齐 barge-in | 音频输入后 TTFT 可观测 |
| B4 音频桥接 | `src/speech_to_speech/VAD/vad_handler.py:790` 旁路 tap；`api/openai_realtime/audio_client.py:75` PCM 帧 | VAD 帧按 80ms 聚合（`chunk_frames` 对齐 DuplexKit `streaming_kv_duplex.py:457`）后喂入；保留主链 STT 供字幕/历史（可 `--stt none` 关闭） | 帧率/采样率匹配；无重复喂入 |
| B5 输出链复用 | `LLM/lm_output_processor.py:46`、`s2s_pipeline.py:595` | 新 handler 产出流式 token → 现有分句/TTS 逻辑不变 | 首分句即到 TTS |
| B6 Profile | 复用/移植 `kv_profiles.py:208` `gemma4`、`detect_profile_name`（`:348-385`） | 自动判定 Gemma4 帧格式/tag token；不匹配时 fail-fast 提示 | profile 日志输出 `gemma4` |
| B7 配置样例 | `config/gemma4-mmproj/prod.yaml`（新增，不改现有 yaml） | VAD → STT(可选) → LLM(gemma4-mmproj) → TTS；`min_silence_ms` 参考 `split-2b/prod.yaml:29` | 样例可启动 |
| B8 降级路径 | handler 内 `input_mode` 判定 | `AUDIO_STREAM` 不可用但 mmproj 缺失 → `TEXT_ONLY`（ASR + 4.9 LCP）；`AUDIO_BATCH` 用于非因果 encoder | 三模式自动切换日志 |

**能力边界**：仅 Gemma4 系（或 tag template 兼容）模型；Windows/ROCm 或 Linux/CUDA；与 Qwen3-ASR/VoxCPM encoder 不互换；B8 降级收益低于原生音频路径但仍优于整包重发。

### 4.9 实现规格 C：token 级 LCP 文本差分层（两条路径共用）

**目标**：在 s2s 内实现与 DuplexKit `kv_driver.py:177-210` 等价的 LCP 差分逻辑，作为独立可测试模块，供 Route A（物理回滚）与 Route B（前缀键代理）共用。

```mermaid
flowchart TD
    Input["ASR partial 或 Chat 序列化文本"] --> Tok["tokenize（绑定模型 tokenizer）"]
    Prev["上次 token 序列 prev_tokens"] --> LCP["逐 token 比较<br/>计算最长公共前缀长度 lcp"]
    Tok --> LCP
    LCP --> Hit{"lcp == len(prev) == len(new)<br/>且位置未变?"}
    Hit -- "是" --> Zero["零增量<br/>n_reused=len, n_decoded=0"]
    Hit -- "否" --> Keep["keep_end_pos = body_start + lcp"]
    Keep --> Route{"后端类型"}
    Route -- "Route A: seq_rm 可用" --> PhysRm["seq_rm(seq, keep_end_pos, -1)"]
    PhysRm --> Decode["decode_tokens(new_tokens[lcp:])"]
    Decode --> StatA["更新 pos0 / n_reused / n_decoded"]
    Route -- "Route B: 无 seq_rm" --> Ver["version++ 标记旧 segment stale<br/>请求仅携带 suffix 或完整消息+prefix_id"]
    Ver --> StatB["记录 lcp / suffix_len / cache_key"]
    Zero --> Emit["发出 probe 或生成请求"]
    StatA --> Emit
    StatB --> Emit
    Rewrite["历史中段改写事件<br/>compaction / tool 重排"] --> Invalidate["整体 version++<br/>重建 stable prefix<br/>禁止部分 LCP"]
    Invalidate --> Tok
```

| 步骤 | 新增/修改对象 | 设计要点 | 验证 |
|---|---|---|---|
| C1 核心模块 | `src/speech_to_speech/LLM/lcp_diff.py` | `compute_lcp(prev_tokens, new_tokens) -> int`；逐 token 比较（对齐 `kv_driver.py:194`）；tokenize 由调用方注入，模块本身不绑定 tokenizer | 单测：完全命中/尾部新增/中途改写/空串 |
| C2 差分状态 | `src/speech_to_speech/LLM/lcp_session_state.py` | 每会话保存 `prev_tokens`、`body_start_pos`、`pos0`、`n_reused/n_decoded`（对齐 `streaming_kv_server.py:337-349`） | 连续 partial 序列下 LCP 单调不回退 |
| C3 Route A 适配 | `duplex_kv_driver.text_sync` 复用（新 handler 调用） | `seq_rm(keep_end_pos,-1)` + `decode_tokens(tail)`；完全命中直接返回零增量 | 与 DuplexKit `test_kv_adapter.py:261` 同语义 |
| C4 Route B 适配 | `api/openai_realtime/llm_proxy.py:334` 代理层 | `prefix_id` 稳定前缀键；`lcp_diff` 输出 suffix；默认完整消息 + 稳定前缀键，自建端点可开启“只发 suffix” | 同会话第二轮缓存命中；compaction 后不命中旧前缀 |
| C5 失效订阅 | `Chat._apply_compaction`（`chat.py:1712`）、`compact_audio_history`（`:1101`）、`rollback_provisional_generation`（`:1071`） | 事件触发 `version++` 并清空 `prev_tokens`；与 4.3 生命周期映射一致 | 历史改写后回答不引用旧上下文 |
| C6 指标 | `pipeline/events.py` | `lcp_hit_tokens`、`lcp_decoded_tokens`、`lcp_hit_rate`、`prefix_version` 事件；接入 `docs/response-latency.md` 体系 | 命中率可在现有事件系统查询 |

**正确性约束**：LCP 只能用于前缀；任何历史中段改写必须整体失效（C5）。代理路径的“只发 suffix”不能改变已有消息语义，默认关闭，仅在可控端点启用。tokenize 与模型不一致时禁用 C3/C4，避免误命中导致上下文污染。

---

## 第五部分：优化效果量化预期

> 基线数据来自 speech-to-speech [response-latency.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/response-latency.md)；DuplexKit 实测数据来自 Route-B 评估（AMD RX 9060 XT）。所有 Phase 目标均为**验收硬指标**，非乐观估计。

### 5.1 核心延迟指标跨阶段对比

| 指标 | 当前 speech-to-speech baseline | Phase 1 验收目标 | Phase 2 完成后目标 | DuplexKit Route-B 实测参考 | Phase 2 vs baseline 提升倍数 |
|---|---|---|---|---|---|
| **TTFA（用户说完 → AI 首次发声）** | ~2010ms | **< 800ms** | **< 500ms** | 282–485ms | **4–7× 加速** |
| **LLM TTFT（请求发出 → 首 token）** | ~1240ms | **< 200ms** | **< 150ms** | 54–67ms | **8–23× 加速** |
| **发声中打断 → 新轨首 audio 块 gap** | 整段 cancel 后 LLM 重发（~1.5–2.0s）| — | **< 200ms** | ~80ms（STEER）| **>7× 加速** |
| **附和（Backchannel）生成总时长** | 无内置附和 | — | **< 1s**（与发言"间隙"同步）| 74–98ms | **新能力** |
| **OOM 防护触发时延** | chat history 摘要压缩（文本重发 ~5–10s）| — | **~15ms**（KV 直接压缩）| ~15ms | **300–600× 加速** |

### 5.2 各 Phase 完成后的能力增量

#### Phase 1：核心通路落地（TTFA < 800ms）

| 能力 | 当前状态 | Phase 1 后 |
|---|---|---|
| LLM 请求发起时机 | **VAD finalize 后**才整包发 chat history | **用户开口时就开始流式 probe**，VAD finalize 后仅追加差量 |
| STT → LLM 增量注入 | prefetch 仅整段投机，partial 不喂 LLM | LCP 差分让 **SenseVoice partial hypothesis 每 240ms 直接进 LLM KV** |
| KV 显式控制 | **零命中**（依赖 provider 黑盒 prefix cache）| `seq_rm` + 增量 append + probe 全链路可控 |
| Smart Turn 门控 | ONNX 模型 + 700–800ms grace 窗口 | logit probe `P(W/S)` 优先，ONNX 作为兜底 |
| 投机首分句 prefetch | `prefetch_transaction` 仅整段推测 | **KV probe 命中 + 第一分句预生成**，用户继续说话时 epoch 自动作废 |

#### Phase 2：Overlap 与全双工增强（TTFA < 500ms，STEER gap < 200ms）

| 能力 | 当前状态 | Phase 2 后 |
|---|---|---|
| 发声中打断响应 | CancelScope 整段 cancel + LLM 重发（~1.5s）| **4 选 1 决策**：CONTINUE / HOLD / YIELD / STEER，并行 seq_id=1 独立 probe |
| HOLD（暂停后恢复）| 不支持（只能 cancel）| 分句级 HOLD → 640ms 无新声自动恢复 |
| STEER（轨道修正）| 不支持（打断后从头来）| **文节无缝切换**：当前发声文节读完后立刻切到新轨，用户无感 |
| YIELD（让出话轮）| 不支持（整段截断）| **5ms 余弦淡出立即停止**，已朗读部分写入会话历史 |
| 发声中附和同步 | 无 | **80ms 精度 pause_sync**：在发言间隙放出 1 词附和（"嗯""对"），不打断主语义 |

#### Phase 3：长会话稳定化（TTFA 维持 < 500ms）

| 能力 | 当前状态 | Phase 3 后 |
|---|---|---|
| KV 压缩 | `--enable_compaction` chat history 摘要压缩（文本重发 ~5–10s）| **直接 KV 压缩**：`seq_rm` 整体清空 + 文本化历史回填（~15ms）|
| turn revision 映射 | revision 变更时整段重发 | revision → KV epoch 映射，**仅标记 stale 段 + 重新 probe** |
| 多并发会话 | 单会话 / 单引擎 | `n_seq_max = 2 + N` 扩展，多会话共享同一 LLM 引擎 KV |
| 可观测性 | 仅 turn latency 统计 | 全链路事件：probe_started / probe_hit / probe_discard / overlap_decision / steer_completed |

### 5.3 用户可感知的行为变化

| 场景 | 现在 | 优化后 |
|---|---|---|
| 你说"帮我查一下明天的天气…呃…北京" | AI 等你说完 → STT → 整包 LLM → 开始回答（**~2s 后**）| AI 从你开口就听到了，"…呃…"犹豫时会**微微附和"嗯"**，你说完 **~500ms 内**开始回答；且因为流式感知到"北京"在补话，**不会按"帮我查一下明天的天气"泛答** |
| AI 正在说一堆你不想听的话，你说"等等，不是那个意思" | AI 等你说完 → cancel → LLM 重发新请求（**~1.5s 后**重新开始）| AI 说话中**立刻暂停（HOLD）**，确认你在说话后 **~200ms 内无缝切到新轨（STEER）**，刚说到一半的句子**不会突然截断**，而是在当前文节读完后自然切换 |
| 你连续说 20 分钟长对话 | 会越来越慢，甚至触发摘要压缩卡顿 | KV 直接压缩（~15ms），**响应速度全程不衰减** |

### 5.4 效果达成前提与边界

| 前提 | 说明 |
|---|---|
| **Phase 0 必须先解决** duplex.cpp 跨平台适配或 vLLM Prefix Cache patch | 当前 duplex.cpp 是 Windows + ROCm 绑定；speech-to-speech 若部署 NVIDIA GPU，走 **P0-2 vLLM 适配层** 更务实 |
| **不破坏现有流水线**：Phase 0/1 均为可选旁路（`--enable_streaming_kv_probe` flag）| 所有现有后端（OpenAI-API / MLX-LM / DashScope / Transformers）在未启用 flag 时行为不变 |
| **误打断率基线**：Phase 1 验收要求 ≤ Smart Turn ONNX 现有基线 | DuplexKit 实测 HOLD 0.885 → STEER 0.820 的高精度，但需 speech-to-speech 场景重新校准 `KVCalibrationConfig` |
| **Direct AUDIO_STREAM 模式**（直接喂 mtmd encoder）| 已列入实现范围：`gemma4-mmproj` handler/后端（见 4.8）；仅适用于 Gemma 4 / Qwen3-Audio 等原生支持的模型；其他模型走 TEXT_ONLY + LCP 差分通路（见 4.9），效果同样达 ~60–90ms probe，但需流式 ASR 可用性 |

---

---

## 附录 A：证据索引（关键锚点速查）

**DuplexKit**
- `duplex_kit/llm/kv_driver.py:33,50,69,96-102,177-210,275,482,485-496,767,812-814,1040,1043-1056,1285-1293`
- `duplex_kit/llm/streaming_kv_server.py:289-350,363,393,415-420,480-492,532-570,576,600-622,637-730,735-849,860-869,988-993,1098-1151,1173-1330,1347-1348`
- `duplex_kit/runtime/streaming_kv_duplex.py:433,457,497-498,533,553,768-773,793,986,1014,1149`
- `duplex_kit/runtime/native_audio_duplex.py:934,1005,1081`
- `duplex_kit/llm/kv_profiles.py:22,47,208,239,339-358,368-385`
- `scripts/test_kv_adapter.py:146,167,194,239,261`；`scripts/record_ai_to_ai_demo.py:413-431`
- `artect.md:130-135,175,177,189,225,228-240,243,259-295,299-379,404`；`Architecture-CN.md:10,51,147,153,163`；`README-CN.md:9,26`

**speech-to-speech**
- `src/speech_to_speech/api/openai_realtime/websocket_router.py:760,769-778,1795-1810`
- `src/speech_to_speech/api/openai_realtime/llm_proxy.py:30-32,140,334`
- `src/speech_to_speech/api/openai_realtime/audio_client.py:75`
- `src/speech_to_speech/LLM/chat.py:155,539,1071-1099,1101,1152,1260,1352,1572,1712`
- `src/speech_to_speech/LLM/language_model.py:194,347-408,1041-1110`
- `src/speech_to_speech/pipeline/speculative_turns.py:65,435`；`src/speech_to_speech/pipeline/messages.py:283,348,372`；`src/speech_to_speech/pipeline/cancel_scope.py:1-64`
- `src/speech_to_speech/VAD/vad_handler.py:60,69,790`；`src/speech_to_speech/VAD/vad_iterator.py:142`；`src/speech_to_speech/VAD/smart_turn.py:34`
- `src/speech_to_speech/s2s_pipeline.py:145,433,458-460,621,723,878,932`
- `src/speech_to_speech/arguments_classes/language_model_base_arguments.py:52-60,85-89`；`config/split-2b/prod.yaml:29,74-78,123`
- `docs/response-latency.md:8,23,217-218`；`docs/model-combination-matrix-CN.md:46`；`AGENTS.md` Evals 段

---

## 附录 B：speech-to-speech 优化后效果预期

> 整理时间：2026-12-19 21:46（UTC+8）
>
> 性质说明：以下全部是**基于前述方案机制的预期值**，不是实测结果。基准值来自 `artect.md:225,243` 的引用（s2s TTFA ~2.01s、LLM 首 token ~1.24s，**待 Phase 0 复测确认**）；目标值与验收阈值的准确性依赖 Phase 0 基线采样（≥50 cold + 50 warm）。任何数字在基线冻结前均不可作为对外承诺。

### B.1 预期效果总览（按用户可感知维度）

| 维度 | 当前参考值（待复测） | 优化后预期 | 变化幅度 | 起效阶段 | 来源机制 |
|---|---|---|---|---|---|
| 端到端 TTFA（用户说完→AI 首声） | ~2.01s | Phase 1：0.8–1.2s；Phase 2 稳定后：**0.5–0.8s** | 约降 40%–75% | Phase 1–2 | probe 前置 + 首分句 prefetch + 前缀复用 |
| LLM TTFT（请求→首 token） | ~1.24s | 稳定命中时 **<200ms**；冷启动/前缀 miss 时 ~1.24s 不变 | 命中路径降 ~80%+ | Phase 1 | 稳定前缀键 + LCP 增量，避免整段 history 重 prefill |
| 打断→新轨首块音频 gap | 整包重发，接近一次完整 TTFA | Phase 2：**<200ms** | 从秒级降至亚秒级 | Phase 2 | 前缀保留 + `turn_sync_interrupt` 语义 + 分句级 STEER |
| 话轮判定延迟 | 静音定时器 450–500ms + Smart Turn 推理 | 有声 3 帧≈240ms + probe≈58–66ms（**文档宣称**） | 判定窗口缩短，判定点前移 | Phase 1 | logit probe 替代静音计时 |
| 附和（backchannel） | 当前无此能力 | 新增：暂停 320ms 且 p(W)≥0.92 时即时附和 | 新能力 | Phase 1（可选） | `turn_generate_backchannel` + 回滚语义 |
| 长会话（≥30 轮）表现 | 每轮整包重发，延迟随历史增长 | 延迟基本不随轮数增长；VRAM 稳定 | 消除历史长度对 TTFT 的线性影响 | Phase 1–3 | 前缀缓存 + 文本化 compaction |
| 并发容错 | 池满直接拒绝（`num_pipelines=1`） | 会话级 segment 隔离后支持多 pipeline 共享缓存 | 容量提升（需实测） | Phase 3 | session_id 隔离 + seq/slot 归属 |

### B.2 按阶段的可达预期

| 阶段 | 可验证的预期变化 | 尚不能期待的效果 |
|---|---|---|
| Phase 0 | 建立可复现基线；前缀命中/失效可在代理层稳定复现 | 端到端延迟不变，用户体验无变化 |
| Phase 1 | TTFA 降至 0.8–1.2s；命中时 TTFT <200ms；取消/压缩不再引发无谓重 prefill；首分句 prefetch 可提前出声 | 无法做发声中 STEER；超出阈值或前缀 miss 时收益消失；双门控并存时判定收益被部分抵消 |
| Phase 2 | 打断后新轨首块 gap <200ms；YIELD 无残余尾音；可选附和反馈；Smart Turn 优先级可切换 | 多会话共享缓存尚未覆盖；STEER 音频质量需人工评估 |
| Phase 3 | 多会话无串话；长会话 VRAM 稳定；指标全链路可观测 | 收益上限受限于 provider 是否暴露稳定 prefix cache；不保证所有后端一致 |

### B.3 性能增益的量化拆解（估算模型）

以 `artect.md:243` 的“LLM 层约占 TTFA 60%（~1.24s）”为起点，命中稳定前缀时的收益归因：

| 增益来源 | 预计节省 | 说明 |
|---|---|---|
| 消除整段 history 重 prefill | ~0.6–1.0s（命中时） | 前缀 token 不再逐轮 decode；节省量随历史长度增长 |
| probe 前置（用户仍说话时判定） | ~0.2–0.4s | 从“VAD finalize 后发起”前移到“有声 240ms 后判定” |
| 首分句投机 prefetch | ~0.1–0.3s | 与 TTS 并行；用户继续说话则作废，收益不保证 |
| 打断后前缀保留 | 每轮打断省一次完整 TTFT | 归入 Phase 2 |
| 文本化 compaction | 间接收益 | 防止历史增长吞掉前述收益 |

叠加后命中路径 TTFA 约 0.5–0.8s 是**理论上界附近的目标**，实际值受 ASR partial 稳定性、tools/persona 变更频率、probe 命中率影响。

### B.4 质量与稳定性预期（非速度类）

| 方面 | 预期变化 | 判定方式 |
|---|---|---|
| 误打断率 | 不高于 Smart Turn 基线；Phase 1 双门控下应持平或略降 | A/B 对比误打断次数/千轮 |
| 回答相关性 | 前缀命中本身不改变 prompt 内容，理论上无退化 | tool-use conversation eval 对比 main（见 `AGENTS.md` Evals 段） |
| Prefix miss 行为 | 退化为现有整包重发路径，延迟回到基线 | 命中率监控；灰度开关一键回退 |
| 历史改写正确性 | compaction/prefetch discard 后前缀整体失效并重建，不出现“陈旧上下文继续生效” | 定向测试覆盖 `chat.py:1071`、`:1712` 后的版本递增 |
| 会话隔离 | 多会话 segment 键含 session_id，无串话 | 并发压测 + 回答归属检查 |
| 音频自然度 | 分句级 STEER 若对齐不当可能引入拼接瑕疵；预期通过短淡出消除 | 人工盲听评估 |

### B.5 确定性与降级矩阵

| 条件 | 预期表现 | 备注 |
|---|---|---|
| 稳定 system/tools/persona + 长对话 + Route A | 收益最大，接近上述目标上界 | `seq_rm` + 原始 logits 可用 |
| 稳定前缀 + Route B（provider prefix cache） | 收益中等；TTFT 收益取决于 provider 缓存命中率 | 无显式 `seq_rm`，靠版本键失效 |
| persona/tools 每轮变更或频繁 compaction | 前缀几乎不命中，收益接近零 | 与现有行为等价，无正确性风险 |
| OpenAI 黑盒端点且无 logprobs | probe 降级为候选文本，判定延迟收益大幅缩水 | 速度收益主要来自前缀复用 |
| 模型不支持 partial rollback（Route A） | 无法启用，直接 fail-fast | 与 DuplexKit `streaming_kv_server.py:415-420` 一致 |
| Phase 0 基线未建立 | 全部数字不可验收 | 先冻结采样方法再评审 |

### B.6 收益上限的边界条件

1. **ASR partial 稳定性**：LCP 命中率取决于 ASR 中间结果前缀稳定程度；频繁改写会退化为重复 decode。
2. **prompt 变更频率**：`enable_lang_prompt`、`llm_current_date`、工具 schema、per-session persona 等热字段若每轮变化，稳定前缀键立即失效（`language_model_base_arguments.py:70-89`）。
3. **后端缓存透明度**：外部 OpenAI 兼容端点不保证缓存语义一致；Route B 的收益不可跨 provider 外推。
4. **度量口径**：TTFA 定义须与 `docs/response-latency.md` 的事件口径一致；否则对比无意义。
5. **投机作废率**：首分句 prefetch 在用户持续说话时作废，贡献的 0.1–0.3s 收益只在“用户停顿”样本中成立。

### B.7 上线验收建议（将预期固化为阈值）

| 指标 | 建议阈值 | 采样条件 |
|---|---|---|
| TTFA p50 / p95 | 命中样本 p50 <0.8s；p95 <1.2s | ≥50 cold + 50 warm，固定话术集 |
| LLM TTFT（命中） | p50 <200ms | 同会话第 2 轮起统计 |
| 前缀命中率 | ≥80%（稳定 persona/tools 场景） | 代理层埋点 |
| 误打断率 | ≤ 基线 | 与 Smart Turn 基线 A/B |
| 打断后首块 gap | p95 <200ms | Phase 2 起统计 |
| 回归测试 | 全绿 | `tests/openai_realtime/` 相关套件 + tool-use conversation eval |
| 灰度回退 | 开关关闭后指标回到基线 ±5% | 每次灰度发布必测 |

> 再次强调：以上阈值均为**基于估算的初始建议**，Phase 0 基线数据到位后应按实测分布重新冻结；不得把本节数字当作已验证效果对外承诺。

### B.8 新增三项实现能力带来的预期增量（更新于 2026-12-19 23:18 UTC+8）

> 本节对应 3.4/4.7/4.8/4.9 中被升级为“s2s 内实际实现”的三项能力。所有数字仍为**目标/估算**，依据 DuplexKit 文档宣称值与机制归因，待实测确认。

| 新增能力 | 直接效果（预期） | 用户可感知变化 | 额外适用边界 |
|---|---|---|---|
| `duplex-kv` 后端（4.7） | 绕过黑盒 provider，原生 `seq_rm` + logit probe；probe 回滚 <0.1ms、probe 总耗时 58–66ms（**DuplexKit 文档宣称**） | 话轮判定从“静音 450–500ms 定时器”前移到“有声 240ms 后 probe”；cancel 后不重发整段 history | 需 Windows/ROCm（首期）或 Linux/CUDA（重编译 shim）；模型须支持 tag template 与 partial rollback |
| `gemma4-mmproj` handler（4.8） | 用户音频直接进 KV（`AUDIO_STREAM`），省掉 ASR 文本化环节；TTFA 目标 282–485ms（**DuplexKit Route-B 文档宣称**） | 犹豫/笑声/语调不再丢；可 `--stt none` 纯音频模式，也可保留 STT 做字幕 | 仅 Gemma4 系模型 + mmproj；其他模型走 4.9 的 TEXT_ONLY 降级路径 |
| token 级 LCP 差分层（4.9） | ASR partial 稳定后 `n_decoded=0`，零重复 prefill；`Chat` 历史中段改写时整体 version++ 防陈旧上下文 | 连续长对话不再随历史变长而线性变慢；压缩后回答不会引用旧上下文 | 依赖模型 tokenizer 一致；代理路径默认“完整消息 + prefix_id”，只发 suffix 需自建端点 |

**对 B.1 总量预期的修正**：三项实现落地后，B.1 中“TTFA 0.5–0.8s”以 `gemma4-mmproj` + 原生 LCP 路径为目标上界；若只启用 Route B 代理层，则按“命中样本 TTFT <200ms、TTFA 0.8–1.2s”验收，不强行外推原生后端数据。三条能力均默认关闭、按配置灰度；开关关闭后指标回到基线 ±5%。

---

## 附录 C：KV 方式新增参数完整清单（整理于 2026-12-21 11:10 UTC+8）

> 本清单对应仓库当前实现状态：三组参数数据类已在源码中落地，均为 **default-off / 显式启用才生效**。参数来源优先级：CLI/HfArgumentParser 或 YAML → 内部 PATCH 热更新（仅 KV probe 组）→ 环境变量覆盖（仅 `DUPLEX_KV_BRIDGE_URL`，且只覆盖 URL，不翻转 enable 开关）。源码锚点：`src/speech_to_speech/arguments_classes/streaming_kv_probe_arguments.py`、`duplex_kv_language_model_arguments.py`、`gemma4_mmproj_language_model_arguments.py`、`src/speech_to_speech/pipeline/kv_probe_manager.py:915-942`、`src/speech_to_speech/config.py:360-363`。

### C.1 全局 KV Probe 开关与行为参数（`StreamingKVProbeArguments`）

CLI 使用长名形式 `--<字段名>`（如 `--enable_streaming_kv_probe`）；YAML 中使用同名字段。所有字段均 `hot_reloadable=True`、`scope=global`、`apply_target=handler`，可通过内部 PATCH 接口热更新（`websocket_router.py:1376`）。

| CLI 参数 / YAML 字段 | 默认值 | 作用 | 备注 |
|---|---|---|---|
| `--enable_streaming_kv_probe` | `False` | 总开关；默认关闭，开启后才创建 KVProbeManager 并注入旁路 hook | 不开启时所有 KV 参数不生效，行为与旧版完全一致 |
| `--kv_probe_bridge_url` | `http://127.0.0.1:8080` | DuplexKit `streaming_kv_server` 的 `/v1/duplex/*` 基址 | 环境变量 `DUPLEX_KV_BRIDGE_URL` 可覆盖（仅此项，`kv_probe_manager.py:928-930`） |
| `--kv_probe_bridge_timeout_ms` | `1500` | 短控制调用（reset/push/cancel/profile）的 HTTP 超时 | 毫秒 |
| `--kv_probe_throttle_ms` | `240` | 同一会话两次 partial probe 的最小间隔；更近的 hypothesis 被丢弃，仅保留最新 pending | 与 s2s VAD 帧率/DuplexKit 240ms 节拍对齐 |
| `--kv_probe_min_interval_ms` | `120` | 出站 probe 的硬下限间隔 | 防止突发高频调用 |
| `--kv_probe_enable_audio` | `False` | 是否把原始 PCM 帧聚合后转发给 bridge | 默认关闭，仅走文本 probe |
| `--kv_probe_overlap_enabled` | `False` | 启用 overlap probe 端点 `/v1/duplex/overlap/*` | Phase 2 能力 |
| `--kv_probe_controls_turn` | `False` | 预留：允许 bridge 决策驱动话轮控制 | Phase 1 只读 manager 忽略此开关；snapshot 中 `controls_turn_active=false` |
| `--kv_probe_prefetch_hint` | `False` | 预留：从 probe 决策产出首分句预取提示 | 尚未接入 |
| `--kv_lcp_enabled` | `True` | 对修订后的 hypothesis 计算 LCP token 前缀复用统计 | 对应 4.9 差分层 C1/C2 |
| `--kv_lcp_suffix_only` | `False` | 实验开关：仅向 LLM proxy 发送变化的 suffix | 仅当为 true **且** host 命中 `kv_lcp_allowed_hosts` 才生效；当前构建中变换尚未实现，body 保持不变（`llm_proxy.py:252-259`） |
| `--kv_lcp_allowed_hosts` | `""` | suffix-only 改写允许的 host 白名单，逗号分隔；空=不允许任何 host | 安全护栏 |
| `--kv_backchannel_threshold` | `0.92` | 附和候选决策的概率阈值 | 对应 `turn_generate_backchannel` 的 p(W) 门限 |
| `--kv_probe_ring_size` | `1000` | 进程级有界 probe 事件环形缓冲容量 | 用于 `/internal/kv-probe/state` |

### C.2 `duplex-kv` LLM 后端参数（`DuplexKVLanguageModelArguments`）

仅在 `--llm_backend duplex-kv` 时生效；metadata 仅含 `help`（HfArgumentParser 兼容要求，`duplex_kv_language_model_arguments.py:9-17`）。

| CLI 参数 / YAML 字段 | 默认值 | 作用 | 备注 |
|---|---|---|---|
| `--model_name` | `duplex-kv-default` | 外部 DuplexKit bridge brain 的占位模型 id | 实际加载的模型由 bridge 端决定 |
| `--bridge_url` | `http://127.0.0.1:8080` | `streaming_kv_server` 基址（该后端自己的连接配置，与 C.1 probe URL 独立） | 两者可指向同一服务 |
| `--bridge_timeout_ms` | `1500` | 短控制调用超时（reset/push/cancel/profile） | 毫秒 |
| `--request_timeout_s` | `120.0` | speak_stream SSE 响应读超时 | 秒 |
| `--profile_name` | `gemma4-e4b` | bridge 侧 profile 名（仅提示性；以服务端实际加载为准） | 对应 `kv_profiles.py:339-358` |
| `--n_ctx` | `8192` | 向外声明的上下文大小 | **服务端值优先**，客户端仅声明 |
| `--n_seq_max` | `4` | 向外声明的最大 KV 序列数 | 同上；DuplexKit 默认 2，此处为声明值 |
| `--session_seq_group` | `True` | 每个逻辑会话使用独立 KV 序列组（前向兼容提示） | 防串话 |
| `--reset_system_prompt` | `True` | 新会话前调用 `/v1/duplex/reset` 下发 persona prompt | 对应 `reset_session` |
| `--enable_tools` | `False` | 是否把会话工具定义转发到 bridge reset payload | 对应 `tools_schema` |
| `--stream` | `True` | 以 SSE 消费 speak_stream（唯一响应模式） | — |
| `--language` | `zh` | 输出 chunk 附带的语言代码（fallback） | — |

### C.3 `gemma4-mmproj` LLM 后端参数（`Gemma4MmprojLanguageModelArguments`）

继承 C.2 全部字段并覆盖/新增如下；仅在 `--llm_backend gemma4-mmproj` 时生效（`gemma4_mmproj_language_model_arguments.py:19-55`）。

| CLI 参数 / YAML 字段 | 默认值 | 作用 | 备注 |
|---|---|---|---|
| `--model_name` | `gemma4-mmproj-default` | 覆盖父默认值，标识 Gemma4+mmproj profile | — |
| `--audio_enabled` | `True` | 通过 `pcm_f32_b64` probe 把请求音频块推给 bridge | 对应 `audio_push_and_sync` |
| `--input_sample_rate` | `24000` | mmproj 音频路径期望 PCM 采样率 | 与 default_media_marker/sample_rate 一致 |
| `--chunk_ms` | `240` | 每次 `turn/push_probe` 推送的 PCM 块时长 | 对齐 DuplexKit 240ms 节拍 |
| `--audio_open_prefix` | `<\|audio\|>` | 音频 open token 的文本占位符 | 仅占位；权威模板在 bridge profile 中 |
| `--text_only_fallback` | `True` | bridge 报 mmproj/audio 能力错误时，以 text-only 重试该轮 | 对应 4.8 B8 降级 |
| `--stt_enabled` | `False` | 该后端是否自行做 STT；默认 false，pipeline STT 独立，LLM 仅接收可选 PCM probe | 可 `--stt none` 纯音频或保留 STT 做字幕 |

### C.4 环境变量

| 环境变量 | 作用对象 | 处理方式 | 边界 |
|---|---|---|---|
| `DUPLEX_KV_BRIDGE_URL` | 仅 `kv_probe_bridge_url`（C.1） | `kv_probe_manager.maybe_start` 启动时读取并覆盖（`kv_probe_manager.py:928-930`） | **只覆盖 URL，不翻转 `enable_streaming_kv_probe`**；必须先显式开启开关才生效 |

其他 native 层环境变量（DuplexKit 侧）在方案 4.7 A8 中规划为构建/定位用途：`DUPLEX_KV_SHIM_PATH`（shim DLL/SO 路径）、`DUPLEX_LLAMA_DIR`、`DUPLEX_MODEL_4B`、`DUPLEX_MMPROJ_4B`（`README-CN.md:66-76`）。这些是 **DuplexKit 自身的启动变量**，当前 s2s bridge 后端不读取；若后续把 native shim 直接嵌入 s2s 进程（4.7 A3），需在 s2s 侧新增同名读取逻辑，**目前尚未实现**。

### C.5 内部热更新与观测接口（非启动参数，但用于运行时管理）

| 接口 | 用途 | 锚点 |
|---|---|---|
| `GET /internal/kv-probe/state` | 查询 ring/snapshot；未启用时返回 200 + `enabled=false` + 默认配置 | `websocket_router.py:1320-1356` |
| `GET /internal/kv-probe/config` | 读取当前 KV probe 配置 | `websocket_router.py:1358` |
| `PATCH /internal/kv-probe/config` | 热更新白名单字段；仅接受 `KV_PROBE_FIELD_NAMES` 中的键（`websocket_router.py:1414`） | `websocket_router.py:1376` |
| `GET /internal/kv-probe/stream` | probe 事件流 | `websocket_router.py:1435` |

> 小结：当前 KV 方式下新增参数共 **13 个全局 probe 参数 + 12 个 `duplex-kv` 后端参数（其中 7 个被 `gemma4-mmproj` 继承）+ 7 个 `gemma4-mmproj` 新增/覆盖参数**，另加 1 个环境变量 `DUPLEX_KV_BRIDGE_URL`。所有开关默认关闭或需显式选择后端，未启用时对现有流水线零影响。
