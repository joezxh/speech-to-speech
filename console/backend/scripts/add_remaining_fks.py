"""Add the remaining FK columns to models that still reference soft IDs.

Each entry is (filename, import_old, import_new, [(old_field_line, new_field_block), ...]).
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "app" / "models"

EDITS: dict[str, tuple[str, str, list[tuple[str, str]]]] = {
    "ops_proxy_metric.py": (
        "from sqlalchemy import DateTime, Integer, String",
        "from sqlalchemy import DateTime, ForeignKey, Integer, String",
        [(
            '    instance_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)',
            '    instance_id: Mapped[str] = mapped_column(\n'
            '        String(64),\n'
            '        ForeignKey("bas_instance.instance_id", name="fk_ops_proxy_metric_instance_id_bas_instance", ondelete="CASCADE"),\n'
            '        nullable=False,\n'
            '        index=True,\n'
            '    )',
        )],
    ),
    "ops_instance_metric.py": (
        "from sqlalchemy import DateTime, Integer, String",
        "from sqlalchemy import DateTime, ForeignKey, Integer, String",
        [(
            '    instance_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)',
            '    instance_id: Mapped[str] = mapped_column(\n'
            '        String(64),\n'
            '        ForeignKey("bas_instance.instance_id", name="fk_ops_instance_metric_instance_id_bas_instance", ondelete="CASCADE"),\n'
            '        nullable=False,\n'
            '        index=True,\n'
            '    )',
        )],
    ),
    "ops_instance_runtime.py": (
        "from sqlalchemy import JSON, DateTime, Integer, String, UniqueConstraint",
        "from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint",
        [(
            '    instance_id: Mapped[str] = mapped_column(String(64), nullable=False)',
            '    instance_id: Mapped[str] = mapped_column(\n'
            '        String(64),\n'
            '        ForeignKey("bas_instance.instance_id", name="fk_ops_instance_runtime_instance_id_bas_instance", ondelete="CASCADE"),\n'
            '        nullable=False,\n'
            '    )',
        )],
    ),
    "ops_allocator_lease.py": (
        "from sqlalchemy import DateTime, String",
        "from sqlalchemy import DateTime, ForeignKey, String",
        [(
            '    instance_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)',
            '    instance_id: Mapped[str] = mapped_column(\n'
            '        String(64),\n'
            '        ForeignKey("bas_instance.instance_id", name="fk_ops_allocator_lease_instance_id_bas_instance", ondelete="CASCADE"),\n'
            '        nullable=False,\n'
            '        index=True,\n'
            '    )',
        )],
    ),
    "ops_machine_command.py": (
        "from sqlalchemy import JSON, DateTime, Integer, String, UniqueConstraint",
        "from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint",
        [(
            '    machine_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)',
            '    machine_id: Mapped[str] = mapped_column(\n'
            '        String(64),\n'
            '        ForeignKey("bas_machine.machine_id", name="fk_ops_machine_command_machine_id_bas_machine", ondelete="CASCADE"),\n'
            '        nullable=False,\n'
            '        index=True,\n'
            '    )',
        )],
    ),
    "ops_token_metric.py": (
        "from sqlalchemy import DateTime, Float, Integer, String",
        "from sqlalchemy import DateTime, Float, ForeignKey, Integer, String",
        [
            (
                '    machine_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)',
                '    machine_id: Mapped[str] = mapped_column(\n'
                '        String(64),\n'
                '        ForeignKey("bas_machine.machine_id", name="fk_ops_token_metric_machine_id_bas_machine", ondelete="CASCADE"),\n'
                '        nullable=False,\n'
                '        index=True,\n'
                '    )',
            ),
            (
                '    workload_id: Mapped[int | None] = mapped_column(Integer, nullable=True)',
                '    workload_id: Mapped[int | None] = mapped_column(\n'
                '        Integer,\n'
                '        ForeignKey("ops_workload.id", name="fk_ops_token_metric_workload_id_ops_workload", ondelete="SET NULL"),\n'
                '        nullable=True,\n'
                '    )',
            ),
        ],
    ),
    "ops_backend_metric.py": (
        None,
        None,
        [],
    ),
}


def main() -> None:
    for filename, (imp_old, imp_new, fields) in EDITS.items():
        path = ROOT / filename
        text = path.read_text(encoding="utf-8")
        if imp_old and imp_new:
            assert imp_old in text, f"import not found in {filename}"
            text = text.replace(imp_old, imp_new, 1)
        for old, new in fields:
            assert old in text, f"field not found in {filename}: {old[:60]}"
            text = text.replace(old, new, 1)
        path.write_text(text, encoding="utf-8")
        print(f"updated {filename}")


if __name__ == "__main__":
    main()
