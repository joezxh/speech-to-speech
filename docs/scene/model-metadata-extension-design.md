# 模型元数据维度扩展设计（音色 / 情感 / 语言 / 方言 / 语速）

> 版本日期：2026-12-17  
> 目标：在现有 Console 数据模型、接口、模板、参数配置、预览与能力说明全链路中，统一引入模型级核心能力元数据，消除“模型能力靠前端猜测/后端参数零散判断”的问题。  
> 适用文档：本文件是本次扩展的**主设计**；对已有设计文档的增量调整见第 9 节“跨文档调整清单”。  
> 关联文档：[数据模型总索引](./console-data-model-relations-index.md)、[元数据关系](./metadata-relations.md)、[模板数据关系](./template-data-relations.md)、[集群层级链路](./cluster-pipeline-parameter-chain.md)、[引擎对照评估](./console-engine-modeling-assessment.md)、[优化方案](./console-optimization-proposals.md)、[Console 架构设计](./console-architecture-design.md)。

## 1. 设计目标与原则

### 1.1 新增的核心能力维度

在 `mdl_card`（模型卡）上新增 5 个一等能力维度：

| 维度 | 字段 | 适用模型 | 解决的问题 |
|---|---|---|---|
| 音色 | `voice_capabilities` | TTS（语音合成/克隆/自定义音色） | 哪些音色可选、默认音色、是否支持克隆/自定义 |
| 情感控制 | `emotion_capabilities` | TTS（部分 LLM 可扩展） | 是否支持情感、支持哪些情感、模式与强度范围 |
| 语言 | `language_capabilities` | STT / TTS / LLM（按需） | 支持语言列表、默认语言、是否自动检测 |
| 方言 | `dialect_capabilities` | STT / TTS（按需） | 支持方言、方言所属语言、默认方言 |
| 语速 | `speed_capabilities` | TTS | 是否支持调速、范围/步长/默认值、对应参数 key |

### 1.2 设计原则

1. **模型声明能力，参数目录声明参数**：`mdl_card` 声明“模型支持什么”，`meta_catalog_entry` 声明“参数怎么配”；前端与校验服务合并两者，不在 UI 硬编码。
2. **默认值有优先级**：用户草稿值 > 模型能力默认值 > 参数目录默认值 > backend schema 默认值；任何一层缺失时继续向下回退。
3. **能力与参数双向校验**：参数值必须被模型能力允许；模型不支持的能力字段不得写入生效配置（可保留历史值但标记为未生效/需重置）。
4. **组合冲突前置拦截**：保存/预览/下发前统一调用能力校验器，禁止出现互斥组合；错误必须给出可执行的修复建议。
5. **全链路同源**：模型选择、参数面板、预览、模板绑定、能力说明、API 响应都读取同一份能力元数据；模板/绑定保存能力快照以检测漂移。
6. **向后兼容**：新字段均可空/带默认，旧模型无能力声明时进入“未声明能力”降级模式，仅按 backend schema 校验，不阻塞现有部署。

## 2. 数据模型设计

### 2.1 `mdl_card` 新增字段

| 字段 | 类型 | 可空 | 默认值 | 取值范围/约束 | 说明 |
|---|---|---|---|---|---|
| `metadata_schema_version` | Integer | 否 | `1` | `>= 1` | 能力元数据 schema 版本，当前 `1` |
| `voice_capabilities` | JSON | 否 | `{}` | 见 2.2 | 音色能力 |
| `emotion_capabilities` | JSON | 否 | `{}` | 见 2.2 | 情感控制能力 |
| `language_capabilities` | JSON | 否 | `{}` | 见 2.2 | 语言能力 |
| `dialect_capabilities` | JSON | 否 | `{}` | 见 2.2 | 方言能力 |
| `speed_capabilities` | JSON | 否 | `{}` | 见 2.2 | 语速能力 |
| `capability_source` | String(32) | 否 | `"derived"` | `builtin_seed` / `agent_report` / `manual` / `derived` | 能力元数据来源；agent 上报不覆盖 `manual` |
| `capability_updated_at` | DateTime(tz) | 是 | NULL | - | 能力元数据最近更新时间 |

> 与现有 `mdl_card` 字段的关系：`kinds` 决定哪些维度可用（非 TTS 的 `voice/emotion/speed` 必须 `supported=false`）；`backend_name` 决定参数 key 的命名空间；`default_load_params` 仍保存模型加载参数，能力默认值不写入 `default_load_params`，避免加载参数与推理参数混淆。

### 2.2 能力 JSON Schema

#### 2.2.1 `voice_capabilities`

```json
{
  "supported": true,
  "modes": ["builtin", "cloned", "custom"],
  "default_mode": "builtin",
  "default_voice_id": "zh_female_01",
  "voice_ids": ["zh_female_01", "zh_male_01"],
  "allow_user_voice": true,
  "preview_required": false,
  "language_defaults": {"zh-CN": "zh_female_01"},
  "dialect_defaults": {"zh-CN:mandarin": "zh_female_01"}
}
```

| 键 | 类型 | 必填 | 取值范围/约束 | 说明 |
|---|---|---|---|---|
| `supported` | bool | 是 | `true/false` | 是否支持音色控制；非 TTS 固定 `false` |
| `modes` | string[] | 是 | 子集 `["builtin","cloned","custom"]`，去重 | 支持的音色来源模式；`supported=false` 时为空数组 |
| `default_mode` | string | 是 | 必须属于 `modes`；`supported=false` 时为 `null` | 默认音色模式 |
| `default_voice_id` | string\|null | 是 | 必须存在于 `voice_ids` 或已注册 `bas_voice.voice_id` | 默认音色；无默认时为 `null` |
| `voice_ids` | string[] | 是 | 最多 200 项，去重；`builtin` 模式为内置音色标识，`cloned/custom` 可为空由用户选择 | 可选音色集合 |
| `allow_user_voice` | bool | 是 | `true/false` | 是否允许选择用户音色库（`bas_voice`）中的自定义/克隆音色 |
| `preview_required` | bool | 否 | 默认 `false` | 克隆/自定义音色是否必须先生成预览确认 |
| `language_defaults` | object | 否 | key 必须是 `language_capabilities.languages`，value 必须是可用音色 | 按语言覆盖默认音色 |
| `dialect_defaults` | object | 否 | key 必须是 `dialect_capabilities.dialects[].code`，value 必须是可用音色 | 按方言覆盖默认音色 |

#### 2.2.2 `emotion_capabilities`

```json
{
  "supported": true,
  "modes": ["preset", "intensity", "reference"],
  "default_mode": "preset",
  "emotions": ["neutral", "happy", "sad", "angry", "excited", "whisper"],
  "default_emotion": "neutral",
  "intensity": {"min": 0.0, "max": 1.0, "step": 0.1, "default": 0.5},
  "param_key": "tts.emotion",
  "intensity_param_key": "tts.emotion_intensity",
  "reference_audio_supported": false
}
```

| 键 | 类型 | 必填 | 取值范围/约束 | 说明 |
|---|---|---|---|---|
| `supported` | bool | 是 | `true/false` | 是否支持情感控制 |
| `modes` | string[] | 是 | 子集 `["preset","intensity","reference"]`；`supported=false` 时 `[]` | 情感控制模式：预设情感 / 情感+强度 / 参考音频情感 |
| `default_mode` | string\|null | 是 | 属于 `modes` 或 `null` | 默认模式 |
| `emotions` | string[] | 是 | 子集 `neutral/happy/sad/angry/surprised/fearful/disgusted/excited/whisper/soft/calm`，去重 | 支持的情感枚举 |
| `default_emotion` | string\|null | 是 | 属于 `emotions` 或 `null` | 默认情感；`supported=false` 为 `null` |
| `intensity` | object\|null | 是 | `min >= 0`、`max <= 1`、`min < max`、`step > 0`、`default` 在范围内且对齐步长 | 强度范围；仅 `intensity` 模式使用 |
| `param_key` | string\|null | 是 | 必须存在于 `meta_catalog_entry`（`stage.name`） | 情感枚举参数 key |
| `intensity_param_key` | string\|null | 是 | 必须存在于参数目录；`intensity` 模式必填 | 情感强度参数 key |
| `reference_audio_supported` | bool | 是 | `true/false` | 是否支持参考音频情感；`reference` 模式必须 `true` |

#### 2.2.3 `language_capabilities`

```json
{
  "supported": true,
  "default_language": "zh-CN",
  "languages": ["zh-CN", "en-US", "ja-JP"],
  "auto_detect": true,
  "code_standard": "BCP-47"
}
```

| 键 | 类型 | 必填 | 取值范围/约束 | 说明 |
|---|---|---|---|---|
| `supported` | bool | 是 | `true/false` | 是否支持语言选择/检测 |
| `default_language` | string\|null | 是 | 必须属于 `languages` 或 `null` | 默认语言 |
| `languages` | string[] | 是 | 1–64 项，去重；匹配 BCP-47 正则 `^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$` | 支持语言列表 |
| `auto_detect` | bool | 是 | `true/false` | 是否支持自动检测；为 `true` 时允许不显式指定语言 |
| `code_standard` | string | 否 | 固定 `"BCP-47"` | 语言代码标准 |

#### 2.2.4 `dialect_capabilities`

```json
{
  "supported": true,
  "default_dialect": "zh-CN:mandarin",
  "dialects": [
    {"code": "zh-CN:mandarin", "label": "普通话", "language": "zh-CN"},
    {"code": "zh-CN:cantonese", "label": "粤语", "language": "zh-CN"}
  ]
}
```

| 键 | 类型 | 必填 | 取值范围/约束 | 说明 |
|---|---|---|---|---|
| `supported` | bool | 是 | `true/false` | 是否支持方言 |
| `default_dialect` | string\|null | 是 | 必须存在于 `dialects[].code` 或 `null` | 默认方言 |
| `dialects` | object[] | 是 | 最多 50 项；`code` 唯一；`label` 1–32 字符 | 方言列表 |
| `dialects[].code` | string | 是 | 格式 `<language>:<variant>`，`language` 必须属于 `language_capabilities.languages` | 方言唯一键 |
| `dialects[].label` | string | 是 | 非空，长度 1–32 | 展示名称 |
| `dialects[].language` | string | 是 | 必须属于 `language_capabilities.languages` | 所属语言 |

#### 2.2.5 `speed_capabilities`

```json
{
  "supported": true,
  "default": 1.0,
  "min": 0.5,
  "max": 2.0,
  "step": 0.05,
  "unit": "x",
  "param_key": "tts.speed",
  "affects_pitch": false
}
```

| 键 | 类型 | 必填 | 取值范围/约束 | 说明 |
|---|---|---|---|---|
| `supported` | bool | 是 | `true/false` | 是否支持语速控制 |
| `default` | number\|null | 是 | 在 `[min,max]` 内且对齐 `step`；`supported=false` 时为 `null` | 默认语速 |
| `min` / `max` | number | 是 | `0.25 <= min < max <= 4.0` | 语速范围（倍速） |
| `step` | number | 是 | `0.01 <= step <= 0.5` | 步长 |
| `unit` | string | 否 | 固定 `"x"` | 单位 |
| `param_key` | string\|null | 是 | 必须存在于参数目录；`supported=true` 时必填 | 语速参数 key |
| `affects_pitch` | bool | 否 | 默认 `false` | 调速是否改变音高；用于预览/能力说明提示 |

### 2.3 `mdl_card_voice`（推荐的可选规范化关联表）

第一阶段可将 `voice_ids` 存在 `mdl_card.voice_capabilities` JSON 中；当需要按音色反查模型、按方言/情感过滤时，增加关联表：

| 字段 | 类型 | 可空 | 约束 | 说明 |
|---|---|---|---|---|
| `id` | Integer | 否 | PK | 自增 |
| `model_id` | String(128) | 否 | FK `mdl_card.model_id`，`CASCADE`；联合唯一 `(model_id, voice_id)` | 模型 |
| `voice_id` | String(128) | 否 | 索引；关联 `bas_voice.voice_id`（若存在） | 音色标识 |
| `mode` | String(16) | 否 | `builtin` / `cloned` / `custom` | 音色来源模式 |
| `is_default` | Boolean | 否 | 默认 `false`；同一模型至多一个默认（由服务校验） | 是否默认音色 |
| `languages` | JSON | 否 | 默认 `[]`；子集于模型语言 | 该音色支持语言 |
| `dialects` | JSON | 否 | 默认 `[]`；子集于模型方言 | 该音色支持方言 |
| `emotion_modes` | JSON | 否 | 默认 `[]`；子集于模型情感模式 | 该音色支持的情感模式 |
| `source` | String(32) | 否 | `builtin_seed` / `agent_report` / `manual` | 来源 |
| `updated_at` | DateTime(tz) | 否 | utcnow | 更新时间 |

> 单一事实源规则：启用该表后，`voice_capabilities.voice_ids/default_voice_id` 由关联表派生或写入时同步；未启用时以 JSON 为准。

### 2.4 `meta_catalog_entry` 新增能力元数据字段

| 字段 | 类型 | 可空 | 默认值 | 取值范围 | 说明 |
|---|---|---|---|---|---|
| `capability_key` | String(32) | 是 | NULL | `voice` / `emotion` / `language` / `dialect` / `speed` / `general` | 参数所属能力维度，用于参数面板分组与模型能力关联 |
| `value_source` | String(32) | 否 | `"static"` | `static` / `choices` / `voice_registry` / `model_metadata` | 取值来源；音色=voice_registry，语言/方言/情感/语速=model_metadata |
| `depends_on` | JSON | 否 | `[]` | 数组元素 `{key, operator: "eq"|"in"|"ne", values: []}` | 字段依赖；如情感强度依赖情感模式 |
| `mutex_group` | String(64) | 是 | NULL | - | 互斥组名；同组参数不可同时生效 |
| `default_policy` | String(32) | 否 | `"model_then_catalog"` | `model_first` / `catalog_first` / `model_only` | 默认值优先级策略 |
| `unit` | String(16) | 是 | NULL | `x` / `ms` / `%` 等 | 单位（语速为 `x`） |
| `step` | Float | 是 | NULL | `> 0` | 数值步长（语速默认 0.05） |
| `ui_group` | String(32) | 是 | NULL | `voice` / `emotion` / `language` / `dialect` / `speed` / `basic` / `advanced` | 参数面板分组 |
| `capability_order` | Integer | 否 | `0` | `>= 0` | 同组内展示顺序 |

### 2.5 绑定与模板扩展字段

| 表 | 新增字段 | 类型 | 默认 | 说明 |
|---|---|---|---|---|
| `pipe_pipeline_model` | `capability_snapshot` | JSON | `{}` | 绑定模型时的能力元数据快照（`metadata_schema_version` + 五维能力），用于模板离线校验/预览一致性 |
| `pipe_pipeline_model` | `model_metadata_version` | Integer | `0` | 绑定时的 `metadata_schema_version`/模型元数据版本，用于检测漂移 |
| `cfg_template.fields_json[]` | `capability_key` | string\|null | NULL | 参数模板字段所属能力维度，便于分类与校验 |
| `mdl_deployment.startup_params` | 不变 | JSON | `{}` | 运行态实际启动参数；读取时按当前模型能力校验并标记不支持项 |

### 2.6 关系图

```mermaid
erDiagram
    mdl_card ||--o{ mdl_card_voice : "model_id -> model_id (FK CASCADE)"
    bas_voice ||..o{ mdl_card_voice : "voice_id 软关联"
    mdl_card ||..o{ pipe_pipeline_model : "model_id FK"
    pipe_pipeline_model ||..o{ mdl_card : "capability_snapshot / model_metadata_version"
    mdl_backend ||..o{ meta_catalog_entry : "stage+backend 软关联"
    meta_catalog_entry ||..o{ mdl_card : "capability_key 软关联能力维度"

    mdl_card {
        int id PK
        string model_id UK
        json kinds
        string backend_name
        int metadata_schema_version
        json voice_capabilities
        json emotion_capabilities
        json language_capabilities
        json dialect_capabilities
        json speed_capabilities
        string capability_source
        datetime capability_updated_at
    }
    mdl_card_voice {
        int id PK
        string model_id FK
        string voice_id
        string mode
        bool is_default
        json languages
        json dialects
        json emotion_modes
    }
    bas_voice {
        string voice_id UK
        string name
        string source
    }
    pipe_pipeline_model {
        int id PK
        int pipeline_id FK
        string block_id
        string model_id
        json params
        json recommended
        json capability_snapshot
        int model_metadata_version
    }
    meta_catalog_entry {
        int id PK
        string stage
        string backend
        string name
        string capability_key
        string value_source
        json depends_on
        string mutex_group
        string default_policy
        string unit
        float step
    }
```

## 3. 能力与参数定义

### 3.1 模型阶段 × 能力矩阵

| 模型 kind | voice | emotion | language | dialect | speed | 说明 |
|---|---|---|---|---|---|---|
| `tts` | 必填（`supported` 可 false） | 必填（可 false） | 必填（可 false） | 必填（可 false） | 必填（可 false） | 五维完整建模 |
| `stt` | 固定 `supported=false` | 固定 `supported=false` | 必填（可 false） | 必填（可 false） | 固定 `supported=false` | 语言/方言用于识别提示 |
| `llm` | 固定 `supported=false` | 固定 `supported=false`（预留 `supported=true` 仅当后端声明情感输出） | 必填（可 false） | 固定 `supported=false` | 固定 `supported=false` | 语言用于系统提示/输出约束 |
| `vad` / `voiceprint` / `ser` | 固定 `supported=false` | 固定 `supported=false` | 固定 `supported=false` | 固定 `supported=false` | 固定 `supported=false` | 不参与能力面板 |

> 多阶段模型 `mdl_card.kinds` 含多个 kind 时，能力取各阶段交集；`supported=true` 仅在该维度对至少一个适用阶段有效时允许。

### 3.2 参数 key 映射与默认值

| 能力 | 参数 key | 类型 | 取值范围 | 默认值来源 | effect | 说明 |
|---|---|---|---|---|---|---|
| 音色 | `tts.voice_id` | string | 模型 `voice_ids` ∪ `bas_voice`（`allow_user_voice=true`） | `voice_capabilities.default_voice_id`（可按 language/dialect 覆盖） | hot | 与 `tts.voice_mode=cloned/custom` 时的参考音频互斥 |
| 音色模式 | `tts.voice_mode` | enum | `builtin` / `cloned` / `custom` | `voice_capabilities.default_mode` | hot | 仅当 `modes` 含该值可选 |
| 参考音频 | `tts.ref_audio` / `tts.ref_text` | string | 文件路径/URL；克隆模式必填 | 无 | startup | 仅 `cloned` 模式可填 |
| 情感 | `tts.emotion` | enum | 模型 `emotions` 列表 | `emotion_capabilities.default_emotion` | hot | 仅 `preset`/`intensity` 模式可填 |
| 情感强度 | `tts.emotion_intensity` | float | 模型 `intensity.min..max`，步长 `step` | `intensity.default` | hot | 仅 `intensity` 模式显示/生效 |
| 情感参考音频 | `tts.emotion_ref_audio` | string | 文件路径/URL | 无 | startup | 仅 `reference` 模式可填，与 `tts.emotion` 互斥 |
| 语言 | `tts.language` / `stt.language` | enum | `language_capabilities.languages` | `language_capabilities.default_language` | hot | `auto_detect=true` 时允许空值/`auto` |
| 方言 | `tts.dialect` / `stt.dialect` | enum | `dialect_capabilities.dialects[].code` | `dialect_capabilities.default_dialect` | hot | 所属语言必须与当前语言一致 |
| 语速 | `tts.speed` | float | `speed_capabilities.min..max`，步长 `step` | `speed_capabilities.default` | hot | 与固定时长参数互斥（见 4.2） |

> 上表为设计口径；具体 key 以 `meta_catalog_entry` 与 backend `param_schema` 为准。`param_key` 在能力元数据中必须能在目录中解析，否则模型保存校验失败。

### 3.3 校验规则

#### R1 类型与范围

- `bool` 字段必须是布尔值；数组字段去重；数字字段必须为有限数（拒绝 `NaN/Inf`）。
- `speed`：`min <= default <= max`，`default` 与 `(default-min)/step` 对齐误差 <= 1e-6。
- `intensity`：同 `speed` 的区间/步长校验，且 `0 <= min < max <= 1`。
- 语言代码必须满足 BCP-47 正则；方言 `code` 必须匹配 `^<language>:<variant>$`。
- 枚举字段必须严格在定义集合内，拒绝未知值（禁止“原样透传”）。

#### R2 能力支持校验

- 写入参数时，若对应能力 `supported=false` 且值不等于默认/空值 → 拒绝 `MODEL_CAPABILITY_UNSUPPORTED`。
- 非适用 kind（如 `stt` 的 voice/emotion/speed）不得出现非默认值。
- `default_mode` 必须属于 `modes`；`default_voice_id` 必须可用；`default_language`/`default_dialect` 必须属于各自列表。

#### R3 依赖校验

- `tts.voice_id` 依赖 `voice_mode=builtin`；`tts.ref_audio` 依赖 `voice_mode=cloned`；`tts.voice_mode=custom` 依赖已上传/绑定的自定义音色。
- `tts.emotion` 依赖 `emotion_mode in {preset,intensity}`；`tts.emotion_intensity` 依赖 `emotion_mode=intensity`；`tts.emotion_ref_audio` 依赖 `emotion_mode=reference`。
- `tts.dialect` 依赖 `dialect_capabilities.supported=true` 且当前语言属于方言的 `language`。
- `tts.speed` 依赖 `speed_capabilities.supported=true`。

#### R4 互斥校验

见 4.2 互斥矩阵；冲突统一返回 `MODEL_CAPABILITY_COMBINATION_CONFLICT`。

#### R5 音色可用性校验

- `voice_id` 必须在模型可用音色集合中（`voice_ids` 或 `allow_user_voice=true` 时的 `bas_voice`）。
- 若 `mdl_card_voice` 启用了音色级能力：音色必须支持当前语言、方言、情感模式；交集为空时拒绝或自动过滤（默认拒绝并提示可选音色）。
- `preview_required=true` 且音色为 cloned/custom 时，未完成预览确认的音色不可保存到模板/部署。

#### R6 模板/绑定校验

- 绑定模型时保存 `capability_snapshot` 与 `model_metadata_version`；模板保存/推荐应用/应用到草稿时，用快照 + 当前模型元数据双重校验。
- 模型能力变更导致已保存参数不兼容时，不自动改用户值；标记 `stale`，提示“模型能力已更新，以下参数需确认/重置”。

## 4. 关联逻辑与互斥规则

### 4.1 关联逻辑

```mermaid
flowchart TD
    A["选择模型 mdl_card"] --> B["读取能力元数据<br/>voice/emotion/language/dialect/speed"]
    B --> C{"模型 kind 与 block.kind 匹配?"}
    C -- 否 --> E1["禁用模型并提示阶段不匹配"]
    C -- 是 --> D["加载参数目录 meta_catalog_entry<br/>按 capability_key/ui_group 分组"]
    D --> F["生成能力默认值<br/>model default > catalog default > schema default"]
    F --> G["模型选择界面/参数面板/预览共用同一份能力模型"]
    G --> H["用户修改参数"]
    H --> I["capability_validator 校验<br/>范围/依赖/互斥/音色可用性"]
    I -- 不通过 --> J["字段内联错误 + 修复建议"]
    I -- 通过 --> K["写入模板绑定/草稿/预览请求"]
```

### 4.2 互斥矩阵

| 组合 | 互斥/依赖规则 | 违反时行为 | 错误码 |
|---|---|---|---|
| `voice_mode=builtin` 与 `tts.ref_audio` | 互斥：内置音色不使用参考音频 | 拒绝保存；清空/隐藏参考音频输入 | `MODEL_CAPABILITY_COMBINATION_CONFLICT` |
| `voice_mode=cloned` 与 `tts.voice_id` | 互斥：克隆模式不使用预设音色 | 切换模式时清空 `voice_id` 并提示 | 同上 |
| `voice_mode=custom` 与 `tts.ref_audio` | 互斥：自定义音色走用户音色库，不走参考音频 | 切换时清空参考音频 | 同上 |
| `emotion_mode=none` 与 `tts.emotion` / `intensity` | 互斥：不支持/关闭情感时不得带情感参数 | 禁用输入并拒绝非默认值 | `MODEL_CAPABILITY_UNSUPPORTED` |
| `emotion_mode=preset` 与 `tts.emotion_intensity` | 互斥：预设模式不使用强度 | 隐藏/禁用强度控件，保存时忽略并提示 | `MODEL_CAPABILITY_COMBINATION_CONFLICT` |
| `emotion_mode=reference` 与 `tts.emotion` | 互斥：参考音频模式不使用显式情感枚举 | 清空 `emotion`，要求 `emotion_ref_audio` | 同上 |
| `auto_detect=true` 与显式 `dialect` | 互斥：自动检测语言时不指定方言 | 选择方言时自动置 `auto_detect=false` 并提示 | 同上 |
| `language` 与 `dialect.language` | 依赖：方言所属语言必须等于当前语言 | 切换语言时重置不兼容方言；保存校验拒绝 | `DIALECT_LANGUAGE_MISMATCH` |
| `speed` 与固定时长（`tts.duration`/`target_duration`） | 互斥：调速与固定时长不能同时生效 | 仅允许一个；切换时提示并清空另一个 | `MODEL_CAPABILITY_COMBINATION_CONFLICT` |
| 非 TTS 模型与 `voice/emotion/speed` | 互斥：非 TTS 不支持这些维度 | 面板不展示；API 拒绝非默认值 | `MODEL_CAPABILITY_UNSUPPORTED` |
| 音色与情感/方言 | 依赖：音色级能力需与模型能力有交集 | 过滤不可用音色；若当前音色不兼容则拒绝并推荐可用音色 | `VOICE_NOT_AVAILABLE_FOR_MODEL` |

## 5. 全链路一致性设计

### 5.1 模型选择界面

- **入口**：模型管理/服务页/部署参数弹窗/模板绑定工作台/管线编辑器 block 模型选择。
- **筛选条件**：`kind`（阶段）、`language`、`dialect`、`emotion`、`voice_mode`、`speed` 支持（新增 `GET /api/v1/models?language=&dialect=&emotion=&voice_mode=&supports_speed=` 查询参数）。
- **模型卡片**：展示能力徽标（语言数量、方言、情感、音色模式、语速范围）；不支持的阶段或能力显示禁用态与原因 tooltip。
- **默认值**：选中模型后，按 5.4 的优先级预填参数；用户切换模型时，保留兼容的已编辑值，不兼容项重置为默认并弹出 toast 列出重置项。
- **空状态**：无匹配模型时提示“当前筛选条件下无可用模型”，提供“清除筛选”。

### 5.2 参数配置面板

- **分组**：`基础参数`（模型/后端/设备/显存等）与 `能力参数`（音色、情感、语言、方言、语速），由 `meta_catalog_entry.ui_group` + `capability_key` 驱动。
- **控件映射**：
  - 音色：搜索下拉/音色卡片；展示来源徽标（内置/克隆/自定义）、默认音色标记、试听入口；`allow_user_voice=false` 时隐藏用户音色分组。
  - 音色模式：分段选择（仅展示 `modes` 中可用项）。
  - 情感：下拉/标签选择；`intensity` 模式展示滑块（带 min/max/step 刻度）；`reference` 模式展示音频上传/选择。
  - 语言：下拉；`auto_detect=true` 时提供“自动检测”选项。
  - 方言：下拉，选项按当前语言过滤；无可用方言时禁用并提示。
  - 语速：滑块 + 数字输入，展示范围与单位，实时校验步长；`affects_pitch=true` 显示提示“调速可能改变音高”。
- **状态与引导**：
  - 字段旁显示“模型默认值/推荐值/已修改”标识；提供“恢复模型默认值”按钮。
  - 不支持的能力显示禁用态和原因（如“该模型未声明情感控制能力”），不隐藏字段时也需明确说明。
  - 校验失败在字段下方展示错误文案，保存/预览按钮保持可点击但提交时定位到首个错误字段。
- **值来源优先级**：用户当前编辑值（模板草稿/表单）> 模型能力默认值（按 language/dialect 覆盖后）> 参数目录 `default_value` > backend `param_schema.default`。

### 5.3 效果预览模块

- **入口**：模型管理详情/部署参数面板/模板绑定工作台/音色试听。
- **请求**：`POST /api/v1/models/{model_id}/preview`，body `{text, language, dialect, voice_mode, voice_id, emotion_mode, emotion, emotion_intensity, speed, ref_audio, emotion_ref_audio}`。
- **服务端校验**：调用 `capability_validator`，校验通过后使用该模型对应 backend 合成预览；预览不写入管线配置/模板。
- **前端状态**：
  - 预览前显示当前生效组合摘要（模型 + 音色 + 语言/方言 + 情感 + 语速）。
  - 校验失败时禁用/拦截播放，显示错误与“一键修正”（如切到默认音色/重置语速）。
  - 预览音频缓存键：`model_id + 参数规范化哈希`；参数变化后失效。
- **异常**：模型无预览能力时按钮禁用并说明；合成失败保留错误信息与 requestId，支持重试。

### 5.4 默认值策略

| 场景 | 默认值来源 | 优先级 |
|---|---|---|
| 新建模板/管线 block 绑定模型 | 模型能力默认（按当前 language/dialect 取覆盖值） | 模型 > 目录 > schema |
| 已有模板/草稿打开 | 已保存值优先；缺失字段补默认 | 用户值 > 模型 > 目录 > schema |
| 应用推荐参数 | 推荐值覆盖当前值，但需通过能力校验；不兼容推荐值被过滤并提示 | 推荐值（校验后） |
| 模型切换 | 兼容值保留，不兼容值重置为模型默认 | 兼容用户值 > 新模型默认 |
| 参数模板 `cfg_template` | `fields_json` 值优先；缺失按目录默认 | 模板值 > 目录 > schema |

### 5.5 能力说明文档

- **来源**：由 `mdl_card` 五维能力 + `meta_catalog_entry` 参数定义 + `mdl_backend.param_schema` 自动生成，模型详情页只读展示，禁止人工另维护一份。
- **内容**：支持语言/方言表、情感模式与情感列表、音色模式与默认音色、语速范围/默认/单位、对应参数 key、适用阶段、限制与互斥说明、元数据版本与更新时间。
- **一致性检查**：保存模型/目录后调用 `capability_validator` 校验能力与参数 key/目录一致；能力说明页与参数面板读取同一接口数据，避免文案漂移。

### 5.6 数据存储全链路映射

| 层 | 存储位置 | 新增/关联字段 | 说明 |
|---|---|---|---|
| 模型元数据 | `mdl_card` | 五维能力 JSON + `metadata_schema_version` + `capability_source` | 能力声明唯一事实源 |
| 音色明细 | `mdl_card_voice`（可选）/ `bas_voice` | `voice_id/mode/languages/dialects/emotion_modes` | 音色级能力与音色库 |
| 参数元数据 | `meta_catalog_entry` | `capability_key/value_source/depends_on/mutex_group/unit/step` | 参数定义与 UI 分组 |
| 模板绑定 | `pipe_pipeline_model` | `capability_snapshot/model_metadata_version` | 绑定快照与漂移检测 |
| 模板文档 | `pipe_pipeline.document` | `blocks.<id>.settings` 中的能力参数 key | 生效参数 |
| 参数模板 | `cfg_template.fields_json` | 字段 `capability_key` | 分类与校验 |
| 运行时下发 | `cfg_profile_doc` / `cfg_machine_draft` / `cfg_agent_config_version` | 不变（参数 key 仍按目录） | 渲染前做能力校验 |
| 机器实际值 | `cfg_machine_value` / `mdl_deployment.startup_params` | 不变 | 读取时标记不支持的残留项 |
| 引擎快照 | `pipe_engine_snapshot` | 可选 `capabilities` 扩展 | agent 上报能力快照 |

## 6. 用户引导与异常提示

### 6.1 首次使用引导

1. 模型选择页展示“能力图例”：语言/方言/情感/音色/语速徽标含义。
2. 首次打开参数面板的能力分组时，用轻量提示说明“默认值来自模型能力声明，修改后仅作用于当前模板/实例”。
3. 模板工作台在绑定模型后提示“已按模型能力预填参数，可逐项调整或恢复默认”。
4. 能力说明页提供“查看支持范围”链接，跳转到对应参数项。

### 6.2 异常提示与错误码

| 错误码 | HTTP | 触发场景 | 用户提示（示例） | 修复引导 |
|---|---|---|---|---|
| `MODEL_CAPABILITY_UNSUPPORTED` | 400 | 模型不支持某能力但传了非默认值 | “当前模型不支持情感控制，请移除情感参数或更换模型。” | 一键清除不支持项/推荐可用模型 |
| `MODEL_CAPABILITY_VALUE_OUT_OF_RANGE` | 400 | 语速/强度越界或步长不合法 | “语速需在 0.5x–2.0x 之间，步长 0.05。” | 输入框标红并提供“恢复默认” |
| `MODEL_CAPABILITY_COMBINATION_CONFLICT` | 400 | 互斥组合（内置音色+参考音频等） | “内置音色模式不能同时使用参考音频。” | 切换模式或清空冲突字段 |
| `MODEL_CAPABILITY_REQUIRED_MISSING` | 400 | 必填能力参数缺失（如克隆模式无参考音频） | “克隆音色模式需要提供参考音频。” | 定位到缺失字段并高亮 |
| `VOICE_NOT_AVAILABLE_FOR_MODEL` | 400 | 音色不在模型可用集合/音色不支持所选情感或方言 | “音色‘XX’不适用于当前模型/方言。” | 展示可用音色列表 |
| `DIALECT_LANGUAGE_MISMATCH` | 400 | 方言不属于当前语言 | “粤语不属于当前选择的语言，请切换语言或方言。” | 提供匹配语言/方言选项 |
| `MODEL_METADATA_INCOMPLETE` | 422 | 模型能力元数据缺失/非法，无法完成校验 | “模型能力信息不完整，已按后端参数校验。” | 提示管理员补全能力元数据；不阻塞旧模型 |
| `MODEL_METADATA_STALE` | 409 | 模板/绑定保存的能力快照与当前模型元数据不一致 | “模型能力已更新，请确认或重置相关参数。” | 展示差异并支持“按新模型重置” |

### 6.3 提示交互规则

- 字段级错误就近展示；跨字段冲突同时在相关字段旁标注，并给出冲突对象。
- 不使用静默截断/静默忽略：越界值必须报错或明确提示“已恢复默认”，不能悄悄改值。
- 模型切换导致的自动重置使用 toast 列出被重置字段；用户可撤销（若实现）或手动恢复。
- 能力说明中的“不支持”必须给出替代建议（如可用模型/默认值），避免只显示禁用。

## 7. 接口定义调整

### 7.1 模型接口

| 接口 | 调整 |
|---|---|
| `GET /api/v1/models` | 新增查询参数 `kind`、`language`、`dialect`、`emotion`、`voice_mode`、`supports_speed`、`capability_version`；响应模型卡增加五维能力与 `metadata_schema_version` |
| `GET /api/v1/models/{model_id}` | 响应包含完整能力元数据与能力说明摘要 |
| `POST /api/v1/models` / `PUT /api/v1/models/{model_id}` | 请求体接受五维能力字段；保存前调用 `capability_validator`，校验失败返回 400 + 字段级 detail |
| `GET /api/v1/models/{model_id}/config-params` | 每个参数返回 `capability_key`、`value_source`、`depends_on`、`mutex_group`、`default`、`default_source`；响应顶层增加 `capabilities` |
| `POST /api/v1/models/{model_id}/preview`（新增） | 请求见 5.3；返回音频流/URL 或任务；先做能力校验 |
| `POST /api/v1/models/sync` | 同步/合并 agent 上报能力元数据；`manual` 来源不被覆盖，冲突记录 drift |

### 7.2 模板与绑定接口

- `GET /api/v1/pipeline/templates/{id}/bindings`：`models[]` 增加 `capability`、`capabilitySnapshot`、`stale`、`validation`。
- `PUT /api/v1/pipeline/templates/{id}/bindings/models/{block_id}`：请求 `params` 按模型能力校验；校验失败返回 400，错误 detail 包含字段、冲突类型、修复建议。
- `POST /api/v1/pipeline/templates/{id}/bindings/apply-recommended`：推荐值过滤掉模型不支持/越界项，并在响应中返回 `skipped` 列表及原因。
- `POST /api/v1/pipeline/templates/{id}/apply-draft`：复制绑定同时复制 `capability_snapshot`/`model_metadata_version`（与既有 P1-1 优化合并实施）。

### 7.3 错误响应示例

```json
{
  "code": "MODEL_CAPABILITY_COMBINATION_CONFLICT",
  "message": "内置音色模式不能同时使用参考音频。",
  "detail": [
    {
      "field": "tts.ref_audio",
      "conflict_with": "tts.voice_mode",
      "suggestion": "将音色模式切换为 cloned 或清空参考音频"
    }
  ],
  "requestId": "req-..."
}
```

## 8. 交互流程总览

```mermaid
sequenceDiagram
    participant U as 用户
    participant FE as Console 前端
    participant API as Console 后端
    participant V as capability_validator
    participant DB as DB/模型目录

    U->>FE: 打开模型选择/参数面板
    FE->>API: GET /models?... & /models/{id}/config-params
    API->>DB: 读取 mdl_card + meta_catalog_entry + bas_voice
    DB-->>API: 能力元数据 + 参数定义
    API-->>FE: 能力徽标/参数 schema/默认值
    U->>FE: 选择模型/调整音色/情感/语言/方言/语速
    FE->>FE: 本地联动（方言按语言过滤、互斥字段禁用）
    U->>FE: 点击保存或预览
    FE->>API: PUT binding / POST preview
    API->>V: 校验能力支持/范围/依赖/互斥/音色可用性
    alt 通过
        V-->>API: ok
        API-->>FE: 保存成功 / 预览音频
    else 冲突
        V-->>API: 错误码 + detail
        API-->>FE: 400 + 字段级修复建议
        FE-->>U: 内联错误 + 一键修正
    end
```

## 9. 跨文档调整清单

> 标注约定：`[新增]` 表示新增章节/字段/接口；`[调整]` 表示对既有描述补充约束或修正口径；设计依据列写明来源或原因。

| 文档 | 位置 | 调整内容 | 设计依据 |
|---|---|---|---|
| `model-metadata-extension-design.md`（本文件） | 全文 | 新增五维能力元数据主设计 | 本次需求 |
| `console-data-model-relations-index.md` | 全局 ER `mdl_card`、新增 §4.1 | `[新增]` `mdl_card` 五维能力字段与 `mdl_card_voice` 关系；新增能力元数据摘要 | 保持数据模型总索引与扩展一致 |
| `metadata-relations.md` | §1.4 `mdl_card` / `meta_catalog_entry` 字段表、新增 §1.5 | `[新增]` 五维能力字段、目录 `capability_key` 等字段；新增能力元数据关系图与校验流程 | 元数据链路是能力字段的归属域 |
| `template-data-relations.md` | §4 模型参数数据流、§7.2 `pipe_pipeline_model` | `[新增]` 能力快照字段；`[调整]` 模型参数默认值/校验/互斥规则 | 模板绑定需要模型能力约束与快照 |
| `cluster-pipeline-parameter-chain.md` | §6.6 `pipe_pipeline_model`、§7 参数载体对照 | `[新增]` `capability_snapshot`/`model_metadata_version`；`[调整]` 渲染前增加能力校验说明 | 编辑态/运行态链路需感知模型能力 |
| `console-engine-modeling-assessment.md` | §4 新增 D11、§5 结论矩阵 | `[新增]` 模型能力元数据缺失的优缺点与证据；D11 行 | 引擎侧有 arguments/模型卡能力，console 原表未建模 |
| `console-optimization-proposals.md` | 新增 P1-6、更新实施顺序/验收 | `[新增]` 能力元数据标准化、校验器、迁移与回滚方案 | 与现有 P0/P1 优化同路线 |
| `console-architecture-design.md` | §3 数据模型、§4 接口、§5 核心流程、§6 前端 | `[新增]` 能力字段/API/流程/前端组件；`[调整]` 模型选择与参数面板描述 | 架构文档需反映最新全链路设计 |
| `parameter-catalog-analysis.md` / `parameter-catalog.yaml` / `parameter-catalog-seed.sql`（既有） | 参数目录补充 | `[调整]` 为音色/情感/语言/方言/语速参数补充 `capability_key` 等元数据；本设计先给出口径，实施时随迁移落地 | 目录是参数校验与 UI 分组的运行时来源 |

## 10. 验收标准

1. 任意模型在模型选择、参数面板、预览、模板绑定、能力说明中展示的能力范围/默认值/互斥提示一致。
2. 五维能力字段均有类型、范围、默认值和校验规则；非法组合在保存/预览前被拦截并返回可执行错误。
3. 旧模型无能力元数据时可降级运行，不破坏现有模型/部署/模板；新模型可完整声明五维能力。
4. 模板绑定保存能力快照，模型能力更新后能提示 stale 并给出重置路径。
5. 能力说明由元数据自动生成，无手工重复维护的冲突文案。
6. 迁移脚本可回滚；`metadata_schema_version` 支持后续能力字段演进。
