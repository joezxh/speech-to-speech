"""模型五维能力元数据（音色/情感/语言/方言/语速）的校验与默认值解析。

设计口径见 docs/scene/model-metadata-extension-design.md。本模块不依赖具体路由，
供模型保存、config-params、模板绑定、渲染前校验与预览接口共用。
"""

from __future__ import annotations

import copy
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError

CAPABILITY_KEYS = ("voice", "emotion", "language", "dialect", "speed")
VOICE_MODES = ("builtin", "cloned", "custom")
EMOTION_MODES = ("preset", "intensity", "reference")
EMOTIONS = (
    "neutral", "happy", "sad", "angry", "surprised", "fearful",
    "disgusted", "excited", "whisper", "soft", "calm",
)
LANG_RE = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*$")
DIALECT_RE = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})*:[A-Za-z0-9_-]+$")


def empty_capabilities() -> dict[str, Any]:
    return {
        "metadataSchemaVersion": 1,
        "voice": {"supported": False, "modes": [], "defaultMode": None, "defaultVoiceId": None,
                  "voiceIds": [], "allowUserVoice": False, "previewRequired": False},
        "emotion": {"supported": False, "modes": [], "defaultMode": None, "emotions": [],
                    "defaultEmotion": None, "intensity": None, "paramKey": None,
                    "intensityParamKey": None, "referenceAudioSupported": False},
        "language": {"supported": False, "defaultLanguage": None, "languages": [],
                     "autoDetect": False, "codeStandard": "BCP-47"},
        "dialect": {"supported": False, "defaultDialect": None, "dialects": []},
        "speed": {"supported": False, "default": None, "min": None, "max": None,
                  "step": None, "unit": "x", "paramKey": None, "affectsPitch": False},
    }


def capabilities_of(card: Any) -> dict[str, Any]:
    """从 ORM 模型卡读取能力；旧数据缺失时返回空能力（调用方按未声明降级）。"""
    if card is None:
        return empty_capabilities()
    raw = {
        "metadataSchemaVersion": getattr(card, "metadata_schema_version", 1) or 1,
        "voice": getattr(card, "voice_capabilities", None) or {},
        "emotion": getattr(card, "emotion_capabilities", None) or {},
        "language": getattr(card, "language_capabilities", None) or {},
        "dialect": getattr(card, "dialect_capabilities", None) or {},
        "speed": getattr(card, "speed_capabilities", None) or {},
    }
    base = empty_capabilities()
    for key in CAPABILITY_KEYS:
        if isinstance(raw.get(key), dict):
            base[key] = {**base[key], **raw[key]}
    return base


def is_declared(card: Any) -> bool:
    if card is None:
        return False
    return any(bool(getattr(card, f"{k}_capabilities", None)) for k in CAPABILITY_KEYS)


def snapshot(card: Any) -> dict[str, Any]:
    caps = capabilities_of(card)
    return {
        "metadataSchemaVersion": caps.get("metadataSchemaVersion", 1),
        **{k: copy.deepcopy(caps.get(k) or {}) for k in CAPABILITY_KEYS},
    }


def _err(code: str, message: str, field: str = "", suggestion: str = "", **extra: Any) -> ApiError:
    detail = {"field": field, "reason": message}
    if suggestion:
        detail["suggestion"] = suggestion
    detail.update(extra)
    return ApiError(code, message, 400, detail=[detail])


def _allowed(codes: set[str] | None, fallback: tuple[str, ...], value: Any) -> bool:
    """校验候选：给了元数据候选集时以字典为准，否则退回内置常量（旧客户端/无字典）。"""
    allowed = codes if codes is not None else set(fallback)
    return isinstance(value, str) and value in allowed


def _options(
    options_by_category: dict[str, set[str]] | None, category: str
) -> set[str] | None:
    """取某类元数据 code 集合；未提供该类时返回 None（沿用内置常量兜底）。"""
    if not options_by_category or category not in options_by_category:
        return None
    return set(options_by_category[category] or ())


def _validate_voice(v: dict[str, Any], *, options: set[str] | None = None) -> list[dict[str, Any]]:
    errs: list[dict[str, Any]] = []
    if not isinstance(v, dict):
        return [{"field": "voiceCapabilities", "reason": "must be an object"}]
    supported = bool(v.get("supported"))
    modes = v.get("modes") or []
    if not isinstance(modes, list) or any(m not in VOICE_MODES for m in modes):
        errs.append({"field": "voiceCapabilities.modes", "reason": f"must be subset of {VOICE_MODES}"})
    if supported:
        if not modes:
            errs.append({"field": "voiceCapabilities.modes", "reason": "at least one voice mode is required"})
        dm = v.get("defaultMode")
        if dm is not None and dm not in modes:
            errs.append({"field": "voiceCapabilities.defaultMode", "reason": "must be one of modes"})
        ids = v.get("voiceIds") or []
        if not isinstance(ids, list) or len(ids) > 200:
            errs.append({"field": "voiceCapabilities.voiceIds", "reason": "must be an array of at most 200"})
        else:
            for vid in ids:
                if options is not None and not _allowed(options, (), vid):
                    errs.append({"field": "voiceCapabilities.voiceIds", "reason": f"voice {vid!r} is not in metadata dictionary"})
        dv = v.get("defaultVoiceId")
        if dv and ids and dv not in ids:
            errs.append({"field": "voiceCapabilities.defaultVoiceId", "reason": "must be in voiceIds"})
    return errs


def _validate_emotion(v: dict[str, Any], *, relaxed: bool = False, options: set[str] | None = None) -> list[dict[str, Any]]:
    errs: list[dict[str, Any]] = []
    if not isinstance(v, dict):
        return [{"field": "emotionCapabilities", "reason": "must be an object"}]
    supported = bool(v.get("supported"))
    modes = v.get("modes") or []
    if not isinstance(modes, list) or any(m not in EMOTION_MODES for m in modes):
        errs.append({"field": "emotionCapabilities.modes", "reason": f"must be subset of {EMOTION_MODES}"})
    if supported:
        if not relaxed and not modes:
            errs.append({"field": "emotionCapabilities.modes", "reason": "at least one emotion mode is required"})
        dm = v.get("defaultMode")
        if dm is not None and dm not in modes and not relaxed:
            errs.append({"field": "emotionCapabilities.defaultMode", "reason": "must be one of modes"})
        emotions = v.get("emotions") or []
        if not isinstance(emotions, list):
            errs.append({"field": "emotionCapabilities.emotions", "reason": "must be an array"})
        elif any(not _allowed(options, EMOTIONS, e) for e in emotions):
            errs.append({"field": "emotionCapabilities.emotions", "reason": "must be codes from metadata dictionary"})
        de = v.get("defaultEmotion")
        if de and emotions and de not in emotions:
            errs.append({"field": "emotionCapabilities.defaultEmotion", "reason": "must be in emotions"})
        intensity = v.get("intensity")
        if "intensity" in modes:
            if not isinstance(intensity, dict):
                errs.append({"field": "emotionCapabilities.intensity", "reason": "required for intensity mode"})
            else:
                lo, hi = intensity.get("min"), intensity.get("max")
                step, default = intensity.get("step"), intensity.get("default")
                if not all(isinstance(x, (int, float)) for x in (lo, hi, step, default)):
                    errs.append({"field": "emotionCapabilities.intensity", "reason": "min/max/step/default must be numbers"})
                elif not (0 <= lo < hi <= 1 and step > 0 and lo <= default <= hi):
                    errs.append({"field": "emotionCapabilities.intensity", "reason": "invalid intensity range"})
        if "reference" in modes and not v.get("referenceAudioSupported"):
            errs.append({"field": "emotionCapabilities.referenceAudioSupported", "reason": "must be true for reference mode"})
    return errs


def _validate_language(v: dict[str, Any], *, options: set[str] | None = None) -> list[dict[str, Any]]:
    errs: list[dict[str, Any]] = []
    if not isinstance(v, dict):
        return [{"field": "languageCapabilities", "reason": "must be an object"}]
    if not v.get("supported"):
        return errs
    langs = v.get("languages") or []
    if not isinstance(langs, list) or not (1 <= len(langs) <= 200):
        errs.append({"field": "languageCapabilities.languages", "reason": "must contain 1-200 languages"})
    else:
        if len(set(langs)) != len(langs):
            errs.append({"field": "languageCapabilities.languages", "reason": "must be unique"})
        for code in langs:
            if not isinstance(code, str) or (
                not LANG_RE.match(code) and not _allowed(options, (), code)
            ):
                errs.append({"field": "languageCapabilities.languages", "reason": f"invalid language code: {code}"})
    default = v.get("defaultLanguage")
    if default and default not in (langs or []):
        errs.append({"field": "languageCapabilities.defaultLanguage", "reason": "must be in languages"})
    return errs


def _validate_dialect(v: dict[str, Any], langs: list[str], *, options: set[str] | None = None) -> list[dict[str, Any]]:
    errs: list[dict[str, Any]] = []
    if not isinstance(v, dict):
        return [{"field": "dialectCapabilities", "reason": "must be an object"}]
    if not v.get("supported"):
        return errs
    dialects = v.get("dialects") or []
    if not isinstance(dialects, list) or len(dialects) > 50:
        errs.append({"field": "dialectCapabilities.dialects", "reason": "must be an array of at most 50"})
        return errs
    codes = []
    for d in dialects:
        if not isinstance(d, dict):
            errs.append({"field": "dialectCapabilities.dialects", "reason": "each dialect must be an object"})
            continue
        code, label, lang = d.get("code"), d.get("label"), d.get("language")
        codes.append(code)
        if not isinstance(code, str) or (
            not DIALECT_RE.match(code) and not _allowed(options, (), code)
        ):
            errs.append({"field": "dialectCapabilities.dialects.code", "reason": f"invalid dialect code: {code}"})
        if not isinstance(label, str) or not (1 <= len(label) <= 32):
            errs.append({"field": "dialectCapabilities.dialects.label", "reason": "label must be 1-32 chars"})
        if langs and lang not in langs:
            errs.append({"field": "dialectCapabilities.dialects.language", "reason": f"language {lang} not in supported languages"})
    if len(set(codes)) != len(codes):
        errs.append({"field": "dialectCapabilities.dialects", "reason": "dialect codes must be unique"})
    default = v.get("defaultDialect")
    if default and default not in codes:
        errs.append({"field": "dialectCapabilities.defaultDialect", "reason": "must be in dialects"})
    return errs


def _validate_speed(v: dict[str, Any]) -> list[dict[str, Any]]:
    errs: list[dict[str, Any]] = []
    if not isinstance(v, dict):
        return [{"field": "speedCapabilities", "reason": "must be an object"}]
    if not v.get("supported"):
        return errs
    lo, hi, step, default = v.get("min"), v.get("max"), v.get("step"), v.get("default")
    if not all(isinstance(x, (int, float)) for x in (lo, hi, step, default)):
        return [{"field": "speedCapabilities", "reason": "min/max/step/default must be numbers"}]
    if not (0.25 <= lo < hi <= 4.0 and 0.01 <= step <= 0.5 and lo <= default <= hi):
        errs.append({"field": "speedCapabilities", "reason": "range must satisfy 0.25<=min<max<=4.0 and valid default/step"})
    else:
        if abs(round((default - lo) / step) * step + lo - default) > 1e-6:
            errs.append({"field": "speedCapabilities.default", "reason": "default must align to step"})
    return errs


def validate_capability_metadata(
    capabilities: dict[str, Any] | None, *,
    card_kind: str | None = None,
    options_by_category: dict[str, set[str]] | None = None,
) -> None:
    """校验模型能力 JSON 的完整性；失败抛 400 字段级 ApiError。

    options_by_category 由调用方从能力元数据字典（当前模型 + 通用）解析；
    未传时沿用内置常量/格式校验，保证旧客户端与无字典环境可用。
    """
    caps = capabilities or {}
    errs: list[dict[str, Any]] = []
    if not isinstance(caps, dict):
        raise _err("MODEL_CAPABILITY_VALUE_OUT_OF_RANGE", "capabilities must be an object", "capabilities")
    kind = (card_kind or "").lower()
    for key in CAPABILITY_KEYS:
        val = caps.get(key)
        if val is None:
            continue
        opts = _options(options_by_category, key)
        if key == "voice":
            errs += _validate_voice(val, options=opts)
        elif key == "emotion":
            errs += _validate_emotion(val, relaxed=(kind == "stt"), options=opts)
        elif key == "language":
            errs += _validate_language(val, options=opts)
        elif key == "dialect":
            langs = ((caps.get("language") or {}).get("languages") or []) if isinstance(caps.get("language"), dict) else []
            errs += _validate_dialect(val, langs, options=opts)
        elif key == "speed":
            errs += _validate_speed(val)
    if kind and kind != "tts":
        allowed = {"emotion", "dialect", "language"} if kind == "stt" else set()
        for key in CAPABILITY_KEYS:
            if key in allowed:
                continue
            val = caps.get(key)
            if isinstance(val, dict) and val.get("supported"):
                errs.append({"field": f"{key}Capabilities.supported", "reason": f"{kind} model cannot declare {key} capability"})
    if errs:
        first = errs[0]
        raise ApiError(
            "MODEL_CAPABILITY_VALUE_OUT_OF_RANGE",
            str(first.get("reason") or "invalid capability metadata"),
            400,
            detail=errs,
        )


def _params_from_card(caps: dict[str, Any]) -> dict[str, Any]:
    voice = caps.get("voice") or {}
    emotion = caps.get("emotion") or {}
    language = caps.get("language") or {}
    dialect = caps.get("dialect") or {}
    speed = caps.get("speed") or {}
    intensity = emotion.get("intensity") or {}
    return {
        "voiceMode": voice.get("defaultMode"),
        "voiceId": voice.get("defaultVoiceId"),
        "emotionMode": emotion.get("defaultMode"),
        "emotion": emotion.get("defaultEmotion"),
        "emotionIntensity": intensity.get("default"),
        "language": language.get("defaultLanguage"),
        "dialect": dialect.get("defaultDialect"),
        "speed": speed.get("default"),
    }


def validate_params(card: Any, stage: str, params: dict[str, Any] | None, db: Session | None = None) -> None:
    """校验参数组合与模型能力；未声明能力的旧模型按 backend schema 降级跳过。"""
    if card is None or not is_declared(card):
        return
    caps = capabilities_of(card)
    norm: dict[str, Any] = {}
    for key, value in (params or {}).items():
        if value is None:
            continue
        leaf = str(key).split(".")[-1]
        camel = re.sub(r"_([a-z])", lambda m: m.group(1).upper(), leaf)
        norm[str(key)] = value
        norm[leaf] = value
        norm[camel] = value
    p = {**_params_from_card(caps), **norm}
    voice, emotion, language = caps.get("voice") or {}, caps.get("emotion") or {}, caps.get("language") or {}
    dialect, speed = caps.get("dialect") or {}, caps.get("speed") or {}
    stage = (stage or getattr(card, "kind", "") or "").lower()

    def fail(code: str, msg: str, field: str, suggestion: str = "") -> None:
        raise _err(code, msg, field, suggestion)

    if stage == "stt":
        for key in ("voiceMode", "voiceId", "speed"):
            if p.get(key) not in (None, "", 0):
                fail("MODEL_CAPABILITY_UNSUPPORTED", f"stt model does not support {key}", key)
        lang = norm.get("language")
        if lang:
            if not language.get("supported"):
                fail("MODEL_CAPABILITY_UNSUPPORTED", "model does not support language selection", "language")
            if language.get("languages") and lang not in language["languages"]:
                fail("MODEL_CAPABILITY_UNSUPPORTED", f"language {lang} is not supported", "language")
        dia = norm.get("dialect")
        if dia:
            if not dialect.get("supported"):
                fail("MODEL_CAPABILITY_UNSUPPORTED", "model does not support dialect", "dialect")
            d = next((x for x in (dialect.get("dialects") or []) if x.get("code") == dia), None)
            if d is None:
                fail("MODEL_CAPABILITY_UNSUPPORTED", f"dialect {dia} is not supported", "dialect")
            elif lang and d.get("language") != lang:
                fail("DIALECT_LANGUAGE_MISMATCH", f"dialect {dia} does not belong to language {lang}", "dialect")
        emo = norm.get("emotion")
        if emo:
            if not emotion.get("supported"):
                fail("MODEL_CAPABILITY_UNSUPPORTED", "model does not support emotion capability", "emotion")
            if emotion.get("emotions") and emo not in emotion["emotions"]:
                fail("MODEL_CAPABILITY_UNSUPPORTED", f"emotion {emo} is not supported", "emotion")
        return
    if stage != "tts":
        for key in ("voiceMode", "voiceId", "emotionMode", "emotion", "emotionIntensity", "speed", "language", "dialect"):
            if p.get(key) not in (None, "", 0):
                fail("MODEL_CAPABILITY_UNSUPPORTED", f"{stage} model does not support {key}", key)
        return

    vmode = p.get("voiceMode")
    if vmode and not voice.get("supported"):
        fail("MODEL_CAPABILITY_UNSUPPORTED", "model does not support voice control", "voiceMode")
    if vmode and vmode not in (voice.get("modes") or []):
        fail("MODEL_CAPABILITY_UNSUPPORTED", f"voice mode {vmode} is not supported", "voiceMode")
    if vmode == "builtin" and p.get("refAudio"):
        fail("MODEL_CAPABILITY_COMBINATION_CONFLICT", "builtin voice mode cannot use reference audio", "refAudio",
             "switch voice mode to cloned or clear refAudio")
    if vmode == "cloned" and norm.get("voiceId"):
        fail("MODEL_CAPABILITY_COMBINATION_CONFLICT", "cloned voice mode cannot use a preset voice", "voiceId")
    vid = p.get("voiceId")
    if vid and vmode == "builtin" and voice.get("voiceIds") and vid not in voice["voiceIds"]:
        fail("VOICE_NOT_AVAILABLE_FOR_MODEL", f"voice {vid} is not available for this model", "voiceId")

    emode = p.get("emotionMode")
    if emode and not emotion.get("supported"):
        fail("MODEL_CAPABILITY_UNSUPPORTED", "model does not support emotion control", "emotionMode")
    if emode and emode not in (emotion.get("modes") or []):
        fail("MODEL_CAPABILITY_UNSUPPORTED", f"emotion mode {emode} is not supported", "emotionMode")
    emo = p.get("emotion")
    if emo and emode in ("preset", "intensity") and emo not in (emotion.get("emotions") or []):
        fail("MODEL_CAPABILITY_UNSUPPORTED", f"emotion {emo} is not supported", "emotion")
    if emode == "preset" and norm.get("emotionIntensity") not in (None, ""):
        fail("MODEL_CAPABILITY_COMBINATION_CONFLICT", "preset emotion mode cannot use intensity", "emotionIntensity")
    if emode == "reference" and norm.get("emotion"):
        fail("MODEL_CAPABILITY_COMBINATION_CONFLICT", "reference emotion mode cannot use explicit emotion", "emotion")
    if emode == "intensity" and emotion.get("intensity"):
        lo, hi, step = emotion["intensity"].get("min"), emotion["intensity"].get("max"), emotion["intensity"].get("step")
        val = p.get("emotionIntensity")
        if val is not None and isinstance(val, (int, float)):
            if val < lo or val > hi:
                fail("MODEL_CAPABILITY_VALUE_OUT_OF_RANGE", f"emotion intensity must be within {lo}..{hi}", "emotionIntensity")
            if step and abs(round((val - lo) / step) * step + lo - val) > 1e-6:
                fail("MODEL_CAPABILITY_VALUE_OUT_OF_RANGE", f"emotion intensity must align to step {step}", "emotionIntensity")

    lang = p.get("language")
    if lang and not language.get("supported"):
        fail("MODEL_CAPABILITY_UNSUPPORTED", "model does not support language selection", "language")
    if lang and language.get("languages") and lang not in language["languages"]:
        fail("MODEL_CAPABILITY_UNSUPPORTED", f"language {lang} is not supported", "language")
    dia = p.get("dialect")
    if dia:
        if not dialect.get("supported"):
            fail("MODEL_CAPABILITY_UNSUPPORTED", "model does not support dialect", "dialect")
        d = next((x for x in (dialect.get("dialects") or []) if x.get("code") == dia), None)
        if d is None:
            fail("MODEL_CAPABILITY_UNSUPPORTED", f"dialect {dia} is not supported", "dialect")
        elif lang and d.get("language") != lang:
            fail("DIALECT_LANGUAGE_MISMATCH", f"dialect {dia} does not belong to language {lang}", "dialect",
                 "switch language or choose a matching dialect")
    if p.get("autoDetect") and dia:
        fail("MODEL_CAPABILITY_COMBINATION_CONFLICT", "auto-detect language cannot be combined with an explicit dialect", "dialect")

    spd = p.get("speed")
    if spd is not None and spd != "":
        if not speed.get("supported"):
            fail("MODEL_CAPABILITY_UNSUPPORTED", "model does not support speed control", "speed")
        if isinstance(spd, (int, float)) and speed.get("min") is not None:
            if spd < speed["min"] or spd > speed["max"]:
                fail("MODEL_CAPABILITY_VALUE_OUT_OF_RANGE", f"speed must be within {speed['min']}..{speed['max']}", "speed")
            step = speed.get("step")
            if step and abs(round((spd - speed["min"]) / step) * step + speed["min"] - spd) > 1e-6:
                fail("MODEL_CAPABILITY_VALUE_OUT_OF_RANGE", f"speed must align to step {step}", "speed")
        if p.get("duration") not in (None, ""):
            fail("MODEL_CAPABILITY_COMBINATION_CONFLICT", "speed and fixed duration are mutually exclusive", "speed")


def resolve_defaults(card: Any, stage: str, catalog_params: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """按 模型能力默认 > 参数目录默认 > backend schema 默认 返回默认值。"""
    out: dict[str, Any] = {}
    if card is None or not is_declared(card):
        return out
    caps = capabilities_of(card)
    stage = (stage or getattr(card, "kind", "") or "").lower()
    if stage == "tts":
        voice, emotion, language, dialect, speed = (
            caps.get("voice") or {}, caps.get("emotion") or {}, caps.get("language") or {},
            caps.get("dialect") or {}, caps.get("speed") or {},
        )
        if voice.get("supported"):
            out.setdefault("tts.voice_mode", voice.get("defaultMode"))
            out.setdefault("tts.voice_id", voice.get("defaultVoiceId"))
        if emotion.get("supported"):
            out.setdefault("tts.emotion", emotion.get("defaultEmotion"))
            if emotion.get("intensity"):
                out.setdefault("tts.emotion_intensity", emotion["intensity"].get("default"))
        if language.get("supported"):
            out.setdefault("tts.language", language.get("defaultLanguage"))
        if dialect.get("supported"):
            out.setdefault("tts.dialect", dialect.get("defaultDialect"))
        if speed.get("supported"):
            out.setdefault("tts.speed", speed.get("default"))
    elif stage == "stt":
        language, dialect, emotion = caps.get("language") or {}, caps.get("dialect") or {}, caps.get("emotion") or {}
        if language.get("supported"):
            out.setdefault("stt.language", language.get("defaultLanguage"))
        if dialect.get("supported"):
            out.setdefault("stt.dialect", dialect.get("defaultDialect"))
        if emotion.get("supported"):
            out.setdefault("stt.emotion", emotion.get("defaultEmotion"))
    return out


def matches_filters(card: Any, *, language: str = "", dialect: str = "", emotion: str = "",
                    voice_mode: str = "", supports_speed: bool | None = None) -> bool:
    if not any((language, dialect, emotion, voice_mode, supports_speed is not None)):
        return True
    caps = capabilities_of(card)
    if language and language not in ((caps.get("language") or {}).get("languages") or []):
        return False
    if dialect:
        codes = [d.get("code") for d in ((caps.get("dialect") or {}).get("dialects") or [])]
        if dialect not in codes:
            return False
    if emotion and emotion not in ((caps.get("emotion") or {}).get("emotions") or []):
        return False
    if voice_mode and voice_mode not in ((caps.get("voice") or {}).get("modes") or []):
        return False
    if supports_speed is not None and bool((caps.get("speed") or {}).get("supported")) != supports_speed:
        return False
    return True


def options_from_dictionary(db: Session, model_id: str) -> dict[str, set[str]]:
    """从能力元数据字典读取「当前模型 + 通用」的候选 code 集合。

    复用 metadata_dictionary_service.list_groups 的合并口径（模型专属优先）。
    字典为空的类别返回空集合，校验时按「不允许自定义值」拒绝。
    """
    from app.models.metadata_dictionary import CATEGORIES  # noqa: PLC0415
    from app.services import metadata_dictionary_service  # noqa: PLC0415

    groups = metadata_dictionary_service.list_groups(db, model_id=model_id).get("groups") or {}
    return {key: {str(o["code"]) for o in options} for key, options in groups.items()} | {
        key: set() for key in CATEGORIES if key not in groups
    }
