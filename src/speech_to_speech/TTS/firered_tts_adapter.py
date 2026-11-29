"""Thin adapter around the FireRedTTS3 package.

The fireredtts3 package ships no PyPI release; it is put on PYTHONPATH from the
official checkout and only this module touches its API, so the rest of the TTS
handler stays testable with fake models. Official call shapes
(FireRedTTS3 ``fireredtts3/core.py``):

    from fireredtts3.core import FireRedTTS3
    tts = FireRedTTS3(pretrained_model_dir, use_fasttext=..., use_wetext=...)
    gen_audio, gen_audio_sr = tts.generate_tts(
        prompt_text=..., prompt_audio=tensor, prompt_audio_sr=int, text=...,
        language=..., n_timesteps=..., inference_cfg=..., seed=..., do_tn=...)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np


def _patch_fa2_to_sdpa() -> None:
    """Downgrade flash_attention_2 to sdpa when flash-attn is not installed.

    The official code pins ``attn_implementation='flash_attention_2'`` in three
    places (the backbone config dict and both RedAE Qwen3 configs); flash-attn
    has no Windows wheels, so transformers aborts the load before reading any
    weights. Patching ``Qwen3Config.__init__`` covers all three call sites.
    """
    try:
        import flash_attn  # noqa: F401
    except ImportError:
        pass
    else:
        return

    from transformers import Qwen3Config

    if getattr(Qwen3Config.__init__, "_s2s_sdpa_patch", False):
        return
    original_init = Qwen3Config.__init__

    def patched_init(self, *args, **kwargs):
        if kwargs.get("attn_implementation") == "flash_attention_2":
            kwargs["attn_implementation"] = "sdpa"
        original_init(self, *args, **kwargs)

    patched_init._s2s_sdpa_patch = True
    Qwen3Config.__init__ = patched_init


def load_tts3(model_name: str, *, device: str, use_half: bool) -> Any:
    """Load FireRedTTS3 from a local checkpoint directory.

    ``device``/``use_half`` are accepted for signature stability with the
    handler but are not forwarded: the official code hard-codes cuda + bf16
    autocast + flash_attention_2 (Task 0 spike finding). fasttext is disabled —
    it has no wheel on some platforms (Windows/Python 3.14) and the handler
    either passes an explicit language or lets the model infer it upstream.
    """
    from fireredtts3.core import FireRedTTS3

    _patch_fa2_to_sdpa()
    model = FireRedTTS3(model_name, use_fasttext=False, use_wetext=True)
    if use_half:
        # Official from_pretrained loads fp32 (weights are stored fp32, 12.26 GB on
        # disk) and only autocasts activations to bf16 — the weights never leave
        # fp32, so a 12 GB card cannot hold them alongside anything else. Casting
        # the components to bf16 matches the precision the official code actually
        # computes in (llm/fireredtts3_base.py: autocast(bfloat16)).
        import torch

        model.redae.to(torch.bfloat16)
        model.tts_core.to(torch.bfloat16)
        model.spk_extractor.to(torch.bfloat16)
    return model


# The model asserts language ∈ MULTI_LANG_TAGS names built as "<|{language}|>"
# (fireredtts3/llm/fireredtts3_base.py); ISO codes must be mapped first.
LANGUAGES = {
    "zh": "Chinese",
    "en": "English",
    "yue": "Cantonese",
    "ja": "Japanese",
    "ko": "Korean",
    "es": "Spanish",
    "fr": "French",
    "ru": "Russian",
    "ar": "Arabic",
    "tr": "Turkish",
    "id": "Indonesian",
    "pt": "Portuguese",
    "it": "Italian",
    "nl": "Dutch",
    "vi": "Vietnamese",
    "de": "German",
    "uk": "Ukrainian",
    "th": "Thai",
    "pl": "Polish",
    "ro": "Romanian",
    "el": "Greek",
    "cs": "Czech",
    "fi": "Finnish",
    "hi": "Hindi",
}


def _language_tag(language: str | None) -> str | None:
    """Map an ISO code (or a passthrough official name) to the model's tag name."""
    if not language or language.strip().lower() in ("auto", "none"):
        return None  # None = model-side auto detection
    return LANGUAGES.get(language.strip().lower(), language.strip())


def synthesize_tts3(
    model: Any,
    text: str,
    *,
    ref_audio: str,
    ref_text: str | None,
    language: str | None,
    text_normalize: bool,
    n_timesteps: int,
    inference_cfg: float,
    seed: int,
) -> tuple[np.ndarray, int]:
    """Synthesize one utterance. Return (float32 mono waveform, native sample rate)."""
    import soundfile as sf
    import torch

    waveform, sample_rate = sf.read(str(Path(ref_audio).expanduser()), dtype="float32", always_2d=True)
    prompt_audio = torch.from_numpy(waveform.T)  # (channels, T) → keep all channels like the demo
    if prompt_audio.dim() == 1:
        prompt_audio = prompt_audio.unsqueeze(0)

    # autocast covers official fp32-weight runs; with bf16 weights it additionally
    # coerces the remaining fp32 activations (e.g. REDAE conv inputs) to match.
    with torch.autocast("cuda", dtype=torch.bfloat16):
        audio, sr = model.generate(  # FireRedTTS3-Base: generate(); generate_tts() is Instruct-only
            prompt_text=ref_text or "",
            prompt_audio=prompt_audio,
            prompt_audio_sr=int(sample_rate),
            text=text,
            language=_language_tag(language),
            n_timesteps=n_timesteps,
            inference_cfg=inference_cfg,
            seed=seed,
            do_tn=bool(text_normalize),
        )
    samples = audio.detach().cpu().float().numpy().reshape(-1)
    return samples.astype(np.float32), int(sr)
