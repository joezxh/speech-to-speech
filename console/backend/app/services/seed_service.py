"""三类启动种子：模型卡片、后端参数 schema、配置模板。

只在目标表为空时写入；重复 id / 未知加载参数只告警并跳过坏行，绝不阻断启动。
agent 同步后 upsert 快照会覆盖元数据，但保留 managed_* 管理字段。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.mdl_registry import MdlBackend, MdlCard, MdlProvider
from app.models.cfg_template import CfgTemplate
from app.models.bas_machine import BasMachine
from app.models.mdl_service import MdlDeployment, MdlService
from app.models.pipe_binding import PipePipelineModel, PipePipelineService
from app.models.pipe_draft import PipeDraft
from app.models.pipe_pipeline import PipePipeline
from app.repositories import mdl_provider_repository as provider_repo
from app.repositories.ops_audit_repository import OpsAuditRepository
from app.services import pipe_binding_service

DEFAULT_SEED_DIR = Path(__file__).resolve().parents[1] / "seed_data"
SOURCE = "builtin_seed"

# 种子卡元数据字段（camelCase JSON key -> ORM attr）；managed_* / source /
# synced_at / created_at 不在此列，永不由种子覆盖。
def _resolve_provider_id(raw: dict, db) -> str:
    explicit = raw.get("providerId") or raw.get("provider_id")
    if explicit:
        provider_repo.ensure_self_provider(db)
        existing = provider_repo.get_provider(db, str(explicit))
        if existing is not None:
            return existing.provider_id
    return "self"


_CARD_META_FIELDS = {
    "name": "name", "kind": "kind", "kinds": "kinds", "version": "version",
    "provider": "provider_id", "providerId": "provider_id",
    "repoId": "repo_id", "backendName": "backend_name", "weightFormat": "weight_format",
    "defaultLoadParams": "default_load_params", "minVramGb": "min_vram_gb",
    "license": "license", "status": "status", "notes": "notes",
    "modelNames": "model_names", "deployment": "deployment",
}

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
    services_payload = _load(Path(seed_dir) / "services.json")
    draft_payload = _load(Path(seed_dir) / "pipeline_draft.json")
    pipe_templates_payload = _load(Path(seed_dir) / "pipeline_templates.json")
    if not any(
        (cards_payload, schemas_payload, templates_payload, services_payload, draft_payload, pipe_templates_payload)
    ):
        alerts.append("seed_files_missing")

    counts = {
        "providers": 0, "cards": 0, "backends": 0, "templates": 0, "services": 0,
        "deployments": 0, "drafts": 0, "pipelineTemplates": 0,
    }

    provider_repo.ensure_self_provider(db)
    counts["providers"] = 1

    if not db.query(MdlBackend).count():
        seen: set[str] = set()
        for raw in cards_payload.get("backends", []):
            key = str(raw.get("backendKey") or "")
            if not key or key in seen:
                alerts.append(f"duplicate_backend:{key}")
                continue
            seen.add(key)
            db.add(
                MdlBackend(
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

    if not db.query(MdlCard).count():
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
                MdlCard(
                    model_id=model_id,
                    name=str(raw.get("name") or ""),
                    kind=str(raw.get("kind") or ""),
                    version=str(raw.get("version") or ""),
                    provider_id=_resolve_provider_id(raw, db),
                    repo_id=raw.get("repoId"),
                    backend_name=backend_name,
                    weight_format=str(raw.get("weightFormat") or ""),
                    default_load_params=dict(raw.get("defaultLoadParams") or {}),
                    min_vram_gb=raw.get("minVramGb"),
                    license=raw.get("license"),
                    status=str(raw.get("status") or "available"),
                    notes=str(raw.get("notes") or ""),
                    model_names=str(raw.get("modelNames") or ""),
                    deployment=str(raw.get("deployment") or "local"),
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

    if not db.query(CfgTemplate).count():
        for raw in templates_payload.get("templates", []):
            name = str(raw.get("name") or "")
            if not name:
                alerts.append("template:missing_name")
                continue
            db.add(
                CfgTemplate(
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

    # 服务注册与部署种子：组件（后端）+ 端点（HTTP/WS）全量覆盖。
    # FK 安全：machine / model_card / service 不存在时告警跳过坏行，绝不自动造父行。
    if services_payload:
        machine_id = str(services_payload.get("machineId") or "")
        known_machine = bool(machine_id) and db.query(BasMachine).filter_by(machine_id=machine_id).first() is not None
        known_cards = {row.model_id for row in db.query(MdlCard).all()}
        if not db.query(MdlService).count():
            if not known_machine:
                alerts.append(f"service:unknown_machine:{machine_id}")
            else:
                seen_ids: set[str] = set()
                raw_services = list(services_payload.get("components") or []) + list(
                    services_payload.get("endpoints") or []
                )
                for raw in raw_services:
                    service_id = str(raw.get("serviceId") or "")
                    if not service_id or service_id in seen_ids:
                        alerts.append(f"service:duplicate_or_missing_id:{service_id}")
                        continue
                    seen_ids.add(service_id)
                    card_id = raw.get("modelCardId") or None
                    if card_id and card_id not in known_cards:
                        alerts.append(f"service:unknown_card:{card_id}")
                        card_id = None
                    db.add(
                        MdlService(
                            service_id=service_id,
                            machine_id=machine_id,
                            kind=str(raw.get("kind") or "pipeline"),
                            engine=str(raw.get("engine") or ""),
                            port=raw.get("port"),
                            endpoint=str(raw.get("endpoint") or ""),
                            state=str(raw.get("state") or "registered"),
                            reg_info=dict(raw.get("regInfo") or {}),
                            model_card_id=card_id,
                        )
                    )
                    counts["services"] += 1
        else:
            alerts.append("mdl_service:skipped_nonempty")

        if not db.query(MdlDeployment).count():
            # Flush newly added services so the FK check below sees them.
            db.flush()
            existing_services = {row.service_id for row in db.query(MdlService).all()}
            for raw in services_payload.get("deployments") or []:
                service_id = str(raw.get("serviceId") or "")
                card_id = str(raw.get("modelCardId") or "")
                if service_id not in existing_services:
                    alerts.append(f"deployment:unknown_service:{service_id}")
                    continue
                if card_id not in known_cards:
                    alerts.append(f"deployment:unknown_card:{card_id}")
                    continue
                db.add(
                    MdlDeployment(
                        machine_id=machine_id,
                        model_card_id=card_id,
                        service_id=service_id,
                        startup_params=dict(raw.get("startupParams") or {}),
                    )
                )
                counts["deployments"] += 1
        else:
            alerts.append("mdl_deployment:skipped_nonempty")

    # 本地 pipeline 草稿种子：document 已是合规 v2（含 nodes），lift 为 no-op；
    # 对历史手写 v1 种子仍调用引擎 lift，保持与 console 编辑器同源。
    if draft_payload:
        if not db.query(PipeDraft).count():
            for raw in draft_payload.get("profiles") or []:
                profile = str(raw.get("profile") or "")
                document = dict(raw.get("document") or {})
                if not profile or not document:
                    alerts.append("draft:missing_profile_or_document")
                    continue
                try:
                    from speech_to_speech.pipeline.spec.lift_v1 import lift_v1_to_v2

                    lifted, _changes = lift_v1_to_v2(document)
                except Exception as exc:  # noqa: BLE001 - lift 不可用时直接用原文档
                    logger.warning("pipeline draft lift unavailable: {}", exc)
                    lifted = document
                if int(lifted.get("schema_version", 1)) < 2:
                    lifted["schema_version"] = 2
                if profile not in (lifted.get("pipelines") or {}):
                    alerts.append(f"draft:profile_not_in_pipelines:{profile}")
                    continue
                db.add(
                    PipeDraft(
                        profile=profile,
                        base_version=int(raw.get("baseVersion") or 0),
                        revision=1,
                        schema_version=2,
                        document=lifted,
                        patch={},
                        updated_by=SOURCE,
                    )
                )
                counts["drafts"] += 1
        else:
            alerts.append("pipe_draft:skipped_nonempty")

    # 管线模板种子：模板行计数为 0 才写。绑定行由 sync_bindings 按文档重建，
    # 再按 JSON 设置 model_id / service_id + params（校验卡片后端匹配与
    # 服务目标匹配），最后重算推荐。坏引用告警跳过，绝不阻断启动。
    if pipe_templates_payload:
        if not db.query(PipePipeline).filter(PipePipeline.is_template.is_(True)).count():
            cards_by_id = {row.model_id: row for row in db.query(MdlCard).all()}
            services_by_id = {row.service_id: row for row in db.query(MdlService).all()}
            for raw in pipe_templates_payload.get("templates", []):
                name = str(raw.get("name") or "")
                document = dict(raw.get("document") or {})
                if not name or not document:
                    alerts.append("pipeline_template:missing_name_or_document")
                    continue
                row = PipePipeline(
                    name=name,
                    description=str(raw.get("description") or ""),
                    is_template=True,
                    template_id=None,
                    profile=None,
                    schema_version=int(raw.get("schemaVersion") or 2),
                    scene=str(raw.get("scene") or "") or None,
                    base_version=None,
                    revision=1,
                    document=document,
                    created_by=SOURCE,
                    updated_by=SOURCE,
                )
                db.add(row)
                pipe_binding_service.sync_bindings(db, row)
                blocks = document.get("blocks") or {}
                for bid, model_id in (raw.get("models") or {}).items():
                    blk = blocks.get(bid)
                    card = cards_by_id.get(str(model_id))
                    if (
                        blk is None
                        or card is None
                        or card.backend_name != f"{blk.get('kind')}.{blk.get('backend')}"
                    ):
                        alerts.append(f"pipeline_template:bad_model:{name}:{bid}:{model_id}")
                        continue
                    mr = db.scalar(
                        select(PipePipelineModel).where(
                            PipePipelineModel.pipeline_id == row.id,
                            PipePipelineModel.block_id == bid,
                        )
                    )
                    if mr is not None:
                        mr.model_id = card.model_id
                for raw_svc in raw.get("services") or []:
                    target = str(raw_svc.get("target") or "")
                    svc = services_by_id.get(str(raw_svc.get("serviceId") or ""))
                    if svc is None or not pipe_binding_service._service_matches_target(
                        svc, target, document
                    ):
                        alerts.append(f"pipeline_template:bad_service:{name}:{target}")
                        continue
                    sr = db.scalar(
                        select(PipePipelineService).where(
                            PipePipelineService.pipeline_id == row.id,
                            PipePipelineService.target == target,
                        )
                    )
                    if sr is not None:
                        sr.service_id = svc.service_id
                        sr.params = dict(raw_svc.get("params") or {})
                pipe_binding_service.sync_bindings(db, row)
                counts["pipelineTemplates"] += 1
        else:
            alerts.append("pipe_pipeline_template:skipped_nonempty")

    OpsAuditRepository(db).record(
        actor=SOURCE,
        role="",
        action="seed.apply",
        profile="model_registry",
        fields=["providers", "cards", "backends", "templates", "services", "deployments", "drafts", "pipelineTemplates"],
        result="warn" if alerts else "ok",
        # ops_audit.error_code is varchar(48); truncate instead of overflowing
        # the audit write and aborting the whole seed transaction.
        error_code=",".join(alerts[:3])[:48] if alerts else None,
    )
    for alert in alerts:
        logger.warning("model registry seed: {}", alert)
    return {**counts, "alerts": alerts}


def sync_model_cards_from_seed(
    db: Session, seed_dir: Path | None = None, *, only_source: str | None = SOURCE
) -> dict[str, Any]:
    """以 model_cards.json 为真源增量同步卡片（新增 + 元数据更新）。

    与 apply_seeds 的「空表才写」不同，本函数可反复调用以把扩大的种子卡集
    同步到已有库。安全边界：
    - 只新增/更新 ``source == only_source`` 的行（默认 builtin_seed），绝不
      覆盖 agent 上报或用户手工维护的卡；
    - managed_* / created_at 保留原值，只同步元数据字段；
    - backend_name 不存在的卡告警跳过，避免违反 FK。
    """
    payload = _load(Path(seed_dir or DEFAULT_SEED_DIR) / "model_cards.json")
    known_backends = {row.backend_name for row in db.query(MdlBackend).all()}
    existing = {row.model_id: row for row in db.query(MdlCard).all()}

    added: list[str] = []
    updated: list[str] = []
    alerts: list[str] = []
    for raw in payload.get("cards", []):
        model_id = str(raw.get("id") or "")
        if not model_id:
            alerts.append("card:missing_id")
            continue
        backend = str(raw.get("backendName") or "")
        if backend and "." not in backend:
            backend = f"{raw.get('kind') or ''}.{backend}"
        if backend not in known_backends:
            alerts.append(f"card:unknown_backend:{model_id}:{backend}")
            continue

        row = existing.get(model_id)
        if row is not None and only_source is not None and row.source != only_source:
            continue  # 非种子来源的卡由 agent / 用户独占
        if row is None:
            row = MdlCard(model_id=model_id, source=SOURCE, synced_at=None,
                          provider_id=_resolve_provider_id(raw, db))
            db.add(row)
            existing[model_id] = row
            added.append(model_id)
        changed = False
        for key, attr in _CARD_META_FIELDS.items():
            # backendName is handled below with the qualified (kind.name) form;
            # writing the raw value here would flip-flop and never converge.
            if attr == "backend_name":
                continue
            if key in raw and getattr(row, attr) != raw[key]:
                setattr(row, attr, raw[key])
                changed = True
        if row.backend_name != backend:
            row.backend_name = backend
            changed = True
        tags = _service_tags(str(raw.get("kind") or ""), {})
        if row.service_tags != tags:
            row.service_tags = tags
            changed = True
        if changed and model_id not in added:
            updated.append(model_id)

    if added or updated:
        OpsAuditRepository(db).record(
            actor=SOURCE,
            role="",
            action="seed.sync_cards",
            profile="model_registry",
            fields=["cards"],
            result="warn" if alerts else "ok",
            error_code=",".join(alerts[:3])[:48] if alerts else None,
        )
    for alert in alerts:
        logger.warning("model card sync: {}", alert)
    return {"added": added, "updated": updated, "alerts": alerts}