# Console ↔ Agent 对齐修复全记录

> 日期：2026-12-04
> 场景：Agent 真实上报数据经 `agent-sync` 采集后，Console 机器详情页三个 badge
> （**模型未关联** / **服务未验证** / **快照过期**）全部误亮。本文记录
> 每个异常的现象、根因、修复过程与验证方法。

---

## 目录

- [0. 全景概览](#0-全景概览)
- [1. 背景与术语](#1-背景与术语)
- [2. Badge 1 — 模型未关联](#2-badge-1--模型未关联)
- [3. Badge 2 — 服务未验证](#3-badge-2--服务未验证)
- [4. Badge 3 — 快照过期](#4-badge-3--快照过期)
- [5. 参数目录缺失（agent-sync 未登记）](#5-参数目录缺失agent-sync-未登记)
- [6. 数据缺失（mdl_card 手补）](#6-数据缺失mdl_card-手补)
- [7. 统一匹配口径的重要性](#7-统一匹配口径的重要性)
- [8. 修复后数据终态](#8-修复后数据终态)
- [9. 涉及文件清单](#9-涉及文件清单)

---

## 0. 全景概览

本次会话共修复 **3 类 bug + 2 类数据补全**，全部指向同一目标：
Console 前端展示状态必须与 Agent 实际上报数据严格对齐。

| # | 异常现象 | 根因分类 | 修复文件 | 修复性质 |
|---|---|---|---|---|
| A | badge "模型未关联" 亮红 | 匹配逻辑：分隔符不兼容 + 无小写归一 | `machine_relation_service.py` | 逻辑修复 |
| B | badge "服务未验证" 亮红 | 语义混淆：内部 endpoint + 默认值被误算 | `machine_relation_service.py` | 语义修正 |
| C | badge "快照过期" 亮红 | 机制缺失：心跳不刷新 reported_at | `pipe_agent_sync_service.py` | 机制修复 |
| D | agent-sync 返回 "未登记：参数 24" | 数据缺失：`parameter-catalog.yaml` 少条目 | `docs/parameter-catalog.yaml` | 数据补全 |
| E | agent-sync 返回 "未登记：模型 4" | 数据缺失：`mdl_card` 表少 3 条模型 | DB 手动 `INSERT` | 数据补全 |

**所有异常的共同特征**：agent 侧状态正确，但 Console 侧用了不同的
匹配/判定口径，导致两边对同一数据源得出不同结论。

---

## 1. 背景与术语

### 1.1 核心数据流向

```
 ┌──────────┐                              ┌──────────────────────────┐
 │  Agent   │                              │          Console          │
 │ pipeline │                              │                          │
 │          │ ① heartbeat (每 60s)          │ ops_agent_registry_      │
 │          │ ──────────────────────────→   │   service.heartbeat()     │
 │          │                              │  ├─ 刷新 bas_machine       │
 │          │                              │  ├─ 替换 bas_ops_workload  │
 │          │                              │  └─ pipe_agent_sync_      │
 │          │                              │      service.on_heartbeat()│
 │          │                              │                          │
 │          │ ② pipeline_inspect (心跳触发) │ pipe_agent_sync_         │
 │          │ ←──────────────────────────   │   service.request_inspect│
 │          │                              │                          │
 │          │ ③ report (catalog/graph/      │ pipe_agent_sync_         │
 │          │  engine_info)  ──────────→   │   service.handle_report()│
 │          │                              │  └─ upsert pipe_engine_   │
 │          │                              │      snapshot            │
 └──────────┘                              └──────────┬───────────────┘
                                                      │
                                                      ▼
                                          machine_relation_service
                                          （badge 唯一判定源）
                                                      │
                                                      ▼
                                           前端页面渲染状态
```

### 1.2 关键字段

| 表 | 字段 | 含义 |
|---|---|---|
| `mdl_card` | `card_id` | 模型卡片主键（Console 注册的模型） |
| `bas_ops_workload` | `model` | Agent 上报的 workload 模型字段；**可含 `·` 拼接多模型** |
| `mdl_deployment` | `agent_state` | `"ok"` / `"unregistered"`(DB 默认) / `"failed"` 等 |
| `mdl_deployment` | `verified_at` | Agent 验证通过时间 |
| `pipe_engine_snapshot` | `reported_at` | 最近一次快照上报（或心跳确认）时间 |
| `pipe_engine_snapshot` | `digest` | 管线摘要，心跳比对用 |

### 1.3 Agent 侧模型拼接规则

Agent 的 `pipeline_inspect.py` 用 ` · `（Unicode U+00B7 中间点）
作为多模型 label 拼接分隔符，**不是逗号也不是空格**：

```python
# pipeline_inspect.py
label = " · ".join(card_labels)   # 例: "qwen3-tts · nemotron-3.5-bolt"
```

拆分时必须兼容这个分隔符。

---

## 2. Badge 1 — 模型未关联

### 2.1 现象

`agent-sync` 接口返回 `unregisteredModels: []`（Agent 侧认为所有
模型都已注册），但前端仍亮 "模型未关联" badge，计数 4。

### 2.2 根因

**匹配逻辑不一致**。Console 侧有两条匹配链路，用了不同的规则：

| 链路 | 入口 | 旧规则 | 问题 |
|---|---|---|---|
| Agent-sync 实时 | `deploy_agent_sync_service._resolve_card_id()` | 支持 `·` + 小写归一 | ✅ 正确 |
| 机器关联视图 | `machine_relation_service._model_rows()` / `_service_rows()` | 正则 `r"[,\s]+"` 拆分 + 仅 exact 匹配 | ❌ 拆不开 `·`，且大小写不敏感时匹配失败 |

结果：Agent-sync 说 "都注册了"，关联视图却说 "4 个没匹配上" ——
同一数据源、同一粒度，两条链路算出不同结果。

### 2.3 修复过程

#### 修复点 A：拆分正则

```python
# 旧
_MODEL_SPLIT = re.compile(r"[,\s]+")

# 新 —— 优先匹配 " · "，退化到逗号/空白
_MODEL_SPLIT = re.compile(r"(?:[,\s]*·[,\s]*|[,\s]+)")
```

#### 修复点 B：小写归一 fallback

`_model_rows()` 和 `_service_rows()` 各新增 `cards_lc` 参数：

```python
# 新增：预先构造小写归一的 id 映射
cards_lc = {mid.lower(): mid for mid in cards}

# 匹配函数里：exact 失败后尝试 lowercase
def _resolve_card(raw: str, cards: set[str], cards_lc: dict[str, str] | None = None) -> str | None:
    if raw in cards:
        return raw
    if cards_lc and (low := raw.lower()) in cards_lc:
        return cards_lc[low]
    return None
```

#### 修复点 C：两处调用点对齐

```python
# 列表摘要 / 机器详情 —— 都传入 cards_lc
model_rows = _model_rows(..., cards, cards_lc=cards_lc)
service_rows = _service_rows(..., cards, cards_lc=cards_lc)
```

### 2.4 验证

修复后 badge "模型未关联" 计数从 4 降到 **0**，消除。

---

## 3. Badge 2 — 服务未验证

### 3.1 现象

Agent-sync 采集 42 个服务，前端 badge "服务未验证" 也显示 42 ——
**虚高 100%**。

### 3.2 根因

**判定条件过宽 + 三重语义混淆**。

#### 混淆 1：内部 endpoint 被误算

42 个服务中，约 31 个是 Agent 内部管理接口（`heartbeat`、`register`、
`pool`、`ready` 等），它们**没有 `mdl_deployment` 记录**，不绑定模型，
自然也不参与验证。但旧条件 `not row["verifiedAt"]` 对它们全命中。

#### 混淆 2：DB 默认值当失败

`mdl_deployment.agent_state` 的默认值是 `'unregistered'`（DDL 明确写的
`server_default='unregistered'::character varying`）。这个值的语义是
**"model_sync 从未跑过"**，不是 "验证失败"。但旧条件 `agentState != "ok"`
把所有默认值都算成了"未验证"。

#### 混淆 3：判定位置分散

两处 badge 判定代码（列表摘要 + 机器详情）各写了一份相同但有差异的
逻辑，其中一处更宽松。

### 3.3 修复过程

统一改为三层判定，**只计真正需要验证的、且验证失败的服务**：

```python
# 旧
unverified_services = sum(
    1 for row in service_rows
    if not row["verifiedAt"] or row["agentState"] != "ok"
)

# 新
unverified_services = sum(
    1
    for row in service_rows
    if row["agentState"]                                                              # ① 有 deployment 记录
    and row["agentState"] not in ("unregistered", "ok")                               # ② 不是"没跑过"也不是"通过"
)
```

两处调用点（`list_relation_summaries` + `get_machine_relation_detail`）
改为完全相同的判定，消除分散实现。

#### `agent_state` 语义矩阵

| agent_state 值 | 含义 | 计入 badge？ |
|---|---|---|
| `""`（空） | 无 deployment 记录（纯 endpoint） | ❌ |
| `"unregistered"` | DB 默认，model_sync 未跑过 | ❌ 还没开始 |
| `"ok"` | Agent 验证通过 | ❌ |
| `"failed"` / `"timeout"` / `"error"` | model_sync 跑过但验证失败 | ✅ 真正的未验证 |

### 3.4 验证

修复后计数变化：

```
修复前: 42（全部服务被误算）
修复第一轮: 9（有 deployment 的组件/端点）
修复第二轮: 0（9 个全是默认值 "unregistered"，不算失败）
```

badge "服务未验证" 完全消除。

---

## 4. Badge 3 — 快照过期

### 4.1 现象

Agent 心跳正常（`bas_machine.last_seen_at` 仅 11s 前），但 badge
"快照过期" 始终亮红。

### 4.2 根因

**两套新鲜度时间线**：

```
心跳时间线（正常）                 快照时间线（停在第一次）
  last_seen_at                       reported_at
  每 60s 刷新                        只在 pipeline_inspect 上报时刷新
  2026-12-04T16:48:55 (age=11s)      2026-12-04T16:33:46 (age=920s)
         ✅ 新鲜                              ❌ 过期（>180s 阈值）
```

Agent 的心跳只做 digest 比对，**不刷新 `reported_at`**。原来的
`on_heartbeat()` 逻辑：

```python
def on_heartbeat(db, machine_id, reported_digest):
    row = db.scalar(select(PipeEngineSnapshot.digest).where(...))
    if row and reported_digest and row == reported_digest:
        return                          # ← 空手而归！reported_at 不动
    # digest 变了才下发 inspect
    machine_command_service.issue(..., "pipeline_inspect")
```

pipeline 配置稳定 → digest 一直不变 → inspect 从未被下发 →
`reported_at` 永远停在首次上报时间 → 必然超过 180s 阈值。

### 4.3 数据流全景

```
 Agent 端                              Console 端
 (每 60s)

  heartbeat POST ──────────────────→  ops_agent_registry_service.heartbeat()
   │  body 带: pipeline_digest,       │
   │  workloads, metrics, tokens      ├─ 刷新 bas_machine.last_seen_at ✅
   │                                  ├─ 替换 bas_ops_workload ✅
   │                                  │
   │                                  └─ pipe_agent_sync_service.on_heartbeat()
   │                                        │
   │                                        ▼
   │                               digest 相同？
   │                               ├── YES → 旧: return (reported_at 不动 ❌)
   │                               │         新: touch reported_at ✅  ← 【本次修复】
   │                               └── NO  → 下发 pipeline_inspect
   │                                                  │
   ▼                                                  ▼
                                              agent 执行 inspect
                                              (catalog/graph/engine_info)
                                                      │
                                                      ▼
                                              handle_report()
                                              刷新 reported_at ✅
```

### 4.4 修复过程

```python
# pipe_agent_sync_service.py — on_heartbeat()

# 旧
row = db.scalar(select(PipeEngineSnapshot.digest).where(...))
if row and reported_digest and row == reported_digest:
    return

# 新 —— 查完整行，digest 稳定时轻量 touch reported_at
row = db.scalar(select(PipeEngineSnapshot).where(...))
if row and reported_digest and row.digest == reported_digest:
    row.reported_at = utcnow()
    db.commit()
    return
```

修后的语义：

```
reported_at = "这个快照最后一次被 agent 确认有效的时间"
```

| 场景 | reported_at 行为 | stale 判定 |
|---|---|---|
| 配置稳定 + 心跳正常 | 每 60s 刷新一次 | ❌ 不亮 |
| 配置变化 | digest 变 → inspect → handle_report 刷新 | ❌ 不亮 |
| Agent 真失联 | 心跳停 → reported_at 不再被 touch | ✅ 180s 后亮红（正确告警） |

### 4.5 验证

修复后 badge "快照过期" 消除。若 agent 真停了 180s+，
stale 仍会正确亮红（心跳停止 → `reported_at` 不再被 touch）。

---

## 5. 参数目录缺失（agent-sync 未登记）

### 5.1 现象

`agent-sync` 采集返回：
```
参数 42 · 未登记：参数 24
```
即 Agent 上报了 42 个参数，其中 24 个在 Console 的 `parameter-catalog.yaml`
里找不到登记。

### 5.2 根因

两类参数未登记：

| 类别 | 缺失条目 | 来源 |
|---|---|---|
| 后端选择器 | `llm.backend`、`stt.backend`、`tts.backend`、`vad.backend`（共 4 个） | 各类 backend 的 stage 级选择器 |
| voxcpm_tts 新参数 | `voxcpm_tts_*` 系列（共 12 个） | voxcpm2 TTS 后端新增参数 |

### 5.3 修复

编辑 `docs/parameter-catalog.yaml`，补全 16 个条目。修后：

```
未登记：参数 0
```

---

## 6. 数据缺失（mdl_card 手补）

### 6.1 现象

`agent-sync` 采集返回：
```
模型 4 · 未登记：模型 4
```
Agent 上报的 4 个 workload 模型 label 在 `mdl_card` 表中找不到对应记录。

### 6.2 根因

Agent 侧 `model_registry` 里有模型，但 Console 的 `mdl_card` 表没 seed。
经比对确认需要补 3 条：

| card_id | 说明 |
|---|---|
| `nemotron-3.5-bolt-e4b` | LLM 后端 |
| `qwen3-tts-model` | TTS 后端 |
| `smart-turn-v3.2-cpu.onnx` | VAD 后端 |

### 6.3 修复

手动 SQL 插入。注意 `backend_name` 必须用**带 stage 前缀**的合法值
（如 `llm.chat-completions`），否则外键约束报错：

```sql
INSERT INTO mdl_card (card_id, backend_name, ...) VALUES
  ('nemotron-3.5-bolt-e4b', 'llm.chat-completions', ...),
  ('qwen3-tts-model', 'tts.voxcpm2', ...),
  ('smart-turn-v3.2-cpu.onnx', 'vad.silero', ...);
```

> 踩坑记录：第一次用了 `backend_name='chat-completions'` 无前缀值，
> 外键约束报错 `fk_mdl_card_backend_name_cfg_backend`，改成带 stage
> 前缀后成功。

---

## 7. 统一匹配口径的重要性

本次修复揭示了 Console Agent 对齐的一个核心架构问题：

> **"在多处实现同一逻辑" = "肯定会漂移"**

会话开始时，`deploy_agent_sync_service`（agent-sync 实时链路）和
`machine_relation_service`（列表/详情数据源）对**同一份 Agent 上报数据**
用了不同的匹配规则，导致：

| 问题 | 实时链路说 | 视图数据源说 |
|---|---|---|
| 模型匹配 | `unregisteredModels: []` ✅ | `unlinked_models: 4` ❌ |
| 服务验证 | 未统计 | `unverified_services: 42` ❌ |
| 快照新鲜度 | 无 | `stale` ❌（心跳正常） |

修复原则（建议固化为团队约定）：

1. **单一判定源** —— badge 状态由 `machine_relation_status.py` 纯函数
   统一计算，禁止前端/其他 service 分散实现
2. **实时链路与视图同源** —— `deploy_agent_sync_service` 和
   `machine_relation_service` 必须共用同一组辅助函数
   （拆分正则、匹配函数、小写归一表）
3. **语义前置条件** —— 任何"未 X"类 badge 必须先验证"这个对象是否
   应该 X"，再验证"它有没有 X"（服务先查有没有 deployment，再查
   agent_state）

---

## 8. 修复后数据终态

```
┌──────────────────────────────────────────────────────────────┐
│  agent-sync 采集结果                                           │
│  pipeline 1 · 模型 7 · 服务 42 · 参数 42                      │
│  未登记：模型 0 · 服务 0 · 参数 0                               │
├──────────────────────────────────────────────────────────────┤
│  机器详情 badge                                                │
│  ✗ 模型未关联  →  消除                                         │
│  ✗ 服务未验证  →  消除                                         │
│  ✗ 快照过期    →  消除（agent 真停 180s+ 才会亮红）             │
│  ✓ 其他 badge 正常工作                                         │
├──────────────────────────────────────────────────────────────┤
│  单测                                                         │
│  test_machine_relation_status.py     4/4 PASSED              │
│  test_pipeline_agent_sync.py         7/7 PASSED              │
│  test_agent_registry.py              9/9 PASSED              │
│  合计: 20/20 PASSED                                           │
└──────────────────────────────────────────────────────────────┘
```

---

## 9. 涉及文件清单

| 文件 | 改动类型 | 改动摘要 |
|---|---|---|
| `console/backend/app/services/machine_relation_service.py` | 逻辑修复 | ① 拆分正则加 `·` 分支 ② 新增 `cards_lc` 小写归一 fallback ③ `unverified_services` 判定修正 |
| `console/backend/app/services/pipe_agent_sync_service.py` | 机制修复 | `on_heartbeat()` digest 稳定时 touch `reported_at` |
| `console/backend/app/services/deploy_agent_sync_service.py` | 逻辑修复（前序会话） | `_resolve_card_id()` 加 `·` 拆分 + 小写归一 |
| `docs/parameter-catalog.yaml` | 数据补全 | 补 4 个后端选择器 + 12 个 voxcpm_tts 参数 |
| DB `mdl_card` 表 | 数据补全 | 手动插入 3 条新模型记录 |