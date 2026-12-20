# 服务注册数据契约与 ServicesView 对齐实施计划（修订版）

## 一、审批重点：冗余字段/键清理清单

本版根据“原服务注册表多余无意义字段也整理出来，清理掉”的反馈，明确区分 **物理删除列、物理清理 JSON 键、保留但改变职责、新增补全字段**。获批后迁移将按此清单执行；不删除任何业务表。

### 1. `mdl_service` 字段处置

| 字段/键 | 处置 | 原因与迁移方式 |
| --- | --- | --- |
| `model_card_id` 列 | **物理删除** | 该字段与 `mdl_deployment.model_card_id` 重复；模型属于“机器 × 服务”上的部署关联，不是全局服务身份。迁移先回填/校正 `mdl_deployment`，再删除外键 `fk_mdl_service_model_card_id_mdl_card` 和该列。删除后 API 仍保留只读/关联语义的 `modelCardId` 输出，但来源改为 `mdl_deployment`。 |
| `reg_info.probeKey` 键 | **从 JSON 中物理清理** | 可由 `kind + port` 确定性派生：有端口为 `${kind}:${port}`，无端口为 `${kind}`；保存冗余键会产生口径漂移。迁移执行 `reg_info - 'probeKey'`。 |
| `reg_info.vramGb` 键 | **从 JSON 中物理清理** | 显存是 Agent 上报的运行时观测值，权威表为 `ops_workload.vram_gb`；不应放在人工注册扩展信息中双写。迁移执行 `reg_info - 'vramGb'`。 |
| `id` | 评估后保留 | 虽是代理主键，但 ORM、索引和行稳定性依赖它；外部 API 使用 `service_id`，不构成删除理由。 |
| `service_id` | 保留 | 外部业务唯一键、路由参数和 `mdl_deployment.service_id` 外键引用键。 |
| `machine_id` | 保留并修正 | 多机器关联必需；问题是 `NOT NULL DEFAULT ''` 与外键 `ON DELETE SET NULL` 语义冲突。迁移把 `''` 清洗为 `NULL`，列改为可空，移除非空默认值，外键仍为 `ON DELETE SET NULL`。 |
| `kind` | 保留 | 筛选、探测键、Agent workload 匹配、管线绑定均使用；保持最多 32 字符，允许未知新类型以兼容 Agent 扩展。 |
| `engine` | 保留 | 管线绑定、服务表单、机器关系和部署展示均使用；它是注册台账中的稳定引擎字段，不能被 `ops_workload.engine` 的运行时快照替代。 |
| `port` | 保留并修正约束 | 健康检查、probe key、workload 匹配和页面展示必需；数据库与 Pydantic 均修正为 `NULL` 或 `1–65535`，禁止 `0`。 |
| `endpoint` | 保留并增加校验 | 是人工维护的 canonical endpoint；`ops_workload.public_addr/health_path` 是运行时观测地址，二者职责不同。非空时校验为 `http/https/ws/wss` 合法 URL。 |
| `state` | 保留并增加约束 | 当前真实状态为 `registered`、`draining`；增加 DB/应用枚举约束，避免写入任意字符串。 |
| `reg_info` 列 | 保留，收敛用途 | 继续承载 `group`、`description`、`method`、`backendKey`、`settings` 等半结构化目录元数据；不再承载 `probeKey`、`vramGb` 这类可派生或运行时字段。 |
| `created_at` / `updated_at` | 保留并补 API 输出 | 审计、排序和编辑回填需要；当前后端 `_json()` 未输出，本次补上。 |
| `service_key` | **新增** | 机器本地稳定身份键，用于匹配 Agent 上报的 `service_id`、地址或 `kind:engine:port`，避免多机器场景下全局 `service_id` 碰撞。人工创建时默认等于 `service_id`，编辑态只读。 |
| `source` | **新增** | `manual` / `agent` / `seed` 来源标记，服务端写入，API 只读；用于防止 Agent 同步覆盖人工维护的 endpoint、描述等字段。 |

### 2. `mdl_deployment` 字段处置

| 字段 | 处置 | 原因与迁移方式 |
| --- | --- | --- |
| 旧唯一键 `uq_model_deployment_triple(machine_id, model_card_id, service_id)` | **删除并替换** | 同一机器同一服务切换模型时应更新同一部署关联，而不是新增身份不同的部署行。替换为 `uq_mdl_deployment_machine_service(machine_id, service_id)`。 |
| `model_card_id` | 保留但改为可空，外键改为 `ON DELETE SET NULL` | 已登记模型仍关联 `mdl_card`；Agent 上报的未知模型字符串不应因外键导致整批同步失败。未知模型先写 `model_name`。 |
| `model_name` | **新增** | 保存 Agent 上报的原始模型字符串，最长 512；当 `model_card_id` 为空时作为展示和排查依据。 |
| `created_at` / `updated_at` | **新增** | 补齐关联记录生命周期，便于同步、审计和排序。 |
| `verified_at` | 评估后保留，不删除 | 虽然完整验证结果以 `ops_machine_command` 为准，但该字段被 deployment overview、机器关系抽屉和同步服务读取/写入，作为列表展示用的最近验证缓存时间；本次明确其“派生缓存”定位，权威回执仍是命令历史。 |
| `startup_params` | 保留 | 是按“机器 × 服务”整理后的部署参数快照；与 `ops_workload.params_json` 的原始机器上报口径不同，现有模型页和部署页在使用。重复部署行合并时，被合并参数写入 `startup_params.mergedSnapshots`，不直接丢弃。 |
| `machine_id` / `service_id` / `agent_state` / `collected_at` | 保留并补索引 | 支撑部署查询、Agent 状态、最近采集和健康检查聚合。 |

### 3. 明确不复制/不新增到 `mdl_service` 的运行时字段

以下 8765 workload 字段已由 `ops_workload` 规范化承载，本次不冗余加列到服务注册表：`listen_addr`、`public_addr`、`health_path`、`health_interval_s`、`vram_gb`、`params`、`note`。服务页通过 `machine_id + port` 关联 workload 展示；关联不到时显示 `—`，不伪造数据。

## 二、仓库调研结论

### 1. `http://localhost:8765/docs#/` 的服务注册相关接口

8765 是 speech-to-speech Realtime/Agent API，不是控制台后端。直接相关能力：

- `GET /v1/agent/workloads`：返回本机 workload 清单，字段包括 `kind`、`engine`、`model`、`port`、`vram_gb`、`health_path`、`listen_addr`、`public_addr`、`health_interval_s`、`note`、`params`；约 2 秒缓存，缺失指标为 `null`。
- `POST /v1/agent/commands`：管理员令牌鉴权；公开命令包含 `health_check`，payload 至少有 `service_id`。
- `POST /v1/agent/commands/poll`：Agent 拉取并执行命令；命令领取后进入 `dispatched`，同一时刻只允许一个动作，冲突返回 409。
- `POST /v1/agent/heartbeat`：上报机器、GPU、workload、运行时参数和 token 增量。
- `POST /v1/agent/register`、`GET /v1/agent/capability`、`GET /v1/agent/deployment`：注册、能力和部署参数查询。

代码中的 Agent 执行器还兼容历史 `verify_service`、`verify_model`、`refresh_model_cards`、`refresh_model_deployments`、`pipeline_inspect`、`pipeline_validate`、`machine_diagnose`。本次前端新交互优先使用文档公开的 `health_check`，后端查询和 Agent 执行器继续兼容旧 `verify_service`，避免未升级 Agent 失效。

### 2. 控制台服务注册 CRUD 与关联接口

后端位于 `console/backend`，前缀 `/api/v1`：

- `GET /services`、`GET /services/{service_id}`、`POST /services`、`PUT /services/{service_id}`、`DELETE /services/{service_id}`。
- `GET /services/deployments`：返回部署关联、检查结果和最近采集时间。
- `GET/PUT /machines/{machine_id}/workloads`：机器运行时负载查询与覆盖。
- `POST/GET /machines/{machine_id}/commands`：健康检查/验证命令下发与历史查询。
- `POST /agent/model-deployments`：Agent 上报服务和部署快照。

权限保持不变：查询使用 `console:service:query`，新增/编辑/删除/验证使用 `console:service:write`。

### 3. 本地数据实况

- PostgreSQL：`postgresql://ai-user:admin123@localhost:5432/s2s_db`。
- 当前 Alembic 版本：`0058_metadata_dictionary_model`；代码最新为 `0059_ops_kv_probe_event`；新增迁移使用 `0060_service_registry_contract_alignment`，`down_revision = "0059_ops_kv_probe_event"`。
- `mdl_service` 42 行：机器均为 `pipeline-1`，无孤儿机器/模型，无非法端口，状态均为 `registered`；9 行有 `model_card_id`。
- `mdl_deployment` 9 行：9 条服务模型关系与部署表完全对应，模型分别为 `sensevoice-small`、`qwen3.5-4b-transformers`、`qwen3-tts-1.7b-customvoice`。
- `reg_info` 现有 key 为 `group`、`description`、`method`、`backendKey`、`settings`；本地暂未发现 `probeKey`、`vramGb`，但迁移仍清理其他环境或历史前端写入的键。
- `ops_workload` 1 行，已承载运行时 workload 数据。
- 物理约束/序列仍保留 `service_registry_pkey`、`uq_service_registry_id`、`service_registry_id_seq`、`model_deployment_id_seq` 等旧名；本次在 PostgreSQL 中规范化名称，SQLite 跳过。

### 4. 主要代码差异

- ORM：[mdl_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/mdl_service.py) 中服务模型列与部署模型列双写，`machine_id` 非空但外键 `SET NULL`，部署唯一键包含模型。
- Schema：[mdl_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/schemas/mdl_service.py) 允许端口 `0`，缺少 endpoint/state 校验和新契约字段。
- CRUD：[mdl_service_registry_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/mdl_service_registry_service.py) 直接读写将被删除的 `model_card_id`，未校验机器和 URL，未输出时间戳。
- 同步：[mdl_registry_sync_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/mdl_registry_sync_service.py) 按全局 `service_id` upsert，并强制写部署模型外键。
- 前端：[ServicesView.vue](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/ServicesView.vue) 没有删除按钮；[services.ts](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/stores/services.ts) 保存时用机器 ID 拼 endpoint，并写 `{ vramGb, probeKey }`；[ServiceFormModal.vue](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/proto/ServiceFormModal.vue) 把验证成功作为保存前置条件。

## 三、目标接口与数据规范

### 1. 服务 CRUD 响应

`ServiceRow` 调整为：

```ts
interface ServiceRow {
  serviceId: string
  serviceKey: string
  source: 'manual' | 'agent' | 'seed' | string
  machineId: string // DB NULL 在 API 中兼容输出为 ""
  kind: string
  engine: string
  port: number | null // null 或 1–65535
  endpoint: string
  state: 'registered' | 'draining' | string
  regInfo: Record<string, unknown> // 不再包含 probeKey/vramGb
  modelCardId: string | null // 只读派生；写入时解释为部署模型关联
  modelName: string | null // 最新部署的原始模型名
  createdAt: string | null
  updatedAt: string | null
}
```

`POST/PUT` 可继续接收 `modelCardId`，但后端不再写 `mdl_service.model_card_id`：

- 当 `machineId` 存在时，将该值 upsert 到 `(machine_id, service_id)` 对应的 `mdl_deployment`。
- 当 `machineId` 为空且传入非空 `modelCardId` 时返回 400，明确“模型关联必须指定机器”，避免产生无法落库的假关联。
- 清空 `modelCardId` 时将对应部署行的 `model_card_id` 置空；若有 `model_name` 则保留原始模型名字符串。
- `serviceKey` 创建时可传入，缺省等于 `serviceId`；编辑态不允许通过普通 update 修改稳定身份键。
- `source`、`createdAt`、`updatedAt` 为服务端字段，普通用户写入不生效。

### 2. 部署概览

`GET /services/deployments` 的 item 增加或明确：`serviceKey`、`source`、`modelName`、`createdAt`、`updatedAt`、`endpoint`、`port`、`kind`。检查结果同时识别 `health_check` 与 `verify_service`，成功条件为命令状态 `succeeded` 且 `result.ok is not False`。

### 3. 业务规则

- `serviceId`：必填、trim 后非空、最长 128、全局唯一；重复返回 409。
- `machineId`：可空；非空时必须存在于 `bas_machine.machine_id`，否则返回 400/404。
- `port`：可空；填写时必须为 1–65535。
- `endpoint`：可空；非空时必须是合法 `http/https/ws/wss` URL，允许 path 和查询参数。
- `state`：仅允许 `registered`、`draining`；新增状态必须同批迁移、后端枚举和 i18n。
- `kind`：必填非空，最长 32；已知类型使用前端枚举和 i18n，未知类型原样展示，不阻断 Agent 新类型。
- `regInfo`：必须是 JSON object；后端保存前删除受保护的冗余键 `probeKey`、`vramGb`，并可去除值为 `undefined` 的键。
- 删除服务：删除 `mdl_service`，数据库级联删除对应 `mdl_deployment`；`ops_machine_command` 历史无服务外键，继续保留用于审计。前端删除前必须两步确认并提示部署关联会删除、命令历史保留。
- Agent 同步：按 `(machine_id, service_key/local service_id)` 幂等匹配；人工维护的非空 `endpoint`、`reg_info.description/group/method/backendKey/settings` 不被 Agent 空值或原始快照覆盖。

## 四、计划修改的文件与模块

### 后端

- 新增 [0060_service_registry_contract_alignment.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/alembic/versions/0060_service_registry_contract_alignment.py)：数据清洗、回填、去重、列删除/新增、约束、索引、序列更名和可执行 downgrade。
- [mdl_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/mdl_service.py)：更新 ORM、约束、索引和部署唯一键。
- [comments.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/models/comments.py)：同步表/列注释，明确模型归属、来源、服务键和验证缓存语义。
- [mdl_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/schemas/mdl_service.py)：端口、URL、状态、长度和新字段校验。
- [mdl_service_registry_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/mdl_service_registry_service.py)：CRUD、机器校验、部署模型关联 upsert、派生字段和时间戳输出。
- [mdl_registry_sync_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/mdl_registry_sync_service.py)：稳定身份、未知模型 `model_name`、部署 pair 唯一、人工字段保护。
- [mdl_deployment_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/mdl_deployment_service.py)：join 服务字段，聚合 `health_check`/`verify_service`。
- [machine_relation_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/machine_relation_service.py)、[deploy_agent_sync_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/deploy_agent_sync_service.py)、[pipe_binding_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_binding_service.py)、[pipe_model_status_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/pipe_model_status_service.py)：移除对已删除 `MdlService.model_card_id` 的直接查询，改为读取部署关联或派生字段。
- [seed_service.py](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/services/seed_service.py) 与 [services.json](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/backend/app/seed_data/services.json)：JSON 中的 `modelCardId` 保留为种子输入，但只用于创建/校正 `mdl_deployment`，不再写 `mdl_service.model_card_id`；服务行写入 `source='seed'`。
- `src/speech_to_speech/agent/commands.py`：增强 `health_check`，优先匹配 workload；找不到但 payload 有合法 `endpoint/url` 时执行有界 HTTP 探测；保留 `verify_service` 兼容。
- 后端测试：补充/更新 service CRUD、部署 overview、Agent 上报幂等、未知模型、迁移、种子和管线绑定测试。

### 前端

- [services.ts](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/api/services.ts)：扩展 `ServiceRow`、`ServiceDeploymentRow`、`ServiceInput`、`ServiceCheck`；确认删除 API 类型。
- [services.ts](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/stores/services.ts)：接通 `remove()`；保存显式 endpoint 和可空端口；不再生成 `probeKey/vramGb`；验证命令切换为 `health_check` 并携带 endpoint；保存与验证解耦。
- [services.viewmodel.ts](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/services.viewmodel.ts)：修正端口校验，允许空端口和合法单位数端口；模型不再强制必填；增加 URL/JSON 校验、workload 匹配、来源标签、删除确认状态和新列格式化纯函数。
- [ServiceFormModal.vue](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/components/proto/ServiceFormModal.vue)：增加 endpoint、服务键/来源只读信息、regInfo JSON 编辑、运行时 workload 摘要；模型可选择/可清空/可输入；提供“直接保存”和“验证并保存”两个独立动作。
- [ServicesView.vue](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/ServicesView.vue)：增加 endpoint、服务键/来源、模型原始名、更新时间展示；增加删除按钮和两步确认；同步空表 colspan、权限、筛选、分页、KPI 和验证文案。
- [models.viewmodel.ts](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/views/models.viewmodel.ts)：模型部署列表改从 deployment/派生 `modelCardId` 构建，不再依赖服务表物理列。
- 中英文 i18n：[zh-CN/services.ts](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/i18n/locales/zh-CN/services.ts) 与 [en-US/services.ts](file:///d:/work/qwen-audio-agent/speech-to-speech-src/console/frontend/src/i18n/locales/en-US/services.ts) 同步新增 endpoint、serviceKey、source、modelName、删除确认、直接保存、保存并验证、workload、时间等文案。
- 测试：更新 `ServicesView.spec.ts`、`ServiceFormModal.spec.ts`、`services.spec.ts`、`services.viewmodel.spec.ts`、`models.viewmodel.spec.ts`，新增删除、直接保存、endpoint、清理 JSON 键、`health_check` payload、未知模型展示用例。

## 五、实施步骤

1. **迁移 preflight 与结构改造**
   - 新增 0060 迁移，`down_revision` 指向 0059。
   - 记录升级前 Alembic 版本、表行数（当前预期 42/9/1）和约束清单。
   - 清洗 `machine_id=''`、非法端口、空 `service_key`；清理 `reg_info.probeKey/vramGb`。
   - 回填缺失部署关联：对每个 `mdl_service.model_card_id IS NOT NULL` 且 `machine_id` 非空的服务，确保存在对应 `(machine_id, service_id)` 部署行并写入模型。
   - 若出现 `machine_id` 为空但 `model_card_id` 非空的阻断数据，迁移停止并输出服务 ID；不自动猜测机器、不静默丢模型。本地库当前无此情况。
   - 按 `(machine_id, service_id)` 合并重复部署行，保留 `collected_at/id` 最新行；合并模型和参数到 `model_name/startup_params.mergedSnapshots`，再删除旧 triple 唯一键并创建 pair 唯一键。
   - 删除 `mdl_service.model_card_id` 的外键和列；新增 `service_key/source`；增加 CHECK、外键删除规则、索引和 PostgreSQL 标准序列/约束名。
   - 本地开发库执行 `alembic upgrade head`，验证升级到 0060；downgrade 仅在临时库或测试流程验证，不对主开发库贸然回退。

2. **后端契约和消费者切换**
   - 更新 ORM、Pydantic、注释、序列化和 OpenAPI。
   - CRUD 实现 400/404/409 语义、机器存在性、URL/端口/状态校验、模型关联 upsert、时间戳和派生字段。
   - 改造 Agent 同步幂等身份、未知模型、pair 唯一和人工字段保护。
   - 切换所有后端消费者到部署关联；运行 Grep 确认应用代码中不再引用 `MdlService.model_card_id`（迁移历史文件除外）。
   - 扩展健康检查聚合和 Agent endpoint 回退探测，保持旧命令兼容。

3. **前端数据链路和页面**
   - 先改 API 类型与 store，再改 viewmodel，再改弹窗和 ServicesView。
   - 接通删除两步确认；删除成功后重新加载并修正分页越界。
   - 保存与验证解耦：直接保存始终调用 create/update；“验证并保存”先保存，再调用健康检查，验证失败不回滚已保存台账。
   - endpoint 使用表单显式值，不再用 `http://${machineId}:${port}` 拼接；从所选机器 workloads 中按 `machineId + port` 关联运行时地址、健康路径和显存。
   - 模型字段提交给后端并映射为部署关联；列表优先显示 deployment 的 `modelId/modelName`，API 派生 `modelCardId` 作为兼容回退。
   - 补齐中英文 i18n 和测试断言。

4. **验证与证据收集**
   - 后端定向测试：service CRUD、`test_service_deployments_api.py`、`test_service_deployments.py`、agent model deployments/cards、machine commands、pipeline bindings、seed service、migration/meta。
   - 前端定向测试：ServicesView、ServiceFormModal、services store/viewmodel、models viewmodel；随后运行 typecheck 和 build。
   - 数据库验证：版本为 0060；`mdl_service.model_card_id` 不存在；`probeKey/vramGb` 已清理；新列、CHECK、索引、pair 唯一键和外键规则存在；42 服务、9 部署仍可查询且模型关系无丢失。
   - CRUD 端到端：通过 FastAPI TestClient/集成测试 client 覆盖创建 → 列表/详情 → 更新 → deployments/health check → 删除；Agent 离线时健康检查允许失败，但 CRUD 必须成功。
   - Agent 上报：同一机器同一服务重复上报保持幂等；已登记和未登记模型均能落库；模型切换更新同一部署行。
   - 如修改 Agent 命令 schema，启动/访问 `http://localhost:8765/docs#/` 确认 `health_check` 的 `service_id` 与可选 `endpoint/url` 说明可见。

## 六、依赖与注意事项

- 保持现有 `/api/v1/services` URL、统一 `ok()` 响应包装、权限码和前端路由不变。
- 不 DROP 业务表，不删除 `mdl_deployment.verified_at`、`startup_params`、`reg_info` 整列或任何命令历史。
- 本计划获批即视为授权执行字段级物理清理：`ALTER TABLE mdl_service DROP COLUMN model_card_id`、`reg_info - 'probeKey' - 'vramGb'`，以及用 pair 唯一键替换 triple 唯一键。执行前仍会记录行数和受影响数据；若 preflight 发现计划外阻断数据，停止并报告，不扩大删除范围。
- 本地 8000 端口进程访问超时，不杀进程；优先使用 FastAPI TestClient/集成测试和 PostgreSQL 只读/迁移命令验证。
- 不执行 git commit、push、force-push、amend；除非用户后续明确要求。
- 若项目测试命令由 `uv` 或 `npm` 脚本定义，以对应 `pyproject.toml`、`package.json` 为准。

## 七、验证标准

1. 服务注册 CRUD、部署概览和健康检查接口通过集成测试；400/404/409 行为符合契约。
2. 本地 PostgreSQL 成功升级到 `0060_service_registry_contract_alignment`，存量 42 服务、9 部署无丢失，重复部署已合并且参数快照可追溯。
3. `mdl_service.model_card_id` 已物理删除，应用代码无残留 ORM 引用；API 的 `modelCardId` 仍可从部署关联派生，前端模型列不空白、不报错。
4. `reg_info` 中不再出现 `probeKey/vramGb`；运行时显存和地址来自 `ops_workload`。
5. ServicesView 支持查看 endpoint、服务键/来源、模型原始名、更新时间、workload 摘要，并支持有权限的删除操作；筛选、分页、KPI、权限按钮不回归。
6. 新增服务可直接保存；编辑可回填更新；删除需确认且成功后刷新；“验证并保存”调用 `health_check` 并兼容历史 `verify_service` 回执。
7. 中英文 i18n 无缺失 key；前端定向测试、typecheck/build 和后端相关 pytest 全部通过；如存在存量失败，将给出命令、失败证据及其与本次改动无关的依据。

## 八、风险与回退

- **迁移阻断**：若存在无法回填的无机器模型关系，迁移停止在 0059 之后的事务边界并输出问题服务；不自动删除。处理数据并重新运行。
- **重复部署合并风险**：去重前将被合并行的模型、`startup_params`、采集时间和 Agent 状态写入保留行的 `startup_params.mergedSnapshots`，保证可追溯。
- **删除服务模型列影响消费者**：同批修改所有后端查询和前端模型页；API 保留派生 `modelCardId` 兼容层，降低前后端发布耦合。
- **旧 Agent 不支持 `health_check` endpoint 回退**：继续下发/识别 `verify_service`，新 Agent 与旧 Agent 均可工作。
- **前端旧测试固化“先验证后保存”和 `probeKey` 行为**：同步改写测试为新契约，不通过删除断言制造假绿。
- **回退方案**：代码可通过版本控制恢复；0060 提供 downgrade 恢复旧列、旧唯一键、可空性和序列名。downgrade 若需要恢复 `mdl_service.model_card_id`，将从 `mdl_deployment` 最新关联回填；被清理的 `probeKey/vramGb` 属于可再生成/运行时数据，不承诺反向恢复具体旧值。
