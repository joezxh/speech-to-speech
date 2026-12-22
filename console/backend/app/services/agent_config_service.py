"""agent 目标配置渲染与版本内核（A2 的后端，spec 2026-11-17 §7.2.3）。

复用 renderer_service.render_yaml 与 publish_flow_service 的 profile/目录加载，
不新写渲染器。落地载体是 `param_agent_config_version`（0010 迁移并入的表，
主键 (machine_id, config_version)，按机保留最近 N=5 版由调用方环形覆盖）。

profile 回落顺序（§7.2.3 D1）：机器 profile → 集群 baseline_profile → prod。
"""

from __future__ import annotations

import hashlib
import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.db.base import utcnow
from app.models.bas_machine import BasMachine
from app.models.cfg_machine_config import CfgAgentConfigVersion, CfgMachineDraft
from app.models.bas_cluster import BasCluster
from app.models.pipe_binding import CfgPipelineTemplateModel
from app.models.pipe_pipeline import CfgPipelineInstance
from app.repositories import mdl_registry_repository
from app.repositories.cfg_machine_config_repository import CfgMachineConfigRepository
from app.repositories.bas_machine_repository import BasMachineRepository
from app.schemas.common import iso_utc
from app.services import layout_service as layout
from app.services import publish_flow_service, renderer_service

DEFAULT_PROFILE = "prod"
# 快照环形保留版数（Task 6 的 A4 ack 也写这张表；超出即删最旧）。
RETAINED_VERSIONS = 5

# 密钥类键的识别（11-17 设计 §5.2）。2026-12-17 起**分发路径不再过滤密钥**：
# env 绑定参数（API_KEY / BASE_URL 等）要经本通道写进目标机 `.env`，下发物必须
# 带真值。过滤只留在 agent 回报路径（report_values），避免把凭据回写进
# cfg_machine_value 落库。
_SECRET_PATTERN = re.compile(r"(secret|token|password|passwd|api[_-]?key)", re.IGNORECASE)


def secret_keys_filtered(values: dict) -> dict:
    return {key: value for key, value in values.items() if not _SECRET_PATTERN.search(key)}


def _etag(yaml_text: str, env_text: str = "") -> str:
    """内容寻址：版本号递增但内容不变时 etag 保持稳定（If-None-Match 才能命中 304）。

    yaml 与 env **联合**寻址：只改了一个 `.env` 键也必须换 etag，否则 agent 会
    收到 304 而漏掉这次变更。
    """
    digest = hashlib.sha256((yaml_text + "\x00" + env_text).encode("utf-8")).hexdigest()[:12]
    return f'W/"cfg-{digest}"'


def _baseline_profile(db: Session, cluster_id: str) -> str:
    if cluster_id:
        row = db.scalar(select(BasCluster).where(BasCluster.name == cluster_id))
        if row is not None and row.baseline_profile:
            return row.baseline_profile
    return DEFAULT_PROFILE


def resolve_machine_profile(
    db: Session,
    machine: BasMachine,
    *,
    clusters: dict[str, BasCluster] | None = None,
) -> str:
    """机器的生效 profile（回落链 §7.2.3 D1：机器 → 集群基线 → prod）。

    统一管线表（设计 2026-12-01 §5.4）的机器↔管线关联推导与模板引用
    machine_count 都经此函数计算；保留私有别名兼容既有调用点。

    ``clusters`` 让列表级聚合一次查库即可算出全部机器的 profile，
    避免逐机器再查一次集群表。
    """
    if machine.profile:
        return machine.profile
    if clusters is not None:
        row = clusters.get(machine.cluster_id or "")
        if row is not None and row.baseline_profile:
            return row.baseline_profile
        return DEFAULT_PROFILE
    return _baseline_profile(db, machine.cluster_id)


_resolve_profile = resolve_machine_profile  # 兼容别名


def _machine_row(db: Session, machine_id: str) -> BasMachine:
    row = BasMachineRepository(db).get(machine_id)
    if row is None:
        raise KeyError(machine_id)
    return row


def _coerce_draft(value: str, entry) -> object:
    """draft 列按字符串存；渲染前按目录 entry.type 转回原生类型。

    转型失败时保留原字符串——错误的值交给 refused/校验去拒绝，不静默吞掉。
    """
    if entry is None or not isinstance(value, str):
        return value
    kind = entry.type
    try:
        if kind in ("int", "integer"):
            return int(value)
        if kind in ("float", "number"):
            return float(value)
    except ValueError:
        return value
    if kind in ("bool", "boolean"):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return value


def peek_version(db: Session, machine_id: str) -> int:
    """当前最大下发版本；从未渲染过 → 0。"""
    current = db.scalar(
        select(func.max(CfgAgentConfigVersion.config_version)).where(
            CfgAgentConfigVersion.machine_id == machine_id
        )
    )
    return int(current or 0)


def _enrich_refused(refused: list[dict[str, str]], known: dict) -> list[dict[str, str]]:
    """给 refused 项补上 catalog 的 backend 归属，供前端按 stage/backend 分组展示。"""
    enriched: list[dict[str, str]] = []
    for item in refused:
        entry = known.get(item.get("key", ""))
        backend = getattr(entry, "backend", None) if entry is not None else None
        enriched.append({**item, "backend": backend or ""})
    return enriched


def _render_document(
    db: Session,
    machine_id: str,
    *,
    patch: set[str] | None = None,
    source_text: str | None = None,
    source_env_text: str | None = None,
) -> tuple[str, str, str, list[dict[str, str]], list[str]]:
    """渲染核心（不落库、不 commit）：返回 (profile, yaml_text, env_text, refused, applied_keys)。

    patch（D6 行级下发）：只叠加指定键；None=全部草稿。
    source_text / source_env_text（回滚）：用 ack 快照全文作基底覆盖草稿，不再从
    配置档基底渲染。
    """
    machine = _machine_row(db, machine_id)
    profile = _resolve_profile(db, machine)

    known = publish_flow_service.entries()
    base = publish_flow_service.require_profile(profile)
    # live = 配置档基底（DB）现状；机器级草稿按键覆盖（draft 为空 = 纯基底渲染）。
    draft_rows = db.scalars(
        select(CfgMachineDraft).where(CfgMachineDraft.machine_id == machine_id)
    ).all()
    patches = {
        row.param_key: _coerce_draft(row.value, known.get(row.param_key))
        for row in draft_rows
        if patch is None or row.param_key in patch
    }

    applied: list[str] = []
    if source_text is not None:
        # ack 快照回滚：snapshot 就是曾经下发成功的全文，直接复用。
        text, env_text, refused = source_text, (source_env_text or ""), []
    else:
        _validate_profile_capabilities(db, profile, patches)
        yaml_patches, env_patches = renderer_service.split_patches(patches, known)
        text, applied_yaml, refused = renderer_service.render_yaml(base, profile, yaml_patches, known)
        base_env_text = publish_flow_service.env_text_from_pairs(
            publish_flow_service.require_profile_env(profile)
        )
        env_text, applied_env = renderer_service.render_env(base_env_text, env_patches)
        applied = [*applied_yaml, *applied_env]
    refused = _enrich_refused(refused, known)
    return profile, text, env_text, refused, applied


def render_target_detailed(
    db: Session,
    machine_id: str,
    *,
    patch: set[str] | None = None,
    source_text: str | None = None,
    source_env_text: str | None = None,
    strict: bool = True,
) -> tuple[int, str, str, str, list[dict[str, str]]]:
    """渲染机器目标配置并落版本快照。

    返回 ``(config_version, etag, yaml_text, env_text, refused)``。

    ``strict=True``（默认，既有语义）：refused 非空即抛 400，不落快照——调用方必须
    把非空 refused 视为渲染失败。``strict=False``（Agent ``partial=true`` 拉取）：
    refused 键被跳过、其余键正常渲染并落快照，refused 随返回值交给调用方告警。
    """
    _profile, text, env_text, refused, _applied = _render_document(
        db,
        machine_id,
        patch=patch,
        source_text=source_text,
        source_env_text=source_env_text,
    )
    if refused and strict:
        raise ApiError(
            "invalid_parameter",
            "some machine draft keys have no place in this profile's YAML",
            400,
            detail=refused,
        )

    version = peek_version(db, machine_id) + 1
    db.add(
        CfgAgentConfigVersion(
            machine_id=machine_id,
            config_version=version,
            yaml_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            yaml_text=text,
            env_text=env_text,
        )
    )
    _prune_old_versions(db, machine_id)
    db.commit()
    return version, _etag(text, env_text), text, env_text, refused


def render_target(
    db: Session,
    machine_id: str,
    *,
    patch: set[str] | None = None,
    source_text: str | None = None,
    source_env_text: str | None = None,
) -> tuple[int, str, str, str]:
    """严格渲染并落版本快照；返回 (config_version, etag, yaml_text, env_text)。

    兼容既有 4 元组调用方（deploy / 旧测试）；refused 非空时抛 400。
    需要 partial 模式或 refused 清单的新调用方用 :func:`render_target_detailed`。
    """
    version, etag, text, env_text, _refused = render_target_detailed(
        db,
        machine_id,
        patch=patch,
        source_text=source_text,
        source_env_text=source_env_text,
    )
    return version, etag, text, env_text


def preview_render(db: Session, machine_id: str) -> dict:
    """草稿渲染预检（P0-b）：只渲染、不落版本快照、不 commit。

    返回 ``{valid, profile, refused, applied_keys, draft_key_count}``。refused 项
    与 ``render_yaml`` 同源（key/reason），并补 backend 归属，供前端在保存/重载前
    展示「哪些键在当前 profile 下没有落点」并一键移除。
    """
    _profile, _text, _env_text, refused, applied = _render_document(
        db, machine_id, patch=None, source_text=None, source_env_text=None
    )
    draft_key_count = len(
        db.scalars(
            select(CfgMachineDraft).where(CfgMachineDraft.machine_id == machine_id)
        ).all()
    )
    return {
        "valid": not refused,
        "profile": _profile,
        "refused": refused,
        "applied_keys": sorted(applied),
        "draft_key_count": draft_key_count,
    }


def _validate_profile_capabilities(db: Session, profile: str, patches: dict) -> None:
    """渲染前按 profile 的模型绑定校验能力组合；未声明能力的旧模型自动跳过。"""
    from app.services import model_capability  # noqa: PLC0415

    row = db.scalar(
        select(CfgPipelineInstance).where(
            CfgPipelineInstance.profile == profile,
            CfgPipelineInstance.is_template.is_(False),
        )
    )
    if row is None:
        return
    bindings = db.scalars(select(CfgPipelineTemplateModel).where(CfgPipelineTemplateModel.pipeline_id == row.id)).all()
    for binding in bindings:
        if not binding.model_id:
            continue
        card = mdl_registry_repository.get_card(db, binding.model_id)
        if card is None:
            continue
        params = {**(binding.params or {}), **patches}
        model_capability.validate_params(card, binding.kind or "", params, db)


def _prune_old_versions(db: Session, machine_id: str) -> None:
    """按机保留最近 RETAINED_VERSIONS 版（环形覆盖）。"""
    rows = db.scalars(
        select(CfgAgentConfigVersion)
        .where(CfgAgentConfigVersion.machine_id == machine_id)
        .order_by(CfgAgentConfigVersion.config_version.desc())
        .offset(RETAINED_VERSIONS)
    ).all()
    for stale in rows:
        db.delete(stale)


# ---- A2：拉取（If-None-Match → 304） --------------------------------------


def latest_snapshot(db: Session, machine_id: str) -> CfgAgentConfigVersion | None:
    return db.scalar(
        select(CfgAgentConfigVersion)
        .where(CfgAgentConfigVersion.machine_id == machine_id)
        .order_by(CfgAgentConfigVersion.config_version.desc())
    )


def pull(
    db: Session,
    machine_id: str,
    if_none_match: str,
    *,
    partial: bool = False,
) -> tuple[dict | None, int, str]:
    """返回 (data, status, etag)。命中当前 etag → (None, 304, 当前 etag)，不渲染不递增。

    版本号只在内容变化时递增：agent 每轮都带 If-None-Match，未变更的轮询
    不会把快照环形滚掉。etag 覆盖 yaml + env 联合内容——只改 `.env` 也会换 etag。

    ``partial=True``（P0-b，Agent 机器通道使用）：refused 键不再让整次拉取 400，
    而是跳过这些键、正常渲染其余配置，并在 data 里附带 ``refused``（结构化清单，
    与 400 detail 同形且补 backend）和 ``warnings``（人类可读字符串）。
    """
    snapshot = latest_snapshot(db, machine_id)
    if snapshot is not None and if_none_match:
        current = _etag(snapshot.yaml_text, snapshot.env_text or "")
        if if_none_match.strip() == current:
            return None, 304, current
    if partial:
        version, etag, text, env_text, refused = render_target_detailed(
            db, machine_id, strict=False
        )
    else:
        version, etag, text, env_text = render_target(db, machine_id)
        refused = []
    fresh = latest_snapshot(db, machine_id)
    rendered_at = iso_utc(fresh.rendered_at) if fresh is not None else ""
    data = {
        "config_version": version,
        "etag": etag,
        "yaml_text": text,
        # 目标机 `.env` 全文（含密钥）；agent 侧原子写目标 env 文件。
        "env_text": env_text,
        "rendered_at": rendered_at,
    }
    if partial:
        data["refused"] = refused
        data["warnings"] = [
            f"{item.get('key')}: {item.get('reason')}" for item in refused
        ]
    return data, 200, etag


# ---- A3：回报（漂移源） ----------------------------------------------------


def _expected_values(db: Session, machine: BasMachine, keys: list[str]) -> dict:
    """live 期望值：配置档基底（DB）现状中各键当前所在位置的值。"""
    profile = _resolve_profile(db, machine)
    base = publish_flow_service.require_profile(profile)
    known = publish_flow_service.entries()
    expected: dict[str, object] = {}
    for key in keys:
        entry = known.get(key)
        if entry is None:
            continue
        located, _reason = layout.locate(base, profile, entry)
        if located is None:
            continue
        node: object = base
        try:
            for part in located:
                node = node[part]  # type: ignore[index]
        except (KeyError, IndexError, TypeError):
            continue
        expected[key] = node
    return expected


def _values_equal(expected: object, actual: object) -> bool:
    try:
        return float(expected) == float(actual)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        pass
    lhs, rhs = str(expected).strip().lower(), str(actual).strip().lower()
    if lhs in ("true", "false") or rhs in ("true", "false"):
        return lhs == rhs
    return lhs == rhs


def report_values(db: Session, machine_id: str, config_version: int, values: dict) -> dict:
    """A3：values 逐键 upsert 进 param_machine_config，返回 {accepted, drift_count}。"""
    machine = _machine_row(db, machine_id)
    filtered = secret_keys_filtered(values)
    expected = _expected_values(db, machine, list(filtered))
    drift_count = sum(
        1 for key, value in filtered.items() if key in expected and not _values_equal(expected[key], value)
    )
    CfgMachineConfigRepository(db).upsert_report(machine_id, filtered)
    return {"accepted": True, "drift_count": drift_count}


# ---- A4：确认（ack） -------------------------------------------------------


def ack(db: Session, machine_id: str, config_version: int, ok: bool, error: str | None) -> dict:
    """A4：ok=false 的版本不留快照（从环形中剔除）；ok=true 的保留。

    快照本身在 render_target 时已落行——ack 只决定它去留。
    """
    row = db.get(CfgAgentConfigVersion, (machine_id, config_version))
    if not ok:
        if row is not None:
            db.delete(row)
            db.commit()
    elif row is not None and not row.yaml_hash.startswith("ack:"):
        # 回滚只能回到 ack 成功的版本（Task 22）：打标记，不新增表列。
        row.yaml_hash = "ack:" + row.yaml_hash
        db.commit()
    return {"accepted": True}
