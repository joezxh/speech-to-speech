## 概览

14 张表全部位于 console 后端（`speech-to-speech-src/console/backend`），按前缀分四族：`bas_*`（注册表）、`cfg_*`（配置）、`pipe_*`（管线与运行态）、`mdl_*`（被引用的父表）。ORM 集中在 `app/models/`，迁移在 `alembic/versions/`，种子在 `app/seed_data/`。所有表都同时支持 PostgreSQL 与 SQLite。

---

## 1. DDL、迁移、种子与列定义

### 1.1 表结构来源

| 来源 | 路径 |
|---|---|
| ORM 模型（运行时建表，测试用 `create_all`） | `console/backend/app/models/*.py` |
| Alembic 迁移链 | `console/backend/alembic/versions/0001_initial.py` … `0054_model_capability_metadata.py` |
| 离线初始化 SQL | `console/backend/alembic/sql/init-postgresql.sql`、`init-sqlite.sql` |
| 真实库 schema 快照 | `speech-to-speech-src/state/_tmp_s2s_schema.sql` |
| 种子数据 | `console/backend/app/seed_data/pipeline_draft.json`、`pipeline_templates.json`、`config_templates.json` |
| 测试播种工具 | `console/backend/tests/_meta_seed.py`（`seed_profile_doc` 写 `cfg_profile_doc`） |

### 1.2 各表列定义（以 ORM 为准，括号内为迁移来源）

**`bas_instance`**（`app/models/bas_instance.py:11-46`；`0005_instances.py:20-35` 建 `param_instance`，`0006_clusters.py:55-59` 加 `cluster_id`，`0010_console_lb_backbone.py:194` 加 `machine_id`）
- `id` Integer PK；`instance_id` String(64) NOT NULL，UK `uq_param_instance_instance_id`；`base_url` String(255) NOT NULL；`weight` Integer NOT NULL default 1；`max_sessions_hint` Integer NULL；`labels_json` JSON NOT NULL default `{}`；`enabled` Boolean NOT NULL default true；`drain_requested` Boolean NOT NULL default false；`created_at`/`updated_at` DateTime(tz) NOT NULL；`updated_by` String(64) NOT NULL default `''`；`cluster_id` String(64) NOT NULL default `'default'`，FK→`bas_cluster.name` ON DELETE RESTRICT，索引 `ix_param_instance_cluster_id`；`machine_id` String(64) NULL，FK→`bas_machine.machine_id` ON DELETE SET NULL。

**`cfg_config`**（`app/models/cfg_config.py:11-37`；`0009_db_registry_and_config.py:28-42` 建 `param_config`）
- `id` Integer PK；`config_key` String(128) NOT NULL，UK `uq_param_config_key`；`value` String(1024) NOT NULL default `''`；`description` String(255) NOT NULL default `''`；`restart_required` Boolean NOT NULL default false；`updated_by` String(64) NOT NULL default `''`；`created_at`/`updated_at` DateTime(tz) NOT NULL。
- 已删除列（`0041_drop_unused_config_columns.py:27-32`）：`value_type`、`section`、`version`。

**`cfg_front_setting`**（`app/models/cfg_front_setting.py:11-29`；`0023_front_settings.py:18-28` 建 `param_front_setting`）
- `id` Integer PK；`config_key` String(128) NOT NULL，UK `uq_param_front_setting_key`；`value` String(2048) NOT NULL default `''`；`updated_by` String(64) NOT NULL default `''`；`updated_at` DateTime(tz) NOT NULL。
- 已删除列：`value_type`（`0041:29-32`）。

**`cfg_machine_value`**（`app/models/cfg_machine_config.py:11-33`；`0010:81-92` 建 `param_machine_config`）
- `id` Integer PK；`machine_id` String(64) NOT NULL，FK→`bas_machine.machine_id` CASCADE，索引 `ix_param_machine_config_machine_id`；`param_key` String(128) NOT NULL；`actual_value` String(1024) NOT NULL default `''`；`observed_at` DateTime(tz) NOT NULL；UK `uq_param_machine_config_key(machine_id, param_key)`。
- 已删除列：`config_version`、`reported_by`（`0041:33`）。

**`cfg_machine_draft`**（`app/models/cfg_machine_config.py:36-56`；`0010:95-104` 建 `param_machine_draft`）
- `id` Integer PK；`machine_id` String(64) NOT NULL，FK→`bas_machine.machine_id` CASCADE，带索引；`param_key` String(128) NOT NULL；`value` String(1024) NOT NULL default `''`；`updated_by` String(64) NOT NULL default `''`；`updated_at` DateTime(tz) NOT NULL；UK `uq_param_machine_draft_key(machine_id, param_key)`。

**`cfg_agent_config_version`**（`app/models/cfg_machine_config.py:59-84`；`0010:107-113` 建 `param_agent_config_version`，`0016_agent_config_hash_len.py` 扩 `yaml_hash` 到 80，`0052_profile_doc_and_env_text.py:41-46` 加 `env_text`）
- 复合 PK（`machine_id`, `config_version`）；`machine_id` FK→`bas_machine.machine_id` CASCADE；`yaml_hash` String(80) NOT NULL default `''`；`yaml_text` Text NOT NULL；`env_text` Text NOT NULL default `''`；`rendered_at` DateTime(tz) NOT NULL。

**`cfg_profile_doc`**（`app/models/cfg_profile_doc.py:22-38`；`0052:49-60` 新建）
- `profile` String(64) PK；`document` JSON NOT NULL default `{}`；`env` JSON NOT NULL default `{}`；`source` String(255) NOT NULL default `''`；`updated_at` DateTime(tz) NOT NULL。

**`cfg_template`**（`app/models/cfg_template.py:22-45`；`0018_templates.py:25-40` 建 `param_template`）
- `id` Integer PK；`name` String(128) NOT NULL，UK `uq_param_template_name`；`effect` String(16) NOT NULL default `'runtime'`，索引；`platform` String(16) NOT NULL default `'gpu'`，索引；`status` String(16) NOT NULL default `'draft'`，索引；`scene` String(32) NOT NULL default `''`；`min_vram_gb` Float NULL；`fields_json` JSON NOT NULL default `[]`；`description` String(512) NOT NULL default `''`；`created_by`/`updated_by` String(64) NOT NULL default `''`；`created_at`/`updated_at` DateTime(tz) NOT NULL。
- 索引 `ix_param_template_effect/platform/status` 来自 `0018:41-43`。

**`pipe_draft`**（`app/models/pipe_draft.py:11-36`；`0024_pipeline_draft.py:20-31` 建 `pipeline_draft`，`0030_normalize_schema.py:114` 加 `patch`）
- `id` Integer PK；`profile` String(64) NOT NULL，UK `uq_pipeline_draft_profile`；`base_version` Integer NOT NULL default 0；`revision` Integer NOT NULL default 1；`schema_version` Integer NOT NULL；`document` JSON NOT NULL；`patch` JSON NOT NULL default `{}`；`updated_by` String(64) NOT NULL default `''`；`updated_at` DateTime(tz) NOT NULL。

**`pipe_engine_snapshot`**（`app/models/pipe_engine_snapshot.py:13-37`；`0028_pipeline_engine_snapshot.py:20-31` 建 `pipeline_engine_snapshot`，`0030:115-118` 加三列）
- `id` Integer PK；`machine_id` String(64) NOT NULL，FK→`bas_machine.machine_id` CASCADE，UK `uq_pipeline_snapshot_machine`；`pipeline_version` String(64) NOT NULL default `''`；`generated_at` String(40) NOT NULL default `''`；`digest` String(64) NOT NULL default `''`；`catalog`/`graph`/`engine_info` JSON NOT NULL；`payload_digest` String(64) NOT NULL default `''`；`state` String(16) NOT NULL default `'ok'`；`reported_at` DateTime(tz) NULL；`updated_at` DateTime(tz) NOT NULL。

**`pipe_pipeline`**（`app/models/pipe_pipeline.py:11-48`；`0036_pipe_pipeline_and_version_source.py:29-57` 新建，`0037` 加 `updated_by`，`0040_pipe_bindings.py:84` 加 `scene`）
- `id` Integer PK；`name` String(128) NOT NULL，UK `uq_pipe_pipeline_name`；`description` String(500) NULL；`is_template` Boolean NOT NULL default false；`template_id` Integer NULL（无 FK）；`profile` String(64) NULL，UK `uq_pipe_pipeline_profile`；`schema_version` Integer NOT NULL default 2；`scene` String(32) NULL；`base_version` Integer NULL default 0；`revision` Integer NOT NULL default 1；`document` JSON NULL default `{}`；`patch` JSON NOT NULL default `{}`；`created_by`/`updated_by` String(64) NOT NULL default `''`；`created_at`/`updated_at` DateTime(tz) NOT NULL。

**`pipe_pipeline_model`**（`app/models/pipe_binding.py:24-56`；`0040:28-54` 建表，`0048` 加 `status`，`0054:70-71` 加两列）
- `id` Integer PK；`pipeline_id` Integer NOT NULL，FK→`pipe_pipeline.id` CASCADE；`block_id` String(64) NOT NULL；`kind` String(16) NOT NULL default `''`；`backend_name` String(128) NOT NULL default `''`；`model_id` String(128) NULL，FK→`mdl_card.model_id` SET NULL；`params`/`recommended` JSON NOT NULL default `{}`；`capability_snapshot` JSON NOT NULL default `{}`；`model_metadata_version` Integer NOT NULL default 0；`status` String(16) NOT NULL default `'offline'`；`updated_at` DateTime(tz) NOT NULL；UK `uq_pipe_pipeline_model_block(pipeline_id, block_id)`。

**`pipe_pipeline_service`**（`app/models/pipe_binding.py:58-81`；`0040:55-81` 建表）
- `id` Integer PK；`pipeline_id` Integer NOT NULL，FK→`pipe_pipeline.id` CASCADE；`target` String(128) NOT NULL；`service_id` String(128) NULL，FK→`mdl_service.service_id` SET NULL；`params`/`recommended` JSON NOT NULL default `{}`；`updated_at` DateTime(tz) NOT NULL；UK `uq_pipe_pipeline_service_target(pipeline_id, target)`。

**`pipe_turn_event`**（`app/models/pipe_turn_event.py:12-48`；`0025_pipeline_turn_event.py:20-37` 建表）
- `id` Integer PK autoincrement；`instance_id` String(64) NOT NULL，FK→`bas_instance.instance_id` CASCADE，索引；`conn_id` String(96) NOT NULL，索引；`unit` Integer NULL；`seq` BigInteger NOT NULL，索引；`ts_mono_ms`/`ts_wall_ms` BigInteger NULL；`turn_id` String(96) NULL，索引；`rev` Integer NULL；`node_id` String(64) NULL；`response_key` String(96) NULL，索引；`kind` String(48) NOT NULL，索引；`reason` String(128) NULL；`detail` JSON NULL；`ingested_at` DateTime(tz) NOT NULL，索引。
- 索引名：`ix_pipeline_turn_event_{conn_id,ingested_at,instance_id,kind,response_key,seq,turn_id}`（见 `state/_tmp_s2s_schema.sql:6305-6347`）。

### 1.3 关键迁移节点

- `0030_normalize_schema.py`：统一重命名（`RENAMES` 字典 `30-65` 行），并建立全部具名 FK（`FKS` 列表 `68-101` 行，`add_fks` `182-196` 行）；SQLite 下跳过 FK（`183-185`）。
- `0030` 同时把 `model_report` 合并进 `pipe_engine_snapshot`（`merge_data` `122-133` 行），把 `param_draft.patch` 合并进 `pipe_draft.patch`（`114` 行）。
- `0036`：新建 `pipe_pipeline` 并从 `pipe_draft` 回填（`62-113` 行）。
- `0039_drop_cfg_version.py`：删除发布台账表 `cfg_version` 与 `ops_audit.version`。
- `0041`：删除只写不读的列（见上）。
- `0052`：`cfg_profile_doc` 成为配置档基底唯一运行时来源。

---

## 2. ORM 模型、Pydantic 模型、枚举常量、仓储/服务函数

### 2.1 ORM 模型（`app/models/`）
- `bas_instance.py:11` `BasInstance`；`cfg_config.py:11` `CfgConfig`；`cfg_front_setting.py:11` `CfgFrontSetting`；`cfg_machine_config.py:11` `CfgMachineValue`、`:36` `CfgMachineDraft`、`:59` `CfgAgentConfigVersion`；`cfg_profile_doc.py:22` `CfgProfileDoc`；`cfg_template.py:22` `CfgTemplate`；`pipe_draft.py:11` `PipeDraft`；`pipe_engine_snapshot.py:13` `PipeEngineSnapshot`；`pipe_pipeline.py:11` `PipePipeline`；`pipe_binding.py:24` `PipePipelineModel`、`:58` `PipePipelineService`；`pipe_turn_event.py:12` `PipeTurnEvent`。
- 全部在 `app/models/__init__.py` 注册（`12-33` 行导入，`50-77` 行导出）。
- 列注释常量：`app/models/comments.py`（每张表的表/列注释，如 `cfg_profile_doc` 见 `39`、`386` 行；`pipe_turn_event` 见 `55`、`556` 行）。

### 2.2 Pydantic 请求/响应模型（`app/schemas/`）
- `cfg_config.py:14` `CfgConfigUpdateRequest{values: dict[str, Any]}`。
- `cfg_front_setting.py:15` `CfgFrontSettingsUpdate{values: dict[str, Any]}`。
- `cfg_template.py:8` `CfgTemplateFieldIn{key,value,patch,source}`；`:17` `CfgTemplateCreate`；`:28` `CfgTemplateUpdate`。
- `bas_instance.py:10` `BasHangupRequest{session_id}`；`:15` `BasInstanceCreate{instance_id,base_url,weight,max_sessions_hint,labels,cluster_id}`；`:29` `BasInstanceBinding{machine_id}`；`:36` `metric_point(row)`；`:55` `proxy_metric_point(row)`；模块常量 `WINDOWS`（`8` 行）。
- `pipe_pipeline.py:9` `PipeDraftPutRequest{document,baseVersion,draftRevision}`；`:15` `PipeValidateRequest`；`:22` `PipeDiffRequest`；`:28` `PipeMergeParamRequest`。
- `bas_machine.py:20` `BasMachineDraftPut{patch: dict[str,str], base_version}`（对应 `cfg_machine_draft` 的写入入口）。

### 2.3 枚举/常量
- `cfg_template_service.py:22-28`：`EFFECTS=("runtime","restart")`、`PLATFORMS=("gpu","npu","amd","cpu")`、`STATUSES=("draft","review","published","archived")`、`SCENE_KEYS`。
- `cfg_front_setting_service.py:26` `VALUE_TYPES`；`cfg_front_setting_catalog.py` 提供 `FIELD_BY_KEY`、`FIELD_CATALOG`、`TEXTAREA_MAX`、`defaults()`、`field_out()`。
- `agent_config_service.py:33` `DEFAULT_PROFILE="prod"`；`:35` `RETAINED_VERSIONS=5`；`:40` `_SECRET_PATTERN`。
- `pipe_binding_service.py:35` `VRAM_BUDGET_GB=80`；`:40-59` `MODEL_PRESETS`；`:66-75` `MODEL_ENV`；`:79-121` `SERVICE_PRESETS`；`:128-130` `NODE_SERVICE_KINDS`；`:134-166` `GLOBALS`。
- `publish_flow_service.py:24-26` `IMPORT_HINT`。
- `pipe_model_status_service.py` 的 `STATUS_OFFLINE`（`pipe_binding_service.py:32` 引用）。

### 2.4 仓储（`app/repositories/`）
- `bas_instance_repository.py:12` `BasInstanceRepository`：`list_all`、`get_by_instance_id`、`upsert_seed`（`:31-63`，只写缺失键、永不覆盖 `enabled`/`drain_requested`）、`set_drain`、`set_enabled`、`create`、`delete`、`cluster_counts`。
- `cfg_config_repository.py:16` `CfgConfigRepository`：`list_all`、`values`、`get`、`upsert`、`insert_missing`（播种只补缺失键）。
- `cfg_front_setting_repository.py:11` `CfgFrontSettingRepository`：`all`、`get`、`upsert`、`delete`、`clear`。
- `cfg_template_repository.py`：模板 CRUD（服务层 `cfg_template_service.py` 调用）。
- `pipe_draft_repository.py:10` `PipeDraftRepository`：对外接口不变，内部改读写 `PipePipeline`（`is_template=False`，`profile=profile`）；`get`、`create`、`update_if_revision`（条件 UPDATE 做 CAS）、`get_patch`、`put_patch`、`clear_patch`、`drop`。
- `draft_repository.py:16` `CfgDraftRepository`：兼容门面，委托 `PipeDraftRepository`。
- `pipe_turn_event_repository.py:25` `PipeTurnEventRepository`：分页查询（`:39-88`）、按 turn 取事件（`:99`）、最大 seq（`:117`）、单事件（`:128`）、下一 seq（`:146`）、`row_to_frame_dict`（`:177`）。

### 2.5 服务（`app/services/`）
- `seed_service.py:80` `apply_seeds`：写 `CfgTemplate`（`:185-205`）、`PipeDraft`（`:276-309`，仅当表为空）、`PipePipeline` 模板行（`:313-379`）并调用 `pipe_binding_service.sync_bindings`。
- `bas_instance_seed.py:34` `apply_seed`：从 YAML 种子幂等 upsert `bas_instance`。
- `bas_instance_service.py:75` `collect` → `_collect_registry`（`:138`）/`_collect_legacy`（`:100`）。
- `cfg_front_setting_service.py`：`read_front`、`update_front`、`reset_front`、`_coerce`、`_cast_back`、`build_session_patch`。
- `cfg_template_service.py`：`normalize_fields`、`create/update/delete_cfg_template`、`_out`。
- `cfg_machine_config_service.py`：`config_view`（`:105`）、`draft_values`（`:156`）、`drift`（`:164`）、`put_draft`（`:210`）、`get_draft`（`:243`）、`clear_draft`（`:254`）、`deploy`（`:264`）。
- `agent_config_service.py`：`render_target`（`:129`）、`pull`（`:240`）、`report_values`（`:302`）、`ack`（`:316`）、`_prune_old_versions`（`:215`）、`resolve_machine_profile`（`:68`）。
- `publish_flow_service.py`：`profile_doc`（`:60`）、`require_profile`（`:77`）、`require_profile_env`（`:84`）、`env_text_from_pairs`（`:93`）、`render`（`:114`）。
- `pipe_pipeline_service.py`：`get_row`、`list_rows`、`_row_summary`、`row_detail`。
- `pipe_template_service.py`：模板 CRUD、`save_as_template`（`:216`）、`apply_draft`（`:254`，同时复制绑定行）。
- `pipe_binding_service.py`：`sync_bindings`（`:335`）、`delete_bindings`（`:402`）、`get_bindings`（`:409`）、`put_model_binding`（`:564`）、`put_service_binding`（`:626`）、`apply_recommended`（`:665`）。
- `pipe_agent_sync_service.py`：`handle_report`（`:34`）、`digest_matches`（`:76`）、`on_heartbeat`（`:89`）、`request_inspect`（`:118`）、`run_engine_validate`（`:146`）。
- `pipe_metrics_service.py:100` `PipelineMetricsHub`：`_archive_batch_sync`（`:272`）、`_to_row`（`:290`）把 SSE `turn` 帧写 `pipe_turn_event`。
- `machine_relation_service.py` / `machine_pipeline_overview_service.py`：读 `pipe_engine_snapshot` 汇总（`machine_pipeline_overview_service.py:43-60`）。
- `config/_store.py:42` `ConfigStore`：`cfg_config` 的读（库优先，env 兜底，TTL 缓存）、`set`（`:165`）、`seed_missing`（`:181`）。

### 2.6 路由（`app/routers/`）
- `bas_instances.py`：`GET /instances`（`:32`）、`PUT /instances/{id}/machine`（`:43`，直接改 `row.machine_id`）、`POST /instances`（`:94`）、`DELETE`（`:131`）、`drain`/`undrain`（`:151`/`:167`）、`probe`（`:182`）、`GET` 详情（`:203`）、`metrics`（`:228`）、`hangup`（`:262`）。
- `cfg_config.py`：`GET /config`（`:32`）、`GET /config/schema`（`:44`）、`PUT /config`（`:50`）。
- `cfg_front_settings.py`：`GET /front`（`:24`）、`PUT /front`（`:29`）、`POST /front/reset`（`:42`）。
- `cfg_templates.py`：`GET ""`（`:22`）、`GET /{id}`（`:35`）、`POST`（`:47`）、`PUT`（`:59`）、`DELETE`（`:74`）。
- `cfg_profiles.py`：`GET /profiles/{profile}/draft`（`:21`）、`POST`（`:27`）、`DELETE`（`:54`）、`GET /profiles/{profile}/audit`（`:65`）。
- `pipe_pipeline.py`：共 16 个端点（`60-426` 行），含 `GET /pipeline/events/archive`（`:118`）、`POST /pipeline/events/replay-step`（`:166`）、`GET/PUT /pipeline/{profile}/draft`（`:289`/`:309`）、`GET /pipeline/pipelines`（`:238`）。
- `pipe_templates.py`：14 个端点（`:62-215`），含 `bindings` 读写（`:143-215`）。
- `ops_agent.py`：agent 侧回调 `POST /config/report`（`:87`）、`/config/ack`（`:98`）、`/pipeline/report`（`:109`）等。

---

## 3. 全部代码引用（按端分组，区分 ORM / 直接 SQL）

### 3.1 后端（ORM 为主）

**`bas_instance`**
- 读：`bas_instance_service.py:77`（`list_all`）、`pipe_metrics_service.py:55`（取 `base_url`）、`pipe_agent_sync_service.py:25-30`（取 `machine_id`）、`machine_relation_service.py`、`routing_service.py`、`upstream_resolver.py`。
- 写：`bas_instance_repository.py`（`upsert_seed`/`create`/`set_drain`/`set_enabled`/`delete`）、`bas_instances.py:60-65`（`machine_id` 绑定）、`bas_instance_seed.py:47`。
- 被引用：`pipe_turn_event.instance_id` FK；`ops_*` 多表 FK（`0030:86-100`）。
- 运行时状态**不**写本表（`bas_instance_repository.py` 头注释）。

**`cfg_config`**
- 读：`config/_store.py:76-120`；`status_service.py`；`main.py` 启动播种。
- 写：`_store.py:165` `set`；`_store.py:181` `seed_missing`。
- 前端：配置页经 `cfg_config.py` 路由。

**`cfg_front_setting`**
- 读：`cfg_front_setting_service.py:81` `read_front`。
- 写：`:126` `update_front`（upsert/delete）、`:196` `reset_front`（`clear`）。

**`cfg_machine_value`**
- 读：`cfg_machine_config_service.py:115-120`（`config_view`）。
- 写：`agent_config_service.py:302` `report_values` → `CfgMachineConfigRepository.upsert_report`；密钥类键在回报路径被过滤（`:36-41`）。

**`cfg_machine_draft`**
- 读：`agent_config_service.py:153-160`（渲染前按草稿覆盖）、`cfg_machine_config_service.py:156-162`、`:243`。
- 写：`cfg_machine_config_service.py:210` `put_draft`、`:254` `clear_draft`。

**`cfg_agent_config_version`**
- 读：`agent_config_service.py:119` `peek_version`、`:232` `latest_snapshot`、`:240` `pull`、`cfg_machine_config_service.py:288-300`（回滚取 ack 快照）。
- 写：`agent_config_service.py:183-191`（`render_target` 插入）、`:215` `_prune_old_versions`、`:316` `ack`（`ok=false` 删除；`ok=true` 在 `yaml_hash` 前加 `"ack:"`）。

**`cfg_profile_doc`**
- 读：`publish_flow_service.py:60-91`（`require_profile`/`require_profile_env`）、`renderer_service.py`、`agent_config_service.py:145`。
- 写：`scripts/import_profile_docs.py`（`IMPORT_HINT` 所指）；测试 `tests/_meta_seed.py:74-103` `seed_profile_doc`。
- JSON 键：`document` = 完整 YAML 映射（`runtime`、`pipelines.<profile>`、`blocks`、`nodes` 等，由 `layout_service.locate` 消费）；`env` = `{NAME: value}`（`publish_flow_service.py:93` 转 `.env` 文本）。

**`cfg_template`**
- 读/写：`cfg_template_service.py`、`cfg_template_repository.py`、`cfg_templates.py`。
- 种子：`seed_service.py:184-205`（`config_templates.json`）。
- JSON 键：`fields_json` = `[{key,value,patch,source,hot}]`（`cfg_template_service.py:77-84` 生成，`_out` `:112` 返回，前端消费）。

**`pipe_draft`**
- 写：`seed_service.py:271-309`（仅当表为空，来自 `pipeline_draft.json`）。
- 读：`0036` 迁移一次性回填到 `pipe_pipeline`；运行时**无**业务读取者（`pipe_draft_repository.py` 已改指 `pipe_pipeline`）。
- `PipeDraft` 模型仍在 `models/__init__.py:30` 注册。

**`pipe_engine_snapshot`**
- 读：`machine_pipeline_overview_service.py:43-60`、`machine_relation_service.py:397`、`:468-470`、`:531`、`:642-649`。
- 写：`pipe_agent_sync_service.py:34-67`（按 kind upsert `catalog`/`graph`/`engine_info` 与 `digest=payload_digest`）、`:89-103`（心跳 touch `reported_at`）。
- JSON 键：`catalog`、`graph`（含 `spec_hash`、`schema_version`、`nodes[]`）、`engine_info`；摘要函数 `_graph_summary`/`_catalog_summary`/`_engine_info_summary` 消费。

**`pipe_pipeline`**
- 读/写：`pipe_draft_repository.py`、`pipe_pipeline_service.py`、`pipe_template_service.py`、`machine_pipeline_overview_service.py:47-55`、`agent_config_service.py:201`（`_validate_profile_capabilities`）。
- 种子：`seed_service.py:313-379`（模板行）。
- JSON 键：`document`（v2 管线文档：`schema_version`、`pipelines`、`blocks{bid:{kind,backend,settings}}`、`nodes{...}`）、`patch`（扁平参数补丁 `{param_key: value}`）。

**`pipe_pipeline_model` / `pipe_pipeline_service`**
- 读/写：`pipe_binding_service.py`（`sync_bindings`/`get_bindings`/`put_*_binding`/`apply_recommended`）、`pipe_template_service.py:280-295`（`apply_draft` 复制）、`agent_config_service.py:205`（能力校验）。
- JSON 键：`params`（模型：`blocks[bid].settings` 镜像；服务：启动参数）、`recommended`（推荐快照）、`capability_snapshot`（`model_capability.snapshot(card)` 结果）。

**`pipe_turn_event`**
- 写：`pipe_metrics_service.py:272-309`（SSE `turn` 帧批量插入）。
- 读：`pipe_turn_event_repository.py`、`pipe_pipeline.py:118`（归档查询）、`:166`（回放）。
- JSON 键：`detail` = 原始帧负载（`kind`、`reason`、`rev`、`node_id`、`response_key`、`ts_*`、`turn_id` 等，`_to_row` `:290-308`）；转录文本在归档时按实例 `log_transcripts` 设置脱敏。

### 3.2 前端（`console/frontend/src/`）
- `features/pipeline/api/pipelineManage.ts`：管线/模板 API 客户端。
- `views/PipelineView.vue`、`views/DeployView.vue`：管线编辑器与部署页。
- `i18n/locales/{en-US,zh-CN}/pipelineManage.ts`：文案。
- `specs/deploy-agent-sync/{spec.md,tasks.md}`：规格说明。
- 前端不直接引用表名，只消费后端 JSON 契约（如 `pipeline.revision`、`publishedUnsupported`）。

### 3.3 脚本（`console/backend/scripts/`）
- `rename_tables.py:31`、`rename_comment_keys.py:17`、`rename_symbols.py:28,49,147,162,214,276`、`detect_stale_aliases.py:40`：0030 规范化时的一次性重命名/检测脚本，含旧名→新名映射（如 `pipeline_draft`→`pipe_draft`）。
- `add_remaining_fks.py`、`add_remaining_fks2.py`、`fix_fk_references.py`：FK 补齐辅助。
- `generate_catalog_seed_sql.py`：生成 `docs/scene/parameter-catalog-seed.sql`。

### 3.4 测试（`console/backend/tests/`，节选）
- `_meta_seed.py`：`seed_profile_doc`（`:74`）、`ensure_tables`（`:32`）、`bootstrap`（`:121`）。
- `test_migration_0036.py:67-102`：在 0035 版本插入 `pipe_draft` 行验证回填。
- `test_migration_0026_0028.py`、`test_migration_0006_clusters.py`、`test_schema_sql.py:34`（旧名→新名映射）。
- `test_pipeline_pipeline_rows.py`、`test_pipeline_merge_param.py`、`test_pipeline_agent_sync.py`、`test_pipeline_draft.py`、`test_pipeline_templates_api.py`、`test_pipeline_template_actions.py`、`test_pipeline_inspect.py`、`test_pipeline_document_service.py`。
- `test_turn_event_repository.py`、`test_front_setting_model.py`、`test_front_setting_catalog.py`、`test_template_service.py`、`test_config_tiers.py`、`test_config_store.py`、`test_unused_config_entries.py`。
- `test_instance_{seed,repository,binding,registry,monitor,runtime}.py`、`test_instances*.py`、`test_cluster_service.py`、`test_machine_relation_service.py`、`test_machines_pipeline_{overview,pull}.py`、`test_allocator.py`、`test_allocator_store.py`、`test_multi_console_overcommit.py`、`test_rank_session_equivalence.py`、`test_capability_probe.py`、`test_lb_backbone_models.py`、`demo/test_session_api.py`、`integration/test_console_config_api.py`、`integration/test_settings_api.py`、`integration/test_sessions_api.py`、`integration/test_calls_proxy.py`、`integration/test_audio_proxy.py`、`integration/test_realtime_failover.py`。

---

## 4. 表间关系与重复/残留证据

### 4.1 关系（外键）
- `bas_instance.cluster_id` → `bas_cluster.name`（RESTRICT）；`bas_instance.machine_id` → `bas_machine.machine_id`（SET NULL）。
- `cfg_machine_value.machine_id`、`cfg_machine_draft.machine_id`、`cfg_agent_config_version.machine_id`、`pipe_engine_snapshot.machine_id` → `bas_machine.machine_id`（CASCADE）。
- `pipe_turn_event.instance_id` → `bas_instance.instance_id`（CASCADE）。
- `pipe_pipeline_model.pipeline_id`、`pipe_pipeline_service.pipeline_id` → `pipe_pipeline.id`（CASCADE）。
- `pipe_pipeline_model.model_id` → `mdl_card.model_id`（SET NULL）；`pipe_pipeline_service.service_id` → `mdl_service.service_id`（SET NULL）。
- 软关联（无 FK）：`pipe_pipeline.template_id` → `pipe_pipeline.id`（自引用，仅应用层校验，`pipe_template_service.py:180-190`）；`pipe_pipeline.profile` 与 `bas_machine.profile` 经回落链（`resolve_machine_profile`）软关联；`cfg_profile_doc.profile` ↔ `pipe_pipeline.profile` ↔ `bas_machine.profile`。

### 4.2 数据流
`cfg_profile_doc`（基底）+ `cfg_machine_draft`（覆盖）→ `renderer_service` → `cfg_agent_config_version`（下发快照）。`cfg_machine_value`（agent 回报）与期望值比对 → drift（`cfg_machine_config_service.py:164`）。`pipe_pipeline` 文档 → `pipe_binding_service` → `pipe_pipeline_model/service`。`pipe_engine_snapshot` 存 agent 上报的运行图，供机器页聚合。

### 4.3 重复/过时/兼容残留证据
1. **`pipe_draft` 已停用但仍保留**：`pipe_draft_repository.py:10-19` 注释明确写“`pipe_draft` 表停用保留”；`0036` 已完成数据迁移；但 `seed_service.py:277-309` 仍向它写种子，`PipeDraft` 模型仍在 `models/__init__.py:30` 注册。
2. **`pipe_pipeline` 一表两用**：模板行（`is_template=True`，`profile` 恒空）与非模板 profile 行共存，`profile` 与 `name` 各自唯一（`0036:55-56`）。
3. **`cfg_agent_config_version.yaml_hash` 的 `"ack:"` 前缀 hack**：`agent_config_service.py:328-329` 用前缀标记 ack 成功，`0016` 因此把列扩到 80；`deploy` 回滚按 `startswith("ack:")` 过滤（`:291`）。
4. **`cfg_config`/`cfg_front_setting`/`cfg_machine_value` 的只写列已删**：`0041` 注释说明“只在 repository 写入、没有任何业务读取者”。
5. **`pipe_engine_snapshot` 合并了原 `model_report`**（`0030:122-133`，`pipe_engine_snapshot.py:30` 注释），`pipe_draft` 合并了原 `param_draft.patch`（`0030:114`，`pipe_draft.py:30`）。
6. **`cfg_version` 发布台账已整体下线**（`0039`），`machine_pipeline_overview_service.py:119-127` 因此返回 `version=None`、`publishedUnsupported=True`。
7. **表/列注释仍使用旧名 `param_*`/`pipeline_*`**：如 `_tmp_s2s_schema.sql` 中约束名 `uq_param_instance_instance_id`、索引 `ix_pipeline_turn_event_*`、`comm_url` 注释“软关联 param_machine.machine_id”（`1418` 行）——0030 只改了表名，未改约束/索引名。
8. **`cfg_profile_doc` 取代磁盘 YAML**：`publish_flow_service.py:7-9` 说明 `config/<profile>.yaml` 与 `.env` 降级为首次导入种子。
9. **`cfg_machine_value` 与 `cfg_machine_draft` 结构近乎对称**（同 UK `(machine_id, param_key)`、同 FK），区别仅在 `actual_value`+`observed_at` 与 `value`+`updated_by/updated_at`。
10. **`pipe_turn_event` 的 `id` 用 Integer 而非 BigInteger**：`pipe_turn_event.py:24-27` 注释解释 SQLite 自增限制，而 `seq` 用 BigInteger。

---

## 附：本次结论所依据的主要证据文件

- 迁移：`alembic/versions/{0005,0006,0009,0010,0016,0018,0023,0024,0025,0028,0030,0036,0037,0039,0040,0041,0048,0052,0054}_*.py`
- 模型：`app/models/{bas_instance,cfg_config,cfg_front_setting,cfg_machine_config,cfg_profile_doc,cfg_template,pipe_draft,pipe_engine_snapshot,pipe_pipeline,pipe_binding,pipe_turn_event}.py`
- 仓储/服务：`app/repositories/{bas_instance,cfg_config,cfg_front_setting,pipe_draft,draft}_repository.py`；`app/services/{seed,bas_instance_seed,cfg_machine_config,agent_config,publish_flow,pipe_pipeline,pipe_template,pipe_binding,pipe_agent_sync,pipe_metrics,cfg_template,cfg_front_setting}_service.py`；`app/config/_store.py`
- 路由：`app/routers/{bas_instances,cfg_config,cfg_front_settings,cfg_templates,cfg_profiles,pipe_pipeline,pipe_templates,ops_agent}.py`
- 种子/测试：`app/seed_data/*.json`；`tests/_meta_seed.py`；`tests/{migration,integration,unit}/…`
- 真实 schema：`speech-to-speech-src/state/_tmp_s2s_schema.sql`；`console/backend/alembic/sql/init-postgresql.sql`