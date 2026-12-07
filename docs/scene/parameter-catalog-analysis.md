# parameter-catalog.yaml 分析报告

> 生成时间：2026-12-07
> 分析对象：`docs/scene/parameter-catalog.yaml`（schema v1，228 条 pipeline 参数 + 58 条 console 配置项）

---

## 1. 配置文件功能清单

### 1.1 顶层元信息

| 字段 | 值 | 说明 |
|---|---|---|
| `schema` | `s2s-parameter-catalog-v1` | schema 版本号，解析层强校验 |
| `generated_from` | `speech-to-speech-src@f2267d8` | 生成来源（git commit） |
| `generated_at` | `2026-10-23` | 生成日期 |

### 1.2 两大核心段

| 段名 | 条目数 | 定位 | 消费方 |
|---|---|---|---|
| `parameters` | **228** | Pipeline 引擎运行时的参数全目录 | `catalog_service.load()` → 发布校验 / 文档校验 / 前端渲染 |
| `console_parameters` | **58** | Console 控制台自身的可在线修改配置项 | `_schema.py` 登记表派生 → `ConfigStore` → `cfg_config` 表 |

### 1.3 单条目录条目字段定义

**`parameters` 段条目字段（18 个）：**

```yaml
stage: string          # 必填。运行阶段：client / deploy / env / llm / runtime / server / stt / tts / vad
backend: string|null   # 可选。后端实现：openai_compatible / qwen3 / voxcpm2 / kokoro ...
name: string           # 必填。参数名（key = stage.name）
type: string           # 必填。值类型：string / integer / float / boolean / array / object / fixed / list
default: any           # 默认值
choices: list          # 取值域（空列表=无约束）
required: bool         # 是否必填
source_priority: list  # 值来源优先级：yaml → env → default；或 code / compose_file / build_arg ...
effect: string         # startup / hot / both
exposure: string       # basic / advanced / expert / ops（前端可见性分层）
impact: string         # 影响范围：session / pipeline / platform / container / process
change_cost: string    # 变更成本：seconds / restart / minutes
risk: string           # 风险说明
source_ref: string     # 锚点：文件路径:类名.字段名
what: string           # 面向人的说明
scope: string          # 作用域
anchor: string         # 同 source_ref（冗余别名）
product_baseline: any  # 产品基线（可选）
```

**`console_parameters` 段条目字段（15 个，少 `backend`、`scope`、`anchor`，多 `env`）：**

```yaml
# 额外有：
env: string            # 必填。pydantic-settings 读取的环境变量名
# 无：backend, scope, anchor, product_baseline
```

### 1.4 统计分布

**按 stage 分布（parameters 段）：**

| stage | 数量 | 说明 |
|---|---|---|
| tts | 66 | 语音合成后端（多后端变体） |
| runtime | 33 | 运行时会话管理 |
| llm | 31 | LLM 推理后端 |
| stt | 22 | 语音识别后端 |
| vad | 22 | 语音活动检测 |
| env | 18 | 进程级环境变量 |
| client | 18 | 客户端配置 |
| deploy | 16 | Docker Compose / 构建参数 |
| server | 2 | 服务端点 |
| **合计** | **228** | |

**按 stage 分布（console_parameters 段）：**

| stage | 数量 | 说明 |
|---|---|---|
| console | 36 | 控制台核心开关（LB、巡检、路径、缓存、指标） |
| allocator | 12 | 本地分配器（探测、租约、队列、摘除阈值） |
| demo | 6 | 演示环境配置 |
| app | 2 | 应用级配置 |
| bootstrap | 2 | 启动期配置 |
| **合计** | **58** | |

**按 backend 分布（parameters 段）：**

| backend | 数量 |
|---|---|
| None | 120（通用） |
| openai_compatible | 20 |
| qwen3 | 23 |
| voxcpm2 | 12 |
| firered-tts3 | 11 |
| responses-api | 10 |
| transformers | 9 |
| kokoro | 6 |
| qwen3-asr | 6 |
| firered-asr2-aed | 5 |
| parakeet-tdt | 3 |
| firered | 2 |
| chat-completions | 1 |

**按 type 分布：** string(107)、integer(41)、boolean(41)、float(19)、fixed(17)、array(1)、list(1)、object(1)。

**按 effect 分布：** startup(212)、both(9)、hot(7)。

### 1.5 功能总结

parameter-catalog.yaml 的核心职责是**作为参数元数据的单一事实源（Single Source of Truth）**：

1. **Pipeline 参数目录**（`parameters`）：描述引擎运行所需全部参数的元信息，包括类型、取值域、默认值、后端变体、变更成本、风险等级、代码锚点等。
2. **Console 配置白名单**（`console_parameters`）：定义控制台自身可在线修改的配置项集合，是 `cfg_config` 表的"白名单"——只有登记在册的键才能落库。
3. **CI 一致性闸**：`validate_catalog_schema.py` 强制目录 ↔ 登记表 ↔ pydantic-settings 三者一致，防止配置漂移。

---

## 2. 代码调用链路

### 2.1 调用链总览图

```
                    ┌─────────────────────────────────────────────┐
                    │  docs/parameter-catalog.yaml (5658 行)       │
                    │  ├─ schema / generated_from / generated_at  │
                    │  ├─ parameters: [228 条 pipeline 参数]       │
                    │  └─ console_parameters: [58 条 console 配置] │
                    └──────────┬────────────────────┬────────────┘
                               │                    │
           ┌────────────────────▼──────────┐  ┌─────▼──────────────────────────┐
           │   app/services/               │  │  app/config/                    │
           │   catalog_service.py           │  │  _schema.py                     │
           │   load() → Catalog.entries    │  │  解析 console_parameters → ITEMS │
           │   by_key() / filtered()        │  │  item_by_key() / coerce()        │
           └────────────┬──────────────────┘  └─────┬────────────────────────────┘
                        │                           │
         ┌──────────────┼──────────────────────┐    │
         ▼              ▼                      ▼    ▼
  publish_flow    pipe_document_service    router/cfg_config   config_store
  _service.py     文档校验 / 渲染           配置 CRUD API        db ↔ env 读取
         │              │                      │
         ▼              ▼                      ▼
  cfg_config表 ────────── cfg_template表 ────── pipe_pipeline表
  (控制台配置值)     (带参数快照的模板)     (完整管线文档+patch)
```

### 2.2 关键加载入口

| 入口文件 | 类/函数 | 读取段 | 缓存策略 |
|---|---|---|---|
| [catalog_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/catalog_service.py#L144-L166) | `load()` → `Catalog` | `parameters` | 按 (path, mtime) 缓存 |
| [_schema.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/config/_schema.py#L129-L165) | `_load_items()` → `ITEMS` | `console_parameters` | 模块级单例，启动时加载一次 |

**两个入口读取同一个 YAML 文件的不同段**：`catalog_service` 走 Pipeline 引擎侧，`_schema` 走 Console 配置侧。

### 2.3 调用方清单

| 调用方文件 | 角色 | 使用方式 |
|---|---|---|
| [catalog_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/catalog_service.py) | 核心入口 | `yaml.safe_load()` 读 `parameters` 段，构建 `Entry` dataclass，按 key/exposure 过滤 |
| [_schema.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/config/_schema.py) | Console 登记表 | 读 `console_parameters` 段 → 派生 `ConfigItem` dataclass → 模块级 `ITEMS` 单例 |
| [_store.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/config/_store.py) | 配置门面 | `ConfigStore.get/set/seed` 全链路依赖 `item_by_key()` 校验白名单 + `coerce()` 类型转换 |
| [publish_flow_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/publish_flow_service.py) | 发布校验 | `catalog_service.load().by_key()` 作为已知参数集合，profile 参数必须在目录里 |
| [cfg_config_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/cfg_config_service.py) | 配置 CRUD | 批量写入逐个调用 `item_by_key(key)`，未登记配置直接拒绝 |
| [cfg_template_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/cfg_template_service.py) | 模板服务 | 校验模板的 `fields_json` 中每个 key 都在 catalog 里 |
| [pipe_document_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_document_service.py) | 文档服务 | 提供 `base_document()` / `read_or_init()` / `upgrade_preview()` |
| [cfg_front_setting_catalog.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/cfg_front_setting_catalog.py) | 前端设置目录 | 独立的另一套字段目录，不复用 parameter-catalog |
| [validate_catalog_schema.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/scripts/validate_catalog_schema.py) | CI 校验闸 | 双向一致检查（目录 ↔ 登记表 ↔ settings ↔ 消费方） |

### 2.4 降级策略

两个入口都设计了**优雅降级**：

- `catalog_service.load()`：catalog 不可用 → 返回 `Catalog(available=False)`，调用方（如 publish）返回 503
- `_schema.py`：目录找不到或解析失败 → `ITEMS = ()`，控制台照常启动，所有开关退回 env 默认值

> **核心设计原则**：配置元数据不可用 ≠ 语音链路不可用。降级是单模块级的，不会连锁带崩 pipeline。

---

## 3. 现有数据库模型盘点

### 3.1 与参数/配置直接相关的表

| 模型文件 | 表名 | 表定位 | 与 parameter-catalog 的关系 |
|---|---|---|---|
| [cfg_config.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/cfg_config.py) | `cfg_config` | Console 控制台配置键值表 | **白名单由 catalog 的 console_parameters 派生** |
| [cfg_template.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/cfg_template.py) | `cfg_template` | 参数模板表 | `fields_json` 中每个 key 必须在 catalog 登记 |
| [cfg_front_setting.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/cfg_front_setting.py) | `cfg_front_setting` | 前端账号级热更设置 | 独立目录，不直接用 parameter-catalog |
| [cfg_machine_config.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/cfg_machine_config.py) | `cfg_agent_config_version` / `cfg_machine_draft` / `cfg_machine_value` | 机器级 Agent 配置 | 间接通过 agent_config_service 使用 catalog |
| [pipe_pipeline.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/pipe_pipeline.py) | `pipe_pipeline` | 统一管线表 | `document` + `patch` 存完整管线文档，含 catalog 参数 |
| [pipe_binding.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/pipe_binding.py) | `pipe_pipeline_model` / `pipe_pipeline_service` | 管线-模型/服务绑定表 | `params` 字段包含 catalog 参数 |
| [pipe_draft.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/pipe_draft.py) | `pipe_draft` | 管线草稿表 | 编辑中的 document + patch |
| [param_draft.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/param_draft.py) | — | 已弃用（0036 迁移删除） | — |

### 3.2 cfg_config 表结构（已落地的 console 配置持久化）

```sql
CREATE TABLE cfg_config (
    id INTEGER PRIMARY KEY,
    config_key VARCHAR(128) UNIQUE NOT NULL,   -- "allocator.mode" / "console.lb_mode"
    value VARCHAR(1024) NOT NULL DEFAULT '',    -- 值统一按字符串存
    description VARCHAR(255) NOT NULL DEFAULT '',
    restart_required BOOLEAN NOT NULL DEFAULT FALSE,
    updated_by VARCHAR(64) NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    CONSTRAINT uq_param_config_key UNIQUE (config_key)
);
```

**关键特点：**
- 只存 `console_parameters` 段的**值**，不存**元数据**（类型、choices、effect 等仍在 YAML 文件里）
- 元数据与值分离：元数据是 immutable source-of-truth，值是 mutable runtime-state
- 读路径：`ConfigStore.get()` → 库优先 → 类型 coerce → env 兜底

### 3.3 pipe_pipeline 表结构（已落地的 pipeline 文档持久化）

```sql
CREATE TABLE pipe_pipeline (
    id INTEGER PRIMARY KEY,
    name VARCHAR(128) UNIQUE NOT NULL,
    description VARCHAR(500),
    is_template BOOLEAN NOT NULL DEFAULT FALSE,
    template_id INTEGER REFERENCES pipe_pipeline(id),
    profile VARCHAR(64) UNIQUE,
    schema_version INTEGER NOT NULL DEFAULT 2,
    scene VARCHAR(32),          -- meeting/edge/visual/exp
    base_version INTEGER DEFAULT 0,
    revision INTEGER NOT NULL DEFAULT 1,  -- CAS 乐观锁
    document JSON,               -- 完整管线文档（engine v2）
    patch JSON NOT NULL DEFAULT '{}',     -- R4 扁平参数补丁
    created_by VARCHAR(64),
    updated_by VARCHAR(64),
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);
```

**关键特点：**
- `document` JSON 列直接存储了包含 catalog 参数的完整管线 YAML 文档
- `patch` JSON 列存运行时扁平参数覆盖值
- 是 catalog 参数**实例化后的载体**（不是元数据本身）

### 3.4 cfg_template 表结构

```sql
CREATE TABLE cfg_template (
    id INTEGER PRIMARY KEY,
    name VARCHAR(128) UNIQUE NOT NULL,
    effect VARCHAR(16) NOT NULL DEFAULT 'runtime',
    platform VARCHAR(16) NOT NULL DEFAULT 'gpu',
    status VARCHAR(16) NOT NULL DEFAULT 'draft',
    scene VARCHAR(32) NOT NULL DEFAULT '',
    min_vram_gb FLOAT,
    fields_json JSON NOT NULL DEFAULT '[]',  -- [{key, value, patch, source, hot}]
    description VARCHAR(512),
    created_by VARCHAR(64),
    updated_by VARCHAR(64),
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);
```

### 3.5 与 catalog 持久化最相关的表字段对照表

| catalog 字段 | cfg_config | pipe_pipeline | cfg_template |
|---|---|---|---|
| stage + name (→ key) | `config_key` | `document` 内或 `patch` 内 | `fields_json[].key` |
| type | 不存（登记表派生） | 不存（引擎运行时校验） | 不存（template_service 校验） |
| default | 不存（env 兜底） | `document` 内引擎默认值 | 不存 |
| choices | 不存（登记表派生） | 不存 | 不存 |
| effect | `restart_required` | 不存 | `effect` 顶层列 |
| what / description | `description` | 不存 | `description` 顶层列 |
| source_ref | 不存 | 不存 | 不存 |

---

## 4. 将完整 catalog 元数据持久化到数据库的可行性评估

### 4.1 当前架构定位

**现状：** parameter-catalog.yaml 是**文件级 immutable 元数据**，数据库（cfg_config）只存**可变的 console 配置值**。

```
parameter-catalog.yaml (只读元数据)
        │
        ├─── console_parameters ──→ _schema.py ──→ cfg_config 表 (值)
        │
        └─── parameters ──→ catalog_service.py ──→ 发布校验 / 渲染
                                     └──→ pipe_pipeline.document (实例值)
                                     └──→ cfg_template.fields_json (模板快照)
```

### 4.2 技术可行性

**结论：完全可行，且项目已有成熟的表结构范式可复用。**

具体证据：
1. **cfg_config 表**已经在做 console_parameters 段的"值持久化"，只是**元数据**（type/choices/effect/risk 等）仍驻留 YAML
2. **pipe_pipeline 表的 JSON 列**已证明项目接受"JSON 列存储复杂结构"的模式（pipeline 文档本身就是深层嵌套）
3. **cfg_template 的 fields_json** 已在用 JSON 列存储参数快照数组
4. SQLAlchemy 的 `JSON` 类型已在项目中广泛使用（pipe_pipeline.document / pipe_pipeline.patch / pipe_pipeline_model.params / cfg_template.fields_json）

### 4.3 为什么 catalog 元数据需要持久化？

| 动机 | 说明 |
|---|---|
| **多部署实例元数据一致性** | 多个 console 副本各自加载磁盘上的 catalog 文件 → 文件版本漂移风险。数据库提供单一真源 |
| **API 在线查询** | 当前 catalog 只通过文件系统访问，无法从其他服务（如 Agent 同步、前端 Catalog API）直接查询参数元数据 |
| **变更审计** | catalog 变更（谁改了什么、为什么改）缺少审计追踪。数据库可天然支持 |
| **支持前端目录浏览** | 当前前端 parameter catalog UI 依赖后端从文件加载，数据库化后可分页/过滤/搜索 |
| **发布时历史快照** | 每次发布时固定一版 catalog 元数据，避免"发布时和回滚时目录定义不同"的版本不一致 |

### 4.4 风险与注意事项

| 风险 | 缓解措施 |
|---|---|
| **循环依赖** | `_schema.py` 是 ConfigStore 的地基，不能反过来依赖数据库（启动顺序问题）。需保证"目录不可用仍可启动"的降级原则 |
| **写入通路受控** | catalog 元数据应由 CI/CD 流水线写入（从编译产物自动入库），而非允许任意运行时写 |
| **版本一致性** | 入库的 catalog 必须和编译进 pipeline 引擎的目录是同一版本。建议 catalog 入库和 pipeline 镜像构建绑定在同一个 CI job |
| **缓存一致性** | catalog_service 已按 mtime 缓存。切换到数据库后需增加变更通知或缩短 TTL |

---

## 5. 存储方案设计

### 方案 A：复用 cfg_config 表扩展（最小改动）

**思路**：在现有 `cfg_config` 表上增加元数据列，将 catalog 的 `console_parameters` 段的元数据也落库。

| 新增列 | 类型 | 说明 |
|---|---|---|
| `value_type` | VARCHAR(16) | string / int / float / bool |
| `choices_json` | JSON | 取值域列表 |
| `minimum` | FLOAT | 数值下限 |
| `maximum` | FLOAT | 数值上限 |
| `stage` | VARCHAR(32) | 分区（冗余便于索引） |
| `exposure` | VARCHAR(16) | basic / advanced / expert / ops |
| `effect` | VARCHAR(16) | startup / hot |
| `source_ref` | VARCHAR(255) | 代码锚点 |
| `risk` | VARCHAR(512) | 风险说明 |

**优点**：改动最小，复用现有仓储层
**缺点**：只能覆盖 console_parameters 段，parameters 段（228 条）无对应值载体，硬塞进去语义不对

**评估**：⭐⭐ 不推荐作为主方案。cfg_config 的定位是"值表"而非"元数据表"，混在一起职责不清。

### 方案 B：新建 catalog 元数据表（推荐主方案）

**思路**：新建两张表分别存 `parameters` 段和 `console_parameters` 段的完整元数据。

#### 表 1：`meta_catalog_entry`（存 parameters 段，228 条）

```sql
CREATE TABLE meta_catalog_entry (
    id              INTEGER PRIMARY KEY,
    catalog_version VARCHAR(32) NOT NULL,      -- 's2s-parameter-catalog-v1'
    catalog_source  VARCHAR(64) NOT NULL,     -- 'parameters'
    stage           VARCHAR(32) NOT NULL,     -- client/deploy/env/llm/runtime/server/stt/tts/vad
    backend         VARCHAR(64),               -- openai_compatible / qwen3 / None
    name            VARCHAR(128) NOT NULL,
    param_type      VARCHAR(16) NOT NULL,     -- string/integer/float/boolean/array/object/fixed
    default_value   TEXT,                       -- JSON 序列化后的默认值
    choices_json    JSON NOT NULL DEFAULT '[]', -- 取值域
    is_required     BOOLEAN NOT NULL DEFAULT FALSE,
    source_priority JSON NOT NULL DEFAULT '[]', -- ['yaml','env','default']
    effect          VARCHAR(16) NOT NULL,      -- startup/hot/both
    exposure        VARCHAR(16) NOT NULL,      -- basic/advanced/expert/ops
    impact          VARCHAR(32) NOT NULL DEFAULT '',  -- session/pipeline/platform/container/process
    change_cost     VARCHAR(32) NOT NULL DEFAULT '',  -- seconds/restart/minutes
    risk            TEXT,                       -- 风险说明
    source_ref      VARCHAR(255) NOT NULL DEFAULT '', -- 文件:类.字段
    what            VARCHAR(255) NOT NULL DEFAULT '', -- 面向人说明
    scope           VARCHAR(32) NOT NULL DEFAULT '',  -- client/container/global...
    product_baseline JSON,
    anchor          VARCHAR(255) NOT NULL DEFAULT '',
    generated_from  VARCHAR(64) NOT NULL DEFAULT '',  -- speech-to-speech-src@commit
    generated_at    DATE,
    -- 版本控制
    created_at      DATETIME NOT NULL,
    UNIQUE (catalog_source, stage, backend, name)
);
CREATE INDEX ix_meta_catalog_entry_stage ON meta_catalog_entry(stage);
CREATE INDEX ix_meta_catalog_entry_exposure ON meta_catalog_entry(exposure);
```

#### 表 2：`meta_catalog_console_entry`（存 console_parameters 段，58 条）

```sql
CREATE TABLE meta_catalog_console_entry (
    id              INTEGER PRIMARY KEY,
    catalog_version VARCHAR(32) NOT NULL,
    stage           VARCHAR(32) NOT NULL,     -- allocator/console/demo/app/bootstrap
    name            VARCHAR(128) NOT NULL,
    env_name        VARCHAR(64) NOT NULL,     -- 环境变量名
    param_type      VARCHAR(16) NOT NULL,
    choices_json    JSON NOT NULL DEFAULT '[]',
    minimum         FLOAT,
    maximum         FLOAT,
    is_required     BOOLEAN NOT NULL DEFAULT FALSE,
    source_priority JSON NOT NULL DEFAULT '[]',
    effect          VARCHAR(16) NOT NULL,
    exposure        VARCHAR(16) NOT NULL,
    impact          VARCHAR(32) NOT NULL DEFAULT '',
    change_cost     VARCHAR(32) NOT NULL DEFAULT '',
    risk            TEXT,
    source_ref      VARCHAR(255) NOT NULL DEFAULT '',
    what            VARCHAR(255) NOT NULL DEFAULT '',
    -- 版本控制
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    superseded_by   INTEGER REFERENCES meta_catalog_console_entry(id),
    created_at      DATETIME NOT NULL,
    UNIQUE (stage, name, is_active)
);
```

#### 为什么分两张表？

| 维度 | parameters | console_parameters |
|---|---|---|
| 条目数 | 228 | 58 |
| 有 backend 列 | ✅（12 种后端变体） | ❌ |
| 有 env 列 | ❌ | ✅（58 个环境变量） |
| 有 minimum/maximum | ❌ | ✅（数值约束） |
| 被 _schema 消费 | ❌ | ✅（派生 ConfigItem） |
| 被 catalog_service 消费 | ✅ | ❌ |

两段的字段集合不同，职责也不同。分表比一张大宽表塞一堆 nullable 列更清晰。

**方案 B 总评**：⭐⭐⭐⭐⭐ 推荐。语义清晰，查询高效，版本可控，兼容现有降级策略。

### 方案 C：单表 + JSON 动态字段（轻量备选）

**思路**：一张表存所有元数据，差异字段放 JSON extras 里。

```sql
CREATE TABLE meta_catalog (
    id              INTEGER PRIMARY KEY,
    catalog_version VARCHAR(32) NOT NULL,
    section         VARCHAR(32) NOT NULL,     -- 'parameters' / 'console_parameters'
    stage           VARCHAR(32) NOT NULL,
    name            VARCHAR(128) NOT NULL,
    param_type      VARCHAR(16) NOT NULL,
    meta_json       JSON NOT NULL,            -- 完整元数据（backend/env/choices/default...）
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      DATETIME NOT NULL,
    UNIQUE (section, stage, name, is_active)
);
```

**优点**：迁移成本最低，无需维护两套 schema
**缺点**：查询和校验需要解析 JSON，索引只能建在外层少量列上；不如方案 B 类型安全

**评估**：⭐⭐⭐ 当不想改 migration 太多时可用。但考虑到现有 pipe_pipeline 等表都是类型化设计，项目风格倾向方案 B。

---

## 6. 现有表复用方案

### 6.1 可以直接复用的表（零改动）

| 表 | 复用方式 |
|---|---|
| `cfg_config` | 继续存 console_parameters 的值；**不应**混入 parameters 段的数据，语义不同 |
| `pipe_pipeline` | `document` JSON 列已经包含 catalog 参数实例值；新 pipeline 创建时可从 `meta_catalog_entry` 读取默认值生成初始文档 |
| `pipe_pipeline_model` / `pipe_pipeline_service` | `params` JSON 列可复用，从 meta_catalog_entry 拉取推荐值作为初始状态 |
| `cfg_template` | `fields_json` 可复用，模板创建时自动填充 catalog 推荐字段 |
| `ops_audit` | 复用审计表记录 catalog 入库操作 |

### 6.2 需要小幅调整的表

| 表 | 调整 |
|---|---|
| `cfg_config` | `catalog_service` / `_schema.py` 改为"DB 优先，YAML 兜底"，保留现有降级语义 |
| `cfg_template` | 模板创建时校验改为"meta_catalog_console_entry 登记白名单"替代 `_schema.ITEMS` |

### 6.3 不建议复用的表

| 表 | 原因 |
|---|---|
| `cfg_front_setting` | 独立的前端设置目录，和 parameter-catalog 是平行关系 |
| `cfg_machine_config` 系列 | 机器级配置，层次不同 |
| `param_draft` | 已弃用（0036 迁移删除） |

---

## 7. 具体实现建议

### 7.1 阶段一：只读镜像（最低风险）

在方案 B 的 `meta_catalog_entry` / `meta_catalog_console_entry` 表落地后，**写通路仍由 YAML 文件驱动**（保持现有 catalog_service / _schema.py 从文件加载的逻辑不变）。

增加一个后台同步脚本：
```bash
# scripts/sync_catalog_to_db.py
# 读取 parameter-catalog.yaml → upsert 到 meta_catalog_entry / meta_catalog_console_entry
# 由 CI 流水线在 catalog 更新时触发
```

此阶段数据库只是 YAML 的**只读镜像**，不影响现有读路径。

### 7.2 阶段二：DB 优先读 + YAML 兜底（平滑切换）

修改两个加载入口：

**catalog_service.py:**
```python
def load(path: Path | None = None) -> Catalog:
    # 新增：先查 DB 的 meta_catalog_entry 表
    try:
        rows = session.query(MetaCatalogEntry).filter_by(section='parameters', is_active=True).all()
        if rows:
            return _from_db_rows(rows)  # 复用现有 _entry dataclass
    except Exception:
        pass  # DB 不可用就回退到文件

    # 回退路径：现有 yaml.safe_load() 逻辑
    target = path or default_path()
    return _read(target)
```

**_schema.py:**
```python
# 启动时先查 DB，DB 有值就用 DB
try:
    rows = session.query(MetaCatalogConsoleEntry).filter_by(is_active=True).all()
    ITEMS = tuple(_from_db_rows(rows))
    CATALOG_OK = bool(ITEMS)
except Exception:
    # 回退路径：现有 yaml.safe_load() 逻辑
    CATALOG_PATH = catalog_path()
    ITEMS = _load_items(CATALOG_PATH) if CATALOG_PATH else ()
```

### 7.3 阶段三：前端 Catalog API

在 `routers/` 下新增 catalog 专用路由：
```python
# app/routers/catalog.py
@router.get("/catalog/entries")
def list_entries(stage: str | None = None, exposure: str | None = None, 
                 section: str = 'parameters', backend: str | None = None):
    """分页/过滤的 catalog 查询 API，返回 DB 中的元数据。"""
    ...
```

前端 parameter-catalog 页面改为从 DB API 获取，支持搜索、后端分组、stage 过滤。

### 7.4 Migration 路径

```
Alembic migration 0042: create_meta_catalog_tables
  ├─ CREATE TABLE meta_catalog_entry
  ├─ CREATE TABLE meta_catalog_console_entry
  └─ INSERT INTO ... SELECT （从 YAML 解析后首次播种）
```

### 7.5 关键代码改造点清单

| 改造点 | 文件 | 改动量 | 说明 |
|---|---|---|---|
| 新建 ORM 模型 | `models/meta_catalog_entry.py` | ~100 行 | 两个 SQLAlchemy model |
| Alembic 迁移 | `alembic/versions/0042_*.py` | ~80 行 | 建表 + 播种 |
| 同步脚本 | `scripts/sync_catalog_to_db.py` | ~150 行 | YAML → DB |
| catalog_service 改造 | `services/catalog_service.py` | ~30 行 | DB 优先 + 文件兜底 |
| _schema.py 改造 | `config/_schema.py` | ~20 行 | DB 优先 + 文件兜底 |
| 新增 Repository | `repositories/meta_catalog_repository.py` | ~80 行 | 查询封装 |
| 新增 Router | `routers/catalog.py` | ~100 行 | 前端 Catalog API |
| validate_catalog_schema 改造 | `scripts/validate_catalog_schema.py` | ~10 行 | 新增 DB ↔ YAML 一致性闸 |

**总计代码改动约 650 行**，主要是新增文件，对现有文件的侵入很小。

### 7.6 完整数据流改造后

```
  CI Pipeline
  ├── build pipeline image
  ├── yaml.safe_load(parameter-catalog.yaml)
  └── sync_catalog_to_db.py ──→ meta_catalog_entry (228 rows)
                                meta_catalog_console_entry (58 rows)
                                        │
    Console 启动                        │
    ├── meta_catalog_entry (DB)         │
    │   └──→ catalog_service.load() ←──┘
    │         → Catalog.entries
    │         → publish_flow 校验 / 前端渲染
    │
    └── meta_catalog_console_entry (DB)
        └──→ _schema.py
              → ITEMS 登记表
              → ConfigStore ←→ cfg_config (值表)
```

### 7.7 风险控制清单

| 风险点 | 闸 |
|---|---|
| DB 不可用导致控制台启动失败 | `_schema.py` 保留 YAML 兜底，DB 查不到或报错 → 走现有 yaml.safe_load() 路径 |
| DB 与 YAML 不一致 | `validate_catalog_schema.py` 增加一段"DB ↔ YAML 字段级对比"，CI 里双闸 |
| 循环导入（models → config → models） | DB 访问延迟导入（和 `_store.py` 的 `_default_session_factory` 一样） |
| 迁移中断 | `create_meta_catalog_tables` migration 是纯 DDL + 数据初始化，不删除旧表；可单独回滚 |
| Agent 同步依赖 catalog | `catalog_service.load()` 切换到 DB 后 Agent 同步天然受益，因为 DB 是单一真源 |

---

## 8. 总结

### 8.1 核心发现

parameter-catalog.yaml 在当前工程中扮演**元数据单一真源**的核心角色，228 条 pipeline 参数 + 58 条 console 配置项覆盖了从客户端、部署、环境变量、LLM、STT/TTS/VAD 到运行时的全链路参数定义。文件被两个独立入口（`catalog_service` 和 `_schema.py`）读取不同段，分别服务于 Pipeline 引擎侧和 Console 控制台侧。

数据库层面已有 `cfg_config`（值表）、`pipe_pipeline`（实例文档）、`cfg_template`（模板快照）等多张与参数相关的表，但**元数据本身仍只存在于 YAML 文件**中，这是持久化方案的主要补齐方向。

### 8.2 推荐实施路径

1. **阶段一**：建 `meta_catalog_entry` / `meta_catalog_console_entry` 表 + 同步脚本（只读镜像）
2. **阶段二**：两个加载入口改为 DB 优先 + 文件兜底
3. **阶段三**：前端 Catalog API + 搜索过滤功能

项目已有完整的降级策略、JSON 列使用范式和 migration 体系支撑此改造，风险可控，收益明确。
