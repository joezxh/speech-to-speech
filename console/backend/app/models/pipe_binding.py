"""管线模板关联映射表（模板工作台，2026-12-03）。

- ``pipe_pipeline_model``：模板文档中每个阶段块（block）与模型卡片的绑定。
  ``params`` 是文档 ``blocks[bid].settings`` 的镜像（单一事实源在文档，
  绑定写入时回写文档并递增 revision）；``recommended`` 是推荐参数快照。
- ``pipe_pipeline_service``：模板与注册服务的绑定。``target`` 取
  ``@process``（进程级 endpoint）、block_id 或 node_id；``params`` 独立于
  文档存储（服务启动参数不进 pipeline 文档，不触发 revision）。

两表都随模板行级联删除；模型卡/服务被删除时绑定置空（SET NULL），
模板文档本身不受影响。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class CfgPipelineTemplateModel(Base):
    __tablename__ = "cfg_pipeline_template_model"
    __table_args__ = (
        UniqueConstraint("pipeline_id", "block_id", name="uq_pipe_pipeline_model_block"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pipeline_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("cfg_pipeline_template.id", name="fk_cfg_pipeline_template_model_pipeline_id_cfg_pipeline_template", ondelete="CASCADE"),
        nullable=False,
    )
    block_id: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    backend_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    model_id: Mapped[str | None] = mapped_column(
        String(128),
        ForeignKey("mdl_card.model_id", name="fk_pipe_pipeline_model_model_id_mdl_card", ondelete="SET NULL"),
        nullable=True,
    )
    params: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    recommended: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    capability_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict, server_default="{}")
    model_metadata_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    # 环节连通状态（vad/stt/llm/tts 启动期采集，2026-12-12）：online=连通正常，
    # offline=未配置/卡片缺失/探测失败。存量行经迁移 server_default 回填 offline。
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="offline", server_default="offline"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )


class CfgPipelineTemplateService(Base):
    __tablename__ = "cfg_pipeline_template_service"
    __table_args__ = (
        UniqueConstraint("pipeline_id", "target", name="uq_pipe_pipeline_service_target"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    pipeline_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("cfg_pipeline_template.id", name="fk_cfg_pipeline_template_service_pipeline_id_cfg_pipeline_template", ondelete="CASCADE"),
        nullable=False,
    )
    target: Mapped[str] = mapped_column(String(128), nullable=False)
    service_id: Mapped[str | None] = mapped_column(
        String(128),
        ForeignKey("mdl_service.service_id", name="fk_pipe_pipeline_service_service_id_mdl_service", ondelete="SET NULL"),
        nullable=True,
    )
    params: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    recommended: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

# 兼容旧导入名；绑定表统一指向 pipeline 模板。
PipePipelineModel = CfgPipelineTemplateModel
PipePipelineService = CfgPipelineTemplateService
