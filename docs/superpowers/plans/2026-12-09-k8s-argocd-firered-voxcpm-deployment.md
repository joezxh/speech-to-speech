# 2026-12-09 speech-to-speech K8s + ArgoCD 部署记录

## 状态（截至本次会话结束）

- **助手完成的准备工作**：只读探测、镜像构建与推送、repo Secret 修复、Kustomize 清单、Secret/验证/冒烟脚本、清单推送 GitLab（`main` 已到 `0275c849`）。
- **镜像**：`registry.cn-hangzhou.aliyuncs.com/tianque-cloud/s2s-agent:k8s-20261209`（digest `sha256:509445f9…`）与 `.../s2s-console:k8s-20261209`（digest `sha256:3be07de5…`）均已推送并验证 manifest 可查。
- **模型**：8.2GB tar 已完整传输到 40.30 `/home/wan/s2s-models/` 并解压，`FireRedASR2-AED/model.pth.tar`（4.5G）与 `voxcpm2-2b/model.safetensors`（4.3G）校验存在。
- **ArgoCD**：Application 已识别新 commit（`0275c849`），状态 `OutOfSync`，清单生成成功（conditions 为空）；当前 **speech-to-speech namespace 无 Pod**（符合"不自动启动"）。
- **由用户手动执行**：停止旧 Docker s2s 服务、触发新 Pod 启动（SYNC）。⚠️ 注意 Application 仍是 automated（`prune+selfHeal`），ArgoCD 可能随时自动同步创建 Pod；用户若需严格控制启动时机，应先在 KubeSphere/ArgoCD 关闭自动同步。

## 一、探测结论（与计划的偏差）

| 项 | 计划假设 | 实测 |
|---|---|---|
| kubeconfig | 40.30 上有 | 40.30 无 kubeconfig；已从 137 复制 admin kubeconfig 到 `wan@40.30:~/.kube/config` |
| GPU 插件 | 标准 device plugin + `runtimeClassName: nvidia` | 40.30 用 **HAMi**（`gpu-provider=hami`），`nvidia.com/gpu` 可分配 10、已分配 0；NVML 正常（驱动 595.112.07） |
| ArgoCD repo | 需新建 Secret | 已存在但 URL 是 commit SHA；已修复为 `https://gitlab.hztianque.com/tianQAI/speech-to-speech.git` + 有效凭据（用户名 `zhangxuhui@hztianque.com`） |
| ArgoCD Application | 手动同步 | 现有 `speech-to-speech` 是 **automated**，由 KubeSphere DevOps 控制；按用户决策保留，不修改 syncPolicy |
| 镜像仓库 | ACR/CCR 占位 | 推送目标 `registry.cn-hangzhou.aliyuncs.com/tianque-cloud/s2s-agent:k8s-20261209`；`acr-regcred` 已在 `speech-to-speech` namespace 创建 |
| 派生镜像 | 基于 Dockerfile.agent 从头构建 | 基于 40.30 上已有的 `s2s-agent:4030-4`（17.5GB，含 voxcpm/funasr/livekit/torch cu132）派生，覆盖当前 src + 离线安装 FireRedASR2S，构建期自检通过 |

## 二、关键配置

- LLM: `GPUSTACK_BASE_URL=http://192.168.110.222:8080/v1`、`GPUSTACK_MODEL=qwen4-35b-a3b-ud-q8_k_xl`、`GPUSTACK_API_KEY` 见 Secret（Key 已验证有效，模型 `loaded`）
- DB: `postgresql+psycopg2://postgres:postgres%402026%21@192.168.110.225:5432/s2s_db_v1`（库已存在）
- ASR: `firered-asr2-aed`，权重 `/root/.cache/FireRedASR2-AED`
- TTS: `voxcpm`，权重 `/root/.cache/voxcpm2-2b`
- Worker: `runtime.livekit_worker.enabled: true`，健康端口 18081
- `CONSOLE_LB_MODE=off`（避免历史 WS 403）

## 三、用户手动操作步骤（按顺序）

### 前置：确认后台任务完成

在 40.30 上执行（wan 用户）：

```bash
# 镜像推送完成
ps aux | grep '[d]ocker push'   # 无输出表示完成
docker manifest inspect registry.cn-hangzhou.aliyuncs.com/tianque-cloud/s2s-agent:k8s-20261209  # 应返回 manifest JSON

# 模型传输完成并解压
ls -lh /home/wan/s2s-models/models.tar.gz   # 应约 8.2G
tar -xzf /home/wan/s2s-models/models.tar.gz -C /home/wan/s2s-models
ls /home/wan/s2s-models/FireRedASR2-AED/model.pth.tar
ls /home/wan/s2s-models/voxcpm2-2b/model.safetensors
```

### 步骤 1：停止旧 Docker s2s（用户手动，助手不会执行）

```bash
ssh wan@192.168.40.30
cd /home/wan/speech-to-speech
docker compose -f docker-compose.split.yml ps      # 确认当前状态
docker compose -f docker-compose.split.yml down   # 停掉 s2s-split-s2s-pipeline-1 / console-1，释放 GPU1
nvidia-smi                                        # 确认 GPU1 显存下降
```

> 注意：40.30 上 GPU0 被 kev-playground/qwen3-vl 占用；GPU1 原由旧 s2s pipeline 占用。停旧服务后 K8s pipeline Pod 才能拿到 GPU。

### 步骤 2：创建 s2s-secrets（助手已生成脚本，需用户执行）

```bash
ssh jiangwei@192.168.1.137
# 先按实际情况修改 deploy/create-secrets.sh 中的 JWT_SECRET_KEY / S2S_ADMIN_TOKEN / LIVEKIT_* 占位值
bash deploy/create-secrets.sh
kubectl -n speech-to-speech get secret s2s-secrets
```

### 步骤 3：推送清单到 GitLab（助手完成，见 push 记录）

ArgoCD 现有 Application 是 automated，推送后会自动同步：

```bash
kubectl -n argocd get applications.argoproj.io speech-to-speech -o jsonpath='{.status.sync.status}{" "}{.status.health.status}'; echo
```

### 步骤 4：手动触发 Pod 启动

由于现有 Application 是 automated，Pod 会在同步成功后自动创建。若需要手动控制，可在 KubeSphere UI 中：

1. 打开 `http://192.168.1.137:30980` → DevOps 项目 `mediation-devopsncr4r` → Continuous Deployments → `speech-to-speech`
2. 确认 Synced/Healthy 后观察 Pod：`集群管理 → 项目 speech-to-speech → 工作负载`

或命令行手动同步：

```bash
kubectl -n argocd annotate applications.argoproj.io speech-to-speech argocd.argoproj.io/refresh=hard --overwrite
```

### 步骤 5：验证

在 137 上运行（脚本已生成在 `scripts/deploy_verify.sh` 与 `scripts/smoke_test.sh`）：

```bash
bash scripts/deploy_verify.sh
# 冒烟测试：先 port-forward pipeline
kubectl -n speech-to-speech port-forward svc/s2s-pipeline 8765:8765 &
S2S_BASE_URL=http://127.0.0.1:8765 WAV=/path/to/test.wav bash scripts/smoke_test.sh
```

## 四、ArgoCD 镜像拉取 Secret 说明（用户要求）

| 项 | 值 |
|---|---|
| 创建方式 | `kubectl create secret docker-registry ... --dry-run=client -o yaml \| kubectl apply -f -`（声明式，可重复执行） |
| Secret 名称 | `acr-regcred` |
| 命名空间 | `speech-to-speech` |
| docker-server | `registry.cn-hangzhou.aliyuncs.com` |
| username | `zhangxuhui@tianque` |
| password | `123@hztianque.com` |
| 已执行 | 是（`secret/acr-regcred created`） |
| Deployment 引用 | `spec.template.spec.imagePullSecrets: [{name: acr-regcred}]`（pipeline 与 console 均已配置） |
| 注意事项 | ① Secret 必须与 Pod 同 namespace；② K8s 会对私有仓库默认 `(hidden)` pull；③ 镜像 tag 已固定 `k8s-20261209`，禁止 latest；④ 凭据不要写入 Git（本仓库未提交 prod.env） |

## 五、回滚预案

1. **应用回滚**：Git revert `deploy/overlays/prod/kustomization.yaml` 的 `newTag`，ArgoCD 自动同步回旧 tag。
2. **紧急止血**（需用户手动）：`kubectl -n speech-to-speech scale deploy/s2s-pipeline --replicas=0`（automated selfHeal 可能拉回，需同时改 Git 或临时关自动同步）。
3. **回退到 Docker 部署**：重新启动 `/home/wan/speech-to-speech/docker-compose.split.yml`（用户手动）。
4. **镜像回退**：40.30 本地仍有 `s2s-agent:4030-4` 与 `s2s-console:4030-3`。

## 六、故障矩阵

| 症状 | 原因 | 处理 |
|---|---|---|
| Pod Pending `Insufficient nvidia.com/gpu` | HAMi 卡被占 | 用户停旧 Docker s2s 或协调 GPU |
| `ImagePullBackOff` | 私有仓库 Secret 缺失/凭据错 | 检查 `acr-regcred` 与 docker login |
| pipeline `ImportError: fireredasr2s` | 镜像未用派生版 | 确认 image tag `k8s-20261209` |
| 模型加载失败 | 模型 tar 未解压/initContainer 未复制 | 检查 `/home/wan/s2s-models/` 与 PVC |
| ArgoCD `repository not found` | repo Secret URL 错 | 已修复；若复发检查 `speech-to-speech-repo` Secret |
| WS 握手 403 | `CONSOLE_LB_MODE=proxy` | 保持 `off` |
| DB 连接失败 | DATABASE_URL 特殊字符未编码 | `@`→`%40`、`!`→`%21` |

## 七、遗留与后续

- 本次未创建新的手动同步 Application（按用户决策保留现有 automated Application）。
- `s2s-secrets` 中 JWT_SECRET_KEY / S2S_ADMIN_TOKEN / LIVEKIT_* 为占位值，生产需替换。
- 镜像推送与模型传输在后台进行，完成前不要启动 Pod。
