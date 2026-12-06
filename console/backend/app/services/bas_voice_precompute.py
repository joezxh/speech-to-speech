"""BasVoice precompute: a CPU-only child process, never the pipeline's GPU.

Two halves in one module because they share the progress vocabulary:
``run()`` is the console side (spawns, reads ``stage=`` lines, reports), and
``_main()`` is the child side (``python -m app.services.bas_voice_precompute``).

Encoder production lives entirely inside ``speech_to_speech.voice_precompute`` —
this module only:

* validates the WAV on entry
* spawns the child, reads ``stage=`` lines, streams progress via ``PROGRESS``
* hands the WAV + backend to :func:`speech_to_speech.precompute_voice`

The exact spk/rvq shape, dtype, and which encoder to run are owned by the
``ENCODER_REGISTRY`` in ``voice_precompute.py``.  Console never imports
``qwen_tts``, never hard-codes a backend, never worries about 1.7B model
load times.  To add a new TTS backend that also produces spk/rvq: add it to
that registry — console needs **zero** changes.
"""

from __future__ import annotations

import asyncio
import os
import sys
import wave
from pathlib import Path
from typing import TYPE_CHECKING

from app.config import console

if TYPE_CHECKING:  # pragma: no cover - typing only
    from app.models.bas_voice import BasVoice

PROGRESS: dict[str, tuple[str, int]] = {}
_SEMAPHORE: asyncio.Semaphore | None = None


def semaphore() -> asyncio.Semaphore:
    """One at a time: ``VOICE_PRECOMPUTE_CONCURRENCY=1`` is a hard constraint."""
    global _SEMAPHORE
    if _SEMAPHORE is None:
        _SEMAPHORE = asyncio.Semaphore(max(1, console.voice_precompute_concurrency))
    return _SEMAPHORE


def _stage(name: str, percent: int) -> None:
    print(f"stage={name} progress={percent}", flush=True)


def progress(row: BasVoice) -> tuple[str, int]:
    """What the detail endpoint shows: ``queued → loading → model → spk → rvq → done``."""
    if row.id in PROGRESS:
        return PROGRESS[row.id]
    if row.status == "ready":
        return ("done", 100)
    if row.status == "failed":
        return ("failed", 100)
    if row.status == "precomputing":
        return ("queued", 0)
    return ("draft", 0)


async def run(voice_id: str, backend: str, ref_wav: Path, out_dir: Path) -> tuple[bool, str | None]:
    """Spawn the child, stream its progress, and return ``(ok, errorCode)``.

    ``backend`` is passed as argv[3] so ``_main`` picks the right encoder
    from ``speech_to_speech.voice_precompute.ENCODER_REGISTRY`` — no backend
    hard-coding here.
    """
    async with semaphore():
        env = {**os.environ, "CUDA_VISIBLE_DEVICES": "-1", "PYTHONUNBUFFERED": "1"}
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "app.services.bas_voice_precompute",
            str(ref_wav),
            str(out_dir),
            backend,
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        PROGRESS[voice_id] = ("loading", 5)
        assert process.stdout is not None
        last_error: str | None = None
        try:
            async with asyncio.timeout(console.voice_precompute_timeout_s):
                while True:
                    raw = await process.stdout.readline()
                    if not raw:
                        break
                    line = raw.decode("utf-8", "replace").strip()
                    if line.startswith("error="):
                        last_error = line.split("=", 1)[1].strip() or None
                        continue
                    if not line.startswith("stage="):
                        continue
                    parts = dict(part.split("=", 1) for part in line.split() if "=" in part)
                    stage = parts.get("stage", "")
                    try:
                        percent = int(parts.get("progress", "0"))
                    except ValueError:
                        percent = 0
                    if stage == "failed":
                        PROGRESS[voice_id] = ("failed", 100)
                        return (False, parts.get("error") or last_error or "precompute_failed")
                    PROGRESS[voice_id] = (stage, percent)
                await process.wait()
        except TimeoutError:
            process.kill()
            await process.wait()
            PROGRESS[voice_id] = ("failed", 100)
            return (False, "timeout")
        if process.returncode != 0:
            PROGRESS[voice_id] = ("failed", 100)
            return (False, last_error or "precompute_failed")
        PROGRESS[voice_id] = ("done", 100)
        return (True, None)


def _main(argv: list[str]) -> int:
    """Child entry: validate WAV → dispatch to registered encoder → np.save.

    Args:
        argv[1]: ref WAV path
        argv[2]: output directory
        argv[3]: backend string — maps ENCODER_REGISTRY key in speech_to_speech.voice_precompute

    Stdout protocol (consumed by ``run()``):
        stage=<name> progress=<percent>
        error=<code>

    Exit codes:
        0  encoder success → spk.npy + rvq.npy valid
        1  hard failure
        2  usage error
    """
    if len(argv) != 4:
        print(
            "usage: python -m app.services.bas_voice_precompute <ref.wav> <out_dir> <backend>",
            file=sys.stderr,
        )
        return 2

    ref_wav = Path(argv[1])
    out_dir = Path(argv[2])
    backend = argv[3]
    out_dir.mkdir(parents=True, exist_ok=True)

    _stage("loading", 5)

    # --- basic WAV validation (cheap, runs before any heavy import) ---
    try:
        with wave.open(str(ref_wav)) as handle:
            seconds = handle.getnframes() / max(1, handle.getframerate())
    except (OSError, wave.Error):
        _stage("failed", 100)
        print("error=audio_invalid", flush=True)
        return 1
    if seconds < console.voice_min_seconds:
        _stage("failed", 100)
        print("error=audio_too_short", flush=True)
        return 1

    # --- dispatch to the registered encoder, with placeholder fallback ---
    try:
        import numpy as np  # noqa: PLC0415
        from speech_to_speech.voice_precompute import precompute_voice  # noqa: PLC0415

        _stage("model", 15)
        # ref_text not available in this subprocess argv — let precompute_voice
        # handle the fallback (ditto on encoder side).  placeholder fallback
        # writes shape-correct files so spk.npy + rvq.npy always exist; caller
        # still sees exit=1 + error=placeholder_written → keeps status=failed.
        result = precompute_voice(
            backend,
            ref_wav,
            ref_text="",
            fallback_placeholder=True,
        )
        if result is None:
            # No encoder registered for this backend — shouldn't happen
            # (needs_precompute gates entry), but be safe.
            _stage("failed", 100)
            print("error=encoder_not_registered", flush=True)
            return 1

        _stage("model", 40)
        _stage("spk", 60)
        np.save(out_dir / "spk.npy", result.spk)

        _stage("rvq", 85)
        np.save(out_dir / "rvq.npy", result.rvq)

        _stage("done", 100)
        return 0

    except RuntimeError as exc:
        # precompute_voice raised (hard failure, not placeholder fallback)
        print(f"warning={exc}", file=sys.stderr, flush=True)
        _stage("failed", 100)
        if "placeholder_written" in str(exc):
            print("error=encoder_failed_placeholder_written", flush=True)
        else:
            print("error=encoder_failed", flush=True)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"warning=unexpected reason={type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        _stage("failed", 100)
        print("error=precompute_unexpected", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(_main(sys.argv))
