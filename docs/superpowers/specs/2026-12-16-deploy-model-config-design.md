# 部署页「按模型配置」交互优化 · 短设计（2026-12-16）

## 意图

`/console/deploy` 部署参数配置区：VAD/STT/LLM/TTS 四类各有一个模型下拉（数据与后端注册表实时同步）；
选中模型 = 切换该类 backend 并**过滤参数视图**（用户已拍板）；参数可编辑、保存后自动触发模型重载，
并给出重载成功/失败的明确反馈。

## 现状（已核验）

- Pipeline Tab 已有四阶段模型下拉（`DeployPipelineTab.vue`，选项来自 `modelsStore.rows` =
  `GET /api/v1/models` 注册表实时数据；变更写 `runtime.{stage}.model_name` 进 modelPatch）。
- `DeployParamsModal.vue` 已是动态 schema 驱动（type/choices/effect 来自目录），但**按 stage 展示全部参数，
  不按所选模型的 backend 过滤**。
- `applyModelParams` = putDraft + model_reload，但 modules 是从参数 key 字符串"猜"的；
  下发命令后**无终态轮询**，只有"已下发"提示。
- 注册表：`MdlCard.backendName` 存储形如 `stt.qwen3-asr`（kind 前缀）；目录 config_view 行带 `backend`
  （无前缀裸名）。model_reload 白名单仅 asr/llm/tts（`RELOAD_MODULES`），vad 无热重载。
- 命令终态可查：`GET /machines/{id}/commands`（列表时服务端会收敛超时命令为 expired）。

## 方案（全部前端改动，后端零变更）

1. **backend 过滤**：DeployView 由"当前模型（草稿优先）→ 注册卡 → backendName 去前缀"派生
   `stageModelBackends`；Modal 与 Pipeline Tab 的 stage 参数视图按
   `!row.backend || row.backend === backend` 过滤（无 backend 的共享参数始终显示）；无模型时不过滤。
   参数默认值兜底：模型卡 `defaultLoadParams` 按 key 后缀匹配回填显示值。
2. **保存→重载→反馈**：`applyModelParams` 重写——modules 由改动 key 的 stage 精确映射
   （stt→asr / llm→llm / tts→tts；vad→不支持重载转 reboot）；下发后轮询命令列表至终态
   （2s 间隔 / 180s 上限），succeeded→成功提示（含 modules）、failed→错误反馈（含 error）、
   超时→"仍在执行中"提示。vad 改动附带 reboot 并明示"VAD 不支持热重载，已下发重启"。
3. **纯函数下沉** `deploy.viewmodel.ts`（reloadModulesForPatch / plainBackend / paramVisibleForModel /
   modelDefaultFor / waitForCommandResult），配 vitest 单测；Modal 过滤行为补组件测试。

## 非目标

- 不改后端（models/backends/commands 接口均已满足）。
- 不做 VAD 的伪重载；不做命令历史的 UI 改造。

## 涉及文件

- `console/frontend/src/views/deploy.viewmodel.ts`（+spec）
- `console/frontend/src/views/DeployView.vue`
- `console/frontend/src/components/deploy/DeployParamsModal.vue`（+spec）
- `console/frontend/src/components/deploy/DeployPipelineTab.vue`
- `console/frontend/src/i18n/locales/{zh-CN,en-US}/deploy.ts`
