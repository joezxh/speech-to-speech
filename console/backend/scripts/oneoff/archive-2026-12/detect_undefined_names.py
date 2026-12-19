"""Detect likely-undefined module-level names introduced by bulk renames.

Uses a simple scope-aware walk: collect every bound name (imports, assignments,
args, function/class defs, for/with targets, except aliases) and report Name
loads that look like module aliases (snake_case ending in a known suffix) but
are not bound anywhere in the file.
"""
from __future__ import annotations

import ast
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
SUFFIXES = ("_repository", "_service", "_indexer", "_writer", "_monitor", "_probe",
            "_registry", "_sync", "_catalog", "_counters", "_audit", "repository")


def main() -> None:
    hits: list[str] = []
    for root in (BACKEND / "app", BACKEND / "tests"):
        for path in root.rglob("*.py"):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError:
                continue
            bound: set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    for a in node.names:
                        bound.add(a.asname or a.name.split(".")[0])
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    bound.add(node.name)
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        for a in node.args.args + node.args.kwonlyargs:
                            bound.add(a.arg)
                        if node.args.vararg:
                            bound.add(node.args.vararg.arg)
                        if node.args.kwarg:
                            bound.add(node.args.kwarg.arg)
                elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                    bound.add(node.id)
                elif isinstance(node, ast.ExceptHandler) and node.name:
                    bound.add(node.name)
            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                    n = node.id
                    if n not in bound and n.endswith(SUFFIXES):
                        hits.append(f"{path.relative_to(BACKEND)}:{node.lineno}: {n}")
    print("\n".join(hits))
    print(f"TOTAL {len(hits)} suspicious unbound names")


if __name__ == "__main__":
    main()
