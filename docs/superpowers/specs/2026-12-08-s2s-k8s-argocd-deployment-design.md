# speech-to-speech 部署到 Kubernetes + KubeSphere + ArgoCD 配置方案与实施计划

- 日期：2026-12-08
- 目标集群：192.168.1.137（KubeSphere v4.1.3 / Kubernetes v1.28.8 / ArgoCD v2.3.3，KubeSphere DevOps Helm Release `devops-agent`，chart 4.4.0）
- 目标应用：本仓库 `speech-to-speech-src`（pipeline + console 双工作负载）
- 文档性质：只读探测后的落地方案；**尚未在集群执行任何写操作**

## 变更记录（2026-12-08，目标节点改址）

用户决定：**137 上的 GPU 暂不释放**；改以 `192.168.40.30` 为目标节点，先确认并停掉该机上 Docker 方式部署的 speech-to-speech，再把应用部署到该机 GPU。因此下方正文里所有 `node-192-168-1-137` 的 GPU 相关描述（GPU 节点、亲和性、门禁 Job、PVC 绑定节点）在实施时应替换为 `node-192-168-40-30`，其余 ArgoCD / Git / 流水线 / 回滚设计不变。40.30 专项探测结论：

| 项目 | 实测值 |
|---|---|
| K8s 节点 | `node-192-168-40-30` Ready/worker，v1.28.8，**无 GPU 标签、无 device plugin**（现仅 system pod） |
| Docker s2s | `/home/wan/speech-to-speech/docker-compose.split.yml`，project `s2s-split`；`s2s-split-s2s-pipeline-1`（`s2s-agent:4030-4`，:8765）+ `s2s-split-s2s-console-1`（`s2s-console:4030-3`，宿主 8010→8000），均 Up 10 天 |
| GPU 绑定 | pipeline `DeviceRequests.DeviceIDs=["1"]`，即 **GPU1**；GPU0 被 kev-0.8b + qwen3-vl reranker/embedding 占用（compose 注释：94.5%） |
| GPU UUID | GPU0 `GPU-0ca1dd48-d2fe-d6bd-6e04-455b56eb7794`；GPU1 `GPU-cdb5ab93-9b23-72bd-68a2-95ab48ea3826`（`/proc/driver/nvidia/gpus/*/information`，按 PCI 顺序） |
| 阻塞项 | `nvidia-smi` 报 `Failed to initialize NVML: Driver/library version mismatch`：内核模块 **595.99.02** vs 用户态库 **595.112.07**（驱动升级未重启）；NVML 不可用时 device plugin 无法发现 GPU，需先重启该机或将用户态库降级到 595.99.02 |
| GPUStack | `gpustack` 容器 `NVIDIA_VISIBLE_DEVICES=all`、DeviceRequests `Count:-1`；交给 K8s 后必须限制为 GPU0，否则与 K8s Pod 争抢 |
| 模型缓存 | `/home/wan/speech-to-speech/cache` 绑定挂载到容器 `/root/.cache/`；SenseVoice 另挂 `./cache/sensevoice-small:/usr/src/app/cache/sensevoice-small:ro`；K8s 可复用该 hostPath |
| 身份冲突 | Docker s2s 用 `S2S_AGENT_MACHINE_ID=pipeline-3030` 且共享 `s2s_db`；K8s 版本必须换 id（如 `pipeline-3030-k8s`）并避免 token 互相覆盖（历史症状 heartbeat 401） |

> 上述停容器与重启主机均为写操作，须用户明确确认后执行；当前仅完成只读探测。

---

## 0. 执行摘要与已核验事实

### 0.1 集群实况（2026-12-08 通过 SSH 只读探测）

| 项目 | 实测值 | 对方案的影响 |
|---|---|---|
| 节点数 | 13 个，全部 v1.28.8；`node-192-168-100-169` 处于 SchedulingDisabled | 排除不可用节点 |
| GPU 节点 | **仅 `node-192-168-1-137` 1 个**：标签 `gpu=true`、`nvidia.com/gpu.present=true`、`ai-engine.goodrain.com/gpu-provider=standard`、`cpu=true`、`kubeflow=true`；无污点 | 节点亲和性必须指向该节点；它同时是 control-plane，建议预留容忍 |
| K8s 可见 GPU | **每节点 `nvidia.com/gpu: 1`，全局仅 1 张**；device plugin 以 `NVIDIA_VISIBLE_DEVICES=GPU-87899299-…` 只暴露 1 张，DaemonSet 名 `nvidia-device-plugin-daemonset-gpu1`，`runtimeClassName: nvidia` | 每 Pod 只能申请 1 卡；pipeline 副本数上限=1 |
| GPU 当前占用 | `nvidia.com/gpu 1/1` 已分配给 `aihub/strata-qwen4-d5556f9f-pwp4r`（requests 4C/32Gi/1GPU，limits 16C/64Gi/1GPU） | **当前无空闲 GPU，不能直接部署**；见 §2.2 |
| 宿主显卡 | 2× RTX 4090 48GB；`nvidia-smi` 显示已用约 46.9GB / 48.0GB，利用率 0% / 98%（第 2 张未暴露给 K8s，也不空闲） | 无法通过“第二张卡”绕过 |
| ArgoCD | ns `argocd`；AppProject：`default`、`mediation-devopsncr4r`；Application：`mediation-web`（project `default`，source `ssh://git@gitlab.hztianque.com:22016/mediation-platform/mediation-web.git`，path `deploy/ci`，targetRevision `main`，syncPolicy `automated: {}`）；repo secret：`mediation-web-repo`、`mediation-ai-repo`（git/ssh 类型） | 复用同一 ArgoCD 实例；**新目标仓库用 HTTP token 认证，与既有 SSH key 方式不同** |
| GitLab | 目标仓库 `http://gitlab.hztianque.com/tianQAI/speech-to-speech.git`（本地工作区 remote `tianque` 即此地址）；集群解析到 `115.236.101.205`，HTTP 301→HTTPS，私有仓库需凭据 | ArgoCD 用 HTTP basic auth（project access token）；CI 回写需 write 权限 token |
| 入口 | Higress IngressClass，入口 IP `192.168.110.221`；示例 host `mediation.test`、`tiaojie.hztianque.com` | 新增 `s2s.test` / `s2s.<domain>` 走同一入口 |
| 存储类 | `local`(default)、`general-ssd`、`db-high-iops`、`local-path` 均为 WaitForFirstConsumer；无 RWX | 模型缓存用 RWO PVC，随 Pod 调度绑定到 GPU 节点 |
| 镜像拉取 | 多 namespace 已有 `acr-regcred`（kubernetes.io/dockerconfigjson） | 新 namespace 复制该 Secret 即可 |
| ArgoCD CLI | 登录宿主无 `argocd` CLI | 用 `kubectl apply` / `kubectl exec` 管理，或在临时容器装 CLI |
| 工作空间 | namespace 需带 `kubesphere.io/workspace=tianquekeji`、`kubesphere.io/managed=true` | 与 `ci` namespace 对齐，纳入 KubeSphere |

### 0.2 应用侧实况（仓库代码核验）

| 项目 | 确定事实 |
|---|---|
| 镜像 | `Dockerfile.agent`（CUDA 13 / cu130，端口 8765+18081，入口 `speech-to-speech serve -f /app/config/prod.yaml --name prod --with-agent`）作 GPU pipeline 镜像；`Dockerfile.console`（python:3.12-slim，端口 8000，`alembic upgrade head && uvicorn ...`）作 CPU console 镜像 |
| 默认监听 | 代码默认 `127.0.0.1:8765`；**部署配置必须覆盖为 `0.0.0.0:8765`**（`config/split-2b/prod.yaml`） |
| 端点 | WS `/v1/realtime`；观测 `GET /v1/pool`、`GET /v1/usage`；ASR `/v1/audio/transcriptions`；TTS `/v1/audio/speech`；SER `/v1/audio/emotion` + `/v1/audio/emotion/health`；声纹 `/v1/audio/embeddings`；console `GET /api/v1/health` |
| 会话状态 | 内存 `PipelineUnit` 池 + `RealtimeService._conns`，无共享状态；当前 `num_pipelines=1` |
| 显存 | 常驻管线 FP16 约 6–9GB；单路实测约 4.6GB；Qwen3-TTS 3.4GB、Qwen3-ASR 1.8GB；RTX 4090 48GB 单卡充裕 |
| 卷 | `/root/.cache`（模型 RW）、`/opt/silero-vad`（RO）、`/app/config`、`/app/data`、`/app/catalog/parameter-catalog.yaml`（RO）；NLTK 已烤入镜像 |
| 仓库 K8s 资产 | **无任何** k8s/helm/argo manifest，需新建 `deploy/` 目录 |

### 0.3 三个必须先处理的约束

1. **GPU 已被占满**：必须先释放 `aihub/strata-qwen4` 的 1 张卡，或先为集群增加第 2 个 GPU 节点并把 device plugin 暴露给它。这是硬性前置条件，不是优化项。
2. **GitLab 认证方式变化**：目标仓库已确认为 `http://gitlab.hztianque.com/tianQAI/speech-to-speech.git`；该地址 301 跳转到 HTTPS 且为私有仓库，需为 ArgoCD 配置 HTTP token（而非集群现有的 SSH key）。
3. **无现成 K8s 清单**：需先在应用仓库提交 `deploy/`（base + prod overlay）作为 ArgoCD 的 source。

---

## 1. 方案总体设计

### 1.1 方案比较与选择

| 方案 | 做法 | 优点 | 缺点 | 结论 |
|---|---|---|---|---|
| **A（推荐）** | pipeline 与 console 拆成两个 Deployment；Kustomize base + prod overlay；ArgoCD ApplicationSet（env 列表生成整栈 Application）+ 自动同步 | 与现有 split 生产形态一致；GPU 与 CPU 独立扩缩；符合集群已有 `mediation-web` 的 GitOps 惯例；无新增组件 | 需新建 `deploy/` 目录 | **采用** |
| B | `Dockerfile.allinone` 单 Pod 同时跑 console+pipeline | 清单最少 | GPU 与 CPU 耦合；console 重启会打断语音会话；无法独立扩容；仍需处理 GPU 门禁 | 不采用 |
| C | 先写 Helm Chart 再交给 ArgoCD | 参数化强 | 仓库无 Chart，增加维护面；ArgoCD 原生支持 Kustomize，无额外收益 | 不采用 |

### 1.2 流量与部署拓扑

```text
用户浏览器
   │ WSS/HTTPS
   ▼
Higress Ingress (192.168.110.221)
   ├── s2s.<domain>      → Service s2s-pipeline:8765   → Pod s2s-pipeline (1 副本, GPU)
   └── s2s-console.<domain> → Service s2s-console:8000  → Pod s2s-console (2 副本, CPU)
                                                              │
                                                              └── PIPELINE_BASE_URL=http://s2s-pipeline:8765
```

- **会话亲和**：当前 pipeline 固定 1 副本，Service 不需要会话亲和；`lb_mode` 保持 `off`（不要开 `proxy`，proxy 模式需要实例注册表和 agent token，历史上曾导致 WS 403）。未来多卡多副本时再引入 console 实例注册表或 Ingress 层 cookie 亲和。
- **同步链路**：GitLab `main` 分支 `deploy/overlays/prod` → ArgoCD ApplicationSet → Application → K8s 资源。

### 1.3 命名约定

```text
namespace          : speech-to-speech
AppProject         : speech-to-speech
ApplicationSet     : speech-to-speech            (ns argocd)
Application        : speech-to-speech-prod       (由 ApplicationSet 生成)
Repo secret        : speech-to-speech-repo       (ns argocd, git/ssh)
ServiceAccount     : s2s-gpu-gate                (ns speech-to-speech, 预创建)
PVC                : s2s-model-cache
Ingress host       : s2s.test / s2s-console.test（演示）；生产替换为真实域名
```

---

## 2. 前置检查与权限配置（Phase 0）

> 以下命令中的凭据使用用户提供的值，不在文档中明文落盘。建议登录后导出 `KUBECONFIG`。

### 2.1 集群访问与健康检查

```bash
# 在 192.168.1.137 宿主执行（SSH 登录账号 jiangwei）
kubectl get nodes -o wide
kubectl get deploy -n argocd
kubectl get applications.argoproj.io -A
kubectl get sc
kubectl get ingressclass
```

验收：13 节点 Ready（100-169 除外）、ArgoCD 6 个组件 Running、`higress` IngressClass 存在。

### 2.2 GPU 前置门禁（**硬性阻断**）

```bash
# 查看唯一 GPU 节点的可分配/已分配
kubectl describe node node-192-168-1-137 | grep -A12 'Allocated resources'

# 找出占用者
kubectl get pods -A -o json | grep -B8 '"nvidia.com/gpu":"1"' | grep -E 'namespace|name'
# 已知结果：aihub / strata-qwen4-d5556f9f-pwp4r

# 释放方案（二选一，需业务确认）
# 方案 1：临时缩容占用者（若该服务允许中断）
kubectl -n aihub scale deploy/strata-qwen4 --replicas=0
# 方案 2：新增 GPU 节点并让 device plugin 暴露它（推荐长期方案）
#   a) 新节点打标签 gpu=true / nvidia.com/gpu.present=true / ai-engine.goodrain.com/gpu-provider=standard
#   b) 复制 kube-system/nvidia-device-plugin-daemonset-gpu1，去掉 nodeSelector 固定 hostname，
#      或新增一个 DaemonSet 只选中新节点并设置该卡的 UUID
#   c) kubectl describe node <新节点> | grep 'nvidia.com/gpu' 确认可分配 ≥1

# 门禁判据（必须同时满足才进入下一步）
FREE=$(kubectl get node node-192-168-1-137 -o jsonpath='{.status.allocatable.nvidia\.com/gpu}')
USED=$(kubectl describe node node-192-168-1-137 | awk '/nvidia.com\/gpu/{print $3; exit}')
test "$FREE" -gt 0
```

> 注意：即使 K8s 释放了这 1 张卡，宿主 `nvidia-smi` 显示第 2 张未暴露的 4090 也接近满载；不要试图用 `CUDA_VISIBLE_DEVICES` 绕过 device plugin，否则会造成资源争抢。

### 2.3 GitLab 仓库与 HTTP Token 凭据

目标仓库：`http://gitlab.hztianque.com/tianQAI/speech-to-speech.git`（本地工作区已配置 remote `tianque`）。实测集群侧 DNS 解析到 `115.236.101.205`，HTTP 返回 301（跳转 HTTPS），`git ls-remote` 提示需要用户名 → 私有仓库，必须用 HTTP basic auth（GitLab project access token）。

```bash
# 在 GitLab 项目 Setting → Access Tokens 创建 token：
#   ArgoCD 只读 token：read_repository
#   CI 回写 token：write_repository + read_repository
# 用只读 token 在 argocd namespace 创建 repository Secret
kubectl -n argocd create secret generic speech-to-speech-repo \
  --from-literal=url='http://gitlab.hztianque.com/tianQAI/speech-to-speech.git' \
  --from-literal=type='git' \
  --from-literal=username='oauth2' \
  --from-literal=password='<ARGOCD_READONLY_TOKEN>'
kubectl -n argocd annotate secret speech-to-speech-repo \
  argocd.argoproj.io/secret-type=repository --overwrite

# 或安装 argocd CLI 后：
argocd repo add http://gitlab.hztianque.com/tianQAI/speech-to-speech.git \
  --username oauth2 --password '<ARGOCD_READONLY_TOKEN>'
```

- ArgoCD 的 git 客户端会跟随 301 到 HTTPS；若目标 GitLab 使用自签证书，需在 repo server 开启 `insecure` 或挂载 CA（先用 UI 的 "Test connection" 确认）。
- CI 回写镜像 tag 用另一个有 `write_repository` 的 token（见 §5.2）。
- 验证：ArgoCD UI → Settings → Repositories 显示 `Successful`。

### 2.4 KubeSphere 工作空间 / 命名空间 / RBAC

```bash
# AppProject 与 RBAC 见 §4.1、§4.2
# 预创建 GPU 门禁 SA（不进 Git，避免 AppProject 放开 cluster-scoped 权限）
kubectl -n speech-to-speech create sa s2s-gpu-gate
kubectl create clusterrole s2s-node-reader --verb=get,list --resource=nodes
kubectl create clusterrolebinding s2s-gpu-gate-node-reader \
  --clusterrole=s2s-node-reader --serviceaccount=speech-to-speech:s2s-gpu-gate
```

### 2.5 镜像仓库凭据

```bash
# 从 ci namespace 复制已有 ACR 凭据
kubectl -n ci get secret acr-regcred -o json | jq 'del(.metadata.resourceVersion,.metadata.uid,.metadata.creationTimestamp) | .metadata.namespace="speech-to-speech" | .metadata.name="acr-regcred"' | kubectl apply -f -
```

### 2.6 应用仓库改造要求

在目标仓库 `http://gitlab.hztianque.com/tianQAI/speech-to-speech.git` 的 `main` 分支新增 `deploy/` 目录（结构见 §4.6），其中包含：

- `base/`：Namespace、ResourceQuota、LimitRange、ConfigMap、PVC、GPU 门禁 Job、两个 Deployment/Service/Ingress；
- `overlays/prod/kustomization.yaml`：镜像 tag、域名、副本数等差异化配置；
- `.gitlab-ci.yml`：构建镜像 → 回写 `overlays/prod/kustomization.yaml` 的 `images.newTag` → 触发 ArgoCD webhook。

---

## 3. GPU 资源调度与节点亲和性配置

### 3.1 规则设计

| 目标 | 配置手段 |
|---|---|
| 只调度到 GPU 节点 | `nodeAffinity.requiredDuringSchedulingIgnoredDuringExecution`：`nvidia.com/gpu.present In [true]`、`gpu In [true]`、`ai-engine.goodrain.com/gpu-provider In [standard]` |
| 只调度到唯一可用节点 | `nodeSelector.kubernetes.io/hostname: node-192-168-1-137`（显式且可审计；新增 GPU 节点后改为 `matchExpressions` 多值） |
| 容忍控制平面 | `toleration`: `node-role.kubernetes.io/control-plane:NoSchedule`；当前无污点，加上是为了未来加固不中断 |
| 获取 GPU | `resources.requests/limits.nvidia.com/gpu: 1`（device plugin 自动注入 `NVIDIA_VISIBLE_DEVICES`） |
| 避免资源争抢 | 1 Pod = 1 卡；`strategy.type: Recreate`（避免滚动时瞬间申请第二张卡）；CPU/内存 requests 4C/12Gi、limits 8C/24Gi；PVC WaitForFirstConsumer 绑定到同节点 |
| 运行时 | `runtimeClassName: nvidia`（与 device plugin DaemonSet 一致） |
| 启动门禁 | `PreSync` Hook Job 检查可分配 GPU，未满足则**阻止同步**，避免 Pod 永久 Pending |

### 3.2 Pipeline Deployment 关键片段（完整清单见 §6.5）

```yaml
spec:
  replicas: 1
  strategy:
    type: Recreate
  template:
    spec:
      runtimeClassName: nvidia
      imagePullSecrets:
        - name: acr-regcred
      nodeSelector:
        kubernetes.io/hostname: node-192-168-1-137
      affinity:
        nodeAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
            nodeSelectorTerms:
              - matchExpressions:
                  - key: nvidia.com/gpu.present
                    operator: In
                    values: ["true"]
                  - key: gpu
                    operator: In
                    values: ["true"]
                  - key: ai-engine.goodrain.com/gpu-provider
                    operator: In
                    values: ["standard"]
      tolerations:
        - key: CriticalAddonsOnly
          operator: Exists
        - key: node-role.kubernetes.io/control-plane
          operator: Exists
          effect: NoSchedule
      containers:
        - name: pipeline
          resources:
            requests: {cpu: "4", memory: 12Gi, nvidia.com/gpu: "1"}
            limits:   {cpu: "8", memory: 24Gi, nvidia.com/gpu: "1"}
```

### 3.3 多 GPU 扩展规则（当前不适用，预留）

1. 新增 GPU 节点后，把 `nodeSelector` 换成 `matchExpressions` 的 `hostname In [node-192-168-1-137, <新节点>]`；
2. `replicas = 可用 GPU 数 - 预留给其他业务的卡数`，仍保持 1 Pod/卡；
3. 多副本时必须在 Ingress 或 console 实例注册表启用会话亲和，否则 `/v1/realtime` 会因内存会话丢失而中断；
4. 不要在同一 Pod 内混部本地 LLM 与 pipeline（12GB 卡场景已证明会 OOM）。

### 3.4 模型缓存 PVC 与预热

- `storageClass: general-ssd`（openebs local，Retain，WaitForFirstConsumer），容量 **100Gi**（Qwen3-TTS Base 约 4.54GB、ASR 约 3.4GB、其余模型合计建议留足余量）。
- 因为 WaitForFirstConsumer，PVC 会在 pipeline Pod 调度到 GPU 节点后才绑定，天然保证同节点。
- 预热：首次使用一次性 Job（nodeAffinity 同 GPU 节点、挂载同一 PVC）从对象存储/镜像仓库拉取模型到 `/root/.cache`；或使用 `initContainer` 在 Pod 启动前完成。不要在每次 Pod 启动时在线拉模型。
- `silero-vad`、`nltk_data` 烤入镜像或只读挂载，避免运行时访问 GitHub / nltk.org（集群内已验证不可达）。

---

## 4. ArgoCD 配置清单

### 4.1 AppProject（`argocd` namespace）

```yaml
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: speech-to-speech
  namespace: argocd
spec:
  description: "speech-to-speech GPU pipeline + CPU console on KubeSphere cluster"
  sourceRepos:
    - 'http://gitlab.hztianque.com/tianQAI/speech-to-speech.git'
  destinations:
    - server: https://kubernetes.default.svc
      namespace: speech-to-speech
  clusterResourceWhitelist: []          # 不授予集群级资源；GPU 门禁 SA 在 Phase 0 预创建
  namespaceResourceWhitelist:
    - group: '*'
      kind: '*'
```

### 4.2 仓库 Secret

见 §2.3；Secret 名 `speech-to-speech-repo`，annotation `argocd.argoproj.io/secret-type: repository`，data 含 `url`、`type: git`、`username`、`password`（HTTP token，非 SSH key）。

### 4.3 ApplicationSet（`argoproj.io/v1alpha1`）

```yaml
apiVersion: argoproj.io/v1alpha1
kind: ApplicationSet
metadata:
  name: speech-to-speech
  namespace: argocd
spec:
  generators:
    - list:
        elements:
          - env: prod
            ns: speech-to-speech
            path: deploy/overlays/prod
            host: s2s.test
            consoleHost: s2s-console.test
  template:
    metadata:
      name: 'speech-to-speech-{{env}}'
      namespace: argocd
      labels:
        app.kubernetes.io/name: speech-to-speech
    spec:
      project: speech-to-speech
      source:
        repoURL: 'http://gitlab.hztianque.com/tianQAI/speech-to-speech.git'
        targetRevision: main
        path: '{{path}}'
      destination:
        server: https://kubernetes.default.svc
        namespace: '{{ns}}'
      syncPolicy:
        automated:
          prune: true
          selfHeal: true
        syncOptions:
          - CreateNamespace=true
          - PruneLast=true
        retry:
          limit: 5
          backoff: {duration: 10s, factor: 2, maxDuration: 3m}
```

> 该 ApplicationSet 用 env 列表生成整栈 Application（namespace/quota/config/pvc/console/pipeline 由同一 Application 管理），避免多个 Application 争夺同一资源的 owner 归属。新增环境时只需在 `elements` 增加一行。

### 4.4 同步策略要点

| 项 | 值 | 理由 |
|---|---|---|
| automated.prune | true | Git 中删除资源时同步清理 |
| automated.selfHeal | true | 防止手工 `kubectl edit` 漂移 |
| syncOptions | `CreateNamespace=true`、`PruneLast=true` | 自动建 ns；先创建新资源再删旧资源，减少语音服务中断 |
| retry | limit 5，10s→3m 指数退避 | 应对镜像拉取/网络抖动 |
| sync waves | 0：Namespace/Quota/ConfigMap/PVC；10：模型预热 Job；20：console；30：pipeline | 保证依赖顺序 |
| PreSync Hook | GPU 门禁 Job（见 §6.4） | GPU 不足时直接判失败，不让 Pod 卡 Pending |
| 例外 | Secret 不进 Git（外部 `kubectl apply`），Application 不管理 | 凭据不落 Git |

### 4.5 ArgoCD UI / Webhook 入口

当前 `argocd` namespace 无 Ingress；为使用 GitLab webhook 与查看同步状态，新增 Higress Ingress：

```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: argocd
  namespace: argocd
spec:
  ingressClassName: higress
  rules:
    - host: argocd.test
      http:
        paths:
          - path: /
            pathType: Prefix
            backend:
              service:
                name: devops-agent-argocd-server
                port: {number: 80}
```

Webhook secret（在 `argocd-secret` 中设置 `webhook.gitlab.secret`，值由用户生成）：

```bash
WEBHOOK_SECRET=$(openssl rand -hex 24)
kubectl -n argocd patch secret argocd-secret \
  -p "{\"stringData\":{\"webhook.gitlab.secret\":\"$WEBHOOK_SECRET\"}}"
```

### 4.6 Git 仓库 `deploy/` 结构

```text
deploy/
  base/
    namespace.yaml
    quota.yaml
    configmap.yaml          # prod.yaml / instances.yaml（ConfigMap data）
    pvc.yaml
    gpu-gate-job.yaml       # PreSync Hook
    prefetch-job.yaml       # 一次性模型预热（默认注释掉，由运维启用）
    console-deployment.yaml
    console-service.yaml
    console-ingress.yaml
    pipeline-deployment.yaml
    pipeline-service.yaml
    pipeline-ingress.yaml
    kustomization.yaml
  overlays/prod/
    kustomization.yaml      # namespace 后缀、镜像 tag、host 替换
```

---

## 5. Git 联动与持续发布流水线

### 5.1 分支与标签规则

| 分支/标签 | 用途 | ArgoCD targetRevision |
|---|---|---|
| `main` | GitOps 真相源；只有 `deploy/` 的变更会触发生产同步 | `main` |
| `feature/*` | 代码开发，CI 只构建镜像并打 `dev-<commit>` 标签，不改 `deploy/` | — |
| 镜像 tag | `<registry>/speech-to-speech/agent:<git-sha>` / `.../console:<git-sha>`；**禁止 `latest`** | 由 `kustomization.yaml` images transformer 固定 |

### 5.2 `.gitlab-ci.yml` 关键阶段

```yaml
stages: [build, publish, gitops]

variables:
  REGISTRY: crpi-xxxx.cn-hangzhou.personal.cr.aliyuncs.com
  IMAGE_AGENT: $REGISTRY/llm-basic/speech-to-speech-agent
  IMAGE_CONSOLE: $REGISTRY/llm-basic/speech-to-speech-console

build:agent:
  stage: build
  script:
    - docker build -f Dockerfile.agent -t $IMAGE_AGENT:$CI_COMMIT_SHORT_SHA .
    - docker push $IMAGE_AGENT:$CI_COMMIT_SHORT_SHA

build:console:
  stage: build
  script:
    - docker build -f Dockerfile.console -t $IMAGE_CONSOLE:$CI_COMMIT_SHORT_SHA .
    - docker push $IMAGE_CONSOLE:$CI_COMMIT_SHORT_SHA

gitops:update:
  stage: gitops
  rules:
    - if: '$CI_COMMIT_BRANCH == "main"'
  script:
    - git clone http://oauth2:${GITOPS_WRITE_TOKEN}@gitlab.hztianque.com/tianQAI/speech-to-speech.git gitops
    - cd gitops
    - kustomize edit set image $IMAGE_AGENT=$IMAGE_AGENT:$CI_COMMIT_SHORT_SHA
    - kustomize edit set image $IMAGE_CONSOLE=$IMAGE_CONSOLE:$CI_COMMIT_SHORT_SHA
    - git commit -am "chore(gitops): bump images to $CI_COMMIT_SHORT_SHA" && git push
    - curl -X POST https://argocd.test/api/webhook -H "X-GitLab-Token: $WEBHOOK_SECRET" -d @/dev/stdin <<< '{"object_kind":"push","ref":"refs/heads/main"}'
```

> `kustomize edit set image` 也可用 `sed` 修改 `overlays/prod/kustomization.yaml` 的 `images.newTag`，效果等价。CI 变量 `GITOPS_WRITE_TOKEN` 需为有 `write_repository` 权限的 GitLab project token（CI Variables 中标记为 masked）。

### 5.3 发布规则

1. 代码合入 `main` → CI 构建并推送镜像 → 回写 `deploy/overlays/prod/kustomization.yaml` → commit/push → webhook 触发 ArgoCD 立即刷新（无 webhook 时依赖默认 3 分钟轮询）。
2. ArgoCD 自动同步：`prune=true`、`selfHeal=true`；Pipeline 因 `strategy: Recreate` 会先删旧 Pod 再建新 Pod，语音会话会在发布瞬间中断，建议选择低峰期或对 console 做流量排空。
3. 生产环境如要求人工审批：把 ApplicationSet 的 `automated` 移除，改为手动 `argocd app sync speech-to-speech-prod`，并在 Git 中用 PR 保护 `main`。
4. 回滚通过 Git revert 或 ArgoCD rollback（见 §8.1），不要在集群里直接改镜像 tag。

---

## 6. 可直接落地的 K8s 清单

### 6.1 Namespace / Quota / LimitRange

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: speech-to-speech
  labels:
    kubesphere.io/managed: "true"
    kubesphere.io/workspace: tianquekeji
---
apiVersion: v1
kind: ResourceQuota
metadata:
  name: s2s-quota
  namespace: speech-to-speech
spec:
  hard:
    requests.cpu: "20"
    requests.memory: 64Gi
    limits.cpu: "40"
    limits.memory: 128Gi
    nvidia.com/gpu: "1"
    pods: "20"
    persistentvolumeclaims: "10"
---
apiVersion: v1
kind: LimitRange
metadata:
  name: s2s-limits
  namespace: speech-to-speech
spec:
  limits:
    - type: Container
      default: {cpu: "2", memory: 4Gi}
      defaultRequest: {cpu: "500m", memory: 1Gi}
```

### 6.2 ConfigMap（关键键）

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: s2s-config
  namespace: speech-to-speech
data:
  prod.yaml: |
    # 复制 config/split-2b/prod.yaml 全文；必须确认以下覆盖项
    runtime:
      server:
        host: 0.0.0.0
        port: 8765
    pipelines:
      - name: default
        num_pipelines: 1
    # STT: Qwen3-ASR, device cuda; TTS: Qwen3-TTS backend torch device cuda
  instances.yaml: |
    # config/split-2b/instances.yaml；base_url: http://s2s-pipeline:8765
  # 非敏感 env 作为 data 键，由 envFrom 注入
  HF_HUB_OFFLINE: "1"
  TRANSFORMERS_OFFLINE: "1"
  TOKENIZERS_PARALLELISM: "false"
  PYTORCH_CUDA_ALLOC_CONF: "garbage_collection_threshold:0.85,expandable_segments:True"
  CONSOLE_LB_MODE: "off"
  SPEECH_TO_SPEECH_URL: "ws://s2s.test/v1/realtime"
```

### 6.3 Secret（**不进 Git**，Phase 0 手工创建）

```bash
kubectl -n speech-to-speech create secret generic s2s-secrets \
  --from-literal=LLM_API_KEY='...' \
  --from-literal=GPUSTACK_API_KEY='...' \
  --from-literal=VOICEPRINT_API_KEY='...' \
  --from-literal=LIVEKIT_API_KEY='...' \
  --from-literal=LIVEKIT_API_SECRET='...' \
  --from-literal=JWT_SECRET_KEY='...' \
  --from-literal=S2S_ADMIN_TOKEN='...' \
  --from-literal=DATABASE_URL='postgresql://...'
```

> `config/*/prod.env` 中已有疑似真实凭据，迁移时一并轮换，不要提交到 Git。

### 6.4 PVC + GPU 门禁 PreSync Job

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: s2s-model-cache
  namespace: speech-to-speech
  annotations:
    argocd.argoproj.io/sync-wave: "0"
spec:
  accessModes: [ReadWriteOnce]
  storageClassName: general-ssd
  resources:
    requests: {storage: 100Gi}
---
apiVersion: batch/v1
kind: Job
metadata:
  name: s2s-gpu-gate
  namespace: speech-to-speech
  annotations:
    argocd.argoproj.io/hook: PreSync
    argocd.argoproj.io/hook-delete-policy: BeforeHookCreation
spec:
  backoffLimit: 0
  template:
    spec:
      serviceAccountName: s2s-gpu-gate
      restartPolicy: Never
      nodeSelector:
        kubernetes.io/hostname: node-192-168-1-137
      containers:
        - name: check
          image: bitnami/kubectl:1.28
          command:
            - /bin/sh
            - -c
            - |
              set -eu
              ALLOC=$(kubectl get node node-192-168-1-137 -o jsonpath='{.status.allocatable.nvidia\.com/gpu}')
              USED=$(kubectl describe node node-192-168-1-137 | awk '/nvidia.com\/gpu/{print $3; exit}')
              echo "GPU allocatable=${ALLOC:-0} used=${USED:-0}"
              [ "${ALLOC:-0}" -gt 0 ] || { echo "no GPU allocatable"; exit 1; }
              [ "$((ALLOC - USED))" -ge 1 ] || { echo "no free GPU; abort sync"; exit 1; }
              echo "GPU gate passed"
```

### 6.5 Pipeline Deployment / Service / Ingress

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: s2s-pipeline
  namespace: speech-to-speech
  annotations:
    argocd.argoproj.io/sync-wave: "30"
spec:
  replicas: 1
  strategy: {type: Recreate}
  selector:
    matchLabels: {app: s2s-pipeline}
  template:
    metadata:
      labels: {app: s2s-pipeline}
    spec:
      runtimeClassName: nvidia
      imagePullSecrets: [{name: acr-regcred}]
      nodeSelector: {kubernetes.io/hostname: node-192-168-1-137}
      affinity:
        nodeAffinity:
          requiredDuringSchedulingIgnoredDuringExecution:
            nodeSelectorTerms:
              - matchExpressions:
                  - {key: nvidia.com/gpu.present, operator: In, values: ["true"]}
                  - {key: gpu, operator: In, values: ["true"]}
                  - {key: ai-engine.goodrain.com/gpu-provider, operator: In, values: ["standard"]}
      tolerations:
        - {key: CriticalAddonsOnly, operator: Exists}
        - {key: node-role.kubernetes.io/control-plane, operator: Exists, effect: NoSchedule}
      containers:
        - name: pipeline
          image: crpi-xxxx.cn-hangzhou.personal.cr.aliyuncs.com/llm-basic/speech-to-speech-agent:PLACEHOLDER
          command: ["speech-to-speech"]
          args: ["serve", "-f", "/app/config/prod.yaml", "--name", "prod", "--with-agent"]
          ports: [{name: http, containerPort: 8765}]
          envFrom:
            - {configMapRef: {name: s2s-config}}
            - {secretRef: {name: s2s-secrets}}
          resources:
            requests: {cpu: "4", memory: 12Gi, nvidia.com/gpu: "1"}
            limits: {cpu: "8", memory: 24Gi, nvidia.com/gpu: "1"}
          startupProbe:
            httpGet: {path: /v1/pool, port: http}
            initialDelaySeconds: 10
            periodSeconds: 5
            failureThreshold: 60          # 允许模型加载/JIT 最长约 5 分钟
          readinessProbe:
            httpGet: {path: /v1/pool, port: http}
            periodSeconds: 10
            failureThreshold: 3
          livenessProbe:
            httpGet: {path: /v1/usage, port: http}
            periodSeconds: 30
            failureThreshold: 3
          volumeMounts:
            - {name: model-cache, mountPath: /root/.cache}
            - {name: silero, mountPath: /opt/silero-vad, readOnly: true}
            - {name: config, mountPath: /app/config}
            - {name: data, mountPath: /app/data}
            - {name: catalog, mountPath: /app/catalog/parameter-catalog.yaml, subPath: parameter-catalog.yaml, readOnly: true}
      volumes:
        - {name: model-cache, persistentVolumeClaim: {claimName: s2s-model-cache}}
        - name: silero
          hostPath: {path: /opt/silero-vad, type: DirectoryOrCreate}
        - {name: config, configMap: {name: s2s-config}}
        - {name: data, emptyDir: {}}
        - name: catalog
          configMap: {name: s2s-catalog}
---
apiVersion: v1
kind: Service
metadata:
  name: s2s-pipeline
  namespace: speech-to-speech
spec:
  type: ClusterIP
  ports: [{name: http, port: 8765, targetPort: http}]
  selector: {app: s2s-pipeline}
---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: s2s-pipeline
  namespace: speech-to-speech
  annotations:
    argocd.argoproj.io/sync-wave: "30"
spec:
  ingressClassName: higress
  rules:
    - host: s2s.test
      http:
        paths:
          - {path: /, pathType: Prefix, backend: {service: {name: s2s-pipeline, port: {number: 8765}}}}
```

> Higress 基于 Envoy，WebSocket Upgrade 默认透传；上线后用 `curl -i -N -H 'Connection: Upgrade' -H 'Upgrade: websocket' ...` 验证 101。若入口有超时限制，按 Higress 注解调大 `proxy-read-timeout`。

### 6.6 Console Deployment / Service / Ingress

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: s2s-console
  namespace: speech-to-speech
  annotations:
    argocd.argoproj.io/sync-wave: "20"
spec:
  replicas: 2
  selector:
    matchLabels: {app: s2s-console}
  template:
    metadata:
      labels: {app: s2s-console}
    spec:
      imagePullSecrets: [{name: acr-regcred}]
      containers:
        - name: console
          image: crpi-xxxx.cn-hangzhou.personal.cr.aliyuncs.com/llm-basic/speech-to-speech-console:PLACEHOLDER
          ports: [{name: http, containerPort: 8000}]
          env:
            - {name: PIPELINE_BASE_URL, value: "http://s2s-pipeline:8765"}
          envFrom:
            - {secretRef: {name: s2s-secrets}}
          resources:
            requests: {cpu: 500m, memory: 1Gi}
            limits: {cpu: "2", memory: 4Gi}
          readinessProbe:
            httpGet: {path: /api/v1/health, port: http}
            periodSeconds: 10
          livenessProbe:
            httpGet: {path: /api/v1/health, port: http}
            periodSeconds: 30
---
apiVersion: v1
kind: Service
metadata:
  name: s2s-console
  namespace: speech-to-speech
spec:
  type: ClusterIP
  ports: [{name: http, port: 80, targetPort: http}]
  selector: {app: s2s-console}
---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: s2s-console
  namespace: speech-to-speech
spec:
  ingressClassName: higress
  rules:
    - host: s2s-console.test
      http:
        paths:
          - {path: /, pathType: Prefix, backend: {service: {name: s2s-console, port: {number: 80}}}}
```

---

## 7. 部署验证、健康检查与扩缩容

### 7.1 同步后验证清单

```bash
# 1) ArgoCD 应用状态
kubectl -n argocd get applications.argoproj.io speech-to-speech-prod -o wide
kubectl -n argocd get applications.argoproj.io speech-to-speech-prod -o jsonpath='{.status.sync.status}{" "}{.status.health.status}'

# 2) 工作负载
kubectl -n speech-to-speech get pod,deploy,svc,ingress,pvc
kubectl -n speech-to-speech describe pod -l app=s2s-pipeline | grep -A6 -E 'Node:|Allocated|nvidia.com/gpu'

# 3) GPU 分配确认
kubectl describe node node-192-168-1-137 | grep -A8 'Allocated resources'

# 4) 日志
kubectl -n speech-to-speech logs -l app=s2s-pipeline --tail=200
kubectl -n speech-to-speech logs -l app=s2s-console --tail=100
```

验收判据：Application `Synced` + `Healthy`；pipeline Pod Running 且 `nvidia.com/gpu=1`；console 2/2 Ready；Ingress 地址 `192.168.110.221`。

### 7.2 健康检查设计

| 组件 | 探针 | 端点 | 关键参数 | 理由 |
|---|---|---|---|---|
| pipeline | startupProbe | `GET /v1/pool` | initialDelay 10s，period 5s，failureThreshold 60 | 模型加载 + librosa/numba JIT 首次可达 26s，必须给足窗口 |
| pipeline | readinessProbe | `GET /v1/pool` | period 10s | 池就绪后才接流量 |
| pipeline | livenessProbe | `GET /v1/usage` | period 30s | 进程卡死时重启 |
| console | readiness/liveness | `GET /api/v1/health` | 10s / 30s | 官方健康端点 |

> pipeline 无 `/health`；不要使用 `/v1/realtime`（WS 升级，HTTP GET 会 400）。

### 7.3 业务冒烟

```bash
# 观测端点
curl -s http://s2s.test/v1/pool
curl -s http://s2s.test/v1/usage
curl -s http://s2s-console.test/api/v1/health

# WS 握手（期望 101）
curl -i -N --http1.1 \
  -H "Connection: Upgrade" -H "Upgrade: websocket" \
  -H "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==" -H "Sec-WebSocket-Version: 13" \
  http://s2s.test/v1/realtime

# ASR / TTS（按仓库已有脚本）
# POST /v1/audio/transcriptions   multipart: file, model, language=zh
# POST /v1/audio/speech           json: model, input, voice
```

补充：TTS→ASR 闭环转写正确；SER `GET /v1/audio/emotion/health` 返回 `ready`；声纹 `GET /v1/audio/embeddings/capability` 返回 `dim=2048`（若启用）。

### 7.4 扩缩容策略

| 维度 | 当前 | 操作 | 约束 |
|---|---|---|---|
| pipeline 副本 | 1 | 修改 `overlays/prod/kustomization.yaml` 的 `replicas` 并经 Git 同步 | 不得超过可用 GPU 数；>1 时必须启用会话亲和 |
| pipeline 垂直 | 4C/12Gi → 8C/24Gi | 修改 Deployment resources | 不超过 namespace Quota（limits.cpu 40 / memory 128Gi / GPU 1） |
| console 副本 | 2 | 可直接改 `replicas`；如需 HPA，先给 Application 加 `ignoreDifferences` 指向 `/spec/replicas`，否则 selfHeal 会与 HPA 打架 | 无 GPU 依赖 |
| 节点扩容 | 新增 GPU 节点 | 部署 device plugin 暴露新卡，调整 nodeAffinity 多值 | 见 §3.3 |
| 存储 | 100Gi PVC | `general-ssd` 不支持在线扩容（ALLOWVOLUMEEXPANSION=false），需重建 PVC 并迁移模型 | 提前规划 |

---

## 8. 回滚机制与异常排查预案

### 8.1 回滚方式（优先级从高到低）

1. **Git revert（推荐）**：回退 `deploy/overlays/prod/kustomization.yaml` 的镜像 tag commit 并 push → ArgoCD 自动同步回旧 tag。可审计、可复现。
2. **ArgoCD rollback**：
   ```bash
   kubectl -n argocd exec deploy/devops-agent-argocd-server -- \
     argocd app rollback speech-to-speech-prod <history-id>
   ```
   无 CLI 时也可 `kubectl -n argocd get applications.argoproj.io speech-to-speech-prod -o yaml` 查看 `status.history`，再用 `argocd app sync --revision <sha>` 指定旧 revision。
3. **紧急止血**：`kubectl -n speech-to-speech scale deploy/s2s-pipeline --replicas=0`（selfHeal 会拉回，需同时临时关闭 automated 或改 Git）。

> 回滚同样受 GPU 门禁约束；若旧版本也需要 GPU，先确认卡已释放。

### 8.2 故障矩阵

| 症状 | 可能原因 | 处理 |
|---|---|---|
| Pod `Pending`，事件 `Insufficient nvidia.com/gpu` | GPU 被 `aihub/strata-qwen4` 或其他 Pod 占用 | 执行 §2.2 门禁；协调释放或新增节点；**不要**去掉资源请求 |
| PreSync Job Failed，`no free GPU` | 同上 | 释放后 `argocd app sync` 重试 |
| `ImagePullBackOff` | `acr-regcred` 未复制到新 namespace / tag 不存在 | 复制 Secret；核对 CI 回写的 tag 是否已推送 |
| pipeline `CrashLoopBackOff` | `prod.yaml` 未设 `0.0.0.0:8765`；模型路径错误；`JWT_SECRET_KEY` 缺失；NLTK 资源缺失 | 检查 ConfigMap 全文、Secret 键、镜像内 `/root/nltk_data` |
| startupProbe 超时 | 首次 JIT/模型加载 >5 分钟 | 调大 `failureThreshold`；用预热 Job 提前填充 `/root/.cache` |
| WS 握手 403 | 误开 `CONSOLE_LB_MODE=proxy` 且实例注册表无 agent token（历史事故） | 保持 `lb_mode=off`；如需 proxy，先在 console DB/API 建档并写 token |
| 识别结果为空/声纹不命中 | 维度/阈值配置错误（声纹 dim=2048） | 核对 `GET /v1/audio/embeddings/capability` 与网关契约 |
| ArgoCD `OutOfSync` 反复 | 手工 `kubectl edit` 与 selfHeal 拉锯；HPA 改 replicas | 停止手工修改；为 HPA 配 `ignoreDifferences` |
| Higress 访问 404/502 | host 未配置 DNS；Ingress backend 端口不匹配 | 确认 `192.168.110.221` 解析；核对 Service port/targetPort |
| GPU 显存 OOM | `num_pipelines>1` 或同卡混部 LLM | 恢复 `num_pipelines=1`；LLM 独立部署 |

### 8.3 诊断命令速查

```bash
kubectl -n speech-to-speech describe pod -l app=s2s-pipeline
kubectl -n speech-to-speech logs -l app=s2s-pipeline --previous --tail=200
kubectl -n argocd get applications.argoproj.io speech-to-speech-prod -o jsonpath='{.status.conditions}'
kubectl -n argocd logs deploy/devops-agent-argocd-application-controller --tail=200
kubectl -n argocd logs deploy/devops-agent-argocd-repo-server --tail=200
kubectl -n higress logs deploy/higress-controller --tail=100
nvidia-smi --query-gpu=index,name,memory.used,utilization.gpu --format=csv
```

---

## 9. 分步实施计划

| 阶段 | 任务 | 产出 | 验收标准 | 依赖 |
|---|---|---|---|---|
| P0-1 | SSH 登录 192.168.1.137，执行 §2.1 健康检查 | 检查记录 | 13 节点状态、ArgoCD 组件正常 | 用户提供凭据 |
| P0-2 | **解决 GPU 占用**：释放 `aihub/strata-qwen4` 或新增 GPU 节点 | 空闲 GPU ≥1 | `describe node` 显示 `nvidia.com/gpu 0/1` | 业务方确认可中断 |
| P0-3 | 配置 GitLab HTTP token（ArgoCD 只读 + CI 写） | repo Secret、CI Variable | ArgoCD repo 连接 Successful | 用户提供 token |
| P1-1 | 在目标仓库新建 `deploy/base` 与 `deploy/overlays/prod` | Kustomize 清单 | `kustomize build deploy/overlays/prod` 无错误 | P0-3 |
| P1-2 | 把 `config/split-2b/prod.yaml` 等转为 ConfigMap，敏感项抽到 Secret 清单 | configmap.yaml / secret 创建脚本 | 无明文凭据入库 | P1-1 |
| P1-3 | 配置 `.gitlab-ci.yml` 构建/推送镜像与回写 tag | CI 流水线 | 手动触发一次成功 | P1-1、镜像仓库权限 |
| P2-1 | 预创建 GPU 门禁 SA/RBAC、复制 `acr-regcred`、创建 `s2s-secrets` | K8s 对象 | `kubectl -n speech-to-speech get sa,secret` 可见 | P0-2 |
| P2-2 | 创建模型预热 Job（一次性），填充 PVC | 100Gi PVC 含模型 | PVC Bound，模型目录存在 | P2-1 |
| P3-1 | `kubectl apply` AppProject、repo Secret、ApplicationSet | ArgoCD 对象 | Application `speech-to-speech-prod` 生成 | P0-3 |
| P3-2 | 配置 ArgoCD Ingress 与 GitLab webhook | `argocd.test` 可访问 | webhook 推送触发同步 | P3-1 |
| P4-1 | 首次同步：`argocd app sync speech-to-speech-prod` | 全部资源创建 | Application Synced/Healthy | P2、P3 |
| P4-2 | 执行 §7.1/§7.3 验证 | 验证报告 | WS 101、ASR/TTS 正确、GPU 分配 1 | P4-1 |
| P5-1 | 故障注入演练：撤掉 GPU 门禁条件、模拟 ImagePullBackOff | 演练记录 | 门禁阻断同步、按 §8.2 恢复 | P4 |
| P5-2 | 回滚演练：Git revert 镜像 tag | 回滚成功 | 应用回到旧 tag 且健康 | P4 |
| P6 | 交接：扩缩容规则、监控告警、值班手册 | 运维文档 | 团队确认 | P5 |

---

## 9A. 在 KubeSphere 界面手工配置 GitOps（先手工走一遍）

> **重要纠正**：KubeSphere v4.1.3 控制台**没有** ArgoCD 原生的 `Settings → Projects → NEW APPPROJECT` 入口。KubeSphere 把 ArgoCD 封装成 DevOps 项目里的 **Code Repositories** 与 **Continuous Deployments**；现有 `mediation-devopsncr4r` AppProject 带 `ownerReferences` 指向同名 DevOpsProject，即由 DevOps 项目自动创建，界面不提供单独新建 AppProject 的入口。
>
> 因此手工试配优先走 **KubeSphere 路径**（步骤 1–4），它最终生成一个 ArgoCD Application（本集群现有 `mediation-web` Application 的 `project` 就是 `default`）。若必须严格使用 §4.1 的 AppProject `speech-to-speech`，走 **ArgoCD 原生路径**（步骤 5，需端口转发）。
>
> **前提**：仓库 `main` 分支已有 `deploy/overlays/prod/kustomization.yaml`；否则 Application 会显示 `Invalid path`。

### 步骤 0：准备 GitLab access token（在 GitLab 网页做）

1. 打开 `http://gitlab.hztianque.com/tianQAI/speech-to-speech` → 左侧 **Settings → Access Tokens**。
2. 创建两个 project access token：
   - `argocd-readonly`：仅勾选 `read_repository`，给 ArgoCD 拉代码；
   - `ci-write`：勾选 `write_repository`，给 CI 回写镜像 tag。
3. 立刻复制 token（只显示一次）。ArgoCD 表单里用户名填 `oauth2`，密码填 `argocd-readonly` 的 token。

### 步骤 1：登录 KubeSphere 并创建目标项目

1. 浏览器打开 `http://192.168.1.137:30980`（实测返回 302 到登录页；NodePort 30980 → `ks-console:80`）。用有平台权限的账号登录。
2. 切换到工作空间 **tianquekeji**（与 `ci` namespace 一致；现有 namespace `ci` 的标签是 `kubesphere.io/workspace=tianquekeji`）。
3. **集群管理 → 项目 → 创建**，名称 `speech-to-speech`，工作空间选 `tianquekeji`。创建后确认该 namespace 带有 `kubesphere.io/workspace=tianquekeji`、`kubesphere.io/managed=true` 标签。
   - 这一步在界面做，是为了让项目归属 KubeSphere；后面 ArgoCD 同步时不要再改 namespace 标签。
4. 这里创建的是 KubeSphere 项目（namespace），不是 ArgoCD AppProject。现有 DevOps 项目 `mediation-devopsncr4r` 会自动生成同名 AppProject，手工试配可沿用；若后续要严格使用 §4.1 的 AppProject `speech-to-speech`，走步骤 5 的 ArgoCD 原生界面。

### 步骤 2：进入 DevOps 项目（KubeSphere 路径）

1. KubeSphere 控制台 → **Workspace Management / 工作台 → 工作空间 `tianquekeji` → DevOps 项目**（不是「集群管理 → 项目」，DevOps 项目是独立菜单）。
2. 现有 DevOps 项目只有 `mediation-devopsncr4r`。手工试配可直接用它，不要为了本次新建 DevOps 项目（新建会自动生成同名 AppProject，后续用 §4.1 的 `speech-to-speech` 会多出一个无用对象）。
3. 进入该 DevOps 项目后，左侧导航能看到：
   - **Code Repositories**（代码仓库）
   - **Credentials**（凭证）
   - **Continuous Deployments**（持续部署，即 GitOps/ArgoCD 封装）
   - 这就是 KubeSphere 暴露 GitOps 的全部入口；**没有 ArgoCD 的 Settings/Projects 页面**。

### 步骤 3：KubeSphere 路径——导入仓库并创建持续部署

1. **Credentials → Create**：类型选 `Username and password`，用户名 `oauth2`，密码 `argocd-readonly` token，名称如 `gitlab-s2s-readonly`。
2. **Code Repositories → Add → Import Code Repository**：
   - 名称如 `speech-to-speech`；
   - 仓库类型 `Git`；URL `http://gitlab.hztianque.com/tianQAI/speech-to-speech.git`；
   - 选择步骤 1 建的凭证；
   - 保存后列表里应能看到该仓库。
3. **Continuous Deployments → Create**：
   - Basic Information：名称 `speech-to-speech-prod`；Deployment Location 选目标 Cluster 与 Project `speech-to-speech`（KubeSphere 项目，不是 ArgoCD AppProject）；
   - Code Repository Settings：选刚才导入的仓库；Revision `main`；Manifest File Path `deploy/overlays/prod`；
   - Sync Settings：Sync Strategy 选 `Auto Sync`；勾 `Prune resources`、`Self-heal`；Sync options 勾 `Prune last`；不勾 `Skip schema validation`、`Replace Resource`；`Auto create project` 不勾（项目已在步骤 1 建好）。
4. 创建后在列表中看到 `speech-to-speech-prod`，右侧有 **Edit YAML / Sync / Delete**。用 `kubectl -n argocd get applications.argoproj.io speech-to-speech-prod -o yaml` 可看到它其实就是 ArgoCD Application；本集群现有 `mediation-web` 的 `project` 是 `default`，所以这个手工对象大概率也是 `default`，符合预期。

### 步骤 4：AppProject 入口为什么找不到（问题回答）

- **KubeSphere 控制台**：没有 `Settings → Projects → New AppProject` 这个入口；AppProject 由 DevOpsProject 控制器自动创建（证据：`mediation-devopsncr4r` AppProject 的 `ownerReferences` 指向同名 DevOpsProject）。你只能用 `Continuous Deployments` 创建应用，不能从这里改 AppProject 的 `sourceRepos`/`destinations`。
- **ArgoCD 原生界面**：入口是左下角齿轮 **Settings → Projects → NEW PROJECT**（v2.3.3 按钮叫 `NEW PROJECT`，不叫 `NEW APPPROJECT`）。但要先进原生界面，见步骤 5。
- 两者区别：KubeSphere 路径省事但受封装限制；原生路径能严格按 §4.1 配置 AppProject `speech-to-speech`。

### 步骤 5：ArgoCD 原生界面路径（要配 AppProject 时用）

1. 端口转发（本集群 ArgoCD 无独立 Ingress）：
   ```bash
   kubectl -n argocd port-forward svc/devops-agent-argocd-server 8080:80
   # 浏览器打开 http://127.0.0.1:8080
   ```
2. 用户名 `admin`，密码：`kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d`。
3. **Settings → Projects → NEW PROJECT**，按 §4.1 填：`Name=speech-to-speech`、`Source Repositories=仓库URL`、`Destinations=in-cluster / speech-to-speech`、`Namespace Resource Whitelist=*/*`、`Cluster Resource Whitelist=空`。
4. **Settings → Repositories → CONNECT REPO**，按步骤 0 的 token 添加 HTTP 仓库（URL 必须和 AppProject 里完全一致）。
5. **Applications → NEW APP**，按 §4.3 的 Application 模板填；**不要**同时用 KubeSphere 的 `Continuous Deployments` 建同名对象。
6. 先确认 **Settings → Clusters** 里有 `in-cluster (https://kubernetes.default.svc)`；没有就不要继续。

### 步骤 6：ApplicationSet 与 Webhook（界面支持有限）

- **ApplicationSet**：KubeSphere `Continuous Deployments` 不支持；ArgoCD v2.3.3 原生界面**可能没有 ApplicationSets 菜单**。先按步骤 3 或 5 手工建单个 Application 验证链路；要切到 §4.3 的 ApplicationSet 时，先删除手工建的 `speech-to-speech-prod`（否则 ApplicationSet 生成同名 Application 会冲突），再用：
  ```bash
  kubectl apply -f applicationset-speech-to-speech.yaml
  ```
- **Webhook**：两类界面都不提供 `webhook.gitlab.secret` 表单。不用 webhook 时依赖默认 3 分钟轮询即可；要配 webhook 需执行 §4.5 的 `kubectl patch secret argocd-secret`，并在 GitLab 项目 **Settings → Webhooks** 添加 `http://argocd.test/api/webhook`（先按 §4.5 建 ArgoCD Ingress）。这一步纯界面做不了。

### 步骤 7：界面验收

1. KubeSphere 路径：`Continuous Deployments` 列表里 `speech-to-speech-prod` 的 Health Status = Healthy、Sync Status = Synced；ArgoCD 原生路径：应用卡片 `SYNC STATUS = Synced`、`HEALTH STATUS = Healthy`。
2. ArgoCD 原生界面点进应用 → **Tree / 资源列表**，确认有以下对象：`s2s-pipeline` Deployment/Service/Ingress、`s2s-console` Deployment/Service/Ingress、`s2s-model-cache` PVC、`s2s-config` ConfigMap、`s2s-gpu-gate` Job。KubeSphere 的 `Continuous Deployments` 列表本身没有 Tree，需到 **集群管理 → 项目 `speech-to-speech`** 看工作负载。
3. 点 **Details / Events**，若 `PreSync` Job 报 `no free GPU`，这是**预期结果**（目标 40.30 的 GPU 尚未释放、NVML 未修），不是配置错误；等步骤 P0-2/P0-4 完成后点右上角 **SYNC** 重试。
4. 同步成功后在 KubeSphere **集群管理 → 项目 `speech-to-speech` → 工作负载** 能看到两个 Deployment，pipeline Pod 的「节点」列应为 `node-192-168-40-30`（当前清单正文写的是 137，按文首变更记录替换后再验）。

### 界面入口兜底

- KubeSphere 控制台里找不到 `Continuous Deployments`：说明 DevOps 扩展未启用或当前账号在该 DevOps 项目里没有 operator 以上角色；换有权限的账号或用步骤 5 的 ArgoCD 原生界面。
- ArgoCD 原生界面里看不到 `Projects` 菜单：当前账号不是 admin；用步骤 5 的 `admin` 初始密码登录。
- 本集群 ArgoCD 没有独立 Ingress（`kubectl -n argocd get ingress` 为空），所以不要用 `https://argocd.example.com`（`argocd-cm` 里的 `url` 是占位值），直接用 KubeSphere 入口或 port-forward。

---

## 9B. ArgoCD OpenELB 外部访问修复记录（2026-12-08 已执行）

### 现象

`argocd/devops-agent-argocd-server` 是 `LoadBalancer`，但 `EXTERNAL-IP=<pending>`，`status.loadBalancer` 为空；浏览器无法访问 ArgoCD UI。

### 根因

1. **OpenELB 注解不完整（主因）**：该 Service 只有 `kubesphere.io/annotations: OpenELB`。这是 KubeSphere UI 的标记，OpenELB 控制器不靠它识别 Service。OpenELB 实际需要：
   - `lb.kubesphere.io/v1alpha1: openelb`
   - `protocol.openelb.kubesphere.io/v1alpha1: layer2`
   - `eip.openelb.kubesphere.io/v1alpha2: <EIP 池名>`
   
   缺少这些注解时，LBController 不接管该 Service，不会加 `finalizer.lb.kubesphere.io/v1alpha1`，也不会分配 IP。对照同集群正常服务（`aihub/strata-qwen4`、`higress/higress-gateway`、`grafana/grafana`）都有这套注解。
2. **Helm 原始清单与现场状态不一致**：`helm get manifest devops-agent` 中该 Service 原始类型是 `ClusterIP`；现场 `LoadBalancer` 是后续通过 KubeSphere UI 外部访问改出来的，但只补了 KubeSphere 标记，没有补 OpenELB 注解。后续 `helm upgrade` 若不传 values，可能被还原。
3. **EIP 池选择错误（第二层问题）**：第一次临时分到 `eip-pool-1` 的 `192.168.1.241`，但该池 `interface: ens160` 与 137 节点实际网卡 `eno2` 不一致；speaker 日志显示 `110.169` 节点赢得宣告权后 `cancel response`，本机网络 ARP 学不到 `.241`。本机实测 `192.168.1.244`（同池既有 IP）也不可达，而 `192.168.110.221`（`eip-pool-b`）可达。

### 已执行的修正步骤

```bash
# 1) 补齐 OpenELB 识别所需的注解/标签，并指定可达的 EIP 池
kubectl -n argocd annotate svc devops-agent-argocd-server \
  lb.kubesphere.io/v1alpha1=openelb --overwrite
kubectl -n argocd annotate svc devops-agent-argocd-server \
  protocol.openelb.kubesphere.io/v1alpha1=layer2 --overwrite
kubectl -n argocd annotate svc devops-agent-argocd-server \
  eip.openelb.kubesphere.io/v1alpha2=eip-pool-b --overwrite
kubectl -n argocd label svc devops-agent-argocd-server \
  eip.openelb.kubesphere.io/v1alpha2=eip-pool-b --overwrite

# 2) 指定 eip-pool-b 中的空闲地址 192.168.110.223
kubectl -n argocd annotate svc devops-agent-argocd-server \
  eip.openelb.kubesphere.io/v1alpha1=192.168.110.223 --overwrite

# 3) 因控制器并发冲突导致 EIP 状态未落盘，移除手动指定 IP 注解，让控制器重新完整分配
kubectl -n argocd annotate svc devops-agent-argocd-server \
  eip.openelb.kubesphere.io/v1alpha1-
```

第 3 步后控制器日志显示：
```text
release ip[192.168.110.223] from eip[] for service argocd/devops-agent-argocd-server successfully
assign ip[192.168.110.223] from eip[eip-pool-b] for service argocd/devops-agent-argocd-server successfully
```

### 验证结果

```text
SVC       : argocd/devops-agent-argocd-server  LoadBalancer  10.233.10.42  192.168.110.223
EIP POOL  : eip-pool-b usage 4/11，192.168.110.223 -> argocd/devops-agent-argocd-server
本机 HTTP : http://192.168.110.223/  -> 307 -> https://192.168.110.223/
本机 HTTPS: https://192.168.110.223/ -> 200（curl 需 -k，ArgoCD 默认自签证书）
```

浏览器访问 `https://192.168.110.223`，忽略自签证书告警即可进入 ArgoCD 原生界面（Settings/Projects/Applications 等菜单都可用）。

### 持久化（尚未执行 helm upgrade）

当前 Service 的现场修改绕过 Helm；若以后执行 `helm upgrade devops-agent`，应在 values 中加入（路径来自 `helm get values devops-agent -n kubesphere-devops-system -a`）：

```yaml
agent:
  argocd:
    server:
      service:
        type: LoadBalancer
        annotations:
          lb.kubesphere.io/v1alpha1: openelb
          protocol.openelb.kubesphere.io/v1alpha1: layer2
          eip.openelb.kubesphere.io/v1alpha2: eip-pool-b
        labels:
          eip.openelb.kubesphere.io/v1alpha2: eip-pool-b
```

然后按 `helm upgrade devops-agent <chart> -n kubesphere-devops-system -f values.yaml` 执行；本次为避免覆盖运行中的 release 未做 upgrade。

### 排错速查

```bash
kubectl -n argocd get svc devops-agent-argocd-server -o wide
kubectl -n argocd get svc devops-agent-argocd-server -o jsonpath='{.metadata.annotations}'
kubectl get eip eip-pool-b -o yaml | tail -20
kubectl -n openelb logs deploy/openelb-controller --since=10m | grep -i argocd
kubectl -n openelb logs ds/openelb-speaker --prefix --since=10m | grep -i '192.168.110.223'
curl -k -I https://192.168.110.223/
```

---

## 9C. aihub/strata-qwen4-110（192.168.110.222:8080）OpenELB 与 KubeSphere 展示修复记录（2026-12-08 已执行）

### 现象

KubeSphere 页面 `http://192.168.1.137:30980/clusters/host/projects/aihub/services/strata-qwen4-110/resource-status` 中，`aihub/strata-qwen4-110` 是 LoadBalancer 且 `EXTERNAL-IP=192.168.110.222`，但：

1. 本机访问 `http://192.168.110.222:8080/` 不通；
2. 该 namespace 在 KubeSphere 页面看不到「工作负载」与「应用」信息，只有 Service 资源状态页。

### 排查过程（service/endpoint/pod 均正常）

```text
SVC       : aihub/strata-qwen4-110  LoadBalancer  10.233.x.x  192.168.110.222  8080:8080/TCP
Endpoints : <podIP>:8080  Ready
Pod       : Running，curl 127.0.0.1:8080 返回 {"status":"ok",...}
ClusterIP : 可访问；NodePort : 可访问
```

即 K8s 内部链路完全正常，故障只在「外部 IP 的 ARP 宣告」与「KubeSphere UI 归属/标签」。

### 根因

1. **跨网段集群里 OpenELB speaker 的 ARP 宣告节点选错（主因）**：`openelb-speaker` DaemonSet 在所有节点运行，Layer2 模式下由 speaker 之间选举「谁赢得宣告权」。日志显示 `192.168.110.222` 的宣告权被 `node-192-168-40-30` 赢得，但该节点：
   - 没有 `ens160` 网卡；
   - 不在 `192.168.110.0/24` 网段；
   - 因此无法把 `.222` 的 ARP/giant gratuitous ARP 宣告到本机所在二层域，本机 ARP 表学不到该 IP 的 MAC，TCP 不通。
   
   这与 §9B 中 `.223` 分到 `eip-pool-1` 后不可达是同一类问题：**EIP 池 / announcer 必须与目标二层网段一致**。
2. **aihub namespace 不是 KubeSphere 受管项目（页面空白原因）**：namespace 缺少 `kubesphere.io/managed=true`、`kubesphere.io/workspace=tianquekeji`、`kubesphere.io/creator`；Service/Deployment 也缺少应用识别标签（`app.kubernetes.io/name` / `app.kubernetes.io/instance` / `kubesphere.io/workspace`），KubeSphere 的「工作负载 / 应用」视图靠这些标签聚合，缺失即不展示。

### 已执行的修正步骤

```bash
# --- 修复 1：把 openelb-speaker 收敛到同网段节点，确保 ARP 宣告可达 ---
# 备份原 DaemonSet
kubectl -n openelb get ds openelb-speaker -o yaml > /home/jiangwei/openelb-speaker-ds.bak-20261208

# patch 用文件传递，规避 plink/bash 多层 JSON 转义问题
cat > /home/jiangwei/openelb-speaker-patch.json <<'EOF'
{
  "spec": {
    "template": {
      "spec": {
        "nodeSelector": {
          "kubernetes.io/hostname": "node-192-168-110-169"
        }
      }
    }
  }
}
EOF
kubectl -n openelb patch ds openelb-speaker --type=merge --patch-file=/home/jiangwei/openelb-speaker-patch.json
kubectl -n openelb rollout restart ds/openelb-speaker

# --- 修复 2：补齐 KubeSphere 归属/应用标签 ---
kubectl label ns aihub kubesphere.io/managed=true kubesphere.io/workspace=tianquekeji --overwrite
kubectl annotate ns aihub kubesphere.io/creator=jiangwei --overwrite
kubectl -n aihub label svc strata-qwen4-110 \
  app.kubernetes.io/name=strata-qwen4 app.kubernetes.io/instance=strata-qwen4 \
  kubesphere.io/workspace=tianquekeji --overwrite
kubectl -n aihub label deploy strata-qwen4 \
  app.kubernetes.io/name=strata-qwen4 app.kubernetes.io/instance=strata-qwen4 \
  kubesphere.io/workspace=tianquekeji --overwrite
```

### 验证结果

speaker 日志确认宣告权已回到同网段节点：

```text
[node-192-168-110-169] wins the right to announce the IP address 192.168.110.222
send gratuitous arp packet: 192.168.110.222-192.168.110.169-00:50:56:be:c6:5d
```

本机访问验证：

```text
TCP8080=True
HTTP=200 BODY={"status": "ok", "max_context": 262144, "model": "qwen4-35b-a3b-ud-q8_k_xl", ...}
```

KubeSphere 标签验证：

```text
namespace/aihub labeled
namespace/aihub annotated
service/strata-qwen4-110 labeled
deployment.apps/strata-qwen4 labeled
LABELS_OK
```

> 刷新 KubeSphere 项目页后应能看到 `aihub` 的工作负载与应用信息。

### 遗留风险与注意事项

- **HA 下降**：`openelb-speaker` 现被收敛到单节点 `node-192-168-110-169`，Layer2 announcer 不再多节点冗余；该节点宕机将导致所有 OpenELB EIP 失效。恢复多节点宣告前，需确保新增 announcer 节点与 EIP 池在同一二层网段（`192.168.110.0/24`，网卡 `eno2`/对应网口）。
- 现场通过 `kubectl label/annotate/patch` 修改，未写入 Helm values 或 GitOps 清单；若集群重建或 Helm upgrade 覆盖，需重新应用。
- 跨网段集群（节点分布在 `192.168.1.x` / `192.168.40.x` / `192.168.110.x`）使用 OpenELB Layer2 时，EIP 池的 `interface` 与 announcer 节点必须严格匹配二层域，否则会反复出现「IP 已分配但外部不通」。

---

## 10. 待用户确认的输入

1. **GitLab access token**：目标仓库已确认为 `http://gitlab.hztianque.com/tianQAI/speech-to-speech.git`，仍需提供 ArgoCD 只读 token 与 CI 写 token。
2. **GPU 释放策略**：允许临时缩容 `aihub/strata-qwen4`，还是先新增 GPU 节点？这决定 P0-2 的执行路径。
3. **镜像仓库与命名空间**：本文用 ACR 占位 `crpi-xxxx.cn-hangzhou.personal.cr.aliyuncs.com/llm-basic/...`；若使用腾讯云 CCR 需替换 `imagePullSecrets` 内容。
4. **入口域名**：`s2s.test` / `s2s-console.test` / `argocd.test` 为示例，需替换为实际 DNS。
5. **生产是否要求人工审批同步**：当前设计为全自动；如需手动，按 §5.3 第 4 条调整。

---

## 附：关键设计决策记录

- 选用 `Dockerfile.agent` + `Dockerfile.console` 分离部署，而非 all-in-one：GPU/CPU 独立生命周期，且 console 重启不打断语音会话。
- 使用精确 `nodeSelector` + 三重 `nodeAffinity` 表达式：集群只有一张 K8s 可见 GPU，必须显式钉住；新增节点后改为多值 `hostname In [...]`。
- 引入 PreSync GPU 门禁 Job：把“无空闲 GPU”从隐性的 Pod Pending 变成显性的同步失败，符合“避免资源争抢”的要求。
- 不启用 `CONSOLE_LB_MODE=proxy`：历史上因实例注册表缺 agent token 导致 WS 403；1 副本下无需代理选台。
- Secret 不进 Git：仓库现有 `config/*/prod.env` 含疑似真实凭据，迁移时一并轮换。
