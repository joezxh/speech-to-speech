"""Pipeline editor API (spec 2026-11-28 §8 / §9).

Full-document v2 draft lifecycle over HTTP:
- read / save (revision CAS) / discard a draft,
- validate (3-mode), diff, v1→v2 upgrade preview,
- catalog + live graph from the running engine.

发布/版本台账已移除；角色门控沿用 `routers/cfg_profiles.py`。
"""
from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.core.errors import ApiError
from app.core.exposure import validate_profile_name
from app.core.permissions import require_permission
from app.core.security import CurrentUser, require_user
from app.deps import DbSession
from app.repositories.ops_audit_repository import OpsAuditRepository
from app.repositories.pipe_draft_repository import PipeDraftRepository
from app.schemas.common import ok
from app.schemas.pipe_pipeline import (
    PipeDiffRequest,
    PipeDraftPutRequest,
    PipeMergeParamRequest,
    PipeValidateRequest,
)
from app.services import (
    pipe_diff_service,
    pipe_document_service,
    pipe_pipeline_service,
    pipe_template_service,
    pipe_validate_service,
    renderer_service,
)

router = APIRouter(prefix="/api/v1", tags=["pipeline"])


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "")


def _sse_payload(frame: dict) -> str:
    """Serialize one hub frame as an SSE event block for the browser."""
    event = str(frame.get("type") or "message")
    lines = [f"event: {event}"]
    seq = frame.get("seq")
    if isinstance(seq, int):
        lines.append(f"id: {seq}")
    lines.append("data: " + json.dumps(frame, ensure_ascii=False, default=str))
    return "\n".join(lines) + "\n\n"


@router.get("/pipeline/catalog")
def get_catalog(user: CurrentUser = Depends(require_user)):
    """Node-type / backend catalog. Engine proxy when reachable, else in-process."""
    return ok(pipe_validate_service.get_catalog())


@router.get("/pipeline/events")
async def pipeline_events(
    instance_id: str,
    profile: str | None = None,
    user: CurrentUser = Depends(require_user),
):
    """SSE fan-out of an engine instance's realtime metric stream (M5 §6.4).

    Mirror of live_transcripts: keep-alive comment every 15s, no proxy buffering.
    The hub resolves the instance's engine URL lazily and fans parsed frames
    (hello/graph/turn/stats/gap/ping) to this connection's queue.
    """
    from app.services import pipe_metrics_service

    hub = pipe_metrics_service.get_hub()
    queue, sid = await hub.subscribe(instance_id)

    async def event_gen():
        try:
            while True:
                try:
                    frame = await asyncio.wait_for(queue.get(), timeout=15.0)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield _sse_payload(frame)
        except asyncio.CancelledError:
            pass
        finally:
            await hub.unsubscribe(instance_id, sid)

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.get("/pipeline/graph")
def get_instance_graph(
    instance_id: str,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    """Per-instance runtime graph proxy; returns structured offline (never 5xx)."""
    return ok(pipe_validate_service.get_graph_for_instance(instance_id, db))


@router.get("/pipeline/events/archive")
def pipeline_events_archive(
    db: DbSession,
    instance_id: str,
    seq_from: int | None = None,
    seq_to: int | None = None,
    turn_id: str | None = None,
    kind: str | None = None,
    limit: int = 500,
    cursor: str | None = None,
    user: CurrentUser = Depends(require_user),
):
    """Read archived turn frames for replay (M6 §6.4).

    Filter by instance_id (required), optional seq window, turn_id, kind.
    Pagination is cursor-based on ``(ingested_at, id)`` because seq is not
    guaranteed contiguous. ``limit`` hard-clamped at 2000.
    """
    from app.repositories.pipe_turn_event_repository import (
        PipeTurnEventRepository,
        decode_cursor,
        encode_cursor,
        row_to_frame_dict,
    )

    if not instance_id.strip():
        raise ApiError(code="bad_request", message="instance_id is required", status=400)

    repo = PipeTurnEventRepository(db)
    rows, next_cursor, total = repo.list_frames(
        instance_id,
        seq_from=seq_from,
        seq_to=seq_to,
        turn_id=turn_id,
        kind=kind,
        limit=limit,
        cursor=decode_cursor(cursor),
    )
    return ok(
        {
            "frames": [row_to_frame_dict(r) for r in rows],
            "next_cursor": encode_cursor(next_cursor),
            "total": total,
            "limit": limit,
        }
    )


@router.post("/pipeline/events/replay-step")
def replay_step(
    db: DbSession,
    user: CurrentUser = Depends(require_user),
    payload: dict | None = None,
):
    """Single-step playback of an archived turn (M6 §6.4).

    ``payload``:
        instance_id (str, required)
        turn_id     (str, required)
        last_seq    (int, optional; 0 = "give me the first frame")
        seq_target  (int, optional; explicit jump to this seq; overrides
                     last_seq step)

    Returns ``{frame: dict|null, remaining: int, latest_seq: int}``.
    ``frame`` is ``None`` when the turn has no more frames.
    """
    from app.repositories.pipe_turn_event_repository import (
        PipeTurnEventRepository,
        row_to_frame_dict,
    )

    payload = payload or {}
    instance_id = str(payload.get("instance_id") or "").strip()
    turn_id = str(payload.get("turn_id") or "").strip()
    if not instance_id or not turn_id:
        raise ApiError(code="bad_request", message="instance_id and turn_id are required", status=400)

    repo = PipeTurnEventRepository(db)
    target = payload.get("seq_target")
    if isinstance(target, int):
        row = repo.get_by_seq(instance_id, turn_id, target)
        frame = row_to_frame_dict(row) if row else None
    else:
        last_seq = int(payload.get("last_seq") or 0)
        next_seq = repo.next_seq_in_turn(instance_id, turn_id, last_seq)
        frame = None
        if next_seq is not None:
            row = repo.get_by_seq(instance_id, turn_id, next_seq)
            frame = row_to_frame_dict(row) if row else None

    latest_in_turn = repo.list_turn_range(instance_id, turn_id, limit=10_000)
    latest_seq = max((r.seq for r in latest_in_turn), default=0)
    remaining = sum(1 for r in latest_in_turn if frame is None or r.seq > frame["seq"])
    return ok({"frame": frame, "remaining": remaining, "latest_seq": latest_seq})


@router.get("/pipeline/{profile}/draft/patch")
def get_pipeline_patch(
    profile: str,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    """R4: expose the unified row's pending flat patch to the editor."""
    name = validate_profile_name(profile)
    row = PipeDraftRepository(db).get(name)
    return ok({"patch": dict(row.patch or {}) if row is not None else {}})


@router.post("/pipeline/{profile}/draft/patch/discard")
def discard_pipeline_patch(
    profile: str,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    """Clear only the flat patch; retain the full-document draft row."""
    name = validate_profile_name(profile)
    if not PipeDraftRepository(db).clear_patch(name):
        raise ApiError("no_draft", f"profile {name!r} has no param patch to discard", 404)
    OpsAuditRepository(db).record(
        actor=user.username,
        role=user.role,
        action="draft.discard",
        profile=name,
        fields=[],
    )
    return ok({"discarded": True})


@router.post("/pipeline/draft/merge-param")
def merge_pipe_draft(
    payload: PipeMergeParamRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    """Fold a pending param (patch) draft into the baseline document (R4)."""
    name = validate_profile_name(payload.profile)
    result = pipe_document_service.merge_pipe_draft(db, name, actor=user.username)
    audit_id = None
    if result["merged"]:
        audit = OpsAuditRepository(db).record(
            actor=user.username,
            role=user.role,
            action="draft.merge_param",
            profile=name,
            fields=[],
            request_id=_request_id(request),
        )
        audit_id = audit.id
    return ok({**result, "auditId": audit_id})


@router.get("/pipeline/pipelines")
def list_pipeline_rows(
    db: DbSession,
    is_template: bool = False,
    user: CurrentUser = Depends(require_user),
):
    """统一管线表行列表（设计 2026-12-01 §5.3 管理页数据源）。"""
    return ok(pipe_pipeline_service.list_rows(db, is_template=is_template))


@router.get("/pipeline/pipelines/{pipeline_id}")
def get_pipeline_row_detail(
    pipeline_id: int,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    return ok(pipe_pipeline_service.row_detail(db, pipeline_id))


class PipeSaveAsTemplateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str = ""


@router.post("/pipeline/pipelines/{pipeline_id}/save-as-template")
def save_pipeline_as_template(
    pipeline_id: int,
    payload: PipeSaveAsTemplateRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:pipeline-template:write")),
):
    """非模板行"另存为模板"（设计 2026-12-01 §5.3）。"""
    result = pipe_template_service.save_as_template(
        db,
        pipeline_id,
        name=payload.name,
        description=payload.description,
        actor=user.username,
    )
    OpsAuditRepository(db).record(
        actor=user.username,
        role=user.role,
        action="pipe_pipeline.save_as_template",
        profile=payload.name,
        fields=[],
        request_id=_request_id(request),
    )
    return ok(result)


@router.get("/pipeline/{profile}/draft")
def get_pipeline_draft(profile: str, db: DbSession, user: CurrentUser = Depends(require_user)):
    name = validate_profile_name(profile)
    document, from_draft = pipe_document_service.read_or_init(db, name)
    existing = PipeDraftRepository(db).get(name)
    return ok(
        {
            "document": document,
            "baseVersion": pipe_document_service.base_version(db, name),
            "draftRevision": existing.revision if existing else None,
            "schemaVersion": existing.schema_version if existing else int(document.get("schema_version", 1)),
            "fromDraft": from_draft,
            # 统一管线表（设计 2026-12-01）：行定位与来源模板（前端编辑器上下文）。
            "pipelineId": existing.id if existing else None,
            "templateId": existing.template_id if existing else None,
            "isTemplate": False,
        }
    )


@router.put("/pipeline/{profile}/draft")
def put_pipeline_draft(
    profile: str,
    payload: PipeDraftPutRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    name = validate_profile_name(profile)
    live = pipe_document_service.base_version(db, name)
    if payload.baseVersion != live:
        raise ApiError(
            "base_version_conflict",
            f"the live version moved to {live}",
            409,
            detail=[{"expected": live, "got": payload.baseVersion}],
        )

    repo = PipeDraftRepository(db)
    existing = repo.get(name)
    schema_version = int(payload.document.get("schema_version", 1))
    document = pipe_document_service.normalize_document(payload.document)

    if existing is None:
        row = repo.create(
            name, base_version=live, schema_version=schema_version, document=document, actor=user.username
        )
    else:
        expected = payload.draftRevision if payload.draftRevision is not None else existing.revision
        row = repo.update_if_revision(
            name,
            expected,
            base_version=live,
            schema_version=schema_version,
            document=document,
            actor=user.username,
        )
        if row is None:
            current = repo.get(name)
            raise ApiError(
                "draft_revision_conflict",
                "the draft was modified concurrently; reload and retry",
                409,
                detail=[{"expected": expected, "current": current.revision if current else None}],
            )

    OpsAuditRepository(db).record(
        actor=user.username,
        role=user.role,
        action="draft.pipe_pipeline.save",
        profile=name,
        fields=[],
        request_id=_request_id(request),
    )
    return ok(
        {
            "document": row.document,
            "baseVersion": row.base_version,
            "draftRevision": row.revision,
            "schemaVersion": row.schema_version,
        }
    )


@router.post("/pipeline/{profile}/draft/discard")
def discard_pipeline_draft(
    profile: str, request: Request, db: DbSession, user: CurrentUser = Depends(require_user)
):
    name = validate_profile_name(profile)
    if user.role != "admin":
        raise ApiError("forbidden", "only an admin may discard a pipeline draft", 403)
    discarded = PipeDraftRepository(db).drop(name)
    OpsAuditRepository(db).record(
        actor=user.username,
        role=user.role,
        action="draft.pipe_pipeline.discard",
        profile=name,
        fields=[],
        request_id=_request_id(request),
    )
    return ok({"discarded": discarded})


@router.post("/pipeline/{profile}/validate")
def validate_pipeline(
    profile: str,
    payload: PipeValidateRequest,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    name = validate_profile_name(profile)
    if payload.document is not None:
        document = pipe_document_service.normalize_document(payload.document)
    else:
        document, _ = pipe_document_service.read_or_init(db, name)
    text = renderer_service.dump_yaml(document)
    result = pipe_validate_service.validate(name, text, environ=payload.environ, mode=payload.mode)
    return ok(result)


@router.post("/pipeline/{profile}/diff")
def diff_pipeline(
    profile: str,
    payload: PipeDiffRequest,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    name = validate_profile_name(profile)
    return ok(pipe_diff_service.diff(db, name, payload.source, payload.target))


@router.post("/pipeline/{profile}/upgrade/preview")
def upgrade_preview(profile: str, db: DbSession, user: CurrentUser = Depends(require_user)):
    name = validate_profile_name(profile)
    return ok(pipe_document_service.upgrade_preview(db, name))


@router.get("/pipeline/{profile}/graph")
def get_graph(profile: str, user: CurrentUser = Depends(require_user)):
    validate_profile_name(profile)
    return ok(pipe_validate_service.get_graph())
