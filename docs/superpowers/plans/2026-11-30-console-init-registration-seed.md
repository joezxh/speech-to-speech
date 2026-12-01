# 控制台初始化注册数据（2026-11-30）

日期：2026-11-30
状态：已完成并验证
决策：A 种子 JSON + 扩展 seed_service / C 组件+端点全量 / A prod.yaml 为真源 / A 保留 17 张卡

## 1. 交付物

| 文件 | 说明 |
|---|---|
| `console/backend/app/seed_data/services.json` | 服务注册种子：6 个组件 + 36 个端点 + 9 个 deployment，machine_id=`pipeline-1` |
| `console/backend/app/seed_data/pipeline_draft.json` | 本地 pipeline 草稿：profile=`prod`，v2 document（blocks/nodes/runtime/pipelines） |
| `console/backend/app/services/seed_service.py` | `apply_seeds` 扩展 services/deployments/drafts 三段空表幂等播种 + FK 校验 + 审计字段扩展 |
| `console/backend/app/main.py` | 启动日志判断纳入新计数键 |
| `console/backend/tests/unit/test_seed_service.py` | 新增 5 个测试（幂等、FK 跳过、真实种子完整性、v2 结构） |

## 2. 数据映射依据

- **machine_id**：实测 `bas_machine` 仅 `pipeline-1`（state=ok），与 `config/local/prod.env` 的 `S2S_AGENT_MACHINE_ID=pipeline-1` 一致；`bas_instance.local-pipeline.machine_id` 为空（seed 不填，由心跳回填）。
- **组件（6）**：VAD(firered)、STT(sense-voice→sensevoice-small)、LLM(chat-completions→qwen3.5-4b-transformers)、TTS(qwen3→qwen3-tts-1.7b-customvoice)、声纹(qwen3-speaker-encoder)、SER(sense-voice→sensevoice-small)。参数取自 `config/local/prod.yaml` 的 blocks.settings。
- **端点（36）**：以 `src/speech_to_speech` 路由为准，覆盖 `/v1/realtime`(+capabilities/calls)、`/v1/audio/{transcriptions,speech,embeddings,visemes,emotion}`(+capability/health)、`/recognize`、`/v1/chat/completions`、`/v1/{usage,pool}`、`/internal/*`、`/admin/*`、`/v1/agent/*`（13 项）。diarization 是外部服务契约，不在 pipeline 内注册，故未纳入。
- **deployment（9）**：仅对引用了 model_card 的 service 建三元组 `(machine_id, model_card_id, service_id)`，startup_params 为对应组件/端点参数。
- **草稿 v2**：以 `config/local/prod.yaml` 为真源，`schema_version=2`，`nodes.visemes.enabled=false`、`nodes.diarization.enabled=false`（本地实际关闭），`runtime.server=0.0.0.0:8765`，`pipelines.prod.stages={vad,stt,llm,tts}`。因 `lift_v1_to_v2` 不改写 schema_version 且不继承 diarization 的 enabled，种子直接存合规 v2（lift 对含 nodes 文档为 no-op）。

## 3. 播种逻辑要点

- 三张表各自「`count()==0` 才写」，重复启动零写入、不覆盖运行期 agent 采集快照。
- FK 安全：machine 不存在 → 告警跳过全部服务；model_card 不存在 → 告警并把该行 `model_card_id` 置 null（保留行）；deployment 的 service/card 不存在 → 告警跳过。播种服务后 `db.flush()` 使 deployment 校验可见新行。
- 审计 `seed.apply` 的 `fields` 扩展为 6 键；`error_code` 截断到 varchar(48)（否则超长会回滚整个播种事务——实测踩坑并修复）。
- lift 调用容错：引擎包不可用时直接用原 document，不阻断启动。

## 4. 验证证据（2026-11-30 实测）

- 播种结果：`{'services': 42, 'deployments': 9, 'drafts': 1, 'alerts': [3×skipped_nonempty]}`
- 本地 s2s_db：`mdl_service=42`、`mdl_deployment=9`、`pipe_draft=1`
- FK 完整性：bad_machine=0、bad_card=0、bad_deploy=0
- 草稿：`profile=prod`、`schema_version=2`、doc_sv=2、nodes={visemes,diarization}、port=8765
- 幂等：重跑计数全 0，行数不变（42/9/1）
- 测试：`test_seed_service` 8 passed；相关套件（seed/pipeline_document/validator/schema_sql/comments）**40 passed**
- 备份：`state/s2s_db_before_seed_20261130_111704.sql`（播种前 14.7MB）

## 5. 追加：STT 模型卡补全（2026-11-30 下午）

用户需求：以 `src/speech_to_speech/STT/` 目录全部实现为基础补 modelcard；sensevoice-large 标未启用。

事实（very thorough 探查）：17 个 `stt.*` backend 已全部存在且无缺失；缺口在 model_card（原 5 张覆盖 5/12 本地权重后端）。5 个外部/占位后端（zerogpu/none/openai/openai-realtime/vllm-realtime）不建卡。参数 schema 唯一来源为 `backend_registry.py` 的 `BackendSpec.config_type` 反射。

改动：
- `app/seed_data/model_cards.json`：新增 **13 张 STT 卡**（parakeet-tdt ×2、parakeet-unified、nemotron-streaming ×3、orukeet、paraformer-zh、faster-whisper-tiny-en、distil-whisper-large-v3、distil-large-v3-mlx、whisper-large-v3-turbo-mlx、qwen3-asr-0.6b-hf）；`sensevoice-large.status` 由 available 改 **deprecated**（notes 标明未启用：尚未开源、运行时零加载路径、spec 2026-11-26 已确认清除）。合计 30 卡 / 18 STT。
- `app/services/seed_service.py`：新增 `sync_model_cards_from_seed()` —— 以 JSON 为真源**增量 upsert**（新增 + 元数据更新），只作用 `source=builtin_seed` 行，保留 managed_* / created_at；只在字段实际变化时计入 updated（修 backend_name 带前缀 flip-flop 导致的伪更新）；backend 不存在告警跳过。
- `app/main.py`：启动链路在 `apply_seeds` 后接入增量同步。
- 测试 +2（增量新增/状态更新/幂等/不碰 agent 卡），`test_seed_service` 10 passed。

实测：本地 s2s_db 从 17 卡 → **30 卡（18 STT / 1 deprecated）**；sensevoice-large=deprecated 且 notes 正确；新增卡 backend_name 均带 `stt.` 前缀；幂等重跑 `{added:[], updated:[], alerts:[]}`；相关套件（seed/comments/schema_sql）**21 passed**。
