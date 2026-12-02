from __future__ import annotations

import pytest

from app.core.errors import ApiError
from app.core.permissions import PERMISSION_ROLES, ensure_permission, require_permission
from app.core.security import CurrentUser


def test_registry_contains_the_registered_codes():
    assert set(PERMISSION_ROLES) == {
        "console:cluster:query",
        "console:cluster:switch",
        "console:cluster:create",
        "console:cluster:update",
        "console:cluster:delete",
        # 机器与 agent 面（spec 2026-11-17 §7.3）
        "console:machine:query",
        "console:machine:create",
        "console:machine:update",
        "console:machine:delete",
        "console:machine:operate",
        "console:agent:enroll",
        # Token 观测与 LB 规则（spec 2026-11-17 §7.3，Task 14）
        "console:token:query",
        "console:lb:query",
        "console:lb:rule:write",
        # 全局审计（Task 25）
        "console:audit:query",
        "console:audit:export",
        # 回调子系统（spec 2026-11-25 §8.4）
        "console:callback:query",
        "console:callback:manage",
        # 参数模板（原型「模板管理」）与智能设置（原型「智能设置」）
        "console:template:query",
        "console:template:create",
        "console:template:update",
        "console:template:delete",
        "console:smart:analyze",
        # 会话记录（对话页「会话记录」面板 + 历史页）
        "console:session:query",
        "console:session:write",
        # 会话工具（原型「工具」页）
        "console:tool:query",
        "console:tool:create",
        "console:tool:update",
        "console:tool:delete",
        # 前台设置（spec 2026-11-28）
        "console:settings:query",
        "console:settings:write",
        # 模型与服务快照（2026-11-29 注册快照迁移引入）
        "console:model:query",
        "console:model:write",
        "console:model:sync",
        "console:service:query",
        "console:service:write",
        # 管线模板（设计 2026-12-01 §5.3）：query=admin+operator，write=仅 admin
        "console:pipeline-template:query",
        "console:pipeline-template:write",
    }
    assert PERMISSION_ROLES["console:cluster:switch"] == frozenset({"admin", "operator"})
    assert PERMISSION_ROLES["console:cluster:create"] == frozenset({"admin"})
    assert PERMISSION_ROLES["console:machine:query"] == frozenset({"admin", "operator"})
    assert PERMISSION_ROLES["console:machine:delete"] == frozenset({"admin"})
    assert PERMISSION_ROLES["console:pipeline-template:query"] == frozenset({"admin", "operator"})
    assert PERMISSION_ROLES["console:pipeline-template:write"] == frozenset({"admin"})


def test_unknown_permission_code_raises_at_factory_time():
    with pytest.raises(RuntimeError):
        require_permission("console:cluster:teleport")


def test_operator_passes_query_switch_and_fails_create():
    ensure_permission("console:cluster:query", CurrentUser(username="op", role="operator"))
    ensure_permission("console:cluster:switch", CurrentUser(username="op", role="operator"))
    with pytest.raises(ApiError) as excinfo:
        ensure_permission("console:cluster:create", CurrentUser(username="op", role="operator"))
    assert excinfo.value.code == "forbidden"
    assert excinfo.value.status == 403


def test_client_role_fails_even_query():
    with pytest.raises(ApiError) as excinfo:
        ensure_permission("console:cluster:query", CurrentUser(username="c", role="client"))
    assert excinfo.value.code == "forbidden"