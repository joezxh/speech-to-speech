"""模型级效果预览：先做能力校验，再复用 console 的 TTS 反代链路合成。"""

from __future__ import annotations

from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.config import console
from app.core.errors import ApiError
from app.repositories import mdl_registry_repository as repo
from app.services import model_capability


async def preview_model(db: Session, model_id: str, payload: dict[str, Any]) -> bytes:
    card = repo.get_card(db, model_id)
    if card is None:
        raise ApiError("not_found", f"model {model_id} not found", 404)
    kinds = set(card.kinds or [])
    if card.kind:
        kinds.add(card.kind)
    stage = str(payload.get("stage") or card.kind or "tts").lower()
    if stage != "tts" or "tts" not in kinds:
        raise ApiError("MODEL_PREVIEW_UNSUPPORTED", "only TTS models support preview synthesis", 400)

    params = {
        "voiceMode": payload.get("voiceMode"),
        "voiceId": payload.get("voiceId"),
        "emotionMode": payload.get("emotionMode"),
        "emotion": payload.get("emotion"),
        "emotionIntensity": payload.get("emotionIntensity"),
        "language": payload.get("language"),
        "dialect": payload.get("dialect"),
        "speed": payload.get("speed"),
    }
    model_capability.validate_params(card, stage, params, db)

    from app.services import ops_allocator, upstream_resolver  # noqa: PLC0415

    ranked = upstream_resolver.rank_stateless(
        store=ops_allocator.store, capability="tts", rng=ops_allocator._rng
    )
    if not ranked:
        raise ApiError("no_available_instance", "no speech instance can synthesize a preview right now", 503)
    target = ranked[0]
    caps = model_capability.capabilities_of(card)
    voice = payload.get("voiceId") or (caps.get("voice") or {}).get("defaultVoiceId") or ""
    language = payload.get("language") or (caps.get("language") or {}).get("defaultLanguage") or "zh-CN"
    text = str(payload.get("text") or "你好，这是当前模型的效果预览。")
    speech: dict[str, Any] = {"input": text, "voice": voice, "language": language, "model": model_id}
    if payload.get("speed") is not None:
        speech["speed"] = float(payload["speed"])
    instructions = []
    if payload.get("emotion"):
        instructions.append(f"emotion={payload['emotion']}")
    if payload.get("emotionIntensity") is not None:
        instructions.append(f"emotion_intensity={payload['emotionIntensity']}")
    if payload.get("dialect"):
        instructions.append(f"dialect={payload['dialect']}")
    if instructions:
        speech["instructions"] = "; ".join(instructions)

    url = target.base_url.rstrip("/") + "/v1/audio/speech"
    try:
        async with httpx.AsyncClient(timeout=float(console.lb_tts_timeout_s)) as client:
            response = await client.post(url, json=speech)
    except httpx.HTTPError as exc:
        raise ApiError("MODEL_PREVIEW_FAILED", "the speech instance is unreachable", 502) from exc
    if response.status_code >= 400:
        raise ApiError("MODEL_PREVIEW_FAILED", "the speech instance rejected the preview request", 502)
    return response.content
