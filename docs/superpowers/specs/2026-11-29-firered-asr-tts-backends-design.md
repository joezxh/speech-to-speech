# 接入 FireRed 识别与合成模型：六个后端登记 + 混合部署（2026-11-29）

## 1. 意图与背景

用户希望 speech-to-speech 能选用小红书 FireRed 团队的六个模型：

- 识别侧：FireRedASR2-AED、FireRedASR2-LLM、FireRedASR2S
- 合成侧：FireRedTTS-2、FireRedTTS3-Base、FireRedTTS3-Instruct

直接起因是当前 `config/local/prod.yaml` 用的 SenseVoiceSmall 中文识别错误偏多。但用户要的不只是换一个模型，而是**把六个模型全部登记为可选后端**，让控制台的能力目录完整；本机装不下的也要登记并标注显存门槛，只在本机验证跑得起来的。

与用户确认的三个决策：

- **范围 = 全部登记**。装不下的也登记，标注显存门槛，本机只验证能跑的。
- **部署形态 = 混合**。默认进程内加载；实测有依赖冲突或显存装不下的，改走独立服务。
- **音色 = 参考音频为主，声音设计为补充**。接现有音色库；Instruct 版的"声音设计"生成结果存下来后可当固定音色用。

还有两个范围问题等用户定，见第 13 节。

## 2. 目标 / 非目标 / 反目标

**目标**

- 六个模型在后端注册表里都能按名字选中，都有完整的参数定义和能力说明。
- 本机能跑的后端在真实流水线里端到端可用：语音进 → 转写 → 回复 → 语音出。
- Realtime / WebSocket / WebRTC 事件链、前端、会话协议零改动。
- 控制台音色库能选 FireRed TTS 的音色，REST 的转写与合成端点对 FireRed 后端可用。
- 装不下的后端有明确的"需要什么硬件"的数据（`vram_mb` 与模型卡），换机器后不改代码即可用。

**非目标**

- 不做 STT / TTS 的自动失败回退。现有的热更新换后端（`stage_rebuild.py`）够用。
- 不使用 FireRedASR2S 自带的 VAD。它是非流式的，与管线按流式切段冲突；切段继续用现有 `firered` 或 silero。
- 不在本期接入 Instruct 版的语音编辑（语义编辑、声学编辑）。它们不属于对话链路。
- 不做"每个会话临时换音色"。换音色沿用现有的 profile 级机制：控制台选音色 → 配置补丁 → 发布重载。
- 不改 LLM 环节，不改 VAD 环节。
- 不在本机验证装不下的后端。

**反目标（做了就算失败）**

- 六个后端"登记了"但控制台显示的能力、参数与实际不符（例如标了能流式其实不能）。
- 任意一个 FireRed 后端把现有后端弄坏：依赖升级、全局 torch 版本变化、默认配置改变。
- API key 或模型路径下发到浏览器。
- 为了让某个模型跑起来而在 handler 里悄悄降低输出采样率或丢掉部分音频。

## 3. 现状（已核实）

**管线契约**

- 输出音频契约是 **16 kHz / 单声道 / int16 / 512 样本块**，不是 24 kHz。每个 TTS handler 自己把模型原生采样率重采样到 16 kHz（`TTS/qwen3_tts_handler.py:683-689` 用 `resample_poly`；`TTS/voxcpm_tts_handler.py:265-269` 用 `soxr.ResampleStream`）。
- STT 输入是 `VADAudio`（`pipeline/messages.py:49-63`）：16 kHz float32 数组，`mode` 为 `progressive` 或 `final`。
- STT 输出三种：`PartialTranscription`（只进通知，不进 LLM）、`Transcription`（进 LLM）、`TranscriptionFailure`（让前端结束等待）。
- TTS 输入是 `TTSInput` 或 `EndOfResponse`；handler 收到 `EndOfResponse` 后必须产出 `AUDIO_RESPONSE_DONE`（`b"__RESPONSE_DONE__"`）。

**后端注册表**（`src/speech_to_speech/backend_registry.py`）

- 每个后端是一条 `BackendSpec`（L115-139）：`name`、`kind`、`config_type`（参数 dataclass）、`create_handler`、`config_prefix`、`required_extra`、`capabilities`、`models`、`vram_mb`。
- 注册表导入时不加载任何后端模块（有测试守护，`tests/test_backend_registry.py:1286-1310`）。
- 现有：STT 16 个、TTS 16 个、VAD 2 个（`silero`、`firered`）。

**注册一个后端必须动的文件**

1. `arguments_classes/<name>_arguments.py`：字段全部以 `config_prefix` 开头。
2. `backend_registry.py`：加 `BackendSpec`。
3. `pyproject.toml`：加可选依赖 extra。
4. `<STT|TTS>/<name>_handler.py`。
5. `speech_languages.py:49-93`、`s2s_pipeline.py:641-663`（STT 语言集合）和 `:765-782`（TTS 语言集合）：按后端名硬编码分支。不加分支时语言设置不被校验。
6. `config.py:53-67` 的 `_PATH_FIELDS`：路径型参数要加进去才会按 YAML 目录解析相对路径。
7. 模型卡：`src/speech_to_speech/models/builtin.py`。现有 15 张卡都在这里，由 `bind_model_cards` 挂到注册表；`tests/test_model_registry.py:214-220` 同时断言每个 spec 自带的 `models == ()` 和三类后端合计 36。
8. 测试里的硬编码总数：同上一条测试。
9. 文档：`docs/parameter-catalog.yaml`（生成物）、`docs/model-combination-matrix-CN.md`。

**REST 端点与后端的耦合**（`api/openai_realtime/audio_services.py`）

- `/v1/audio/transcriptions` 调 STT handler 的 `_transcribe(audio, lang)` 或 `_generate(audio)`，并按二元组解包成"文本、检测到的语言"（L174-178）。现有实现返回 `tuple[str, Optional[str]]`。
- `/v1/audio/speech` 先试 qwen3 的私有方法，否则走后端无关路径：handler 提供 `_synthesize_chunks(text)` 和 `sample_rate` 属性（L306-312）。VoxCPM 是先例。
- 这两个端点只在 pipeline 进程里挂载，鉴权沿用现有的内部 token。

**控制台音色库**（`console/backend/app/services/voice_service.py`）

- 音色不是第二条配置通道。在音色库里选一个音色，只是生成一份改 `*_ref_audio` 等字段的配置补丁，照常走发布和重载。也就是说**换音色是 profile 级的，不是每个会话级的**。
- 现有 handler 的会话级音色覆盖只认两种值：预设音色名，或音频文件路径（`TTS/qwen3_tts_handler.py:533-562`）。仓库里没有"音色 id → 参考音频路径"的解析。
- `BINDINGS`（L31-46）、`BACKEND_FIELDS`（L49-64）、`PATCH_COMPATIBLE`（L93）三处都要有后端，否则建不了音色、接口也不列出。后端键用的是参数目录里的命名（如 `openai_compatible`），不是注册表名（`openai`）。
- 上传的参考音频必须是 PCM16 / 16 kHz / 单声道 / 不超过 `voice_max_seconds`（`validate_wav`，L149-182），`_trim` 也按 16 kHz 算帧（L200-201）。

**控制台显存预算**

- 发布校验按"每条流水线固定 4.6 GB"估显存（`validator_service.py:36`、`:420-423`），与选了哪个后端无关，且要设了 `PARAM_VRAM_GB` 才启用。
- 前端没有为 profile 选识别/合成后端的界面。后端由 YAML 的 `blocks.<name>.backend` 决定，参数页只按"阶段 · 后端"分组展示；唯一的后端下拉在音色库页（`VoicesView.vue`），只列合成后端。
- 控制台不读 `vram_mb`。它的唯一消费方是 `pipeline/spec/diagnostics.py:103-123`（求和后非阻塞告警，`None` 按 0 计）。
- `ModelCard` 另有 `min_vram_gb` 字段（`model_registry.py:44`）。控制台不读模型卡：`template_service` 里的 `minVramGb` 是参数模板行上用户手填的值，与后端无关。

**现有 FireRed 相关**

- VAD 后端 `firered` 已存在，用的是 `fireredvad` 包的 `FireRedStreamVad`，extra 名 `fireredvad`。
- 仓库里没有任何 FireRedASR 或 FireRedTTS 的依赖。

**依赖现状**（`pyproject.toml`）

- `torch==2.11.0`、`torchaudio==2.11.0`、`transformers>=5.18.0,<6`、`requires-python >= 3.11`。
- 本机：RTX 5070 Ti Laptop，12227 MiB，当前 SenseVoice + Qwen3-TTS 等常驻时已用约 6.3 GB，剩约 5.5 GB。
- 现有延迟基线：SenseVoice STT 稳态 RTF 0.06；Qwen3-ASR RTF 0.47~0.90；Qwen3-TTS 首音 1.85 s。

**情感服务对 STT 后端的依赖**

- `config/local/prod.env` 里 `SER_PROVIDER=local`，进程内情感端点复用 SenseVoice handler。换掉 SenseVoice 后，这条路径不可用（`config/split-2b/prod.yaml:52-53` 的注释提到 `embedded_ser.py` 会单独加载 SenseVoice）。当前 `SER_ENABLED=false`，所以不影响现状，但设计里要写明。

## 4. 方案比较与选择

**范围**

| 方案 | 取舍 | 结论 |
|---|---|---|
| 六个全部登记 | 工作量大；目录完整，以后换机器不用补代码 | **选定** |
| 只落地本机跑得起来的一组 | 快；其余以后还要再做一轮 | 否 |

**部署形态**

| 方案 | 取舍 | 结论 |
|---|---|---|
| 全部进程内 | 最简单、延迟最低；依赖冲突只能靠实测排除，装不下的没法验证 | 否 |
| 全部独立服务 | 隔离干净、可跨机；六个都要写服务端、鉴权、编排，延迟多一跳 | 否 |
| 混合：默认进程内，实测不过再走服务 | 两种接入方式都要维护；哪几个走服务要等实测 | **选定** |

**音色**

| 方案 | 取舍 | 结论 |
|---|---|---|
| 接音色库（参考音频） | 每个音色要准备一段录音和对应文字 | **选定，作为基础** |
| Instruct 声音设计生成后存为参考音频 | 不用录音；多一道生成流程，仅 Instruct 版支持 | **选定，作为补充** |
| 只接合成，音色库以后再说 | 最快；控制台选音色对这些后端不生效 | 否 |

## 5. 六个模型的定位

官方资料来自 FireRedTeam 的三个仓库（FireRedASR2S、FireRedTTS2、FireRedTTS3）与两份技术报告（arXiv:2603.10420、2608.17492）。标"待实测"的是官方没有给出、必须在本机验证的。

| 模型 | 流水线角色 | 登记的后端名 | 规模 | 输出采样率 | 流式 | 本机 12 GB |
|---|---|---|---|---|---|---|
| FireRedASR2-AED | STT，替代 sense-voice / qwen3-asr | `firered-asr2-aed` | 1B+ 参数 | 16 kHz 输入 | 否，整段推理 | 可跑（显存待实测） |
| FireRedASR2-LLM | STT，同一槽位 | `firered-asr2-llm` | 8B+ 参数 | 16 kHz 输入 | 否，整段推理 | 装不下，走服务 |
| FireRedASR2S | 不是模型，是 ASR + VAD + LID + Punc 套件 | 其 LID、Punc 作为前两个后端的可选模块 | — | — | — | — |
| FireRedTTS-2 | TTS，多说话人长对话 | `firered-tts2` | 参数量未公开 | 24000 Hz | 流式输出；流式输入官方未提 | bf16 约 9 GB，与现有栈共存装不下 |
| FireRedTTS3-Base | TTS，零样本克隆 | `firered-tts3` | 未公开 | 待实测 | 未见流式说明 | 待实测 |
| FireRedTTS3-Instruct | TTS + 声音设计 + 语音编辑 | `firered-tts3-instruct` | 未公开 | 待实测 | 未见流式说明 | 待实测 |

**识别细节**

- AED 与 LLM 共享约 20 万小时训练数据：普通话、20 多种方言与口音、英语、中英混说、歌唱。
- LLM 版普通话平均 CER 2.89%，19 个方言/口音基准平均 11.55%（官方摘要）。AED 的 CER 官方摘要未单列。
- AED 支持字/词级时间戳和置信度（`return_timestamp=True`）。对话链路用不到，只记日志。
- 输入长度：AED ≤ 60 s，LLM ≤ 40 s。管线切段远短于此，不构成限制。
- 官方 Python API：`FireRedAsr2.from_pretrained("aed" | "llm", 模型目录, config)`，输入 16 kHz / 16-bit / 单声道 PCM。
- 官方示例 RTF：AED 0.0870，LLM 0.0681。LLM 反而更低，说明两者不是同条件测得，**不能用来推断本机表现**。
- 两个 ASR 都不产出情感标签。

**合成细节**

- FireRedTTS-2：文本行首用 `[S1]`、`[S2]` 标说话人；参考音频加对应文本；支持 7 种语言；流式类 `FireRedTTS2_Stream` 每块约 0.08 s；官方在 L20 上首包 140 ms；Python 3.11 + torch 2.7.1。
- FireRedTTS3：24 种语言、21 种中文方言（语言标签前缀 `ZH_`）；Base 依赖显式语言标签，`language=None` 时可用 FastText 自动识别；合成前默认做文本归一化（weText，仅中英完整）。
- Base 只做克隆合成。Instruct 另加：声音设计（一句自然语言描述，无需参考音频）、语义编辑、声学编辑（语速/音高/音量，**必须按固定模板写指令**，不能自由表述）。
- 许可：三个仓库代码都是 Apache-2.0。两个 TTS 的 README 都附有"零样本声音克隆仅限学术研究用途"的声明。

## 6. 详细设计

### 6.1 后端注册表条目

五个新后端名。FireRedASR2S 以模块形式挂在两个 ASR 后端下，不单独占后端名。

| 后端名 | kind | `config_prefix` | `required_extra` | `vram_mb` |
|---|---|---|---|---|
| `firered-asr2-aed` | stt | `firered_asr2_aed_` | `fireredasr2s` | 待实测后填 |
| `firered-asr2-llm` | stt | `firered_asr2_llm_` | `fireredasr2s` | 待实测后填 |
| `firered-tts2` | tts | `firered_tts2_` | `fireredtts2` | 9216（bf16，官方） |
| `firered-tts3` | tts | `firered_tts3_` | `fireredtts3` | 待实测后填 |
| `firered-tts3-instruct` | tts | `firered_tts3_instruct_` | `fireredtts3` | 待实测后填 |

- `vram_mb` 在实测前留 `None`，不填估算值。同时给 `ModelCard.min_vram_gb` 填同一个数。
- 模型卡放在 `src/speech_to_speech/models/builtin.py`，和其他 15 张卡一起，不内联在 `BackendSpec.models` 里（否则打破现有约定和测试）。每张卡写明规模、语言、是否流式、许可与用途声明。`ModelCard.backend_name` 必须指向已注册后端（`model_registry.validate()` 会查）。
- 显存门槛在控制台里怎么展示、发布校验要不要按后端算，是待用户定的范围问题，见第 13 节。
- 两个 TTS3 后端共用一个 handler 模块，靠后端名区分变体。Base 与 Instruct 是否同一份权重、两个类 `FireRedTTS3` / `FireRedTTS3Instruct` 能否加载同一目录，**待实测**。若权重不同，就是两个模型目录。

### 6.2 STT handler

**`STT/firered_asr2_handler.py`**，两个后端共用，按后端名选 `"aed"` 或 `"llm"`。

`setup()` 入参（去前缀后）：

| 参数 | 默认 | 说明 |
|---|---|---|
| `model_name` | 无，必填 | 本地模型目录。走服务时不读 |
| `device` | `auto` | 键名必须是 `device`，全局 `--device` 才会生效 |
| `use_half` | `true` | AED 官方示例是 `false`；是否支持半精度待实测 |
| `language` | `zh` | 锁定语言。`auto` 且配了 LID 目录时交给 LID 判定 |
| `lid_model_dir` | 无 | FireRedASR2S 的语种识别模块目录，可选 |
| `punc_model_dir` | 无 | FireRedASR2S 的标点模块目录，可选 |
| `max_utterance_s` | `30` | 单段超过则截断并记日志。AED 上限 60 s、LLM 40 s，留余量 |
| `base_url` | 空 | 空 = 进程内；非空 = 调识别服务 |
| `api_key_env` | `FIRERED_API_KEY` | 存 key 的环境变量名 |
| `timeout_s` | `10` | 走服务时单次请求的超时 |
| `partial_min_interval_ms` | `500` | 渐进转写最小间隔。AED 默认改成 0（不节流） |
| `partial_min_audio_ms` | `1000` | 渐进转写最短音频。AED 默认改成 0 |
| `allow_inprocess` | `false` | 仅 LLM：`base_url` 为空时必须显式设为 `true` 才允许进程内加载 |

参数 dataclass 里不设任何 `*_api_key` 字段，所以配置文件里写 key 明文会因"未知字段"被拒绝。

**`process()` 行为**

- `mode="progressive"`：对当前累计音频整段推理一次，产出 `PartialTranscription`。AED 在进程内直接做。
- `mode="final"`：推理一次，产出 `Transcription`，`language_code` 取自配置或 LID，`speech_stopped_at_s` 取自输入。
- **节流（LLM 走服务时）**：渐进窗口不足 `partial_min_audio_ms` 或距上次不足 `partial_min_interval_ms` 就跳过。8B 模型远程调用，每个渐进窗口都调会把服务打满。
- 整段推理都是同步的，放在 handler 自己的线程里（`_run_loop` 已是这样），不阻塞 VAD。

**语言**

- `speech_languages.py` 加两条分支：AED 与 LLM 都声明 `auto=True`（有 LID 时）。语言清单在实测确认官方语种代码后填入；确认前清单留空并注明。
- LID 是否包含在 `fireredasr2s` 包里、API 怎么调，**待实测**。
- 项目语言码到 FireRed 语言标签的映射表放在 handler 模块级，便于测试。

**标点**

- FireRedASR2 的输出是否自带标点，**待实测**。若自带，`punc_model_dir` 不配。若不带，配上 Punc 模块，在 `Transcription` 产出前做一次后处理。渐进结果不做标点（省时间，且只用于显示）。

**时间戳**

- AED 的字级时间戳和置信度只在日志里记每段最低置信度，不进事件链。低置信度是否要触发重听或提示，留到以后。

### 6.3 进程内还是服务：判定规则

规则：

1. 先按进程内做，跑通 = 结束。
2. 实测出现以下任一情况，该后端改走服务：依赖无法与 `torch==2.11.0` / `transformers 5.18` 共存；显存超过目标机器上限；启动时间超出运维可接受范围。
3. `firered-asr2-llm` 推荐走服务，但 `base_url` 默认仍是空。`base_url` 为空时它要求显式写 `allow_inprocess: true`，否则启动即报错并说明原因，避免"什么都不配就去加载 8B 模型"。AED 没有这个限制。
4. key 只在 `base_url` 非空时校验。`base_url` 为空时不读 key，共用同一个 handler 的进程内后端不受影响。
5. **识别服务**：官方已有 vLLM 的 FireRedASR2-LLM 服务，接口是 OpenAI 转写风格，不用自己写推理代码。实际请求与响应字段待实测。
6. **合成服务**：没有官方的 OpenAI 兼容服务方案。而且 OpenAI 的 `/v1/audio/speech` 只有 `voice` 名和 `instructions`，没有参考音频字段，FireRed 的三个 TTS 又都靠参考音频定音色。所以 TTS 的服务形态是：在另一台机器上起一个普通的 pipeline 进程，在进程内加载 FireRed TTS，由它已有的 `/v1/audio/speech` 端点对外服务。参考音频是那台机器 profile 里的配置，由控制台发布过去，不随每次请求传。本机 handler 只发文本。
7. 后端名不变。同一个后端名，配置决定走进程内还是服务。控制台不用区分形态。

**鉴权**

- 进程内：无。
- 服务：`Authorization: Bearer <key>`。key 只在服务端和调用端的环境变量里，配置里通过 `api_key_env` 写环境变量名。`base_url` 非空而环境变量缺失时启动即报错，不降级为匿名请求。

### 6.4 TTS handler

**`TTS/firered_tts_handler.py`**，三个后端共用，按后端名分派到 `tts2` / `tts3` / `tts3_instruct` 三套调用。

`setup()` 入参：

| 参数 | 适用 | 默认 | 说明 |
|---|---|---|---|
| `model_name` | 全部 | 无，必填 | 本地模型目录。走服务时不读 |
| `device` | 全部 | `auto` | |
| `use_half` | 全部 | `true` | TTS-2 的 bf16；TTS3 是否支持待实测 |
| `ref_audio` | 全部 | 无 | 默认参考音频路径。规格见 6.5 |
| `ref_text` | 全部 | 无 | 参考音频对应文字。缺省时音色不稳定 |
| `language` | TTS3 两个 | `zh` | TTS3 语言标签，方言用 `ZH_` 前缀 |
| `language_detect` | TTS3 两个 | `false` | 开启后 `language=None`，由 FastText 判定 |
| `text_normalize` | TTS3 两个 | `true` | weText 文本归一化 |
| `temperature` / `top_k` | 全部 | 官方示例值 | 采样参数 |
| `base_url` / `api_key_env` / `timeout_s` | 全部 | 见 6.3 | |

**合成流程**

1. 收到 `TTSInput`，`_admit_input` 准入。
2. 取音色：会话级覆盖（`response.audio.output.voice` 或 `runtime_config.session.audio.output.voice`）优先，否则用 `ref_audio` + `ref_text`。会话覆盖的值与现有 qwen3 一样只有两种：预设音色名（FireRed 没有，忽略并告警）或音频文件路径。**不解析音色 id**。
3. 调模型合成。进程内直接调；走服务则把这句话 POST 到服务的 `/v1/audio/speech`。TTS-2 用流式类，逐块产出；TTS3 两个若实测不支持流式，按**整句**合成。LLM 已是每攒 1 句就送 TTS（`stream_batch_sentences: 1`），所以首音延迟等于第一句的合成时间。
4. 原生采样率 → 16 kHz：`soxr.ResampleStream`。24000 → 16000 是整数比（2/3）。TTS3 的原生采样率待实测，若不是整数比，按最小整数比换算（如 22500 → 16000 用 64/90）。走服务时服务端返回的就是 16 kHz，本机不再重采样。
5. 转 int16，切 512 样本块，逐块 `yield`。不足 512 的尾巴在 `EndOfResponse` 时补齐发出。
6. `EndOfResponse` 且通过 `_gate_end_of_response` → `yield AUDIO_RESPONSE_DONE`。

**首音延迟统计**

- 合成第一块产出时调用 `_latency_timer` 的首包回调，否则 TTFA 指标为空。

**流式输入**

- TTS-2 的流式类是"给定完整文本，流式产出音频"，官方没说支持边收文本边合成。本期按"每次调用给一句"处理，不依赖流式输入。

**Instruct 的三种用法，本期只接一种**

| Instruct 能力 | 本期 | 说明 |
|---|---|---|
| 声音设计（描述 → 新音色） | 接，但只在控制台离线用 | 生成一次，结果存为参考音频，之后走普通克隆合成 |
| 克隆合成 | 接 | 与 Base 相同 |
| 语义编辑、声学编辑 | 不接 | 非目标 |

**情感与控制提示**

- 对话链路里没有逐句的情感指令。TTS-2 靠上下文自动带韵律；TTS3 靠参考音频的语气。Instruct 的声学编辑模板（语速/音高/音量）不映射成逐句参数，因为那需要再合成一遍，延迟翻倍。

### 6.5 音色库

`voice_service.py` 里三处都要加：

| 位置 | 加什么 |
|---|---|
| `BINDINGS` | (`clone`, `firered_tts2`)、(`clone`, `firered_tts3`)、(`clone`, `firered_tts3_instruct`) 三条，`refAudio` → `<前缀>ref_audio`，`refText` → `<前缀>ref_text` |
| `BACKEND_FIELDS` | 三个后端各一条，只含 `refAudio`、`refText` 两个角色 |
| `PATCH_COMPATIBLE` | 三个后端名 |

- 后端键就是注册表名（目录的 `backend:` 值与注册表名一致，如 `qwen3-asr`、`qwen3`）。`backends()` 里列后端的元组也要加，且参数目录里必须有该后端的 `stage: tts` 条目，音色库才会列出它。
- 三个后端都没有预设音色，所以不加 `builtin` 条目。TTS-2 不传参考音频时会随机音色，每次不同，不能当预设用。
- **换音色是 profile 级的**：在控制台选音色 → 生成改 `*_ref_audio` 的配置补丁 → 发布重载。和现有三种后端完全一样。
- Instruct 的"声音设计"在控制台里的形态：用户填一段描述和一句话，控制台调后端生成音频，然后存成一个 `clone` 来源的音色，描述文字一并保存备查。之后所有会话都用这个存下来的参考音频。不在每次合成时重新设计。
- 声音设计的生成需要 Instruct 后端已在某个 pipeline 进程里加载。控制台通过 pipeline 的内部接口调用它。若当前没有加载 Instruct 后端的进程，控制台提示"需先启用 firered-tts3-instruct"，不暗中启动。
- 这条内部接口是新增的，路径、鉴权（沿用现有内部 token）留给实现者，参照 `audio_services.py` 的挂载方式。
- 参考音频存 16 kHz 还是原生采样率，是待用户定的范围问题，见第 13 节。

### 6.6 REST 端点

- `/v1/audio/transcriptions`：STT handler 提供 `_transcribe(audio, language) -> tuple[str, Optional[str]]`（文本、检测到的语言），与现有实现的返回形状一致。
- `/v1/audio/speech`：TTS handler 提供 `sample_rate` 属性和 `_synthesize_chunks(text) -> Iterator[原生命频块]`，走已有的后端无关路径（`audio_services.py:306-312`）。不复制 qwen3 的私有方法名。

### 6.7 配置与 CLI

YAML 写法（以 `config/local/prod.yaml` 的 stt 段为例）：

```yaml
  stt:
    kind: stt
    backend: firered-asr2-aed
    settings:
      firered_asr2_aed_model_name: {env: S2S_FIRERED_ASR2_AED_MODEL_DIR}
      firered_asr2_aed_device: cuda
      firered_asr2_aed_language: zh
```

- 所有 `*_model_name`、`*_model_dir`、`*_ref_audio` 加入 `config.py` 的 `_PATH_FIELDS`。
- 环境变量约定：`S2S_FIRERED_ASR2_AED_MODEL_DIR`、`S2S_FIRERED_ASR2_LLM_MODEL_DIR`、`S2S_FIRERED_ASR2S_DIR`、`S2S_FIRERED_TTS2_MODEL_DIR`、`S2S_FIRERED_TTS3_MODEL_DIR`。
- 模型目录约定放在仓库 `cache/` 下，和现有模型一致。容器无外网，权重由宿主预下载后挂载。
- CLI 参数名即字段名，如 `--firered_asr2_aed_model_name`、`--firered_tts3_ref_audio`。

### 6.8 并发与显存

- 一个 pipeline 进程各加载一个 STT 和一个 TTS。多个 pipeline 进程各自加载一份，和现有后端一致。
- 本机 12 GB 的组合可行性（实测前的预判）：

| 组合 | 预判 | 依据 |
|---|---|---|
| ASR2-AED + Qwen3-TTS（现有） | 可能可以 | AED 1B+ 估算 2~4 GB，现有 TTS 约占 4 GB |
| ASR2-AED + 任一 FireRed TTS | 待实测 | 两者显存都没有官方数字 |
| 任一后端 + FireRedTTS-2 | 本机不行 | TTS-2 bf16 约 9 GB，加 STT 超过 12 GB |
| 含 ASR2-LLM 进程内 | 本机不行 | 8B+ 参数 |

- 实测时用 `torch.cuda.max_memory_allocated()` 记峰值，填进 `vram_mb` 和模型卡的 `min_vram_gb`。
- 控制台怎么用这个数（展示、发布校验）见第 13 节。
- STT 与 TTS 的推理不会同时发生（说完才识别，识别完才合成），但显存是常驻的，不能靠错峰省显存。

### 6.9 错误处理与降级

| 情况 | 行为 |
|---|---|
| 模型目录不存在或缺权重 | `setup()` 抛 `ModelWeightsMissingError`，启动失败，日志给出应下载的模型名 |
| 可选依赖未装 | 注册表已把它转成 `pip install "speech-to-speech[<extra>]"` 提示 |
| LLM 后端没配 `base_url` 也没写 `allow_inprocess` | 启动失败，日志说明两种配置方式 |
| 单段转写异常 | 产出 `TranscriptionFailure`，前端结束等待；日志记模型名、段时长、异常 |
| 转写超时（走服务时） | `timeout_s` 到即产出 `TranscriptionFailure` |
| 单句合成异常 | 记日志，跳过该句，继续后面的句子；`EndOfResponse` 仍产出 `AUDIO_RESPONSE_DONE` |
| 服务返回 401/403 | 立即失败并给出"key 无效"的明确日志，不重试 |
| 服务返回 429/5xx | 最多重试 2 次，间隔 0.5 s、1 s；仍失败按上一行处理 |
| 音色参考音频缺失 | 启动即报错（`ref_audio` 为空，走服务除外） |

不做自动切回 SenseVoice 或 Qwen3。换后端走现有的热更新。

### 6.10 与现有事件链的兼容

不需要改动的地方，以及为什么：

- **Realtime / WebSocket 事件**：handler 只产出 `Transcription`、`PartialTranscription`、音频块、`AUDIO_RESPONSE_DONE`，这些都由 `baseHandler` 和 `websocket_router.py` 转成既有事件。
- **WebRTC**：只认 16 kHz int16 音频块，与传输方式无关。
- **打断与过期轮次**：沿用 `BaseSTTHandler.should_process_input` / `should_emit_output` 和 TTS 的 `_is_stale`。整段推理期间用户打断，结果会被过期过滤丢掉，但推理本身不会中断。8B 模型走服务时这段浪费最明显，节流参数就是为此设的。
- **前端**：不感知后端名。能力探测接口若返回语言清单，新后端按 `speech_languages.py` 的声明返回。

### 6.11 依赖

`pyproject.toml` 新增三个 extra：`fireredasr2s`、`fireredtts2`、`fireredtts3`。

- 每个包的版本上界与 `torch==2.11.0` 的兼容性**待实测**。实测前 extra 里只写官方仓库的包名，不写死版本。
- 如果某个包强依赖旧 torch，它只能走服务形态，extra 仍保留并在文档里注明"仅用于独立服务镜像"。
- 不改动核心依赖的任何版本号。

## 7. 测试与验收

**单元测试（模型全部用假对象，不加载权重）**

- 注册表：五个后端名在各自的 registry 里；`spec.normalize(spec.config_type())` 用默认值可构造；导入注册表不导入任何后端模块；模型卡挂在 `models/builtin.py`，spec 自带的 `models` 仍是空；总数断言更新为 41。
- 配置：`resolve_config` 对每个新后端跑一遍；`{env: X}` 解析；路径字段相对 YAML 目录展开；新后端的参数里没有 `*_api_key` 字段，配置里写它会被拒绝。
- STT handler：`progressive` 产出 `PartialTranscription`，`final` 产出 `Transcription`；语言映射；节流生效；异常产出 `TranscriptionFailure`；超时；LID 有/无两条路径；LLM 的 `allow_inprocess` 守卫；`base_url` 非空且 key 缺失时报错。
- TTS handler：原生采样率到 16 kHz 的重采样正确（用已知正弦波验证频率）；512 块切分与尾巴补齐；`EndOfResponse` 产出 `AUDIO_RESPONSE_DONE`；过期轮次被丢弃；音色覆盖优先级；参考音频缺失报错；会话覆盖传预设音色名时忽略并告警。
- 音色库：三个后端能建 `clone` 音色；`backends()` 接口列出它们；跨字段规则。
- REST：`/v1/audio/transcriptions` 与 `/v1/audio/speech` 对新后端的假 handler 返回正确格式。

**集成验收（本机，只对跑得起来的后端）**

| 指标 | 通过线 | 测法 |
|---|---|---|
| 转写准确率 | 中文业务音频 30 条，CER 不高于 SenseVoice 在同一批音频上的 CER | 同一批音频两个后端各跑一遍，人工核对 |
| 最终段转写耗时 | AED 进程内，5 s 音频 P95 ≤ 600 ms | 日志里的 STT 耗时 |
| 首音延迟 | 任一 FireRed TTS，首句 ≤ 2.5 s | 现有 TTFA 指标 |
| 显存峰值 | 记录并写入 `vram_mb` | `torch.cuda.max_memory_allocated()` |
| 稳定性 | 50 轮对话无崩溃、无内存单调增长 | 连续对话脚本 |
| 端到端 | 语音问 → 正确转写 → 回复 → 可听懂音频，打断可用 | 人工 + `scripts/e2e_realtime_test.py` |

**不跑的**：S2S 音频评测（Big Bench Audio）不在本期范围，因为 LLM 提示词和 VAD 没动。

## 8. 待实测确认清单与验证计划

按阻塞程度排序。每项给出怎么测。

| # | 待确认 | 怎么测 | 影响 |
|---|---|---|---|
| 1 | `fireredasr2s` 能否在 torch 2.11 + Python 3.12 下安装并加载 AED | 独立 venv 安装，加载模型跑一条音频 | 决定 AED 走进程内还是服务 |
| 2 | `fireredtts3` 同上 | 同上 | 决定 TTS3 两个后端的形态 |
| 3 | `fireredtts2` 在 torch 2.11 下能否运行（官方钉 2.7.1） | 独立 venv | 决定 TTS-2 能否进程内 |
| 4 | AED、TTS3 的显存峰值 | 单独加载，跑 10 s 音频，记峰值 | 填 `vram_mb`；决定本机组合 |
| 5 | TTS3 是否支持流式输出；原生采样率 | 看 `generate()` 返回的 `sr`；读源码找流式接口 | 决定合成流程与重采样比 |
| 6 | Base 与 Instruct 是否同一份权重 | 看两个类加载同一目录是否报错 | 决定模型目录是一个还是两个 |
| 7 | ASR2 输出是否自带标点 | 跑 10 条音频看输出 | 决定是否必须配 Punc |
| 8 | LID、Punc 的包位置与 API | 读 `fireredasr2s` 源码 | 决定 LID/Punc 参数怎么写 |
| 9 | ASR2 的语种参数形式与语种代码 | 读 `FireRedAsr2Config` | 填语言清单与映射表 |
| 10 | AED 的 RTF 本机实测 | 30 条音频计时 | 对照验收线 |
| 11 | TTS3 Instruct 声音设计的耗时与稳定性 | 生成 5 个音色，人工听 | 决定声音设计流程是否可用 |
| 12 | vLLM 的 FireRedASR2-LLM 接口字段 | 有 24 GB 以上显卡的机器上起服务，发一条请求 | 决定 LLM handler 的 HTTP 细节 |
| 13 | AED `use_half=true` 是否可行 | 对比半精度与全精度的 CER | 决定默认值 |
| 14 | TTS-2 不传参考音频时的随机音色是否可接受 | 不传参考合成 5 次 | 只影响文档说明 |
| 15 | 16 kHz 参考音频与原生采样率参考音频的克隆质量差距 | 同一段录音存两个采样率各合成 5 句，人工盲听 | 第 13 节问题二的依据 |

**验证顺序**：先做 1~6（一个下午的独立 spike，不进主线代码），结果回来后把本文档的"待实测"逐条落实，再开始实现。

**没有验证机器的后端**：`firered-asr2-llm` 与 `firered-tts2` 本机验证不了完整链路。它们按设计实现、单元测试全覆盖，验收栏标"未在本机验证，需 ≥ 24 GB 显卡机器"。

## 9. 风险

| 风险 | 应对 |
|---|---|
| 依赖与核心 torch 冲突，且连服务形态也难部署 | 该后端保留登记，`capabilities` 标"需独立服务"，文档写清限制 |
| AED 在本机的延迟远高于官方 RTF | 验收线不过就不写进推荐配置；SenseVoice 仍是默认 |
| TTS3 不支持流式，首音延迟超过 2.5 s | 靠"每句单独合成"压首音；仍不够则只用于 REST 合成端点，不进对话链路 |

**2026-11-29 验收实测回填**（详见 `.superpowers/sdd/2026-11-29-firered-plan/acceptance.md`）：

- AED：短轮对话 stt≈0.77s 可用，但 6s/33 字语音中位 2.64s（beam 1，RTF≈0.44），未达
  ≤600 ms 验收线——自回归解码步数随文本长度线性涨。维持"SenseVoice 默认、AED 备选短轮"结论。
- TTS3：音质合格（ASR 回灌逐字命中）但 RTF≈11（2.72s 音频 29s+），不满足实时对话；
  bf16 稳态 5.9 GB、峰值近整卡。只适合离线/研究用途，不进对话链路（上面第 3 行的兜底生效）。
- 权重与精度工程坑已全部解决在适配层：FA2→sdpa 降级、bf16 权重转换（官方只 autocast
  不转权重，fp32 12.26 GB 进不了 12GB 卡）、`generate()`（Base）与语言 tag 映射。
| 两个 TTS 的"克隆仅限学术研究"声明 | 写进模型卡和控制台的能力说明；商业部署是否可用由法务判断，不在本设计内决定 |
| 换掉 SenseVoice 后进程内情感服务失效 | 在配置注释和文档里写明；需要情感时保留 SenseVoice 或走 `embedded_ser` |
| 五个新后端让注册表测试与文档的硬编码多处失效 | 实现时集中更新，列为一个独立任务 |
| 8B 模型在服务形态下每个渐进窗口都调用，打满服务 | 节流参数默认开启 |
| 控制台发布校验仍按固定 4.6 GB 估，选了 9 GB 的 TTS-2 也放行 | 见第 13 节问题一；用户定范围前，在文档里写明这条校验对这些后端不准 |
| FireRedTTS3 适配层把 `flash_attention_2` 降级为 sdpa 的 monkeypatch 是进程级全局修改（仅当 flash-attn 不可用时触发） | 加载 FireRedTTS3 的进程不得依赖 flash_attention_2；同进程 Qwen3 系后端会使用 sdpa，需在实际部署组合里复核 |

## 10. 分阶段落地

| 阶段 | 内容 | 产出 |
|---|---|---|
| 0 | 第 8 节 1~6 项与第 15 项的 spike | 每项的实测结论；本文档更新 |
| 1 | STT：`firered-asr2-aed` 进程内 handler、注册、配置、语言、单元测试 | 本机可跑；CER 与延迟对照报告 |
| 2 | TTS：`firered-tts3`（Base）handler、注册、音色库三处绑定、REST 适配 | 本机可跑；TTFA 与显存报告 |
| 3 | Instruct：`firered-tts3-instruct` 后端、声音设计内部接口、控制台"生成并存为音色" | 可用描述造音色 |
| 4 | ASR2S 模块：LID、Punc 接入两个 ASR 后端 | `language: auto` 可用 |
| 5 | 识别服务：`firered-asr2-llm` 走 OpenAI 兼容端点；`base_url` / `api_key_env` / 重试 / 超时 | 单元测试全覆盖；标"未在本机验证" |
| 6 | `firered-tts2` 后端（按实测结果决定进程内或服务；服务形态是远端 pipeline 进程） | 同上 |
| 7 | 收尾：`vram_mb` 与模型卡填值、参数目录与组合矩阵文档、控制台能力说明 | 目录完整 |

阶段 1 和 2 是用户真正能立刻用上的部分，优先。阶段 5、6 可以并行，也可以在有验证机器后再做。

## 11. 我拍板的点

- FireRedASR2S 不单独占后端名，以 LID、Punc 两个可选模块挂在 ASR 后端下。
- 两个 TTS3 共用一个 handler 模块，两个后端名。
- 后端名里 `base_url` 为空就是进程内，不为空就是服务；控制台不区分形态。
- 不做每会话的音色 id 解析。换音色沿用现有的 profile 级机制；handler 的会话覆盖只认音频路径。
- TTS 的服务形态是"远端起一个 pipeline 进程"，不另造协议；参考音频在远端 profile 里。
- 识别服务用官方 vLLM 方案。
- LLM 后端 `base_url` 为空时要有 `allow_inprocess: true` 才加载；key 只在走服务时校验。
- 声音设计只在控制台离线用，结果存为参考音频；不在每次合成时重新设计。
- Instruct 的语义编辑和声学编辑不接。
- 不做自动失败回退。
- `vram_mb` 实测前留空，不填估算值。
- 模型卡放 `models/builtin.py`，不内联在 `BackendSpec` 里。
- 两个装不下的后端照常实现并做单元测试，验收栏注明未在本机验证。

## 12. 留给实现者

- handler 内部的代码组织、线程与锁的细节。
- 声音设计内部接口的具体路径与请求体，参照现有内部接口的风格。
- LID 与 Punc 的调用在 handler 里的具体位置（实测后定）。
- 单元测试的假对象怎么构造。
- 重采样用 `soxr.ResampleStream` 还是 `resample_poly`（流式的用前者）。
- 音色库后端键的确切写法（对齐参数目录）。
- 文档里各后端说明的措辞。

## 13. 两个范围问题（2026-11-29 用户已确认）

**决定一：显存门槛做到"展示门槛"这一档。** 实测值填进 `vram_mb` 和模型卡的 `min_vram_gb`；选后端的地方显示"需要约 N GB 显存"，实测前显示"待实测"。发布校验保持现状（固定 4.6 GB），不在本期改动；文档里写明这条校验对 FireRed 后端不准。

**落点待定（2026-11-29 写实施计划时发现）**：侦察证实控制台没有"选识别/合成后端"的界面，"选后端的地方显示"没有现成落点。可行的落点有三个：参数页的后端分组菜单、音色库的合成后端下拉、只写进文档不改界面。等用户选定后，展示部分另立一个小任务；数据部分（填 `vram_mb` 与模型卡）不受影响，已在实施计划里。

**决定二：参考音频先统一存 16 kHz。** 不改音色库的上传校验和裁剪逻辑。阶段 0 做第 8 节第 15 项的对比实测；听得出差距时，再立一项把音色库放宽到原生采样率。

下面保留当时给出的选项，作为记录。

**问题一：显存门槛在控制台里做到哪一步。** 现状是控制台完全不读 `vram_mb`，发布校验按每条流水线固定 4.6 GB 估。

- **只填数据**。`vram_mb` 和模型卡填上实测值，控制台界面不改。最省事；但选后端时看不到门槛，发布校验对 9 GB 的 TTS-2 照样放行。
- **展示门槛**。在前一项基础上，选后端的地方显示"需要约 N GB 显存"，实测前显示"待实测"。要改控制台前端和一处接口。
- **展示并参与发布校验**。再把发布校验从固定 4.6 GB 改成按所选后端求和。最准确，但动的是现有发布流程，别的后端也会受影响，需要单独回归。

**问题二：参考音频按什么采样率存。** 现状是控制台音色库只收 16 kHz，裁剪也按 16 kHz 算帧；Instruct 声音设计生成的音频是原生采样率（TTS-2 是 24 kHz，TTS3 待实测）。

- **统一存 16 kHz**。不改控制台校验，和现有音色一致。代价是所有 FireRed 音色（包括声音设计的结果）都先被降采样再当参考，克隆质量可能受影响，差距多大要靠第 8 节第 15 项实测。
- **允许存原生采样率**。放宽上传校验（≥ 16 kHz、单声道 PCM16），裁剪按实际采样率算帧。克隆质量不损失。代价是音色库的存储和裁剪逻辑要改，现有依赖 16 kHz 的功能（比如声纹向量计算）要确认不受影响。
