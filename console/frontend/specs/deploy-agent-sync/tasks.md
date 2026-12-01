# 部署参数页改造 — 实施计划 (Tasks)

> 依赖 `specs/deploy-agent-sync/spec.md`。任务按依赖顺序；每个任务含本地测试要求（TR），类型仅 `rule` / `rubric`。

## Task 1: 新模型 `deploy_agent_sync_run` + 迁移 + init SQL
- **Status**: `pending`
- **Priority**: high
- **Depends On**: None
- **Description**:
  - 新建 `app/models/deploy_agent_sync_run.py`（`__tablename__="deploy_agent_sync_run"`），字段见 spec 新表小节；`machine_id` FK→`bas_machine.machine_id` ondelete CASCADE 并建索引；`app/models/__init__.py` 注册。
  - alembic 迁移 `alembic/versions/0034_deploy_agent_sync_run.py`（参照 `0028_pipeline_engine_snapshot.py`）。
  - `alembic/sql/init-postgresql.sql` 与 `init-sqlite.sql` 追加等价 DDL。
- **ACs**: AC-9（迁移）
- **TRs**:
  - `rule` TR-1.1: 新增 `tests/unit/test_migration_0034.py`（参照 `test_migration_0026_0028.py`），`alembic upgrade head` 在 sqlite 下建表且列齐全；通过。
  - `rule` TR-1.2: 模型 metadata 含该表，FK/索引正确；现有 schema 测试不新增失败。

## Task 2: 后端参数作用域解析层
- **Status**: `pending`
- **Priority**: high
- **Depends On**: None
- **Description**:
  - 新建 `app/services/cfg_param_scope.py`：导出 `SCOPE_VALUES = {"global","pipeline","model","service"}`、`STAGE_SCOPE: dict[str,str]`（实现时按实际 stage 值定稿，如 asr/tts/llm/vad→model、pipeline/flow→pipeline、server/api/endpoint→service）、`resolve_scope(entry) -> str`（entry.scope 合法则用之，否则 STAGE_SCOPE[entry.stage]，否则 "global"）。
  - 在 `cfg_machine_config_service.config_view` 构造每行时用 `resolve_scope(entry)` 填充 `scope`（替换当前直接 `scope=entry.scope`）。
  - 提供一个小 CLI/脚本可选：扫描现有 entry 打印 stage→scope 分布，供实现时定稿 STAGE_SCOPE（不强制）。
- **ACs**: AC-3
- **TRs**:
  - `rule` TR-2.1: 单元测试 `tests/unit/test_cfg_param_scope.py`：构造不同 stage/scope 的 entry，断言 resolve_scope 输出符合映射与兜底；通过。
  - `rule` TR-2.2: 现有 `config_view` 相关测试不回归；`GET /machines/{id}/config` 返回每行 scope ∈ SCOPE_VALUES（集成测试断言）。

## Task 3: 后端编排服务 `deploy_agent_sync_service`
- **Status**: `pending`
- **Priority**: high
- **Depends On**: Task 1
- **Description**:
  - 新建 `app/services/deploy_agent_sync_service.py`，导出 `run_agent_sync(db, machine_id, *, actor, role, timeout_s=30.0) -> DeployAgentSyncRun` 与 `latest_run(db, machine_id)`。
  - 编排三路机器级拉取（不改现有签名）：`pipeline_inspect`（本服务内机器级 helper，参照 `on_heartbeat` issue+wait，回执经 `pipe_agent_sync_service.handle_report` 落库）/ `refresh_model_cards`（`mdl_registry_sync_service.sync_all(db, machine_ids=[machine_id], timeout_s=...)`）/ `machine_diagnose`（参照 `bas_machines.py` pull_pipeline issue+wait，取 pipeline{models,params}+deployment）。任一路超时/离线 → degraded，不阻断、不伪造。
  - 纯函数 `_build_associations(...) -> (associations, missing)`：从 DB 行（mdl_card/mdl_service/mdl_deployment/pipe_engine_snapshot/ops_workload/参数目录）+ 三路回执构造 Node→pipeline→[models,params,services]（含 inRegistry/inCatalog），算 `missing{unregisteredModels,unregisteredServices,unmappedParams}`。独立可测。
  - 汇总 summary/status，持久化一行 `DeployAgentSyncRun`，commit 后返回；写 `OpsAuditRepository.record(action="machine.agent_sync")`。
- **ACs**: AC-1, AC-9（落库）, NFR-2
- **TRs**:
  - `rule` TR-3.1: mock 三路回执 → run 插入一行，返回含 AC-1 全部字段，summary 计数正确；单元测试断言 DB 行+返回。
  - `rule` TR-3.2: 构造缺失数据 → missing 三数组与预期一致；单元测试。
  - `rule` TR-3.3: 一路超时 → status=partial、该路 degraded、不抛异常、其它路仍落库；单元测试。
  - `rule` TR-3.4: OpsAudit 被调用一次（action 正确）；单元测试。
  - `rule` TR-3.5: latest_run 返回该机最近一行；单元测试。

## Task 4: 后端端点 POST + GET latest
- **Status**: `pending`
- **Priority**: high
- **Depends On**: Task 3
- **Description**:
  - `routers/bas_machines.py` 的 `pull_pipeline` 后新增：
    - `POST /{machine_id}/agent-sync`：`require_permission("console:machine:operate")`；机器不存在 404；可选 `timeoutSec`（默认 30，clamp [5,60]）→ 调 service → `ok(run_dict)`。
    - `GET /{machine_id}/agent-sync/latest`：读权限 gate（与页面其它读接口一致，实现时取 `console:machine:query` 或同 deploy 读 gate）；机器不存在 404；无记录 `ok(None)`，否则 `ok(run_dict)`。
  - run→dict 序列化放 service 层 `_run_to_dict`。
- **ACs**: AC-1, AC-2
- **TRs**:
  - `rule` TR-4.1: operator POST → 403，admin → 200；集成测试。
  - `rule` TR-4.2: 不存在 machine → 404；集成测试。
  - `rule` TR-4.3: POST 返回结构齐全；GET latest 有/无记录分别返回对象/null；集成测试。

## Task 5: 后端测试
- **Status**: `pending`
- **Priority**: high
- **Depends On**: Task 1-4
- **Description**:
  - `tests/unit/test_migration_0034.py`、`tests/unit/test_cfg_param_scope.py`、`tests/unit/test_deploy_agent_sync_service.py`（mock issue/wait/sync_all，覆盖 TR-3.1~3.5）、`tests/integration/test_machine_agent_sync_api.py`（参照 `test_machines_pipeline_pull.py`，覆盖 TR-4.1~4.3）。
- **ACs**: AC-2, AC-3, AC-9
- **TRs**:
  - `rule` TR-5.1: 上述四个测试文件 `pytest` 全绿；证据=命令输出。

## Task 6: 前端 API client
- **Status**: `pending`
- **Priority**: high
- **Depends On**: Task 4
- **Description**:
  - `src/api/machineConfig.ts`：`MachineParamRow.scope` 已存在；新增 `AgentSyncRun` 接口 + `agentSync(machineId, timeoutSec?)`、`agentSyncLatest(machineId)`。
- **ACs**: AC-1, AC-4
- **TRs**:
  - `rule` TR-6.1: `vue-tsc --noEmit` 无新增类型错误；证据=输出。

## Task 7: 前端 i18n
- **Status**: `pending`
- **Priority**: medium
- **Depends On**: None
- **Description**:
  - `zh-CN/deploy.ts` + `en-US/deploy.ts` 新增：`deploy.agentSync.*`（button/loading/success/failed/degraded/panelTitle/summary.*/missingTitle/missing.*/empty）；`deploy.scope.*`（global/pipeline/model/service + 计数标题）；`deploy.paramsFor`（「{name} 的参数」）、`deploy.noObjectParams`（空态提示）；模板确认 `deploy.template.confirmApply`/`deploy.template.applied`/`deploy.template.applyFailed`。
- **ACs**: AC-1, AC-4, AC-5, AC-7
- **TRs**:
  - `rule` TR-7.1: 两 locale 均含新键，`i18n.spec.ts` 不新增失败；证据=`npx vitest run src/i18n`。

## Task 8: 前端参数 tab 作用域子 tab
- **Status**: `pending`
- **Priority**: high
- **Depends On**: Task 6, Task 7
- **Description**:
  - `src/views/deploy.viewmodel.ts` 或 DeployView：新增 `activeScope = ref('global')`、`scopeTabs` 计算（四个作用域 + 各自参数计数）、`scopedRows`（按 activeScope 过滤 rows，空 scope 归入 global）。
  - DeployView 参数 tab：在现有 group chips 上方加作用域子 tabbar（复用全局 `.tabbar`/`.tabbtn`，不要在 scoped 内重复定义），`v-model` 绑定 activeScope；参数表格改用 `scopedRows` 分组（保留现有 stage 分组逻辑，只是数据源换成过滤后的）。默认 activeScope='global'。
  - 不写裸 hex；子 tab 计数来自 `scopedRows` 长度。
- **ACs**: AC-4, AC-10
- **TRs**:
  - `rule` TR-8.1: 默认显示全局参数；切换子 tab 表格内容按 scope 过滤且计数正确；证据=浏览器验证。
  - `rubric` TR-8.2 (AC-10): 子 tabbar 复用全局类、与页面视觉一致；scale1-5 threshold>=4；证据=代码审查+浏览器。

## Task 9: 前端跨页签参数下钻
- **Status**: `pending`
- **Priority**: high
- **Depends On**: Task 6
- **Description**:
  - `DeployPipelineTab.vue`/`DeployServicesTab.vue`/`DeployModelsTab.vue`：增加行选中（点击行 → `emit('select', obj)`），高亮选中行；不破坏现有 gotoEditor/gotoParams 按钮。
  - DeployView：监听各 tab 的 `select`，维护 `selectedObject`；在对应 tab 内容区下方（或参数 tab 联动）渲染对象参数面板：数据来源——模型取 `modelWorkloads` 中匹配项的 `.params`（或同步关联）；pipeline/服务取 `syncResult.associations` 匹配项，回退到该 scope 的 `rows`；无数据显示 `deploy.noObjectParams` 空态（含「可先执行 Agent同步」提示）。
  - 选中切换机器时清空 selectedObject。
- **ACs**: AC-5, AC-10
- **TRs**:
  - `rule` TR-9.1: 三个 tab 点击行可选中并高亮，展示对应参数面板或空态；证据=浏览器验证。
  - `rule` TR-9.2: 有同步/负载数据时正确列出对象参数键值；证据=浏览器验证。

## Task 10: 前端模板比对确认应用（增强）
- **Status**: `pending`
- **Priority**: medium
- **Depends On**: Task 7
- **Description**:
  - `TemplatePanel.vue`：在模板展开/选中后的对比表下方增加「确认应用到机器」按钮（admin 可见），点击 emit `apply`（复用现有事件，payload 为该模板非 hot 字段的 `{key:value}`，沿用现有 `rowsOf`+hot 过滤逻辑）。
  - DeployView `applyTemplate`：在 `patchApply(patch)` 成功后，追加 `deploy('push')` 并刷新 view/drift；成功 notice（`deploy.template.applied`），失败带 reason（`deploy.template.applyFailed`）。
- **ACs**: AC-7, AC-8
- **TRs**:
  - `rule` TR-10.1: 选模板→比对→确认应用后，模板参数写入 draft 并触发 push，参数表与漂移刷新；失败有提示；证据=浏览器验证。
  - `rule` TR-10.2: operator 看不到「确认应用到机器」按钮；证据=浏览器验证。

## Task 11: 前端 Agent同步按钮 + 结果面板
- **Status**: `pending`
- **Priority**: high
- **Depends On**: Task 6, Task 7
- **Description**:
  - DeployView：引入 `useAuthStore`，`canSync=auth.can('console:machine:operate')`；状态 `syncing`/`syncResult`。
  - 页面加载/选中机器后（canSync）调 `agentSyncLatest` 回显上次结果（失败静默）。
  - `doAgentSync()` 镜像 `doPull`：loading→`agentSync`→成功写结果+notice→刷新 view/drift；失败/降级带 reason。
  - 参数 tab 渲染「Agent同步」`.btn`（`v-if=canSync`，disabled when syncing/!selectedMachine）与结果 `.card` 面板（summary 计数 + missing 缺失项列表），融入现有 `.card` 动作区。
- **ACs**: AC-1, AC-2（隐藏）, AC-8, AC-10
- **TRs**:
  - `rule` TR-11.1: admin 可见按钮+面板，operator 隐藏；点击加载态、成功后刷新；证据=浏览器验证。
  - `rubric` TR-11.2 (AC-10): 与 doPull 范式及全局视觉一致；threshold>=4；证据=审查+浏览器。

## Task 12: 端到端验证
- **Status**: `pending`
- **Priority**: high
- **Depends On**: Task 1-11
- **Description**:
  - 前端：`vue-tsc --noEmit`、`vite build`、`vitest run`（无新增失败；基线既有失败不计入）。
  - 后端：目标 pytest 全绿，回归 `test_model_sync`/`test_machines_pipeline_pull`/`test_pipeline_agent_sync`/smart 相关。
  - 浏览器：admin 验证作用域子 tab（默认全局+切换过滤）、跨 tab 选中下钻、Agent同步（加载/结果/落库）、模板确认应用 push、故障分析不回归；operator 验证写入按钮隐藏；抽查四 tab 无布局回归；dev.db 确认 `deploy_agent_sync_run` 落行。
- **ACs**: AC-9
- **TRs**:
  - `rule` TR-12.1: 前端三命令无新增失败；证据=输出。
  - `rule` TR-12.2: 后端目标 pytest 全绿且不回归；证据=输出。
  - `rule` TR-12.3: 浏览器全功能验证通过、无布局错位、DB 有 run 行；证据=截图/查询。
