# 机器展开行模型名与参数展示 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 机器展开行的模型列显示模型注册名（无本机目录），参数列行内只显示 `port`，完整参数改为悬停/聚焦展示。

**Architecture:** agent 额外上报“去目录”的 `model_labels`；模型卡新增 `modelFileNames` 别名列并经 `/internal/model-cards` 同步到 console；机器页用纯函数把 agent 标签按别名映射为注册名，参数单元格用 tooltip 兜底完整信息。

**Tech Stack:** Python 3.12 / FastAPI / SQLAlchemy / Alembic；Vue 3 `<script setup>` / TypeScript / antd-vue `a-tooltip` / vitest。

**Spec:** `docs/superpowers/specs/2026-12-02-console-machines-model-display-design.md`

## Global Constraints

- 不执行 `git commit`；工作区已有未提交改动（`api/models.ts`、`models.viewmodel.ts`、`ModelEditForm.vue`、init SQL、0036/0037 迁移）必须原样保留，只做定点补丁。
- 不修改心跳协议版本、鉴权、`model_names`（云端 API 名）语义、`deploy_agent_sync_service` 的未注册模型统计。
- agent 侧 `model` 字段仍受 128 字符截断约束；新增字段只能旁挂，不能替换 `params` 中的原始路径。
- Alembic 新迁移父版本固定为 `0037_pipe_pipeline_updated_by`。
- 不新增 npm / pip 依赖；i18n 中英文键同步。

## Review Focus

- 旧 agent 仍上报带目录的整串：机器页必须先取 basename 再匹配，回退也只显示 basename（Task 5 测试）。
- Windows 路径与大小写差异：`\` 与 `/` 都当作分隔符，别名匹配大小写不敏感（Task 1 / Task 5 测试）。
- 别名含空白或分号：trim 后参与匹配，空片段丢弃（Task 5 测试）。
- 未注册模型（`smart-turn` 等）：回退 basename，不显示空串或破折号（Task 5 测试）。
- `port` 缺失或非数字参数值：行内显示 `—`，tooltip 完整列表不为空且不触发行折叠（Task 5 测试）。

---

### Task 1: Agent 上报去目录的模型标签

**Files:**
- Modify: `src/speech_to_speech/agent/pipeline_inspect.py:29-103,177-192`
- Test: `tests/test_agent_collection.py`

**Interfaces:**
- Consumes: `collect_pipeline_deployment` 现有返回 `{models, params, vram_gb}`。
- Produces: 返回新增 `model_labels: dict[str, str]`；`_model_label(value: Any) -> str` 供单测直接调用。

- [ ] **Step 1: 写失败测试**（`tests/test_agent_collection.py`）：
  ```python
  def test_model_label_strips_windows_and_posix_dirs():
      assert pipeline_inspect._model_label("D:/work/cache/qwen3-asr-0.6b-hf") == "qwen3-asr-0.6b-hf"
      assert pipeline_inspect._model_label("/root/.cache/qwen3-tts-model\\") == "qwen3-tts-model"
      assert pipeline_inspect._model_label("qwen3.5-2b") == "qwen3.5-2b"

  def test_pipeline_deployment_exposes_model_labels_without_dirs(agent_env, monkeypatch):
      monkeypatch.setattr("speech_to_speech.agent.pipeline_inspect._nvidia_smi_vram", lambda: 4.75)
      snapshot = pipeline_inspect.collect_pipeline_deployment(agent_env)
      assert snapshot["model_labels"] == {"stt": "asr-1.7b", "llm": "qwen3.8-27b", "tts": "qwen3-tts"}
      assert snapshot["models"]["stt"] == "/models/asr-1.7b"  # 原始值仍保留
  ```
- [ ] **Step 2: 运行失败**：`python -m pytest tests/test_agent_collection.py -k "model_label" -v`，预期 `_model_label` 不存在。
- [ ] **Step 3: 实现**：新增 `_model_label`；`collect_pipeline_deployment` 在写 `result["models"]` 时同步写 `result["model_labels"]`；`enrich_workload` 用 `snapshot["model_labels"]` 填声明式服务行与 pipeline 行的 `row["model"]`（仍截 128），`params` 与 `models` 原值不动。
- [ ] **Step 4: 跑测试**：`python -m pytest tests/test_agent_collection.py -v`，全绿；再跑 `python -m pytest tests/test_agent_commands.py -v`。
- [ ] **Step 5: 不提交**。

### Task 2: 模型卡新增 `modelFileNames` 并导出

**Files:**
- Modify: `src/speech_to_speech/model_registry.py:33-49`
- Modify: `src/speech_to_speech/models/builtin.py`（本地权重卡片种别名）
- Modify: `src/speech_to_speech/pipeline/spec/model_cards.py:105-124`
- Modify: `console/backend/app/seed_data/model_cards.json`（重新生成）
- Test: `tests/test_model_cards_export.py`

**Interfaces:**
- Consumes: `ModelCard` dataclass。
- Produces: `ModelCard.model_file_names: str`；快照卡片字段 `modelFileNames: str`。

- [ ] **Step 1: 写失败测试**（`tests/test_model_cards_export.py`）：
  ```python
  def test_export_includes_local_weight_file_names():
      cards = {c["id"]: c for c in build_model_cards()["cards"]}
      assert "qwen3-asr-0.6b-hf" in cards["qwen3-asr-1.7b-hf"]["modelFileNames"]
      assert "qwen3.5-2b" in cards["qwen3.5-4b-transformers"]["modelFileNames"]
  ```
- [ ] **Step 2: 运行失败**：`python -m pytest tests/test_model_cards_export.py -k file_names -v`，预期 KeyError。
- [ ] **Step 3: 实现**：dataclass 末尾加 `model_file_names: str = ""`；`_card_dict` 加 `"modelFileNames": card.model_file_names`；在已知本地权重卡片种别名，至少覆盖 `qwen3-asr-1.7b-hf`、`sensevoice-small`、`sensevoice-large`、`fireredasr2-aed`、`qwen3-tts-1.7b-customvoice`、`fireredtts3-base`、`qwen3.5-4b-transformers`、`voxcpm2-2b`、`minicpm-2b`、`whisper-medium`；云端卡片留空。
- [ ] **Step 4: 重新生成种子**：`PYTHONPATH=src python scripts/export_console_seeds.py --out-dir console/backend/app/seed_data`。
- [ ] **Step 5: 跑测试**：`python -m pytest tests/test_model_cards_export.py -v`，全绿。
- [ ] **Step 6: 不提交**。

### Task 3: Console 持久化与 API 暴露别名

**Files:**
- Create: `console/backend/alembic/versions/0038_model_card_file_names.py`
- Modify: `console/backend/app/models/mdl_registry.py:29-63`
- Modify: `console/backend/app/repositories/mdl_registry_repository.py:14-23,31-42`
- Modify: `console/backend/app/schemas/mdl_model.py:15-32`
- Modify: `console/backend/alembic/sql/init-postgresql.sql`、`init-sqlite.sql`（仅追加新列，保留已有未提交改动）
- Test: `console/backend/tests/integration/test_models_api.py`

**Interfaces:**
- Consumes: agent 卡片字段 `modelFileNames`。
- Produces: `mdl_card.model_file_names` 列；API 出入参 `modelFileNames`；DB→JSON 由 `repo.card_json` 输出。

- [ ] **Step 1: 写失败测试**（`tests/integration/test_models_api.py`）：PUT `/models/{id}` 带 `{"modelFileNames": "qwen3-asr-0.6b-hf;asr-1.7b"}`，断言返回体与再次 GET 均含该值。
- [ ] **Step 2: 运行失败**：`cd console/backend && python -m pytest tests/integration/test_models_api.py -k file_names -v`，预期字段被丢弃。
- [ ] **Step 3: 迁移与字段**：新建 revision `0038_model_card_file_names`（`down_revision="0037_pipe_pipeline_updated_by"`），`op.add_column("mdl_card", sa.Column("model_file_names", sa.String(512), nullable=False, server_default=""))`，PG 下加 COMMENT；downgrade drop；ORM 加同名字段；`_META_FIELDS` 增加 camel/snake 两个键；`_card_out` 增 `"modelFileNames": row.model_file_names`；`MdlCardUpdate` 增 `modelFileNames: str | None = Field(default=None, max_length=512)`；init SQL 两文件补列。
- [ ] **Step 4: 跑测试**：`python -m pytest tests/integration/test_models_api.py -v`，全绿；`alembic heads` 只显示一个 head `0038_model_card_file_names`。
- [ ] **Step 5: 不提交**。

### Task 4: 前端模型注册表单支持编辑别名

**Files:**
- Modify: `console/frontend/src/api/models.ts`（保留已有未提交改动）
- Modify: `console/frontend/src/views/models.viewmodel.ts`（保留已有未提交改动）
- Modify: `console/frontend/src/components/proto/ModelEditForm.vue`（保留已有未提交改动）
- Modify: `console/frontend/src/i18n/locales/zh-CN/models.ts`、`en-US/models.ts`
- Test: `console/frontend/src/views/models.viewmodel.spec.ts`

**Interfaces:**
- Consumes: `ModelCard.modelFileNames`。
- Produces: 表单 draft/model payload 字段 `modelFileNames: string`；i18n 键 `models.col.modelFileNames` 与 `models.edit.modelFileNamesHint`。

- [ ] **Step 1: 写失败测试**（`models.viewmodel.spec.ts`）：`draftFromCard(card({modelFileNames: 'qwen3-asr-0.6b-hf'}))` 与 `payloadFromDraft` 均保留该字段（沿用文件现有函数名）。
- [ ] **Step 2: 运行失败**：`cd console/frontend && npx vitest run src/views/models.viewmodel.spec.ts -t fileNames`，预期字段丢失。
- [ ] **Step 3: 实现**：`ModelCard` 加必填 `modelFileNames: string`，`ModelMetaUpdatePayload` 加可选；viewmodel 的 draft 类型、转换函数、提交 payload 同步；`ModelEditForm.vue` 在 `modelNames` 字段后新增同样式的输入框，ids 增 `modelFileNames`；中英文 i18n 加列标题和提示文案（提示“本地权重目录/文件名，分号分隔；用于机器页对应注册模型名”）。
- [ ] **Step 4: 跑测试**：`npx vitest run src/views/models.viewmodel.spec.ts`，全绿。
- [ ] **Step 5: 不提交**。

### Task 5: 机器页模型名映射与参数悬停

**Files:**
- Modify: `console/frontend/src/views/machines.viewmodel.ts:1-47`
- Modify: `console/frontend/src/views/machines.viewmodel.spec.ts`
- Modify: `console/frontend/src/views/InstancesView.vue:1-40,460-505,543-552`
- Modify: `console/frontend/src/i18n/locales/zh-CN/machines.ts:69`、`en-US/machines.ts:69`

**Interfaces:**
- Consumes: `listModels()` 返回的 `ModelCard[]`；`WorkloadRow.model` / `.params` / `.port`。
- Produces: `buildModelAliases(cards: ModelAliasSource[]): Map<string, string>`；`resolveModelLabel(model: string, aliases: Map<string, string>): string`；`workloadParamPort(params: Record<string, unknown> | undefined, fallback: number | null | undefined): string`；其中 `ModelAliasSource = Pick<ModelCard,'modelId'|'name'> & Partial<Pick<ModelCard,'repoId'|'modelFileNames'>>`。

- [ ] **Step 1: 写失败测试**（`machines.viewmodel.spec.ts`）：
  ```ts
  const cards = [
    { modelId: 'qwen3-asr-1.7b-hf', name: 'Qwen3-ASR-1.7B', modelFileNames: 'qwen3-asr-0.6b-hf;qwen3-asr-model-hf', repoId: 'Qwen/Qwen3-ASR-1.7B-hf' },
    { modelId: 'qwen3.5-4b-transformers', name: 'Qwen3.5-4B', modelFileNames: 'qwen3.5-2b' }
  ]
  expect(resolveModelLabel('D:/work/cache/qwen3-asr-0.6b-hf · qwen3.5-2b', buildModelAliases(cards)))
    .toBe('Qwen3-ASR-1.7B · Qwen3.5-4B')
  expect(resolveModelLabel('cache/smart-turn-v3.2-cpu.onnx', buildModelAliases(cards)))
    .toBe('smart-turn-v3.2-cpu.onnx')
  expect(workloadParamPort({ port: 8765 }, null)).toBe('8765')
  expect(workloadParamPort({}, null)).toBe('—')
  ```
- [ ] **Step 2: 运行失败**：`cd console/frontend && npx vitest run src/views/machines.viewmodel.spec.ts -t "ModelLabel"`，预期函数未导出。
- [ ] **Step 3: 实现纯函数**：别名键统一 trim + toLowerCase，来源为 `modelFileNames`、`modelId`、`name`、`repoId` 末段；展示值为 `name || modelId`；`resolveModelLabel` 按 `·` 分段、每段先取 basename（`/` 与 `\` 都支持）、先查原始段再查 basename、最后回退 basename，用 ` · ` 拼接；`workloadParamPort` 取 `params.port ?? fallback`，空值返回 `—`。
- [ ] **Step 4: 接入页面**：`InstancesView.vue` import `listModels` 与三个纯函数；`onMounted` 拉取一次模型卡（失败静默、保持空别名表），computed 生成 aliases；模型单元格改为 `{{ resolveModelLabel(wl.model, aliases) }}`；参数单元格行内显示 `port = {{ workloadParamPort(wl.params, wl.port) }}`，外包 `a-tooltip`，`#title` 插槽用 `<pre class="param-list">` 输出 `workloadParamEntries(wl.params).map(p => \`${p.key} = ${p.value}\`).join('\n')`，标题沿用 `t('machines.admin.paramsCount', {n: ...})`，触发元素加 `@click.stop` 且 `tabindex="0"`。
- [ ] **Step 5: 跑测试**：`npx vitest run src/views/machines.viewmodel.spec.ts`，全绿；`npx vue-tsc --noEmit 2>&1 | Select-String "InstancesView|machines.viewmodel"` 无新增错误。
- [ ] **Step 6: 不提交**。
