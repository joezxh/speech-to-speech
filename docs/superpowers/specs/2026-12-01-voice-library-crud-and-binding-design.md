# 音色库全功能维护模块 — 设计文档

- 日期：2026-12-01
- 状态：待批准
- 范围：`speech-to-speech-src`（console 前端 / console 后端 / 运行时 `speech_to_speech` 包）
- 关联前端入口：[VoicesView.vue](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/VoicesView.vue)

## 1. 意图与动机

控制台已有音色库的「创建 / 列表 / 详情 / 复制 / 删除 / 试听」，但缺**编辑**，且音色到 pipeline 的绑定机制是**隐式且三处硬编码**的：

- 运行时：各 TTS 的 `arguments_classes/*_tts_arguments.py` 真实参数字段；
- console 后端：[bas_voice_service.BINDINGS / BACKEND_FIELDS](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/bas_voice_service.py#L31-L72)；
- 前端：[voice-refs.BINDINGS](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/utils/voice-refs.ts#L14-L29)（注释明写「与后端逐字相同，两边各自算一遍」）。

新增一个 TTS 模型要改三处，极易漂移；运行时注册 [BackendCapabilities](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/backend_registry.py#L86-L92) 完全不声明音色能力。

本模块目标：补齐音色库 CRUD 的编辑缺口；把音色→pipeline 模型的兼容性地图收敛为**运行时注册单一真源**；提供标准化客户端接口（含按会话语义在 `POST /v1/realtime/calls` 建连后指定声纹）；全程与现有 `VoicesView.vue` 交互逻辑和数据结构兼容。

## 2. 目标 / 非目标 / 反目标

**目标**
1. 完整 CRUD：新增 `PATCH /voices/{id}`（元数据编辑 + 可选重传音频重算预计算，原子交换 + live 生效），前端 `VoicesView` 接入编辑入口。
2. 运行时 `BackendSpec` 扩展音色能力声明；console `/voices/backends` 由注册表派生（经标签桥接）；前端 `voice-refs` 不再硬编码 BINDINGS，改消费接口。
3. 绑定逻辑：`POST /voices/{id}/bind` 给定音色 + 目标后端，返回**配置补丁**（写草稿用）与**会话声纹参数**（`session.update` 用），并做兼容性校验。
4. 客户端可在全双工会话中按次指定声纹并被 pipeline 使用：先调 bind 解析，再在 calls 建连后通过 `session.update` 下发（console 代理保持 SDP 透传，不改握手）。
5. 功能测试覆盖不同 pipeline / 模型组合下的音色加载与使用。

**非目标**
- 不重做 `ParamsView` / `VoicePicker` 的草稿绑定流（保留，仅让其数据源改为接口派生）。
- 不改动 WebRTC SDP 握手本身；不在 console 代理层解析/改写 SDP。
- 不改 `livekit-worker` 部署目录（仅消费 `speech_to_speech` 包，无独立代码）。
- 不新增数据库表（编辑所需列已存在；绑定无状态，不落库）。
- 不为 per-session 扩展 pipeline handler 以支持 spk/rvq/instruct（见 §6.4，per-session 走 handler 已消费的 `audio.output.voice`）。
- 不把运行时的 openai 家族拆成两个独立 backend（`openai` 官方 API 与 `openai_compatible` 兼容端点在运行时由同一 `OpenAICompatibleTTSHandler` + `openai_tts_` 前缀服务，靠 `base_url` 区分部署目标；本模块只做标签桥接，不动运行时注册结构）。

**反目标**
- 不引入第四份兼容性硬编码副本（含 `B4_BACKENDS`，一并消除）。
- 不破坏现有 `VoicesView` 已有的筛选 / 创建 / 试听 / 复制 / 删除交互与字段契约。
- 不让运行时注册的能力声明与真实 handler 行为脱节（声明必须能被 handler 实际消费）。
- 不在重算窗口期让正在 clone 的会话读到半成品文件。

## 3. 约束

- 前端数据契约 [voice-library.ts](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/types/voice-library.ts) 的 `VoiceRow` 字段保持向后兼容（新增字段一律可选）。
- console 后端已依赖 `speech_to_speech` 包（[bas_voice_precompute.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/bas_voice_precompute.py) 等在用），可直接 import `backend_registry` / `model_registry`；import 走 lazy + 模块级缓存（见 §8.2）。
- 现有引用计数删除保护（`/voices/{id}/` marker 扫描 `PipeDraft` / `CfgVersion`）保持不变。
- 预计算路径（`bas_voice_precompute.run` → 写 `spk.npy` / `rvq.npy`）复用，不重写。
- 现有数据中 `backend='openai_compatible'` 的音色行**不做迁移、不改值**（见 §6.2 标签桥接）。

## 4. 调研结论：模型 / pipeline 音色参数兼容性边界

运行时 pipeline：`VAD → STT → LLM → TTS`（[s2s_pipeline._build_handlers](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/s2s_pipeline.py#L433-L459)）。TTS 由 `create_backend_handler(tts_backend, tts_context)` 创建，音色参数经 `tts_context`（启动/静态配置）或 `RuntimeConfig.session`（会话覆盖）进入 handler。

已验证各 TTS 对音色参数的支持（handler 源码核对）：

| backend（console 标签） | builtin (speaker/voice) | clone ref_audio | clone precompute (spk/rvq) | design (instruct) | 关键约束 |
|---|---|---|---|---|---|
| `qwen3` | ✅ `qwen3_tts_speaker` | ✅ `qwen3_tts_ref_audio` | ✅ `qwen3_tts_ref_spk`/`_ref_rvq`/`_ref_text` | ✅ `qwen3_tts_instruct` | ref_audio 与 ref_spk 互斥；ref_rvq 依赖 ref_spk+ref_text；ggml 后端无 spk/rvq 入口，clone 退回 ref_audio |
| `openai_compatible` | ✅ `openai_tts_voice` | — | — | ✅ `openai_tts_instructions`/`_task_type` | 无克隆；运行时注册名 `openai`（见 §6.2 桥接） |
| `kokoro` | ✅ `kokoro_voice` + `kokoro_lang_code` | — | — | — | 仅内置音色 |
| `firered-tts3` | ❌ 无内置 | ✅ `firered_tts3_ref_audio` + `_ref_text` | — | — | ref_audio 必填，缺失抛 `ModelWeightsMissingError` |
| `voxcpm` | — | ✅ ref_audio + prompt_text | — | 部分 | 未进 console 目录（原 `B4_BACKENDS`），由注册表派生为 `catalogued:false` |

**会话层声纹消费（关键边界）**：各 TTS handler 的 session override 目前**只消费 `audio.output.voice` 一个字符串**——qwen3/firered 会把它当内置音色名，若可解析为音频文件路径则当 `ref_audio`；openai/kokoro 只当内置音色名。**spk/rvq/refText/instruct 只在 handler 构造（启动配置）时生效，会话层不读。** 因此 per-session 声纹的可用形态是：内置音色名，或 ref_audio 文件路径（clone 退化为此）。

`calls` 链路：[realtime.py `POST /v1/realtime/calls`](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/routers/realtime.py#L358-L370) 请求体是**原始 SDP**（`Content-Type: application/sdp`），经 [calls_service](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/calls_service.py#L90-L184) 选台后**原样转发**，console 不解析声纹。会话参数须在**建连后**通过 WebRTC 数据通道的 `session.update` 事件下发，pipeline 侧 [apply_session_update](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/api/openai_realtime/runtime_config.py#L171-L185) deep-merge 进 `RuntimeConfig.session`。

## 5. 方案选型（用户已确认推荐项）

### 5.1 绑定落点 — 选「显式化现有机制 + 单一真源」
- **A（选）**：保留草稿补丁绑定流；新增 `POST /voices/{id}/bind` 返回适配补丁 + 会话参数；兼容性地图由运行时注册表派生，前端不再硬编码。
- B（弃）：在 VoicesView 新增直接下发到机器的绑定 UI。耦合运行时下发热更新通道，范围大、风险高，且与现有草稿发布流重复。
- C（弃）：仅补 Edit、不动绑定与注册。不满足需求 2/3。

### 5.2 编辑范围 — 选「元数据 + 可选重传音频重算」，live 生效 + 原子交换
- **A（选）**：`PATCH` 可改 `name/refText/instruct/retentionDays/language`；传入新 `audio` 则重算后**原子替换**文件（路径不变，marker 不变），已发布版本随音色编辑 live 生效。
- B（弃）：仅元数据。换音频要删重建，体验差。
- 已发布版本语义（builder check Q3）：选 **live 生效**，用「计算到临时文件 → 原子 rename」消除重算窗口期读半成品的问题；接受已发布版本指向的文件内容会随编辑改变，并在 UI/文档注明。不阻塞、不 copy-on-write。

### 5.3 能力真源层级 — 选「BackendSpec.capabilities 扩展」
- **A（选）**：在 `BackendCapabilities` 加音色能力字段，每个 `TTS_BACKENDS` 注册项声明；console `/voices/backends` 由注册表派生。与现有 `BackendSpec` 结构一致，粒度匹配 console 的 backend 级目录。
- B（弃）：`ModelCard` 级声明。更细但改动面大，暂无同 backend 多模型能力分化的刚需。

### 5.4 命名归一化（builder check Q1）— 选「标签桥接，不动数据」
- 运行时 registry backend 名是 `openai`，console 目录/DB/代码用 `openai_compatible`（且两者概念上确为不同部署目标：官方 API vs 兼容端点，运行时由同一 handler + `base_url` 服务）。
- **A（选）**：在 console 的 registry-bridge 层加一张**标签映射表** `openai ↔ openai_compatible`，仅用于把 registry 声明查到 console 标签上；现有数据不改值、不迁移。这是命名 reconcile，不是把两个产品等同。若将来运行时拆成两个独立 backend，桥接表是唯一改点。
- B/C（弃）：全量重命名一边（数据迁移 / 改运行时包），爆炸半径大、风险高。

### 5.5 per-session 声纹范围（builder check Q2）— 选「builtin + ref_audio 路径」
- **A（选）**：`bind?target=session` 返回 `{audio.output.voice: 内置音色名 或 /app/data/voices/<id>/ref.wav}`，客户端 calls 建连后发 `session.update` 下发。不改 pipeline handler，低风险，满足「指定声纹并使用」。clone 音色在会话层退化为 ref_audio 路径（qwen3/firered handler 已能把 voice 解析为路径）。
- B（弃）：扩展 SessionRequest + 各 handler session override 以支持 spk/rvq/instruct。范围大、触 pipeline 核心，列为后续增强，不在本模块。
- C（弃）：不做 per-session。与用户「calls 可指定声纹」诉求不符。

## 6. 详细设计

### 6.1 运行时：扩展音色能力声明（单一真源）

文件：[backend_registry.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/backend_registry.py)

给 `BackendCapabilities` 新增字段（默认空/安全值，不影响现有非 TTS 后端）：

```python
@dataclass(frozen=True)
class VoiceCapability:
    """A TTS backend's declared voice support (capability ceiling)."""
    supported_sources: tuple[str, ...] = ()          # 'builtin' / 'clone' / 'design'
    bindings: dict[str, dict[str, str]] = field(default_factory=dict)  # source → {role: param_field}
    supports_precompute: bool = False                 # 能力上限：能否产出/消费 spk/rvq
    clear_speaker_on_clone: str | None = None         # 切到 clone 时需置空的内置 speaker 字段
    notes: str = ""

class BackendCapabilities:
    ...
    voice: VoiceCapability = field(default_factory=VoiceCapability)
```

在 [TTS_BACKENDS](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/backend_registry.py#L615-L835) 的各注册项 `capabilities=BackendCapabilities(voice=VoiceCapability(...))` 中按 §4 表声明（`openai` 项的 `notes` 注明「console 标签 openai_compatible」）。新增暴露函数：

```python
def voice_capabilities() -> dict[str, VoiceCapability]:
    """{backend_name: capability} for all registered TTS backends. Cached after first build."""
```

**`supports_precompute` 的语义（builder check Q4）**：注册表声明**能力上限**（qwen3=True，firered/kokoro/openai=False）；console 侧实际是否走预计算仍由现有的动态 `needs_precompute(source, backend)`（读机器目录 yaml 判断 ggml）决定——`bind` 的 clone-ready 判定 = `registry.supports_precompute AND not 本机 ggml`。即 registry 管「能不能」，console 管「这台机器实际要不要」，动态部分 registry 不表达。

**Builder 待定**：`voxcpm` 的 `bindings` 精确字段需读 `voxcpm_tts_handler` 确认后声明（§8.1）。

### 6.2 console 后端：`/voices/backends` 由注册表派生 + 标签桥接

文件：[bas_voice_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/bas_voice_service.py)

`backends()` 改为：
1. `caps = speech_to_speech.backend_registry.voice_capabilities()`（lazy import + 进程内缓存）。
2. 经**标签桥接** `REGISTRY_TO_CONSOLE = {"openai": "openai_compatible", ...}` 把 registry backend 名映射到 console 标签（反向同样可查）。
3. 与 `catalog_service.load()` 的 present TTS backend 求交集 → `catalogued: true`；registry 有声明但目录未 present 的 → `catalogued: false`（**替代原硬编码 `B4_BACKENDS`**，消除漂移源）。
4. 生成与现有 `VoiceBackend` 同形响应（`backend/stage/catalogued/sources/fields/notes`）。

**删除**模块级硬编码 `BINDINGS` / `BACKEND_FIELDS` / `PATCH_COMPATIBLE` / `B4_BACKENDS`，改为从注册表读（经标签映射取 console 标签对应的 registry 声明）：
- `bindings(source, backend)` → `caps[console_to_registry(backend)].bindings.get(source)`
- `BACKEND_FIELDS` → 聚合该 backend 所有 source 的 role→field
- 兼容性校验（`create` 里的 backend/source 校验）用注册表，不再白名单。

`/voices/backends` 响应形状不变 → 前端无需改消费结构，只需把本地 `voice-refs.BINDINGS` 换成调接口缓存。

### 6.3 绑定端点：`POST /voices/{id}/bind`

新增路由（[bas_voices.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/routers/bas_voices.py)）：

```
POST /api/v1/voices/{id}/bind
body: { "backend": "qwen3", "target": "draft" | "session", "cacheDir": "/app/data/voices" }
→ 200 {
    "voiceId": "...", "backend": "qwen3", "source": "clone",
    "compatible": true,
    "configPatch": { ... },     // target=draft：写机器草稿的补丁（同 voice-refs.bindPatch 形状）
    "sessionParams": { ... },   // target=session：session.update 下发的声纹参数
    "reason": null | "unsupported_source" | "not_ready" | "no_session_voice"
  }
```

服务层 `bas_voice_service.bind(voice_id, backend, target, cache_dir)`：
1. 取 voice 行；`status != ready` 且 source 非立即可用 → `compatible:false, reason:"not_ready"`。
2. 经标签映射查注册表 `voice_capabilities()[registry_backend]`；`bindings(source) is None` → `compatible:false, reason:"unsupported_source"`。
3. 生成 `configPatch`：复用现有 `bindPatch` 语义（builtin→speaker=name；clone ready→spk/rvq/refText，否则 refAudio/refText 并清 speaker；design→instruct），路径前缀用 `cacheDir`。
4. 生成 `sessionParams`（见 §6.4）：builtin/design→`{audio.output.voice: name}`；clone→`{audio.output.voice: <cacheDir>/<id>/ref.wav}`（会话层只能消费此形态）；若该 backend 的 source 在会话层无可用 voice 形态 → `compatible:false, reason:"no_session_voice"`（例如 firered clone 需要 ref_text，会话层传不了 → 不兼容，提示走草稿绑定）。
5. 不写库、不发指令——纯解析，幂等。

### 6.4 按会话语义：`POST /v1/realtime/calls` 指定声纹

**不**改 console 代理（保持 SDP 透传，body 是 SDP 不能塞 JSON）。客户端流程：
1. 调 `POST /voices/{id}/bind?target=session` 拿到 `sessionParams`（形如 `{"audio": {"output": {"voice": "<name-or-path>"}}}`）；
2. 客户端 `POST /v1/realtime/calls` 完成 SDP 建连；
3. 建连成功后，通过 WebRTC 数据通道发送 `session.update` 事件，payload 含 `sessionParams`；
4. pipeline [apply_session_update](file:///d:/work/qwen-audio-agent/speech-to-speech-src/src/speech_to_speech/api/openai_realtime/runtime_config.py#L171-L185) 合并 `audio.output.voice`，TTS handler 按 §4 边界使用该声纹（内置名 / ref_audio 路径）。

per-session 能力边界（明确写进 API 文档与前端提示）：
- ✅ builtin 音色（所有 backend）：voice = 音色名。
- ✅ design 音色（qwen3/openai）：会话层只取 name 当 voice，instruct/taskType **不**随会话生效（instruct 仍需写进机器草稿）。
- ✅ clone 音色（qwen3/firered）：会话层 voice = ref.wav 路径，handler 现场解析；**不**使用预计算 spk/rvq（会话层不读），等价于 ref_audio 克隆。
- ❌ 若某 source×backend 在会话层无可用形态 → bind 返回 `no_session_voice`，引导用户用草稿绑定（静态生效）。

### 6.5 编辑端点：`PATCH /voices/{id}`

新增路由 + 服务 `bas_voice_service.update(...)`：

- 可改字段：`name`、`refText`、`instruct`、`retentionDays`、`language`（均可选，部分更新）。
- 校验复用 `create` 的规则子集（name 非空/唯一、长度；retention 范围；design 的 instruct 非空）。
- 若传 `audio`（multipart）：
  1. `validate_wav` → `_trim` 写到**临时文件** `{id}/ref.wav.new`；
  2. 若 `needs_precompute`：后台 `_precompute` 把产物写到 `{id}/spk.npy.new` / `rvq.npy.new`（不碰旧文件，旧会话继续读旧文件）；
  3. 全部成功后**原子 rename**：`ref.wav.new→ref.wav`、`spk.npy.new→spk.npy`、`rvq.npy.new→rvq.npy`，再更新 DB 的 `audio_seconds`/`spk_relpath`/`rvq_relpath`/`error_code`，`status` 维持/回到 `ready`（重算期间若需展示进度，状态短暂置 `precomputing` 但旧文件仍可读）；
  4. 失败：删临时文件，保留旧文件与旧状态，返回错误。
- 路径不变（`/voices/{id}/...` marker 不变）→ 引用计数不受影响、草稿补丁不需重写；已发布版本 live 生效（文件内容被替换，§5.2 已确认）。
- `consent`：沿用创建时的 `consent_ack_at`，不强制重勾（builder check Q4 已决）。
- 响应：`ok(row_payload(db, row, detail=True))`（同 GET 详情形状）。

**无需数据库迁移**：所有可编辑列已在 `bas_voice` 表存在（[bas_voice.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/bas_voice.py)）。

### 6.6 前端

文件：[api/voices.ts](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/api/voices.ts)、[stores/voices.ts](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/stores/voices.ts)、[types/voice-library.ts](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/types/voice-library.ts)、[utils/voice-refs.ts](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/utils/voice-refs.ts)、新增 `VoiceEditDialog.vue`、改 [VoicesView.vue](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/VoicesView.vue) 与 [VoiceLibraryTable.vue](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/VoiceLibraryTable.vue)。

1. `api/voices.ts`：加 `updateVoice(id, form)`（multipart，同 create 子集）、`bindVoice(id, {backend, target, cacheDir})`。
2. `types`：加 `UpdateVoiceForm`（`CreateVoiceForm` 的可编辑子集，`audio?` 可选）；`VoiceBindResult`。
3. `stores/voices.ts`：加 `update` action（成功后 `refreshOne`/重载），保持现有 `loading/saving/error` 语义。
4. `voice-refs.ts`：**移除硬编码 `BINDINGS`/`SLOTS`/`PATCH_COMPATIBLE`**，改为模块级缓存 `listVoiceBackends()` 的结果（首次调用时拉取，失败回退空）；`bindings/source/selectable/voiceSlot` 从缓存派生。保留 `bindPatch`/`conflicts`/`voiceIdIn`（纯函数，字段从传入的 `fields` 取）。`ParamsView`/`VoicePicker` 现有调用零改动。
5. `VoiceLibraryTable`：操作列加「编辑」按钮，emit `edit`。
6. `VoicesView`：加 `edit(row)` → 打开 `VoiceEditDialog`（表单预填详情，含重传音频入口 + 「重传后已发布版本将随之变更」提示；保存调 `store.update`）。交互与现有 `VoiceCreateDialog` 同构，复用 `VoiceBackend`/`VoiceSource` 类型，**不破坏现有筛选/创建/试听/复制/删除**。
7. i18n：补 `voices.list.edit` / `voices.edit.*` 文案（zh-CN + en-US）。

### 6.7 兼容性保障

- `VoiceRow` 只增可选字段。
- `/voices/backends` 响应字段不变。
- 前端 `voice-refs` 导出函数签名不变，仅内部数据源切换 → `ParamsView`/`VoicePicker` 零改动。
- 现有 `backend='openai_compatible'` 数据行不改值；标签桥接对其透明。

## 7. 测试计划

- **后端单元**（`console/backend/tests/unit/test_voice_service.py`）：`update` 元数据部分更新、重传音频原子交换（旧文件在重算期间仍可读、失败回滚）、name 唯一/长度校验、`bind` 各 source×backend 的兼容/不兼容分支（含 `no_session_voice`）、`backends()` 从注册表派生 + 标签桥接（mock `voice_capabilities`）、`B4_BACKENDS` 已移除。
- **后端集成**（`console/backend/tests/integration/test_voices.py`）：`PATCH` 200、改后 `GET` 详情一致、传 audio 后临时文件不污染旧文件、成功后路径不变；`POST /bind` 返回结构正确。
- **运行时**（`tests/test_backend_registry.py`）：各 TTS_BACKEND 的 `capabilities.voice` 声明与 `arguments_classes` 字段对得上（声明的 field 在对应 config_type 里存在）；`voice_capabilities()` 导出完整；标签桥接覆盖 openai。
- **pipeline 兼容性**（新增 `tests/test_voice_binding_compat.py`，无需 GPU，用 mock handler）：对 qwen3/openai_compatible/kokoro/firered 逐一验证 bind 产出的 `sessionParams` 能被对应 handler 的 session override 接受（`audio.output.voice` 字段存在、解析为内置名或路径），`configPatch` 能被 handler `setup` 接受（字段名存在、互斥规则成立）。
- **前端单元**：`voice-refs.spec.ts` 改为消费 mock 后端接口；新增 store `update` 测试；`VoiceEditDialog` 浅渲染测试。
- 不跑真实 TTS 推理（无 GPU）；兼容性以字段契约 + handler 校验逻辑为准。

## 8. 留给实现阶段的待定项

1. `voxcpm` 的 `VoiceCapability.bindings` 精确字段——实现时读 `voxcpm_tts_handler` 核对后声明。
2. console 进程 import `speech_to_speech.backend_registry` 的开销——走 lazy import + 模块级缓存（注册表构建后静态），首次 `/voices/backends` 请求触发，避免拖慢启动。
3. 原子 rename 在 Windows 上的行为——确认 `os.replace` 对正在被读的文件是否安全（Windows 下若文件被占用可能失败，需 fallback：失败则保留旧文件、回滚状态、返回错误，不抛半成品）。
4. `bind` 的 `cacheDir` 默认值——与现有 `voice-refs.ts` 的 `/app/data/voices` 对齐，允许调用方覆盖（不同部署挂载点不同）。
