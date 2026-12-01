# Agent 机器操作全链路流程

> 目标：整理 `InstancesView.vue` 机器管理页面上展开详情时，5 个操作按钮的完整执行流程 ——
> 【排空】【重启】【配置后重启】【模型重载】【测试】，覆盖前端触发、后端命令下发、
> agent 端拉取执行、回执回调全链路。

---

## 架构前提：机器命令的 Reverse-Pull 模式

所有"机器操作"按钮都基于 **reverse-pull 命令队列**架构
（`console/backend/app/services/machine_command_service.py`）。核心流程一致：

```
Console 前端
   │  POST /machines/{id}/commands
   ▼
Console 后端 ── 写 ops_machine_command (status=pending)
   │
   │  Agent 定时轮询
   ▼
Agent 端 ────── GET /agent/commands → poll() 把 pending 改为 dispatched
   │
   ▼
Agent 在本机执行具体动作（Drain / Reboot / Reload …）
   │
   ▼
Agent 回执 ─── POST /agent/commands/{id}/report → report() 改为 succeeded/failed
   │
   ▼
Console 前端 5s 轮询 GET /machines/{id}/commands → 拿到终态
```

关键特性：
- 所有命令 kind 默认 TTL = 120s；个别 kind 有独立 TTL。
- 同机同类型命令幂等去重：执行中再次下发会返回 409。

### 命令状态机

```
pending ──poll()──▶ dispatched ──report()──▶ succeeded/failed
    │                                          ▲
    └──expire_stale()──▶ expired                 └── 超时也会收敛为 expired
```

### 命令服务核心文件

| 文件 | 职责 |
|------|------|
| `console/backend/app/services/machine_command_service.py` | 命令下发 / 拉取 / 回执 / 超时收敛 |
| `console/backend/app/routers/bas_machines.py:242` | 用户侧下发入口 `POST /machines/{id}/commands` |
| `console/backend/app/routers/ops_agent.py:161` | Agent 拉取入口 `GET /agent/commands` |
| `console/backend/app/routers/ops_agent.py:183` | Agent 回执入口 `POST /agent/commands/{id}/report` |
| `console/backend/app/models/ops_machine_command.py` | 命令表结构定义 |

### 支持的 Command Kind 全集

```python
# machine_command_service.py:23-34
KINDS = {
    "drain",              # 排空
    "resume",             # 恢复调度
    "reboot",             # 重启
    "config_restart",     # 配置后重启
    "recover",            # 拉起故障机器
    "health_check",       # 单服务健康检查
    "model_reload",       # 模型重载
    "pipeline_inspect",   # pipeline 内省（Deploy Sync 内部用）
    "pipeline_validate",  # pipeline 校验
    "refresh_model_cards",# 刷新模型卡片
    "machine_diagnose",   # 机器诊断（测试面板内部用）
}
```

---

## 1. 【排空】 —— `drain`

### 触发条件
机器状态为 `online` 或其他健康态时显示；
如果已在排空中（`draining`），按钮变为"恢复调度（resume）"。

### 完整流程

| # | 阶段 | 位置 | 动作 |
|---|------|------|------|
| ① | 前端触发 | `InstancesView.vue:216` | `issue(row, 'drain')` → `issueMachineCommand(machineId, 'drain')` |
| ② | 后端路由 | `bas_machines.py:256` | `machine_command_service.issue(db, machine_id, 'drain', actor=user)` |
| ③ | 命令服务 | `machine_command_service.py:109-137` | 校验 kind → 生成 command_id → 写 `ops_machine_command`（status=pending, kind='drain', expires_at=now+120s）→ 审计日志 |
| ④ | Agent 拉取 | `ops_agent.py:161-180` | `poll()` 领走 pending → UPDATE 为 dispatched → 返回给 agent |
| ⑤ | Agent 执行 | Agent 端（非本仓库） | 在本机停止接受新请求、等待进行中请求排空 |
| ⑥ | Agent→Console **主动回调** | `ops_agent.py:227-250` | **特殊：drain 有 agent→console 的主动回调** `POST /agent/instances/drain` |
| ⑥-1 | DB 更新 | `ops_agent.py:237` | `BasInstanceRepository.set_drain(drain=True)` → 更新 `param_instance.drain_requested` |
| ⑥-2 | 内存注册表 | `ops_agent.py:239-240` | `ops_instance_monitor.registry.set_drain(instance_id, True)` — 让下一轮巡检立即生效，不等待 DB 同步 |
| ⑥-3 | 缓存失效 | `ops_agent.py:242` | `ops_instance_monitor.invalidate()` — 触发下一轮 gather |
| ⑦ | Agent 命令回执 | `ops_agent.py:183-209` | `POST /commands/{id}/report ok=true` → `report()` 改 status=succeeded → `command_waiter.resolve()` 唤醒等待方 |
| ⑧ | 前端刷新 | `InstancesView.vue:256` | 5s `poll()` 周期拉 `listMachineCommands()` → 显示命令已完成 |

### 判断
- ✅ drain 是 **双路径同步**：agent 执行本机排空 + 回调 console 更新 DB + 内存注册表。这是 5 个操作中唯一有 agent→console **主动回调** 的（其他都是单向命令队列）。
- ✅ 实例级别的 drain 状态（`param_instance.drain_requested`）会在下次巡检中被 `BasInstanceRegistry` 读取，进而影响 allocator 调度。
- ⚠️ **resume（恢复调度）** 走的是同一条路径，kind 换成 `resume`，payload 的 `drain=False`。

---

## 2. 【重启】 —— `reboot`

### 触发条件
机器状态正常（非 draining / unreachable / bad / offline）时显示。

### 完整流程

| # | 阶段 | 位置 | 动作 |
|---|------|------|------|
| ① | 前端触发 | `InstancesView.vue:216` | `issue(row, 'reboot')` → `issueMachineCommand(machineId, 'reboot')` |
| ② | 后端路由 | `bas_machines.py:256` | `machine_command_service.issue(db, machine_id, 'reboot', actor=user)` |
| ③ | 命令服务 | `machine_command_service.py:109-137` | 校验 → 生成 command_id → 写 `ops_machine_command`（status=pending, kind='reboot', 无 payload, TTL=120s） |
| ④ | Agent 拉取 | `ops_agent.py:161-180` | `poll()` 改 dispatched，返回给 agent |
| ⑤ | Agent 执行 | Agent 端 | 本机执行 pipeline 进程重启（supervisor stopProcess + startProcess 或 systemctl restart） |
| ⑥ | Agent 回执 | `ops_agent.py:183-209` | `report ok=true/false` → 改 DB 终态 |
| ⑦ | 前端刷新 | 5s poll | 命令状态更新 |

### 判断
- ⚠️ **reboot 本身不带配置刷新**：它只是重启进程。如果机器上有新的配置版本还没应用，reboot 之后 agent 不会主动拉配置。通常需要先通过 `POST /machines/{id}/deploy`（`cfg_machine_config_service`）下发配置，等 agent 通过 `GET /agent/config`（`agent_config_service.pull()`）拉取到并 `ack` 确认后，再 reboot。

---

## 3. 【配置后重启】 —— `config_restart`

### 触发条件
同 reboot，机器正常态时显示。

### 完整流程

console 端的命令下发、agent 拉取、回执全链路与 reboot **完全相同**，只是 kind 不同：

```
... issue(kind='config_restart') → poll → agent 执行 → report ...
```

Console 侧对 `reboot` 和 `config_restart` **不做任何区分**（payload 都为空，TTL 都是 120s）。

### 判断
- ⚠️ **config_restart 的"配置"语义完全在 agent 侧实现**。Agent 端收到 `config_restart` 后，自行决定是否先调用 `GET /agent/config` 拉取最新配置版本（带 `If-None-Match`），然后重启 pipeline 应用新配置。
- 🔴 如果 agent 端 **没有实现** config_restart 的"先拉配置再重启"逻辑，那这个按钮和 reboot **效果完全一样**。需要确认 agent 端实现。
- 💡 另外，如果想在 console 侧 **保证** 配置同步后再重启，应该走 `POST /machines/{id}/deploy`（cfg_machine_config_service）→ 等 agent `ack` → 再手动 reboot，这比 config_restart 更可控。

---

## 4. 【模型重载】 —— `model_reload`

### 触发条件
1. 机器状态正常（非 draining / unreachable / bad / offline）
2. `supportsModelReload = true`（前端 `commandActions` 第三参数）

展开详情后有 3 个复选框：ASR / LLM / TTS，用 `buildReloadPayload()` 构造 payload。

### 完整流程

| # | 阶段 | 位置 | 动作 |
|---|------|------|------|
| ① | 前端构造 payload | `InstancesView.vue:215` | `payload = buildReloadPayload(reloadModules)` → `{ modules: ['asr','llm'], scope:'all', drain:true, drainTimeoutMs:5000 }` |
| ② | 后端路由 | `bas_machines.py:256` | `machine_command_service.issue(db, machine_id, 'model_reload', payload=payload)` |
| ③ | 命令服务 payload 校验 | `machine_command_service.py:120-121` | **特殊**：`kind == 'model_reload'` 时调用 `_validate_reload_payload()` 校验 payload 结构 |
| ③-1 | 独立长 TTL | `machine_command_service.py:43,51` | **model_reload TTL = 600s（10 分钟）**，因为模型重载涉及下载/加载大权重 |
| ③-2 | 幂等去重 | 同上 | 同机已有 pending/dispatched 的 model_reload → 409 |
| ④ | Agent 拉取 | `ops_agent.py:161-180` | `poll()` 返回 payload，含 modules 列表和 drain 策略 |
| ⑤ | Agent 执行 | Agent 端 | 先可选执行 drain → 卸载旧模型 → 加载新模型权重 → 恢复调度 |
| ⑥ | Agent 回执 | `ops_agent.py:183-209` | `report ok=true/false` |
| ⑦ | 前端刷新 | 5s poll | 注意 TTL 600s 意味着命令可能长时间处于 dispatched 状态 |

### Payload 结构

```typescript
// machines.viewmodel.ts:234-244
{
  modules: string[],        // ['asr', 'llm', 'tts'] 的子集，按规范顺序排列
  scope: 'all' | 'unit',     // 重载范围
  unitIndex: number | null, // unit 模式下的索引
  drain: boolean,            // 默认 true：重载前先排空
  drainTimeoutMs: number    // 默认 5000：排空超时
}
```

### 判断
- ✅ 这是唯一一个 **有 payload 校验 + 独立长 TTL** 的操作。设计上考虑到了模型下载/加载可能很慢。
- ✅ payload 里带 `drain: true` 和 `drainTimeoutMs: 5000`，agent 端先排空再重载，避免处理中途用户请求失败。
- 🔴 `RELOAD_MODULES = ('asr', 'llm', 'tts')`（`machine_command_service.py:54` + `machines.viewmodel.ts:224`）**硬编码了 3 种模块**。如果以后 pipeline 增加了新服务类型（如 Reranker、Embedding），需要同时改后端常量和前端常量。

---

## 5. 【测试】 —— `machine_diagnose`（独立路径，非 reverse-pull）

### 触发条件
展开详情时始终显示独立按钮 `openTest(row)` → 打开 `MachineTestPanel` 抽屉，面板内有"开始测试"按钮。

### 关键区别
这条路径 **不通过 `machine_command_service.issue()` 直接下发用户命令**，而是通过 `POST /machines/{id}/test` 走异步编排：

```typescript
// console/frontend/src/api/machines.ts:93-97
machineTest(machineId, { simulate, timeoutMs })
  → POST /machines/{id}/test
```

### 完整流程

| # | 阶段 | 位置 | 动作 |
|---|------|------|------|
| ① | 前端触发 | `machines.ts:93-97` | `machineTest(machineId, { simulate, timeoutMs })` |
| ② | 后端路由 | `bas_machines.py:300-318` | `await bas_machine_test_service.run_test(db, machine_id, ...)` |
| ③ | 测试服务异步编排 | `bas_machine_test_service.py:203-263` | 四步 |
| ③-1 | 注册态读取 | `run_test:212` | `bas_machine_service.registration_state()` — 读 token / 心跳 / agent 版本 |
| ③-2 | 下发诊断命令 | `run_test:222-229` | `machine_command_service.issue(db, machine_id, 'machine_diagnose', ttl_s=45)` — **注意：kind 是 `machine_diagnose`，不是 health_check！** |
| ③-3 | 同步等待回执 | `run_test:233` | `await command_waiter.command_waiter.wait(command_id, timeout=15s)` — **同步等待，最多 15s** |
| ③-4 | 落库 | `run_test:242` | `apply_diagnostics(db, machine_id, report)` — 写 `bas_instance_registry` 的资源/工作负载补丁 |
| ③-5 | 组装结果 | `run_test:246` | `build_steps()` — 5 步状态 |
| ④ | Agent 端执行 | 同 reverse-pull | 拉取 `machine_diagnose` → 采集 pipeline 状态 / 模型 / 参数 / 资源 / 日志 → report 回 |

### 返回结果结构（5 步面板）

```
1. registration   向注册中心登记             → 始终 pass
2. handshake      Agent 握手 · 心跳 · 版本上报 → pass / pending（无心跳）
3. connectivity   Agent 联通性探测            → pass / fail
4. collection     配置与资源采集               → pass / fail
5. persist        日志与落库                  → pass / fail
```

### 判断
- ✅ 测试是 **"一键编排"**，内部还是用 reverse-pull 通道下发 `machine_diagnose`，但加了 `command_waiter` 同步等待。这是唯一让前端发起请求后 **等待** agent 结果再返回的操作。
- ✅ 返回结构化的 5 步状态面板，比其他命令的"pending/dispatched/succeeded"更丰富。
- ⚠️ **timeout 双层截断**：路由层传 `timeoutMs`，`run_test` 内部 `_clamp_timeout()` 限制为 **5~60s**，命令 TTL 固定 45s。如果 agent 在 NAT 后网络差，15s 等待可能不够。
- 🔴 注意：`health_check`（单服务级检查）和 `machine_diagnose`（整机诊断）是 **两条不同路径**：
  - `health_check` — 走 `POST /machines/{id}/commands`，TTL 默认 120s，适合快速单服务检查
  - `machine_diagnose` — 走 `POST /machines/{id}/test` 内部编排，TTL 45s，采集全量

---

## 汇总对比表

| 操作 | Command Kind | 有 Payload | 有特殊 TTL | Agent→Console 主动回调 | Console 同步等待 | 核心 Console 服务 | 独立路径 |
|------|-------------|-----------|-----------|----------------------|-----------------|------------------|---------|
| 排空 | `drain` | ❌ | 120s | ✅ `/instances/drain` 双路径 | ❌ | `machine_command_service` | 命令队列 |
| 重启 | `reboot` | ❌ | 120s | ❌ | ❌ | `machine_command_service` | 命令队列 |
| 配置后重启 | `config_restart` | ❌ | 120s | ❌ | ❌ | `machine_command_service` | 命令队列 |
| 模型重载 | `model_reload` | ✅ modules/drain/scope | **600s** | ❌ | ❌ | `machine_command_service` | 命令队列 |
| 测试 | `machine_diagnose`（内部） | ❌ | 45s | ❌ | ✅ command_waiter 15s | `bas_machine_test_service` | 异步编排 |

---

## 关键判断建议

1. **config_restart 是否真的比 reboot 好取决于 agent 端实现** —— Console 端完全不区分两者，都是空 payload 下发同一条命令队列。如果 agent 端没有实现"先拉 config 再重启"的额外逻辑，这两个按钮效果完全一样。

2. **drain 是唯一有双路径同步的操作** —— 设计上更严谨：agent 执行本机排空 + 主动回调 console 的 DB 和内存注册表，不依赖巡检周期同步。

3. **machine_diagnose 的超时窗口可能需要调优** —— 命令 TTL 45s，等待超时 15s，`_clamp_timeout` 上限 60s。在弱 NAT 网络下可能不够。可以考虑让用户在面板上直接看到诊断耗时后再调参。

4. **"先保证配置同步再重启"的强语义应该走 deploy→ack→reboot 三步** —— 不要依赖 config_restart 隐式行为。Console 侧可以封装一个新命令 kind（如 `push_config_and_reboot`）来强绑定这两步，避免 agent 端实现不一致。

5. **RELOAD_MODULES 硬编码问题** —— `('asr', 'llm', 'tts')` 在前后端各写一份。如果 pipeline 以后增加 Reranker / Embedding / 其他服务类型，会漏改。建议从 agent 的 workloads 上报动态生成可重载模块列表。

---

## 涉及的关键文件索引

### 前端

| 文件 | 职责 |
|------|------|
| `console/frontend/src/views/InstancesView.vue` | 机器管理主页面，展开详情时显示 5 个操作按钮 |
| `console/frontend/src/views/machines.viewmodel.ts` | `CommandKind` 类型、`commandActions()` 按钮生成、`buildReloadPayload()` |
| `console/frontend/src/api/machines.ts` | `issueMachineCommand()` / `listMachineCommands()` / `machineTest()` API |
| `console/frontend/src/components/proto/MachineTestPanel.vue` | 测试面板组件（5 步状态 + 诊断详情） |

### 后端

| 文件 | 职责 |
|------|------|
| `console/backend/app/services/machine_command_service.py` | 命令下发 `issue()` / 拉取 `poll()` / 回执 `report()` / 超时收敛 `expire_stale()` |
| `console/backend/app/services/bas_machine_test_service.py` | 测试面板编排：`run_test()` → 5 步状态 |
| `console/backend/app/services/deploy_agent_sync_service.py` | Deploy Sync 内部编排：`pipeline_inspect` + `machine_diagnose` + 模型同步 |
| `console/backend/app/services/agent_config_service.py` | Agent 配置拉取 `pull()` / ack 回执 `ack()` / 目标渲染 `render_target()` |
| `console/backend/app/services/cfg_machine_config_service.py` | 用户侧配置下发 `deploy()`（push / rollback） |
| `console/backend/app/services/restart_runner.py` | Supervisor 重启流程，等待 RUNNING 态 60s 超时 |
| `console/backend/app/services/supervisor_client.py` | Unix Socket 上的 XML-RPC 客户端，仅暴露 stopProcess / startProcess |
| `console/backend/app/services/ops_instance_monitor.py` | 常驻巡检 + `BasInstanceRegistry` 内存注册表 |
| `console/backend/app/routers/bas_machines.py` | 用户侧路由：`POST /machines/{id}/commands`、`POST /machines/{id}/test` |
| `console/backend/app/routers/ops_agent.py` | Agent 侧路由：`GET /agent/commands`、`POST /agent/commands/{id}/report`、`POST /agent/instances/drain` |
| `console/backend/app/models/ops_machine_command.py` | 命令表 `ops_machine_command` 定义 |