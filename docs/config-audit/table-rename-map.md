# 数据库模块表名映射（最终稿）

## 元数据模块（`mdl_`）

| 原表 | 新表 | 说明 |
|---|---|---|
| `mdl_provider` | `mdl_provider` | 供应商注册 |
| `mdl_backend` | `mdl_backend` | 后端/引擎参数定义 |
| `mdl_card` | `mdl_card` | 模型卡片 |
| `mdl_card_voice` | `mdl_card_voice` | 模型音色与语言/情感/方言能力 |
| `mdl_service` | `mdl_service` | 服务驻车注册 |
| `mdl_deployment` | `mdl_deployment` | 服务与模型部署关系 |
| `meta_catalog_entry` | `mdl_parameter_catalog` | 引擎参数元数据目录 |
| `bas_voice` | `mdl_voice` | 音色库上传资源 |
| `meta_catalog_console_entry` | 删除 | 控制台参数元数据全部清理，不迁移 |

## 配置管理模块（`bas_` / `cfg_`）

| 原表 | 新表 | 说明 |
|---|---|---|
| `bas_cluster` | `bas_cluster` | 集群 |
| `bas_machine` | `bas_machine` | 机器 |
| `bas_instance` | `bas_instance` | Pipeline instance |
| `bas_user` | `bas_user` | 控制台用户 |
| `cfg_config` | `cfg_config` | 控制台运行时配置 |
| `cfg_machine_value` | `cfg_machine_value` | 机器实际参数值 |
| `cfg_machine_draft` | `cfg_machine_draft` | 机器参数草稿 |
| `cfg_agent_config_version` | `cfg_agent_config_version` | 下发配置版本快照 |
| `cfg_profile_doc` | `cfg_profile_baseline` | Profile 基线文档 |
| `cfg_template` | `cfg_model_stage_template` | 单模型单阶段参数模板 |
| `pipe_pipeline`（`is_template=true`） | `cfg_pipeline_template` | 完整 pipeline 模板 |
| `pipe_pipeline`（`is_template=false`） | `cfg_pipeline_instance` | Pipeline 实例草稿 |
| `pipe_pipeline_model` | `cfg_pipeline_template_model` | 模板模型绑定 |
| `pipe_pipeline_service` | `cfg_pipeline_template_service` | 模板服务绑定 |
| `cfg_front_setting` | 删除 | 前端全局热设置清理，不迁移 |

## 运维管理模块（`ops_`）

| 原表 | 新表 | 说明 |
|---|---|---|
| `ops_workload` | `ops_workload` | 机器工作负载 |
| `ops_instance_runtime` | `ops_instance_runtime` | 实例运行时状态 |
| `ops_instance_metric` | `ops_instance_metric` | 实例指标 |
| `ops_proxy_metric` | `ops_proxy_metric` | 代理指标 |
| `ops_allocator_lease` | `ops_allocator_lease` | 分配器租约 |
| `ops_token_metric` | `ops_token_metric` | Token 指标 |
| `ops_backend_metric` | `ops_backend_metric` | 后端指标 |
| `ops_turn_latency` | `ops_turn_latency` | 轮次延迟 |
| `ops_lb_rule` | `ops_lb_rule` | 负载均衡规则 |
| `ops_lb_affinity` | `ops_lb_affinity` | 会话亲和 |
| `ops_lb_route_log` | `ops_lb_route_log` | 路由日志 |
| `ops_machine_command` | `ops_machine_command` | 命令下发队列 |
| `ops_audit` | `ops_audit` | 操作审计 |
| `pipe_engine_snapshot` | `ops_engine_snapshot` | Agent 引擎快照 |
| `deploy_agent_sync_run` | `ops_agent_sync_run` | 配置下发同步日志 |

## 对话记录模块（`sess_`）

| 原表 | 新表 | 说明 |
|---|---|---|
| `sess_record` | `sess_record` | 会话记录 |
| `sess_message` | `sess_message` | 会话消息 |
| `sess_clip` | `sess_clip` | 会话音频片段 |
| `pipe_turn_event` | `sess_turn_event` | Pipeline 轮次事件 |
| `tool_definition` | `sess_tool_definition` | 会话工具定义 |
| `tool_calendar_event` | `sess_tool_calendar_event` | 会话工具日历事件 |
| 新增 | `sess_tool_call` | 会话工具调用记录 |

## 回调管理模块（`cb_`）

| 原表 | 新表 | 说明 |
|---|---|---|
| `cb_target` | `cb_target` | 回调目标配置 |
| `cb_delivery_log` | `cb_delivery_log` | 回调投递日志 |

## 最终表数量

原始 46 张活跃表；删除 2 张废弃表；`pipe_pipeline` 拆为 2 张表；新增 1 张会话工具调用表；最终 schema 共 47 张业务表。
