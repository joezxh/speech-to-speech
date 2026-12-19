# 数据库模块重构基线（2026-12-19）

## Alembic 状态

```text
$ alembic heads
0055_drop_legacy_pipe_draft (head)

$ alembic current
0055_drop_legacy_pipe_draft (head)
```

`0055_drop_legacy_pipe_draft` 是当前单一 head。

## 数据库备份

本机没有找到默认 SQLite 数据库 `D:/app/data/console.sqlite3`，也没有设置 `CONSOLE_DATABASE_URL`/PostgreSQL 相关环境变量。现有 `.backup/` 仅包含此前 `pipe_draft` 行快照，不是完整控制台数据库备份。

因此，本机不执行真实业务库备份。执行迁移前必须在目标环境完成：

```bash
sqlite3 <db> ".backup '<backup-path>'"
# 或
pg_dump -Fc -f <backup-path> "$CONSOLE_DATABASE_URL"
```

## ORM 活跃表清单（46 张）

```text
bas_cluster
bas_instance
bas_machine
bas_user
bas_voice
cb_delivery_log
cb_target
cfg_agent_config_version
cfg_config
cfg_front_setting
cfg_machine_draft
cfg_machine_value
cfg_profile_doc
cfg_template
deploy_agent_sync_run
mdl_backend
mdl_card
mdl_card_voice
mdl_deployment
mdl_provider
mdl_service
meta_catalog_console_entry
meta_catalog_entry
ops_allocator_lease
ops_audit
ops_backend_metric
ops_instance_metric
ops_instance_runtime
ops_lb_affinity
ops_lb_route_log
ops_lb_rule
ops_machine_command
ops_proxy_metric
ops_token_metric
ops_turn_latency
ops_workload
pipe_engine_snapshot
pipe_pipeline
pipe_pipeline_model
pipe_pipeline_service
pipe_turn_event
sess_clip
sess_message
sess_record
tool_calendar_event
tool_definition
```

离线 SQL 基线已用 `python scripts/dump_schema_sql.py` 重新生成；生成结果仅用于确认迁移链一致，不作为业务数据备份。

## 后端测试基线

首次 `pytest -q` 因 `speech_to_speech` 包不在默认导入路径而收集失败。设置

```powershell
$env:PYTHONPATH="D:\work\qwen-audio-agent\speech-to-speech-src\src;D:\work\qwen-audio-agent\speech-to-speech-src\console\backend"
```

后可正常收集。完整结果在重构过程中继续记录。

## 回滚策略

1. 代码：按每个提交 `git revert`。
2. 数据库：先恢复 Task 0 备份，再 `alembic downgrade 0055`；`0056` 的 downgrade 只重建空表结构，不恢复已删除数据。
3. 离线 SQL：从迁移链重新生成，禁止手工编辑。
