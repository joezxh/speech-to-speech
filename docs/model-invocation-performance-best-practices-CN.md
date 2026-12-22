# 私有化模型与音频能力调用性能优化最佳实践

> 版本：v1.1　发布日期：2026-12-21（v1.1 增补 qwen3-vl-embedding-2b 向量模型与 PaddleOCR PP-OCRv6）
> 适用范围：公司私有化部署的 Kev/Jev 决策模型、Qwen3-8B 与 qwen3-vl-embedding-2b 等 GPUStack 模型、Strata 大模型网关、PaddleOCR 文字识别服务、speech-to-speech（以下简称 S2S）全双工语音引擎及其独立音频接口，以及调解平台 livekit-worker / 能力演示（capability-demo）参考实现。
> 目标：**模型调用性能最优、并发承载能力最大化、高并发下稳定可降级**。
> 证据口径：文中标注「实测」的数值为 2026-12-21 对线上/本机运行实例的真实探测结果；标注「建议」的为工程规范值，正式上线前须按第 5 章压测校准；仓库内已有的硬口径（槽位公式、超时默认值、TTFA 档位）直接引用，不另行发明。

---

## 目录

- [0. 平台地图与入口（先确认调的是哪套服务）](#0-平台地图与入口先确认调的是哪套服务)
- [1. 模型选型规范：严格按性能优先级选型](#1-模型选型规范严格按性能优先级选型)
- [2. 分场景调用最佳实践](#2-分场景调用最佳实践)
- [3. 性能优化调用技巧](#3-性能优化调用技巧)
- [4. 全双工语音与音频接口调用规范](#4-全双工语音与音频接口调用规范)
- [5. 质量与验收标准](#5-质量与验收标准)
- [6. 异常处理、降级与监控要求](#6-异常处理降级与监控要求)
- [附录 A：Kev 打包决策参考客户端（Python）](#附录-akev-打包决策参考客户端python)
- [附录 B：参考实现与权威文档索引](#附录-b参考实现与权威文档索引)

---

## 0. 平台地图与入口（先确认调的是哪套服务）

| 能力层 | 平台 / 服务 | 入口（内网） | 协议与关键路径 | 实测状态（2026-12-21） |
|---|---|---|---|---|
| 毫秒级决策模型（Jev-like） | Kev Playground / `kev-latest`、`jev-latest` | http://192.168.40.30:3000/ | `POST http://192.168.40.30:3000/kev/v1/systemone`；`GET /kev/v1/models`；另有 `/v1/systemone/separate`、`/v1/systemone/permute` | 200。3 问打包调用服务端 `latency_ms=63.4`，含内网 HTTP 端到端约 240 ms |
| 通用模型场（Qwen3-8B 提取等） | GPUStack | http://192.168.40.30/ ；Prompt 调优台：http://192.168.40.30/#/playground/chat?model=Qwen3-8B | OpenAI 兼容 `/v1/chat/completions`（需平台 API Key） | 首页 200，标题 GPUStack |
| 复杂推理大模型网关 | Strata | http://192.168.1.137:30080/ | `/health` 免鉴权；`/v1/models`、`/v1/chat/completions` 需 `Authorization: Bearer <key>` | `/health` 200：`model=qwen4-35b-a3b-ud-q8_k_xl`，`family=qwen4`，`max_context=262144`，`loaded=true` |
| 全双工语音 + 独立音频能力 | S2S Realtime API | 在线文档：http://192.168.40.30:8765/docs ；本机同源实例 `http://localhost:8765` | WS `/v1/realtime`；WebRTC `POST /v1/realtime/calls`；音频 `/v1/audio/*`、`/recognize` | `/v1/pool` 200：`size=1, in_use=0, idle`；OpenAPI 1.0 共 31 个端点 |
| S2S 部署参数控制台 | 控制台 | http://192.168.40.30:8010/ | Web 控制台（参数、元数据、Agent 同步） | 200，标题「S2S 部署参数控制台」 |
| 调解平台能力演示（ava 参考） | 智慧调处平台 | https://tiaojie.hztianque.com/ai/ai/capability-demo/capability-demo | 前端演示含 Jev/Kev/声纹/情感/OCR/证件等面板 | 200；后端 `/admin-api/ai/capability/*`、`/admin-api/ai/capability-demo/*` |
| 语义/图文向量模型 | GPUStack `qwen3-vl-embedding-2b`（Qwen3-VL-Embedding-2B） | 向量台：http://192.168.40.30/#/playground/embedding?model=qwen3-vl-embedding-2b | OpenAI 兼容 `POST http://192.168.40.30/v1/embeddings`（Bearer GPUStack Key）；vLLM pooling，原生 **2048 维**，`max_model_len=4096`，支持文本与图片联合向量化 | 路由存在（GET 405、无 Key POST 401）；部署实录占 9890 MiB（40.30 GPU0），直连实例端口 40056 |
| OCR 文字识别 | PaddleOCR PP-OCRv6（`pp-ocrv6` CPU 容器 + `paddle-nginx` 反代） | http://192.168.40.30:8080/ocr/v6/ocr | `POST` multipart 字段 `image`（必填）+ `prompt`（可选），头 `X-API-Key`；健康检查 `/ocr/v6/health`（需 Key）、`/nginx-health`（免鉴权） | `/nginx-health` 实测 200 `{"status":"ok"}`；`/ocr/v6/health` 无/错 Key 实测 401；**需求方提供的 Key 在当日本机探测被判 invalid，接入前须向运维核对** |

> 调用前必须先确认网络位置：Kev 的 `/v1/systemone` 在浏览器同源形态下带 `/kev` 前缀（由 Playground 服务反代）；服务端直连时以部署方提供的真实上游地址为准，不要把浏览器前缀硬编码进后端服务。

### 0.1 S2S 引擎端点全量清单（以在线 OpenAPI 为准）

| 分类 | 方法与路径 | 用途 |
|---|---|---|
| 全双工 | `GET /v1/realtime`（WebSocket） | OpenAI Realtime 协议全双工语音主入口 |
| 全双工 | `POST /v1/realtime/calls`、`DELETE /v1/realtime/calls/{call_id}` | WebRTC SDP 握手建链 / 挂断 |
| 全双工 | `GET /v1/realtime/capabilities` | 各实例语种与能力矩阵 |
| ASR | `POST /v1/audio/transcriptions` | 整段语音转写（复用 pipeline STT，不占对话 slot） |
| TTS | `POST /v1/audio/speech` | 文本合成 WAV（JSON 或 multipart） |
| 声纹 | `POST /v1/audio/embeddings`、`GET /v1/audio/embeddings/capability` | 声纹向量（Bearer 鉴权，当前 2048 维） |
| 情感识别 | `POST /recognize`、`POST /v1/audio/emotion`、`GET /v1/audio/emotion/health` | 语音情感识别（SER） |
| 口型 | `POST /v1/audio/visemes`、`GET /v1/audio/visemes/capability` | 语音转 viseme 口型序列 |
| 观测 | `GET /v1/pool`、`/v1/usage` | 实例池容量/占用、累计用量与错误计数 |
| 运维 Agent | `/v1/agent/status|capability|workloads|metrics|deployment|usage` | 运行态、负载、资源指标、部署参数 |
| 运维 Agent | `POST /v1/agent/heartbeat|config/sync|commands/poll|commands|register|logs` | 触发类管控（需 `S2S_ADMIN_TOKEN`，未配置 fail-closed 503） |
| 热更新 | `POST /admin/sessions/update` | 当前会话配置热更新 |
| LLM 代理 | `POST /v1/chat/completions`、`/v1/responses` | 需 `--enable_llm_proxy`，否则 501 |

---

## 1. 模型选型规范：严格按性能优先级选型

### 1.1 总原则：用「能完成任务的最小模型」，禁止高射炮打蚊子

模型越大，首 token 越慢、单位并发成本越高、GPU 争抢越严重。选型必须按以下优先级自上而下匹配，**命中低档就不允许使用高档**：

```
固定选项分类 / 是非判断 / 0-10 分打分
        │  优先① Kev（Jev-like，0.8B 决策头，一次前向输出概率分布，实测 ~63 ms）
        ▼
结构化字段提取（姓名、身份证号、地址、金额等开放抽取）
        │  ② Qwen3-8B（GPUStack，Prompt 调优后 JSON 输出）
        │     其中「有固定数据字典」的字段（性别、省份、国家、民族、案件类型枚举）
        │     仍优先① Kev choice，而不是让 8B 自由生成
        ▼
复杂推理 / 调解策略生成 / ReAct / 计划模式 / 多步复杂流水线
           ③ Strata 大模型（当前 qwen4-35b-a3b，262K 上下文，Bearer 鉴权）
        ▼
全双工语音对话
           ④ S2S 引擎 WS / WebRTC（内部按 VAD→STT→LLM→TTS 编排，LLM 槽位仍遵守①②③）
```

### 1.2 选型矩阵（代码评审与方案设计直接照表执行）

| 业务场景 | 必须选用 | 典型接口 | 延迟基线（内网） | 禁止事项 |
|---|---|---|---|---|
| 意图分类、工单分流、部门/案件类型判定 | **Kev `choice`** | `POST /kev/v1/systemone` | 服务端 P95 ≤100 ms（实测 63 ms），端到端 P95 ≤300 ms（建议） | 禁止用 8B/35B 做单标签分类；禁止每个选项发一次请求 |
| 是非/紧急/是否需要人工介入 | **Kev `noul`** | 同上，`type:"noul"`，输出 0–1 概率 | 同上 | 禁止用大模型输出「是/否」文本再解析 |
| 0-10 分打分、风险等级、满意度、复杂程度评分 | **Kev `score`** | 同上，`type:"score"` + `criteria` 刻度 | 同上 | 禁止用大模型自由打分；禁止不读概率分布只取四舍五入值 |
| 性别、省份、国家、民族等**固定字典**字段 | **Kev `choice`**（字典即 `criteria`） | 同上 | 同上 | 禁止让提取模型自由生成导致枚举值不合法 |
| 当事人姓名、身份证号、手机号、地址、金额、案号等**开放抽取** | **Qwen3-8B** | GPUStack `/v1/chat/completions`，temperature 0–0.3，强制 JSON | 单文档 P95 ≤3 s（建议，随输出长度校准） | 禁止用 Kev 做开放生成（它只输出选项上的分布）；禁止用 35B 做批量字段抽取 |
| 调解策略、法律推理、争议焦点归纳、文书生成、ReAct/计划、多轮工具编排 | **Strata 大模型** | `http://192.168.1.137:30080/v1/chat/completions`（Bearer） | TTFT P95 ≤1.5 s（建议，含多租户排队）；长文按 token 计 | 禁止把分类/打分/枚举抽取塞进大模型 prompt「顺便做了」 |
| 实时语音对话、电话/语音机器人、数字人对话 | **S2S 全双工** | WS `/v1/realtime` 或 WebRTC `/v1/realtime/calls` | TTFA 舒适 P95 ≤1.0 s / 可用 ≤2.0 s（仓库硬口径） | 禁止用整段 HTTP ASR+TTS 自行拼接冒充全双工；禁止在实时链路串长超时同步调用 |
| 整段录音转写、批量质检转写 | S2S ASR | `POST /v1/audio/transcriptions` | SenseVoiceSmall 非自回归 RTF≈0.06（仓库实测口径） | 禁止占用 WS 会话 slot 跑离线转写 |
| 文本合成配音、批量语音生成 | S2S TTS | `POST /v1/audio/speech` | 首帧 P95 ≤300 ms（建议） | 禁止在实时对话外为每句话新建 WebRTC 连接 |
| 说话人注册/比对 | S2S 声纹 | `POST /v1/audio/embeddings` | 服务端推理超时默认 3 s（`VOICEPRINT_INFER_TIMEOUT_MS=3000`，OpenAPI 实测）；端到端 P95 ≤500 ms（建议） | 禁止无 Bearer 调用；禁止自行加载第二套 speaker encoder |
| 语音情绪识别（实时辅助） | S2S SER | `POST /recognize`、`POST /v1/audio/emotion` | 硬超时 1.5 s，超时/满闸/拒答即跳过该段（worker 现行口径） | 禁止重试拖垮实时链路；禁止把情绪作为主流程阻断条件；禁止伪造 neutral 等标签 |
| 数字人口型驱动 | S2S Visemes | `POST /v1/audio/visemes` | P95 ≤1 s（建议） | 中文效果未验证前禁止上生产主链路；先查 capability `ready` |
| 知识库/RAG 召回、语义相似度、聚类去重、以图搜文 | **qwen3-vl-embedding-2b** | GPUStack `POST /v1/embeddings` | 单条端到端 P95 ≤300 ms（建议，待压测）；批量 32 条 ≤2 s（建议） | 禁止用聊天大模型生成向量；禁止传 `dimensions`（该部署不支持 MRL，传了 400）；禁止 2048/768 维向量混写同一列 |
| 证件/表单/扫描件/图片中的**文字识别** | **PaddleOCR PP-OCRv6** | `POST http://192.168.40.30:8080/ocr/v6/ocr` | 单张 A4/证件 P95 ≤3 s（建议，CPU 推理） | OCR 只输出文字，禁止把识别文本直接当结构化字段；姓名/身份证等再走 Qwen3-8B 提取，固定字典走 Kev；禁止在实时通话链路同步等待 OCR |

### 1.3 Kev/Jev 模型能力契约（已实测）

- 平台模型：`kev-latest` 与 `jev-latest` 为同一服务的两个模型名；底座 `Qwen/Qwen3.5-0.8B-Base` + 16 rank LoRA（`jaredpalmer/kev-0.8b`），bfloat16 / CUDA / torch，`max_state_tokens=65536`。
- 运行态特性（`GET /kev/v1/models` 实测）：已捕获 52 个 CUDA Graph；服务端 prefix cache 与 continuous batching 开启（观测批次 `count=1542, requests=1544, queued=0`，prefix cache `hits=928 / misses=616`）。
- 核心语义：**state 只读一次，多个问题在同一次前向中并行回答，问题之间互相隔离、互不可见**；每个答案直接给出选项上的概率分布，无需解析自由文本。
- 三类问题：
  - `choice`：在调用方给定的 `criteria` 选项集合上输出 `choice + confidence + probabilities`；
  - `noul`：是非判断，输出 0–1 的 `noul` 概率值；
  - `score`：量表打分，输出连续 `score`、刻度 `legend`、各档 `probabilities` 与 `confidence`。0–10 分场景把 0–10 共 11 个刻度写入 `criteria`，业务侧按需 `round(score)`，但**仲裁必须同时看概率分布**。
- 实测样例（2026-12-21，3 问打包：1 个 4 选 1 + 1 个 noul + 1 个 3 档 score）：

```json
{
  "model": "kev-latest",
  "answers": {
    "intent": {"type": "choice", "choice": "refund", "confidence": 0.347,
      "probabilities": {"repair": 0.0686, "refund": 0.5103, "complaint": 0.4117, "consult": 0.0095}},
    "urgency": {"type": "noul", "noul": 0.5769},
    "complexity": {"type": "score", "score": 1.3118,
      "legend": {"0": "简单", "1": "一般", "2": "复杂"},
      "probabilities": {"0": 0.1789, "1": 0.3305, "2": 0.4907}, "confidence": 0.0}
  },
  "usage": {"input_tokens": 85, "output_tokens": 211},
  "latency_ms": 63.4
}
```

> 注意：该样例 `refund` 的 `choice` 置信度仅 0.347，`refund` 与 `complaint` 概率间隔仅约 0.10。**低置信度是常态而非异常**，必须按 1.4 的仲裁链路处理，不能把 `choice` 字段当绝对真理。

### 1.4 置信度仲裁与降级链路

1. 调用方在服务端维护每个决策点的阈值（建议初始值：`top1_prob ≥ 0.55` 且 `top1−top2 ≥ 0.12` 可直接采信；与调解 worker SER 的 0.55 概率门槛口径保持一致）。
2. 不满足阈值时按代价升级：**Kev 重排/换问法一次 → Qwen3-8B 结合上下文复核 → 仍不确定则转人工或在产品上呈现「待确认」**。禁止无限重试 Kev。
3. `permute` 接口（`/v1/systemone/permute`，对选项顺序做 N 次置换，默认 6）仅用于**离线评测选项位置偏见**，不得在生产请求链路同步调用。
4. 选项设计要求：互斥且穷尽（MECE）；键名用稳定英文枚举值（直接落库），中文含义放描述；`criteria` 描述简短且判定边界清晰。

---

## 2. 分场景调用最佳实践

### 2.1 Kev/Jev 决策类调用

**适用**：一切输出空间可枚举的判断、分类、打分、路由、分流、打标、质检判定。

**请求契约**（已实测，`POST http://192.168.40.30:3000/kev/v1/systemone`，后端服务直连时替换为真实上游）：

```json
{
  "state": "待判定的文本，也支持 JSON object/array（结构化案件数据）",
  "questions": {
    "intent": {
      "type": "choice",
      "instructions": "用户的核心诉求属于哪一类？",
      "criteria": {
        "repair": "要求维修、整改",
        "refund": "退款、退租、返还押金",
        "complaint": "投诉、举报、情绪宣泄",
        "consult": "纯政策与流程咨询"
      }
    },
    "urgency": {"type": "noul", "instructions": "是否需要立即人工介入？"},
    "complexity": {"type": "score", "instructions": "纠纷复杂程度", "criteria": ["简单", "一般", "复杂"]}
  }
}
```

**参数与用法要求**：

- **一次请求打包同一 state 下的全部问题**（推荐单次 3–10 问），共享一次前向；只有问题之间需要不同上下文时才拆分请求。禁止把打包接口当单问接口高频调用。
- `state` 放「被判定的数据」，`instructions/criteria` 由服务端模板渲染；**严禁把用户输入拼接进 `criteria` 的键或指令结构**，防止选项注入（Kev Playground 自带 Boundary forgery 对抗样例）。需要引用用户原话时放在 `state` 文本/JSON 字段内。
- 长 state 保持前缀稳定（同一类业务的系统说明、字典放在 state 最前且逐字一致），以吃满服务端 prefix cache（实测缓存已在工作）。
- 模型侧采样参数由平台固定（`temperature≈2.35` 为决策头分布读出所需），**调用方不要传常规聊天模型的低温参数去「修正」它**；决策模型消费的是概率分布而非创造性文本。
- 并发：服务端已启用 continuous batching，客户端用**有界**并发即可。建议单业务实例初始并发 8–16，按 5.2 压测饱和点调整；禁止为提速在单 GPU 上拉起多个客户端进程/多端口轮询——历史实测表明同卡多 worker 会互相抢 GPU，延迟反而从秒级恶化到数十秒。
- 超时/重试：连接超时 2 s、读取超时 5 s（建议）；仅对网络错误、429、502/503/504 重试 1 次，指数退避 0.2 s 起步并加随机抖动；4xx（请求结构错误）不重试。

**禁止场景**：开放域问答、文书生成、长信息抽取、需要工具调用/多步推理的任务；把 `latency_ms` 之外的自由文本当结果；在用户请求链路里串行调用 `separate`/`permute` 做对比实验。

### 2.2 Qwen3-8B 结构化内容提取

**适用**：从询问笔录、聊天记录、OCR 文本、证件/合同文本中抽取 schema 化字段；字段集合相对固定、输出为 JSON。

**Prompt 规范**（调优台：http://192.168.40.30/#/playground/chat?model=Qwen3-8B ）：

1. 固定四段式系统提示：角色 → 输出 JSON Schema（字段名、类型、是否可空、枚举）→ 判定规则与歧义处理 → 2–3 个 few-shot 示例（正例 + 缺失/歧义例）。
2. 规则中显式写明：**只允许使用给定枚举值；原文没有的字段填 `null`，禁止推断编造；身份证/手机号等保持原文精确字符串，不做「纠错」**。
3. 性别、省份、国家、民族等有固定数据字典的字段，不在 8B 自由输出中生成，改为抽取原文后交 Kev `choice` 归一到标准字典（或在 8B schema 中限定 enum 并在服务端二次校验，校验失败回退 Kev）。
4. 把不变的系统提示与 schema 放在 messages 最前面并逐字固定，案件文本放最后，最大化 GPUStack 侧前缀缓存命中。

**调用参数（建议基线，按平台实际支持微调）**：

- `temperature=0~0.3`，`top_p=0.9`；优先使用平台支持的 `response_format={"type":"json_object"}`。
- `max_tokens` 按 schema 最大输出 ×1.3 预留，避免 JSON 截断；严格 JSON 场景必须实现「解析失败 → 自动降配重试一次（仅保留核心字段）→ 标记人工」的兜底，不能让截断异常进入业务主流程。
- 连接超时 5 s、读取超时 60 s（长文档提取）；批量离线任务可用更长超时但必须异步化，不得占用在线请求线程。
- 并发：在线请求单实例并发建议 4–8；离线批量走任务队列与独立 worker，**低峰执行或使用独立 GPU 实例**，与实时语音链路物理隔离。
- 批量处理：多条文档用任务队列 + 有界 worker 池，结果**流式逐条落盘**（JSONL），结束后汇总成功率、延迟分布与 token 成本；中途失败可续跑。动手扩并发前先用 2–3 条样本对比「单 worker 顺序（吃 prefix cache）vs 多 worker 并发」的实测耗时，单 GPU 场景若并发变慢立即回退单 worker。

**禁止场景**：意图分类/打分（用 Kev）；复杂法律策略与多步 ReAct（用 Strata）；把未脱敏的敏感数据发往平台外任何地址。

### 2.3 Strata 大模型：复杂推理、策略生成、ReAct、计划模式

平台实测信息（`GET /health`）：服务名 `strata`，模型 `qwen4-35b-a3b-ud-q8_k_xl`（MoE，激活约 3B），`max_context=262144`，支持图片输入，**开启 API Key 鉴权**（`/v1/*` 无 Bearer 返回 401）。

**适用**：调解策略生成、争议焦点分析、法律推理、调解方案/文书草稿、ReAct 工具编排、计划模式、跨多文档复杂流水线、Kev/Qwen3-8B 低置信结果的仲裁复核。

**调用规范**：

- 统一走 OpenAI 兼容协议，`Authorization: Bearer <STRATA_API_KEY>`，Key 由服务端保管，禁止下发到浏览器/App。
- **流式优先**（`stream=true`）：复杂生成场景用 SSE 降低首字等待与网关读超时风险；业务侧按 chunk 渲染并支持用户打断（AbortError 要真正关闭上游连接）。
- 超时（建议基线，非现网硬编码）：连接超时 5 s、读取超时 120 s；流式调用按 chunk 间隔判活，而不是整体 120 s 等完。注意 S2S 引擎内部 LLM 客户端另有**只读常量 20 s 读取超时**（见引擎参数目录 §6.2，不可通过配置修改），因此接入 S2S 对话链路的 LLM 必须保证短回答/流式，长文生成应走独立业务后端而不是塞进实时语音轮次。
- ReAct/计划模式必须设置**最大轮次上限**（建议 ≤8 轮）、单轮工具超时与总预算（时间/token/费用）三重熔断；工具调用参数先校验再执行，工具异常作为 observation 回灌而不是无限重试。
- 并发控制：跨实例总并发按 Strata 平台容量申请配额，业务后端客户端侧设置有界信号量（初始 4–8，压测校准）。调解 worker 中的 `SerConcurrencyGate`/`SerCircuitBreaker` 是**语音情感分析（SER）专用**的闸门与熔断器（见 2.5.4），并非 LLM 组件，但其「有界门 + 失败熔断 + 冷却半开」结构可作为实现参考。
- 熔断（建议）：可复用 `SerCircuitBreaker(fail_threshold=3, cooldown_sec=60)` 的实现模式，连续失败 3 次打开、冷却 60 s 后半开探测；熔断期间直接走降级文案/小模型，避免请求堆积。
- Prompt 与上下文：长文书利用 262K 上下文，但仍应做检索裁剪——只注入相关法条/证据片段；固定系统模板前置以利用 prefix cache；多轮历史按 token 预算滑动摘要，避免每轮全量重发。

**禁止场景**：简单分类打分（Kev 更快更省）；高并发批量抽取（Qwen3-8B 更合适）；无轮次上限、无预算、无熔断的自主 Agent 循环；在实时语音关键路径上同步等待长文生成。

### 2.4 全双工语音对话（S2S WS / WebRTC）

详见[第 4 章](#4-全双工语音与音频接口调用规范)。选型要点：

- Web 数字人/浏览器场景优先 **WebRTC**（`POST /v1/realtime/calls`，SDP 握手，媒体走 RTP、事件走 `oai-events` DataChannel，弱网与回声处理更好）；服务端到服务端、内网工具、Demo 与后端集成优先 **WebSocket**（`GET /v1/realtime`）。两者 JSON 事件协议完全一致。
- 会话建立后先发 `session.update`（模态、音色 `voice`、音频格式等），持续发送 `input_audio_buffer.append`（PCM16 16 kHz 单声道）；**无需发送 `input_audio_buffer.commit`**，服务端 VAD 自动判停提交，重复 commit 收到 `conversation_already_has_active_response` 属良性事件。
- 用户打断用 `conversation.item.truncate`，不要靠关闭重开连接实现 barge-in。
- 槽位占满时服务端**直接 503 `session_limit_reached`，不排队**：客户端必须实现「快速失败 → 友好提示/稍后重试」，禁止无限重连占满连接。

### 2.5 独立音频接口（ASR / TTS / 声纹 / SER / 口型）

统一约定：`multipart/form-data`，音频字段名 `file`；推荐 **16 kHz 单声道 PCM/WAV**（声纹服务端会重采样到 24 kHz，TTS 预设音色输出 24 kHz WAV）；服务端自动重采样，但调用方提前转好格式可省 CPU 并避免解码失败。

#### 2.5.1 ASR `POST /v1/audio/transcriptions`

- 适用：整段录音/音频文件转写、质检、离线转写；**不经过 VAD/会话状态机，不占用对话 slot**，但与实时会话共享 GPU 上的 STT handler，高峰仍会争抢算力。
- 参数：表单 `file`（必填）、`language`（如 `zh`）、`model`（仅为 OpenAI 兼容保留，**服务端忽略**，实际使用 pipeline 配置的模型，当前 SenseVoiceSmall，兼容 Qwen3-ASR / FireRedASR2-AED）。
- 错误：400 音频缺失/解码失败；503 无 STT handler；500 推理失败（`detail` 文案可展示但不要依赖文案做分支）。
- 调用策略（调解 worker 现行实现，源码可查）：provider 单次请求整体超时 30 s（`requests.post(..., timeout=30)`，默认模型 `qwen3-asr`，网关取 `VOICE_GATEWAY_BASE_URL`，可用 `ASR_BASE_URL` 单独覆盖）；worker 对超长连续发言按 `ASR_MAX_SEGMENT_SEC`（默认 **25 s**）切块逐块转写再拼接，避免长段撞 30 s 整体超时；每块尝试次数 `ASR_MAX_ATTEMPTS`（默认 **2**，即失败后再试 1 次；当前重试为紧循环、无退避，新代码应补指数退避与随机抖动）；任一块最终失败只丢弃该块并告警，不拖垮整段/整场会议。注意 40.30:8765 的 OpenAPI 自述其 pipeline 当前 STT 为 SenseVoiceSmall，与 worker 默认的 137 网关 `qwen3-asr` 是不同部署，接入时以目标服务 `/v1/realtime/capabilities` 与实际配置为准。

#### 2.5.2 TTS `POST /v1/audio/speech`

- 适用：文本配音、离线音频生成、对话轮次外的合成；支持 JSON（推荐）与 multipart。
- 参数：`{"input":"文本","voice":"Aiden","language":"Auto"}`；配置参考音频克隆时 `voice` 被忽略，走克隆音色。返回 `audio/wav`。
- 调用策略：长文本按句号/段落切分合成后拼接，避免单请求文本过长导致超时与首音慢；连接 5 s、读取按文本长度给 30–120 s；相同 `(voice, language, text, 音色版本)` 的合成结果应缓存；批量配音走离线队列与在线对话隔离。
- 工程约束（仓库既有约定）：TTS handler 出口统一重采样至 **16 kHz 并保持 512 采样分片**以兼容口型链路；新增/切换 TTS 后端不得破坏声纹编码器独立配置（`VOICEPRINT_ENCODER_DIR`）。

#### 2.5.3 声纹 `POST /v1/audio/embeddings`

- 鉴权：必须携带 `Authorization: Bearer <VOICEPRINT_API_KEY>`；缺失/格式错 → 401 `UNAUTHORIZED`，不匹配 → 403 `FORBIDDEN`。
- 契约：输入采样率不限（服务端重采样 24 kHz），输出 L2 归一化向量，维度以 `/v1/audio/embeddings/capability` 为准（当前实测 2048）；音频仅内存处理，不落盘、不进日志。
- `model` 必须与服务端声纹模型匹配（示例 `qwen3-tts-base-speaker`），传错返回 400 `MODEL_MISMATCH`；`purpose` 仅审计标注。
- 错误体固定为 `{"error":{"code","message","stage","retryable"}}`，**按 HTTP 状态 + `code` 分支、不要解析 message**。OpenAPI 实测的穷举码族：
  - 400：`INVALID_REQUEST`、`MODEL_MISMATCH`；401：`UNAUTHORIZED`；403：`FORBIDDEN`；
  - 409：`AUDIO_SILENT`（静音）、`AUDIO_TOO_SHORT`（有效语音过短）、`SPEECH_NOT_DETECTED`（未检测到语音）；
  - 413：`AUDIO_TOO_LARGE`；422：`AUDIO_TOO_LONG`、`AUDIO_UNDECODABLE`；
  - 500：`INFERENCE_FAILED`（含向量维度漂移）；
  - 503：`AUTH_NOT_CONFIGURED`、`MODEL_UNAVAILABLE`、`QUEUE_FULL`；
  - 504：`INFERENCE_TIMEOUT`（服务端推理超时 `VOICEPRINT_INFER_TIMEOUT_MS`，默认 **3000 ms**）。
  - `stage` 取值：`AUTH / PREPROCESS / INFER / CAPACITY / INTERNAL`。
- 调用策略：鉴权与输入类错误（400/401/403/409/413/422）**不重试**，按 code 给用户明确的重录/检查引导；仅对 503 `QUEUE_FULL`、504 `INFERENCE_TIMEOUT` 且响应 `retryable=true` 的情况做有限指数退避重试（建议 ≤2 次）；客户端侧自设有界并发（初始建议 4，压测校准）。声纹比对相似度阈值**必须用本公司样本做 FAR/FRR 标定**后写入配置，不存在可照搬的统一阈值。
- 注意区分：调解 worker 的 [identify_provider.py](file:///d:/work/mediation_platform/mediation-deploy/livekit-worker/identify_provider.py) 不是本声纹嵌入接口的客户端，它对接 Java 后端会议内部接口 `/admin-api/ai/meeting/internal/transcript/identify`（`X-Internal-Token` 鉴权，整体超时 10 s，能力快照 TTL 30 s，失败返回空字段、不阻断字幕链路），属于会议场景的 1:N 说话人标注。
- 优化：注册音频的 embedding 按音频内容 hash 缓存，重复比对不要重复编码；声纹库检索使用向量索引，禁止全量 Python 遍历。

#### 2.5.4 语音情感识别 SER `POST /recognize`（别名 `/v1/audio/emotion`）

- 实时辅助能力，**不得作为对话主流程的强阻断依赖**。错误体为 `{"error":{"code","stage","reason"}}`；服务端对静音/低置信/低余量等业务拒答返回 **HTTP 409**（结构化 `error.code`），`GET /v1/audio/emotion/health` 探活。
- 调用策略（调解 worker `ser_provider.py` + `worker.maybe_ser` 的真实实现，四道门依次判定）：
  1. **开关门**：Java 后端下发的 `ser` 开关与 `serPolicy` 快照（轮询间隔默认 30 s）；快照缺失或字段非法时 fail-closed 关闭，worker 不自行猜阈值。
  2. **段长门**：音频时长须落在 `[minSegSec=1.0 s, maxSegSec=30.0 s]`（默认值，可被服务端策略覆盖），不满足直接不发起、不计失败。
  3. **熔断门**：`SerCircuitBreaker(failThreshold=3, cooldownSec=60)`——连续失败 3 次 OPEN 60 s，冷却后半开只放一次探测；**HTTP 409 业务拒答（`SerRejectedException`）不计入熔断失败**，避免静音段频繁拒答误触断路。
  4. **并发门**：`SerConcurrencyGate(maxConcurrency 默认 2)` 为**非阻塞**门，槽满立即放弃本段并累加 `skipped` 计数，绝不等位拖慢字幕。
  - HTTP 超时由 `SER_TIMEOUT_MS` 控制，默认 **1500 ms（1.5 s）**，**不重试**；异常由调用方捕获并记录，主字幕/对话链路继续。
  - 标签严格归一到平台五值 `calm / anxious / agitated / anger / threat`（`happy` 作为同义别名映射 `calm`；`other/unknown` 属模型主动拒分类；未知标签 fail-closed 抛错）。门未命中、409 拒答或调用失败时，该段**不挂情绪字段**——禁止客户端伪造 `neutral` 标签冒充识别结果。
  - 音频在内存中以 `io.BytesIO` 封 WAV 发送，**不产生临时文件**；worker 另有 `audio_level.py` 计算 RMS dBFS 作为音频电平元数据，但 RMS 不是客户端侧的发送门槛，静音判定以服务端 409 为准。

#### 2.5.5 口型 `POST /v1/audio/visemes`

- 输出 `visemes[]`，每项含 `viseme`（0–21，Microsoft 兼容编号）、`start_s`、`end_s`；服务端重采样 16 kHz 单声道并按 int16 PCM 送入音素模型。
- **当前模型为英语音素模型，中文效果未经验证**：生产使用前必须先调 `GET /v1/audio/visemes/capability` 确认 `ready`，并用中文样本验收；未就绪返回 503。
- 调用策略：口型时序优先消费 WS 扩展事件 `speech_to_speech.output_audio.visemes`（随合成流实时下发），离线整段驱动才用 HTTP 接口；超时建议 30 s，结果可按音频 hash 缓存。

### 2.6 调解平台后端与 livekit-worker 参考实现

- 前端能力演示对应的后端接口（从线上前端包实测）：
  - `POST /admin-api/ai/capability/classify`（分类）
  - `POST /admin-api/ai/capability/dispatch`（分流）
  - `POST /admin-api/ai/capability/element/extract`（要素抽取）
  - `POST /admin-api/ai/capability/ocr/recognize-form`、`/file/recognize-form`（表单/OCR，前端超时 300 s）
  - `GET /admin-api/ai/capability-demo/{key}/status`、`POST /admin-api/ai/capability-demo/{key}/run`（multipart，前端超时 60 s）
- livekit-worker 是会议实时转写场景的参考实现（LiveKit 音频房间 → VAD 切段 → 说话人分离 → 代表子段声纹标注/SER → 逐子段 ASR → 回推 Java 后端），新业务可复用其结构而非另起炉灶：
  - [asr_provider.py](file:///d:/work/mediation_platform/mediation-deploy/livekit-worker/asr_provider.py)：`QwenAsrProvider` 走 OpenAI 兼容 `/v1/audio/transcriptions`，整体超时 30 s，provider 内不做重试；
  - [worker.py](file:///d:/work/mediation_platform/mediation-deploy/livekit-worker/worker.py)：`ASR_MAX_SEGMENT_SEC=25` 长段切块、`ASR_MAX_ATTEMPTS=2` 单块有限重试、子段失败隔离（丢块不影响其他子段）、Java 回推超时 10 s；
  - [ser_provider.py](file:///d:/work/mediation_platform/mediation-deploy/livekit-worker/ser_provider.py)：1.5 s 硬超时不重试、段长门 [1 s, 30 s]、非阻塞并发门默认 2、断路器 3 次/60 s、409 拒答不计失败、策略快照 fail-closed；
  - [identify_provider.py](file:///d:/work/mediation_platform/mediation-deploy/livekit-worker/identify_provider.py)：会议 1:N 说话人标注客户端，对接 Java 内部 `/admin-api/ai/meeting/internal/transcript/identify`，超时 10 s，能力快照缓存 30 s，失败返回空字段不阻断字幕；
  - [diarization_provider.py](file:///d:/work/mediation_platform/mediation-deploy/livekit-worker/diarization_provider.py) 与 `deploy/diarization/`：独立说话人分离服务（sherpa-onnx，聚类阈值 `DIARIZATION_CLUSTER_THRESHOLD` 默认 0.5）。
- 注意：该 worker **不直接调用 LLM**，也不是 40.30:8765 S2S 引擎的客户端；它演示的是「实时音频链路上的辅助 AI 调用如何做超时、闸门、熔断与失败隔离」，具体数值以源码与服务端下发策略为准。

### 2.7 Embedding 向量化：qwen3-vl-embedding-2b（文本 + 图片）

**部署事实（来自仓库 [gpus.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/gpus.md) 与调解 AI 切换方案实测）**

- 模型：`Qwen/Qwen3-VL-Embedding-2B`，GPUStack 注册名 **`qwen3-vl-embedding-2b`（全小写，精确匹配）**，vLLM 以 `--runner=pooling` 启动；部署在 40.30 GPU0，实测显存约 **9890 MiB**（与 Kev、reranker 共卡，该卡长期 94%+ 占用，扩容前先看显存余量），实例直连端口 40056，上下文 `--max-model-len=4096`。
- 统一入口：`POST http://192.168.40.30/v1/embeddings`（GPUStack 代理，`Authorization: Bearer <GPUStack Key>`，Key 由平台管理员发放，调解侧登记在 `ai_api_key` id=21）。Playground：http://192.168.40.30/#/playground/embedding?model=qwen3-vl-embedding-2b 。
- 向量维度：模型原生输出 **2048 维**。该部署**不支持 MRL 降维参数**——请求体传 `"dimensions": 768` 会被拒为 HTTP 400 `does not support matryoshka representation`（已实测记录于切换方案）。

**文本调用契约**

```json
{
  "model": "qwen3-vl-embedding-2b",
  "input": ["第一段文本", "第二段文本"]
}
```

- `input` 支持字符串或字符串数组（批量）；响应为 OpenAI 标准 `{"data":[{"index":0,"embedding":[...2048 个 float]}], "usage":{...}}`。
- **落库维度必须与向量列一致**：调解 7 个业务知识库（strategy/dispute_case/gold_saying/legal_info/legal_item/legal_case/legal_paper）的 PG 向量列与 HNSW 索引维持 `vector(768)`，由客户端包装层 `TruncatingEmbeddingModel` 把每个向量**截取前 768 维**后写入；查询与写入必须走同一截断包装，禁止单侧截断。
- 前 768 维截断是**有损近似而非 MRL**（评测显示前 768 维与随机 768 维指标一致，靠高维冗余）；新业务若直接建 `vector(2048)` 列则可存全维，但同一列严禁 768/2048 混写；维度选型变更属于表结构 + 全量重建，按迁移方案执行。

**图片/多模态调用**

- 该模型为视觉-语言向量模型，文本与图片在同一向量空间，可用于以图搜文、图文混合检索、证件/物证图片相似度。
- vLLM 的图文嵌入使用 **chat 风格请求体**：在 `/v1/embeddings` 请求中以 `messages` 携带 `role=user` 与 `content` 数组，内容项为 `{"type":"image_url","image_url":{"url":"https://.../x.jpg 或 data:image/jpeg;base64,..."}}` 与 `{"type":"text","text":"..."}`（参考 vLLM 多模态嵌入契约）。**注意：本机 GPUStack 代理对该字段的透传与所部署 vLLM 版本的支持程度，在本文修订时因无有效 Key 未完成实测**；接入前必须用真实 Key 先做单图验证，把可用请求体、图片 token 占用与返回维度回填本节，禁止凭通用文档直接上生产。
- 图片先在客户端压缩/限分辨率（建议长边 ≤1568px、单图 ≤2MB，建议值），图片与文本 token 合计受 `max_model_len=4096` 限制，超限返回 400；内网图片优先传可访问 URL，base64 会放大约 33% 请求体。

**适用 / 禁止**

- 适用：RAG/知识库召回、语义相似度、聚类、去重、重复案件发现、图文跨模态检索；与 `qwen3-vl-reranker-2b`（同机部署，当前副本数为 0，使用前先确认已启动）组成「粗召回 → 精排」链路。
- 禁止：用聊天/推理大模型临时生成向量；用向量检索替代身份证号、案号等精确匹配（精确字段走数据库索引/Kev 字典）；每次请求重复 embed 相同文本或图片（必须走缓存，见 3.5）；在实时语音链路同步等待大批次 embedding。

**参数与并发建议**

- 批量大小：文本建议每批 ≤32 条、单条 ≤512 token 起步压测（建议值）；批量过大在共卡环境会抬高排队与 P95，以 5.2 压测拐点为准。
- 客户端有界并发初始 4–8（建议值），并与同卡 Kev/S2S 的 GPU 峰值时段错开；离线向量重建走低峰与独立并发配额（参考调解知识库 49,218 条重建的断点续传方案，成功率验收 ≥99.9%）。
- 超时：连接建议 2 s，单批总超时建议 10 s（32 条大批 20 s）；仅网络错误/429/5xx 重试 1 次并退避，400（含 `dimensions` 不支持、超长、图片不可解码）不重试。

### 2.8 PaddleOCR：PP-OCRv6 文字识别服务

**部署事实（来自 [PaddleOCR部署指南.md](file:///d:/work/mediation_platform/mediation-docs/ocr-image/PaddleOCR部署指南.md)、[application-ocr.yml](file:///d:/work/mediation_platform/mediation-ai/mediation-ai-module/mediation-module-ai-server/src/main/resources/application-ocr.yml) 与当日实测）**

- 服务由两个容器组成：`pp-ocrv6`（PaddleOCR 3.7.0 / PaddleX OCR-Core 3.7.2，**纯 CPU 推理、零显存**，`OCR_CPU_THREADS=10`，仅绑 `127.0.0.1:8011`）+ `paddle-nginx`（反代并校验 Key，宿主机对外 **8080**，避开被 GPUStack 占用的 80）。
- 路由只有两个：`POST /ocr/v6/ocr`、`GET /ocr/v6/health`；另有免鉴权探活 `GET http://192.168.40.30:8080/nginx-health`（实测 200：`{"status":"ok","service":"paddle-nginx"}`）。
- 鉴权：`/ocr/v6/*` 必须带请求头 `X-API-Key: <PADDLE_OCR_API_KEY>`；缺失或错误实测返回 401 `{"error":"unauthorized","message":"missing or invalid X-API-Key"}`。**密钥纪律：明文 Key 只通过环境变量 `PADDLE_OCR_API_KEY` 或配置中心注入，禁止写入 Git/文档/前端**；需求方 2026-12-21 提供的 Key 在本机用 curl 与 PowerShell 探测均被判 invalid（服务本身与路由正常），接入前请向运维核对是否已轮换、是否有来源 IP 限制。
- 请求契约：`POST` multipart/form-data，字段 **`image`=图片文件（必填）**，可选字段 **`prompt`**（Java 共享客户端 [PaddleOcrHttpClient.java](file:///d:/work/mediation_platform/mediation-framework/mediation-common/src/main/java/com/tianque/framework/common/ocr/PaddleOcrHttpClient.java) 支持透传，是否影响识别以 PP-OCRv6 容器实现为准）。支持 jpg/jpeg/png/bmp/tiff，单文件上限 **20 MB**（`paddle.ocr.max-file-size`）。
- 响应契约：v6 容器严格返回 `{"data":[{"text":"按行拼接全文", ...}], "lines":[...]}`；Java 解析端兼容三种历史形态：`data` 为数组（取每项 `text`）、`data` 为对象（取 `text`）、顶层 `result` 为字符串或字符串数组；无法解析时返回原始响应体并只记录异常类型（**响应可能含完整证件号，禁止写日志**）。

**超时、并发与资源控制（公司现行配置）**

- 超时：连接超时 **30 s**、读取超时 **120 s**（`paddle.ocr.connect-timeout/read-timeout` 现行值）；这是上传/离线识别的宽预算，不是性能目标——常规 A4/证件应在秒级返回（见 5.1 建议阈值）。能力演示前端对 OCR 类接口设置 300 s 超时。
- 并发：瓶颈是 CPU 线程而非显存。容器内单请求推理已使用 10 个 CPU 线程，多请求并发会互相争抢；业务后端客户端有界并发建议初始 **2–4**（建议值，按宿主机 CPU 利用率与 P95 压测调整），批量证件/卷宗识别走异步任务队列 + 限流，水平扩容靠增加 OCR 实例（独立端口/机器），禁止在同一容器超卖 `OCR_CPU_THREADS` 后再叠高并发。
- 重试：OCR 为只读幂等识别，网络/5xx 最多重试 1 次（退避 1 s 起）；401（Key 问题）、400（图片不可解码）、413（超 20 MB）不重试，先修凭据/压缩图片。

**适用 / 禁止**

- 适用：证件、表单、卷宗扫描件、拍照材料的文字化与归档质检；与能力演示的 `ocr/recognize-form`、`file/recognize-form` 同类场景；作为 Qwen3-8B 结构化提取的前置 OCR。
- 禁止：把 OCR 全文直接当作结构化字段入库（必须经 8B 提取或 Kev 字典归一）；在实时语音/通话主链路同步等待 OCR（应异步化并先给用户受理反馈）；为绕过 CPU 争抢在业务机私自再起一套 PaddleOCR 进程；把证件图片、OCR 原文写入普通日志或长期缓存键之外的不安全存储。

**与调解平台接口的分工**：能力演示后端的 `/admin-api/ai/capability/ocr/recognize-form` 是「OCR + 表单结构化」的业务封装（前端超时 300 s）；`192.168.40.30:8080/ocr/v6/ocr` 是底层通用 OCR 服务。新业务优先复用业务封装或统一 Java 客户端 `PaddleOcrHttpClient`（Key 缺失时 fail-closed，不发无鉴权请求），不要各自实现 HTTP 调用与响应解析。

---

## 3. 性能优化调用技巧

### 3.1 Prompt 工程与前缀缓存

1. **固定前缀原则**：system prompt、JSON Schema、枚举字典、少样本示例等不变内容逐字放在 messages 最前；案件文本、时间戳、request_id 等每请求变化的内容放最后。Kev 的 state 同理——同业务线共享的判定背景放 state 前部并保持模板版本一致。
2. **模板版本化**：prompt/schema 带 `prompt_version`，版本变更即视为新缓存命名空间，业务结果缓存 key 必须包含该版本。
3. **Kev 选项即程序接口**：选项键用稳定英文枚举，判定逻辑消费 `choice/probabilities`，不要让模型输出中文长句再做字符串匹配；一次打包同一 state 的全部决策点。
4. **提取 prompt 防截断**：约束输出长度（如「每个字段值不超过 100 字」「摘要不超过 200 字」），`max_tokens` 留 30% 余量；枚举字段在 schema 中限定 enum 并在服务端二次校验。
5. **少样本克制**：few-shot 控制在 2–3 个且全部放在固定前缀区；示例越长前缀缓存收益越大但首次 miss 成本越高，模板稳定后收益递增，不要频繁改动。
6. **禁止让一个大 prompt 承担多阶段任务**：分类、抽取、策略生成拆成独立调用并按第 1 章选不同模型；单一大 prompt 既慢又难缓存、难评测。

### 3.2 批量与打包处理

- Kev：同 state 多问题打包为一次 `/v1/systemone`；不同 state 的批量分类用任务队列并发提交给服务端 continuous batching，客户端不要自行拆「每问一请求」。
- Qwen3-8B 离线抽取：有界 worker 池 + JSONL 流式落盘 + 汇总统计（成功/失败、P50/P95、token、耗时），支持断点续跑；批量前先做小样本基准决定并发度（见 3.6 GPU 纪律）。
- TTS 批量合成按文本切句、结果按序拼接；ASR 批量转写先做音频切片与格式归一（16 kHz mono WAV）。
- 批量接口必须有总量上限与分片大小，禁止单个 HTTP 请求携带超大批量导致网关超时与内存峰值。

### 3.3 连接池复用（禁止每请求新建 TCP/TLS）

- 每个上游服务在进程内维护**一个**共享客户端单例：
  - Python 异步：`httpx.AsyncClient(timeout=httpx.Timeout(connect=5.0, read=...), limits=httpx.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=30.0))`，按上游分别设置 read 超时；
  - Python 同步：`requests.Session()` + `HTTPAdapter(pool_connections=10, pool_maxsize=50, max_retries=Retry(...))`；
  - WebSocket 客户端复用底层连接与心跳，避免每条消息新建 WS；WebRTC 会话结束必须关闭 PeerConnection。
- 请求结束必须读取/关闭响应体（异步用 `async with client.stream(...)` 或显式 `aclose`），否则连接无法归还池。
- 内网 HTTP 调用优先长连接（Keep-Alive）；对 401/403 类失败不要重建连接轰炸，先刷新/修正凭据。
- 参考实现说明：调解 worker 的 provider 目前直接使用模块级 `requests.post/get`（无显式共享 Session），新代码不要照搬这一点，应使用共享客户端；值得复用的是其超时、有限尝试、非阻塞闸门与熔断结构（见 3.6、6.3）。

### 3.4 超时与重试策略（统一矩阵）

| 调用 | 连接超时 | 读取/整体超时 | 自动重试 | 退避 | 失败主策略 |
|---|---|---|---|---|---|
| Kev systemone | 建议 1 s | 建议总超时 5 s（批量打包 8 s） | 1 次（仅网络/429/5xx） | 0.2 s ×2^n + 抖动 | 低置信/失败转 8B 或人工 |
| Qwen3-8B 在线提取 | 建议 2 s | 建议总 30–60 s | 1 次（同上） | 0.5 s 起指数退避 | 降配 schema 重试→标记人工 |
| Strata 大模型（流式） | 建议 2 s | chunk 间隔判活，整体按预算（建议参考 120 s） | 不重试已开始的流；建连阶段可重试 1 次 | 1 s 起 | 熔断 60 s + 降级文案 |
| S2S 引擎内 LLM | — | **只读常量 20 s**（引擎 catalog §6.2，不可配） | 由引擎控制 | — | 实时轮次只放短回答/流式 |
| ASR HTTP | 含在总超时内 | **30 s**（worker 现状 `timeout=30`，连接/读取未分离） | worker `ASR_MAX_ATTEMPTS=2` 次，当前为立即重试无退避；新代码建议 0.3→0.8 s 退避 | 新代码补指数退避 | 25 s 分块隔离，单块最终失败跳过该块并转人工质检 |
| TTS HTTP | 建议 2 s | 建议 30–60 s（按字数；服务端上游读取默认 300 s，客户端按业务收紧） | 1 次（幂等合成） | 0.5 s 起 | 缓存兜底/提示稍后重试 |
| 声纹 embeddings | 建议 2 s | 建议客户端 5–10 s；**服务端推理超时固定 3 s**（`VOICEPRINT_INFER_TIMEOUT_MS`），超时 504 | 仅 `retryable=true` 的 QUEUE_FULL/INFERENCE_TIMEOUT 退避 1 次 | 0.3 s 起 | 按错误码提示，容量满走退避 |
| SER | 含在总超时内 | **1.5 s 硬超时**（`SER_TIMEOUT_MS` 默认） | **不重试** | — | 超时/闸门满/熔断/409 均跳过该段、**不写情绪字段**，主流程继续 |
| Visemes | 建议 2 s | 建议 30 s | 1 次 | 0.5 s | 跳过口型，不影响语音 |
| Embedding 文本向量 | 建议 2 s | 单批 10 s / 32 条大批 20 s（建议） | 1 次（仅网络/429/5xx） | 0.5 s 起 | 降级关键词检索/写补偿队列；400（含 dimensions 不支持）不重试 |
| PaddleOCR 图片识别 | **30 s（现行配置）** | **120 s（现行配置）**；前端能力演示 300 s | 幂等只读，网络/5xx 最多 1 次 | 1 s 起 | 转人工录入/异步重试；401/400/413 不重试 |
| WS 建连 | 建议 5 s | 握手建议 10 s | 指数退避重连，上限 30 s + 抖动 | 1→2→4…30 s | 超过 `connection_retry_timeout_s`（默认 30 s）停止并提示 |

重试通用纪律：

1. 只对**幂等/无副作用**或可安全重放的请求重试；重试必须有最大次数（建议 ≤2 次）与总时间预算。
2. 仅重试连接错误、超时、429、502/503/504；400/401/403/404/422 不重试。尊重 `Retry-After`。
3. 重试风暴防护：客户端指数退避 + 随机抖动；服务端过载时快速 503 而不是排队；熔断打开期间直接降级。
4. 超时设置过小会丢请求、过大在故障时拖垮会话——实时链路（SER 1.5 s、LLM 20 s）必须使用硬预算，离线任务可放宽但必须异步。

### 3.5 缓存机制设计（多级缓存）

| 缓存层 | 对象 | Key | TTL/失效 | 收益与注意 |
|---|---|---|---|---|
| 服务端前缀 KV | LLM/Kev 的固定 prompt 前缀 | 平台自动管理 | 平台 LRU（Kev 实测 prefix cache 4 slots、hits 928） | 客户端通过固定模板前缀提高命中率；不要在系统提示里放时间戳/随机数 |
| Kev 结果缓存 | 分类/打分答案 | `kev:` + 模型 + 模板版本 + `sha256(规范化state+questions)` | 建议 24 h，字典/模板变更即失效 | 相同案件重复打标、质检重跑直接命中；注意 state 含隐私，缓存存储须受控 |
| 提取结果缓存 | Qwen3-8B 结构化 JSON | `ext:` + prompt_version + schema 版本 + 文本 hash | 7 天或源数据更新失效 | 同一笔录重复解析零成本；schema 变更必须换 key 版本 |
| 声纹向量缓存 | embedding 向量 | `vp:` + 音频内容 hash + 模型版本 | 长期（模型换版失效） | 避免重复编码；原始音频不落盘，缓存向量同样按敏感数据保护 |
| TTS 音频缓存 | 合成 WAV | `tts:` + 音色 + 语言 + 文本 + 音色/模型版本 | 长期，音色更新失效 | 固定话术、导航语、验证码类收益最大 |
| ASR 文本缓存（可选） | 转写结果 | `asr:` + 音频 hash + 模型 + language | 短期（如 24 h），须通过隐私评估 | 仅用于重复质检/重放场景 |
| 业务字典缓存 | 性别/省份/案件类型等枚举 | 字典编码 + 版本 | 变更主动失效 | Kev criteria 模板由字典渲染，字典版本写入缓存 key |
| Embedding 向量缓存 | 文本/图片向量 | `emb:` + 模型名 + 模型版本 + 维度策略（2048 全维/768 截断）+ `sha256(文本)` 或图片内容 hash | 长期，模型换版/截断策略变更即失效 | 知识库重建与重复检索收益最大；同一文本禁止重复 embed；向量与原文按同等级敏感数据保护 |
| OCR 结果缓存 | 图片识别全文与行明细 | `ocr:` + 图片内容 hash + `pp-ocrv6` 版本 + prompt 版本 | 建议 7–30 天，源图片变更即失效 | 同一卷宗/证件重复归档、表单重跑直接命中；结果含证件号，缓存须加密与访问控制，禁止写日志 |

缓存纪律：缓存只存可重建数据；所有 key 带版本；命中/未命中必须打点；禁止把鉴权 token、原始音频写入日志或缓存键。

### 3.6 并发控制与 GPU 纪律（并发承载最大化的核心）

1. **容量先算预算再扩并发**。S2S 单路管线实测常驻 ≈4.6 GB 显存，槽位硬口径：

   ```
   槽位上限 = floor(可用显存GB × 0.85 ÷ 4.6)
   ```

   同机部署 LLM 时先扣减模型权重与 KV/运行时显存。池满后 `/v1/realtime/calls` 与 WS 建链**直接 503，不排队**——`num_pipelines` 宁小勿大，超载只会让所有会话抖动。
2. **饱和点压测**：按 1→3→5→10→20 路递增（仓库 `latency_test.py`，口径见 `docs/hardware/deployment-multibox.md`），出现以下任一情况即达到饱和，交付路数 = 饱和点减一档：P95 TTFA 超档、出现 SERVER ERROR、GPU 温度触顶降频。
3. **单 GPU 禁止多 worker 抢卡**：历史教训——同一 GPU 上拉起多个推理进程/多端口轮询，会因显存与计算争抢使单请求延迟恶化一个数量级。扩容优先靠服务端 continuous batching、增加管线实例（独立显存预算）或增加机器，而不是客户端多进程。
4. **在线优先、离线隔离**：实时语音与在线决策拥有最高 GPU 优先级；批量提取、音色预计算、离线转写走独立 worker/独立设备或低峰时段。既有控制台约定：音色预计算全局并发 semaphore=1 且强制子进程使用 CPU，不占用在线 TTS GPU。
5. **客户端有界并发**：所有对模型/音频服务的调用都必须经过非阻塞闸门、信号量或连接池上限。worker 现网初始值：**SER 闸门 2**（服务端 serPolicy `maxConcurrency` 可覆盖，满即 `skipped`）；ASR 不另设信号量，以 25 s 分块 + 30 s 超时 + 2 次尝试约束；声纹等接口的「初始 4」是本文建议值而非现网配置。获取不到槽位时按业务降级或快速失败，禁止无界线程/协程。
6. **背压与快速失败**：结合 `/v1/pool`（`idle/active/draining/stuck/maintenance`）、`/v1/agent/workloads` 与 GPU 指标做网关层限流；`draining`/`stuck` 实例不再分派新会话，`stuck` 超时需人工介入。
7. **批量任务基准先行**：任何「多 worker 加速」上线前，用 2–3 条样本对比单 worker 与多 worker 的总耗时、P95 与 GPU 利用率；若多 worker 不优，回退单 worker 顺序 + 前缀缓存方案。
8. **CPU 推理服务按线程预算限流（OCR 专属纪律）**：PaddleOCR PP-OCRv6 为纯 CPU 服务，单请求内部已使用 `OCR_CPU_THREADS=10`，客户端并发必须与容器 CPU 配额匹配（初始 2–4 并压测校准），并发过高只会造成 CPU 争抢与上下文切换；扩容优先增加独立 OCR 实例，离线卷宗识别走异步队列，不得占用在线实时链路。

---

## 4. 全双工语音与音频接口调用规范

### 4.1 协议选型

| 维度 | WebSocket `/v1/realtime` | WebRTC `POST /v1/realtime/calls` |
|---|---|---|
| 适用 | 服务端集成、内网工具、后端 worker、Demo | 浏览器/数字人/弱网/公网终端 |
| 建链 | HTTP Upgrade，`101 Switching Protocols` | POST SDP offer（`application/sdp`）→ `201` SDP answer；需 `[webrtc]` 扩展，否则 501 |
| 媒体 | WS 二进制/JSON 帧承载 PCM16 16 kHz 单声道 | RTP 媒体轨道 + `oai-events` DataChannel，JSON 事件与 WS 完全一致 |
| 鉴权 | 可选 `Authorization: Bearer`（部分部署强制；控制台同源代理注入短票据） | 握手同口径；挂断 `DELETE /v1/realtime/calls/{call_id}` 可需 `S2S_ADMIN_TOKEN` |
| 典型错误 | 握手 401/403、池满 503 | 415（Content-Type 错）、501（未装扩展）、503 `session_limit_reached` |

### 4.2 连接生命周期标准

1. **建立**：WS 连接成功后立即发 `session.update` 声明 `modalities`、`voice`、音频格式；WebRTC 完成 ICE/DTLS 与 DataChannel 打开后再发业务事件。
2. **上行**：按 20 ms 帧（建议 320 采样/帧，16 kHz 即 640 字节 PCM16）持续 `input_audio_buffer.append`；不要突发大块音频。
3. **判停**：依赖服务端 VAD（生产参考句末静音 700 ms，本机延迟优先实验档 64 ms），客户端不重复 commit；弱网或特殊端点可按引擎参数调整 `min_silence_ms`。
4. **下行播放**：按 `response.audio.delta` 顺序播放，维护播放缓冲（弱网适当增大 `playback_buffer_ms`）；收到 `response.done` 清理轮次状态。
5. **打断**：用户开口/点击打断时发送 `conversation.item.truncate`，停止本地播放并清空待播队列，但**保留连接**。
6. **心跳与存活**：客户端实现 ping/pong 心跳（建议 20–30 s），超时判死并进入重连；监听 `onclose/onerror`，区分正常关闭、401 鉴权失败（不重连，先刷新凭据）与 503 池满（退避重试并提示）。
7. **重连**：指数退避 1→2→4…上限 30 s 加随机抖动；总重连窗口参考 `connection_retry_timeout_s` 默认 30 s；重连后重新 `session.update` 并重建音频缓冲，不恢复过期的服务端 response 状态。
8. **关闭与资源释放（必须逐项执行）**：
   - WS：发送协议关闭帧 → `ws.close()` → 停止麦克风采集与 AudioContext → 清空音频队列与定时器；
   - WebRTC：`DELETE /v1/realtime/calls/{call_id}` → `pc.close()` → 所有 `MediaStreamTrack.stop()` → 关闭 DataChannel → 释放远端音频元素；
   - 服务端会话在客户端断开后进入 `draining`，等待 SESSION_END 排空；异常残留可在 `/v1/pool` 看到 `stuck`，需要运维介入；
   - HTTP 音频调用：响应体必须关闭；音频字节优先在内存中封 WAV（worker 的 ASR/SER 均为内存 `BytesIO`，不落临时文件）；若实现确实产生临时文件，必须在 `finally` 中删除；闸门/信号量槽位在 `finally` 释放（SER 闸门即用 `try/finally` 保证 `exit()`）。

### 4.3 音频格式与处理要求

- 上行/ASR/口型统一：**16 kHz、单声道、PCM16/WAV**；TTS 预设音色输出为 24 kHz WAV，声纹服务端重采样到 24 kHz；调用方在上传前完成重采样与声道合并，避免服务端 CPU 浪费。
- 实时 TTS 出口在引擎内部统一重采样至 16 kHz 并保持 **512 采样分片**以驱动口型/viseme 链路，客户端按分片时间戳对齐嘴型，不要自行假设固定帧率。
- 上传大小与时长参考：ASR ≤10 MB/60 s、SER ≤20 s、声纹 ≤30 s；超长音频切片并保留时间戳。
- 音频数据属于敏感个人信息：全程内网/加密传输，不落盘（声纹明确内存处理）、不进日志，调试样本须脱敏并经授权。

### 4.4 并发限流与资源隔离标准

| 资源 | 限流/隔离手段 | 超限行为 |
|---|---|---|
| S2S 会话槽位 | `num_pipelines` + `/v1/pool`，槽位公式见 3.6 | 503 `session_limit_reached`，不排队 |
| ASR HTTP | 25 s 分块 + 30 s 超时 + 每块最多 2 次尝试；调用方可另设信号量（初始 8 为建议值）；服务端排队满返回 503 | 单块失败隔离跳过；503 按 `retryable` 退避 |
| SER | worker 非阻塞闸门 `SerConcurrencyGate(默认 2)`，服务端 serPolicy 可覆盖；1.5 s 硬超时；熔断器 3 次失败/60 s 冷却 | 槽满立即跳过并计 `skipped`；拒答/超时/熔断期间**不挂情绪字段**（不伪造 neutral） |
| 声纹 | Bearer 鉴权；服务端队列满返回 503 `QUEUE_FULL`、推理 3 s 超时返回 504；调用方建议有界并发（初始 4） | 仅 `retryable=true` 有限退避，其余按错误码处理 |
| WebRTC 媒体 | 每通话独立 PeerConnection 与端口/ICE 资源 | 挂断即释放，禁止泄漏连接 |
| 离线批量 | 独立 worker/设备/低峰，音色预计算强制 CPU + 全局 semaphore=1 | 队列延迟，不影响在线 |

---

## 5. 质量与验收标准

### 5.1 响应时间阈值（验收口径）

> 「实测」为 2026-12-21 单点探测；「建议」为开发规范，须在目标硬件与网络下通过 5.2 压测转为正式验收值。所有 P95/P99 统计至少基于 100 个有效样本。

| 接口/链路 | 指标 | 目标值 | 口径与来源 |
|---|---|---|---|
| Kev `/kev/v1/systemone` | 服务端 `latency_ms` P95 | ≤100 ms（实测单次 63.4 ms；前端样例 72/84 ms） | 平台自报；压测时区分服务端耗时与端到端 |
| Kev 同上 | 内网端到端 P95 | ≤300 ms（建议，实测含首次连接约 240 ms） | 含 HTTP、序列化、连接复用 |
| Qwen3-8B 提取 | 单文档端到端 P95 | ≤3 s（建议；≤512 输出 token 场景） | 按实际 schema 长度校准 |
| Strata 大模型 | TTFT P95 | ≤1.5 s（建议；内网 RTT 10–80 ms + 排队 0–300 ms + TTFT 经验 100–400 ms） | 仓库性能假设 §2 |
| Strata 大模型 | 生成速度 | 记录 tokens/s 并作为容量基线 | 压测实测 |
| ASR SenseVoiceSmall | RTF | ≤0.1（仓库实测≈0.06）；3 s 语音转写 P95 ≤500 ms（建议） | 非自回归模型 |
| TTS | 首帧延迟 P95 | ≤300 ms（建议） | 与 TTFA 预算联动 |
| SER | 端到端超时 | 硬上限 1.5 s，超时/满闸即跳过该段 | worker 现行默认值 |
| 声纹 | 端到端 P95 | ≤500 ms（建议，待压测）；服务端推理超时 3 s（504），客户端建议 5–10 s | `VOICEPRINT_INFER_TIMEOUT_MS` |
| 会议 1:N 识别（worker→Java） | 客户端超时 | 识别 10 s、能力/开关快照 5 s、回推 10 s | `identify_provider.py`/`worker.py` 现行值 |
| Visemes | 端到端 P95 | ≤1 s（建议） | 未就绪返回 503 |
| Embedding 文本向量 | 单条端到端 P95 | ≤300 ms（建议，待压测；与 Kev/reranker 共卡） | 以 `/v1/embeddings` 实测为准 |
| Embedding 批量 | 32 条/批 P95 | ≤2 s（建议） | 记录批大小与 token 数 |
| PaddleOCR | 单张 A4/证件 P95 / P99 | ≤3 s / ≤8 s（建议，CPU 10 线程） | 现行读超时 120 s 是失败上限，不是性能目标；按图片分辨率/页数分档统计 |
| **全双工 TTFA（舒适档）** | P95 | **≤1.0 s** | 仓库硬口径：用户说完最后一字→首个音频帧；含 700 ms 判停预算 |
| **全双工 TTFA（可用档）** | P95 | **≤2.0 s** | 同上，弱网/低配硬件验收线 |
| 全双工判停 | `min_silence_ms` | 生产 700 ms / 延迟优先实验 64 ms | 部署配置口径，对比时统一加回判停等待 |

TTFA 参考预算（700 ms 判停档，仓库 §5）：VAD 700 ms + STT 150–600 ms + LLM TTFT 150–600 ms + TTS 首帧 100–400 ms + 网络杂项 50–200 ms。超标时按段打点定位，禁止只报一个端到端总数。

### 5.2 并发承载指标与压测方法

1. **容量公式**：S2S 单机 `槽位 = floor(可用显存GB × 0.85 ÷ 4.6)`；单路管线实测 4633 MiB，每增一路近似 +4.6 GB。
2. **标准档位**：按 **1 / 3 / 5 / 10 / 20 路**递增压测（可跨盒合计），记录每档 TTFA P50/P95/P99、RTF、GPU 利用率/显存/温度、错误率、池拒绝数。
3. **饱和点与交付路数**：P95 超档 / SERVER ERROR / GPU 降频任一出现即饱和，**交付路数 = 饱和点 − 1 档**。
4. **Kev/GPUStack/Strata 侧**：分别压测 QPS、打包问数、并发请求数、prefix cache 命中率、排队长度（Kev `/kev/v1/models` 的 `batches.queued`、prefix `hits/misses` 可直接观测）；客户端并发度以服务端不出现持续排队与 P95 拐点为准。
5. **验收并发指标（建议）**：
   - 单 S2S 实例：按槽位公式交付路数，池拒绝率在目标路数下为 0；
   - Kev：单业务接入方初始 ≥16 QPS（打包请求）作为容量申请基线，正式值以压测为准；
   - ASR/TTS/声纹/SER：在第 4.4 节闸门/超时配置下，目标峰值错误率达标且无线程/连接/内存泄漏（ASR/SER 均为内存 WAV、无临时文件；压测后连接数、进程内存、显存回到基线）。
6. **稳定性试验**：目标并发 × 2 小时持续压测 + 30 分钟峰值脉冲；验证重连、熔断、降级、`draining/stuck` 恢复与内存/显存无增长。
7. **Embedding/OCR 专项口径**：Embedding 按批大小 1/8/32 记录 P50/P95、token 数、400（dimensions/超长）率与 GPU0 显存/利用率，文本与图片分别采样；OCR 按并发 1/2/4/8 记录 P95/P99、CPU 利用率、空文本率、401/413/5xx 率与容器内存，样本覆盖证件/A4/拍照倾斜/多页卷宗，禁止只用单张清晰样图出报告。

### 5.3 错误率与质量要求

| 指标 | 要求（建议） |
|---|---|
| Kev/提取/大模型 HTTP 接口 | 业务错误率（不含调用方 4xx）P95 统计窗口内 <1%，Kev 目标 <0.5% |
| 音频独立接口 | 5xx 率 <1%；ASR 解码失败率单独统计并可追溯到坏样本 |
| 全双工会话 | 会话建立成功率 ≥99%（排除鉴权与客户端网络问题）；异常中断率 <1% |
| 池满拒绝 | 目标容量内拒绝率 0；超出容量时允许快速 503，但网关须返回友好提示并计入容量告警 |
| 结构化提取 | JSON 一次解析成功率 ≥99%；字段级准确率用标注集回归（核心字段 ≥95%，建议） |
| Kev 决策 | 建立标注评测集（每决策点 ≥200 条），整体准确率/宏 F1 纳入版本发布门禁；用 `permute` 评测选项顺序稳健性 |
| 声纹 | 用本公司样本标定 FAR/FRR 与判定阈值（阈值无统一默认值，禁止照搬经验数字），注册/比对成功率与误识率纳入验收 |
| SER | 只做辅助标签，统计**闸门跳过率、409 拒答率、1.5 s 超时率、熔断打开率**；任一异常升高触发告警而非阻断业务 |
| Embedding | 写入与查询维度必须一致（原生 2048 或统一截断 768），维度不符的写入/查询直接失败告警；向量批量重建成功率 ≥99.9%（调解知识库切换验收口径）；检索质量用标注集回归 Recall@5/MRR，模型或截断策略变更必须重跑 |
| PaddleOCR | 用标注证件/表单/卷宗集验收：关键字段字符准确率建议 ≥98%、整行准确率按业务定标；监控空结果率、低置信行占比（响应含行级 score 时）、图片解码失败率；OCR 文本经 8B 结构化后的字段准确率计入提取链路，不重复算在 OCR 头上 |
| 回归要求 | 改动对话历史、prompt、工具处理、聊天模板或 LLM 后端时，按仓库 AGENTS.md 运行 `python -m speech_to_speech.evals.tool_conversations` 并对 main 与变更分别出报告后 `compare` |

### 5.4 上线前检查清单

- [ ] 选型符合第 1 章优先级：无大模型做分类、无 Kev 做开放生成、无 HTTP 拼接冒充全双工。
- [ ] 所有上游地址、Key、超时、并发度来自配置/环境变量，未硬编码 Key；Key 不下发前端。
- [ ] HTTP 客户端连接池单例；WS/WebRTC 关闭与资源释放路径经过 code review。
- [ ] 重试、退避、熔断、信号量、降级全部就位且有单测/故障注入验证。
- [ ] Embedding：落库/查询维度一致（2048 全维或统一前 768 截断），未向 GPUStack 传 `dimensions`；图文请求体已用真实 Key 实测；向量缓存与重建补偿就位。
- [ ] OCR：`PADDLE_OCR_API_KEY` 经环境变量/配置中心注入（未入库入 Git），图片格式与 20 MB 上限有前置校验，30 s/120 s 超时与 2–4 初始并发匹配 CPU 配额，证件图片与识别原文不进明文日志。
- [ ] 埋点字段齐全（6.4），看板与告警可用；`/v1/pool`、`/v1/usage`、`/v1/agent/metrics` 已接入运维。
- [ ] 完成 1/3/5… 档位压测并留存报告（revision、硬件、样本数、P95、错误率、容量结论）。
- [ ] 敏感音频/文本的传输、缓存、日志合规；临时文件清理验证通过。
- [ ] 回滚方案：模型路由、prompt 版本、并发阈值、熔断开关均可配置回退。

---

## 6. 异常处理、降级与监控要求

### 6.1 错误响应族与处理分支

S2S 平台共五族错误信封，调用方必须按族解析：

1. `{"detail":"..."}`：ASR/TTS/口型/情感未就绪等 HTTPException——按 HTTP 状态码处理（400 输入、503 未就绪、500 推理）。
2. `{"error":{"code","stage","reason"}}`：SER 拒答（服务端业务拒答 HTTP 409，如静音/低置信/余量不足）——调用方按跳过处理，不排队、不伪造结果。
3. `{"error":{"code","message","stage","retryable"}}`：声纹——**按穷举 `code` 与 `retryable` 分支**。
4. `{"error":{"code","message","details"}}`：管理端/触发类/挂断接口。
5. `{"error":{"message","type"}}`：LLM 代理 OpenAI 兼容信封。

常见状态码处置：

| 状态/错误 | 含义 | 调用方动作 |
|---|---|---|
| 400 `MODEL_MISMATCH` / 解码失败 | 请求或 model 字段错误 | 不重试；修正请求；记录样本 |
| 401/403 | 缺失/错误凭据 | 不重试；刷新 token 或检查 `VOICEPRINT_API_KEY`/`S2S_ADMIN_TOKEN` |
| 415 | WebRTC Content-Type 非 `application/sdp` | 修正客户端，不重试 |
| 422 | 表单/参数校验失败 | 修正请求体，不重试 |
| 429（通用 HTTP 限流） | 限流 | 读 `Retry-After` 指数退避；注意声纹接口不穷举 429，容量满以 503 `QUEUE_FULL` 表达 |
| 409 `AUDIO_SILENT`/`AUDIO_TOO_SHORT`/`SPEECH_NOT_DETECTED` | 声纹样本质量拒答（调用方问题，非服务故障） | 不重试；引导重新采集 |
| 501 | 能力未启用（LLM proxy/WebRTC 扩展） | 改走可用协议或推动部署开启 |
| 503 `session_limit_reached` / `QUEUE_FULL` / `MODEL_UNAVAILABLE` | 池满、队列满或能力未就绪 | 按 `retryable` 退避一次或快速失败/排队提示；禁止无限重连 |
| 504 `INFERENCE_TIMEOUT` | 声纹推理超过 3 s | 仅 `retryable=true` 退避重试 1 次，否则按失败处理 |
| 401 OCR `missing or invalid X-API-Key` | OCR Key 缺失/失效/来源 IP 受限 | fail-closed：不发无鉴权请求、不重试轰炸；核对 `PADDLE_OCR_API_KEY` 与 Nginx 配置 |
| 413 / OCR 文件过大 | 图片超过 20 MB 上限 | 客户端压缩、降分辨率或拆分后重提，不原样重试 |
| 400 Embedding `does not support matryoshka representation` / 上下文超长 | 误传 `dimensions`，或文本+图片 token 超 4096 | 移除 `dimensions`（降维走客户端截断）、分批/压缩图片；修正前不重试同一请求 |
| `stuck` 池单元 | 排空超时 | 运维介入重启/重载，调度器停止分派 |

### 6.2 降级策略矩阵

| 故障点 | 一级降级 | 二级降级 | 用户侧表现 |
|---|---|---|---|
| Kev 超时/低置信 | 换问法重试 1 次 / 概率阈值仲裁 | Qwen3-8B 复核 → 转人工 | 分类结果标记「待确认」 |
| Qwen3-8B 提取失败 | 降配 schema 重试（仅核心字段） | 转人工录入队列 | 字段显示待补全，不阻断流程 |
| Strata 大模型故障/熔断 | 熔断 60 s，返回缓存/模板化策略 | 转人工坐席 | 「智能建议暂不可用，已为您转接」 |
| LLM 实时轮次超 20 s | 引擎超时收口 | 提示重复/转人工，保留 ASR 文本 | 明确的超时提示而非静默 |
| ASR 失败 | 切片重试 1 次 | 保留录音，转人工质检/补录 | 「没听清，请再说一遍」 |
| TTS 失败 | 缓存音频/备用音色 | 文字呈现 + 稍后重试 | 降级为文字对话 |
| SER 超时/拒绝/满闸/熔断 | 该段不挂情绪字段（**不写 neutral 等假标签**），后续分段继续尝试 | 熔断 60 s 内直接跳过；情绪面板显示「本时段未分析」而非假结果 | 字幕与主对话无感知 |
| 声纹失败 | 按 code 提示（录音太短/无人声/静音/队列满/超时） | 转人工核验，不阻断基础通话 | 明确的重新录入引导 |
| Visemes 未就绪 | 不驱动口型，仅播放语音 | 静态头像 | 无嘴型但声音正常 |
| Embedding 故障/超时 | 语义检索降级为数据库全文/关键词检索；向量写入进入补偿队列 | 暂停语义入口并提示，队列断点续传/重建 | 关键词搜索可用，智能召回临时降级 |
| OCR 失败/超时/401 | 异步队列有限重试 1 次并告警；提示重新上传清晰图片 | 转人工录入队列，业务单据先受理后补录 | 「图片识别失败，可手动填写或稍后重试」，不阻断窗口业务 |
| S2S 池满 | 网关排队提示（短）/返回 503 友好页 | 引导留言/回拨/转人工 | 「当前线路繁忙，请稍后再拨」 |
| WebRTC 断线 | 自动重连 + 重建会话 | 降级 WS 或电话通道 | 弱网提示与重连状态可见 |

降级纪律：**所有降级必须有日志、有计数、有用户可理解的提示**；静默吞异常与无限等待均视为缺陷。

### 6.3 熔断、限流与隔离

- 熔断器参考实现（worker `SerCircuitBreaker` 现行参数）：连续失败 3 次打开、冷却 60 s 后半开只放 1 次探测，成功复位、失败重新打开；409 业务拒答不计入失败。每个上游/每类接口独立配置，禁止一个全局熔断连坐所有模型。
- 舱壁隔离按接口分别设门：worker 现行 SER 非阻塞闸门 `SerConcurrencyGate(2)`（服务端 serPolicy 可覆盖，满即 `skipped`，绝不等待）；ASR 以 25 s 分块 + 30 s 超时 + 2 次尝试控制单段占用；声纹等接口由调用方按 4.4 建议自设有界并发。实时会话槽位（S2S 管线）与辅助 HTTP 接口隔离，避免一类流量耗尽全部资源。
- 网关层按租户/业务线设置 QPS 与并发配额；Kev/GPUStack/Strata 的平台侧配额通过容量压测申请，客户端限流阈值不得高于平台承载。
- 离线任务与在线流量物理隔离（独立 worker、设备或低峰调度）；离线批量不得使用实时会话槽位。

### 6.4 监控埋点要求

每次模型/音频调用必须输出一条结构化调用日志（建议字段）：

```
ts, request_id/trace_id, biz_scene, provider(kev/gpustack/strata/s2s),
model, endpoint, method, latency_total_ms, latency_ttft_ms,
input_tokens, output_tokens, cached_prefix_hit(bool),
http_status, error_code, retry_count, fallback_used,
concurrency_inflight, pool_in_use/pool_size, session_id(脱敏), caller
```

音频链路额外记录：音频时长、采样率、RTF、VAD 判停等待、STT/TTS 分段耗时、SER 闸门跳过/409 拒答/超时/熔断状态、声纹错误码（不记录原始音频与向量明文）。

**指标体系（Prometheus/看板建议）**：

1. 流量：QPS、活跃会话、WS/WebRTC 连接数、各业务场景占比。
2. 延迟：每接口 P50/P95/P99、TTFT、TTFA 分段（VAD/STT/LLM/TTS）、Kev `latency_ms`。
3. 错误：错误率按 `provider+endpoint+error_code` 聚合、429/503/池满拒绝数、熔断打开次数、重试次数、降级/跳过率（SER 统计 `skipped`、409 拒答、超时与熔断打开计数，而非 neutral 占比）。
4. 容量：`/v1/pool` 的 `in_use/size` 与各 state 计数（idle/active/draining/stuck/maintenance）；`/v1/agent/workloads`、`/v1/agent/metrics` 的 GPU 利用率、显存、温度、CPU、内存；Kev `/kev/v1/models` 的 prefix cache hits/misses、batches/queued、CUDA Graph/OOM retry。
5. 业务质量：Kev 置信度分布与低置信率、提取 JSON 解析成功率、声纹阈值分布与比对量、TTFA 达标率。
6. 成本：`/v1/usage` 会话数、轮次、输入/输出 token 与错误聚合；按业务线分摊。
7. Embedding/OCR 专项：Embedding 记录批大小、返回维度、token、400 率、向量缓存命中率、批量重建进度与失败条数；OCR 记录耗时、图片页数/分辨率、空文本率、行置信度分布（若响应提供）、401/413/5xx 数、异步队列积压与转人工录入率；两类调用同样输出 `trace_id` 与业务单据号便于串联。

**告警建议（初始阈值，按历史基线调优）**：

- P95 TTFA >1.0 s（舒适档）持续 5 分钟，或 >2.0 s 立即告警；
- 任意接口 5xx 率 >1% 持续 5 分钟；池 `in_use/size ≥ 0.9` 或出现 `stuck` 单元；
- GPU 显存 >92%、温度触顶降频、OOM retry >0；
- 熔断器打开、503 `session_limit_reached` 增速异常；
- SER 跳过/拒答/超时率、声纹 5xx/超时率较 7 日均值突增 2 倍；Kev 低置信率突增（可能是输入分布漂移或选项模板失效）。
- OCR 出现连续 401（Key 失效）、队列积压持续增长或 P95 >8 s；Embedding 出现维度不一致写入失败、400 `dimensions` 调用、批量重建失败率 >0.1% 或 GPU0 显存/温度告警。

### 6.5 日常开发接入流程（强制）

1. 按第 1 章确定模型层级与接口，在方案/PR 描述中写明选型理由与预估 QPS/并发。
2. 复用统一 HTTP/WS 客户端、超时重试矩阵、信号量与熔断组件，禁止裸 `requests.post`/`fetch` 无超时调用。
3. Prompt/选项/字典走模板与版本管理；上线前用标注样本做准确率与格式校验。
4. 接入埋点与看板；新接口必须配置超时、重试边界、降级路径与告警。
5. 按第 5 章完成压测与评测，留存证据（报告需关联版本/revision、样本量、硬件环境）；未提供压测证据不得宣称「性能达标」。
6. 变更对话历史、prompt、工具处理、聊天模板或 LLM 后端时，运行对话评测并对比 main（仓库 AGENTS.md 硬性要求）。

---

## 附录 A：Kev 打包决策参考客户端（Python）

> 生产实现请放入团队公共 SDK；下例展示连接池单例、有界并发、超时重试、概率仲裁与结果缓存的标准结构。

```python
import asyncio
import hashlib
import json
import random
from typing import Any

import httpx

KEV_BASE = "http://192.168.40.30:3000/kev"  # 浏览器同源前缀；服务端直连按部署替换
TIMEOUT = httpx.Timeout(connect=2.0, read=5.0, write=5.0, pool=2.0)
LIMITS = httpx.Limits(max_connections=100, max_keepalive_connections=20,
                      keepalive_expiry=30.0)

_client: httpx.AsyncClient | None = None
_sem = asyncio.Semaphore(16)          # 有界并发，压测后调整
_cache: dict[str, dict[str, Any]] = {}  # 生产替换为 Redis，TTL 24h

# 建议阈值：top1 概率与冠亚军间隔
TOP1_MIN, MARGIN_MIN = 0.55, 0.12


def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = httpx.AsyncClient(base_url=KEV_BASE, timeout=TIMEOUT, limits=LIMITS)
    return _client


def _cache_key(model: str, template_version: str, state: str, questions: dict) -> str:
    raw = json.dumps([model, template_version, state, questions],
                     ensure_ascii=False, sort_keys=True)
    return "kev:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def _post_systemone(payload: dict) -> dict:
    last_exc: Exception | None = None
    for attempt in range(2):  # 最多 1 次重试
        try:
            async with _sem:
                resp = await get_client().post("/v1/systemone", json=payload)
            if resp.status_code in (429, 502, 503, 504):
                raise httpx.HTTPStatusError("retryable", request=resp.request, response=resp)
            resp.raise_for_status()
            return resp.json()
        except (httpx.TimeoutException, httpx.NetworkError, httpx.HTTPStatusError) as exc:
            last_exc = exc
            if attempt == 0:
                await asyncio.sleep(0.2 * (2 ** attempt) + random.random() * 0.1)
    raise RuntimeError(f"kev call failed after retry: {last_exc}") from last_exc


def arbitrate(answer: dict) -> dict:
    """返回 {value, confident, need_human}，调用方按 need_human 走升级链路。"""
    t = answer.get("type")
    if t == "choice":
        probs = answer.get("probabilities") or {}
        ranked = sorted(probs.items(), key=lambda kv: kv[1], reverse=True)
        top1, p1 = ranked[0]
        p2 = ranked[1][1] if len(ranked) > 1 else 0.0
        ok = p1 >= TOP1_MIN and (p1 - p2) >= MARGIN_MIN
        return {"value": answer.get("choice", top1), "confident": ok,
                "need_human": not ok, "probabilities": probs}
    if t == "noul":
        v = float(answer.get("noul", 0.0))
        return {"value": v, "confident": v >= TOP1_MIN or v <= 1 - TOP1_MIN,
                "need_human": 0.45 <= v <= 0.55}
    if t == "score":
        probs = answer.get("probabilities") or {}
        return {"value": round(float(answer.get("score", 0.0))),
                "confident": max(probs.values(), default=0.0) >= TOP1_MIN,
                "need_human": max(probs.values(), default=0.0) < TOP1_MIN,
                "probabilities": probs}
    return {"value": None, "confident": False, "need_human": True}


async def decide(state: str, questions: dict, *, model: str = "kev-latest",
                 template_version: str = "v1") -> dict:
    key = _cache_key(model, template_version, state, questions)
    if key in _cache:
        return _cache[key]
    data = await _post_systemone({"model": model, "state": state, "questions": questions})
    result = {name: arbitrate(ans) for name, ans in (data.get("answers") or {}).items()}
    result["_meta"] = {"latency_ms": data.get("latency_ms"), "usage": data.get("usage"),
                       "model": data.get("model"), "cached": False}
    _cache[key] = result
    return result
```

---

## 附录 B：参考实现与权威文档索引

**线上平台（内网）**

- Kev Playground：http://192.168.40.30:3000/ ；模型清单 `GET http://192.168.40.30:3000/kev/v1/models`
- GPUStack 与 Qwen3-8B Prompt 台：http://192.168.40.30/ 、http://192.168.40.30/#/playground/chat?model=Qwen3-8B
- Strata 大模型网关：http://192.168.1.137:30080/health
- S2S 接口文档：http://192.168.40.30:8765/docs ；实例池 http://192.168.40.30:8765/v1/pool
- S2S 控制台：http://192.168.40.30:8010/
- GPUStack Embedding 台（qwen3-vl-embedding-2b）：http://192.168.40.30/#/playground/embedding?model=qwen3-vl-embedding-2b ；OpenAI 兼容入口 `http://192.168.40.30/v1/embeddings`
- PaddleOCR：`POST http://192.168.40.30:8080/ocr/v6/ocr`（`X-API-Key`）；免鉴权探活 http://192.168.40.30:8080/nginx-health
- 调解平台能力演示：https://tiaojie.hztianque.com/ai/ai/capability-demo/capability-demo

**仓库内权威文档（本规范数值的来源，冲突时以它们与在线 OpenAPI 为准）**

- [response-latency.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/response-latency.md)：端到端延迟构成与口径
- [deployment-tuning-playbook.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/deployment-tuning-playbook.md)：并发扩展、超时、弱网、故障场景手册
- [performance-assumptions.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/hardware/performance-assumptions.md)：4.6 GB/路、槽位公式、TTFA 档位、网络假设
- [optimize.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/optimize.md)：GPU 争抢、prefix cache、批量推理实测教训
- [gpus.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/gpus.md)：40.30/137 GPU 实例清单，含 qwen3-vl-embedding-2b（2048 维、9890 MiB、端口 40056）与 PP-OCRv6 部署实录
- [appendix-b-endpoint-reference.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/.trae/documents/appendix-b-endpoint-reference.md)：端点参考

**调解平台生产参考实现**

- [asr_provider.py](file:///d:/work/mediation_platform/mediation-deploy/livekit-worker/asr_provider.py)
- [ser_provider.py](file:///d:/work/mediation_platform/mediation-deploy/livekit-worker/ser_provider.py)
- [identify_provider.py](file:///d:/work/mediation_platform/mediation-deploy/livekit-worker/identify_provider.py)
- [worker.py](file:///d:/work/mediation_platform/mediation-deploy/livekit-worker/worker.py)
- [PaddleOcrHttpClient.java](file:///d:/work/mediation_platform/mediation-framework/mediation-common/src/main/java/com/tianque/framework/common/ocr/PaddleOcrHttpClient.java)：OCR multipart 调用与三种响应形态解析
- [application-ocr.yml](file:///d:/work/mediation_platform/mediation-ai/mediation-ai-module/mediation-module-ai-server/src/main/resources/application-ocr.yml)：OCR 地址、30 s/120 s 超时、20 MB 与格式白名单
- [PaddleOCR部署指南.md](file:///d:/work/mediation_platform/mediation-docs/ocr-image/PaddleOCR部署指南.md)：pp-ocrv6 + Nginx 容器契约、Key 与线程参数、排错
- [2026-11-16-embedding-selfhost-768-design.md](file:///d:/work/mediation_platform/mediation-ai/docs/superpowers/specs/2026-11-16-embedding-selfhost-768-design.md)：qwen3-vl-embedding-2b 原生 2048 维、不支持 dimensions、客户端截断 768 与知识库切换/验收方案

> 维护说明：本文档基于 2026-12-21 的线上探测与仓库文档整理（v1.1 同日增补 Embedding/OCR）。平台地址、模型版本、维度、超时默认值与容量公式变化时，以在线 `/openapi.json`、`/health`、`/kev/v1/models`、`/v1/pool`、`:8080/nginx-health` 及仓库最新文档为准并修订版本号。
