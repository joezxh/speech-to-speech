# 配置与关联表清理：执行结果（2026-12-19）

本文件记录 `docs/config-audit/trae-plan.md` 后续批次 1b、3b、4、5 的实际落地状态。此前批次 0/1/2/3a 已先期完成并通过验证。

## 已执行的删除与收敛

### 批次 1b：孤儿前端页面

- 删除 `RecordingsView.vue`、`api/voiceSessions.ts`、`api/voiceSessions.spec.ts`。
- 删除 `InstanceTrendsView.vue`。
- 全仓复核：除审计计划/历史文档外，无源码 import、路由或导航引用。

### 批次 3b：旧参数草稿门面

- 删除后端路由 `GET/DELETE /api/v1/profiles/{profile}/draft` 及 `cfg_draft_service.py`。
- 删除前端旧 `api/profiles.ts` 与 `types/profile.d.ts`；审计页改走统一的 `GET /api/v1/audit`。
- 在 `pipe_pipeline` 路由上补齐统一行 `patch` 的读取与丢弃端点，供 Pipeline 编辑器 R4 流程使用：
  - `GET /api/v1/pipeline/{profile}/draft/patch`
  - `POST /api/v1/pipeline/{profile}/draft/patch/discard`
- `CfgDraftRepository` / `draft_repository.py` 暂时保留：`merge-param`、音色测试与统一管线草稿仍复用该适配层，物理删除会扩大改动面。
- 空库升级到 Alembic head 后复核：`pipe_pipeline` 非模板行 patch 非空数据 0 条。目标环境未连接，因此未在 live/生产副本上重复该数据核查。

### 批次 4：未使用 HTTP 面、脚本与兼容性标记

- 删除 `/api/v1/config`、`/api/v1/config/schema`、`PUT /api/v1/config` HTTP 端点；`cfg_config` 表与 `app/config/_store.py` DB 回落链保持不变。
- 删除 `POST /api/v1/instances/{id}/probe`。
- 删除 `POST/PUT/DELETE /api/v1/lb/rules*`；保留 `GET /lb/policy`、`GET /lb/rules`、`GET /lb/route-stats`。
- 删除前端死封装 `postInstanceAction`。
- `ConsoleAgentClient.post_pipeline_events` 标记为 deprecated，保留一个发布周期；其调用的 `/agent/pipeline/events` 仍无后端实现，新代码不应使用。
- 16 个一次性重命名/修复脚本移至 `console/backend/scripts/oneoff/archive-2026-12/`，并附 `README.md`。保留 `dump_schema_sql.py`、`validate_catalog_schema.py`、`validate_scenarios.py` 为现行脚本。

### 批次 4/Q2：`cfg_template` 参数预设接入部署参数弹窗

- `DeployParamsModal.vue` 顶部新增“参数预设”下拉、预览差异、写入草稿。
- 数据源为 `GET /api/v1/templates`，只加载 `status=published` 且与机器平台匹配的预设。
- 应用时按 `categoryOf(row)` 路由到 hot/model/ops 三个本地 patch，与现有“应用”按钮链路一致。
- 术语区分：`cfg_template` 在 UI 中称“参数预设”；`pipe_pipeline` 的 `is_template=True` 行仍称“管线模板”。
- 未知参数键不会静默写入：会显示错误并拒绝应用。

## 扩展审计结论（代码侧）

- `meta_catalog`：两表具备 `is_deleted` / `deleted_at`，查询默认排除软删行，部分唯一索引只覆盖活跃行；未实现自动永久清理。目标库软删行数量未复核。
- `ops_audit`：有查询与 CSV 导出，无代码侧定时清理或保留天数配置。
- `deploy_agent_sync_run`：每次同步写一行，前端/API 只取最新一行；未实现历史物理清理。
- `sess_*` / `ops_*` / `mdl_*` / `cb_*`：统一由 Alembic 维护，未发现因本次清理产生的孤儿外键；未实施额外删表/删行。

以上项目建议在目标环境按“本地 SQLite → 测试 PostgreSQL → 生产副本”顺序补证后再决定是否新增 Alembic 清理迁移。90 天访问日志在本机不可用；本次删除依据是用户确认无外部依赖 + 全仓静态调用为零。

## 验证结果

- 后端完整回归（本轮工作树）：`1122 passed, 14 failed`；其中 7 个是先前既有失败，另 7 个来自已删除端点 `/api/v1/config*` 的旧测试。删除旧测试文件 `test_console_config_api.py` 后，替代回归 `test_retired_http_surfaces.py` 为 `2 passed`。因此清理相关失败为 0，剩余 7 个既有失败如下：
- 前端参数弹窗测试：`28 passed`，包含新增参数预设的加载、差异预览和写入草稿。
- 前端生产构建：`vue-tsc --noEmit` + Vite build 成功，0 类型错误。
- 前端全量测试：`627 passed, 1 todo`，3 个失败均为既有问题且相关文件未被本轮修改：
  - `CardTab.spec.ts` / `pagination.spec.ts`：`vue-i18n` mock 缺 `createI18n` 导出。
  - `instancesViewHost.spec.ts`：源码级断言仍寻找已不存在的 `filterMachines`。
- 后端全量测试先前记录为 7 个既有失败，均未触及本轮清理文件。

## 回滚提示

- 代码删除通过 git revert 回滚。
- 若需恢复旧 HTTP 面，必须同时恢复 `cfg_config.py` 路由注册、`cfg_profiles.py` 旧路由及 `cfg_draft_service.py`；不要只恢复前端封装。
- 参数预设回退只需撤销 `DeployParamsModal.vue`、i18n 与 `DeployView.vue` 的 prop 传递，无需改数据库。
