"""模型注册快照的读写原语：元数据来自 agent，管理字段只由 console 改。"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models.mdl_registry import MdlBackend, MdlCard

_META_FIELDS = {
    "name": "name", "kind": "kind", "kinds": "kinds", "version": "version", "provider": "provider",
    "repoId": "repo_id", "repo_id": "repo_id", "backendName": "backend_name",
    "backend_name": "backend_name", "weightFormat": "weight_format",
    "weight_format": "weight_format", "defaultLoadParams": "default_load_params",
    "default_load_params": "default_load_params", "minVramGb": "min_vram_gb",
    "min_vram_gb": "min_vram_gb", "license": "license", "status": "status", "notes": "notes",
    "modelNames": "model_names", "model_names": "model_names",
    "deployment": "deployment",
}


def _tags(kind: str) -> list[str]:
    return {"stt": ["asr", "transcription"], "llm": ["chat", "responses"],
            "tts": ["speech"], "vad": ["vad"]}.get(kind, [])


def _card_out(row: MdlCard) -> dict[str, Any]:
    return {
        "modelId": row.model_id, "name": row.name, "kind": row.kind,
        "kinds": row.kinds or ([row.kind] if row.kind else []), "version": row.version,
        "provider": row.provider, "repoId": row.repo_id, "backendName": row.backend_name,
        "weightFormat": row.weight_format, "defaultLoadParams": row.default_load_params,
        "minVramGb": row.min_vram_gb, "license": row.license, "status": row.status,
        "notes": row.notes, "modelNames": row.model_names, "deployment": row.deployment,
        "managedStatus": row.managed_status, "managedNotes": row.managed_notes,
        "serviceTags": row.service_tags, "source": row.source,
        "syncedAt": row.synced_at.isoformat() if row.synced_at else None,
    }


def list_cards(db: Session, *, kind: str = "", search: str = "") -> list[MdlCard]:
    query = select(MdlCard)
    if kind:
        query = query.where(MdlCard.kind == kind)
    if search:
        query = query.where(MdlCard.name.ilike(f"%{search}%"))
    return list(db.scalars(query.order_by(MdlCard.kind, MdlCard.model_id)).all())


def get_card(db: Session, model_id: str) -> MdlCard | None:
    return db.scalar(select(MdlCard).where(MdlCard.model_id == model_id))


def upsert_card(
    db: Session, payload: dict, *, source: str = "agent", synced_at: datetime | None = None
) -> MdlCard:
    model_id = str(payload.get("id") or payload.get("modelId") or "")
    row = get_card(db, model_id)
    if row is None:
        row = MdlCard(model_id=model_id)
        db.add(row)
    for raw_key, attr in _META_FIELDS.items():
        if raw_key in payload:
            setattr(row, attr, payload[raw_key])
    if row.backend_name and "." not in row.backend_name:
        row.backend_name = f"{row.kind}.{row.backend_name}"
    current_kinds = row.kinds or []
    if row.kind and row.kind not in current_kinds:
        row.kinds = [row.kind, *current_kinds]
    row.service_tags = _tags(row.kind)
    row.source = source
    row.synced_at = synced_at or datetime.now(UTC)
    return row


def update_card_metadata(db: Session, model_id: str, changes: dict[str, Any]) -> MdlCard | None:
    """控制台白名单更新：只改显式传入的元数据，不动受管/来源/同步/加载参数字段。

    ``status`` 与 ``backend_name`` 是 pipeline/agent 上报字段，控制台只读。
    """
    row = get_card(db, model_id)
    if row is None:
        return None
    read_only = {"status", "backend_name"}
    for raw_key, attr in _META_FIELDS.items():
        if attr in read_only or attr == "default_load_params" or raw_key not in changes:
            continue
        setattr(row, attr, changes[raw_key])
    if row.backend_name and "." not in row.backend_name and row.kind:
        row.backend_name = f"{row.kind}.{row.backend_name}"
    current_kinds = row.kinds or []
    if row.kind and row.kind not in current_kinds:
        row.kinds = [row.kind, *current_kinds]
    return row


def set_managed(
    db: Session, model_id: str, *, managed_status: str | None = None, managed_notes: str | None = None
) -> MdlCard | None:
    row = get_card(db, model_id)
    if row is None:
        return None
    if managed_status is not None:
        row.managed_status = managed_status
    if managed_notes is not None:
        row.managed_notes = managed_notes
    return row


def card_json(row: MdlCard) -> dict[str, Any]:
    return _card_out(row)


def list_backends(db: Session, *, kind: str = "") -> list[MdlBackend]:
    query = select(MdlBackend)
    if kind:
        query = query.where(MdlBackend.kind == kind)
    return list(db.scalars(query.order_by(MdlBackend.backend_name)).all())


def get_mdl_backend(db: Session, backend_key: str) -> MdlBackend | None:
    return db.scalar(
        select(MdlBackend).where(MdlBackend.backend_name == backend_key)
    )


def upsert_backend(db: Session, payload: dict) -> MdlBackend:
    key = str(payload.get("backendKey") or payload.get("backend_name") or "")
    row = get_mdl_backend(db, key)
    if row is None:
        row = MdlBackend(backend_name=key, source="agent")
        db.add(row)
    for attr, raw in (
        ("kind", "kind"), ("config_prefix", "configPrefix"), ("vram_mb", "vramMb"),
        ("capabilities", "capabilities"), ("required_extra", "requiredExtra"),
        ("param_schema", "paramSchema"),
    ):
        if raw in payload:
            setattr(row, attr, payload[raw])
    row.synced_at = utcnow()
    return row


def backend_json(row: MdlBackend) -> dict[str, Any]:
    return {
        "backendKey": row.backend_name, "name": row.backend_name.split(".", 1)[-1],
        "kind": row.kind, "configPrefix": row.config_prefix, "vramMb": row.vram_mb,
        "capabilities": row.capabilities, "requiredExtra": row.required_extra,
        "paramSchema": row.param_schema, "source": row.source,
        "syncedAt": row.synced_at.isoformat() if row.synced_at else None,
    }
