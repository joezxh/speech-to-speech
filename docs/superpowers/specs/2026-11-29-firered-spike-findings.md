# FireRed ASR2-AED / TTS3 接入 Spike 实测结论（2026-11-29）

本文件是计划 `docs/superpowers/plans/2026-11-29-firered-asr2-aed-tts3.md` 的 Task 0 强制产物：
两个适配模块（`src/speech_to_speech/STT/firered_asr2_adapter.py`、
`src/speech_to_speech/TTS/firered_tts_adapter.py`）的唯一官方接口依据。
最终运行数据见 `.superpowers/sdd/2026-11-29-firered-plan/acceptance.md`。

## 1. 环境与依赖

- 本机：Windows 11，RTX 5070 Ti 12GB Laptop，Python 3.14 裸 venv + 项目 `.venv`（torch 2.11.0+cu128 / transformers 5.18.0）叠加 overlay 目录。
- 官方代码：ASR2S 克隆到 `.superpowers/sdd/2026-11-29-firered-plan/src/FireRedASR2S`；TTS3 克隆到 `D:/projects/github/FireRedTTS3`，均通过 `PYTHONPATH` 引入。
- GitHub 直连不通，权重经 ModelScope 断点续传下载到 `cache/FireRedASR2-AED`、`cache/FireRedTTS3`。
- **裁决**：两个官方仓库均无 pip 包 → `BackendSpec.required_extra=None`，缺依赖时由 handler 的 `ImportError` 提示 git 安装命令。
- 权重下载：ASR2-AED ~4.5GB；TTS3-Base `fireredtts3_base/model.safetensors` 8482608484 B + `redae/model.safetensors` 3.78GB + `campp` + `text_tokenizer`。

## 2. ASR2-AED 接口（逐字引用官方源码）

`fireredasr2s/fireredasr2/asr.py:24-47`：

```python
class FireRedAsr2Config:
    use_gpu: bool = True
    use_half: bool = False
    beam_size: int = 3
    nbest: int = 1
    ...
class FireRedAsr2:
    @classmethod
    def from_pretrained(cls, asr_type, model_dir, config=FireRedAsr2Config()):
        assert asr_type in ["aed", "llm"]
```

`asr.py:96-105`（高层接口吃 wav **文件路径**，不是波形数组；失败时返回空文本而非抛异常）：

```python
    def transcribe(self, batch_uttid, batch_wav_path):
        batch_uttid_origin = batch_uttid
        try:
            feats, lengths, durs, batch_wav_path, batch_uttid = \
                self.feat_extractor(batch_wav_path, batch_uttid)
            if feats is None:
                return [{"uttid": uttid, "text":""} for uttid in batch_uttid_origin]
        except:
            traceback.print_exc()
            return [{"uttid": uttid, "text":""} for uttid in batch_uttid_origin]
```

`asr.py:119-124`（beam_size 在内部解码路径生效）：

```python
                hyps = self.model.transcribe(
                    feats, lengths,
                    self.config.beam_size,
                    self.config.nbest,
                    self.config.decode_max_len,
```

**裁决**：适配层 `FireRedAsr2.from_pretrained("aed", dir, FireRedAsr2Config(use_gpu, use_half, beam_size=1))`；
beam 1 是官方实时 CLI 默认（dataclass 默认 3），实测快 20% 且输出一致。
`language` 只作管线标注，**不传模型**（模型无语种开关）；输出无标点，标点留待 FireRedPunc。

## 3. ASR2-AED 运行数据

- 官方 hello_zh.wav（2.32s）：转写 `你好世界`，正确；整轮对话 `stt=0.77s`。
- 5s/33 字语音：逐字 0 错；同批 SenseVoice 把"三点"ITN 成"3点"（1 错）。
- 6s/33 字 HTTP 全程中位 2.64s（beam 1，RTF≈0.44）→ 未达 ≤600ms 线；原因是自回归解码步数随文本长度线性增长，已写入风险表。
- fp16 峰值显存 `torch.cuda.max_memory_allocated` = 2250 MiB；50 轮对话稳定性 0 失败。

## 4. TTS3 接口（逐字引用官方源码）

`fireredtts3/core.py:238-253`（Base 类合成入口是 `generate()`；`generate_tts()` 在 Instruct 类上）：

```python
    def generate(
        self,
        # Input
        text: str,
        language: Optional[str] = None,
        prompt_text: str = "",
        prompt_audio: Optional[torch.Tensor] = None,
        prompt_audio_sr: Optional[int] = None,
        # Inference
        stop_threshold: float = 0.5,
        n_timesteps: int = 10,
        inference_cfg: float = 2.0,
        seed: int = 1234,
```

`fireredtts3/llm/fireredtts3_base.py:312-314`（语言必须是 tag 名，不是 ISO 码）：

```python
        lang_tag = f'<|{language}|>'
        assert lang_tag in MULTI_LANG_TAGS+MULTI_DIALECT_TAGS, f'invalid language: {language}'
        input_text = f'{lang_tag}<|sot|>{prompt_text}{text}<|eot|>'
```

**裁决**：适配层维护 ISO→tag 映射（`zh`→`Chinese` 等，`auto`→`None` 走模型自动检测）；
调用参数固定为 `n_timesteps` / `inference_cfg` / `seed`，**没有** temperature/top_k。

## 5. TTS3 运行数据

- 官方代码三处写死 `attn_implementation='flash_attention_2'`；Windows 无 wheel → 适配层 monkeypatch `Qwen3Config.__init__` 降级 sdpa（仅当 flash-attn 不可导入时生效，进程级副作用已写入风险表）。
- 官方 `from_pretrained` 只做 bf16 autocast，不转权重；fp32 权重 12.26GB 进不了 12GB 卡 → 适配层 `use_half=True` 时把 `redae`/`tts_core`/`spk_extractor` 转 bfloat16，并在 `generate` 外包 `torch.autocast(bfloat16)` 以覆盖官方 autocast 区域外的 fp32 conv。
- 实测：加载 43s，稳态显存 5863 MiB，合成峰值近整卡；2.72s 音频耗时 29-51s（**RTF≈11**）；音质合格（回灌 SenseVoice ASR 逐字命中 `你好，我是语音助手小安。`）。
- **裁决**：不进实时对话链路，仅离线/研究用途；官方 README 的"克隆仅限学术研究"声明已如实标注在模型卡/矩阵/设计文档。

## 6. 待定项裁决汇总

| 待定项 | 裁决 |
|---|---|
| 声纹解码能力 | 不在本计划范围，沿用既有 137 网关链路 |
| AED 无标点 | 输出裸文本；FireRedPunc 留后续阶段 |
| AED 情感标签 | 无；换掉 SenseVoice 后 pipeline 内情感服务失效已写入风险表 |
| TTS3 无预设音色 | 音色库只支持 clone，参考音频为必填参数 |
| TTS3 实时性 | 不达标，定位离线/研究后端 |
| 权重许可再分发 | 仅本地下载使用，不随仓库分发 |
