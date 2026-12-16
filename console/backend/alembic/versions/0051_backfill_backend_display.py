"""回填已存在 mdl_backend 行的展示名/描述（0050 只对新插入行填充）。

Revision ID: 0051_backfill_backend_display
Revises: 0050_mdl_backend_console_fields

现有库在 0049 时已有 41 条 builtin_seed 后端行；0050 加列后这些行的
display_name/description 留空，控制台后端列表展示为「—」。本迁移从
model_cards.json + 共享 DISPLAY_META 回填，幂等（仅更新空值）。
"""

from __future__ import annotations

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import context, op
from app.seed_data.backend_display_meta import DISPLAY_META

revision = "0051_backfill_backend_display"
down_revision = "0050_mdl_backend_console_fields"
branch_labels = None
depends_on = None

SEED_DIR = Path(__file__).resolve().parents[2] / "app" / "seed_data"


def _meta_for(key: str) -> tuple[str, str] | None:
    if key in DISPLAY_META:
        return DISPLAY_META[key]
    path = SEED_DIR / "model_cards.json"
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    for item in payload.get("backends", []):
        if str(item.get("backendKey") or "") == key:
            kind = str(item.get("kind") or "")
            return (key, f"{kind.upper()} 后端 · {item.get('name', '')}".rstrip(" ·"))
    return None


def upgrade() -> None:
    if context.is_offline_mode():
        # 纯数据回填：离线 --sql 渲染时跳过（新库由 0050 一次性插入时已填好展示名）。
        return
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT backend_name FROM mdl_backend")).all()
    for (key,) in rows:
        meta = _meta_for(key)
        if not meta:
            continue
        conn.execute(
            sa.text(
                "UPDATE mdl_backend SET display_name=:display, description=:description "
                "WHERE backend_name=:key AND (display_name IS NULL OR display_name='')"
            ),
            {"display": meta[0], "description": meta[1], "key": key},
        )
    # 孤儿占位行：通用补齐可辨认文案，状态与真实种子语义一致（planned）
    conn.execute(
        sa.text(
            "UPDATE mdl_backend SET display_name=(backend_name || ' 孤儿占位'), "
            "description='模型卡引用的未实现后端（orphan_seed）', status='planned' "
            "WHERE source='orphan_seed' AND (display_name IS NULL OR display_name='')"
        )
    )


def downgrade() -> None:
    # 回填的是展示元数据，无需回滚结构；显式置空以让重跑 upgrade 可重复验证。
    conn = op.get_bind()
    conn.execute(sa.text("UPDATE mdl_backend SET display_name='', description=''"))
