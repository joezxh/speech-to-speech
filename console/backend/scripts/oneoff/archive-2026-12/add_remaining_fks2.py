"""Second batch of remaining FK additions."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "app" / "models"

EDITS: dict[str, tuple[list[tuple[str, str]], list[tuple[str, str]]]] = {
    "ops_backend_metric.py": (
        [("from sqlalchemy import DateTime, Integer, String",
          "from sqlalchemy import DateTime, ForeignKey, Integer, String")],
        [('    machine_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)',
          '    machine_id: Mapped[str] = mapped_column(\n'
          '        String(64),\n'
          '        ForeignKey("bas_machine.machine_id", name="fk_ops_backend_metric_machine_id_bas_machine", ondelete="CASCADE"),\n'
          '        nullable=False,\n'
          '        index=True,\n'
          '    )')],
    ),
    "ops_turn_latency.py": (
        [("from sqlalchemy import DateTime, Float, Integer, String",
          "from sqlalchemy import DateTime, Float, ForeignKey, Integer, String")],
        [
            ('    machine_id: Mapped[str | None] = mapped_column(String(64), nullable=True)',
             '    machine_id: Mapped[str | None] = mapped_column(\n'
             '        String(64),\n'
             '        ForeignKey("bas_machine.machine_id", name="fk_ops_turn_latency_machine_id_bas_machine", ondelete="SET NULL"),\n'
             '        nullable=True,\n'
             '    )'),
            ('    instance_id: Mapped[str | None] = mapped_column(String(64), nullable=True)',
             '    instance_id: Mapped[str | None] = mapped_column(\n'
             '        String(64),\n'
             '        ForeignKey("bas_instance.instance_id", name="fk_ops_turn_latency_instance_id_bas_instance", ondelete="SET NULL"),\n'
             '        nullable=True,\n'
             '    )'),
        ],
    ),
    "ops_lb.py": (
        [("from sqlalchemy import Boolean, DateTime, Integer, String, UniqueConstraint",
          "from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint")],
        [
            ('    machine_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)',
             '    machine_id: Mapped[str | None] = mapped_column(\n'
             '        String(64),\n'
             '        ForeignKey("bas_machine.machine_id", name="fk_ops_lb_affinity_machine_id_bas_machine", ondelete="SET NULL"),\n'
             '        nullable=True,\n'
             '        index=True,\n'
             '    )'),
            ('    instance_id: Mapped[str | None] = mapped_column(String(64), nullable=True)',
             '    instance_id: Mapped[str | None] = mapped_column(\n'
             '        String(64),\n'
             '        ForeignKey("bas_instance.instance_id", name="fk_ops_lb_affinity_instance_id_bas_instance", ondelete="SET NULL"),\n'
             '        nullable=True,\n'
             '    )'),
            ('    rule_id: Mapped[int | None] = mapped_column(Integer, nullable=True)',
             '    rule_id: Mapped[int | None] = mapped_column(\n'
             '        Integer,\n'
             '        ForeignKey("ops_lb_rule.id", name="fk_ops_lb_affinity_rule_id_ops_lb_rule", ondelete="SET NULL"),\n'
             '        nullable=True,\n'
             '    )'),
        ],
    ),
    "pipe_turn_event.py": (
        [("from sqlalchemy import BigInteger, DateTime, Integer, JSON, String",
          "from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, JSON, String")],
        [('    instance_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)',
          '    instance_id: Mapped[str] = mapped_column(\n'
          '        String(64),\n'
          '        ForeignKey("bas_instance.instance_id", name="fk_pipe_turn_event_instance_id_bas_instance", ondelete="CASCADE"),\n'
          '        nullable=False,\n'
          '        index=True,\n'
          '    )')],
    ),
    "sess_record.py": (
        [("from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, LargeBinary, String, Text",
          "from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, LargeBinary, String, Text")],
        [
            ('    user_id: Mapped[str] = mapped_column(String(64), nullable=False, default="", index=True)',
             '    user_id: Mapped[str] = mapped_column(\n'
             '        String(64),\n'
             '        ForeignKey("bas_user.username", name="fk_sess_record_user_id_bas_user", ondelete="SET NULL"),\n'
             '        nullable=False,\n'
             '        default="",\n'
             '        index=True,\n'
             '    )'),
            ('    instance_id: Mapped[str] = mapped_column(String(100), nullable=False, default="")',
             '    instance_id: Mapped[str] = mapped_column(\n'
             '        String(100),\n'
             '        ForeignKey("bas_instance.instance_id", name="fk_sess_record_instance_id_bas_instance", ondelete="SET NULL"),\n'
             '        nullable=False,\n'
             '        default="",\n'
             '    )'),
        ],
    ),
    "mdl_service.py": (
        [("from sqlalchemy import JSON, DateTime, Integer, String, UniqueConstraint",
          "from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint")],
        [
            ('    machine_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")',
             '    machine_id: Mapped[str] = mapped_column(\n'
             '        String(64),\n'
             '        ForeignKey("bas_machine.machine_id", name="fk_mdl_service_machine_id_bas_machine", ondelete="SET NULL"),\n'
             '        nullable=False,\n'
             '        default="",\n'
             '    )'),
            ('    model_card_id: Mapped[str | None] = mapped_column(String(128), nullable=True)',
             '    model_card_id: Mapped[str | None] = mapped_column(\n'
             '        String(128),\n'
             '        ForeignKey("mdl_card.model_id", name="fk_mdl_service_model_card_id_mdl_card", ondelete="SET NULL"),\n'
             '        nullable=True,\n'
             '    )'),
        ],
    ),
}


def main() -> None:
    for filename, (imports, fields) in EDITS.items():
        path = ROOT / filename
        text = path.read_text(encoding="utf-8")
        for old, new in imports:
            if old in text:
                text = text.replace(old, new, 1)
        for old, new in fields:
            if old not in text:
                print(f"  WARN skip (not found) in {filename}: {old[:55]}")
                continue
            text = text.replace(old, new, 1)
        path.write_text(text, encoding="utf-8")
        print(f"updated {filename}")


if __name__ == "__main__":
    main()
