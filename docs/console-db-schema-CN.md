# Console 数据库表关系图（s2s_db）

参数配置平台（`console/backend`）使用的 PostgreSQL 库 `s2s_db` 的**全量表关系图**，
一张 mermaid ER 图覆盖全部 43 张表，从父级集群表（`bas_cluster`）一路到参数层
（`cfg_*` / `pipe_*`）再到运行日志层（`ops_*` / `sess_*` / `cb_*`）。

## 1. 数据来源与口径

- 结构来源：本地 Postgres 实测导出（`pg_dump -s -d s2s_db`，2026-12-03），
  与 `console/backend/app/models/*.py` 的 SQLAlchemy 模型、`console/backend/alembic/sql/init-postgresql.sql`
  三者一致。
- 表名前缀即分层语义：`bas_` 基础实体、`cfg_` 配置与参数、`pipe_` pipeline 文档、
  `mdl_` 模型与服务、`ops_` 运维观测、`sess_` 会话记录、`cb_` 回调、`tool_` 会话工具。
- 图中保留了**全部字段**（类型 + 中文注释），字段注释取自数据库 `COMMENT ON`，
  与 `console/backend/app/models/comments.py` 同源。

## 2. 全量表关系图

```mermaid
erDiagram
    %% s2s_db（PostgreSQL）全量表关系：43 张表
    %% 实线 = 数据库真实外键约束；虚线 = 业务软关联（代码里按字段名关联，无 FK 约束）

    %% ---------- 一、集群与实例（父级） ----------
    bas_cluster["bas_cluster 集群登记表"] {
        int id PK "主键标识"
        string(64) name UK "集群名称，全局唯一"
        string(255) registry "负载均衡注册中心地址；空串表示存量 default 集群"
        string(16) policy "调度策略：least、rr 或 lat"
        string(255) note "备注说明"
        string(64) baseline_profile "集群期望值基线绑定的配置档名，机器未指定 profile 时回落"
        string(64) updated_by "最近修改人"
        timestamp created_at "创建时间（UTC）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    bas_machine["bas_machine 机器实体"] {
        int id PK "主键标识"
        string(64) machine_id UK "机器标识，全局唯一，注册 seed 的幂等键"
        string(64) cluster_id FK "所属集群名，软关联 bas_cluster.name"
        string profile "机器专用配置档名，空表示回落集群基线档"
        string(255) addr "机器地址，用于面板展示与连通性提示"
        string(16) role "机器角色：agent、gateway 或 canary"
        string(64) gpu "显卡型号描述"
        float gpu_total_gb "显存总量（GB），不可得时为空"
        string(64) version "部署版本描述，来自 agent 读取的已安装包元数据"
        string(16) state "机器状态：pending_register、ok、warn、draining 或 bad"
        string(16) registry_mode "注册方式：auto 表示自动注册，manual 表示手工建档"
        string(64) agent_version "agent 程序版本，来自最近一次心跳"
        int protocol_version "心跳协议版本号"
        json agent_caps "agent 能力清单（JSON 数组）"
        string token_hash "机器令牌哈希，明文只下发一次"
        string register_code_hash "一次性注册码哈希，注册成功后失效"
        timestamp last_seen_at "最近一次心跳时间（UTC），空表示从未注册成功"
        int gpu_util_pct "GPU 利用率（%），按 pipeline 进程所在卡采样"
        float cpu_pct "节点 CPU 使用率（%）"
        json load_avg "节点 1/5/15 分钟负载均值（JSON 数组）"
        float mem_total_gb "节点内存总量（GB）"
        float mem_used_gb "节点已用内存（GB）"
        float mem_pct "节点内存使用率（%）"
        float gpu_mem_used_gb "pipeline 所在卡已用显存（GB）"
        float gpu_mem_total_gb "pipeline 所在卡显存总量（GB）"
        float pipeline_vram_gb "pipeline 进程实际占用显存（GB）"
        string(40) collected_at "节点资源采集时间（UTC）"
        json deployment_json "部署参数快照：运行时生效参数与仓库声明参数分栏（密钥已掩码）"
        string(16) platform "平台类型：gpu、npu、amd 或 cpu；未上报时按显卡描述推断"
        string(64) driver "驱动/运行时版本描述（如 CUDA 13.0），硬件校验展示用"
        string(64) created_by "创建人"
        string(64) updated_by "最近修改人"
        timestamp created_at "创建时间（UTC）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    bas_instance["bas_instance Pipeline 实例注册表"] {
        int id PK "主键标识"
        string(64) instance_id UK "实例标识，注册 seed 的幂等键"
        string(255) base_url "实例端点地址"
        int weight "调度权重"
        int max_sessions_hint "声明容量，仅用于展示与偏差告警，不参与分配"
        json labels_json "实例标签（JSON）"
        bool enabled "是否参与调度"
        bool drain_requested "是否请求排空，控制台重启后仍保持"
        string(64) cluster_id FK "所属集群名，软关联 bas_cluster.name"
        string machine_id FK "所属机器标识，软关联 bas_machine.machine_id，空表示未绑定"
        string(64) updated_by "最近修改人"
        timestamp created_at "创建时间（UTC）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    bas_user["bas_user 控制台操作员账号"] {
        int id PK "主键标识"
        string(64) username UK "登录用户名，全局唯一"
        string(255) password_hash "口令哈希，不存明文"
        string(16) role "角色：admin 或 operator"
        bool disabled "是否禁用，禁用后不可登录"
        timestamp created_at "创建时间（UTC）"
        timestamp last_login_at "最近一次成功登录时间（UTC）"
    }

    bas_voice["bas_voice 音色上传记录"] {
        string(26) id PK "音色标识"
        string(64) name UK "音色名称，唯一"
        string(16) source "音色来源"
        string(16) backend "合成后端"
        string language "语种"
        string(16) status "音色状态，例如 draft"
        string(255) audio_relpath "参考音频相对路径"
        int audio_bytes "音频字节数"
        float audio_seconds "音频时长（秒）"
        int trim_start_ms "裁剪起点（毫秒）"
        int trim_end_ms "裁剪终点（毫秒）"
        text ref_text "参考音频对应的文本"
        text instruct "音色描述指令"
        string(255) spk_relpath "说话人特征相对路径"
        string(255) rvq_relpath "RVQ 特征相对路径"
        string(32) error_code "处理失败时的错误码"
        string(128) model_id "关联模型标识（软关联 mdl_card.model_id）"
        int retention_days "保留天数"
        string(64) created_by "上传人"
        timestamp consent_ack_at "授权确认时间（UTC）"
        timestamp created_at "创建时间（UTC）"
    }

    %% ---------- 二、参数与配置层 ----------
    cfg_config["cfg_config 控制台配置项登记表"] {
        int id PK "主键标识"
        string(128) config_key UK "配置项键，全局唯一；只允许登记在册的键"
        string(1024) value "配置项值，按字符串存，配合 value_type 解释"
        string(255) description "配置项说明"
        bool restart_required "是否需要重启控制台才生效"
        string(64) updated_by "最近修改人"
        timestamp created_at "创建时间（UTC）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    cfg_front_setting["cfg_front_setting 前台设置"] {
        int id PK "主键标识"
        string(128) config_key UK "设置项键，全局唯一；取值来自字段目录中的参数名"
        string(2048) value "设置项值，按字符串存，配合 value_type 解释"
        string(64) updated_by "最近修改人"
        timestamp updated_at "最近修改时间（UTC）"
    }

    cfg_template["cfg_template 参数模板"] {
        int id PK "主键标识"
        string(128) name UK "模板名称，全局唯一"
        string(16) effect "生效方式：runtime 对话态热更、restart 需发布并重启"
        string(16) platform "平台类型：gpu、npu、amd 或 cpu"
        string(16) status "模板状态：draft、review、published 或 archived"
        string(32) scene "绑定场景 key，推荐配置方案的固定组成部分，空表示未绑定"
        float min_vram_gb "最低显存要求（GB），硬件校验用"
        json fields_json "字段快照：键、取值、session.update 路径或 YAML 键与目录溯源"
        string(512) description "模板描述"
        string(64) created_by "创建人"
        string(64) updated_by "最近修改人"
        timestamp created_at "创建时间（UTC）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    cfg_machine_value["cfg_machine_value 机器实际生效配置"] {
        int id PK "主键标识"
        string(64) machine_id FK "所属机器标识，软关联 bas_machine.machine_id"
        string(128) param_key UK "配置项键，与机器组成唯一键"
        string(1024) actual_value "机器上报的实际值，按字符串存"
        timestamp observed_at "观测时间（UTC）"
    }

    cfg_machine_draft["cfg_machine_draft 机器级待下发草稿"] {
        int id PK "主键标识"
        string(64) machine_id FK "所属机器标识，软关联 bas_machine.machine_id"
        string(128) param_key UK "配置项键，与机器组成唯一键"
        string(1024) value "待下发的覆盖值，按字符串存"
        string(64) updated_by "最近修改人"
        timestamp updated_at "最近修改时间（UTC）"
    }

    cfg_agent_config_version["cfg_agent_config_version agent 目标配置下发快照"] {
        string(64) machine_id PK, FK "机器标识，联合主键之一"
        int config_version PK "配置版本号，联合主键之一，按机器递增"
        string(80) yaml_hash "下发全文的摘要，agent 用于比对"
        text yaml_text "下发全文快照，用于排障与回溯"
        timestamp rendered_at "渲染时间（UTC）"
    }

    %% ---------- 三、pipeline 文档层 ----------
    pipe_pipeline["pipe_pipeline pipeline 文档"] {
        int id PK "主键标识"
        string(128) name UK "pipeline 名称，全局唯一"
        string profile UK "配置档名，全局唯一；机器与集群的 profile 都指向它"
        bool is_template "是否模板行；模板行 template_id 为空"
        int template_id "派生自的模板行 id（软关联 pipe_pipeline.id）"
        string scene "场景标识"
        int schema_version "文档 schema 版本"
        int base_version "基线配置版本号"
        int revision "乐观锁版本，每次成功保存自增"
        json document "整份 pipeline 文档（JSON）"
        json patch "未提交的扁平参数补丁（JSON）"
        string description "描述"
        string(64) created_by "创建人"
        string(64) updated_by "最近修改人"
        timestamp created_at "创建时间（UTC）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    pipe_draft["pipe_draft pipeline 全文草稿"] {
        int id PK "主键标识"
        string(64) profile UK "配置档名，每档仅一份全文文档草稿"
        int base_version "草稿所基于的配置版本号"
        int revision "草稿乐观锁版本，每次成功保存自增，陈旧值拒绝覆盖"
        int schema_version "文档 schema 版本（1 或 2）"
        json document "整份 v2 pipeline 文档（JSON）"
        json patch "未提交的扁平参数补丁（JSON），由原配置草稿合并而来"
        string(64) updated_by "最近修改人"
        timestamp updated_at "最近修改时间（UTC）"
    }

    pipe_pipeline_model["pipe_pipeline_model pipeline 模型节点"] {
        int id PK "主键标识"
        int pipeline_id FK "所属 pipeline，软关联 pipe_pipeline.id"
        string(64) block_id UK "节点块标识，与 pipeline 组成唯一键"
        string(16) kind "节点类型：stt、llm 或 tts"
        string(128) backend_name "后端标识（软关联 mdl_backend.backend_name）"
        string(128) model_id FK "引用的模型卡片（软关联 mdl_card.model_id）"
        json params "节点参数（JSON）"
        json recommended "推荐参数（JSON）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    pipe_pipeline_service["pipe_pipeline_service pipeline 服务节点"] {
        int id PK "主键标识"
        int pipeline_id FK "所属 pipeline，软关联 pipe_pipeline.id"
        string(128) target UK "服务目标标识，与 pipeline 组成唯一键"
        string(128) service_id FK "引用的注册服务（软关联 mdl_service.service_id）"
        json params "节点参数（JSON）"
        json recommended "推荐参数（JSON）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    pipe_engine_snapshot["pipe_engine_snapshot 机器引擎快照"] {
        int id PK "主键标识"
        string(64) machine_id UK, FK "上报机器标识，每台一条"
        string(64) pipeline_version "pipeline 版本"
        string(40) generated_at "引擎导出快照的时间字符串"
        string(64) digest "快照内容摘要，用于心跳比对"
        json catalog "模型与后端目录快照"
        json graph "节点图与校验结果快照"
        json engine_info "能力矩阵与实例池快照"
        string(64) payload_digest "模型上报摘要，用于心跳漂移比对"
        string(16) state "模型上报状态：ok、stale 或 error"
        timestamp reported_at "最近上报时间（UTC）"
        timestamp updated_at "最近更新时间（UTC）"
    }

    %% ---------- 四、模型与服务层 ----------
    mdl_backend["mdl_backend 模型后端快照"] {
        int id PK "主键标识"
        string(128) backend_name UK "后端唯一标识，按类型与名称限定"
        string(16) kind "后端类型：stt、llm、tts 或 vad"
        string(64) config_prefix "该后端参数在配置中的命名空间前缀"
        int vram_mb "后端显存估算（MiB），不可得时为空"
        json capabilities "后端能力标签，由引擎声明"
        string(64) required_extra "可选依赖组名，为空表示无额外依赖"
        json param_schema "参数 JSON Schema，键为命名空间前缀加字段名"
        string(32) source "数据来源：首次播种或 agent 同步"
        timestamp synced_at "最近同步时间（UTC），种子行为空"
    }

    mdl_card["mdl_card 模型卡片快照"] {
        int id PK "主键标识"
        string(128) model_id UK "模型卡片唯一标识，来自 pipeline 注册表"
        string(128) name "模型展示名"
        string(16) kind "模型类型：stt、llm 或 tts"
        string(64) version "模型版本标识"
        string(128) provider "模型提供方"
        string(255) repo_id "模型仓库标识，可为空"
        string(128) backend_name FK "软关联的后端唯一标识"
        string(32) weight_format "权重格式：safetensors、gguf 或 remote 等"
        json default_load_params "默认加载参数，字段名按后端 dataclass 校验"
        float min_vram_gb "最低显存要求（GB），可为空"
        string(64) license "许可证标识，未核实为空"
        string(16) status "pipeline 报告的模型状态：available、planned 或 deprecated"
        string(2048) notes "pipeline 侧说明"
        string(16) managed_status "控制台管理状态：enabled 或 disabled，同步不覆盖"
        string(512) managed_notes "控制台管理备注，同步不覆盖"
        json service_tags "由模型类型与后端能力派生的服务标签"
        json kinds "模型支持的全部类别，可多选；默认包含主类型 kind"
        string(16) deployment "模型部署形态：local 本地权重或 cloud 云端 API"
        string(2048) model_names "云端模型可用名列表，分号分隔，取自官网模型清单"
        string(512) model_file_names "本地权重目录或文件名别名列表，分号分隔，用于对应运行中的模型"
        string(32) source "数据来源：首次播种或 agent 同步"
        timestamp synced_at "最近同步时间（UTC），种子行为空"
        timestamp created_at "创建时间（UTC）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    mdl_service["mdl_service 注册服务快照"] {
        int id PK "主键标识"
        string(128) service_id UK "服务唯一标识"
        string(64) machine_id FK "所属机器标识，软关联机器档案"
        string(32) kind "服务类型：pipeline、llm、embed、jepa 或 video"
        string(64) engine "服务引擎标识"
        int port "服务监听端口，可为空"
        string(255) endpoint "服务端点描述"
        string(16) state "注册状态"
        json reg_info "服务注册原始信息，由 agent 采集"
        string(128) model_card_id FK "关联模型卡片标识，可为空"
        timestamp created_at "创建时间（UTC）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    mdl_deployment["mdl_deployment 机器部署关联"] {
        int id PK "主键标识"
        string(64) machine_id FK "部署机器标识"
        string(128) model_card_id FK "关联模型卡片标识"
        string(128) service_id FK "关联服务标识"
        json startup_params "agent 采集的生效启动参数"
        string(16) agent_state "agent 状态：online、degraded、draining、offline 或 unregistered"
        timestamp collected_at "采集时间（UTC）"
        timestamp verified_at "最近通信验证时间（UTC）"
    }

    %% ---------- 五、运行时与运维观测 ----------
    ops_workload["ops_workload 机器负载声明"] {
        int id PK "主键标识"
        string(64) machine_id FK "所属机器标识，软关联 bas_machine.machine_id"
        string(16) kind "负载类型：pipeline、llm、video、jepa 或 embed"
        string(64) engine "推理引擎描述"
        string(512) model "负载使用的模型名"
        int port "监听端口，不可得时为空"
        string(64) listen_addr "容器内实际监听地址，不用于实例匹配"
        string(64) public_addr "对外可达地址，控制台用它反查实例归属"
        float vram_gb "显存占用（GB），pipeline 行取 nvidia-smi 实测，其余为声明值"
        string(255) health_path "健康检查路径"
        int health_interval_s "健康检查间隔（秒）"
        string(16) state "负载状态描述，空表示未探测"
        json params_json "agent 采集的 pipeline 模型与全部参数（密钥已掩码）"
        string(255) note "备注说明"
        timestamp updated_at "最近修改时间（UTC）"
    }

    ops_instance_runtime["ops_instance_runtime 实例运行时状态"] {
        int id PK "主键标识"
        string(64) instance_id UK, FK "实例标识，软关联 bas_instance.instance_id"
        string(16) status "机器级健康状态：unknown、online、degraded、offline、draining"
        int pool_size "实例池容量，不可得时为空"
        int in_use "占用中的会话槽位数，不可得时为空"
        int stuck "卡住的槽位数，不可得时为空"
        int probe_ms "探活耗时（毫秒），不可得时为空"
        json capabilities "能力指纹（JSON 数组），派生状态不落指标表"
        json capability_issues "能力探测异常原因（JSON 对象），键为能力名"
        int consecutive_failures "连续探测失败次数，达到阈值判定摘除"
        int consecutive_successes "连续探测成功次数，达到阈值判定恢复"
        string(255) last_error "最近一次探测错误摘要"
        json probe_history "最近若干次探活耗时（JSON 数组），用于分位数"
        int reserved "本实例上的占位数，预留与会话占用之和，选台时按它原子判定"
        string(64) observed_by "采集方标识，未配置时取主机名"
        timestamp observed_at "状态采集时间（UTC）"
    }

    ops_allocator_lease["ops_allocator_lease 选台占位租约"] {
        string(128) lease_key PK "租约标识，主键；控制台自生成的预留键"
        string(64) instance_id FK "实例标识，软关联 bas_instance.instance_id"
        string(16) state "租约状态：pending 表示已预留待连接，held 表示会话已建立"
        string(64) console_id "占住该槽位的控制台副本标识"
        timestamp expires_at "预留的回收时刻（UTC），会话占用为空"
        timestamp created_at "创建时间（UTC）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    ops_instance_metric["ops_instance_metric 实例状态采样"] {
        int id PK "主键标识"
        string(64) instance_id FK "实例标识，软关联 bas_instance.instance_id"
        string(16) kind "采样类型：sample 或状态跳变"
        int size "实例池容量"
        int in_use "占用中的会话槽位数"
        int free "空闲槽位数"
        int stuck "卡住的槽位数"
        string(16) status "实例状态"
        int probe_ms "探活耗时（毫秒）"
        int alloc_ok "本采样窗口内分配成功次数"
        int alloc_fail_no_instance "本窗口内无可用实例的分配失败次数"
        int alloc_fail_instance_503 "本窗口内实例返回 503 的分配失败次数"
        int evict_count "本窗口内实例摘除次数"
        int recover_count "本窗口内实例恢复次数"
        string(64) observed_by "采集方标识，未配置时取主机名"
        timestamp observed_at "采样时间（UTC）"
    }

    ops_proxy_metric["ops_proxy_metric 数据面代理采样"] {
        int id PK "主键标识"
        string(64) instance_id FK "实例标识，软关联 bas_instance.instance_id"
        string(32) service "服务名，例如 asr、tts、voiceprint、emotion、realtime"
        int ok "本采样窗口内代理成功次数"
        int fail_count "本采样窗口内代理失败次数"
        string(64) fail_reason "失败原因，空表示本窗口无失败"
        int duration_ms "本窗口内平均耗时（毫秒）"
        string(64) observed_by "采集方标识，未配置时取主机名"
        timestamp observed_at "采样时间（UTC）"
    }

    ops_backend_metric["ops_backend_metric 后端接口调用增量"] {
        int id PK "主键标识"
        string(64) machine_id FK "所属机器标识，软关联 bas_machine.machine_id"
        string(16) kind "负载类型：stt、llm 或 tts"
        string(64) engine "上报时的后端引擎快照，旧版上报可为空"
        string(128) model "上报时的模型名快照，旧版上报可为空"
        int calls "本窗口调用次数增量"
        int errors "本窗口错误次数增量"
        int latency_ms_sum "本窗口调用时延总和（毫秒），均值由查询端推导"
        int window_s "统计窗口长度（秒）"
        string(64) reported_by "上报方标识，通常为 agent"
        timestamp observed_at "窗口起点时间（UTC）"
    }

    ops_token_metric["ops_token_metric token 增量时序"] {
        int id PK "主键标识"
        string(64) machine_id FK "所属机器标识，软关联 bas_machine.machine_id"
        int workload_id FK "所属负载标识，软关联 ops_workload.id"
        int input_tokens "本窗口输入 token 增量"
        int output_tokens "本窗口输出 token 增量"
        int responses "本窗口响应次数增量"
        float audio_duration_s "本窗口音频时长（秒），不可得时为空"
        int window_s "统计窗口长度（秒）"
        string(64) reported_by "上报方标识，通常为 agent"
        timestamp observed_at "窗口起点时间（UTC）"
    }

    ops_turn_latency["ops_turn_latency 单轮语音延迟索引"] {
        string(96) response_key PK "响应标识，联合主键之一"
        int turn_revision PK "轮次修订号，联合主键之一"
        string turn_id "对话轮次标识"
        string(16) source "日志来源"
        string(16) status "本轮状态"
        string smart_status "Smart Turn 判定状态"
        int e2e_ms "端到端延迟（毫秒）"
        int stt_ms "语音识别耗时（毫秒）"
        int llm_ms "语言模型耗时（毫秒）"
        int tts_ttfa_ms "语音合成首包耗时（毫秒）"
        int vad_decision_ms "VAD 判停耗时（毫秒）"
        int hold_ms "保持等待耗时（毫秒）"
        float audio_duration_s "本轮音频时长（秒），合成实时率的分子，缺键时为空"
        string machine_id FK "采集机器标识，软关联 bas_machine.machine_id，空表示控制台本机"
        string instance_id FK "采集实例标识，软关联 bas_instance.instance_id"
        int raw_offset "原始日志偏移量，重建时用于定位；agent 上报行恒为 0"
        timestamp logged_at "日志写入时间（UTC）"
        timestamp ingested_at "入库时间（UTC）"
    }

    ops_lb_rule["ops_lb_rule 负载均衡路由规则"] {
        int id PK "主键标识"
        string(64) name UK "规则名，全局唯一"
        int priority "优先级，数值小者先评估"
        string(16) match_type "匹配类型：user_signed、tenant_tag、header 或 default"
        string(255) match_value "匹配值，default 类型为空"
        string(16) target_kind "目标类型：instance、machine 或 strategy"
        string(255) target_value "目标值，按目标类型解释"
        int share_pct "分流百分比，非分流规则为空"
        int sticky_ttl_s "粘性保持时长（秒），非粘性规则为空"
        bool enabled "是否启用，停用后不参与评估"
        string(64) updated_by "最近修改人"
        timestamp created_at "创建时间（UTC）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    ops_lb_affinity["ops_lb_affinity 会话亲和记录"] {
        string(128) affinity_key PK "会话派生键，主键"
        string machine_id FK "粘住的机器标识，软关联 bas_machine.machine_id"
        string instance_id FK "粘住的实例标识，软关联 bas_instance.instance_id"
        int rule_id FK "产生该亲和的规则标识"
        timestamp expires_at "过期时间（UTC），过期后不再粘住"
        timestamp created_at "创建时间（UTC）"
    }

    ops_lb_route_log["ops_lb_route_log 路由决策记账"] {
        int id PK "主键标识"
        timestamp at "决策时间（UTC）"
        string(128) session_key "会话派生键"
        int rule_id FK "命中的规则标识，未命中为空"
        bool matched "是否命中规则"
        string instance_id FK "最终选中的实例标识"
        bool sticky_hit "是否由粘性亲和直接命中"
        bool is_canary "是否命中灰度目标"
        int input_tokens "本轮输入 token 数"
        int output_tokens "本轮输出 token 数"
    }

    ops_machine_command["ops_machine_command 机器命令队列"] {
        int id PK "主键标识"
        string(64) command_id UK "命令全局标识，供 agent 回执关联"
        string(64) machine_id FK "目标机器标识，软关联 bas_machine.machine_id"
        string(32) kind "命令类型白名单：排空、恢复、重启、拉起、健康检查"
        json payload "命令参数，健康检查带服务标识"
        string(16) status "命令状态：待领取、已下发、成功、失败、已超时"
        json result "agent 回执的真实执行或探测结果，无结果时为空"
        string(512) error "回执错误信息，成功时为空"
        timestamp expires_at "命令超时时间（UTC），到期后不再被领取"
        timestamp dispatched_at "agent 领取时间（UTC）"
        timestamp finished_at "命令终态时间（UTC）"
        timestamp created_at "创建时间（UTC）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    deploy_agent_sync_run["deploy_agent_sync_run agent 同步批次"] {
        int id PK "主键标识"
        string(64) machine_id FK "目标机器标识"
        string(16) status "同步结果状态"
        string(64) actor "发起人"
        json summary "同步摘要"
        json associations "关联关系变更"
        json missing "缺失项"
        json degraded "降级项"
        json errors "错误明细"
        timestamp started_at "开始时间（UTC）"
        timestamp finished_at "结束时间（UTC）"
        timestamp created_at "创建时间（UTC）"
    }

    %% ---------- 六、会话与日志层 ----------
    sess_record["sess_record 会话记录"] {
        int id PK "主键标识"
        string user_id FK "保存人用户名（软关联 bas_user.username）"
        string instance_id FK "路由到的 pipeline 实例标识"
        string(200) title "会话标题，可改，空时落默认名"
        string(500) note "备注，可改"
        string(128) pipeline_session_id "pipeline 侧会话 ID（WS grant），深链回跳用"
        string(100) node "机器 / 容器节点名"
        string(16) state "结束状态：done 正常、failed 异常"
        int turns "助手轮数（有文本的助手消息数）"
        int duration_ms "通话时长（毫秒，前端墙钟差）"
        int ttfa_ms "首次出音延迟（毫秒），取首个助手轮的 tts_ttfa_s"
        timestamp created_at "创建时间（UTC）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    sess_message["sess_message 会话消息行"] {
        int id PK "主键标识"
        int session_id FK "所属会话记录 id，外键级联删除"
        int ordinal "通话内顺序号，从 0 起"
        string(16) role "角色：user、assistant 或 tool"
        string(16) type "内容形态：text 或 audio（带原音转写）"
        text content "消息文本（转写或编辑后的内容）"
        bool interrupted "是否被用户插话打断（助手条目）"
        string(16) status "识别/合成结果：ok 或 fail（用户行=STT，助手行=TTS）"
        int duration_ms "该条语音时长（毫秒），无音频来源时为 0"
        timestamp created_at "创建时间（UTC）"
    }

    sess_clip["sess_clip 会话音频片段"] {
        int id PK "主键标识"
        int session_id FK "所属会话记录 id，外键级联删除"
        int message_ordinal "对应消息行的全局行序（sess_message.ordinal）"
        string(16) role "角色：user 或 assistant"
        string(128) item_ref "前端 turn 标识（itemId / responseId），仅作对账展示"
        string(64) mime "音频 MIME 类型，当前固定 audio/wav"
        int sample_rate "采样率（Hz），上行 24000"
        int duration_ms "音频时长（毫秒）"
        int size_bytes "音频字节数"
        bytes data "音频字节（WAV）"
        timestamp created_at "创建时间（UTC）"
    }

    pipe_turn_event["pipe_turn_event pipeline 轮次事件索引"] {
        int id PK "主键标识"
        string(64) instance_id "实例标识（软关联 bas_instance.instance_id）"
        string(96) conn_id "连接标识"
        int unit "机器单元编号，可为空"
        bigint seq "连接内事件序号"
        bigint ts_mono_ms "单调时钟毫秒时间戳，可为空"
        bigint ts_wall_ms "墙上时钟毫秒时间戳，可为空"
        string turn_id "对话轮次标识，可为空"
        int rev "事件修订号，可为空"
        string node_id "事件所属节点标识，可为空"
        string response_key "响应标识，可为空"
        string(48) kind "事件类型"
        string reason "事件原因，可为空"
        json detail "事件明细 JSON，可为空"
        timestamp ingested_at "入库时间（UTC）"
    }

    ops_audit["ops_audit 操作审计日志"] {
        int id PK "主键标识"
        timestamp at "事件发生时间（UTC）"
        string(64) actor "操作人用户名"
        string(16) role "操作发生时的角色"
        string(32) action "动作代码，点分前缀表示分类"
        string(64) profile "关联的配置档名或对象标识"
        json fields "变更字段名列表，只存字段名不存值"
        string(8) result "结果：ok 或 error"
        string(48) error_code "失败时的机器可读错误码"
        float duration_s "操作耗时（秒）"
        string(64) request_id "请求追踪标识"
    }

    cb_target["cb_target 回调目标配置"] {
        int id PK "主键标识"
        string(128) name UK "目标名称，全局唯一"
        string(16) target_type "协议类型：java 或 python"
        string(512) base_url "目标地址；java 取服务根地址，python 取完整回调地址"
        string(16) auth_type "鉴权方式：none、bearer 或 header_token"
        string(128) auth_header_name "header_token 鉴权的请求头名，bearer 与 none 时为空"
        string(512) auth_token "鉴权凭据，接口返回时脱敏"
        json extra_headers "附加请求头（JSON 对象）"
        int timeout_ms "单次请求超时（毫秒）"
        int retry_max_attempts "最大尝试次数"
        int retry_backoff_ms "首次重试退避（毫秒），按指数递增"
        json events "订阅的事件类型清单（JSON 数组）"
        json filters "可选过滤器：说话人与最小文本长度（JSON 对象）"
        bool enabled "是否启用，停用后不投递"
        string(64) updated_by "最近修改人"
        timestamp created_at "创建时间（UTC）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    cb_delivery_log["cb_delivery_log 回调投递日志"] {
        int id PK "主键标识"
        int target_id FK "目标标识，软关联 cb_target.id，目标删除后为空"
        string(32) event_type "投递的事件类型"
        string(1024) request_url "实际请求地址"
        text request_payload "请求体快照，截断存储且凭据已脱敏"
        int attempt "第几次尝试，从 1 起"
        int http_status "响应状态码，网络异常时为空"
        text response_snippet "响应体摘要，截断存储"
        int duration_ms "本次尝试耗时（毫秒）"
        string(16) status "尝试结果：success、retrying 或 failed"
        string(1024) error "失败原因摘要，成功时为空"
        timestamp triggered_at "投递触发时间（UTC）"
    }

    %% ---------- 七、会话工具 ----------
    tool_definition["tool_definition 会话工具注册表"] {
        string(64) id PK "工具稳定标识，对话页与语音工具声明按此引用"
        string(128) name UK "工具名称，全局唯一"
        string(32) type "工具类型：联网搜索、日历、天气、知识库或自定义 HTTP"
        string(512) description "工具描述，作为模型选择工具时的提示"
        string(512) endpoint "自定义 HTTP 工具的接口地址"
        string(8) method "自定义 HTTP 工具的请求方法"
        string(16) scope "作用域：全局、会话或租户"
        bool enabled "是否启用"
        bool builtin "是否内置工具，内置工具对所有登录用户可见"
        string owner "自定义工具的拥有者用户名，内置工具为空"
        json params "参数声明数组，元素包含名称、类型与是否必填"
        json config "执行期配置，例如搜索 provider 优先级"
        string(64) created_by "创建人用户名"
        string(64) updated_by "最近修改人用户名"
        timestamp created_at "创建时间（UTC）"
        timestamp updated_at "最近修改时间（UTC）"
    }

    tool_calendar_event["tool_calendar_event 日历工具本地事件库"] {
        int id PK "主键标识"
        string(64) owner "事件拥有者用户名，按此隔离"
        string(256) title "事件标题"
        string(32) start_at "开始时间，采用调用方传入的字符串"
        string(32) end_at "结束时间，采用调用方传入的字符串"
        string(1024) description "事件说明"
        timestamp created_at "创建时间（UTC）"
    }

    alembic_version["alembic_version 迁移版本簿记"] {
        string(32) version_num PK "当前 Alembic 版本"
    }

    %% ================= 关系（实线 = 数据库外键） =================
    bas_cluster ||--o{ bas_machine : "包含机器"
    bas_cluster ||--o{ bas_instance : "包含实例"
    bas_machine ||--o{ bas_instance : "承载实例"

    bas_machine ||--o{ cfg_machine_value : "上报生效配置"
    bas_machine ||--o{ cfg_machine_draft : "持有待下发草稿"
    bas_machine ||--o{ cfg_agent_config_version : "保留下发快照"
    bas_machine ||--o{ deploy_agent_sync_run : "记录同步批次"
    bas_machine ||--o{ pipe_engine_snapshot : "上报引擎快照"
    bas_machine ||--o{ ops_workload : "声明负载"
    bas_machine ||--o{ ops_backend_metric : "上报后端指标"
    bas_machine ||--o{ ops_token_metric : "上报 token 指标"
    bas_machine ||--o{ ops_machine_command : "接收命令"
    bas_machine ||--o{ mdl_service : "运行服务"
    bas_machine ||--o{ mdl_deployment : "承载部署"
    bas_machine ||--o{ ops_lb_affinity : "被会话粘住"
    bas_machine ||--o{ ops_turn_latency : "采集轮次延迟"

    bas_instance ||--o{ ops_instance_runtime : "维护运行时状态"
    bas_instance ||--o{ ops_instance_metric : "采样实例指标"
    bas_instance ||--o{ ops_proxy_metric : "采样代理指标"
    bas_instance ||--o{ ops_allocator_lease : "占用槽位租约"
    bas_instance ||--o{ ops_lb_affinity : "被会话粘住"
    bas_instance ||--o{ ops_lb_route_log : "被路由选中"
    bas_instance ||--o{ ops_turn_latency : "采集轮次延迟"
    bas_instance ||--o{ sess_record : "承载通话会话"

    bas_user ||--o{ sess_record : "发起并保存会话"

    sess_record ||--o{ sess_message : "包含消息行"
    sess_record ||--o{ sess_clip : "包含音频片段"

    mdl_backend ||--o{ mdl_card : "承载模型卡片"
    mdl_card ||--o{ mdl_service : "被服务引用"
    mdl_card ||--o{ mdl_deployment : "被部署引用"
    mdl_service ||--o{ mdl_deployment : "被部署引用"
    mdl_card ||--o{ pipe_pipeline_model : "被 pipeline 节点引用"
    mdl_service ||--o{ pipe_pipeline_service : "被 pipeline 节点引用"

    pipe_pipeline ||--o{ pipe_pipeline_model : "包含模型节点"
    pipe_pipeline ||--o{ pipe_pipeline_service : "包含服务节点"

    ops_lb_rule ||--o{ ops_lb_affinity : "产生会话亲和"
    ops_lb_rule ||--o{ ops_lb_route_log : "记录命中决策"
    ops_workload ||--o{ ops_token_metric : "产生 token 指标"
    cb_target ||--o{ cb_delivery_log : "产生投递日志"

    %% ================= 关系（虚线 = 业务软关联，无 FK 约束） =================
    bas_cluster ||..o{ pipe_pipeline : "基线绑定配置档 baseline_profile"
    bas_machine ||..o{ pipe_pipeline : "绑定配置档 profile"
    pipe_draft ||..|| pipe_pipeline : "同配置档的全文草稿"
    pipe_pipeline ||..o{ pipe_pipeline : "派生自模板行 template_id"
    ops_audit ||..o{ pipe_pipeline : "记录配置档操作"
    ops_audit ||..o{ bas_user : "以用户名记账 actor"
    pipe_pipeline_model ||..o{ mdl_backend : "后端命名空间 backend_name"
    pipe_engine_snapshot ||..o{ mdl_backend : "上报后端与模型目录"
    pipe_turn_event ||..o{ bas_instance : "归属实例 instance_id"
    bas_voice ||..o{ mdl_card : "关联模型 model_id"
    ops_workload ||..o{ bas_instance : "按对外地址反查实例归属"
    ops_lb_rule ||..o{ bas_instance : "target_kind=instance 时指向"
    ops_lb_rule ||..o{ bas_machine : "target_kind=machine 时指向"
    cfg_machine_value ||..o{ cfg_config : "param_key 命中配置项键"
    cfg_machine_draft ||..o{ cfg_config : "param_key 命中配置项键"
    cfg_front_setting ||..o{ cfg_config : "共享参数键命名空间"
    bas_user ||..o{ tool_definition : "拥有自定义工具 owner"
    bas_user ||..o{ tool_calendar_event : "拥有日程 owner"
```

## 3. 图例

| 记号 | 含义 |
|---|---|
| 实线 `--` | 数据库里真实存在的外键约束（`pg_constraint` 中 `contype='f'`） |
| 虚线 `..` | 业务软关联：代码按字段名关联，数据库未建外键（如 `profile`、`template_id`、`model_id`、`owner`） |
| `PK` | 主键（联合主键的每一列都标 `PK`） |
| `FK` | 外键列 |
| `UK` | 唯一键（联合唯一键的每一列都标 `UK`，如 `cfg_machine_value(machine_id, param_key)`） |
| `string(n)` / `int` / `float` / `bool` / `json` / `bytes` / `timestamp` | PostgreSQL 类型归一：`character varying(n)` / `integer` / `double precision` / `boolean` / `json` / `bytea` / `timestamptz` |

## 4. 从集群到参数、再到日志的主链路

1. **集群层**：`bas_cluster`（集群名 + 负载均衡注册中心 + 调度策略 + 基线配置档）
   → `bas_machine`（agent 注册、心跳、GPU/CPU 采样）→ `bas_instance`（pipeline 端点、权重、槽位声明）。
2. **参数层**：
   - 全局配置：`cfg_config`（控制台配置项，库优先于环境变量）、`cfg_front_setting`（前台热更设置，全局一份）。
   - 配置档正文：`pipe_pipeline`（配置档 profile 的唯一落点，`pipe_draft` 为同档全文草稿）→
     `pipe_pipeline_model` / `pipe_pipeline_service`（节点级绑定）→ `mdl_card` / `mdl_service` → `mdl_backend`。
   - 机器级参数：`cfg_machine_value`（实际生效值，漂移比对）、`cfg_machine_draft`（待下发覆盖）、
     `cfg_agent_config_version`（下发全文快照，按机器保留最近 N 版）。
   - 模板：`cfg_template`（runtime 热更 / restart 发布两类）。
3. **运行与观测层**：`ops_workload`（负载声明）、`ops_instance_runtime`（健康五态 + 占位原子判定）、
   `ops_allocator_lease`（槽位租约）、`ops_instance_metric` / `ops_proxy_metric` / `ops_backend_metric` /
   `ops_token_metric`（窗口增量指标）、`ops_turn_latency`（单轮 e2e/stt/llm/ttfa 原始毫秒）、
   `ops_lb_rule` → `ops_lb_affinity` / `ops_lb_route_log`（选台与命中记账）、
   `ops_machine_command` + `deploy_agent_sync_run`（下发与同步批次）。
4. **会话与日志层**：`sess_record` → `sess_message` / `sess_clip`（转写与音频）、
   `pipe_turn_event`（pipeline 侧轮次事件）、`ops_audit`（操作审计，只存字段名）、
   `cb_target` → `cb_delivery_log`（回调投递日志）。

## 5. 维护方式

结构变更后（新增/改名列）重新导出并刷新本图：

```bash
docker exec postgres pg_dump -U postgres -s -d s2s_db > state/s2s_db_schema.sql
# 列与注释
docker exec postgres psql -U postgres -d s2s_db -A -F"|" -c "
select c.relname, a.attname, format_type(a.atttypid,a.atttypmod),
       case when a.attnotnull then 'NN' else '' end,
       coalesce(col_description(a.attrelid,a.attnum),'')
from pg_attribute a
join pg_class c on c.oid=a.attrelid
join pg_namespace n on n.oid=c.relnamespace
where n.nspname='public' and a.attnum>0 and not a.attisdropped and c.relkind='r'
order by c.relname, a.attnum;"
# 外键 / 主键 / 唯一约束
docker exec postgres psql -U postgres -d s2s_db -A -F"|" -c "
select conrelid::regclass::text, conname, pg_get_constraintdef(oid)
from pg_constraint where contype in ('f','p','u') order by 1,2;"
```

权威 DDL 副本：`console/backend/alembic/sql/init-postgresql.sql`（含 `COMMENT ON`），
模型定义：`console/backend/app/models/*.py`。
