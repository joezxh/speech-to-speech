# 管线管理（Pipeline Management）模块改造设计

日期：2026-12-01
状态：待批准
范围：console 前端（`console/frontend`）+ console 后端（`console/backend`）

## 1. 意图与动机

把现有面向技术编辑的"管线编辑器"（`/console/pipeline`，`PipelineView.vue`）升级为用户可理解的"管线管理"入口，补齐四条链路：

1. 模块更名（管线编辑器 → 管线管理），zh-CN / en-US 双语同步；
2. pipeline 模板管理（当前系统**没有** pipeline 模板概念，只有参数模板 `cfg_template`）；
3. 模板与机器节点（machine/instance）的关联展示；
4. 从机器配置进入管线编辑、并经既有 Agent 命令通道把配置下发到指定机器。

不改变 PipelineSpec 文档语义、草稿/校验/发布/引擎快照/Agent 命令等底层能力。

## 2. 目标 / 非目标 / 反目标

**目标**
- 用户从侧栏"管线管理"进入，能看模板列表、看机器↔管线关联、从任一入口进入编辑器并恢复上下文、完成参数下发。
- 所有用户可见文案 zh-CN / en-US 成对更新。
- 最小侵入：复用既有草稿 CAS、三级降级校验、machine_command 队列与回执、agent config pull。

**非目标**
- 不做机器↔管线的强绑定表（方案 B）；不做模板→机器的逐机管线文档渲染。
- 不新增 console→引擎直连路径。
- 不改引擎侧 PipelineSpec / validate / catalog。

**反目标（做了即失败）**
- 模板删除静默成功导致已发布配置失去来源。
- 运行态不可用时伪装成正常状态（必须显式标"未知/离线/降级/漂移"）。
- 模板管理与机器实例编辑混成一套不可追踪的操作。

## 3. 约束（来自现状勘察）

- 管线文档是 **profile 维度**：`pipe_draft` 每 profile 一行；发布走 `publish_flow_service.publish_document` → 写 `config/<profile>.yaml` + restart_runner + 失败回滚。机器经 `机器.profile → 集群.baseline_profile → prod` 三级回落关联管线（`agent_config_service.pull`）。
- 逐机下发已有真实通道：参数级 `cfg_machine_draft` + `POST /machines/{id}/deploy` / `agent-sync`（回执表 deploy_agent_sync_run）；命令级 `machine_command`（`config_restart`/`sessions_update` 等，状态机 pending→dispatched→succeeded/failed，`command_waiter` 等回执）。
- 机器当前管线快照：agent 心跳上报 `pipe_engine_snapshot`（machine 唯一行，含 catalog/graph/engine_info/digest/pipeline_version），漂移自动触发 `pipeline_inspect`。
- 校验三级降级：engine（`/internal/validate`）→ runtime（进程内 `introspection.validate_yaml`，SUPPORTED_SCHEMA=(1,2)）→ structural。模板保存时引擎可能不可达，必须接受降级模式并在 UI 标注校验级别。
- 已有 R4 参数补丁草稿（`/pipeline/draft/merge-param`，读 `getDraft` from `@/api/profiles`）。
- 前端有 pinia（auth 等 store），但 PipelineView 用本地 ref 管理编辑状态；i18n 按域分文件（`src/i18n/locales/{zh-CN,en-US}/*.ts`），`i18n.spec.ts` 做键完整性校验。

## 4. 方案取舍

- **方案 A'（选定，2026-12-01 用户拍板修订）**：**统一管线表** `pipe_pipeline`——模板与非模板管线同表，字段含 `is_template`（默认否）与 `template_id`（可空，来源模板）。机器直接关联的管线（经 profile 回落链命中的非模板行）天然不是模板；非模板管线可"另存为模板"；模板与非模板管线都进入同一编辑页。关联展示全部**推导**（profile 回落链 + spec_hash 同形对比）；"下发到指定机器"分两层——参数级走既有机器草稿+deploy 回执链路，管线文档级走"非模板行发布"，确认弹窗列出受影响机器。
- 方案 B（机器显式绑定模板、逐机渲染管线文档）：语义最贴合但 agent 拉取、发布流、快照对比都要改，规则与 profile 回落并存复杂，放弃。
- 过渡方案（独立 `pipe_template` 表 + `pipe_draft` 不动，"是否模板"做展示层推导）：被统一管线表方案取代——用户要求"是否模板/模板id"是管线表的落库字段，且统一表让"另存为模板/双入口进编辑"链路更直；迁移范围可控（`pipe_draft` 每 profile 仅一行，数据量极小），既有草稿端点改为内部适配新表、对外契约不变。
- 方案 C（模板只做快照库、无下发）：不满足需求五，放弃。

**已拍板的口径**：模板"是否被机器引用"是**推导值**（经 profile 回落链计算），不是强绑定。

## 5. 详细设计

### 5.1 命名迁移（需求一）

| 位置 | 现值 | 新值 |
|---|---|---|
| `zh-CN/pipeline.ts` `title` | 管线编辑器 | 管线编辑（编辑页标题，见 5.2） |
| `zh-CN/nav.ts` `pipeline` | 管线编辑器 | 管线管理 |
| `en-US/pipeline.ts` `title` | Pipeline Editor | Pipeline Editor（编辑页保留英文能力名，见 5.2） |
| `en-US/nav.ts` `pipeline` | Pipeline Editor | Pipeline Management |

- 全量审计两语言 locale 中含"编辑器 / Editor"字样的 pipeline 相关 key，成对更新；`i18n.spec.ts` 保证键对齐。
- **技术标识全部保留不改**：路由 `name:'pipeline'`、路径 `/console/pipeline`、组件名 `PipelineView.vue`、API 模块 `pipeline.ts`、后端 router 前缀。旧直达链接不断裂，无兼容别名。
- 命名分层口径："管线管理"= 用户入口/模块名；"管线编辑 / Pipeline Editor" = 底层编辑能力名，仅出现在编辑页内。

### 5.2 页面结构（新增/修改区块）

**新增 `PipelineManageView.vue`（路由 `/console/pipelines`，name `pipeline-manage`，navGroup ops，navKey `nav.pipeline`，navOrder 22）**——侧栏"管线管理"落地页，两个 Tab：

- **Tab 1 管线**：每行 = `pipe_pipeline` 一条非模板行（每 profile 一行，迁移后即原 pipe_draft 内容），列：名称/profile 名、当前发布版本（cfg_version 最新 published）、schema_version、草稿状态（revision）、节点数/主干摘要、关联机器数（推导：按回落链解析到该 profile 的机器）、最近发布时间、操作（进入编辑 / 另存为模板）。点击行 → `/console/pipeline?pipeline_id=X&profile=...`。
- **Tab 2 模板**：模板行列表（见 5.3），点击行同样进入编辑页（`pipeline_id`）。

**既有 `PipelineView.vue`（`/console/pipeline`）保持为编辑页**，不再出现在侧栏（从管理页/机器页进入）；顶栏标题改"管线编辑"；面包屑"管线管理 / 管线编辑"。新增能力：
- 支持 query `machine_id`、`template_id`、`sel`、`revision`（见 5.5），全部进 URL，刷新/后退可恢复；
- `sel` 自动定位并打开对应 NodeInspector；
- 顶栏新增"下发到机器…"入口（有 `machine_id` 或从机器页进入时高亮）。

**`InstancesView.vue`（机器管理）**：新增"管线"列/展开区（见 5.4），并提供"编辑管线"跳转。

### 5.3 统一管线表与模板管理（需求二）

**数据模型：新表 `pipe_pipeline`（统一管线表，新迁移，编号顺延现有 migrations）**：

- 列：`id`、`name`(unique)、`description`、`is_template`(bool, **默认 false**)、`template_id`(nullable，来源模板行 id)、`profile`(nullable，**非模板行必填且同 profile 唯一**，模板行恒为空)、`schema_version`、`document`(JSON，v1/v2 全量文档)、`base_version`(草稿 CAS 用，非模板行沿用 pipe_draft 语义)、`revision`(每次保存 +1)、`created_by`、`created_at`、`updated_at`。
- **迁移**：建表后从 `pipe_draft` 回填——每 profile 一行 → `is_template=false`、`profile` 填充、`name` 初始化为 profile 名、`base_version/revision/document` 原样搬入；`pipe_draft` 表保留不再读写（防回滚），草稿读写全部切换到 `pipe_pipeline`。
- 不变式：`is_template=false` 的行绑定 profile，是机器经回落链直接关联的管线（**机器直接关联的都不是模板**，由 profile 行天然保证）；`is_template=true` 的行不绑定 profile，仅作为配置来源。

**端点**（**新挂权限码**——`core/permissions.py` 规定新模块一律挂权限码，现有 pipeline 路由只有角色门控不适用）：

- 既有草稿端点改为内部适配新表、**对外契约不变**：`GET/PUT /pipeline/{profile}/draft`、`draft/discard`、`draft/merge-param` 全部改查 `pipe_pipeline` 中该 profile 的非模板行（CAS 语义、409 行为原样保留）。
- 模板端点（前缀 `/api/v1/pipeline/templates`，操作对象为 `pipe_pipeline` 中 `is_template=true` 的行）：
  - `console:pipeline-template:query`（admin+operator，对齐 `cfg_template` 的查询口径）→ GET 列表/详情
  - `console:pipeline-template:write`（仅 admin）→ POST / PUT / DELETE / validate / apply-draft
  - 前端 `utils/permissions.ts` 镜像同步加码。
  - `GET /templates`（列表 + 每条 usage 摘要）
  - `GET /templates/{id}`（详情含 document）
  - `POST /templates`（name 必填、唯一性冲突返回结构化 409）
  - `PUT /templates/{id}`（revision CAS 409）
  - `DELETE /templates/{id}`（**引用守卫，从严口径**：存在任何状态（live / publishing / 失败 / rolled_back）的 `cfg_version.source_template_id == id` 即拒绝删除，返回引用详情与指引——保证已发布配置永远可溯源到模板；零引用才可删。非模板行不提供删除——它们是线上 profile 的草稿本体，丢弃走既有 `draft/discard`）
  - `POST /templates:validate`（body=document；**保存时服务端必校验**，复用 `pipe_validate_service` 三级降级，响应带 `mode`。**校验上下文**：模板行无 profile，用默认 profile（prod）作 environ 上下文；响应标注校验所用 profile——engine 档通过只对该 profile 环境有 advisory 意义，UI 文案注明）
  - **`POST /pipeline/pipelines/{id}/save-as-template`**（"另存为模板"，需求口径核心动作）：把任意**非模板行**的 document 复制生成 `is_template=true` 的新行（`template_id` 置空、`profile` 置空、name 必填且唯一冲突 409、revision 从 1 起）；响应返回新模板 id 并跳转模板编辑。
  - **`POST /pipeline/templates/{id}/apply-draft`**（"用作草稿"）：模板行 document 写入目标 profile 的非模板行（覆盖确认后），并回填该行 `template_id` → 此后该 profile 的发布即携带模板来源。
  - **v1 文档可入模板**：`document` 允许存 v1（schema_version 如实记录 1 或 2）；apply-draft 到 schema 不同的 profile 时不原样写入，引导走既有 `upgrade/preview`（确认后 lift v1→v2 再进草稿）。
- `cfg_version` 加列 `source_pipeline_id`（nullable，本次发布来自的非模板行）、`source_template_id`（nullable，冗余记录该行的 template_id，便于直接溯源）与 `spec_hash`（nullable，发布时对 `yaml.safe_load(yaml_text)` 算 canonical-JSON sha256，与引擎 introspection 同算法，用于 5.4 的 drift 对比）。发布时 `publish_document` 从非模板行读取并透传上述字段。
- usage 摘要（推导）：模板被哪些 cfg_version 引用（经非模板行的 template_id 反查）→ 这些版本属于哪些 profile → 经回落链反推机器集合；返回 `referenced_versions`、`profiles`、`machine_count`、`last_published_at`。

**前端（`PipelineManageView`）**：

- Tab 1 管线：`pipe_pipeline` 中非模板行（每 profile 一行），列与操作见 5.2；行操作含"**另存为模板**"。
- Tab 2 模板：模板行列表，列：名称、描述、schema_version、节点数/主干摘要、引用状态（未被引用 / N 个版本·M 台机器）、创建/更新时间、最近发布。
- 新增/修改模板：模板编辑抽屉——document JSON 编辑器 + 载入既有管线按钮，保存前调 validate，失败展示字段级/节点级 diagnostics（复用 `DiagnosticsDrawer` 的数据结构）；降级 mode 显式标注"结构级校验（引擎不可达）"。
- 删除：二次确认弹窗；被引用时展示引用明细（版本、profile、机器数）+ 解除指引（发布新版本不再来自该模板），拒绝删除按钮。

### 5.4 模板与机器节点关联展示（需求三）

**后端新增聚合端点**：`GET /api/v1/machines/pipeline-overview`（列表）与 `GET /api/v1/machines/{machine_id}/pipeline-overview`（单机，编辑页/机器页用）。每机返回：
- machine_id / 名称 / role / 状态（bas_machine.state）；
- 生效 profile（回落链解析结果：机器 profile → 集群 baseline → prod）；
- 当前管线：published cfg_version（名称/版本/schema_version/时间）+ `source_template_id` → 模板名（无则显示"直接编辑发布"）；
- 运行态对比：`match / drift / offline / unknown`。**对比键是 `spec_hash`，不是 snapshot.digest**——勘察确认 agent 侧 `pipe_engine_snapshot.digest` 是 `{engine_version, spec_hash, catalog_digest}` 规范化 JSON 的 16 位截断 sha256（混入引擎版本与目录），与 console 的 `cfg_version.yaml_sha256`（渲染 YAML 文本的全长 sha256）**输入与长度都不同，永不相等，禁止直接比**。正确做法：发布时 console 对 `yaml.safe_load(cfg_version.yaml_text)` 复算 canonical-JSON sha256（与引擎 `introspection.py` 同算法）存入 `cfg_version` 新列 `spec_hash`；agent 侧 `pipe_engine_snapshot.graph` 内含引擎上报的 `spec_hash`（64 位、对解析后 document 同形态计算），两者同为 64 位同形可比。快照缺失 / last_report 超阈值（对齐心跳间隔常量）/ graph 无 spec_hash → `unknown/offline`，**不得伪装正常**；
- 关联模型摘要、关联服务节点摘要、关键参数摘要（从 snapshot.graph 提取，缺失标"未知"）；
- 最近一次 Agent 上报时间、最近一次下发命令及其结果（machine_command 最新一条相关命令）。

实现复用 `agent_config_service` 的回落逻辑 + `pipe_engine_snapshot` + `cfg_version`，不新增前端硬编码。

**前端**：机器管理页加"管线"列（profile、管线来源、快照对比徽标）；行内展开或跳转"管线概览"面板展示完整摘要；编辑页从机器页进入时顶栏展示同一份摘要（含 drift/离线标注）。

### 5.5 点击进入编辑页与上下文恢复（需求四）

- 编辑页 query 全集：`pipeline_id`（主键定位，非模板行或模板行均可）、`profile`（默认 prod，与 pipeline_id 互相校验）、`instance_id`、`machine_id`、`sel`、`revision`。全部由 URL 承载（无内存态依赖），刷新/后退/重进自动恢复。
- **两类行都进编辑页**（需求口径）：非模板行 → 既有草稿 CAS 编辑 + 校验 + 发布全流程（顶栏显示"来源模板 X"徽标，取自该行 `template_id`）；模板行 → 编辑即改模板文档（保存走模板 PUT + validate，顶栏标注"正在编辑模板"），**不提供直接发布**，提供"用作草稿"（apply-draft）入口落到目标 profile 后再走发布。
- `sel` 自动定位并打开对应 NodeInspector；`machine_id` 启用"下发到机器"入口并展示该机 pipeline-overview 摘要。
- 入口一览：管理页 Tab1 行点击 / Tab2 模板行点击；非模板行"另存为模板"后跳转模板编辑；机器管理页"编辑管线"（带 machine_id + 解析出的 profile 对应的非模板行 pipeline_id）。
- 编辑能力不变：节点结构/挂接/backend/模型/参数/服务/启停/失败策略均走既有 NodeInspector + 草稿 CAS；校验失败走 DiagnosticsDrawer；发布走 PublishChecklist。

### 5.6 下发到指定机器（需求五）

明确两条链路并在 UI 文案中写清生效方式：

**链路 ①参数下发（逐机，既有）**：编辑页/机器页"下发参数到该机器"→ 确认弹窗展示：目标机器/实例/pipeline、变更摘要（本次草稿相对该机当前生效配置的 diff）、哪些字段热更、哪些重启生效、重启将中断在途会话警告、实例当前状态、运行态 drift/unknown 标注、schema 兼容性。确认后走既有 `cfg_machine_draft` 合并 + `POST /machines/{machine_id}/deploy`（或既有 agent-sync），结果经回执表展示；失败结构化展示（agent 不可达 / 命令队列失败 / 实例离线 / 校验失败 / 引擎错误，映射 machine_command 失败原因与 error.code）。

**链路 ①的作用域（重要口径）**：`cfg_machine_draft` 的 key 必须在参数目录 registry 内，未注册 key 被 `agent_config_service.render_target` 直接 400 拒收——因此链路 ① **只下发参数目录内的参数 key**（管线草稿中 R4 param patch 与参数目录的交集）；hot/restart 分组取**参数目录的 effect 字段**。管线文档的结构性变更（节点增删、挂接关系、backend 选择、非目录内参数）**只能走链路 ② profile 发布**，确认弹窗中把不在目录内、无法逐机下发的变更项明确列出并指向链路 ②，不做静默丢弃。

**链路 ②文档发布（profile 级，既有）**：仅非模板行可发布。编辑页"发布"→ PublishChecklist 扩展两块：a) 受影响机器清单（按回落链推导，含数量与列表）；b) 来源模板信息（非模板行的 `template_id`，含模板名）。确认后走既有 publish（写 cfg_version 带 `source_pipeline_id` + `source_template_id` + `spec_hash`、写 profile yaml、restart、失败自动回滚）。发布成功后刷新草稿/发布状态与机器 overview。

下发过程 loading + 可追踪结果（命令 id / 回执状态）；成功后刷新机器 overview、snapshot 对比与草稿状态。

### 5.7 i18n key 清单（新增/修改）

- 修改：`nav.pipeline`、`pipeline.title`、pipeline 域内所有含"编辑器/Editor"的 key（成对改 zh/en）。
- 新增域文件建议：`pipelineManage.*`（模板列表/抽屉/删除确认/引用指引）、`machinePipeline.*`（overview 列、对比徽标 match/drift/offline/unknown）、下发确认（复用/扩展 pipeline 域 publish 段 + 新增 machineDispatch 段：热更/重启/中断警告/失败原因映射）。
- `i18n.spec.ts` 既有键完整性测试保证 zh/en 对齐。
- **残留断言口径**：zh-CN 断言全 locale 无"管线编辑器"字样；en-US 侧 "Pipeline Editor" 为白名单（编辑页 title 按 5.1 设计保留），断言排除白名单 key。

### 5.8 兼容旧入口

- `/console/pipeline` 直达：仍可用（编辑页）。
- 旧参数树 `ParamsView`（deploy/profile 隐藏子页）不动。
- R4 merge-param、admin session-update redirect 不动。

## 6. 测试计划

**后端 pytest**（`console/backend/tests/`，模式对齐既有 test_templates_api / test_pipeline_draft）：
- 统一管线表迁移：pipe_draft 回填正确（is_template=false、profile/name/base_version/revision 搬入）；
- 既有草稿端点适配新表：GET/PUT/discard/merge-param 契约与 CAS 409 行为不变；
- 模板 CRUD：创建/名称冲突 409/revision CAS/校验降级 mode 透传；
- save-as-template：非模板行复制成模板行、name 冲突 409、原行 template_id 不变；apply-draft：模板写入目标 profile 非模板行并回填 template_id、schema 不匹配引导 upgrade；
- 删除守卫：被 cfg_version 引用时拒绝 + 引用详情；未引用可删；非模板行无删除端点；
- publish 透传 source_pipeline_id/source_template_id 与 spec_hash；
- machines pipeline-overview：回落链解析、match/drift/offline/unknown 各态（spec_hash 同形比较）、模板名回填；
- 结构化下发失败映射。

**前端 vitest**：
- 管理页 viewmodel：管线行/模板行列表数据、usage 摘要、机器 overview 徽标解析；
- 编辑页上下文恢复：query 参数（pipeline_id/profile/sel/machine_id）→ 状态映射，含 sel 定位、模板徽标、machine 摘要；模板行与非模板行两种编辑模式的操作差异（模板行无发布按钮）；
- 删除二次确认与被引用拒绝态；另存为模板流程；
- 下发确认弹窗：热更/重启分组、中断警告、失败结构化展示；
- 路由/导航：新路由注册、nav 派生（nav.spec 扩展）；
- i18n：zh/en 键对齐（既有 spec）+ 无残留"管线编辑器"文案断言。

**命令**：前端 `npm run build`（vue-tsc）+ `npm run test`；后端 `pytest console/backend/tests`（定向子集 + 全量对照基线）。

## 7. 留给实现者的决策

- 模板编辑抽屉的表单化程度（v1 允许 JSON 编辑器 + "从当前草稿载入"）。
- 权限码具体命名（对齐现有权限注册约定）。
- 迁移文件编号（顺延现有 migrations 序列）。
- snapshot "超阈值" 判 unknown 的具体时长（对齐心跳间隔常量）。

## 8. 交付顺序建议

1. 更名 + 管理页骨架（Tab1 profile 视图）；
2. 统一管线表后端（建表迁移 + pipe_draft 回填 + 草稿端点适配 + 模板端点/守卫/save-as-template/apply-draft/publish 透传）+ 前端 Tab2；
3. machines pipeline-overview 端点 + 机器页关联展示；
4. 编辑页上下文参数 + 机器页跳转；
5. 下发确认链路（参数下发 + PublishChecklist 扩展）；
6. i18n 全量对齐 + 测试补齐。

## 9. Builder check 决议（2026-12-01，审稿人 7 问全部落定，无需用户拍板）

1. **drift 对比键**：`pipe_engine_snapshot.digest`（16 位截断、混入 engine_version/catalog_digest）与 `cfg_version.yaml_sha256`（渲染文本全长 sha256）**不可比**。方案改为发布时存 `cfg_version.spec_hash`（canonical-JSON sha256，与引擎 `introspection.py` 同算法），与快照 `graph` 内的 `spec_hash` 同形比较。
2. **权限模型**：pipeline 现有路由只有角色门控（无权限码），但 `permissions.py` 规定新模块一律挂码。模板端点新挂 `console:pipeline-template:query`（admin+operator）/ `console:pipeline-template:write`（仅 admin）；逐机下发 UI 门控沿用既有 `console:machine:operate`/`console:machine:update`；publish 保持 admin 角色门控不变。
3. **链路①作用域**：参数目录 registry 外的 key 会被逐机渲染 400 拒收，故逐机下发只覆盖参数目录内的 key（R4 patch 与目录交集），effect 取目录字段；结构变更必须走链路②，不可下发的变更项在确认弹窗中明示。
4. **模板校验上下文**：engine 档用 `source_profile`（缺省 prod）作 environ 上下文，响应标注所用 profile，engine 通过仅为 advisory。
5. **删除守卫口径**：任何状态的 cfg_version 引用（含 publishing 失败/回滚）都阻止删除，从严保证可溯源。
6. **v1 模板**：允许存 v1；"用作草稿"到 schema 不匹配的 profile 时引导走既有 upgrade/preview 确认后 lift。
7. **i18n 断言**：zh-CN 禁残留"管线编辑器"；en-US 白名单 "Pipeline Editor"（编辑页 title）。

## 10. 用户修订决议（2026-12-01 第二轮）

8. **数据模型改为统一管线表**（用户拍板）：`pipe_pipeline` 同表存模板与非模板管线，字段 `is_template`（默认否）+ `template_id`（可空）；机器直接关联的管线（profile 非模板行）天然非模板；非模板行可"另存为模板"（save-as-template）；模板与非模板行都进入编辑页（`pipeline_id` 定位，模板行不可直接发布、须 apply-draft 后经 profile 发布）。`pipe_draft` 迁移停用，既有草稿端点内部适配新表、对外契约不变。原"独立 pipe_template 表 + pipe_draft 加 origin_template_id"方案作废，相关端点/字段（draft.origin_template_id、GET templates 语义）按本节口径为准。

