"""Update migration tests that assert legacy table names after upgrading to head."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "tests" / "unit"
FILES = [
    "test_migration_0006_clusters.py",
    "test_migration_0020_session_message_fields.py",
    "test_callback_models.py",
]
TABLES = {
    "param_cluster": "bas_cluster", "param_instance": "bas_instance",
    "param_session_message": "sess_message", "param_session_record": "sess_record",
    "callback_target": "cb_target", "callback_delivery_log": "cb_delivery_log",
    "ix_param_instance_cluster_id": "ix_bas_instance_cluster_id",
}


def main() -> None:
    for name in FILES:
        path = ROOT / name
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        updated = text
        for old, new in sorted(TABLES.items(), key=lambda kv: -len(kv[0])):
            updated = updated.replace(old, new)
        if updated != text:
            path.write_text(updated, encoding="utf-8")
            print(f"updated {name}")


if __name__ == "__main__":
    main()
