---
name: console-agent-sync-persist
description: 在 deploy_agent_sync_service.run_agent_sync 的 persist 阶段插入运行时参数值落库与 catalog-vs-actual 差集校验。当需要扩展 agent-sync 以持久化 pipeline 诊断回执、清理旧 CfgMachineValue、或在 sync 结果中追加 uncoveredCatalog/unmappedParams/drift 校验时触发。不要用它改 speech-to-speech 引擎包或 agent command 协议。
---

# Console Agent-Sync Persist + Verify Pattern

## 触发条件

在本仓库（speech-to-speech-src）中，当你需要：
- Agent sync 按钮点击后，把 pipeline 端运行时参数值写进 Console 的 `CfgMachineValue` 表
- 在 sync 结果里追加 catalog ↔ actual 参数集合的差集校验
- 清理某台机器上不再使用的 `CfgMachineValue.actual_value` 旧数据

时使用本 skill。本 skill 不动 speech-to-speech 引擎包、不改 agent command 协议，全部在 Console backend 内部完成。

---

## 核心 Pattern（5 步）

### Step 1：确认 payload 数据源

agent-sync 的三段拉取（`_pull_pipeline_inspect` / `_pull_model_sync` / `_pull_machine_diagnose`）已经返回了足够信息：

```python
diagnose_result  # = _pull_machine_diagnose(db, machine_id, token)[0]
# 其中 diagnose_result["pipeline"]["params"] 是 pipeline 运行时的 flatten 全量参数键值 dict
# diagnose_result["deployment"]["runtime"] 是 YAML/supervisor 运行时
```

**不要新增 agent command**（如 `params_dump`）。直接复用 `diagnose_result`。

### Step 2：三个辅助函数（deploy_agent_sync_service.py）

```python
def _extract_params_from_diagnose(diagnose_result) -> dict[str, Any]:
    """优先级：diagnose.pipeline.params → diagnose.deployment.runtime，dict merge。"""

def _persist_actual_params(db, machine_id, diagnose_result) -> dict[str, int]:
    """1) 过滤非 stage param 键（_NON_PARAM_PREFIXES = ("pipelines.", "runtime.") + _NON_PARAM_KEYS = {"models"} 与 _build_associations 同口径）
       2) agent_config_service.secret_keys_filtered 过滤密钥
       3) 先删 stale：DELETE CfgMachineValue WHERE machine_id=? AND param_key NOT IN (本次 keys)
       4) repo.upsert_report(machine_id, safe_params)
       5) 返回 {written, stale_deleted}
       异常时 return {"written": 0, "error": ...} 并 db.rollback()"""

def _verify_catalog_vs_actual(db, machine_id) -> dict[str, Any]:
    """catalog_keys = publish_flow_service.entries().keys()
       actual_keys  = CfgMachineConfigRepository(db).keys_of(machine_id)
       uncovered_catalog = sorted(catalog_keys - actual_keys)  # catalog 有 pipeline 没配
       unmapped_params   = sorted(actual_keys - catalog_keys)  # pipeline 有 catalog 没声明
       drift_count = cfg_machine_config_service.drift(db, machine_id)["drift_count"]
       返回 dict 含以上所有字段"""
```

### Step 3：扩展 Repository（cfg_machine_config_repository.py）

加一个查询方法：

```python
def keys_of(self, machine_id: str) -> set[str]:
    rows = self.session.scalars(
        select(CfgMachineValue.param_key).where(
            CfgMachineValue.machine_id == machine_id,
        )
    ).all()
    return {str(k) for k in rows}
```

### Step 4：run_agent_sync persist 段改造

在 `_pull_machine_diagnose` 之后、`_build_associations` 之前插入：

```python
current_stage = "persist"
_advance_progress(machine_id, "persist", "running")

# ── 1. persist actual params ──
try:
    persist_info = _persist_actual_params(db, machine_id, diagnose_result)
except Exception as exc:
    persist_info = {"written": 0, "stale_deleted": 0}
    errors.append(f"persist_actual: {type(exc).__name__}: {exc}")

# ── 2. verify catalog vs actual ──
try:
    verify_info = _verify_catalog_vs_actual(db, machine_id)
except Exception as exc:
    verify_info = {"catalog_total": 0, "actual_reported": 0,
                   "uncovered_catalog": [], "unmapped_params": [], "drift_count": 0}
    errors.append(f"verify_catalog: {type(exc).__name__}: {exc}")

# ── 3. associations（已有）+ missing 追加 uncoveredCatalog ──
associations, missing = _build_associations(db, machine_id, pipeline_result, diagnose_result, model_sync)
missing["uncoveredCatalog"] = verify_info["uncovered_catalog"]
```

然后 summary 扩展 + status 判定追加 uncoveredCatalog：

```python
summary = {
    # ... 已有字段 ...
    "catalogTotal": verify_info["catalog_total"],
    "uncoveredCatalog": len(verify_info["uncovered_catalog"]),
    "driftCount": verify_info["drift_count"],
    "persistWritten": persist_info.get("written", 0),
    "persistStaleDeleted": persist_info.get("stale_deleted", 0),
}

any_uncovered = len(verify_info["uncovered_catalog"]) > 0
if not any_degraded and not any_missing and not any_uncovered:
    status = "ok"
```

### Step 5：前端同步反馈扩展（可选）

后端 summary/missing 结构扩展后，前端 AgentSyncRun TypeScript 类型和 DeployView.vue 同步结果浮层需要同步：
- `machineConfig.ts`：`summary` 追加 `catalogTotal? / uncoveredCatalog? / driftCount? / persistWritten? / persistStaleDeleted?`；`missing` 追加 `uncoveredCatalog?: string[]`；`AgentSyncAssociations.params` 追加 `hasActual?: boolean`
- `DeployView.vue`：sync-detail 浮层 summary 预览追加新字段，tooltip 展开 persist 明细，新增 uncoveredCatalog warn tip（最多列 20 个 key），degraded 后追加 drift→params Tab 跳转链接
- `zh-CN/deploy.ts` + `en-US/deploy.ts`：`agentSync.summary` + `agentSync.missing` 追加新文案键

---

## 边界条件 & 错误处理

| 场景 | 处理 |
|---|---|
| machine_diagnose 失败（engine 不可达） | `diagnose_result = {}` → `filtered_values = {}` → 不写 CfgMachineValue → persistWritten=0 → sync status=partial（已有 degraded 标记保留） |
| diagnose_result.pipeline.params 为空 dict | 同上 |
| secret_keys_filtered 把所有键都过滤掉 | 同上（written=0，无实际落库） |
| CfgMachineConfigRepository.upsert_report 异常 | try/except，errors.append，status=partial，db.rollback() |
| publish_flow_service.entries() 抛异常 | catalog_keys = set()，uncovered_catalog = actual_keys（保守：宁可多报 uncovered 也不伪造 unmapped） |
| 清理 stale 与心跳的竞态 | 心跳 15s 间隔，agent-sync 最长 45s。删除逻辑限定在"本次拉取值以外"，心跳写入的键如果恰好在本次 keys 里（大概率），不会被删。极小概率心跳刚写入了一个不在本次 keys 里的键——这反而是正确清理 |

---

## 验证 Checklist

- [ ] `deploy_agent_sync_service.py` 三个新函数 + run_agent_sync persist 段改造
- [ ] `cfg_machine_config_repository.py` 新增 `keys_of(machine_id)` 方法
- [ ] 后端 pytest（至少覆盖 persist 过滤、stale 清理、verify 差集、run_agent_sync 端到端）
- [ ] 前端 type-check（`vue-tsc --noEmit`）无类型错误
- [ ] 浏览器实测：Agent sync → 浮层显示新字段（Catalog 声明/未显式配置/漂移/本次写入/清理旧值） → 切 params Tab 确认 actual 列非空行数量与 persistWritten 一致 → Console 无 JS error
- [ ] speech-to-speech 引擎包零改动
- [ ] agent command 协议零改动
- [ ] 心跳上报端点 `POST /agent/config/report` 零改动
- [ ] `config_view()` 返回结构零改动（前端 rows.value 消费契约不变）

---

## 关键文件索引

| 文件 | 职责 |
|---|---|
| `console/backend/app/services/deploy_agent_sync_service.py` | run_agent_sync 主流程 + 三个辅助函数 |
| `console/backend/app/repositories/cfg_machine_config_repository.py` | `upsert_report`（已有）+ `keys_of`（新增） |
| `console/backend/app/services/agent_config_service.py` | `secret_keys_filtered`（复用） |
| `console/backend/app/services/cfg_machine_config_service.py` | `drift(db, machine_id)["drift_count"]`（复用） |
| `console/backend/app/services/publish_flow_service.py` | `entries()`（复用） |
| `console/backend/app/models/cfg_machine_config.py` | `CfgMachineValue` ORM 模型 |
| `console/backend/tests/unit/test_deploy_agent_sync_service.py` | pytest |
| `console/frontend/src/api/machineConfig.ts` | AgentSyncRun TypeScript 类型 |
| `console/frontend/src/views/DeployView.vue` | 同步结果浮层 |
| `console/frontend/src/i18n/locales/zh-CN/deploy.ts` | 中文文案 |
| `console/frontend/src/i18n/locales/en-US/deploy.ts` | 英文文案 |

## 设计文档（长格式）

详细设计请见仓库内已提交的 spec：

```
docs/superpowers/specs/2026-12-08-deploy-agent-sync-param-values-design.md
docs/superpowers/plans/2026-12-08-deploy-agent-sync-param-values.md
```
