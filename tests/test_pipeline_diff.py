"""M3 Task A: engine structural diff (pipeline/spec/diff.py) — pure function tests."""

from speech_to_speech.pipeline.spec.diff import diff_documents


def _doc(nodes: dict) -> dict:
    return {"schema_version": 2, "nodes": nodes}


def test_diff_nodes_added_removed():
    old = _doc({"a": {"type": "llm", "backend": "x", "enabled": True, "settings": {}}})
    new = _doc(
        {
            "a": {"type": "llm", "backend": "x", "enabled": True, "settings": {}},
            "b": {"type": "stt", "backend": "y", "enabled": True, "settings": {}},
        }
    )
    result = diff_documents(old, new)
    by_id = {n["id"]: n for n in result["nodes"]}
    assert by_id["b"]["change"] == "added"
    assert by_id["b"]["effect"] == "startup"
    # reverse direction -> removed
    reverse = diff_documents(new, old)
    by_id_r = {n["id"]: n for n in reverse["nodes"]}
    assert by_id_r["b"]["change"] == "removed"
    assert reverse["requires_restart"] is True


def test_diff_node_backend_change_is_startup():
    old = _doc({"a": {"type": "llm", "backend": "x", "enabled": True, "settings": {}}})
    new = _doc({"a": {"type": "llm", "backend": "z", "enabled": True, "settings": {}}})
    result = diff_documents(old, new)
    node = result["nodes"][0]
    assert node["id"] == "a"
    assert node["change"] == "modified"
    assert node["backend"] == {"old": "x", "new": "z"}
    assert node["effect"] == "startup"
    assert result["requires_restart"] is True


def test_diff_settings_value_change():
    old = _doc({"vad": {"type": "vad", "backend": "silero", "enabled": True, "settings": {"min_silence_ms": 450}}})
    new = _doc({"vad": {"type": "vad", "backend": "silero", "enabled": True, "settings": {"min_silence_ms": 500}}})
    result = diff_documents(old, new)
    assert result["params"] == [
        {"path": "vad.settings.min_silence_ms", "old": 450, "new": 500, "effect": "startup"}
    ]
    assert result["requires_restart"] is True


def test_diff_settings_change_only_no_node_entry():
    """A pure settings change must not produce a spurious nodes[] entry."""
    old = _doc({"vad": {"type": "vad", "backend": "silero", "enabled": True, "settings": {"a": 1}}})
    new = _doc({"vad": {"type": "vad", "backend": "silero", "enabled": True, "settings": {"a": 2}}})
    result = diff_documents(old, new)
    assert result["nodes"] == []
    assert len(result["params"]) == 1


def test_diff_enabled_flip_is_startup():
    old = _doc({"a": {"type": "llm", "backend": "x", "enabled": True, "settings": {}}})
    new = _doc({"a": {"type": "llm", "backend": "x", "enabled": False, "settings": {}}})
    result = diff_documents(old, new)
    node = result["nodes"][0]
    assert node["change"] == "modified"
    assert node["enabled"] == {"old": True, "new": False}
    assert result["requires_restart"] is True


def test_diff_hot_applicable_for_known_hot_key():
    old = _doc({"llm": {"type": "llm", "backend": "x", "enabled": True, "settings": {"temperature": 0.7}}})
    new = _doc({"llm": {"type": "llm", "backend": "x", "enabled": True, "settings": {"temperature": 0.9}}})
    result = diff_documents(old, new, hot_paths={"llm.settings.temperature"})
    assert result["params"] == [
        {"path": "llm.settings.temperature", "old": 0.7, "new": 0.9, "effect": "hot"}
    ]
    assert result["requires_restart"] is False
    assert result["hot_applicable"] == ["llm.settings.temperature"]


def test_diff_hot_and_startup_mixed():
    old = _doc(
        {
            "llm": {"type": "llm", "backend": "x", "enabled": True, "settings": {"temperature": 0.7}},
            "vad": {"type": "vad", "backend": "silero", "enabled": True, "settings": {"min_silence_ms": 450}},
        }
    )
    new = _doc(
        {
            "llm": {"type": "llm", "backend": "x", "enabled": True, "settings": {"temperature": 0.9}},
            "vad": {"type": "vad", "backend": "silero", "enabled": True, "settings": {"min_silence_ms": 500}},
        }
    )
    result = diff_documents(old, new, hot_paths={"llm.settings.temperature"})
    assert result["requires_restart"] is True  # vad change is startup
    assert result["hot_applicable"] == ["llm.settings.temperature"]
    paths = {p["path"]: p["effect"] for p in result["params"]}
    assert paths["llm.settings.temperature"] == "hot"
    assert paths["vad.settings.min_silence_ms"] == "startup"


def test_diff_identical_documents_empty():
    doc = _doc({"a": {"type": "llm", "backend": "x", "enabled": True, "settings": {"k": 1}}})
    result = diff_documents(doc, doc)
    assert result["nodes"] == []
    assert result["params"] == []
    assert result["requires_restart"] is False
    assert result["hot_applicable"] == []


def test_diff_no_nodes_doc_returns_empty_structure():
    """v1 documents (no `nodes`) must not raise; structural diff is empty."""
    old = {"schema_version": 1, "blocks": {"vad": {"kind": "vad", "backend": "silero"}}}
    new = {"schema_version": 1, "blocks": {"vad": {"kind": "vad", "backend": "openai"}}}
    result = diff_documents(old, new)
    assert result["nodes"] == []
    assert result["params"] == []
    assert result["requires_restart"] is False


def test_diff_nested_settings_path():
    old = _doc({"a": {"type": "llm", "backend": "x", "enabled": True, "settings": {"nested": {"k": 1}}}})
    new = _doc({"a": {"type": "llm", "backend": "x", "enabled": True, "settings": {"nested": {"k": 2}}}})
    result = diff_documents(old, new)
    assert result["params"][0]["path"] == "a.settings.nested.k"
