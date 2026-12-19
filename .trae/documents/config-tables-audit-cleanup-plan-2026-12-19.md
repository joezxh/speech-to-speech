# 配置表与部署参数/管线管理模块全面审计及清理方案

- 审计日期：2026-12-19
- 审计范围：`console/backend`（FastAPI + SQLAlchemy + Alembic，迁移头 `0054_model_capability_metadata`）、`console/frontend`（Vue3 + TS），并追溯 `src/speech_to_speech` 引擎侧端点
- 指定表：`cfg_agent_config_version`、`cfg_config`、`cfg_front_setting`、`cfg_machine_draft`、`cfg_machine_value`、`cfg_profile_doc`、`cfg_template`、`pipe_draft`、`pipe_engine_snapshot`、`pipe_pipeline`、`pipe_pipeline_model`、`pipe_pipeline_service`、`pipe_turn_event`、`bas_instance`（实际另发现已删表的孤儿 ORM `param_draft`）
- 审计方式：全量静态引用排查（模型 → 迁移 → repository/service/router → 前端 api/store/view → 测试/脚本/CI/文档），未连接运行数据库、未修改任何业务代码
- **状态：待负责人确认。确认前不执行任何删除/迁移/代码修改。**
- **v2 深化补充（2026-12-19）**：已追加机器核对的三份可追溯清单（见第十章）：[`appendix-a-config-items.csv`](./appendix-a-config-items.csv)（782 项配置逐项清单）、[`appendix-b-endpoint-reference.md`](./appendix-b-endpoint-reference.md)（220 端点 × 179 前端调用 × 15 Agent 调用 × 测试交叉引用）、[`appendix-c-table-chains.md`](./appendix-c-table-chains.md)（15 张表全链路矩阵），并新增 5 项死代码/契约漂移发现（N1–N5）与 Q7/Q8 两个决策点。

---

## 一、执行摘要

14 张指定表中 **12 张为活跃表**（存在真实读写链路与前端/agent 消费方），**1 张事实退役表 `pipe_draft`**（运行时读写已全部切换到 `pipe_pipeline` 行，仅种子逻辑与测试仍引用，物理表未写 drop 迁移），**1 张需区分两层身份的表 `cfg_config`**（表本身被配置三级回落存储活跃使用，但其 HTTP CRUD 端点前端零调用）。

另发现：

- **孤儿 ORM 1 个**：`app/models/param_draft.py` 映射的 `param_draft` 表已在迁移 `0030_normalize_schema.py:201` 被 drop，模型文件零导入。
- **隐藏旧页面 1 个**：`ParamsView.vue`（路由 `deploy/profile`，`hidden: true`）及其专属 `stores/draft.ts`、`POST /profiles/{profile}/draft` 仍在；但同路径的 GET/DELETE/audit 端点仍被新管线编辑器用于「历史扁平参数补丁合并」，**不能整组删除**。
- **两套「模板」体系并存且未打通**：`cfg_template`（参数模板，独立导航页 `/templates`）与 `pipe_pipeline` 模板行 + `pipe_pipeline_model/service` 绑定（管线模板，管线管理内）。当前 `DeployParamsModal` 未引用任何参数模板 API；`DeployView.vue` 内存在无元素引用的 `.filter-tpl-*` 死样式。
- **根目录临时调试文件 3 个**：`_test_fix.py`（文件本身已损坏，调用未导入的 `text()`）、`_debug_split.py`、`_verify_badges.py`，无任何 CI/代码引用。
- **一次性脚本约 12 个**：`scripts/` 下 `rename_*`、`fix_*`、`detect_stale_aliases`、`inspect_names`、`update_migration_tests`、`add_remaining_fks2` 等，仅历史方案文档引用，CI 不调用。

清理按风险分为 5 个批次（见第六章），其中**批次 1（死文件/死样式）与批次 2（pipe_draft 退役迁移）可在备份与测试验证后落地；批次 3 为旧参数页下线；批次 4/5 涉及产品方向与外部集成确认，默认不在首轮执行**。

---

## 二、14 张指定表 + 1 张关联孤儿表的引用关系总表

判定图例：🟢 活跃（有真实读写与消费方）｜🟡 表层活跃但部分入口存疑｜🔴 事实退役/孤儿

| # | 表 / ORM（文件） | 判定 | 写入方（关键证据） | 读取/消费方（关键证据） | 前端入口 |
|---|---|---|---|---|---|
| 1 | `cfg_agent_config_version` / `CfgAgentConfigVersion`（`app/models/cfg_machine_config.py:59-83`） | 🟢 | `agent_config_service.py` 下发配置时写 YAML+env 快照与 hash，按机器保留 N 个版本并清理 | 机器配置版本列表/回滚、agent 拉取配置 ETag 校验；`cfg_machine_config_service.py`、`machine_relation_service.py`、`bas_machine_service.py` 引用 | 部署页机器配置/版本（`api/machineConfig.ts`） |
| 2 | `cfg_config` / `CfgConfig`（`app/models/cfg_config.py:11-36`） | 🟡 | 配置存储层 `app/config/_store.py` 将 DB 作为三级回落（DB→文件→env）的第一级写入；`PUT /api/v1/config`（`routers/cfg_config.py:50`） | `_store.py` 运行时读取；HTTP `GET /api/v1/config`、`GET /config/schema`（`cfg_config.py:32,44`）**前端零调用**，仅 `tests/integration/test_console_config_api.py` 覆盖 | 无（HTTP 端点）；DB 层被全后端配置读取隐式使用 |
| 3 | `cfg_front_setting` / `CfgFrontSetting`（`app/models/cfg_front_setting.py:11-29`） | 🟢 | `cfg_front_setting_service.py` → `PUT/POST /api/v1/settings/front`、`/settings/front/reset`（`routers/cfg_front_settings.py:21`） | 全局前端偏好读取；`stores/settings.ts:55/67/81` 调 `settingsApi.getFront/putFront/resetFront`（`api/settings.ts:60-64`）；`VoiceView.vue:265-268` 作为音色/人设/指令持久真源 | 设置页、语音视图、settings store |
| 4 | `cfg_machine_draft` / `CfgMachineDraft`（`cfg_machine_config.py:36-56`） | 🟢 | `PUT /api/v1/machines/{id}/draft`（机器级参数草稿，version 乐观锁）；`machineConfigApi.putDraft`（`api/machineConfig.ts:181`） | 部署参数弹窗回显 draft→actual→expected→default 优先级；drift 对比、下发前校验 | `DeployView.vue` + `components/deploy/DeployParamsModal.vue`（弹窗两个入口：实例操作列、管线节点） |
| 5 | `cfg_machine_value` / `CfgMachineValue`（`cfg_machine_config.py:11-33`） | 🟢 | agent 上报、agent-sync（`deploy_agent_sync_service.py`）、部署 push 回执写机器实际值 | drift 检测、`/machines/{id}/config/view`、配置对比、部署页回显 | 部署页实例表格/参数弹窗 |
| 6 | `cfg_profile_doc` / `CfgProfileDoc`（`app/models/cfg_profile_doc.py:22-37`） | 🟢 | 迁移 `0052` 入库基底文档；`scripts/import_profile_docs.py` 可从磁盘 `.env`/yaml 导入（仅导入工具） | **2026-12-17 起成为渲染基底唯一来源**：`publish_flow_service.py`、`renderer_service.py`、`agent_config_service.py`（读取 `env` 基底）；`cfg_profiles.py` 相关查询 | 管线发布/部署下发链路（无独立 CRUD 页面） |
| 7 | `cfg_template` / `CfgTemplate`（`app/models/cfg_template.py:22-44`） | 🟢（但与部署弹窗未打通，见 P3-6） | `cfg_template_service.py` 经 `/api/v1/templates` CRUD（`routers/cfg_templates.py:19`），含字段校验、runtime/restart 分类、审计 | `api/templates.ts:48-54` → `stores/templates.ts` → `views/TemplatesView.vue`（导航 `/templates`，`router/index.ts:64-65`，navOrder 25）、`components/proto/TemplatePanel.vue`、`TemplateSelectBar.vue`（仅 TemplatesView 引用） | 主导航「参数模板」页（独立页面） |
| 8 | `pipe_draft` / `PipeDraft`（`app/models/pipe_draft.py:11-35`） | 🔴 事实退役 | **运行时已无 ORM 写入**；仅 `seed_service.py:22,277,297` 新库种子块仍写该表 | **运行时已无 ORM 读取**：`repositories/pipe_draft_repository.py` 虽保留类名，但全部读写已改道 `pipe_pipeline` 非模板行（文件头注释明示适配层）；引用仅剩 7 个测试文件与 `models/__init__.py:30,72` 导出 | 无（前端所有 `/pipeline/{profile}/draft` 已落到 `pipe_pipeline`） |
| 9 | `pipe_engine_snapshot` / `PipeEngineSnapshot`（`app/models/pipe_engine_snapshot.py:13-37`） | 🟢 | `pipe_agent_sync_service.py` 按 `machine_id` upsert agent 上报的引擎快照 | `routers/bas_machines.py:18` 导入、`:431` 机器 pipeline-overview 查询；`machine_pipeline_overview_service.py`、`machine_relation_service.py` 消费 | 部署/机器页管线概览、快照对比（`pipeline-overview`） |
| 10 | `pipe_pipeline` / `PipePipeline`（`app/models/pipe_pipeline.py:11-47`） | 🟢 核心表 | `/api/v1/pipeline/...` 草稿保存（revision CAS）、模板创建/另存、`apply-draft`、发布；`pipe_pipeline_service.py`、`pipe_template_service.py`、`pipe_document_service.py`、`pipe_draft_repository.py`（适配层） | `pipe_pipeline.py` 路由（prefix `/api/v1`，`:42`）、`pipe_templates.py`（prefix `/api/v1/pipeline/templates`，`:19`）；`features/pipeline/api/pipelineManage.ts`、`api/pipeline.ts`；`PipelineView.vue`、`PipelineManageView.vue` | 管线管理列表、模板 Tab、可视化编辑器、草稿/校验/合并/发布 |
| 11 | `pipe_pipeline_model` / `PipePipelineModel`（`app/models/pipe_binding.py:24-52`） | 🟢 | 模板绑定模型 + 推荐参数；`pipe_template_service.py` 同步绑定；agent-sync 幂等写入 | 模板详情/可视化编排、`apply-draft` 时复制绑定、模板推荐参数一键应用 | 管线管理-模板详情/编排 |
| 12 | `pipe_pipeline_service` / `PipePipelineService`（`app/models/pipe_binding.py:55-80`） | 🟢 | 模板绑定服务 + 标准化参数；同上 | 同上；部署页服务/模型维度联动 | 管线管理-模板详情 |
| 13 | `pipe_turn_event` / `PipeTurnEvent`（`app/models/pipe_turn_event.py:12-47`） | 🟢 | `services/pipe_metrics_service.py:280` `session.add_all(rows)` 批量归档、`:295` 构造 `PipeTurnEvent`（来自实时 feed 帧） | `/api/v1/pipeline/events/archive`、`/pipeline/.../replay-step`（`api/pipeline.ts:71,80`）；`TurnSwimlane.vue` 泳道/回放（`PipelineView.vue:10,642-646`） | 管线编辑器底部 Turn 泳道、事件归档/回放 |
| 14 | `bas_instance` / `BasInstance`（`app/models/bas_instance.py:11-45`） | 🟢 | `bas_instances.py`（prefix `/api/v1`，`:28-29`，含 hangup_router）实例注册/启停/drain/权重 | `OverviewView.vue`、`TrafficView.vue` 经 `api/instances.ts` 调 `/instances`；`pipe_turn_event.instance_id` 外键指向它；`pipe_agent_sync_service`、`ops_lb_*` 负载均衡消费 | 总览、流量/负载、轮次事件归属 |
| 附 | `param_draft` / `ParamDraft`（`app/models/param_draft.py:11-14`） | 🔴 孤儿 | 无（表已于 `0030_normalize_schema.py:201` drop） | 无任何 `app/` 内导入；仅文件自身定义。`repositories/draft_repository.py:1` 与 `pipe_draft_repository.py:98`、`pipe_draft.py:16,30` 仅剩历史说明注释 | 无 |

> 说明：`bas_instance`（实例注册：权重/标签/drain/集群/机器）、`bas_machine`（物理/逻辑机器）、`ops_instance_runtime`（运行时指标）是三个不同层次，**不属于重复表，禁止按名称相似误删**。

---

## 三、两大模块功能点与完整调用链清单

### 3.1 【部署参数】模块

**前端入口**

- 部署页 `views/DeployView.vue`：实例/服务/模型/管线等 Tab + 元数据管理（第 5 个 Tab，`meta_catalog_entry` / `meta_catalog_console_entry` 二级切换 + 右侧抽屉 CRUD）。
- 参数弹窗 `components/deploy/DeployParamsModal.vue`：左侧 9 个 stage 固定导航 + 修改计数 badge、category 筛选与搜索、按元数据 `type` 匹配控件（boolean/enum→下拉、integer→数字校验、其余文本）、修改淡黄高亮、draft→actual→expected→default 四级取值；底部三个生效按钮：**应用热更新 / 模型重载 / 应用&重启**；支持导出 patch JSON、重置修改。两个打开入口：实例表格操作列「参数设置」、管线节点「参数设置」（自动定位 stage）。
- 模型选择联动：选中 STT/LLM/TTS/VAD 模型后调 `GET /api/v1/models/{model_id}/config-params`，自动回填 `api_key/base_url/model_name/backend` 等公共默认值（后端 `mdl_models.py` + 目录服务）。

**配置项真源与三级拉取**

1. 代码真源：各后端 `backend_registry` 的 dataclass schema（反射生成目录）。
2. 同步：`scripts/sync_parameter_catalog.py` 反射 → 迁移 `0053_sync_parameter_catalog` 幂等 upsert（项目记录：725 条引擎参数 + 57 条控制台参数，以库实测为准）+ 软删废弃项 + 部分唯一索引；`0054` 追加模型能力元数据。
3. 运行时目录：`meta_catalog_entry` / `meta_catalog_console_entry`，CRUD 后立即 `_schema.invalidate()` + `catalog_service.invalidate()` 进程内生效（路由 `routers/meta_catalog.py`，prefix 见该文件）。
4. 配置值三级回落：`app/config/_store.py` 读 `cfg_config`（DB）→ 配置文件 → 环境变量；控制台侧另有 `cfg_front_setting` 存全局前端偏好。

**机器参数写入/下发/回执链路（主链路）**

```
DeployParamsModal 本地暂存 patch
  → machineConfigApi.putDraft(machineId, patch, version)        api/machineConfig.ts:181
  → PUT /api/v1/machines/{id}/draft                              routers/bas_machines.py + cfg_machine_config_service
  → cfg_machine_draft（version 乐观锁）
  → 「应用热更新」: deploy('push') / 命令通道                     api/machineConfig.ts:184-218
  → agent → 引擎 POST /internal/config/patch（按 stage/unit_index 聚合 applied/failed）
      （引擎端点注册于 src/speech_to_speech/api/openai_realtime/websocket_router.py）
  → 回执写 cfg_machine_value + deploy_agent_sync_run（ok/partial/failed 三态）
  → DeployView 悬浮层展示 agent-sync 结果；drift = draft vs value 对比
```

- Agent 同步统一入口：`POST /machines/{id}/agent-sync`（机器管理页「采集」与部署页共用 `deploy_agent_sync_service.py`），幂等同步 pipeline/模型/参数/服务及关联，输出未登记模型/服务诊断。
- 配置版本：下发渲染结果（YAML+env）写 `cfg_agent_config_version`（hash 去重、保留最近版本），供 agent ETag 拉取、版本列表与回滚。

**参数模板（`cfg_template`）链路——注意与弹窗未打通**

```
TemplatesView.vue（导航 /templates，navOrder 25）
  → stores/templates.ts → api/templates.ts:48-54
  → /api/v1/templates（cfg_templates.py:19，CRUD）
  → cfg_template_service.py（fields 校验对齐目录、effect=runtime/hot 或 restart、审计）
  → cfg_template 表
```

当前 `DeployParamsModal.vue` 与 `DeployView.vue` 中**没有**对 `templatesApi`/`/templates` 的调用（全仓 `templatesApi` 仅命中 TemplatesView、TemplatePanel、TemplateSelectBar、stores/templates、SettingsView 间接引用）。即项目记忆中「弹窗内引擎/控制台参数模板选择、预览、一键应用」的能力在当前代码快照中不存在或已被回退/移至独立页，需负责人确认预期形态（见决策点 Q2）。

### 3.2 【管线管理】模块

**前端结构**

- `views/PipelineManageView.vue`：管线/模板列表（路由 `/pipelines`，navOrder 22），含「模板」子 Tab。
- `views/PipelineView.vue`：可视化编辑器（路由 `/pipeline`），由 `features/pipeline/` 下组件/composable/api 支撑；底部 `TurnSwimlane.vue`。
- 旧隐藏页 `views/ParamsView.vue`（路由 `/deploy/profile`，`hidden`，`router/index.ts:76-78`）：旧 profile 参数树，仍保留草稿/发布操作。

**管线模板链路（`pipe_pipeline` 模板行 + 两张绑定表）**

```
PipelineManageView 模板 Tab / PipelineView 模板面板
  → features/pipeline/api/pipelineManage.ts
  → /api/v1/pipeline/templates（pipe_templates.py:19）
      ├─ GET 列表/详情、POST/PUT/DELETE、validate
      ├─ POST /{id}/apply-draft 「用作草稿」
      └─ /{id}/bindings（模型/服务绑定与推荐参数）
  → pipe_template_service.py
  → pipe_pipeline（is_template=true 行）
  → pipe_pipeline_model / pipe_pipeline_service（绑定 + 标准化推荐参数）
apply-draft：模板 document 整块替换目标 profile 的 pipe_pipeline 非模板行，
             清空 patch、revision+1、回填 template_id、同步绑定与能力快照
```

**草稿双契约（同一物理表 `pipe_pipeline` 行，两套 HTTP 门面）**

1. 新契约（v2 document）：`pipelineApi.getDraft/putDraft/discardDraft/validate/mergeParamDraft`（`features/pipeline/api/pipeline.ts`、`pipelineManage.ts`）→ `/api/v1/pipeline/{profile}/draft`（`pipe_pipeline.py:42`）→ `pipe_pipeline_service` / `pipe_draft_repository.py` 适配层 → `pipe_pipeline`。
   - `PipelineView.vue:201` 加载、`:325` 保存（500ms 防抖 `:307`）、`:393` 校验、`:409` 合并历史参数补丁、`:431` 丢弃。
2. 旧契约（扁平 patch）：`api/profiles.ts:11-22` → `/api/v1/profiles/{profile}/draft`（`cfg_profiles.py`）→ `cfg_draft_service.py` → `repositories/draft_repository.py` 兼容门面 → **同样落到 `pipe_pipeline` 行的 patch 列**。
   - `PipelineView.vue:15` 仅导入 `getDraft/discardDraft`；`:231` 用旧 GET 检测是否存在历史扁平补丁并提示「合并」，合并后 `:421` 调旧 DELETE 清 patch。
   - 旧 `saveDraft`（`profiles.ts:14-19`，POST）唯一消费方是隐藏页 `ParamsView.vue` 与 `stores/draft.ts`（`useDraftStore` 仅 ParamsView 使用，已用全仓 Grep 证实）。
   - `/profiles/{profile}/audit`（`profiles.ts:36-37`）仍被 `AuditView.vue` 使用，**审计端点必须保留**。

**发布链路**

```
PipelineView 发布/部署
  → publish_flow_service.py：以 cfg_profile_doc（DB）渲染基底 .env/yaml（2026-12-17 起唯一真源，
    磁盘 profile 文件仅作 import_profile_docs.py 的导入种子）
  → 合并 pipe_pipeline.document + patch → 校验/渲染 → 版本与审计（ops_audit / param 版本链路）
  → agent 下发 → cfg_agent_config_version + cfg_machine_draft/value
```

**校验三模式与干跑**

- 结构校验：前端编辑器 + 后端 `pipe_validate_service.py`（document schema/lift 归一）。
- 进程内离线校验：草稿 validate 端点（不连在线会话）。
- 实例在线校验：经机器/agent 命令通道对运行实例校验。
- 干跑：独立子进程执行（避免与在线会话争资源），视频节点走 mock 扩展；相关端点集中在 `pipe_pipeline.py`，执行清理前应以该文件最新路由清单复核（本次未逐端点展开）。

**运行观测链路（事件与快照，均为活跃）**

```
引擎/agent 实时 feed 帧 → pipe_metrics_service.py
  ├─ :280 add_all 批量归档 → pipe_turn_event（:295 构造行，FK bas_instance）
  └─ 内存指标/SSE → TurnSwimlane.vue
历史回放：GET /pipeline/events/archive、/pipeline/.../replay-step → api/pipeline.ts:71,80
Agent 同步：pipe_agent_sync_service → upsert pipe_engine_snapshot(machine_id)
机器概览：bas_machines.py:431 读快照 → pipeline-overview 对比
```

---

## 四、重复实现 / 废弃功能 / 冗余配置问题清单（含位置与影响）

### P1 确定死代码（零运行时引用，低风险）

**问题 1：孤儿 ORM `ParamDraft`（映射已删除的 `param_draft` 表）**

- 位置：`console/backend/app/models/param_draft.py:11-14`
- 证据：表在 `alembic/versions/0030_normalize_schema.py:201` 已 `drop_table("param_draft")`；`app/models/__init__.py` 未导出；全 `app/` 目录无 `ParamDraft` 导入，仅其余文件注释中的历史名词。
- 影响范围：无运行时影响；误导维护者以为该表仍存在；`Base.metadata` 若被测试用于 `create_all` 会凭空建出一张与迁移历史不一致的表（需在测试中确认是否触发，见验证项 V-TEST）。

**问题 2：后端根目录临时调试脚本**

- 位置：`console/backend/_test_fix.py`（内容已损坏：使用未导入的 `text()`，是一次性 DB 修复调试片段）、`_debug_split.py`、`_verify_badges.py`
- 证据：全仓文件名/符号 Grep 无任何 import、CI（`.github/workflows`）无调用、无文档引用；下划线前缀临时文件。
- 影响范围：仅仓库整洁度；误执行 `_test_fix.py` 会直接抛 `NameError`，无数据影响。

**问题 3：`DeployView.vue` 死样式 `.filter-sep` / `.filter-tpl-*`**

- 位置：`console/frontend/src/views/DeployView.vue` 样式区（约 `:1162-1187`，`.filter-tpl-select/.filter-tpl-btn/.filter-tpl-label/.filter-sep`）
- 证据：模板区 Grep `filter-tpl|filter-sep` 仅命中 `<style>` 定义，无任何元素 class 引用；系旧版过滤栏内模板选择器移除后的残留。
- 影响范围：仅 CSS 体积与误导，无功能影响。

### P2 事实退役的数据表与种子双写（中低风险，需迁移 + 测试改造）

**问题 4：`pipe_draft` 物理表已停用但未清理，且种子仍在写**

- 位置：
  - ORM：`app/models/pipe_draft.py:11-35`；导出 `app/models/__init__.py:30,72`
  - 适配层（**类名保留、底层已换表**）：`app/repositories/pipe_draft_repository.py`（全部读写指向 `pipe_pipeline`，文件头与 `:98` 注释说明合并自 `param_draft`）
  - 残留写入：`app/services/seed_service.py:22`（import）、`:277`（`db.query(PipeDraft).count()`）、`:297`（`db.add(PipeDraft(...))`，约 `:276-309` 整块旧草稿种子）
  - 物理表：全迁移目录无 `drop_table("pipe_draft")`（已核实），故开发/生产库中表仍存在；`alembic/sql/init-sqlite.sql`、`init-postgresql.sql` 为离线全量产物，其中包含该表历史 DDL 属正常现象，清理迁移后需重新生成。
  - 测试引用：`tests/` 下约 7 个文件（如 `test_pipeline_draft.py`、`test_seed_service.py`、迁移 `0036` 测试等，执行阶段以 Grep 实测清单为准）。
- 影响范围：
  - 新库种子向无人读取的表写数据，浪费且造成「草稿有两份」的错觉；
  - 后续维护者可能误把 `PipeDraft` 当现行模型开发；
  - 不影响现网功能（运行时请求不读该表）。
- 关键前置核查：必须确认目标库 `pipe_pipeline` 中每个 `profile` 都已有对应非模板行（0036 迁移做过 lift/回填），且 `pipe_draft` 中不存在未合并的独有 `patch`/`document`。核查 SQL 见附录 B。

### P3 重复/多轨/疑似预留（需负责人决策，默认不删数据）

**问题 5：旧 profile 参数页与旧草稿写入口（前端隐藏 + 后端 PUT）**

- 位置：
  - 路由：`console/frontend/src/router/index.ts:76-78`（`deploy/profile` → `ParamsView.vue`，`hidden: true`，全仓无 `router.push({name:'deploy-profile'})`，仅手输 URL 可达）
  - 页面/Store：`views/ParamsView.vue`、`stores/draft.ts`（`useDraftStore` 全仓仅 ParamsView 消费）
  - 旧写 API：`api/profiles.ts:14-19` `saveDraft`（POST）；后端 `cfg_profiles.py` 的 `PUT /profiles/{profile}/draft` → `cfg_draft_service.save_draft`
- **不可整组删除的原因**：同文件的 `getDraft`（GET `:11-12`）、`discardDraft`（DELETE `:21-22`）仍被 `PipelineView.vue:231,421` 用于历史扁平补丁检测与合并后清理；`getAudit`（`:36-37`）被 `AuditView.vue` 使用。
- 影响范围：旧页面仍可写一份与新编辑器同表（`pipe_pipeline.patch`）的数据，绕过 v2 document 编辑形态，存在双入口语义不一致风险；但它也是扁平 patch 合并功能的兜底操作面。
- 建议：分两步——先下线隐藏页 + store + 前端 `saveDraft` 与后端 PUT（批次 3a）；观察一个版本后，再评估移除 GET/DELETE 旧门面与 `cfg_draft_service`（批次 3b，前提是历史扁平 patch 已全部合并）。

**问题 6：两套「模板」体系并存、命名相同且未打通**

- A 套（参数模板）：`cfg_template` 表 + `/api/v1/templates` + 导航页 `/templates`（`TemplatesView.vue`），模板内容是**参数键值集合**，带 `effect=runtime/restart`、`scene`、`min_vram_gb`、`fields_json` 校验。
- B 套（管线模板）：`pipe_pipeline` 中 `is_template=true` 行 + `pipe_pipeline_model/service` 绑定，API `/api/v1/pipeline/templates`，模板内容是**完整管线 document + 模型/服务绑定 + 推荐参数**，支持可视化编排与「用作草稿」。
- 问题：两者中文都叫「模板」，数据模型、API、页面完全独立；部署参数弹窗（参数编辑主场景）当前未接 A 套，A 套的 runtime/restart 分类与弹窗三按钮（热更/重载/重启）本应天然联动却未接线。
- 影响范围：用户认知成本、重复的模板 CRUD/审计/校验逻辑（`cfg_template_service.py` 与 `pipe_template_service.py` 各有一套名称校验、CAS、审计）；但两者业务语义不同（参数预设 vs 管线蓝图），**不建议直接删表**，需产品决策（Q2）。

**问题 7：`/api/v1/config*` HTTP 端点前端零调用（表不能删）**

- 位置：`routers/cfg_config.py:23` prefix `/api/v1`；`GET /config`（`:32`）、`GET /config/schema`（`:44`）、`PUT /config`（`:50`）；唯一测试 `tests/integration/test_console_config_api.py`。
- 现状：前端 `src` 全量 Grep 无 `/api/v1/config`、`configApi` 调用（命中的 `/api/config` 为 demo 原型 axios 直连，属另一路由组）。但 `cfg_config` 表被 `app/config/_store.py` 作为 DB 配置回落层活跃读写。
- 影响范围：可能是预留给外部运维/脚本的控制台配置 API，也可能是旧设置页遗留；**删端点前必须确认无外部系统/运维脚本调用**（Q3）。表与 `_store.py` 链路不在删除范围。

**问题 8：一次性迁移/修复脚本堆积**

- 位置：`console/backend/scripts/` 下 `rename_backend_aliases.py`、`rename_param_keys.py`、`rename_param_keys_v2.py`、`rename_stage_names.py`、`rename_stage_vad.py`、`fix_fk_references.py`、`fix_import_gaps.py`、`add_remaining_fks.py`、`add_remaining_fks2.py`、`detect_stale_aliases.py`、`inspect_names.py`、`update_migration_tests.py` 等（以目录实际清单为准）。
- 证据：仅被 `.trae/documents/`、`docs/` 历史方案文档提及；`.github/workflows` 不调用；均为一次性改名/补外键/修迁移脚本，其成果已固化在迁移链（至 0054）与 `sync_parameter_catalog.py` 中。
- 影响范围：误运行风险（如重复 rename/fix 直接改库或改文件）、新人理解成本。建议归档到 `scripts/oneoff/archive-2026-12/`（保留审计可追溯）而非物理删除，或经确认后删除（Q4）。**保留** `sync_parameter_catalog.py`、`generate_catalog_seed_sql.py`、`validate_catalog_schema.py`、`validate_scenarios.py`、`import_profile_docs.py`、`dump_schema_sql.py`、`seed_admin.py` 等仍在使用的脚本。

**问题 9：配置目录存在「多真源/生成物」漂移风险（流程问题，非删除项）**

- 代码真源 `backend_registry` dataclass → `sync_parameter_catalog.py` 反射 → DB 表 `meta_catalog_entry*`（运行时真源，支持控制台 CRUD 与软删）；`alembic/sql/init-*.sql` 与 catalog seed SQL 为**生成物**，由 `dump_schema_sql.py` / `generate_catalog_seed_sql.py` 产出，并有 `tests/integration/test_schema_sql.py` 守护。
- 风险：若有人手改 init SQL 或 seed SQL 而不走迁移/生成脚本，会出现新库与迁移库结构不一致。清理 `pipe_draft` 迁移后必须重新生成这两个 SQL，不得手改。

### 排查后明确「保留、勿删」的疑似冗余项

| 对象 | 保留理由（关键证据） |
|---|---|
| `cfg_profile_doc` | 渲染基底唯一真源：`publish_flow_service.py`/`renderer_service.py`/`agent_config_service.py` 读取；磁盘文件仅导入种子 |
| `pipe_turn_event` | 活跃归档写入（`pipe_metrics_service.py:280,295`）+ 归档/回放端点 + TurnSwimlane 消费 |
| `pipe_engine_snapshot` | agent-sync upsert + `bas_machines.py:431` 机器管线概览读取 |
| `bas_instance` | 实例注册主表，`/instances` 被 Overview/Traffic 消费，且为 `pipe_turn_event` 外键目标 |
| `cfg_front_setting` | 前端偏好与音色/人设/指令的落库真源（settings store + VoiceView） |
| `cfg_machine_draft/value` | 部署参数弹窗草稿与实际值/drift/回执主链路 |
| `cfg_agent_config_version` | 下发配置版本快照、ETag、版本列表与回滚 |
| `pipe_pipeline_model/service` | 管线模板绑定与推荐参数，apply-draft 与 agent-sync 使用 |
| `app/routers/demo/*` 与 `api/demo.ts` | demo 路由组仍在 `router_registry.py` 注册且被 `VoiceView` 等使用，**不是死原型** |
| `components/proto/TemplatePanel.vue`、`TemplateSelectBar.vue` | 被正式路由页 `TemplatesView.vue` 引用，属活跃组件（仅服务参数模板页） |
| `PipeDraftRepository` 类名/文件名 | 已是 `pipe_pipeline` 的适配层，被 `pipe_pipeline_service` 等依赖；批次 2 **只删 ORM `PipeDraft`，不删该仓储类**（可选重命名另行评审） |

---

## 五、引用关系追溯方法（供负责人抽查复核）

- 表→模型：`app/models/<module>.py`，统一导出在 `app/models/__init__.py`。
- 表→迁移：`alembic/versions/0001..0054_*.py`（注意存在两个 `0036_*` 文件但 `down_revision` 链仍为单线：`0036_voice_model_id` 与 `0036_pipe_pipeline_and_version_source`，执行前用 `alembic heads` 复核）。
- 端点→注册：`app/core/router_registry.py`（统一 `include_router`，demo 路由单独成组）。
- 前端端点封装：`src/api/*.ts` 与 `src/features/pipeline/api/*.ts`；页面/组件引用可用 Grep 符号名复核。
- 测试：`tests/unit`、`tests/integration`；SQL 产物守护测试 `tests/integration/test_schema_sql.py`；废弃配置项守护 `tests/unit/test_unused_config_entries.py`。
- 数据库连接：`app/config/_database.py:10` 默认 `sqlite:////app/data/console.sqlite3`，可由 `CONSOLE_DATABASE_URL` 覆盖（PostgreSQL 同链路）。

---

## 六、分批清理删除方案（待批准后执行）

> 总原则：先备份、先在生产副本演练；每批独立分支/PR、独立可回滚；**代码删除与删表迁移分离**；不 amend、不 force-push；未经明确批准不合并、不发布。

### 批次 0：冻结基线与备份（所有批次前置）

1. 从当前 `main`（或指定发布分支）切审计清理分支，例如 `chore/console-config-audit-cleanup`。
2. 记录基线：`alembic current`、`alembic heads`、后端测试与前端测试基线结果（失败项留档，便于区分新增失败）。
3. 数据库备份：
   - SQLite：`sqlite3 console.sqlite3 ".backup 'console-pre-cleanup-20261219.db'"`（或停服后复制文件）；
   - PostgreSQL：`pg_dump -Fc -f console-pre-cleanup-20261219.dump "$CONSOLE_DATABASE_URL"`。
4. 导出 14+1 张表的数据快照（CSV 或 `pg_dump --table` / `.mode csv`），重点是 `pipe_draft`、`cfg_template`、`cfg_config`、`pipe_pipeline*`。
5. 在最近一次生产数据副本上先完整演练批次 1-3。

**回滚**：恢复备份文件/dump 即可回到批次 0 状态。
**验证**：备份文件可在临时库成功 restore，`alembic current` 与生产一致。

### 批次 1：零风险死代码清理（不改数据库结构）

**清理范围**

- 删除 `console/backend/app/models/param_draft.py`（确认 `models/__init__.py` 本就未导出；若有测试导入则同步删改）。
- 删除 `console/backend/_test_fix.py`、`_debug_split.py`、`_verify_badges.py`。
- 删除 `DeployView.vue` 中无引用的 `.filter-sep`、`.filter-tpl-*` 死样式（约 `:1162-1187`，执行时以实际 Grep 命中行段为准，删除前后各跑一次前端构建与部署页手工回归）。

**分步步骤**

1. 全仓再跑一次符号引用 Grep（含字符串形式 `"param_draft"`、动态 import、测试、脚本、docs 之外的配置），把结果贴入 PR 描述。
2. 删除文件/样式；如 `tests` 有针对 `ParamDraft` 的无用例则一并删除（若用例实际验证的是已删表，则该用例已失效）。
3. 不新增迁移（`param_draft` 物理表早在 0030 已 drop）。

**风险评估**：极低。唯一注意点是 `Base.metadata.create_all` 类测试若依赖该模型，删除后建表清单变化——属预期修正。
**回滚方案**：`git revert <批次1提交>`。
**验证标准**：

- 后端 `ruff check app tests scripts`（按仓库配置）、`pytest tests/unit -q` 全绿；
- 前端 `npm run test`（vitest）相关用例与 `npm run build`（vue-tsc）通过；
- 全局搜索确认无残留导入；部署页、管线页正常渲染。

### 批次 2：`pipe_draft` 退役（含 0055 删表迁移，中低风险）

**前置数据核查（在目标库执行，结果留档；SQL 以 SQLite/PG 兼容写法给出，PG 用 `NOT EXISTS` 同义改写）**

```sql
-- 1) pipe_draft 残留行数与按 profile 分布
SELECT profile, COUNT(*) FROM pipe_draft GROUP BY profile;

-- 2) 每个 pipe_draft profile 是否已有 pipe_pipeline 非模板行
SELECT d.profile,
       (SELECT COUNT(*) FROM pipe_pipeline p
         WHERE p.profile = d.profile AND p.is_template = FALSE) AS pipeline_rows
FROM (SELECT DISTINCT profile FROM pipe_draft) d;

-- 3) 是否存在未合并的独有扁平补丁（patch 非空）
SELECT profile, revision, length(patch) AS patch_len, updated_at
FROM pipe_draft
WHERE patch IS NOT NULL AND patch <> '' AND patch <> '{}';

-- 4) 确认外键/依赖：pipe_draft 无外键（模型已核实），无视图/触发器引用（执行时查 sqlite_master / pg 依赖）
```

若第 2 项存在 `pipeline_rows=0` 或第 3 项存在未合并补丁：**暂停删表**，先通过现有 `POST /pipeline/{profile}/draft` 或 0036 同款 lift 逻辑把数据迁入 `pipe_pipeline`，或由负责人书面确认这些历史草稿可丢弃。

**清理范围与步骤（建议拆 2 个提交）**

- 提交 2a（停止写入与引用）：
  1. `seed_service.py` 移除 `PipeDraft` import（`:22`）与 `:276-309` 旧草稿种子块（保留其后 `pipe_pipeline` 模板种子 `:314+`）；确认新库首屏草稿由 `pipe_pipeline` 种子/懒创建提供。
  2. `app/models/__init__.py` 移除 `from .pipe_draft import PipeDraft`（`:30`）与 `__all__` 项（`:72`）；删除 `app/models/pipe_draft.py`。
  3. 更新测试：将直接构造/断言 `PipeDraft` 表的用例改为断言 `pipe_pipeline` 对应行，或删除仅验证旧表的冗余用例（涉及 `test_seed_service.py`、`test_pipeline_draft.py`、迁移测试等，执行时以 Grep 清单逐个处理，禁止使用 `--no-verify`/跳过测试）。
  4. **保留** `repositories/pipe_draft_repository.py`（适配层，底层已是 `pipe_pipeline`）及其全部调用方；文件名/类名重命名不纳入本批，避免扩大 diff。
  5. 跑后端全量测试与种子初始化（临时空库执行 seed，验证管线页草稿正常）。
- 提交 2b（删表迁移与 SQL 产物）：
  1. 新增 `alembic/versions/0055_drop_legacy_pipe_draft.py`：`revision="0055_drop_legacy_pipe_draft"`，`down_revision="0054_model_capability_metadata"`；`upgrade()` 用 inspector 判断表存在后 `op.drop_table("pipe_draft")`（防御历史库状态不一致；PG 可用 `DROP TABLE IF EXISTS`）；`downgrade()` 按 `0024`/建表迁移中的原始 DDL 重建空表（结构以迁移链为准，不复制数据）。
  2. 用 `scripts/dump_schema_sql.py` 重新生成 `alembic/sql/init-sqlite.sql` 与 `init-postgresql.sql`（禁止手改），确认产物中不再出现 `CREATE TABLE pipe_draft`，其余 13 张指定表与新表齐全。
  3. 跑 `tests/integration/test_schema_sql.py` 与全新库 `alembic upgrade head` 全流程（SQLite 与 PostgreSQL 各一次，若环境具备）。

**风险评估**

- 主要风险：① 历史库存在未迁移的独有草稿；② 全新部署依赖 init SQL 而非 Alembic，产物未同步会导致新库仍建旧表或测试失败；③ 有未知外部脚本直接读 `pipe_draft`（仓库内未发现，需负责人确认，Q 附加）。
- 风险等级：中低（运行时无读路径，且有备份与 downgrade）。

**回滚方案**

1. 代码回滚：`git revert` 两个提交（或回退到批次 1 标签）。
2. 数据库回滚：`alembic downgrade 0054` 可重建空 `pipe_draft` 表结构；**数据行不通过 downgrade 恢复**，需从批次 0 备份按表恢复（SQLite 可整库恢复，PG 可 `pg_restore --table=pipe_draft` 或导入 CSV）。
3. 应用回滚后旧代码 + 恢复的表即可恢复种子与旧行为。

**验证标准**

- 全新空库：`alembic upgrade head` 成功，`pipe_draft` 不存在、`pipe_pipeline` 等 13 表存在；种子后管线列表/草稿/模板/绑定正常。
- 生产副本库：`alembic upgrade head` 成功，`pipe_pipeline` 行数与内容升级前后一致；部署页参数草稿、管线编辑器加载/保存/校验/合并/丢弃/发布、模板「用作草稿」、Agent 同步与快照、Turn 泳道均正常。
- `pytest` 全量（unit + integration）通过；`ruff` 通过；前端 build 通过。
- 升级后观察一个同步周期：`deploy_agent_sync_run` 无新增异常，日志无 `pipe_draft`/`PipeDraft` 报错。

### 批次 3a：隐藏旧参数页与旧草稿写入口下线（无表结构变更）

**清理范围**

1. 删除路由项 `router/index.ts:76-78` 与 `views/ParamsView.vue`（删除前确认无权限/菜单配置后端动态下发该路径；已核实静态导航 `nav.ts` 不包含它）。
2. 删除 `stores/draft.ts` 及其单测/引用（`useDraftStore` 仅 ParamsView 使用）。
3. 删除 `api/profiles.ts` 中 `saveDraft`（`:14-19`）；**保留** `getDraft/discardDraft/getAudit`。
4. 后端评估删除 `cfg_profiles.py` 的 `PUT /profiles/{profile}/draft` 与 `cfg_draft_service.save_draft`（先 Grep 测试与外部调用；若有集成测试覆盖则同步删除用例）。**保留 GET/DELETE `/draft` 与 `/audit`**。
5. 清理对应 i18n 文案（仅 ParamsView 专属键，先做引用计数）。

**分步步骤**：先前端删入口与 store（一个 PR），观察无访问后再删后端 PUT（第二个 PR），降低前后端耦合风险。

**风险评估**：低-中。风险点为旧书签/运维脚本调用 PUT；该端点与新端点写同一 `pipe_pipeline` 行，误写语义可能不同。可先在网关/日志统计该 PUT 的近期调用量，零调用再删。
**回滚方案**：`git revert`；无数据库变更，无需数据回滚。
**验证标准**：`vue-tsc` 构建无缺失导入；`npm run test` 通过；PipelineView 的旧补丁检测→合并→旧 DELETE 清理链路与 AuditView 审计查询回归通过；手输 `#/deploy/profile` 显示 404/重定向（按路由兜底策略）。

### 批次 3b（观察期后，单独评审）：旧草稿门面 GET/DELETE 与 `cfg_draft_service` 退役

- 前提：所有 profile 的历史扁平 `patch` 均已合并入 `document`（可复用问题 4 的核查 SQL 思路查 `pipe_pipeline.patch`），且 `PipelineView` 的合并提示功能确认下线。
- 范围：移除 `PipelineView.vue:15,231,421` 对 `getDraft/discardDraft` 的旧契约调用（改为仅用 `pipelineApi` 或删除合并入口）、`api/profiles.ts` 草稿函数、`cfg_profiles.py` draft GET/DELETE、`cfg_draft_service.py`、`repositories/draft_repository.py` 门面；保留 audit。
- 回滚：`git revert` + 备份恢复（仅代码与端点删除，不涉及删列；`pipe_pipeline.patch` 列是否删除需另行迁移评估，不在本批）。

### 批次 4：需产品/架构决策的重复与预留项（批准方向后另出实施方案）

**Q2 两套模板体系如何处理（三选一，建议 A）**

- A. **打通而非合并表**：保留 `cfg_template`（参数预设）与管线模板（蓝图+绑定）两张表的语义分工；在 `DeployParamsModal` 过滤栏接入 `GET /templates?effect=runtime|restart`，实现「选择参数模板 → 预览 diff → 应用到本地 patch → 走现有三按钮生效」；恢复/重写被移除的模板选择 UI（替换已死的 `.filter-tpl-*` 样式）。同时在命名上区分：UI 文案将 cfg_template 称「参数预设」，pipe 模板称「管线模板」。
- B. 维持独立：明确 `/templates` 页仅作模板库管理，弹窗不接入；则需在文档与页面说明边界，并删除/归档 DeployView 中误导性死样式（批次 1 已含）。
- C. 废弃 cfg_template：仅当确认参数模板能力由管线模板的推荐参数完全替代时选择；需数据迁移（`fields_json` → 管线模板/绑定推荐参数或 meta catalog 预设）、删除导航/页面/store/api/router/service/表（新增 drop 迁移），风险高，不建议在无迁移方案时执行。

**Q3 `GET/PUT /api/v1/config` + `/config/schema` 端点去留**

- 先在 API 网关/访问日志确认近 90 天调用方（是否运维脚本、旧控制台、客户集成）。
- 无调用：删除三个路由函数、`cfg_config_service` 中仅 HTTP 使用的方法与 `tests/integration/test_console_config_api.py` 中对应 HTTP 用例；**保留 `cfg_config` 表、仓储与 `_store.py` 三级回落**。
- 有外部调用：保留并在接口文档标注「外部运维 API，前端未使用」，补充鉴权与审计说明。

**Q4 一次性脚本**：归档至 `scripts/oneoff/archive-2026-12/`（推荐，保留追溯）或经确认删除；归档后在该目录留一个 `README` 说明归档原因与对应迁移版本（此 README 属归档必要说明，需在批准后创建）。

**Q5 未在清单中但用户提及「不限于这些表」的扩展排查建议（本审计已覆盖主链路，如需可继续）**

- `meta_catalog_entry*` 软删数据的物理清理策略（当前保留软删行与部分唯一索引，属设计行为，不建议未经归档直接物理删除）。
- `ops_audit` / `param_version` / `param_audit`（若存在）的留存周期与归档分区。
- `deploy_agent_sync_run` 历史运行记录的清理策略。
- `sess_*`、`ops_*`、`mdl_*`、`cb_*` 等其他前缀表本次仅做引用交叉确认，未逐表审计，可作为下一专项。

### 批次 5：文档与记忆同步（清理完成后）

- 更新 `docs/console-config-cleanup-2026-12-03.md` 或新增清理记录（记录 0055、删除清单、核查 SQL 结果、回滚预案执行情况）。
- 更新项目记忆中与现状冲突的描述（如「DeployParamsModal 内置参数模板选择」在当前代码不存在；`pipe_draft` 已退役），避免后续会话按过时记忆开发。
- 重新生成的 `init-sqlite.sql`/`init-postgresql.sql` 与迁移链保持一致并在 PR 中说明。

---

## 七、统一验证计划（每批必做）

**后端（console/backend）**

1. `alembic heads` 确认单头；空库 `alembic upgrade head`（SQLite 必做，PG 条件允许时做）。
2. `pytest tests/unit -q` 与 `pytest tests/integration -q`（批次 2 必须全量；与批次 0 基线对比，不得新增失败）。
3. `ruff check app tests scripts`（以仓库 pyproject 配置为准）。
4. `pytest tests/integration/test_schema_sql.py`（SQL 产物一致性）、`tests/unit/test_unused_config_entries.py`（废弃配置守护）。
5. 启动服务，确认 `router_registry` 注册的路由均可加载、OpenAPI 生成无重复 prefix 冲突。

**前端（console/frontend）**

1. `npm run test`（Vitest，含 `stores/settings.spec.ts`、`stores/voice.spec.ts` 等）。
2. `npm run build`（含 `vue-tsc` 类型检查）；必要时 `npm run lint`。
3. 浏览器手工冒烟（建议用浏览器自动化留证）：
   - 部署页：实例列表 → 参数设置弹窗 → 9 stage 切换/搜索/过滤 → 模型选择自动填充 → 修改暂存/计数/重置/导出 patch → 应用热更新（mock/测试机）→ agent-sync 三态回执浮层；
   - 元数据管理：新增/编辑/软删/恢复 → 缓存即时失效；
   - 参数模板页 `/templates`：CRUD（若批次 4 未批准则仅回归现状）；
   - 管线管理：列表 → 模板 Tab → 模板详情/绑定 → 用作草稿 → 编辑器加载/自动保存/校验/合并旧参数/丢弃 → 发布预检 → 干跑 → Turn 泳道事件与回放；
   - 机器管线概览快照对比；总览/流量页 `/instances`；语音页 `/settings/front` 加载保存。

**数据核查（批次 2 升级后）**

- SQLite：`SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;`
- PG：`\dt` 或 `information_schema.tables`；确认 `pipe_draft` 消失，其余 13 表与 `pipe_pipeline_model/service` 等均在，关键表行数与备份一致（被删表除外）。

---

## 八、风险总表与回滚速查

| 批次 | 对象 | 风险 | 主要缓解 | 回滚手段 |
|---|---|---|---|---|
| 1 | 孤儿模型/临时脚本/死 CSS | 极低 | 删除前全量 Grep + 测试 | git revert |
| 2 | `pipe_draft` 退役 + 0055 drop | 中低：历史未合并草稿、SQL 产物漂移、外部直读 | 备份 + 4 项前置 SQL 核查 + 副本演练 + 重生成 init SQL + downgrade 重建 | revert + `alembic downgrade 0054` + 备份恢复数据 |
| 3a | 旧 ParamsView/Store/PUT | 低-中：旧书签、脚本调用 PUT | 日志统计调用量；前后端分 PR；保留 GET/DELETE/audit | git revert（无库变更） |
| 3b | 旧草稿 GET/DELETE/门面 | 中：历史补丁未合并 | 观察期 + `pipe_pipeline.patch` 核查 | git revert |
| 4 | 两套模板/`/config` 端点/脚本 | 中-高：产品方向与外部依赖未知 | 仅决策与方案，不默认执行；访问日志/负责人确认 | 按各自迁移与备份回滚 |
| 5 | 文档/记忆 | 低 | 与代码同 PR 更新 | git revert |

---

## 九、待负责人确认的决策点（批准后才开始执行）

1. **Q1 执行范围**：是否批准批次 1 + 批次 2 + 批次 3a 按本方案顺序实施？或只先执行批次 1？
2. **Q2 模板体系方向**：选择 A（部署弹窗接入 `cfg_template` 参数模板，推荐）/ B（维持两页独立，仅清理死样式）/ C（规划废弃 `cfg_template`，需另出数据迁移方案）。
3. **Q3 `/api/v1/config*` 三端点**：是否有外部系统/运维脚本在用？无调用是否同意删除 HTTP 层（保留 `cfg_config` 表与配置回落链路）？
4. **Q4 一次性脚本**：归档到 `scripts/oneoff/archive-2026-12/` 还是直接删除/原样保留？
5. **Q5 执行环境**：清理迁移在哪个数据库（本地 SQLite 开发库 / 测试 PostgreSQL / 生产副本）先演练？是否提供 `CONSOLE_DATABASE_URL` 与备份窗口？
6. **Q6 未知外部依赖**：是否存在仓库外的报表/脚本直接读取 `pipe_draft` 或调用 `PUT /profiles/{id}/draft`？
7. **Q7 孤儿录音页/趋势页**：`RecordingsView.vue` + `api/voiceSessions.ts(.spec.ts)`（后端零实现的 `/voice-sessions` 契约）是否确认删除？`InstanceTrendsView.vue`（无路由、无引用、无测试）是未完成 WIP（需补挂路由）还是确认删除？
8. **Q8 四个三端无静态引用端点**（`POST /instances/{id}/probe`、`POST/PUT/DELETE /lb/rules`）及 Agent 死方法 `post_pipeline_events`：是否有运维脚本/外部系统/部署侧 Agent 在调用？无则按批次 1b/4 清理，有则保留并在接口文档登记。

---

## 十、v2 深化审计：机器核对的可追溯清单与新增发现

本章是对第二~四章的证据增强，所有清单由只读脚本 [\_gen_appendix.py](./_gen_appendix.py) 对当前工作树 AST/正则扫描生成，可在清理后重跑做前后对比（脚本仅写 `.trae/documents/` 下的附录文件，不触碰业务代码）。

### 10.1 配套清单（可直接作为追溯附件）

| 附件 | 粒度 | 用途 |
|---|---|---|
| [appendix-a-config-items.csv](./appendix-a-config-items.csv) | **782 行**：725 引擎参数 + 57 控制台参数（来自 `app/seed_data/parameter_catalog.json`，由 `scripts/sync_parameter_catalog.py` 反射代码真源生成，快照基线 `speech-to-speech-src@470b475a` / 2026-12-17） | 每项含 stage/backend/type/default/effect/exposure/impact/change_cost/source_priority/env/`source_ref`（精确到 `文件:类.字段` 或 Docker/compose 锚点）/前端同名 token 命中数与样例/what/risk。用 Excel 可直接筛选「前端零命中」「restart 级」「risk 非空」等 |
| [appendix-b-endpoint-reference.md](./appendix-b-endpoint-reference.md) | **220 个后端端点** × 179 个前端调用点 × 15 个仓内 Agent 调用点 × 测试引用，按 G1–G7 分组 | 每个端点给出方法/完整路径/handler/`文件:行号`/前端调用点/Agent 调用/测试文件；末尾给出「三端均无静态引用端点」「未匹配后端的前端调用」「未匹配控制台路由的 Agent 调用」「孤儿视图」四张核查表 |
| [appendix-c-table-chains.md](./appendix-c-table-chains.md) | **15 张表**（14 指定表 + `param_draft`） | 每张表 → ORM 类/文件 → 命中的 repositories/services/routers/其他后端文件 → 前端文件 → 引用该表的全部迁移文件，并展开关联路由的前端调用，形成表级全链路矩阵 |

**标准追溯路径（抽查任一配置项）**：CSV 行的 `source_ref`（代码定义锚点）→ 对应 stage 的 backend registry/dataclass 与 `parameter_catalog.json` → 附录 C 定位落库表与服务/仓储 → 附录 B 定位暴露端点与前端调用点 → `DeployParamsModal.vue`/对应 View 完成 UI 闭环。

**口径限制（避免误读）**：

- 附录 A 的 `fe_ref_count` 是名称 token 级子串/点号命中（156 项有命中），含 i18n、样式、测试等同名噪声，仅作线索；业务作用以 `what`/`source_ref` 和附录 B/C 的调用链为准。
- 附录 B 无法识别运行时拼接、变量间接传 URL、引擎/第三方/定时任务/网关外调用；「无静态调用」是**核查起点而非删除许可**。
- 附录 C 是 token 文本反查，会命中注释/docstring：`param_draft` 显示的 2 个仓储引用已人工核实均为历史说明注释（[draft_repository.py:1](../../console/backend/app/repositories/draft_repository.py#L1)、[pipe_draft_repository.py:98](../../console/backend/app/repositories/pipe_draft_repository.py#L98)），无代码导入，孤儿判定不变。

### 10.2 新增发现 N1–N5（补充进清理批次）

**N1〔新〕孤儿录音回放功能：`RecordingsView.vue` + `api/voiceSessions.ts`（含 spec）——整组前端死功能，建议批次 1b**

- 证据：`views/RecordingsView.vue` 全仓唯一 import `@/api/voiceSessions`（[RecordingsView.vue:13](../../console/frontend/src/views/RecordingsView.vue#L13)）；该 View **未出现在** `router/index.ts`、`nav.ts` 或任何 `import.meta.glob` 中（路由全为显式 import，无自动装载）。
- 其 API 模块调用 `GET /voice-sessions`、`GET /voice-sessions/{id}`、`DELETE /voice-sessions/{id}`（[voiceSessions.ts:68,72,82](../../console/frontend/src/api/voiceSessions.ts#L68)）及音频 Blob 下载；对整个 `console/backend`（含 `alembic/`）检索 `voice-sessions/voice_sessions/VoiceSession` **零命中**——后端从未实现或已整体移除（现行会话/录音链路是 `sess_records.py` 的 `/session-records` + `pipe_turn_event` 归档 + TurnSwimlane）。
- 影响范围：仅前端 3 个文件（View、api、`voiceSessions.spec.ts`），无库表、无后端端点。风险：若网关把 `/api/v1/voice-sessions` 路由到**本仓之外**的独立录音服务，则该页可能是预留给外部服务的入口——故列为 **Q7 确认项**；确认无外部服务后按批次 1b 删除，回滚 `git revert`，验证 `npm run test && npm run build`。

**N2〔新〕孤儿视图 `InstanceTrendsView.vue`——未挂载、无引用、无测试**

- 全 `console/frontend` 范围按组件名检索零引用（附录 B 孤儿视图表）。实例趋势能力当前由 `GET /instances/{id}/metrics`（[instances.ts:10-17](../../console/frontend/src/api/instances.ts#L10)）与现有实例/总览页承载。两种处置：确认废弃→随 N1 同批删除；若为 WIP→补挂隐藏路由与导航并在本计划登记为活跃功能。列入 Q7。

**N3〔新〕Agent→控制台契约漂移：`post_pipeline_events` 调用不存在的 `POST /agent/pipeline/events`**

- 证据：[client.py:159-173](../../src/speech_to_speech/agent/client.py#L159) 的 `ConsoleAgentClient.post_pipeline_events` 向 `/api/v1/agent/pipeline/events` POST，但 `ops_agent.py` 只有 `/agent/pipeline/report`（[:110](../../console/backend/app/routers/ops_agent.py#L110)）等端点，全控制台后端无 `pipeline/events` 路由；该方法在全仓**零调用方**（仅历史方案文档提及）。
- 现行管线事件链路是：引擎实时帧 → `pipe_metrics_service.py:280,295` 批量写 `pipe_turn_event` → `GET /pipeline/events`（SSE 扇出）与 `/pipeline/events/archive`、`/replay-step` 回放。该 Agent 方法属于未完成/已被取代的设计。
- 处置（Q8）：因 `src/speech_to_speech` 同时是独立发布的 PyPI 包，可能存在仓外部署侧 Agent 子类调用该 public 方法，**不纳入直接删除**；建议先在发行说明标注 deprecated，一个版本周期后删除；若负责人确认无仓外使用，可并入批次 1（纯死方法，回滚 revert）。

**N4〔新〕4 个前端/Agent/测试均无静态引用的 HTTP 端点（附录 B 候选表，需日志复核）**

| 端点 | 位置 | 静态事实 |
|---|---|---|
| `POST /api/v1/instances/{instance_id}/probe` | [bas_instances.py:183](../../console/backend/app/routers/bas_instances.py#L183) | 前端唯一可能入口是 `postInstanceAction(id,'probe')`（[instances.ts:19-20](../../console/frontend/src/api/instances.ts#L19)），但该封装**全仓零调用**；drain/undrain 实际走机器命令通道（`machines.viewmodel.ts` 的 command `drain`） |
| `POST /api/v1/lb/rules` | [ops_lb.py:35](../../console/backend/app/routers/ops_lb.py#L35) | 前端仅消费 `GET /lb/rules`（[lb.ts:16](../../console/frontend/src/api/lb.ts#L16)），写操作无 UI、无测试 |
| `PUT /api/v1/lb/rules/{rule_id}` | [ops_lb.py:49](../../console/backend/app/routers/ops_lb.py#L49) | 同上 |
| `DELETE /api/v1/lb/rules/{rule_id}` | [ops_lb.py:65](../../console/backend/app/routers/ops_lb.py#L65) | 同上 |

处置原则与 Q3 相同：先查网关/访问日志近 90 天调用与仓外运维脚本（负载均衡规则很可能是 API-first 运维面），**确认零外部调用后**再删端点+service 写方法+`postInstanceAction` 死封装（建议并入批次 4 的「API 面收敛」子项，独立 PR）；有调用则保留并在接口文档登记为运维 API。

**N5〔新〕前端死封装 `postInstanceAction`**：见 N4，[instances.ts:19-20](../../console/frontend/src/api/instances.ts#L19) 导出后无任何调用方；删除前与 N4 日志结论合并确认（若保留 probe 端点供外部调用，也可仅删前端封装）。

### 10.3 对既有结论的精确化/勘误

1. **迁移链单头已核实**：两个 `0036_*` 文件是不同 revision id——`0036_voice_model_id`（down=`0035_drop_cfg_release`）→ `0036_pipe_pipeline`（文件 `0036_pipe_pipeline_and_version_source.py:22-23`）→ 后续链；当前头 `0054_model_capability_metadata`（[0054:12-13](../../console/backend/alembic/versions/0054_model_capability_metadata.py#L12)）。数字前缀重复但 DAG 单线；批次 2 新增 `0055` 前仍须在目标环境执行 `alembic heads` 复核（防止本地/分支漂移）。
2. **死样式精确范围**：[DeployView.vue:1162-1187](../../console/frontend/src/views/DeployView.vue#L1162) 共 4 个选择器 `.filter-sep` / `.filter-tpl-label` / `.filter-tpl-select` / `.filter-tpl-btn`，全文件 Grep 计数 4 且全部位于 `<style>` 定义区，template 中零 class 使用，批次 1 可按此范围整段删除。
3. **本地无可用运行库**：`console/backend/data/console.sqlite3` 为 0 字节占位文件，默认路径 `D:\app\data\console.sqlite3` 在本机不存在。第二章表行数与批次 2 的 4 项前置 SQL 必须在目标环境（容器卷 / `CONSOLE_DATABASE_URL` 指向的库）执行并留档，不能以本机文件替代。
4. **守护测试联动**：[test_unused_config_entries.py](../../console/backend/tests/unit/test_unused_config_entries.py) 强制「目录中每个键在 `app/` 下有真实消费者」并守护已删列/死函数不回流（底层复用 `scripts/validate_catalog_schema.py`）。批次 1/2/3 删除消费代码后该测试可能按预期失败——必须同步更新目录快照（重跑 `sync_parameter_catalog.py` 并生成迁移）或更新守护白名单，**禁止用跳过测试的方式清理**；这也是每批验证必须包含该测试的原因。
5. **端点总数口径**：附录 B 的 220 端点含 `app/routers/demo/*` 与 `/v1/audio/*`、`/v1/realtime/*` 代理面；这些虽无前端调用，但有集成测试或属引擎/OpenAI 兼容 API 面（外部客户调用），**不在清理候选内**，仅 G7 存档。

### 10.4 建议的最终批准批次视图

- **批次 1（纯死代码，极低风险）**：原批次 1（`param_draft` 模型、3 个 `_*.py`、死 CSS）**+ N1/N2 两个孤儿前端功能（待 Q7 确认）+ N5 前端死封装（随 N4 结论）**。
- **批次 2（`pipe_draft` 退役 + 0055 迁移）**：内容不变，前置 SQL/备份/副本演练为硬门槛。
- **批次 3a（旧 ParamsView/store/PUT 下线）**：内容不变。
- **批次 4（决策项）**：Q2 模板方向、Q3 `/config*` HTTP 层、Q4 脚本归档、**N3 Agent 死方法、N4 LB/probe 端点（日志核查后）**、Q5 扩展表专项。
- **批次 5**：文档/记忆/SQL 产物同步。

> 本计划及 `appendix-a/b/c`、生成脚本均为只读审计产物（位于 `.trae/documents/`）。在收到明确批准（批准批次范围 + Q1–Q8 决策点答复）前，不会修改任何业务代码、不会新增迁移、不会执行删除或数据库操作。批准后每批独立分支/提交、测试留证，不自行 merge/push。

---

## 十一、执行记录（2026-12-19 恢复会话后）

> 边界：负责人已在计划审阅卡片中批准继续；执行仍限定在本地工作树与临时空 SQLite，不连接真实/生产数据库，不 commit、不 push。当前分支为 `main`，且工作树存在大量先于本次任务的未提交修改；所有操作均按精确路径编辑，未使用 `git add -A`、`git checkout --`、`git restore`、stash 或切分支。

### 11.1 已完成批次

**批次 1：死代码与孤儿前端（已完成）**

- 删除后端死模型/调试脚本：`app/models/param_draft.py`、`_test_fix.py`、`_debug_split.py`、`_verify_badges.py`。
- 删除无路由/无引用前端孤儿：`RecordingsView.vue`、`api/voiceSessions.ts`、`api/voiceSessions.spec.ts`、`InstanceTrendsView.vue`。
- 清理 `DeployView.vue` 中 4 个无模板引用的死 CSS 选择器：`.filter-sep`、`.filter-tpl-label`、`.filter-tpl-select`、`.filter-tpl-btn`。

**批次 3a：旧参数页/旧草稿写入口下线（已完成）**

- 前端：`/deploy/profile` 隐藏旧路由改为重定向到部署参数主页；删除 `ParamsView.vue`、`stores/draft.ts`、旧 `saveDraft` API 与旧参数树组件/工具闭包，共 13 个前端文件；同步清理仅旧页使用的中英文 i18n 键。
- 后端：删除 `POST /api/v1/profiles/{profile}/draft` handler、`CfgDraftPatchRequest` schema 与 `cfg_draft_service.save_draft()`；保留 `GET /profiles/{profile}/draft`、`DELETE /profiles/{profile}/draft`、`GET /profiles/{profile}/audit`。
- 测试：`tests/integration/test_drafts.py` 重写为共享集成夹具，旧 POST 写入口断言为 **405**，未使用 skip/xfail。

**批次 2a：`pipe_draft` 代码退役（已完成）**

- 删除 ORM 文件 `app/models/pipe_draft.py`，移除 `app/models/__init__.py` 的 import/`__all__` 导出，移除 `comments.py` 中 `pipe_draft` 表/列注释字典。
- 删除 `seed_service.py` 中只写旧表的 `PipeDraft` 种子块、import 与 `drafts` 计数；删除已无消费者的 `app/seed_data/pipeline_draft.json`。
- **保留** `app/repositories/pipe_draft_repository.py`：该类是指向 `pipe_pipeline` 非模板 profile 行的活跃适配层，仅更新注释说明旧表已由 0055 删除。
- 测试改造：`test_seed_service.py` 改为验证服务/部署种子仍幂等、旧草稿种子被忽略且不产生非模板 `pipe_pipeline` 行；`test_pipeline_pipeline_rows.py` 改为断言迁移/metadata 端状态无 `pipe_draft`；`test_pipeline_draft.py` 去除会 reset 全局目录的最小 catalog 自定义 `client`，复用共享 `client/db_session/seed_profile` 夹具并修补临时 `_config_path`。

**批次 2b：0055 删表迁移与 SQL 生成物（已完成本地验证）**

- 新增 `alembic/versions/0055_drop_legacy_pipe_draft.py`：
  - `down_revision = "0054_model_capability_metadata"`；执行前 `alembic heads` 确认当时为单一 head `0054_model_capability_metadata`。
  - `upgrade()` 使用 SQLite/PostgreSQL 兼容的 `DROP TABLE IF EXISTS pipe_draft`。
  - `downgrade()` 按 0024/0030 后的最终列形状重建**空表**；历史行需从升级前备份恢复，Alembic 不恢复数据。
- 重新生成 `alembic/sql/init-sqlite.sql` 与 `alembic/sql/init-postgresql.sql`（官方 `scripts/dump_schema_sql.py`，未手改生成物）。产物中历史迁移仍会出现 `CREATE TABLE pipeline_draft`，随后由 0055 `DROP TABLE IF EXISTS pipe_draft` 删除；这是迁移链的正常历史回放。
- 为使离线 SQL 生成可跑完，给先存未跟踪迁移 `0053_sync_parameter_catalog.py` 增加 `context.is_offline_mode()` 守卫：该迁移的数据库端 SELECT/upsert 无法渲染为静态 SQL；在线 `alembic upgrade` 行为不变，离线包由启动 bootstrap / `sync_parameter_catalog.py` 补目录数据。
- 更新 `test_lb_backbone_models.py`、`test_schema_sql.py` 的 head/端状态断言，纳入 0055 与 `pipe_draft` 最终消失检查。

### 11.2 已执行验证与结果

| 范围 | 命令（`console/backend` 下除前端外） | 结果 |
|---|---|---|
| 批次 3a 草稿 API | `pytest tests/integration/test_drafts.py -q` | 7 passed |
| 批次 3a 关联回归 | `pytest tests/integration/test_history.py tests/integration/test_templates_api.py tests/unit/test_unused_config_entries.py -q` | 15 passed |
| 前端类型/构建 | `npx vue-tsc --noEmit`；`npm run build`（`console/frontend`） | 均成功；构建仅常规 chunk >500kB 警告 |
| 前端全量测试 | `npm test`（`console/frontend`） | 625 passed，1 failed，1 todo；3 个套件失败与批次 1 后基线相同（2 个既有 `vue-i18n` mock 问题、1 个旧测试仍断言已重构的 `filterMachines`），未发现本次新增失败 |
| 批次 2 草稿/统一管线行 | `pytest tests/integration/test_pipeline_draft.py tests/integration/test_pipeline_pipeline_rows.py -q` | 15 passed |
| 批次 2 种子/0036 | `pytest tests/unit/test_seed_service.py tests/unit/test_migration_0036.py -q` | 14 passed |
| SQL 生成物/迁移 head | `pytest tests/unit/test_schema_sql.py tests/unit/test_lb_backbone_models.py -q` | 17 passed（此前 `test_schema_sql.py` 的 5 个先存失败已随重新生成和断言更新消除） |
| 管线集成回归 | `pytest tests/integration/test_pipeline_draft.py tests/integration/test_pipeline_pipeline_rows.py tests/integration/test_pipeline_templates_api.py tests/integration/test_pipeline_template_actions.py tests/integration/test_pipeline_bindings_api.py tests/integration/test_pipeline_events_api.py -q` | 39 passed |
| 配置守护/注释 | `pytest tests/unit/test_unused_config_entries.py tests/unit/test_comments.py -q` | 12 passed，1 failed；唯一失败为先存 `mdl_card_voice` 缺中文注释，差异中已无 `pipe_draft` |
| 临时空 SQLite 迁移 | 全新临时库 `alembic upgrade head` | 到达 `0055_drop_legacy_pipe_draft`；`pipe_draft` 不存在；12 张指定/关联活跃表均存在 |
| 0055 回滚演练 | 同一临时库 `alembic downgrade 0054_model_capability_metadata` 后再 `upgrade head` | downgrade 重建 9 列空 `pipe_draft`，re-upgrade 成功删表 |

后端全量 `tests/unit` 与全量 `tests/integration` 的最终对比结果在本节末尾补充；未记录为通过前不得视为已完成全量回归。

### 11.3 仍未执行的生产上线门槛

1. 在目标环境确认单一 Alembic head 与当前版本，禁止在多 head/未知分叉库直接执行。
2. 执行主计划中的 4 项前置 SQL 核查（外部直读、未合并草稿、行数/备份、依赖对象），并留存结果。
3. 对真实/类生产数据库先做完整备份；0055 只重建空表，**不恢复 `pipe_draft` 历史行**，回滚数据必须依赖备份/快照。
4. 在生产副本或 PG 临时库演练 `alembic upgrade head`、应用启动、管线草稿/模板/绑定/发布预检链路与 `alembic downgrade 0054`。
5. 核查 Q3/Q4/Q6/Q8 的访问日志、仓外脚本与运维调用；未确认前保留 N3/N4/N5 相关候选，不纳入本次删除。
6. Q2 双模板方向、Q4 一次性脚本归档/删除仍待产品/负责人决策；本次未执行批次 4。

### 11.4 未提交与边界声明

- 本次所有改动均留在工作树，**未 commit、未 push、未 merge**。
- 当前 `main` 工作树包含大量先于本任务的未提交修改与未跟踪迁移（如 0048/0049/0052/0053/0054）；本记录只声明本次精确路径上的清理与验证，不对其他既存改动负责。
- 前端 3 个测试失败、后端既存注释/权限/迁移快照漂移已在审计阶段识别；本次修复了其中与 `pipe_draft`/SQL 生成物直接相关的部分，未做全局 `ruff check --fix`，未擅自扩大到无关模块。

