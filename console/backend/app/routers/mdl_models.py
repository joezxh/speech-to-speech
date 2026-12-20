"""模型注册读写：控制台可编辑元数据与受管字段，按机器从 agent 采集。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app.core.errors import ApiError
from app.core.permissions import require_permission
from app.deps import DbSession
from app.repositories import mdl_registry_repository as repo
from app.schemas.common import ok
from app.schemas.mdl_model import MdlCardCreate, MdlCardUpdate, MdlSyncIn, ModelPreviewRequest
from app.services import (
    bas_voice_service,
    mdl_model_config_service,
    mdl_registry_sync_service as sync_service,
    model_capability,
    model_preview_service,
)

router = APIRouter(prefix="/api/v1", tags=["models"])


@router.get("/models")
def list_mdl_models(
    db: DbSession,
    kind: str = "",
    search: str = "",
    provider_id: str = "",
    language: str = "",
    dialect: str = "",
    emotion: str = "",
    voice_mode: str = "",
    supports_speed: bool | None = None,
    _user=Depends(require_permission("console:model:query")),
):
    rows = repo.list_cards(db, kind=kind, search=search, provider_id=provider_id)
    rows = [
        row for row in rows
        if model_capability.matches_filters(
            row, language=language, dialect=dialect, emotion=emotion,
            voice_mode=voice_mode, supports_speed=supports_speed,
        )
    ]
    items = repo.cards_json(rows, db)
    return ok({"items": items, "total": len(items), "providerId": provider_id})


@router.get("/models/backends/{backend_name}")
def get_mdl_backend(
    backend_name: str,
    db: DbSession,
    _user=Depends(require_permission("console:model:query")),
):
    row = repo.get_mdl_backend(db, backend_name)
    if row is None:
        raise ApiError("not_found", f"backend {backend_name} not found", 404)
    return ok(repo.backend_json(row))


@router.get("/models/{model_id}/config-params")
def get_mdl_model_config_params(
    model_id: str,
    db: DbSession,
    stage: str = "",
    _user=Depends(require_permission("console:model:query")),
):
    return ok(mdl_model_config_service.resolve_model_config(db, model_id, stage))


@router.post("/models/{model_id}/preview")
async def preview_mdl_model(
    model_id: str,
    payload: ModelPreviewRequest,
    db: DbSession,
    _user=Depends(require_permission("console:model:query")),
):
    audio = await model_preview_service.preview_model(db, model_id, payload.model_dump())
    return Response(content=audio, media_type="audio/wav")


@router.put("/models/{model_id}")
def update_mdl_model(
    model_id: str,
    payload: MdlCardUpdate,
    db: DbSession,
    user=Depends(require_permission("console:model:write")),
):
    changes: dict[str, Any] = payload.model_dump(exclude_unset=True)
    default_voices = changes.pop("defaultVoices", None)
    default_voice_language = changes.pop("defaultVoiceLanguage", None)
    current = repo.get_card(db, model_id)
    if current is None:
        raise ApiError("not_found", f"model {model_id} not found", 404)
    incoming_caps = {
        "metadataSchemaVersion": changes.get("metadataSchemaVersion", current.metadata_schema_version),
        "voice": changes.get("voiceCapabilities", current.voice_capabilities),
        "emotion": changes.get("emotionCapabilities", current.emotion_capabilities),
        "language": changes.get("languageCapabilities", current.language_capabilities),
        "dialect": changes.get("dialectCapabilities", current.dialect_capabilities),
        "speed": changes.get("speedCapabilities", current.speed_capabilities),
    }
    if any(k in changes for k in ("voiceCapabilities", "emotionCapabilities", "languageCapabilities",
                                  "dialectCapabilities", "speedCapabilities")):
        model_capability.validate_capability_metadata(
            incoming_caps, card_kind=changes.get("kind") or current.kind,
            options_by_category=model_capability.options_from_dictionary(db, model_id),
        )
    repo.update_card_metadata(db, model_id, changes)
    row = repo.set_managed(
        db,
        model_id,
        managed_status=changes.get("managedStatus"),
        managed_notes=changes.get("managedNotes"),
    )
    if row is None:
        raise ApiError("not_found", f"model {model_id} not found", 404)
    if default_voices is not None:
        # 语音模型的默认音色落进音色表；同名音色只补 model_id，不覆盖用户改动。
        bas_voice_service.adopt_default_voices(
            db,
            model_id=model_id,
            backend_name=row.backend_name or "",
            names=default_voices,
            language=default_voice_language or "",
            actor=getattr(user, "username", "") or "",
        )
    db.commit()
    return ok(repo.card_json(row))


@router.post("/models")
def create_mdl_model(
    payload: MdlCardCreate,
    db: DbSession,
    _user=Depends(require_permission("console:model:write")),
):
    data = payload.model_dump(exclude_unset=True)
    if any(k in data for k in ("voiceCapabilities", "emotionCapabilities", "languageCapabilities",
                               "dialectCapabilities", "speedCapabilities")):
        incoming_caps = {
            "metadataSchemaVersion": data.get("metadataSchemaVersion", 1),
            "voice": data.get("voiceCapabilities"), "emotion": data.get("emotionCapabilities"),
            "language": data.get("languageCapabilities"), "dialect": data.get("dialectCapabilities"),
            "speed": data.get("speedCapabilities"),
        }
        model_capability.validate_capability_metadata(
            incoming_caps, card_kind=data.get("kind"),
            options_by_category=model_capability.options_from_dictionary(db, str(data.get("modelId") or "")),
        )
    try:
        row = repo.create_card(db, data)
    except ValueError as exc:
        raise ApiError("conflict", str(exc), 409) from exc
    db.commit()
    return ok(repo.card_json(row))


@router.post("/models/sync")
def sync_mdl_models(
    db: DbSession,
    payload: MdlSyncIn | None = None,
    _user=Depends(require_permission("console:model:sync")),
):
    payload = payload or MdlSyncIn()
    kwargs: dict[str, Any] = {}
    if payload.machineIds:
        kwargs["machine_ids"] = payload.machineIds
    if payload.timeoutSec is not None:
        kwargs["timeout_s"] = payload.timeoutSec
    return ok(sync_service.sync_all(db, **kwargs))