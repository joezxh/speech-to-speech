"""模型注册快照的读写原语：元数据来自 agent，管理字段只由 console 改。"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models.model_registry import ParamModelBackend, ParamModelCard

_META_FIELDS = {
    "name": "name", "kind": "kind", "version": "version", "provider": "provider",
    "repoId": "repo_id", "repo_id": "repo_id", "backendName": "backend_name",
    "backend_name": "backend_name", "weightFormat": "weight_format",
    "weight_format": "weight_format", "defaultLoadParams": "default_load_params",
    "default_load_params": "default_load_params", "minVramGb": "min_vram_gb",
    "min_vram_gb": "min_vram_gb", "license": "license", "status": "status", "notes": "notes",
}


def _tags(kind: str) -> list[str]:
    return {"stt": ["asr", "transcription"], "llm": ["chat", "responses"],
            "tts": ["speech"], "vad": ["vad"]}.get(kind, [])


def _card_out(row: ParamModelCard) -> dict[str, Any]:
    return {
        "modelId": row.model_id, "name": row.name, "kind": row.kind, "version": row.version,
        "provider": row.provider, "repoId": row.repo_id, "backendName": row.backend_name,
        "weightFormat": row.weight_format, "defaultLoadParams": row.default_load_params,
        "minVramGb": row.min_vram_gb, "license": row.license, "status": row.status,
        "notes": row.notes, "managedStatus": row.managed_status, "managedNotes": row.managed_notes,
        "serviceTags": row.service_tags, "source": row.source,
        "syncedAt": row.synced_at.isoformat() if row.synced_at else None,
    }


def list_cards(db: Session, *, kind: str = "", search: str = "") -> list[ParamModelCard]:
    query = select(ParamModelCard)
    if kind:
        query = query.where(ParamModelCard.kind == kind)
    if search:
        query = query.where(ParamModelCard.name.ilike(f"%{search}%"))
    return list(db.scalars(query.order_by(ParamModelCard.kind, ParamModelCard.model_id)).all())


def get_card(db: Session, model_id: str) -> ParamModelCard | None:
    return db.scalar(select(ParamModelCard).where(ParamModelCard.model_id == model_id))


def upsert_card(
    db: Session, payload: dict, *, source: str = "agent", synced_at: datetime | None = None
) -> ParamModelCard:
    model_id = str(payload.get("id") or payload.get("modelId") or "")
    row = get_card(db, model_id)
    if row is None:
        row = ParamModelCard(model_id=model_id)
        db.add(row)
    for raw_key, attr in _META_FIELDS.items():
        if raw_key in payload:
            setattr(row, attr, payload[raw_key])
    if row.backend_name and "." not in row.backend_name:
        row.backend_name = f"{row.kind}.{row.backend_name}"
    row.service_tags = _tags(row.kind)
    row.source = source
    row.synced_at = synced_at or datetime.now(UTC)
    return row


def set_managed(
    db: Session, model_id: str, *, managed_status: str | None = None, managed_notes: str | None = None
) -> ParamModelCard | None:
    row = get_card(db, model_id)
    if row is None:
        return None
    if managed_status is not None:
        row.managed_status = managed_status
    if managed_notes is not None:
        row.managed_notes = managed_notes
    return row


def card_json(row: ParamModelCard) -> dict[str, Any]:
    return _card_out(row)


def list_backends(db: Session, *, kind: str = "") -> list[ParamModelBackend]:
    query = select(ParamModelBackend)
    if kind:
        query = query.where(ParamModelBackend.kind == kind)
    return list(db.scalars(query.order_by(ParamModelBackend.backend_name)).all())


def get_backend(db: Session, backend_key: str) -> ParamModelBackend | None:
    return db.scalar(
        select(ParamModelBackend).where(ParamModelBackend.backend_name == backend_key)
    )


def upsert_backend(db: Session, payload: dict) -> ParamModelBackend:
    key = str(payload.get("backendKey") or payload.get("backend_name") or "")
    row = get_backend(db, key)
    if row is None:
        row = ParamModelBackend(backend_name=key, source="agent")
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


def backend_json(row: ParamModelBackend) -> dict[str, Any]:
    return {
        "backendKey": row.backend_name, "name": row.backend_name.split(".", 1)[-1],
        "kind": row.kind, "configPrefix": row.config_prefix, "vramMb": row.vram_mb,
        "capabilities": row.capabilities, "requiredExtra": row.required_extra,
        "paramSchema": row.param_schema, "source": row.source,
        "syncedAt": row.synced_at.isoformat() if row.synced_at else None,
    }
