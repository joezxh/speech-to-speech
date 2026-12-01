"""Runtime binding-compatibility guard (spec §6, requirements #2/#6).

Locks the boundary researched for the voice-library module:

* only the four catalogued TTS backends expose a voice-binding capability —
  every other backend carries the default empty ``VoiceCapability`` and is
  hidden from ``/voices/backends`` and from ``bind`` (spec §6.2);
* the full-duplex session layer carries the voice as a single
  ``audio.output.voice`` string — each declared handler resolves it from the
  response override and falls back to the session value, with no second
  per-source session channel (``ref_text``/``ref_spk`` come from draft
  binding, never from the session);
* the ``firered-tts3`` clone source is deliberately NOT session-expressible
  because its handler only applies a session voice that resolves to an audio
  file and clone quality still depends on ``ref_text`` — grounding the
  ``session_voice_sources == ()`` declaration (Task 3a ruling);
* every binding field a ``configPatch`` can produce is a real field on the
  backend's arguments dataclass, so the patch applies cleanly through A.3.

These are static/import-level checks — no GPU and no model download. The
handler behaviour is verified against source, not by running inference, so
the suite stays fast and deterministic.
"""

from __future__ import annotations

from dataclasses import fields
from pathlib import Path

import speech_to_speech
from speech_to_speech.backend_registry import TTS_BACKENDS, voice_capabilities

TTS_DIR = Path(speech_to_speech.__file__).parent / "TTS"

# Backend name → handler source filename. The names mirror the module strings
# passed to ``_simple_handler_factory`` in ``backend_registry.TTS_BACKENDS``;
# if a module moves this test fails loudly, which is the point (drift guard).
VOICE_BACKENDS = {
    "qwen3": "qwen3_tts_handler.py",
    "openai": "openai_compatible_handler.py",
    "kokoro": "kokoro_handler.py",
    "firered-tts3": "firered_tts_handler.py",
}


def _handler_source(backend: str) -> str:
    return (TTS_DIR / VOICE_BACKENDS[backend]).read_text(encoding="utf-8")


def test_only_catalogued_backends_expose_a_voice_binding_capability():
    caps = voice_capabilities()
    exposed = {name for name, cap in caps.items() if cap.supported_sources}
    assert exposed == set(VOICE_BACKENDS), exposed
    for backend in VOICE_BACKENDS:
        assert backend in TTS_BACKENDS, backend
        assert (TTS_DIR / VOICE_BACKENDS[backend]).is_file(), backend


def test_session_voice_is_a_single_audio_output_voice_string():
    """Each declared handler resolves the session voice from the single
    ``audio.output.voice`` channel (response override → session fallback).
    There is no second per-source session channel."""
    for backend in VOICE_BACKENDS:
        source = _handler_source(backend)
        assert "output.voice" in source, f"{backend}: does not read output.voice"


def test_firered_clone_is_not_session_expressible_by_handler_behaviour():
    source = _handler_source("firered-tts3")
    # firered only honours a session voice that resolves to an audio file;
    # anything else is dropped with a warning. Clone quality still needs
    # ref_text, which the single session string cannot carry.
    assert "_resolve_audio_path" in source
    assert "Ignoring FireRed-TTS3 session voice override" in source
    caps = voice_capabilities()
    assert caps["firered-tts3"].session_voice_sources == ()
    # qwen3 resolves named speakers from the session string, so clone IS
    # session-expressible there — the contrast locks the boundary.
    assert "speakers_by_lower" in _handler_source("qwen3")
    assert "clone" in caps["qwen3"].session_voice_sources


def test_every_declared_binding_field_exists_on_the_handler_config_type():
    caps = voice_capabilities()
    for name, cap in caps.items():
        config_fields = {f.name for f in fields(TTS_BACKENDS[name].config_type)}
        for source_map in cap.bindings.values():
            for declared_field in source_map.values():
                assert declared_field in config_fields, (
                    f"{name}: {declared_field!r} not in {TTS_BACKENDS[name].config_type.__name__}"
                )
