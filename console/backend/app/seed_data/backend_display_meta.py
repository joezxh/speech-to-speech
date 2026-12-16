"""后端展示名/描述种子元数据，供 0050 插入与 0051 回填共用。"""

from __future__ import annotations

DISPLAY_META: dict[str, tuple[str, str]] = {
    "llm.transformers": ("Transformers 本地推理", "HuggingFace Transformers 进程内推理（CUDA / CPU）"),
    "llm.chat-completions": ("Chat Completions 兼容端点", "OpenAI /v1/chat/completions 协议，支持音频直入"),
    "llm.responses-api": ("OpenAI Responses API", "OpenAI 兼容 /v1/responses 远程模型"),
    "llm.zerogpu": ("ZeroGPU 远程推理", "HuggingFace ZeroGPU Spaces 托管推理"),
    "llm.mlx-lm": ("MLX-LM（Apple Silicon）", "MLX 本地推理，默认 4-bit"),
    "stt.qwen3-asr": ("Qwen3-ASR 语音识别", "通义千问 3 ASR（1.7B / 0.6B HF）"),
    "stt.firered-asr2-aed": ("FireRed ASR2 AED", "FireRed ASR v2，内置声学端点检测，fp16 峰值 2250 MiB"),
    "stt.sense-voice": ("SenseVoice 识别", "SenseVoiceSmall，含情感 / 事件标注"),
    "stt.none": ("不启用 STT", "绕过转写，音频直接进入 LLM"),
    "tts.qwen3": ("Qwen3-TTS 合成", "通义千问 3 TTS，ggml / torch 双后端，预设 + 克隆音色"),
    "tts.firered-tts3": ("FireRed TTS3 合成", "FireRed TTS v3，bf16 稳态 5863 MiB，仅离线 / 研究"),
    "tts.kokoro": ("Kokoro 轻量 TTS", "Kokoro 边缘端 TTS"),
    "tts.voxcpm": ("VoxCPM 系列", "VoxCPM2 / 1.5 / 0.5B 共用单后端"),
    "vad.silero": ("Silero VAD", "Silero 语音活动检测"),
}
