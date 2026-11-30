from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utcnow


class BasInstance(Base):
    """注册表：seed 幂等键是 instance_id；enabled/drain_requested 是运维开关，
    seed 永远不覆盖（spec §7）。"""

    __tablename__ = "bas_instance"
    __table_args__ = (UniqueConstraint("instance_id", name="uq_param_instance_instance_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    instance_id: Mapped[str] = mapped_column(String(64), nullable=False)
    base_url: Mapped[str] = mapped_column(String(255), nullable=False)
    weight: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # 声明容量：仅展示与偏差告警，永不参与分配（spec 决策 3）。
    max_sessions_hint: Mapped[int | None] = mapped_column(Integer, nullable=True)
    labels_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # 期望态落库，console 重启后 draining 保持（spec §6.2）。
    drain_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_by: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    # 集群归属（spec §2.2）：FK → bas_cluster.name（唯一身份键）。
    cluster_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("bas_cluster.name", name="fk_bas_instance_cluster_id_bas_cluster", ondelete="RESTRICT"),
        nullable=False,
        default="default",
        index=True,
    )
    # 0010 扩列：实例挂在机器下（spec §7.1）；心跳用 public_addr 反查 base_url 回填，
    # 未命中的实例保持空（machines 页呈现为「未绑定实例」）。
    machine_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("bas_machine.machine_id", name="fk_bas_instance_machine_id_bas_machine", ondelete="SET NULL"),
        nullable=True,
    )
