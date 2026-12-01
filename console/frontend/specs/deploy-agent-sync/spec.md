# 部署参数页改造：Agent同步 + 按作用域组织参数 + 跨页签参数下钻 + 故障分析 + 模板比对 — 产品需求文档 (Spec)

## Overview
- **Summary**: 改造 `/console/deploy` 部署参数页：(1) 新增「Agent同步」按钮，以当前选中机器为目标拉取全量 pipeline 数据并建立 Node↔pipeline↔模型↔服务↔参数 五实体关联映射，持久化可查；(2) 参数 tab 不再一次性平铺全部参数，而是按**作用域**做成子 tab（机器全局 / pipeline / 模型 / 服务），默认显示机器全局参数；(3) 在 Pipeline / 服务 / 模型 tab 选中对象时，展示该对象对应的参数；(4) 参数 tab 提供「故障分析」（agent 拉日志→AI 分析→优化参数→确认后作用到机器）与「参数模板」（选模板→与已配置参数比对→确认后用模板参数替换实际参数并作用到机器）能力。
- **Purpose**: 让运维在部署页按作用域清晰管理参数，能下钻到具体对象看其参数，并用同步建立的关联关系与 AI 分析/模板比对快速收敛参数。
- **Target Users**: 拥有目标机器操作权限的管理员（admin）；operator 只读可见（无写入/同步/分析按钮）。

## Goals
- 「Agent同步」一键刷新单机 pipeline/模型/服务/参数元数据，建立并持久化五实体关联映射，返回缺失关联项校验。
- 参数 tab 按作用域分子 tab 展示，默认机器全局；每个子 tab 只显示该作用域的参数。
- Pipeline / 服务 / 模型 tab 选中对象后，展示该对象对应的参数（来自同步关联或运行时负载数据）。
- 故障分析沿用现有 SmartSettingsPanel（拉日志+AI 分析+逐条应用→作用到机器），保持可用。
- 参数模板：选模板后与已配置参数并排比对，确认后用模板参数替换实际参数并 push 到机器。
- 写入类操作（同步/模板应用/参数保存/分析应用）仅 `console:machine:operate`（admin）可用。

## Non-Goals
- 不改动现有 `pullPipeline`、`/models/sync`、`pipeline_inspect`、`machine_diagnose` 的既有签名，只编排复用。
- 不引入按机器 ACL（代码库只有 admin/operator 角色）；复用 `console:machine:operate`。
- 不改变 DeployView 已完成的 1:1 原型对齐布局；新增子 tab/面板必须复用现有 `.tabbar`/`.tabbtn`/`.btn`/`.card`/`.tbl`/`.note` 与 `--s2s-*` token。
- 不修复与本任务无关的基线失败测试。
- 不做跨机批量同步（单机触发）。

## Background & Context
- 架构铁律：console 不直连 agent；拉取走 `machine_command` 队列（issue→agent 轮询→report→`command_waiter.wait`）。超时/离线降级，不伪造数据。
- 已有可复用能力：
  - `mdl_registry_sync_service.sync_all(db, machine_ids=[m])` → 写 `mdl_card`/`mdl_service`/`mdl_deployment`，返回差异摘要。覆盖模型+服务注册。
  - `pipe_agent_sync_service` → `pipeline_inspect` 落 `pipe_engine_snapshot`；可按 machine_id 下发。
  - `POST /machines/{id}/pipelines/{iid}/pull` → `machine_diagnose` 返回 pipeline{models,params}+deployment（机器级）。
  - **故障分析已存在**：`SmartSettingsPanel`（DeployView L371）+ `useSmartSettingsStore`（`fetch` 拉参数+日志 / `analyze` LLM 分析），逐行 `emit('apply',key,value)` → DeployView `applySmart` → `putDraft`+`deploy('push')` 作用到机器。**本任务不改其逻辑，仅保留并确保位置正确。**
  - **模板比对部分存在**：`TemplatePanel` 展开后已有 `模板值 / 实际值 / 是否匹配` 对比表（`rowsOf(template)`），`apply` 过滤 hot 字段后 emit `apply:{key:value}` → DeployView `applyTemplate` → `patchApply`（仅写 draft，**未 push**）。本任务增强为「选模板→比对→确认→替换并 push」。
- **`scope` 现状（关键）**：`cfg_machine_config_service.config_view` 已把 `entry.scope` 透传到前端 `MachineParamRow.scope`，但后端所有 catalog/source JSON 均**未设置 `scope`**（grep 无 `"scope"` 命中），故当前全部为 `""`。**必须新增作用域解析**：参数才有 global/pipeline/model/service 之分。
- 五实体承载：Node=`bas_machine`；pipeline=`pipe_engine_snapshot`+`ops_workload`(kind=pipeline)；模型=`mdl_card`；服务=`mdl_service`+`mdl_deployment`；参数=参数目录（`publish_flow_service.entries`/`app/config/_schema.py`）+ `ops_workload.params_json`；关联桥=`mdl_deployment(machine_id,model_card_id,service_id)`。
- 前端：`DeployView.vue` `selectedMachine`（路由 query `machine`）；参数 tab 当前按 `row.key.split('.')[0]` 分 stage 组（`deploy.viewmodel.ts`）；`useAuthStore().can(code)` 判权限；全局 `.tabbar`/`.tabbtn`（prototype.less）可复用为作用域子 tab。
- 迁移约定：alembic 在 `console/backend/alembic/versions/`，最新 `0033`，新增为 `0034`；DDL 同步写入 `alembic/sql/init-postgresql.sql` 与 `init-sqlite.sql`。

## Functional Requirements
- **FR-1 Agent同步触发**: 部署参数页渲染「Agent同步」按钮，点击自动取 `selectedMachine.machineId`，不再二次选机器。
- **FR-2 全量拉取与关联**: 后端编排三路机器级拉取（`pipeline_inspect`/`refresh_model_cards`→`sync_all`/`machine_diagnose`），覆盖该机所有 pipeline；构造 Node→pipeline→[模型,参数,服务] 关联映射（含 inRegistry/inCatalog 命中标记），计算缺失关联项；原始数据写对应既有表，解析后的映射+校验结果持久化到新表 `deploy_agent_sync_run`。
- **FR-3 作用域解析（后端）**: 为每个 catalog 参数解析 `scope` ∈ {global, pipeline, model, service}：优先用 `entry.scope`（若合法），否则按 `stage` 经 `STAGE_SCOPE` 映射推导，未命中 → `global`。`config_view` 返回的每行带正确 `scope`。
- **FR-4 参数 tab 作用域子 tab（前端）**: 参数 tab 顶部新增作用域子 tabbar（全局/pipeline/模型/服务，复用 `.tabbar`/`.tabbtn`），默认选中「全局」；切换子 tab 只显示 `row.scope` 等于该作用域的参数（空 scope 归入全局）；子 tab 内保留现有 stage 分组表格展示。
- **FR-5 跨页签参数下钻（前端）**: Pipeline / 服务 / 模型 tab 增加行选中（点击行选中）；选中后在该 tab 内（或联动参数 tab 带过滤）展示该对象对应的参数：模型取 `ops_workload.params_json` 或同步关联；pipeline/服务取同步关联映射；无关联时展示空态提示「暂无该对象参数，可先执行 Agent同步」。
- **FR-6 故障分析（保留）**: 参数 tab 保留 SmartSettingsPanel 作为故障分析模块：输入故障描述→agent 拉参数与日志→AI 分析给出参数优化建议→逐条确认应用→写 draft 并 push 到机器（现有 `applySmart` 链路）。
- **FR-7 模板比对与应用（增强）**: 参数 tab 保留 TemplatePanel，增强为：选择一个模板→展示模板参数与当前已配置参数的并排比对（值一致/不一致高亮，沿用现有对比表）→「确认应用」按钮→将模板参数写入 draft（替换实际值，hot 字段沿用现有安全策略可配置）并触发 `deploy('push')` 作用到机器；给出成功/失败提示。
- **FR-8 权限**: 同步、模板确认应用、参数保存、分析应用等写入操作仅 `console:machine:operate`（admin）可见可用；operator 不可见写入按钮，后端端点同样强制校验。只读视图 operator 可见。
- **FR-9 端点契约**: 新增 `POST /api/v1/machines/{machine_id}/agent-sync`（admin，404/403）、`GET /api/v1/machines/{machine_id}/agent-sync/latest`（读权限，无记录返回 null）；`config_view` 返回增强 `scope`。

### 新表 `deploy_agent_sync_run`
| 列 | 类型 | 说明 |
|---|---|---|
| id | int PK | |
| machine_id | str(64) FK→bas_machine CASCADE, index | 同步目标 |
| status | str(16) | ok/partial/failed |
| actor | str(64) | 触发用户 |
| summary | JSON | {pipelines,models,services,params,added,changed,removed,drift} |
| associations | JSON | Node→pipeline→[models,params,services] 完整映射（含命中标记） |
| missing | JSON | {unregisteredModels,unregisteredServices,unmappedParams} |
| degraded | JSON | 各路降级原因 |
| errors | JSON | 错误数组 |
| started_at/finished_at/created_at | timestamptz | |

## Non-Functional Requirements
- **NFR-1**: 单路命令超时默认 30s，总同步 ~90s 内终态（含降级）。
- **NFR-2**: 同步写 `OpsAuditRepository.record(action="machine.agent_sync")`。
- **NFR-3**: 前端严格复用全局类与 `--s2s-*` token，不写裸 hex。
- **NFR-4**: `vue-tsc --noEmit`、`vite build`、相关 `vitest` 通过；后端目标 `pytest` 通过；不回归原型对齐。
- **NFR-5**: 新表迁移在 PostgreSQL 与 SQLite 两方言均可建表。

## Constraints
- 后端 FastAPI + SQLAlchemy 同步 Session；前端 Vue3+TS+less；agent 命令通道不可直连。
- 不新增权限码（复用 `console:machine:operate`）。
- 现有服务签名不变，只新增编排服务/端点/一张快照表/作用域解析层与前端入口。

## Assumptions
- 「机器操作权限」= `console:machine:operate`（admin）。（已确认）
- 关联持久化：原始数据复用既有表，映射+校验写新表 `deploy_agent_sync_run`。（已确认可新建表）
- `scope` 推导：`STAGE_SCOPE` 映射在实现时基于实际 stage 值定稿（如 asr/tts/llm/vad→model；pipeline/flow→pipeline；server/api/endpoint→service；其余→global）；catalog 显式 `scope` 优先。
- 跨页签对象参数：优先用同步关联映射；无同步数据时模型回退到 `ops_workload.params_json`，pipeline/服务回退到该作用域全部参数（并提示先同步）。

## Acceptance Criteria

### AC-1: Agent同步按钮与目标
- **Type**: `rule`
- **Given**: admin 登录 `/console/deploy`，有选中机器
- **When**: 点击「Agent同步」
- **Then**: 请求 `POST /api/v1/machines/<selectedMachineId>/agent-sync`；返回结构含 associations/missing/summary；`deploy_agent_sync_run` 新增一行
- **Evidence**: 浏览器网络面板 + DB 查询

### AC-2: 同步权限
- **Type**: `rule`
- **Given**: operator 登录 / 直接调端点
- **Then**: operator 看不到「Agent同步」按钮；调 POST 返回 403；机器不存在返回 404
- **Evidence**: 前端 + 后端集成测试

### AC-3: 作用域解析
- **Type**: `rule`
- **Given**: 任意已配置参数
- **When**: `GET /machines/{id}/config` 返回 rows
- **Then**: 每行 `scope` ∈ {global,pipeline,model,service}；按 key 抽样，模型类参数(如 asr/tts/llm 前缀) scope=model，服务类 scope=service，pipeline 类 scope=pipeline，其余=global
- **Evidence**: 后端单元测试（构造 entry→断言 scope）+ 接口抽样

### AC-4: 参数 tab 作用域子 tab
- **Type**: `rule`
- **Given**: 进入参数 tab
- **When**: 默认加载 / 切换子 tab
- **Then**: 默认选中「全局」且只显示 scope=global（含空）的参数；切换到 pipeline/模型/服务子 tab 时表格只显示对应 scope 的参数；子 tab 标题带该 scope 参数计数
- **Evidence**: 浏览器交互验证

### AC-5: 跨页签参数下钻
- **Type**: `rule`
- **Given**: 进入 Pipeline / 服务 / 模型 tab
- **When**: 点击选中某对象行
- **Then**: 展示该对象对应的参数面板；有同步/负载数据时列出参数键值，无数据时显示空态提示
- **Evidence**: 浏览器交互验证

### AC-6: 故障分析（保留可用）
- **Type**: `rule`
- **Given**: 参数 tab，admin
- **When**: 在 SmartSettingsPanel 输入故障并分析，确认应用某条建议
- **Then**: 该建议值写入 draft 并 push 到机器（现有链路不回归）；成功/失败有提示
- **Evidence**: 浏览器交互 + 回归现有 smart 相关用例

### AC-7: 模板比对与确认应用
- **Type**: `rule`
- **Given**: 参数 tab，admin，存在模板
- **When**: 选择一个模板→查看比对→点「确认应用」
- **Then**: 展示模板值与实际值比对（一致/不一致高亮）；确认后模板参数写入 draft 并触发 push 到机器；成功刷新参数表与漂移，失败提示具体错误
- **Evidence**: 浏览器交互验证

### AC-8: 权限可见性
- **Type**: `rule`
- **Given**: operator 登录
- **Then**: 不可见「Agent同步」、模板「确认应用」、分析「应用」等写入按钮；参数作用域子 tab 与只读视图仍可见
- **Evidence**: 浏览器验证

### AC-9: 迁移与构建不回归
- **Type**: `rule`
- **Given**: 改动完成
- **When**: alembic upgrade head（两方言）/ `vue-tsc --noEmit` / `vite build` / `vitest run` / 目标 pytest
- **Then**: 新表建表成功；无新增类型/构建/测试失败；部署页四 tab 无布局回归
- **Evidence**: 命令输出 + 浏览器截图

### AC-10: 视觉一致性（rubric）
- **Type**: `rubric`
- **Dimension**: 新增作用域子 tab / 对象参数面板 / 模板确认流与页面既有 `.tabbar`/`.btn`/`.card` 视觉系统及 doPull 交互范式的一致性
- **Scale**: 1-5；1=脱节新增独立样式，3=可用但有明显差异，5=完全复用全局类与既有范式无漂移
- **Pass Threshold**: >= 4
- **Evidence**: 代码审查 + 浏览器对照
