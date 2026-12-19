from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class CfgPipelineInstance(Base):
    """统一管线表（设计 2026-12-01 §5.3）：模板与非模板管线同表。

    - 非模板行（``is_template=False``）：每 profile 一行（``profile`` 唯一），
      是机器经 profile 回落链直接关联的管线——机器直接关联的都不是模板。
      ``base_version``/``revision`` 沿用原 pipe_draft 的草稿 CAS 语义；
      ``patch`` 是未提交的 R4 扁平参数补丁。
    - 模板行（``is_template=True``）：可命名的管线文档快照，``profile`` 恒为空，
      仅作配置来源；``template_id`` 恒为空。
    - 非模板行的 ``template_id`` 指向来源模板（可空）。
    """

    __tablename__ = "cfg_pipeline_instance"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_template: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    template_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    profile: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    # 模板场景标签（meeting/edge/visual/exp 等，0040 补列；非模板行恒为空）。
    scene: Mapped[str | None] = mapped_column(String(32), nullable=True)
    base_version: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    document: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    # 原 pipe_draft.patch（R4 扁平参数补丁）随行迁移（2026-12-01）。
    patch: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    # 末次编辑者：merge_pipe_draft / put_patch / update_if_revision 都会刷新（0037 补列）。
    updated_by: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

class CfgPipelineTemplate(Base):
    """完整 pipeline 模板：保存全量阶段配置，可在管线管理中直接应用。"""

    __tablename__ = "cfg_pipeline_template"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    scene: Mapped[str | None] = mapped_column(String(32), nullable=True)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    base_version: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    document: Mapped[dict | None] = mapped_column(JSON, nullable=True, default=dict)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    updated_by: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

# 兼容旧导入名；物理表与运行时统一使用配置模块模型。
PipePipeline = CfgPipelineInstance
