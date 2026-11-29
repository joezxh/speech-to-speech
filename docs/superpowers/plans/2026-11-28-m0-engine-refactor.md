# M0 引擎内部重构（行为保持）实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 消除 pipeline 装配的隐式耦合（PortRegistry + 角色查找），注入节点身份与有界观测计数，修复模型重载接空队列的 bug——全程不改变任何用户可见行为。

**Architecture:** 新增 `pipeline/ports.py`（命名队列 + 角色注册表）与 `pipeline/observe/metrics.py`（有界环形计时缓冲）；`PipelineUnit` 持有 ports 并提供 `by_role()`；`StageRebuilder`、`_build_pipeline_unit` 的位置索引、LiveKit/embedded SER 的 isinstance/类名扫描全部改走 ports 与角色；`BaseHandler` 增加 node_id、drop_stale/node_error 计数与有界计时。VAD 进后端注册表（仅注册，装配切换留 M2）。

**Tech Stack:** Python 3.14、Pydantic v2（PipelineUnit/PipelineEvent）、标准库 queue/threading、pytest（现有 `tests/` 平铺约定）。

**Spec:** `docs/superpowers/specs/2026-11-28-pipeline-editor-console-design.md`（§1.2 隐式耦合清单、§6.1 热路径改动点、§7.1 模块划分、§14 M0、§17 待核实项 1；二轮修订 R2/R9 相关计数与身份约定）

## Global Constraints

- **行为保持**：M0 不改任何用户可见行为。异常仍被 `log_exception` 吞掉（只加计数）；`should_process_input` 语义不变；事件协议字节不变（`node_id` 必须 `Field(exclude=True)`）。
- 端口名固定：`recv_audio` / `spoken_prompt` / `stt_output` / `text_prompt` / `lm_response` / `lm_processed` / `tts_output` / `send_audio` / `text_output`。`stt_output` 恒等于 STT handler 的真实 `queue_out`（bypass notifier 时是 text_prompt）；`tts_output` 恒等于 TTS handler 的真实 `queue_out`（visemes 开启时是 STV 的输入队列）。
- 角色名固定：`vad` / `stt` / `llm` / `tts` / `transcription_notifier` / `lm_processor` / `visemes` / `diarization`。node_id 与角色名同值。
- 有界结构：计时环形缓冲 256 槽（设计 §6.1）；计数器为普通 int（handler 单线程写，采样器只读，GIL 下安全）。
- `BackendKind` 扩为 `Literal["stt", "llm", "tts", "vad"]`；M0 只注册 VAD spec，`_build_handlers` 的 VAD 构造路径**不切换**（M2 装配器统一切换）。
- 每个 commit 只 `git add` 本任务列出的文件——工作区存在大量无关未提交改动，禁止 `git add -A` / `git add .`。
- 分支名与提交信息不得含 `codex`（AGENTS.md）。
- 音频路径变更的 eval 门槛（AGENTS.md）：M0 合并前按 `docs/vibe-checks.md` 跑 Big Bench Audio，对 main 与本分支各出一份报告并 `compare`。

## Review Focus

1. **visemes 开启时重载 TTS**：新 TTS 的 `queue_out` 必须接 STV 输入队列而非 `unit.output_queue`，否则口型链路断、音频直达发送循环——Task 3 的 visemes 重载测试钉住。
2. **bypass notifier 的 STT 后端重载**：新 STT 的 `queue_out` 必须是 `text_prompt`（无 notifier 可接）——Task 3 的 bypass 重载测试钉住。
3. **事件协议回归**：`node_id` 注入后任何 `PipelineEvent.model_dump()` 的键集不得变化（客户端协议不受影响）——Task 5 的序列化测试钉住。
4. **无 ports 的 unit 调 rebuild**：必须显式报错，绝不回退 `or Queue()` 静默造空队列（本 bug 的根因）——Task 3 的缺失 ports 测试钉住。
5. **计时缓冲替换 `last_time` 语义**：`should_log_timing` 依赖 `last_time`，环形缓冲空/满边界不得抛 IndexError——Task 4 的边界测试钉住。

---

### Task 1: PortRegistry 与 PipelineUnit 集成

**Files:**
- Create: `src/speech_to_speech/pipeline/ports.py`
- Modify: `src/speech_to_speech/api/openai_realtime/pipeline_unit.py`（`PipelineUnit` 类，L116-147）
- Modify: `src/speech_to_speech/s2s_pipeline.py`（`_build_pipeline_unit`，L652-809：注册端口与角色）
- Test: `tests/test_port_registry.py`（新建）

**Interfaces:**
- Consumes: 无（首个任务）
- Produces:
  - `PortRegistry.register_queue(name: str, queue: Queue) -> None`（重名抛 `ValueError`）
  - `PortRegistry.queue(name: str) -> Queue`（缺失抛 `KeyError`）
  - `PortRegistry.register_role(role: str, handler: Any) -> None`（重复抛 `ValueError`）
  - `PortRegistry.handler(role: str) -> Any`（缺失抛 `KeyError`）
  - `PortRegistry.roles() -> dict[str, Any]`（快照副本）
  - `PortRegistry.replace_role(role: str, handler: Any) -> None`（角色必须已存在，否则 `KeyError`；重载原位替换用）
  - `PipelineUnit.ports: PortRegistry`（Pydantic 字段，`default_factory=PortRegistry`）
  - `PipelineUnit.by_role(role: str) -> Any`（委托 `ports.handler`）

- [ ] **Step 1: 写失败测试** `tests/test_port_registry.py`

```python
from queue import Queue
import pytest
from speech_to_speech.pipeline.ports import PortRegistry

def test_queue_register_and_lookup():
    ports = PortRegistry()
    q = Queue()
    ports.register_queue("spoken_prompt", q)
    assert ports.queue("spoken_prompt") is q

def test_duplicate_queue_name_rejected():
    ports = PortRegistry()
    ports.register_queue("text_prompt", Queue())
    with pytest.raises(ValueError):
        ports.register_queue("text_prompt", Queue())

def test_missing_queue_raises_keyerror():
    with pytest.raises(KeyError):
        PortRegistry().queue("lm_processed")

def test_role_register_replace_lookup():
    ports = PortRegistry()
    old, new = object(), object()
    ports.register_role("stt", old)
    assert ports.handler("stt") is old
    ports.replace_role("stt", new)
    assert ports.handler("stt") is new
    assert ports.roles() == {"stt": new}

def test_replace_unknown_role_raises():
    with pytest.raises(KeyError):
        PortRegistry().replace_role("tts", object())
```

- [ ] **Step 2: 运行确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_port_registry.py -v`
Expected: FAIL（`ModuleNotFoundError: speech_to_speech.pipeline.ports`）

- [ ] **Step 3: 实现 `pipeline/ports.py`**

按 Interfaces 的签名实现。内部两个 dict（`_queues` / `_roles`）；`roles()` 返回 `dict(self._roles)`。无锁——注册发生在构造期单线程，`replace_role` 由重载协调器串行调用（与现状 `unit.handlers` 替换同并发模型）。文件头 docstring 说明它是设计 §7.1 的 PortRegistry，M0 只承载命名队列与角色，分接器 Tap 留 M5。

- [ ] **Step 4: 运行确认通过**

Run: `.venv\Scripts\python.exe -m pytest tests/test_port_registry.py -v`
Expected: PASS（5 个）

- [ ] **Step 5: `PipelineUnit` 加 ports 字段与 by_role**

在 `pipeline_unit.py` 的 `PipelineUnit` 中：`ports: PortRegistry = Field(default_factory=PortRegistry)`（import 自 `speech_to_speech.pipeline.ports`）；方法 `def by_role(self, role: str) -> Any: return self.ports.handler(role)`。`model_construct` 的旧测试不受影响（字段有默认值）。

- [ ] **Step 6: `_build_pipeline_unit` 注册端口与角色**

在 `s2s_pipeline.py` `_build_pipeline_unit` 内、`return PipelineUnit(...)` 之前构造 `ports = PortRegistry()`：
- 九个队列按 Global Constraints 的端口名注册；`stt_output` 注册 `stt_handler.queue_out`、`tts_output` 注册 `tts_handler.queue_out`（这两个 handler 在本函数后段经位置索引取得——Task 7 才改角色查找，此处沿用现有 `stt_handler`/`tts_handler` 局部变量）。
- 角色注册：直接用 `_build_handlers` 返回的 roles dict 逐个 `ports.register_role(role, handler)`（含可选的 transcription_notifier/visemes/diarization）。
- 修改 `_build_handlers` 返回值为 `tuple[list[Any], dict[str, Any]]`（handlers, roles），roles 在构造各 handler 时就地收集（`vad`/`stt`/`llm`/`tts`/`transcription_notifier`（如有）/`lm_processor`/`visemes`（如有）/`diarization`（如有，即 `vad.diarization_worker`））。同步更新 `_build_pipeline_unit` 的解包。`_build_handlers` 的其他调用方：先 `git grep -n "_build_handlers" -- src/ tests/` 确认并同步。
- `PipelineUnit(...)` 构造传入 `ports=ports`。

- [ ] **Step 7: 写集成测试**（追加到 `tests/test_port_registry.py`）

```python
def test_unit_by_role_delegates_to_ports():
    from speech_to_speech.api.openai_realtime.pipeline_unit import PipelineUnit
    unit = PipelineUnit.model_construct(index=0, handlers=[])
    sentinel = object()
    unit.ports.register_role("stt", sentinel)
    assert unit.by_role("stt") is sentinel
```

注意 `model_construct` 不填默认字段：此测试显式 `unit.ports = PortRegistry()` 后再注册（或在 model_construct 传 `ports=PortRegistry()`）。

- [ ] **Step 8: 跑新增测试 + 装配相关回归**

Run: `.venv\Scripts\python.exe -m pytest tests/test_port_registry.py tests/test_handler_lifecycle.py tests/test_model_reload_coordinator.py tests/test_model_reload_executor.py -v`
Expected: 全部 PASS

- [ ] **Step 9: Commit**

```bash
git add src/speech_to_speech/pipeline/ports.py src/speech_to_speech/api/openai_realtime/pipeline_unit.py src/speech_to_speech/s2s_pipeline.py tests/test_port_registry.py
git commit -m "refactor(pipeline): PortRegistry with named queues and role lookup on PipelineUnit"
```

---

### Task 2: 有界计时环形缓冲（替换 `_times`）

**Files:**
- Create: `src/speech_to_speech/pipeline/observe/__init__.py`（空）
- Create: `src/speech_to_speech/pipeline/observe/metrics.py`
- Modify: `src/speech_to_speech/baseHandler.py`（L66 `_times` 初始化、L217 append、L232-234 `last_time`）
- Test: `tests/test_observe_metrics.py`（新建）

**Interfaces:**
- Consumes: 无
- Produces:
  - `TimingRing(capacity: int = 256)`；`record(duration_s: float, ts_mono_s: float) -> None`；`snapshot() -> list[tuple[float, float]]`（按写入顺序，旧→新）；`last() -> float | None`；`p50() -> float | None`；`p95() -> float | None`（空返回 None；分位数用最近邻法，不引入依赖）
  - `BaseHandler.timings: TimingRing`（替代 `_times`；`last_time` 属性保留，语义不变）

- [ ] **Step 1: 写失败测试** `tests/test_observe_metrics.py`

```python
from speech_to_speech.pipeline.observe.metrics import TimingRing

def test_bounded_capacity_drops_oldest():
    ring = TimingRing(capacity=4)
    for i in range(6):
        ring.record(float(i), ts_mono_s=float(i))
    snap = ring.snapshot()
    assert len(snap) == 4
    assert [d for d, _ in snap] == [2.0, 3.0, 4.0, 5.0]

def test_last_and_empty():
    ring = TimingRing()
    assert ring.last() is None
    assert ring.p50() is None and ring.p95() is None
    ring.record(0.3, ts_mono_s=1.0)
    assert ring.last() == 0.3

def test_percentiles_nearest_rank():
    ring = TimingRing()
    for i in range(1, 101):
        ring.record(float(i), ts_mono_s=float(i))
    assert ring.p50() == 50.0
    assert ring.p95() == 95.0
```

- [ ] **Step 2: 运行确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_observe_metrics.py -v`
Expected: FAIL（模块不存在）

- [ ] **Step 3: 实现 `TimingRing`**

`collections.deque(maxlen=capacity)` 存 `(duration, ts)`；`p50/p95` 对 duration 排序后取 `sorted_vals[min(len-1, int(math.ceil(q * len)) - 1)]`。

- [ ] **Step 4: 运行确认通过**

Run: `.venv\Scripts\python.exe -m pytest tests/test_observe_metrics.py -v`
Expected: PASS（3 个）

- [ ] **Step 5: BaseHandler 换用 TimingRing**

`baseHandler.py`：`self._times: list[float] = []` → `self.timings = TimingRing()`；L217 `self._times.append(perf_counter() - start_time)` → `self.timings.record(perf_counter() - start_time, perf_counter())`；`last_time` 属性改为 `return self.timings.last() or 0.0`（空环返回 0.0，与"无输出时不记日志"的现状兼容——现状空列表会 IndexError，但 `should_log_timing` 只在 emit 后调用，行为等价）。先 `git grep -n "_times" -- src/ tests/` 确认无其他消费方；如有，一并改到 `timings`。

- [ ] **Step 6: 回归**

Run: `.venv\Scripts\python.exe -m pytest tests/test_observe_metrics.py tests/test_handler_lifecycle.py tests/test_handler_logging_hygiene.py tests/test_base_tts_handler.py -v`
Expected: 全部 PASS

- [ ] **Step 7: Commit**

```bash
git add src/speech_to_speech/pipeline/observe/ src/speech_to_speech/baseHandler.py tests/test_observe_metrics.py
git commit -m "refactor(handler): bounded TimingRing replaces unbounded _times list"
```

---

### Task 3: StageRebuilder 走 PortRegistry（复现并根治空队列 bug）

**Files:**
- Modify: `src/speech_to_speech/stage_rebuild.py`（全文 133 行：`_handler_kind`、`rebuild`、`_rebuild_llm`、`_build_context`、`_rewire`）
- Modify: `tests/test_stage_rebuild.py`（fixture 增加 ports；新增 4 个测试）
- Test: `tests/test_stage_rebuild.py`

**Interfaces:**
- Consumes: Task 1 的 `PortRegistry.queue(name)` / `handler(role)` / `replace_role(role, h)`；`PipelineUnit.ports`
- Produces: `StageRebuilder.rebuild(unit, stage)` 签名与返回 dict 不变；`_build_context` 改为从 ports 取队列（私有，无外部消费方）

- [ ] **Step 1: 写失败测试——复现 §17 待核实项 1**（追加到 `tests/test_stage_rebuild.py`）

先给现有 `unit` fixture 补 ports（注册 `spoken_prompt`/`stt_output`/`text_prompt`/`lm_processed`/`tts_output`/`send_audio`/`text_output` 七个 Queue，角色 `stt`/`tts`/`llm` 指向 fixture 中对应 handler；`tts_output` 注册为与 `output_queue` 不同的独立 Queue，模拟 visemes 场景的下游分叉）。fixture 参数化 `notifier: bool`：notifier 形态的 `stt_output` 是独立 Queue；bypass 形态的 `stt_output` 直接注册 text_prompt 队列对象（同一对象两个端口名，不重复注册同名）。然后：

```python
def test_rebuild_tts_reuses_real_queues_not_new_empty(unit, monkeypatch):
    captured = {}
    def fake_create(selection, context):
        captured["ctx"] = context
        return _Handler("new-tts")
    monkeypatch.setattr("speech_to_speech.stage_rebuild.create_backend_handler", fake_create)
    StageRebuilder().rebuild(unit, "tts")
    # 现状 getattr(unit, "lm_processed_queue") 为 None → or Queue() 造空队列，此断言失败
    assert captured["ctx"].queue_in is unit.ports.queue("lm_processed")
    assert captured["ctx"].queue_out is unit.ports.queue("tts_output")

def test_rebuild_asr_bypass_backend_outputs_to_text_prompt(unit_bypass, monkeypatch):
    # unit_bypass 是 bypass 形态 fixture：stt_output 端口与 text_prompt 是同一队列对象
    captured = {}
    monkeypatch.setattr("speech_to_speech.stage_rebuild.create_backend_handler",
                        lambda s, c: captured.update(ctx=c) or _Handler("new-stt"))
    monkeypatch.setattr("speech_to_speech.stage_rebuild.build_stt_handlers", lambda h, c: [h])
    StageRebuilder().rebuild(unit_bypass, "asr")
    assert captured["ctx"].queue_out is unit_bypass.ports.queue("text_prompt")

def test_rebuild_without_ports_raises(unit):
    unit.ports = PortRegistry()  # 空注册表
    with pytest.raises((KeyError, ValueError)):
        StageRebuilder().rebuild(unit, "tts")

def test_rebuild_updates_role_registry(unit, monkeypatch):
    new = _Handler("new-tts")
    monkeypatch.setattr("speech_to_speech.stage_rebuild.create_backend_handler", lambda s, c: new)
    StageRebuilder().rebuild(unit, "tts")
    assert unit.by_role("tts") is new
```

bypass 测试用独立的 `unit_bypass` fixture（与 `unit` 共享构造 helper，仅 `stt_output` 端口指向不同）。

- [ ] **Step 2: 运行确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_stage_rebuild.py -v`
Expected: 新增 4 个 FAIL（空队列断言失败 / 无 ports 时静默造新队列不抛错 / 角色未更新），原有 4 个 PASS

- [ ] **Step 3: 重构 `stage_rebuild.py`**

- 删除 `_handler_kind`；`rebuild` 中 `old = unit.by_role(target_kind)`，原位替换后 `unit.ports.replace_role(target_kind, new_handler)`；`unit.handlers` 列表替换逻辑保留（按 `old` 的 identity 找 index，不再按类名后缀）。
- `_rebuild_llm`：`lm = unit.by_role("llm")`；handler_rebuild 分支同样 `replace_role("llm", new_handler)`。
- `_build_context`：`queue_in/queue_out` 一律 `unit.ports.queue(...)`——stt: `spoken_prompt` → `stt_output`；tts: `lm_processed` → `tts_output`。**删除所有 `or Queue()` 回退**；ports 缺失让 KeyError 自然抛出（测试 3 钉住）。其余 HandlerContext 字段（stop_event/should_listen/cancel_scope 等）保持现有 getattr 读法不变。
- `_rewire` 保持现状（streaming_stt_sink 重接）。
- 重载后连线完整性：`rebuild` 返回前断言 `new_handler.queue_in is unit.ports.queue(...)` 且 `queue_out` 同理（构造即校验，失败抛 `RuntimeError("rewire integrity")`）。

- [ ] **Step 4: 运行确认通过**

Run: `.venv\Scripts\python.exe -m pytest tests/test_stage_rebuild.py tests/test_model_reload_coordinator.py tests/test_model_reload_executor.py -v`
Expected: 全部 PASS（原有 4 个 + 新增 4 个 + 重载协调器回归）

- [ ] **Step 5: Commit**

```bash
git add src/speech_to_speech/stage_rebuild.py tests/test_stage_rebuild.py
git commit -m "fix(reload): StageRebuilder reads real queues from PortRegistry, no silent empty-queue fallback"
```

---

### Task 4: node_id / unit_index 注入与事件标记

**Files:**
- Modify: `src/speech_to_speech/pipeline/events.py`（`PipelineEvent` 基类 L27-34）
- Modify: `src/speech_to_speech/baseHandler.py`（`__init__`、`_run_loop` emit 分支）
- Modify: `src/speech_to_speech/s2s_pipeline.py`（`_build_pipeline_unit` 的 handler 属性注入循环 L730-732）
- Test: `tests/test_node_identity.py`（新建）

**Interfaces:**
- Consumes: Task 1 的角色映射（`_build_handlers` 返回的 roles dict）
- Produces:
  - `PipelineEvent.node_id: str | None = Field(default=None, exclude=True)`
  - `BaseHandler.node_id: str | None`、`BaseHandler.unit_index: int | None`（构造期默认 None）
  - 装配后每个 handler 的 `node_id` == 其角色名；`unit_index` == unit.index

- [ ] **Step 1: 写失败测试** `tests/test_node_identity.py`

```python
from speech_to_speech.pipeline.events import SpeechStartedEvent, TranscriptionCompletedEvent

def test_event_node_id_excluded_from_serialization():
    ev = SpeechStartedEvent(turn_id="t1")
    ev.node_id = "vad"
    dumped = ev.model_dump()
    assert "node_id" not in dumped
    assert ev.model_dump_json() == SpeechStartedEvent(turn_id="t1").model_dump_json()

def test_base_handler_defaults():
    from speech_to_speech.baseHandler import BaseHandler
    from queue import Queue
    from threading import Event
    h = BaseHandler(Event(), Queue(), Queue())
    assert h.node_id is None and h.unit_index is None
```

另写一个 emit 标记测试：构造最小 `BaseHandler` 子类（`process` yield 一个 `SpeechStartedEvent`），喂入一个普通 item 后跑一轮 `_run_loop`（用 PIPELINE_END 哨兵收尾），断言 `queue_out` 中事件的 `node_id` 等于 handler 的 `node_id`。参考 `tests/test_handler_lifecycle.py` 的线程驱动写法。

- [ ] **Step 2: 运行确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_node_identity.py -v`
Expected: FAIL（属性/字段不存在）

- [ ] **Step 3: 实现**

- `events.py` 基类加 `node_id: str | None = Field(default=None, exclude=True)`。
- `baseHandler.py` `__init__` 加 `self.node_id: str | None = None`、`self.unit_index: int | None = None`；`_run_loop` 的两处 `self.queue_out.put(...)`（emit 分支 L225 与 `process_pipeline_event` 分支 L208）前，对 `PipelineEvent` 实例且 `node_id is None` 时盖上 `self.node_id`（已有值不覆盖——保留最早来源节点）。
- `_build_pipeline_unit` 现有 `for h in handlers: h.pipeline_index = index; h.turn_latency_store = ...` 循环中，用 Task 1 的 roles dict 反查设置 `h.node_id`（不在 roles 中的 handler 保持 None）与 `h.unit_index = index`。

- [ ] **Step 4: 运行确认通过 + 协议回归**

Run: `.venv\Scripts\python.exe -m pytest tests/test_node_identity.py tests/openai_realtime/ -v`
Expected: 全部 PASS（realtime 协议测试保证事件序列化不变）

- [ ] **Step 5: Commit**

```bash
git add src/speech_to_speech/pipeline/events.py src/speech_to_speech/baseHandler.py src/speech_to_speech/s2s_pipeline.py tests/test_node_identity.py
git commit -m "feat(pipeline): node_id/unit_index identity on handlers, excluded from wire protocol"
```

---

### Task 5: drop_stale / node_error 计数器

**Files:**
- Modify: `src/speech_to_speech/baseHandler.py`（`__init__`、`_run_loop` L201-202 与 L229-230）
- Test: `tests/test_handler_counters.py`（新建）

**Interfaces:**
- Consumes: Task 4 后的 BaseHandler
- Produces: `BaseHandler.drop_stale_count: int`、`BaseHandler.node_error_count: int`、`BaseHandler.last_error_summary: str | None`（初始 0 / 0 / None；M5 采样器消费）

- [ ] **Step 1: 写失败测试** `tests/test_handler_counters.py`

三个测试，均用最小 BaseHandler 子类 + 哨兵收尾驱动 `_run_loop`（同 Task 4 的驱动方式）：
1. `test_drop_stale_counts_rejected_input`：子类 `should_process_input` 恒 False；喂 2 个 item + PIPELINE_END；断言 `drop_stale_count == 2` 且 `queue_out` 无业务输出（行为不变）。
2. `test_node_error_counts_and_keeps_swallowing`：子类 `process` 抛 `RuntimeError("boom")`；喂 1 个 item + PIPELINE_END；断言 `node_error_count == 1`、`last_error_summary` 含 "boom"、线程正常退出且 `queue_out` 收到 PIPELINE_END（**异常仍被吞，不向上抛**——行为保持）。
3. `test_counters_start_zero`：新建 handler 断言两计数为 0、summary 为 None。

- [ ] **Step 2: 运行确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_handler_counters.py -v`
Expected: FAIL（属性不存在）

- [ ] **Step 3: 实现**

`__init__` 初始化三属性；`_run_loop` 的 `if not self.should_process_input(typed_item): continue` 改为先 `self.drop_stale_count += 1` 再 continue；异常分支在 `log_exception` 后加 `self.node_error_count += 1; self.last_error_summary = f"{type(exc).__name__}: {exc}"[:200]`。**不改**异常处理其余逻辑。

- [ ] **Step 4: 运行确认通过**

Run: `.venv\Scripts\python.exe -m pytest tests/test_handler_counters.py tests/test_handler_lifecycle.py tests/test_handler_logging_hygiene.py -v`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add src/speech_to_speech/baseHandler.py tests/test_handler_counters.py
git commit -m "feat(handler): drop_stale/node_error counters without behavior change"
```

---

### Task 6: VAD 进后端注册表

**Files:**
- Modify: `src/speech_to_speech/backend_registry.py`（`BackendKind` L69；新增 VAD specs 与注册表，仿现有 stt/llm/tts 注册段）
- Test: `tests/test_backend_registry.py`（追加）

**Interfaces:**
- Consumes: `VADHandlerArguments`（`arguments_classes/vad_arguments.py`）、`VADHandler`（`VAD/vad_handler.py`）
- Produces: `BackendKind` 含 `"vad"`；`VAD_BACKENDS: dict[str, BackendSpec]`（键 `silero` / `firered`）；`get_vad_backend(name) -> BackendSpec`（若现有 stt/llm/tts 有统一查找函数则并入该函数，先 grep `def get_.*backend|_REGISTRY` 确认现有模式再决定）

- [ ] **Step 1: 写失败测试**（追加到 `tests/test_backend_registry.py`）

```python
def test_vad_kind_registered():
    from speech_to_speech.backend_registry import VAD_BACKENDS
    assert set(VAD_BACKENDS) == {"silero", "firered"}
    assert all(spec.kind == "vad" for spec in VAD_BACKENDS.values())

def test_vad_spec_config_type_and_normalize():
    from speech_to_speech.arguments_classes.vad_arguments import VADHandlerArguments
    from speech_to_speech.backend_registry import VAD_BACKENDS
    spec = VAD_BACKENDS["silero"]
    assert spec.config_type is VADHandlerArguments
    cfg = spec.normalize(VADHandlerArguments())
    assert isinstance(cfg, dict)
```

工厂测试：monkeypatch `VADHandler` 为记录构造参数的 fake，调 `spec.create_handler(ctx, cfg)`，断言 fake 收到的 `queue_in/queue_out` 来自 ctx、setup_kwargs 含 should_listen 与 text_output_queue（不加载真实模型）。

- [ ] **Step 2: 运行确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_backend_registry.py -v -k vad`
Expected: FAIL（`VAD_BACKENDS` 不存在）

- [ ] **Step 3: 实现**

- `BackendKind = Literal["stt", "llm", "tts", "vad"]`。
- 两个 `BackendSpec`：`config_type=VADHandlerArguments`；`create_handler` 工厂包装现有 `VADHandler(stop_event, queue_in=ctx.queue_in, queue_out=ctx.queue_out, setup_args=(ctx.should_listen,), setup_kwargs={**cfg, "text_output_queue": ctx.text_output_queue, "speculative_turns": ctx.speculative_turns})`——与 `_build_handlers` L457-470 的现有构造完全一致（先读 `VAD/vad_handler.py` 的 setup 签名确认 kwargs 名）。firered 的 `required_extra="fireredvad"`（与 vad_arguments.py 帮助文案一致，先核对 pyproject 的 extra 名）。
- **不修改** `_build_handlers` 的 VAD 构造路径（Global Constraints）。
- 检查 `BackendKind` 的全部消费方（`git grep -n "BackendKind" -- src/`）：config.py 的 kind 校验、console 结构校验等若用字面量集合需同步接受 "vad"——只改引擎侧；console 侧对齐属 M1，不在本任务。

- [ ] **Step 4: 运行确认通过 + 注册表全量回归**

Run: `.venv\Scripts\python.exe -m pytest tests/test_backend_registry.py tests/test_model_registry.py -v`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add src/speech_to_speech/backend_registry.py tests/test_backend_registry.py
git commit -m "feat(registry): VAD backends enter BackendSpec registry (assembly switch deferred to M2)"
```

---

### Task 7: 位置索引与 isinstance 扫描改角色查找

**Files:**
- Modify: `src/speech_to_speech/s2s_pipeline.py`（`_build_pipeline_unit` L734-745 位置索引；`build_pipeline` L874-879 LiveKit 扫描）
- Modify: `src/speech_to_speech/embedded_ser.py`（`_pool_sensevoice_handler` L175-180）
- Test: `tests/test_role_lookup.py`（新建）

**Interfaces:**
- Consumes: Task 1 的 `unit.by_role` / `ports.roles()`
- Produces: 无新接口（纯替换内部查找方式，外部行为不变）

- [ ] **Step 1: 写失败测试** `tests/test_role_lookup.py`

```python
from types import SimpleNamespace
from speech_to_speech.api.openai_realtime.pipeline_unit import PipelineUnit
from speech_to_speech.pipeline.ports import PortRegistry
from speech_to_speech.embedded_ser import _pool_sensevoice_handler

def _unit_with_stt(stt_handler, decoys=()):
    ports = PortRegistry()
    ports.register_role("stt", stt_handler)
    # handlers 列表故意乱序：干扰项在前，真实 stt 在后
    return PipelineUnit.model_construct(index=0, handlers=[*decoys, stt_handler], ports=ports)

def test_pool_sensevoice_handler_uses_role():
    sensevoice = type("SenseVoiceSTTHandler", (), {})()
    decoy = type("SenseVoiceSTTHandler", (), {})()  # 同名但不在 stt 角色上
    unit = _unit_with_stt(sensevoice, decoys=[decoy])
    assert _pool_sensevoice_handler([unit]) is sensevoice

def test_pool_sensevoice_handler_none_when_stt_not_sensevoice():
    other = type("Qwen3ASRSTTHandler", (), {})()
    decoy = type("SenseVoiceSTTHandler", (), {})()
    unit = _unit_with_stt(other, decoys=[decoy])
    assert _pool_sensevoice_handler([unit]) is None
```

现状按列表顺序扫描会先命中 decoy，两个测试均 FAIL；改角色查找后 PASS。

- [ ] **Step 2: 运行确认失败**

Run: `.venv\Scripts\python.exe -m pytest tests/test_role_lookup.py -v`
Expected: FAIL（现状按列表扫描，乱序/干扰项场景命中错误对象或 None）

- [ ] **Step 3: 替换三处查找**

- `_build_pipeline_unit`：删除 `tts_index = -2 if ... else -1` 与 `stt_index` 计算，改用 Task 1 的 roles dict：`stt_handler = roles["stt"]`、`tts_handler = roles["tts"]`（此处 unit 尚未构造）。
- `build_pipeline` LiveKit 段：`for unit in pool: handler = unit.by_role("stt"); livekit_runtime.attach_stt_handler(SttHandlerAdapter(handler, handler_sample_rate))`——删除 isinstance 扫描与 break；保留 `BaseSTTHandler` import 仅当 SttHandlerAdapter 仍需要（先查 asr_provider.py）。
- `embedded_ser._pool_sensevoice_handler`：`for unit in pool or []: h = unit.ports.handler("stt") if ... `——用 `getattr(unit, "ports", None)` 容错（pool 可能含无 ports 的 fake），取 stt 角色后判 `type(h).__name__ == "SenseVoiceSTTHandler"`。
- 全库扫尾：`git grep -n "unit.handlers\|\.handlers\[" -- src/speech_to_speech/` 列出其余消费点；属于位置/扫描耦合的（如 `reload_assembly.py`、`model_reload.py`）在本任务一并改角色查找；属于合法遍历（ThreadManager 托管、stop 级联）的保留并在 commit message 注明清单。

- [ ] **Step 4: 运行确认通过 + 广回归**

Run: `.venv\Scripts\python.exe -m pytest tests/test_role_lookup.py tests/test_stage_rebuild.py tests/test_model_reload_coordinator.py tests/test_model_reload_executor.py tests/test_handler_lifecycle.py -v`
Expected: 全部 PASS

- [ ] **Step 5: Commit**

```bash
git add src/speech_to_speech/s2s_pipeline.py src/speech_to_speech/embedded_ser.py tests/test_role_lookup.py
git commit -m "refactor(pipeline): role lookup replaces positional index and isinstance scans"
```

（若 Step 3 扫尾改动了 reload_assembly.py / model_reload.py，一并 add。）

---

### Task 8: M0 验收门槛（全量测试 + eval + 真实会话冒烟）

**Files:**
- 无代码改动（验证任务；发现问题回到对应 Task 修复后重跑）

**Interfaces:**
- Consumes: Task 1-7 全部产出
- Produces: M0 验收证据（测试输出、eval compare 报告、冒烟记录）

- [ ] **Step 1: 全量单测**

Run: `.venv\Scripts\python.exe -m pytest tests/ -x -q`
Expected: 全绿。需要模型权重/GPU 的测试若在本机跳过，记录跳过清单并与 main 分支的跳过清单比对一致。

- [ ] **Step 2: Big Bench Audio eval（AGENTS.md 音频路径门槛）**

按 `docs/vibe-checks.md#big-bench-audio`：先 `python -m speech_to_speech.evals.big_bench_audio run --dry-run` 确认环境；对 main 与本分支各跑一份报告（命令与 subset 以该文档为准），然后 `python -m speech_to_speech.evals.big_bench_audio compare <main报告> <branch报告>`。
Expected: 无回归（分数差异在该文档声明的噪声带内）。M0 是行为保持重构，任何系统性下降都视为回归，回到 Task 3/7 排查。

- [ ] **Step 3: 真实会话冒烟（含重载路径）**

启动本地 pipeline（现有启动方式，见 `docs/vibe-checks.md` 的 fake-speech/server-config 流程或 `build_local_pipeline` 入口）：
1. 一轮正常语音对话：speech_started → 转写 → 回复 → 音频播放正常。
2. 触发一次 TTS 模型重载（console 或 agent 命令，现有 `model_reload` 路径），重载后再对话一轮——验证 Task 3 修复后音频链路完整（**这是 §17 待核实项 1 的运行时确认**）。
3. 开启 visemes 的配置重复第 2 步（若本机有 STV 权重；无则记录跳过，Task 3 单测已覆盖）。
Expected: 三步均正常；重载后无"空队列静默"症状（重载后无输出）。

- [ ] **Step 4: 记录验收结论**

把 Step 1-3 的结果（测试数/跳过清单、eval compare 摘要、冒烟结论）追加到本计划文件末尾的"验收记录"节。若有跳过项，注明原因与补验条件。

- [ ] **Step 5: Commit（仅计划文件）**

```bash
git add docs/superpowers/plans/2026-11-28-m0-engine-refactor.md
git commit -m "docs(plans): M0 acceptance evidence"
```

---

## 验收记录

执行日期：2026-11-28/29，分支 `feat/console-settings-align`，基线 `93e19792`（M0 前最后一个提交），
M0 提交范围 `8d125dee..2c8f9fe4`（Task 1–7，每个 Task 一个提交，均按显式路径提交）。

### 实施与计划的偏差

| Task | 偏差 | 原因 |
|---|---|---|
| 2 | 额外改 `STT/openai_compatible_handler.py`（`_times` 的第二个写入方）及 7 个测试 | 计划只列了 `baseHandler.py`；按 `object.__new__` 构造 handler 的测试手工赋值 `_times` |
| 3 | LLM 分支一并修复（`text_prompt → lm_response`）；`PipelineUnit` 新增 `stop_event` / `speculative_turns` 字段；重建继承装配期回注属性；角色查找取代类名后缀扫描；连线完整性断言 | 原 `_build_context` 三个分支全部接到新建空队列（LLM 甚至接到发送队列）；`getattr(unit, "stop_event"/"speculative_turns")` 同样取不到 |
| 4 | 额外覆盖 11 处直接 `text_output_queue.put(...)` 的站点（VAD 5、TranscriptionNotifier 3、LMOutputProcessor 2、AudioInputNotifier 1） | 这些旁路事件不经过 `_run_loop`，否则 `speech_started/stopped`、partial transcription 拿不到 `node_id` |
| 5 | 计数器用类属性作默认值 | 未经 `__init__` 的 handler 也要能安全自增 |
| 7 | LiveKit 扫描的第二处（`configured_runtime.py`）一并替换 | 计划只列了 `s2s_pipeline.py` 一处 |

### Step 1 全量单测

命令：`python -m pytest tests/ -q --tb=no -p no:cacheprovider -rfEs`（基线在临时 worktree 中以 `PYTHONPATH` 指向其 `src` 运行）。

| | failed | passed | skipped |
|---|---|---|---|
| 基线 `93e19792` | 452 | 4170 | 15 |
| HEAD `2c8f9fe4` | 444 | 4230 | 15 |

- **HEAD 上不存在任何基线没有的 FAILED/ERROR。**
- "全绿"预期不成立：分支在 M0 之前已有约 450 个失败（集中在 `test_responses_api_language_model.py` 的
  `_build_audio_optional_kwargs` 签名不匹配、`monitor` 属性缺失等），与 M0 无关，未在本计划处理。
- 跳过清单两边逐条一致（缺可选依赖：`faster_whisper`、`kittenml`、`ChatTTS`、mlx；需外部凭据/权重：
  MiniMax live、FARSI_ASR_TEST_AUDIO、PHONON_TEST_CHECKPOINT；POSIX 终端）。
- 仅基线失败的 8 个用例（`test_sensevoice_*`，HTTP 500 而非 200/409）在 HEAD 通过；SenseVoice 代码未被 M0 改动，
  推测与临时 worktree 缺少未跟踪资源有关，未进一步归因。
- 已知抖动（基线与 HEAD 都会随机失败，单独重跑通过）：`test_openai_stt_lifecycle.py` 3–4 例、
  `test_llm_proxy.py::TestStreamingPassthrough` 2 例。

### Step 2 Big Bench Audio — 未执行（阻塞）

- `run --dry-run` 通过：网络可达，`vibe` 子集 40 题元数据加载正常。
- 真实运行未做：默认 LLM 走 HF Inference Providers，需要 `HF_TOKEN`（本机未设置）；使用其他付费端点涉及费用与凭据，需人工决定。
- 补验条件：提供可用的 LLM 端点与凭据后，对基线与 HEAD 各跑 `--subset vibe --limit 40`，再 `compare`。

### Step 3 真实会话冒烟（含重载路径）— 未执行（阻塞），且已证实重载链路存在两处缺陷

真实会话同样需要 LLM，未执行。改用进程内复现（真实 `BaseHandler` 线程 + 假阶段工厂 + 真实
`ReloadExecutor` / `StageRebuilder`）验证重载路径，结论：

1. **Task 3 的接线修复生效**：重建出的 handler 连接到 unit 的真实队列。
2. **`BaseHandler.retire()` 会 `self.stop_event.set()`，而同一 unit 的所有 handler 共用这一个事件** →
   退役一个 handler 等于停掉整个 unit。该缺陷在 M0 之前即存在。
3. **重建出的 handler 从未被注册或启动线程**：`ThreadManagerLifecycle` 在 `src/` 中没有调用方，
   `ReloadExecutor` 只调用 `rebuild`。
4. 净效果：`model_reload` 回执 `status=succeeded, ready=True` 并解除维护态，但该 unit 此后不再有任何输出。
   复现输出：重载后 `unit.stop_event.is_set() == True`，新 handler 线程未启动，喂入数据 3 秒无输出。

这两处属于行为变更（线程生命周期归属、旧模型资源释放、`ThreadManager` 簿记），超出本计划"行为保持重构"的边界，
**未在 M0 中修复**，待决策后作为 M0.1 处理。Step 3.3（visemes）同样未执行。

### M0.1 修复与验收（2026-11-29）

修复上述两处重载链路缺陷（提交 `680e4fb1`，分支 `feat/console-settings-align`，仅提交 7 个文件）。

**修复内容：**
1. `BaseHandler.retire()` 不再 `self.stop_event.set()`（停整个 unit），改为把 `self.stop_event` 替换为一个已置位的私有 `Event`，只让本 handler 线程退出；`run()` 开头记录 `self.thread`。
2. 重建出的 handler 真正启动：新增 `RebuildLauncher` protocol（`launch(handler)`）；`ThreadManagerLifecycle`（flag 模式）与 `ConfiguredRuntime`（file 模式）各实现 `launch()`，并在 `start()` 把新线程追加到 `manager.threads`，使 `ThreadManager.stop()/wait()` 能 join 重建线程。
3. `StageRebuilder` 拆出 `_retire(old)`（退役 + 有界 join，先释放旧模型再加载新模型）和 `_launch(new)`；`build_reload_provider(pool, lifecycle=...)` 接受可选 lifecycle，传 `None` 时只接线不运行（warning 日志）。

**测试：** `tests/test_reload_lifecycle.py`（10 例）覆盖 retire 只停本线程、flag 模式重建后线程存活、旧线程 join 在加载新模型前完成、LLM 重建、file 模式 launch、launch 状态守卫、provider 接线。全绿（`10 passed`）；ruff 在触及文件上无告警（顺带修掉 M0 遗留的 `configured_runtime.py` / `s2s_pipeline.py` 两处 I001 导入排序告警）。

**回归比对：** 范围 `tests/openai_realtime` 及相关 13 个目录，`-q --tb=no -rfEs`；基线失败集自校验 409/409 通过。结果 `87 failed, 1291 passed, 4 skipped`——**所有 87 个失败均落在基线失败集内，无新增 FAILED/ERROR**。跳过 2 项为既有的 `no tool call to cancel` / `POSIX terminal mode`。

**未执行（与 M0 同阻塞项）：** Big Bench Audio eval 与真实会话冒烟仍需可用的 LLM 端点与凭据（`HF_TOKEN` 未设置）；M0.1 用进程内复现（真实 `BaseHandler` 线程 + 假阶段工厂 + 真实 `ReloadExecutor`/`StageRebuilder`）替代运行时确认，已由 `tests/test_reload_lifecycle.py` 钉住重载后线程存活与旧线程 join。

### 遗留的类名扫描（未在 M0 处理）

`emotion_local_service.py:99`（`SenseVoiceSTTHandler`）、`visemes_routes.py:68`（`Wav2Vec2STVHandler`）、
`voiceprint/service.py:108`（`Qwen3TTSHandler`）仍按类名扫描 `unit.handlers`。前两者与 emotion / visemes 相关，
留待对应里程碑改为角色查找。

### ruff

M0 触及且由 M0 新增/改动的行无新增告警。`s2s_pipeline.py`、`configured_runtime.py` 各有一处既有的导入排序告警（I001），未改动。

## 范围外（后续里程碑，勿在本计划实现）

- M1：schema_version 2、lift_v1_to_v2、collect_diagnostics、v2 失败策略运行期强制（R2 的 `response_context_for` 钩子）
- M2：`/internal/catalog|graph|validate` 端点、按图装配器（含 VAD 构造切换到注册表工厂）
- M3+：console 草稿表、编辑器、SSE 观测、回放/干跑
- 分接器 Tap、采样器、镜像队列（M5）；`pipeline/observe/` 在 M0 只有 metrics.py