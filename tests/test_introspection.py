"""M2 Task A: introspection pure core (spec_hash / boot_id / validate_yaml / build_catalog)."""

import re
from types import SimpleNamespace

from speech_to_speech.pipeline.spec import introspection as intro
from speech_to_speech.pipeline.spec.diagnostics import Diagnostic

V2_VALID = """schema_version: 2
blocks:
  vad: {kind: vad, backend: silero}
  stt: {kind: stt, backend: openai}
  llm: {kind: llm, backend: chat-completions}
  tts: {kind: tts, backend: openai}
pipelines:
  primary:
    stages: {vad: vad, stt: stt, llm: llm, tts: tts}
nodes: {}
"""

V2_BAD_NODE = """schema_version: 2
blocks:
  vad: {kind: vad, backend: silero}
  stt: {kind: stt, backend: openai}
  llm: {kind: llm, backend: chat-completions}
  tts: {kind: tts, backend: openai}
pipelines:
  primary:
    stages: {vad: vad, stt: stt, llm: llm, tts: tts}
nodes:
  ghost: {type: does_not_exist}
"""


def test_spec_hash_stable_and_order_independent():
    a = {"b": 1, "a": [2, 3]}
    b = {"a": [2, 3], "b": 1}
    assert intro.spec_hash(a) == intro.spec_hash(b)
    assert intro.spec_hash(a) != intro.spec_hash({"a": [2, 3], "b": 2})
    assert re.fullmatch(r"[0-9a-f]{64}", intro.spec_hash(a))


def test_boot_id_constant_within_process():
    assert intro.BOOT_ID == intro.BOOT_ID
    assert re.fullmatch(r"[0-9a-f]{32}", intro.BOOT_ID)


def test_serialize_diagnostics_shape():
    diag = Diagnostic(level="error", code="X", path=("nodes", "n"), message="m", params={"k": 1})
    out = intro.serialize_diagnostics([diag])
    assert out == [{"level": "error", "code": "X", "path": ["nodes", "n"], "message": "m", "params": {"k": 1}}]
    assert isinstance(out[0]["path"], list)


def test_validate_yaml_valid_v2_ok():
    result = intro.validate_yaml(V2_VALID)
    assert result["ok"] is True
    assert result["supported_schema"] == [1, 2]
    assert result["engine_version"]
    assert all(d["level"] != "error" for d in result["diagnostics"])


def test_validate_yaml_invalid_yaml_returns_diagnostic():
    result = intro.validate_yaml("{{invalid")
    assert result["ok"] is False
    codes = [d["code"] for d in result["diagnostics"]]
    assert "INVALID_YAML" in codes


def test_validate_yaml_non_dict_top_level_returns_diagnostic():
    result = intro.validate_yaml("- just\n- a\n- list\n")
    assert result["ok"] is False
    assert any(d["level"] == "error" for d in result["diagnostics"])


def test_validate_yaml_bad_node_type_returns_error():
    result = intro.validate_yaml(V2_BAD_NODE)
    assert result["ok"] is False
    codes = [d["code"] for d in result["diagnostics"]]
    assert "NODE_UNKNOWN_TYPE" in codes


def test_validate_yaml_invalid_schema_version_structural():
    result = intro.validate_yaml(V2_VALID.replace("schema_version: 2", "schema_version: 3"))
    assert result["ok"] is False
    codes = [d["code"] for d in result["diagnostics"]]
    assert "CONFIGURATION_ERROR" in codes


def test_build_catalog_shape():
    cat = intro.build_catalog()
    assert set(cat) == {"engine_version", "node_types", "backends", "constraints"}
    assert cat["engine_version"]
    assert len(cat["node_types"]) >= 4
    assert all("type" in nt for nt in cat["node_types"])
    assert cat["backends"]
    assert all({"kind", "name"} <= set(b) for b in cat["backends"])
    kinds = [c["kind"] for c in cat["constraints"]]
    assert "vram_budget_gb" in kinds
    assert "supported_schema" in kinds


# ---------------------------------------------------------------------------
# Task B: build_graph
# ---------------------------------------------------------------------------

GRAPH_DOC = {
    "schema_version": 2,
    "blocks": {
        "vad": {"kind": "vad", "backend": "silero"},
        "stt": {"kind": "stt", "backend": "openai"},
        "llm": {"kind": "llm", "backend": "chat-completions"},
        "tts": {"kind": "tts", "backend": "openai"},
    },
    "pipelines": {"primary": {"stages": {"vad": "vad", "stt": "stt", "llm": "llm", "tts": "tts"}}},
    "nodes": {"diarization": {"type": "speaker_diarization", "enabled": True, "attach": {"node": "stt"}}},
}


def _fake_pool(node_id, **state):
    handler = SimpleNamespace(node_id=node_id, **state)
    return [SimpleNamespace(handlers=[handler])]


def test_build_graph_shape_and_runtime_merge():
    pool = _fake_pool("llm", degraded=True, node_error_count=2, drop_stale_count=1)
    g = intro.build_graph(GRAPH_DOC, pool)
    assert set(g) == {"spec_hash", "boot_id", "schema_version", "nodes", "edges", "expected_divergence"}
    assert g["schema_version"] == 2
    assert g["boot_id"] == intro.BOOT_ID

    by_id = {n["id"]: n for n in g["nodes"]}
    # trunk backbone present
    for kind in ("vad", "stt", "llm", "tts"):
        assert kind in by_id
        assert by_id[kind]["type"] == kind
    # runtime state merged for llm (matches handler.node_id)
    assert by_id["llm"]["state"]["status"] == "instantiated"
    assert by_id["llm"]["state"]["degraded"] is True
    assert by_id["llm"]["state"]["errors"] == 2
    assert by_id["llm"]["state"]["drops"] == 1
    # attach node present but not instantiated (no handler with node_id "diarization")
    assert "diarization" in by_id
    assert by_id["diarization"]["state"]["status"] == "not_instantiated"
    # backbone edges
    assert {"from": "vad", "to": "stt"} in g["edges"]
    assert {"from": "stt", "to": "llm"} in g["edges"]
    assert {"from": "llm", "to": "tts"} in g["edges"]
    # attach edge
    assert {"from": "diarization", "to": "stt"} in g["edges"]


def test_build_graph_spec_hash_matches_introspection():
    g = intro.build_graph(GRAPH_DOC, [])
    assert g["spec_hash"] == intro.spec_hash(GRAPH_DOC)


def test_build_graph_empty_pool_all_not_instantiated():
    g = intro.build_graph(GRAPH_DOC, [])
    assert all(n["state"]["status"] == "not_instantiated" for n in g["nodes"])
    # does not raise and still returns the declared graph
    assert len(g["nodes"]) == 5  # 4 trunk + 1 attach


def test_build_graph_none_pool_does_not_raise():
    g = intro.build_graph(GRAPH_DOC, None)
    assert g["schema_version"] == 2
    assert len(g["edges"]) >= 4
