# PostgreSQL（PGVector）与 Redis 基于 OpenELB 的主备故障转移方案设计

- 日期：2026-12-08
- 目标集群：192.168.1.137（KubeSphere v4.1.3 / Kubernetes v1.28.8）
- 范围：namespace `db` 的 PostgreSQL 主备（`postgres` / `postgres-standby`）与 Redis 主备（`redis` / `redis-replica`）
- 方案：方案 1 — 轻量 failover 控制器 + 固定 OpenELB VIP
- 数据容忍度：接受异步复制，切换时丢失最后数秒数据（RPO > 0）

## 1. 意图与背景

当前两套库都是"一主一备 + 异步复制"，但没有自动故障转移：主库所在节点 `node-192-168-100-201` 一旦永久故障，需要人工介入，业务写服务中断且客户端无统一入口。

目标：为主库提供**固定 VIP**（OpenELB EIP），主库崩溃时自动把备库提升为新主库，并把 VIP 流量切到新主库；VIP 不变，客户端地址不变（TCP 连接会断一次，客户端需重连）。

## 2. 目标 / 非目标 / 反目标

**目标**
- PostgreSQL、Redis 各有一个固定 EIP，始终指向当前可写主库。
- 主库 Pod 连续探测失败（或节点 NotReady 持续 30s）后，60 秒内自动完成 promote + 流量切换。
- 切换后备库可读可写，复制关系重建，原主恢复后不自动抢主（避免脑裂）。
- 控制器自身高可用（lease 选主，2 副本）。

**非目标**
- 不做真·双主（同时写），不做多主冲突解决。
- 不引入 etcd / Patroni / Redis Sentinel / 新的 Operator。
- 不改造现有 StatefulSet 的存储与复制方式（仍用 OpenEBS local hostpath + 异步流复制）。
- 不做跨机房容灾。

**反目标（明确避免）**
- 不做"只切流量不 promote"——备库只读，写请求会失败。
- 不做"原主恢复后自动双向同步"——异步复制下必然脑裂。

## 3. 现状（已实测确认）

| 项目 | PostgreSQL | Redis |
|---|---|---|
| 主库 | `postgres-standby-0` @ `node-192-168-100-201`，`pg_is_in_recovery()=f` | `redis-0` @ `node-192-168-100-201`，`role:master` |
| 备库 | `postgres-0` @ `node-192-168-1-221`，`pg_is_in_recovery()=t`，`standby.signal` 存在 | `redis-replica-0` @ `node-192-168-1-221`，`role:slave`，`master_link_status:up` |
| 复制 | 异步流复制，physical slot `repl_slot_1221`、`s2_wal` 均 active | `replicaof redis-0.redis.db.svc.cluster.local 6379`，AOF everysec |
| 现有 Service | `postgres` LoadBalancer + OpenELB，EIP `192.168.110.225`，selector `app=postgres-standby,role=standby`（指向主库）。曾于 2026-12-08 被误删，已按原样恢复；`postgres-hl`、`postgres-standby-hl` 两个 headless 也一并恢复 | `redis` headless ClusterIP（复制用）；2026-12-08 新建 `redis-vip` LoadBalancer + OpenELB，EIP `192.168.110.226`，临时 selector `app=redis,role=master`（指向主库） |
| Pod 标签 | 主备**都带** `role=standby`（命名与角色相反） | 主 `role=master`、从 `role=slave` |
| init 容器 | `postgres` STS 有 `basebackup` init：无 `standby.signal` 时从主库全量重建 | 无 |
| 故障转移 | 无 | 无 |

发现的关键风险：
1. PG 的 `role` 标签主备都是 `standby`，不能直接用现有标签做 selector 切换。
2. PG 的 `basebackup` init 容器在 `standby.signal` 缺失时会**全量重建**数据目录——promote 后如果 Pod 重建，init 容器会再次覆盖刚 promote 的数据。
3. 集群无 etcd / Sentinel。OpenELB speaker 此前为修 `.222` 问题人为收敛到 `node-192-168-110-169`（单节点宣告），VIP 流量到该节点后依赖 CNI 跨节点转发到主库 Pod —— 这是已知 SPOF，但不在本次方案范围（改动它会重新引入 `.222` 不可达问题）。
4. OpenELB EIP 池 `eip-pool-b`（192.168.110.220-230）当前 usage 7/11：`.220` grafana、`.221` higress、`.222` strata-qwen4、`.223` argocd、`.224` labelstudio、`.225` db/postgres、`.226` db/redis-vip。
5. OpenEBS local hostpath 的 PVC 带节点亲和性，节点永久故障后该 PVC 不可迁移；备库节点有完整副本，但原主数据需人工重建。

### 3.1 现场已完成的准备操作（2026-12-08，只读探查 + 2 项写操作）

**写操作 1 — 恢复误删的 PG Service**：`postgres`、`postgres-hl`、`postgres-standby-hl` 被误删后按原配置重建，清单见 `deploy/db-services-restore.yaml`。恢复后 `postgres` 重新拿到 EIP `192.168.110.225`，Endpoints `10.233.84.18:5432`（主库），本机 `TCP5432=True`。

**写操作 2 — 新建 Redis VIP**：清单见 `deploy/redis-vip.yaml`，OpenELB 自动分配 `192.168.110.226`，Endpoints `10.233.84.12:6379`（主库 `redis-0`），本机 `TCP6379=True`。当前 selector 用现有标签 `app=redis,role=master`，**这是临时状态**——failover 控制器实施后须按 §5.1 改成 `app=redis-failover,role=primary`，否则主库切换时 VIP 不会跟随。

## 4. 方案总览

### 4.1 架构

```
┌─────────────────────────────────────────────────────────────┐
│ 客户端（固定地址）—— 上线硬性前提：所有客户端只走 VIP，       │
│ 禁止直连 Pod IP / headless Service，否则 fencing 失效        │
│   PostgreSQL: 192.168.110.225:5432                          │
│   Redis:      192.168.110.<new>:6379                        │
└───────────────┬──────────────────────────┬──────────────────┘
                │ OpenELB Layer2 ARP       │
                ▼                          ▼
┌───────────────────────────┐  ┌───────────────────────────┐
│ svc/postgres (LB)         │  │ svc/redis-vip (LB, 新建)  │
│ selector:                 │  │ selector:                 │
│   app=postgres-failover   │  │   app=redis-failover      │
│   role=primary            │  │   role=primary            │
└───────────────┬───────────┘  └───────────────┬───────────┘
                │ Endpoints                     │ Endpoints
                ▼                               ▼
┌───────────────────────────┐  ┌───────────────────────────┐
│ 当前主库 Pod              │  │ 当前主库 Pod              │
│ (role=primary 标签)       │  │ (role=primary 标签)       │
└───────────────────────────┘  └───────────────────────────┘
                ▲                               ▲
                │ 修改 Pod 标签                  │ 修改 Pod 标签
┌─────────────────────────────────────────────────────────────┐
│ failover-controller (Deployment, 2 replicas, leader lease)  │
│  - 每 3s 探测主库 TCP + SQL/INFO 写探测                      │
│  - 连续 3 次失败 或 节点 NotReady 持续 30s → 触发切换        │
│  - Fencing：尝试删除/隔离旧主 Pod（见 §5.8）                 │
│  - PG: SELECT pg_promote() / Redis: REPLICAOF NO ONE        │
│  - 切换 role 标签 → Endpoints 更新 → OpenELB 跟转           │
│  - watch Pod 事件，Pod 重建后自动补打 failover 标签          │
└─────────────────────────────────────────────────────────────┘
```

### 4.2 为什么这样设计

- **OpenELB 是被动的 L4 转发**：它只把 VIP 流量转到 Service 当前 Endpoints，不参与主备判定。因此 VIP 固定不变，"自动转向备库"由控制器改 selector 实现。
- **Promote 与切流必须顺序执行**：先 promote 备库为可写，再改标签切流，否则写请求打到只读备库会失败。
- **控制器选主**：2 副本 + coordination.k8s.io Lease，避免多控制器同时触发切换。
- **不用 Patroni/Sentinel**：用户选择方案 1，避免引入 etcd 与大规模改造。代价是无 STONITH 强隔离，靠"客户端只走 VIP"+"尽力 fencing"+ 双重探测降低脑裂风险。

## 5. 详细设计

### 5.1 Service 与 selector

**PostgreSQL**
- `svc/postgres` 已于 2026-12-08 从误删中恢复（LoadBalancer + OpenELB EIP `192.168.110.225`，清单 `deploy/db-services-restore.yaml`），当前 selector `app=postgres-standby,role=standby` 指向主库。
- failover 实施时把 selector 改为中立标签：`app=postgres-failover`、`role=primary`。
- 保留 `postgres-hl`、`postgres-standby-hl`（headless，供复制与 init 容器使用），selector 分别保持 `app=postgres`、`app=postgres-standby`。
- 控制器用 `kubectl label pod ... --overwrite` 给当前主库 Pod 打 `app=postgres-failover,role=primary`；**不修改** StatefulSet 管定的 `app` / `controller-revision-hash` / `statefulset.kubernetes.io/pod-name` 标签。
- 旧主降级时必须用 `kubectl label pod <old> app- role-` **主动删除** `app=postgres-failover` 和 `role=primary` 标签（不是只改成 standby），再补 `role=standby`，否则 VIP Service 会同时命中新旧两个 Pod。

**Redis**
- `svc/redis-vip` 已于 2026-12-08 建好（LoadBalancer + OpenELB，EIP `192.168.110.226`），当前实际清单见 `deploy/redis-vip.yaml`：
  ```yaml
  apiVersion: v1
  kind: Service
  metadata:
    name: redis-vip
    namespace: db
    labels:
      eip.openelb.kubesphere.io/v1alpha2: eip-pool-b
      app.kubernetes.io/name: redis
    annotations:
      lb.kubesphere.io/v1alpha1: openelb
      protocol.openelb.kubesphere.io/v1alpha1: layer2
      eip.openelb.kubesphere.io/v1alpha2: eip-pool-b
  spec:
    type: LoadBalancer
    selector:
      app: redis
      role: master
    ports:
      - name: tcp-redis
        port: 6379
        targetPort: 6379
        protocol: TCP
  ```
- **过渡说明**：上面 selector `app=redis,role=master` 指向当前主库，仅保证"现在可访问"。failover 实施时须把它改为 `app=redis-failover,role=primary`，同时由控制器给当前主库 Pod 打这两个标签；否则主库切换后 VIP 仍指向旧主。
- 保留 `svc/redis`（headless）供复制使用，selector `app=redis`。
- `redis-0` 当前有 `role=master`、`redis-replica-0` 有 `role=slave`；控制器统一切到 `role=primary` / `role=standby`，避免与 `svc/redis` 混用。

### 5.2 主库健康探测

控制器参数（ConfigMap `db-failover-config`）：

| 参数 | 值 | 说明 |
|---|---|---|
| `probeIntervalSeconds` | 3 | 探测间隔 |
| `failureThreshold` | 3 | 连续失败次数阈值 |
| `nodeNotReadyGraceSeconds` | 30 | 节点 NotReady 持续时间阈值（防网络抖动误切） |
| `promoteTimeoutSeconds` | 30 | 等待 promote 生效超时 |
| `switchCooldownSeconds` | 300 | 两次切换最小间隔 |
| `leaseDurationSeconds` | 15 | Lease 有效期 |
| `renewDeadlineSeconds` | 10 | leader 续约期限 |
| `retryPeriodSeconds` | 2 | 非 leader 重试间隔 |

**PostgreSQL 写探测**（必须建心跳表，不能只测 `txid_current()`——它不写数据，只读事务也会通过）：
```sql
CREATE TABLE IF NOT EXISTS db_failover_heartbeat (
  id int primary key,
  ts timestamptz not null default now()
);
INSERT INTO db_failover_heartbeat(id, ts) VALUES (1, now())
  ON CONFLICT (id) DO UPDATE SET ts = now();
```
每次探测执行上述 UPDATE；同时检查 `pg_is_in_recovery()='f'`。两者都通过才算健康。

**Redis 写探测**：
```bash
redis-cli -a "$REDIS_PASSWORD" --no-auth-warning -h <podIP> SET db-failover:heartbeat "$(date +%s)" EX 30
```
同时检查 `info replication` 的 `role:master`。

**触发条件**：连续 3 次探测失败（约 9s），**或**节点 NotReady 持续 30s 且 SQL 探测同时失败。单一信号不触发。

### 5.3 切换流程（PG）

1. **确认备库可用**：备库 Pod Running/Ready，`pg_is_in_recovery()=t`。若备库也不可用，中止切换并告警。
2. **Fencing 旧主**：见 §5.8。
3. **Promote 备库**：
   ```bash
   PGPASSWORD=<从 postgres-secret 读取> psql -h <standbyPodIP> -U postgres -d postgres -c "select pg_promote()"
   ```
   - `pg_promote()` 是 PG 13+ 内置函数，当前 PG 15-vector 支持；**需超级用户**，`postgres` 用户满足。
   - 控制器镜像内置 `postgresql-client-15`（`psql`），通过 TCP + Secret 密码认证；不使用 local trust。
   - 轮询 `pg_is_in_recovery()` 变 `f`，超时 `promoteTimeoutSeconds`。
4. **修复 basebackup init 容器隐患（强制前置改造）**：
   - promote 后 `standby.signal` 被 PG 自动删除；此时若 Pod 重建，init 容器会触发全量重建覆盖新数据。
   - 修改两个 STS 的 `basebackup` init 脚本：把"无 `standby.signal` 就重建"改为"仅当 PGDATA 为空且无 `promoted` 标记文件时重建"。控制器在 promote 成功后于 PGDATA 根目录创建 `promoted` 标记文件。
5. **切流量**：
   ```bash
   kubectl -n db label pod <new-primary> app=postgres-failover role=primary --overwrite
   kubectl -n db label pod <old-primary> app- role- 2>/dev/null || true
   kubectl -n db label pod <old-primary> role=standby --overwrite 2>/dev/null || true
   ```
   - `svc/postgres` selector 命中新主库，Endpoints 更新，OpenELB 跟转。
6. **状态持久化**：ConfigMap `db-failover-state` 记录当前主库 Pod 名、切换时间、原因。

### 5.4 切换流程（Redis）

1. **确认从库可用**：`redis-replica-0` Running/Ready，`info replication` 返回 `role:slave`。
2. **Fencing 旧主**：见 §5.8。
3. **提升从库**：
   ```bash
   kubectl -n db exec redis-replica-0 -- sh -c 'redis-cli -a "$REDIS_PASSWORD" --no-auth-warning REPLICAOF NO ONE'
   ```
   - 控制器镜像内置 `redis-cli`；轮询 `info replication` 的 `role` 变 `master`，超时 `promoteTimeoutSeconds`。
4. **切流量**：
   ```bash
   kubectl -n db label pod redis-replica-0 app=redis-failover role=primary --overwrite
   kubectl -n db label pod redis-0 app- role- 2>/dev/null || true
   kubectl -n db label pod redis-0 role=standby --overwrite 2>/dev/null || true
   ```
   - `svc/redis-vip` 命中新主库，Endpoints 更新，OpenELB 跟转。
5. **状态持久化**：同 PG。

### 5.5 原主恢复后的处理（反脑裂）

- 原主节点恢复、Pod 重新 Running 后，控制器**不**自动把它切回主库，也**不**给它打 `app=*-failover` 标签。
- 控制器 watch Pod 事件：若发现新主库 Pod 被 StatefulSet 重建（标签丢失），自动按 `db-failover-state` 补打 `app=*-failover,role=primary`。
- 人工把原主降级为备库：
  - PG：清理原主数据目录 → `pg_basebackup` 从新主全量重建 → 配置 `primary_conninfo` → `standby.signal` → 启动。
  - Redis：原主执行 `REPLICAOF <新主 Pod IP> 6379`，并更新 StatefulSet 启动命令中的 `--replicaof`，避免 Pod 重启后变回 master。
- 节点永久故障时：原主 PVC（OpenEBS local hostpath）不可迁移，需人工删除旧 PVC / 重建，或接受该节点数据永久丢失（见 §8 待确认）。

### 5.6 控制器实现

- **形态**：Python 3 + kubernetes Python client，镜像内置 `psql` 与 `redis-cli`；Deployment 2 副本。
- **RBAC**（缺一不可）：
  ```yaml
  rules:
    - apiGroups: [""]
      resources: ["pods", "nodes", "configmaps"]
      verbs: ["get", "list", "watch"]
    - apiGroups: [""]
      resources: ["pods"]
      verbs: ["patch"]                 # 修改 Pod label
    - apiGroups: [""]
      resources: ["pods/exec"]
      verbs: ["create"]                # Redis REPLICAOF NO ONE 必须
    - apiGroups: ["coordination.k8s.io"]
      resources: ["leases"]
      verbs: ["get", "create", "update"]
  ```
  - PG 的 promote 走 `psql` TCP 直连，不依赖 pods/exec；Redis 提升依赖 pods/exec。
- **Lease 选主**：`coordination.k8s.io/v1 Lease` 名 `db-failover-controller`，参数见 §5.2。
- **凭据**：挂载 `postgres-secret`（`PGPASSWORD` 走 env）与 `redis-secret`。
- **状态**：ConfigMap `db-failover-state`（主库名、切换时间、原因）；ConfigMap `db-failover-config`（§5.2 参数）。
- **HA 保证**：只有 leader 执行探测与切换；leader 故障后新 leader 从 `db-failover-state` 恢复状态，接管延迟由 Lease 参数决定（约 15s）。

### 5.7 兼容性风险与处理

| 风险 | 处理 |
|---|---|
| PG `pg_promote()` 需 PG ≥ 13 + 超级用户 | PG 15-vector 满足；用 `postgres` 用户 + TCP 密码 |
| `basebackup` init 容器在 promote 后误重建 | 强制前置改造 init 脚本 + `promoted` 标记（§5.3-4） |
| PG 标签主备都是 `role=standby` | 控制器统一切 `role=primary/standby`，Service 用中立 `app=*-failover` |
| 旧 Pod 残留 failover 标签导致双 Endpoints | 切换时主动 `label pod <old> app- role-`（§5.1/§5.3-5/§5.4-4） |
| 改 STS 触发滚动更新清掉手动标签 | 调整实施顺序（§6）+ controller watch Pod 自动补标签（§5.5） |
| Redis `redis-0` 启动命令写死 master | 原主恢复时人工改 StatefulSet 启动命令为 `replicaof` |
| OpenELB speaker 单节点 SPOF | 已知，本次不改（改会重新引入 `.222` 不可达） |
| 客户端连接不释放 | 切换断开现有 TCP，客户端必须有重连逻辑 |
| 异步复制丢数据 | 用户已接受；切换后原主未同步 WAL 丢弃 |
| 网络分区导致双主 | 见 §5.8，无 STONITH，靠"客户端只走 VIP"+尽力 fencing 缓解 |

### 5.8 脑裂与 Fencing（重要）

本方案**没有 STONITH 强隔离**（无etcd/Patroni/带外管理），因此存在残余脑裂风险：旧主所在节点未真死、只是网络分区时，它可能仍在本地接受写，而控制器已提升备库为新主。

缓解措施（按强度递减）：
1. **客户端只走 VIP（硬性前提）**：所有应用只连 EIP，禁止直连 Pod IP / headless Service。这样即使旧主还在跑，也没有业务流量写到它。需用户确认能保证（见 §8）。
2. **尽力 fencing**：切换前按序尝试：
   - a) 若旧主 Pod 可被 API 操作（Running）：`kubectl -n db exec <old> -- sh -c '...stop server...'` 停库（PG: `pg_ctl -m fast stop`；Redis: `SHUTDOWN NOSAVE`）。
   - b) 若 exec 失败或节点 NotReady：`kubectl -n db delete pod <old> --grace-period=1 --force`（让 kubelet 隔离旧主；节点 NotReady 时该命令可能挂起，设超时）。
   - c) 若两者都失败（节点完全失联）：无法 fence，记录告警，依赖"客户端只走 VIP"防止写入。
3. **双重探测确认**：节点 NotReady 持续 30s **且** SQL 写探测失败才触发，避免网络抖动误切。
4. **旧主恢复后不抢主**：§5.5 明确规则。

**明确 residual risk**：若客户端中存在直连 Pod IP 的旁路，或旧主在失联期间有本地写入，切换后这些数据会与新主冲突。这是方案 1 的固有代价。

## 6. 实施顺序（已按审查意见调整）

**已完成（2026-12-08）**：
- ✅ 恢复误删的 PG Service（`postgres` / `postgres-hl` / `postgres-standby-hl`），VIP `192.168.110.225` 可用。
- ✅ 新建 `svc/redis-vip`，VIP `192.168.110.226` 可用，临时 selector 指向当前主库。

**剩余步骤**：

1. 前置改造（写操作）：修改 PG 两个 STS 的 `basebackup` init 脚本，加 `promoted` 标记判断。**此步会触发 StatefulSet 滚动更新，Pod 重建。**
2. 等滚动更新完成、Pod 稳定 Running。
3. 创建心跳表（PG）与 `db-failover-config` / `db-failover-state` ConfigMap。
4. 注入初始状态：当前主库 Pod 名（`postgres-standby-0` / `redis-0`）。
5. 部署 failover-controller（SA/RBAC/Lease/Deployment）；此时它 watch Pod 并补打 `app=*-failover,role=primary` 标签。
6. 确认新旧主库 Pod 标签正确后，把 `svc/postgres` selector 从 `app=postgres-standby,role=standby` 改为 `app=postgres-failover,role=primary`；把 `svc/redis-vip` selector 从 `app=redis,role=master` 改为 `app=redis-failover,role=primary`。
7. 验证：手动停主库 Pod / 驱逐节点，观察 60s 内自动切换、VIP 可写、客户端重连。
8. 演练原主恢复流程（人工重建备库）。

> 顺序要点：**先改 STS → 等 Pod 重建 → 控制器补标签 → 最后切 Service selector**，避免 Service 无后端导致服务中断。步骤 6 的 selector 切换须与控制器部署原子进行，否则 Redis VIP 在控制器就绪前若主库变化会指错。

## 7. 验证标准

- 正常态：`192.168.110.225:5432` 可读写且 `pg_is_in_recovery()=f`；Redis VIP `info replication` 返回 `role:master`。
- 故障态：`kubectl delete pod <主库>` 或节点 NotReady 后 60s 内 VIP 恢复可写，Pod 标签与 Endpoints 指向新主库。
- 反脑裂：原主恢复后 VIP 仍指向新主库，原主不自动抢主；无双 Endpoints。
- 控制器 HA：2 副本下只发生一次切换（Lease 生效）；leader 故障后新 leader 15s 内接管。
- init 容器：promote 后重启主库 Pod，数据目录不被 `basebackup` 覆盖。

## 8. 用户决策（2026-12-09 已确认）

**用户已拍板**
1. **客户端访问约束**：保证所有客户端只走 VIP，禁止直连 Pod IP / headless Service。这是无 STONITH 方案的安全前提。
2. **残余脑裂风险**：接受"网络分区 + 旁路客户端"下可能出现双主数据冲突（用户已接受异步复制丢几秒，脑裂是不同性质的问题，明确接受）。
3. **原主节点永久故障后的数据处置**：人工重建 PVC + 全量 basebackup（不接受数据永久丢失）。
4. **心跳表**：从可选升为必须（写探测需要），授权在 PG 创建 `db_failover_heartbeat` 表。
5. **授权直接改 StatefulSet**（basebackup init 脚本改造，会触发滚动更新）。

**实施者自主决定（已定）**
6. Redis VIP 地址：已从 `eip-pool-b` 实际分配到 `192.168.110.226`（见 §3.1），不再改动。
7. 告警 webhook：先不接，切换事件写 ConfigMap + 日志，后续按需加。
