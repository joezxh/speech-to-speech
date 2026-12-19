# GPU / 应用部署清单（192.168.1.137 与 192.168.40.30）

> 采集时间：**2026-12-09 18:00 复查**（§一 / §二 / §四 / §六 / §七 已按本次实测更新）；2026-11-26 16:56 首次采集（保留作历史对比，见 §4.2）
> 采集方式：`plink -ssh <user>@<host>` 只读巡检（`nvidia-smi` / `docker ps` / `ss -ltn` / `kubectl get pods` / GPUStack `psql`）
> 覆盖机器：
> - `192.168.1.137`（node-192-168-1-137，Ubuntu 22.04，2×RTX 4090 48G）— GPUStack **Worker** + K8s 控制面 + 语音 S2S + LLaMA-Factory
> - `192.168.40.30`（node-192-168-40-30，Ubuntu 24.04，2×RTX 4090 24G）— GPUStack **Master** + 嵌入/重排模型 + kev + OCR + K8s worker
>
> 两机共享同一个 GPUStack 集群：模型由 40.30 的 master 统一调度，worker 上的 `vllm serve` 子进程实际落在 137。
> 本机（Windows 开发机）8765 上另有一套本地 S2S，**与本文档的 137/8765 不是同一套**，排查时勿混淆。

---

## 一、机器与 GPU 硬件概览

| 机器 | 系统 | CPU / 内存 | GPU | 驱动 / CUDA | 磁盘 | 角色 |
|---|---|---|---|---|---|---|
| 192.168.1.137 | Ubuntu 22.04.4 | 64 vCPU / 125 GB | 2× RTX 4090（各 49140 MiB ≈ 48G） | **595.112.07**（宿主机 `nvidia-smi` 正常） | `/` 439G(**81%**，剩 83G)、`/home/jiangwei/nvme` 1.8T(69%，剩 541G)、`/mnt/data` 440G(**93%**，剩 **30G**) | GPUStack Worker、K8s control-plane+worker、LLaMA-Factory |
| 192.168.40.30 | Ubuntu 24.04.3 / kernel 7.0.0-43 | 8 vCPU / 62 GB | 2× RTX 4090（各 24564 MiB ≈ 24G） | **595.112.07**（2026-12-09 19:22 重启后内核模块与用户态一致，`nvidia-smi` 正常；旧的 595.99.02 vs 595.112.07 mismatch 已消除，见 §10.6） | `/` 439G(45%，剩 **229G**) | GPUStack Master（内含 Higress/Istio 网关、Postgres、Grafana、Prometheus）、嵌入模型、kev、OCR、K8s worker、**现役 s2s-split 语音栈** |

Docker 版本：137 = 25.0.3；40.30 = 28.5.1（Compose v2.40.3）。两机均无外网访问 HF/GitHub 能力，模型一律走本地 `./cache` 或 ModelScope 镜像源。

---

## 二、模型部署明细

### 2.1 192.168.1.137（GPUStack Worker，模型实例实际进程在本机）

| 模型（对外名） | 来源 / 后端 | GPU | 监听端口 | 显存占用 | 关键参数 | 状态 |
|---|---|---|---|---|---|---|
| `qwen3-32b`（Qwen/Qwen3-32B-FP8） | ModelScope / vLLM | GPU 0 | 192.168.1.137:40053 | 46852 MiB（占卡 95.4%） | `--max-model-len=32768`、`--enable-auto-tool-choice`、`--tool-call-parser hermes`、`--reasoning-parser qwen3` | RUNNING 3 天 |
| ~~`qwen3.5-2b`（Qwen/Qwen3.5-2B）~~ | ModelScope / vLLM | — | — | 0 | **2026-12-09 实测 `replicas=0`，实例已下线**（11-26 时曾占 GPU1 9658 MiB、近 7 天 121,840 请求，是当时的主力） | 未部署 |
| 语音 S2S 栈：Qwen3-ASR-1.7B-hf + Qwen3-TTS + SenseVoiceSmall + qwen3-speaker-encoder + silero-vad | 本地 `./cache`（宿主 `/home/jiangwei/speech-to-speech/cache`） | GPU 1（`device_ids:['1']`） | 8765（pipeline）/ 8010（console） | —（当前 0，容器已停） | STT/TTS/情感/声纹同进程；LLM 走远程 GPUStack `http://192.168.40.30/v1-openai` 的 `Qwen3-8B` | **已停止**（Exited，08:51 优雅关闭，原因见 §7.1） |
| LLaMA-Factory 微调平台（`hiyouga/llamafactory:latest`） | Docker 官方镜像 | 训练时按需 | 7860 / 8000 | 当前 0 | 挂载 `/mnt/data/llamafactory/{cache,data,models,output,saves}` | Up 2 天，当前无训练任务 |

### 2.2 192.168.40.30（GPUStack Master + 推理）

| 模型（对外名） | 来源 / 后端 | GPU | 监听端口 | 显存占用 | 关键参数 | 状态 |
|---|---|---|---|---|---|---|
| `qwen3-vl-embedding-2b`（Qwen/Qwen3-VL-Embedding-2B） | ModelScope / vLLM（`--runner=pooling`） | GPU 0 | 192.168.40.30:40056 | 9890 MiB（占卡 40.3%） | `--gpu-memory-utilization=0.45`、`--max-model-len=4096` | RUNNING 21 小时 |
| `qwen3-vl-reranker-2b`（Qwen/Qwen3-VL-Reranker-2B） | ModelScope / vLLM | GPU 0 | 192.168.40.30:40017 | 6306 MiB（占卡 25.7%） | `--gpu-memory-utilization=0.3`、`--max-model-len 8192`、`hf_overrides` 强制 `Qwen3VLForSequenceClassification` | RUNNING 24 小时 |
| ~~`Qwen3-8B`（Qwen/Qwen3-8B-GGUF，Q8_0）~~ | ModelScope / **llama.cpp-custom** | 已迁至 137 | — | 0 | `/app/llama-server -m .../Qwen3-8B-Q8_0.gguf --alias Qwen3-8B` | **2026-11-26 已迁到 137 worker**，40.30 的 GPU1 整卡让给 S2S 语音栈 |
| `kev-0.8b`（jaredpalmer/kev-0.8b） | HuggingFace / `python -m kev.serve` | GPU 0 | 8008 | 6964 MiB（占卡 28.4%） | 语音情感识别（Kev），配 playground :3000 | Up 3 天 |
| `qwen3-reranker-4b` / `qwen3-embedding-4b` / `qwen3.5-4b` | ModelScope / vLLM | — | — | 0 | — | **replicas=0，未部署**（GPUStack `models` 表有记录，无实例） |

> GPUStack `model_instances` 实录（2026-11-26 迁移后）：`qwen3-vl-reranker-2b`、`qwen3-vl-embedding-2b` → worker `wan-MS-7C22`(=40.30)；`Qwen3-8B`、`qwen3-32b`、`qwen3.5-2b` → worker `NV1`(=137)。

---

## 三、应用 / 服务部署

| 机器 | 应用 | 编排 / 载体 | 对外端口 | 占 GPU | 备注 |
|---|---|---|---|---|---|
| 137 | GPUStack Worker | docker `gpustack-worker` v2.2.3（`--server-url http://192.168.40.30`） | 40053 / 40057 | GPU0 + GPU1 | 模型实例由 master 下发到本机 |
| 137 | LLaMA-Factory | docker `llamafactory` | 7860、8000 | 按需 | 数据在 `/mnt/data/llamafactory`（该盘已 93%） |
| 137 | s2s-split 语音栈 | `docker-compose.split.yml`（project `s2s-split`，目录 `/home/jiangwei/speech-to-speech`） | 8765 / 8010 | GPU1 | 容器 `s2s-split-s2s-pipeline-1`、`s2s-split-s2s-console-1`（2026-11-26 复查时均 Up，console healthy；agent 心跳因缺注册码报 warning，不影响语音链路） |
| 137 | Portainer Agent | docker `portainer/agent:2.39.0` | 9001 | 无 | |
| 137 | Redis | docker `redis:7.2-alpine` | 6379 | 无 | 供 fastgpt compose 使用 |
| 137 | K8s control-plane + Argo + Kubeflow + Rainbond + KubeSphere | containerd（RuntimeClass `nvidia`，`default_runtime_name="nvidia"`） | 6443、10250 | 节点仅上报 **1** 张 GPU（device plugin 按 UUID 白名单锁死，见 §六） | 该张已被 `aihub/strata-qwen4` 占满，**allocatable 余 0** |
| 137 | FastGPT（`tqdeploy/fastgpt`） | docker-compose | — | 无 | 仅 redis 在跑（`running(1)`），FastGPT 主服务未起 |
| 40.30 | GPUStack Master | docker `gpustack` v2.2.3 | 80（网关）、9099 | 控制面 | 内含 Higress/Istio、Postgres 17、Grafana、Prometheus(:19090) |
| 40.30 | GPUStack Worker | docker `gpustack-worker` | — | GPU0 + GPU1 | |
| 40.30 | kev-server / kev-playground | docker `kev-0.8b-server` / `kev-0.8b-playground` | 8008 / 3000 | GPU0 | 情感模型对外 API |
| 40.30 | PP-OCRv6 + paddle-nginx | docker，目录 `/home/wan/ocr-services` | 127.0.0.1:8011 / 8080 | 无（CPU 推理） | 需 `X-API-Key`（在服务器 `.env`，不落文档） |
| 40.30 | Portainer Agent | docker | 9001 | 无 | |
| 40.30 | **s2s-split 语音栈（现役）** | `docker-compose.split.yml`（project `s2s-split`，目录 `/home/wan/speech-to-speech`） | 8765 / 8010 | **GPU1（实测 13393 MiB）** | 镜像已升到 `s2s-agent:4030-4` / `s2s-console:4030-3`，2026-12-09 复查均 Up 12 天、console healthy；参数库 `192.168.100.80:5432/s2s_db`；LLM 走 GPUStack `qwen3-32b`（实例在 137）；配置见 `deploy/4030/` |

---

## 四、GPU 实时用量

### 4.1 现行采样（2026-12-09 18:00）

| 机器 | GPU | UUID | 显存 used / total | **空闲** | 占用进程（实测） |
|---|---|---|---|---|---|
| 137 | GPU 0 | `GPU-7c4b14de-74d7-3994-4fce-82c6ad23caa5` | 46875 / 49140（95.4%） | **1636 MiB** | `VLLM::EngineCore`（`qwen3-32b`，容器 `qwen3-32b-b3fgl-run-0`）46852 MiB |
| 137 | GPU 1 | `GPU-87899299-0bda-9633-7c1f-2e61e227a39d` | 47985 / 49140（**97.7%**） | **526 MiB** | K8s Pod `aihub/strata-qwen4`（strata engine）35012 MiB **+** Docker `Qwen3-8B-k1f3g-run-0`（`/app/llama-server`）12874 MiB |
| 40.30 | GPU 0 | `GPU-0ca1dd48-d2fe-d6bd-6e04-455b56eb7794` | 23272 / 24564（94.7%） | **812 MiB** | embedding 9890 + reranker 6306 + kev 6964（均 Docker） |
| 40.30 | GPU 1 | `GPU-cdb5ab93-9b23-72bd-68a2-95ab48ea3826` | 13393 / 24564（54.5%） | **10690 MiB** | `s2s-split-s2s-pipeline-1`（compose `device_ids: ["1"]`） |

**全集群空闲显存合计 13664 MiB（≈ 13.3 GiB），其中 10690 MiB 集中在 40.30 GPU1 一张卡上。**

> **2026-12-09 19:32 重启后复测（仅 40.30 变化）**：GPU0 `14157 / 24564`（空闲 **9927 MiB**，reranker 实例丢失后腾出）、GPU1 `11225 / 24564`（空闲 **12858 MiB**，S2S 重载后 11202）。137 两卡未变（仍为 18:00 采样）。⚠️ 若重新部署 reranker，GPU0 会回到 ~1.3 GB 空闲，**规划时按保守口径算**。逐步实测见 §10.6.4。

> ⚠️ **双重记账（本次最重要的发现）**：137 GPU1 上同时跑着 K8s 调度的 `aihub/strata-qwen4`（35012 MiB）和 GPUStack/Docker 的 `Qwen3-8B` llama.cpp 实例（12874 MiB），合计 47886 / 49140。K8s 调度器**只看 K8s Pod，完全看不见 Docker 进程的占用**，两边都以为自己拥有整张卡。目前未崩只是因为双方刚好各留了余量。详见 §六 与 §十。

### 4.2 历史采样（2026-11-26 16:56）

| 机器 | GPU | 显存占用 | 利用率 | 温度 | 功耗 | 占用进程 |
|---|---|---|---|---|---|---|
| 137 | GPU 0 | 46875 / 49140 MiB（95.4%） | 0% | 41℃ | 7.8 W / 450 W | `VLLM::EngineCore`（Qwen3-32B-FP8）46852 MiB |
| 137 | GPU 1 | 9681 / 49140 MiB（19.7%） | 7% | 57℃ | 270 W / 450 W | `VLLM::EngineCore`（Qwen3.5-2B）9658 MiB |
| 40.30 | GPU 0 | 23218 / 24564 MiB（94.5%） | 0% | 37℃ | 57 W / 450 W | `VLLM::EngineCore` ×2（reranker 6306 + embedding 9890）+ kev 6964 |
| 40.30 | GPU 1 | 11137 / 24564 MiB（45.3%，S2S 语音栈） | 0% | 22℃ | 5.8 W / 450 W | `s2s-split-s2s-pipeline-1`（SenseVoice STT + Qwen3-TTS + 声纹 encoder）11114 MiB |

> 11-26 → 12-09 变化量：137 GPU1 从 19.7% 跳到 **97.7%**（新增 strata K8s Pod 35G + Qwen3-8B llama.cpp 12.9G；原 `qwen3.5-2b` 实例已下线）；40.30 GPU1 从 11137 → 13393 MiB（S2S 切到 `config.split.2` + voxcpm TTS 后上涨）。

---

## 五、近 7 天推理用量（GPUStack `model_usage_details`）

| 模型 | 所在机 | 请求数 | Prompt tokens | Completion tokens | 缓存命中 | 今日请求 |
|---|---|---|---|---|---|---|
| `qwen3.5-2b` | 137 | 121,840 | 172.7 M | 30.5 M | 0 | 3,095 |
| `qwen3-32b` | 137 | 14,582 | 29.6 M | 3.56 M | 8.58 M | 429 |
| `qwen3-vl-embedding-2b` | 40.30 | 4,008 | 14.5 M | 0 | 0 | 4 |
| `Qwen3-8B` | 40.30 | 1,994 | 3.08 M | 0.59 M | 0 | 23 |
| `qwen3-vl-reranker-2b` | 40.30 | 0（7 天内无调用） | — | — | — | 0 |

特点：137 上的 `qwen3.5-2b` 是绝对主力（约 89% 请求量，典型的轻量分类/改写/路由类负载）；32B 主要承担带工具调用与推理的长任务；40.30 的两个 VL 模型偏「嵌入 + 重排」检索链路，重排模型目前实际未被调用。

---

## 六、K8s 集群分布（2026-12-09 实测，从 node-192-168-110-167 查询）

| 项目 | 值 |
|---|---|
| 集群 | k8s **v1.28.8**，**KubeSphere / kubekey 部署**（非裸 kubeadm）：kubeconfig `clusters.cluster.server = https://lb.kubesphere.local:6443`，而 `lb.kubesphere.local` 在 `/etc/hosts` 里映射到 **127.0.0.1**，所以该 kubeconfig 只在各 control-plane 本机可用 |
| control-plane | 137、110.165、110.167（三者 `/etc/kubernetes/manifests/` 均有 kube-apiserver/scheduler/cm；**110.165 已恢复 Ready**） |
| 节点（**13**，全部 Ready） | 1.137、1.221、40.30、100.80、100.83、100.84、100.169、100.201、110.60、110.61、110.165、110.167、110.169 |
| GPU 配额 | `node-192-168-1-137` = 1、**`node-192-168-40-30` = 1**（2026-12-09 阶段 2 新增）；其余 11 个节点无该资源 |
| GPU 从何而来 | DaemonSet `kube-system/nvidia-device-plugin-daemonset-gpu1`（`nvcr.io/nvidia/k8s-device-plugin:v0.17.0`，16d）：`nodeSelector` 锁死 137，且 `--device-list-strategy=envvar` + `NVIDIA_VISIBLE_DEVICES=GPU-87899299…`（**只放行 137 GPU1 这一张卡的 UUID**）。即「137 上报 1 张」是**人为隔离的结果，不是配错**，目的是给 GPUStack 留另一张。2026-12-09 新增同版本 DS `nvidia-device-plugin-daemonset-4030`（锁 40.30，白名单只放 `GPU-cdb5ab93…`），见 §10.7 |
| 当前 GPU Pod | `aihub/strata-qwen4-58b9cfd868-fl62f`（16C / 64Gi / `nvidia.com/gpu: 1`，Running 3d18h，实测吃 35012 MiB）→ **K8s 侧 GPU allocatable 余 0** |
| 40.30 未纳管 GPU 的三个原因 | ① ~~无 device plugin，节点无 `nvidia.com/gpu.present` / `gpu` 标签~~ → **2026-12-09 11:35 阶段 2 已装**：`nvidia-device-plugin-daemonset-4030` 只报 GPU1，节点 allocatable = `nvidia.com/gpu: 1`；② ~~containerd 无 nvidia runtime~~ → **2026-12-09 已配好**：`containerd config dump` 的 `default_runtime_name = "nvidia"`、`BinaryName=/usr/bin/nvidia-container-runtime`（实现在 drop-in `/etc/containerd/conf.d/99-nvidia.toml`）；③ ~~宿主机 NVML 驱动/库不一致~~ → **2026-12-09 19:22 重启后已修**（`/sys/module/nvidia/version = 595.112.07`） |
| 相关命名空间 | `speech-to-speech`（**已建但为空**）、`db`（已有 `acr-regcred` / `ccr-regcred` 两个 imagePullSecret）、`openelb`（controller + speaker 在跑）、`ci`、`minio`、`argocd`、`grafana`、`higress`、`istio-system` |
| CI/CD 现状 | 集群内已装 **KubeSphere DevOps**（`devops-apiserver`/`devops-controller` Running，`mediation-devopsncr4r4` ns 有 2 条 `pipeline` CR）+ devops-agent ArgoCD（**0 个 Application**）；另有**阿里云云效自建 runner**装在 110.167（v0.3.4，systemd active 16d，tenant `be-awx1oakgzktd6lrzhjliti2a`，但至今未执行过任何 job） |
| 这批节点实际使用的镜像仓库 | `registry.cn-hangzhou.aliyuncs.com/tianque-cloud/*`（110.167 已登录，跑着 9 个 mediation 业务容器）；与 137/40.30 侧用的 `ccr.ccs.tencentyun.com/llm-basic/*` **是两个不同仓库** |
| 平台组件 | `rbd-plugins`（Rainbond，含 `gpu-observer` DaemonSet）、`rbd-system`、`kubeflow-dashboard*`、`argo-server`/`workflow-controller`（infra ns）、`kubeflow`/`jupyter`/`aihub`/`strata` |

结论更新：GPU 并非“全由 GPUStack 管理”，而是 **GPUStack（Docker）与 K8s 混占同一批物理卡**，边界仅靠 device plugin 的 UUID 白名单维持；137 GPU1 已经处于双方各自认为“独占”的状态（见 §4.1 警告）。**2026-12-09 决策：收归 K8s 统一纳管，用 HAMi 做显存/算力切分，见 §十。**

> 阶段 1（驱动 + CRI 侧）已于 2026-12-09 19:18–19:32 实跑完成：40.30 的 NVML mismatch 消除、CRI 侧 nvidia runtime 就位（K8s 系统 Pod 零中断）。**阶段 2（device plugin）已于 2026-12-09 11:35 实装验收**：40.30 报出 `nvidia.com/gpu=1`（只含 GPU1，实测不会超卖）。剩余缺口为 HAMi（阶段 3），交付物已落在 `deploy/k8s/`；实测见 §10.6.4 与 §10.7。

---

## 七、风险与待办

1. **137 的语音 S2S 服务当前是停的**：日志末段为 `agent tick failed: 401 Unauthorized`（agent 向 console 心跳鉴权失败）→ `agent: stopped` → Uvicorn 优雅关闭，8765 / 8010 当前无监听。恢复前先修 console 令牌（`S2S_AGENT_TOKEN_FILE` 落在挂载卷 `./data/agent/token`），再 `docker compose -f docker-compose.split.yml up -d`。注意 compose 只读 `.env`，`JWT_SECRET_KEY` 必须先在 shell 里 `export`（或写入 `.env`），否则 console 会因缺密钥循环重启。
2. **四张卡显存全部接近顶格**（2026-12-09 18:00 实测）：137 GPU0 95.4% / GPU1 **97.7%** / 40.30 GPU0 94.7% / 40.30 GPU1 54.5%。全集群空闲仅 **13664 MiB**，且 10690 MiB 集中在 40.30 GPU1（还正被 S2S pipeline 占着）。新增 GPU 负载必须先停用现有实例，或先把 GPUStack 模型迁进 K8s 并做切分，腾出可调度额度（见 §十）。
   > 19:32 重启后 40.30 变为 GPU0 空闲 9927 / GPU1 空闲 12858（reranker 实例丢失所致）；**但 reranker 一旦恢复，GPU0 会回到 ~1.3 GB**，规划容量时必须按“reranker 存在”的保守口径算。
2b. **K8s 与 Docker 对 137 GPU1 双重记账**（新增）：`nvidia.com/gpu` 的账本不包含 Docker 占用，现两边合计已 47886/49140。**任何一方再申请显存就会 CUDA OOM**；这是 §十 迁移要解决的首要问题。
2c. ~~**40.30 宿主机 NVML 不可用**~~ → **已在 2026-12-09 19:22 重启后修复**：`/sys/module/nvidia/version` 与磁盘模块同为 `595.112.07`，`nvidia-smi` 正常出两卡（CUDA 13.2）。同时补上 CRI 侧 nvidia runtime，四个驱动包已 `apt-mark hold` 锁在 595.112.07，避免下次 `apt upgrade` 又把用户态顶一期。实测记录见 §10.6.4。
3. **137 `/mnt/data` 已 93%（剩 31G）**：LLaMA-Factory 的 models/data/cache/output 全在该盘，模型下载或训练产物会撑爆。
4. **端口 40053 在两机语义不同**：137 上是 vLLM 的 `qwen3-32b`，40.30 上是 llama.cpp 的 `Qwen3-8B`。跨机调用务必写全 `192.168.x.x:port`，不要用同一端口号做映射推断。
5. **GPUStack 控制面单点**：master 在 40.30（容器 `gpustack`），且 40.30 只有 8 核 / 62 GB 内存，同时兼作 worker 与 GPU 推理节点（GPU0 三进程共存）。
6. **模型清单与实际实例不一致**：GPUStack `models` 表登记 8 个模型，其中 3 个 `replicas=0` 未部署；排障时以 `model_instances` 为准。
7. ~~`qwen3-vl-reranker-2b` 常驻占 6.3 GB 显存~~ → **2026-12-09 19:22 重启后实例已消失**：`models` 表里它是 `replicas=0`，GPUStack 按删除路径清掉了旧实例（`gpustack` 日志的 `Failed to reconcile GPU instance 1` 属删除路径报错，非创建失败，见 §10.6.2）。GPU0 因此腾出 6306 MiB。**若要恢复需在 GPUStack 控制台重新部署**；它近 7 天零调用，可先不恢复，但容量规划不能把这 6.3 GB 当常态空闲。
8. **原主力 `qwen3.5-2b` 已下线**（2026-12-09 实测 `replicas=0`）：11-26 时它占近 7 天 121,840 请求（约 89% 量）。**需确认该模型是被故意停用还是异常掉了**，否则现有调用方（分类/改写/路由类负载）可能在调一个不存在的实例。

---

## 附、复测命令速查（巡检用，随时可执行）

```bash
# 1) GPU 概览（两机通用）
nvidia-smi
nvidia-smi --query-gpu=index,name,memory.total,memory.used,memory.free,utilization.gpu,temperature.gpu,power.draw,power.limit --format=csv

# 2) 容器与编排
docker ps --format '{{.Names}}|{{.Image}}|{{.Status}}|{{.Ports}}'
docker compose ls

# 3) 端口占用
ss -ltn | awk '{print $4}' | sort -u

# 4) 找出占用 GPU 的推理进程及其模型（关键：定位到 vllm serve 参数）
ps -eo pid,cmd | grep 'vllm serve' | grep -v grep
ps -eo pid,cmd | grep -E 'llama-server|llama.cpp' | grep -v grep

# 5) GPUStack 模型与实例（master 在 40.30:80）
docker exec gpustack psql -U root -h 127.0.0.1 -d gpustack -c \
  'select id,model_name,source,state,worker_name from model_instances'
docker exec gpustack psql -U root -h 127.0.0.1 -d gpustack -c \
  'select name,replicas,ready_replicas,backend,source from models'
# 近 7 天用量（注意 psql 里用 current_date - 7，避免 interval 引号被本地 shell 吃掉）
docker exec gpustack psql -U root -h 127.0.0.1 -d gpustack -c \
  'select model_name,count(*) as reqs,sum(prompt_token_count) as ptok,sum(completion_token_count) as ctok from model_usage_details where created_at > current_date - 7 group by model_name order by reqs desc'

# 6) K8s（控制面在 137，也可从 110.167 / 110.165 查；kubeconfig 的 server 是 https://lb.kubesphere.local:6443 → 127.0.0.1，只在 control-plane 本机可用）
kubectl get nodes -o wide
kubectl get pods -A -o wide
kubectl get nodes -o custom-columns=NAME:.metadata.name,GPU:.status.allocatable.nvidia\\.com/gpu --no-headers

# 6b) GPU 卡归属与切分现状（2026-12-09 新增）
nvidia-smi --query-gpu=index,uuid,name,driver_version,memory.total,memory.used,memory.free --format=csv,noheader
nvidia-smi --query-compute-apps=gpu_uuid,pid,process_name,used_memory --format=csv,noheader   # 把每个进程归到 UUID
kubectl get ds -n kube-system | grep -i nvidia        # device plugin 存在形式与副本数
kubectl get ds -n kube-system <plugin> -o jsonpath='{.spec.template.spec.nodeSelector}'   # 锁了哪些节点
kubectl get ds -n kube-system <plugin> -o jsonpath='{.spec.template.spec.containers[0].env}'  # UUID 白名单
kubectl get runtimeclass                               # nvidia 是否已建
containerd config dump | grep -A3 runtimes.nvidia      # 该节点 containerd 是否配了 nvidia runtime
cat /sys/module/nvidia/version                         # 内核模块版本
dpkg -l | grep libnvidia-compute | awk '{print $2,$3}'  # 用户态版本，与上行不一致即 NVML mismatch

# 6c) 把宿主机 GPU 进程映射回容器（查双重记账用）
for p in $(nvidia-smi --query-compute-apps=pid --format=csv,noheader); do
  cg=$(cat /proc/$p/cgroup 2>/dev/null | head -1 | sed -E 's/.*[/-](.{12}).*/\1/')
  echo "pid=$p docker=$(docker ps --format '{{.ID}} {{.Names}}' | grep ^$cg | awk '{print $2}')"
done   # docker 里查不到的那个，通常是 K8s/containerd 的 Pod

# 7) 语音 S2S 恢复（137）
cd /home/jiangwei/speech-to-speech
export JWT_SECRET_KEY=$(sed -n 's/^JWT_SECRET_KEY=//p' .env.agentconsole | head -1)
docker compose -f docker-compose.split.yml up -d
docker logs --tail 50 s2s-split-s2s-pipeline-1
```

远程登录（只读巡检用）：

```bash
d:\tools\plink.exe -ssh jiangwei@192.168.1.137 -pw <pwd>
d:\tools\plink.exe -ssh wan@192.168.40.30 -pw <pwd>
```

---

## 八、语音服务（speech-to-speech）部署实录（2026-11-26）

### 8.1 部署形态

| 项 | 值 |
|---|---|
| 目标机 | 192.168.40.30（Ubuntu 24.04，2×RTX 4090 24G） |
| 目录 | /home/wan/speech-to-speech（project `s2s-split`） |
| 容器 | `s2s-split-s2s-pipeline-1`（8765，GPU1）、`s2s-split-s2s-console-1`（8010→8000） |
| 镜像 | `s2s-agent:4030-1`（sha256:3a6ff284ef487）、`s2s-console:4030-1`（9fcb12a45f1d，本地构建后 load） |
| GPU | 仅 GPU1：`device_ids: ["1"]`；实测占用 11114 MiB（SenseVoice STT + Qwen3-TTS + 声纹 encoder） |
| LLM | GPUStack `http://192.168.40.30/v1-openai` 的 `qwen3-32b`（实例跑在 137 worker，不占本机显存） |
| 参数库 | **已有共享库** `192.168.100.80:5432/s2s_db`（2026-11-27 决策变更，见 8.4；不再建 `s2s_db_4030`） |
| 模型 | 全部离线拷贝：sensevoice-small 897M、qwen3-tts-model 4.3G、qwen3-asr-0.6b-hf 1.5G、qwen3-speaker-encoder 23M、wav2vec2-ljspeech-gruut 361M、smart-turn onnx 8.3M、silero-vad 171M |

### 8.2 验证结果（L0–L7 全绿）

| 层 | 结果 |
|---|---|
| L1 容器 | console `healthy`、pipeline `Up` |
| L2 GPU | GPU1 11137/24564 MiB；GPU0 保持 23222 MiB 不变 |
| L3 空闲池 | `GET /v1/pool` → `{"size":2,"in_use":0,"units":[idle,idle]}` |
| L4 agent | 未注册：`no machine token on disk and no usable register code`（**不影响语音链路**，agent 异常被吞并退避重试） |
| L5 端点 | ASR `今天天气怎么样？` ✅；TTS 53804B wav ✅；SER `/v1/audio/emotion/health` ready=true ✅；声纹 `/v1/audio/embeddings/capability` dim=2048 ready=true ✅，embeddings 返回 2048 维向量 ✅ |
| L6 实时 | e2e：转写 `今天天气怎么样？` → 回复 `让我查一下今天的天气。` → 音频 1.63s/52224B；STT 出字 1.34s、TTFA 1.49s、端到端 1.88s |
| L7 控制台 | `http://192.168.40.30:8010/` → 200，`/api/v1/health` → ok；`param_instance` 已播种 `pipeline-3030 → http://s2s-pipeline:8765` |

### 8.3 镜像交付路径（三次调整的最终结论）

1. 本地 `docker save` 导出 16.7GB 镜像**两次卡死**（0 字节、CPU 不增长）→ Docker Desktop 导出超大镜像不可靠。
2. 40.30 端完整重建（`Dockerfile.agent`）**卡在 `uv sync`**（8 核机器上 uv 无响应）→ 不可靠。
3. **最终方案**：40.30 直接 `docker pull ccr.ccs.tencentyun.com/llm-basic/s2s-agent:1.0`（137 现役同款基底，ID `1ae2ea87f55e`），再用**增量 Dockerfile** 只替换 `src` 层（3 秒完成）：
   ```dockerfile
   FROM ccr.ccs.tencentyun.com/llm-basic/s2s-agent:1.0
   COPY src /usr/src/app/src
   WORKDIR /usr/src/app
   ```
   依赖已核验齐备（`httpx2`/`pywebrtc_audio`/`funasr`/`qwen_tts`/`soundfile` 均可 import），最新代码模块 `irodori_tts_handler.py` 确认在镜像内。

### 8.4 参数库决策变更（2026-11-27：改用已有 `s2s_db`）

> **当前决策**：40.30 的 s2s-console 使用**已有的 `192.168.100.80:5432/s2s_db`**，
> **不再新建、也不使用 `s2s_db_4030`**。部署入口 `deploy/4030/.env.agentconsole`
> 本就已经指向 `s2s_db`；本次同步修正了 `config.split.2/prod.env`、
> `prod.env.example` 及本文档，消除"另建独立库"的旧指引。
>
> **前置条件**：历史 `s2s_db.param_config` 里存有本地 Windows 开发机路径，
> 改用共享库前须修正为容器内路径，否则 console 启动报
> `static dir ../frontend/dist is missing`。逐键目标值见
> `deploy/4030/README.md` §9.6。同时 `S2S_AGENT_MACHINE_ID` 必须与 137 的
> `pipeline-137` 不同（40.30 用 `pipeline-3030`），避免同 machine 行令牌互相覆盖。
>
> 下面保留 2026-11-26 的**历史决策**作为背景，该决策已被上述变更取代。

#### 历史决策（已撤销）：独立参数库 `s2s_db_4030`

共享库 `s2s_db` 的 `param_config` 表里存的是**本地 Windows 开发机播种的路径**（`console.static_dir=../frontend/dist`、`console.data_dir=D:/work/...`），而 console 的配置读取是**库优先于 env**（`config/_store.py`），导致 40.30 的 console 直接启动失败：
`RuntimeError: static dir ../frontend/dist is missing; the image was built without the frontend`。
因此当时改用同实例上的独立库 `s2s_db_4030`：console 播种自己的容器路径（`static_dir=/app/console/static`、`data_dir=/app/console/data`、`param_config_dir=/app/config`），与本地开发机、137 互不污染。

### 8.5 遗留事项

- **agent 注册**：需在控制台"机器"页为 `pipeline-3030` 建档，取一次性注册码填入 `.env.agentconsole` 的 `S2S_AGENT_REGISTER_CODE` 并重启 pipeline（注册码用后即焚，复用返回 401）。
- `console.pipeline_container` 仍是播种默认值 `speech-to-speech-local-pipeline-1`（仅显示用标签），如需可在 `s2s_db` 中改为 `s2s-split-s2s-pipeline-1`。
- 40.30 的 ccr / 个人仓库登录凭据已写入该机 `~/.docker/config.json`，如需收敛权限可删除对应条目。

## 九、config.split.2 切换与本地部署（2026-11-26 晚）

### 9.1 两处部署形态（同一套配置档、两种编排）

| 项 | 本地（Windows + Docker Desktop） | 192.168.40.30（Ubuntu 24.04，2×RTX 4090 24G） |
|---|---|---|
| 编排 | `docker-compose.local.yml`（project `s2s-local`） | `docker-compose.split.yml`（project `s2s-split`） |
| pipeline | 8765，GPU0 | 8765，GPU1（`device_ids: ["1"]`） |
| console | 8010→8000 | 8010→8000 |
| 镜像 | `s2s-agent:local2` + `s2s-console:local`（本地构建） | `s2s-agent:4030-2` + `s2s-console:4030-1` |
| 配置档 | `config.split.2/`（prod.env.local 口径） | `config.split.2/`（prod.env 口径） |
| 权重 | 宿主 `./cache` 绑定挂载到 `/root/.cache/` | 同左（宿主 `/home/wan/speech-to-speech/cache`） |
| LLM | 百炼公网 `qwen-plus`（本地部署要求"只跑本地"，故不依赖内网 GPUStack） | GPUStack `http://192.168.40.30/v1-openai` 的 `qwen3-32b` |
| 参数库 | 本机 postgres 容器 `s2s_db_local`（独立库） | `192.168.100.80:5432/s2s_db`（已有共享库） |
| 机器号 | `local-split2` | `pipeline-3030` |

模型与参数**逐项一致**，差异只在"把内网依赖换成等价可达项"：LLM、参数库、实例 seed（`instances.local.yaml`，id `pipeline-local`）。

### 9.2 配置档 `config.split.2/`（第三套）

模型与参数继承仓库 `config/`（本地 Windows 直跑版），仅两处形态改写：
权重路径 → `/root/.cache/...`（容器 WORKDIR 是 `/usr/src/app`，仓库相对路径不可达）；
agent 三路径 → `/app/config/*`、令牌 → `/app/data/agent/token`（挂载卷，重建不丢）。

启用项：STT `qwen3-asr` / TTS `voxcpm` / `diarization: true`（nemotron3-diarization，bfloat16）/
`enable_visemes: true`（wav2vec2-ljspeech-gruut，cpu）/ `runtime.livekit_worker.enabled: true` / `num_pipelines: 1`。

### 9.3 依赖固化路径（两端都"构建期固化，不在容器里临时 pip"）

| 位置 | 镜像 | 增量层 | 耗时 |
|---|---|---|---|
| 40.30 | `s2s-agent:4030-1` → `4030-2`（sha256:0cf86ae01755） | `COPY src` + `pip install voxcpm livekit-agents~=0.12 livekit-plugins-silero~=0.7 av~=12.3 requests~=2.31` | 33.5s（aliyun 源 32MB/s） |
| 本地 | `s2s-agent:local` → `local2` | `COPY src`（依赖已在 local 里：voxcpm 2.0.3 / livekit-agents 0.12.21 / silero 插件 0.7.6 / funasr 1.4.29 / torchcodec 0.17.0 / torch 2.15.0 + triton 3.9.0 + nvidia-cu13 13.4.1.3） | 数十秒 |

`Dockerfile.agent`（全量构建）本轮修正了三处构建链路缺陷，供后续重建使用：
① apt 换阿里云源 + 组件只留 `main restricted` + 关 DEP-11 + 20s 超时（tuna 的 universe 19.3MB 索引在本机会卡死 7 分钟）；
② `uv sync` 目标从系统 python3 改为 base 预置 `.venv`（否则 uv 判定 torch 缺失，要重下 ~2GB CUDA 栈）；
③ constraints 精准剔除 `torchaudio`/`accelerate`（前者与 torch 2.14.1+cu130 错配、后者与 qwen-tts-hf 要求的 accelerate==1.12.0 冲突），保留 `torch==2.14.1+cu130` 钉版。

### 9.4 切换到 config.split.2 时修掉的四个真缺陷

| 缺陷 | 根因 | 修复位置 |
|---|---|---|
| 独立 TTS 端点恒 503 `TTS handler unavailable` | `audio_services.find_handlers()` 硬编码 TTS 类名为 `Qwen3TTSHandler` | 改为 `name.endswith("TTSHandler")` |
| 内嵌 LiveKit worker 连 localhost:7880 | livekit-agents 0.12.x `WorkerOptions.ws_url` 默认值非空，SDK 因此跳过 `LIVEKIT_URL` 回落 | `Worker(...)` 显式传 `ws_url`/`api_key`/`api_secret` |
| 换 qwen3-asr 后情感端点整体失效 | STT 不再是 SenseVoice，进程内无情感 handler | 新增 `src/speech_to_speech/embedded_ser.py`（独立线程 + 崩溃隔离 + 路由回落） |
| 本地全量重建镜像卡死 | apt 大文件索引 + uv 解析/目标解释器错位 | 见 9.3 |

**本地降级档（`prod.local.yaml` / `prod.env.local`）踩到的两个配置坑**：

| 坑 | 现象 | 根因 | 处置 |
|---|---|---|---|
| 配置文件名后缀 | 启动报 `Configuration error: check the YAML file, selected names, and required environment settings.`（CLI 掩盖真实原因） | `config.load_config` 强制要求文件名以 `.yaml`/`.yml` 结尾，`prod.yaml.local` 不合规 | 改名 `prod.local.yaml`；诊断用容器/宿主内 `load_config()` 取真实 traceback |
| 关闭说话人分离无效 | 日志仍打 `Diarization ready: device=cuda` | `config.py` 的 active 判定是 `(model 非 env 且非空) or diarization is True` —— 只置 `diarization: false` 而保留 `diarization_model_name` 仍判 active | 降级档**同时删掉** `diarization_model_name` 行 |

### 9.5 验证结果

**40.30（config.split.2 + s2s-agent:4030-2）**：L1 console healthy / pipeline Up；L2 GPU1 **12667/24564 MiB**（基线 11137，+1530）、GPU0 **23222 MiB 未变**；
L3 `{"size":1,"in_use":0,"units":[{"index":0,"state":"idle"}]}`；L4 agent 未注册（已知状态）；
L5 ASR「今天天气怎么样？」/ TTS 200（276524B、48 kHz）/ SER ready=true / visemes ready=true / 声纹 dim=2048 + embeddings 2048 维；
L6 e2e：STT **1.62s**、TTFA **2.00s**、端到端 **2.59s**（现役 1.34/1.49/1.88s）；
L7 控制台 200 + health 200；
专项 diarization `device=cuda`、visemes `ready=true`、livekit worker **`registered worker`**、情感**未下线**；137 回归无影响。

**本机（12GB 笔记本卡）**：因单卡要同时承载 ASR-1.7B(3.9G) + VoxCPM2-2B(5.0G) + diarization(0.4G)，
VoxCPM 扩散式预热峰值把显存打满（实测 10521/12227 MiB 后预热长时间不推进；40.30 的 24GB 卡同组合 12667 MiB 正常），
故本机用**降级档** `config.split.2/prod.local.yaml`：diarization 关闭 + ASR 换 `qwen3-asr-0.6b-hf`
（`config.split.2/prod.env.local`），其余（voxcpm TTS / visemes / 声纹 / 内嵌 SER / livekit worker）不变。
**交付口径仍以 `prod.yaml` 为准**（40.30 与仓库基准都用它）。

本机降级档实测（2026-11-26）：L1 console healthy / pipeline Up；L2 显存 **7937/12227 MiB**（降级前 10521）；
L3 `{"size":1,...,"state":"idle"}`；L5 ASR 转写正确、TTS 200/261164B、声纹 capability **dim=2048 ready=true**
+ embeddings 200（2048 维）、SER **ready=true**、visemes **ready=true**；
L6 e2e：转写「今天天气怎么样？」→ 回复「我来帮你查一下今天的天气。」→ 音频 1.92s/61440B，
**STT 3.42s / TTFA 4.45s / 端到端 5.48s**（比 40.30 慢：12GB 卡推理 + LLM 走公网百炼往返 + 0.6B 自回归 ASR）；
L7 console 200 + health 200、`param_instance` 一行（`http://s2s-pipeline:8765`）；
专项：livekit worker **registered**、visemes/SER/声纹均 ready、diarization 按降级关闭。
已知状态：agent 未建档（`no machine token on disk`），不影响语音链路。

### 9.6 已知状态

- **agent 未注册**：两端都报 `agent tick failed: no machine token on disk and no usable register code`，
  需在控制台"机器"页建档并填一次性注册码；**不影响语音链路**（异常被吞并退避重试）。
- **LiveKit 媒体口**：`192.168.110.169:7881` 是 UDP，TCP 探测被拒属正常；worker 以 WS 信令 7880 建连。

---

## 十、GPU 统一纳管决策与迁移路线（2026-12-09）

### 10.1 决策

| 项 | 结论 |
|---|---|
| 目标 | 137（2×48G）+ 40.30（2×24G）共 **4 张卡全部纳入 K8s 资源池**，支持到 **0.1 卡粒度**的显存/算力分配 |
| 切分机制 | **HAMi**（`nvidia.com/gpucores: 10` = 10% 算力，`nvidia.com/gpumem: <MiB>` = 显存硬上限），附 `hami-scheduler` 做全局装箱 |
| 已排除 | MIG / vGPU（RTX 4090 不支持）、阿里 cGPU（需 ACK）、K8s 原生 DRA 切分（需 ≥1.31，当前 1.28.8）、`nvidia.com/gpu: 0.1`（extended resource 强制整数，非法写法） |
| 次选（未采用） | time-slicing：只改 device plugin 一个 ConfigMap 就能得到“每卡 10 份”，但**完全不限显存**，在当前余量仅几百 MiB 的现状下等于埋雷 |
| GPUStack 去留 | **允许回收 GPUStack 在 Docker 侧部署的全部应用**，改为 K8s 工作负载 |
| 40.30 重启窗口 | **无固定窗口，随时可执行**（2026-12-09 确认；修 NVML 驱动/库不一致 + 配 containerd nvidia runtime） |

### 10.2 回收后的目标容量

| 卡 | 现状占用 | 回收动作 | 纳管后可分配 |
|---|---|---|---|
| 137 GPU0 `7c4b14de` | qwen3-32b vLLM 46852 MiB | 该实例改为 K8s Deployment（vLLM），停 GPUStack 侧 | 49140 MiB 整卡，按 HAMi 可切 40 份 |
| 137 GPU1 `87899299` | strata K8s Pod 35012 + Qwen3-8B llama.cpp 12874 | 停 llama.cpp 实例→转 K8s；strata 保留并纳入 HAMi 记账 | 49140 MiB（strata 占走约 35012） |
| 40.30 GPU0 `0ca1dd48` | embedding 9890 + reranker 6306 + kev 6964 | 三个实例转 K8s（reranker 7 天零调用，优先确认后可直接不下） | 24564 MiB 整卡 |
| 40.30 GPU1 `cdb5ab93` | s2s-split pipeline 13393 | S2S 栈本身 K8s 化（本方案的第一个验证负载） | 24564 MiB |

合计账面 **147332 MiB**（对比现在的 13664 MiB 空闲）。

### 10.3 迁移前必须解决的依赖

1. **GPUStack 网关不可直接停**：S2S 的 LLM 指向 `http://192.168.40.30/v1-openai`（见 `deploy/4030/` 与 §8.1），GPUStack 同时承担 Higress/Istio 网关、Postgres 17、Grafana、Prometheus。**先建替代入口（K8s 内 vLLM Service + 已有 higress）并改 `base_url`，再动 GPUStack**。
2. **`qwen3.5-2b` 已 `replicas=0`**（§七.8）——先查清它为什么没了，否则迁移后依旧不知道真实负载基线。
3. **40.30 只有 8 核 / 62 GB**，却要同时承担 GPUStack master + 3 个推理实例 + S2S。把负载全转到 K8s 后，CPU/内存（不是显存）会成为新瓶颈，需先把部分实例调度到 137（64 核 / 125 GB）。
4. **权重目录依赖宿主 `./cache`**：K8s 侧要用 `hostPath` 挂，而 137 的 `/mnt/data` 仅剩 30 GB（§七.3），模型缓存应固定放 `/home/jiangwei/nvme`（剩 541 GB）。
5. **`S2S_AGENT_MACHINE_ID` 必须与现有 `pipeline-137` / `pipeline-3030` 互不相同**，否则共享库 `s2s_db` 里同 machine 行的 token 会互相覆盖（§8.4）。

### 10.4 阶段划分

| 阶段 | 内容 | 风险 |
|---|---|---|
| 1 | ~~40.30 重启升内核模块 + 配 containerd CRI 侧 nvidia runtime~~ → **已完成（2026-12-09 19:18–19:32，全程 13 分钟）**，实测记录见 §10.6.4 | （已完成） |
| 2 | ~~放开 device plugin 的节点/UUID 约束，先把 40.30 上报~~ → **已完成（2026-12-09 11:35，只报 GPU1 共 1 张，整卡语义）**，实测见 §10.7 | （已完成） |
| 3 | 部署 HAMi（先 scale down 现有 device plugin DS，避免两个 plugin 抢同一 socket） | **高**：会打断 `aihub/strata-qwen4`，需离线窗口并通知 aihub |
| 4 | GPUStack 实例逐个转 K8s Deployment（建议序：reranker → embedding → kev → Qwen3-8B → qwen3-32b） | 中，每个实例可单独验证回滚 |
| 5 | S2S pipeline/console K8s 化（`deploy/k8s/`，目前仓库里从零开始），pipeline 以 `gpucores:10 + gpumem:12000` 形式落地 | 中 |
| 6 | 护栏：`ResourceQuota` / `LimitRange`（强制带 `gpumem`）+ 接 HAMi metrics（`hami_vgpu_*`）进现有 Prometheus | 低 |

### 10.5 未解决 / 待确认

- HAMi 的 `gpucores` 限制在 GeForce 上靠 CUDA hook 实现，对 CUDA graph / 多流场景精度会偏，需用真实负载实测。
- 4090 无 ECC，且 NVIDIA EULA 对 GeForce 在数据中心环境的使用有限制（内网自建属自担风险）。
- `aihub` 平台如何申请 GPU 尚未查清（它直接用了 `nvidia.com/gpu: 1`，HAMi 接管后资源名会变，**需提前确认 aihub/strata 能否改请求**）。
- GPUStack 网关被停后，`kev-server`、OCR 等仍依赖宿主 Docker 网络的服务是否需要一并 K8s 化待定（本轮只保证 GPU 应纳尽纳）。

### 10.6 阶段 1 执行手册与实测记录（40.30，2026-12-09 已完成）

> 预计总耗时 **35–45 分钟**（重启 3–5 分钟，GPUStack 重新下发实例 5–10 分钟）。只登两台机：40.30（`wan`）与 110.167（`tianque`，`[K8s]` 命令）。
>
> **2026-12-09 已按本表实跑一遍，全程 13 分钟一次通过**（预估 35–45 分钟，实际更快：无需重装驱动、无需重建 initramfs）。
>
> | 相对时刻 | 绝对时刻（实测） | 动作 | 步骤 | 实测结论 |
> |---|---|---|---|---|
> | T+0 | 19:18 | 预检取证 + 冻结调度 | A | 通过：mismatch 复现 `loaded=595.99.02` / `disk=595.112.07`；容器 13；initramfs 无 `nvidia.ko`；SecureBoot disabled；cordon 完成 |
> | T+2 | 19:19 | 锁驱动版本 | B | 通过：4 包 hold 成功；`dkms status` 双内核 installed |
> | T+4 | 19:20–19:21 | 配 CRI runtime → 重启 containerd | C | **两处原命令有误，已修正**（`--set-as-default`、drop-in 文件）；生效值 `default_runtime_name="nvidia"`，K8s 容器零中断 |
> | T+4.5 | 19:22:31 | 停 S2S → 重启 40.30 | D | 通过：容器 13→11；下达前 GPUStack 4 个实例均 RUNNING |
> | T+5 | 19:23:28 | 开机 | — | 通过：SSH 60s 后回来 |
> | T+6 | 19:24:23 | 验收驱动与 runtime | E1/E2 | 通过：`loaded=595.112.07` 与 `disk` 一致；nvidia-smi 正常出两卡；CUDA 13.2 |
> | T+7 | 19:25 | 手动拉起 S2S + 真跑 GPU | E3/E4 | 通过：`CUDA: True` RTX 4090；S2S Up + console healthy；容器回 13。**注意** reranker 实例丢失（见 10.6.2） |
> | T+13 | 19:31 | 解除 cordon | E6 | 通过：`Ready`；8 个系统 Pod 全 Running/Completed |
> | 事后 | 19:32 | 写回实测 | — | 见 §10.6.4 |

#### 10.6.1 根因定性（2026-12-09 实测，已定位到分钟级）

| 检查 | 结果 |
|---|---|
| `uname -r` | `7.0.0-43-generic` |
| 最近一次开机 | `2026-11-23 08:43`（此后**从未重启**） |
| `cat /sys/module/nvidia/version`（**运行中**的模块） | `595.99.02` |
| `modinfo -F version /lib/modules/$K/updates/dkms/nvidia.ko.zst`（**磁盘上**的模块） | `595.112.07`，文件时间 `2026-12-06 06:41` |
| `dkms status` | `nvidia/595.112.07` 对 `7.0.0-43-generic` 与 `7.0.0-44-generic` 均 installed |
| `dpkg.log` | `2026-12-06 06:40` 四个包同时 `595.99.02 → 595.112.07`：`nvidia-driver-595-open`、`nvidia-dkms-595-open`、`libnvidia-compute-595`、`nvidia-kernel-common-595` |
| `lsinitramfs` 过滤 nvidia | **只有** `hid-nvidia-shield.ko.zst` / `forcedeth.ko.zst` / `typec_nvidia.ko.zst` + 3 个 `modprobe.d` 配置，**不含 `nvidia.ko`** |
| `apt-mark showhold` | 执行 B1 前为空（没有任何包被锁版本）；B1 后为上述 4 个 |
| containerd | `containerd.io 1.7.28`，`/etc/containerd/config.toml`（v2 格式）第 86 行 `default_runtime_name = "runc"`，且只定义了 `runtimes.runc` |
| Docker 侧 runtime | `/etc/docker/daemon.json` 已是 `"default-runtime": "nvidia"` + `runtimes.nvidia.path = nvidia-container-runtime`，`docker info` 的 `DefaultRuntime=nvidia` |

**结论：这是一次「升级驱动后没重启」，不是包装错、也不是 initramfs 残留。** 12-06 06:40 apt 把驱动推到 `595.112.07` 并在 06:41 重编了 DKMS 模块，但机器还停在 11-23 那次开机，内核里住着的仍是 `595.99.02`，用户态库已是 `595.112.07` → NVML 拒绝初始化。

→ **修法就是重启**：重启后 `modprobe nvidia` 读的是磁盘上的 595.112.07，与用户态对齐。
→ **不需要重装/降级驱动，也不需要 `update-initramfs`**（`nvidia.ko` 本来就不进 initramfs，重建无意义）。
→ **Docker 侧不用动**（早已配好，这正是现役 S2S 容器能用 GPU 的原因）；要补的只有 **K8s 走的 CRI 侧**。

> **2026-12-09 19:23 重启后复核**：`/sys/module/nvidia/version` = `595.112.07`，与磁盘模块完全一致，`nvidia-smi` 正常输出两卡（CUDA 13.2）。以上定性被实测完全证实。

> 两个别被带偏的假线索：① 系统里还有 `libnvidia-compute-575` 等旧包残留，与本次无关，**不要 `apt purge`**；② `/usr/src` 只有 `nvidia-595.112.07` 一份源码树，说明 DKMS 侧本来就没问题。

#### 10.6.2 重启影响面（实测）

- 该节点上的 K8s Pod 仅为 DaemonSet：`calico-node`、`kube-proxy`、`haproxy-node-192-168-40-30`、`nodelocaldns`、`node-exporter`、`alloy`，加两个已 Completed 的 Job。**无业务 Pod、无绑定到该节点的 PV**，`db` 命名空间的 mysql/postgres/redis 均不在本机，OpenELB speaker 只在 110.169 → **VIP 不会漂移**。
- Docker 侧才是真风险：`gpustack`（master，内含 Postgres 17 / Higress / Grafana / Prometheus）、`gpustack-worker`、`s2s-split-*`（现役语音栈）、`kev-*`、`pp-ocrv6` 均在这台。
- 容器重启策略实测：`gpustack`/`gpustack-worker`/`s2s-split-*`/`kev-*`/`pp-ocrv6`/`paddle-nginx` 为 `unless-stopped`（`portainer_agent` 为 `always`）→ **重启后自动拉起**；但 `qwen3-vl-embedding-2b-*-run-0` / `qwen3-vl-reranker-2b-*-run-0` 为 **`no`** → **不会自动起**，靠 GPUStack master 恢复后重新下发实例。

**2026-12-09 19:22 重启实测结果（与上述推断的差异）**：

| 类别 | 实测 |
|---|---|
| `unless-stopped` 自动回来 | `gpustack`(healthy) / `gpustack-worker` / `kev-server`(healthy) / `kev-playground`(healthy) / `pp-ocrv6`(healthy) / `paddle-nginx`(healthy) / `portainer_agent` —— 7 个全回 |
| 手工 start | `s2s-split-s2s-pipeline-1` Up、`s2s-split-s2s-console-1` Up (healthy)，容器总数回到 13 |
| GPUStack 重下实例 | `qwen3-vl-embedding-2b` 回来了（RUNNING，占 9890 MiB）；**`qwen3-vl-reranker-2b` 没有回来** |

> **reranker 丢失的真因（已查清）**：`models` 表里 `qwen3-vl-reranker-2b`（id=33）的 `replicas=0`，重启时 GPUStack 走 `_reconcile_deleting` 把旧实例清理掉了。`gpustack` 日志里的 `Failed to reconcile GPU instance 1` 是**删除路径**读不到已随重启消失的容器导致的报错，**不是创建失败**。
> 后果：GPU0 占用从 23272 → **14157 MiB**（少了 reranker 的 6306 MiB），空闲从 812 → **9927 MiB**。
> 处理：**要在 GPUStack 控制台重新部署 reranker 才能恢复**；它近 7 天零调用（见 §五），可先不恢复。恢复后 GPU0 空闲会回到 ~1.3 GB，**不要把这次的 9.9 GB 当成计划内收益**。

#### 10.6.3 逐条命令

所有命令在 **40.30 本机**以 `wan` + `sudo` 执行；标为 `[K8s]` 的在 control-plane（110.167）执行。
每步后的 `# →` 是预期输出，**不符则停下排查，不要往下走**。

**A. 预检（不改动任何状态）**

```bash
# A1 存当前快照，供回滚对照
uname -r; echo "kernel=$(uname -r)"
echo "loaded=$(cat /sys/module/nvidia/version)"        # → 595.99.02
echo "disk=$(modinfo -F version nvidia)"               # → 595.112.07（不一致才是本次要修的）
dpkg -l | grep -E 'nvidia|libnvidia' > /tmp/nv-pkgs-$(date +%F).txt
docker ps --format '{{.Names}}|{{.Image}}|{{.Status}}' > /tmp/containers-$(date +%F).txt
echo "containers=$(docker ps -q | wc -l)"              # → 13（E 步对照用）
nvidia-smi 2>&1 | head -3                              # → 仍报 Failed to initialize NVML

# A2 反证：initramfs 里没有 nvidia.ko → 它不是元凶，也不必重建
lsinitramfs /boot/initrd.img-$(uname -r) | grep -i nvidia
# → 只有 hid-nvidia-shield / forcedeth / typec_nvidia + 3 个 modprobe.d，**没有 nvidia.ko**

# A2b 时间线自证（根因的直接证据）：升级发生在开机之后
uptime -s                                                                          # → 2026-11-23 08:43
ls -l --time-style=long-iso /lib/modules/$(uname -r)/updates/dkms/nvidia.ko.zst   # → 2026-12-06 06:41
grep -h 'nvidia-driver-595-open' /var/log/dpkg.log* | tail -3                      # → 12-06 06:40 upgrade 595.99.02 → 595.112.07

# A3 确认 Secure Boot 未开（开了则未签名的 DKMS 模块加载会失败）
mokutil --sb-state 2>&1                           # → SecureBoot disabled（期望值）

# A4 确认根盘不会在拉镜像时打爆
df -h / /var/lib/docker 2>/dev/null               # → / 剩 229G（实测），充足

# A5 [K8s] 冻结调度，避免重启期间新 Pod 落上来（该节点无业务 Pod，不需 drain）
kubectl cordon node-192-168-40-30                 # → node/node-192-168-40-30 cordoned
```

**B. 锁版本 + 记基线（不重装、不重建 initramfs）**

```bash
# B1 锁定四个包：否则下次 apt upgrade 把用户态再顶一期，重启后又回到同样状态
sudo apt-mark hold nvidia-driver-595-open nvidia-dkms-595-open libnvidia-compute-595 nvidia-kernel-common-595
apt-mark showhold                                      # → 上面 4 个

# B2 记 DKMS 基线（重启后对照）
dkms status | grep -i nvidia                           # → nvidia/595.112.07, 7.0.0-43-generic: installed（另有 -44）

# B3 确认磁盘模块确实是新版（别等重启后才发现没换）
modinfo -F version /lib/modules/$(uname -r)/updates/dkms/nvidia.ko.zst   # → 595.112.07
```

**C. 配 containerd 的 CRI runtime（Docker 侧已配好，不要动）**

> 实测分工很清楚：**Docker 侧早就是通的** —— `/etc/docker/daemon.json` 里 `"default-runtime": "nvidia"`、`runtimes.nvidia.path = nvidia-container-runtime`，`docker info` 的 `DefaultRuntime=nvidia`。这就是现役 S2S 容器能直接用 GPU 的原因，**别去改 daemon.json**。
> **缺的只有 K8s 走的 CRI 侧**：`/etc/containerd/config.toml`（`containerd.io 1.7.28`，v2 格式）里 `default_runtime_name = "runc"`（第 86 行），且只定义了 `runtimes.runc`（113/128 行）。
> 对齐后与 137 一致：`default_runtime_name="nvidia"` + `BinaryName=/usr/bin/nvidia-container-runtime` + `SystemdCgroup=true`；没声明 `NVIDIA_VISIBLE_DEVICES` 的 Pod 由 hook 直通，行为不变。
>
> **2026-12-09 实测两个坑（下列命令已修正）**：
> 1. `nvidia-ctk 1.19.1` 的 flag 是 **`--set-as-default`**，不是 `--set-default`（后者直接报 `flag provided but not defined`）。
> 2. 该版本**不改主配置**，而是写 drop-in **`/etc/containerd/conf.d/99-nvidia.toml`**；能生效的前提是主 `config.toml` 第 2 行有 `imports = ["/etc/containerd/conf.d/*.toml"]`（本机本来就启用了）。因此**校验必须看 `containerd config dump` 的合并结果，而不是主文件**。

```bash
# C1 备份配置（回滚全靠它）
sudo cp -a /etc/containerd/config.toml /etc/containerd/config.toml.bak.$(date +%F)
grep -n 'default_runtime_name\|runtimes\.' /etc/containerd/config.toml
# → 86: default_runtime_name = "runc"；113/128: 只有 runtimes.runc
grep -n 'imports' /etc/containerd/config.toml
# → 2:imports = ["/etc/containerd/conf.d/*.toml"]（没有这行 drop-in 不生效，必须先把 C2 改成直接改主文件）

# C2 注册 nvidia runtime 并设为默认（注意是 --set-as-default）
sudo nvidia-ctk runtime configure --runtime=containerd --set-as-default
# → level=info msg="Wrote updated config to /etc/containerd/conf.d/99-nvidia.toml"
#   （实测不会提示 Wrote new config to /etc/containerd/config.toml）

# C3 先解析、别急着 restart
sudo containerd config dump >/dev/null && echo toml-ok          # → toml-ok
grep -n -A6 'runtimes."nvidia"\]' /etc/containerd/conf.d/99-nvidia.toml
# → BinaryName = "/usr/bin/nvidia-container-runtime"、SystemdCgroup = true（注意 section 名带引号）
sudo containerd config dump | grep 'default_runtime_name'      # → "nvidia"（生效值，唯一判据）
# 安全校验：drop-in 里的 systemd_cgroup 应与备份一致（本机两边都是 false，未发生 cgroup 漂移），
#           且 runtimes.nvidia.options.SystemdCgroup = true 与 kubelet cgroup-driver=systemd 对齐

# C4 重启 containerd（K8s 容器由 shim 保住，不会因此重启）
sudo systemctl restart containerd
systemctl is-active containerd                                  # → active

# C5 原有容器还活着
sudo crictl ps 2>/dev/null | head -5                            # → calico-node / kube-proxy 等仍 Running
docker ps -q | wc -l                                            # → 13（与 A1 一致）

# C6 CRI 层确认 nvidia runtime 已注册（这一步才是「K8s 能不能拿 GPU」的判据）
sudo crictl info 2>/dev/null | grep -c 'nvidia'                  # → 3（实测）；为 0 说明 C2 没生效，回看 C3 的 config dump
```

**D. 停机与重启**

```bash
# D1 先优雅停现役语音栈，避免会话/录音写坏
#    注意 restart=unless-stopped：被手工 stop 的容器重启后**不会**自动回来，E4 必须手动 start
sudo docker stop -t 20 s2s-split-s2s-pipeline-1 s2s-split-s2s-console-1
docker ps -q | wc -l                               # → 11（13 - 2）

# D2 确认没有推理任务在跑（GPUStack 侧看一眼）
docker exec gpustack psql -U root -h 127.0.0.1 -d gpustack -c \
  'select model_name,state from model_instances'

# D3 重启
sudo shutdown -r now
```

**E. 开机后验收**

```bash
# E1 驱动
cat /sys/module/nvidia/version                    # → 595.112.07（与用户态一致）
nvidia-smi --query-gpu=index,uuid,name,driver_version,memory.total,memory.used,memory.free --format=csv,noheader
# → 正常出两行，GPU0=GPU-0ca1dd48…  GPU1=GPU-cdb5ab93…；不再报 NVML mismatch

# E2 containerd（CRI 侧）+ Docker（早已配好，不该有变化）
# 注意：nvidia-ctk 1.19.1 写的是 drop-in，主 config.toml 里永远是 "runc"（这是正常的，不是没配上）
sudo containerd config dump | grep 'default_runtime_name'    # → "nvidia"（生效值，唯一判据）
grep -n 'imports' /etc/containerd/config.toml                # → 必须含 /etc/containerd/conf.d/*.toml
systemctl is-active containerd                               # → active
sudo crictl info 2>/dev/null | grep -c 'nvidia'              # → 3
docker info --format '{{.DefaultRuntime}}'                    # → nvidia

# E3 真验：单卡可见且能用（用本机已有镜像，不拉网）
sudo docker run --rm --runtime=nvidia -e NVIDIA_VISIBLE_DEVICES=GPU-0ca1dd48-d2fe-d6bd-6e04-455b56eb7794 \
  --entrypoint python s2s-agent:4030-4 \
  -c 'import torch;print(torch.cuda.is_available(), torch.cuda.get_device_name(0), torch.cuda.mem_get_info())'
# → True / NVIDIA GeForce RTX 4090 / (free, total)
# 备选（若 s2s-agent 镜像被清）：
# sudo docker run --rm --runtime=nvidia --entrypoint /usr/bin/nvidia-smi \
#   quay.io/gpustack/runner:cuda13.0-vllm0.25.1 -L

# E4 Docker 侧服务回齐
sudo docker ps --format '{{.Names}}|{{.Status}}' | sort
#   自动回来（restart=unless-stopped 且未被手工 stop）：gpustack / gpustack-worker / kev-server / kev-playground / pp-ocrv6 / paddle-nginx / portainer_agent
#   不会自动回来：① D1 手工停的 s2s-split-*（需手动 start，见下行）② restart=no 的 qwen3-vl-*-run-0（由 GPUStack master 重新下发）
sudo docker start s2s-split-s2s-pipeline-1 s2s-split-s2s-console-1
docker ps -q | wc -l                               # → 回到 13
docker inspect -f '{{.State.Health.Status}}' s2s-split-s2s-console-1   # → healthy（约 30s 后）

# E5 GPUStack 健忘恢复
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1/           # → 200
docker exec gpustack psql -U root -h 127.0.0.1 -d gpustack -c \
  'select model_name,state from model_instances'                     # → 重下后回 RUNNING

# E6 [K8s] 节点回线并解除冻结
kubectl get node node-192-168-40-30                 # → Ready
kubectl get events -n kube-system --field-selector involvedObject.name=node-192-168-40-30 | tail -5
kubectl uncordon node-192-168-40-30
```

**F. 失败回退**

```bash
# ① 重启后仍 mismatch（说明磁盘模块也没换成）——先查证据，再考虑重建 initramfs
dkms status | grep -i nvidia                       # → 两个内核都应 installed
sudo update-initramfs -u -k $(uname -r) && sudo reboot

# ② containerd 配坏（C5 发现 crictl ps 空 / K8s 容器批量退）
sudo cp -a /etc/containerd/config.toml.bak.$(date +%F) /etc/containerd/config.toml
sudo systemctl restart containerd && sudo crictl ps | head -5

# ③ 真要回退驱动版本（回到 595.99.02，需同时降内核模块与用户态）
sudo apt-mark unhold nvidia-driver-595-open nvidia-dkms-595-open libnvidia-compute-595 nvidia-kernel-common-595
sudo apt-get install -y --allow-downgrades \
  nvidia-driver-595-open=595.99.02-0ubuntu0.24.04.1 \
  nvidia-dkms-595-open=595.99.02-0ubuntu0.24.04.1 \
  libnvidia-compute-595=595.99.02-0ubuntu0.24.04.1
sudo reboot
```

> 回退只用于「新版驱动在 4090 上有实际问题」的情况；目前没有任何证据表明 595.112.07 有问题，**默认不要执行 ③**。

> 阶段 1 完成后，40.30 具备两个前提：宿主机 NVML 可用、containerd 能把 GPU 注进容器。此时**仍只能跑整卡语义**（尚未部署 HAMi），进入 §10.4 的阶段 2。

#### 10.6.4 实测结果（2026-12-09 19:18–19:32，一次通过）

执行环境：40.30 `wan` + 110.167 `tianque`；全程 **13 分钟**。

**A 预检（19:18）**

| 项 | 实测值 | 与预期 |
|---|---|---|
| `uname -r` | `7.0.0-43-generic` | 一致 |
| `/sys/module/nvidia/version`（运行中） | `595.99.02` | 一致（旧模块仍在跑） |
| `modinfo -F version nvidia`（磁盘） | `595.112.07` | 一致 |
| `docker ps -q \| wc -l` | `13` | 一致 |
| `nvidia-smi` | `Failed to initialize NVML: Driver/library version mismatch` + `NVML library version: 595.112` | 一致 |
| initramfs 内 nvidia | 仅 `hid-nvidia-shield` / `forcedeth` / `typec_nvidia` + 3 个 `modprobe.d`，**无 `nvidia.ko`** | 一致（印证不需 rebuild initramfs） |
| `uptime -s` | `2026-11-23 08:43:59` | 一致 |
| `nvidia.ko.zst` 时间 / 大小 | `2026-12-06 06:41` / `6850959` B | 一致 |
| `dpkg.log` | `2026-12-06 06:42:28` `nvidia-driver-595-open 595.112.07` installed | 一致 |
| Secure Boot | `SecureBoot disabled` / `Platform is in Setup Mode` | 一致 |
| `/` 可用 | `229G` | 一致 |
| `kubectl cordon` | `node/node-192-168-40-30 cordoned` → `Ready,SchedulingDisabled` | 一致 |

**B 锁版本（19:19）**

```text
nvidia-driver-595-open 设置为保留。
nvidia-dkms-595-open 设置为保留。
libnvidia-compute-595 设置为保留。
nvidia-kernel-common-595 设置为保留。
--- showhold ---
libnvidia-compute-595
nvidia-dkms-595-open
nvidia-driver-595-open
nvidia-kernel-common-595
--- dkms ---
nvidia/595.112.07, 7.0.0-43-generic, x86_64: installed
nvidia/595.112.07, 7.0.0-44-generic, x86_64: installed
--- modinfo ---
595.112.07
```

**C 配 CRI runtime（19:20–19:21）**

按**旧版文档原命令**执行首次失败，暴露两处缺陷（已在 §10.6.3 修正）：

```text
# C2 旧命令
Incorrect Usage: flag provided but not defined: -set-default
```

改用 `--set-as-default` 后成功，但**写入位置不是主配置**：

```text
level=info msg="Using config version 2"
level=info msg="Wrote updated config to /etc/containerd/conf.d/99-nvidia.toml"
```

生效配置（`containerd config dump`，已合并 imports）：

```text
2:imports = ["/etc/containerd/config.toml", "/etc/containerd/conf.d/99-nvidia.toml"]
86:      default_runtime_name = "nvidia"
113:        [plugins."io.containerd.grpc.v1.cri".containerd.runtimes.nvidia]
129:          BinaryName = "/usr/bin/nvidia-container-runtime"
167:            SystemdCgroup = true
```

安全校验：`systemd_cgroup` 在**备份文件里本来就是 `false`**（第 73 行），drop-in 只是复刻原值，**未发生 cgroup driver 漂移**；`runtimes.runc.options.SystemdCgroup` 仍为 `true`，与 kubelet `cgroup-driver=systemd` 对齐。

重启 containerd 后：

| 检查 | 结果 |
|---|---|
| `systemctl is-active containerd` | `active` |
| `crictl ps` | alloy / kube-proxy / node-exporter / nodelocaldns 等**全部仍 Running**（零中断） |
| `docker ps -q \| wc -l` | `13`（与 A1 一致） |
| `crictl info \| grep -c nvidia` | `3`（≥1 达标） |

**D 重启（19:22:31）**

```text
s2s-split-s2s-pipeline-1|Up 12 days
s2s-split-s2s-console-1|Up 12 days (healthy)
→ docker stop -t 20 ...
docker-containers=11
下达前 model_instances：qwen3-vl-reranker-2b RUNNING / qwen3-32b RUNNING / Qwen3-8B RUNNING / qwen3-vl-embedding-2b RUNNING
```

**E 验收（19:23:28 开机 → 19:31）**

```text
boot=2026-12-09 19:23:28
loaded=595.112.07
disk=595.112.07
0, GPU-0ca1dd48-d2fe-d6bd-6e04-455b56eb7794, NVIDIA GeForce RTX 4090, 595.112.07, 24564 MiB, 4261 MiB, 19822 MiB
1, GPU-cdb5ab93-9b23-72bd-68a2-95ab48ea3826, NVIDIA GeForce RTX 4090, 595.112.07, 24564 MiB, 18 MiB, 24066 MiB
CUDA Version: 13.2
```

E3 真跑（本机镜像，不拉网）：

```text
CUDA: True NVIDIA GeForce RTX 4090
mem: (20374552576, 25252724736)
```

E4/E5：

| 检查 | 结果 |
|---|---|
| 自动回来的容器 | `gpustack`(healthy) / `gpustack-worker` / `kev-server`(healthy) / `kev-playground`(healthy) / `pp-ocrv6`(healthy) / `paddle-nginx`(healthy) / `portainer_agent` |
| 手工 start | `s2s-split-s2s-pipeline-1` Up、`s2s-split-s2s-console-1` Up (healthy) |
| 容器总数 | 回到 `13` |
| pipeline 日志 | Diarization ready / ASR warmed up `1.651s` / LLM warmed up `0.861s`（HTTP 200 打到 `192.168.40.30/v1-openai`）/ VoxCPM TTS 加载到 `cuda bfloat16` |
| GPUStack | `http=200`；`model_instances` 恢复 3 个 RUNNING（reranker 未恢复，见 §10.6.2） |

E6：

```text
node/node-192-168-40-30 uncordoned
node-192-168-40-30   Ready   worker   19d   v1.28.8
kube-system/calico-node-cgmzd|Running|2
kube-system/haproxy-node-192-168-40-30|Running|2
kube-system/kube-proxy-pg9mf|Running|1
kube-system/nodelocaldns-ksbhd|Running|1
kubesphere-monitoring-system/node-exporter-29d8z|Running|2
logging/alloy-6wjd4|Running|1
（另 2 个 Completed Job）
```

**重启后稳定态显存（19:32）**

| GPU | used / total | **空闲** | 占用 |
|---|---|---|---|
| 40.30 GPU0 `GPU-0ca1dd48…` | 14157 / 24564 | **9927 MiB** | embedding 9890 + kev 4214（**reranker 已不在**） |
| 40.30 GPU1 `GPU-cdb5ab93…` | 11225 / 24564 | **12858 MiB** | `s2s-split-s2s-pipeline-1` 11202 |

> 对比重启前（GPU0 剩 812 MiB、GPU1 剩 10690 MiB）：GPU0 多腾出 9.1 GB，但这是 **reranker 实例丢失**的副产物，**不能当作计划内收益**；若重新部署 reranker，GPU0 会回到 ~1.3 GB 空闲。

**K8s 侧最终状态**

```text
RuntimeClass: nvidia → handler=nvidia（与新 CRI runtime 名对齐，Pod 可用 runtimeClassName: nvidia）
node-192-168-40-30 allocatable nvidia.com/gpu: 空（符合预期：device plugin 属阶段 2）
```

→ 结论：**阶段 1 目标全部达成**——40.30 的 NVML mismatch 消除、CRI 侧 nvidia runtime 就位、K8s 系统 Pod 零中断、S2S 已恢复。（上表的「allocatable 为空」是阶段 1 当时的快照；**阶段 2 已于同日 11:35 完成，allocatable 变为 1**，见 §10.7。）

### 10.7 阶段 2 执行与实测记录（device plugin，2026-12-09 已完成）

> 目标：40.30 的 GPU 进入 K8s 账本，但**只报 GPU1**。GPU0 仍有 Docker 负载且随 GPUStack 实例起落浮动，报进去就是超卖。
> 交付物：`deploy/k8s/device-plugin/daemonset-4030.yaml`（与 137 那套同版本、同参数，只换了 `nodeSelector` 与 UUID 白名单）。
> 采用「双 DS」而不是改 137 那套：137 的 DS 被 hostname + 单 UUID 钉死，放开会让 137 GPU0（剩 1636 MiB）变成可调度，也会与已记账的 `strata-qwen4` 双重记账。

#### 10.7.1 执行命令（11:32–11:35，一次通过）

`[K8s]` 在 110.167（`tianque`）执行；镜像预热在 40.30（`wan`）执行。

```bash
# 1) 40.30 预热镜像（本机无缓存；nvcr.io 可达）
sudo crictl pull nvcr.io/nvidia/k8s-device-plugin:v0.17.0   # → 188MB，与 137 同版本

# 2) [K8s] 部署前基线
kubectl get node node-192-168-40-30 -o jsonpath='{.status.allocatable.nvidia\.com/gpu}'   # → 空

# 3) [K8s] apply（137 那套一个字不动，两台节点各一个 plugin，不抢 socket）
kubectl apply -f deploy/k8s/device-plugin/daemonset-4030.yaml
kubectl -n kube-system rollout status ds/nvidia-device-plugin-daemonset-4030 --timeout=150s
# → daemon set "nvidia-device-plugin-daemonset-4030" successfully rolled out

# 4) 回滚（一句话）
kubectl delete -f deploy/k8s/device-plugin/daemonset-4030.yaml   # 或 ./apply.sh rollback-4030
```

部署前已逐项比对过 137 那套：`args`（`nvml` / `envvar` / `uuid`）、`env`（`NVIDIA_VISIBLE_DEVICES` + `NVIDIA_DRIVER_CAPABILITIES`）、`runtimeClassName: nvidia`、`priorityClassName: system-node-critical`、`tolerations` 全部一致，差异只有 `nodeSelector` 与 UUID。

#### 10.7.2 实测结果

| 检查 | 实测输出 |
|---|---|
| DS 状态 | `DESIRED 1 / READY 1 / AVAILABLE 1`；Pod `nvidia-device-plugin-daemonset-4030-chvhb` Running，`ATTEMPT 0`（零重启） |
| plugin 注册 | `Registered device plugin for 'nvidia.com/gpu' with Kubelet` |
| 40.30 allocatable | **`1`**（装前为空） |
| 137 allocatable | `1`（未变；`aihub/strata-qwen4` 仍 Running 23h，未受任何影响） |
| plugin 内可见设备 | `nvidia-smi -L` → 只有 `GPU-cdb5ab93-9b23-72bd-68a2-95ab48ea3826`（容器内重编号为 GPU 0） |
| 137 的 DS | `nvidia-device-plugin-daemonset-gpu1` 未重启 |

调度与隔离（起了个不依赖 HAMi 的整卡 Pod，验完即删）：

```text
Pod stage2-gpu-check → 1/1 Running on node-192-168-40-30（IP 10.233.66.168）
nvidia-smi -L        → GPU 0: NVIDIA GeForce RTX 4090 (UUID: GPU-cdb5ab93-…)
uuid / mem           → GPU-cdb5ab93-…, 24564 MiB, 11589 MiB
/dev/nvidia1         → 存在
/dev/nvidia0         → 不存在          ← 隔离成立的硬证据
libcudart.so.12.4.127 → 存在（CUDA 可用）
```

不超卖验证（同节点再申请 1 张卡）：

```text
stage2-gpu-oversell   0/1   Pending
Events: 0/13 nodes are available: 1 Insufficient nvidia.com/gpu,
        12 node(s) didn't match Pod's node affinity/selector.
```

→ 账本精确到 1，第二个 Pod 拿不到卡，**不会出现一张卡派给两个 Pod**。

#### 10.7.3 一个容易误判的细节：容器里 `NVIDIA_VISIBLE_DEVICES=void`

验收 Pod 里 `env | grep NVIDIA_` 看到的是 `NVIDIA_VISIBLE_DEVICES=void`，不是 UUID，很容易被误读成「注入失败」。实际链路是：

1. 镜像自带 `NVIDIA_VISIBLE_DEVICES=all`（`nvcr.io/nvidia/cuda` 的默认 ENV）；
2. device plugin 通过 `--device-list-strategy=envvar` 把 UUID **追加**到 OCI spec 的 env 列表末尾，后者覆盖前者（实测 OCI spec 里两条都在：`all` 在前、UUID 在后）；
3. `nvidia-container-toolkit 1.19.1` 完成设备注入后，会把容器内的 `NVIDIA_VISIBLE_DEVICES` 改写为 `void`，**防止二次注入**（DinD / 嵌套运行时的既定行为）。

所以判据不能看 env，要看 `/dev/nvidia*`：**`/dev/nvidia1` 有、`/dev/nvidia0` 没有**，才是「只注入了 GPU1」；`nvidia-smi -L` 给出 UUID 作为佐证。

#### 10.7.4 现状与下一步

- 集群 GPU 账本：**2 张**（137 GPU1 + 40.30 GPU1），**整卡语义**，`gpumem` / `gpucores` 尚不存在。
- 40.30 GPU0 仍未纳管。同日两次快照空闲从 9927 MiB 掉到 8131 MiB（GPUStack 拉起 `VLLM::EngineCore` 9944 MiB），**证明「某次快照空闲够」不是可靠判据**，只有「Docker 负载迁走」才是。
- 阶段 3（HAMi）装机前必须先退场原生 DS，否则两个 plugin 抢 `/var/lib/kubelet/device-plugins` 下同一个 socket，同一张卡会被上报两次：

```bash
kubectl -n kube-system scale ds/nvidia-device-plugin-daemonset-4030 --replicas=0
```

> 阶段 2 完成后，40.30 已能按**整卡语义**被调度；「0.1 张卡」要等 HAMi（阶段 3）。
