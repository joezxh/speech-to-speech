"""参数名通用化一次性迁移工具（docs/scene/param-rename-map.md 的机器可读实现）。

用法（在仓库根目录执行）：
    python scripts/rename_params.py --code      # src/**.py + tests/**.py + scripts/**.py
    python scripts/rename_params.py --docs-md   # src/**.md + docs/**.md + docs/**.sql
    python scripts/rename_params.py --configs   # config/** + docs/scene/parameter-catalog.yaml
    python scripts/rename_params.py --extra     # deploy/** + examples/** + demo/** + console/backend
                                                # (app/tests .py，排除 alembic) + 根 README + compose
    python scripts/rename_params.py --all       # 以上全部

规则：整词正则替换（\\b旧名\\b → 新名），幂等（旧名替换后不再存在）。
排除：.run/、node_modules/、.venv/、param_schema.json（用 scripts/export_param_schema.py 重新生成）。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# 旧字段名 → 新字段名。整词匹配；新名不得是任何旧名的整词（已核对）。
RENAME_MAP: dict[str, str] = {
    # ── STT 共享组（→ stt_*）────────────────────────────────────────────
    "sense_voice_stt_model_name": "stt_model_name",
    "sense_voice_stt_device": "stt_device",
    "sense_voice_stt_language": "stt_language",
    "qwen3_asr_model_name": "stt_model_name",
    "qwen3_asr_device": "stt_device",
    "qwen3_asr_language": "stt_language",
    "parakeet_tdt_model_name": "stt_model_name",
    "parakeet_tdt_device": "stt_device",
    "parakeet_tdt_language": "stt_language",
    "parakeet_unified_model_name": "stt_model_name",
    "parakeet_unified_device": "stt_device",
    "parakeet_unified_language": "stt_language",
    "nemotron_streaming_model_name": "stt_model_name",
    "nemotron_streaming_device": "stt_device",
    "nemotron_streaming_language": "stt_language",
    "orukeet_model_name": "stt_model_name",
    "orukeet_device": "stt_device",
    "orukeet_language": "stt_language",
    "paraformer_stt_model_name": "stt_model_name",
    "paraformer_stt_device": "stt_device",
    "firered_asr2_aed_model_name": "stt_model_name",
    "firered_asr2_aed_device": "stt_device",
    "firered_asr2_aed_language": "stt_language",
    "faster_whisper_stt_model_name": "stt_model_name",
    "faster_whisper_stt_device": "stt_device",
    "mlx_audio_whisper_model_name": "stt_model_name",
    "openai_stt_base_url": "stt_base_url",
    "openai_stt_api_key": "stt_api_key",
    "openai_stt_model": "stt_model_name",
    "openai_stt_language": "stt_language",
    "openai_realtime_stt_base_url": "stt_base_url",
    "openai_realtime_stt_api_key": "stt_api_key",
    "openai_realtime_stt_model": "stt_model_name",
    "openai_realtime_stt_language": "stt_language",
    "vllm_realtime_stt_base_url": "stt_base_url",
    "vllm_realtime_stt_api_key": "stt_api_key",
    "vllm_realtime_stt_model": "stt_model_name",
    "dashscope_stt_model_name": "stt_model_name",
    "dashscope_stt_language": "stt_language",
    "dashscope_stt_api_key": "stt_api_key",
    "dashscope_stt_base_url": "stt_base_url",
    "zerogpu_stt_model_name": "stt_model_name",
    # ── TTS 共享组（→ tts_*）────────────────────────────────────────────
    "qwen3_tts_model_name": "tts_model_name",
    "qwen3_tts_device": "tts_device",
    "qwen3_tts_language": "tts_language",
    "firered_tts3_model_name": "tts_model_name",
    "firered_tts3_device": "tts_device",
    "firered_tts3_language": "tts_language",
    "kokoro_model_name": "tts_model_name",
    "kokoro_device": "tts_device",
    "kitten_model_name": "tts_model_name",
    "kitten_device": "tts_device",
    "cosyvoice_tts_model_name": "tts_model_name",
    "cosyvoice_tts_device": "tts_device",
    "facebook_mms_model_name": "tts_model_name",
    "facebook_mms_device": "tts_device",
    "omnivoice_model_name": "tts_model_name",
    "omnivoice_device": "tts_device",
    "omnivoice_language": "tts_language",
    "phonon_tts_model_name": "tts_model_name",
    "pocket_tts_model_name": "tts_model_name",
    "pocket_tts_device": "tts_device",
    "openai_tts_base_url": "tts_base_url",
    "openai_tts_api_key": "tts_api_key",
    "openai_tts_model": "tts_model_name",
    "openai_tts_language": "tts_language",
    "dashscope_tts_model": "tts_model_name",
    "dashscope_tts_api_key": "tts_api_key",
    "dashscope_tts_base_url": "tts_base_url",
    "minimax_tts_model": "tts_model_name",
    "minimax_tts_api_key": "tts_api_key",
    "minimax_tts_base_url": "tts_base_url",
    "drama3_model": "tts_model_name",
    "drama3_base_url": "tts_base_url",
    "irodori_model_name": "tts_model_name",
    "irodori_device": "tts_device",
    "voxcpm_tts_model_name": "tts_model_name",
    "voxcpm_tts_device": "tts_device",
    "zerogpu_tts_model_name": "tts_model_name",
    "zerogpu_tts_language": "tts_language",
    "chat_tts_device": "tts_device",
    # ── 否定前缀变体（--no_xxx 长名优先于下方裸名替换）────────────────
    "no_responses_api_disable_thinking": "no_disable_thinking",
    # ── LLM 共享组（裸名；catalog 展示键 llm.api_key 等）────────────────
    "responses_api_api_key": "api_key",
    "responses_api_base_url": "base_url",
    "responses_api_stream": "stream",
    "responses_api_reasoning_effort": "reasoning_effort",
    "responses_api_disable_thinking": "disable_thinking",
    "responses_api_request_timeout_s": "request_timeout_s",
    "dashscope_llm_model_name": "model_name",
    "dashscope_llm_api_key": "api_key",
    "dashscope_llm_base_url": "base_url",
    "dashscope_llm_stream": "stream",
    "dashscope_llm_request_timeout_s": "request_timeout_s",
    "anthropic_llm_model_name": "model_name",
    "anthropic_llm_api_key": "api_key",
    "anthropic_llm_stream": "stream",
    "anthropic_llm_request_timeout_s": "request_timeout_s",
    "audio_llm_model_name": "model_name",
    "audio_llm_base_url": "base_url",
    "audio_llm_stream": "stream",
    "moshi_llm_model_name": "model_name",
    "moshi_llm_device": "llm_device",
}

EXCLUDED_DIR_NAMES = {
    ".run", "node_modules", ".venv", "__pycache__", ".git", ".codebuddy",
    "alembic",  # 历史迁移不可变：0061 的 FIELD_RENAME 键必须保留旧名
    "seed_data",  # parameter_catalog.json 的 removed 段是旧名审计记录，不得改写
}
EXCLUDED_FILES = {"param_schema.json", "rename_params.py", "param-rename-map.md"}

_PATTERNS = [(re.compile(rf"\b{re.escape(old)}\b"), new) for old, new in RENAME_MAP.items()]


def _iter_files(targets: list[Path], suffixes: set[str]) -> list[Path]:
    files: list[Path] = []
    for target in targets:
        if target.is_file():
            if target.suffix in suffixes:
                files.append(target)
            continue
        for path in target.rglob("*"):
            if not path.is_file() or path.suffix not in suffixes:
                continue
            if EXCLUDED_DIR_NAMES.intersection(path.parts) or path.name in EXCLUDED_FILES:
                continue
            files.append(path)
    return sorted(set(files))


def _replace_in_file(path: Path) -> tuple[int, list[str]]:
    text = path.read_text(encoding="utf-8")
    hits: list[str] = []
    for pattern, new in _PATTERNS:
        text, count = pattern.subn(new, text)
        if count:
            hits.append(f"{pattern.pattern[2:-2]}->{new} x{count}")
    if hits:
        path.write_text(text, encoding="utf-8", newline="")
    return len(hits), hits


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--code", action="store_true", help="src/tests/scripts 的 .py")
    parser.add_argument("--docs-md", action="store_true", help="src 与 docs 的 .md/.sql")
    parser.add_argument("--configs", action="store_true", help="config/** 与 docs/scene/parameter-catalog.yaml")
    parser.add_argument("--extra", action="store_true", help="deploy/examples/demo/console-backend/根 README/compose")
    parser.add_argument("--all", action="store_true", help="以上全部")
    args = parser.parse_args()
    modes = [args.code, args.docs_md, args.configs, args.extra]
    if args.all:
        modes = [True, True, True, True]
    if not any(modes):
        parser.print_help()
        return 2

    jobs: list[tuple[str, list[Path], set[str]]] = []
    if args.code or args.all:
        jobs.append((
            "code",
            [REPO_ROOT / "src", REPO_ROOT / "tests", REPO_ROOT / "scripts"],
            {".py"},
        ))
    if args.docs_md or args.all:
        jobs.append((
            "docs-md",
            [REPO_ROOT / "src", REPO_ROOT / "docs"],
            {".md", ".sql"},
        ))
    if args.configs or args.all:
        jobs.append((
            "configs",
            [
                REPO_ROOT / "config",
                REPO_ROOT / "docs" / "scene" / "parameter-catalog.yaml",
            ],
            {".yaml", ".yml", ".env", ""},
        ))
    if args.extra or args.all:
        jobs.append((
            "extra",
            [
                REPO_ROOT / "deploy",
                REPO_ROOT / "examples",
                REPO_ROOT / "demo",
                REPO_ROOT / "console" / "backend" / "app",
                REPO_ROOT / "console" / "backend" / "tests",
                REPO_ROOT / "README.md",
                REPO_ROOT / "README-CN.md",
                REPO_ROOT / "docker-compose.llm-bundled.yml",
            ],
            {".py", ".md", ".yaml", ".yml", ".json", ".env", ".sql"},
        ))

    total_files = 0
    for mode, targets, suffixes in jobs:
        changed = 0
        for path in _iter_files(targets, suffixes):
            count, hits = _replace_in_file(path)
            if count:
                changed += 1
                print(f"[{mode}] {path.relative_to(REPO_ROOT)}: {'; '.join(hits)}")
        print(f"== [{mode}] files changed: {changed}")
        total_files += changed
    print(f"== total files changed: {total_files}")

    # 残留检查：任何目标范围内不应再有旧名整词出现
    leftover = 0
    check_targets = [REPO_ROOT / "src", REPO_ROOT / "tests", REPO_ROOT / "scripts", REPO_ROOT / "docs", REPO_ROOT / "config"]
    for path in _iter_files(check_targets, {".py", ".md", ".sql", ".yaml", ".yml", ".env"}):
        text = path.read_text(encoding="utf-8", errors="replace")
        for old in RENAME_MAP:
            if re.search(rf"\b{re.escape(old)}\b", text):
                print(f"LEFTOVER {old} in {path.relative_to(REPO_ROOT)}")
                leftover += 1
    print(f"== leftover old names: {leftover}")
    return 0 if leftover == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
