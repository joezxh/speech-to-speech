"""Inventory class/def declarations, write to a file for planning."""
from __future__ import annotations

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
OUT = Path(r"d:\work\qwen-audio-agent\speech-to-speech-src\docs\superpowers\specs\2026-11-29-console-symbols-inventory.md")
PATTERN = re.compile(r"^(class|def|async def)\s+(\w+)", re.MULTILINE)

lines: list[str] = []
for sub in ("models", "repositories", "schemas", "services", "routers"):
    root = BACKEND / "app" / sub
    lines.append(f"\n===== {sub.upper()} =====")
    for path in sorted(root.rglob("*.py")):
        if path.name == "__init__.py":
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        names = PATTERN.findall(text)
        if not names:
            continue
        rel = path.relative_to(BACKEND).as_posix()
        rendered = ", ".join(f"{kind}:{name}" for kind, name in names)
        lines.append(f"{rel} :: {rendered}")

OUT.write_text("\n".join(lines), encoding="utf-8")
print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
