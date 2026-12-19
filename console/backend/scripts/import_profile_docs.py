"""把盘上的配置档基底文件导入 `cfg_profile_doc`（参数唯一来源 DB 化的种子步骤）。

运行时渲染基底只读 `cfg_profile_doc`；`config/<profile>.yaml` 与 `<profile>.env`
降级为**首次导入种子**，本脚本是唯一的搬运工。

用法（cwd = console/backend）：

    # 扫描部署目录（默认取 console.param_config_dir，可用 --dir 覆盖）：
    python scripts/import_profile_docs.py --dir ../../config/split-2b

    # 显式指定条目（可重复）：
    python scripts/import_profile_docs.py \
        --entry prod=../../config/split-2b/prod.yaml \
        --env-entry prod=../../config/split-2b/prod.env

    # 只看会发生什么：
    python scripts/import_profile_docs.py --dir ../../config/split-2b --dry-run

语义：
- 已存在的 profile 默认**不覆盖**（防止一次误操作冲掉线上正在生效的基底），
  需要刷新时显式加 `--force`。
- `--dry-run` 只解析与比对，不开事务不写库。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    # 允许从仓库任意位置调用：app 包在 console/backend 下。
    sys.path.insert(0, str(_BACKEND))


def _parse_entry(raw: str) -> tuple[str, Path]:
    if "=" not in raw:
        raise argparse.ArgumentTypeError(f"需要 NAME=PATH 形态，收到 {raw!r}")
    name, _, path = raw.partition("=")
    name = name.strip()
    if not name:
        raise argparse.ArgumentTypeError(f"profile 名不能为空：{raw!r}")
    return name, Path(path.strip())


def _load_document(path: Path) -> dict[str, Any]:
    document = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(document, dict):
        raise ValueError(f"{path} 顶层不是映射")
    return document


def _load_env(path: Path) -> dict[str, str]:
    from app.services.renderer_service import parse_env

    return parse_env(path.read_text(encoding="utf-8"))


def _scan(directory: Path) -> list[tuple[str, Path, Path | None]]:
    """目录里的每个 `<profile>.yaml` 一条，同名 `<profile>.env` 作为它的 env。"""
    found: list[tuple[str, Path, Path | None]] = []
    for yaml_path in sorted(directory.glob("*.yaml")):
        env_path = yaml_path.with_suffix(".env")
        found.append((yaml_path.stem, yaml_path, env_path if env_path.is_file() else None))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", type=Path, default=None, help="扫描目录（默认 console.param_config_dir）")
    parser.add_argument(
        "--entry",
        action="append",
        default=[],
        type=_parse_entry,
        metavar="NAME=PATH",
        help="显式导入一条基底 YAML（可重复）",
    )
    parser.add_argument(
        "--env-entry",
        action="append",
        default=[],
        type=_parse_entry,
        metavar="NAME=PATH",
        help="显式指定某 profile 的基底 .env（可重复）",
    )
    parser.add_argument("--force", action="store_true", help="覆盖已存在的 profile")
    parser.add_argument("--dry-run", action="store_true", help="只解析与比对，不写库")
    args = parser.parse_args(argv)

    from app.config import console

    env_by_profile = {name: path for name, path in args.env_entry}

    if args.entry:
        wanted = [(name, path, None) for name, path in args.entry]
    else:
        directory = args.dir or Path(console.param_config_dir)
        if not directory.is_dir():
            print(f"扫描目录不存在：{directory}", file=sys.stderr)
            return 2
        wanted = _scan(directory)

    # 显式 --env-entry 优先于扫描时按同名 .env 推断出来的路径。
    wanted = [(name, yaml_path, env_by_profile.get(name) or env_path) for name, yaml_path, env_path in wanted]

    if not wanted:
        print("没有可导入的配置档", file=sys.stderr)
        return 2

    # 先在库外把全部条目解析完：一条坏文件不该让前半批已经落库。
    parsed: list[tuple[str, dict[str, Any], dict[str, str], str]] = []
    for name, yaml_path, env_path in wanted:
        if not yaml_path.is_file():
            print(f"[{name}] 基底 YAML 不存在：{yaml_path}", file=sys.stderr)
            return 2
        try:
            document = _load_document(yaml_path)
        except (OSError, yaml.YAMLError, ValueError) as exc:
            print(f"[{name}] 解析 {yaml_path} 失败：{exc}", file=sys.stderr)
            return 2
        env: dict[str, str] = {}
        if env_path is not None and env_path.is_file():
            try:
                env = _load_env(env_path)
            except OSError as exc:
                print(f"[{name}] 读取 {env_path} 失败：{exc}", file=sys.stderr)
                return 2
        source = f"{yaml_path.as_posix()}" + (f" + {env_path.as_posix()}" if env_path else "")
        parsed.append((name, document, env, source))

    if args.dry_run:
        for name, document, env, source in parsed:
            print(f"[dry-run] {name}: {len(document)} 个顶层键 / {len(env)} 个 env 键 ← {source}")
        return 0

    from app.db.database import SessionLocal
    from app.models.cfg_profile_doc import CfgProfileDoc

    written = skipped = 0
    with SessionLocal() as session:
        for name, document, env, source in parsed:
            row = session.get(CfgProfileDoc, name)
            if row is not None and not args.force:
                print(f"[skip] {name} 已存在（source={row.source}）；加 --force 覆盖")
                skipped += 1
                continue
            if row is None:
                row = CfgProfileDoc(profile=name)
                session.add(row)
            row.document = document
            row.env = env
            row.source = source
            written += 1
            print(f"[write] {name} ← {source}")
        session.commit()
    print(f"完成：写入 {written} 条，跳过 {skipped} 条")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
