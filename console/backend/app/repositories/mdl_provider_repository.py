"""Provider CRUD 仓库层。"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.mdl_registry import MdlProvider


def _now() -> datetime:
    return datetime.now(timezone.utc)


def list_providers(session: Session) -> list[MdlProvider]:
    from sqlalchemy import case
    return list(session.execute(select(MdlProvider).order_by(
        case((MdlProvider.provider_id == "self", 0), else_=1).asc(),
        MdlProvider.type.asc(),
        MdlProvider.provider_id.asc(),
    )).scalars().all())


def get_provider(session: Session, provider_id: str) -> MdlProvider | None:
    return session.execute(select(MdlProvider).where(MdlProvider.provider_id == provider_id)).scalar_one_or_none()


def create_provider(session: Session, *, provider_id: str, name: str, type: str,
                    apikey: str | None = None, baseurl: str | None = None,
                    timeout_sec: float | None = None, retry_policy: dict | None = None,
                    extra_config: dict | None = None, notes: str = "",
                    source: str = "user") -> MdlProvider:
    existing = get_provider(session, provider_id)
    if existing is not None:
        raise ValueError(f"provider_id '{provider_id}' already exists")
    now = _now()
    provider = MdlProvider(
        provider_id=provider_id,
        name=name or provider_id,
        type=type,
        apikey=apikey,
        baseurl=baseurl,
        timeout_sec=timeout_sec,
        retry_policy=retry_policy or {},
        extra_config=extra_config or {},
        notes=notes,
        source=source,
        created_at=now,
        updated_at=now,
    )
    session.add(provider)
    session.flush()
    return provider


def upsert_provider(session: Session, *, provider_id: str, **fields) -> tuple[MdlProvider, bool]:
    existing = get_provider(session, provider_id)
    if existing is None:
        provider = create_provider(session, provider_id=provider_id, **fields)
        return provider, True

    updatable = ("name", "type", "apikey", "baseurl", "timeout_sec", "retry_policy", "extra_config", "notes")
    for key in updatable:
        if key in fields and fields[key] is not None:
            setattr(existing, key, fields[key])
    existing.updated_at = _now()
    session.flush()
    return existing, False


def update_provider(session: Session, provider_id: str, **fields) -> MdlProvider | None:
    provider = get_provider(session, provider_id)
    if provider is None:
        return None
    updatable = ("name", "type", "apikey", "baseurl", "timeout_sec", "retry_policy", "extra_config", "notes")
    changed = False
    for key in updatable:
        if key in fields and fields[key] is not None:
            val = fields[key]
            if getattr(provider, key) != val:
                setattr(provider, key, val)
                changed = True
    if changed:
        provider.updated_at = _now()
        session.flush()
    return provider


def delete_provider(session: Session, provider_id: str) -> bool:
    provider = get_provider(session, provider_id)
    if provider is None:
        return False
    if provider_id == "self":
        raise ValueError("'self' provider is built-in and cannot be deleted")
    session.delete(provider)
    session.flush()
    return True


def ensure_self_provider(session: Session) -> MdlProvider:
    existing = get_provider(session, "self")
    if existing is not None:
        needs_update = (
            not existing.name
            or existing.name == "Local Self-Hosted"
        )
        if needs_update:
            existing.name = "Local Self-Hosted"
            existing.type = "self"
            existing.source = existing.source or "builtin_seed"
            existing.updated_at = _now()
            session.flush()
        return existing

    provider = MdlProvider(
        provider_id="self",
        name="Local Self-Hosted",
        type="self",
        apikey=None,
        baseurl=None,
        timeout_sec=None,
        retry_policy={},
        extra_config={},
        notes="本地部署模型，无需第三方凭证",
        source="builtin_seed",
        created_at=_now(),
        updated_at=_now(),
    )
    session.add(provider)
    session.flush()
    return provider


def mask_apikey(apikey: str | None) -> str | None:
    if apikey is None:
        return None
    apikey = apikey.strip()
    if not apikey:
        return None
    if len(apikey) <= 8:
        return "******"
    return apikey[:4] + "****" + apikey[-4:]