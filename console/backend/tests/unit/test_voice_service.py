from __future__ import annotations

import io
import wave

import pytest

from app.core.errors import ApiError
from app.services import bas_voice_service


def _wav(seconds: float = 8.0, *, rate: int = 16000, channels: int = 1, width: int = 2) -> bytes:
    with io.BytesIO() as buffer:
        with wave.open(buffer, "wb") as handle:
            handle.setnchannels(channels)
            handle.setsampwidth(width)
            handle.setframerate(rate)
            handle.writeframes(b"\x00\x00" * int(seconds * rate) * channels)
        return buffer.getvalue()


def test_row_payload_exposes_bound_model_name(db_session, monkeypatch):
    """音色列表的「模型」由后端直接返回，前端无需再猜后端名。"""
    from app.models.bas_voice import BasVoice

    monkeypatch.setattr(bas_voice_service, "model_options", lambda db: [
        {"modelId": "tts-a", "name": "Model A", "backend": "qwen3"}
    ])
    row = BasVoice(id="v1", name="v1", source="builtin", backend="qwen3", model_id="tts-a")
    db_session.add(row)
    db_session.commit()

    payload = bas_voice_service.row_payload(db_session, row)
    assert payload["modelId"] == "tts-a"
    assert payload["model"] == "Model A"

    explicit = bas_voice_service.row_payload(db_session, row, model_names={"tts-a": "Explicit"})
    assert explicit["model"] == "Explicit"


def test_bindings_covers_the_three_sources_for_qwen3():
    assert bas_voice_service.bindings("builtin", "qwen3") == {"speaker": "qwen3_tts_speaker"}
    assert set(bas_voice_service.bindings("clone", "qwen3")) == {"refAudio", "refText", "refSpk", "refRvq"}
    assert bas_voice_service.bindings("design", "qwen3") == {"instruct": "qwen3_tts_instruct"}


def test_kokoro_and_openai_only_accept_builtin():
    assert bas_voice_service.bindings("clone", "kokoro") is None
    assert bas_voice_service.bindings("clone", "openai_compatible") is None
    assert bas_voice_service.bindings("design", "kokoro") is None
    assert bas_voice_service.bindings("design", "openai_compatible") is not None


def test_ref_audio_and_ref_spk_are_mutually_exclusive():
    errors = bas_voice_service.conflicts(
        {"qwen3_tts_ref_audio": "/a.wav", "qwen3_tts_ref_spk": "/a.npy"}
    )
    assert errors == [{"field": "qwen3_tts_ref_spk", "conflictWith": "qwen3_tts_ref_audio"}]


def test_rvq_requires_spk_and_text():
    assert bas_voice_service.conflicts({"qwen3_tts_ref_rvq": "/a.npy"}) == [
        {"field": "qwen3_tts_ref_rvq", "reason": "requires_spk_and_text"}
    ]
    assert bas_voice_service.conflicts(
        {"qwen3_tts_ref_rvq": "/a.npy", "qwen3_tts_ref_spk": "/s.npy", "qwen3_tts_ref_text": "hi"}
    ) == []


def test_reference_count_includes_draft():
    """Drafts count too, or deleting a voice silently breaks that draft (§3.11.4)."""
    voice_id = "01JABC"
    refs = bas_voice_service.count_references(
        voice_id,
        drafts={"prod": {"qwen3_tts_ref_spk": f"/app/data/voices/{voice_id}/spk.npy"}},
    )
    assert refs == {"profiles": ["prod"], "versions": []}


def test_validate_wav_accepts_sixteen_k_mono_pcm16():
    assert bas_voice_service.validate_wav(_wav(8.0)) == 8.0


@pytest.mark.parametrize(
    "kwargs",
    [{"rate": 44100}, {"channels": 2}, {"width": 1}],
)
def test_validate_wav_rejects_anything_but_16k_mono_pcm16(kwargs):
    with pytest.raises(ApiError) as caught:
        bas_voice_service.validate_wav(_wav(2.0, **kwargs))
    assert caught.value.code == "voice_audio_invalid"


def test_validate_wav_rejects_over_thirty_seconds():
    with pytest.raises(ApiError) as caught:
        bas_voice_service.validate_wav(_wav(31.0))
    assert caught.value.code == "voice_audio_invalid"


def test_backends_lists_declared_backends_and_hides_undeclared(monkeypatch):
    """backends() is registry-derived: declared backends always appear
    (catalogued reflects machine presence); undeclared backends are hidden
    even if the machine catalog lists them (spec §6.2)."""
    from types import SimpleNamespace

    monkeypatch.setattr(
        bas_voice_service.catalog_service,
        "load",
        lambda: SimpleNamespace(
            entries=[
                SimpleNamespace(stage="tts", backend="qwen3"),
                SimpleNamespace(stage="tts", backend="kokoro"),
                SimpleNamespace(stage="tts", backend="cosyvoice"),  # not registry-declared
            ]
        ),
    )
    rows = {row["backend"]: row for row in bas_voice_service.backends()["list"]}

    # Declared + present in this machine's catalog.
    assert rows["qwen3"]["catalogued"] is True
    assert rows["qwen3"]["sources"] == ["builtin", "clone", "design"]
    assert rows["kokoro"]["catalogued"] is True
    assert rows["kokoro"]["sources"] == ["builtin"]
    # Declared by registry but absent from this machine's catalog.
    assert rows["openai_compatible"]["catalogued"] is False
    assert rows["openai_compatible"]["sources"] == ["builtin", "design"]
    assert rows["firered-tts3"]["catalogued"] is False
    assert rows["firered-tts3"]["sources"] == ["clone"]
    # Undeclared backends never appear, even when the catalog lists them.
    assert "cosyvoice" not in rows
    assert "minimax" not in rows


def test_firered_tts3_is_catalogued_for_clone_only():
    row = {row["backend"]: row for row in bas_voice_service.backends()["list"]}["firered-tts3"]

    assert row["catalogued"] is True
    assert row["sources"] == ["clone"]
    assert row["fields"] == {"refAudio": "firered_tts3_ref_audio", "refText": "firered_tts3_ref_text"}
    assert bas_voice_service.bindings("design", "firered-tts3") is None


def test_voice_ids_in_reads_only_the_voices_segment():
    assert bas_voice_service.voice_ids_in(
        ["/app/data/voices/01J1/spk.npy", "plain", "/app/data/voices/01J2/rvq.npy"]
    ) == ["01J1", "01J2"]


def test_console_label_bridge_reconciles_openai_naming(monkeypatch):
    """bindings()/backends() accept the console label 'openai_compatible' even
    though the runtime registry registers the backend as 'openai' (spec §6.2)."""
    from types import SimpleNamespace

    cap = SimpleNamespace(
        supported_sources=("builtin",),
        bindings={"builtin": {"speaker": "openai_tts_voice"}},
        notes="",
    )
    monkeypatch.setattr(bas_voice_service, "_voice_caps", lambda: {"openai": cap})

    assert bas_voice_service.bindings("builtin", "openai_compatible") == {
        "speaker": "openai_tts_voice"
    }
    rows = {row["backend"]: row for row in bas_voice_service.backends()["list"]}
    assert "openai_compatible" in rows
    assert "openai" not in rows


def test_backends_derived_from_registry_shape(monkeypatch):
    """backends() aggregates sources/fields from each registry declaration;
    undeclared backends stay absent (spec §6.1 / §6.2)."""
    from types import SimpleNamespace

    qwen3 = SimpleNamespace(
        supported_sources=("builtin", "clone", "design"),
        bindings={
            "builtin": {"speaker": "qwen3_tts_speaker"},
            "clone": {"refAudio": "qwen3_tts_ref_audio", "refSpk": "qwen3_tts_ref_spk"},
            "design": {"instruct": "qwen3_tts_instruct"},
        },
        notes="",
    )
    monkeypatch.setattr(bas_voice_service, "_voice_caps", lambda: {"qwen3": qwen3})
    monkeypatch.setattr(
        bas_voice_service.catalog_service,
        "load",
        lambda: SimpleNamespace(entries=[]),
    )

    rows = {row["backend"]: row for row in bas_voice_service.backends()["list"]}
    assert rows["qwen3"]["catalogued"] is False
    assert rows["qwen3"]["sources"] == ["builtin", "clone", "design"]
    assert rows["qwen3"]["fields"] == {
        "speaker": "qwen3_tts_speaker",
        "refAudio": "qwen3_tts_ref_audio",
        "refSpk": "qwen3_tts_ref_spk",
        "instruct": "qwen3_tts_instruct",
    }
    # Per-source bindings + clear-speaker are exposed so the client can rebuild
    # its patch tables from this single response (spec §6 / requirement #4).
    assert rows["qwen3"]["bindings"] == {
        "builtin": {"speaker": "qwen3_tts_speaker"},
        "clone": {"refAudio": "qwen3_tts_ref_audio", "refSpk": "qwen3_tts_ref_spk"},
        "design": {"instruct": "qwen3_tts_instruct"},
    }
    assert rows["qwen3"]["clearSpeakerOnClone"] is None
    assert "minimax" not in rows


def test_bind_returns_config_patch_and_session_params(monkeypatch):
    from types import SimpleNamespace

    voice = SimpleNamespace(
        id="v1", name="Ada", source="clone", backend="qwen3",
        status="ready", ref_text="hi", instruct="",
        spk_relpath="spk.npy", rvq_relpath="rvq.npy",
    )
    monkeypatch.setattr(bas_voice_service, "get_or_404", lambda db, vid: voice)
    fake = {
        "qwen3": SimpleNamespace(
            supported_sources=("builtin", "clone"),
            bindings={
                "clone": {
                    "refAudio": "qwen3_tts_ref_audio",
                    "refText": "qwen3_tts_ref_text",
                    "refSpk": "qwen3_tts_ref_spk",
                    "refRvq": "qwen3_tts_ref_rvq",
                }
            },
            clear_speaker_on_clone="qwen3_tts_speaker",
            supports_precompute=True,
            session_voice_sources=("builtin", "clone", "design"),
        )
    }
    monkeypatch.setattr(bas_voice_service, "_voice_caps", lambda: fake)

    res = bas_voice_service.bind(None, "v1", backend="qwen3", target="draft", cache_dir="/app/data/voices")
    assert res["compatible"] is True
    assert res["configPatch"]["qwen3_tts_ref_spk"].endswith("/v1/spk.npy")
    assert res["configPatch"]["qwen3_tts_speaker"] is None  # 切 clone 清 speaker

    sess = bas_voice_service.bind(None, "v1", backend="qwen3", target="session", cache_dir="/app/data/voices")
    assert sess["sessionParams"]["audio"]["output"]["voice"].endswith("/v1/ref.wav")


def test_bind_ready_clone_without_precompute_falls_back_to_ref_audio(monkeypatch):
    """`voice_precompute_enabled=false` 时克隆是 ready 但没有 spk/rvq；
    绑定必须走 ref_audio 回退，而不是指向不存在的文件。"""
    from types import SimpleNamespace

    voice = SimpleNamespace(
        id="v1", name="Ada", source="clone", backend="qwen3",
        status="ready", ref_text="hi", instruct="",
        spk_relpath=None, rvq_relpath=None,
    )
    monkeypatch.setattr(bas_voice_service, "get_or_404", lambda db, vid: voice)
    monkeypatch.setattr(
        bas_voice_service,
        "_voice_caps",
        lambda: {
            "qwen3": SimpleNamespace(
                supported_sources=("builtin", "clone"),
                bindings={
                    "clone": {
                        "refAudio": "qwen3_tts_ref_audio",
                        "refText": "qwen3_tts_ref_text",
                        "refSpk": "qwen3_tts_ref_spk",
                        "refRvq": "qwen3_tts_ref_rvq",
                    }
                },
                clear_speaker_on_clone="qwen3_tts_speaker",
                supports_precompute=True,
                session_voice_sources=("builtin", "clone", "design"),
            )
        },
    )

    res = bas_voice_service.bind(None, "v1", backend="qwen3", target="draft", cache_dir="/app/data/voices")
    assert res["compatible"] is True
    assert res["configPatch"]["qwen3_tts_ref_audio"].endswith("/v1/ref.wav")
    assert res["configPatch"]["qwen3_tts_ref_text"] == "hi"
    assert "qwen3_tts_ref_spk" not in res["configPatch"]
    assert "qwen3_tts_ref_rvq" not in res["configPatch"]


def test_bind_rejects_unsupported_and_not_ready(monkeypatch):
    from types import SimpleNamespace

    # 不支持的 source×backend
    v = SimpleNamespace(id="v", name="x", source="clone", backend="kokoro", status="ready", ref_text="", instruct="")
    monkeypatch.setattr(bas_voice_service, "get_or_404", lambda db, vid: v)
    monkeypatch.setattr(
        bas_voice_service,
        "_voice_caps",
        lambda: {
            "kokoro": SimpleNamespace(
                supported_sources=("builtin",), bindings={}, session_voice_sources=("builtin",)
            )
        },
    )
    result = bas_voice_service.bind(None, "v", backend="kokoro", target="draft", cache_dir="/x")
    assert result["reason"] == "unsupported_source"

    # 未 ready 的 clone → not_ready (takes precedence over the session check)
    v.status = "precomputing"
    v.backend = "qwen3"
    monkeypatch.setattr(
        bas_voice_service, "_voice_caps",
        lambda: {"qwen3": SimpleNamespace(
            supported_sources=("clone",), bindings={"clone": {"refAudio": "a"}},
            supports_precompute=True, clear_speaker_on_clone=None,
            session_voice_sources=("clone",),
        )},
    )
    assert bas_voice_service.bind(None, "v", backend="qwen3", target="session", cache_dir="/x")["reason"] == "not_ready"


def test_bind_firered_clone_draft_works_but_session_returns_no_session_voice(monkeypatch):
    """firered clone quality depends on ref_text, which the session layer's
    single audio.output.voice string cannot carry (spec §6.3). Draft binding
    writes ref_text and is compatible; per-session binding returns
    no_session_voice. The ruling is driven by VoiceCapability.session_voice_sources=()."""
    from types import SimpleNamespace

    voice = SimpleNamespace(
        id="v", name="F", source="clone", backend="firered-tts3",
        status="ready", ref_text="hi", instruct="",
    )
    monkeypatch.setattr(bas_voice_service, "get_or_404", lambda db, vid: voice)
    monkeypatch.setattr(
        bas_voice_service, "_voice_caps",
        lambda: {"firered-tts3": SimpleNamespace(
            supported_sources=("clone",),
            bindings={"clone": {"refAudio": "firered_tts3_ref_audio", "refText": "firered_tts3_ref_text"}},
            clear_speaker_on_clone=None,
            supports_precompute=False,
            session_voice_sources=(),
        )},
    )
    # draft writes the full field set (ref_text included) — compatible.
    draft = bas_voice_service.bind(None, "v", backend="firered-tts3", target="draft", cache_dir="/x")
    assert draft["compatible"] is True
    assert draft["configPatch"]["firered_tts3_ref_audio"].endswith("/v/ref.wav")
    assert draft["configPatch"]["firered_tts3_ref_text"] == "hi"
    # session cannot carry ref_text → no_session_voice.
    sess = bas_voice_service.bind(None, "v", backend="firered-tts3", target="session", cache_dir="/x")
    assert sess["compatible"] is False
    assert sess["reason"] == "no_session_voice"


def test_update_metadata_partial(db_session):
    row = bas_voice_service.create(
        db_session, name="Old", source="design", backend="qwen3", instruct="old inst", audio=None, actor="tester"
    )
    updated = bas_voice_service.update(db_session, row.id, name="New", instruct="new inst")
    assert updated.name == "New"
    assert updated.instruct == "new inst"
    # immutable fields are untouched by an edit
    assert updated.source == "design"
    assert updated.backend == "qwen3"
    fresh = bas_voice_service.get_or_404(db_session, row.id)
    assert fresh.name == "New"


def test_update_rejects_a_duplicate_name_from_another_voice(db_session):
    bas_voice_service.create(db_session, name="Taken", source="builtin", backend="qwen3", audio=None, actor="t")
    other = bas_voice_service.create(db_session, name="Other", source="builtin", backend="qwen3", audio=None, actor="t")
    with pytest.raises(ApiError) as exc:
        bas_voice_service.update(db_session, other.id, name="Taken")
    assert exc.value.code == "voice_name_taken"
    # renaming to the same name (self) is allowed — uniqueness excludes the row itself
    same = bas_voice_service.update(db_session, other.id, name="other")
    assert same.name == "other"


def test_update_invalid_audio_leaves_old_file_and_status_untouched(tmp_path, monkeypatch, db_session):
    """validate_wav runs before any staging file is written, so a bad upload
    leaves the old ref.wav byte-for-byte and the row status unchanged (plan
    Task 4 atomic-swap guarantee)."""
    monkeypatch.setattr(bas_voice_service.console, "voice_data_dir", str(tmp_path))
    original = _wav(8.0)
    row = bas_voice_service.create(
        db_session,
        name="C",
        source="clone",
        backend="firered-tts3",
        ref_text="transcript",
        audio=original,
        actor="tester",
    )
    ref = bas_voice_service.voice_dir(row.id) / "ref.wav"
    before = ref.read_bytes()
    assert row.status == "ready"

    with pytest.raises(ApiError) as exc:
        bas_voice_service.update(db_session, row.id, audio=b"not a wav")
    assert exc.value.code == "voice_audio_invalid"

    # old file untouched, no staging leftover, row unchanged
    assert ref.read_bytes() == before
    assert not (bas_voice_service.voice_dir(row.id) / "ref.wav.new").exists()
    fresh = bas_voice_service.get_or_404(db_session, row.id)
    assert fresh.status == "ready"
    assert fresh.audio_seconds == row.audio_seconds


def test_update_audio_applies_new_trim_window_instead_of_old(tmp_path, monkeypatch, db_session):
    """Replacing the audio must reset the trim to the new clip's window, not keep
    the previous clip's offsets (regression: start_ms=0 used to fall back to the
    old row value, slicing the new audio with the old clip's offsets)."""
    monkeypatch.setattr(bas_voice_service.console, "voice_data_dir", str(tmp_path))
    row = bas_voice_service.create(
        db_session,
        name="C",
        source="clone",
        backend="firered-tts3",
        ref_text="t",
        audio=_wav(10.0),
        trim_start_ms=2000,
        trim_end_ms=8000,
        actor="tester",
    )
    assert row.trim_start_ms == 2000

    updated = bas_voice_service.update(
        db_session, row.id, audio=_wav(6.0), trim_start_ms=0, trim_end_ms=6000
    )
    assert updated.trim_start_ms == 0
    assert updated.trim_end_ms == 6000
    assert abs(updated.audio_seconds - 6.0) < 0.01
