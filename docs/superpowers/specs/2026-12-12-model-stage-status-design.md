# 设计：vad/ASR/LLM/TTS 模型启动连通性检测与状态展示

日期：2026-12-12 · 范围：console/backend + console/frontend · 状态：已确认（需求即用户输入）

## 1. 需求摘要

1. **容错**：任一环节模型不存在/连不上时，控制台应用仍正常启动，不中断、不崩溃。
2. **启动状态采集**：应用启动早期对 vad、ASR(内部 kind=stt)、LLM、TTS 四环节独立做连通性检测；连通正常=online，检测失败或连接异常=offline，未配置模型=offline。
3. **持久化**：状态写入控制台数据库持久化。
4. **字段扩展**：`pipe_pipeline_model` 新增状态值字段存储状态。
5. **前端展示**：前端清晰区分四模型 online/offline 状态（直观视觉标识）。

约束：各检测独立执行互不影响；采集在启动完成前结束；持久化带异常捕获+重试；遵循现有架构（router→service→repository、Alembic 迁移、comments.py 注释、init-sql 再生成、i18n zh/en、28px/12px 控件风格），向后兼容。

## 2. 现状关键事实

- `PipePipelineModel`（`app/models/pipe_binding.py`）：`pipeline_id + block_id` 唯一，含 `kind`（vad/stt/llm/tts/…）、`model_id`（FK `mdl_card.model_id`，SET NULL）、`params/recommended/updated_at`。无状态字段。
- `MdlService`（`app/models/mdl_service.py`）：`service_id`、`kind`、`endpoint`(String255，agent 上报，可为空)、`state`(String32，默认 registered)、`model_card_id`(FK 卡片)。
- 启动流程：`app/main.py::_lifespan`（异步），依次 seed（服务目录、实例、卡片等），随后 `yield`。seed 失败仅 log.error 不中断（现有容错口径）。
- DB：PostgreSQL 主 + SQLite 兼容；JSON 用 `sqlalchemy.JSON`（PG 渲染 JSONB）。迁移在 `alembic/versions/`（最新 0047），新增字段需 `batch_alter_table`（SQLite 兼容）。注释集中在 `app/models/comments.py`，由「refresh comments」迁移落地（0047 模式）。`alembic/sql/init-*.sql` 由 `scripts/dump_schema_sql.py` 离线渲染生成，`tests/unit/test_schema_sql.py` 校验防漂移。
- 绑定读取：`app/services/pipe_binding_service.py::get_bindings` 返回 `models[]`（含 blockId/kind/modelId/card 等）；路由 `app/routers/pipe_templates.py` `GET/PUT /api/v1/pipeline/templates/{id}/bindings/models/{blockId}` 均经它。
- 探测口径参考：`capability_probe.py`（httpx AsyncClient、超时 env 可配、任何 HTTP 响应视为「路由存在」）、`status_service.py`（pool probe）。控制台不直连引擎，机器侧诊断走 agent（`bas_machine_test_service`）。
- 前端：Vue3 + ant-design-vue。模板工作台 `console/frontend/src/components/pipeline/PipelineTemplateWorkspace.vue`「模型」Tab 渲染 `bindings.models`（约 1105-1140 行，含 kind 标签、模型下拉）；「流水线」Tab 表格 modelId 列（约 890-900 行）。API 类型在 `console/frontend/src/features/pipeline/api/pipelineManage.ts`（`ModelBinding`、`TemplateBindings`）。i18n 前缀 `pipelineManage.pt.*`（zh-CN/en-US）。

## 3. 方案（已选）

**在控制台启动 lifespan 中新增「环节状态采集」服务，按 `pipe_pipeline_model` 行逐条判定并落库 `status` 字段；绑定 API 透传状态；前端在模板工作台展示状态标识。**

备选（未选）：A) 独立新表存四环节状态——与需求 4「字段加在 pipe_pipeline_model」不符；B) 由 agent 侧探测回执——依赖机器在线，控制台单独部署时无回执，且需求要求启动期即完成；C) 前端实时轮询引擎探测——控制台无法直连引擎端点，超出范围。

## 4. 详细设计

### 4.1 数据模型（向后兼容）

`PipePipelineModel` 新增：

```python
status: Mapped[str] = mapped_column(String(16), nullable=False, default="offline", server_default="offline")
```

- 取值仅 `online` / `offline`。存量行经迁移 `server_default="offline"` 回填，语义正确（未采集前视为未连通）。
- `comments.py` 的 `pipe_pipeline_model` 增加 `"status": "模型连通状态（online/offline，启动期采集）"`。

### 4.2 迁移

新增 `alembic/versions/0048_pipe_model_status.py`：

- `upgrade`：`batch_alter_table` 加列 `status`，`sa.String(16)`，`server_default="offline"`，`nullable=False`；随后按 0047 的 `comment_statements` 模式给新列落注释（复用 `app.models.comments`）。
- `downgrade`：`batch_alter_table` drop column。
- 完成后运行 `python scripts/dump_schema_sql.py` 再生成 `alembic/sql/init-sqlite.sql`、`init-postgresql.sql`（否则 `test_schema_sql` 失败）。

### 4.3 状态采集服务

新增 `app/services/pipe_model_status_service.py`：

- 常量：`STAGE_KINDS = ("vad", "stt", "llm", "tts")`（ASR 对应内部 kind `stt`）；`STATUS_ONLINE="online"`、`STATUS_OFFLINE="offline"`。
- `_probe_model(db, model_id, cache) -> bool`（单模型连通性，容错：内部任何异常→False）：
  1. 卡片不存在（`MdlCard` 查无）→ False（模型不存在）。
  2. 连通证据（任一命中即 online）：
     a. 该卡片关联的 `MdlService`（`model_card_id == model_id`）中，`endpoint` 以 `http://`/`https://` 开头者，用 `httpx.Client(timeout=3s)` GET；**收到任意 HTTP 响应（含 4xx/5xx）即视为可连通**（与 capability_probe 口径一致），传输异常则继续下一证据；
     3. 同一批服务中 `state == "online"` → True。
  3. 均无证据 → False。结果按 `model_id` 缓存，避免同模型重复探测。
- `refresh_all(session_factory, retries=3, retry_delay_s=1.0)`：
  - 整体 try/except + 重试循环（存储失败/异常不抛出，最终失败仅 `logger.error`）。
  - 每次尝试：开独立 session，遍历全部 `PipePipelineModel` 行；`model_id` 为空 → `offline`；否则按 `_probe_model` 结果写 `online/offline`；有变化才赋值（触发 `updated_at`）。commit；异常 rollback 后重试。
  - 单行异常不影响其他行（行级 try/except 跳过并 log warning）。
  - 只探测 `STAGE_KINDS` 内的 kind 行；其他 kind（如 voiceprint）保持原值不动。
- 探测总量有界：唯一 model_id 数 × 每模型最多 2 次 HTTP、各 3s 超时。

### 4.4 启动接线（main.py）

`_lifespan` 中、seed 步骤之后、`yield` 之前（启动完成前完成采集）：

```python
# 环节模型状态采集（2026-12-12）：vad/stt/llm/tts 连通性检测并落库，
# 全程容错，任何失败不阻断启动。
try:
    await asyncio.to_thread(pipe_model_status_service.refresh_all, session_scope)
except Exception as exc:  # pragma: no cover - 防御性兜底
    logger.error("model stage status refresh failed: {}", exc)
```

`refresh_all` 内部已容错，此处双保险满足「单个模型失败不影响整体启动」。

### 4.5 API 透传

`pipe_binding_service.get_bindings` 的 `models_out` 增加 `"status": mr.status if mr else STATUS_OFFLINE`（`put_model_binding` 返回同结构，自动携带）。不新增端点（YAGNI）；`sync_bindings` 新建行不显式写 status（默认 offline，下次启动采集刷新）。

### 4.6 前端展示

- `pipelineManage.ts`：`ModelBinding` 增加 `status: string`。
- `PipelineTemplateWorkspace.vue`：
  - 「模型」Tab 每行 kind 标签旁增加状态标识：online=绿色（`color="success"` 的 a-tag「在线」/圆点），offline=灰色（「离线」）。
  - 「流水线」Tab 表格 modelId 列：有模型时同样附加小色点（span + 内联样式或局部 class，绿/灰）。
  - 状态缺失（旧缓存/异常）按 offline 渲染。
- i18n：zh-CN/en-US 增加 `pipelineManage.pt.status.online`（在线/Online）、`pipelineManage.pt.status.offline`（离线/Offline）。
- 视觉规范遵循项目记忆：下拉/标签对比度达标，不使用白底白字。

### 4.7 测试

- `tests/unit/test_pipe_model_status.py`（纯逻辑，mock db/HTTP）：
  - kind→stage 映射与 `STAGE_KINDS` 过滤（非四环节行不改写）；
  - 未配置（model_id=None）→ offline；卡片缺失 → offline；
  - endpoint 有响应 → online；endpoint 传输失败但 state=online → online；全无 → offline；
  - `refresh_all` 抛异常时不向外抛（容错）。
- 现有 `test_schema_sql.py` 在再生成 init-sql 后应继续通过；`test_seed_service.py`、`test_pipeline_service.py` 等涉及 get_bindings 断言若对 dict 键做全等比较需同步补 `status` 键（实现时以实际断言为准，最小修改）。

## 5. 不做（YAGNI）

- 不新增独立状态表、不加定时刷新/心跳（需求仅启动期采集）。
- 不新增手动重探端点。
- 不改动引擎侧（speech_to_speech 包）任何代码。
- 不做 git 提交（未获显式提交指令）。

## 6. 验收清单

- [ ] 全新库启动：无任何模型配置时控制台正常启动，`pipe_pipeline_model.status` 全为 offline。
- [ ] 配置了不可达模型的模板：启动不中断，对应行 offline，其余环节独立判定。
- [ ] 配置了可达服务（endpoint 可响应）的模板：对应行 online。
- [ ] 存储异常（如只读库）：启动仍完成，仅 log。
- [ ] 前端模板工作台「模型」Tab 与「流水线」Tab 可见 green/灰 状态标识，中英文案正确。
- [ ] `pytest tests/unit` 通过；init-sql 与迁移一致。