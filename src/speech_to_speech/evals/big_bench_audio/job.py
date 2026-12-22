"""HF Jobs entrypoint: configure the engine and retain its report and diagnostics."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from pathlib import Path

from speech_to_speech.evals.big_bench_audio.hub import ensure_private_dataset, slugify
from speech_to_speech.unified_settings import get_settings


def main() -> int:
    output = Path(get_settings().get_str("evals.big_bench_audio.report_dir", "/output"))
    output.mkdir(parents=True, exist_ok=True)
    label = get_settings().get_str("evals.big_bench_audio.label", get_settings().get_str("evals.big_bench_audio.job_id", "local"))
    name = slugify(label)
    server_log = output / f"{name}-server.log"
    # OpenAI-compatible clients read this environment variable; never put keys
    # into command-line arguments, printed commands, or report metadata.
    os.environ.setdefault("OPENAI_API_KEY", get_settings().get_str("integrations.providers.hf_token", ""))
    default_server = [
        "--stt",
        "parakeet-tdt",
        "--tts",
        "qwen3",
        "--qwen3_tts_backend",
        "ggml",
        "--llm_backend",
        "chat-completions",
        "--model_name",
        get_settings().get_str("evals.big_bench_audio.llm_model", "Qwen/Qwen3.5-9B:together"),
        "--responses_api_base_url",
        get_settings().get_str("evals.big_bench_audio.llm_base_url", "https://router.huggingface.co/v1"),
    ]
    args = [
        "run",
        "--spawn",
        "--spawn-log",
        str(server_log),
        "--subset",
        get_settings().get_str("evals.big_bench_audio.subset", "vibe"),
        "--label",
        label,
        "--out",
        str(output / f"{name}.json"),
    ]
    for yaml_path, flag in (
        ("evals.big_bench_audio.subset", "--limit"),
        ("evals.big_bench_audio.label", "--compare"),
        ("evals.big_bench_audio.push_to_hub", "--push-to-hub"),
    ):
        val = get_settings().get_str(yaml_path)
        if val:
            args.extend([flag, val])
    args.extend(shlex.split(get_settings().get_str("evals.big_bench_audio.eval_args", "")))
    server_args = shlex.split(get_settings().get_str("evals.big_bench_audio.serve_args")) if get_settings().get_str("evals.big_bench_audio.serve_args") else default_server
    completed = subprocess.run(
        [sys.executable, "-m", "speech_to_speech.evals.big_bench_audio", *args, "--", *server_args]
    )
    # Startup failures have no report; surface the log in Job logs and preserve
    # it in the private result repo as well as the report when configured.
    if server_log.exists():
        log = server_log.read_text(errors="replace")
        for yaml_key in ("integrations.providers.hf_token", "integrations.providers.openai_api_key", "evals.big_bench_audio.api_key"):
            val = get_settings().get_str(yaml_key)
            if val:
                log = log.replace(val, "<redacted>")
        server_log.write_text(log)
        if completed.returncode:
            print("\nServer log (last 100 lines):\n" + "\n".join(log.splitlines()[-100:]), flush=True)
        repo = get_settings().get_str("evals.big_bench_audio.push_to_hub")
        if repo:
            from huggingface_hub import HfApi

            api = HfApi()
            ensure_private_dataset(repo, api=api)
            api.upload_file(
                path_or_fileobj=server_log, path_in_repo=f"logs/{name}.log", repo_id=repo, repo_type="dataset"
            )
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
