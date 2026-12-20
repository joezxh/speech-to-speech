"""管线模板关联绑定服务（模板工作台，2026-12-03）。

两张映射表的读写与推荐参数计算：
- ``pipe_pipeline_model``：阶段块 ↔ 模型卡片。阶段参数的单一事实源是文档
  ``blocks[bid].settings``；绑定 PUT 回写文档并递增 revision（CAS），
  映射表 ``params`` 只是镜像。
- ``pipe_pipeline_service``：目标（@process/块/节点）↔ 注册服务。
  ``params`` 是服务启动参数，独立于文档存储，不触发 revision。

推荐参数 = 后端 param_schema 默认值 ∪ 模型卡 default_load_params ∪ 场景预设；
当前值为 ``{"env": X}`` 占位时推荐保留占位；无默认且无预设的字段不给推荐。
全局参数不建表，目录由 :data:`GLOBALS` 提供，值存文档（runtime.* /
pipelines.<name>.*），num_pipelines 推荐按显存预算推导。
"""

from __future__ import annotations

import copy
import json
import math
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.mdl_registry import MdlCard
from app.models.mdl_service import MdlDeployment, MdlService
from app.models.pipe_binding import CfgPipelineTemplateModel, CfgPipelineTemplateService
from app.models.pipe_pipeline import CfgPipelineInstance
from app.repositories import mdl_registry_repository
from app.services import model_capability
from app.services.pipe_model_status_service import STATUS_OFFLINE

VRAM_BUDGET_GB = 80

#: 模型场景预设（后端短名 → 裸键推荐值 + 理由）。键与 param_schemas.json 一致。
MODEL_PRESETS: dict[str, dict[str, Any]] = {
    "silero": {"values": {"min_silence_ms": 450}, "reason": "latency"},
    "firered": {"values": {"min_silence_ms": 500, "thresh": 0.6}, "reason": "latency"},
    "sense-voice": {"values": {"sense_voice_stt_language": "zh"}, "reason": "quality"},
    "qwen3-asr": {
        "values": {"qwen3_asr_language": "zh", "qwen3_asr_gen_max_new_tokens": 256},
        "reason": "quality",
    },
    "chat-completions": {
        "values": {
            "responses_api_stream": True,
            "stream_batch_sentences": 1,
            "responses_api_reasoning_effort": "",
        },
        "reason": "latency",
    },
    "transformers": {"values": {"llm_torch_dtype": "bfloat16"}, "reason": "quality"},
    "qwen3": {
        "values": {"qwen3_tts_backend": "torch", "qwen3_tts_streaming_chunk_size": 4},
        "reason": "quality",
    },
    "voxcpm": {"values": {}, "reason": "default"},
}

#: 发布时由环境变量解析的字段（后端短名 → 裸键 → 环境变量名）。
#: model_name 不在此列——它与平台参数 llm.model_name 同源（文档字面值，
#: 平台草稿直接覆盖），不再经 env 变量间接。
MODEL_ENV: dict[str, dict[str, str]] = {
    "sense-voice": {"sense_voice_stt_model_name": "S2S_SENSEVOICE_MODEL_DIR"},
    "qwen3": {"qwen3_tts_model_name": "S2S_TTS_MODEL_DIR"},
    "chat-completions": {
        "responses_api_base_url": "BASE_URL",
        "responses_api_api_key": "API_KEY",
    },
}

#: 服务场景预设（(kind, engine) → 启动参数推荐值 + 理由）。
SERVICE_PRESETS: dict[tuple[str, str], dict[str, Any]] = {
    ("endpoint", "realtime"): {
        "values": {"server_port": 8765, "livekit_worker_enabled": True, "log_level": "info"},
        "reason": "default",
    },
    ("vad", "firered"): {
        "values": {"min_silence_ms": 500, "thresh": 0.6, "min_speech_ms": 250},
        "reason": "latency",
    },
    ("stt", "sense-voice"): {
        "values": {"sense_voice_stt_device": "cuda", "sense_voice_stt_language": "zh"},
        "reason": "quality",
    },
    ("llm", "chat-completions"): {
        "values": {
            "responses_api_stream": True,
            "stream_batch_sentences": 1,
            "responses_api_reasoning_effort": "",
        },
        "reason": "latency",
    },
    ("tts", "qwen3"): {
        "values": {
            "qwen3_tts_backend": "torch",
            "qwen3_tts_device": "cuda",
            "qwen3_tts_non_streaming_mode": False,
            "qwen3_tts_streaming_chunk_size": 4,
        },
        "reason": "quality",
    },
    ("ser", "sense-voice"): {
        "values": {"ser_device": "cuda", "ser_proxy": False},
        "reason": "default",
    },
    ("voiceprint", "qwen3-speaker-encoder"): {
        "values": {"voiceprint_device": "cuda", "voiceprint_dim": 2048},
        "reason": "default",
    },
    ("endpoint", "stv"): {"values": {"device": "cpu"}, "reason": "latency"},
    ("endpoint", "sense-voice"): {
        "values": {"language": "zh", "timeout_s": 30},
        "reason": "quality",
    },
    ("endpoint", "chat-completions"): {
        "values": {"connect_timeout_s": 10},
        "reason": "default",
    },
}

#: 节点类型 → 服务候选过滤（kind, engine 或 None）。
NODE_SERVICE_KINDS: dict[str, tuple[str, str | None]] = {
    "speaker_diarization": ("voiceprint", None),
    "vision_captioner": ("ser", None),
    "lipsync": ("endpoint", "stv"),
}

#: 全局参数目录（不建表，值存文档）。path 中 '*' 解析为 doc.pipelines 第一个键。
GLOBALS: list[dict[str, Any]] = [
    {"key": "log_level", "group": "process", "path": ["runtime", "log_level"], "type": "string",
     "choices": ["debug", "info", "warning", "error"], "default": "info", "recommended": "info"},
    {"key": "log_transcripts", "group": "process", "path": ["runtime", "log_transcripts"],
     "type": "bool", "default": False, "recommended": False},
    {"key": "torch_num_threads", "group": "process", "path": ["runtime", "torch_num_threads"],
     "type": "int", "default": None, "recommended": None},
    {"key": "host", "group": "server", "path": ["runtime", "server", "host"], "type": "string",
     "default": "0.0.0.0", "recommended": "0.0.0.0"},
    {"key": "port", "group": "server", "path": ["runtime", "server", "port"], "type": "int",
     "default": 8765, "recommended": 8765},
    {"key": "livekit_worker", "group": "worker", "path": ["runtime", "livekit_worker", "enabled"],
     "type": "bool", "default": False, "recommended": True},
    {"key": "num_pipelines", "group": "instances", "path": ["pipelines", "*", "num_pipelines"],
     "type": "int", "default": 1, "recommended": 1, "effect": "process", "compute": True},
    {"key": "device", "group": "pipeline", "path": ["pipelines", "*", "options", "device"],
     "type": "string", "choices": ["auto", "cuda", "npu", "mps", "cpu"],
     "default": None, "recommended": None},
    {"key": "enable_live_transcription", "group": "pipeline",
     "path": ["pipelines", "*", "options", "enable_live_transcription"],
     "type": "bool", "default": True, "recommended": False},
    {"key": "live_transcription_update_interval", "group": "pipeline",
     "path": ["pipelines", "*", "options", "live_transcription_update_interval"],
     "type": "float", "default": 0.5, "recommended": 0.5},
    {"key": "enable_llm_proxy", "group": "pipeline",
     "path": ["pipelines", "*", "options", "enable_llm_proxy"],
     "type": "bool", "default": False, "recommended": False},
    {"key": "llm_proxy_connect_timeout_s", "group": "pipeline",
     "path": ["pipelines", "*", "options", "llm_proxy_connect_timeout_s"],
     "type": "float", "default": 10, "recommended": 10},
    {"key": "detect_llm_output_language", "group": "pipeline",
     "path": ["pipelines", "*", "options", "detect_llm_output_language"],
     "type": "bool", "default": False, "recommended": True},
]

_TYPE_MAP = {"integer": "int", "number": "float", "boolean": "bool", "string": "string"}


def _row(db: Session, template_id: int) -> CfgPipelineInstance:
    row = db.get(CfgPipelineInstance, template_id)
    if row is None or not row.is_template:
        raise ApiError("not_found", f"pipeline template {template_id} does not exist", 404)
    return row


def _json_eq(a: Any, b: Any) -> bool:
    return json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(
        b, sort_keys=True, ensure_ascii=False
    )


def _is_env(value: Any) -> bool:
    return isinstance(value, dict) and set(value) == {"env"}


def _backend_fields(db: Session, backend_key: str) -> list[dict[str, Any]]:
    backend = mdl_registry_repository.get_mdl_backend(db, backend_key)
    if backend is None:
        return []
    fields = []
    for full_key, spec in (backend.param_schema or {}).items():
        raw = str(full_key).split(".", 1)[1] if "." in str(full_key) else str(full_key)
        fields.append(
            {
                "key": full_key,
                "rk": raw,
                "type": _TYPE_MAP.get(str(spec.get("type") or "string"), "string"),
                "choices": spec.get("choices"),
                "default": spec.get("default"),
                "help": spec.get("help") or "",
            }
        )
    return fields


def _model_reco(
    backend: str,
    fields: list[dict[str, Any]],
    card: MdlCard | None,
    current: dict[str, Any],
) -> tuple[dict[str, Any], str]:
    preset = MODEL_PRESETS.get(backend) or {"values": {}, "reason": "default"}
    env_map = MODEL_ENV.get(backend) or {}
    load_params = (card.default_load_params if card else None) or {}
    values: dict[str, Any] = {}
    for f in fields:
        rk = f["rk"]
        if rk in env_map:
            values[rk] = {"env": env_map[rk]}
            continue
        cur = current.get(rk)
        if _is_env(cur):
            values[rk] = copy.deepcopy(cur)
            continue
        if rk in preset["values"]:
            values[rk] = preset["values"][rk]
        elif rk in load_params:
            values[rk] = load_params[rk]
        elif f["default"] is not None:
            values[rk] = f["default"]
        # 无默认值且无预设 → 不给出推荐
    return values, preset["reason"]


def _service_reco(kind: str, engine: str) -> tuple[dict[str, Any], str]:
    preset = SERVICE_PRESETS.get((kind, engine)) or {"values": {}, "reason": "default"}
    return dict(preset["values"]), preset["reason"]


def _service_json(
    row: MdlService,
    card_id: str | None = None,
    model_name: str | None = None,
) -> dict[str, Any]:
    return {
        "serviceId": row.service_id,
        "serviceKey": row.service_key or row.service_id,
        "source": row.source or "manual",
        "machineId": row.machine_id,
        "kind": row.kind,
        "engine": row.engine,
        "port": row.port,
        "endpoint": row.endpoint,
        "state": row.state,
        # 模型关系来自该服务最新的 mdl_deployment。
        "modelCardId": card_id,
        "modelName": model_name or card_id,
    }


def _targets(doc: dict[str, Any]) -> list[str]:
    return ["@process", *(doc.get("blocks") or {}), *(doc.get("nodes") or {})]


def _service_matches_target(svc: MdlService, target: str, doc: dict[str, Any]) -> bool:
    if target == "@process":
        return svc.kind == "endpoint" and svc.engine == "realtime"
    block = (doc.get("blocks") or {}).get(target)
    if block is not None:
        return svc.kind == block.get("kind") or (
            svc.kind == "endpoint" and svc.engine == block.get("backend")
        )
    node = (doc.get("nodes") or {}).get(target)
    if node is not None:
        wanted = NODE_SERVICE_KINDS.get(str(node.get("type") or ""))
        if wanted is None:
            return False
        kind, engine = wanted
        return svc.kind == kind and (engine is None or svc.engine == engine)
    return False


def _candidates(db: Session, target: str, doc: dict[str, Any]) -> list[MdlService]:
    rows = db.scalars(select(MdlService).order_by(MdlService.service_id)).all()
    return [s for s in rows if _service_matches_target(s, target, doc)]


def _first_pipeline(doc: dict[str, Any]) -> str | None:
    pipelines = doc.get("pipelines") or {}
    return next(iter(pipelines), None)


def _path_get(doc: dict[str, Any], path: list[str]) -> Any:
    node: Any = doc
    for part in path:
        key = _first_pipeline(doc) if part == "*" else part
        if key is None or not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def _path_set(doc: dict[str, Any], path: list[str], value: Any) -> None:
    node = doc
    for part in path[:-1]:
        key = _first_pipeline(doc) if part == "*" else part
        if key is None:
            return
        child = node.get(key)
        if not isinstance(child, dict):
            child = {}
            node[key] = child
        node = child
    last = path[-1]
    node[_first_pipeline(doc) if last == "*" else last] = value


def _vram_total(db: Session, row: CfgPipelineInstance) -> float:
    model_rows = db.scalars(
        select(CfgPipelineTemplateModel).where(CfgPipelineTemplateModel.pipeline_id == row.id)
    ).all()
    total = 0.0
    for mr in model_rows:
        if not mr.model_id:
            continue
        card = mdl_registry_repository.get_card(db, mr.model_id)
        if card is not None and card.min_vram_gb:
            total += float(card.min_vram_gb)
    return total


def _global_reco(doc: dict[str, Any], g: dict[str, Any], vram_total: float) -> Any:
    if not g.get("compute"):
        return g["recommended"]
    if vram_total > 0:
        return max(1, math.floor(VRAM_BUDGET_GB * 0.85 / vram_total))
    return g["recommended"]


def sync_bindings(db: Session, row: CfgPipelineInstance) -> None:
    """按文档重建绑定行（create/update/save_as 在 commit 前调用，不自行提交）。

    - 模型绑定：params 镜像文档 settings；model_id 仅在卡片仍匹配后端时保留；
    - 服务绑定：params 独立保留；绑定服务不再匹配目标候选时清空；
    - 文档中已消失的块/节点/目标对应的绑定行删除。
    """
    db.flush()  # 新建行需要 row.id
    doc = row.document or {}
    if int(row.schema_version or doc.get("schema_version", 1)) < 2:
        return
    blocks = doc.get("blocks") or {}
    nodes = doc.get("nodes") or {}

    existing_models = {
        r.block_id: r
        for r in db.scalars(
            select(CfgPipelineTemplateModel).where(CfgPipelineTemplateModel.pipeline_id == row.id)
        )
    }
    for bid, blk in blocks.items():
        kind = str(blk.get("kind") or "")
        backend = str(blk.get("backend") or "")
        key = f"{kind}.{backend}"
        fields = _backend_fields(db, key)
        params = copy.deepcopy(blk.get("settings") or {})
        mr = existing_models.pop(bid, None)
        model_id = mr.model_id if mr else None
        card = mdl_registry_repository.get_card(db, model_id) if model_id else None
        if card is None or card.backend_name != key:
            model_id = None
            card = None
        reco, _reason = _model_reco(backend, fields, card, params)
        if mr is None:
            mr = CfgPipelineTemplateModel(pipeline_id=row.id, block_id=bid)
            db.add(mr)
        mr.kind = kind
        mr.backend_name = key
        mr.model_id = model_id
        mr.params = params
        mr.recommended = reco
    for mr in existing_models.values():
        db.delete(mr)

    existing_services = {
        r.target: r
        for r in db.scalars(
            select(CfgPipelineTemplateService).where(CfgPipelineTemplateService.pipeline_id == row.id)
        )
    }
    for target in _targets(doc):
        sr = existing_services.pop(target, None)
        if sr is None:
            sr = CfgPipelineTemplateService(pipeline_id=row.id, target=target)
            db.add(sr)
        svc = (
            db.scalar(select(MdlService).where(MdlService.service_id == sr.service_id))
            if sr.service_id
            else None
        )
        if svc is not None and not _service_matches_target(svc, target, doc):
            sr.service_id = None
            sr.params = {}
            svc = None
        sr.recommended = _service_reco(svc.kind, svc.engine)[0] if svc else {}
    for sr in existing_services.values():
        db.delete(sr)


def delete_bindings(db: Session, pipeline_id: int) -> None:
    """显式删除绑定行（sqlite 不启用 FK pragma，级联不可依赖）。"""
    for model in (CfgPipelineTemplateModel, CfgPipelineTemplateService):
        for r in db.scalars(select(model).where(model.pipeline_id == pipeline_id)):
            db.delete(r)


def get_bindings(db: Session, template_id: int) -> dict[str, Any]:
    row = _row(db, template_id)
    doc = row.document or {}
    empty = {
        "revision": row.revision,
        "scene": row.scene,
        "models": [],
        "services": [],
        "globals": [],
        "vram": {"totalGb": 0, "budgetGb": VRAM_BUDGET_GB},
        "offCount": 0,
    }
    if int(row.schema_version or doc.get("schema_version", 1)) < 2:
        return empty
    blocks = doc.get("blocks") or {}
    model_rows = {
        r.block_id: r
        for r in db.scalars(
            select(CfgPipelineTemplateModel).where(CfgPipelineTemplateModel.pipeline_id == row.id)
        )
    }
    service_rows = {
        r.target: r
        for r in db.scalars(
            select(CfgPipelineTemplateService).where(CfgPipelineTemplateService.pipeline_id == row.id)
        )
    }
    services_by_id = {
        s.service_id: s for s in db.scalars(select(MdlService).order_by(MdlService.service_id))
    }
    # 每个服务取最新 deployment 作为 modelCardId/modelName 来源。
    deployment_by_service: dict[str, MdlDeployment] = {}
    for dep in db.scalars(select(MdlDeployment).order_by(MdlDeployment.id.desc())):
        deployment_by_service.setdefault(dep.service_id, dep)

    models_out = []
    vram_total = 0.0
    for bid, blk in blocks.items():
        kind = str(blk.get("kind") or "")
        backend = str(blk.get("backend") or "")
        key = f"{kind}.{backend}"
        fields = _backend_fields(db, key)
        mr = model_rows.get(bid)
        model_id = mr.model_id if mr else None
        card = mdl_registry_repository.get_card(db, model_id) if model_id else None
        if card is not None and card.min_vram_gb:
            vram_total += float(card.min_vram_gb)
        params = copy.deepcopy(blk.get("settings") or {})
        reco, reason = _model_reco(backend, fields, card, params)
        # 偏离按生效值比较：未显式设置的字段以 schema 默认值生效，
        # 默认值即推荐值时不算偏离。
        off = sum(
            1
            for f in fields
            if f["rk"] in reco
            and not _json_eq(params.get(f["rk"], f["default"]), reco[f["rk"]])
        )
        caps = model_capability.capabilities_of(card) if card else None
        snap = model_capability.snapshot(card) if card else {}
        stale = bool(card and mr and mr.capability_snapshot and mr.capability_snapshot != snap)
        validation = {"ok": True}
        if card:
            try:
                model_capability.validate_params(card, kind, params, db)
            except ApiError as exc:
                validation = {
                    "ok": False,
                    "code": getattr(exc, "code", "invalid_request"),
                    "message": getattr(exc, "message", str(exc)),
                    "detail": getattr(exc, "detail", []),
                }
        models_out.append(
            {
                "blockId": bid,
                "kind": kind,
                "backend": backend,
                "backendKey": key,
                "modelId": model_id,
                "card": mdl_registry_repository.card_json(card) if card else None,
                "capabilities": caps,
                "capabilitySnapshot": mr.capability_snapshot if mr and mr.capability_snapshot else {},
                "modelMetadataVersion": mr.model_metadata_version if mr else 0,
                "stale": stale,
                "validation": validation,
                "params": params,
                "recommended": reco,
                "reason": reason,
                "fields": fields,
                "offCount": off,
                # 环节连通状态（启动期采集，2026-12-12）；无绑定行按 offline。
                "status": mr.status if mr and mr.status else STATUS_OFFLINE,
            }
        )

    services_out = []

    def _service_json_with_deployment(svc: MdlService) -> dict[str, Any]:
        dep = deployment_by_service.get(svc.service_id)
        card_id = dep.model_card_id if dep else None
        model_name = (dep.model_name if dep else "") or card_id
        return _service_json(svc, card_id, model_name)

    for target in _targets(doc):
        sr = service_rows.get(target)
        service_id = sr.service_id if sr else None
        svc = services_by_id.get(service_id) if service_id else None
        params = copy.deepcopy(sr.params) if sr else {}
        reco, reason = _service_reco(svc.kind, svc.engine) if svc else ({}, "default")
        off = sum(1 for k, v in reco.items() if not _json_eq(params.get(k), v))
        services_out.append(
            {
                "target": target,
                "serviceId": service_id,
                "service": _service_json_with_deployment(svc) if svc else None,
                "params": params,
                "recommended": reco,
                "reason": reason,
                "offCount": off,
                "candidates": [
                    _service_json_with_deployment(s)
                    for s in _candidates(db, target, doc)
                ],
            }
        )

    globals_out = []
    for g in GLOBALS:
        current = _path_get(doc, g["path"])
        reco = _global_reco(doc, g, vram_total)
        globals_out.append(
            {
                "key": g["key"],
                "group": g["group"],
                "path": g["path"],
                "type": g["type"],
                "choices": g.get("choices"),
                "default": g["default"],
                "recommended": reco,
                "current": current,
                "effect": g.get("effect")
                or ("pipeline" if g["group"] in ("pipeline", "instances") else "process"),
                "compute": bool(g.get("compute")),
                "off": not _json_eq(current, reco),
            }
        )

    off_count = (
        sum(m["offCount"] for m in models_out)
        + sum(s["offCount"] for s in services_out)
        + sum(1 for g in globals_out if g["off"])
    )
    return {
        "revision": row.revision,
        "scene": row.scene,
        "models": models_out,
        "services": services_out,
        "globals": globals_out,
        "vram": {"totalGb": vram_total, "budgetGb": VRAM_BUDGET_GB},
        "offCount": off_count,
    }


def _check_revision(row: CfgPipelineInstance, revision: int | None) -> None:
    if revision is None or row.revision != revision:
        raise ApiError(
            "revision_conflict",
            "the template was modified concurrently; reload and retry",
            409,
            detail=[{"expected": revision, "current": row.revision}],
        )


def put_model_binding(
    db: Session,
    template_id: int,
    block_id: str,
    *,
    model_id: str | None,
    params: dict[str, Any],
    revision: int,
    actor: str,
) -> dict[str, Any]:
    """模型绑定写入：回写文档 settings + revision CAS + 映射表镜像。"""
    row = _row(db, template_id)
    _check_revision(row, revision)
    doc = copy.deepcopy(row.document or {})
    blocks = doc.get("blocks") or {}
    if block_id not in blocks:
        raise ApiError("not_found", f"block {block_id} does not exist in the template", 404)
    blk = blocks[block_id]
    kind = str(blk.get("kind") or "")
    backend = str(blk.get("backend") or "")
    key = f"{kind}.{backend}"
    card = None
    if model_id:
        card = mdl_registry_repository.get_card(db, model_id)
        if card is None:
            raise ApiError("not_found", f"model card {model_id} does not exist", 404)
        if card.backend_name != key:
            raise ApiError(
                "model_backend_mismatch",
                f"model {model_id} belongs to {card.backend_name}, not {key}",
                400,
                detail=[{"modelBackend": card.backend_name, "blockBackend": key}],
            )
        model_capability.validate_params(card, kind, params, db)
    blk["settings"] = copy.deepcopy(params)
    row.document = doc
    row.revision += 1
    row.updated_by = actor

    mr = db.scalar(
        select(CfgPipelineTemplateModel).where(
            CfgPipelineTemplateModel.pipeline_id == row.id, CfgPipelineTemplateModel.block_id == block_id
        )
    )
    if mr is None:
        mr = CfgPipelineTemplateModel(pipeline_id=row.id, block_id=block_id)
        db.add(mr)
    mr.kind = kind
    mr.backend_name = key
    mr.model_id = model_id
    mr.params = copy.deepcopy(params)
    mr.recommended = _model_reco(backend, _backend_fields(db, key), card, params)[0]
    mr.capability_snapshot = model_capability.snapshot(card) if card else {}
    mr.model_metadata_version = int(getattr(card, "metadata_schema_version", 0) or 0) if card else 0
    db.commit()
    return get_bindings(db, template_id)


def put_service_binding(
    db: Session,
    template_id: int,
    target: str,
    *,
    service_id: str | None,
    params: dict[str, Any],
    actor: str,
) -> dict[str, Any]:
    """服务绑定写入：params 独立于文档，不触发 revision。"""
    row = _row(db, template_id)
    doc = row.document or {}
    if target not in _targets(doc):
        raise ApiError("not_found", f"target {target} does not exist in the template", 404)
    svc = None
    if service_id:
        svc = db.scalar(select(MdlService).where(MdlService.service_id == service_id))
        if svc is None:
            raise ApiError("not_found", f"service {service_id} does not exist", 404)
        if not _service_matches_target(svc, target, doc):
            raise ApiError(
                "service_target_mismatch",
                f"service {service_id} ({svc.kind}/{svc.engine}) cannot serve {target}",
                400,
            )
    sr = db.scalar(
        select(CfgPipelineTemplateService).where(
            CfgPipelineTemplateService.pipeline_id == row.id, CfgPipelineTemplateService.target == target
        )
    )
    if sr is None:
        sr = CfgPipelineTemplateService(pipeline_id=row.id, target=target)
        db.add(sr)
    sr.service_id = service_id
    sr.params = copy.deepcopy(params)
    sr.recommended = _service_reco(svc.kind, svc.engine)[0] if svc else {}
    db.commit()
    return get_bindings(db, template_id)


def apply_recommended(
    db: Session,
    template_id: int,
    ctx: str,
    *,
    revision: int | None = None,
    actor: str = "",
) -> dict[str, Any]:
    """一键应用推荐。ctx：model:<bid> | model:* | service:<target> | service:* | global:*。

    只覆盖存在推荐值且当前值偏离的字段；触碰文档的 ctx 需要 revision CAS。
    """
    row = _row(db, template_id)
    doc = copy.deepcopy(row.document or {})
    skipped: list[dict[str, Any]] = []
    touches_doc = ctx.startswith("model:") or ctx == "global:*"
    if touches_doc:
        _check_revision(row, revision)
    blocks = doc.get("blocks") or {}

    def apply_model(bid: str) -> None:
        blk = blocks.get(bid)
        if blk is None:
            raise ApiError("not_found", f"block {bid} does not exist in the template", 404)
        kind = str(blk.get("kind") or "")
        backend = str(blk.get("backend") or "")
        mr = db.scalar(
            select(CfgPipelineTemplateModel).where(
                CfgPipelineTemplateModel.pipeline_id == row.id, CfgPipelineTemplateModel.block_id == bid
            )
        )
        card = (
            mdl_registry_repository.get_card(db, mr.model_id)
            if mr is not None and mr.model_id
            else None
        )
        settings = blk.get("settings") or {}
        fields = _backend_fields(db, f"{kind}.{backend}")
        reco, _reason = _model_reco(backend, fields, card, settings)
        defaults = {f["rk"]: f["default"] for f in fields}
        for rk, v in reco.items():
            if not _json_eq(settings.get(rk, defaults.get(rk)), v):
                if card is not None:
                    try:
                        model_capability.validate_params(card, kind, {**settings, rk: v}, db)
                    except ApiError as exc:
                        skipped.append({
                            "key": rk,
                            "reason": getattr(exc, "message", str(exc)),
                            "code": getattr(exc, "code", "invalid_request"),
                        })
                        continue
                settings[rk] = copy.deepcopy(v)
        blk["settings"] = settings

    def apply_service(target: str) -> None:
        sr = db.scalar(
            select(CfgPipelineTemplateService).where(
                CfgPipelineTemplateService.pipeline_id == row.id,
                CfgPipelineTemplateService.target == target,
            )
        )
        if sr is None or not sr.service_id:
            return
        svc = db.scalar(select(MdlService).where(MdlService.service_id == sr.service_id))
        if svc is None:
            return
        reco, _reason = _service_reco(svc.kind, svc.engine)
        # JSON 列非 MutableList：必须换新对象，原地改同一 dict 不会被 flush。
        params = copy.deepcopy(sr.params or {})
        for rk, v in reco.items():
            if not _json_eq(params.get(rk), v):
                params[rk] = copy.deepcopy(v)
        sr.params = params
        sr.recommended = reco

    if ctx == "model:*":
        for bid in blocks:
            apply_model(bid)
    elif ctx.startswith("model:"):
        apply_model(ctx.split(":", 1)[1])
    elif ctx == "service:*":
        for target in _targets(doc):
            apply_service(target)
    elif ctx.startswith("service:"):
        target = ctx.split(":", 1)[1]
        if target not in _targets(doc):
            raise ApiError("not_found", f"target {target} does not exist in the template", 404)
        apply_service(target)
    elif ctx == "global:*":
        vram_total = _vram_total(db, row)
        for g in GLOBALS:
            reco = _global_reco(doc, g, vram_total)
            if not _json_eq(_path_get(doc, g["path"]), reco):
                _path_set(doc, g["path"], copy.deepcopy(reco))
    else:
        raise ApiError("invalid_context", f"unknown apply context {ctx}", 400)

    if touches_doc:
        row.document = doc
        row.revision += 1
        row.updated_by = actor
        sync_bindings(db, row)
    db.commit()
    out = get_bindings(db, template_id)
    if skipped:
        out["skipped"] = skipped
    return out
