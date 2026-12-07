# 参数元数据管理页面设计

> 日期：2026-12-07
> 状态：设计已确认，待实现
> 范围：`console/backend` 配置读取链路改造 + `console/frontend` 部署参数页 Tab 集成

---

## 1. 背景与目标

### 1.1 现状

`docs/scene/parameter-catalog.yaml` 是参数元数据的单一事实源，两个独立入口读取它的两个段：

| 入口 | 读取段 | 条目数 | 消费方 |
|---|---|---|---|
| `app/config/_schema.py` | `console_parameters` | 58 | `ConfigStore` → `cfg_config` 表白名单 |
| `app/services/catalog_service.py` | `parameters` | 228 | 发布校验 / 文档渲染 / `GET /api/v1/catalog` |

元数据已通过迁移 `0044_meta_catalog` 落库为 `meta_catalog_entry`（228 行）与 `meta_catalog_console_entry`（58 行），中文注释由 `0045_refresh_comments_0044` 刷新。但**两张表尚无 ORM 模型文件**，且**读取链路完全没接数据库**：

- `_schema.py` 在模块导入时一次性从 YAML 派生 `ITEMS`、`_BY_KEY`、`_BY_SECTION_ATTR`，之后进程内永不刷新。
- `catalog_service.load()` 只读文件，按 `(path, mtime)` 缓存。
- `ConfigStore.get_raw()` 是 DB → env 两级，缺「文件」这一层。

### 1.2 目标

1. 新增参数元数据管理页面，对两张元数据表做全生命周期维护（新增 / 编辑 / 软删 / 恢复 / 查询 / 展示 / 导出）。
2. 与现有部署参数页面通过 Tab 整合在同一页面框架下，交互与风格统一。
3. 配置获取改为分级拉取：**参数值三级**（DB → 文件 → env），**元数据两级**（DB → 文件）。
4. 分层测试：pytest + vitest + 浏览器实测。

### 1.3 非目标

- `/console/machines` 保持机器列表不变，不塞元数据 Tab（元数据与机器语义无关）。
- 不引入 Redis / 事件总线等新中间件。
- 不做按机器 ACL（代码库只有 `admin` / `operator` 两个角色）。

---

## 2. 已确认的决策

| # | 决策点 | 结论 |
|---|---|---|
| 1 | 页面布局 | 方案 C：`DeployView` 加第 5 个 Tab，段内二级切换（parameters / console），右侧抽屉编辑 |
| 2 | 三级拉取范围 | 参数值走三级（DB → 文件 → env）；元数据走两级（DB → 文件）。元数据的 `type`/`choices`/`effect`/`exposure`/`risk`/`source_ref` 在 env 里不存在，env 只能给「值」 |
| 3 | 值链路第二级读谁 | 读 YAML 的 `console_parameters[].default`（不是元数据表的 `default_value`） |
| 4 | 写入语义 | DB 升为真源，YAML 降为初始种子 + 备份快照 |
| 5 | 元数据刷新 | 懒加载 + TTL 缓存 + 写后失效（对齐 `ConfigStore` 现有 2s TTL 模式） |
| 6 | 删除语义 | 软删除 + `is_deleted` 列，部分唯一索引 |
| 7 | 权限 | 新增 `console:catalog:query`（admin+operator）/ `console:catalog:write`（admin only） |
| 8 | 测试方式 | pytest + vitest + 浏览器实测（含多分辨率截图） |

### 2.1 决策 3 的语义边界（重要）

值链路第二级读 YAML 的 `default`，因此：

- 前端编辑 `meta_catalog_console_entry.default_value` **只改元数据展示**，不改值链路第二级。
- 要让新默认值对「从未在 `cfg_config` 里配置过的键」生效，需走「导出为 YAML」端点覆盖文件，或直接写 `cfg_config`。

YAML 在两条链路里都是「出厂种子 / 回退」角色，DB 是真源。这一语义必须在实现与测试中保持一致。

---

## 3. 后端设计

### 3.1 表结构变更（迁移 `0046_meta_catalog_crud`）

两张表各加 3 列，打破原先的 immutable 假设：

| 列 | 类型 | 说明 |
|---|---|---|
| `is_deleted` | `BOOLEAN NOT NULL DEFAULT FALSE` | 软删标记 |
| `deleted_at` | `TIMESTAMPTZ NULL` | 删除时刻 |
| `updated_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | CRUD 需要更新时间 |

唯一约束改为**部分唯一索引**（`WHERE is_deleted = FALSE`），否则软删一行后同名键无法重建：

```sql
ALTER TABLE meta_catalog_entry DROP CONSTRAINT uq_meta_catalog_entry_stage_backend_name;
CREATE UNIQUE INDEX uq_meta_catalog_entry_stage_backend_name
    ON meta_catalog_entry (stage, backend, name) WHERE is_deleted = FALSE;

ALTER TABLE meta_catalog_console_entry DROP CONSTRAINT uq_meta_catalog_console_entry_stage_name;
CREATE UNIQUE INDEX uq_meta_catalog_console_entry_stage_name
    ON meta_catalog_console_entry (stage, name) WHERE is_deleted = FALSE;
```

同时新增 ORM 模型 `app/models/meta_catalog.py`（`MetaCatalogEntry` / `MetaCatalogConsoleEntry`），并在 `app/models/__init__.py` 导入。

新增列的中文注释追加到 `app/models/comments.py`（唯一事实源），由**同形态的独立注释刷新迁移 `0047_refresh_comments_0046`** 落库——与 `0031_refresh_comments` / `0045_refresh_comments_0044` 保持一致的迁移形态，不把注释刷新塞进 `0046`。

### 3.2 元数据读取链路（两级：DB → 文件）

**`app/config/_schema.py`**

`ITEMS` / `_BY_KEY` / `_BY_SECTION_ATTR` / `CATALOG_OK` 从模块级常量改为懒加载 + 2s TTL 缓存：

```
_load_items():
  1. 查 meta_catalog_console_entry WHERE is_deleted = FALSE
     → 有任意行则整表采用，source = 'db'
  2. 表为空或读库失败 → _load_items_from_file(CATALOG_PATH)   → source = 'file'
  3. 都不可用 → ITEMS = ()，CATALOG_OK = False（保留现有降级语义）
```

**回退粒度是整表，不是逐键。** DB 有行就完全不看文件——不把 DB 与 YAML 逐键合并。理由：seed 脚本已把 58 条全量入库，逐键合并会让「DB 删了一行」变成「该键从 YAML 悄悄复活」，软删语义直接失效；`validate_catalog_schema.py` 的双向一致闸也是按整表比对设计的。

保持不变的对外契约：

- `item_by_key(key) -> ConfigItem | None`
- `item_for(section, attr) -> ConfigItem | None`
- `items_for_section(section) -> list[ConfigItem]`
- `coerce(item, raw)` / `render(item, value)`
- `ConfigItem` dataclass 字段与 `key` / `hot` property

新增：

- `invalidate() -> None` — 写端点调用后立即失效本进程缓存
- `catalog_source() -> Literal['db', 'file', 'none']` — 供状态接口与测试断言
- `file_default(key) -> str | None` — 暴露 YAML 的 `default`，供值链路第二级使用

`catalog_path()` 现有的多候选探测（含 `docs/scene/`）保持不变。

**`app/services/catalog_service.py`**

`load()` 同样 DB 优先，回退粒度同样是**整表**：

```
load():
  1. 查 meta_catalog_entry WHERE is_deleted = FALSE
     → 有任意行则整表采用，Catalog(available=True, path='db', entries=[...])
  2. 表为空或读库失败 → 现有文件路径 _read(default_path())
  3. 都不可用 → Catalog(available=False, hint=...)
```

- 缓存键从 `(path, mtime)` 扩为 `(source, version)`；DB 侧 version = `(count(*), max(updated_at))`
- 新增 `invalidate()`
- `Entry` dataclass 字段不变；DB 列 → `Entry` 的映射复用现有 `_entry()` 的字段语义
- `variant_keys` 在 DB 侧按相同规则计算（`llm.model_name` 在 qwen3 / responses-api 下各一条）

### 3.3 参数值读取链路（三级：DB → 文件 → env）

**`app/config/_store.py`** — `ConfigStore.get_raw()` 从两级扩到三级：

```
1. cfg_config.value                          → source = 'db'
2. YAML console_parameters[].default         → source = 'file'   ← 新增
3. pydantic-settings env 默认值               → source = 'env'
```

- 新增 `SOURCE_FILE = "file"`
- `get_raw(key) -> tuple[str, str]` 返回的 source 可为三值之一
- `get(key)` 在 `db` 和 `file` 两级都走 `coerce()`；非法值继续降级到下一级（沿用现有「库值非法回退」逻辑，并记 warning）
- `snapshot()` 的 `source` 字段可返回三值之一
- `source_summary() -> Literal['db', 'file', 'env', 'mixed']`
- TTL 缓存与 `invalidate()` 逻辑不变

### 3.4 CRUD 端点（新增 `app/routers/meta_catalog.py`）

```
GET    /api/v1/meta-catalog/entries              列表
GET    /api/v1/meta-catalog/entries/{id}         详情
POST   /api/v1/meta-catalog/entries              新增
PUT    /api/v1/meta-catalog/entries/{id}         编辑
DELETE /api/v1/meta-catalog/entries/{id}         软删
POST   /api/v1/meta-catalog/entries/{id}/restore 恢复
GET    /api/v1/meta-catalog/export               导出为 YAML
```

列表查询参数：

| 参数 | 说明 |
|---|---|
| `source` | `parameters` 或 `console`，必填（两段字段不同，不可混表） |
| `stage` | 按 stage 过滤 |
| `backend` | 按 backend 过滤（仅 parameters 段有效） |
| `exposure` | 按 exposure 过滤 |
| `q` | 模糊搜索 `name` / `what` / `source_ref` |
| `include_deleted` | 是否含软删行，默认 `false` |
| `page` / `page_size` | 分页，默认 `page_size=50`，上限 200 |

约束：

- 读端点 `require_permission('console:catalog:query')`，写端点 `require_permission('console:catalog:write')`
- 写后调 `_schema.invalidate()` + `catalog_service.invalidate()`，保证本进程立即生效
- 写操作记 `OpsAuditRepository`（只记字段名不记值，沿用既有口径）
- 校验：`stage` / `name` / `type` / `exposure` 枚举合法性；`env_name` 在 console 段必填；`(stage, backend, name)` 唯一性检测需覆盖软删行冲突（软删行同名 → 409 并提示「已存在同名的已删除条目，可恢复」）
- `catalog_version` / `generated_from` / `generated_at` 由后端维护，不接受客户端提交
- 导出端点按 `source` 返回对应段的 YAML 文本；`source` 省略时返回完整文档（`parameters` 与 `console_parameters` 两段都含），保持 `schema` / `generated_from` / `generated_at` 头部，`Content-Type: application/x-yaml`

配套新增：

- `app/services/meta_catalog_service.py`
- `app/repositories/meta_catalog_repository.py`
- `app/schemas/meta_catalog.py`（Pydantic 请求 / 响应模型）

### 3.5 权限

`app/core/permissions.py` 追加两条，前端权限镜像同步：

```python
"console:catalog:query": frozenset({"admin", "operator"}),
"console:catalog:write": frozenset({"admin"}),
```

与 `console:pipeline-template:query/write` 同构。

### 3.6 现有脚本调整

| 脚本 | 调整 |
|---|---|
| `scripts/generate_catalog_seed_sql.py` | `TRUNCATE` + 全量重灌改为「仅当表为空时播种」（`INSERT ... ON CONFLICT DO NOTHING`），保护前端改动不被 CI 抹掉 |
| `scripts/validate_catalog_schema.py` | 一致性校验改为 DB ↔ pydantic-settings；YAML 只在表空的种子阶段参与 |

---

## 4. 前端设计

### 4.1 DeployView Tab 集成

`console/frontend/src/views/DeployView.vue` 现有 tabbar 是自研 button 组（L643-649），状态存在 `route.query.tab`。改动：

- tabbar 追加第 5 个按钮 `catalog`，`route.query.tab` 支持 `catalog`
- **catalog Tab 下隐藏机器选择器与 profile 选择器**——元数据与机器上下文无关，留着会误导
- **状态保持**：`v-if` 会销毁组件导致筛选 / 分页丢失，改用 `v-show` 或 `<KeepAlive>`，切走再切回保留状态
- `route.query.tab` 双向同步（沿用现有 watch 逻辑）；`route.query.src` 同步段内二级切换
- `/console/machines`（`InstancesView.vue`）保持不变

### 4.2 新增组件

**`components/deploy/DeployCatalogTab.vue`**

| 区域 | 内容 |
|---|---|
| 二级切换 | `parameters 228` / `console 58` 两个胶囊，同步 `route.query.src` |
| 筛选栏 | 搜索框（`name` / `what` / `source_ref`）+ stage 下拉 + backend 下拉（仅 parameters 段）+ exposure 下拉 + 「显示已删除」开关 |
| 表格 | parameters 段 8 列：stage / backend / name / type / effect / exposure / change_cost / 操作<br>console 段 7 列：stage / name / env / type / effect / exposure / 操作 |
| 分页 | 沿用现有分页样式 |
| 写按钮 | `+ 新增` 与行内「编辑 删除」仅 `auth.hasPermission('console:catalog:write')` 时渲染 |

两段列不同的原因：`backend` 是 parameters 段独有，`env` 是 console 段独有；混在一张宽表会产生大量空列。

软删行以删除线 + 「已删除」标签显示，操作列变为「恢复」。

**`components/deploy/CatalogEntryDrawer.vue`**

新增 / 编辑共用，右侧抽屉。字段按四组分区，避免长表单无结构：

| 分组 | parameters 段 | console 段 |
|---|---|---|
| 基础 | stage / name / backend / type | stage / name / env / type |
| 约束 | default / choices / required / source_priority | default / choices / minimum / maximum / required / source_priority |
| 语义 | effect / exposure / impact / change_cost / risk | effect / exposure / impact / change_cost / risk |
| 溯源 | what / scope / source_ref / anchor / product_baseline | what / source_ref |

- `type` / `effect` / `exposure` 用下拉（枚举值固定）
- `choices` / `source_priority` 用标签输入（逗号分隔）
- `catalog_version` / `generated_from` / `generated_at` 只读展示，不提交
- 前端本地校验 + 后端 400 错误按字段回显
- 删除需二次确认（提示「软删除，可恢复」）

### 4.3 API 与类型

- `api/metaCatalog.ts` — 沿用 `api/client.ts` 的 `api.get/post/put/delete` 封装（自动解包 `{code,message,data}`、`AppError` 错误对象），不新建 axios 实例
- `types/metaCatalog.d.ts` — 两段的条目类型、列表响应、请求 payload

### 4.4 i18n

`src/i18n/locales/zh-CN/deploy.ts` 与 `src/i18n/locales/en-US/deploy.ts` 同步新增：

- `deploy.tab.catalog`
- `deploy.catalog.*`（段名、列名、分组名、按钮、校验文案、错误提示、删除确认）

双语必须同时补齐，避免出现 en 占位符残留。

---

## 5. 测试设计

### 5.1 pytest

| 文件 | 覆盖 |
|---|---|
| `test_meta_catalog_service.py` | CRUD 全流程；软删 / 恢复；**部分唯一索引**（软删后同名可重建）；字段校验（stage / name / type / exposure / env_name）；权限 403（operator 写）/ 404；软删行同名冲突 409 |
| `test_config_tiers.py` | **值链路 8 组合矩阵**（DB 有/无 × 文件有/无 × env 有/无），逐个断言 `get_raw()` 返回的 `(value, source)`；非法 db 值降级到 file；非法 file 值降级到 env；`source_summary()` 四值 |
| `test_schema_lazy.py` | 元数据两级回退（DB 有 / DB 空 / DB 异常）；TTL 过期重载；`invalidate()` 立即生效；DB 不可用时 `CATALOG_OK` 与降级语义；`item_by_key()` 等对外契约不变 |
| `test_catalog_service_db.py` | parameters 段 DB 优先；`variant_keys` 在 DB 侧计算（`llm.model_name` 双 backend）；缓存 version 变化触发重载；`invalidate()` 生效 |

### 5.2 vitest

| 文件 | 覆盖 |
|---|---|
| `DeployCatalogTab.spec.ts` | 两段渲染列正确；段切换；筛选与分页联动；写按钮权限（operator 不渲染）；已删除开关 |
| `CatalogEntryDrawer.spec.ts` | 新增 / 编辑表单字段按段渲染；本地校验；提交 payload 正确；后端 400 字段回显 |
| `DeployView.tab.spec.ts` | 5 Tab 切换；`route.query.tab` / `src` 同步；**切走再切回筛选状态保留**（验证 `v-show` / `KeepAlive` 生效） |

### 5.3 浏览器实测

用 browser_use 跑真实页面，逐项截图留证：

1. `/console/deploy?tab=catalog` 打开，两段切换正常
2. Tab 切换流畅性：catalog ↔ params ↔ pipeline 往返，状态不丢、无闪烁
3. CRUD 端到端：新增一条 → 编辑 → 软删 → 打开「显示已删除」→ 恢复
4. 三级优先级现场验证：写 `cfg_config` 观察 source 从 `file` 变 `db`；清空该行观察回退到 `file` / `env`
5. 与 params Tab 无冲突：两边切换后 params Tab 的草稿 patch 仍在
6. 多分辨率截图：**1920×1080 / 1440×900 / 1024×768**，检查表格横向滚动、抽屉宽度、筛选栏换行

---

## 6. 风险与缓解

| 风险 | 缓解 |
|---|---|
| `_schema.py` 是 `ConfigStore` 的地基，改造可能带崩配置面 | 保留「目录不可用 → `ITEMS` 空 → 退回 env」的降级语义；对外契约（`item_by_key` 等）签名不变；`test_schema_lazy.py` 专门覆盖降级路径 |
| DB 成为真源后 YAML 与 DB 漂移 | `validate_catalog_schema.py` 改为校验 DB ↔ pydantic-settings；导出端点提供 YAML 备份能力 |
| 多副本部署下各副本缓存刷新时机不一致 | TTL 2s 有界；写端点只失效本进程缓存，其他副本靠 TTL 收敛（不做跨进程广播，符合「不引入新中间件」约束） |
| 软删行让唯一性检测变复杂 | 部分唯一索引 + 服务层显式冲突检测返回 409；`test_meta_catalog_service.py` 覆盖软删后重建与同名冲突两种场景 |
| 前端改 `default_value` 不影响值链路第二级，易误解 | 设计文档与导出端点说明中明确该语义；UI 上在 `default` 字段旁加提示文案 |

---

## 7. 实施顺序

1. 迁移 `0046_meta_catalog_crud`（加列 + 部分唯一索引）
2. 迁移 `0047_refresh_comments_0046`（`comments.py` 追加新列注释后刷新落库）
3. ORM 模型 + repository + service + schemas
4. `_schema.py` 懒加载改造 + `catalog_service.py` DB 优先改造
5. `ConfigStore` 三级链路改造
6. `routers/meta_catalog.py` + 权限码
7. 脚本调整（seed / validate）
8. pytest 覆盖后端
9. 前端 API + 类型 + i18n
10. `DeployCatalogTab.vue` + `CatalogEntryDrawer.vue` + DeployView Tab 集成
11. vitest 覆盖前端
12. 浏览器实测 + 多分辨率截图

每一步完成后跑对应测试，后端改动需先跑 `validate_catalog_schema.py` 确认一致性闸仍通过。
