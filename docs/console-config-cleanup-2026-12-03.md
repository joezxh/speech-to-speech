# 控制台参数配置清理报告（2026-12-03）

## 判据

每个候选列/键/函数都按以下顺序核实，任一环节发现真实读取者即保留：

1. 全仓文本检索（`app/`、`console/frontend/src/`、迁移与 SQL、测试）；
2. 区分"写入/登记"与"读取/判断/展示"——只在 repository upsert 里出现、没有任何读取方的判为只写不读；
3. 对 settings 字段再查一次派生属性（`resolved_console_id`、`pinned_url` 等），避免把间接消费误判为死代码；
4. 删除后被删列不得再被 ORM、仓储签名、前端或 init SQL 引用，由回归测试锁死。

执行前由 code-explorer 做了一轮独立复核，**修正了原计划的两处误判**：`MdlBackend` 四列、`allocator.queue_enabled` 与 `console.session_record_enabled` 都有真实消费者，保留。

## 已删除

| 对象 | 位置 | 判据 |
|---|---|---|
| `cfg_config.value_type` | 模型 / 仓储 / 迁移 0041 / init SQL | 只写；类型由 `app/config/_schema.py` 目录条目决定 |
| `cfg_config.section` | 同上 | 只写；分组来自目录条目的 `stage` |
| `cfg_config.version` | 同上 | 只写；版本号由审计与 `updated_at` 承担 |
| `cfg_front_setting.value_type` | 模型 / 仓储 / 迁移 0041 / init SQL | 只写；类型由 `cfg_front_setting_catalog.py` 决定 |
| `cfg_machine_value.config_version` | 模型 / 仓储 / 迁移 0041 / init SQL | 只写；上报协议里的版本号不再落库 |
| `cfg_machine_value.reported_by` | 同上 | 恒为 `"agent"`，无分支读取 |
| `app.cors_origins`、`app.env` | catalog + `AppSettings` | CORS 与运行环境均硬编码，无消费者 |
| `console.pipeline_timeout_s`、`console.session_data_dir` | catalog + `ConsoleSettings` | 仅剩定义与注释，无读取方 |
| `mdl_registry_repository.list_backends()` | 仓储 | 无调用点 |
| `CfgConfigRepository.delete()` | 仓储 | 无调用点 |

`CfgConfigRepository.upsert/insert_missing`、`CfgFrontSettingRepository.upsert`、`CfgMachineConfigRepository.upsert_report` 同步去掉已删列参数；调用点与测试一并更新。

## 保留（有真实价值）

- `MdlBackend.capabilities / config_prefix / required_extra / synced_at`：`backend_json()` 读取并用于模型卡展示与后端参数渲染，删了会静默丢失模型能力描述。`vram_mb` 是机器页显存门槛来源。
- `cfg_config.description / restart_required / updated_by / created_at / updated_at`：配置页说明、重启提示与审计都依赖。
- `cfg_machine_value.observed_at`：机器页判断"实际值是否过期"的唯一依据。
- `allocator.queue_enabled`、`console.session_record_enabled`：分别在 `ops_traffic.py`、`demo_config_service.py` 真实读取。
- `cfg_template`、`cfg_front_setting` 表：前者是封闭域模板，后者是全局设置，按决策保留。

## 新增登记

`console.voice_precompute_enabled` 被 `bas_voice_service.py` 真实消费，但此前不在目录里，用户无法在线修改。已补入 `docs/parameter-catalog.yaml`，`_schema.py` 自动派生对应登记项。

## 缺陷修复

`cfg_front_setting_service.update_front()` 此前只计算 `applied` 名单，并不真正下发，库值与 agent 状态脱节。现在：

- 用 `hot_update_service.update(scope="all")` 真实下发本次变更字段；只有 ack 成功才进 `applied`；
- 白名单外字段（如 `audio.output.voice`）落库后显式进 `notApplied`，返回 `hotUpdateHint`，UI 标注"不支持热更，需随发布重启"；
- 共享 patch 路径由 `patchOwner` 优先，被覆盖的别名进 `overridden`；
- 下发失败保留库值但清空 `applied`，返回 `hotUpdateError`，不再假装已生效；
- 前端设置页移除重复下发，改为消费后端 ack 结果。

## CI 闸

- `scripts/validate_catalog_schema.py` 增加"每个 console_parameters 键必须有行为消费者"检查，识别完整键字面量、字符串键名与 `xxx_settings.<name>` 属性链；四个存量间接消费键列在 `INDIRECT_CONSUMERS` 白名单，闸只拦新增回流。
- `tests/unit/test_unused_config_entries.py` 锁死：目录键有消费者、已删列不在 ORM、已删死函数不回流、仓储签名不接受已删参数。

## 验证

- `python scripts/validate_catalog_schema.py`：58 个配置项 / 58 条目录条目一致。
- 后端定向 pytest：51 passed。
- 临时 SQLite 全链 `alembic upgrade head` 成功升级到 0041，`PRAGMA table_info` 确认三张表已无被删列；PostgreSQL 离线 SQL 正确生成 6 条 `DROP COLUMN IF EXISTS`。

## 遗留

- `console.verifier_mode` 仅有定义与目录登记，当前是预留开关；进闸白名单标注，待业务确认用途后删除或接线。
- `CfgConfigRepository.list_all()` 仍被 `values()` 复用，不是死代码，保留。
- `MdlBackend` 四列虽保留，但 `backend_json()` 之外的展示字段已收敛，后续可评估是否把 `synced_at` 改为审计事件。
