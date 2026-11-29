# M2 引擎内部端点（`/internal/validate|catalog|graph`）实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **增量提示（2026-11-29）**：依据权威设计 §0.2 三轮修订（R12/R13），`/internal/catalog` 升级为目录 v2
> （`trunk_order`/`trunk_wiring`/`assembles_nodes`/`param_schema`/`settings_schema`/`rules`）、`/internal/graph` 的 edges 增补 `carries`，
> 以及新增 `GET /internal/model-cards`，已归入总计划 `2026-11-29-master-agent-channel-registry-node-editor.md` 的 **Task B1 / Task A1**。已落地部分不重做。

**Goal:** 在引擎 FastAPI app 上新增三个内部端点 `POST /internal/validate`、`GET /internal/catalog`、`GET /internal/graph`，全部走 `S2S_INTERNAL_TOKEN` fail-closed 鉴权（未配置 token → 503）。`/validate` 返回**完整**结构化诊断列表（而非首个错误）；`/catalog` 导出节点目录与后端目录；`/graph` 导出运行中 pipeline 的声明图 + 节点运行态，带 `spec_hash` / `boot_id`。M2 是 M1 之后首个**不改用户可见行为**的纯观测/校验增量（只读端点 + 离线校验），v1 加载与异常路径一字节不变。

**Architecture:** 新增纯模块 `pipeline/spec/introspection.py`，承载 `spec_hash()`、进程级 `BOOT_ID`、`validate_yaml()`、`build_catalog()`、`build_graph()`、`serialize_diagnostics()`——全部纯函数、可单测、不依赖 HTTP。`create_app()` 增加可选参数 `runtime_graph_provider: Callable[[], dict | None] | None = None`，在闭包内挂载三个路由，复用现有 `_internal_error` / `_bearer` 并抽出 `_require_internal_token(request)` 鉴权助手（三处共用，fail-closed 语义与 `/internal/sessions/update` 完全一致）。provider 在 `configured_runtime.build_configured_server`（同时持有 `config` 与 `pool`）注入；老路径 `s2s_pipeline` 不注入 → `/graph` 返回 503 `graph_unavailable`（console 走新路径，不受影响）。`/validate` 的完整诊断列表 = `collect_diagnostics`（纯，全量 node/composition/vram）+ 捕获 `validate_config` 首个结构性错误合并为一条 `CONFIGURATION_ERROR` 诊断（`_error` 是 fail-fast `NoReturn`，无法直接拿全量，故不重构核心校验——保证 v1 字节级不变）。

**Tech Stack:** Python 3.14、Pydantic v2、FastAPI/Starlette（现有 app）、标准库（`hashlib`/`uuid`/`dataclasses`/`hmac`）、PyYAML（已有依赖）、pytest + FastAPI `TestClient`（现有 `tests/` 平铺约定）。

**Spec:** `docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md`（§8.2 引擎内部端点契约、§8.1 console catalog 形状、§3.4 诊断码、§14 M2 验收 "端点契约测试"、§15 缺口 #4）。

## Global Constraints

- **v1 行为零变更**：M2 不改 `validate_config` / `load_config` / `_build_handlers` / 事件协议。`/validate` 对 v1 文档调用 `collect_diagnostics`（无 `nodes:` 时只出 composition/vram）+ 捕获 `validate_config` 异常，不改变启动时校验的异常签名。
- **fail-closed 鉴权**：三个端点未配置 `S2S_INTERNAL_TOKEN` 时一律返回 503 `internal_token_missing`；token 错误返回 401 `unauthorized`。与现有 `/internal/sessions/update`（websocket_router.py L1007-1011）字节级一致。
- **只读**：三个端点均不修改运行态、不触发重载、不写磁盘。`/graph` provider 是快照读取。
- **`/graph` 在 provider 缺失时返回 503**（`graph_unavailable`），不返回空图撒谎——与 token fail-closed 同哲学。
- **不引入新依赖**：用标准库 + 已有 FastAPI/PyYAML。
- 每个 commit 只 `git add` 本任务列出的文件——工作区存在无关未提交改动（CRLF 噪声），禁止 `git add -A` / `git add .`；提交前单独跑 `git diff --cached --name-only` 核对。
- 分支名与提交信息不得含 `codex`（AGENTS.md）。
- **eval 门槛（AGENTS.md）**：M2 是只读内部端点 + 离线校验，不触及音频路径 / LLM / prompt / tool-handling，故 tool_conversations 与 Big Bench Audio 不强制；但合并前跑一次全量回归（`tests/`）确认无新失败，并记录。若改动意外触及热路径，补跑 Big Bench Audio。

## Review Focus

1. **fail-closed 一致性**：token 未配置 → 503（不是 401/200）；三处端点共用同一鉴权助手，行为与 `/internal/sessions/update` 一致——Task C/D 测试钉住。
2. **`/validate` 返回完整列表**：一份含多个错误的文档，响应 `diagnostics` 长度 ≥ 1 且 `ok=False`；合法 v2 文档 `ok=True` 且 `diagnostics` 为空（或仅 warning）——Task A/D 钉住。
3. **`collect_diagnostics` 不抛异常**：`validate_yaml` 对畸形 YAML / 非 dict 顶层 / 缺字段必须返回结构化诊断而非 500——Task A 钉住。
4. **`/catalog` 形状稳定**：`{engine_version, node_types[], backends[], constraints[]}`，`node_types` 来自 `NODE_REGISTRY`，`backends` 来自加载的后端注册表，`constraints` 含 `vram_budget_gb` 与 `supported_schema`——Task A/D 钉住。
5. **`/graph` 声明图 + 运行态合并**：`nodes[].state` 含 `degraded`；`spec_hash` 对同一文档稳定、对不同文档不同；`boot_id` 进程内恒定——Task B/D 钉住。
6. **v1 不变性**：`tests/test_config.py` 与 handler 回归全绿——Task D 回归钉住。

---

### Task A: `pipeline/spec/introspection.py` — 纯核心（spec_hash / boot_id / validate_yaml / build_catalog / 诊断序列化）

**Files:**
- Create: `src/speech_to_speech/pipeline/spec/introspection.py`
- Test: `tests/test_introspection.py`（新建）

**Interfaces:**
- Consumes: `speech_to_speech.pipeline.spec.diagnostics.collect_diagnostics`、`speech_to_speech.pipeline.node_registry.NODE_REGISTRY`、`speech_to_speech.config`（`validate_config` / `ConfigDocument` / `_metadata`）、`speech_to_speech.__version__`
- Produces:
  - `BOOT_ID: str` — 模块 import 时生成一次的 `uuid.uuid4().hex`（进程级 boot 标识）。
  - `SUPPORTED_SCHEMA: tuple[int, ...] = (1, 2)`。
  - `spec_hash(document: Mapping[str, Any]) -> str` — `hashlib.sha256` 对 `json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False)` 的 hexdigest；对 dict 输入稳定、对键序不敏感。
  - `serialize_diagnostics(diags: list[Diagnostic]) -> list[dict]` — 用 `dataclasses.asdict`，`path`（tuple）转 list；输出键 `level/code/path/message/params`。
  - `validate_yaml(yaml_text: str, environ: Mapping[str, str] | None = None) -> dict` — 解析 YAML → dict；非 dict 顶层 / 解析失败 → 返回一条 `error` 级 `INVALID_YAML` 诊断（不抛）。调用 `collect_diagnostics(data, registries=_metadata()[-1])` 拿全量 node/composition/vram 诊断；再 try `validate_config(ConfigDocument(path=Path("<internal>"), data=data))` 捕获 `ConfigurationError`，转成一条 `error` 级 `CONFIGURATION_ERROR` 诊断合并（去重：若 collect 已含同 message 则不重复追加）。返回 `{"ok": bool, "engine_version": __version__, "supported_schema": list(SUPPORTED_SCHEMA), "diagnostics": serialize_diagnostics(all)}`；`ok` = 无 `level=="error"`。
  - `build_catalog() -> dict` — `{"engine_version": __version__, "node_types": [...], "backends": [...], "constraints": [...]}`；`node_types` = 对 `NODE_REGISTRY.values()` 每个 `NodeSpec` 取 `{type, impl, singleton, since, failure_policy, anchors, ports_in, ports_out}`（字段用 getattr 容错）；`backends` = 遍历 `_metadata()[-1]`（registries: kind→{name→BackendSpec}）拍平为 `[{kind, name, vram_mb}]`（vram_mb 缺失则 None）；`constraints` = `[{"kind":"vram_budget_gb","value": DEFAULT_PIPELINE_VRAM_GB}, {"kind":"supported_schema","value":[1,2]}]`。
  - `_metadata_registries()` helper — 薄封装 `config._metadata()` 返回 `registries`（最后一个元素），供 `validate_yaml`/`build_catalog` 复用；`_metadata` 可能触发后端注册表加载，调用幂等。

- [ ] **Step 1: 写失败测试** `tests/test_introspection.py`
  - `test_spec_hash_stable_and_order_independent`：两个键序不同但内容相同的 dict → hash 相等；内容不同 → 不等。
  - `test_boot_id_constant_within_process`：两次读 `BOOT_ID` 相等；是 32 位 hex。
  - `test_serialize_diagnostics_shape`：构造一个 Diagnostic，`serialize_diagnostics` 输出含 `level/code/path/message/params`，path 是 list。
  - `test_validate_yaml_valid_v2_ok`：用一份合法 v2 yaml（含 nodes），`validate_yaml` 返回 `ok=True`、`supported_schema==[1,2]`、`engine_version` 非空、`diagnostics` 无 error。
  - `test_validate_yaml_invalid_yaml_returns_diagnostic`：传 `"{{invalid"` → `ok=False`，diagnostics 含 `INVALID_YAML`，不抛异常。
  - `test_validate_yaml_bad_node_type_returns_error`：v2 doc 含未知 node type → `ok=False`，diagnostics 含对应 code（由 collect_diagnostics 产出）。
  - `test_validate_yaml_invalid_schema_version_structural`：`schema_version: 3` → `ok=False`，diagnostics 含一条 error（来自 validate_config 捕获，code `CONFIGURATION_ERROR`）。
  - `test_build_catalog_shape`：`build_catalog()` 返回含四个键；`node_types` 非空（NODE_REGISTRY 已注册 4 类）；`constraints` 含 `vram_budget_gb`；`backends` 每项含 `kind/name`。

- [ ] **Step 2: 运行确认失败**
  Run: `.venv\Scripts\python.exe -m pytest tests/test_introspection.py -v`
  Expected: FAIL（模块不存在 / 导入失败）

- [ ] **Step 3: 实现 `introspection.py`**
  按 Interfaces 实现。注意：`validate_yaml` 解析 YAML 用 `yaml.safe_load`；`environ` 参数 M2 暂不用于校验（`validate_config` 不读环境），保留入参以备 M3/M5，忽略即可但需在 docstring 注明。`build_catalog` 的 `_metadata()` 若在无后端环境报错需容错（返回空 backends，不抛）——先确认 `_metadata` 行为，若可能抛则 try/except 返回空。

- [ ] **Step 4: 运行确认通过**
  Run: `.venv\Scripts\python.exe -m pytest tests/test_introspection.py -v`
  Expected: PASS（8 个）

- [ ] **Step 5: ruff**
  Run: `.venv\Scripts\python.exe -m ruff check src/speech_to_speech/pipeline/spec/introspection.py tests/test_introspection.py`
  Expected: 无错误

- [ ] **Step 6: commit**（仅 introspection.py + test）
  两阶段：`git add` 显式路径 → 单独 `git diff --cached --name-only` 核对只含这两文件 → `git commit -F <msgfile>`。

---

### Task B: `build_graph()` — 声明图 + 运行态合并

**Files:**
- Modify: `src/speech_to_speech/pipeline/spec/introspection.py`（追加 `build_graph` + `_node_runtime_state`）
- Test: `tests/test_introspection.py`（追加 graph 用例）

**Interfaces:**
- Produces:
  - `build_graph(document: Mapping[str, Any], pool: list[Any]) -> dict` — 返回 `{"spec_hash": ..., "boot_id": BOOT_ID, "schema_version": sv, "nodes": [...], "edges": [...], "expected_divergence": False}`。
    - `schema_version` = `document.get("schema_version", 1)`。
    - 声明节点来源：trunk = 遍历 `document["pipelines"][*]["stages"]`（vad/stt/llm/tts → block_id），每个 stage 生成节点 `{id: <stage_role>, type: <stage_kind>, impl: <block.backend>, backend: <block.backend>, enabled: True}`（id 用 stage kind/role，与 M0 handler `node_id==角色名` 对齐；实现时先读 `_build_handlers` 确认 trunk handler 实际 `node_id` 值，若为 block_id 则改用 block_id——以运行态匹配为准）。attach = 遍历 `document.get("nodes", {})`，每个 `{id, type, impl: node.settings.impl 或 None, backend: None, enabled: node.get("enabled", True)}`。
    - 运行态合并：对 pool 中所有 unit 的 `unit.handlers`，按 `handler.node_id` 建索引；对每个声明节点，若找到匹配 handler，`state` = `_node_runtime_state(handler)`；否则 `state = {"status": "not_instantiated"}`。
    - `edges[]`：trunk 链 vad→stt→llm→tts（`{from, to}`），attach 节点按 `node.attach.node` 连到对应主干节点（`{from: attach_id, to: attach.node}` 或反向，按 spec 锚点语义——M2 先用 `{from, to}` 列表，方向以 "数据流出" 为准，实现时对齐 §3.1 attach 语义）。
  - `_node_runtime_state(handler: Any) -> dict` — `{"degraded": bool(getattr(handler, "degraded", False)), "errors": int(getattr(handler, "node_error_count", 0) or getattr(handler, "_node_error", 0)), "drops": int(getattr(handler, "drop_stale_count", 0) or 0)}`；全部 getattr 容错，缺省 0/False。实现时先读 `baseHandler.py` 确认 M0/M1 实际属性名（`degraded`、计数器字段名），以真实属性为准。

- [ ] **Step 1: 先核实运行态属性名** — 读 `src/speech_to_speech/baseHandler.py` 确认 `degraded` / `node_error` / `drop_stale` 计数器的真实属性名；读 `s2s_pipeline.py` `_build_handlers` 确认 trunk handler 的 `node_id` 是 role 还是 block_id。把结论写入本任务实现注释，避免猜错。

- [ ] **Step 2: 写失败测试**（追加到 test_introspection.py）
  - `test_build_graph_shape`：构造一份 v2 doc（含 trunk stages + 1 个 attach node）+ 一个 fake pool（fake unit.handlers = [fake handler 带 node_id="llm", degraded=True]），断言返回含 `spec_hash/boot_id/schema_version/nodes/edges`；`nodes` 含 llm 且其 `state.degraded==True`；未匹配的 attach 节点 `state.status=="not_instantiated"`。
  - `test_build_graph_spec_hash_matches_introspection`：`build_graph(doc, [])["spec_hash"] == spec_hash(doc)`。
  - `test_build_graph_empty_pool_states_not_instantiated`：空 pool → 所有节点 `state.status=="not_instantiated"`，不抛。

- [ ] **Step 3: 运行确认失败** → 实现 → 运行确认通过（同 Task A 命令，追加用例全绿）。

- [ ] **Step 4: ruff + commit**（仅 introspection.py + test）。

---

### Task C: 挂载三个端点 + provider 注入

**Files:**
- Modify: `src/speech_to_speech/api/openai_realtime/websocket_router.py`（`create_app` 加 `runtime_graph_provider` 参数；抽出 `_require_internal_token`；挂载三个路由）
- Modify: `src/speech_to_speech/api/openai_realtime/server.py`（`RealtimeServer` 透传 `runtime_graph_provider`）
- Modify: `src/speech_to_speech/configured_runtime.py`（`build_configured_server` 注入 provider 闭包）
- Test: `tests/test_internal_endpoints.py`（新建，FastAPI TestClient 契约测试）

**Interfaces:**
- `create_app(..., runtime_graph_provider: Callable[[], dict | None] | None = None)` — 闭包内：
  - `def _require_internal_token(request) -> JSONResponse | None`：复刻 L1007-1011 逻辑（未配置 → 503 `internal_token_missing`；不匹配 → 401 `unauthorized`）；通过返回 None。
  - **重构**：把现有 `/internal/sessions/update` 内联的 token 检查（L1007-1011）替换为调用 `_require_internal_token`，保证三处共用、行为不变（回归测试钉住）。
  - `@app.post("/internal/validate", include_in_schema=False)`：鉴权 → 读 body `{yaml_text, environ?}`（缺 `yaml_text` → 400）→ `introspection.validate_yaml(yaml_text, environ)` → `JSONResponse(result)`。
  - `@app.get("/internal/catalog", include_in_schema=False)`：鉴权 → `JSONResponse(introspection.build_catalog())`。
  - `@app.get("/internal/graph", include_in_schema=False)`：鉴权 → 若 `runtime_graph_provider is None` → 503 `graph_unavailable`；否则 `snapshot = runtime_graph_provider()`，None → 503，非 None → `JSONResponse(snapshot)`。
- `RealtimeServer.__init__(..., runtime_graph_provider=None)` + `run()` 透传给 `create_app`。
- `build_configured_server`：在 `RealtimeServer(...)` 调用处传 `runtime_graph_provider=lambda: build_graph(<raw_doc>, pool)`。需从 `config: ResolvedConfig` 取原始文档 dict——先确认 `ResolvedConfig` 是否暴露原始 data（读 `config.py` resolve_config / ResolvedConfig 字段）；若不暴露，从 `config.sources` 或重新 `load_config` 该 profile 路径取（实现时核实，选最低风险路径）。若取不到 raw doc，provider 返回 None → `/graph` 503，不阻塞其他端点。

- [ ] **Step 1: 核实 ResolvedConfig 原始文档访问器** — 读 `config.py` `resolve_config` 与 `ResolvedConfig`，确认能否拿到原始 yaml dict；记录结论。

- [ ] **Step 2: 写失败测试** `tests/test_internal_endpoints.py`
  - 用 `TestClient` 构造一个最小 app：直接 `create_app(pool=[], stop_event=..., runtime_graph_provider=lambda: {...})`（或复用现有测试里的 app 构造方式——先查 tests/ 有无 create_app 用例可仿）。
  - `test_validate_requires_token`：未设 `S2S_INTERNAL_TOKEN` → POST `/internal/validate` 返回 503 `internal_token_missing`。
  - `test_validate_wrong_token_401`：设 token → 错 Bearer → 401。
  - `test_validate_ok_with_token`：设 token + 合法 yaml → 200 且 `ok=True`。
  - `test_catalog_shape_with_token`：设 token → GET `/internal/catalog` 200，含四键。
  - `test_graph_no_provider_503`：`create_app(runtime_graph_provider=None)` + token → GET `/internal/graph` 503 `graph_unavailable`。
  - `test_graph_with_provider_200`：provider 返回固定 dict → 200 且 body 相等。
  - `test_internal_sessions_update_still_fail_closed`：回归——重构鉴权助手后 `/internal/sessions/update` 未配置 token 仍 503（保证重构未破坏现有端点）。

- [ ] **Step 3: 运行确认失败** → 实现 → 运行确认通过。
  Run: `.venv\Scripts\python.exe -m pytest tests/test_internal_endpoints.py -v`

- [ ] **Step 4: 现有回归**：`/internal/sessions/update` 的既有测试（若存在）必须仍绿；`tests/test_config.py` 全绿。
  Run: `.venv\Scripts\python.exe -m pytest tests/test_config.py tests/ -k "session" -q`（按需）

- [ ] **Step 5: ruff + commit**（仅 websocket_router.py / server.py / configured_runtime.py / test）。两阶段提交。

---

### Task D: 全量回归 + 验收记录

**Files:**
- Modify: `docs/superpowers/plans/2026-11-29-m2-internal-endpoints.md`（追加 `## 验收记录`）

**Steps:**
- [ ] **Step 1: 目标测试全绿**
  Run: `.venv\Scripts\python.exe -m pytest tests/test_introspection.py tests/test_internal_endpoints.py -v`
- [ ] **Step 2: 全量回归**（与 M0.1 同法：若需基线比对，建 clean worktree；M2 不改 v1 路径，重点确认无 NEW 失败）
  Run: `.venv\Scripts\python.exe -m pytest tests/ -q --tb=no` 记录 failed/passed/skipped；与 M1 验收时的基线（444 failed / 4298 passed / 15 skipped，已知环境性 sensevoice 失败）对比，确认无新增失败。
- [ ] **Step 3: eval 门槛** — M2 只读端点 + 离线校验，不触及音频/LLM/prompt/tool 路径，按 AGENTS.md 不强制 tool_conversations / Big Bench Audio；记录此判定依据。若 Step 2 出现音频路径回归则补跑。
- [ ] **Step 4: 写验收记录** 追加到本计划文件：任务完成表（A/B/C/D 状态 + 提交 hash）、回归对比表、eval 判定、偏差说明（如 provider 注入路径的最终选择、graph 节点 id 对齐的实际结论）。
- [ ] **Step 5: commit**（仅计划文件）。两阶段：`git add docs/.../m2-internal-endpoints.md` → 核对 staged 只含此文件 → commit。

---

## 偏差与未决项（实现时敲定，记录入验收）

1. **trunk 节点 id 约定**：M0 设 handler `node_id` 为角色名；v2 允许 block 重命名。`/graph` 的节点 id 以**运行态 handler 的真实 node_id** 为准（Task B Step 1 核实），声明图侧用同约定，保证运行态可匹配。
2. **`build_graph` 的 `edges` 方向**：M2 先产出 `{from, to}` 列表，方向按 "数据流出 → 流入"；M4 画布消费时若需反向再对齐，契约测试钉住当前形状。
3. **`ResolvedConfig` → 原始文档**：Task C Step 1 核实取数路径；若 `ResolvedConfig` 不保留 raw data，最低风险是从 config 源路径重新 `load_config`（与启动时同一份），或在 resolve 时保留快照——实现时选不改变现有 resolve 行为的方案。
4. **`constraints[]` 形状**：spec 未细化，M2 定义 `[{kind, value}]` 稳定列表；console 侧（M3）消费时按此形状。

---

## 验收记录

> Run: 2026-11-29（M2 合入前，`feat/console-settings-align` HEAD `e8d56b9e`）。

### 1. 任务完成清单

| Task | 内容 | Commit | 测试结果 |
|---|---|---|---|
| A | introspection 纯核心（BOOT_ID / spec_hash / validate_yaml / build_catalog / serialize_diagnostics） | `5255d5ca` | `tests/test_introspection.py` 9 passed ✅ |
| B | `build_graph` 合并声明图与运行态 handler 状态 | `5e62e2be` | `tests/test_introspection.py` +4（共 13）✅ |
| C | 挂载 `/internal/validate|catalog|graph` + 透传 `runtime_graph_provider` + `ResolvedConfig.data` | `e8d56b9e` | `tests/test_internal_endpoints.py` 11 passed；`test_internal_session_update.py` / `test_config.py` 回归全绿 ✅ |
| D | 全量回归 + 验收记录 | （本提交） | 见下 |

### 2. 全量回归对比（M2 vs M1 基线）

`.venv\Scripts\python.exe -m pytest tests/ -q --tb=no`

| 指标 | M1 基线（M2 前） | M2 HEAD（`e8d56b9e`） | Δ |
|---|---|---|---|
| failed | 444 | 442 | −2 |
| passed | 4298 | 4324 | +26 |
| skipped | 15 | 15 | 0 |

结论：**无新增失败**。M2 触及的文件全部绿：`tests/test_config.py`、`tests/test_introspection.py`、`tests/test_internal_endpoints.py`、`tests/openai_realtime/test_internal_session_update.py` 均不在失败列表（38 个失败文件中无一命中）。`tests/openai_realtime/test_websocket_router.py` 的 2 个失败位于 `TestSendLoop`（tool-call 重复拒绝 / 侧信道 backlog），与本次 auth 重构和新路由无关，属基线既有。其余失败为已知环境性失败（sensevoice / zerogpu / LLM 后端 / API key 等），与 M1 一致。

### 3. eval 门槛判定

M2 仅新增：纯 `introspection` 模块、3 个只读 `/internal/*` 端点（离线校验 / 目录 / 运行图快照）、`ResolvedConfig` 的加法字段、参数透传。**不触及**音频（VAD/STT/TTS）、LLM 调用、prompt、tool-handling、对话历史热路径。按 AGENTS.md，`tool_conversations` 与 Big Bench Audio **不强制**。全量回归（含 `tests/evals/test_tool_conversations.py`）未出现因 M2 导致的新失败，判定通过。

### 4. 偏差与未决项（实现敲定）

1. **`ResolvedConfig.data`**：按偏差项 3 的方案，给 `ResolvedConfig` 追加加法字段 `data: dict`（`default_factory=dict`，`repr=False`），在 `resolve_config` 唯一构造点传入 `data=document.data`。现有 4 参数位置构造不受影响，`test_config.py` 全绿确认 v1 零变更。
2. **graph 节点 id 对齐**：trunk handler 的 `node_id` 由 `s2s_pipeline.py` 设为角色名（vad/stt/llm/tts），`build_graph` 用 `_TRUNK_ORDER` 以此 key 匹配运行态；attach 节点按字符串 id 相等匹配。若 v2 文档把 attach 节点命名得与其运行态 `node_id` 不一致，会报 `not_instantiated`——M2 可接受，作为 M4 警告项上报。
3. **`/graph` provider 陈旧性**：`configured_runtime` 注入的 `lambda: build_graph(config.data, pool)` 在 reload 后会短暂陈旧（`config.data` 是启动时快照，reload 换文档后需等 provider 重建）。M2 不解决，推迟到 M5（运行态可观测性）统一处理 spec_hash 三方对账；在此显式标注。
4. **`_require_internal_token` 复用**：从 `internal_sessions/update` 的内联检查抽成共享 helper，4 个 `/internal/*` 路由共用；行为由 `tests/openai_realtime/test_internal_session_update.py` 钉住，全绿确认无回归。

