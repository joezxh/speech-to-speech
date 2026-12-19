# ModelsView 三标签页改造（供应商 / 后端 / 模型卡片）设计

- 日期：2026-12-16
- 状态：待用户批准
- 关联代码：`console/frontend/src/views/ModelsView.vue`、`console/backend/app/models/mdl_registry.py`、`console/backend/app/routers/mdl_models.py`、`console/backend/app/routers/mdl_providers.py`、`console/backend/app/repositories/mdl_registry_repository.py`、`console/backend/app/services/seed_service.py`

## 1. 意图与动机

现有"模型注册"页把卡片列表、供应商 chips 过滤和供应商弹窗 CRUD 堆在一个 1380 行的组件里；`mdl_backend` 没有任何管理界面（只有 GET 单查 + agent 上报 upsert），`mdl_provider` 有后端 CRUD 但前端只能"先选中 chip 再点按钮"式操作。本次改造：

1. 页面改为三标签页（chips 切换，沿用现有视觉语言）：**供应商**、**后端**、**模型卡片**。
2. 三个标签页均为完整 CRUD（列表 / 新建 / 编辑 / 删除），统一表单校验、错误提示、toast 反馈，数据变更后本地列表即时同步。
3. `mdl_backend` 表补充控制台管理所需字段，并提供初始化 SQL（alembic 迁移内预置已实现后端数据）。
4. 模型卡片标签页保留现有全部能力，并补齐卡片与供应商、后端的关联选择。

## 2. 目标 / 非目标 / 反目标

**目标**

- 三 Tab 结构、交互统一、风格一致（不引入新 UI 库，用现有 chips + dialog 体系）。
- provider Tab：已有 `/api/v1/providers` CRUD 的完整 UI 化（列表代替"chip + 图标按钮"）。
- backend Tab：新增 `mdl_backend` 的列表 + 全字段 CRUD；种子数据预置进迁移。
- card Tab：现有功能零损失迁移；卡片编辑表单补 provider/backend 下拉（可关联）。
- 后端 pytest、前端 vitest 全绿，不破坏 agent 同步等既有链路。

**非目标**

- 不改 `mdl_card` / `mdl_provider` 表结构（provider apikey 加宽等已由 0043 完成）。
- 不改 agent 同步协议与 `/models/sync` 行为语义。
- 不做 pipeline 配置真源（`backend_registry.py`）的反向同步——控制台对 backend 的编辑不回写 Python 代码。
- 不处理 `llm.minicpm-o` / `tts.breeze-tts-2` 等 orphan 占位行的清理（可由用户在 backend Tab 手动删除，属正常 CRUD 行为）。

**反目标**

- agent 同步覆盖用户在控制台对 backend 的编辑（见 §4 冲突策略）。
- 引入组件库 / 新依赖。

## 3. 现状事实（已核实）

- `MdlBackend` 字段：backend_name(unique)、kind、config_prefix、vram_mb、capabilities(JSON)、required_extra、param_schema(JSON)、source、synced_at。**无展示名 / 描述 / 备注列**。
- `MdlBackend` 数据来源两条：① `seed_service.apply_seeds`（仅空表时写入 `model_cards.json` 的 39 条 backends，source=builtin_seed）；② `mdl_registry_sync_service` 经 `repo.upsert_backend`（source=agent，每次同步覆盖 kind/config_prefix/vram_mb/capabilities/required_extra/param_schema 并刷新 synced_at）。
- `mdl_card.backend_name` 有 FK 指向 `mdl_backend.backend_name`（ondelete=SET NULL）；`mdl_card.provider_id` FK 指向 `mdl_provider.provider_id`（ondelete=SET NULL）。
- `repo.update_card_metadata` 白名单里 `backend_name` 是**只读**（注释："pipeline/agent 上报字段，控制台只读"）。
- 权限：查询 `console:model:query`、写 `console:model:write`、同步 `console:model:sync`。provider CRUD 已复用这两个权限。
- alembic 已到 0049；init SQL 全量文件在 `console/backend/alembic/sql/init-postgresql.sql` / `init-sqlite.sql`。
- 前端 i18n 在 `console/frontend/src/i18n/locales/{zh-CN,en-US}/*.ts`；`useModelsStore` 已有 providers/backends 缓存与 provider CRUD 动作。
- `state/s2s_db_before_seed_20261130_111704.sql` 显示历史库存在 `llm.minicpm-o`、`tts.breeze-tts-2` 两条 `source=orphan_seed` 占位行。

## 4. 已拍板的决策

### D1 — backend 编辑权按 source 划分（方案 A，用户选定）

- 新增列的"控制台私有字段"（display_name / description / notes / status）对**所有行**（含 agent/seed 来源）可编辑——同步逻辑**永不覆盖新列**。
- 核心同步字段（kind / config_prefix / vram_mb / capabilities / required_extra / param_schema）：
  - `source ∈ {builtin_seed, agent, orphan_seed}` 的行：**只读**，UI 标注"由种子/Agent 同步维护"。
  - `source = user`（控制台新建）的行：**全字段可编辑**，且 `upsert_backend` 遇到 `source=user` 的同名行时**跳过**（不覆盖元数据，也不改 source）。
- 删除保护：**任何被 ≥1 张卡片引用的行一律拒绝删除（403）**，与 source 无关（`mdl_card.backend_name` 是 NOT NULL，FK 的 SET NULL 在 PG 上会 IntegrityError，不能依赖；builder check 裁决，采纳选项 a）。未引用的 `agent` / `orphan_seed` / `user` 行可删。UI 确认弹窗展示引用计数。
- 新建 backend：控制台可自由建（如为孤儿卡片补真实后端），source=user。
- `upsert_backend` 遇 `source=user` 同名行：跳过元数据覆盖，**且不刷新 synced_at**，loguru 打 warning（含 backend_name）；不做前端冲突标记（builder check 裁决 Q5）。

### D2 — Tab 实现方式（用户认可）

- 页面顶部三枚 chips（`供应商 / 后端 / 模型卡片`），状态存 `ref<'providers'|'backends'|'cards'>('cards')`，默认停在"模型卡片"（保持现有用户动线）。
- 三块拆成子组件：`console/frontend/src/components/models/ProviderTab.vue`、`BackendTab.vue`、`CardTab.vue`；共享弹窗/表单样式抽到 `components/models/tabCommon.css` 或各自 scoped 内复制（倾向 scoped 复制，避免全局污染，风格按现有 `.pf-grid` 体系）。
- `ModelsView.vue` 退化为壳：Tab 切换 + KPI 头部保留（KPI 四格继续显示卡片/后端统计，三个 Tab 共享 store）。

### D3 — mdl_backend 新增列（迁移 0050）

| 列 | 类型 | 默认 | 说明 |
|---|---|---|---|
| display_name | String(128) NOT NULL default '' | '' | 展示名（如 "Transformers 本地推理"） |
| description | String(512) NOT NULL default '' | '' | 一句话能力描述 |
| notes | String(1024) NOT NULL default '' | '' | 控制台备注（同步不覆盖） |
| status | String(16) NOT NULL default 'implemented' | 'implemented' | implemented / planned / deprecated |
| doc_url | String(512) nullable | NULL | 文档链接（可选） |

- `created_at` / `updated_at` 不加（backend 行没有这两个时间戳的历史，保持最小改动；synced_at 已存在）。
- ORM `MdlBackend` 同步加 5 个属性；`backend_json()` 输出新增这 5 个字段（camelCase：displayName/description/notes/status/docUrl）。

### D4 — 初始化 SQL / 种子预置

- 迁移 0050 在加列后，向 `mdl_backend` **补插缺失行**（按 backend_name 存在性判断，幂等）：数据取自 `backend_registry.py` 的 39 个注册后端，写死为迁移内的常量列表（kind / config_prefix / capabilities / required_extra / vram_mb，display_name / description 用中文一句话）。**source 一律 `builtin_seed`**（与 seed_service 的 SOURCE 常量一致，builder check 裁决 Q4）。
- **param_schema 也一并预置**（builder check 裁决 Q2）：`cfg_param_schema_service` 把它当机器配置校验的首选真源，空值会静默降级到旧目录。迁移在 upgrade 时读取 `console/backend/app/seed_data/param_schemas.json`（按 key 匹配补插行的 param_schema；文件缺失或 key 不存在则留空 `{}` 并 warning，不阻断迁移），避免迁移常量膨胀。
- 同时更新 `alembic/sql/init-postgresql.sql` / `init-sqlite.sql`：`mdl_backend` 建表语句补 5 列 + 相同预置 INSERT。
- `model_cards.json` 的 backends 段与 seed_service 逻辑**不动**（空表播种链路保持兼容；迁移插完后 apply_seeds 的空表分支自然跳过）。

### D5 — 后端 API（新 router `mdl_backends.py`，前缀 `/api/v1/backends`）

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/backends` | console:model:query | 列表（支持 `kind` 过滤），返回全字段 |
| GET | `/backends/{backend_name}` | console:model:query | 详情（含 param_schema） |
| POST | `/backends` | console:model:write | 新建（source=user；重复名 409） |
| PUT | `/backends/{backend_name}` | console:model:write | 按 D1 规则更新；只处理 payload 显式传入的字段（`exclude_unset` 语义，同 provider PUT）；非 user 行的 payload **显式包含**任何同步字段 → 403 forbidden（builder check 裁决 Q3）；`backend_name` 不可改名（builder check 裁决 Q6） |
| DELETE | `/backends/{backend_name}` | console:model:write | 按 D1 删除保护；403/404 语义同现有 provider router |

- 既有 `GET /models/backends/{backend_name}` 与 `GET /models` **保留不动**（前端 ModelsView 现有依赖零变更）；新前端改用 `/backends` 系列后旧端点可留作兼容。
- `repo.upsert_backend` 增加 `source=user` 跳过逻辑（唯一行为变更点）。
- Pydantic schema：`MdlBackendCreate` / `MdlBackendUpdate`（校验 kind ∈ {stt,llm,tts,vad}、backend_name 非空且建议 `kind.` 前缀、capabilities dict、param_schema dict、status 枚举）。

### D6 — 卡片标签页关联能力

- 新建/编辑卡片表单的 provider、backend 均改为**下拉**（数据源 `store.providers` 与新 `/backends` 列表），沿用现有 `createModelForm` 字段。
- **编辑现有卡片时 `backendName` 仍只读**（尊重 `update_card_metadata` 的白名单语义，pipeline/agent 上报字段不让控制台改；新建卡片仍可选）。UI 在编辑态给 hint 说明。
- 卡片 Tab 现有：KPI、kind/provider 过滤、详情弹窗（load params / schema / deployments / verify）、受管开关、同步/采集按钮——全部原样保留进 `CardTab.vue`。

### D7 — 前端 store / api 扩展

- `api/models.ts` 新增 `BackendRow`（含新 5 字段）、`listBackends()`、`createBackend()`、`updateBackend()`、`deleteBackend()`。
- `stores/models.ts`：`backends` 数据源切到 `listBackends()`（一次拉全量替代逐个 `getBackend`）；新增 create/update/removeBackend 动作，成功后本地即时更新；错误走现有 `error` + toast 模式。
- 删除供应商/后端后若当前过滤命中则回落 'all'（沿用 `removeProvider` 现有做法）。

### D8 — i18n / 校验 / 反馈

- `zh-CN` / `en-US` 各新增 `models.tabs.*`、`models.backend.*` 键。
- 表单校验（三 Tab 统一）：必填项空值提交被拦 + 字段级错误文案；数字范围（vram_mb ≥ 0、timeout_sec 0–600 已有）；backend_name / provider_id / model_id 唯一性冲突展示后端 409 文案。
- 所有写操作成功/失败均有 toast；失败时弹窗保持打开并展示 `store.error`。

## 5. 交给实现者的细节

- 迁移 0050 的 39 条常量数据以 `backend_registry.py` 当前注册表为准逐条抄录（含 `vram_mb` 已实测的 firered 系数值）；不能确定的 vram_mb 填 NULL。
- SQLite 迁移走 `batch_alter_table`（同 0042 先例）；`downgrade()` 只删列不回滚数据。
- init SQL 更新须同时覆盖 postgresql 与 sqlite 两个文件（JSON 字面量注意 `'{}'::json` vs `'{}'`）。
- 前端测试：为 `BackendTab` / `ProviderTab` / store 新动作补 vitest（mock api 层）；后端为 router CRUD + D1 权限矩阵 + upsert 跳过逻辑补 pytest（`console/backend/tests/unit`，参照 test_seed_service / test_model_sync 风格）。
- 组件拆分后 `ModelsView.vue` 保持导入路径与现有 spec 兼容；`models.viewmodel.ts` 的纯函数继续共享。

## 6. 兼容性清单（不改的东西）

- `/models`、`/models/sync`、`/models/backends/{name}`、`/providers` 全部既有端点行为。
- agent 上报链路（`upsert_backend` 除 source=user 跳过外零变更）。
- `seed_service.apply_seeds` / `sync_model_cards_from_seed`。
- 权限模型（不新增权限码）。
- 现有卡片 CRUD 语义（backend_name 编辑态只读）。

## 7. Builder check 裁决记录（2026-12-16 审稿人回访，全部由作者裁决）

| # | 问题 | 裁决 |
|---|---|---|
| 1 | 被引用 backend 的删除语义（FK SET NULL 在 NOT NULL 列上会 IntegrityError） | 任何被卡片引用的行一律 403，不动列约束 |
| 2 | 迁移是否预置 param_schema | 预置：upgrade 时读 `seed_data/param_schemas.json`，缺失留空并 warning |
| 3 | PUT 403 判定口径 | `exclude_unset`：只看 payload 显式传入的字段，前端只发改动项 |
| 4 | 迁移补插行的 source | `builtin_seed` |
| 5 | user 行被 agent 上报撞名时的可观测性 | 跳过覆盖 + 不刷 synced_at + loguru warning，无 UI 标记 |
| 6 | user 行 backend_name 可否改名 | 不可改名（PUT 不接受该字段） |

