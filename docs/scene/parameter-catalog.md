# 参数目录结构化清单

> 来源: `parameter-catalog.yaml` (parameters 段 228 条 + console_parameters 段 58 条)
> 提取字段: `stage` 阶段 / `backend` 后端实现 / `scope` 影响范围

---

## 一、Stage（9 个阶段枚举）

| Stage | 条目数 | Backend 存在情况 | Scope 特点 | 含义 |
|-------|--------|-----------------|-----------|------|
| **tts** | 66 | ✅ 5 种专属 backend | `global` / `model` / `tts` | 文本转语音引擎，多实现并存 |
| **runtime** | 33 | ❌ 全部 null | `runtime` | Python 运行时本身（事件环、日志、指标上报等） |
| **llm** | 31 | ✅ 3 种专属 backend | `global` / `llm` | 大语言模型层，多实现并存 |
| **stt** | 22 | ✅ 4 种专属 backend | `global` / `stt` | 语音识别引擎，多实现并存 |
| **vad** | 22 | ✅ 1 种 backend | `global` / `vad` | 语音活动检测，仅 firered 实现 |
| **client** | 18 | ❌ 全部 null | `client` | 桌面/浏览器客户端配置（api_key、麦克风、本地缓存等） |
| **env** | 18 | ❌ 全部 null | `env` | 进程级环境变量兜底（DB/YAML 未配置时回退） |
| **deploy** | 16 | ❌ 全部 null | `deploy` | 部署/运维参数（端口、日志级别、节点注册等） |
| **server** | 2 | ❌ 全部 null | `server` | WebSocket/LiveKit 服务端参数 |

**规律**：
- 需要多实现切换的引擎层（tts/stt/llm/vad）才有 `backend` 字段；基础设施层（client/deploy/env/runtime/server）**永远 null**。
- scope 值总是与 stage 同名（`stage=tts` → `scope=tts`）或为 `global`（跨 backend 通用）。

---

## 二、Backend（12 个实现枚举，全属于引擎层）

| Backend | 所属 Stage | 数量级 | 含义 |
|---------|-----------|--------|------|
| `voxcpm2` | tts | 大 | VCPM v2 声码器，流式高质量 |
| `openai_compatible` | tts / stt | 中 | OpenAI `/v1` 协议兼容层（任何厂商） |
| `qwen3` | tts | 大 | 通义千问 3 系列 TTS 模型 |
| `firered-tts3` | tts | 中 | FireRed 自研 TTS v3 |
| `kokoro` | tts | 小 | Kokoro 轻量 TTS（本地/边缘） |
| `chat-completions` | llm | 中 | OpenAI Chat Completions 协议 |
| `responses-api` | llm | 中 | OpenAI Responses API 协议（2025 新） |
| `transformers` | llm | 大 | HuggingFace Transformers 本地推理 |
| `qwen3-asr` | stt | 大 | 通义千问 3 ASR 模型 |
| `firered-asr2-aed` | stt | 中 | FireRed ASR v2，内置 AED（声学端点检测） |
| `parakeet-tdt` | stt | 小 | NVIDIA Parakeet 框架 |
| `firered` | vad | 大 | FireRed VAD（只有一个实现，无切换） |

**重要规则**：`backend` 只在 stage 内部唯一约束（`(stage, backend, name)` 三元组）；**不同 stage 可以用同名 backend 吗？** 目前 catalog 没有这种情况，但 DB 唯一索引只在 `(stage, backend, name)` 上加——stage 天然隔离 backend 命名空间。

---

## 三、Scope（11 个影响范围枚举）

| Scope | 含义 | 典型例子 |
|-------|------|---------|
| `global` | 跨 backend 通用，切换后端不改变语义 | vad 阈值、stt 端点阈值、tts 重采样率 |
| `stage 同名`（`llm` / `stt` / `tts` / `vad` / `runtime` / `server` / `client` / `deploy` / `env`） | 该 stage 专属，不跨层 | 端口号、模型路径、录音文件落盘目录 |
| `model` | TTS 模型实例级（同一 backend 多模型配置不同） | 每个 Kokoro 模型的采样率 |

**规律**：scope 与 stage 一一对应关系非常稳定——`scope=client` 的条目 `stage` 一定是 `client`，不会串层。这意味着 scope 实际上是 stage 的**冗余标签**（或更细粒度补充），前端展示时可以直接复用 stage 列。

---

## 四、三类信息的对应关系表

```
Stage         Backend 枚举                    Scope 枚举             层级
───────────────────────────────────────────────────────────────────────
client    →  (全部 null)                     → client               基础设施
deploy    →  (全部 null)                     → deploy               基础设施
env       →  (全部 null)                     → env                  基础设施
server    →  (全部 null)                     → server               基础设施
runtime   →  (全部 null)                     → runtime              基础设施
vad       →  firered                        → vad / global         引擎（单实现）
stt       →  firered-asr2-aed, parakeet-tdt, qwen3-asr, openai_compatible
                                             → stt / global         引擎（多实现）
llm       →  chat-completions, responses-api, transformers
                                             → llm / global         引擎（多实现）
tts       →  voxcpm2, openai_compatible, qwen3, firered-tts3, kokoro
                                             → tts / model / global  引擎（多实现，最重）
```

---

## 五、console_parameters 段（58 条）补充

console 段的条目只有 `stage`（allocator / bootstrap / console / demo / app），**没有 backend 和 scope**——这 58 条是**控制台自身的 UI/交互参数**，不属于引擎链路。前端 DeployCatalogTab 组件里 console source 专门渲染 `env_name` / `minimum` / `maximum` 而跳过 backend 列，正源于此。

---

## 关键发现（影响前端 CRUD 表单）

1. **backend 字段可选（nullable）**：基础设施层 stage 永远 null；引擎层才填。前端新增表单需要做动态字段显隐：stage ∈ {vad, stt, llm, tts} 时才显示 backend 下拉。
2. **backend 在同一 stage 下有唯一候选集**：stage=tts → backend 只能从那 5 个里选。前端应该**按 stage 联动** backend 下拉，而不是给出全量 12 个让用户蒙。
3. **scope 实际是 stage 的子集/别名**：前端可以只显示 stage 列来节省空间，或用 scope 做更细的分组（例如 TTS 内部 `global` vs `model`）。
4. **console 段完全无 backend/scope**：在 DeployCatalogTab 里 console source 跳过 backend 列是对的，后端唯一索引 `(stage, name)` 也只在 console 表上生效。

---

## 六、Exposure（4 个暴露级别枚举）

暴露级别决定参数在控制台 UI 中对运营人员的可见性和编辑权限。所有 4 个级别都覆盖 9 个 stage，但分布不同——高级别（expert/ops）覆盖面更广。

| Exposure | 条目数 | 覆盖 stage | 含义 | 典型例子 |
|----------|--------|-----------|------|---------|
| `basic` | 30 | client, llm, runtime, stt, tts, vad | **基础**：控制台 UI 默认展示，运营能直接改。 | `client.instructions`（系统提示词）、`client.model`（默认模型）、`client.voice`（默认音色） |
| `advanced` | 73 | client, deploy, llm, runtime, stt, tts, vad | **进阶**：折叠在「高级设置」区，需要用户展开或切换「专家模式」才显示。 | `client.chunk_size`、`client.block_mic_during_playback`、`llm.compact_history` |
| `expert` | 68 | client, env, llm, runtime, stt, tts, vad | **专家**：不在控制台 UI 暴露，只能通过 API 或环境变量修改。适合引擎参数、调优参数、GPU 设备配置。 | `client.print_json`（控制台输出格式）、`env.GPUSTACK_MODEL`、`stt.firered_asr2_aed_max_utterance_s` |
| `ops` | 57 | client, deploy, env, llm, runtime, server, stt, tts, vad | **运维**：系统启动级配置，改了要重启进程或重建容器。 | `client.api_key`、`client.log_transcripts`、`server.port`、`server.host` |

**暴露级别覆盖范围：**
- `ops` → 9/9 个 stage（全覆盖，运维参数与层无关）
- `advanced` → 7/9 个 stage（client/deploy/llm/runtime/stt/tts/vad）
- `expert` → 7/9 个 stage（client/env/llm/runtime/stt/tts/vad）
- `basic` → 6/9 个 stage（client/llm/runtime/stt/tts/vad，不含 env/deploy/server）

**与修改时机（effect）的关系：**
- 引擎配置的 effect 几乎全是 `startup`（212/228 条）——部署级修改
- 暴露级别为 `ops` 的参数通常 effect=startup，改了要重启

---

## 七、Effect（3 个修改时机枚举）

Effect 表示参数值生效的时机——决定改了之后是否需要重启进程或重建 pipeline。

| Effect | 条目数 | 含义 | 生效时机 | 典型 |
|--------|--------|------|---------|------|
| `startup` | 212 | 启动级：在进程/pipeline 初始化阶段读取。 | **必须重启进程或重建 pipeline** 才生效 | 模型路径、设备选择、API key、端口 |
| `hot` | 7 | 热更新：pipeline 运行中可动态替换。 | 无需重启，下次调用引擎时生效 | TTS 音量、VAD 阈值的动态调优 |
| `both` | 9 | 双模式：同时存在 startup 与 hot 两种读取点。 | 首次启动用 startup 值，运行中热更新值会覆盖 | `stt.firered_asr2_aed_language`（会话开始时确定，但中途也可动态切换） |

**绝大多数参数是 startup（212/228 = 93%）**——真正支持热更新的只有 7 条。这个事实对控制台 UI 很重要：**编辑 startup 级参数后应提示「需重启生效」**，而 hot 级参数可以给出即时生效提示。

---

## 八、What（值范围枚举 —— 不是用户，是参数的作用域）

What 表示参数值的**作用域**（不是 Stage/Scope 的另一个说法）——这个值在哪个层级有意义。它与 Stage 一一对应关系非常稳定：`stage=client` → 必然 `what=session`，`stage=deploy` → 必然 `what=container`，几乎没有例外。

| What | 条目数 | 含义 | 与 Stage 的关系 | 典型 |
|------|--------|------|----------------|------|
| `session` | 63 | **会话级**：每个用户会话独立一份；不同用户可不同值。 | client → session；llm/stt/tts/vad → 部分条目是 session（比如 language/voice 选择） | `client.api_key`（按用户）、`llm.chat_size`（按会话）、`stt.firered_asr2_aed_language`（按会话） |
| `pipeline` | 98 | **pipeline 级**：每条音频管道一份；同一用户开多个 session 共享。 | 引擎层 stage → 绝大多数 what=pipeline | 模型路径、设备、VAD 阈值、chunk_samples |
| `process` | 23 | **进程级**：Python 进程唯一，全局唯一。 | runtime → 几乎全是 process；server → process；env → process | `runtime.cors_policy`、`server.host`、`server.port` |
| `container` | 16 | **容器级**：容器内唯一，不同容器不同。 | deploy → 全是 container | `deploy.base_image`、`deploy.cache_volume`、`deploy.dockerfile` |

**What vs Scope 的区别：**
- Scope 是**命名空间**（键的唯一性约束）——`(stage, backend, name)` 三元组。
- What 是**值的生命周期**——该值的修改范围有多大。
- 两者维度不同但高度相关：`stage=client` 的条目一定 `scope=client` 且几乎一定 `what=session`；`stage=deploy` 一定 `scope=deploy` 且一定 `what=container`。

---

## 九、前端下拉展示规范

所有枚举值在控制台 UI 中统一渲染为「**字段值（含义说明）**」格式。含义说明来源见各节表格。前端 meanings 字典文件：`src/components/deploy/catalogMeanings.ts`。

| 字段 | 下拉组件 | 含义来源 |
|------|---------|---------|
| Stage | `<select>` 原生 | 第一节含义表 |
| Backend | `LabelledSelect` | 第二节含义表 |
| Scope | `LabelledSelect` | 第三节含义表 |
| Exposure | `LabelledSelect` | 第六节含义表 |
| Effect | `LabelledSelect` | 第七节含义表 |
