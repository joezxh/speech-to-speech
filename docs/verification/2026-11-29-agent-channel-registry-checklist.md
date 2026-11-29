# 2026-11-29 Agent 通道 + 模型注册 + 设置页收口验收

## 范围与依据

- 用户指向的计划 `docs/superpowers/plans/2026-11-29-model-registry-console-integration.md` 已声明被
  `docs/superpowers/plans/2026-11-29-master-agent-channel-registry-node-editor.md` 取代。
- 本次执行该总计划的 **Phase 0.1 / 0.2 / 0.3 + Phase A1–A7**；Phase B（node 编辑器）不在本次范围。
- 规格：`docs/superpowers/specs/2026-11-29-model-registry-console-integration-design.md`。
- 账本：`.superpowers/sdd/2026-11-29-master-agent-channel-registry-node-editor/progress.md`。

## 提交序列

| 任务 | commit | 内容 |
| --- | --- | --- |
| A1-a | `d360dea9` | 导出 model cards / param schemas / console seeds |
| A1-b | `356619f7` | `/internal/model-cards` fail-closed 端点 |
| A2 | `15ff7365` | 注册 ORM、迁移 0026/0027、种子与 init SQL |
| 0.3 | `b7ba1f45` | 引擎快照表 0028、agent 上报、请求内省 |
| A3 | `71f8bf9d` | 模型/服务 API、agent 采集器与刷新/校验命令 |
| A4 | `3d255eb6` | schema 消费者、热更新改走 agent 命令队列 |
| A5 | `8e22fd0c` | 模型/服务注册页、侧栏与部署/模板接线 |
| A6 | `192407f0` | 设置页热更分区、旧会话页与本地设置清理 |

## 已执行的验证

| 项 | 结果 |
| --- | --- |
| `/internal/model-cards` + 导出（`PYTHONPATH=src python -m pytest tests/test_model_cards_export.py tests/test_introspection.py -q`） | 19 passed |
| 种子/迁移/注释/schema（`python -m pytest tests/unit/test_seed_service.py tests/unit/test_migration_0026_0028.py tests/unit/test_comments.py tests/unit/test_schema_sql.py -q`） | 17 passed |
| 0.3 同步定向测试 | 8 passed |
| schema / 迁移 / agent 回归 | 28 passed |
| `alembic upgrade head → downgrade -1 → upgrade head` | 全通 |
| A3 后端定向测试 | 8 passed |
| A3 引擎侧定向测试 | 4 passed |
| `grep -rn "internal/sessions/update" console/backend/app` | 0 处 |
| A4–A6 IDE lint | 0 error |

## 未执行 / 已知问题

- **全量 `pytest tests/unit tests/integration -q` 未跑完**：verbose 运行卡在
  `tests/integration/test_callbacks_api.py::test_logs_endpoint_filters`（CPU/IO 归零，进程已终止）。
  该用例与本次改动无关；按用户指示跳过测试，未继续深挖。
- A4/A5/A6 按用户指示跳过 vitest 与 `npm run build`，无前端自动化验证证据。
- 手工全链未跑（未起本地 pipeline + agent 做注册、同步、验证、热更端到端）。
- 回滚演练只做了 0028 的单步 downgrade/upgrade，未做 `alembic downgrade -3`。
- 全量 unit 基线存在 2 个既有失败：
  `test_lb_backbone_models.py::test_head_is_0024`、`test_smart_settings_service.py`
  （缺 prod.yaml），均非本次引入。
- 用户原先的暂存改动保留；提交时先写临时索引，再把本次提交以
  `git apply --cached --3way` 合回真实索引，并补 stage 了本次新增文件。

## 结论

Phase A 代码与提交已完成；自动化证据覆盖到 A3，A4–A7 的回归与手工链路按用户要求跳过。
不能据此声称“全链已验证通过”；上线前建议补跑前端 vitest/build、全量后端测试并做一次手工闭环。
