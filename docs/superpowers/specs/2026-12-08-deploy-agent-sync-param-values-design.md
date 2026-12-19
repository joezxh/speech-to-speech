# Deploy Agent Sync 参数值同步设计

> 日期：2026-12-08
> 状态：设计已确认，待实现
> 范围：`console/backend/deploy_agent_sync_service.py` 扩展 + `DeployView.vue` 同步反馈增强
> 不动 speech-to-speech 引擎包，不改 agent command 协议

---

## 1. 背景与目标

### 1.1 现状

Deploy params Tab 展示的参数值来自 `GET /machines/{id}/config` → `cfg_machine_config_service.config_view(db, machine_id)`。它遍历 catalog entries()（即 publish_flow_service.entries()）逐行构造：

| 字段 | 来源 | 代码位置 |
|---|---|---|
| key / stage / backend / effect / exposure / risk / anchor / default / what / type / choices | catalog entry | cfg_machine_config_service.py:L122-L148 |
| **expected** | profile live 渲染值 → catalog entry.default → cfg_param_schema_service.default_for_key | cfg_machine_config_service.py:L63-L87 |
| **actual** | DB `CfgMachineValue.actual_value` | cfg_machine_config_service.py:L111-L116 |
| drift | actual != expected（actual 为 None 时不算 drift） | cfg_machine_config_service.py:L132 |

**CfgMachineValue 唯一写入方**是 agent 心跳主动上报 `POST /api/v1/agent/config/report` → `agent_config_service.report_values()` → `CfgMachineConfigRepository(db).upsert_report(machine_id, filtered)`（agent_config_service.py:L262-L268）。

**Agent sync 按钮当前做了什么**：`deploy_agent_sync_service.run_agent_sync` 跑三段 —— pipeline_inspect / model_sync / machine_diagnose，构建 associations / summary / missing，写 DeployAgentSyncRun，**不写 CfgMachineValue**。前端 doAgentSync() 之后会重新调 view()/drift() 刷新 rows.value，但 actual 列仍是旧的。

**一个好消息**：catalog keys 和 params Tab rows **结构上已经严格一一对应**——`config_view()` 直接遍历 entries().values()（cfg_machine_config_service.py:L122），天然 1:1，不存在对不齐的情况。

### 1.2 目标

1. Agent sync 按钮点击后，从 pipeline 端拉取运行时参数值，写入 `CfgMachineValue.actual_value`，前端 params Tab 的 actual 列立即刷新为正确值。
2. 拉取值的规则：优先使用 machine_diagnosis 返回的 `pipeline.params`（flatten 的运行时配置键值），复用已有的 `_is_stage_param_key` 过滤掉非 stage param 键（pipelines.xxx, runtime.xxx, models）。
3. Catalog 声明了但 pipeline 没配置的参数 → actual=null，不写 CfgMachineValue。params Tab 展示"运行时未显式配置"。
4. 清理旧数据：Agent sync 前先删除该机器上、本次拉取值中不存在的 CfgMachineValue 行。
5. 同步后自动校验 catalog ↔ actual 的对应关系，差异写入 syncRun 返回，前端在 Agent sync 浮层中展示。
6. 前端 params Tab 与 catalog Tab 的键集合天然 1:1，额外加一个运行时断言即可。

### 1.3 非目标

- 不动 speech-to-speech 引擎包（不新增 command kind、不改 arguments metadata）。
- 不改变 expected 的来源优先级（profile → catalog default → cfg_param_schema_service.default_for_key）。
- 不做 catalog entries 本身的 CRUD（那是参数元数据管理页面的工作）。
- 不改变心跳上报的语义（心跳继续作为"兜底刷新"存在）。

---

## 2. 架构

### 2.1 改动文件

| 文件 | 改动类型 | 改动量 |
|---|---|---|
| `console/backend/app/services/deploy_agent_sync_service.py` | 新增 persist 步骤 + 校验步骤 | ~80 行 |
| `console/backend/tests/unit/test_deploy_agent_sync_service.py`（已有） | 扩展用例 | ~100 行 |
| `console/frontend/src/views/DeployView.vue` | 同步结果面板扩展 | ~60 行（CSS + 模板） |
| `console/frontend/src/api/machineConfig.ts` | 可能需要扩展 AgentSyncRun 类型 | ~15 行 |

不动 speech-to-speech 包，不动 ops_agent.py（心跳上报端点），不动 cfg_machine_config_service.py。

### 2.2 run_agent_sync 新增 persist + verify 步骤

当前结构：

```
run_agent_sync:
  _pull_pipeline_inspect   → pipeline_result, pipe_degraded
  _pull_model_sync         → model_sync, model_degraded
  _pull_machine_diagnose   → diagnose_result, diag_degraded
  _build_associations      → associations, missing
  写 DeployAgentSyncRun + commit
```

目标结构：

```
run_agent_sync:
  _pull_pipeline_inspect   → pipeline_result, pipe_degraded
  _pull_model_sync         → model_sync, model_degraded
  _pull_machine_diagnose   → diagnose_result, diag_degraded
  ───── 新增 ─────
  _persist_actual_params   → {written: int, stale_deleted: int}
    ├── 从 diagnose_result 里取 params dict（优先级：machine_diagnose.pipeline.params → deployment.runtime params → workload params_json）
    ├── 复用 _is_stage_param_key 过滤
    ├── 过滤 secret keys（复用 agent_config_service.secret_keys_filtered）
    ├── CfgMachineConfigRepository(db).upsert_report(machine_id, filtered_values)
    ├── clear_stale: DELETE CfgMachineValue WHERE machine_id=? AND param_key NOT IN (filtered_values.keys())
  _verify_catalog_vs_actual → {uncovered: [], unmapped: [], drift_count: int}
    ├── catalog_keys = publish_flow_service.entries().keys()
    ├── actual_keys  = CfgMachineConfigRepository(db).keys_of(machine_id)
    ├── uncovered    = catalog_keys - actual_keys  # catalog 声明了但 pipeline 没配
    ├── unmapped     = actual_keys  - catalog_keys  # pipeline 配了但 catalog 没声明
    ├── drift_count  = cfg_machine_config_service.drift(db, machine_id)['drift_count']
  ───── ───── ─────
  _build_associations (改造: params_out 追加 hasActual)
  写 DeployAgentSyncRun + commit
```

### 2.3 syncRun 返回结构扩展

AgentSyncRun.summary.params 是 int（已上报参数计数），现在扩展为：

```python
summary = {
  pipelines: int,
  models: int,
  services: int,
  params: int,              # pipeline.params 过滤后的键数（已有）
  uncovered_catalog: int,   # ← 新增：catalog 有但 pipeline 没配
  unmapped_params: int,     # ← 新增：pipeline 有但 catalog 没（已有 missing.unmappedParams）
  drift_count: int,         # ← 新增：agent-sync 完成后的漂移计数
  modelSync: { added, changed, drift },  # 已有
  missing: {
    unregisteredModels: [],      # 已有
    unregisteredServices: [],    # 已有
    unmappedParams: [],          # 已有
    uncoveredCatalog: [],        # ← 新增：catalog 键列表
  },
  degraded: { ... },  # 已有
}
```

前端 AgentSyncRun TypeScript 类型同步扩展（machineConfig.ts）。

### 2.4 错误处理与降级

| 场景 | 处理 |
|---|---|
| machine_diagnose 失败（engine 不可达） | filtered_values = {}，upsert_report 空 dict → 无 CfgMachineValue 写入，stale 清理也跳过。sync status=partial，degraded.diagnose 保留。 |
| diagnose_result.pipeline.params 为空 dict | 同上面场景。 |
| secret_keys_filtered 把所有键都过滤掉了 | filtered_values = {}，同上面场景。 |
| CfgMachineConfigRepository 写入异常 | try/except，写 errors.append("persist_actual: ...")，不阻断后续步骤。sync status=partial。 |
| publish_flow_service.entries() 抛异常 | catalog_keys = set()，uncovered_catalog = actual_keys，unmapped_params = actual_keys（保守：宁可多报 unmapped 也不伪造 uncovered）。 |

### 2.5 清理 stale 的边界

"清理旧数据"的精确定义：

- agent-sync 前，先计算 `filtered_values.keys()`（本次 pipeline 实际上报的 stage param 键集合）。
- 然后 `DELETE FROM cfg_machine_value WHERE machine_id = ? AND param_key NOT IN (:keys)`。
- 最后 upsert 本次拉到的键。

**为什么先删再 upsert，不是相反**：如果先 upsert 再删"不在本次 keys 里的"，会把刚 upsert 进去的也删了——必须先删 stale、再 upsert 覆盖。

**与心跳的竞态**：心跳 15s 间隔，agent-sync 最长 45s。最坏情况：agent-sync 开始 → 心跳写入某些键 → agent-sync 删了这些键。解决：upsert_report 本身是 replace 语义（同键重复写入不会产生新行），删除只删"本次 filtered_keys 以外的"——心跳写入的键如果恰好在 filtered_keys 里（大概率），不会被删。极小概率心跳刚写入了一个不在本次 filtered_keys 里的键（engine 配置文件变了但 agent-sync 没拉到），这时候删掉反而是正确行为。

---

## 3. 前端改动

### 3.1 DeployView.vue

Agent sync 浮层（`.sync-detail` 那个弹出 panel）扩展两块内容：

**a. Summary 区扩展**（原在 sync-detail-inner 里的 summary 行）：

```html
<!-- 原有：pipelines X · models Y · services Z · params N -->
<!-- 新增追加 -->
· {{ t('deploy.agentSync.summary.catalogTotal') }} <b>{{ syncResult.summary?.catalogTotal ?? 0 }}</b>
· {{ t('deploy.agentSync.summary.uncovered') }} <b>{{ syncResult.summary?.uncoveredCatalog ?? 0 }}</b>
· {{ t('deploy.agentSync.summary.drift') }} <b>{{ syncResult.summary?.driftCount ?? 0 }}</b>
```

**b. 新增"校验详情"块**（在 missing / degraded 的 tip-box 旁边或下方）：

- uncoveredCatalog 非空 → 显示一个 warn tag + tip，列出 catalog 声明但 pipeline 没配的键（每 key 一行，前 20 条，更多用 `... +N`）。
- unmappedParams 非空 → 已经有了，不动。
- drift_count > 0 → 显示 drift tag + 跳转到 params Tab 的链接（`@click="tab='params'"`）。

**c. 状态 tag 分级**：

```
syncResult.status 已有的三态：
  ok = 全量 pipeline_inspect / model_sync / machine_diagnose 成功 + uncoveredCatalog=0
  partial = 任意 degraded 存在 或 uncoveredCatalog>0
  failed = pipeline_inspect 直接失败、模型注册失败等严重情况
```

### 3.2 machineConfig.ts

AgentSyncRun.summary 和 missing 字段扩展：

```typescript
summary: {
  pipelines: number
  models: number
  services: number
  params: number
  catalogTotal?: number       // 新增
  uncoveredCatalog?: number   // 新增
  driftCount?: number         // 新增
  missing: { ... }            // 已有
  modelSync: { ... }          // 已有
}
missing: {
  unregisteredModels: string[]
  unregisteredServices: string[]
  unmappedParams: string[]
  uncoveredCatalog?: string[]  // 新增
}
```

---

## 4. 测试覆盖

### 4.1 后端 pytest

| 用例 | 要点 |
|---|---|
| test_persist_writes_actual_values | diagnose_result.pipeline.params 有 5 个 stage param 键 → CfgMachineValue 有 5 行 actual_value |
| test_persist_filters_non_stage_keys | pipelines.xxx、runtime.xxx、models 出现在 params 里 → 不落 CfgMachineValue |
| test_persist_filters_secrets | api_key 类键 → 不落 CfgMachineValue（复用 secret_keys_filtered） |
| test_persist_clears_stale | 机器原来有 3 个 CfgMachineValue，本次 diagnose 只返回 2 个键 → 删 1，upsert 2，最终 2 行 |
| test_persist_on_empty_params | diagnose_result.pipeline.params={} → CfgMachineValue 全清 |
| test_verify_uncovered_catalog | catalog 有 100 键，pipeline 只上报了 70 个 → summary.uncoveredCatalog=30 |
| test_verify_unmapped_params | pipeline 上报了 5 个 catalog 没有的键 → missing.unmappedParams=5 |
| test_full_agent_sync_flows_values_to_params_tab | run_agent_sync → GET /machines/{id}/config → MachineParamRow.actual 全部非空且值正确 |

### 4.2 前端 vitest

- 构造 mock AgentSyncRun（含 summary.uncoveredCatalog, missing.uncoveredCatalog），验证浮层渲染。
- 验证 drift_count > 0 时显示跳转 params Tab 的链接。

### 4.3 浏览器实测

- localhost:3000/console/deploy → 点 Agent sync → 观察浮层内新字段。
- 切到 params Tab → actual 列应全部有值。
- 切到 catalog Tab → 确认键集合与 params Tab 一致（天然 1:1，主要是跑一遍流程不报错）。

---

## 5. 实现计划概要

按优先级排序（后续进入 writing-plans 时拆成细粒度 Task）：

1. 后端 `deploy_agent_sync_service.py` 扩展 persist + verify（核心逻辑）
2. 后端测试用例（核心逻辑 + 回归）
3. 前端 `machineConfig.ts` 类型扩展
4. 前端 `DeployView.vue` 同步反馈增强
5. 浏览器验证全链路

---

## 6. 风险与边界备忘

| 风险 | 缓解 |
|---|---|
| diagnose_result.pipeline.params 为空 | 已有 degraded 语义，sync status=partial，不阻断其他阶段 |
| 清理 stale 与心跳的竞态 | 删除逻辑限定在"本次拉取值之外"，心跳写入在 filtered_keys 内的键不会被删；极小概率心跳写入了 filtered_keys 外的键反而是正确清理 |
| catalog entries() 与 machine_diagnosis 的键名不完全对齐 | catalog entries 是 stage.backend.xxx.xxx 全限定名；pipeline.params 是 yaml flatten 后同样的全限定名。_is_stage_param_key 只过滤 pipeline. / runtime. 前缀，不会破坏对齐 |
| 不排除某些参数在特定 backend 里名称不同 | 这是 catalog 元数据维护的责任（unmappedParams 会暴露出来），不是 agent-sync 的问题 |
| 单 agent 多 pipeline 实例场景 | 当前机器绑定单个 pipeline 实例（machine_diagnose.pipeline.params 已聚合），暂不考虑 |
