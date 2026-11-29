"""三类启动种子：模型卡片、后端参数 schema、配置模板。

只在目标表为空时写入；重复 id / 未知加载参数只告警并跳过坏行，绝不阻断启动。
agent 同步后 upsert 快照会覆盖元数据，但保留 managed_* 管理字段。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from loguru import logger
from sqlalchemy.orm import Session

from app.models.model_registry import ParamModelBackend, ParamModelCard
from app.models.template import ParamTemplate
from app.repositories.audit_repository import AuditRepository

DEFAULT_SEED_DIR = Path(__file__).resolve().parents[1] / "seed_data"
SOURCE = "builtin_seed"

_SERVICE_TAGS = {
    "stt": ["asr", "transcription"],
    "llm": ["chat", "responses"],
    "tts": ["speech"],
    "vad": ["vad"],
}


def _load(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        logger.warning("seed {} unreadable: {}", path.name, exc)
        return {}
    return payload if isinstance(payload, dict) else {}


def _service_tags(kind: str, capabilities: dict[str, Any]) -> list[str]:
    tags = list(_SERVICE_TAGS.get(kind, []))
    if capabilities.get("supports_llm_proxy"):
        tags.append("llm_proxy")
    if capabilities.get("supports_audio_input"):
        tags.append("audio_input")
    return tags


def apply_seeds(db: Session, seed_dir: Path) -> dict[str, Any]:
    """幂等播种，返回插入计数与告警列表。"""
    alerts: list[str] = []
    cards_payload = _load(Path(seed_dir) / "model_cards.json")
    schemas_payload = _load(Path(seed_dir) / "param_schemas.json")
    templates_payload = _load(Path(seed_dir) / "config_templates.json")
    if not any((cards_payload, schemas_payload, templates_payload)):
        alerts.append("seed_files_missing")

    counts = {"cards": 0, "backends": 0, "templates": 0}

    if not db.query(ParamModelBackend).count():
        seen: set[str] = set()
        for raw in cards_payload.get("backends", []):
            key = str(raw.get("backendKey") or "")
            if not key or key in seen:
                alerts.append(f"duplicate_backend:{key}")
                continue
            seen.add(key)
            db.add(
                ParamModelBackend(
                    backend_name=key,
                    kind=str(raw.get("kind") or ""),
                    config_prefix=str(raw.get("configPrefix") or ""),
                    vram_mb=raw.get("vramMb"),
                    capabilities=dict(raw.get("capabilities") or {}),
                    required_extra=raw.get("requiredExtra"),
                    param_schema=dict(schemas_payload.get(key) or raw.get("paramSchema") or {}),
                    source=SOURCE,
                    synced_at=None,
                )
            )
            counts["backends"] += 1
    else:
        alerts.append("model_backend:skipped_nonempty")

    if not db.query(ParamModelCard).count():
        schemas = {
            str(item.get("backendKey") or ""): {
                str(key).rsplit(".", 1)[-1] for key in (item.get("paramSchema") or {})
            }
            for item in cards_payload.get("backends", [])
        }
        seen_ids: set[str] = set()
        for raw in cards_payload.get("cards", []):
            model_id = str(raw.get("id") or "")
            if not model_id or model_id in seen_ids:
                alerts.append(f"duplicate_card:{model_id}")
                continue
            seen_ids.add(model_id)
            raw_backend = str(raw.get("backendName") or "")
            backend_name = raw_backend
            if raw_backend and "." not in raw_backend:
                backend_name = f"{raw.get('kind') or ''}.{raw_backend}"
            unknown = sorted(set(raw.get("defaultLoadParams") or {}) - schemas.get(backend_name, set()))
            if unknown:
                alerts.append(f"unknown_load_param:{model_id}:{','.join(unknown)}")
            db.add(
                ParamModelCard(
                    model_id=model_id,
                    name=str(raw.get("name") or ""),
                    kind=str(raw.get("kind") or ""),
                    version=str(raw.get("version") or ""),
                    provider=str(raw.get("provider") or ""),
                    repo_id=raw.get("repoId"),
                    backend_name=backend_name,
                    weight_format=str(raw.get("weightFormat") or ""),
                    default_load_params=dict(raw.get("defaultLoadParams") or {}),
                    min_vram_gb=raw.get("minVramGb"),
                    license=raw.get("license"),
                    status=str(raw.get("status") or "available"),
                    notes=str(raw.get("notes") or ""),
                    service_tags=_service_tags(
                        str(raw.get("kind") or ""),
                        next(
                            (
                                dict(item.get("capabilities") or {})
                                for item in cards_payload.get("backends", [])
                                if str(item.get("backendKey")) == backend_name
                            ),
                            {},
                        ),
                    ),
                    source=SOURCE,
                    synced_at=None,
                )
            )
            counts["cards"] += 1
    else:
        alerts.append("model_card:skipped_nonempty")

    if not db.query(ParamTemplate).count():
        for raw in templates_payload.get("templates", []):
            name = str(raw.get("name") or "")
            if not name:
                alerts.append("template:missing_name")
                continue
            db.add(
                ParamTemplate(
                    name=name,
                    effect=str(raw.get("effect") or "runtime"),
                    platform=str(raw.get("platform") or "gpu"),
                    status=str(raw.get("status") or "draft"),
                    scene=str(raw.get("scene") or ""),
                    min_vram_gb=raw.get("minVramGb"),
                    fields_json=list(raw.get("fields") or []),
                    description=str(raw.get("description") or ""),
                    created_by=SOURCE,
                    updated_by=SOURCE,
                )
            )
            counts["templates"] += 1
    else:
        alerts.append("param_template:skipped_nonempty")

    AuditRepository(db).record(
        actor=SOURCE,
        role="",
        action="seed.apply",
        profile="model_registry",
        fields=["cards", "backends", "templates"],
        result="warn" if alerts else "ok",
        error_code=",".join(alerts[:5]) if alerts else None,
    )
    for alert in alerts:
        logger.warning("model registry seed: {}", alert)
    return {**counts, "alerts": alerts}
