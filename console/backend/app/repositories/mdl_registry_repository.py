"""模型注册快照的读写原语：元数据来自 agent，管理字段只由 console 改。"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from loguru import logger
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models.mdl_registry import MdlBackend, MdlCard, MdlProvider

_META_FIELDS = {
    "name": "name", "kind": "kind", "kinds": "kinds", "version": "version",
    "provider": "provider_id", "providerId": "provider_id", "provider_id": "provider_id",
    "repoId": "repo_id", "repo_id": "repo_id", "backendName": "backend_name",
    "backend_name": "backend_name", "weightFormat": "weight_format",
    "weight_format": "weight_format", "defaultLoadParams": "default_load_params",
    "default_load_params": "default_load_params", "minVramGb": "min_vram_gb",
    "min_vram_gb": "min_vram_gb", "license": "license", "status": "status", "notes": "notes",
    "modelNames": "model_names", "model_names": "model_names",
    "modelFileNames": "model_file_names", "model_file_names": "model_file_names",
    "deployment": "deployment",
}


def _tags(kind: str) -> list[str]:
    return {"stt": ["asr", "transcription"], "llm": ["chat", "responses"],
            "tts": ["speech"], "vad": ["vad"]}.get(kind, [])


def _fetch_provider_map(db: Session, provider_ids: list[str]) -> dict[str, MdlProvider]:
    if not provider_ids:
        return {}
    rows = db.execute(
        select(MdlProvider).where(MdlProvider.provider_id.in_(provider_ids))
    ).scalars().all()
    return {p.provider_id: p for p in rows}


def _card_out(row: MdlCard, *, provider_map: dict[str, MdlProvider] | None = None) -> dict[str, Any]:
    prov_name = None
    prov_type = None
    if row.provider_id:
        provider = None
        if provider_map is not None:
            provider = provider_map.get(row.provider_id)
        if provider is None:
            provider = None
        if provider is not None:
            prov_name = provider.name
            prov_type = provider.type
        else:
            prov_name = row.provider_id
    return {
        "modelId": row.model_id, "name": row.name, "kind": row.kind,
        "kinds": row.kinds or ([row.kind] if row.kind else []), "version": row.version,
        "providerId": row.provider_id,
        "providerName": prov_name,
        "providerType": prov_type,
        "provider": row.provider_id,
        "repoId": row.repo_id, "backendName": row.backend_name,
        "weightFormat": row.weight_format, "defaultLoadParams": row.default_load_params,
        "minVramGb": row.min_vram_gb, "license": row.license, "status": row.status,
        "notes": row.notes, "modelNames": row.model_names,
        "modelFileNames": row.model_file_names, "deployment": row.deployment,
        "managedStatus": row.managed_status, "managedNotes": row.managed_notes,
        "serviceTags": row.service_tags, "source": row.source,
        "syncedAt": row.synced_at.isoformat() if row.synced_at else None,
    }


def list_cards(db: Session, *, kind: str = "", search: str = "",
               provider_id: str = "") -> list[MdlCard]:
    query = select(MdlCard)
    if kind:
        query = query.where(MdlCard.kind == kind)
    if search:
        query = query.where(MdlCard.name.ilike(f"%{search}%"))
    if provider_id:
        query = query.where(MdlCard.provider_id == provider_id)
    return list(db.scalars(query.order_by(MdlCard.kind, MdlCard.model_id)).all())


def get_card(db: Session, model_id: str) -> MdlCard | None:
    return db.scalar(select(MdlCard).where(MdlCard.model_id == model_id))


def create_card(db: Session, payload: dict) -> MdlCard:
    """控制台手动创建：先校验 model_id 不重复，再以 source=console_manual 落库。"""
    model_id = str(payload.get("modelId") or payload.get("model_id") or "")
    if not model_id:
        raise ValueError("modelId is required")
    existing = get_card(db, model_id)
    if existing is not None:
        raise ValueError(f"model {model_id} already exists")
    row = upsert_card(db, payload, source="console_manual")
    return row


def upsert_card(
    db: Session, payload: dict, *, source: str = "agent", synced_at: datetime | None = None,
    default_provider_id: str | None = None,
) -> MdlCard:
    model_id = str(payload.get("id") or payload.get("modelId") or "")
    row = get_card(db, model_id)
    if row is None:
        row = MdlCard(model_id=model_id, provider_id=default_provider_id)
        db.add(row)
    for raw_key, attr in _META_FIELDS.items():
        if raw_key in payload:
            setattr(row, attr, payload[raw_key])
    if row.provider_id is None and default_provider_id is not None:
        row.provider_id = default_provider_id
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


def card_json(row: MdlCard, *, provider_map: dict[str, MdlProvider] | None = None) -> dict[str, Any]:
    return _card_out(row, provider_map=provider_map)


def cards_json(rows: list[MdlCard], db: Session) -> list[dict[str, Any]]:
    provider_ids = [r.provider_id for r in rows if r.provider_id]
    provider_map = _fetch_provider_map(db, provider_ids)
    return [_card_out(r, provider_map=provider_map) for r in rows]


def get_mdl_backend(db: Session, backend_key: str) -> MdlBackend | None:
    return db.scalar(
        select(MdlBackend).where(MdlBackend.backend_name == backend_key)
    )


SYNC_FIELDS = {"kind", "config_prefix", "vram_mb", "capabilities", "required_extra", "param_schema"}
_BACKEND_FIELDS = {
    "kind": "kind", "configPrefix": "config_prefix", "vramMb": "vram_mb",
    "capabilities": "capabilities", "requiredExtra": "required_extra",
    "paramSchema": "param_schema", "displayName": "display_name",
    "description": "description", "notes": "notes", "status": "status", "docUrl": "doc_url",
}


def list_backends(db: Session, *, kind: str = "") -> list[MdlBackend]:
    query = select(MdlBackend)
    if kind:
        query = query.where(MdlBackend.kind == kind)
    return list(db.scalars(query.order_by(MdlBackend.backend_name)).all())


def count_cards_using_backend(db: Session, backend_name: str) -> int:
    return int(
        db.scalar(select(func.count()).select_from(MdlCard).where(MdlCard.backend_name == backend_name)) or 0
    )


def create_backend(db: Session, payload: dict) -> MdlBackend:
    """控制台新建：source=user，重复名拒绝，未带前缀按 kind 补齐。"""
    raw_key = str(payload.get("backendName") or payload.get("backend_name") or "").strip()
    if not raw_key:
        raise ValueError("backendName is required")
    kind = str(payload.get("kind") or "")
    key = raw_key if "." in raw_key else f"{kind}.{raw_key}" if kind else raw_key
    if get_mdl_backend(db, key) is not None:
        raise ValueError("duplicate")
    row = MdlBackend(backend_name=key, source="user")
    db.add(row)
    for raw_key_, attr in _BACKEND_FIELDS.items():
        if raw_key_ in payload:
            setattr(row, attr, payload[raw_key_])
    return row


def update_backend(db: Session, backend_name: str, changes: dict) -> MdlBackend | None:
    """控制台编辑：同步字段只有 user 行可写；backend_name 一律不可改名。"""
    row = get_mdl_backend(db, backend_name)
    if row is None:
        return None
    if row.source != "user" and any(_BACKEND_FIELDS.get(k) in SYNC_FIELDS for k in changes if k in _BACKEND_FIELDS):
        raise ValueError("readonly_fields")
    for raw_key, attr in _BACKEND_FIELDS.items():
        if raw_key in changes and (row.source == "user" or attr not in SYNC_FIELDS):
            setattr(row, attr, changes[raw_key])
    return row


def delete_backend(db: Session, backend_name: str) -> bool:
    """被卡片引用的后端一律拒删（FK SET NULL 在 NOT NULL 列上会失败）。"""
    row = get_mdl_backend(db, backend_name)
    if row is None:
        return False
    if count_cards_using_backend(db, backend_name):
        raise ValueError("in_use")
    db.delete(row)
    return True


def upsert_backend(db: Session, payload: dict) -> MdlBackend:
    key = str(payload.get("backendKey") or payload.get("backend_name") or "")
    row = get_mdl_backend(db, key)
    if row is None:
        row = MdlBackend(backend_name=key, source="agent")
        db.add(row)
    elif row.source == "user":
        # 控制台手动登记的后端由用户维护；同步既不能覆盖元数据，也不能刷新 synced_at。
        logger.warning("skip agent upsert for user-owned backend {}", key)
        return row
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
        "displayName": row.display_name, "description": row.description,
        "notes": row.notes, "status": row.status, "docUrl": row.doc_url,
    }