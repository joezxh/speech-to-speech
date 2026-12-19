# ModelsView 三标签页改造实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 模型注册页改为「供应商 / 后端 / 模型卡片」三 Tab；`mdl_backend` 补 5 个管理列 + 新增完整 CRUD API + 迁移预置 39 个已实现后端；卡片 Tab 功能零损失迁移。

**Architecture:** 后端沿用 provider 模块的「router → repository → ORM」分层照抄风格；前端沿用 ModelsView 现有「chips + dialog + pinia store + viewmodel 纯函数」体系，把页面拆成 3 个子组件，`ModelsView.vue` 退化为壳。数据变更后 store 本地即时更新，不整页重拉。

**Tech Stack:** FastAPI + SQLAlchemy + Alembic（PG/SQLite 双方言）、Vue 3 `<script setup>` + pinia + vitest、pytest。

**Spec:** `docs/superpowers/specs/2026-12-16-modelsview-three-tabs-design.md`（实现者须先读 spec，本计划只补「exact files / exact names / exact values」）。

## Global Constraints

- 不新增任何 npm/pip 依赖；不引入 UI 组件库；Tab 用现有 chips 类（`.chips` / `.chip.active`）。
- 权限码只复用 `console:model:query`（读）与 `console:model:write`（写），不新增权限码。
- 既有端点行为不变：`/models`、`/models/sync`、`/models/backends/{name}`、`/providers`、`seed_service.apply_seeds`、agent 卡片上报链路。唯一允许的行为变更是 `upsert_backend` 对 `source=user` 行跳过（Task 3）。
- 同步字段集合固定为：`kind / config_prefix / vram_mb / capabilities / required_extra / param_schema`（Python 侧列名）。
- 迁移 0050 的 SQLite 路径必须走 `batch_alter_table`（0042 先例）；`alembic/sql/init-postgresql.sql` 与 `init-sqlite.sql` 必须同步更新（JSON 字面量：PG `'{}'::json`，SQLite `'{}'`）。
- i18n：每个 UI 文案键同时加到 `console/frontend/src/i18n/locales/zh-CN/models.ts` 与 `en-US/models.ts`。
- 提交信息用 `feat:` / `test:` / `refactor:` 前缀，每个 Task 一个 commit。

## Review Focus

1. **agent 同步覆盖用户编辑** — user 行被 agent 上报撞名时元数据必须原样保留且 `synced_at` 不刷新（Task 3 测试钉住）。
2. **被卡片引用的 backend 被删** — 必须 403，绝不能走到 FK（`mdl_card.backend_name` NOT NULL，PG 上 SET NULL 会 IntegrityError）（Task 3/4 测试钉住）。
3. **合法私有字段编辑被误杀 403** — PUT 按 `exclude_unset` 口径：payload 未显式包含同步字段就不判越权；只改 notes 必须成功（Task 3/4 测试钉住）。
4. **迁移重复执行副作用** — 0050 重复 upgrade 不重复插行、不改既有行（幂等 INSERT WHERE NOT EXISTS；Task 2 测试钉住）。
5. **卡片 backend_name 编辑态回归** — `update_card_metadata` 的只读语义不得被本次改动破坏（Task 4 API 测试断言 PUT /models/{id} 带 backendName 时值不变）。

---

### Task 1: MdlBackend ORM 扩列 + `backend_json` 输出扩展

**Files:**
- Modify: `console/backend/app/models/mdl_registry.py`（MdlBackend 类）
- Modify: `console/backend/app/repositories/mdl_registry_repository.py`（`backend_json()`，194-201 行附近）
- Test: `console/backend/tests/unit/test_mdl_backend_repository.py`（新建）

**Interfaces:**
- Consumes: 无（起点任务）。
- Produces: `MdlBackend` 新属性 `display_name / description / notes / status / doc_url`（str，除 doc_url 可空）；`backend_json(row) -> dict` 新增键 `displayName / description / notes / status / docUrl`。Task 2/3/4、Task 5 依赖这些键名。

- [ ] **Step 1: 写失败测试** `tests/unit/test_mdl_backend_repository.py`：

```python
def test_backend_json_includes_console_fields(db_session):
    row = MdlBackend(backend_name="stt.demo", kind="stt", display_name="演示后端",
                     description="一句话", notes="备注", status="implemented", doc_url=None)
    db_session.add(row); db_session.commit()
    data = repo.backend_json(row)
    assert data["displayName"] == "演示后端"
    assert data["status"] == "implemented"
    assert data["docUrl"] is None
```

- [ ] **Step 2: 跑测试确认失败**：`cd console/backend && python -m pytest tests/unit/test_mdl_backend_repository.py -v` → FAIL（`display_name` 属性不存在）。
- [ ] **Step 3: 实现** — MdlBackend 加 5 列：`display_name/description/notes` 均 `String(128/512/1024), nullable=False, default=""`；`status` `String(16), nullable=False, default="implemented"`；`doc_url` `String(512), nullable=True`。`backend_json()` 补 5 个 camelCase 键。
- [ ] **Step 4: 跑测试通过**（同 Step 2 命令）→ PASS。
- [ ] **Step 5: Commit** `git add ... && git commit -m "feat: add console management columns to MdlBackend model"`

### Task 2: 迁移 0050（加列 + 预置 39 后端）+ init SQL 双文件

**Files:**
- Create: `console/backend/alembic/versions/0050_mdl_backend_console_fields.py`
- Modify: `console/backend/alembic/sql/init-postgresql.sql`、`console/backend/alembic/sql/init-sqlite.sql`
- Test: `console/backend/tests/unit/test_migration_0050.py`（新建，范式照抄 `test_migration_0036.py` 的 `_config()/_upgrade()`）

**Interfaces:**
- Consumes: Task 1 的 ORM 列。数据源：`console/backend/app/seed_data/model_cards.json` 的 `backends` 段（39 条，字段 `backendKey/kind/configPrefix/capabilities/requiredExtra/vramMb` 逐条抄录）与 `param_schemas.json`（key = backendKey）。
- Produces: 迁移内常量 `_BACKEND_ROWS: list[dict]`（键：`backend_key, kind, config_prefix, capabilities, required_extra, vram_mb, display_name, description`）；`_load_param_schemas() -> dict[str, dict]`（路径 `Path(__file__).resolve().parents[2] / "app" / "seed_data" / "param_schemas.json"`，缺失或坏 JSON 返回 `{}`）。Task 2 的测试直接引用这两个名字。

- [ ] **Step 1: 写失败测试** `test_migration_0050.py`：

```python
def test_data_rows_match_seed_json():          # importlib 加载 0050 模块
    assert len(mod._BACKEND_ROWS) == 39
    seed_keys = {b["backendKey"] for b in json.loads(model_cards.json 的 backends)}
    assert {r["backend_key"] for r in mod._BACKEND_ROWS} == seed_keys

def test_upgrade_adds_columns_and_seeds_backends(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    monkeypatch.setattr(database, "database_url", url)
    command.upgrade(_config(), "head")
    insp = sa.inspect(engine)  # mdl_backend 含 display_name/description/notes/status/doc_url
    # 行数 >= 39；抽查 llm.transformers 行 param_schema 非空（若 param_schemas.json 含该 key）、source='builtin_seed'、status='implemented'

def test_upgrade_is_idempotent(tmp_path, monkeypatch):
    # upgrade 两次，行数不变、既有行 updated 内容不变

def test_downgrade_drops_console_columns(tmp_path, monkeypatch): ...
```

- [ ] **Step 2: 跑测试确认失败**：`python -m pytest tests/unit/test_migration_0050.py -v` → FAIL。
- [ ] **Step 3: 实现迁移** — `revision="0050_mdl_backend_console_fields"`，`down_revision` = 0049 文件内 `revision` 常量值。upgrade：加 5 列（SQLite 走 batch）；读 param_schemas；对不存在于 `mdl_backend.backend_name` 的行逐条 `INSERT`（`source='builtin_seed'`、`status='implemented'`、`param_schema` 取 map.get(key, `{})`）。`display_name`/`description` 由实现者为 39 行各写一句中文（如 `llm.transformers → "Transformers 本地推理"`）。downgrade：只删 5 列。
- [ ] **Step 4: 更新 init SQL** — 两文件中 `mdl_backend` 建表语句补 5 列；其后补 39 行 INSERT（仿文件内既有种子 INSERT 风格，PG 用 `'{}'::json`）。
- [ ] **Step 5: 跑测试通过** + `python -m pytest tests/unit/test_schema_sql.py -v`（守护 init SQL 与 ORM 一致的既有测试）→ 全 PASS。
- [ ] **Step 6: Commit** `git commit -m "feat: migration 0050 seeds implemented backends with console fields"`

### Task 3: 仓储层 backend CRUD + upsert 跳过规则

**Files:**
- Modify: `console/backend/app/repositories/mdl_registry_repository.py`
- Test: `tests/unit/test_mdl_backend_repository.py`（追加）

**Interfaces:**
- Consumes: Task 1 的 ORM 列；spec D1 的 source 规则。
- Produces（Task 4 的 router 全部按这些签名调用）：

```python
SYNC_FIELDS = {"kind", "config_prefix", "vram_mb", "capabilities", "required_extra", "param_schema"}

def list_backends(db, *, kind: str = "") -> list[MdlBackend]
def count_cards_using_backend(db, backend_name: str) -> int
def create_backend(db, payload: dict) -> MdlBackend
    # payload 为 camelCase dict；重复名 raise ValueError("duplicate")；source="user"
    # backend_name 若缺 "." 前缀则补 f"{kind}."（与 upsert_card 行为一致）
def update_backend(db, backend_name: str, changes: dict) -> MdlBackend | None
    # changes 只含显式传入键（router 已 exclude_unset）；backendName 键一律忽略（不可改名）
    # 行 source != "user" 且 changes 与 SYNC_FIELDS 有交集 → raise ValueError("readonly_fields")
def delete_backend(db, backend_name: str) -> bool
    # count_cards_using_backend > 0 → raise ValueError("in_use")；无行返回 False
def upsert_backend(db, payload: dict) -> MdlBackend  # 修改既有函数
    # 既有行 source == "user" → loguru logger.warning(backend_name) 后原样返回，不覆盖任何字段、不刷 synced_at
```

- [ ] **Step 1: 追加失败测试**，至少覆盖：① create 重复名 ValueError；② 缺前缀自动补 `kind.`；③ 非 user 行 update 带同步字段 ValueError、只带 notes 成功；④ user 行 update 全字段成功；⑤ 被卡片引用的行 delete ValueError("in_use")、无引用行删除成功；⑥ upsert 遇 user 行：字段与 synced_at 均不变；⑦ upsert 遇 seed 行：元数据被覆盖（回归保护）。
- [ ] **Step 2: 跑测试确认失败**（同 Task 1 命令）。
- [ ] **Step 3: 实现**（签名/异常键严格按 Produces；`user` 判断用 `row.source == "user"`）。
- [ ] **Step 4: 跑测试通过** + `python -m pytest tests/unit/test_seed_service.py tests/unit/test_model_sync.py -v`（既有链路回归）→ 全 PASS。
- [ ] **Step 5: Commit** `git commit -m "feat: backend repository CRUD with source-based edit rules"`

### Task 4: Pydantic schema + `/api/v1/backends` router + 注册

**Files:**
- Create: `console/backend/app/schemas/mdl_backend.py`
- Create: `console/backend/app/routers/mdl_backends.py`
- Modify: `console/backend/app/core/router_registry.py`（import 并 `app.include_router(mdl_backends.router)`，紧跟 mdl_providers 之后）
- Test: `console/backend/tests/integration/test_backends_api.py`（新建，`_client/_headers` 助手照抄 `test_providers_api.py:13-30`）

**Interfaces:**
- Consumes: Task 3 的仓储函数与异常键。
- Produces: HTTP 契约（Task 5 前端按此实现）——

```
GET    /api/v1/backends?kind=            → ok({"items": [backend_json...], "total": n})
GET    /api/v1/backends/{backend_name}   → ok(backend_json) | 404 not_found
POST   /api/v1/backends                  → ok(backend_json) | 409 conflict | 422 校验
PUT    /api/v1/backends/{backend_name}   → ok(backend_json) | 403 forbidden(readonly_fields) | 404
DELETE /api/v1/backends/{backend_name}   → ok({"deleted": true, "backendKey": ...}) | 403 forbidden(in_use) | 404
```

`app/schemas/mdl_backend.py`：

```python
class MdlBackendCreate(BaseModel):
    backendName: str                      # min_length=1
    kind: Literal["stt", "llm", "tts", "vad"]
    displayName: str = ""
    description: str = ""
    configPrefix: str = ""
    vramMb: int | None = None
    capabilities: dict = {}
    requiredExtra: str | None = None
    paramSchema: dict = {}
    status: Literal["implemented", "planned", "deprecated"] = "implemented"
    docUrl: str | None = None
    notes: str = ""

class MdlBackendUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")   # backendName 混入 → 422
    kind: Literal["stt", "llm", "tts", "vad"] | None = None
    # 其余字段同 Create，全部 Optional（含 None 默认）
```

Router 语义（照抄 mdl_providers.py 的结构）：查询权限 `console:model:query`、写权限 `console:model:write`；`create_backend` 捕 `ValueError("duplicate")`→409；`update_backend` 捕 `ValueError("readonly_fields")`→403、未找到→404；`delete_backend` 捕 `ValueError("in_use")`→403、未找到→404；`payload.model_dump(exclude_unset=True)` 后才进仓储。

- [ ] **Step 1: 写失败集成测试**，至少覆盖：① admin GET 列表含预置行（`llm.transformers` 存在且带 `paramSchema`）；② admin POST 新建成功且响应 `source=="user"`；③ 重复 POST → 409；④ operator POST → 403（权限）；⑤ admin PUT seed 行只带 `notes` → 200 且 `notes` 已变；⑥ admin PUT seed 行带 `kind` → 403；⑦ admin PUT user 行带 `vramMb` → 200；⑧ DELETE 被卡片引用行（先 POST /models 建卡引用）→ 403；⑨ DELETE 无引用行 → 200；⑩ 回归：`PUT /api/v1/models/{id}` 带 `backendName` → 200 且响应中 backendName 不变。
- [ ] **Step 2: 跑测试确认失败**：`python -m pytest tests/integration/test_backends_api.py -v` → FAIL（404 路由不存在）。
- [ ] **Step 3: 实现 schema + router + 注册**。
- [ ] **Step 4: 跑测试通过** + 全量 `python -m pytest tests/unit tests/integration/test_providers_api.py tests/integration/test_models_api.py -v` → PASS。
- [ ] **Step 5: Commit** `git commit -m "feat: /api/v1/backends CRUD with source-aware edit rules"`

### Task 5: 前端 api + store 扩展

**Files:**
- Modify: `console/frontend/src/api/models.ts`
- Modify: `console/frontend/src/stores/models.ts`
- Test: `console/frontend/src/stores/models.spec.ts`（新建）

**Interfaces:**
- Consumes: Task 4 的 HTTP 契约。
- Produces（Task 6/7/8 组件按此消费）：

```ts
export interface BackendRow {
  backendKey: string; name: string; kind: string; configPrefix: string
  vramMb: number | null; capabilities: Record<string, unknown>
  requiredExtra: string | null; paramSchema: Record<string, unknown>
  displayName: string; description: string; notes: string
  status: string; docUrl: string | null; source: string; syncedAt: string | null
}
export interface BackendCreatePayload { backendName: string; kind: 'stt'|'llm'|'tts'|'vad'
  displayName?: string; description?: string; configPrefix?: string; vramMb?: number | null
  capabilities?: Record<string, unknown>; requiredExtra?: string | null
  paramSchema?: Record<string, unknown>; status?: string; docUrl?: string | null; notes?: string }
export type BackendUpdatePayload = Omit<Partial<BackendCreatePayload>, 'backendName'>

export function listBackends(kind?: string): Promise<{ items: BackendRow[]; total: number }>   // GET /backends
export function createBackend(body: BackendCreatePayload): Promise<BackendRow>                 // POST /backends
export function updateBackend(key: string, body: BackendUpdatePayload): Promise<BackendRow>    // PUT /backends/{key}
export function deleteBackend(key: string): Promise<{ deleted: boolean; backendKey: string }>  // DELETE /backends/{key}
```

store（`useModelsStore`）：
- `backends` 类型改 `BackendRow[]`；`loadBackends()` 改为一次 `listBackends()` 全量替换（删除旧的逐 key `getBackend` 循环）；`backendByName` 计算属性保持（键 `backendKey`）。
- 新动作：`createBackend(payload) → BackendRow | null`（成功 push 并返回）、`updateBackend(key, payload) → BackendRow | null`（按 backendKey 原位替换）、`removeBackend(key) → boolean`（本地过滤；当前卡片过滤 providerId 逻辑不动）。错误一律写 `error.value`（`messageOf` 既有函数）。
- `BackendDetail` 旧接口保留导出（避免其他引用点编译错误），但 `getBackend` API 函数可保留不调用。

- [ ] **Step 1: 写失败 spec** `models.spec.ts`（pinia `createPinia`+mock `@/api/models`）：create 成功 push、失败 error 非空返回 null；update 原位替换；remove 后 `backends` 不含该 key。
- [ ] **Step 2: 跑失败**：`cd console/frontend && npx vitest run src/stores/models.spec.ts`。
- [ ] **Step 3: 实现** api 函数与 store 动作（上面签名）。
- [ ] **Step 4: 跑通过** + `npx vitest run src/stores` 全绿。
- [ ] **Step 5: Commit** `git commit -m "feat: frontend models api and store backend CRUD"`

### Task 6: ProviderTab 组件抽取

**Files:**
- Create: `console/frontend/src/components/models/ProviderTab.vue`
- Modify: `console/frontend/src/i18n/locales/zh-CN/models.ts`、`en-US/models.ts`（新增 `models.tabs` 与本组件所需键）
- Test: `console/frontend/src/components/models/ProviderTab.spec.ts`（新建）

**Interfaces:**
- Consumes: 既有 store provider 动作（`createProvider/updateProvider/removeProvider`、`providers/providerCounts`）。
- Produces: 无 props / 无 emits 的自足组件（数据直连 store），Task 9 直接挂载。

- [ ] **Step 1: 写冒烟 spec**：mock store 后 mount → 渲染出 provider 行；点击新建按钮 → dialog 打开且 providerId 为空提交被拦（必填校验文案出现）。
- [ ] **Step 2: 跑失败**：`npx vitest run src/components/models/ProviderTab.spec.ts`。
- [ ] **Step 3: 实现** — 把 ModelsView.vue 现有 provider-toolbar 的"chip 过滤 + 图标按钮"改造成**表格列表**（列：providerId / 名称 / 类型 / baseurl / 超时 / 备注 / 操作），行内 `编辑` / `删除` 按钮替代全局图标按钮；新建/编辑弹窗与删除确认弹窗从 ModelsView.vue **原样搬入**（`providerForm`、`openProviderCreate/Edit`、`saveProvider`、删除确认 `confirmPayload` 模式）；`self` 行编辑/删除禁用（沿用现有 cannotEditSelf/cannotDeleteSelf 提示）。表单校验沿用现有 required + maxlength，错误显示 `store.error`。i18n 键：`models.tabs.providers`、`models.provider.col*`（列名）、`models.provider.confirmDelete`（引用计数文案已有 deleteBody 可复用）。
- [ ] **Step 4: 跑通过**。
- [ ] **Step 5: Commit** `git commit -m "refactor: extract provider tab with full CRUD list UI"`

### Task 7: CardTab 组件抽取（功能零损失迁移 + 关联下拉补齐）

**Files:**
- Create: `console/frontend/src/components/models/CardTab.vue`
- Modify: `console/frontend/src/i18n/locales/{zh-CN,en-US}/models.ts`
- Test: `console/frontend/src/components/models/CardTab.spec.ts`（新建）

**Interfaces:**
- Consumes: store 的卡片动作（`load/createModel/saveMetadata/toggleManaged/sync/syncFromMachines/collect`）、`models.viewmodel.ts` 全部纯函数、`ModelEditForm` / `MachineCollectDialog` / `SyncResultDialog` 组件、Task 5 的 `store.backendByName`。
- Produces: 自足组件；新建卡片表单里 provider/backend 改为下拉（数据源 `store.providers` 与 `store.backends`）。

- [ ] **Step 1: 写冒烟 spec**：mock store（预置 2 行卡片 + 1 backend）→ 渲染表格行；打开新建弹窗 → provider/backend 为 select 且选项来自 store。
- [ ] **Step 2: 跑失败**。
- [ ] **Step 3: 实现** — 从 ModelsView.vue **整块搬移**：kind/provider chips 过滤、卡片表格（含分页 `page/pageSize/goPage`）、详情 dialog（load params / schema / deployments / verify）、新建 dialog、`ModelEditForm` 编辑态、同步/采集按钮与两个 dialog。改动仅两处：① `createModelForm.backendName` 与 `providerId` 的 input 改 `<select>`（backend 选项 `store.backends` 的 backendKey，provider 选项沿用现有 `store.providers` 循环）；② 编辑态（detailMode==='edit'）走 `ModelEditForm` 不变。**不新增**卡片 backendName 的编辑能力（spec D6：只读语义保留）。
- [ ] **Step 4: 跑通过** + `npx vitest run src/views` 确认 ModelsView 既有 spec（若存在）未破坏。
- [ ] **Step 5: Commit** `git commit -m "refactor: extract card tab from ModelsView with linked selects"`

### Task 8: BackendTab 组件（新建管理界面）

**Files:**
- Create: `console/frontend/src/components/models/BackendTab.vue`
- Modify: `console/frontend/src/i18n/locales/{zh-CN,en-US}/models.ts`
- Test: `console/frontend/src/components/models/BackendTab.spec.ts`（新建）

**Interfaces:**
- Consumes: Task 5 的 store 动作（`backends/createBackend/updateBackend/removeBackend`）；spec D1 规则。
- Produces: 自足组件。

- [ ] **Step 1: 写失败 spec**：① 渲染 kind 过滤 chips（all/stt/llm/tts/vad）与行；② 新建弹窗：backendName/kind 为空提交被拦；③ 编辑 seed 行（source!=='user'）→ kind/configPrefix/vramMb/capabilities/paramSchema 控件 disabled 且显示只读 hint；④ 编辑 user 行 → 同步字段可编辑；⑤ 行删除按钮 → 确认弹窗显示引用数文案。
- [ ] **Step 2: 跑失败**。
- [ ] **Step 3: 实现** —
  - 表格列：backendKey(mono) / display_name / kind(tag) / status(tag: implemented=ok, planned=warn, deprecated=bad) / config_prefix / vram(GiB，`formatVram` 换算) / 参数数（`Object.keys(paramSchema).length`） / source / syncedAt / 操作。
  - 编辑弹窗按 `source==='user'` 切换字段可用性；PUT payload **只发改动过的字段**（diff 表单初值，spec Review Focus 3）。
  - 删除确认文案含被卡片引用数（`count_cards_using` 不另开 API——前端用 store 里卡片行 `rows.filter(r => r.backendName === key).length` 计算）；403/404/409 错误文案展示 `store.error`。
  - 新建表单：backendName 必填 + kind 必选（`KIND_OPTIONS` 复用）+ paramSchema 用 JSON textarea（非法 JSON 提交被拦并提示）。
  - `upsert` 提示：agent/seed 行详情区显示「由种子/Agent 同步维护」hint（i18n `models.backend.syncedHint`）。
- [ ] **Step 4: 跑通过**。
- [ ] **Step 5: Commit** `git commit -m "feat: backend tab with source-aware CRUD UI"`

### Task 9: ModelsView 壳改造 + 全量验证

**Files:**
- Modify: `console/frontend/src/views/ModelsView.vue`
- Modify: `console/frontend/src/i18n/locales/{zh-CN,en-US}/models.ts`（`models.tabs` 若未在 Task 6 加齐）

**Interfaces:**
- Consumes: Task 6/7/8 三个组件；store 的 `load/collect`（壳仍负责 onMounted 初始化）。
- Produces: 最终页面。

- [ ] **Step 1: 改造 ModelsView.vue** — 保留 `page-head` 与 KPI 四格（第 2 格改用 `store.backends.length` 与有 paramSchema 的计数）；KPI 下加 Tab chips（`activeTab = ref<'providers'|'backends'|'cards'>('cards')`，默认卡片）；`<ProviderTab v-show="activeTab==='providers'" />` 等（`v-show` 保留组件状态，避免切 Tab 重置分页/弹窗）；删除已搬空的旧代码（provider 弹窗、卡片表格、相关函数与样式中已无引用的部分）。onMounted 保持 `store.load(); store.collect(); cluster/machine 预取` 不变。
- [ ] **Step 2: 全量前端验证**：`cd console/frontend && npx vitest run` → 全绿；`npm run build`（若仓库此包 build 可用）确认无新增类型错误。
- [ ] **Step 3: 全量后端验证**：`cd console/backend && python -m pytest tests/unit tests/integration -v` → 全绿。
- [ ] **Step 4: 手工冒烟（可选但建议）**：起 console，核对三 Tab 切换、后端新建→列表即时出现、seed 行编辑只读态、删除被引用后端 403 提示。
- [ ] **Step 5: Commit** `git commit -m "feat: three-tab model registry page"`
