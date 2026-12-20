"""Static model cards shipped with speech-to-speech.

These are metadata only. None of these cards loads weights or imports handlers.
"""

from __future__ import annotations

from speech_to_speech.model_registry import ModelCard


def builtin_model_cards() -> tuple[ModelCard, ...]:
    return (
        ModelCard(
            id="qwen3-asr-1.7b-hf",
            name="Qwen3-ASR-1.7B",
            kind="stt",
            version="1.7b-hf",
            provider="Alibaba Qwen",
            weight_format="safetensors",
            backend_name="qwen3-asr",
            repo_id="Qwen/Qwen3-ASR-1.7B-hf",
            model_file_names="qwen3-asr-0.6b-hf;qwen3-asr-model-hf;Qwen3-ASR-1.7B-hf",
            min_vram_gb=1.8,
            status="available",
            notes="docs/hardware/performance-assumptions.md 实测口径；代码 help 另标约 4 GB。",
        ),
        ModelCard(
            id="sensevoice-small",
            name="SenseVoiceSmall",
            kind="stt",
            version="small",
            provider="Alibaba FunAudioLLM",
            weight_format="safetensors",
            backend_name="sense-voice",
            repo_id="FunAudioLLM/SenseVoiceSmall",
            model_file_names="sensevoice-small;SenseVoiceSmall",
            license="Apache-2.0",
            min_vram_gb=0.4,
            status="available",
            notes=(
                "FunASR CTC 非自回归模型，约 90 M 参数，FP16 显存 ~0.4 GB；"
                "支持 zh/en/yue/ja/ko + 情感事件标签输出；项目当前 prod.yaml 默认 STT 后端，RTF≈0.06。"
            ),
        ),
        ModelCard(
            id="fireredasr2-aed",
            name="FireRedASR2-AED",
            kind="stt",
            version="aed",
            provider="FireRedTeam (Xiaohongshu)",
            weight_format="torch-archive",
            backend_name="firered-asr2-aed",
            repo_id="FireRedTeam/FireRedASR2-AED",
            model_file_names="firered-asr2-aed;FireRedASR2-AED",
            license="Apache-2.0",
            min_vram_gb=2.2,
            status="available",
            notes=(
                "注意力编解码识别模型，1152M 参数（fp16 权重 ~2.2 GB）；整段非流式，不出情感标签，"
                "无语种开关，输出不带标点（标点由 FireRedPunc 提供，后续阶段接入）。"
                "2026-11-29 实测峰值 2250 MiB（RTX 5070 Ti 12GB Laptop，fp16）；"
                "实时解码 RTF≈0.35-0.5（beam 1），长句转写明显慢于 SenseVoice，适合短轮对话。"
            ),
        ),
        ModelCard(
            id="sensevoice-large",
            name="SenseVoiceLarge",
            kind="stt",
            version="large",
            provider="Alibaba FunAudioLLM",
            weight_format="safetensors",
            backend_name="sense-voice",
            repo_id="FunAudioLLM/SenseVoiceLarge",
            model_file_names="sensevoice-large;SenseVoiceLarge",
            license="Apache-2.0",
            min_vram_gb=1.5,
            status="available",
            notes=(
                "FunASR CTC 非自回归模型，比 Small 大一档（论文称比 Whisper-large 快 15x）；"
                "支持 50+ 语言，多语种覆盖显著优于 Small；"
                "与 Small 共用 sense-voice 后端与 handler，仅需改 sense_voice_stt_model_name 即可切换；"
                "handler 中 SER 情感 hook 为 best-effort，若 Large 架构差异导致 hook 失败仅失去 SER 置信度，转写不受影响。"
            ),
        ),
        ModelCard(
            id="qwen3-tts-1.7b-customvoice",
            name="Qwen3-TTS-12Hz-1.7B-CustomVoice",
            kind="tts",
            version="12hz-1.7b",
            provider="Alibaba Qwen",
            weight_format="safetensors",
            backend_name="qwen3",
            repo_id="Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice",
            model_file_names="qwen3-tts-model;Qwen3-TTS-12Hz-1.7B-CustomVoice",
            min_vram_gb=3.4,
            status="available",
            notes="许可未核实，license=None。",
        ),
        ModelCard(
            id="fireredtts3-base",
            name="FireRedTTS3-Base",
            kind="tts",
            version="base",
            provider="FireRedTeam (Xiaohongshu)",
            weight_format="safetensors",
            backend_name="firered-tts3",
            repo_id="FireRedTeam/FireRedTTS3",
            model_file_names="fireredtts3;FireRedTTS3",
            min_vram_gb=5.8,
            status="available",
            notes=(
                "约 3.1B 参数（主体 2.12B + REDAE 编解码器 0.94B），权重 fp32 存储 12.26 GB；"
                "官方只 autocast 不转权重，12GB 卡必须由适配层转 bf16（实测稳态 5863 MiB）。"
                "代码写死 cuda + flash_attention_2（无 Windows wheel，适配层降级 sdpa）。"
                "零样本克隆，需参考音频；官方 README 附“克隆仅限学术研究”声明。"
                "2026-11-29 实测 RTF≈11（RTX 5070 Ti 12GB Laptop，2.72s 音频约 29s），"
                "音质合格（ASR 回灌逐字命中）但不满足实时对话。"
            ),
        ),
        ModelCard(
            id="qwen3.5-4b-transformers",
            name="Qwen3.5-4B (transformers)",
            kind="llm",
            version="3.5-4b",
            provider="Alibaba Qwen",
            weight_format="safetensors",
            backend_name="transformers",
            repo_id="Qwen/Qwen3.5-4B",
            model_file_names="qwen3.5-2b;qwen3.5-4b;Qwen3.5-4B",
            min_vram_gb=8.0,
            status="available",
            notes="默认 FP16 约 8 GB；4bit NF4 约 2.1 GB。",
        ),
        ModelCard(
            id="breeze-tts-2",
            name="Breeze TTS 2",
            kind="tts",
            version="2",
            provider="BreezeBlue",
            weight_format="safetensors",
            backend_name="breeze-tts-2",
            repo_id="BreezeBlue/Breeze-TTS-2",
            min_vram_gb=7.7,
            license="BreezeBlue Research and Non-Commercial License",
            status="planned",
            notes=(
                "项目已取得 BreezeBlue 商业授权（2026-11-12 用户确认），可商用自托管 Breeze TTS 2 权重；"
                "官方权重许可证名仍为 BreezeBlue Research and Non-Commercial License，商用权来自单独商业授权。"
                "status=planned 仅因 Spec B 适配层尚未实现，不再是许可 gate。"
                "本列为官方 eager 显存 7.7 GiB；--fast-all 快路径 14.4 GiB 需 24 GB 卡，"
                "叠加 4.6 GB 管线后约 12.3 GB / 19 GB，可作商用部署预算参考。"
                "官方输出 24 kHz mono s16le PCM；本地流式 API 单并发、忙时 409；"
                "checkpoint 自带 audio_tokenizer；--revision 固定权重版本。"
                "路径 L（CosyVoice2）/ 路径 R（付费托管 API）为可选替代，不再是合规必需。"
            ),
        ),
        ModelCard(
            id="whisper-medium",
            name="Whisper-medium",
            kind="stt",
            version="medium",
            provider="OpenAI / MiniCPM-o 同源",
            weight_format="safetensors",
            backend_name="whisper",
            repo_id="openai/whisper-medium",
            model_file_names="whisper-medium",
            status="planned",
            notes="MiniCPM-o 4.5 同源组件，非 MiniCPM 品牌独立模型。",
        ),
        ModelCard(
            id="cosyvoice2",
            name="CosyVoice2",
            kind="tts",
            version="2",
            provider="Alibaba / MiniCPM-o 同源",
            weight_format="safetensors",
            backend_name="cosyvoice2",
            repo_id="FunAudioLLM/CosyVoice2-0.5B",
            status="available",
            notes=(
                "MiniCPM-o 4.5 同源组件，非 MiniCPM 品牌独立模型；"
                "同时承担 spec §6.4 路径 L 的 Breeze 替代位。"
                "官方代码仓库 LICENSE 为 Apache-2.0；权重许可已获取。"
                "项目定位为演示开源项目，商用部署所需的相关许可由实际应用方自行申请。"
                "backend_registry.py 已注册 cosyvoice2 后端，handler 位于 TTS/cosyvoice_handler.py。"
            ),
        ),
        ModelCard(
            id="minicpm-homologous-qwen3-8b",
            name="Qwen3-8B（MiniCPM-o 同源 LLM）",
            kind="llm",
            version="3-8b",
            provider="Alibaba Qwen / MiniCPM-o 同源",
            weight_format="safetensors",
            backend_name="transformers",
            repo_id="Qwen/Qwen3-8B",
            min_vram_gb=16.0,
            status="planned",
            notes="MiniCPM-o 4.5 同源组件，非 MiniCPM 品牌独立模型；Q8 约 8.5 GB / Q4 约 5.0 GB。",
        ),
        ModelCard(
            id="minicpm-2b",
            name="MiniCPM-2B",
            model_file_names="minicpm-2b",
            kind="llm",
            version="2b",
            provider="OpenBMB",
            weight_format="safetensors",
            backend_name="transformers",
            min_vram_gb=1.2,
            status="planned",
            notes="可选；docs/models.md 的 2B Q4 估值。repo_id 待 Spec B 核实后补。",
        ),
        ModelCard(
            id="minicpm-4b",
            name="MiniCPM-4B",
            kind="llm",
            version="4b",
            provider="OpenBMB",
            weight_format="safetensors",
            backend_name="transformers",
            status="planned",
            notes="可选；repo_id 与显存待 Spec B 核实后补。",
        ),
        ModelCard(
            id="voxcpm2-2b",
            name="VoxCPM2 2B",
            kind="tts",
            version="2b",
            provider="OpenBMB",
            weight_format="safetensors",
            backend_name="voxcpm",
            repo_id="openbmb/VoxCPM2",
            model_file_names="voxcpm2-2b;VoxCPM2",
            default_load_params={"voxcpm_tts_model_name": "openbmb/VoxCPM2"},
            min_vram_gb=8.0,
            license="Apache-2.0",
            status="available",
            notes=(
                "原生 48 kHz 输出，由 handler 重采样到管线 16 kHz；支持 30 种语言与 9 种中文方言；"
                "voxcpm 库要求 Python < 3.13。官方推荐显存 8 GB，叠加约 4.6 GB 管线建议 ≥ 16 GB。"
            ),
        ),
        ModelCard(
            id="voxcpm1.5-0.8b",
            name="VoxCPM1.5 0.8B",
            kind="tts",
            version="0.8b",
            provider="OpenBMB",
            weight_format="safetensors",
            backend_name="voxcpm",
            repo_id="openbmb/VoxCPM1.5",
            default_load_params={"voxcpm_tts_model_name": "openbmb/VoxCPM1.5"},
            license="Apache-2.0",
            status="available",
            notes=(
                "需求中的 VoxCPM2 0.8B 实际为 VoxCPM1.5，约 0.8B；原生 44.1 kHz 输出经 handler 重采样到 16 kHz；"
                "显存官方未给出；voxcpm 库要求 Python < 3.13。"
            ),
        ),
        ModelCard(
            id="voxcpm-0.5b",
            name="VoxCPM 0.5B",
            kind="tts",
            version="0.5b",
            provider="OpenBMB",
            weight_format="safetensors",
            backend_name="voxcpm",
            repo_id="openbmb/VoxCPM-0.5B",
            default_load_params={"voxcpm_tts_model_name": "openbmb/VoxCPM-0.5B"},
            license="Apache-2.0",
            status="available",
            notes=(
                "需求中的 VoxCPM2 0.5B 实际为 VoxCPM-0.5B，约 0.5B；原生 16 kHz 输出与管线一致；"
                "显存官方未给出；voxcpm 库要求 Python < 3.13。"
            ),
        ),
        ModelCard(
            id="minicpm-o-2-6",
            name="MiniCPM-o 2.6",
            kind="llm",
            version="2.6",
            provider="OpenBMB",
            weight_format="safetensors",
            backend_name="minicpm-o",
            repo_id="openbmb/MiniCPM-o-2_6",
            license="MiniCPM Model License",
            status="planned",
            notes=(
                "8B 全模态模型（SigLIP-400M + Whisper-medium-300M + ChatTTS-200M + Qwen2.5-7B），"
                "不是独立 TTS/STT/LLM 后端，需要 trust_remote_code；本仓仅登记元信息，不提供运行适配。"
            ),
        ),
        # 云端 API 模型（占位/第三方调用）：model_names 为分号分隔字符串，
        # 取自 OpenAI 官方模型文档（2026-11-30 核对），供 pipeline 配置直接选择。
        ModelCard(
            id="openai-transcription",
            name="OpenAI Transcription (API)",
            kind="stt",
            version="v1",
            provider="OpenAI",
            weight_format="remote",
            backend_name="openai",
            license="commercial API",
            status="available",
            deployment="cloud",
            model_names=(
                "gpt-transcribe;whisper-1;gpt-4o-transcribe;gpt-4o-mini-transcribe;gpt-4o-transcribe-diarize"
            ),
            notes=(
                "云端转写 API；模型名来源 https://developers.openai.com/api/docs/guides/speech-to-text 。"
                "对应 handler：src/speech_to_speech/STT/openai_compatible_handler.py；"
                "配置 openai_stt_base_url / openai_stt_api_key / openai_stt_model。"
            ),
        ),
        ModelCard(
            id="openai-speech",
            name="OpenAI Speech (API)",
            kind="tts",
            version="v1",
            provider="OpenAI",
            weight_format="remote",
            backend_name="openai",
            license="commercial API",
            status="available",
            deployment="cloud",
            model_names="gpt-4o-mini-tts;tts-1;tts-1-hd",
            notes=(
                "云端合成 API；模型名来源 https://developers.openai.com/api/docs/guides/text-to-speech 。"
                "其中 gpt-4o-mini-tts / tts-1 / tts-1-hd 官方标注 2027-01-06 停用，"
                "迁移路径为 Realtime API 的 gpt-realtime-2.1-mini（非 /v1/audio/speech）。"
            ),
        ),
        ModelCard(
            id="openai-chat-completions",
            name="OpenAI Chat Completions (API)",
            kind="llm",
            version="v1",
            provider="OpenAI",
            weight_format="remote",
            backend_name="chat-completions",
            license="commercial API",
            status="available",
            deployment="cloud",
            model_names=(
                "gpt-6.2-astra;gpt-6.2-sol;gpt-6.1-terra;gpt-6-luna;gpt-6-astra;gpt-6.1-sol;gpt-6-sol;"
                "gpt-5.6-sol;gpt-5.6-terra;gpt-5.6-luna;gpt-5.5;gpt-5.5-pro;gpt-5.4;gpt-5.4-pro;"
                "gpt-5.4-mini;gpt-5.2;gpt-5.2-pro;gpt-oss-120b;gpt-oss-20b"
            ),
            notes=(
                "云端 Chat Completions API；模型名来源 https://developers.openai.com/api/docs/models/all 。"
                "pipeline 配置走 chat-completions 后端（config_prefix=responses_api）。"
            ),
        ),
        ModelCard(
            id="openai-responses",
            name="OpenAI Responses (API)",
            kind="llm",
            version="v1",
            provider="OpenAI",
            weight_format="remote",
            backend_name="responses-api",
            license="commercial API",
            status="available",
            deployment="cloud",
            model_names=(
                "gpt-6.2-astra;gpt-6.2-sol;gpt-6.1-terra;gpt-6-luna;gpt-6-astra;gpt-6.1-sol;gpt-6-sol;"
                "gpt-5.6-sol;gpt-5.6-terra;gpt-5.6-luna;gpt-5.5;gpt-5.5-pro;gpt-5.4;gpt-5.4-pro;"
                "gpt-5.4-mini;gpt-5.2;gpt-5.2-pro;gpt-oss-120b;gpt-oss-20b"
            ),
            notes=(
                "云端 Responses API；模型名来源 https://developers.openai.com/api/docs/models/all 。"
                "pipeline 配置走 responses-api 后端。"
            ),
        ),
        ModelCard(
            id="duplex-kv-default",
            name="DuplexKit Streaming-KV Bridge (external brain)",
            kind="llm",
            version="experimental",
            provider="DuplexKit",
            weight_format="remote",
            backend_name="duplex-kv",
            status="planned",
            deployment="local",
            model_names="duplex-kv-default;gemma4-e4b",
            notes=(
                "实验性 W4 适配：LLM 阶段通过 HTTP+SSE 调用外部 DuplexKit streaming_kv_server"
                "（默认 http://127.0.0.1:8080，/v1/duplex/reset|turn/push_probe|turn/speak_stream），"
                "本仓库不加载模型权重，server 侧 profile（默认 gemma4-e4b）才是实际模型。"
                "多轮 messages 被压平为单个 persona_prompt（bridge reset schema 限制）。"
                "环境自检：python scripts/check_duplex_kv_env.py --bridge-url http://127.0.0.1:8080；"
                "部署细节见 docs/streaming-kv-probe-deployment-CN.md（待补）。"
            ),
        ),
        ModelCard(
            id="gemma4-mmproj-default",
            name="DuplexKit Streaming-KV Bridge + Gemma4 mmproj audio",
            kind="llm",
            version="experimental",
            provider="DuplexKit",
            weight_format="remote",
            backend_name="gemma4-mmproj",
            status="planned",
            deployment="local",
            model_names="gemma4-mmproj-default;gemma4-e4b-mmproj",
            notes=(
                "实验性 W4 规格 B：在 duplex-kv bridge 之上，将 request.audio 的 float32 PCM 按 "
                "input_sample_rate=24000Hz / chunk_ms=240 分块，经 push_probe(pcm_f32_b64=...) 推送，"
                "使用 DuplexKit server 的 Gemma4 多模态投影（mmproj）音频通路；handler 不做重采样，"
                "需上游提供与 profile 对齐的 PCM。bridge 不支持音频能力（400/415/501 且 body 含 "
                "audio/mmproj/pcm 标记）时，若 text_only_fallback=true 则一次性降级为纯文本 probe+speak。"
                "独立可选 LLM 后端，不改动 STT/声纹/情感链路。环境自检与部署文档同 duplex-kv-default。"
            ),
        ),
    )