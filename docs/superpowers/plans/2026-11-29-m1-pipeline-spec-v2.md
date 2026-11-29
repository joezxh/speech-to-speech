# M1 配置模型（PipelineSpec v2）实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **增量提示（2026-11-29）**：依据权威设计 §0.2 三轮修订（R13/R14/R16），本里程碑的**未落地增量**已归入总计划
> `2026-11-29-master-agent-channel-registry-node-editor.md` 的 **Task B1**：NodeSpec `ports_in/ports_out` 填充、
> 诊断码补齐（`COMPOSITION_DIARIZATION_NEEDS_STT` 名称保持不变）、warning `NODE_NOT_ASSEMBLED`、`assembles_nodes` 能力位。已落地部分不重做。

**Goal:** 落地 PipelineSpec v2 数据模型与校验契约——`schema_version: 2` 增量、`lift_v1_to_v2` 升级、`collect_diagnostics` 结构化诊断、backend `vram_mb` 预估、以及 v2 失败策略运行期强制（R2 `response_context_for` 钩子）。v1 profile 行为**完全不变**；v2 是 M0 之后首个有意行为变更。

**Architecture:** 新增 `pipeline/spec/{document.py,lift_v1.py,diagnostics.py}` 与 `pipeline/node_registry.py`；`config.py` 接受 `schema_version` 1|2，v2 校验走 `collect_diagnostics`（`validate_config` 保留异常签名）；`BackendSpec` 加可选 `vram_mb`；`BaseHandler` 加 `response_context_for()` 钩子与 `enforce_failure_policy` / `failure_policy` 属性，异常分支按 v2 策略执行（v1 默认保持吞异常 + 计数）。console `validator_service` 结构校验对齐 `models`/`nodes`/v1|v2。

**Tech Stack:** Python 3.14、Pydantic v2、标准库、pytest（现有 `tests/` 平铺约定）。

**Spec:** `docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md`（§3.1 v2 结构、§3.3 v1 兼容与升级、§3.4 校验与诊断码、§4.1–4.2 节点目录、§4.4 失败策略与 R2、§7.1 模块划分、§14 M1 验收）；二轮评审 R2/R5/R10 已修入设计。

## Global Constraints

- **v1 行为零变更**：`schema_version: 1`（或缺失 `nodes:`）走现有加载与异常处理路径，一字节不变。M1 的运行期失败策略只在 `enforce_failure_policy=True`（v2 装配）时生效；默认 False 等价现状。
- **v2 装配留 M2**：`nodes:` 的运行时按图装配（`assemble_graph`、`/internal/catalog|graph|validate` 端点）属 M2，M1 只交付数据模型、校验、升级、失败策略钩子与契约。M1 不改动 `_build_handlers` 的节点构造路径。
- **`validate_config` 异常签名不变**（§3.4）：内部改为 `collect_diagnostics` 后抛第一条，现有调用方与 console `_parse_error` 正则继续可用。
- **节点字段顺序固定**：`type / enabled / attach / settings / on_failure`（§3.1）——序列化与规范化必须保序，保证无实质改动的两次发布字节一致。
- **v2 禁用已迁移键**：`options` 不得含 `enable_visemes`/`stv_*`/`diarization*`（§3.1 清单），`collect_diagnostics` 出 `OPTIONS_KEY_MOVED`。
- **node_id 正则**：`[A-Za-z][A-Za-z0-9_-]{0,63}`（§3.1）；主干 id 由 `stages` 指向的 block 决定，挂接节点 id 独立校验；lift 时不合规 block 键给改名预览（R10），不静默卡死。
- 每个 commit 只 `git add` 本任务列出的文件——工作区存在大量无关未提交改动，禁止 `git add -A` / `git add .`。
- 分支名与提交信息不得含 `codex`（AGENTS.md）。
- **eval 门槛（AGENTS.md）**：M1 触及音频路径失败策略（行为变更），合并前按 `docs/vibe-checks.md` 跑 `tool_conversations` 与 Big Bench Audio，对 main 与本分支各出报告并 `compare`。与 M0 同：若缺 LLM 端点凭据（`HF_TOKEN`）则记录阻塞与补验条件。

## Review Focus

1. **v1 不变性**：任何 v1 profile 的加载、异常处理、事件字节不得因 M1 变化——Task B 加回归、Task G 用默认 `enforce_failure_policy=False` 钉住。
2. **fail_turn 不污染 queue_out**：失败事件必须走 `text_output_queue` 旁路，绝不进 `queue_out`（R2，避免下游类型违约如 VAD→VADAudio）——Task G 测试断言。
3. **`response_context_for` 返回 None 的容错**：无 response 身份时只计数 + 发 `node_error` 帧，不发收尾事件——Task G 钉住。
4. **lift 语义等价**：v1→v2 升级后再按 v1 规则读取（options 等）语义等价；block 键不合规时 `changes` 给出改名预览 + stages 引用同步，不抛错卡死（R10）——Task E 钉住。
5. **诊断码与目录对齐**：`NODE_CONTEXT_UNAVAILABLE`（声明了 fail_turn 但 contexts 缺 `text_output_queue`）、`NODE_BAD_FAILURE_POLICY` 等必须由 `node_registry` 的声明驱动，不硬编码——Task D 钉住。

---

### Task A: `pipeline/spec/document.py` — PipelineSpecV2 数据模型

**Files:**
- Create: `src/speech_to_speech/pipeline/spec/__init__.py`（空）
- Create: `src/speech_to_speech/pipeline/spec/document.py`
- Test: `tests/test_spec_document.py`（新建）

**Interfaces:**
- Consumes: 无（首个任务）
- Produces:
  - `SCHEMA_VERSION: Literal[2] = 2`；`NODE_ID_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}")`
  - `MigratedOption`：v2 `options` 禁用键集合（§3.1 清单 10 项）
  - `AttachSpec` Pydantic：`node: str`、`point: str`
  - `NodeEntry` Pydantic：`type: str`、`enabled: bool = True`、`attach: AttachSpec | None = None`、`settings: dict[str, Any] = Field(default_factory=dict)`、`on_failure: str | None = None`；`model_config` 按 `type/enabled/attach/settings/on_failure` 顺序输出
  - `PipelineSpecV2` Pydantic：`schema_version: Literal[2]`、`models: dict`、`blocks: dict[str, dict]`、`nodes: dict[str, NodeEntry] = Field(default_factory=dict)`、`runtime: dict`、`pipelines: dict[str, dict]`；`model_validate` 前对输入做键序不敏感（接受任意顺序 dict），`model_dump` 输出固定顺序

- [ ] **Step 1: 写失败测试** `tests/test_spec_document.py`

  - `test_v2_model_parses_example_doc`：把 §3.1 的示例 yaml 转 dict 后 `PipelineSpecV2.model_validate(d)`，断言 `schema_version==2`、`nodes["diarization"].type=="speaker_diarization"`、`nodes["visemes"].on_failure=="pass_through"`。
  - `test_node_id_regex_rejects_bad_names`：挂接节点 id `"1bad"` / `"a"*65` / `""` 在 validate 时抛 ValidationError；合法 `"diarization_1"` 通过。
  - `test_options_migrated_keys_constant`：断言 `MIGRATED_OPTIONS` 包含全部 10 个禁用键（§3.1 清单）。
  - `test_dump_preserves_node_field_order`：构造含全部字段的 NodeEntry，`model_dump().keys()` 顺序为 `type, enabled, attach, settings, on_failure`。

- [ ] **Step 2: 运行确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_spec_document.py -v`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `document.py`**

按 Interfaces 实现。`NODE_ID_RE` 用 `pattern_validator` 或在 `PipelineSpecV2` 的 `nodes` 字段 validator 里对每个 key 校验。`model_config` 用 `ConfigDict(ser_json=True)` + 显式 `model_serialize` 不重排（Pydantic v2 默认按字段定义序输出 dict，足够）；若默认序不保证，用 `@field_serializer` 或手动构造 OrderedDict。先确认 Pydantic 行为再定。

- [ ] **Step 4: 运行确认通过**

Run: `.venv\Scripts\python.exe -m pytest tests/test_spec_document.py -v`
Expected: PASS（4 个）

- [ ] **Step 5: Commit**

```bash
git add src/speech_to_speech/pipeline/spec/ tests/test_spec_document.py
git commit -m "feat(spec): PipelineSpecV2 document model with ordered NodeEntry and node_id regex"
```

---

### Task B: `config.py` 接受 `schema_version` 1|2

**Files:**
- Modify: `src/speech_to_speech/config.py`（`validate_config` L447-452，v2 分支暂接 `collect_diagnostics` 占位）
- Test: 追加到 `tests/test_config_validation.py`（先 `git grep -n "validate_config" tests/` 确认现有测试文件）

**Interfaces:**
- Consumes: Task A（仅类型，不强依赖）；Task D 的 `collect_diagnostics`（M1 内后续任务，Task B 先接一个返回空列表的临时实现或直接 import，若 Task D 先做则无临时态——见执行序说明）
- Produces: `validate_config(document)` 对 `schema_version == 2` 不再拒绝；v1 路径逐字节不变

- [ ] **Step 1: 写失败测试**

  - `test_validate_accepts_schema_version_2`：构造最小 v2 document（`schema_version: 2` + 空 `blocks/nodes/runtime/pipelines`），断言 `validate_config` 不抛 schema_version 错误（其他字段缺失的错误可抛，但必须不是 "schema_version"）。
  - `test_validate_v1_path_unchanged`：现有 v1 合法 document 仍通过；现有 v1 非法 document 仍抛原错误信息（回归，确保 v1 分支未被触碰）。

- [ ] **Step 2: 运行确认失败**

Run: `.venv\Scripts\python.exe -m pytest <config测试文件> -v -k "schema_version"`
Expected: v2 接受测试 FAIL（当前 `!= 1` 拒绝）

- [ ] **Step 3: 实现**

`validate_config` 开头：读 `schema_version`；`==1` → 现有分支原样；`==2` → 调 `collect_diagnostics(document)`（若 Task D 未完成，临时 `from speech_to_speech.pipeline.spec.diagnostics import collect_diagnostics` 会 ImportError——故**执行序：Task D 先于 Task B 的 v2 分支接通**，或 Task B 先只放宽判断、v2 校验留到 Task D 接通。本计划执行序为 A→C→D→B→E→F→G→H，Task B 在 D 之后，可直接接通）。若 v2 有 error 级诊断，抛第一条（保持异常签名）。

- [ ] **Step 4: 运行确认通过 + 现有 config 回归**

Run: `.venv\Scripts\python.exe -m pytest <config测试文件> tests/test_backend_registry.py -q`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add src/speech_to_speech/config.py <config测试文件>
git commit -m "feat(config): validate_config accepts schema_version 2"
```

---

### Task C: `pipeline/node_registry.py` — NodeSpec 注册表

**Files:**
- Create: `src/speech_to_speech/pipeline/node_registry.py`
- Test: `tests/test_node_registry.py`（新建）

**Interfaces:**
- Consumes: 无
- Produces:
  - `Impl = Literal["handler_thread","worker","sidecar_sink","placeholder"]`
  - `Anchor = tuple[str, str]`（node_role, point）
  - `NodeSpec` frozen dataclass（§4.2 字段）：`type`、`impl`、`anchors`、`ports_in`、`ports_out`、`contexts: frozenset[str]`、`startup_failure: frozenset[str]`、`runtime_failure: frozenset[str]`、`settings_type: type | None`、`data_in: str`、`singleton: bool`、`since: str`
  - `NODE_REGISTRY: dict[str, NodeSpec]`：4 个初始类型（§4.2 表）：`speaker_diarization`（worker, vad.post, contexts={cancel}, startup=disable_node, runtime=skip）、`lipsync`（handler_thread 内联, tts.inline_post, contexts={cancel,text_output_queue}, startup=runtime=pass_through）、`frame_extractor`（placeholder, vad.post, data_in=client_track）、`vision_captioner`（placeholder, llm.pre, data_in=frame_extractor）
  - `get_node_spec(type_name) -> NodeSpec | None`

- [ ] **Step 1: 写失败测试** `tests/test_node_registry.py`

  - `test_registry_has_four_initial_types`：`set(NODE_REGISTRY) == {"speaker_diarization","lipsync","frame_extractor","vision_captioner"}`。
  - `test_lipsync_contexts_require_text_output_queue`：`"text_output_queue" in NODE_REGISTRY["lipsync"].contexts`（fail_turn 强制的前提）。
  - `test_placeholder_impl_not_runnable`：`frame_extractor.impl == "placeholder"`。
  - `test_get_node_spec_unknown_returns_none`：`get_node_spec("nope") is None`。

- [ ] **Step 2: 运行确认失败** → FAIL（模块不存在）

- [ ] **Step 3: 实现 `node_registry.py`** 按 Interfaces。`since` 用当前引擎版本字符串（先 `import speech_to_speech; speech_to_speech.__version__` 或硬编码占位，保持与 BackendSpec 同风格——先 grep 现有 `since` 用法；若无，用 `"0.1.0"` 占位并注明 M2 接 catalog 时对齐）。

- [ ] **Step 4: 运行确认通过** → PASS（4 个）

- [ ] **Step 5: Commit**

```bash
git add src/speech_to_speech/pipeline/node_registry.py tests/test_node_registry.py
git commit -m "feat(registry): NodeSpec registry with four initial node types"
```

---

### Task D: `pipeline/spec/diagnostics.py` — 结构化诊断

**Files:**
- Create: `src/speech_to_speech/pipeline/spec/diagnostics.py`
- Modify: `src/speech_to_speech/config.py`（`validate_config` v2 分支接通；`_check_composition` 复用为 `COMPOSITION_*`）
- Test: `tests/test_spec_diagnostics.py`（新建）

**Interfaces:**
- Consumes: Task A（PipelineSpecV2）、Task C（NODE_REGISTRY）、现有 `config._check_composition`（L372）
- Produces:
  - `Diagnostic`（Pydantic 或 dataclass）：`level: str`（error|warning）、`code: str`、`path: tuple`、`message: str`、`params: dict`
  - `collect_diagnostics(document: Mapping, registry=NODE_REGISTRY, backend_registry=...) -> list[Diagnostic]`

  实现 §3.4 诊断码（M1 范围内必须覆盖的 error 码）：
  - `NODE_UNKNOWN_TYPE`、`NODE_BAD_ANCHOR`、`NODE_PLACEHOLDER_ENABLED`、`NODE_BAD_FAILURE_POLICY`、`NODE_CONTEXT_UNAVAILABLE`、`NODE_DUP_TYPE_SINGLETON`、`NODE_SR_MISMATCH`（若当前可取采样率）、`OPTIONS_KEY_MOVED`、`PARAM_UNKNOWN`/`PARAM_TYPE`/`PARAM_CHOICE`（对 settings_type 校验，无 settings_type 则跳过）、`COMPOSITION_*`（复用 `_check_composition`）、`DEPENDENCY_MISSING`（warning，required_extra 未安装）。
  - `ENV_MISSING` 仅 runtime/engine 模式（M1 可先实现非 blocking 校验或留 TODO，注明）。

- [ ] **Step 1: 写失败测试** `tests/test_spec_diagnostics.py`

  为每个 error 码写一个最小 fixture：
  - `test_unknown_node_type` → `NODE_UNKNOWN_TYPE`
  - `test_placeholder_enabled` → `NODE_PLACEHOLDER_ENABLED`
  - `test_bad_failure_policy` → `NODE_BAD_FAILURE_POLICY`（lipsync 选 `fail_turn`，不在其 runtime_failure 允许集）
  - `test_fail_turn_without_text_output_queue_context` → 构造一个声明 `fail_turn` 但 contexts 缺 text_output_queue 的临时 NodeSpec（monkeypatch registry）→ `NODE_CONTEXT_UNAVAILABLE`
  - `test_dup_singleton_type` → 两个 `speaker_diarization` 节点 → `NODE_DUP_TYPE_SINGLETON`
  - `test_options_moved_key` → v2 options 含 `enable_visemes` → `OPTIONS_KEY_MOVED`
  - `test_clean_v2_doc_no_errors` → §3.1 示例 → 0 error
  - 每个测试断言返回 list 含对应 code 且 level=error（或 warning 对应码）。

- [ ] **Step 2: 运行确认失败** → FAIL

- [ ] **Step 3: 实现 `diagnostics.py`**

  `collect_diagnostics` 纯函数：遍历 `document["nodes"]`，对每个 node 取 `NODE_REGISTRY[type]`，逐项校验；`OPTIONS_KEY_MOVED` 检查 `pipelines.*.options` 与 `document.get("options", {})`；`COMPOSITION_*` 调 `_check_composition`（先确认其签名，若返回错误信息则转 Diagnostic）。`lipsync` 的 `fail_turn` 允许集：§4.4 运行期策略表中 `fail_turn` 是"主干节点默认"，lipsync 是内联可选节点默认 `pass_turn` 不在其内——故 lipsync 选 fail_turn 触发 `NODE_BAD_FAILURE_POLICY`。声明 fail_turn 的节点（主干）contexts 必须含 text_output_queue → `NODE_CONTEXT_UNAVAILABLE` 校验逻辑：`if "fail_turn" in (node.runtime_failure_choice 即 on_failure) and "text_output_queue" not in spec.contexts`。

- [ ] **Step 4: 运行确认通过** → PASS

- [ ] **Step 5: Commit**

```bash
git add src/speech_to_speech/pipeline/spec/diagnostics.py src/speech_to_speech/config.py tests/test_spec_diagnostics.py
git commit -m "feat(spec): collect_diagnostics with structured Diagnostic codes"
```

---

### Task E: `pipeline/spec/lift_v1.py` — v1→v2 升级（R10）

**Files:**
- Create: `src/speech_to_speech/pipeline/spec/lift_v1.py`
- Test: `tests/test_spec_lift_v1.py`（新建）

**Interfaces:**
- Consumes: Task A（NODE_ID_RE、MIGRATED_OPTIONS）
- Produces:
  - `LiftChange` dataclass：`kind: str`（add_node / rename_block / move_option / ...）、`path: tuple`、`detail: str`
  - `lift_v1_to_v2(document: Mapping) -> tuple[dict, list[LiftChange]]`：返回升级后的 v2 dict 与变更清单

  行为（§3.3）：
  - 输入含 `nodes:` 则视为已 v2，原样返回（changes 空）。
  - 把 v1 `options` 中的已迁移键翻成 `nodes`：`enable_visemes`/`stv_model_name`/`stv_device` → `nodes.visemes`（type=lipsync, settings 映射）；`diarization`/`diarization_*` → `nodes.diarization`（type=speaker_diarization）。
  - **R10**：校验所有 block 键与 node id 匹配 `NODE_ID_RE`；不合规的在 `changes` 里给 `rename_block` 预览（含 `stages` 引用同步：`pipelines.*.stages` 里指向旧键的改为新键），返回的 document 用建议新键重写（预览即应用），不抛错。
  - 迁移后从 `options` 删除已迁移键（避免 OPTIONS_KEY_MOVED）。

- [ ] **Step 1: 写失败测试** `tests/test_spec_lift_v1.py`

  - `test_lift_creates_visemes_node_from_options`：v1 doc 含 `options.enable_visemes=true` + `stv_model_name` → 输出 `nodes.visemes.type=="lipsync"`，options 不再含这些键。
  - `test_lift_creates_diarization_node`：v1 含 `options.diarization=true` + `diarization_model_name` → `nodes.diarization.type=="speaker_diarization"`。
  - `test_lift_rename_block_key_preview`（R10）：block 键 `"1bad"` 不合规 → `changes` 含 `rename_block`，输出 document 的 block 键与 `stages` 引用同步改为建议名（如 `_1bad` 或正则修复后的 `bad_1`——定一个确定性改名函数：非法首字符加前缀、超长截断，测试钉住具体输出）。
  - `test_already_v2_passthrough`：输入已有 `nodes:` → 原样返回、changes 空。
  - `test_lift_semantic_equivalence`：lift 后的 v2 doc 再用 Task D 校验为 0 error（升级结果合法）。

- [ ] **Step 2: 运行确认失败** → FAIL

- [ ] **Step 3: 实现 `lift_v1.py`**

  纯函数，不改输入（返回新 dict）。改名函数 `_suggest_node_id(bad: str) -> str`：首字符非字母则前加 `n_`；非 `[A-Za-z0-9_-]` 字符替换为 `_`；超长截断 64。测试钉住 `_suggest_node_id("1bad")=="n_1bad"` 之类。

- [ ] **Step 4: 运行确认通过** → PASS

- [ ] **Step 5: Commit**

```bash
git add src/speech_to_speech/pipeline/spec/lift_v1.py tests/test_spec_lift_v1.py
git commit -m "feat(spec): lift_v1_to_v2 with block-key rename preview (R10)"
```

---

### Task F: BackendSpec `vram_mb` 预估

**Files:**
- Modify: `src/speech_to_speech/backend_registry.py`（`BackendSpec` 加 `vram_mb: int | None = None`；现有各 spec 不填=缺省）
- Modify: `src/speech_to_speech/pipeline/spec/diagnostics.py`（vram 求和 warning，非阻断）
- Test: 追加到 `tests/test_spec_diagnostics.py` 或新建 `tests/test_spec_vram.py`

**Interfaces:**
- Produces: `BackendSpec.vram_mb`；`collect_diagnostics` 对 v2 doc 求和所选 backend 的 vram_mb（缺省回落到常数预算 `DEFAULT_PIPELINE_VRAM_GB`——先 grep 确认该常量位置与单位），超预算出 warning（不阻断发布）

- [ ] **Step 1: 写失败测试** — 给两个 backend 填 `vram_mb`，构造选它们的 v2 doc，断言 collect_diagnostics 含 1 条 warning（code 如 `VRAM_BUDGET_EXCEEDED`，level=warning）；未超则无此 warning。

- [ ] **Step 2: 运行确认失败** → FAIL

- [ ] **Step 3: 实现** — `BackendSpec` 加字段（frozen dataclass 加默认值即可）；diagnostics 里取 `document["pipelines"]` → `stages` → 各 block backend → 查 BackendSpec.vram_mb 求和。

- [ ] **Step 4: 运行确认通过 + 注册表回归**

Run: `.venv\Scripts\python.exe -m pytest tests/test_spec_diagnostics.py tests/test_backend_registry.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/speech_to_speech/backend_registry.py src/speech_to_speech/pipeline/spec/diagnostics.py tests/test_spec_*.py
git commit -m "feat(registry): optional vram_mb on BackendSpec with non-blocking budget warning"
```

---

### Task G: `BaseHandler` R2 失败策略运行期强制

**Files:**
- Modify: `src/speech_to_speech/baseHandler.py`（`__init__` 加属性；异常分支 L261-263 加 v2 策略执行；`response_context_for` 钩子）
- Test: `tests/test_failure_policy.py`（新建）

**Interfaces:**
- Consumes: 现有 `PipelineEvent`（`ResponseFailedEvent` 先 grep 确认存在与字段）、`text_output_queue`（HandlerContext 已有，L100）
- Produces:
  - `BaseHandler.enforce_failure_policy: bool = False`（类属性默认 False=v1 行为）
  - `BaseHandler.failure_policy: str = "fail_turn"`（默认值，但仅 enforce 时生效）
  - `BaseHandler.response_context_for(item) -> dict | None`：基类默认返回 None；各 handler 按自身 InT 覆写（M1 只在基类落地契约 + 一个测试覆写，不批量改所有 handler）
  - v2 异常分支：`if self.enforce_failure_policy and self.failure_policy == "fail_turn"` → 计数 + 发 `node_error` 帧（若已有机制）+ 若 `response_context_for(item)` 返回 `{response_key, turn_id, rev}` 则向 `text_output_queue` put `ResponseFailedEvent(...)`；**绝不 put 到 queue_out**。连续 N 次（默认 3）→ 标记 `self.degraded = True`（M1 先在 handler 上置位，`/v1/pool` 可见留 M5）。

- [ ] **Step 1: 写失败测试** `tests/test_failure_policy.py`

  构造最小 BaseHandler 子类（process 抛 RuntimeError），覆写 `response_context_for` 返回固定 context，设 `enforce_failure_policy=True, failure_policy="fail_turn"`，喂 1 item + PIPELINE_END：
  - `test_fail_turn_emits_response_failed_on_text_output_queue`：断言 `text_output_queue` 收到 `ResponseFailedEvent`，`queue_out` **未**收到任何 ResponseFailedEvent（只收 PIPELINE_END）。
  - `test_fail_turn_context_none_only_counts`：`response_context_for` 返回 None → 计数 +1，text_output_queue 无 ResponseFailedEvent。
  - `test_v1_default_does_not_enforce`：`enforce_failure_policy=False`（默认）→ 异常被吞、text_output_queue 无事件、计数 +1（现状行为不变）。
  - `test_consecutive_failures_mark_degraded`：喂 4 个失败 item → 第 3 次后 `handler.degraded is True`。

- [ ] **Step 2: 运行确认失败** → FAIL（属性/钩子不存在）

- [ ] **Step 3: 实现**

  `__init__` 加 `self.enforce_failure_policy` / `self.failure_policy` 初始（注意 M0 用类属性作默认——沿用）；异常分支在现有 `log_exception` + 计数后插入策略块。`ResponseFailedEvent` 构造：先 `git grep -n "ResponseFailedEvent" src/` 确认现有发射点的字段与构造方式，完全复用。`text_output_queue`：handler 需持有引用——M0 已注入（先确认 BaseHandler 是否有 `self.text_output_queue`；若无，从 HandlerContext 装配时传入，M1 最小化：在测试夹具里直接赋值 `handler.text_output_queue = q`，并在基类 `__init__` 接受可选参数保持兼容）。

- [ ] **Step 4: 运行确认通过 + handler 回归**

Run: `.venv\Scripts\python.exe -m pytest tests/test_failure_policy.py tests/test_handler_lifecycle.py tests/test_handler_counters.py tests/test_reload_lifecycle.py -q`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add src/speech_to_speech/baseHandler.py tests/test_failure_policy.py
git commit -m "feat(handler): v2 fail_turn enforcement via response_context_for hook (R2)"
```

---

### Task H: console 结构校验对齐（gap #12）

**Files:**
- Modify: `console/backend/app/services/validator_service.py`（`_check_structure` 接受 `models`、`nodes`、`schema_version` 1|2）
- Test: `console/backend/tests/`（先确认现有 validator 测试文件位置）

**Interfaces:**
- Consumes: §3.4 "console 的结构校验同步接受 models、nodes 与 schema_version 1|2"
- Produces: console 结构校验不拒绝 v2 文档

- [ ] **Step 1: 定位现有测试** — `git grep -n "_check_structure\|validator_service" console/backend/tests/` 找测试文件。

- [ ] **Step 2: 写失败测试** — 构造含 `schema_version: 2` + `nodes: {}` 的文档走结构校验，断言不被拒绝；v1 仍通过。

- [ ] **Step 3: 实现** — 放宽 `_check_structure` 的顶层键白名单与 schema_version 取值。

- [ ] **Step 4: 运行确认通过** → console 后端测试 PASS。

- [ ] **Step 5: Commit**（仅 console 后端文件）

---

### Task I: M1 验收门槛（回归 + eval）

**Files:** 无代码改动（验证任务）

- [ ] **Step 1: 全量单测回归** — 比对 M0.1 基线失败集，确认无新增 FAILED/ERROR（v1 行为不变是硬约束）。
- [ ] **Step 2: tool_conversations eval**（AGENTS.md，对话/LLM 路径变更门槛）— 对 main 与本分支各跑 `python -m speech_to_speech.evals.tool_conversations`，`compare` 报告。
- [ ] **Step 3: Big Bench Audio eval**（AGENTS.md，音频路径门槛）— 同 M0 流程；若缺 `HF_TOKEN` 则记录阻塞与补验条件。
- [ ] **Step 4: 记录验收结论** — 追加到本计划文件末尾"验收记录"节。
- [ ] **Step 5: Commit（仅计划文件）**。

---

## 执行序

A → C → D → B → E → F → G → H → I。理由：D 依赖 A+C；B 的 v2 分支依赖 D；E 依赖 A；F 依赖 D；G 独立（但需在 B 后确保 v1 默认不变有回归）；H 独立；I 收尾。每任务 TDD（先红后绿）、单任务单 commit、显式路径 add。

## 验收记录

执行日期：2026-11-29，分支 `feat/console-settings-align`，基线 `b67f9ca5`（M0.1 验收提交，M1 前最后一个提交），
M1 提交范围 `856b38a2..4e76df1f`（计划 + Task A–H，每任务一个提交，均按显式路径 add）。

### Task 完成清单

| Task | 内容 | 提交 | 测试 |
|---|---|---|---|
| A | `pipeline/spec/document.py`（`PipelineSpecV2` / `NodeEntry` / `NODE_ID_RE` / `MIGRATED_OPTIONS`） | `eab45eed` | `test_spec_document.py` 13 passed |
| C | `pipeline/node_registry.py`（`NodeSpec` + 4 初始类型） | `5d07adfe` | `test_node_registry.py` 9 passed |
| D | `pipeline/spec/diagnostics.py`（`Diagnostic` + `collect_diagnostics`） | `c8017a8a` | `test_spec_diagnostics.py` 11 passed |
| B | `config.py` 接受 `schema_version` 1\|2，v2 路径跑 `collect_diagnostics` | `ebdf08ed` | `test_config.py` 97 passed（含全部 v1 回归） |
| E | `pipeline/spec/lift_v1.py`（`lift_v1_to_v2` + R10 键名重命名预览） | `769a41bb` | `test_spec_lift_v1.py` 9 passed |
| F | `BackendSpec.vram_mb` + `VRAM_BUDGET_EXCEEDED` 非阻断 warning | `526233a1` | `test_spec_diagnostics.py` +4 例，四 spec 模块共 46 passed |
| G | `BaseHandler` R2 失败策略（`response_context_for` 钩子 + `fail_turn` 旁路事件 + `degraded` 标记） | `9573e2ca` | `test_failure_policy.py` 7 passed + handler 回归 27 passed |
| H | console 结构校验对齐 v2（`models`/`nodes` 顶层键 + sv 1\|2） | `4e76df1f` | `test_validator_service.py` 9 passed |

### Step 1 全量单测回归（v1 行为不变硬约束）

命令：`python -m pytest tests/ -q --tb=line -p no:cacheprovider --no-header`；
基线在临时 worktree 中以 `PYTHONPATH` 指向其 `src` 运行（已验证 `import speech_to_speech` 解析到 worktree 源码，避开主仓 editable install）。

| | failed | passed | skipped |
|---|---|---|---|
| 基线 `b67f9ca5` | 452 | 4232 | 15 |
| M1 HEAD `4e76df1f` | 444 | 4298 | 15 |

按失败用例 node-id 逐条比对：
- **NEW（M1 引入）= 0**。M1 HEAD 上不存在任何基线没有的 FAILED/ERROR。
- FIXED（仅基线失败）= 8，全部为 `test_sensevoice_*`：这与 M0 验收记录中的现象完全一致——clean worktree 缺少主工作树的未跟踪资源导致 SenseVoice HTTP 500，SenseVoice 代码未被 M1 改动，属环境差异而非真实修复。
- 失败计数与 M0 HEAD（`2c8f9fe4`：444 failed）完全相同；passed 增加的 68 条对应 M1 新增测试（spec 46 + failure_policy 7 + config 新增 5 等）。

结论：**M1 未引入任何回归，v1 行为保持不变。**

### Step 2 tool_conversations eval — 未执行（阻塞）

- `python -m speech_to_speech.evals.tool_conversations --help` 正常，模块可用；`server-config` 默认走 `chat-completions` + `https://router.huggingface.co/v1`。
- 真实运行未做：`HF_TOKEN` 本机未设置；使用其他付费端点涉及费用与凭据，需人工决定。
- 补验条件：提供可用的 LLM 端点与凭据后，对 `main` 与本分支各跑 `python -m speech_to_speech.evals.tool_conversations run --out <label>.json --reps 20`，再 `compare`。

### Step 3 Big Bench Audio eval — 未执行（阻塞，与 M0/M0.1 同）

- `python -m speech_to_speech.evals.big_bench_audio run --dry-run` 通过：网络可达，`vibe` 子集 40 题元数据加载正常。
- 真实运行未做：默认 LLM 走 HF Inference Providers，需要 `HF_TOKEN`（未设置）。
- 补验条件：提供可用的 LLM 端点与凭据后，对基线与 HEAD 各跑 `--subset vibe --limit 40`，再 `compare`。

### 偏差与备注

1. **Task G 提交 `9573e2ca` 被并行工作污染**：本分支有另一 worker 在并行提交 console 改动并往共享 index 暂存文件。Task G 提交时 `git commit` 提交了整个 index，把 worker 已暂存的 21 个 console 文件一并纳入（本应只含 `baseHandler.py` + `test_failure_policy.py`）。事后尝试 `git reset --soft` + 选择性 unstage 修复被安全钩子拒绝（属 index 手术，无用户授权），且 worker 已在该提交之上新建 `f8b07361`，重写历史会孤立其后提交。故**保留现状**：分支内容正确完整（21 个 console 文件本就该提交，只是归属在我的提交信息下），未重写。自 Task H 起改为「先 `git add` 显式路径 → 单独运行 `git diff --cached --name-only` 核对 → 核对无误才 commit」的两阶段流程，Task H 提交 `4e76df1f` 已验证只含 2 个目标文件。
2. R2 失败策略在 M1 以**默认关闭**方式落地（`enforce_failure_policy=False`），v1 异常路径字节级不变；`response_context_for` 基类返回 `None`，具体 handler 的 InT 覆盖与 `text_output_queue` 装配留待 M2。
3. 运行时诊断码（`NODE_SR_MISMATCH` / `ENV_MISSING` / `DEPENDENCY_MISSING` / `PLATFORM_LIVE_TRANSCRIPTION`）按计划推迟到 M2。
