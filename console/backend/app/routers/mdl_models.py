"""模型注册读写：控制台可编辑元数据与受管字段，按机器从 agent 采集。"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from app.core.errors import ApiError
from app.core.permissions import require_permission
from app.deps import DbSession
from app.repositories import mdl_registry_repository as repo
from app.schemas.common import ok
from app.schemas.mdl_model import MdlCardUpdate, MdlSyncIn
from app.services import bas_voice_service, mdl_registry_sync_service as sync_service

router = APIRouter(prefix="/api/v1", tags=["models"])


@router.get("/models")
def list_mdl_models(
    db: DbSession,
    kind: str = "",
    search: str = "",
    provider_id: str = "",
    _user=Depends(require_permission("console:model:query")),
):
    rows = repo.list_cards(db, kind=kind, search=search, provider_id=provider_id)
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