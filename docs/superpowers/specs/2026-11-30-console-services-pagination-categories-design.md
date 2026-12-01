# 设计：服务注册页分页 + 类别扩展

日期：2026-11-30 · 范围：console 前端 · 状态：待批准 · 方案 B（分组映射）已由用户选定

## 意图

服务注册页当前 42 条服务全部平铺无分页；类别 chip 是原型的 5+all，与真实 kind
（`stt/tts/vad/ser/voiceprint/llm/endpoint`）几乎对不上。用户要求：列表支持分页；
类别增加「语音类型 / 决策类型 / 视觉理解」。

## 目标

1. 表格本地分页：每页 10/20/50 可选，上一页/下一页 + 区间文案 `from-to / total`；
   切换类别时页码重置为 1，数据变少时页码收敛。
2. 类别 chip 从 6 个扩到 9 个：原 5 类 + 语音类型/决策类型/视觉理解，
   每个新 chip 映射到一组现有 service kind，计数与筛选共用同一映射。

## 非目标

- 不改后端、不改数据：`GET /services` 全量返回，42 条本地切片足够。
- 不新增 service kind 枚举值（方案 A 被用户否决）。
- 不按关联模型卡分类（方案 C 被用户否决）。
- 不改表格「类型」列——它显示服务的具体 kind（stt/llm…），不是筛选类别。
- 不改注册表单的 kind 下拉（仍为原型 5 项）。

## 决策（实现者的 call，非用户拍板）

- 「视觉理解」映射 `vision / vlm / omni / image` 等视觉类 kind。当前 seed 无这些值，
  chip 显示 `(0)`，未来出现视觉类服务会自动归入，无需改代码。
- 类别是**筛选视角**，不是互斥分类：`llm` 同时属于「LLM 推理」和「决策类型」chip，
  两边计数各自独立，筛选结果可重叠。
- 映射表放 `services.viewmodel.ts` 的 `KIND_GROUPS`，`filterByKind`/`countOf` 共用，
  避免筛选与计数口径漂移。
- 分页 UI 用原型 `.pager` 样式（`console-refactor-demo.html:347`），
  `prototype.less` 新增一条 class；文案放 `services.pager.*`（en/zh 同步）。

## Approaches

- **A 新增 kind 值**（否决）：chip 与表单都加这三项，但 42 条服务要逐条重新打标，否则点进去全空。
- **B 分组映射（选定）**：纯前端筛选视角，零数据迁移，立刻可用；代价是映射表需随新 kind 手工维护。
- **C 按关联模型卡分类**（否决）：多数服务没有部署关联，会大部分归不进去。

## 类别映射（KIND_GROUPS）

| chip | 映射的 service kind |
|---|---|
| 语音类型 | `stt`, `tts`, `vad`, `ser`, `voiceprint` |
| 决策类型 | `llm`, `endpoint` |
| 视觉理解 | `vision`, `vlm`, `omni`, `image` |

原 5 类（pipeline/llm/embed/jepa/video）保持精确匹配。

## 文件清单

- 改 `console/frontend/src/views/services.viewmodel.ts`：`KIND_GROUPS`、`filterByKind` 分组匹配、
  `pageSlice()`/`pageRange()` 纯函数。
- 改 `console/frontend/src/views/ServicesView.vue`：9 个 chip + `.pager` 分页栏 + 翻页/重置逻辑。
- 改 `console/frontend/src/styles/prototype.less`：新增 `.pager`。
- 改 `src/i18n/locales/{zh-CN,en-US}/services.ts`：`kind.speech/decision/vision`、`pager.*`。
- 测试：`services.viewmodel.spec.ts`（分组筛选 + 分页纯函数）、`ServicesView.spec.ts`（chip 9、
  分页 UI、翻页与重置）。

## 验收

- 42 条服务默认每页 10 条，显示 `1-10 / 42`，下一页到第 2 页，切到「语音类型」后回到第 1 页。
- 「语音类型」筛出 5 类共 N 条、「决策类型」筛出 llm+endpoint、「视觉理解」显示 0 条且表格空态。
- en/zh i18n parity 通过；本任务相关 vitest 全绿。
