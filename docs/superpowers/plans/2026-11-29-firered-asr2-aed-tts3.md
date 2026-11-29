# FireRedASR2-AED 与 FireRedTTS3-Base 接入 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 FireRedASR2-AED 登记为 STT 后端、FireRedTTS3-Base 登记为 TTS 后端，本机 12 GB 可端到端使用，音色库可为 TTS3 建克隆音色。

**Architecture:** 每个后端一个 handler（沿用现有 `BaseSTTHandler` / `BaseTTSHandler` 契约），把"调官方库"的代码隔离到一个很小的适配模块里——这是唯一依赖官方接口细节的部分，由 Task 0 的实测钉死；handler 的其余逻辑（事件、重采样、分块、错误）全部可以用假对象做单元测试。控制台侧只改音色库的三张表和参数目录。

**Tech Stack:** Python 3.11+、torch 2.11.0、numpy、soxr、pytest；可选依赖 extra `fireredasr2s`、`fireredtts3`；控制台 FastAPI + pytest。

**Spec:** `docs/superpowers/specs/2026-11-29-firered-asr-tts-backends-design.md`

**本计划覆盖的范围：** 设计的阶段 0（实测）、阶段 1（识别 AED）、阶段 2（合成 TTS3-Base + 音色库）。不包含：LLM 识别后端、TTS-2、Instruct、LID/Punc、服务形态、控制台显存门槛展示（后者待用户定落点，见设计第 13 节）。

## Global Constraints

- 不改动核心依赖版本：`torch==2.11.0`、`torchaudio==2.11.0`、`transformers>=5.18.0,<6`、`requires-python >= 3.11`。
- 输出音频契约：16 kHz / 单声道 / int16 / 512 样本块。STT 输入 16 kHz float32。
- 注册表导入时不得导入任何后端模块（`tests/test_backend_registry.py:1286-1310` 守护）。第三方包只在适配模块函数体内延迟导入。
- 参数 dataclass 的字段名必须以 `config_prefix + "_"` 开头；剥离前缀后不得有以 `gen_` 开头的字段。
- 配置里不得出现 `*_api_key` 字段（本计划的后端都在进程内，不需要）。
- 不做 STT/TTS 自动失败回退；不使用 FireRedASR2S 自带的 VAD。
- 模型卡放 `src/speech_to_speech/models/builtin.py`，`BackendSpec.models` 保持空元组。
- `vram_mb` 与模型卡 `min_vram_gb` 在实测前为 `None`，不填估算值。
- 不提交：每个任务以"验证通过"结束，不执行 `git commit`（用户未要求提交）。
- 测试命令（PowerShell，在仓库根目录执行）：
  `$env:PYTHONPATH='src'; python -m pytest <文件> -q`
  控制台测试在 `console\backend` 下执行：`.venv\Scripts\python.exe -m pytest <文件> -q`。
- 官方接口（类名、方法签名、pip 包名、模型目录名）在写本计划时未能取到（GitHub 不可达）。**Task 0 必须先完成**，其产出文件 `docs/superpowers/specs/2026-11-29-firered-spike-findings.md` 是 Task 2、Task 4 适配模块的唯一依据。

## Review Focus

1. 一段语音超过模型上限（AED 60 s）——应截断到 `max_utterance_s` 并告警，不能把超长音频喂给模型或崩溃。（Task 2）
2. 最终段返回空文本（噪音被 VAD 误判为语音）——不应产出空的 `Transcription` 去触发 LLM。（Task 2）
3. 渐进转写抛异常——只记日志并跳过，不应产出 `TranscriptionFailure` 让前端结束等待；只有最终段失败才产出。（Task 2）
4. 会话覆盖传的是预设音色名（如 `aiden`），FireRed 没有预设音色——应忽略并告警，继续用默认参考音频，不能崩。（Task 4）
5. 参考音频路径在启动时不存在——应抛 `ModelWeightsMissingError`，不能等到第一句合成才失败。（Task 4）

---

### Task 0: 实测验证（Spike）

**Files:**
- Create: `docs/superpowers/specs/2026-11-29-firered-spike-findings.md`
- Create（临时，不入库）: `.superpowers/sdd/2026-11-29-firered-plan/venv/`（独立 Python 虚拟环境）
- Reuse: `D:\projects\github\FireRedTTS3`（用户提供的官方仓库克隆，含 `fireredtts3` 包；适配层与运行时从该目录以 PYTHONPATH 引入。仓库内 `.superpowers` 下的浅克隆仅作源码阅读参考。）

**Interfaces:**
- Produces: 一份结论文件，固定包含下列小节，每节是"结论 + 逐字引用的官方代码片段"：
  `## 1 环境与依赖`、`## 2 AED 官方接口`、`## 3 AED 运行数据`、`## 4 TTS3 官方接口`、`## 5 TTS3 运行数据`、`## 6 待定项裁决`。
  后续任务从这里取值：AED 的 pip 包名、导入路径、加载类与方法、转写方法、配置项字段、语种参数形式、输出是否带标点；TTS3 的 pip 包名、导入路径、加载方法、合成方法、返回值里的采样率、是否有流式接口、Base 与 Instruct 是否同一份权重。

- [ ] **Step 1: 确认测试环境可用**

Run: `$env:PYTHONPATH='src'; python -m pytest tests/test_voxcpm_tts_handler.py tests/test_sense_voice_transcription_events.py -q`
Expected: 全部通过。若失败，先解决环境（包未以可编辑方式安装等），再继续。

- [ ] **Step 2: 建独立虚拟环境并记录依赖**

从官方仓库（FireRedTeam/FireRedASR2S、FireRedTeam/FireRedTTS3）的 README 取 pip 包名与安装命令，写入 `## 1 环境与依赖`。在该虚拟环境里安装两个包，记录 `pip show` 得到的 torch / torchaudio / transformers / python 版本要求。
Expected: 结论文件第 1 节写明"两个包各自要求的 torch 版本"，以及"安装时是否试图改动 torch 版本"。

- [ ] **Step 3: 验证与项目依赖的兼容性**

另建一个虚拟环境，先装 `torch==2.11.0` 与 `transformers==5.18.0`，再装两个包，各自 `import` 成功。
Expected: 第 1 节写明每个包"在 torch 2.11.0 下可导入 / 不可导入"。不可导入的，本计划里对应后端仍按进程内实现，但结论文件标明"需走服务形态（后续计划）"。

- [ ] **Step 4: AED 加载与转写一条音频，记录接口**

加载 AED，对一条 16 kHz 单声道 WAV 做转写。把加载与转写的调用代码逐字写入 `## 2 AED 官方接口`，并写明：
(a) 语种参数怎么传、有哪些取值；(b) 输出是否自带标点；(c) 输入音频的格式要求（int16 / float32、是否要 16 kHz）。
Expected: 第 2 节四项齐全。

- [ ] **Step 5: AED 运行数据**

用 30 条 5~10 s 的中文业务音频（放入 `.superpowers/sdd/2026-11-29-firered-plan/clips/`）测：
显存峰值（`torch.cuda.max_memory_allocated()`，半精度与全精度各一次）、每条耗时、与 SenseVoice 在同一批音频上的 CER（人工核对错字数）。
Expected: `## 3 AED 运行数据` 给出：半精度显存峰值 MiB、全精度显存峰值 MiB、5 s 音频耗时 P95、半精度是否掉准确率、AED 与 SenseVoice 各自的总错字数。

SenseVoice 一侧不用另起进程：本机正在运行的管线在 `http://127.0.0.1:8765/v1/audio/transcriptions` 提供同一批音频的转写。

- [ ] **Step 6: TTS3 加载与合成一句，记录接口**

加载 TTS3-Base，用一段参考音频合成一句。把调用代码逐字写入 `## 4 TTS3 官方接口`，并写明：
(a) 返回值里采样率字段名与数值；(b) 包里有没有流式合成接口（读源码确认，写类名与方法名，没有就写"无"）；(c) Base 与 Instruct 是否同一份权重（看下载目录结构）；(d) 语言标签写法与中文方言前缀；(e) 参考音频的格式与时长要求。
Expected: 第 4 节五项齐全。

- [ ] **Step 7: TTS3 运行数据**

显存峰值（半精度、全精度）、单句（约 20 字）合成耗时、原生采样率。
Expected: `## 5 TTS3 运行数据` 给出四项数值。

- [ ] **Step 8: 16 kHz 与原生采样率参考音频的对比**

同一段录音存两份（16 kHz 与原生采样率），各合成 5 句，人工盲听。
Expected: 第 6 节写明"听得出差距 / 听不出差距"，以及差距表现在哪。

- [ ] **Step 9: 回填设计文档**

把设计文档第 8 节表格里已确认的 1~7、10、11、13、15 行改成"已确认：结论"。
Expected: 设计文档里没有这十行还标着"待实测"。

---

- [ ] **Step 10: FireRedVAD 后端的环境与权重（2026-11-29 用户新增要求）**

VAD 后端 `firered` 已在 `VAD_BACKENDS` 注册（`backend_registry.py:831`，extra `fireredvad`），代码无需改动，本步只补环境：项目 `.venv` 安装 `fireredvad`（PyPI 镜像有包）；从 ModelScope `xukaituo/FireRedVAD` 下载 `Stream-VAD/` 目录到 `cache/FireRedVAD/Stream-VAD`；然后 Run: `$env:PYTHONPATH='src'; .venv\Scripts\python.exe -m pytest tests/test_firered_vad_iterator.py -q`。

Expected: 包可导入、权重目录含 `cmvn.ark`、`tests/test_firered_vad_iterator.py` 通过（该测试对真实权重做冒烟；若它只测迭代器逻辑，则另跑一条 `load_firered_streamer('cache/FireRedVAD/Stream-VAD')` 加载冒烟）。


### Task 1: 识别后端的参数、注册表与模型卡

**Files:**
- Create: `src/speech_to_speech/arguments_classes/firered_asr2_aed_stt_arguments.py`
- Modify: `src/speech_to_speech/backend_registry.py`（`STT_BACKENDS`）
- Modify: `src/speech_to_speech/models/builtin.py`
- Modify: `tests/test_model_registry.py:211,220`
- Test: `tests/test_backend_registry.py`

**Interfaces:**
- Produces: `STT_BACKENDS["firered-asr2-aed"]`，`config_prefix="firered_asr2_aed"`，`required_extra="fireredasr2s"`，`config_type=FireRedASR2AEDSTTHandlerArguments`，`create_handler=_simple_handler_factory("speech_to_speech.STT.firered_asr2_handler", "FireRedASR2Handler", attach_speculative_turns=True)`。
- Produces: 归一化后的 setup 入参键集合恰为 `{"model_name", "device", "use_half", "language", "max_utterance_s"}`。

- [ ] **Step 1: 写失败的测试**

追加到 `tests/test_backend_registry.py`：

```python
def test_firered_asr2_aed_backend_is_registered_with_its_optional_extra():
    spec = STT_BACKENDS["firered-asr2-aed"]

    assert spec.kind == "stt"
    assert spec.config_prefix == "firered_asr2_aed"
    assert spec.required_extra == "fireredasr2s"
    assert spec.vram_mb is None


def test_firered_asr2_aed_cli_config_is_normalized_for_the_handler():
    args = parse_arguments(
        ["--stt", "firered-asr2-aed", "--firered_asr2_aed_device", "cpu", "--firered_asr2_aed_max_utterance_s", "20"]
    )

    assert args.stt_backend.name == "firered-asr2-aed"
    assert args.stt_backend.config == {
        "model_name": "FireRedTeam/FireRedASR2-AED",
        "device": "cpu",
        "use_half": True,
        "language": "zh",
        "max_utterance_s": 20.0,
    }
```

`test_model_registry.py` 里把 `assert len(reg.list()) == 15` 改为 `== 16`，把 `== 36` 改为 `== 37`。

- [ ] **Step 2: 运行确认失败**

Run: `$env:PYTHONPATH='src'; python -m pytest tests/test_backend_registry.py -k firered_asr2_aed tests/test_model_registry.py -q`
Expected: FAIL，`KeyError: 'firered-asr2-aed'`。

- [ ] **Step 3: 写参数 dataclass**

`FireRedASR2AEDSTTHandlerArguments`，五个字段，每个带 `metadata={"help": ...}`：

| 字段 | 默认 |
|---|---|
| `firered_asr2_aed_model_name: str` | `"FireRedTeam/FireRedASR2-AED"` |
| `firered_asr2_aed_device: str` | `"auto"` |
| `firered_asr2_aed_use_half: bool` | `True` |
| `firered_asr2_aed_language: str` | `"zh"` |
| `firered_asr2_aed_max_utterance_s: float` | `30.0` |

模型默认值若与 Task 0 结论文件里的官方目录名不同，以结论文件为准。

- [ ] **Step 4: 注册后端并加模型卡**

在 `STT_BACKENDS` 加 `BackendSpec`（接口见上）。在 `builtin_model_cards()` 里加一张卡：
`id="fireredasr2-aed"`、`name="FireRedASR2-AED"`、`kind="stt"`、`version="aed"`、`provider="FireRedTeam"`、`weight_format="safetensors"`、`backend_name="firered-asr2-aed"`、`repo_id=None`、`license="Apache-2.0"`、`min_vram_gb=None`、`status="available"`，`notes` 写明"1B+ 参数，整段非流式，不出情感标签，带字级时间戳"。

- [ ] **Step 5: 运行确认通过**

Run: `$env:PYTHONPATH='src'; python -m pytest tests/test_backend_registry.py tests/test_model_registry.py -q`
Expected: 全部通过（含既有的"注册表导入不加载后端模块"测试与全局 `--device` 参数化测试）。

---

### Task 2: 识别 handler 与适配模块

**Files:**
- Create: `src/speech_to_speech/STT/firered_asr2_adapter.py`
- Create: `src/speech_to_speech/STT/firered_asr2_handler.py`
- Test: `tests/test_firered_asr2_handler.py`

**Interfaces:**
- Consumes: Task 1 的参数键；Task 0 结论文件第 2、3 节。
- Produces（适配模块，`firered_asr2_adapter.py`）:
  - `load_aed(model_name: str, *, device: str, use_half: bool) -> Any`
  - `transcribe(model: Any, audio: np.ndarray, *, language: str | None) -> str`（`audio` 为 16 kHz float32；`language=None` 表示不指定语种）
- Produces（handler）: `class FireRedASR2Handler(BaseSTTHandler)`，`setup(model_name, device, use_half, language, max_utterance_s)`；`_transcribe(audio, language) -> tuple[str | None, str | None]`（文本、检测到的语言）；`sample_rate = 16000`。

- [ ] **Step 1: 写失败的测试**

```python
import numpy as np
from speech_to_speech.pipeline.messages import PartialTranscription, Transcription, TranscriptionFailure, VADAudio
from speech_to_speech.STT import firered_asr2_handler
from speech_to_speech.STT.firered_asr2_handler import FireRedASR2Handler


def _handler(language: str = "zh", max_utterance_s: float = 30.0) -> FireRedASR2Handler:
    handler = object.__new__(FireRedASR2Handler)
    handler.model = object()
    handler.model_name = "fake"
    handler.language = language
    handler.max_utterance_s = max_utterance_s
    return handler


def _vad(seconds: float, mode: str) -> VADAudio:
    return VADAudio(audio=np.zeros(int(seconds * 16000), dtype=np.float32), mode=mode, turn_id="t", turn_revision=1)


@pytest.mark.parametrize("mode", ["progressive", "final"])
def test_emits_pipeline_transcription_events(monkeypatch, mode):
    seen: list[np.ndarray] = []
    monkeypatch.setattr(firered_asr2_handler, "transcribe", lambda model, audio, *, language: seen.append(audio) or "北京今天晴")
    out = list(_handler().process(_vad(2.0, mode)))

    assert isinstance(out[0], PartialTranscription if mode == "progressive" else Transcription)
    assert out[0].text == "北京今天晴"
    assert seen[0].dtype == np.float32 and seen[0].size == 32000


def test_final_carries_configured_language(monkeypatch):
    monkeypatch.setattr(firered_asr2_handler, "transcribe", lambda *a, **k: "你好")
    out = list(_handler(language="zh").process(_vad(1.0, "final")))

    assert out[0].language_code == "zh"


def test_overlong_audio_is_truncated(monkeypatch):
    sizes: list[int] = []
    monkeypatch.setattr(firered_asr2_handler, "transcribe", lambda model, audio, *, language: sizes.append(audio.size) or "x")

    list(_handler(max_utterance_s=30.0).process(_vad(90.0, "final")))

    assert sizes == [30 * 16000]


def test_empty_final_text_emits_nothing(monkeypatch):
    monkeypatch.setattr(firered_asr2_handler, "transcribe", lambda *a, **k: "")
    assert list(_handler().process(_vad(1.0, "final"))) == []


def test_progressive_failure_is_swallowed_and_final_failure_is_reported(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("cuda oom")

    monkeypatch.setattr(firered_asr2_handler, "transcribe", boom)
    assert list(_handler().process(_vad(1.0, "progressive"))) == []
    out = list(_handler().process(_vad(1.0, "final")))
    assert isinstance(out[0], TranscriptionFailure)
    assert "RuntimeError" in out[0].message


def test_transcribe_for_rest_returns_text_and_language_tuple(monkeypatch):
    monkeypatch.setattr(firered_asr2_handler, "transcribe", lambda *a, **k: "文本")
    assert _handler()._transcribe(np.zeros(1600, dtype=np.float32), "zh") == ("文本", "zh")
```

- [ ] **Step 2: 运行确认失败**

Run: `$env:PYTHONPATH='src'; python -m pytest tests/test_firered_asr2_handler.py -q`
Expected: FAIL，`ModuleNotFoundError: ... firered_asr2_handler`。

- [ ] **Step 3: 写适配模块**

两个函数，函数体内按 Task 0 结论文件第 2 节的官方调用方式实现；第三方包在函数体内延迟导入，导入失败让原始的 `ModuleNotFoundError` 直接抛出。`transcribe` 把 float32 数组转成官方要求的 int16 PCM 后调用官方方法，返回去掉首尾空白的文本。

- [ ] **Step 4: 写 handler**

`setup()`：
- `self.model_name`、`self.device = resolve_device(device, ...)`、`self.language`、`self.max_utterance_s`。
- 模型路径形如本地路径且不存在时抛 `ModelWeightsMissingError`（判定方式同 `TTS/voxcpm_tts_handler.py:316-318` 的 `_looks_like_local_path`）。
- `self.model = load_aed(...)`：包住这一步调用，把 `ModuleNotFoundError` 转成 `ImportError`，消息含 `Install it with pip install "speech-to-speech[fireredasr2s]"`（照 `STT/sense_voice_handler.py:75-97` 的写法）。然后 `warmup()`（1 s 全零音频）。
- 设 `self.language_capabilities = SpeechLanguageCapabilities(supports_language_selection=True, supports_auto=(language == "auto"))`（`languages` 留 `None`，待 Task 0 确认语种清单后由后续计划补）。

`process(vad_audio)`：
- `progressive`：调 `transcribe`，异常则 `logger.warning` 并 `return`；成功产出 `PartialTranscription`。
- `final`：音频超过 `max_utterance_s * 16000` 则截断并 `logger.warning`；调 `transcribe`；空串则 `return`；异常产出 `TranscriptionFailure(message=f"STT failed: {type(exc).__name__}: {exc}", ...)`；否则 `self._record_final_stt(vad_audio, 耗时)` 后产出 `Transcription`，`language_code` 为配置语种（`auto` 时为 `None`），`speech_stopped_at_s=vad_audio.speech_end_at_s`。

模块里从适配模块导入 `load_aed`、`transcribe` 两个名字（测试直接替换 handler 模块上的绑定）。

- [ ] **Step 5: 写 setup 的测试**

```python
def test_setup_without_optional_package_names_the_extra(monkeypatch):
    def missing(*args, **kwargs):
        raise ModuleNotFoundError("No module named 'firered'")

    monkeypatch.setattr(firered_asr2_handler, "load_aed", missing)
    handler = FireRedASR2Handler.__new__(FireRedASR2Handler)
    with pytest.raises(ImportError, match=r"speech-to-speech\[fireredasr2s\]"):
        handler.setup(model_name="org/model", device="cpu")
```

- [ ] **Step 6: 运行确认通过**

Run: `$env:PYTHONPATH='src'; python -m pytest tests/test_firered_asr2_handler.py tests/test_backend_registry.py -q`
Expected: 全部通过。

---

### Task 3: 合成后端的参数、注册表与模型卡

**Files:**
- Create: `src/speech_to_speech/arguments_classes/firered_tts3_arguments.py`
- Modify: `src/speech_to_speech/backend_registry.py`（`TTS_BACKENDS`）
- Modify: `src/speech_to_speech/models/builtin.py`
- Modify: `tests/test_model_registry.py`
- Test: `tests/test_backend_registry.py`

**Interfaces:**
- Produces: `TTS_BACKENDS["firered-tts3"]`，`config_prefix="firered_tts3"`，`required_extra="fireredtts3"`，`config_type=FireRedTTS3HandlerArguments`，`create_handler=_simple_handler_factory("speech_to_speech.TTS.firered_tts_handler", "FireRedTTSHandler", setup_should_listen=True, context_kwargs=True)`。
- Produces: 归一化后的 setup 入参键集合恰为 `{"model_name", "device", "use_half", "ref_audio", "ref_text", "language", "language_detect", "text_normalize", "temperature", "top_k"}`。

- [ ] **Step 1: 写失败的测试**

```python
def test_firered_tts3_backend_is_registered_with_its_optional_extra():
    spec = TTS_BACKENDS["firered-tts3"]

    assert spec.kind == "tts"
    assert spec.config_prefix == "firered_tts3"
    assert spec.required_extra == "fireredtts3"
    assert spec.vram_mb is None


def test_firered_tts3_cli_config_is_normalized_for_the_handler():
    args = parse_arguments(
        [
            "--tts", "firered-tts3",
            "--firered_tts3_ref_audio", "voices/a.wav",
            "--firered_tts3_ref_text", "这是参考音频的逐字转写。",
        ]
    )

    assert args.tts_backend.config == {
        "model_name": "FireRedTeam/FireRedTTS3",
        "device": "auto",
        "use_half": True,
        "ref_audio": "voices/a.wav",
        "ref_text": "这是参考音频的逐字转写。",
        "language": "zh",
        "language_detect": False,
        "text_normalize": True,
        "temperature": None,
        "top_k": None,
    }
```

`test_model_registry.py`：卡片数 `== 17`，后端合计 `== 38`。

- [ ] **Step 2: 运行确认失败**

Run: `$env:PYTHONPATH='src'; python -m pytest tests/test_backend_registry.py -k firered_tts3 tests/test_model_registry.py -q`
Expected: FAIL，`KeyError: 'firered-tts3'`。

- [ ] **Step 3: 写参数 dataclass 并注册**

`FireRedTTS3HandlerArguments`：

| 字段 | 默认 |
|---|---|
| `firered_tts3_model_name: str` | `"FireRedTeam/FireRedTTS3"` |
| `firered_tts3_device: str` | `"auto"` |
| `firered_tts3_use_half: bool` | `True` |
| `firered_tts3_ref_audio: str \| None` | `None` |
| `firered_tts3_ref_text: str \| None` | `None` |
| `firered_tts3_language: str` | `"zh"` |
| `firered_tts3_language_detect: bool` | `False` |
| `firered_tts3_text_normalize: bool` | `True` |
| `firered_tts3_temperature: float \| None` | `None`（不传给模型） |
| `firered_tts3_top_k: int \| None` | `None`（不传给模型） |

模型卡 `id="fireredtts3-base"`、`name="FireRedTTS3-Base"`、`kind="tts"`、`version="base"`、其余同 Task 1 的取值方式，`notes` 写明"零样本克隆，需参考音频；官方 README 附'克隆仅限学术研究'声明"。

- [ ] **Step 4: 运行确认通过**

Run: `$env:PYTHONPATH='src'; python -m pytest tests/test_backend_registry.py tests/test_model_registry.py -q`
Expected: 全部通过。

---

### Task 4: 合成 handler 与适配模块

**Files:**
- Create: `src/speech_to_speech/TTS/firered_tts_adapter.py`
- Create: `src/speech_to_speech/TTS/firered_tts_handler.py`
- Test: `tests/test_firered_tts_handler.py`

**Interfaces:**
- Consumes: Task 3 的参数键；Task 0 结论文件第 4、5 节。
- Produces（适配模块，`firered_tts_adapter.py`）:
  - `load_tts3(model_name: str, *, device: str, use_half: bool) -> Any`
  - `synthesize_tts3(model: Any, text: str, *, ref_audio: str, ref_text: str | None, language: str | None, text_normalize: bool, temperature: float | None, top_k: int | None) -> tuple[np.ndarray, int]`
    返回（float32 单声道波形, 原生采样率）。
- Produces（handler）: `class FireRedTTSHandler(BaseTTSHandler)`；属性 `sample_rate: int`；`_synthesize_chunks(text: str) -> Iterator[np.ndarray]`。

- [ ] **Step 1: 写失败的测试**

```python
from speech_to_speech.model_registry import ModelWeightsMissingError
from speech_to_speech.pipeline.handler_types import TTSInput
from speech_to_speech.pipeline.messages import AUDIO_RESPONSE_DONE, EndOfResponse
from speech_to_speech.TTS import firered_tts_handler
from speech_to_speech.TTS.firered_tts_handler import FireRedTTSHandler


def _handler(ref_audio: str = "ref.wav", **overrides) -> FireRedTTSHandler:
    handler = object.__new__(FireRedTTSHandler)
    handler.model = object()
    handler.sample_rate = 24000
    handler.ref_audio = ref_audio
    handler.ref_text = "参考文本"
    handler.gen_params = {"language": "zh", "language_detect": False, "text_normalize": True, "temperature": None, "top_k": None}
    for key, value in overrides.items():
        setattr(handler, key, value)
    return handler


def _sine(seconds: float, rate: int) -> np.ndarray:
    return (0.2 * np.sin(2 * np.pi * 1000 * np.arange(int(seconds * rate)) / rate)).astype(np.float32)


def _input(text: str = "你好", **overrides) -> TTSInput:
    return TTSInput(text=text, language_code="zh", tts_language_code="zh", **overrides)


def _blocks(handler: FireRedTTSHandler, tts_input: TTSInput) -> list[np.ndarray]:
    return list(handler.process(tts_input))


@pytest.mark.parametrize("rate", [24000, 22050])
def test_output_is_16k_int16_padded_blocks(monkeypatch, rate):
    monkeypatch.setattr(firered_tts_handler, "synthesize_tts3", lambda *a, **k: (_sine(1.0, rate), rate))
    handler = _handler()
    handler.sample_rate = rate

    blocks = _blocks(handler, _input("一句"))

    assert all(block.dtype == np.int16 and block.size == 512 for block in blocks)
    assert abs(sum(block.size for block in blocks) - 16000) <= 2 * 512


def test_end_of_response_emits_done():
    assert _blocks(_handler(), EndOfResponse(turn_id="t", turn_revision=1)) == [AUDIO_RESPONSE_DONE]


def test_session_voice_override_that_is_an_audio_path_is_used(monkeypatch):
    refs: list[str] = []
    monkeypatch.setattr(firered_tts_handler, "synthesize_tts3", lambda model, text, *, ref_audio, **kw: refs.append(ref_audio) or (_sine(0.1, 24000), 24000))
    monkeypatch.setattr(firered_tts_handler, "_resolve_audio_path", lambda value: value if value == "b.wav" else None)

    list(_handler().process(_input("一句", runtime_config=_session_voice("b.wav"))))

    assert refs == ["b.wav"]


def test_session_voice_override_that_is_a_preset_name_is_ignored(monkeypatch):
    refs: list[str] = []
    monkeypatch.setattr(firered_tts_handler, "synthesize_tts3", lambda model, text, *, ref_audio, **kw: refs.append(ref_audio) or (_sine(0.1, 24000), 24000))
    monkeypatch.setattr(firered_tts_handler, "_resolve_audio_path", lambda value: None)

    list(_handler().process(_input("一句", runtime_config=_session_voice("aiden"))))

    assert refs == ["ref.wav"]


def test_setup_without_optional_package_names_the_extra(monkeypatch):
    def missing(*args, **kwargs):
        raise ModuleNotFoundError("No module named 'firered'")

    monkeypatch.setattr(firered_tts_handler, "load_tts3", missing)
    handler = FireRedTTSHandler.__new__(FireRedTTSHandler)
    with pytest.raises(ImportError, match=r"speech-to-speech\[fireredtts3\]"):
        handler.setup(Event(), model_name="org/model", device="cpu", ref_audio="ref.wav")


def test_setup_requires_an_existing_reference_audio(monkeypatch):
    monkeypatch.setattr(firered_tts_handler, "load_tts3", lambda *a, **k: object())
    handler = FireRedTTSHandler.__new__(FireRedTTSHandler)
    with pytest.raises(ModelWeightsMissingError, match="ref_audio"):
        handler.setup(Event(), model_name="m", device="cpu", ref_audio="/missing/ref.wav")


def test_synthesize_chunks_for_rest_yields_native_audio(monkeypatch):
    monkeypatch.setattr(firered_tts_handler, "synthesize_tts3", lambda *a, **k: (_sine(0.1, 24000), 24000))
    assert next(_handler()._synthesize_chunks("你好")).dtype == np.float32
```

`_session_voice` 是测试文件里的辅助函数，放在上面测试代码的辅助函数区（`RuntimeConfig` 的导入方式照 `tests/test_zerogpu_tts.py:134-146`）：

```python
def _session_voice(name: str) -> RuntimeConfig:
    config = RuntimeConfig()
    config.session.audio.output.voice = name
    return config
```

- [ ] **Step 2: 运行确认失败**

Run: `$env:PYTHONPATH='src'; python -m pytest tests/test_firered_tts_handler.py -q`
Expected: FAIL，`ModuleNotFoundError`。

- [ ] **Step 3: 写适配模块**

按 Task 0 结论文件第 4 节的官方调用方式实现两个函数；第三方包在函数体内延迟导入，导入失败让原始的 `ModuleNotFoundError` 直接抛出。`temperature` / `top_k` 为 `None` 时不传给模型。

- [ ] **Step 4: 写 handler**

`setup(should_listen, model_name, device, use_half, ref_audio, ref_text, language, language_detect, text_normalize, temperature, top_k, cancel_scope=None, speculative_turns=None, **_kwargs)`：
- 存 `should_listen`、`model_name`、`ref_audio`、`ref_text`、`cancel_scope`、`speculative_turns`、`gen_params`（五个生成参数）。
- `ref_audio` 为空或解析不到已存在的文件 → `ModelWeightsMissingError`，消息含 `ref_audio`。`ref_text` 为空只 `logger.warning`。
- `self.model = load_tts3(...)`：包住这一步调用，把 `ModuleNotFoundError` 转成含 `speech-to-speech[fireredtts3]` 的 `ImportError`。然后设 `self.sample_rate = DEFAULT_NATIVE_SAMPLE_RATE`（模块常量，取自结论文件确认的原生采样率）。
- `self.language_capabilities = SpeechLanguageCapabilities(supports_language_selection=True, supports_auto=language_detect)`。

`process(tts_input)`：`EndOfResponse` 且过 `_gate_end_of_response` → `yield AUDIO_RESPONSE_DONE`；`_admit_input` 不过则返回；解析音色（响应级 `response.audio.output.voice` 优先于 `runtime_config.session.audio.output.voice`；值能被 `_resolve_audio_path` 解析成文件路径才采用，否则 `logger.warning` 并用默认 `ref_audio`）；然后与 `TTS/voxcpm_tts_handler.py:248-307` 相同的流程：`soxr.ResampleStream` → `PCMBlockBuffer(512)` → 尾部补零，`timer.first_yield()` 在每个输出块前调用，`_is_stale` 时停止。合成异常记日志并 `return`（不抛）。

`_synthesize_chunks(text)`：调 `synthesize_tts3`，把波形作为一个 float32 数组 yield。

- [ ] **Step 5: 运行确认通过**

Run: `$env:PYTHONPATH='src'; python -m pytest tests/test_firered_tts_handler.py tests/test_backend_registry.py -q`
Expected: 全部通过。

---

### Task 5: 配置路径解析、参数目录与文档

**Files:**
- Modify: `src/speech_to_speech/config.py:53-67`（`_PATH_FIELDS`）
- Modify: `docs/parameter-catalog.yaml`
- Modify: `docs/model-combination-matrix-CN.md`
- Test: `tests/test_config_path_fields.py`（新建）

**Interfaces:**
- Consumes: Task 1、Task 3 的字段名。
- Produces: `firered_asr2_aed_model_name`、`firered_tts3_model_name`、`firered_tts3_ref_audio` 三个字段按 YAML 所在目录解析相对路径。

- [ ] **Step 1: 写失败的测试**

```python
import os

from speech_to_speech.arguments_classes.firered_asr2_aed_stt_arguments import FireRedASR2AEDSTTHandlerArguments
from speech_to_speech.arguments_classes.firered_tts3_arguments import FireRedTTS3HandlerArguments
from speech_to_speech.config import ConfigDocument, _settings


def test_firered_paths_resolve_relative_to_the_yaml_directory(tmp_path):
    document = ConfigDocument(path=tmp_path / "prod.yaml", data={})

    tts = _settings(
        document, {"firered_tts3_ref_audio": "ref.wav"}, FireRedTTS3HandlerArguments, ("blocks", "tts-main"), os.environ
    )
    stt = _settings(
        document,
        {"firered_asr2_aed_model_name": "models/aed"},
        FireRedASR2AEDSTTHandlerArguments,
        ("blocks", "stt-main"),
        os.environ,
    )

    assert tts["firered_tts3_ref_audio"] == str(tmp_path / "ref.wav")
    assert stt["firered_asr2_aed_model_name"] == str(tmp_path / "models" / "aed")
```

（直接测 `config.py` 里负责路径展开的 `_settings`（L287-341），不依赖完整配置文件的校验。）

- [ ] **Step 2: 运行确认失败**

Run: `$env:PYTHONPATH='src'; python -m pytest tests/test_config_path_fields.py -k firered_paths -q`
Expected: FAIL，两个路径仍是相对路径。

- [ ] **Step 3: 加路径字段**

`_PATH_FIELDS` 加三个字段名。

- [ ] **Step 4: 运行确认通过**

Run: `$env:PYTHONPATH='src'; python -m pytest tests/test_config_path_fields.py -q`
Expected: 通过。

- [ ] **Step 5: 参数目录加两个后端的条目**

在 `docs/parameter-catalog.yaml` 里为 `stage: stt` / `backend: firered-asr2-aed` 的五个参数、`stage: tts` / `backend: firered-tts3` 的十个参数各加一条。字段取值的词汇（`effect`、`exposure`、`impact`、`change_cost`、`risk` 等）照同阶段相邻后端（`qwen3-asr`、`qwen3`）的条目：启动期才生效的用"改后需重启"一类的值，其余保持一致。`anchor` 与 `source_ref` 写 `arguments_classes/<文件>.py:<行号>`。

- [ ] **Step 6: 校验目录并通过控制台目录测试**

Run: `cd console\backend; .venv\Scripts\python.exe scripts/validate_catalog_schema.py; .venv\Scripts\python.exe -m pytest tests/unit/test_catalog_schema_drift.py -q`
Expected: 校验无输出错误，测试通过。

- [ ] **Step 7: 更新组合矩阵文档**

`docs/model-combination-matrix-CN.md` 加两行（识别 AED、合成 TTS3-Base），列的内容照现有行：语言、是否流式、显存（写"待实测"或 Task 0 的实测值）、许可与用途声明。

---

### Task 6: 控制台音色库支持 TTS3

**Files:**
- Modify: `console/backend/app/services/voice_service.py:31-93,449-462`
- Test: `console/backend/tests/unit/test_voice_service.py`、`console/backend/tests/integration/test_voices.py`

**Interfaces:**
- Consumes: Task 3 的字段名 `firered_tts3_ref_audio`、`firered_tts3_ref_text`；Task 5 的参数目录条目。
- Produces: `GET /api/v1/voices/backends` 列出 `backend="firered-tts3"`、`catalogued=True`、`sources=["clone"]`；`POST /api/v1/voices` 接受 `backend="firered-tts3", source="clone"`。

- [ ] **Step 1: 写失败的测试**

单元测试，追加到现有 `test_backends_lists_the_three_catalogued_ones_and_the_b4_gap` 之后：

```python
def test_firered_tts3_is_catalogued_for_clone_only():
    row = {row["backend"]: row for row in voice_service.backends()["list"]}["firered-tts3"]

    assert row["catalogued"] is True
    assert row["sources"] == ["clone"]
    assert row["fields"] == {"refAudio": "firered_tts3_ref_audio", "refText": "firered_tts3_ref_text"}
    assert voice_service.bindings("design", "firered-tts3") is None
```

集成测试，追加到 `tests/integration/test_voices.py`：

```python
def test_firered_tts3_clone_voice_is_ready_without_precompute(client, monkeypatch):
    response, calls = _upload(client, monkeypatch, backend="firered-tts3")

    assert response.status_code == 201
    assert response.json()["data"]["status"] == "ready"
    assert calls == []
```

- [ ] **Step 2: 运行确认失败**

Run: `cd console\backend; .venv\Scripts\python.exe -m pytest tests/unit/test_voice_service.py tests/integration/test_voices.py -k firered -q`
Expected: FAIL，`KeyError: 'firered-tts3'`。

- [ ] **Step 3: 改三张表**

- `BINDINGS` 加 `("clone", "firered-tts3"): {"refAudio": "firered_tts3_ref_audio", "refText": "firered_tts3_ref_text"}`。
- `BACKEND_FIELDS` 加 `"firered-tts3": {"refAudio": "firered_tts3_ref_audio", "refText": "firered_tts3_ref_text"}`。
- `PATCH_COMPATIBLE` 加 `"firered-tts3"`。
- `backends()` 里的元组 `("qwen3", "openai_compatible", "kokoro")` 加 `"firered-tts3"`。

- [ ] **Step 4: 运行确认通过**

Run: `cd console\backend; .venv\Scripts\python.exe -m pytest tests/unit/test_voice_service.py tests/integration/test_voices.py -q`
Expected: 全部通过（含既有的 qwen3 克隆、kokoro 测试）。

---

### Task 7: REST 端点契约

**Files:**
- Test: `tests/test_firered_rest_contract.py`

**Interfaces:**
- Consumes: Task 2 的 `_transcribe`；Task 4 的 `sample_rate`、`_synthesize_chunks`。
- Produces: 无新代码；两个测试钉住 `api/openai_realtime/audio_services.py:174-178` 与 `:306-312` 依赖的形状。

- [ ] **Step 1: 写测试**

```python
def test_stt_handler_exposes_what_the_transcriptions_endpoint_unpacks():
    handler = FireRedASR2Handler.__new__(FireRedASR2Handler)
    assert hasattr(handler, "_transcribe")


def test_tts_handler_exposes_what_the_speech_endpoint_falls_back_to():
    handler = FireRedTTSHandler.__new__(FireRedTTSHandler)
    handler.sample_rate = 24000

    assert handler.sample_rate == 24000
    assert hasattr(handler, "_synthesize_chunks")
```

- [ ] **Step 2: 运行**

Run: `$env:PYTHONPATH='src'; python -m pytest tests/test_firered_rest_contract.py -q`
Expected: 通过。若第一条失败，说明 Task 2 的方法名写错，回到 Task 2 修正。

---

### Task 8: 本机集成验收

**Files:**
- Modify: `src/speech_to_speech/backend_registry.py`（两个 `BackendSpec` 的 `vram_mb`）、`src/speech_to_speech/models/builtin.py`（两张卡的 `min_vram_gb`）
- Create（不入库）: `.superpowers/sdd/2026-11-29-firered-plan/acceptance.md`

**Interfaces:**
- Consumes: Task 0 的 30 条音频。
- Produces: `vram_mb` 与 `min_vram_gb` 填上实测值；一份验收记录。

- [ ] **Step 1: 用 AED 起真实管线并跑一轮对话**

在本机以 `--stt firered-asr2-aed` 起管线（其余沿用 `config/local/prod.yaml`），用 `scripts/e2e_realtime_test.py` 送 Task 0 的音频。
Expected: 转写非空、返回音频非空；日志里有最终段 STT 耗时。

- [ ] **Step 2: 用 TTS3 起真实管线并跑一轮对话**

以 `--tts firered-tts3 --firered_tts3_ref_audio <参考音频> --firered_tts3_ref_text <对应文字>` 起管线，跑同一脚本。
Expected: 返回音频可听、采样率 16 kHz、块长 512；TTFA 指标非空。

- [ ] **Step 3: 记录指标并对照通过线**

写入 `acceptance.md`：AED 的 CER（须不高于 SenseVoice 同批）、5 s 音频 P95 转写耗时（须 ≤ 600 ms）、TTS3 首句 TTFA（须 ≤ 2.5 s）、两者的显存峰值。
Expected: 四项都有数值。不达线的，在记录里写明哪项没过，并把结论同步到设计文档第 9 节风险表。

- [ ] **Step 4: 50 轮稳定性**

Run: 连续 50 轮对话脚本。
Expected: 无崩溃；结束时的显存占用不高于第 10 轮之后的占用加 200 MB。

- [ ] **Step 5: 回填显存数值并跑全量测试**

把 Step 3 的峰值换算成 MiB 填入 `vram_mb`，GB 填入 `min_vram_gb`；更新 Task 1、Task 3 测试里的 `is None` 断言为具体数值。
Run: `$env:PYTHONPATH='src'; python -m pytest tests/ -q`
Expected: 除与本计划无关的既有失败外全部通过。
