# 模型切换执行记录：qwen4-35b-a3b-ud-q8_k_xl

- 执行日期：2026-12-22（本机时区 UTC+8）
- 目标机器：`pipeline-1`（本机 Windows，Console `http://127.0.0.1:8000`，引擎 `http://127.0.0.1:8765`）
- 执行入口页面：`console/frontend/src/views/DeployView.vue` → 参数设置模态框 `DeployParamsModal.vue`
- 执行依据：`.trae/documents/qwen4_model_switch_plan.md`（已批准计划）

---

## 0. 结论摘要（先看这里）

1. **目标模型已在运行时实际生效并验证通过。** 引擎重启后，LLM handler 预热（warmup）于 `11:36:59` 向新端点 `http://192.168.110.222:8080/v1/chat/completions` 发起真实补全请求并收到 `200 OK`，预热耗时 9.974s；对该端点的独立直连复验同样返回 `200`，响应体 `"model":"qwen4-35b-a3b-ud-q8_k_xl"` 且模型正常生成。重启后引擎日志中**再无**旧端点 `192.168.40.30` 的出站调用（旧进程最后一次为 `11:35:14`）。
2. **控制台 UI 的「保存 + 模型重载生效」链路本身没有完成切换**，且这不是模型、网络或密钥问题，而是 4 类代码/配置缺陷叠加造成（详见第 5 节）：
   - 草稿含 29 个当前 profile YAML 无落点的键，导致 Agent 配置拉取接口稳定 `400 invalid_parameter`；
   - 内嵌 Agent 一轮 tick 中配置同步异常未隔离，直接跳过命令轮询，`model_reload` 命令饿死直至过期；
   - 即使命令被执行，远程 OpenAI 兼容 LLM 的重建路径调用的是**无参 `reconfigure()`**，复用启动期连接参数与模型名，不会应用草稿中的新地址/新模型；
   - `model_name / base_url / api_key` 属于 `startup` 字段，热更新 patch 白名单全部拒绝（本次实测 `applied=[]`、三键全部 `failed`）。
3. **本次实际生效手段**：修改引擎真正读取的 `config/local/prod.yaml` 与 `config/local/prod.env`（先备份到 `.run/backup-qwen4-switch-20261222-113415/`），然后受控重启引擎进程（旧 PID 28648/36200 → 新 PID 3624）。未重启 Console（PID 45104/47876 全程未动），未改动数据库结构，未做任何 git 操作。
4. **注意**：重启后的引擎当前由 Trae 后台任务托管（后台命令 ID `ifuhvynham`，监听 PID 3624）。若该后台任务/Trae 退出导致进程被回收，按第 8 节在 PyCharm 用 `s2s-pipeline-prod` 运行配置重新启动即可——配置文件已改好，PyCharm 的 EnvFile 注入的就是同一份 `config/local/prod.env`。

### 验证结果一览

| 验证项 | 结果 | 证据 |
| --- | --- | --- |
| 目标上游模型存在且密钥可用 | ✅ | `GET /v1/models`（前序）与 `POST /v1/chat/completions`（本次 11:39）均 200，回显模型 id |
| 引擎配置文件已指向新模型/新端点 | ✅ | `prod.yaml` L80 `model_name: qwen4-35b-a3b-ud-q8_k_xl`；`prod.env` L14/L18/L22 |
| 引擎 LLM handler 运行时使用新配置 | ✅ | 启动 warmup `POST http://192.168.110.222:8080/v1/chat/completions "HTTP/1.0 200 OK"`（11:36:59） |
| 引擎图状态 LLM 健康 | ✅ | `/internal/graph`：`llm / chat-completions / instantiated / errors=0` |
| 旧端点调用停止 | ✅ | 重启后日志无 `192.168.40.30`；旧进程最后调用 11:35:14 |
| Console「模型重载生效」按钮链路 | ❌ 未生效 | 命令 `9fb5f699…`、`f0554bc5…` 最终均 `expired`；根因见第 5 节 |
| `/internal/config/patch` 热更新 | ❌ 不支持 | `applied=[]`，`failed=[responses_api_base_url, model_name, responses_api_api_key]` |
| Console 配置页 actual 列即时反映 | ❌ 仍陈旧 | `llm.model_name.actual=nvidia/nemotron-3.5-bolt-e4b` 等历史上报值 |

---

## 1. 执行方式与偏差说明

- 原计划通过 Chrome DevTools MCP 驱动页面点击。执行时该 MCP 服务所有工具均返回内部错误 `6003: The requested module './processors/PerformanceTrace.js' does not provide an export named 'getCustomTrackOutput'`（`new_page`、`list_pages` 均失败），浏览器自动化通道不可用。
- 按已批准计划的预案，改用**前端实际调用的等价 REST API** 完整复现步骤 1–4：同一 Console 后端、同一登录态、同一请求体结构（契约核对自 `console/frontend/src/api/machineConfig.ts`）。UI 入口、按钮行为与轮询逻辑均已对照源码确认（见 3.1）。
- 所有请求/响应原件保存在证据目录 `%TEMP%\qwen4-switch-evidence\`（即 `C:\Users\joezxh\AppData\Local\Temp\qwen4-switch-evidence\`），清单见附录 A。
- 全程未停止/重启 Console 8000 与 PostgreSQL；未执行 git commit/push；未删除任何文件（配置仅做备份复制与原地编辑）。

---

## 2. 环境坐标

| 项 | 值 |
| --- | --- |
| Console | `http://127.0.0.1:8000`，登录 `POST /api/v1/auth/login`，令牌在响应 `data.accessToken`（JWT） |
| 引擎 | `http://127.0.0.1:8765`，内部令牌 `S2S_INTERNAL_TOKEN=I_GYbD…D8p`（完整值在 `config/local/prod.env` L164） |
| 机器 ID | `pipeline-1`（注意：`prod.env` L158 写的是 `localhost-dev-1`，PyCharm 运行配置用环境变量 `S2S_AGENT_MACHINE_ID=pipeline-1` 覆盖；命令行重启必须显式覆盖，本次已处理） |
| 旧引擎进程 | PID 28648（`.venv\Scripts\python.exe -m scripts.pipeline_log_tee … --with-agent`，PyCharm 启动）→ 子 PID 36200（uv 托管 CPython 3.14，8765 监听者） |
| 新引擎进程 | PID 3624，启动时间 `2026-12-22 11:35:58`，后台命令 ID `ifuhvynham` |
| 引擎日志 | `state/pipeline-stdout.log`（只做尾部/关键字检索，未整读） |
| 目标上游 | `http://192.168.110.222:8080/v1`（llama-swap，模型 id `qwen4-35b-a3b-ud-q8_k_xl`，262144 上下文，text+image），key 前缀 `eeb304…` |
| 旧上游（回滚用） | `http://192.168.40.30/v1-openai`，模型 `Qwen3-8B`，GPUStack key 前缀 `gpustack_ee60…`（完整值在备份目录） |
| 配置备份 | `.run/backup-qwen4-switch-20261222-113415/prod.yaml`、`prod.env` |

---

## 3. 步骤 1–3：参数界面、保存配置、触发模型重载

### 3.1 UI 入口定位（源码核对，未实际点击）

- 部署页：`console/frontend/src/views/DeployView.vue`，路由 `/deploy`（`console/frontend/src/router/index.ts` L56-57）。
- 参数模态框：`console/frontend/src/components/deploy/DeployParamsModal.vue`；「模型重载生效」按钮文案键 `deploy.params.tabs.model.apply`，成功/失败/超时文案分别为 `appliedOk / appliedFailed / appliedTimeout`（`console/frontend/src/i18n/locales/zh-CN/deploy.ts` L122-130）。
- 视图模型：`console/frontend/src/views/deploy.viewmodel.ts`：
  - `categoryOf`（约 L140-144）：`scope=model` 归为 `model` 类；`effect=hot/both` 归为 `hot`；其余归为 `ops`（`startup` 字段落入 ops 语义，但按钮仍统一发 `model_reload`，见第 5 节 P1）。
  - `reloadPlanForPatch`（约 L357-363）：`stt→asr`、`llm/tts` 同名映射，`vad` 无重载模块。
  - `waitForCommandResult`（约 L645-650）：轮询命令直到 `succeeded/failed/expired`。
- API 封装：`console/frontend/src/api/machineConfig.ts`：
  - 保存草稿：`PUT /api/v1/machines/{id}/draft`，体为 `{ patch: Record<string,string>, base_version: number }`（L181-182）。
  - 模型重载：`POST /api/v1/machines/{id}/commands`，体为 `{ kind:'model_reload', payload:{ modules:[...], scope:'all' } }`（L213-218）。

### 3.2 步骤 2–3：保存 LLM 目标配置（等价 API）

执行前草稿：`GET /api/v1/machines/pipeline-1/draft` → `data.version = 84`，`updated_at=2026-12-22T10:37:01+08:00`。**目标值在本次执行前已存在于草稿**（应来自当天 10:37 的 UI 操作）：

- `llm.model_name = qwen4-35b-a3b-ud-q8_k_xl`
- `llm.BASE_URL = http://192.168.110.222:8080/v1`
- `llm.responses_api_base_url = http://192.168.110.222:8080/v1`
- `llm.backend = chat-completions`
- 密钥字段 `llm.API_KEY` / `llm.responses_api_api_key` 在 GET 出参中为 `***`（后端脱敏，库内为真实新 key）。按前端契约，提交值恰为 `***` 时后端跳过、不覆盖真值，因此本次保存**不回写密钥字段**。

本次以版本号 84 为乐观锁提交仅含 4 个非密钥目标键的 patch，`PUT` 返回 `200`，响应 `data` 为被接受的 patch 内容（原件 `a_draft_put.json`）。随后复查草稿：**version 仍为 84**，四个值不变——因 patch 与现存草稿完全一致，后端按 no-op 处理、未自增版本号。

> 结论：步骤 2「在 LLM 配置中设置为目标模型」在控制台草稿层处于已保存状态（version 84）；本次重复保存返回成功但无新版本。

### 3.3 步骤 3：点击「模型重载生效」（等价下发）

`11:28:34` 下发 `model_reload`（限定 `modules=["llm"]`，对应在 LLM 上下文点击该按钮）：

```json
POST /api/v1/machines/pipeline-1/commands
{ "kind": "model_reload", "payload": { "modules": ["llm"], "scope": "all" } }
```

响应（原件 `a_reload_issued.json`，API 实际序列化为 camelCase）：

```json
{
  "commandId": "f0554bc52d9642ffb0d4ef9586b27bd3",
  "kind": "model_reload",
  "status": "pending",
  "payload": { "modules": ["llm"], "scope": "all" },
  "createdAt": "2026-12-22T03:28:34.577216Z",
  "expiresAt": "2026-12-22T03:38:34.574024Z",
  "dispatchedAt": null
}
```

对照当天 `10:37:02`（UTC `02:37:02`）UI 已下发过的一条全模块重载：`9fb5f69999c043d99abe861b434ff6b8`，`payload={modules:[llm,asr,tts],scope:all}`，`dispatchedAt=null`，`02:47:03` 过期——即用户在界面上点击「模型重载生效」得到的就是超时/过期结果。

### 3.4 步骤 4：返回状态与轮询结果

- `11:28:39–11:29:50` 按前端轮询节奏查询命令，状态始终 `pending`、`dispatchedAt` 为空（轮询原件 `a_reload_poll.txt`；注意 PowerShell 早期脚本误用 snake_case 字段导致聚合显示异常，以原始 JSON 与后续 camelCase 查询为准）。
- `11:30:24` 在用 Agent 令牌调用 `GET /api/v1/agent/commands?limit=3` 采集对照证据时，该命令与另一条 `pipeline_inspect`（`b4087fd9…`）被同时置为 `dispatched`。**这是本次诊断调用产生的副作用**：该 Agent 拉取接口的语义是「领到即置 dispatched」（`console/backend/app/routers/ops_agent.py` L161-167）。引擎内嵌 Agent 本身并未执行该命令（日志无任何 `model_reload/ReloadExecutor` 痕迹，见第 5.2 节），因此没有结果回报。
- 命令回收器在 TTL 后终结：`f0554bc5…` 于 `11:38:38` 变为 `expired`（`error=expired`，`dispatchedAt=11:30:24`）；`b4087fd9…` 于 `11:30:32` `expired`。无残留中间态。
- 历史命令 `9fb5f699…` 终态同为 `expired`（从未 dispatched，10 分钟 TTL）。

**UI 用户实际看到的结果**：按钮进入轮询 → 命令长期 pending（或 dispatched 后无回报）→ 约 10 分钟后超时/过期；即使前端提前结束等待，模型也不会切换。

---

## 4. 步骤 5（切换前）：运行时实际模型核查与热更新对照

### 4.1 Agent 配置通道稳定 400（命令饿死的直接原因）

用引擎进程内同一枚 Agent 令牌（`.run/s2s-agent-token-pipeline1`）请求：

```
GET http://127.0.0.1:8000/api/v1/agent/config?machine_id=pipeline-1
→ 400 invalid_parameter
  message: "some machine draft keys have no place in this profile's YAML"
  detail: 29 个 refused 键（原件 a_agent_config_400.json）
```

29 个键按拒绝原因分组：

- `no 'llm' block with backend 'transformers'`（9）：`llm.llm_device`、`llm.llm_gen_do_sample`、`llm.llm_gen_max_new_tokens`、`llm.llm_gen_min_new_tokens`、`llm.llm_gen_temperature`、`llm.llm_is_vlm`、`llm.llm_load_in_4bit`、`llm.llm_load_in_8bit`、`llm.llm_torch_dtype`。
- `no 'llm' block with backend 'anthropic'`（4）：`llm.llm_current_date`、`llm.max_tool_rounds`、`llm.responses_api_request_timeout_s`、`llm.tool_auto_detect`。
- `no 'llm' block with backend 'responses-api'`（8）：`llm.responses_api_api_key`、`llm.responses_api_base_url`、`llm.responses_api_audio_content_type`、`llm.responses_api_audio_history_turns`、`llm.responses_api_audio_max_tokens`、`llm.responses_api_audio_temperature`、`llm.responses_api_disable_thinking`、`llm.responses_api_stream`。
- `code constant, not configurable`（2）：`llm.http_retry_policy`、`llm.request_timeout_s`。
- `no 'stt' block with backend 'qwen3-asr'`（6）：`stt.qwen3_asr_device`、`stt.qwen3_asr_gen_max_new_tokens`、`stt.qwen3_asr_gen_num_beams`、`stt.qwen3_asr_language`、`stt.qwen3_asr_model_name`、`stt.qwen3_asr_torch_dtype`。

> 注：上面分组括号内为明细计数，合计 29 条 detail（以 `a_agent_config_400.json` 数组长度为准）。

同一枚令牌 `GET /api/v1/agent/commands?limit=3` 返回 `200`，证明不是令牌/鉴权问题，而是配置渲染的业务校验拒绝。

### 4.2 引擎日志铁证：每轮 tick 死在配置同步

重启前日志（`state/pipeline-stdout.log`）以约 10 秒粒度重复：

```
GET  /api/v1/agent/heartbeat                         200
GET  /api/v1/agent/config?machine_id=pipeline-1      400 Bad Request
agent tick failed: Client error '400 Bad Request' ... agent/embedded.py:_record_error:160
```

同一时间窗（如 `11:30:53`–`11:31:53`）真实语音会话（`session_908cd22e…`，turn_220–224）的每轮 LLM 调用仍发往旧端点：

```
httpx2 - INFO - HTTP Request: POST http://192.168.40.30/v1-openai/chat/completions "HTTP/1.1 200 OK"
```

即：**UI/草稿里是 qwen4 新端点，运行中进程实际使用的是 prod.yaml/prod.env 启动期加载的旧端点 Qwen3-8B**，两套配置相互隔离。

### 4.3 热更新通道对照实验（阶段 B）

`11:33` 对运行中引擎调用内部热更新端点（复用 `S2S_INTERNAL_TOKEN`）：

```http
POST http://127.0.0.1:8765/internal/config/patch
Authorization: Bearer I_GYbD…D8p
{ "stage":"llm", "unit_index":0,
  "patch": { "model_name":"qwen4-35b-a3b-ud-q8_k_xl",
             "responses_api_base_url":"http://192.168.110.222:8080/v1",
             "responses_api_api_key":"eeb304…（完整值已发）" } }
```

返回 `200`（原件 `b_hot_patch.json`）：

```json
{"results":[{"unit_index":0,"stage":"llm","applied":[],
"failed":["responses_api_base_url","model_name","responses_api_api_key"]}]}
```

三个启动期字段全部被热更新白名单拒绝，运行时模型/端点不可能经由此通道切换。

---

## 5. 步骤 6：UI 切换未生效的根因链（代码级定位）

### R1. 草稿中存在大量当前 backend 不接受的键，配置渲染整体 400

`console/backend/app/services/agent_config_service.py` L165-179：渲染 Agent 配置时收集 `refused`，**只要 refused 非空就抛出 `invalid_parameter`（400）并附带全部拒绝键**，不返回任何可用配置。拒绝原因来自 profile YAML 与 backend 段匹配（如当前 `llm.backend=chat-completions`，则 `anthropic/transformers/responses-api` 专属键全部无落点）以及代码常量黑名单。

这些键来自 Console 参数目录/历史草稿（`cfg_machine_draft` 表），前端模态框按目录展示并保存了与当前运行 backend 不兼容的参数行。

### R2. 内嵌 Agent tick 未隔离配置同步失败，命令轮询被跳过

`src/speech_to_speech/agent/embedded.py` 的 `tick()`（L279-315）顺序为：

```python
self.client.heartbeat(token, body)          # L291
config = self._sync_config(token)           # L297  ← 400 异常直接向上抛
...
receipts = self._poll_commands(token)       # L301  ← 永远执行不到
```

`tick()` 文档明确「失败一律向上抛给调用方」，而 `_sync_config` 调用处（L297）没有 try/except；对比 `_poll_commands` 自身（L317-328）反而包了 `except Exception` 并返回 `[]`。于是配置接口 400 时，本轮命令拉取被整体跳过，外层循环只记录 `agent tick failed`（日志 `_record_error:160`）。这解释了 3.3 中两条 `model_reload` 为何长期 `dispatchedAt=null`。

### R3. 命令队列的认领/回报语义使外部诊断 GET 会改变状态

`console/backend/app/routers/ops_agent.py` L161-167：Agent 端 `GET /commands`「领到即置 dispatched」；L183 起的 `POST /commands/{id}/report` 要求命令处于 dispatched 才能回报结果（否则 409）。内嵌 Agent 因 R2 不发起轮询；而任何持 Agent 令牌的 GET 都会把 pending 命令认领成 dispatched，之后若无 report，只能等回收器按 TTL 置 expired（本次 f0554 实测约 8 分钟）。

### R4. 即使 model_reload 被执行，远程 LLM 也只是「无参 reconfigure」，不应用新配置

`model_reload_executor.py` L32-86：执行器按 `modules` 调 `rebuild(unit, module)` 并汇总 `succeeded`。

`src/speech_to_speech/stage_rebuild.py` `_rebuild_llm`（L97-119）：

```python
lm = unit.by_role("llm")
reconfigure = getattr(lm, "reconfigure", None)
if callable(reconfigure):
    reconfigure()                       # L102：无参数
    return {"stage": "llm", "mode": "client_reconfigure"}
...
new_handler = create_backend_handler(selection, context)   # 仅无 reconfigure 时才整体重建
```

`ChatCompletionsApiModelHandler` 等远程兼容 handler 存在 `reconfigure()`，因此走第一分支：无参重建 HTTP client，复用启动期 `_connection_kwargs`、`model_name` 与密钥。**草稿/控制台里的新模型名与新地址根本不会传入**，而执行器仍返回 `status=succeeded`——这正是 UI 可能提示「模型重载成功（llm）」但实际模型未变的原因。

### R5. 启动期字段不在热更新白名单

`src/speech_to_speech/LLM/base_openai_compatible_language_model.py` L1718-1729：`_hot_reloadable_fields()` 从 settings dataclass 的 `hot_reloadable=True` metadata 提取白名单，`apply_config_update(patch)` 对不在白名单的键原样放入 `failed`。`model_name / responses_api_base_url / responses_api_api_key` 均为启动期字段；`/internal/config/patch` 路由（`src/speech_to_speech/api/openai_realtime/websocket_router.py` L1152-1229）只做白名单过滤与下发，不做客户端重建。阶段 B 实测三键全部 failed。

### R6. 配置真源割裂，Console 的 actual 列不是运行时真相

- UI 保存只写数据库表 `cfg_machine_draft`；「部署/发布」才渲染快照（`renderer_service`），Agent 的 config_sync 目标文件是 `.run/agent-synced-prod.yaml`（`prod.env` L145 `S2S_AGENT_TARGET_YAML`），并非引擎本机直跑读取的 `config/local/prod.yaml`。
- 本机引擎由 PyCharm 运行配置 `s2s_pipeline_prod.xml` 启动，EnvFile 注入 `config/local/prod.env`，YAML 中以 `{env: BASE_URL}`、`{env: API_KEY}` 取值（`prod.yaml` L79-82）。
- Console 配置视图 `GET /machines/pipeline-1/config` 的 `actual` 列来自历史采集/上报：本次重启后仍显示 `llm.model_name.actual=nvidia/nemotron-3.5-bolt-e4b`、`llm.responses_api_base_url.actual=https://integrate.api.nvidia.com/v1`、`llm.BASE_URL.actual` 为空（原件 `d_config_rows_after.txt`）。心跳中的 `runtime.deployment` 不会即时刷新这些行，因此**不能用 Console 页面 actual 列判断引擎当前模型**；以引擎出站日志与 warmup 为准（第 6 节）。

### 根因链一图流

```
UI 保存 → cfg_machine_draft（含 29 个不兼容键 + qwen4 目标值）
                │
                ▼
Agent 心跳 → GET /agent/config ──refused 非空──▶ 400
                │（embedded.tick L297 未捕获）
                ▼
本轮 tick 中断 → _poll_commands 不执行（L301）
                │
                ▼
model_reload 命令 pending → TTL expired（UI 超时/失败）
                │
        （即便被认领/执行）
                ▼
ReloadExecutor → StageRebuilder._rebuild_llm → 无参 reconfigure()
                │（复用启动期 base_url/api_key/model_name）
                ▼
运行时仍是旧端点 Qwen3-8B；热更新 patch 也因 startup 白名单失败
```

---

## 6. 已实施的修复：对齐引擎真实配置源并受控重启

### 6.1 备份（只增不删）

```
.run/backup-qwen4-switch-20261222-113415/
├── prod.yaml   (8644 bytes)
└── prod.env    (11126 bytes)
```

### 6.2 配置变更（diff 摘要，密钥打码）

`config/local/prod.yaml`（LLM 段，原 L74-78）：

```diff
-      # LLM 走内网 GPUStack 的 Qwen3-8B（与 config/local/prod.env 的 BASE_URL/API_KEY 一致）。
-      # 192.168.40.30 GPUStack 实测只注册了 Qwen3-8B 与 qwen3-vl-embedding-2b；
-      # 之前的 nvidia/nemotron-3.5-bolt-e4b 在该端点返回 404 Model not found，
-      # 导致每轮 LLM 失败、只有 ASR 没有输出。关思考链后短回复实测 <100ms。
-      model_name: Qwen3-8B
+      # 2026-12-22 由 192.168.40.30 GPUStack 的 Qwen3-8B 切换到
+      # http://192.168.110.222:8080/v1 的 qwen4-35b-a3b-ud-q8_k_xl …
+      model_name: qwen4-35b-a3b-ud-q8_k_xl
```

`config/local/prod.env`（3 个赋值行 + 就近注释）：

```diff
- LLM_API_KEY=gpustack_ee60…af28
- BASE_URL=http://192.168.40.30/v1-openai
- API_KEY=gpustack_ee60…af28
+ LLM_API_KEY=eeb304…659c
+ BASE_URL=http://192.168.110.222:8080/v1
+ API_KEY=eeb304…659c
```

其余变量（HF 离线、权重目录、VOICEPRINT_*、SER_*、LIVEKIT_*、S2S_INTERNAL_TOKEN 等）原样保留。YAML 已用 `yaml.safe_load` 校验通过。

### 6.3 受控重启

1. 停止前快照进程树：28648（venv 启动器）→ 36200（实际服务，8765 属主）+ 47924 conhost；Console 45104/47876 明确不动。
2. `Stop-Process -Id 28648,36200 -Force`；5 秒后确认 `PORT_8765_RELEASED`、无残留 `pipeline_log_tee` 进程；Console 8000 仍由 PID 47876 监听。
3. 用与 PyCharm EnvFile 等价的单条后台命令重启：解析并注入整个 `config/local/prod.env`（跳过注释/空行、按首个 `=` 切分、去引号），再显式设置 `PYTHONUNBUFFERED=1`、`S2S_AGENT_CONSOLE_URL`、`S2S_AGENT_MACHINE_ID=pipeline-1`、`S2S_AGENT_REGISTER_CODE`、`S2S_AGENT_TOKEN_FILE`，最后执行 `.venv\Scripts\python.exe -m scripts.pipeline_log_tee serve -f config/local/prod.yaml --name prod --with-agent`（后台命令 ID `ifuhvynham`，cwd=仓库根）。
4. 启动过程：`11:36:20` VAD 就绪 → `11:36:32` Diarization ready → `11:36:43` SenseVoice 预热 → `11:36:49` LLM 预热 → `11:37:28` Qwen3-TTS 预热完成 → `11:37:34` voiceprint warmup done；8765 由新 PID 3624 监听，`/v1/pool` 返回 `size=1`。

### 6.4 运行时验证（步骤 5 的最终答案）

**(a) 引擎自身 LLM handler 预热 = 最强运行时证据**

`src/speech_to_speech/LLM/chat_completions_language_model.py` L347-362 的 `warmup()` 用 `model=self.model_name` 发起真实 `chat.completions.create`。启动日志：

```
2026-12-22 11:36:49,946 - Warming up ChatCompletionsApiModelHandler
2026-12-22 11:36:59,912 - httpx2 - HTTP Request: POST http://192.168.110.222:8080/v1/chat/completions "HTTP/1.0 200 OK"
2026-12-22 11:36:59,920 - ChatCompletionsApiModelHandler:  warmed up! time: 9.974 s
```

新端点网关上只注册/加载了 `qwen4-35b-a3b-ud-q8_k_xl`（旧模型名在该网关会 404），且请求由新进程用解析后的 `model_name/base_url/api_key` 发出并成功，证明运行时 LLM 已切换。

**(b) 独立直连复验新上游**（原件 `d_upstream_chat.json`）

```http
POST http://192.168.110.222:8080/v1/chat/completions
Authorization: Bearer eeb304…
{"model":"qwen4-35b-a3b-ud-q8_k_xl","messages":[{"role":"user","content":"Reply with exactly: qwen4-ok"}], ...}
→ HTTP 200，耗时约 0.7s（不含建连）
{"model":"qwen4-35b-a3b-ud-q8_k_xl",
 "choices":[{"message":{"role":"assistant","content":"qwen4-ok",
 "reasoning_content":"The user wants me to reply with exactly …"}}],
 "usage":{"prompt_tokens":30,"completion_tokens":26,...}}
```

说明：该模型默认产出 `reasoning_content`（思考链）。引擎 YAML 中 `responses_api_reasoning_effort: ""` 的注释说明 chat-completions 后端会回退注入 `chat_template_kwargs.enable_thinking=false`；预热与直连均成功，未发现协议不兼容。若后续真实语音轮次出现思考链过长/首音变慢，可按第 7 节 P2 微调该开关。

**(c) 引擎内省与流量**

- `GET /internal/graph`（内部令牌）：节点 `llm` = `{impl/backend:"chat-completions", enabled:true, status:"instantiated", degraded:false, errors:0, drops:0}`（原件 `d_graph_after.json`）。
- `GET /v1/pool`：`size=1, in_use=0, state=idle`（重启断开了旧的活跃 WS 会话，属预期）。
- 重启后日志中出站 LLM 调用仅 `11:36:59` 一条且指向 `.222`；旧端点 `.40.30` 最后一条为旧进程的 `11:35:14`。

**(d) 未覆盖项（如实说明）**

- 引擎自带的 `/v1/chat/completions` 透传代理在本部署返回 `501 The LLM proxy is disabled. Start the server with --enable_llm_proxy`（原件 `d_chat_response.json`），因此不能用该入口做对话验证；真实语音链路使用进程内 handler，其 warmup 已覆盖同一上游调用栈。
- 重启后尚无浏览器/WS 客户端重新接入产生真实语音轮次（pool 持续 idle），故未取得重启后的端到端语音 turn 日志；如需，可在页面重新发起一次语音对话，预期日志为 `POST http://192.168.110.222:8080/v1/chat/completions "HTTP/1.1 200 OK"`。
- Agent 配置 400 在重启后依旧（`11:37:38` 起每轮 tick 复现），因为数据库草稿未改动——这是已知遗留，不影响引擎从文件加载并运行。

---

## 7. 可落地的修复方案（代码调整点 / 配置修正 / 操作步骤）

> 以下为建议方案；当日上午的执行**未改动产品代码与数据库草稿**。按仓库规则，代码修复应另开分支/PR 并跑相关测试。

---

### 7.0 落地状态：P0-a / P0-b 已修复（2026-12-22 下午，工作区未提交）

下午已按本节建议完成 P0-a、P0-b 的代码修复与验证（共 17 个文件；未 git commit/push，未重启 Console 8000 与 PostgreSQL，未删除线上草稿数据）。工作区中另有本次任务之前就存在的其他未提交改动（`config/local/prod.*`、`console/backend/app/config/_console.py`、`ops_kv_probe_*`、`ops_turn_latency_indexer.py`、`TemplatesView.vue`、若干 docs 等），与本次修复无关。

**P0-a：配置同步异常隔离 —— 已修复并完成在线实测**

- `src/speech_to_speech/agent/embedded.py` 的 `tick()`：`_sync_config` 单独 try/except；失败时 `logger.warning("agent config sync failed (commands still poll): {}", exc)`、`config={"error": ...}`、**不更新** `_last_config_sync_at`，随后照常执行 `_poll_commands` 与 logs/latency 采集；心跳失败仍按原语义上抛。
- 测试：`tests/test_agent_embedded.py` 新增 `test_a_config_sync_failure_does_not_starve_command_polling`（含命令轮询自身异常被 `_poll_commands` 吞掉返回 `[]` 的断言），三个 FakeClient 的 `pull_config` 签名同步为 `*, partial=False`。仓库根 `.venv` 执行 `pytest tests/test_agent_embedded.py tests/test_agent_commands.py -q` → **42 passed**。
- 在线证据：14:10 用修复后代码重启引擎（旧后台任务 `ifuhvynham` / PID 3624 已停止，端口确认释放；新后台任务 `ejkzkjjnvv`，PID 43836，14:10:12 启动）。Console 8000 仍运行旧后端，故 `/agent/config` 继续返回 400，但日志行为已变：
  - 修复前（14:09:04，旧进程）：`GET /agent/config?machine_id=pipeline-1 400` → `agent tick failed: Client error ...`，本轮无 commands 请求；
  - 修复后（14:11:50 起每轮）：`GET /agent/config?machine_id=pipeline-1&partial=true 400` → `agent config sync failed (commands still poll)`（`embedded.py:tick:305`）→ `GET /agent/commands?limit=10 200`，随后 `POST /agent/commands/{id}/report 200`。被认领的均为只读 `pipeline_inspect` 命令，查询命令列表全部 `succeeded`（结果含 catalog/graph/engine_info 摘要），`GET http://127.0.0.1:8765/v1/pool` 返回 1 卡 idle，引擎与语音链路正常。

**P0-b：partial 拉取 + 草稿预检 + 一键移除 —— 已修复（后端 / Agent / 前端）**

后端（`console/backend`，测试使用 `console/backend/.venv`）：

- `app/services/agent_config_service.py`：新增 `_enrich_refused()`（为 refused 项补 catalog 的 `backend`）；抽出不落库、不 commit 的渲染核心 `_render_document()`；新增 `preview_render(db, machine_id)`（只渲染并返回 `valid/profile/refused/applied_keys/draft_key_count`，不递增版本）；`pull(..., partial=False)` 新增 partial 模式——经 `render_target_detailed(strict=False)` 跳过 refused 键正常渲染，响应 `data` 附带 `refused`（含 key/reason/backend）与 `warnings`（`"key: reason"` 字符串列表）。**partial 模式仍落版本快照**，以维持 etag/ack 闭环，304 语义不变。默认 strict 路径与 `render_target()` 4 元组返回保持不变，deploy 等调用方与严格 400 语义不受影响。
- `app/services/cfg_machine_config_service.py`：新增 `delete_draft_keys(db, machine_id, keys, *, base_version, actor)`：空 keys → 400；草稿乐观锁版本不匹配 → 409；删除匹配的 `CfgMachineDraft` 行并写 `OpsAudit(action="machine.draft.delete_keys")`，commit 后返回最新草稿与 `removed` 列表。
- 路由与 schema：新增 `GET /api/v1/machines/{machine_id}/draft/render-check`、`POST /api/v1/machines/{machine_id}/draft/remove-keys`（请求体 snake_case：`{"keys": [...], "base_version": <int>}`；权限分别为 `console:machine:query` / `console:machine:update`；机器不存在 → 404）；`GET /api/v1/agent/config` 增加 `partial: bool = Query(default=False)` 并透传。新增 schema `BasMachineDraftRemoveKeys`（`app/schemas/bas_machine.py`）。
- 测试：`tests/unit/test_agent_config_service.py` 新增 3 例（preview 不落库；partial 跳过 refused 且持久化其余键并保持 etag/304；`delete_draft_keys` 的 409/400/成功路径）；`tests/unit/test_agent_config_flow.py` 新增 2 例（strict 仍 400 而 partial 200 且 refused/warnings 形状正确；render-check 与 remove-keys 端点含 409）。`pytest tests/unit/test_agent_config_service.py tests/unit/test_agent_config_flow.py -q` → **19 passed**。
- 顺带修复：`tests/_meta_seed.py` 两处过时模型名 `CfgProfileDoc` → `CfgProfileBaseline`（该模型在提交 f672dbbb 中重命名；不修则 HEAD 上所有依赖 DB seed 的后端测试直接 error）。

Agent（仓库根包）：

- `src/speech_to_speech/agent/client.py`：`pull_config(..., *, partial=False)`，partial 时查询串带 `partial=true`。
- `src/speech_to_speech/agent/config_sync.py`：定时同步固定以 `partial=True` 拉取；响应含 `refused` 时 `logger.warning` 输出 refused 数量与前 30 条 `key (reason)`（超出仅计数）；写文件、effects、ack 流程不变。旧后端会忽略未知的 `partial` 参数（仍返回 400），此时走 P0-a 的降级路径，前后向兼容。

前端（`console/frontend`）：

- `src/api/machineConfig.ts`：新增 `DraftRefusedKey` / `DraftRenderCheck` 类型、`renderCheckDraft(machineId)`、`removeDraftKeys(machineId, keys, baseVersion)`（POST body `{keys, base_version}`）；`DraftState` 补 `version/values/removed` 类型。
- `src/components/deploy/DeployParamsModal.vue`：feedback 区前新增琥珀色 refused 面板——标题显示数量、逐条展示 key / backend 标签 / reason、「一键移除不兼容键」按钮（emit `removeRefused`），以及预检中/移除中状态。该组件保持运行时 `defineProps` 对象声明（纯类型宏在本工具链会静默生成空 props），新 props 已按此形式添加。
- `src/views/DeployView.vue`：新增 `draftRefused/renderChecking/removingRefused` 状态与 `refreshRenderCheck()`（失败静默置空，不阻断主流程）、`removeRefusedKeys()`（以服务端回包 `version` 为准更新乐观锁版本，成功提示移除数量，随后 reload 草稿并复检）；保存草稿后与打开弹窗时自动复检；`load()` 重置 refused。
- i18n：`zh-CN/deploy.ts`、`en-US/deploy.ts` 的 `deploy.modal` 各新增 `refusedTitle/refusedRemoveAll/refusedChecking/refusedRemoved/refusedRemoveFailed`。
- 验证：`npx vue-tsc --noEmit` 退出码 0；`npm run test` → **656 passed**，唯一失败为既有 `instancesViewHost.spec.ts`（断言 `InstancesView.vue` 含 `filterMachines`，HEAD 上源码与该测试均无本次改动）；`npm run build` → ✓ built in 25.83s（`DeployView` chunk 正常产出）。构建刷新了本地 `console/frontend/dist`（按仓库规则不提交 dist）。

**线上 29 个 refused 草稿键：按要求未做任何删除。** 待新后端部署重启后，有两个操作入口：

1. UI：部署页 → 机器 `pipeline-1` → 参数弹窗顶部琥珀面板 →「一键移除不兼容键」；
2. REST：先 `GET /api/v1/machines/pipeline-1/draft` 取当前 `version`（乐观锁），再 `POST /api/v1/machines/pipeline-1/draft/remove-keys`，body `{"keys":[…29 个键…],"base_version":<当前 version>}`；若期间草稿被保存过需重新取版本，否则返回 409。

清理后 Agent 下一轮 partial 拉取应返回 200、`warnings` 为空，配置正常渲染落盘。注意：Console 8000 当前仍是旧后端，新端点与 `partial` 参数需重启/部署新后端后才可用；在此之前刷新浏览器虽可加载新构建的静态资源，但 render-check 请求会 404，前端按静默降级处理，refused 面板暂不显示（P0-a 的命令通道恢复不依赖后端重启，已在线生效）。

**已知与本次无关的 HEAD 既有破损（只记录、未修）**：`tests/unit/test_machine_deploy.py::test_rollback_uses_ack_snapshot_not_reported_actual`（`CfgMachineConfigRepository.upsert_report()` 参数数量漂移）；根 `tests/test_agent_api.py` 收集错误（`cannot import name 'DRAIN_PATH'`）；前端 `instancesViewHost.spec.ts` 的 `filterMachines` 断言；根测试套件全量 `pytest tests/` 存在大面积既有失败（抽样 `-k "agent or config_sync or embedded"` 为 100 passed / 2 个既有失败），本次相关测试均通过。

---

### P0-a｜隔离配置同步故障，恢复命令通道（最小改动、收益最大）　【已修复，见上方 7.0】

文件：`src/speech_to_speech/agent/embedded.py`，`tick()` L297 附近。将配置同步失败降级为告警并继续轮询命令，例如：

```python
try:
    config = self._sync_config(token)
    with self._state_lock:
        self._last_config_sync_at = time.monotonic()
except Exception as exc:  # 配置渲染失败不应饿死命令通道
    logger.warning("agent config sync failed (commands still poll): {}", exc)
    config = {"error": str(exc)}

receipts = self._poll_commands(token)   # L301 恢复可达
```

或调整 tick 顺序为 heartbeat → poll_commands → config/logs。补一个单测：`_sync_config` 抛 400 时 `_poll_commands` 仍被调用。

### P0-b｜配置渲染预检 + partial 拉取 + 前端可见　【已修复，见上方 7.0】

1. 后端 `console/backend/app/services/agent_config_service.py`：
   - 为 `GET /agent/config` 增加 `partial=true`（或 `strict=false`）模式：refused 键放入响应 `warnings/refused`，其余配置正常渲染返回，避免一颗老鼠屎。
   - 或在 `PUT /machines/{id}/draft` 与模型重载下发前复用同一渲染校验，把 refused 键以 `422`/预检结果返回，而不是等 Agent 拉取时才 400。
2. 前端 `DeployParamsModal.vue` / `deploy.viewmodel.ts`：
   - 保存草稿、点击「模型重载生效」后展示 refused 键清单（键名 + 原因 + 所属 backend），提供「移除这些不兼容键」的一键操作（调用现有 draft PATCH/DELETE 语义）。
   - 参数目录按当前 `llm.backend`/`stt.backend` 过滤或禁用不兼容分组（anthropic/transformers/responses-api/qwen3-asr 专属），从源头避免写入。
3. **运维解封操作（可选，需负责人确认后执行；本次未做）**：清理 `pipeline-1` 草稿中的 29 个 refused 键。安全顺序：
   - 先在 Console 草稿 UI 逐键删除并保存；或
   - 备份数据库后，用草稿 API/`cfg_machine_draft` 表按 `machine_id='pipeline-1'` 且 `param_key IN (…29 键…)` 删除这些行（**只删草稿行，不碰 `cfg_machine_value` 与表结构**）；也可评估 `DELETE /api/v1/machines/pipeline-1/draft` 清空整份草稿（会同时删掉 qwen4 草稿值，但相同值已写入 `prod.yaml/prod.env`，不影响当前运行；之后 UI 需重新编辑）。
   - 清理后用 Agent 令牌复验 `GET /api/v1/agent/config?machine_id=pipeline-1` 应为 `200`，下一轮 tick 日志不再出现 400，命令可正常认领/回报。

### P1｜让「模型重载生效」真正应用新的 LLM 配置（二选一或组合）

- **方案一（推荐，符合字段生效语义）**：把 `model_name/base_url/api_key` 这类 `effect=startup` 的字段在 UI 明确归类为「重启生效」。`deploy.viewmodel.ts` 的 `reloadPlanForPatch`/按钮处理据此分流：startup 字段保存后引导走「重启 Agent/引擎」（现有 `rebootAgent` 命令或受控部署 recreate），而不是发一个语义为热重建的 `model_reload`。按钮成功提示必须与真实模式一致（避免无参 reconfigure 也提示「重载成功」）。
- **方案二（让热重建真正带新配置）**：修改 `src/speech_to_speech/stage_rebuild.py` `_rebuild_llm`（L97-119）与远程 handler：
  - 让 `reconfigure(**kwargs)` 接受新的 `base_url/api_key/model_name`（或从最新渲染配置/草稿构造的 settings），重建 httpx/openai client 并原子更新 `_connection_kwargs` 与 `self.model_name`；
  - 或对远程 handler 也走 `create_backend_handler(selection, context)` 整体重建，context 中使用本次命令携带/渲染出的新 settings（注意保留 `_CARRIED_ATTRS` 中的会话/指标属性与 drain 语义）。
  - 配套让 `ReloadExecutor` 的返回区分 `no_op_reconfigure` 与 `rebuilt_with_new_settings`，并在 Console 命令结果中展示实际生效的 model/base_url。
- **不要仅把这三个键在 dataclass metadata 改成 `hot_reloadable=True`**：`apply_config_update` 只改内存字段、不重建底层 client，可能造成「显示已热更、请求仍走旧连接」的更隐蔽不一致；必须同步实现 client 重建分支。

### P1｜统一配置真源并修复 actual 刷新

- 明确本机直跑部署的发布路径：Console 草稿 → 渲染 → 实际被引擎读取的 `config/local/prod.yaml/prod.env`（当前 Agent config_sync 写到 `.run/agent-synced-prod.yaml`，与直跑文件是两套）。要么让本机 Agent 的渲染目标就是 `config/local/prod.yaml`（文件头注释提到的手工项需先纳入平台），要么在部署文档/UI 明确「本机 PyCharm 直跑以文件为准，Console 仅作草稿」。
- 修复心跳 `runtime.deployment` → `GET /machines/{id}/config` 行 `actual` 列的回写链路，或在模型切换/重载后自动调用一次 `POST /machines/{id}/pipelines/{instanceId}/pull` 即时采集，避免页面长期显示 nemotron/nvidia 等陈旧值误导运维判断。

### P2｜可观测性与体验

- 前端对 `dispatched` 长时间无 `result_at` 的命令提示「已被 Agent 认领但无执行回报，可能 Agent 版本/通道异常」，并展示 commandId、TTL 与终态原因。
- 引擎日志对 `model_reload` 增加结构化事件（收到、目标模块、rebuild 模式、重建前后 `model_name/base_url` 脱敏摘要、耗时），本次排查时日志中完全没有 reload 执行痕迹，只能靠命令状态推断。
- 模型侧：qwen4 默认开启思考链（响应含 `reasoning_content`），真实语音链路若出现首音延迟上升，可验证 `responses_api_reasoning_effort="" → enable_thinking=false` 的注入是否对 llama-swap/qwen4 模板生效，必要时在 `prod.yaml` 显式设置网关支持的关闭参数。
- 环境侧：修复本机 Chrome DevTools MCP 插件（当前 `6003 PerformanceTrace getCustomTrackOutput` 模块导出错误），恢复浏览器自动化取证能力；该问题与本项目产品代码无关。

---

## 8. 回滚步骤（如新模型在真实语音轮次表现不佳）

1. 停止当前引擎：**2026-12-22 14:10 后**引擎由 Trae 后台任务 `ejkzkjjnvv` 托管（PID 43836，14:10:12 启动；上午的后台任务 `ifuhvynham` 与 PID 3624 已停止并确认 8765 释放）。优先用 StopCommand 停止 `ejkzkjjnvv`；若 Python 子进程残留，执行 `Stop-Process -Id 43836 -Force`；确认 8765 释放。
2. 用备份还原两个文件：
   ```powershell
   Copy-Item .run\backup-qwen4-switch-20261222-113415\prod.yaml config\local\prod.yaml -Force
   Copy-Item .run\backup-qwen4-switch-20261222-113415\prod.env  config\local\prod.env  -Force
   ```
3. 在 PyCharm 运行 `s2s-pipeline-prod`（EnvFile 会注入还原后的 `prod.env`），或复用本次的后台注入命令启动。
4. 回滚后的预期：warmup 与真实轮次日志恢复为 `POST http://192.168.40.30/v1-openai/chat/completions 200`，模型 `Qwen3-8B`。
5. Console 草稿（version 84）仍保留 qwen4 值；若要让 UI 与回滚后的文件一致，需在页面把草稿改回 Qwen3-8B / `.40.30` / 旧 GPUStack key，或按 P0-b 清理草稿。

---

## 9. 执行偏差与合规披露

1. 浏览器 MCP 全故障，步骤 1–4 以前端同款 REST API 等价执行（计划预案允许）；UI 结构与请求契约已对照源码，未虚构点击结果。
2. 诊断用的 Agent 令牌 `GET /agent/commands` 按服务端「领取即 dispatched」语义认领了 `f0554bc5…` 与 `b4087fd9…`，二者随后均被 TTL 回收为 `expired`，无残留状态、无数据修改。
3. 本次仅修改 2 个运行配置文件、新增 1 个报告文件与 1 个备份目录（外加前序已存在的计划文件 `.trae/documents/qwen4_model_switch_plan.md`）；未改产品代码、未改数据库结构/数据（草稿 PUT 为任务要求的保存动作且为 no-op）、未重启 Console/PostgreSQL、未执行 git 提交或推送。
4. 重启会断开当前引擎上的活跃实时语音会话（重启前 `pool.in_use=1`，存在真实 turn 流量至 11:35）；这是让启动期配置生效的必要操作，已在批准计划的阶段 C 范围内。
5. 当前引擎进程托管于 Trae 后台任务而非 PyCharm；长期常驻建议按第 8 节第 3 步交还 PyCharm 运行配置托管。
6. 报告中的密钥均打码；完整密钥仅存在于未入库的 `config/local/prod.env` 与本地备份/证据目录中。
7. 2026-12-22 下午按用户指令修复第 7 节 P0-a/P0-b：共改动 17 个文件（Agent 侧 4 个：`embedded.py`/`client.py`/`config_sync.py` + `tests/test_agent_embedded.py`；后端 8 个：5 个实现文件 + `_meta_seed.py` 与 2 个测试文件；前端 5 个：API、模态组件、DeployView 与 zh/en 两份 i18n），未执行 git commit/push；为在线验证 P0-a，于 14:10 重启引擎（`ifuhvynham`/PID 3624 → `ejkzkjjnvv`/PID 43836），重启前确认旧进程已停止、8765 已释放，重启后 `/v1/pool` 正常且命令通道恢复；未重启 Console 8000 与 PostgreSQL；前端 `npm run build` 刷新了本地未入库的 `dist/`；pipeline-1 草稿及全部数据库数据未做修改（29 个 refused 键仍在）。

---

## 附录 A：证据文件清单（`%TEMP%\qwen4-switch-evidence\`）

| 文件 | 内容 |
| --- | --- |
| `a_draft_before.txt` / `a_draft_after.txt` | 保存前后草稿版本（84 → 84，no-op） |
| `a_draft_put.json` | PUT draft 的 200 响应（接受的 patch） |
| `a_reload_issued.json` | 命令 `f0554bc5…` 创建响应（pending/TTL/payload） |
| `a_reload_poll.txt` | 75 秒轮询记录 |
| `a_agent_config_400.json` | `/agent/config` 400 完整响应与 29 条 refused 明细 |
| `a_commands_snapshot.txt` / `d_commands_after.txt` | 命令列表与最终状态 |
| `cmd_f0554bc5.json` / `cmd_b4087fd9.json` | 两条被认领命令的最终 JSON（expired） |
| `b_hot_patch.json` | 热更新 patch 结果（三键 failed） |
| `d_graph_after.json` / `d_pool_after.json` | 重启后 `/internal/graph`、`/v1/pool` |
| `d_catalog_after.json` | `/internal/catalog` 响应（模型/服务目录） |
| `d_config_rows_after.txt` | Console config 视图 LLM 行（actual 陈旧证据） |
| `d_upstream_chat.json` | 直连 `.222` 新模型的 200 响应（模型回显） |
| `d_chat_response.json` | 引擎 `/v1/chat/completions` 501（代理未启用） |
| `d_log_marker.txt` | 重启前日志行数基线（625071 行，11:26:52） |

## 附录 B：关键时间线（UTC+8）

| 时间 | 事件 |
| --- | --- |
| 10:20:29 | 旧引擎进程 28648/36200 由 PyCharm 启动 |
| 10:37:01 | Console 草稿更新至 version 84（含 qwen4 目标值） |
| 10:37:02 | UI 下发 `9fb5f699…` model_reload（llm/asr/tts），后未认领，10:47:03 过期 |
| 11:26:52 | 执行取证开始，日志基线 625071 行 |
| 11:28:34 | REST 复现保存（200，版本不变）并下发 `f0554bc5…`（llm） |
| 11:30:24 | 诊断 GET `/agent/commands` 认领两条命令为 dispatched |
| 11:31:33 | 日志仍见 heartbeat 200 → config 400 → `agent tick failed`；语音流量仍走 `.40.30` |
| 11:33 前后 | 热更新 patch 实验：三键全部 failed |
| 11:34:15 | 配置备份完成 |
| 11:35:14 | 旧进程最后一次访问 `192.168.40.30`（200） |
| 11:35:5x | 停止 28648/36200，8765 释放；Console 未受影响 |
| 11:35:58 | 新引擎进程 PID 3624 启动 |
| 11:36:59 | LLM warmup 真实调用 `192.168.110.222:8080` 成功（200，9.974s） |
| 11:37:28 | TTS 预热完成；随后 8765 正常服务，graph LLM instantiated |
| 11:38:38 | `f0554bc5…` 被回收为 expired（无执行回报） |
| 11:39 前后 | 直连新上游复验 200，模型回显 `qwen4-35b-a3b-ud-q8_k_xl` |

## 附录 C：本次变更文件

- 修改：`config/local/prod.yaml`、`config/local/prod.env`
- 新增备份：`.run/backup-qwen4-switch-20261222-113415/`（2 个文件）
- 新增报告：`docs/model-switch-qwen4-execution-20261222.md`（本文件）
- 前序新增（计划阶段）：`.trae/documents/qwen4_model_switch_plan.md`
