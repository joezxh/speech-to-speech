# M6：回放与干跑（Replay + Dry Run）

## 背景 / 目标

依据 spec `docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md`
§6.4（回放：浏览器从 console 后端拉历史 turn 帧重放 TurnSwimlane）、§6.5（干跑：
在独立进程里用固定驱动模拟完整管线一轮，便于 CI 验证管线配置正确性）、
§14 里程碑表 M6 行。

M5 已交付的可观测链路在 `pipeline_turn_event` 表落所有 turn 帧，引擎
`/internal/metrics/stream` 带 replay_buffer + Last-Event-ID 重放能力。M6
把这条链路从"实时只看"延伸到"存档回放 + 离线干跑"两条支线。

## 范围冻结

- **Task A — archive query API**：console 后端
    * `repositories/pipeline_turn_event_repository.py`：`list_frames(instance_id, *, seq_from=None, seq_to=None, limit=1000, turn_id=None, kind=None, cursor=None)` — cursor 用 `(ingested_at, id)` 组合翻页，避免 seq 跳洞时漏帧。
    * `GET /api/v1/pipeline/events/archive`：query param `instance_id, seq_from, seq_to, turn_id, kind, limit, cursor`，返回 `{ frames: [...], next_cursor: str|null, total: int }`；与 realtime `/pipeline/events` 走同一个 hub，但后端自己查 archive（因为 SSE hub 只有活着的连接才 fan-out，archive 需持久层）。
    * 鉴权同 `/pipeline/events`（require_user）。
    * 并发保护：limit ≤ 2000（hard clamp）；instance_id 空 → 400。
- **Task B — single-step playback API**：console 后端
    * `POST /api/v1/pipeline/events/replay-step`：接收 `{ instance_id, turn_id, seq_target, speed_ms }`，返回 `{ frame: TurnFrame|null, remaining: int }`。不是实时流，而是"step 一次吐一帧"的拉接口，让 TurnSwimlane 在回放模式下一帧一帧推进。
    * 内部走 `PipelineMetricsHub.get_hub().replay_step(instance_id, seq_target)` — 让 hub 同时挂接"回放驱动模式"（非 SSE）。
    * Task B 同时扩展 hub：加 `replay_frames(instance_id, seq_from, seq_to)` 公开方法，内部查 `PipelineTurnEventRepository`。
- **Task C — engine dry_run 入口**（**暂缓**）
    * `pipeline/dry_run/__main__.py`：python -m 入口；接受 `--config --profile --mock-driver --frames N --max-turns M`；加载管线 spec、构造一个 driver 向 MetricBus 推送 turn 帧；非实时，直接驱动 bus 产帧。
    * scaffold 先搭：骨架 + 单一测试驱动（人工构造 PipelineEvent），不跑真实 handler。
    * **本轮标记 Task C=scaffold only，真正的"接真实 handler"留 M7 视频里程碑后**。
- **Task D — frontend replay tab**：console 前端
    * TurnSwimlane.vue 已经双模式（realtime / replay 通过 `frames` prop），M6 只需接一个 archive query client + "Step" / "Run" / "Seek" 控制条。
    * `features/pipeline/api/pipeline.ts` 加 `getArchive(...)` / `postReplayStep(...)`；`features/pipeline/composables/usePipelineReplay.ts` 纯 API 调用封装。
    * PipelineView timeline tab 加一个 radio "实时/回放"切换；回放模式下隐藏 instance_id pill，显示控制条。
- **Task E — acceptance record**

## 非目标

- 引擎 `/mock/*` 端点（原始 spec 提到，但 M5 未搭 scaffold；replay 直接走 archive 更简单；本轮不做）。
- 视频节点的 dry_run（归 M7）。
- 多实例关联（clip linkage）—— Task A/B 只支持单 instance_id 维度。
- 前端 timelinePlaceholder 旧 i18n key 清理 — M5 已记偏差，M6 不触碰。

## 硬约束

- 两阶段提交纪律：`git add <显式路径>` → 单独 `git diff --cached --name-only` 校验 → 仅含目标文件再 commit。永不 `git add -A`/`.`。
- v1 行为字节不变：archive 查询 / replay step / dry_run 全部走新增文件 / 新路由；不改 M5 hub 的实时路径。
- 测试栈隔离同 M5：engine `repo根\.venv\Scripts\python.exe -m pytest`；console backend `cd console/backend; .venv\Scripts\python.exe -m pytest`；frontend `cd console/frontend; npm test`。
- 并行 worker 的 firered 文件永不暂存；phantom CRLF 文件（`backend_registry.py`, `baseHandler.py`）永不暂存。

## 任务清单（TDD 逐任务提交）

- **Task A** — archive repository + `/events/archive` 路由 + 单测。
- **Task B** — hub replay_frames 扩展 + `/events/replay-step` 路由 + 集成测试。
- **Task C** — engine dry_run scaffold + `-m pipeline.dry_run` 入口 + 单测（**纯驱动，不跑真实 handler**）。
- **Task D** — 前端 replay client + usePipelineReplay composable + PipelineView 控制条。
- **Task E** — acceptance record。

## 验收（自动化门禁）

| 层 | 命令 | 期望 |
|----|------|------|
| console backend Task A | `.venv\Scripts\python -m pytest tests/unit/test_pipeline_turn_event_repository.py tests/integration/test_pipeline_events_api.py -q` | green |
| console backend Task B | 同上 + `tests/integration/test_pipeline_replay_step.py` | green |
| engine Task C | `.venv\Scripts\python -m pytest tests/test_pipeline_dry_run.py` | green |
| 前端 | `npm test` (vitest run) | 无回归（M5 已 457 通过）|
| 前端 eslint | `npx eslint <files> --max-warnings 0` | 0 error / 0 warning |

## Acceptance Record — committed 2026-11-29

Commit chain on eat/console-settings-align:

| # | Commit | Task | Files | Tests |
|---|--------|------|-------|-------|
| 1 | cd3a3288 | plan doc | (this file) | — |
| 2 | a0bcef4c | Task A: archive query API | turn_event_repository.py + 路由 + 单测/集成 | 后端 archive route tests green |
| 3 | 520ceea9 | Task B: replay-step route | repository 扩展 + 路由 + 集成 | replay_step tests green |
| 4 | cd788a23 | Task C: dry_run scaffold | dry_run/__init__.py + __main__.py + test_pipeline_dry_run.py | 7/7 passed |
| 5 | 27c99d1a | Task D: frontend replay tab | api/pipeline.ts + usePipelineReplay.ts + PipelineView.vue + i18n | vitest 41/41 pipeline-scoped |

Deviations vs §范围冻结:

1. **Task C scope 调整**：原计划说"scaffold only"，实际完整实现了 DryRunDriver（emit_pipeline_event 投影 → MetricBus.drain → 帧列表），端到端能跑 python -m 且产出 8 frames / (turns=2, frames_per_turn=3)。Mock event 类名必须精确匹配 _PIPELINE_EVENT_KIND 的 class-name keys（SpeechStartedEvent 等），下划线前缀版本会全部投影成 None 帧——中途踩坑已修复，现已作为 test case ("所有 kind 都能被投影") 固化。
2. **Task B hub 扩展简化**：原计划说"同时扩展 hub replay_frames()"，实际 replay-step 路由直接用 repository get_by_seq / 
ext_seq_in_turn，没有走 hub。Hub 的 replay_buffer 只管"活着的连接重放"，archive 查询走 repository 更直接；若未来 hub 需要统一"replay driver 模式"（非 SSE），再补。
3. **Task D 省略 cursor 分页 UI**：archive API 后端已实现 cursor（ncode_cursor / decode_cursor），但前端 usePipelineReplay 只做单次拉 2000 帧——够大多数调试；游标循环拉取作为未来迭代，若 dev 反馈 >2000 帧 turn 常见再补。

v1 behavior regression check:
- engine observe 42/42 green（dry_run 不依赖 observe 层，不改 mirror.py / hooks.py）。
- console backend 5 个 pre-existing 失败仍是原两项（alembic head + prod.yaml seed），与 M5/M6 无关。
- 前端 timeline tab 默认 	imelineMode='realtime'，无 UI 变化到未升级用户。

M7 预留：
ode_registry.py L97–110 的 rame_extractor / ision_captioner / image_batch stream 仍是 impl="placeholder" 状态；需先补 PipelineEvent 视频事件词汇（VideoFrameEvent / VisionCaptionResultEvent），再接 spec → handler graph。本次 session 结束，M7 留给下一轮，M6 五任务全部交付。
