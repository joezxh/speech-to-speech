"""Rewrite ForeignKey() target table strings after the table rename."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "app" / "models"

TABLES = {
    "param_cluster": "bas_cluster", "param_instance": "bas_instance",
    "param_machine": "bas_machine", "callback_target": "cb_target",
    "param_session_record": "sess_record", "model_backend": "mdl_backend",
    "model_card": "mdl_card", "service_registry": "mdl_service",
    "param_lb_rule": "ops_lb_rule", "param_machine_workload": "ops_workload",
}


def main() -> None:
    changed = 0
    for p in ROOT.glob("*.py"):
        text = p.read_text(encoding="utf-8")
        updated = text
        for old, new in sorted(TABLES.items(), key=lambda kv: -len(kv[0])):
            updated = re.sub(
                rf"(ForeignKey\(\s*[\"']){re.escape(old)}(\.)",
                rf"\g<1>{new}\g<2>",
                updated,
            )
        if updated != text:
            p.write_text(updated, encoding="utf-8")
            changed += 1
            print(f"fixed FK refs in {p.name}")
    print(f"total {changed} files")


if __name__ == "__main__":
    main()
