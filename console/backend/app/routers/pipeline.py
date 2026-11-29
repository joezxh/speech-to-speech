"""Pipeline editor API (spec 2026-11-28 §8 / §9).

Full-document v2 draft lifecycle over HTTP:
- read / save (revision CAS) / discard a draft,
- validate (3-mode), diff, v1→v2 upgrade preview,
- publish (admin only) from the stored document,
- catalog + live graph from the running engine.

Role gates mirror `routers/profiles.py`: any logged-in user may read/edit/
validate/diff/preview; only an admin may publish or discard.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.core.errors import ApiError
from app.core.exposure import validate_profile_name
from app.core.security import CurrentUser, require_user
from app.deps import DbSession
from app.repositories.audit_repository import AuditRepository
from app.repositories.pipeline_draft_repository import PipelineDraftRepository
from app.schemas.common import ok
from app.schemas.pipeline import (
    PipelineDiffRequest,
    PipelineDraftPutRequest,
    PipelineMergeParamRequest,
    PipelinePublishRequest,
    PipelineValidateRequest,
)
from app.services import (
    pipeline_diff_service,
    pipeline_document_service,
    pipeline_validate_service,
    publish_flow_service,
    renderer_service,
)

router = APIRouter(prefix="/api/v1", tags=["pipeline"])


def _request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "")


@router.get("/pipeline/catalog")
def get_catalog(user: CurrentUser = Depends(require_user)):
    """Node-type / backend catalog. Engine proxy when reachable, else in-process."""
    return ok(pipeline_validate_service.get_catalog())


@router.post("/pipeline/draft/merge-param")
def merge_param_draft(
    payload: PipelineMergeParamRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    """Fold a pending param (patch) draft into the baseline document (R4)."""
    name = validate_profile_name(payload.profile)
    result = pipeline_document_service.merge_param_draft(db, name, actor=user.username)
    audit_id = None
    if result["merged"]:
        audit = AuditRepository(db).record(
            actor=user.username,
            role=user.role,
            action="draft.merge_param",
            profile=name,
            fields=[],
            request_id=_request_id(request),
        )
        audit_id = audit.id
    return ok({**result, "auditId": audit_id})


@router.get("/pipeline/{profile}/draft")
def get_pipeline_draft(profile: str, db: DbSession, user: CurrentUser = Depends(require_user)):
    name = validate_profile_name(profile)
    document, from_draft = pipeline_document_service.read_or_init(db, name)
    existing = PipelineDraftRepository(db).get(name)
    return ok(
        {
            "document": document,
            "baseVersion": pipeline_document_service.base_version(db, name),
            "draftRevision": existing.revision if existing else None,
            "schemaVersion": existing.schema_version if existing else int(document.get("schema_version", 1)),
            "fromDraft": from_draft,
        }
    )


@router.put("/pipeline/{profile}/draft")
def put_pipeline_draft(
    profile: str,
    payload: PipelineDraftPutRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    name = validate_profile_name(profile)
    live = pipeline_document_service.base_version(db, name)
    if payload.baseVersion != live:
        raise ApiError(
            "base_version_conflict",
            f"the live version moved to {live}",
            409,
            detail=[{"expected": live, "got": payload.baseVersion}],
        )

    repo = PipelineDraftRepository(db)
    existing = repo.get(name)
    schema_version = int(payload.document.get("schema_version", 1))
    document = pipeline_document_service.normalize_document(payload.document)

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

    AuditRepository(db).record(
        actor=user.username,
        role=user.role,
        action="draft.pipeline.save",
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
    discarded = PipelineDraftRepository(db).drop(name)
    AuditRepository(db).record(
        actor=user.username,
        role=user.role,
        action="draft.pipeline.discard",
        profile=name,
        fields=[],
        request_id=_request_id(request),
    )
    return ok({"discarded": discarded})


@router.post("/pipeline/{profile}/validate")
def validate_pipeline(
    profile: str,
    payload: PipelineValidateRequest,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    name = validate_profile_name(profile)
    if payload.document is not None:
        document = pipeline_document_service.normalize_document(payload.document)
    else:
        document, _ = pipeline_document_service.read_or_init(db, name)
    text = renderer_service.dump_yaml(document)
    result = pipeline_validate_service.validate(name, text, environ=payload.environ, mode=payload.mode)
    return ok(result)


@router.post("/pipeline/{profile}/diff")
def diff_pipeline(
    profile: str,
    payload: PipelineDiffRequest,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    name = validate_profile_name(profile)
    return ok(pipeline_diff_service.diff(db, name, payload.source, payload.target))


@router.post("/pipeline/{profile}/upgrade/preview")
def upgrade_preview(profile: str, db: DbSession, user: CurrentUser = Depends(require_user)):
    name = validate_profile_name(profile)
    return ok(pipeline_document_service.upgrade_preview(db, name))


@router.post("/pipeline/{profile}/publish")
def publish_pipeline(
    profile: str,
    payload: PipelinePublishRequest,
    request: Request,
    db: DbSession,
    user: CurrentUser = Depends(require_user),
):
    name = validate_profile_name(profile)
    if user.role != "admin":
        raise ApiError("forbidden", "only an admin may publish", 403)
    return ok(
        publish_flow_service.publish_document(
            db,
            name,
            base_version=payload.baseVersion,
            note=payload.note,
            actor=user.username,
            role=user.role,
            request_id=_request_id(request),
        )
    )


@router.get("/pipeline/{profile}/graph")
def get_graph(profile: str, user: CurrentUser = Depends(require_user)):
    validate_profile_name(profile)
    return ok(pipeline_validate_service.get_graph())
