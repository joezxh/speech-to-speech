"""LB 策略/规则端点 L1–L6（spec 2026-11-17 §4.3；query 只读，rule:write 才能写）。"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.errors import ApiError
from app.core.permissions import require_permission
from app.core.security import CurrentUser
from app.deps import DbSession
from app.schemas.common import ok
from app.schemas.ops_lb import OpsLbRuleCreate, OpsLbRuleUpdate
from app.repositories.ops_audit_repository import OpsAuditRepository
from app.services import ops_lb_policy_service

router = APIRouter(prefix="/api/v1/lb", tags=["lb"])


@router.get("/policy")
def policy(
    user: CurrentUser = Depends(require_permission("console:lb:query")),
):
    return ok(ops_lb_policy_service.policy_snapshot())


@router.get("/rules")
def list_ops_lb_rules(
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:lb:query")),
):
    return ok({"rules": ops_lb_policy_service.rules(db)})


@router.post("/rules")
def create_ops_lb_rule(
    payload: OpsLbRuleCreate,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:lb:rule:write")),
):
    rule = ops_lb_policy_service.create_ops_lb_rule(db, **payload.model_dump(), actor=user.username)
    OpsAuditRepository(db).record(
        actor=user.username, role=user.role, action="ops_lb.rule.create", profile=rule["name"], fields=["priority"]
    )
    db.commit()
    return ok(rule)


@router.put("/rules/{rule_id}")
def update_ops_lb_rule(
    rule_id: int,
    payload: OpsLbRuleUpdate,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:lb:rule:write")),
):
    fields = {k: v for k, v in payload.model_dump().items() if v is not None}
    rule = ops_lb_policy_service.update_ops_lb_rule(db, rule_id, user.username, **fields)
    OpsAuditRepository(db).record(
        actor=user.username, role=user.role, action="ops_lb.rule.update", profile=rule["name"], fields=sorted(fields)
    )
    db.commit()
    return ok(rule)


@router.delete("/rules/{rule_id}", status_code=204)
def delete_ops_lb_rule(
    rule_id: int,
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:lb:rule:write")),
):
    ops_lb_policy_service.delete_ops_lb_rule(db, rule_id)


@router.get("/route-stats")
def route_stats(
    db: DbSession,
    user: CurrentUser = Depends(require_permission("console:lb:query")),
    window_s: int = 3600,
):
    return ok(ops_lb_policy_service.route_stats(db, window_s))
