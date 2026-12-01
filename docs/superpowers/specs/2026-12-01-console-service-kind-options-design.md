# 设计：服务注册类型选项补全（2026-12-01）

状态：已与用户确认范围 · 范围：console 前端 · 后端零改动

## 意图

服务注册编辑表单的「负载类型」下拉仅有原型 5 项（pipeline/llm/embed/jepa/video），
而筛选页已有 9 个 chip（其中语音类型/决策类型/视觉理解是分类视角），真实服务还使用
stt/tts/vad/ser/voiceprint/endpoint 等具体 kind。用户要求：补全所有现有类型，并新增
「音乐生成」「数字人」「图片生成」，编辑流程与过滤流程均完整支持。

用户选定口径：**分类 + 具体 kind**（本次决策）。

## 目标

1. 下拉列表可选值 = 8 个现有分类（pipeline/llm/embed/jepa/video/speech/decision/vision）
   + 3 个新分类（music/digital_human/image_gen）
   + 6 个存量具体 kind（stt/tts/vad/ser/voiceprint/endpoint），共 17 项。
2. 筛选 chip = `all` + 上述 11 个分类，共 12 个；分组计数与筛选共用同一映射。
3. 每个下拉选项都有引擎预设，切换类型后引擎下拉不为空。
4. 表格类型列、chip、下拉三处文案均由同一 i18n key 提供，en/zh parity 通过。

## 非目标

- 不改后端 schema/DB：kind 是 `VARCHAR(32)` 自由字符串，新值均 ≤32 字符，无需迁移。
- 不新增服务实例数据；不自动重新打标存量服务。
- `all` 仅是筛选视角，不作为可注册类型。

## 决策（实现者 call）

- 单一事实源：`services.viewmodel.ts` 导出 `SERVICE_KINDS` 注册表
  （含 value、labelKey、engines、group），表单下拉、chip、i18n 校验均从此派生。
- `KIND_GROUPS` 的每个分类数组包含自身 value，
  保证 kind='speech' 的新服务能被「语音类型」chip 筛出。
- 新 kind id 用 snake_case：`music` / `digital_human` / `image_gen`。
- 引擎预设沿用原型风格；新类型各给 1 个合理默认值，避免空下拉。

## 验收

- 下拉 17 项且含语音类型/音乐生成/数字人/图片生成/stt/endpoint。
- 筛选 12 chip，新类型 chip 计数与筛选一致。
- 编辑存量 stt 服务时下拉正确回填，不会再出现未匹配值。
- 相关 vitest 全绿，vue-tsc 无错。
