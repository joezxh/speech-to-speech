# 音色库全功能维护模块 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 补齐 console 音色库 CRUD 的编辑缺口，把音色→pipeline 模型的兼容性地图收敛为运行时注册单一真源，并提供标准化绑定/按会话声纹接口，全程兼容现有 VoicesView。

**Architecture:** 运行时 `BackendSpec.capabilities` 新增 `VoiceCapability` 声明（单一真源）；console `/voices/backends` 经 `openai↔openai_compatible` 标签桥接从注册表派生，删除三份硬编码副本；新增 `POST /voices/{id}/bind`（配置补丁 + 会话声纹参数 + 兼容性校验）与 `PATCH /voices/{id}`（元数据编辑 + 可选重传音频，原子交换、已发布版本 live 生效）；前端 `voice-refs` 改消费接口、VoicesView 接入编辑。

**Tech Stack:** Python 3.11+ / FastAPI / SQLAlchemy（console 后端）；Python（运行时 `speech_to_speech` 包）；Vue 3 + TypeScript + Pinia + ant-design-vue（console 前端）；pytest（后端/运行时）、vitest（前端）。

**Spec:** [docs/superpowers/specs/2026-12-01-voice-library-crud-and-binding-design.md](file:///d:/work/qwen-audio-agent/speech-to-speech-src/docs/superpowers/specs/2026-12-01-voice-library-crud-and-binding-design.md)

## Global Constraints

- 不新增数据库表；现有 `backend='openai_compatible'` 数据行不改值、不迁移（spec §3）。
- `VoiceRow` / `/voices/backends` 响应字段只增不减，向后兼容（spec §6.7）。
- 前端 `voice-refs` 导出函数签名（`bindings`/`bindPatch`/`conflicts`/`selectable`/`voiceSlot`/`slotKey`/`voiceIdIn`）不变，`ParamsView`/`VoicePicker` 零改动（spec §6.6、§6.7）。
- 编辑音频走「临时文件 → 原子 rename」，重算窗口期旧文件仍可读；失败回滚、不抛半成品（spec §6.5）。
- 不为 per-session 改 pipeline handler；`sessionParams` 只产出 handler 已消费的 `audio.output.voice`（spec §6.4）。
- console 后端 import `speech_to_speech.backend_registry` 走 lazy + 进程内缓存（spec §8.2）。
- 仓库规则：分支名/PR 标题不含 `codex`；不提交 `dist/` 等构建产物；不主动 merge 到 main。

## Review Focus

1. **旧数据兼容**：现有 `backend='openai_compatible'` 的音色行在新派生逻辑下仍能 `bind`/`edit`/出现在 `/voices` 列表——标签桥接必须双向覆盖，不能让 openai 行变成 `unsupported_source`。
2. **重算并发安全**：编辑音频的原子交换在 Windows 下 `os.replace` 失败时，旧文件与旧状态必须完整保留、返回错误而非半成品。
3. **per-session 边界不撒谎**：`bind?target=session` 对无法在会话层表达的 source×backend（如 firered clone 需 ref_text）必须返回 `no_session_voice`，不能返回一个 handler 会忽略的参数。
4. **能力声明与 handler 不脱节**：`VoiceCapability.bindings` 里声明的每个 field 必须真实存在于对应 backend 的 `config_type`（arguments class），否则前端会写出无效配置。
5. **前端不回归**：`voice-refs` 切到接口数据源后，首次调用尚未拉取完成时 `bindings()` 返回空（而非抛错），`ParamsView` 渲染不崩溃；`VoicesView` 现有筛选/创建/试听/复制/删除交互不变。

---

## File Structure

**运行时（单一真源）**
- Modify: `src/speech_to_speech/backend_registry.py` — 加 `VoiceCapability`、挂到 `BackendCapabilities`、在 `TTS_BACKENDS` 各项声明、暴露 `voice_capabilities()`。
- Test: `tests/test_backend_registry.py`（扩展现有）。
- Create: `tests/test_voice_binding_compat.py` — 无 GPU 兼容性契约测试。

**console 后端**
- Modify: `console/backend/app/services/bas_voice_service.py` — 注册表桥接 + `backends()` 派生 + 删除硬编码 + 新增 `bind()`/`update()`。
- Modify: `console/backend/app/routers/bas_voices.py` — 新增 `PATCH /voices/{id}` 与 `POST /voices/{id}/bind` 路由；编辑音频的后台预计算复用 `_precompute`（需支持临时产物路径，见 Task 4）。
- Modify: `console/backend/app/schemas/bas_voice.py` — 新增 `BasVoiceBindRequest` schema。
- Modify: `console/backend/app/services/bas_voice_precompute.py` — `run()` 增加可选输出子路径，使产物写到 `.new` 临时文件（或由调用方 rename）。
- Test: `console/backend/tests/unit/test_voice_service.py`（扩展）、`console/backend/tests/integration/test_voices.py`（扩展）。

**console 前端**
- Modify: `console/frontend/src/types/voice-library.ts` — 加 `UpdateVoiceForm`、`VoiceBindResult`。
- Modify: `console/frontend/src/api/voices.ts` — 加 `updateVoice`、`bindVoice`。
- Modify: `console/frontend/src/utils/voice-refs.ts` — 移除硬编码 `BINDINGS`/`SPEAKER_ON_CLONE`/`SLOTS`，改消费 `listVoiceBackends()` 缓存。
- Modify: `console/frontend/src/stores/voices.ts` — 加 `update` action。
- Create: `console/frontend/src/components/VoiceEditDialog.vue`。
- Modify: `console/frontend/src/components/VoiceLibraryTable.vue` — 操作列加「编辑」按钮，emit `edit`。
- Modify: `console/frontend/src/views/VoicesView.vue` — 接 `edit` 事件、打开编辑对话框。
- Modify: `console/frontend/src/i18n/locales/{zh-CN,en-US}/voices.ts` — 补文案。
- Test: `console/frontend/src/utils/__tests__/voice-refs.spec.ts`（若不存在则创建）、store/dialog 单测。

---

### Task 1: 运行时 — BackendSpec 音色能力声明（单一真源）

**Files:**
- Modify: `src/speech_to_speech/backend_registry.py`
- Test: `tests/test_backend_registry.py`

**Interfaces:**
- Produces: `VoiceCapability` dataclass（frozen）；`BackendCapabilities` 新增字段 `voice: VoiceCapability`；模块函数 `voice_capabilities() -> dict[str, VoiceCapability]`（返回 `{backend_name: capability}`，进程内缓存）。

- [ ] **Step 1: 写失败测试 — `voice_capabilities()` 导出与字段存在性**

在 `tests/test_backend_registry.py` 末尾追加：

```python
def test_voice_capabilities_exposed_and_backed_by_config_fields():
    from speech_to_speech.backend_registry import voice_capabilities
    caps = voice_capabilities()
    # 至少声明已 catalogued 的四个 TTS backend
    for backend in ("qwen3", "openai", "kokoro", "firered-tts3"):
        assert backend in caps, backend
    # qwen3 必须声明 clone + precompute
    q = caps["qwen3"]
    assert "clone" in q.supported_sources
    assert q.supports_precompute is True
    assert q.bindings["clone"]["refSpk"] == "qwen3_tts_ref_spk"
    # openai 无克隆
    assert "clone" not in caps["openai"].supported_sources
    # 声明的每个 field 都在对应 arguments class 里（不脱节）
    from speech_to_speech.backend_registry import TTS_BACKENDS
    for name, cap in caps.items():
        spec = TTS_BACKENDS[name]
        config_fields = {f.name for f in fields(spec.config_type)}
        for source_map in cap.bindings.values():
            for field in source_map.values():
                assert field in config_fields, f"{name}: {field} not in {spec.config_type.__name__}"
```

（`fields` 从 `dataclasses` import；若测试文件已有 import 则复用。）

- [ ] **Step 2: 运行测试，确认失败**

Run: `python -m pytest tests/test_backend_registry.py::test_voice_capabilities_exposed_and_backed_by_config_fields -v`
Expected: FAIL（`voice_capabilities` 未定义 / `BackendCapabilities` 无 `voice`）。

- [ ] **Step 3: 实现 `VoiceCapability`、扩展 `BackendCapabilities`、在 `TTS_BACKENDS` 声明、暴露 `voice_capabilities()`**

在 `backend_registry.py`：
- 紧邻 `BackendCapabilities` 上方定义 `@dataclass(frozen=True) class VoiceCapability`，字段：`supported_sources: tuple[str, ...] = ()`、`bindings: dict[str, dict[str, str]] = field(default_factory=dict)`、`supports_precompute: bool = False`、`clear_speaker_on_clone: str | None = None`、`notes: str = ""`。需 `from dataclasses import field`（已 import `dataclass`，确认 `field` 已导入；未导入则补）。
- `BackendCapabilities` 加 `voice: VoiceCapability = field(default_factory=VoiceCapability)`。
- 在 `TTS_BACKENDS` 列表中，为 `qwen3`、`openai`、`kokoro`、`firered-tts3` 四个 BackendSpec 加 `capabilities=BackendCapabilities(voice=VoiceCapability(...))`，声明内容严格对齐 spec §4 表：
  - qwen3: `supported_sources=("builtin","clone","design")`, `bindings={"builtin":{"speaker":"qwen3_tts_speaker"},"clone":{"refAudio":"qwen3_tts_ref_audio","refText":"qwen3_tts_ref_text","refSpk":"qwen3_tts_ref_spk","refRvq":"qwen3_tts_ref_rvq"},"design":{"instruct":"qwen3_tts_instruct"}}`, `supports_precompute=True`, `clear_speaker_on_clone="qwen3_tts_speaker"`, `notes="ggml falls back to ref_audio"`。
  - openai: `supported_sources=("builtin","design")`, `bindings={"builtin":{"speaker":"openai_tts_voice"},"design":{"instruct":"openai_tts_instructions","taskType":"openai_tts_task_type"}}`, `notes="console label: openai_compatible"`。
  - kokoro: `supported_sources=("builtin",)`, `bindings={"builtin":{"speaker":"kokoro_voice","language":"kokoro_lang_code"}}`。
  - firered-tts3: `supported_sources=("clone",)`, `bindings={"clone":{"refAudio":"firered_tts3_ref_audio","refText":"firered_tts3_ref_text"}}`, `notes="no builtin voices"`。
- 文件末尾（`TTS_BACKENDS` 之后）加：
  ```python
  _VOICE_CAPS_CACHE: dict[str, VoiceCapability] | None = None
  def voice_capabilities() -> dict[str, VoiceCapability]:
      global _VOICE_CAPS_CACHE
      if _VOICE_CAPS_CACHE is None:
          _VOICE_CAPS_CACHE = {name: spec.capabilities.voice for name, spec in TTS_BACKENDS.items() if spec.capabilities.voice.supported_sources}
      return _VOICE_CAPS_CACHE
  ```
  （`voxcpm` 暂不声明 → 不出现在结果里，符合 spec §8.1 待定；Task 2 会把 registry 未声明但目录 present 的 backend 标 `catalogued:false`。）

- [ ] **Step 4: 运行测试，确认通过**

Run: `python -m pytest tests/test_backend_registry.py -v`
Expected: 全 PASS（含原有测试 + 新增）。

- [ ] **Step 5: 提交**

```bash
git add src/speech_to_speech/backend_registry.py tests/test_backend_registry.py
git commit -m "feat(registry): declare TTS voice capabilities on BackendSpec"
```

---

### Task 2: console 后端 — `/voices/backends` 由注册表派生 + 标签桥接（删除硬编码）

**Files:**
- Modify: `console/backend/app/services/bas_voice_service.py`
- Test: `console/backend/tests/unit/test_voice_service.py`

**Interfaces:**
- Consumes: `speech_to_speech.backend_registry.voice_capabilities()`（Task 1）。
- Produces: `backends()` 输出形状不变；`bindings(source, backend)` 签名不变；新增模块常量 `REGISTRY_TO_CONSOLE: dict[str,str] = {"openai":"openai_compatible"}` 与反向 `_console_to_registry(backend)`。

- [ ] **Step 1: 写失败测试 — 标签桥接 + backends 派生（mock 注册表）**

在 `test_voice_service.py` 追加（用 monkeypatch mock 注册表，避免真实 import 开销）：

```python
def test_backends_derived_from_registry_with_label_bridge(monkeypatch):
    import app.services.bas_voice_service as svc
    fake = {
        "qwen3": types.SimpleNamespace(
            supported_sources=("builtin","clone"),
            bindings={"builtin":{"speaker":"qwen3_tts_speaker"},"clone":{"refAudio":"qwen3_tts_ref_audio","refText":"qwen3_tts_ref_text","refSpk":"qwen3_tts_ref_spk","refRvq":"qwen3_tts_ref_rvq"}},
            supports_precompute=True, clear_speaker_on_clone="qwen3_tts_speaker", notes=""),
        "openai": types.SimpleNamespace(
            supported_sources=("builtin",), bindings={"builtin":{"speaker":"openai_tts_voice"}},
            supports_precompute=False, clear_speaker_on_clone=None, notes="console label: openai_compatible"),
    }
    monkeypatch.setattr(svc, "_voice_caps", lambda: fake, raising=False)
    monkeypatch.setattr(svc, "catalog_service", types.SimpleNamespace(load=lambda: types.SimpleNamespace(entries=[])))
    rows = {r["backend"]: r for r in svc.backends()["list"]}
    assert "qwen3" in rows and rows["qwen3"]["catalogued"] is False  # 目录未 present
    assert "openai_compatible" in rows  # 标签桥接：registry openai → console openai_compatible
    assert rows["openai_compatible"]["sources"] == ["builtin"]
    # 旧硬编码 B4 列表不应再出现（如 minimax 不在 fake 里）
    assert "minimax" not in rows
```

```python
def test_bindings_uses_label_bridge(monkeypatch):
    import app.services.bas_voice_service as svc
    fake = {"openai": types.SimpleNamespace(bindings={"builtin":{"speaker":"openai_tts_voice"}}, supported_sources=("builtin",))}
    monkeypatch.setattr(svc, "_voice_caps", lambda: fake, raising=False)
    assert svc.bindings("builtin", "openai_compatible") == {"speaker": "openai_tts_voice"}
    assert svc.bindings("clone", "openai_compatible") is None
```

（需要在测试文件顶部 `import types`；若已导入则跳过。）

- [ ] **Step 2: 运行测试，确认失败**

Run: `cd console/backend && python -m pytest tests/unit/test_voice_service.py -v`
Expected: 新增两个测试 FAIL（`_voice_caps` 不存在 / `backends()` 仍走硬编码）。

- [ ] **Step 3: 实现注册表桥接，删除硬编码**

在 `bas_voice_service.py`：
- 顶部用 lazy import 封装：
  ```python
  _VOICE_CAPS_CACHE: dict | None = None
  def _voice_caps() -> dict:
      global _VOICE_CAPS_CACHE
      if _VOICE_CAPS_CACHE is None:
          from speech_to_speech.backend_registry import voice_capabilities  # noqa: PLC0415
          _VOICE_CAPS_CACHE = voice_capabilities()
      return _VOICE_CAPS_CACHE
  ```
- 新增标签桥接：`REGISTRY_TO_CONSOLE = {"openai": "openai_compatible"}`；`def _console_to_registry(backend: str) -> str:` 返回 `{v:k for k,v in REGISTRY_TO_CONSOLE.items()}.get(backend, backend)`；`def _registry_to_console(name: str) -> str:` 返回 `REGISTRY_TO_CONSOLE.get(name, name)`。
- **删除**模块级常量 `BINDINGS`、`BACKEND_FIELDS`、`B4_BACKENDS`、`PATCH_COMPATIBLE`（替换为注册表派生）。
- 重写 `bindings(source, backend)`：`caps = _voice_caps(); cap = caps.get(_console_to_registry(backend)); return cap.bindings.get(source) if cap else None`（保留「返回 None = 不支持」语义）。
- 新增 `_backend_fields(backend)`（替代 `BACKEND_FIELDS`）：聚合该 backend 所有 source 的 role→field。
- `create()` 中的校验：`if backend not in PATCH_COMPATIBLE` 改为「若 `_voice_caps()` 里没有 `_console_to_registry(backend)` 对应声明 → 同 422 not_catalogued」；`bindings(source, backend) is None` 校验保留（函数已改派生）。保留 `SOURCES = ("builtin","clone","design")`。
- 重写 `backends()`：
  - `caps = _voice_caps()`；`present = {entry.backend for entry in catalog_service.load().entries if entry.stage=="tts" and entry.backend}`。
  - 对每个 `reg_name, cap in caps.items()`：`console_label = _registry_to_console(reg_name)`；`catalogued = console_label in present`；`sources = [s for s in SOURCES if s in cap.supported_sources]`；`fields = _backend_fields(console_label)`；yield row（同现有形状）。
  - 不再追加 `B4_BACKENDS`（registry 未声明的不出现；目录 present 但 registry 无声明的 backend 不在此函数处理——spec §5 Q5 已确认由 registry 派生，未声明即不展示）。
- `conflicts()`、`count_references`、`references`、`voice_ids_in`、`row_payload` 等其余函数不变。

- [ ] **Step 4: 运行测试，确认通过**

Run: `cd console/backend && python -m pytest tests/unit/test_voice_service.py -v`
Expected: 全 PASS（原有 `bindings`/`backends` 断言在 mock 下仍成立，因为真实注册表声明与旧硬编码同值）。

- [ ] **Step 5: 提交**

```bash
git add console/backend/app/services/bas_voice_service.py console/backend/tests/unit/test_voice_service.py
git commit -m "feat(console): derive /voices/backends from runtime registry with label bridge"
```

---

### Task 3: console 后端 — `POST /voices/{id}/bind` 绑定端点

**Files:**
- Modify: `console/backend/app/schemas/bas_voice.py`（加 `BasVoiceBindRequest`）
- Modify: `console/backend/app/services/bas_voice_service.py`（加 `bind()`）
- Modify: `console/backend/app/routers/bas_voices.py`（加路由）
- Test: `console/backend/tests/unit/test_voice_service.py`、`console/backend/tests/integration/test_voices.py`

**Interfaces:**
- Produces: `bas_voice_service.bind(db, voice_id, backend, target, cache_dir) -> dict`，返回形状见 spec §6.3；路由 `POST /api/v1/voices/{id}/bind`，body `BasVoiceBindRequest`。

- [ ] **Step 1: 写失败测试 — `bind()` 兼容/不兼容分支**

在 `test_voice_service.py` 追加（用一个内存中的假 voice 行 + mock 注册表）：

```python
def test_bind_returns_config_patch_and_session_params(monkeypatch):
    import app.services.bas_voice_service as svc
    voice = types.SimpleNamespace(id="v1", name="Ada", source="clone", backend="qwen3", status="ready", ref_text="hi", instruct="")
    monkeypatch.setattr(svc, "get_or_404", lambda db, vid: voice)
    fake = {"qwen3": types.SimpleNamespace(
        supported_sources=("builtin","clone"),
        bindings={"clone":{"refAudio":"qwen3_tts_ref_audio","refText":"qwen3_tts_ref_text","refSpk":"qwen3_tts_ref_spk","refRvq":"qwen3_tts_ref_rvq"}},
        clear_speaker_on_clone="qwen3_tts_speaker", supports_precompute=True)}
    monkeypatch.setattr(svc, "_voice_caps", lambda: fake, raising=False)
    res = svc.bind(None, "v1", backend="qwen3", target="draft", cache_dir="/app/data/voices")
    assert res["compatible"] is True
    assert res["configPatch"]["qwen3_tts_ref_spk"].endswith("/v1/spk.npy")
    assert res["configPatch"]["qwen3_tts_speaker"] is None  # 切 clone 清 speaker
    sess = svc.bind(None, "v1", backend="qwen3", target="session", cache_dir="/app/data/voices")
    assert sess["sessionParams"]["audio"]["output"]["voice"].endswith("/v1/ref.wav")
```

```python
def test_bind_rejects_unsupported_and_not_ready(monkeypatch):
    import app.services.bas_voice_service as svc
    # 不支持的 source×backend
    v = types.SimpleNamespace(id="v", name="x", source="clone", backend="kokoro", status="ready", ref_text="", instruct="")
    monkeypatch.setattr(svc, "get_or_404", lambda db, vid: v)
    monkeypatch.setattr(svc, "_voice_caps", lambda: {"kokoro": types.SimpleNamespace(supported_sources=("builtin",), bindings={})}, raising=False)
    assert svc.bind(None,"v",backend="kokoro",target="draft",cache_dir="/x")["reason"] == "unsupported_source"
    # 未 ready 的 clone
    v.status = "precomputing"; v.backend = "qwen3"
    monkeypatch.setattr(svc, "_voice_caps", lambda: {"qwen3": types.SimpleNamespace(supported_sources=("clone",), bindings={"clone":{"refAudio":"a"}})}, raising=False)
    assert svc.bind(None,"v",backend="qwen3",target="session",cache_dir="/x")["reason"] == "not_ready"
```

- [ ] **Step 2: 运行测试，确认失败**

Run: `cd console/backend && python -m pytest tests/unit/test_voice_service.py::test_bind_returns_config_patch_and_session_params -v`
Expected: FAIL（`bind` 未定义）。

- [ ] **Step 3: 实现 schema + service + 路由**

`schemas/bas_voice.py` 加：
```python
class BasVoiceBindRequest(BaseModel):
    backend: str
    target: str = "draft"   # "draft" | "session"
    cacheDir: str = "/app/data/voices"
```

`bas_voice_service.py` 加 `bind(db, voice_id, *, backend, target="draft", cache_dir="/app/data/voices")`：
1. `row = get_or_404(db, voice_id)`。
2. `cap = _voice_caps().get(_console_to_registry(backend))`；若 `cap is None` 或 `row.source not in cap.supported_sources` → 返回 `{compatible:False, reason:"unsupported_source", ...}`。
3. 立即可用性：若 `row.source=="clone"` 且 `row.status!="ready"` → `reason:"not_ready"`（builtin/design 总是 ready 可用）。
4. `fields = bindings(row.source, backend)`；`config_patch = _build_config_patch(row, fields, cap, cache_dir)`（提取现有前端 `bindPatch` 同语义：builtin→`{speaker:name}`；clone ready→spk/rvq/refText + 清 `clear_speaker_on_clone`；否则 refAudio/refText + 清 speaker；design→`{instruct}`）。
5. `session_params`：按 spec §6.4——builtin/design → `{"audio":{"output":{"voice": row.name}}}`；clone → `{"audio":{"output":{"voice": f"{cache_dir}/{row.id}/ref.wav"}}}`；若该 source 在会话层无可用形态（如 firered clone 需 ref_text 但会话只传 voice）→ 标记 `reason:"no_session_voice"`、`compatible:False`（仅当 `target=="session"` 时判定；draft 仍可用）。
6. 返回 `{"voiceId":row.id,"backend":backend,"source":row.source,"compatible":...,"configPatch":config_patch,"sessionParams":session_params,"reason":...}`。

`routers/bas_voices.py` 加路由（放在 `/voices/{voice_id}` 同组，`duplicate` 附近）：
```python
@router.post("/voices/{voice_id}/bind")
def bind_voice(voice_id: str, payload: BasVoiceBindRequest, db: DbSession, user: CurrentUser = Depends(require_user)):
    return ok(bas_voice_service.bind(db, voice_id, backend=payload.backend, target=payload.target, cache_dir=payload.cacheDir))
```
需 import `BasVoiceBindRequest`。

- [ ] **Step 4: 运行测试，确认通过**

Run: `cd console/backend && python -m pytest tests/unit/test_voice_service.py -v`
Expected: 全 PASS。

- [ ] **Step 5: 集成测试 — 端点 200 与结构**

在 `tests/integration/test_voices.py` 追加：创建一个 qwen3 builtin 音色后，`POST /api/v1/voices/{id}/bind` body `{"backend":"qwen3","target":"session"}` 断言 200、`compatible is True`、`sessionParams.audio.output.voice` 等于音色名。（复用该文件已有的 client fixture 与音色创建辅助。）

Run: `cd console/backend && python -m pytest tests/integration/test_voices.py -v`
Expected: PASS。

- [ ] **Step 6: 提交**

```bash
git add console/backend/app/schemas/bas_voice.py console/backend/app/services/bas_voice_service.py console/backend/app/routers/bas_voices.py console/backend/tests/unit/test_voice_service.py console/backend/tests/integration/test_voices.py
git commit -m "feat(console): add POST /voices/{id}/bind for draft patch and session voice params"
```

---

### Task 4: console 后端 — `PATCH /voices/{id}` 编辑（原子交换 + live 生效）

**Files:**
- Modify: `console/backend/app/services/bas_voice_service.py`（加 `update()`）
- Modify: `console/backend/app/services/bas_voice_precompute.py`（`run()` 支持临时输出路径）
- Modify: `console/backend/app/routers/bas_voices.py`（加 PATCH 路由 + 后台预计算调度）
- Test: `console/backend/tests/unit/test_voice_service.py`、`console/backend/tests/integration/test_voices.py`

**Interfaces:**
- Produces: `bas_voice_service.update(db, voice_id, *, name=None, ref_text=None, instruct=None, retention_days=None, language=None, audio=None, trim_start_ms=0, trim_end_ms=None, actor="") -> BasVoice`；路由 `PATCH /api/v1/voices/{id}`（multipart，字段同 create 子集，无 `source`/`backend`/`consent`）。

- [ ] **Step 1: 写失败测试 — 元数据部分更新 + 原子交换回滚**

```python
def test_update_metadata_partial(db_session):  # 复用该测试文件已有 db fixture
    import app.services.bas_voice_service as svc
    # 先 create 一个 qwen3 design 音色（无音频、立即可用）
    row = svc.create(db_session, name="Old", source="design", backend="qwen3", instruct="old inst", audio=None, actor="tester")
    updated = svc.update(db_session, row.id, name="New", instruct="new inst")
    assert updated.name == "New"
    assert updated.instruct == "new inst"
    assert updated.source == "design" and updated.backend == "qwen3"  # 不可变字段不变
    fresh = svc.get_or_404(db_session, row.id)
    assert fresh.name == "New"
```

```python
def test_update_audio_writes_temp_and_preserves_old_on_failure(tmp_path, monkeypatch):
    # 原子交换：失败时旧 ref.wav 内容不变（用临时文件失败注入验证 rename 未发生）
    ...  # 构造 voice 行 + audio bytes，mock _precompute 抛错，断言旧 ref.wav 字节未变、status 未变
```
（第二个测试的具体断言：调用 `update(... audio=bad_bytes ...)` 触发 `validate_wav` 失败 → `ApiError`，断言旧文件 `read_bytes()` 等于编辑前内容，`row.status` 未变。`validate_wav` 失败时根本不会写临时文件，所以旧文件天然不动——此测试锁定该行为。）

- [ ] **Step 2: 运行测试，确认失败**

Run: `cd console/backend && python -m pytest tests/unit/test_voice_service.py::test_update_metadata_partial -v`
Expected: FAIL（`update` 未定义）。

- [ ] **Step 3: 实现 `update()` 与原子交换**

`bas_voice_service.update(...)`：
1. `row = get_or_404(db, voice_id)`。
2. 元数据：若 `name` 提供 → strip、长度校验、唯一性（排除自身 id：`BasVoiceRepository(db).by_name(clean)` 若存在且 id 不同 → 409）；`instruct` 若 `row.source=="design"` 且提供空 → 422；`retention_days` 范围夹紧；`ref_text`/`language` 直接赋值（`or None`）。
3. 若 `audio is not None`：
   - `seconds = validate_wav(audio)`（失败抛错，不动文件）。
   - `trimmed = _trim(audio, trim_start_ms or row.trim_start_ms, trim_end_ms if trim_end_ms is not None else row.trim_end_ms)`。
   - 写临时文件 `tmp_wav = voice_dir(row.id)/"ref.wav.new"`（`_write_private`）。
   - 若 `needs_precompute(row.source, row.backend)`：调 `bas_voice_precompute.run(row.id, tmp_wav, voice_dir(row.id), output_suffix=".new")`（见下）写 `spk.npy.new`/`rvq.npy.new`；失败 → 删 `*.new`、抛错，旧文件不动。
   - 原子替换：`os.replace(tmp_wav, ref.wav)`；对 spk/rvq 同样 `os.replace("*.new", "*.npy")`；更新 `row.audio_relpath/audio_bytes/audio_seconds/spk_relpath/rvq_relpath/error_code`；`row.status="ready"`。
   - Windows `os.replace` 若因文件被占用抛 `OSError` → 捕获、删 `*.new`、`row` 回滚（不 save）、抛 `ApiError("voice_update_conflict", ...)`。
   - 若不需 precompute：仅替换 `ref.wav`、更新 audio 元数据，`status` 保持 `ready`。
4. `BasVoiceRepository(db).save(row)`；返回 `row`。

`bas_voice_precompute.run()`：加可选参数 `output_suffix: str = ""`；子进程产物写到 `{out_dir}/spk{output_suffix}.npy` 与 `rvq{output_suffix}.npy`（需让子进程 `_main` 接收该后缀，或由父进程在 run 成功后 rename——更简单：run 成功后父进程把 `{out_dir}/spk.npy` rename 到目标。**选择**：`run` 仍写到标准路径，调用方先把标准路径备份、成功后再 rename 到 `.new`→正式；为最小改动，在 `update` 里：run 写到 `voice_dir` 会覆盖旧文件——不可取。改为：`run` 增加 `out_dir` 指向一个临时子目录 `voice_dir(row.id)/"_staging"`，成功后父进程把 staging 里的 `spk.npy`/`rvq.npy` rename 到 `*.new` 再原子替换正式文件。）实现时选「临时 staging 目录 + 成功后 rename」方案，确保旧文件全程不被碰。

路由 `routers/bas_voices.py`：
```python
@router.patch("/voices/{voice_id}")
async def update_bas_voice(voice_id, background, db, user, name=Form(None), refText=Form(None), instruct=Form(None), retentionDays: int|None=Form(None), language: str=Form(""), trimStartMs: int=Form(0), trimEndMs: int|None=Form(None), audio: UploadFile|None=File(None)):
    payload = await audio.read() if audio else None
    row = bas_voice_service.update(db, voice_id, name=name, ref_text=refText, instruct=instruct, retention_days=retentionDays, language=language, audio=payload, trim_start_ms=trimStartMs, trim_end_ms=trimEndMs, actor=user.username)
    if row.status == "precomputing":
        background.add_task(_precompute, row.id)
    return ok(bas_voice_service.row_payload(db, row, detail=True))
```
（注：若 update 内部同步完成了 staging 预计算并原子替换，则 status 直接 ready、无需后台任务；若选择后台异步预计算，则 status 短暂 precomputing、旧文件仍可读——两种择一，**推荐同步 staging**：编辑接口本身等待重算（可接受，因为编辑是低频操作），保证原子性与一致性。实现时选同步 staging，`row.status` 直接 ready。）

- [ ] **Step 4: 运行测试，确认通过**

Run: `cd console/backend && python -m pytest tests/unit/test_voice_service.py -v`
Expected: 全 PASS。

- [ ] **Step 5: 集成测试 — PATCH 200 + 详情一致**

在 `test_voices.py` 追加：创建音色 → `PATCH /api/v1/voices/{id}`（multipart，name=新名）→ 断言 200、`GET /voices/{id}` 的 name 已更新；再 PATCH 传 audio（有效 wav）→ 断言 200、`audioSeconds` 变化、`/voices/{id}/audio` 返回新内容。

Run: `cd console/backend && python -m pytest tests/integration/test_voices.py -v`
Expected: PASS。

- [ ] **Step 6: 提交**

```bash
git add console/backend/app/services/bas_voice_service.py console/backend/app/services/bas_voice_precompute.py console/backend/app/routers/bas_voices.py console/backend/tests/unit/test_voice_service.py console/backend/tests/integration/test_voices.py
git commit -m "feat(console): add PATCH /voices/{id} with atomic audio swap"
```

---

### Task 5: 运行时 — pipeline 模型组合兼容性测试（无 GPU）

**Files:**
- Create: `tests/test_voice_binding_compat.py`

**Interfaces:**
- Consumes: `voice_capabilities()`（Task 1）、各 TTS handler 的 `setup`/session override 字段（只读源码契约，不实例化模型）。

- [ ] **Step 1: 写测试 — bind 产出的 sessionParams/configPatch 字段被 handler 接受**

```python
"""Voice binding compatibility: declared fields must exist in handler configs,
and session voice params must use the single field handlers actually read."""

def test_session_voice_uses_only_audio_output_voice():
    from speech_to_speech.backend_registry import voice_capabilities
    for name, cap in voice_capabilities().items():
        for source in cap.supported_sources:
            # per-session 只能表达 builtin(clone→ref_audio path)/design(builtin name)
            # 这里只断言：cap 的 bindings 中凡涉及会话层的，role 必须能映射到 audio.output.voice
            # （契约测试，锁定 spec §6.4 边界）
            ...
```
（具体断言：对每个 backend，构造一个最小 session voice dict `{"audio":{"output":{"voice":"x"}}}`，验证对应 handler 的 session override 逻辑能消费——通过检查 handler 源码中 `_apply_session_voice_override`/`audio.output.voice` 的存在性，用 `inspect.getsource` 断言引用了 `voice`。不实例化 handler。）

```python
def test_config_patch_fields_match_handler_setup():
    # 对 qwen3/openai/kokoro/firered，bindings 声明的 field 在 handler arguments class 字段集中
    ...  # 复用 Task 1 的 field 存在性断言，此处聚焦 4 个 catalogued backend
```

- [ ] **Step 2: 运行测试，确认通过**

Run: `python -m pytest tests/test_voice_binding_compat.py -v`
Expected: PASS（基于 Task 1 的真实声明）。

- [ ] **Step 3: 提交**

```bash
git add tests/test_voice_binding_compat.py
git commit -m "test: voice binding compatibility across pipeline model combos"
```

---

### Task 6: 前端 — 类型与 API（updateVoice / bindVoice）

**Files:**
- Modify: `console/frontend/src/types/voice-library.ts`
- Modify: `console/frontend/src/api/voices.ts`
- Test: 前端类型检查（`vue-tsc --noEmit`）

- [ ] **Step 1: 扩展类型**

`types/voice-library.ts` 追加：
```ts
/** PATCH /voices/{id} 的表单：CreateVoiceForm 的可编辑子集，audio 可选。 */
export interface UpdateVoiceForm {
  name?: string
  refText?: string
  instruct?: string
  retentionDays?: number
  language?: string
  trimStartMs?: number
  trimEndMs?: number | null
  audio?: Blob | null
}

export type BindTarget = 'draft' | 'session'

export interface VoiceBindResult {
  voiceId: string
  backend: string
  source: VoiceSource
  compatible: boolean
  configPatch: Record<string, unknown>
  sessionParams: Record<string, unknown>
  reason: string | null
}
```

- [ ] **Step 2: 扩展 API**

`api/voices.ts` 追加（与 `createVoice` 同构，multipart；`bindVoice` 走 JSON）：
```ts
export function updateVoice(id: string, form: UpdateVoiceForm): Promise<VoiceRow> {
  const body = new FormData()
  for (const [key, value] of Object.entries(form)) {
    if (value === undefined || value === null) continue
    body.append(key, value instanceof Blob ? value : String(value))
  }
  return api.patch<VoiceRow>(`/voices/${id}`, body)
}

export function bindVoice(
  id: string,
  params: { backend: string; target?: BindTarget; cacheDir?: string }
): Promise<VoiceBindResult> {
  return api.post<VoiceBindResult>(`/voices/${id}/bind`, {
    backend: params.backend,
    target: params.target ?? 'draft',
    cacheDir: params.cacheDir ?? '/app/data/voices'
  })
}
```
更新顶部 import 引入 `UpdateVoiceForm`/`VoiceBindResult`/`BindTarget`。

- [ ] **Step 3: 类型检查通过**

Run: `cd console/frontend && npx vue-tsc --noEmit`
Expected: 无错误。

- [ ] **Step 4: 提交**

```bash
git add console/frontend/src/types/voice-library.ts console/frontend/src/api/voices.ts
git commit -m "feat(frontend): add updateVoice and bindVoice client APIs"
```

---

### Task 7: 前端 — `voice-refs.ts` 改消费接口（移除硬编码副本）

**Files:**
- Modify: `console/frontend/src/utils/voice-refs.ts`
- Test: `console/frontend/src/utils/__tests__/voice-refs.spec.ts`（更新或新建）

- [ ] **Step 1: 写/更新测试 — voice-refs 从接口缓存派生**

若 `voice-refs.spec.ts` 不存在则在 `src/utils/__tests__/` 新建。测试断言：mock `listVoiceBackends` 返回含 qwen3 的列表后，`bindings("clone","qwen3")` 字段来自接口；未拉取时 `bindings` 返回空对象/`null` 不抛错；`bindPatch`、`conflicts`、`voiceIdIn` 行为不变。

- [ ] **Step 2: 运行测试，确认失败（因当前仍硬编码，但 mock 下应不匹配）**

Run: `cd console/frontend && npx vitest run src/utils`
Expected: 新增的「来自接口」断言 FAIL。

- [ ] **Step 3: 重构 voice-refs**

`voice-refs.ts`：
- 删除 `BINDINGS`、`SPEAKER_ON_CLONE`、`SLOTS` 常量。
- 新增模块级缓存：
  ```ts
  let backendsCache: VoiceBackend[] | null = null
  let loading: Promise<void> | null = null
  async function ensureBackends(): Promise<VoiceBackend[]> {
    if (backendsCache) return backendsCache
    if (!loading) {
      loading = listVoiceBackends().then((res) => { backendsCache = res.list }).catch(() => { backendsCache = [] })
    }
    await loading
    return backendsCache ?? []
  }
  ```
  （`listVoiceBackends` 从 `@/api/voices` import。）
- `bindings(source, backend)` 改为同步读缓存：`const be = (backendsCache ?? []).find(b => b.backend === backend); return be?.fields ...` —— 但 `bindings` 当前是同步签名且被 `ParamsView` 同步调用。**保持同步签名**：`bindings` 从缓存读，缓存未命中返回 `null`（调用方首次渲染前 `onMounted` 已触发 `loadBackends`，store 已有 backends；让 `voice-refs` 在模块加载时也触发一次 `ensureBackends()`）。在文件底部调用 `void ensureBackends()`。
- `bindPatch`：`SPEAKER_ON_CLONE` 改为从该 backend 的 `VoiceBackend` 缓存里取「builtin source 的 speaker 字段」（`bindings('builtin', backend)?.speaker`），即切 clone 时清掉 builtin 的 speaker 字段。
- `voiceSlot(name)` / `slotKey`：`SLOTS` 改为遍历缓存的 `backends`，把每个 field 映射到其 source 槽位（从 `bindings` 反查：某 field 出现在哪个 source 的 bindings 里）。提供一个派生 map `fieldToSlot`，由缓存构建。
- `conflicts`、`selectable`、`voiceIdIn` 不变。
- 保持所有导出函数签名不变。

- [ ] **Step 4: 运行测试 + 类型检查 + 全量前端测试**

Run: `cd console/frontend && npx vitest run && npx vue-tsc --noEmit`
Expected: 全 PASS。

- [ ] **Step 5: 提交**

```bash
git add console/frontend/src/utils/voice-refs.ts console/frontend/src/utils/__tests__/voice-refs.spec.ts
git commit -m "refactor(frontend): drive voice-refs from /voices/backends, drop hardcoded map"
```

---

### Task 8: 前端 — 编辑入口（store action + VoiceEditDialog + VoicesView 接线 + i18n）

**Files:**
- Modify: `console/frontend/src/stores/voices.ts`
- Create: `console/frontend/src/components/VoiceEditDialog.vue`
- Modify: `console/frontend/src/components/VoiceLibraryTable.vue`
- Modify: `console/frontend/src/views/VoicesView.vue`
- Modify: `console/frontend/src/i18n/locales/zh-CN/voices.ts`、`en-US/voices.ts`
- Test: store 单测、dialog 浅渲染、`vue-tsc` + `vitest` + `eslint`

- [ ] **Step 1: store 加 `update` action**

`stores/voices.ts`：
```ts
async function update(id: string, form: UpdateVoiceForm): Promise<VoiceRow | null> {
  saving.value = true; error.value = null
  try {
    const row = await voicesApi.updateVoice(id, form)
    const index = rows.value.findIndex((item) => item.id === id)
    if (index >= 0) rows.value[index] = row
    return row
  } catch (caught) {
    error.value = caught instanceof AppError ? caught : new AppError('unknown', i18n.global.t('errors.load.update'))
    return null
  } finally { saving.value = false }
}
```
在 return 暴露 `update`；import `UpdateVoiceForm`；i18n `errors.load.update` 键需在 locales 补（若不存在）。

- [ ] **Step 2: 创建 VoiceEditDialog.vue**

参考 `VoiceCreateDialog.vue` 的结构（表单、校验、音频上传、`canSave`、提交），但：
- props: `open: boolean`、`voice: VoiceRow | null`；emit `update:open`、`saved`。
- 打开时用 `voice` 详情预填（`name`/`refText`/`instruct`/`retentionDays`/`language`）；`source`/`backend` 只读展示（不可改）。
- 音频上传可选：选了新文件才提交 audio；显示「重传后引用该音色的已发布版本将随之变更」提示（spec §6.6）。
- 保存调 `store.update(voice.id, form)`；成功 emit `saved`、关对话框。

- [ ] **Step 3: VoiceLibraryTable 加编辑按钮 + emit**

在操作列（现有 audition/duplicate/remove 旁）加「编辑」按钮，`emit('edit', row)`。

- [ ] **Step 4: VoicesView 接线**

加 `editRow` ref、`editDialogOpen` ref、`onEdited`（成功后 `notice` + `reload`）；模板加 `<VoiceEditDialog>`；表格 `@edit="edit"`。不改动现有筛选/创建/试听/复制/删除逻辑。

- [ ] **Step 5: i18n 补文案**

`zh-CN/voices.ts` 与 `en-US/voices.ts`：补 `voices.list.edit`、`voices.edit.*`（title/save/reuploadHint/...），以及 `errors.load.update`（若该键在 `errors` locale，补到对应文件）。

- [ ] **Step 6: 运行前端验证**

Run: `cd console/frontend && npx vue-tsc --noEmit && npx vitest run && npm run lint`
Expected: 类型检查通过、测试通过、lint 无 error（`--max-warnings 0` 下保持 0 warning，或至少不新增）。

- [ ] **Step 7: 提交**

```bash
git add console/frontend/src/stores/voices.ts console/frontend/src/components/VoiceEditDialog.vue console/frontend/src/components/VoiceLibraryTable.vue console/frontend/src/views/VoicesView.vue console/frontend/src/i18n/locales/zh-CN/voices.ts console/frontend/src/i18n/locales/en-US/voices.ts
git commit -m "feat(frontend): wire voice edit into VoicesView"
```

---

### Task 9: 端到端回归验证（无 GPU，契约级）

**Files:** 无新增；运行现有测试套件 + 手动冒烟。

- [ ] **Step 1: 后端全量测试**

Run: `cd console/backend && python -m pytest -v`
Expected: 全 PASS（含原有音色测试不回归）。

- [ ] **Step 2: 运行时全量测试（registry 相关）**

Run: `python -m pytest tests/test_backend_registry.py tests/test_voice_binding_compat.py -v`
Expected: PASS。

- [ ] **Step 3: 前端构建 + 全量测试**

Run: `cd console/frontend && npm run build`
Expected: 构建成功（`vue-tsc --noEmit` + vite build 通过）。

- [ ] **Step 4: 手动冒烟（本地起 console）**

- 起 console 后端 + 前端（按仓库现有方式）；
- 音色库：创建 qwen3 clone 音色 → 列表出现 → 编辑改名 → 编辑重传音频（状态短暂 precomputing→ready，试听返回新音频）→ 复制 → 删除（被引用时 409 文案正确）；
- `/voices/backends` 返回含 openai_compatible（标签桥接）；
- `POST /voices/{id}/bind` 对各 backend 返回正确 patch / sessionParams，不兼容组合返回 reason。

- [ ] **Step 5: 最终提交（若冒烟有小修）**

```bash
git add -A && git commit -m "chore: voice library module end-to-end verification"
```

---

## Self-Review（写计划后核对）

- **Spec 覆盖**：CRUD 编辑 → Task 4+8；运行时能力声明 → Task 1；console 派生+标签桥接+删硬编码 → Task 2；bind 端点 → Task 3；per-session 声纹 → Task 3(sessionParams)+Task 5(契约)；前端兼容接入 → Task 6+7+8；测试 → 各任务 + Task 5 + Task 9。spec §6.1–6.7、§7 全覆盖。
- **类型一致**：`bind` 在 service/route/schema/前端 api/types 中命名统一（`VoiceBindResult`、`BindTarget`、`sessionParams`/`configPatch`）。
- **Review Focus**：①旧数据兼容 → Task 2 测试 `test_bindings_uses_label_bridge` 锁定；②原子交换回滚 → Task 4 测试锁定；③per-session 不撒谎 → Task 3 `no_session_voice` + Task 5 契约；④声明不脱节 → Task 1 字段存在性断言；⑤前端不回归 → Task 7 未拉取时空缓存不抛错 + Task 9 全量。
- **比例**：计划为任务分解与接口签名，非代码全文转录；算法体（如原子交换 staging 方案）在签名与测试不确定处给出，其余留给实现者。
