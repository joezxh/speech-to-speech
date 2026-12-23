"""参数名通用化：重播种目录快照 + 改写机器配置旧键（docs/scene/param-rename-map.md）。

数据来源：
- ``app/seed_data/parameter_catalog.json``（由 console/backend/scripts/
  sync_parameter_catalog.py 从通用化后的 backend_registry dataclass 反射生成）；
- 引擎字段级改名映射（与 scripts/rename_params.py 的 RENAME_MAP 一致）。

变更要点：

- ``meta_catalog_entry``：按自然键 upsert 新展示名条目（stt.model_name 等），
  软删 ``removed`` 段的旧字段名条目（sense_voice_stt_model_name 等）；
  ``meta_catalog_console_entry`` 不受影响（无引擎字段）。
- ``cfg_machine_value`` / ``cfg_machine_draft``：``param_key`` 从旧目录键
  ``<stage>.<旧字段名>`` 改写为新展示键 ``<stage>.<展示名>``。同机同新键的多行
  合并保留最新一条（唯一约束 uq_param_machine_*_key）。
- ``cfg_agent_config_version.yaml_text`` 为历史下发快照，保留原文不迁移。

Revision ID: 0061_param_key_generalization
Revises: 0060_registry_alignment
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from alembic import context, op

revision = "0061_param_key_generalization"
down_revision = "0060_registry_alignment"
branch_labels = None
depends_on = None

SNAPSHOT = Path(__file__).resolve().parents[2] / "app" / "seed_data" / "parameter_catalog.json"

# 引擎字段级改名映射（与 scripts/rename_params.py 的 RENAME_MAP 同步维护）。
FIELD_RENAME: dict[str, str] = {
    "sense_voice_stt_model_name": "stt_model_name",
    "sense_voice_stt_device": "stt_device",
    "sense_voice_stt_language": "stt_language",
    "qwen3_asr_model_name": "stt_model_name",
    "qwen3_asr_device": "stt_device",
    "qwen3_asr_language": "stt_language",
    "parakeet_tdt_model_name": "stt_model_name",
    "parakeet_tdt_device": "stt_device",
    "parakeet_tdt_language": "stt_language",
    "parakeet_unified_model_name": "stt_model_name",
    "parakeet_unified_device": "stt_device",
    "parakeet_unified_language": "stt_language",
    "nemotron_streaming_model_name": "stt_model_name",
    "nemotron_streaming_device": "stt_device",
    "nemotron_streaming_language": "stt_language",
    "orukeet_model_name": "stt_model_name",
    "orukeet_device": "stt_device",
    "orukeet_language": "stt_language",
    "paraformer_stt_model_name": "stt_model_name",
    "paraformer_stt_device": "stt_device",
    "firered_asr2_aed_model_name": "stt_model_name",
    "firered_asr2_aed_device": "stt_device",
    "firered_asr2_aed_language": "stt_language",
    "faster_whisper_stt_model_name": "stt_model_name",
    "faster_whisper_stt_device": "stt_device",
    "mlx_audio_whisper_model_name": "stt_model_name",
    "openai_stt_base_url": "stt_base_url",
    "openai_stt_api_key": "stt_api_key",
    "openai_stt_model": "stt_model_name",
    "openai_stt_language": "stt_language",
    "openai_realtime_stt_base_url": "stt_base_url",
    "openai_realtime_stt_api_key": "stt_api_key",
    "openai_realtime_stt_model": "stt_model_name",
    "openai_realtime_stt_language": "stt_language",
    "vllm_realtime_stt_base_url": "stt_base_url",
    "vllm_realtime_stt_api_key": "stt_api_key",
    "vllm_realtime_stt_model": "stt_model_name",
    "dashscope_stt_model_name": "stt_model_name",
    "dashscope_stt_language": "stt_language",
    "dashscope_stt_api_key": "stt_api_key",
    "dashscope_stt_base_url": "stt_base_url",
    "zerogpu_stt_model_name": "stt_model_name",
    "qwen3_tts_model_name": "tts_model_name",
    "qwen3_tts_device": "tts_device",
    "qwen3_tts_language": "tts_language",
    "firered_tts3_model_name": "tts_model_name",
    "firered_tts3_device": "tts_device",
    "firered_tts3_language": "tts_language",
    "kokoro_model_name": "tts_model_name",
    "kokoro_device": "tts_device",
    "kitten_model_name": "tts_model_name",
    "kitten_device": "tts_device",
    "cosyvoice_tts_model_name": "tts_model_name",
    "cosyvoice_tts_device": "tts_device",
    "facebook_mms_model_name": "tts_model_name",
    "facebook_mms_device": "tts_device",
    "omnivoice_model_name": "tts_model_name",
    "omnivoice_device": "tts_device",
    "omnivoice_language": "tts_language",
    "phonon_tts_model_name": "tts_model_name",
    "pocket_tts_model_name": "tts_model_name",
    "pocket_tts_device": "tts_device",
    "openai_tts_base_url": "tts_base_url",
    "openai_tts_api_key": "tts_api_key",
    "openai_tts_model": "tts_model_name",
    "openai_tts_language": "tts_language",
    "dashscope_tts_model": "tts_model_name",
    "dashscope_tts_api_key": "tts_api_key",
    "dashscope_tts_base_url": "tts_base_url",
    "minimax_tts_model": "tts_model_name",
    "minimax_tts_api_key": "tts_api_key",
    "minimax_tts_base_url": "tts_base_url",
    "drama3_model": "tts_model_name",
    "drama3_base_url": "tts_base_url",
    "irodori_model_name": "tts_model_name",
    "irodori_device": "tts_device",
    "zerogpu_tts_model_name": "tts_model_name",
    "zerogpu_tts_language": "tts_language",
    "chat_tts_device": "tts_device",
    "responses_api_api_key": "api_key",
    "responses_api_base_url": "base_url",
    "responses_api_stream": "stream",
    "responses_api_reasoning_effort": "reasoning_effort",
    "responses_api_disable_thinking": "disable_thinking",
    "responses_api_request_timeout_s": "request_timeout_s",
    "dashscope_llm_model_name": "model_name",
    "dashscope_llm_api_key": "api_key",
    "dashscope_llm_base_url": "base_url",
    "dashscope_llm_stream": "stream",
    "dashscope_llm_request_timeout_s": "request_timeout_s",
    "anthropic_llm_model_name": "model_name",
    "anthropic_llm_api_key": "api_key",
    "anthropic_llm_stream": "stream",
    "anthropic_llm_request_timeout_s": "request_timeout_s",
    "audio_llm_model_name": "model_name",
    "audio_llm_base_url": "base_url",
    "audio_llm_stream": "stream",
    "moshi_llm_model_name": "model_name",
    "moshi_llm_device": "llm_device"
}

# STT/TTS 共享字段的展示名 = 新字段名去掉 stage 前缀（与 layout_service.
# DISPLAY_NAME_FIELDS 一致）；LLM 共享字段是裸名，无需去前缀。
_STAGE_PREFIX = {"stt": "stt_", "tts": "tts_"}


def _new_param_key(param_key: str) -> str | None:
    stage, _, field = param_key.partition(".")
    new_field = FIELD_RENAME.get(field)
    if new_field is None:
        return None
    prefix = _STAGE_PREFIX.get(stage)
    display = new_field[len(prefix):] if prefix and new_field.startswith(prefix) else new_field
    return f"{stage}.{display}"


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


def _default_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _upsert_catalog(bind) -> None:
    if not SNAPSHOT.is_file():
        return
    payload = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    now = datetime.now(UTC)
    schema = "s2s-parameter-catalog-v1"
    gen_from = str(payload.get("generated_from") or "")
    gen_at = str(payload.get("generated_at") or "")

    for item in payload.get("parameters") or []:
        backend = item.get("backend")
        filters = [
            entries.c.stage == item["stage"],
            entries.c.backend.is_(None) if backend is None else entries.c.backend == backend,
            entries.c.name == item["name"],
        ]
        row_id = bind.execute(sa.select(entries.c.id).where(*filters, entries.c.is_deleted.is_(False))).scalar()
        values = {
            "catalog_version": schema,
            "stage": item["stage"],
            "backend": backend,
            "name": item["name"],
            "param_type": item["type"],
            "default_value": _default_text(item.get("default")),
            "choices_json": list(item.get("choices") or []),
            "is_required": bool(item.get("required", False)),
            "source_priority": list(item.get("source_priority") or []),
            "effect": item.get("effect") or "startup",
            "exposure": item.get("exposure") or "expert",
            "impact": item.get("impact") or "",
            "change_cost": item.get("change_cost") or "",
            "risk": item.get("risk") or "",
            "source_ref": item.get("source_ref") or "",
            "what": item.get("what") or "",
            "scope": item.get("scope") or "",
            "product_baseline": item.get("product_baseline"),
            "anchor": item.get("anchor") or "",
            "generated_from": gen_from,
            "generated_at": gen_at,
            "updated_at": now,
            "is_deleted": False,
        }
        if row_id is None:
            bind.execute(entries.insert().values(**values))
        else:
            bind.execute(entries.update().where(entries.c.id == row_id).values(**values))

    for item in payload.get("removed") or []:
        backend = item.get("backend")
        filters = [
            entries.c.stage == item["stage"],
            entries.c.backend.is_(None) if backend is None else entries.c.backend == backend,
            entries.c.name == item["name"],
        ]
        row_id = bind.execute(sa.select(entries.c.id).where(*filters, entries.c.is_deleted.is_(False))).scalar()
        if row_id is not None:
            bind.execute(
                entries.update().where(entries.c.id == row_id).values(is_deleted=True, deleted_at=now)
            )


def _rewrite_machine_keys(bind, table, value_column: str, order_column: str) -> None:
    rows = bind.execute(
        sa.select(table.c.id, table.c.machine_id, table.c.param_key, table.c[value_column], table.c[order_column])
    ).fetchall()
    by_target: dict[tuple[str, str], list[tuple[Any, str, Any]]] = {}
    for row_id, machine_id, param_key, value, order_key in rows:
        new_key = _new_param_key(param_key)
        if new_key is None or new_key == param_key:
            continue
        by_target.setdefault((machine_id, new_key), []).append((row_id, param_key, order_key))
    for (machine_id, new_key), hits in by_target.items():
        # 唯一约束下可能已有同新键的行（例如未改名的共存行）。
        existing = bind.execute(
            sa.select(table.c.id).where(table.c.machine_id == machine_id, table.c.param_key == new_key)
        ).scalar()
        if existing is not None:
            # 已有新键行：丢弃旧键行（值以现有新键行为准），避免唯一冲突。
            bind.execute(table.delete().where(table.c.id.in_([h[0] for h in hits])))
            continue
        keeper = max(hits, key=lambda h: str(h[2]))
        keep_id = keeper[0]
        bind.execute(table.update().where(table.c.id == keep_id).values(param_key=new_key))
        stale = [h[0] for h in hits if h[0] != keep_id]
        if stale:
            bind.execute(table.delete().where(table.c.id.in_(stale)))


def upgrade() -> None:
    if context.is_offline_mode():
        # 数据改写依赖 seed 快照与在线连接；离线 --sql 面向全新迁移链（空表）。
        return
    bind = op.get_bind()
    _upsert_catalog(bind)
    machine_value = sa.table(
        "cfg_machine_value",
        sa.column("id", sa.Integer),
        sa.column("machine_id", sa.String),
        sa.column("param_key", sa.String),
        sa.column("actual_value", sa.String),
        sa.column("observed_at", sa.DateTime(timezone=True)),
    )
    machine_draft = sa.table(
        "cfg_machine_draft",
        sa.column("id", sa.Integer),
        sa.column("machine_id", sa.String),
        sa.column("param_key", sa.String),
        sa.column("value", sa.String),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    _rewrite_machine_keys(bind, machine_value, "actual_value", "observed_at")
    _rewrite_machine_keys(bind, machine_draft, "value", "updated_at")


def downgrade() -> None:
    # 目录与机器键均不回退：旧字段名条目已废弃，历史快照保留原文可审计。
    pass
