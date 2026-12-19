"""把最新代码同步出的参数目录快照写入元数据表。

数据来源：`app/seed_data/parameter_catalog.json`（由
`scripts/sync_parameter_catalog.py` 从 backend_registry / arguments / settings 生成）。
按自然键 upsert，并软删 `removed` 中已废弃的后端参数；不触碰用户手工新增条目。

Revision ID: 0053_sync_parameter_catalog
Revises: 0052_profile_doc_and_env_text
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from alembic import context, op

revision = "0053_sync_parameter_catalog"
down_revision = "0052_profile_doc_and_env_text"
branch_labels = None
depends_on = None

SNAPSHOT = Path(__file__).resolve().parents[2] / "app" / "seed_data" / "parameter_catalog.json"

entries = sa.table(
    "meta_catalog_entry",
    sa.column("id", sa.Integer),
    sa.column("catalog_version", sa.String),
    sa.column("stage", sa.String),
    sa.column("backend", sa.String),
    sa.column("name", sa.String),
    sa.column("param_type", sa.String),
    sa.column("default_value", sa.Text),
    sa.column("choices_json", sa.JSON),
    sa.column("is_required", sa.Boolean),
    sa.column("source_priority", sa.JSON),
    sa.column("effect", sa.String),
    sa.column("exposure", sa.String),
    sa.column("impact", sa.String),
    sa.column("change_cost", sa.String),
    sa.column("risk", sa.Text),
    sa.column("source_ref", sa.String),
    sa.column("what", sa.String),
    sa.column("scope", sa.String),
    sa.column("product_baseline", sa.JSON),
    sa.column("anchor", sa.String),
    sa.column("generated_from", sa.String),
    sa.column("generated_at", sa.String),
    sa.column("updated_at", sa.DateTime(timezone=True)),
    sa.column("is_deleted", sa.Boolean),
    sa.column("deleted_at", sa.DateTime(timezone=True)),
)

console_entries = sa.table(
    "meta_catalog_console_entry",
    sa.column("id", sa.Integer),
    sa.column("catalog_version", sa.String),
    sa.column("stage", sa.String),
    sa.column("name", sa.String),
    sa.column("env_name", sa.String),
    sa.column("param_type", sa.String),
    sa.column("choices_json", sa.JSON),
    sa.column("minimum", sa.Float),
    sa.column("maximum", sa.Float),
    sa.column("is_required", sa.Boolean),
    sa.column("source_priority", sa.JSON),
    sa.column("effect", sa.String),
    sa.column("exposure", sa.String),
    sa.column("impact", sa.String),
    sa.column("change_cost", sa.String),
    sa.column("risk", sa.Text),
    sa.column("source_ref", sa.String),
    sa.column("what", sa.String),
    sa.column("updated_at", sa.DateTime(timezone=True)),
    sa.column("is_deleted", sa.Boolean),
    sa.column("deleted_at", sa.DateTime(timezone=True)),
)


def _default_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _find(bind, table, filters: list, where_active: bool = True):
    query = sa.select(table.c.id).where(*filters)
    if where_active:
        query = query.where(table.c.is_deleted.is_(False))
    return bind.execute(query).scalar()


def upgrade() -> None:
    if context.is_offline_mode():
        # Offline SQL rendering has no bound connection for the upsert queries.
        # The catalog snapshot is applied by the online migration / bootstrap path.
        return
    if not SNAPSHOT.is_file():
        return
    payload = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    bind = op.get_bind()
    now = datetime.now(UTC)
    schema = "s2s-parameter-catalog-v1"
    gen_from = str(payload.get("generated_from") or "")
    gen_at = str(payload.get("generated_at") or "")

    for item in payload.get("parameters") or []:
        filters = [
            entries.c.stage == item["stage"],
            entries.c.backend.is_(None) if item.get("backend") is None else entries.c.backend == item["backend"],
            entries.c.name == item["name"],
        ]
        values = {
            "catalog_version": schema,
            "param_type": str(item.get("type") or "string"),
            "default_value": _default_text(item.get("default")),
            "choices_json": list(item.get("choices") or []),
            "is_required": bool(item.get("required", False)),
            "source_priority": list(item.get("source_priority") or []),
            "effect": str(item.get("effect") or "startup"),
            "exposure": str(item.get("exposure") or "expert"),
            "impact": str(item.get("impact") or ""),
            "change_cost": str(item.get("change_cost") or ""),
            "risk": item.get("risk") or "",
            "source_ref": str(item.get("source_ref") or "")[:255],
            "what": str(item.get("what") or "")[:255],
            "scope": str(item.get("scope") or ""),
            "product_baseline": item.get("product_baseline"),
            "anchor": str(item.get("anchor") or "")[:255],
            "generated_from": gen_from,
            "generated_at": gen_at,
            "updated_at": now,
        }
        row_id = _find(bind, entries, filters)
        if row_id is None:
            bind.execute(
                sa.insert(entries).values(
                    **values,
                    stage=item["stage"],
                    backend=item.get("backend"),
                    name=item["name"],
                    is_deleted=False,
                )
            )
        else:
            bind.execute(sa.update(entries).where(entries.c.id == row_id).values(**values))

    for item in payload.get("console_parameters") or []:
        filters = [
            console_entries.c.stage == item["stage"],
            console_entries.c.name == item["name"],
        ]
        values = {
            "catalog_version": schema,
            "env_name": str(item.get("env") or item["name"].upper()),
            "param_type": str(item.get("type") or "string"),
            "choices_json": list(item.get("choices") or []),
            "minimum": item.get("minimum"),
            "maximum": item.get("maximum"),
            "is_required": bool(item.get("required", False)),
            "source_priority": list(item.get("source_priority") or []),
            "effect": str(item.get("effect") or "hot"),
            "exposure": str(item.get("exposure") or "basic"),
            "impact": str(item.get("impact") or ""),
            "change_cost": str(item.get("change_cost") or ""),
            "risk": item.get("risk") or "",
            "source_ref": str(item.get("source_ref") or "")[:255],
            "what": str(item.get("what") or "")[:255],
            "updated_at": now,
        }
        row_id = _find(bind, console_entries, filters)
        if row_id is None:
            bind.execute(
                sa.insert(console_entries).values(
                    **values,
                    stage=item["stage"],
                    name=item["name"],
                    is_deleted=False,
                )
            )
        else:
            bind.execute(
                sa.update(console_entries).where(console_entries.c.id == row_id).values(**values)
            )

    for item in payload.get("removed") or []:
        filters = [
            entries.c.stage == item["stage"],
            entries.c.backend.is_(None) if item.get("backend") is None else entries.c.backend == item["backend"],
            entries.c.name == item["name"],
        ]
        bind.execute(
            sa.update(entries)
            .where(*filters, entries.c.is_deleted.is_(False))
            .values(is_deleted=True, deleted_at=now, updated_at=now)
        )

    # 历史目录/种子里的旧后端别名已被规范后端名取代，统一软删避免前端重复显示。
    bind.execute(
        sa.update(entries)
        .where(
            entries.c.backend.in_(("openai_compatible", "voxcpm2")),
            entries.c.is_deleted.is_(False),
        )
        .values(is_deleted=True, deleted_at=now, updated_at=now)
    )


def downgrade() -> None:
    # 目录同步是幂等元数据 upsert；回滚不做破坏性删除。
    pass
