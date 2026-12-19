# DB OpenELB Failover Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为 `db` namespace 的 PostgreSQL 与 Redis 部署一个轻量 failover 控制器，主库故障时自动 promote 备库并切换 OpenELB VIP 后端。

**Architecture:** Python 控制器以 Deployment 2 副本 + Lease 选主运行，每 3s 对当前主库做 TCP+写探测；连续失败或节点 NotReady 30s 后，先 fencing 旧主，再 promote 备库（`pg_promote()` / `REPLICAOF NO ONE`），最后切换 Pod 的 failover 标签让 Service Endpoints 与 OpenELB VIP 跟转。控制器代码与清单集中在 `deploy/db-failover/`，与 S2S 业务代码隔离。

**Tech Stack:** Python ≥3.11, kubernetes Python client, pytest, psycopg（或 psql CLI）, redis-cli, OpenELB Layer2, K8s Lease

**Spec:** `docs/superpowers/specs/2026-12-08-db-openelb-failover-design.md`

## Global Constraints

- 命名空间固定 `db`；EIP 池固定 `eip-pool-b`。
- PG VIP `192.168.110.225`（svc/postgres），Redis VIP `192.168.110.226`（svc/redis-vip），均**不得改变**。
- 探测参数：间隔 3s、失败阈值 3、节点 NotReady 持续 30s、promote 超时 30s、切换冷却 300s（spec §5.2）。
- Lease 参数：duration 15s、renewDeadline 10s、retryPeriod 2s，Lease 名 `db-failover-controller`。
- RBAC 必须含 `pods/exec: create`（spec §5.6），否则 Redis 切换必失败。
- PG 心跳表 `db_failover_heartbeat` 必须创建，写探测用 `INSERT ... ON CONFLICT DO UPDATE`，**禁止**用 `txid_current()` 代替。
- 旧主降级时必须**删除** `app=*-failover` 与 `role=primary` 标签（用 `label app- role-`），不能只改成 standby。
- 切换顺序固定：确认备库 → fencing → promote → 切标签 → 写状态；不可颠倒。
- 测试全部用 mock，**不得连接真实集群**；真实集群验证只在 Task 9。

## Review Focus

1. **PG 主备标签都是 `role=standby`**：探测必须用 `pg_is_in_recovery()` 判定，不得靠 Pod 标签 —— 在 Task 3 的 `test_pg_probe_uses_pg_is_in_recovery` 固定。
2. **写探测在只读备库上必须失败**：心跳表 UPDATE 是唯一有效写探测 —— Task 3 `test_pg_write_probe_is_update`。
3. **旧主残留 failover 标签导致双 Endpoints**：切换后旧主必须不带 `app=*-failover` —— Task 5 `test_demote_removes_failover_label`。
4. **promote 后 Pod 重建触发 basebackup 全量覆盖**：init 脚本须检测 `promoted` 标记 —— Task 7 `test_init_script_skips_rebuild_when_promoted`。
5. **Lease 多节点并发**：非 leader 不得执行任何切换 —— Task 6 `test_non_leader_never_runs_failover`；Task 4 `test_only_one_leader_acquires` 只保证选主唯一性。

---

### Task 1: 配置与状态模块

**Files:**
- Create: `deploy/db-failover/controller/__init__.py`
- Create: `deploy/db-failover/controller/config.py`
- Create: `deploy/db-failover/controller/state.py`
- Create: `deploy/db-failover/tests/conftest.py`
- Create: `deploy/db-failover/tests/test_config.py`
- Create: `deploy/db-failover/tests/test_state.py`

**Interfaces:**
- Consumes: 无
- Produces: `Config` dataclass（字段 `probe_interval=3`, `failure_threshold=3`, `node_not_ready_grace=30`, `promote_timeout=30`, `switch_cooldown=300`, `lease_duration=15`, `renew_deadline=10`, `retry_period=2`, `namespace='db'`, `pg_vip='192.168.110.225'`, `redis_vip='192.168.110.226'`）；`Config.from_env()`；`StateStore(client, config)` with `load() -> FailoverState`, `save(state: FailoverState) -> None`；`FailoverState` dataclass（`pg_primary`, `redis_primary`, `last_switch_ts`, `reason`）

- [ ] **Step 1: 写失败测试**

```python
# deploy/db-failover/tests/test_config.py
from controller.config import Config

def test_config_defaults_match_spec():
    c = Config()
    assert c.probe_interval == 3
    assert c.failure_threshold == 3
    assert c.node_not_ready_grace == 30
    assert c.promote_timeout == 30
    assert c.switch_cooldown == 300
    assert c.lease_duration == 15
    assert c.renew_deadline == 10
    assert c.retry_period == 2
    assert c.namespace == "db"
    assert c.pg_vip == "192.168.110.225"
    assert c.redis_vip == "192.168.110.226"

def test_config_from_env_overrides(monkeypatch):
    monkeypatch.setenv("FAILOVER_PROBE_INTERVAL", "5")
    assert Config.from_env().probe_interval == 5
```

```python
# deploy/db-failover/tests/test_state.py
from controller.state import StateStore, FailoverState

def test_load_and_save_roundtrip(fake_core_v1):
    store = StateStore(fake_core_v1, namespace="db")
    state = FailoverState(pg_primary="postgres-standby-0", redis_primary="redis-0",
                          last_switch_ts="2026-12-09T00:00:00Z", reason="init")
    store.save(state)
    assert store.load() == state
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd deploy/db-failover && python -m pytest tests/test_config.py tests/test_state.py -v`
Expected: FAIL（`ModuleNotFoundError: controller` 或 `ImportError`）

- [ ] **Step 3: 实现**

`controller/config.py`：用 `@dataclass` 定义 `Config`，`from_env()` 读取 `FAILOVER_*` 环境变量覆盖默认值。
`controller/state.py`：`FailoverState` dataclass；`StateStore` 用 `client.read_namespaced_config_map("db-failover-state", ns)` 读 data 字段，用 `patch_namespaced_config_map` 写；不存在时 `load()` 返回空状态。
`tests/conftest.py`：把 `deploy/db-failover` 加入 `sys.path`；提供 `fake_core_v1` fixture（内存字典模拟 ConfigMap API）。

- [ ] **Step 4: 运行测试确认通过**

Run: `cd deploy/db-failover && python -m pytest tests/test_config.py tests/test_state.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add deploy/db-failover/controller/__init__.py deploy/db-failover/controller/config.py deploy/db-failover/controller/state.py deploy/db-failover/tests/
git commit -m "feat(db-failover): add config and state modules"
```

---

### Task 2: K8s 操作封装

**Files:**
- Create: `deploy/db-failover/controller/k8s_ops.py`
- Create: `deploy/db-failover/tests/test_k8s_ops.py`

**Interfaces:**
- Consumes: `Config`（Task 1）
- Produces: `K8sOps(client, config)` with methods:
  - `mark_primary(pod: str, app_label: str) -> None`（`app=<app_label>,role=primary`）
  - `demote(pod: str) -> None`（删除 `app` 与 `role` 标签后补 `role=standby`）
  - `get_pod(pod: str) -> dict`（含 `status.phase`, `status.conditions`, `metadata.labels`）
  - `is_node_ready(pod: str) -> bool`
  - `exec_in_pod(pod: str, cmd: list[str], timeout: int) -> str`
  - `delete_pod(pod: str, grace: int = 1) -> None`
  - `watch_pods(callback) -> None`

- [ ] **Step 1: 写失败测试**

```python
# deploy/db-failover/tests/test_k8s_ops.py
from controller.k8s_ops import K8sOps

def test_demote_removes_failover_label(fake_core_v1):
    fake_core_v1.pods["postgres-0"] = {"labels": {"app": "postgres-failover", "role": "primary"}}
    ops = K8sOps(fake_core_v1, namespace="db")
    ops.demote("postgres-0")
    labels = fake_core_v1.pods["postgres-0"]["labels"]
    assert "app" not in labels
    assert labels["role"] == "standby"

def test_mark_primary_sets_both_labels(fake_core_v1):
    fake_core_v1.pods["postgres-0"] = {"labels": {}}
    ops = K8sOps(fake_core_v1, namespace="db")
    ops.mark_primary("postgres-0", "postgres-failover")
    assert fake_core_v1.pods["postgres-0"]["labels"] == {
        "app": "postgres-failover", "role": "primary"}
```

- [ ] **Step 2: 运行确认失败**

Run: `cd deploy/db-failover && python -m pytest tests/test_k8s_ops.py -v`
Expected: FAIL（`ModuleNotFoundError: controller.k8s_ops`）

- [ ] **Step 3: 实现**

`controller/k8s_ops.py`：封装 kubernetes client 调用。`demote()` 必须先 `patch` 删除 `app`/`role` 键（用 `None` 值），再 `patch` 加 `role=standby`。`exec_in_pod()` 用 `CoreV1Api.connect_get_namespaced_pod_exec` + `Stream` websocket，超时由参数控制。`watch_pods()` 用 `kubernetes.watch.Watch().stream`。fake fixture 在 `conftest.py` 扩展支持 pods 字典与 patch 语义。

- [ ] **Step 4: 运行确认通过**

Run: `cd deploy/db-failover && python -m pytest tests/test_k8s_ops.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add deploy/db-failover/controller/k8s_ops.py deploy/db-failover/tests/test_k8s_ops.py deploy/db-failover/tests/conftest.py
git commit -m "feat(db-failover): add k8s operations wrapper"
```

---

### Task 3: 健康探测

**Files:**
- Create: `deploy/db-failover/controller/probes.py`
- Create: `deploy/db-failover/tests/test_probes.py`

**Interfaces:**
- Consumes: `Config`（Task 1）
- Produces: `PGProbe(config=None, sql_executor=None)` with `is_primary(pod_ip: str) -> bool`, `is_standby(pod_ip: str) -> bool`, `is_alive(pod_ip: str) -> bool`；`RedisProbe(config=None, executor=None)` with `is_master(pod_ip: str) -> bool`, `is_slave(pod_ip: str) -> bool`, `is_alive(pod_ip: str) -> bool`；executor 为可注入依赖，测试用 fake 替代真实连接

- [ ] **Step 1: 写失败测试**

```python
# deploy/db-failover/tests/test_probes.py
from controller.probes import PGProbe, RedisProbe

class FakeSql:
    def __init__(self, results): self.results = results; self.calls = []
    def execute(self, sql): self.calls.append(sql); return self.results.pop(0)

def test_pg_probe_uses_pg_is_in_recovery():
    sql = FakeSql(["f"])  # 主库
    assert PGProbe(sql_executor=sql).is_primary("10.0.0.1") is True
    assert any("pg_is_in_recovery" in c for c in sql.calls)

def test_pg_write_probe_is_update():
    sql = FakeSql(["1"])
    PGProbe(sql_executor=sql).is_alive("10.0.0.1")
    assert any("ON CONFLICT" in c and "db_failover_heartbeat" in c for c in sql.calls)

def test_pg_probe_not_fooled_by_role_label():
    # 标签 role=standby 但实际 pg_is_in_recovery=f -> 判为主库
    sql = FakeSql(["f"])
    assert PGProbe(sql_executor=sql).is_primary("10.0.0.1") is True

def test_redis_probe_master_and_slave():
    class FakeRedis:
        def __init__(self, role): self.role = role
        def info(self): return {"role": self.role}
        def ping(self): return True
    assert RedisProbe(executor=FakeRedis("master")).is_master("10.0.0.2") is True
    assert RedisProbe(executor=FakeRedis("slave")).is_slave("10.0.0.2") is True
```

- [ ] **Step 2: 运行确认失败**

Run: `cd deploy/db-failover && python -m pytest tests/test_probes.py -v`
Expected: FAIL（`ModuleNotFoundError: controller.probes`）

- [ ] **Step 3: 实现**

`controller/probes.py`：`PGProbe.is_primary()` 执行 `SELECT pg_is_in_recovery()`，返回 `"f"` 为主；`is_alive()` 执行心跳表 UPSERT（spec §5.2 的 SQL 原文）；`RedisProbe.is_master()` 解析 `info replication` 的 `role`。所有网络操作通过可注入 executor 完成，便于 mock。

- [ ] **Step 4: 运行确认通过**

Run: `cd deploy/db-failover && python -m pytest tests/test_probes.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add deploy/db-failover/controller/probes.py deploy/db-failover/tests/test_probes.py
git commit -m "feat(db-failover): add health probes"
```

---

### Task 4: Lease 选主

**Files:**
- Create: `deploy/db-failover/controller/leader.py`
- Create: `deploy/db-failover/tests/test_leader.py`

**Interfaces:**
- Consumes: `Config`（Task 1）
- Produces: `LeaderElector(client, config, identity: str)` with `acquire() -> bool`, `renew() -> bool`, `is_leader() -> bool`

- [ ] **Step 1: 写失败测试**

```python
# deploy/db-failover/tests/test_leader.py
from controller.leader import LeaderElector

def test_only_one_leader_acquires(fake_coordination_v1):
    a = LeaderElector(fake_coordination_v1, identity="pod-a")
    b = LeaderElector(fake_coordination_v1, identity="pod-b")
    assert a.acquire() is True
    assert b.acquire() is False
    assert a.is_leader() is True
    assert b.is_leader() is False

def test_lease_params_match_spec(fake_coordination_v1):
    elector = LeaderElector(fake_coordination_v1, identity="pod-a")
    elector.acquire()
    lease = fake_coordination_v1.leases["db-failover-controller"]
    assert lease["leaseDurationSeconds"] == 15
    assert lease["renewDeadlineSeconds"] == 10
    assert lease["retryPeriodSeconds"] == 2
```

- [ ] **Step 2: 运行确认失败**

Run: `cd deploy/db-failover && python -m pytest tests/test_leader.py -v`
Expected: FAIL

- [ ] **Step 3: 实现**

`controller/leader.py`：用 `CoordinationV1Api` 读写 Lease；`acquire()` 用 CAS（读 `spec.holderIdentity` + `leaseTransitions`，空或过期则更新）；`renew()` 由 leader 定期续约；参数来自 `Config`。conftest 扩展 `fake_coordination_v1` fixture。

- [ ] **Step 4: 运行确认通过**

Run: `cd deploy/db-failover && python -m pytest tests/test_leader.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add deploy/db-failover/controller/leader.py deploy/db-failover/tests/test_leader.py deploy/db-failover/tests/conftest.py
git commit -m "feat(db-failover): add lease leader election"
```

---

### Task 5: 切换状态机

**Files:**
- Create: `deploy/db-failover/controller/failover.py`
- Create: `deploy/db-failover/tests/test_failover.py`

**Interfaces:**
- Consumes: `K8sOps`（Task 2）, `PGProbe`/`RedisProbe`（Task 3）, `StateStore`（Task 1）
- Produces: `FailoverEngine(ops, pg_probe, redis_probe, state, config)` with `run(db: Literal["pg","redis"], reason: str) -> FailoverResult`；`FailoverResult` dataclass（`success: bool`, `new_primary: str`, `steps: list[str]`）

- [ ] **Step 1: 写失败测试**

```python
# deploy/db-failover/tests/test_failover.py
from controller.failover import FailoverEngine

def test_pg_failover_order(engine_with_fakes):
    result = engine_with_fakes.run("pg", reason="probe_failed")
    assert result.success is True
    assert result.steps == ["confirm_standby", "fence", "promote", "write_promoted_marker",
                            "mark_primary", "demote_old", "save_state"]

def test_demote_removes_failover_label(engine_with_fakes):
    engine_with_fakes.run("pg", reason="probe_failed")
    old = engine_with_fakes.ops.pods["postgres-standby-0"]["labels"]
    assert "app" not in old
    assert "role" not in old or old["role"] == "standby"

def test_abort_if_standby_unavailable(engine_with_fakes):
    engine_with_fakes.pg_standby_available = False
    result = engine_with_fakes.run("pg", reason="probe_failed")
    assert result.success is False
    assert "confirm_standby" in result.steps and "promote" not in result.steps

def test_redis_failover_uses_replicaof_no_one(engine_with_fakes):
    result = engine_with_fakes.run("redis", reason="probe_failed")
    assert any("REPLICAOF NO ONE" in c for c in engine_with_fakes.redis_commands)
    assert result.success is True
```

- [ ] **Step 2: 运行确认失败**

Run: `cd deploy/db-failover && python -m pytest tests/test_failover.py -v`
Expected: FAIL

- [ ] **Step 3: 实现**

`controller/failover.py`：`run()` 按 spec §5.3/§5.4 固定顺序执行；PG promote 用 `SELECT pg_promote()`（TCP 直连 + `PGPASSWORD`），随后经 `exec_in_pod` 在 `$PGDATA` 写空文件 `promoted`（供 Task 7 的 init 脚本识别，防止 Pod 重建时被 basebackup 覆盖）；Redis 用 `exec_in_pod("redis-replica-0", ["sh","-c","redis-cli ... REPLICAOF NO ONE"])`；fencing 按 spec §5.8 顺序尝试 exec 停库 → delete pod → 记录告警；每一步追加到 `result.steps`。Redis 流程不走 `write_promoted_marker`。

- [ ] **Step 4: 运行确认通过**

Run: `cd deploy/db-failover && python -m pytest tests/test_failover.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add deploy/db-failover/controller/failover.py deploy/db-failover/tests/test_failover.py
git commit -m "feat(db-failover): add failover state machine"
```

---

### Task 6: 主循环与镜像

**Files:**
- Create: `deploy/db-failover/controller/main.py`
- Create: `deploy/db-failover/Dockerfile`
- Create: `deploy/db-failover/requirements.txt`

**Interfaces:**
- Consumes: `Config`, `LeaderElector`, `FailoverEngine`, `K8sOps.watch_pods`
- Produces: `should_trigger_failover(...) -> bool`（纯函数）、`run_probe_cycle(engine, is_leader, history, threshold) -> None`、`main()` 入口；镜像 `db-failover:latest`

- [ ] **Step 1: 写失败测试**

```python
# deploy/db-failover/tests/test_main.py
from controller.main import should_trigger_failover

def test_trigger_after_three_failures():
    assert should_trigger_failover([False, False, False], threshold=3) is True
    assert should_trigger_failover([False, False, True], threshold=3) is False

def test_no_trigger_within_cooldown():
    assert should_trigger_failover([False]*3, threshold=3,
                                   last_switch_seconds_ago=60, cooldown=300) is False

def test_non_leader_never_runs_failover(fake_engine):
    from controller.main import run_probe_cycle
    run_probe_cycle(fake_engine, is_leader=False, history=[False]*3, threshold=3)
    assert fake_engine.run_calls == []
```

- [ ] **Step 2: 运行确认失败**

Run: `cd deploy/db-failover && python -m pytest tests/test_main.py -v`
Expected: FAIL

- [ ] **Step 3: 实现**

`controller/main.py`：`should_trigger_failover(history, threshold, last_switch_seconds_ago=None, cooldown=None) -> bool` 纯函数；`run_probe_cycle(engine, is_leader, history, threshold)` 在 `is_leader=False` 时直接 return（不调用 `engine.run`）；`main()` 初始化 client/config/leader/engine，循环探测（间隔来自 config），仅 leader 执行切换，捕获异常写日志。`Dockerfile` 基于 `python:3.12-slim`，安装 `postgresql-client-15` 与 `redis-tools`，复制 controller 代码。`requirements.txt` 含 `kubernetes>=28,<32`、`psycopg[binary]>=3.1`。

- [ ] **Step 4: 运行确认通过**

Run: `cd deploy/db-failover && python -m pytest tests/test_main.py -v && python -m compileall -q controller/`
Expected: 3 passed + compileall 无错误

- [ ] **Step 5: Commit**

```bash
git add deploy/db-failover/controller/main.py deploy/db-failover/Dockerfile deploy/db-failover/requirements.txt deploy/db-failover/tests/test_main.py
git commit -m "feat(db-failover): add main loop and container image"
```

---

### Task 7: PG StatefulSet init 脚本改造清单

**Files:**
- Create: `deploy/db-failover/manifests/postgres-sts-patch.yaml`
- Create: `deploy/db-failover/tests/test_init_script.py`

**Interfaces:**
- Consumes: spec §5.3-4 的 `promoted` 标记规则
- Produces: 可直接 `kubectl patch -f` 的清单；可测的 init 脚本文本

- [ ] **Step 1: 写失败测试**

```python
# deploy/db-failover/tests/test_init_script.py
from pathlib import Path

SCRIPT = (Path(__file__).parents[1] / "manifests/postgres-sts-patch.yaml").read_text()

def test_init_script_skips_rebuild_when_promoted():
    assert "promoted" in SCRIPT
    assert "standby.signal" in SCRIPT
    # 关键：重建条件须同时判断 PGDATA 为空且无 promoted 标记
    assert "-z" in SCRIPT and "-f" in SCRIPT

def test_init_script_does_not_unconditionally_rm_pgdata():
    # rm -rf 必须位于某个 if 代码块内，不能无条件执行
    lines = SCRIPT.splitlines()
    rm_lines = [i for i, l in enumerate(lines) if "rm -rf" in l and "PGDATA" in l]
    assert rm_lines, "expected a guarded rm -rf in init script"
    for i in rm_lines:
        block = "\n".join(lines[max(0, i-6):i])
        assert "if " in block, f"rm -rf at line {i} is not guarded by an if"
```

- [ ] **Step 2: 运行确认失败**

Run: `cd deploy/db-failover && python -m pytest tests/test_init_script.py -v`
Expected: FAIL（文件不存在）

- [ ] **Step 3: 实现**

`manifests/postgres-sts-patch.yaml`：对 `postgres` 与 `postgres-standby` 两个 STS 的 `basebackup` init 容器 command 打 JSON patch。新逻辑伪码：
```
if [ -f "$PGDATA/promoted" ]; then echo skip; exit 0; fi
if [ -f "$PGDATA/standby.signal" ]; then echo skip; exit 0; fi
if [ -n "$(ls -A "$PGDATA" 2>/dev/null)" ]; then echo skip; exit 0; fi
# 仅当目录为空才 pg_basebackup
```
注意：控制器 promote 成功后须在 PGDATA 写 `promoted` 标记（在 Task 5 的 PG 流程中补充该步骤）。

- [ ] **Step 4: 运行确认通过**

Run: `cd deploy/db-failover && python -m pytest tests/test_init_script.py -v`
Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add deploy/db-failover/manifests/postgres-sts-patch.yaml deploy/db-failover/tests/test_init_script.py
git commit -m "feat(db-failover): add PG init container patch"
```

---

### Task 8: K8s 清单（RBAC / ConfigMap / Deployment / Service selector）

**Files:**
- Create: `deploy/db-failover/manifests/rbac.yaml`
- Create: `deploy/db-failover/manifests/configmaps.yaml`
- Create: `deploy/db-failover/manifests/deployment.yaml`
- Create: `deploy/db-failover/manifests/service-selectors.yaml`
- Create: `deploy/db-failover/tests/test_manifests.py`

**Interfaces:**
- Consumes: spec §5.1/§5.2/§5.6
- Produces: 4 份可直接 `kubectl apply -f` 的清单

- [ ] **Step 1: 写失败测试**

```python
# deploy/db-failover/tests/test_manifests.py
import yaml
from pathlib import Path
M = Path(__file__).parents[1] / "manifests"

def load(name): return list(yaml.safe_load_all((M / name).read_text()))

def test_rbac_has_exec_permission():
    role = load("rbac.yaml")[1]
    rules = role["rules"]
    assert any("pods/exec" in r.get("resources", []) and "create" in r["verbs"] for r in rules)

def test_deployment_has_two_replicas():
    d = load("deployment.yaml")[0]
    assert d["spec"]["replicas"] == 2

def test_configmaps_have_all_params():
    cfg = load("configmaps.yaml")[0]["data"]
    for k in ["probe_interval", "failure_threshold", "node_not_ready_grace",
              "promote_timeout", "switch_cooldown", "lease_duration",
              "renew_deadline", "retry_period"]:
        assert k in cfg

def test_service_selectors_use_failover_labels():
    docs = load("service-selectors.yaml")
    pg = next(d for d in docs if d["metadata"]["name"] == "postgres")
    redis = next(d for d in docs if d["metadata"]["name"] == "redis-vip")
    assert pg["spec"]["selector"] == {"app": "postgres-failover", "role": "primary"}
    assert redis["spec"]["selector"] == {"app": "redis-failover", "role": "primary"}
```

- [ ] **Step 2: 运行确认失败**

Run: `cd deploy/db-failover && python -m pytest tests/test_manifests.py -v`
Expected: FAIL

- [ ] **Step 3: 实现**

按 spec §5.1/§5.6 写 4 份 YAML：
- `rbac.yaml`：SA `db-failover-sa`、Role（5 条规则，含 `pods/exec: create`）、RoleBinding。
- `configmaps.yaml`：`db-failover-config`（8 个参数，值与 Task 1 默认一致）、`db-failover-state`（初始空状态）。
- `deployment.yaml`：镜像 `db-failover:latest`，`replicas: 2`，挂载两个 ConfigMap，`serviceAccountName: db-failover-sa`。
- `service-selectors.yaml`：`svc/postgres` 与 `svc/redis-vip` 的 selector patch 清单（含 OpenELB 注解保持不变）。

- [ ] **Step 4: 运行确认通过**

Run: `cd deploy/db-failover && python -m pytest tests/test_manifests.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add deploy/db-failover/manifests/ deploy/db-failover/tests/test_manifests.py
git commit -m "feat(db-failover): add k8s manifests"
```

---

### Task 9: 集群部署与故障演练（需用户确认后执行）

**Files:** 无新文件（操作清单）

**Interfaces:**
- Consumes: Task 1-8 产出的全部代码与清单
- Produces: 运行中的 failover 控制器；验证记录

- [ ] **Step 1: 构建并推送镜像**

按 `deploy/db-failover/Dockerfile` 构建并推送到集群可拉取的仓库（ACR），更新 `deployment.yaml` 的 image 字段。

- [ ] **Step 2: 按顺序 apply 清单**

```bash
kubectl -n db apply -f deploy/db-failover/manifests/rbac.yaml
kubectl -n db apply -f deploy/db-failover/manifests/configmaps.yaml
kubectl -n db apply -f deploy/db-failover/manifests/postgres-sts-patch.yaml   # 触发滚动更新，等待完成
kubectl -n db apply -f deploy/db-failover/manifests/deployment.yaml
# 确认控制器已给主库打标签后：
kubectl -n db apply -f deploy/db-failover/manifests/service-selectors.yaml
```

- [ ] **Step 3: 验证正常态**

```bash
kubectl -n db get svc postgres redis-vip -o wide   # EIP .225/.226 不变
kubectl -n db exec postgres-standby-0 -- psql -U postgres -tAc "select pg_is_in_recovery()"  # f
kubectl -n db exec redis-0 -- sh -c 'redis-cli -a "$REDIS_PASSWORD" --no-auth-warning info replication | grep role:'  # master
```

- [ ] **Step 4: 故障演练**

```bash
kubectl -n db delete pod postgres-standby-0
# 60s 内检查：
kubectl -n db get endpoints postgres -o wide   # 应切到 postgres-0
kubectl -n db exec postgres-0 -- psql -U postgres -tAc "select pg_is_in_recovery()"  # 应变为 f
```

Redis 同理删除 `redis-0`，检查 VIP 后端切到 `redis-replica-0` 且 `role:master`。

- [ ] **Step 5: 演练原主恢复**

人工把原主重建为备库（PG `pg_basebackup` + `standby.signal`；Redis `REPLICAOF <新主IP>`），确认 VIP 不回切。

- [ ] **Step 6: 记录验证结果**

把每个步骤的实际输出写入 `docs/superpowers/specs/2026-12-08-db-openelb-failover-design.md` 的新增"实施验证记录"章节。
