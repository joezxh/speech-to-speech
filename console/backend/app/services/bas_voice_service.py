"""The voice library: what a source binds to, and what deleting one would break.

A voice is not a second configuration channel (spec §3.11): picking one only
produces a patch that goes through A.3 like any other edit. Everything here is
therefore either metadata or a reference count — nothing writes `config/`.
"""

from __future__ import annotations

import asyncio
import io
import os
import shutil
import wave
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select

from app.config import console
from app.core.errors import ApiError
from app.core.ids import ulid
from app.models.bas_voice import BasVoice
from app.models.pipe_pipeline import CfgPipelineInstance
from app.repositories.bas_voice_repository import BasVoiceRepository
from app.schemas.common import iso_utc
from app.services import catalog_service

# Voice sources recognised by the voice library, in display order.
SOURCES: tuple[str, ...] = ("builtin", "clone", "design")

# Console ↔ runtime registry label bridge (spec §6.2).
# The runtime registry registers this backend as "openai" (the OpenAI-compatible
# TTS path); the console catalogs it as "openai_compatible". Reconcile the
# naming here so no data migration is needed — they remain distinct services in
# reality, this only bridges the registry/catalog label divergence.
REGISTRY_TO_CONSOLE: dict[str, str] = {"openai": "openai_compatible"}
CONSOLE_TO_REGISTRY: dict[str, str] = {v: k for k, v in REGISTRY_TO_CONSOLE.items()}

_VOICE_CAPS_CACHE: dict[str, Any] | None = None


def _voice_caps() -> dict[str, Any]:
    """Return ``{registry_backend_name: VoiceCapability}`` from the runtime registry.

    The runtime ``BackendSpec.capabilities.voice`` declarations are the single
    source of truth (spec §6.1); console derives its backend catalog and the
    per-source field maps from them. Import is lazy + process-cached because
    importing ``speech_to_speech`` pulls in its runtime floor deps
    (numpy/openai), which the console image provides.
    """
    global _VOICE_CAPS_CACHE
    if _VOICE_CAPS_CACHE is None:
        from speech_to_speech.backend_registry import voice_capabilities

        _VOICE_CAPS_CACHE = voice_capabilities()
    return _VOICE_CAPS_CACHE


def _console_label(registry_name: str) -> str:
    return REGISTRY_TO_CONSOLE.get(registry_name, registry_name)


def _registry_name(console_label: str) -> str:
    return CONSOLE_TO_REGISTRY.get(console_label, console_label)


def bindings(source: str, backend: str) -> dict[str, str] | None:
    """Return ``{role: config_field}`` for ``(source, backend)``, or ``None``.

    ``backend`` is a console label (e.g. ``openai_compatible``); it is mapped to
    the runtime registry name before lookup. ``None`` means the source is not
    supported by this backend — the registry decides, not a name prefix.
    """
    cap = _voice_caps().get(_registry_name(backend))
    if cap is None:
        return None
    return cap.bindings.get(source)


def conflicts(patch: Mapping[str, Any]) -> list[dict[str, str]]:
    """Cross-field rules that must stop at the draft, before a restart (§3.11.4)."""
    errors: list[dict[str, str]] = []
    if "qwen3_tts_ref_audio" in patch and "qwen3_tts_ref_spk" in patch:
        errors.append({"field": "qwen3_tts_ref_spk", "conflictWith": "qwen3_tts_ref_audio"})
    if "qwen3_tts_ref_rvq" in patch and not {"qwen3_tts_ref_spk", "qwen3_tts_ref_text"} <= set(patch):
        errors.append({"field": "qwen3_tts_ref_rvq", "reason": "requires_spk_and_text"})
    return errors


def _marker(voice_id: str) -> str:
    return f"/voices/{voice_id}/"


def count_references(
    voice_id: str,
    *,
    drafts: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, list]:
    """Profiles whose values point into this voice's directory.

    版本台账已移除，只统计草稿引用。
    """
    marker = _marker(voice_id)
    profiles = sorted(profile for profile, patch in (drafts or {}).items() if marker in repr(patch))
    return {"profiles": profiles, "versions": []}


def references(db, voice_id: str) -> dict[str, list]:
    # 草稿落库已统一到 `pipe_pipeline` 的 profile 行（`profile` 非空），
    # 继续读旧的 `pipe_draft` 会让「草稿仍引用某音色」被漏判、删除后草稿失效。
    drafts = {
        row.profile: dict(row.patch or {})
        for row in db.scalars(select(CfgPipelineInstance)).all()
        if row.profile and row.patch
    }
    return count_references(voice_id, drafts=drafts)


def voice_dir(voice_id: str) -> Path:
    return Path(console.voice_data_dir) / voice_id


def audio_path(row: BasVoice) -> Path:
    if not row.audio_relpath:
        raise ApiError("voice_not_found", "this voice has no audio", 404)
    return Path(console.voice_data_dir) / row.audio_relpath


def existing_audio_path(row: BasVoice) -> Path | None:
    """磁盘上真实的参考音频；内置音色（从未上传）或已被保留策略清理时为 None。"""
    if not row.audio_relpath:
        return None
    path = Path(console.voice_data_dir) / row.audio_relpath
    return path if path.is_file() else None


# 内置音色没有参考音频，试听时用固定示例文本现场合成。
PREVIEW_TEXT = {
    "zh": "你好，这是这个音色的试听示例。你现在听到的声音，就是这个音色合成出来的效果。",
    "en": "Hello, this is a short preview of this voice. What you hear now is how it sounds.",
}


async def synthesize_preview(row: BasVoice) -> bytes:
    """走 console 的 TTS 反代，用内置音色名现场合成一段示例语音。"""
    from app.services import ops_allocator, upstream_resolver  # noqa: PLC0415 - 避免循环导入

    ranked = upstream_resolver.rank_stateless(
        store=ops_allocator.store, capability="tts", rng=ops_allocator._rng
    )
    if not ranked:
        raise ApiError(
            "no_available_instance",
            "no speech instance can synthesize a preview right now",
            503,
        )
    target = ranked[0]
    language = row.language or "zh"
    payload = {
        "input": PREVIEW_TEXT.get(language.lower(), PREVIEW_TEXT["zh"]),
        "voice": row.name,
        "language": language,
    }
    url = target.base_url.rstrip("/") + "/v1/audio/speech"
    try:
        async with httpx.AsyncClient(timeout=float(console.lb_tts_timeout_s)) as client:
            response = await client.post(url, json=payload)
    except httpx.HTTPError as exc:
        raise ApiError(
            "voice_preview_failed", "the speech instance is unreachable", 502
        ) from exc
    if response.status_code >= 400:
        raise ApiError(
            "voice_preview_unsupported",
            "this backend cannot synthesize a preview for the selected voice",
            502,
        )
    return response.content


def validate_wav(data: bytes) -> float:
    """PCM16 / 16 kHz / mono, 0 < length <= 30 s — stdlib `wave`, no decoder.

    The pipeline reads 16 kHz mono PCM16; accepting anything else means the
    speaker vector is computed from a resampled guess.
    """
    try:
        with wave.open(io.BytesIO(data)) as handle:
            channels = handle.getnchannels()
            width = handle.getsampwidth()
            rate = handle.getframerate()
            frames = handle.getnframes()
    except (wave.Error, EOFError) as exc:
        raise ApiError("voice_audio_invalid", "the upload is not a readable WAV file", 400) from exc
    if channels != 1 or width != 2 or rate != 16000:
        raise ApiError(
            "voice_audio_invalid",
            "expected mono 16-bit PCM at 16 kHz",
            400,
            detail=[
                {"field": "channels", "value": channels},
                {"field": "sampleWidth", "value": width},
                {"field": "sampleRate", "value": rate},
            ],
        )
    seconds = frames / rate if rate else 0.0
    if seconds <= 0 or seconds > console.voice_max_seconds:
        raise ApiError(
            "voice_audio_invalid",
            f"expected 0 < duration <= {console.voice_max_seconds:g}s",
            400,
            detail=[{"field": "audioSeconds", "value": round(seconds, 3)}],
        )
    return round(seconds, 3)


def _write_private(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    path.write_bytes(data)
    os.chmod(path, 0o600)


def _trim(data: bytes, start_ms: int, end_ms: int | None) -> bytes:
    """Rewriting the WAV on save is cheaper than teaching playback about trims."""
    if start_ms <= 0 and end_ms is None:
        return data
    with wave.open(io.BytesIO(data)) as handle:
        params = handle.getparams()
        frames = handle.readframes(handle.getnframes())
    width = 2
    first = max(0, int(start_ms * 16)) * width
    last = len(frames) if end_ms is None else max(first, int(end_ms * 16) * width)
    with io.BytesIO() as out:
        with wave.open(out, "wb") as handle:
            handle.setparams(params)
            handle.writeframes(frames[first:last])
        return out.getvalue()


def ggml_configured() -> bool:
    """`qwen3_tts_backend=ggml` has no spk/rvq entry point, so clone stays on
    `ref_audio` + `ref_text` and skips precompute (§3.11.2)."""
    base = Path(console.param_config_dir)
    if not base.is_dir():
        return False
    for path in base.glob("*.yaml"):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("qwen3_tts_backend:") and "ggml" in stripped:
                return True
    return False


def needs_precompute(source: str, backend: str) -> bool:
    """Does this voice need spk/rvq precompute before it can be used?

    Delegates to the canonical registry in ``speech_to_speech.voice_precompute``
    — the production side and consumption side live together in the same
    package so their contracts are guaranteed to match.  Console does not
    know which backend has which encoder.
    """
    if not console.voice_precompute_enabled:
        return False
    from speech_to_speech.voice_precompute import needs_precompute as _registry_check  # noqa: PLC0415

    return _registry_check(source, backend)


def create(
    db,
    *,
    name: str,
    source: str,
    backend: str,
    language: str = "",
    model_id: str = "",
    ref_text: str = "",
    instruct: str = "",
    audio: bytes | None,
    trim_start_ms: int = 0,
    trim_end_ms: int | None = None,
    retention_days: int = 30,
    actor: str = "",
) -> BasVoice:
    """Insert the row and its files. The caller has already checked consent and
    the multipart size limit, in that order (A.18)."""
    clean = name.strip()
    if not clean:
        raise ApiError("validation_failed", "name is required", 422, detail=[{"field": "name"}])
    if len(clean) > 64:
        raise ApiError("validation_failed", "name is longer than 64 characters", 422, detail=[{"field": "name"}])
    if source not in SOURCES:
        raise ApiError("validation_failed", f"unknown source {source!r}", 422, detail=[{"field": "source"}])
    if _registry_name(backend) not in _voice_caps():
        raise ApiError(
            "voice_binding_conflict",
            f"backend {backend!r} has no voice fields in the catalog",
            422,
            detail=[{"field": "backend", "reason": "not_catalogued"}],
        )
    if bindings(source, backend) is None:
        raise ApiError(
            "voice_binding_conflict",
            f"{source} is not supported by {backend}",
            422,
            detail=[{"field": "source", "reason": "unsupported_source"}],
        )
    if BasVoiceRepository(db).by_name(clean) is not None:
        raise ApiError("voice_name_taken", f"a voice named {clean!r} already exists", 409)

    seconds = 0.0
    if audio is not None:
        seconds = validate_wav(audio)
    if source == "clone" and audio is None:
        raise ApiError("voice_audio_invalid", "clone needs a reference audio", 400)
    if source == "clone" and not ref_text.strip():
        raise ApiError("validation_failed", "clone needs the verbatim transcript", 422, detail=[{"field": "refText"}])
    if source == "design" and not instruct.strip():
        raise ApiError("validation_failed", "design needs an instruction", 422, detail=[{"field": "instruct"}])

    voice_id = ulid()
    row = BasVoice(
        id=voice_id,
        name=clean,
        source=source,
        backend=backend,
        language=language or None,
        model_id=(model_id or "").strip() or None,
        # Only a clone that has to build spk/rvq waits; builtin and design are
        # usable the moment the row exists (§3.11.2 step 5).
        status="precomputing" if needs_precompute(source, backend) else "ready",
        audio_seconds=seconds,
        trim_start_ms=max(0, trim_start_ms),
        trim_end_ms=trim_end_ms,
        ref_text=ref_text or None,
        instruct=instruct or None,
        created_at=datetime.now(UTC),
        created_by=actor,
        consent_ack_at=datetime.now(UTC),
        retention_days=max(1, min(int(retention_days or 30), console.voice_retention_max_days)),
    )

    if audio is not None:
        trimmed = _trim(audio, row.trim_start_ms, row.trim_end_ms)
        relpath = f"{voice_id}/ref.wav"
        _write_private(Path(console.voice_data_dir) / relpath, trimmed)
        row.audio_relpath = relpath
        row.audio_bytes = len(trimmed)
        row.audio_seconds = validate_wav(trimmed)

    if needs_precompute(source, backend):
        row.status = "precomputing"
    return BasVoiceRepository(db).add(row)


def mark_precomputing(db, row: BasVoice) -> BasVoice:
    row.status = "precomputing"
    row.error_code = None
    return BasVoiceRepository(db).save(row)


def mark_ready(db, row: BasVoice, *, spk: str, rvq: str) -> BasVoice:
    row.status = "ready"
    row.spk_relpath = spk
    row.rvq_relpath = rvq
    row.error_code = None
    return BasVoiceRepository(db).save(row)


def mark_failed(db, row: BasVoice, code: str) -> BasVoice:
    row.status = "failed"
    row.error_code = code
    return BasVoiceRepository(db).save(row)


def used_by(db, voice_id: str) -> dict[str, Any]:
    refs = references(db, voice_id)
    return {"profiles": refs["profiles"], "versions": 0}


def model_names_by_id(db) -> dict[str, str]:
    """模型注册表 ID → 展示名；给音色列表/详情的「所属模型」列一次性取好。"""
    return {item["modelId"]: item["name"] for item in model_options(db)}


def row_payload(db, row: BasVoice, *, detail: bool = False,
                model_names: dict[str, str] | None = None) -> dict[str, Any]:
    if row.model_id and model_names is None:
        model_names = model_names_by_id(db)
    payload: dict[str, Any] = {
        "id": row.id,
        "name": row.name,
        "source": row.source,
        "backend": row.backend,
        "language": row.language or "",
        "modelId": row.model_id or "",
        "model": (model_names or {}).get(row.model_id, row.model_id) if row.model_id else "",
        "status": row.status,
        "audioSeconds": row.audio_seconds,
        "hasAudio": bool(row.audio_relpath),
        "createdAt": iso_utc(row.created_at),
        "createdBy": row.created_by,
        "refCount": len(references(db, row.id)["profiles"]),
        "usedBy": used_by(db, row.id),
    }
    if detail:
        from app.services import bas_voice_precompute  # noqa: PLC0415 - progress sidecar only

        stage, progress = bas_voice_precompute.progress(row)
        payload.update(
            {
                "trimStartMs": row.trim_start_ms,
                "trimEndMs": row.trim_end_ms,
                "refText": row.ref_text or "",
                "instruct": row.instruct or "",
                "consentAckAt": iso_utc(row.consent_ack_at),
                "retentionDays": row.retention_days,
                "precompute": {
                    "stage": stage,
                    "progress": progress,
                    "errorCode": row.error_code,
                },
            }
        )
    return payload


def list_payload(db, **filters) -> dict[str, Any]:
    rows, total = BasVoiceRepository(db).list(**filters)
    names = model_names_by_id(db)
    return {
        "list": [row_payload(db, row, model_names=names) for row in rows],
        "total": total,
        "page": filters.get("page", 1),
        "pageSize": filters.get("page_size", 20),
    }


def get_or_404(db, voice_id: str) -> BasVoice:
    row = BasVoiceRepository(db).get(voice_id)
    if row is None:
        raise ApiError("voice_not_found", f"no voice {voice_id!r}", 404)
    return row


def model_options(db) -> list[dict[str, Any]]:
    """音色可选的模型：模型注册表里 kind=tts 的卡片（含顺序：按 model_id 排序）。"""
    from app.repositories import mdl_registry_repository as models_repo  # noqa: PLC0415

    options: list[dict[str, Any]] = []
    for row in models_repo.list_cards(db, kind="tts"):
        registry_backend = (row.backend_name or "").split(".")[-1]
        options.append(
            {
                "modelId": row.model_id,
                "name": row.name or row.model_id,
                "backend": REGISTRY_TO_CONSOLE.get(registry_backend, registry_backend),
            }
        )
    return options


def adopt_default_voices(
    db,
    *,
    model_id: str,
    backend_name: str,
    names: Sequence[str],
    language: str = "",
    actor: str = "",
) -> list[BasVoice]:
    """把语音模型的默认音色写进音色表（source=builtin）。

    同名音色已存在时只补 ``model_id``，不覆盖用户改过的语言/保留期；否则新建。
    ``backend_name`` 是注册表的 ``tts.qwen3`` 形式，落库前转成 console label。
    """
    registry_backend = (backend_name or "").split(".")[-1]
    backend = REGISTRY_TO_CONSOLE.get(registry_backend, registry_backend)
    repo = BasVoiceRepository(db)
    # 先校验完再落库：避免名字超长时前面的音色已经被部分写入。
    cleaned: list[str] = []
    for raw in names:
        clean = raw.strip()
        if not clean:
            continue
        if len(clean) > 64:
            raise ApiError(
                "validation_failed",
                f"default voice {clean!r} is longer than 64 characters",
                422,
                detail=[{"field": "defaultVoices"}],
            )
        cleaned.append(clean)
    adopted: list[BasVoice] = []
    for clean in cleaned:
        existing = repo.by_name(clean)
        if existing is not None:
            if not existing.model_id:
                existing.model_id = model_id
                repo.save(existing)
            adopted.append(existing)
            continue
        now = datetime.now(UTC)
        row = BasVoice(
            id=ulid(),
            name=clean,
            source="builtin",
            backend=backend,
            language=(language or "").strip() or None,
            model_id=model_id,
            status="ready",
            created_at=now,
            created_by=actor or "model-registry",
            consent_ack_at=now,
            retention_days=max(1, min(30, console.voice_retention_max_days)),
        )
        adopted.append(repo.add(row))
    return adopted


def duplicate(db, voice_id: str, name: str) -> BasVoice:
    source = get_or_404(db, voice_id)
    clean = (name or f"{source.name} 2").strip()[:64]
    if BasVoiceRepository(db).by_name(clean) is not None:
        raise ApiError("voice_name_taken", f"a voice named {clean!r} already exists", 409)
    return BasVoiceRepository(db).add(
        BasVoice(
            id=ulid(),
            name=clean,
            source=source.source,
            backend=source.backend,
            language=source.language,
            status=source.status,
            audio_relpath=source.audio_relpath,
            audio_bytes=source.audio_bytes,
            audio_seconds=source.audio_seconds,
            trim_start_ms=source.trim_start_ms,
            trim_end_ms=source.trim_end_ms,
            ref_text=source.ref_text,
            instruct=source.instruct,
            spk_relpath=source.spk_relpath,
            rvq_relpath=source.rvq_relpath,
            created_at=datetime.now(UTC),
            created_by=source.created_by,
            consent_ack_at=datetime.now(UTC),
            retention_days=source.retention_days,
        )
    )


def remove(db, voice_id: str) -> dict[str, bool]:
    row = get_or_404(db, voice_id)
    refs = references(db, voice_id)
    if refs["profiles"]:
        raise ApiError(
            "voice_in_use",
            f"voice {row.name!r} is still referenced",
            409,
            detail=[{"field": "profiles", "value": refs["profiles"]}],
        )
    directory = voice_dir(voice_id)
    BasVoiceRepository(db).remove(row)
    if directory.is_dir():
        for child in directory.iterdir():
            child.unlink(missing_ok=True)
        directory.rmdir()
    return {"deleted": True}


def update(
    db,
    voice_id: str,
    *,
    name: str | None = None,
    ref_text: str | None = None,
    instruct: str | None = None,
    retention_days: int | None = None,
    language: str | None = None,
    model_id: str | None = None,
    audio: bytes | None = None,
    trim_start_ms: int = 0,
    trim_end_ms: int | None = None,
    actor: str = "",
) -> BasVoice:
    """Edit a voice's metadata and/or reference audio (spec §3.11.2).

    ``source``/``backend``/``consent`` are immutable. Audio edits stage to
    ``*.new`` and ``os.replace`` into place atomically, so a Windows file-lock
    failure leaves the old file and the row intact (no half-written state).
    Editing a clone's audio re-runs precompute into a private ``_staging``
    directory before the swap, so the live spk/rvq are never touched until the
    new vectors are ready.
    """
    row = get_or_404(db, voice_id)

    # --- metadata -----------------------------------------------------------
    if name is not None:
        clean = name.strip()
        if not clean:
            raise ApiError("validation_failed", "name is required", 422, detail=[{"field": "name"}])
        if len(clean) > 64:
            raise ApiError("validation_failed", "name is longer than 64 characters", 422, detail=[{"field": "name"}])
        existing = BasVoiceRepository(db).by_name(clean)
        if existing is not None and existing.id != row.id:
            raise ApiError("voice_name_taken", f"a voice named {clean!r} already exists", 409)
        row.name = clean
    if instruct is not None:
        if row.source == "design" and not instruct.strip():
            raise ApiError("validation_failed", "design needs an instruction", 422, detail=[{"field": "instruct"}])
        row.instruct = instruct or None
    if ref_text is not None:
        row.ref_text = ref_text or None
    if language is not None:
        row.language = language or None
    if model_id is not None:
        row.model_id = model_id.strip() or None
    if retention_days is not None:
        row.retention_days = max(1, min(int(retention_days), console.voice_retention_max_days))

    # --- audio (atomic staging swap) ---------------------------------------
    if audio is not None:
        validate_wav(audio)  # raises before any file is touched
        # Audio replacement always carries its own trim window (mirrors create()):
        # falling back to the row's old trim would slice the new audio with the
        # previous clip's offsets when the new start_ms is 0 (falsy).
        row.trim_start_ms = max(0, trim_start_ms)
        row.trim_end_ms = trim_end_ms
        trimmed = _trim(audio, row.trim_start_ms, row.trim_end_ms)

        vdir = voice_dir(row.id)
        vdir.mkdir(parents=True, exist_ok=True)
        tmp_wav = vdir / "ref.wav.new"
        _write_private(tmp_wav, trimmed)
        staged: list[Path] = [tmp_wav]

        new_spk = row.spk_relpath
        new_rvq = row.rvq_relpath
        new_status = row.status
        new_error = row.error_code
        if needs_precompute(row.source, row.backend):
            from app.services import bas_voice_precompute  # noqa: PLC0415 - avoid import cycle

            staging = vdir / "_staging"
            shutil.rmtree(staging, ignore_errors=True)
            staging.mkdir(parents=True, exist_ok=True)
            ok_run, code = asyncio.run(bas_voice_precompute.run(row.id, row.backend, tmp_wav, staging))
            if ok_run:
                for src_name, rel in (("spk.npy", f"{row.id}/spk.npy"), ("rvq.npy", f"{row.id}/rvq.npy")):
                    src = staging / src_name
                    if src.exists():
                        target = vdir / f"{src_name}.new"
                        os.replace(src, target)
                        staged.append(target)
                        if rel.endswith("spk.npy"):
                            new_spk = rel
                        else:
                            new_rvq = rel
                new_status = "ready"
                new_error = None
            else:
                # Runtime gap: the upstream encoder isn't exposed, so spk/rvq
                # can't be produced (mirrors create()'s background path). The
                # voice stays usable via the ref_audio + ref_text fallback;
                # clear stale vectors computed from the old audio.
                new_spk = None
                new_rvq = None
                new_status = "failed"
                new_error = code or "model_not_found"
            shutil.rmtree(staging, ignore_errors=True)
        else:
            new_status = "ready"

        # Atomic swap: ref.wav first, then any staged spk/rvq. os.replace on
        # Windows raises (without clobbering) if the target is locked; on any
        # OSError drop the remaining *.new and raise without saving the row, so
        # the old file and old row state are preserved (plan Task 4).
        try:
            os.replace(tmp_wav, vdir / "ref.wav")
            staged.remove(tmp_wav)
            for staged_file in list(staged):
                target = vdir / staged_file.name.removesuffix(".new")
                os.replace(staged_file, target)
                staged.remove(staged_file)
        except OSError as exc:
            for leftover in staged:
                leftover.unlink(missing_ok=True)
            raise ApiError("voice_update_conflict", "the voice audio is in use; retry the edit", 409) from exc

        row.audio_relpath = f"{row.id}/ref.wav"
        row.audio_bytes = len(trimmed)
        row.audio_seconds = validate_wav(trimmed)
        row.spk_relpath = new_spk
        row.rvq_relpath = new_rvq
        row.status = new_status
        row.error_code = new_error

    return BasVoiceRepository(db).save(row)


def _bind_result(
    row: BasVoice,
    backend: str,
    *,
    compatible: bool,
    config_patch: Mapping[str, Any] | None = None,
    session_params: Mapping[str, Any] | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    return {
        "voiceId": row.id,
        "backend": backend,
        "source": row.source,
        "compatible": compatible,
        "configPatch": dict(config_patch or {}),
        "sessionParams": dict(session_params or {}),
        "reason": reason,
    }


def _build_config_patch(row: BasVoice, fields: Mapping[str, str], cap: Any, cache_dir: str) -> dict[str, Any]:
    """Draft config patch applying ``row`` to a machine profile (spec §6.3).

    Mirrors the frontend ``voice-refs.bindPatch`` shape so the two sides agree
    without trusting each other: builtin writes the speaker name; clone writes
    either the precomputed spk/rvq (when ready + precomputed) or the ref audio,
    plus ref_text, and clears the builtin speaker field; design writes the
    instruction. Paths are prefixed with ``cache_dir`` (the pipeline worker's
    view of the voice directory).
    """
    base = f"{cache_dir.rstrip('/')}/{row.id}"
    if row.source == "builtin":
        return {fields["speaker"]: row.name}
    if row.source == "clone":
        cleared = {cap.clear_speaker_on_clone: None} if getattr(cap, "clear_speaker_on_clone", None) else {}
        # Only use the precomputed vectors when they really exist: a clone created
        # with `voice_precompute_enabled=false` is `ready` but has no spk.npy /
        # rvq.npy, and pointing the handler at missing files breaks synthesis.
        if row.status == "ready" and "refSpk" in fields and row.spk_relpath and row.rvq_relpath:
            return {
                **cleared,
                fields["refSpk"]: f"{base}/spk.npy",
                fields["refRvq"]: f"{base}/rvq.npy",
                fields["refText"]: row.ref_text or "",
            }
        return {
            **cleared,
            fields["refAudio"]: f"{base}/ref.wav",
            fields["refText"]: row.ref_text or "",
        }
    if row.source == "design":
        return {fields["instruct"]: row.instruct or ""}
    return {}


def _session_params(row: BasVoice, cache_dir: str) -> dict[str, Any]:
    """Per-session voice form (spec §6.4): the session layer carries a single
    ``audio.output.voice`` string. builtin/design → the voice name; clone →
    the ref.wav path the handler re-clones from (precomputed spk/rvq are not
    read by the session). Whether this is acceptable for the (source, backend)
    is decided by ``cap.session_voice_sources`` in :func:`bind`."""
    if row.source in ("builtin", "design"):
        voice = row.name
    elif row.source == "clone":
        voice = f"{cache_dir.rstrip('/')}/{row.id}/ref.wav"
    else:
        return {}
    return {"audio": {"output": {"voice": voice}}}


def bind(
    db,
    voice_id: str,
    *,
    backend: str,
    target: str = "draft",
    cache_dir: str = "/app/data/voices",
) -> dict[str, Any]:
    """Resolve a voice to a draft config patch and/or session voice params.

    Pure — no DB writes, idempotent. Both ``configPatch`` and ``sessionParams``
    are always returned; ``target`` selects which mode ``compatible`` is
    evaluated against. ``compatible`` is False with a ``reason`` when the pair
    cannot be bound in the requested mode (spec §6.3):

    * ``unsupported_source`` — backend/source not declared by the registry.
    * ``not_ready`` — a clone still precomputing (builtin/design are always
      immediately usable).
    * ``no_session_voice`` — only for ``target=session``; the source cannot be
      expressed through the session layer's single ``audio.output.voice``
      string (e.g. firered clone needs ref_text). Draft binding still works.
    """
    row = get_or_404(db, voice_id)
    cap = _voice_caps().get(_registry_name(backend))
    if cap is None or row.source not in getattr(cap, "supported_sources", ()):
        return _bind_result(row, backend, compatible=False, reason="unsupported_source")
    if row.source == "clone" and row.status != "ready":
        return _bind_result(row, backend, compatible=False, reason="not_ready")

    fields = cap.bindings.get(row.source, {})
    config_patch = _build_config_patch(row, fields, cap, cache_dir)
    session_params = _session_params(row, cache_dir)

    compatible = True
    reason: str | None = None
    if target == "session" and row.source not in getattr(cap, "session_voice_sources", ()):
        compatible = False
        reason = "no_session_voice"
    return _bind_result(
        row,
        backend,
        compatible=compatible,
        config_patch=config_patch,
        session_params=session_params,
        reason=reason,
    )


def _catalog_or_503() -> catalog_service.Catalog:
    """参数目录（唯一来源 DB）；未播种/读库失败 → 503，而不是 500。"""
    try:
        return catalog_service.load()
    except catalog_service.CatalogError as exc:
        raise ApiError("catalog_not_seeded", str(exc), 503) from exc


def backends() -> dict[str, Any]:
    """Which sources and fields each TTS backend exposes (registry-derived).

    Every runtime-declared voice-capable TTS backend is listed. ``catalogued``
    is True when the backend is present in this machine's parameter catalog,
    False when declared but not present (spec §6.2). Backends the runtime
    registry does not declare are not shown.
    """
    loaded = _catalog_or_503()
    present = {entry.backend for entry in loaded.entries if entry.stage == "tts" and entry.backend}
    rows = []
    for registry_name, cap in _voice_caps().items():
        label = _console_label(registry_name)
        rows.append(
            {
                "backend": label,
                "stage": "tts",
                "catalogued": label in present,
                "sources": [source for source in SOURCES if source in cap.supported_sources],
                "fields": {
                    role: field
                    for source_map in cap.bindings.values()
                    for role, field in source_map.items()
                },
                # Per-source role→backend-arg map. Lets the frontend reconstruct
                # `bindings(source, backend)` and `voiceSlot(field)` from a single
                # registry-derived response instead of a hardcoded table
                # (spec §6 / requirement #4 — standardized client interface).
                "bindings": {
                    source: dict(source_map)
                    for source, source_map in cap.bindings.items()
                    if source in cap.supported_sources
                },
                # When switching to a clone, this builtin-speaker field must be
                # cleared (mirrors `_build_config_patch`). Exposed so the client
                # can build the same 4-key patch shape as the server.
                "clearSpeakerOnClone": getattr(cap, "clear_speaker_on_clone", None) or None,
                "notes": getattr(cap, "notes", "") or "",
                "builtinVoices": list(getattr(cap, "builtin_voices", ()) or ()),
                "builtinVoiceHint": getattr(cap, "builtin_voice_hint", "") or "",
            }
        )
    return {"list": rows}


def reference_marker(voice_id: str) -> str:
    """Exposed for the audit trail: the only thing it records is this marker."""
    return _marker(voice_id)


def voice_ids_in(values: Iterable[Any]) -> list[str]:
    """Ids referenced by a patch, in field order, for `detail.voiceRefs`."""
    found: list[str] = []
    for value in values:
        if not isinstance(value, str):
            continue
        parts = Path(value).parts
        if "voices" in parts:
            index = parts.index("voices")
            if index + 1 < len(parts) and parts[index + 1] not in found:
                found.append(parts[index + 1])
    return found
