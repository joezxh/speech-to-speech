# OpenELB 多网段 EIP 恢复（方案 A）详细分步操作清单

> ## ✅ 最终结论（2026-12-10）：路线 A 实测成功——四网段 EIP 全部对外可达
>
> **在方案 A（单 DS 多节点）失败后，改用"路线 A：同集群多套 speaker DS + 独立 secret 隔离 gossip"，实测成功。** 四个网段（1/40/100/110）的 Layer2 EIP 全部从本机（192.168.180.x）TCP 探活 OPEN，且 110 段 12 个既有 EIP 零回退。
>
> **核心机制（源码实证 OpenELB v0.6.0）**：
> - `layer2/memberlist.go` 的 `joinMembers()` 用硬编码 label `app=openelb,component=speaker` 在 namespace 内找所有 speaker Pod 并全部 Join；`SetBalancer()` 对每条 EIP 从 memberlist 成员中按 `sha256(nodeName#ip)` 选 winner——这是方案 A 失败的根源（跨网段节点可能赢但不能在该二层域发 ARP）。
> - 唯一可用的 gossip 隔离旋钮是 `MEMBER_LIST_SECRET`（环境变量，优先级高于 `--secret`）。**不同 secret 的 speaker 无法互相 gossip**，从而形成独立选举组。
> - 关键工程细节（POC 踩坑）：
>   1. secret 长度必须是 **16/24/32 字节**（memberlist 用 AES）；15/17 字节会 fatal `key size must be 16, 24 or 32 bytes`，speaker 起不来。
>   2. 新增 DS **必须**保留 `component=speaker` label（否则 `joinMembers()` 找不到自己，Join 列表只剩跨 secret 的既有 speaker → `Failed to join ... No installed keys could decrypt the message` fatal）。用额外 label（如 `seg: net40` / `poc: net100`）区分不同 DS，selector 用该额外 label 保持各 DS 独立。
>   3. 各 DS 用**互不相同的 16 字节 secret**（本例：net1=`net001secret0001`、net40=`net040secret0001`、net100=`pocnet100secret1`，原 110 DS 保持默认 `openelb-speakers`）。
>   4. EIP 的 `interface` 必须能在**该 DS 所在节点**解析出与目标 EIP 同网段的网卡：`ens160` 只在部分节点存在（137 节点无 ens160，网卡是 eno1/eno2）。1 段 EIP 因 137 节点无 ens160 而不通，改 `can_reach:192.168.1.1` 后恢复。40 段原本就是 `can_reach:192.168.40.1`。
>   5. Layer2 下改 `spec.interface` 不触发 speaker 重配置（`manager.go:isSpeakerConfigUpdate` 仅非 layer2 响应 interface 变化）——需删除该 DS 的 speaker pod 触发重建才生效。
>
> **最终部署状态（2026-12-10）**：
> | DS | 节点 | secret | EIP 池 | interface |
> |---|---|---|---|---|
> | openelb-speaker（原，110） | 192.168.110.169 | 默认 openelb-speakers | eip-pool-b | ens160 |
> | openelb-speaker-poc-net100 | 192.168.100.169 | pocnet100secret1 | eip-pool-a | ens160 |
> | openelb-speaker-net40 | 192.168.40.30 | net040secret0001 | eip-pool-40 | can_reach:192.168.40.1 |
> | openelb-speaker-net1 | 192.168.1.137 | net001secret0001 | eip-pool-1 | can_reach:192.168.1.1（由 ens160 改） |
>
> **验证证据（15/15 TCP OPEN）**：`192.168.1.240:6379`、`192.168.40.240:6379`、`192.168.100.244:80`、110 段 `.180`/`.220-.230` 共 12 个全部 OPEN。验证脚本 `deploy/openelb-multisegment/verify-multisegment.ps1`，清单在 `deploy/openelb-multisegment/`。
>
> **回滚**：删除 3 个新增 DS（`openelb-speaker-net1`/`net40`/`poc-net100`）即可回到单节点 110-only 稳定态；eip-pool-1 的 interface 如需还原改回 `ens160` 并删 net1 speaker pod。备份在 `192.168.1.137:/home/jiangwei/openelb-routeA-baseline-20261210/`。
>
> **运维约束**：4 套 DS 均为 helm 管理之外的手工资源，`helm upgrade openelb` 不会自动纳管/删除它们，但**不要**给它们加 `app.kubernetes.io/managed-by: Helm` 等标签；每套节点必须互斥（hostNetwork + memberlist 7946 端口不能同节点重复）。测试 Service 在 `eip-poc` namespace（net1/net40 用 redis:7.4-alpine backend 在 100-201，net100 用同款），可按需保留或删除。
>
> 下方 §⛔ 是历史方案 A 失败记录，正文是方案 A 原始清单，均仅作背景，**不再执行**。

- 日期：2026-12-09
- 目标：恢复 `eip-pool-1`（192.168.1.x）、`eip-pool-a`（192.168.100.x）、`eip-pool-40`（192.168.40.x）三个 EIP 池的外部可达性，同时**不回退**已正常的 `eip-pool-b`（192.168.110.x，含 `.222/.223/.225/.226/.227`）。
- 执行方式：每完成一个阶段必须从**本机（192.168.180.x）验证**后方可进入下一阶段。任何阶段失败立即执行 §7 回滚。

> ## ⛔ 执行结论（2026-12-09）：方案 A 实测失败，已完整回滚，不要按本清单重试
>
> **方案 A 被实测证伪**。执行到阶段 2.2 后确认根因：OpenELB 0.6.0 的 memberlist 选举**不区分网段**——所有 speaker 节点都参与所有 EIP 的宣告权竞争，谁赢谁宣告，即使赢的节点不在该 EIP 的二层域。
>
> 实测证据：阶段 2.2 放开 1 段节点后，speaker 日志出现
> `[node-192-168-110-169] wins the right to announce the IP address 192.168.100.244`——110-169 节点（110 段网卡）赢了 `.244`（100 段）的宣告权，但它无法在 100 二层域发 ARP，导致原本在阶段 2.1 已通的 `.244` 再次不通。
>
> **结论**：OpenELB Layer2 在多网段集群中，只要多个 speaker 节点同时在线，就无法保证每个 EIP 由正确网段的节点宣告。方案 A（多节点 speaker + can_reach）不可行。
>
> **已执行操作与回滚状态**：
> - 阶段 0：备份完成（`openelb-speaker-ds.bak-multi-20261209`、`eip-*.bak-20261209` 等，均在 137 的 `/home/jiangwei/`）。
> - 阶段 1：三个池 interface 改为 `can_reach:*` → 已回滚为 `ens160`。
> - 阶段 2.1：放开 100 段 4 节点，`.244` 一度可达（虚假成功——选举偶然选中 100 段节点）。
> - 阶段 2.2：加入 1 段节点后 `.244` 再次不通，确认选举机制缺陷。
> - **当前状态**：已完整回滚到阶段 0 初始态——speaker 单节点收敛于 `node-192-168-110-169`，四个 EIP 池 interface 恢复原值；110 段全通、100/1/40 段不通（与操作前一致）。
>
> **后续方向**：改用方案 B——把所有对外服务迁到已验证可达的 `eip-pool-b`（110 段），弃用其余三池；或升级 OpenELB / 改用 BGP 模式 / 引入 externalIP 直接路由等另案。本清单以下正文仅作历史记录，不再执行。

## 0B. eip-pool-b 扩容执行记录（2026-12-10 已完成）

因多网段方案 A 失败，改为扩容唯一可达的 `eip-pool-b`。原池 `192.168.110.220-230`（11 个）已用满，导致 `speech-to-speech/s2s-console` 长期 `<pending>`。

**关键约束**：OpenELB admission webhook `validate.eip.network.kubesphere.io` 禁止修改已存在 EIP 的 `spec.address`（`the address field is not allowed to be modified`）。**EIP 地址段只能删除重建，不能原地扩容。**

**执行步骤（已成功）**：
1. 全量备份到 `192.168.1.137:/home/jiangwei/eip-rebuild-backup-20261210/`（8 个 namespace 的 Service YAML + eip-pool-b.yaml + IP 映射）。
2. 给全部 11 个 LoadBalancer Service 加固定 IP 注解 `eip.openelb.kubesphere.io/v1alpha1: <原IP>`（先用 `ci/gateway-proxy` 单 Service 验证加注解无感、IP 不变）。此机制由 OpenELB 维护者确认（issue #280）。
3. `kubectl delete eip eip-pool-b`（旧池有 finalizer，删除成功且瞬间完成）。
4. `kubectl apply -f /home/jiangwei/eip-pool-b-new.yaml`（清单见 `deploy/eip-pool-b-new.yaml`，新池 `192.168.110.180-250`，poolSize=71，严格沿用原 interface=ens160/protocol=layer2）。
5. OpenELB 立即按固定 IP 注解重新分配：11 个原 Service 全部拿回**原 IP**，`s2s-console` 分配到 `.180`。

**验证结果**：新池 usage=12/71；全部 12 个 EIP 从本机 TCP 验证 OPEN（`.220-.230` 原 11 个 + `.180` 新增）。零 IP 漂移、零配置变更。

**关键经验**：
- OpenELB EIP 的 `spec.address` 不可变，扩容 = 删除重建。
- 重建前必须给所有 Service 加固定 IP 注解（`v1alpha1`，值为具体 IP），否则原 IP 会漂移。
- 固定 IP 注解要先在旧池上验证无感，再删池。
- 新池地址段不能与其他 Eip 对象重叠；`180-219` 段需确认无节点/静态 IP 占用（本例 `.180` 前确认 110 段节点为 `.60/.61/.165/.167/.169`，静态 `.75`，网关 `.1`，均不冲突或在 180 以下）。

## 1. 现状与根因（已实测，2026-12-09）

| EIP 池 | CIDR | interface | 用量 | 本机可达 |
|---|---|---|---|---|
| eip-pool-b | 192.168.110.220-230 | `ens160` | 8/11 | ✅ 全部 OPEN |
| eip-pool-a | 192.168.100.244-250 | `ens160` | 1/7 | ❌ `.244` TIMEOUT |
| eip-pool-1 | 192.168.1.240-245 | `ens160` | 0/6 | ❌ TIMEOUT |
| eip-pool-40 | 192.168.40.240-250 | `can_reach:192.168.40.1` | 0/11 | ❌ TIMEOUT |

**根因链**：
1. `openelb-speaker` DaemonSet 同时受两个调度约束：原 `nodeAffinity`（11 个节点）+ 2026-12-08 为修 `.222` 问题追加的 `nodeSelector: kubernetes.io/hostname=node-192-168-110-169`。两者 AND → `desiredNumberScheduled=1`，只在 `110-169` 单节点运行。
2. speaker 用 EIP 池的 `interface` 字段找**本节点网卡 IP**：`ens160` 在 `110-169` 节点上是 `192.168.110.169`，与 110 段同网段 → 只宣告 `eip-pool-b`。
3. 对另外三个池，speaker 日志持续报：
   ```
   err="ens160's ip and the eip[192.168.1.240-...] are not in the same network segment"  Eip=eip-pool-1
   err="ens160's ip and the eip[192.168.100.244-...] are not in the same network segment" Eip=eip-pool-a
   err="ens160's ip and the eip[192.168.40.240-...] are not in the same network segment"  Eip=eip-pool-40
   ```
4. 所有**节点 IP 本身从本机都可达**（`.1.137:6443`、`.1.221:22`、`.40.30:8080`、`.100.201:22`、`.100.80:5432` 全 OPEN），证明网络层无问题，纯属 EIP 宣告（ARP）缺失。

**关键约束**：不同节点物理网卡名不一致——实测 `node-192-168-1-137` 的物理网卡是 `eno2`（192.168.1.137），**没有 `ens160`**。因此方案 A 不能靠"固定网卡名 ens160 + 放开 nodeSelector"，必须用 **`can_reach:<网关IP>`** 让 OpenELB 在每个节点上按"能到达该网关的网卡"自动选卡（这是 `eip-pool-40` 已在用的机制）。

## 2. 方案总览

**核心思路**：
- 把三个不通报的 EIP 池 `interface` 从 `ens160` 改成 `can_reach:<该网段网关>`：
  - `eip-pool-1` → `can_reach:192.168.1.1`
  - `eip-pool-a` → `can_reach:192.168.100.1`
  - `eip-pool-40` → 已是 `can_reach:192.168.40.1`（保持不变）
  - `eip-pool-b` → **保持 `ens160` 不动**（已正常，避免回退）
- 移除 speaker DS 的 `nodeSelector`（保留原 `nodeAffinity` 的 11 节点白名单），让 speaker 在所有相关节点运行；每个节点的 speaker 用 `can_reach` 找本节点能到对应网关的网卡，只有同网段的节点才会赢得该 EIP 的宣告权。
- **风险点**：放开 nodeSelector 后，多个 110 段节点都可能参与 `eip-pool-b` 宣告，可能重新引入 `.222` 不可达问题（2026-12-09 前的故障）。因此采用**分阶段放开**：先只放开新增池所需的节点，观察 110 段稳定后再逐步放开。

## 3. 阶段 0：备份（必做，所有改动前）

```bash
# 在 192.168.1.137 上执行（jiangwei 账号）
cd /home/jiangwei

# 备份 speaker DS 当前状态（含 nodeSelector 收敛态）
kubectl -n openelb get ds openelb-speaker -o yaml > openelb-speaker-ds.bak-multi-20261209

# 备份四个 EIP 池
for p in eip-pool-1 eip-pool-40 eip-pool-a eip-pool-b; do
  kubectl get eip $p -o yaml > eip-${p}.bak-20261209
done

# 记录当前 speaker 节点与 EIP 分配
kubectl -n openelb get pods -o wide | grep speaker > speaker-pods.before-20261209
kubectl get svc -A -o wide | grep LoadBalancer > svc-lb.before-20261209

# 确认备份成功
ls -l *bak-20261209 *before-20261209
```

## 4. 阶段 1：修正三个 EIP 池的 interface（不改 speaker，风险最低）

先只改 EIP 池定义，此时 speaker 仍在 110-169 单节点。**预期**：110 段（eip-pool-b）不受影响；其余三池的报错信息从 `ens160's ip ... not in same segment` 变为 `can_reach ...` 相关（因为 110-169 节点也到不了 1.1/100.1/40.1，或能到但网卡 IP 不同段）——这是中间态，不要求此时就通。

```bash
# eip-pool-1: ens160 -> can_reach:192.168.1.1
kubectl patch eip eip-pool-1 --type=merge \
  -p '{"spec":{"interface":"can_reach:192.168.1.1"}}'

# eip-pool-a: ens160 -> can_reach:192.168.100.1
kubectl patch eip eip-pool-a --type=merge \
  -p '{"spec":{"interface":"can_reach:192.168.100.1"}}'

# eip-pool-40: 已是 can_reach:192.168.40.1，确认即可
kubectl get eip eip-pool-40 -o jsonpath='{.spec.interface}'; echo
```

**验证阶段 1**：
```bash
# 1) 三个池的 interface 已更新
kubectl get eip -o custom-columns=NAME:.metadata.name,IFACE:.spec.interface,ADDR:.spec.address

# 2) 关键：eip-pool-b 仍然可达（从本机验证 .222/.223/.225）
#    本机 PowerShell:
#    Test-NetConnection 192.168.110.222 -Port 8080
#    Test-NetConnection 192.168.110.223 -Port 443
#    Test-NetConnection 192.168.110.225 -Port 5432
#    三者必须全部 TcpTestSucceeded=True，否则执行 §7 回滚 eip-pool-b 不受影响也应确认
```

> 注意：`kubectl patch eip` 对 spec.interface 的修改，OpenELB controller 会 reconcile 并更新状态。若 `can_reach` 语法在本版本（0.6.0）不被 EIP CRD 接受，patch 会报错——此时执行 §7 回滚，改走 §8 备选方案。

## 5. 阶段 2：分阶段放开 speaker 调度（核心，风险最高）

**原则**：一次只放开一个网段的一组节点，验证「新池通 + 110 段不回退」后再放下一组。

### 5.1 先放开 100 段（eip-pool-a 已有 1 个分配 .244，验证价值最高）

当前 nodeSelector 是单值 `hostname=node-192-168-110-169`。改为 `In` 列表，加入一个 100 段节点（选 `node-192-168-100-169`，它也是 control-plane 附近、长期在线）：

```bash
kubectl -n openelb patch ds openelb-speaker --type=json -p '[
  {"op":"remove","path":"/spec/template/spec/nodeSelector"}
]'
# 然后重新设定 nodeSelector 为 In 表达式（用 nodeAffinity 已足够，见下）
```

实际上更稳妥的做法：**直接删除 nodeSelector**，让原有的 `nodeAffinity.matchExpressions[hostname In 11节点]` 生效（speaker 会调度到全部 11 个节点）。但为控制风险，**改用临时 nodeAffinity 精确指定**本阶段放开的节点。用 patch-file 避免引号问题：

```bash
cat > /home/jiangwei/speaker-stage2-100.json <<'EOF'
{
  "spec": {
    "template": {
      "spec": {
        "nodeSelector": null,
        "affinity": {
          "nodeAffinity": {
            "requiredDuringSchedulingIgnoredDuringExecution": {
              "nodeSelectorTerms": [
                {
                  "matchExpressions": [
                    {
                      "key": "kubernetes.io/hostname",
                      "operator": "In",
                      "values": [
                        "node-192-168-110-169",
                        "node-192-168-100-169",
                        "node-192-168-100-201",
                        "node-192-168-100-80"
                      ]
                    }
                  ]
                }
              ]
            }
          }
        }
      }
    }
  }
}
EOF
kubectl -n openelb patch ds openelb-speaker --type=merge --patch-file=/home/jiangwei/speaker-stage2-100.json
kubectl -n openelb rollout restart ds/openelb-speaker
kubectl -n openelb rollout status ds/openelb-speaker --timeout=120s
```

**验证阶段 2.1**（必须全部满足）：
```bash
# speaker 现在应在 4 个节点运行
kubectl -n openelb get pods -o wide | grep speaker

# 查看 100 段是否已宣告（期望出现 192.168.100.244 的 ARP response）
kubectl -n openelb logs ds/openelb-speaker --tail=300 | grep 192.168.100.244

# 本机验证：
#   Test-NetConnection 192.168.100.244 -Port 80  -> True
#   Test-NetConnection 192.168.110.222 -Port 8080 -> True（110 段不回退）
#   Test-NetConnection 192.168.110.225 -Port 5432 -> True
```

### 5.2 放开 1 段（eip-pool-1）

`.240-.245` 当前无分配。先临时给一个 Service 分配 `.240` 做验证（或用 `kubectl get eip eip-pool-1` 确认分配后再测）。放开节点 `node-192-168-1-137`、`node-192-168-1-221`：

```bash
cat > /home/jiangwei/speaker-stage2-1seg.json <<'EOF'
{
  "spec": {
    "template": {
      "spec": {
        "affinity": {
          "nodeAffinity": {
            "requiredDuringSchedulingIgnoredDuringExecution": {
              "nodeSelectorTerms": [
                {
                  "matchExpressions": [
                    {
                      "key": "kubernetes.io/hostname",
                      "operator": "In",
                      "values": [
                        "node-192-168-110-169",
                        "node-192-168-100-169",
                        "node-192-168-100-201",
                        "node-192-168-100-80",
                        "node-192-168-1-137",
                        "node-192-168-1-221"
                      ]
                    }
                  ]
                }
              ]
            }
          }
        }
      }
    }
  }
}
EOF
kubectl -n openelb patch ds openelb-speaker --type=merge --patch-file=/home/jiangwei/speaker-stage2-1seg.json
kubectl -n openelb rollout restart ds/openelb-speaker
kubectl -n openelb rollout status ds/openelb-speaker --timeout=120s
```

**验证阶段 2.2**：
```bash
# 确认 1 段节点上有 speaker
kubectl -n openelb get pods -o wide | grep -E '1-137|1-221'

# speaker 日志确认 eip-pool-1 不再报 not-in-same-segment（或出现 .240 宣告）
kubectl -n openelb logs ds/openelb-speaker --tail=300 | grep -E '192.168.1.24|eip-pool-1'

# 本机验证 110 段仍正常（关键防回退）
#   Test-NetConnection 192.168.110.222 -Port 8080 -> True
```

### 5.3 放开 40 段（eip-pool-40，最后）

放开 `node-192-168-40-30`（注意：该节点曾有 OpenELB ARP 宣告问题，放最后并重点观察）：

```bash
cat > /home/jiangwei/speaker-stage2-40.json <<'EOF'
{
  "spec": {
    "template": {
      "spec": {
        "affinity": {
          "nodeAffinity": {
            "requiredDuringSchedulingIgnoredDuringExecution": {
              "nodeSelectorTerms": [
                {
                  "matchExpressions": [
                    {
                      "key": "kubernetes.io/hostname",
                      "operator": "In",
                      "values": [
                        "node-192-168-110-169",
                        "node-192-168-100-169",
                        "node-192-168-100-201",
                        "node-192-168-100-80",
                        "node-192-168-1-137",
                        "node-192-168-1-221",
                        "node-192-168-40-30"
                      ]
                    }
                  ]
                }
              ]
            }
          }
        }
      }
    }
  }
}
EOF
kubectl -n openelb patch ds openelb-speaker --type=merge --patch-file=/home/jiangwei/speaker-stage2-40.json
kubectl -n openelb rollout restart ds/openelb-speaker
kubectl -n openelb rollout status ds/openelb-speaker --timeout=120s
```

**验证阶段 2.3**：
```bash
kubectl -n openelb logs ds/openelb-speaker --tail=300 | grep -E '192.168.40.24|eip-pool-40'
# 本机验证 110 段、100 段仍正常
```

### 5.4 最终：放开全部 11 节点（可选）

若前三阶段全部稳定，删除临时 affinity 里的白名单，恢复 Helm 原本的 11 节点 nodeAffinity（即删除 `/spec/template/spec/affinity` 让 Helm 管理的值生效，或直接列出全部 11 节点）：

```bash
kubectl -n openelb patch ds openelb-speaker --type=json -p '[
  {"op":"remove","path":"/spec/template/spec/affinity"}
]'
# 需确认删除 affinity 后 Helm 原 nodeAffinity 是否还在——本 DS 的 nodeAffinity 是 Helm 模板字段，
# remove pod template 的 affinity 会清掉它，导致调度到全部节点（含无 ens160 的节点）。
# 更稳妥：保留 affinity 但把 values 换成全部 11 节点，见 §5.3 的 values 列表。
```

> **建议停在 5.3 的状态即可**（7 个节点：110×1 + 100×3 + 1×2 + 40×1），不必强行放开全部 11 节点。这样既是多网段 HA，又把无谓节点排除在外。

## 6. 最终验收清单（全部满足才算成功）

```bash
# 1) speaker 分布符合预期
kubectl -n openelb get pods -o wide | grep speaker

# 2) 四个 EIP 池无 reconcile error
kubectl -n openelb logs ds/openelb-speaker --tail=500 | grep -E 'not in the same network segment' | tail -5
#    期望：无输出（或只剩无害的历史记录）

# 3) 本机 TCP 验证（ PowerShell ）
#   ✅ 192.168.110.222:8080  (aihub/strata)     -- 防回退
#   ✅ 192.168.110.223:443   (argocd)           -- 防回退
#   ✅ 192.168.110.225:5432  (db/postgres)      -- 防回退
#   ✅ 192.168.110.226:6379  (db/redis-vip)     -- 防回退
#   ✅ 192.168.100.244:80    (higress-100)      -- 本轮目标
#   ✅ 192.168.1.240:<svc端口> (eip-pool-1 新分配后) -- 本轮目标
#   ✅ 192.168.40.240:<svc端口> (eip-pool-40 新分配后) -- 本轮目标
```

## 7. 回滚步骤（任一阶段失败立即执行）

```bash
cd /home/jiangwei

# 1) 恢复 speaker DS 到收敛态（所有改动前）
kubectl -n openelb apply -f openelb-speaker-ds.bak-multi-20261209
kubectl -n openelb rollout restart ds/openelb-speaker
kubectl -n openelb rollout status ds/openelb-speaker --timeout=120s

# 2) 恢复四个 EIP 池 interface
for p in eip-pool-1 eip-pool-40 eip-pool-a eip-pool-b; do
  kubectl apply -f eip-${p}.bak-20261209
done

# 3) 验证 110 段恢复
kubectl -n openelb logs ds/openelb-speaker --tail=100 | grep 192.168.110.222
# 本机: Test-NetConnection 192.168.110.222 -Port 8080 -> True
```

## 8. 备选方案（若 can_reach 在 0.6.0 不被接受）

若 `kubectl patch eip ... interface=can_reach:...` 报错，说明该 OpenELB 版本 EIP CRD 不支持此语法，则：

1. **放弃多网段，走方案 B**：把 `eip-pool-a` 的唯一分配 `higress/higress-gateway-100` 迁到 `eip-pool-b`（分配空闲 IP，如 `.228`），其余三池弃用。改动最小、只依赖已验证的 110 段。
2. 或升级 OpenELB 到支持 `can_reach` 的版本（本次不做）。

## 9. 已知风险与注意事项

- **`.222` 回退风险（最高）**：放开多节点后，110 段 EIP 的宣告权可能在多个 110 节点间切换。若本机 `.222` 变得不通，立即执行 §7 回滚到 nodeSelector 单节点收敛态。这也是为什么 §5 要求每阶段验证 110 段。
- **`can_reach` 需网关可达**：`can_reach:192.168.1.1` 要求 speaker 节点能路由到 `192.168.1.1`。1 段节点（137/221）与 1.1 同段，OK；100 段节点到 100.1，OK；40.30 到 40.1，OK。但 110-169 节点**到不了** 1.1/100.1/40.1（不同网段），所以它不会参与这些池的宣告——这正是期望行为。
- **EIP 池 interface 修改会触发 reconcile**：stage 1 后 controller 会重新处理这些池，日志短暂报错属正常，以 stage 2 最终验证为准。
- **不要动 eip-pool-b**：整个方案 A 中 `eip-pool-b` 的 `spec.interface=ens160` 和分配保持原样，这是当前唯一可达的池，是回滚基线。
- **本机网络**：`192.168.180.94/23` 经网关 `192.168.180.1` 路由访问所有网段，验证结果代表"经网关可达"的真实业务场景。
