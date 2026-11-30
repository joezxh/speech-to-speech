"""Iteratively fix `from app.<pkg> import <module>` where <module> no longer
exists, using the actual module filenames present in that package."""
from __future__ import annotations

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
APP = BACKEND / "app"
TESTS = BACKEND / "tests"

# build a name -> file map per package from ACTUAL filenames
def module_names(pkg: str) -> set[str]:
    root = APP / pkg
    return {p.stem for p in root.glob("*.py") if p.name != "__init__.py"}


def main() -> None:
    renamed = 0
    for iteration in range(5):
        changed = 0
        for root in (APP, TESTS):
            for path in root.rglob("*.py"):
                if path.name.startswith(("rename_", "fix_", "inspect_")):
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                updated = text
                for pkg in ("services", "repositories", "routers", "models", "schemas"):
                    names = module_names(pkg)
                    # single or comma-separated imports, inline
                    pattern = re.compile(rf"from app\.{pkg} import ([A-Za-z_][A-Za-z0-9_, ]+)")
                    def repl(m: re.Match) -> str:
                        imported = [x.strip() for x in m.group(1).split(",")]
                        new = []
                        for name in imported:
                            if name and name not in names:
                                # guess: prefix added module
                                candidates = [n for n in names if n.endswith("_" + name) or name in n]
                                if len(candidates) == 1:
                                    name = candidates[0]
                                    nonlocal changed
                                    changed += 1
                            if name:
                                new.append(name)
                        return f"from app.{pkg} import " + ", ".join(new)
                    updated = pattern.sub(repl, updated)
                if updated != text:
                    path.write_text(updated, encoding="utf-8")
                    renamed += 1
        print(f"iteration {iteration}: fixed {changed} imports")
        if changed == 0:
            break


if __name__ == "__main__":
    main()
