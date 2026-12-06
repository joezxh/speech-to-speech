from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response

from app.config import console as console_settings
from app.core.errors import ApiError
from app.core.security import CurrentUser, require_user
from app.deps import DbSession
from app.repositories.bas_voice_repository import BasVoiceRepository
from app.schemas.bas_voice import BasVoiceBindRequest, BasVoiceDuplicateRequest
from app.schemas.common import ok
from app.services import bas_voice_precompute, bas_voice_service

router = APIRouter(prefix="/api/v1", tags=["voices"])


async def _precompute(voice_id: str, backend: str) -> None:
    """Runs after the response: the upload must not wait 60 s for a child.

    Its own session, because the request's session is closed by then.
    ``backend`` is passed through so ``bas_voice_precompute.run`` dispatches
    to the correct encoder in ``speech_to_speech.voice_precompute``.
    """
    from app.db.database import SessionLocal  # noqa: PLC0415 - avoid import cycle

    with SessionLocal() as session:
        row = BasVoiceRepository(session).get(voice_id)
        if row is None or row.status == "ready":
            return
        ok_run, code = await bas_voice_precompute.run(
            voice_id, backend, bas_voice_service.audio_path(row), bas_voice_service.voice_dir(voice_id)
        )
        if ok_run:
            bas_voice_service.mark_ready(
                session, row, spk=f"{voice_id}/spk.npy", rvq=f"{voice_id}/rvq.npy"
            )
        else:
            bas_voice_service.mark_failed(session, row, code or "model_not_found")


@router.get("/voices/backends")
def list_backends(user: CurrentUser = Depends(require_user)):
    """Declared before `/voices/{voice_id}` so `backends` is never read as an id."""
    return ok(bas_voice_service.backends())


@router.get("/voices/models")
def list_voice_models(db: DbSession, user: CurrentUser = Depends(require_user)):
    """可选模型（模型注册表 kind=tts），供创建/编辑音色的模型下拉使用。

    同样声明在 `/voices/{voice_id}` 之前，避免 `models` 被当成音色 id。
    """
    return ok({"items": bas_voice_service.model_options(db)})


@router.get("/voices")
def list_bas_voices(
    db: DbSession,
    backend: str = "",
    source: str = "",
    status: str = "",
    q: str = "",
    page: int = Query(1, ge=1),
    pageSize: int = Query(50, ge=1, le=200),
    user: CurrentUser = Depends(require_user),
):
    return ok(
        bas_voice_service.list_payload(
            db, backend=backend, source=source, status=status, q=q, page=page, page_size=pageSize
        )
    )


@router.post("/voices", status_code=201)
async def create_bas_voice(
    background: BackgroundTasks,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
    name: str = Form(...),
    source: str = Form(...),
    backend: str = Form(...),
    language: str = Form(""),
    modelId: str = Form(""),
    refText: str = Form(""),
    instruct: str = Form(""),
    consent: str = Form(""),
    retentionDays: int = Form(30),
    trimStartMs: int = Form(0),
    trimEndMs: int | None = Form(None),
    audio: UploadFile | None = File(None),
):
    """A.18 upload. The checks run in the documented order: consent first, then
    size, then the WAV header, then the name — early failures are cheaper."""
    if consent != "biometric-ack":
        raise ApiError(
            "voice_consent_required",
            "uploading a voice requires an explicit biometric acknowledgement",
            400,
        )
    payload = await audio.read() if audio is not None else None
    if payload is not None and len(payload) > console_settings.voice_max_bytes:
        raise ApiError(
            "voice_too_large",
            f"the audio is larger than {console_settings.voice_max_bytes} bytes",
            413,
        )
    row = bas_voice_service.create(
        db,
        name=name,
        source=source,
        backend=backend,
        language=language,
        model_id=modelId,
        ref_text=refText,
        instruct=instruct,
        audio=payload,
        trim_start_ms=trimStartMs,
        trim_end_ms=trimEndMs,
        retention_days=retentionDays,
        actor=user.username,
    )
    if row.status == "precomputing":
        background.add_task(_precompute, row.id, row.backend)
    return JSONResponse(
        status_code=201,
        content=ok({"id": row.id, "status": row.status, "jobId": f"voice-{row.id}"}),
    )


@router.get("/voices/{voice_id}")
def get_bas_voice(voice_id: str, db: DbSession, user: CurrentUser = Depends(require_user)):
    row = bas_voice_service.get_or_404(db, voice_id)
    return ok(bas_voice_service.row_payload(db, row, detail=True))


@router.get("/voices/{voice_id}/audio")
def get_bas_voice_audio(
    voice_id: str,
    request: Request,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    """Audition is a static read: no `/internal/*`, no pipeline, `no-store`."""
    row = bas_voice_service.get_or_404(db, voice_id)
    path = bas_voice_service.audio_path(row)
    if not path.is_file():
        raise ApiError("voice_expired", "the audio was removed by its retention policy", 410)
    data = path.read_bytes()
    headers = {
        "Cache-Control": "no-store",
        "Content-Disposition": "inline",
        "Accept-Ranges": "bytes",
    }
    raw = request.headers.get("range", "")
    if raw.startswith("bytes="):
        start, _, end = raw[6:].partition("-")
        try:
            first = int(start) if start else 0
            last = int(end) if end else len(data) - 1
        except ValueError as exc:
            raise ApiError("invalid_parameter", "unreadable Range header", 400) from exc
        first = max(0, min(first, len(data) - 1))
        last = max(first, min(last, len(data) - 1))
        chunk = data[first : last + 1]
        headers["Content-Range"] = f"bytes {first}-{last}/{len(data)}"
        return Response(content=chunk, media_type="audio/wav", status_code=206, headers=headers)
    return Response(content=data, media_type="audio/wav", headers=headers)


@router.get("/voices/{voice_id}/preview")
async def get_bas_voice_preview(
    voice_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    """试听统一入口：有参考音频就回放它（clone / design / 任何状态的既有音频），
    没有音频（内置音色）就用固定示例文本现场合成一段。失败状态也能试听。"""
    row = bas_voice_service.get_or_404(db, voice_id)
    path = bas_voice_service.existing_audio_path(row)
    if path is not None:
        return Response(
            content=path.read_bytes(),
            media_type="audio/wav",
            headers={"Cache-Control": "no-store", "Content-Disposition": "inline"},
        )
    data = await bas_voice_service.synthesize_preview(row)
    return Response(
        content=data,
        media_type="audio/wav",
        headers={"Cache-Control": "no-store", "Content-Disposition": "inline"},
    )


@router.post("/voices/{voice_id}/duplicate")
def duplicate_bas_voice(
    voice_id: str,
    payload: BasVoiceDuplicateRequest,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    row = bas_voice_service.duplicate(db, voice_id, payload.name or "")
    return ok({"id": row.id, "name": row.name, "status": row.status})


@router.patch("/voices/{voice_id}")
def update_bas_voice(
    voice_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
    name: str | None = Form(None),
    refText: str | None = Form(None),
    instruct: str | None = Form(None),
    retentionDays: int | None = Form(None),
    language: str | None = Form(None),
    modelId: str | None = Form(None),
    clearModel: bool = Form(False),
    trimStartMs: int = Form(0),
    trimEndMs: int | None = Form(None),
    audio: UploadFile | None = File(None),
):
    """Edit a voice's metadata and/or reference audio (spec §3.11.2).

    Multipart subset of create: ``source``/``backend``/``consent`` are
    immutable. When ``audio`` is supplied the reference (and clone vectors,
    if applicable) is swapped atomically so the old file is preserved on any
    mid-edit failure (plan Task 4). The route is synchronous on purpose:
    ``update`` runs precompute via ``asyncio.run``."""
    payload = audio.file.read() if audio is not None else None
    if payload is not None and len(payload) > console_settings.voice_max_bytes:
        raise ApiError(
            "voice_too_large",
            f"the audio is larger than {console_settings.voice_max_bytes} bytes",
            413,
        )
    row = bas_voice_service.update(
        db,
        voice_id,
        name=name,
        ref_text=refText,
        instruct=instruct,
        retention_days=retentionDays,
        language=language,
        # 空字符串会被 FastAPI 的 Optional Form 视为“未提供”，解绑需要显式标志。
        model_id="" if clearModel else modelId,
        audio=payload,
        trim_start_ms=trimStartMs,
        trim_end_ms=trimEndMs,
        actor=user.username,
    )
    return ok(bas_voice_service.row_payload(db, row, detail=True))


@router.post("/voices/{voice_id}/bind")
def bind_bas_voice(
    voice_id: str,
    payload: BasVoiceBindRequest,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    """Resolve a voice to a draft patch and/or session voice params (spec §6.3).

    Pure read — no DB writes, idempotent. ``target`` selects whether
    ``compatible`` is evaluated for draft binding or per-session binding."""
    return ok(
        bas_voice_service.bind(
            db, voice_id, backend=payload.backend, target=payload.target, cache_dir=payload.cacheDir
        )
    )


@router.delete("/voices/{voice_id}")
def delete_bas_voice(voice_id: str, db: DbSession, user: CurrentUser = Depends(require_user)):
    if user.role != "admin":
        raise ApiError("forbidden", "only an admin may delete a voice", 403)
    return ok(bas_voice_service.remove(db, voice_id))


@router.post("/voices/{voice_id}/retry")
def retry_bas_voice(
    background: BackgroundTasks,
    voice_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    """Re-run precompute for a failed voice.

    Only voices that have actually failed (status=failed with an error_code)
    can be retried. Voices without reference audio (builtin) or that never
    needed precompute (design, ggml clone) are rejected with 400 because
    retrying would be a silent no-op.
    """
    row = bas_voice_service.get_or_404(db, voice_id)
    if row.status == "ready":
        raise ApiError(
            "voice_not_failed",
            f"voice {row.name!r} is already ready — nothing to retry",
            400,
        )
    if row.status != "failed":
        raise ApiError(
            "voice_not_failed",
            f"voice {row.name!r} is {row.status!r}, not failed — cannot retry",
            400,
        )
    # 需要 precompute 但没音频也是死胡同，直接拒绝；有音频才值得重试。
    if not row.audio_relpath:
        raise ApiError(
            "voice_has_no_audio",
            f"voice {row.name!r} has no reference audio — nothing to retry",
            400,
        )
    # 不应该出现的情况：needs_precompute 为 false 但 status 是 failed，
    # 这种状态只能通过外部写入产生，保留失败状态。
    if not bas_voice_service.needs_precompute(row.source, row.backend):
        raise ApiError(
            "voice_not_precomputable",
            f"voice {row.name!r} does not need precompute — cannot retry",
            400,
        )
    bas_voice_service.mark_precomputing(db, row)
    background.add_task(_precompute, row.id, row.backend)
    return ok({"id": row.id, "status": row.status, "jobId": f"voice-{row.id}"})
