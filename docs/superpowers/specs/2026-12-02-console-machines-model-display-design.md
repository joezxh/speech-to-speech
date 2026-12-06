# 机器展开行：模型名映射与参数悬停展示（简短设计）

日期：2026-12-02　状态：方案 A 已选定，待实现

## 意图与原因

`/console/machines` 点击机器行展开后，负载表的“模型”列直接输出 agent 上报的拼接串，形如
`cache/smart-turn-v3.2-cpu.onnx · D:/work/.../qwen3-asr-0.6b-hf · qwen3.5-2b · D:/work/qw`（128 字符截断），
既暴露本机目录又被截断，无法与“模型注册”页对应。“模型与参数”列用 `<details>全部参数 (N)</details>`
把完整信息藏进展开块，视觉噪音大。目标是：模型列只显示注册模型名、不带目录；参数列行内只保留关键参数
`port`，完整信息移到悬停/聚焦时展示。

## 目标 / 非目标

- 目标：agent 上报不带目录的模型标签；注册表可按本地权重文件名查到注册模型名；机器页展示注册名；
  参数列行内仅 `port = xxxx`，hover/focus 显示完整参数。
- 非目标：不改心跳协议版本与鉴权；不改 `deploy_agent_sync_service` 的未注册模型统计口径；
  不改模型注册表的云端 API 名（`modelNames`）语义；不新增 npm / pip 依赖；不提交代码。

## 现状与约束

- `src/speech_to_speech/agent/pipeline_inspect.py:177-192` `enrich_workload` 用 `" · ".join(...)[:128]`
  拼出 `row["model"]`；原始值在 `snapshot["params"]` 里（已掩码密钥），未丢失。
- `mdl_card` 表（`console/backend/app/models/mdl_registry.py:29-63`）只有 `model_id/name/repo_id/model_names`，
  `model_names` 在 UI 上明确标注为“云端 API 可用模型名”，无法承载本地权重别名。
- 当前示例的四个值用现有字段全部匹配不上，因此必须新增显式别名列。
- Alembic head 为 `0037_pipe_pipeline_updated_by`；工作区已有未提交改动
  （`api/models.ts`、`models.viewmodel.ts`、`ModelEditForm.vue`、init SQL、0036/0037 迁移），必须保留。

## 已选方案 A

1. **Agent**：`collect_pipeline_deployment` 在保留原始 `models` 的同时新增 `model_labels`={block: basename}，
   `enrich_workload` 用 `model_labels` 生成 `row["model"]`；`params` 仍保留原始路径供悬停查看。
   basename 同时兼容 `/` 与 `\`，末尾斜杠先剥离；env 未解析为空时跳过该 block。
2. **模型注册表**：`ModelCard` 增 `model_file_names: str = ""`（分号分隔的本地权重目录/文件名）；
   内置卡片为已知本地目录种别名（如 `qwen3-asr-0.6b-hf`、`qwen3.5-2b`、`qwen3-tts-model`、
   `sensevoice-small`、`voxcpm2-2b`、`firered-asr2-aed` 等）；`/internal/model-cards` 快照导出
   `modelFileNames`；console 新增 alembic 列、ORM 字段、仓库映射与 API 更新白名单，表单可编辑。
3. **Console 前端**：机器页启动时拉取一次 `listModels()`，纯函数按别名（含 `modelId/name/repoId`
   basename 兜底）把 `wl.model` 的每一段映射为注册模型名；匹配不到时回退显示 basename，绝不显示空/目录。
   参数列行内显示 `port = <值>`，`a-tooltip` 的 title 插槽放完整 `key = value` 列表并保留
   `全部参数 (N)` 提示文案，键盘聚焦可达，容器内点击不触发行折叠。

## 原因（为何不用 B/C）

- B（复用 `modelNames`）：污染云端 API 名语义，模型注册页展示会误导。
- C（前端模糊匹配 id/repoId）：示例四个值无一命中，不可靠。
- A 把“本地权重文件名 → 注册模型”做成显式可维护映射，匹配确定，且允许用户在模型注册页补充别名。

## 交由实现者的细节

- 别名大小写不敏感、分号/空白 trim；`repoId` 取末段作为隐式别名。
- 展示名优先取卡片 `name`，为空取 `modelId`。
- `smart-turn` 之类当前无注册卡片的模型回退显示 basename，不为它新增卡片（不在本次范围）。
- 所有修改均为定点补丁，保留工作区既有未提交改动；不执行 git commit。
