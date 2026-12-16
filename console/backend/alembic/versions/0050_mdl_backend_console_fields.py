"""mdl_backend 控制台私有字段 + 41 个种子后端预置（设计 2026-12-16 §D3/D4）。

Revision ID: 0050_mdl_backend_console_fields
Revises: 0049_refresh_comments

后端行以 seed_data/model_cards.json 的 backends 段为真源（与 seed_service 一致），
param_schema 以 seed_data/param_schemas.json 为真源；补插按 backend_name 幂等。
"""

from __future__ import annotations

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import context, op
from app.models.comments import comment_statements, drop_comment_statements

revision = "0050_mdl_backend_console_fields"
down_revision = "0049_refresh_comments"
branch_labels = None
depends_on = None

SEED_DIR = Path(__file__).resolve().parents[2] / "app" / "seed_data"
DISPLAY_META = {
    "llm.transformers": ("Transformers 本地推理", "HuggingFace Transformers 进程内推理（CUDA / CPU）"),
    "llm.chat-completions": ("Chat Completions 兼容端点", "OpenAI /v1/chat/completions 协议，支持音频直入"),
    "llm.responses-api": ("OpenAI Responses API", "OpenAI 兼容 /v1/responses 远程模型"),
    "llm.zerogpu": ("ZeroGPU 远程推理", "HuggingFace ZeroGPU Spaces 托管推理"),
    "llm.mlx-lm": ("MLX-LM（Apple Silicon）", "MLX 本地推理，默认 4-bit"),
    "stt.qwen3-asr": ("Qwen3-ASR 语音识别", "通义千问 3 ASR（1.7B / 0.6B HF）"),
    "stt.firered-asr2-aed": ("FireRed ASR2 AED", "FireRed ASR v2，内置声学端点检测，fp16 峰值 2250 MiB"),
    "stt.sense-voice": ("SenseVoice 识别", "SenseVoiceSmall，含情感 / 事件标注"),
    "stt.none": ("不启用 STT", "绕过转写，音频直接进入 LLM"),
    "tts.qwen3": ("Qwen3-TTS 合成", "通义千问 3 TTS，ggml / torch 双后端，预设 + 克隆音色"),
    "tts.firered-tts3": ("FireRed TTS3 合成", "FireRed TTS v3，bf16 稳态 5863 MiB，仅离线 / 研究"),
    "tts.kokoro": ("Kokoro 轻量 TTS", "Kokoro 边缘端 TTS"),
    "tts.voxcpm": ("VoxCPM 系列", "VoxCPM2 / 1.5 / 0.5B 共用单后端"),
    "vad.silero": ("Silero VAD", "Silero 语音活动检测"),
}
CONSOLE_COLUMNS = (
    sa.Column("display_name", sa.String(128), nullable=False, server_default=""),
    sa.Column("description", sa.String(512), nullable=False, server_default=""),
    sa.Column("notes", sa.String(1024), nullable=False, server_default=""),
    sa.Column("status", sa.String(16), nullable=False, server_default="implemented"),
    sa.Column("doc_url", sa.String(512), nullable=True),
)


def _load_seed_backends() -> list[dict]:
    """种子文件缺失/坏 JSON 不阻断迁移；缺展示名时用 kind + 名字兜底。"""
    path = SEED_DIR / "model_cards.json"
    if not path.exists():
        return []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows: list[dict] = []
    for item in payload.get("backends", []):
        key = str(item.get("backendKey") or "")
        if not key:
            continue
        kind = str(item.get("kind") or "")
        display, description = DISPLAY_META.get(key, (key, f"{kind.upper()} 后端 · {item.get('name', '')}".rstrip(" ·")))
        rows.append(
            {
                "backend_key": key,
                "kind": kind,
                "config_prefix": str(item.get("configPrefix") or ""),
                "capabilities": item.get("capabilities") or {},
                "required_extra": item.get("requiredExtra"),
                "vram_mb": item.get("vramMb"),
                "display_name": display,
                "description": description,
                "status": "implemented",
                "notes": "",
                "doc_url": None,
            }
        )
    return rows


_BACKEND_ROWS = _load_seed_backends()


def _load_param_schemas() -> dict:
    path = SEED_DIR / "param_schemas.json"
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


OFFLINE_SQLITE_COLUMNS = (
    "display_name VARCHAR(128) DEFAULT '' NOT NULL",
    "description VARCHAR(512) DEFAULT '' NOT NULL",
    "notes VARCHAR(1024) DEFAULT '' NOT NULL",
    "status VARCHAR(16) DEFAULT 'implemented' NOT NULL",
    "doc_url VARCHAR(512) DEFAULT NULL",
)


def _execute_comment(statement: str) -> None:
    wrapped = (
        "DO $comments$ BEGIN "
        + statement
        + "; EXCEPTION WHEN undefined_table OR undefined_column THEN NULL; END $comments$"
    )
    op.execute(sa.text(wrapped))


def upgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        if context.is_offline_mode():
            # --sql 渲染无法反射，走内联 ALTER（同 0042 先例）。
            for definition in OFFLINE_SQLITE_COLUMNS:
                op.execute(sa.text(f"ALTER TABLE mdl_backend ADD COLUMN {definition}"))
        else:
            with op.batch_alter_table("mdl_backend") as batch_op:
                for column in CONSOLE_COLUMNS:
                    batch_op.add_column(column)
    else:
        for column in CONSOLE_COLUMNS:
            op.add_column("mdl_backend", column)

    rows_by_key = {r["backend_key"]: r for r in _BACKEND_ROWS}
    schemas = _load_param_schemas()
    existing = (
        set()
        if context.is_offline_mode()
        else {r[0] for r in op.get_bind().execute(sa.text("SELECT backend_name FROM mdl_backend"))}
    )
    to_insert = []
    for key, row in rows_by_key.items():
        if key in existing:
            continue
        to_insert.append(
            {
                "backend_name": key,
                "kind": row["kind"],
                "config_prefix": row["config_prefix"],
                "vram_mb": row["vram_mb"],
                "capabilities": json.dumps(row["capabilities"], ensure_ascii=False),
                "required_extra": row["required_extra"],
                "param_schema": json.dumps(schemas.get(key, {}), ensure_ascii=False),
                "source": "builtin_seed",
                "display_name": row["display_name"],
                "description": row["description"],
                "notes": row["notes"],
                "status": row["status"],
                "doc_url": row["doc_url"],
            }
        )
    if not to_insert:
        return
    table = sa.table(
        "mdl_backend",
        sa.column("backend_name", sa.String),
        sa.column("kind", sa.String),
        sa.column("config_prefix", sa.String),
        sa.column("vram_mb", sa.Integer),
        sa.column("capabilities", sa.String),
        sa.column("required_extra", sa.String),
        sa.column("param_schema", sa.String),
        sa.column("source", sa.String),
        sa.column("display_name", sa.String),
        sa.column("description", sa.String),
        sa.column("notes", sa.String),
        sa.column("status", sa.String),
        sa.column("doc_url", sa.String),
    )
    op.bulk_insert(table, to_insert)

    # 中文注释真源新增 5 列 COMMENT；0049 已在线执行过，这里补刷新（幂等）。
    dialect = op.get_context().dialect.name
    if dialect == "postgresql":
        for statement in comment_statements(dialect):
            _execute_comment(statement)


def downgrade() -> None:
    dialect = op.get_context().dialect.name
    if dialect == "postgresql":
        for statement in drop_comment_statements(dialect):
            _execute_comment(statement)
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("mdl_backend") as batch_op:
            for column in CONSOLE_COLUMNS:
                batch_op.drop_column(column.name)
    else:
        for column in CONSOLE_COLUMNS:
            op.drop_column("mdl_backend", column.name)
