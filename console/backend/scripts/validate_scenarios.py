"""校验 scenarios.yaml 与参数目录（console 数据库）一致（CI 闸，Task 19）。

2026-12-17 起参数目录唯一来源是数据库 `meta_catalog_entry`（`catalog_service.load()`）；
`--catalog` 仍可用——它把该 YAML 灌进临时库再校验（注入坏数据 / 不连真库时用）。

失败即非零退出：场景键必须存在、choices 值合法、引用键必须有 product_baseline、
五个说明字段必须有 en/zh 双语。
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

import yaml

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent.parent
SCENARIOS = REPO / "docs" / "scenarios.yaml"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

os.environ.setdefault("JWT_SECRET_KEY", "scenarios-validator-placeholder-32b")

from app.services import catalog_service  # noqa: E402


def _seed_temp_db(catalog_path: Path) -> None:
    import app.models  # noqa: F401 - 注册表
    from app.db.base import Base
    from app.db.database import SessionLocal, engine, init_engine
    from app.services import meta_catalog_seed

    url = f"sqlite:///{Path(tempfile.mkdtemp(prefix='scenarios-validate-')) / 'catalog.sqlite3'}"
    init_engine(url)
    Base.metadata.create_all(engine)
    with SessionLocal() as session:
        meta_catalog_seed.seed_from_yaml(session, catalog_path, reset=True)


def validate(scenarios_path: Path) -> list[str]:
    errors: list[str] = []
    try:
        catalog = catalog_service.load()
    except catalog_service.CatalogError as exc:
        return [f"参数目录不可用：{exc}"]
    index = catalog.by_key()
    document = yaml.safe_load(scenarios_path.read_text(encoding="utf-8"))
    scenarios = document.get("scenarios") if isinstance(document, dict) else None
    if not isinstance(scenarios, dict):
        return ["scenarios.yaml 缺 scenarios 映射"]
    expected = {"latency", "slow", "edge", "mix"}
    if set(scenarios) != expected:
        errors.append(f"场景名应为 {sorted(expected)}，实际 {sorted(scenarios)}")
    for name, scenario in scenarios.items():
        if not isinstance(scenario, dict):
            errors.append(f"{name}: 场景不是映射")
            continue
        for field in ("note", "why", "gain", "cost", "risk"):
            value = scenario.get(field)
            if not isinstance(value, dict) or set(value) != {"en", "zh"}:
                errors.append(f"{name}.{field}: 缺 en/zh 双语")
        for patch in scenario.get("patches") or []:
            key = patch.get("key")
            entry = index.get(key)
            if entry is None:
                errors.append(f"{name}: 键 {key} 不在参数目录")
                continue
            if entry.choices and str(patch.get("value")) not in entry.choices:
                errors.append(f"{name}: {key}={patch.get('value')} 不在 choices")
            if entry.product_baseline is None:
                errors.append(f"{name}: {key} 缺 product_baseline (N4)")
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--catalog",
        type=Path,
        default=None,
        help="可选：先把这个目录 YAML 灌进临时库再校验",
    )
    parser.add_argument("--scenarios", type=Path, default=SCENARIOS)
    args = parser.parse_args(argv)
    if args.catalog is not None:
        if not args.catalog.is_file():
            print(f"找不到参数目录：{args.catalog}")
            return 1
        _seed_temp_db(args.catalog)
    catalog_service.invalidate()
    errors = validate(args.scenarios)
    if errors:
        print(f"scenarios.yaml 校验失败（{len(errors)} 处）：")
        for error in errors:
            print(f"  - {error}")
        return 1
    print("scenarios.yaml 校验通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
