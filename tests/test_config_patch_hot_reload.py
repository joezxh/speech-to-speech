"""端到端测试: `/internal/config/patch` 热更新链路.

从 websocket_router.py 源码 AST 提取 internal_config_patch 函数，
不触发 scipy / torch / openai 等重型依赖链。

覆盖范围:
  1. Stage 路由 (* / 单 stage / stage 列表)
  2. 白名单过滤 (hot 字段 applied / restart 字段 failed)
  3. setattr 实际生效验证
  4. 边界: stage_not_registered / handler 缺钩子 / 多 unit / unit_index 过滤
  5. 鉴权 fail-closed
  6. 空 patch 拒绝
  7. 4 基类 apply_config_update 签名（AST，不 import）

运行: pytest tests/test_config_patch_hot_reload.py -v
"""

from __future__ import annotations

import ast
import sys
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from speech_to_speech.agent.param_effects import validate_backend_patch, validate_stage_patch


# ── 1. AST 提取 internal_config_patch 函数 ──────────────────────────────────

ROUTER_SOURCE = Path(__file__).parent.parent / "src/speech_to_speech/api/openai_realtime/websocket_router.py"


@pytest.fixture
def exec_router_fn():
    """从源码 AST 找到 internal_config_patch，exec 出来."""
    source = ROUTER_SOURCE.read_text(encoding="utf-8")
    tree = ast.parse(source)

    func_node = None
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "internal_config_patch":
            func_node = node; break
    assert func_node is not None, "源码里找不到 internal_config_patch"

    func_source = ast.get_source_segment(source, func_node)

    # Fake Pydantic payload
    class _FakePayload:
        def __init__(self, stage="*", unit_index=None, patch=None):
            self.stage = stage
            self.unit_index = unit_index
            self.patch = patch or {}

        @classmethod
        def model_validate(cls, data: dict):
            return cls(
                stage=data.get("stage", "*"),
                unit_index=data.get("unit_index"),
                patch=data.get("patch", {}),
            )

    class _FakeValErr(Exception):
        def errors(self): return [{"msg": str(self)}]

    def _fake_json_response(data, status_code=200):
        resp = MagicMock()
        resp.status_code = status_code
        resp.body = data
        return resp

    def _fake_internal_error(code, err_type, msg):
        resp = MagicMock()
        resp.status_code = code
        resp.body = {"error": {"type": err_type, "message": msg}}
        return resp

    env = {
        "JSONResponse": _fake_json_response,
        "Request": MagicMock,
        "BaseModel": MagicMock,
        "ValidationError": _FakeValErr,
        "Literal": type("Literal", (), {"__getitem__": lambda self, x: x})(),
        "Any": object,
        "Optional": type("Optional", (), {"__getitem__": lambda self, x: x})(),
        "pool": MagicMock(),
        "_require_internal_token": MagicMock(return_value=None),
        "_internal_error": _fake_internal_error,
        "_ConfigPatchPayload": _FakePayload,
        # 防御性校验（param_effects 真函数，纯常量无重依赖）
        "validate_stage_patch": validate_stage_patch,
        "validate_backend_patch": validate_backend_patch,
    }

    exec(func_source, env)
    return env["internal_config_patch"], env


# ── 2. Mock Handler + Unit ─────────────────────────────────────────────────

@dataclass
class _MockArgs:
    hot_a: str = field(default="initial_a", metadata={"hot_reloadable": True})
    hot_b: int = field(default=10, metadata={"hot_reloadable": True})
    restart: str = field(default="initial_restart", metadata={"hot_reloadable": False})


class _MockHandler:
    arguments_class = _MockArgs

    def __init__(self, stage="stt"):
        self.stage = stage
        self.hot_a = "initial_a"
        self.hot_b = 10
        self.restart = "initial_restart"
        self.stt_language = "auto"

    def _hot_reloadable_fields(self) -> set[str]:
        from dataclasses import fields
        return {f.name for f in fields(self.arguments_class)
                if (f.metadata or {}).get("hot_reloadable")} | {"stt_language"}

    def apply_config_update(self, patch):
        allowed = self._hot_reloadable_fields()
        applied, failed = [], []
        for k, v in patch.items():
            if k not in allowed: failed.append(k); continue
            setattr(self, k, v); applied.append(k)
        return applied, failed


class _BrokenHandler:
    arguments_class = None


@dataclass
class _MockUnit:
    index: int
    _h: dict = field(default_factory=dict)

    def by_role(self, stage):
        if stage not in self._h: raise KeyError(f"stage_not_registered:{stage}")
        return self._h[stage]


class _FakeRequest:
    def __init__(self, data, auth="Bearer SECRET"):
        self._d = data
        self.headers = {"authorization": auth} if auth else {}

    async def json(self): return self._d


# ── 3. 鉴权 ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_auth_fail_closed(exec_router_fn):
    fn, env = exec_router_fn
    fake_resp = MagicMock(); fake_resp.status_code = 401
    env["_require_internal_token"].return_value = fake_resp

    resp = await fn(_FakeRequest({"stage": "*", "patch": {"hot_a": "x"}}))
    assert resp.status_code == 401


# ── 4. Stage 路由 ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_stage_wildcard_all_four(exec_router_fn):
    fn, env = exec_router_fn
    hdlrs = {s: _MockHandler(s) for s in ["stt", "vad", "llm", "tts"]}
    unit = _MockUnit(index=0, _h=hdlrs)
    env["pool"].__iter__ = MagicMock(return_value=iter([unit]))

    resp = await fn(_FakeRequest({"stage": "*", "patch": {"hot_a": "all"}}))
    body = resp.body

    assert len(body["results"]) == 4
    for r in body["results"]:
        assert "hot_a" in r["applied"]
    for h in hdlrs.values():
        assert h.hot_a == "all"


@pytest.mark.asyncio
async def test_single_stage_only_that_one(exec_router_fn):
    fn, env = exec_router_fn
    h_stt = _MockHandler("stt")
    h_llm = _MockHandler("llm")
    unit = _MockUnit(index=0, _h={"stt": h_stt, "llm": h_llm})
    env["pool"].__iter__ = MagicMock(return_value=iter([unit]))

    resp = await fn(_FakeRequest({"stage": "stt", "patch": {"hot_a": "stt_only"}}))
    body = resp.body

    assert len(body["results"]) == 1
    assert body["results"][0]["stage"] == "stt"
    assert h_stt.hot_a == "stt_only"
    assert h_llm.hot_a == "initial_a"  # 未被触及


@pytest.mark.asyncio
async def test_stage_list_two(exec_router_fn):
    fn, env = exec_router_fn
    hdlrs = {s: _MockHandler(s) for s in ["stt", "vad", "llm", "tts"]}
    unit = _MockUnit(index=0, _h=hdlrs)
    env["pool"].__iter__ = MagicMock(return_value=iter([unit]))

    resp = await fn(_FakeRequest({"stage": ["stt", "tts"], "patch": {"hot_b": 99}}))
    stages = {r["stage"] for r in resp.body["results"]}
    assert stages == {"stt", "tts"}


# ── 5. 白名单过滤 ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_whitelist_hot_applied_restart_failed(exec_router_fn):
    fn, env = exec_router_fn
    h = _MockHandler("stt")
    unit = _MockUnit(index=0, _h={"stt": h})
    env["pool"].__iter__ = MagicMock(return_value=iter([unit]))

    resp = await fn(_FakeRequest({"stage": "stt", "patch": {
        "hot_a": "new",
        "restart": "should_fail",
    }}))
    r = resp.body["results"][0]
    assert "hot_a" in r["applied"]
    assert "restart" in r["failed"]
    assert h.hot_a == "new"
    assert h.restart == "initial_restart"


# ── 6. 边界情况 ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_stage_not_registered(exec_router_fn):
    fn, env = exec_router_fn
    unit = _MockUnit(index=0, _h={"stt": _MockHandler()})
    env["pool"].__iter__ = MagicMock(return_value=iter([unit]))

    resp = await fn(_FakeRequest({"stage": "llm", "patch": {"hot_a": "x"}}))
    r = resp.body["results"][0]
    assert any("stage_not_registered" in f for f in r["failed"])


@pytest.mark.asyncio
async def test_handler_missing_apply_config_update(exec_router_fn):
    fn, env = exec_router_fn
    unit = _MockUnit(index=0, _h={"stt": _BrokenHandler()})
    env["pool"].__iter__ = MagicMock(return_value=iter([unit]))

    resp = await fn(_FakeRequest({"stage": "stt", "patch": {"anything": "x"}}))
    r = resp.body["results"][0]
    assert any("handler_missing_apply_config_update" in f for f in r["failed"])


@pytest.mark.asyncio
async def test_multiple_units_all_updated(exec_router_fn):
    fn, env = exec_router_fn
    hs = [_MockHandler("stt") for _ in range(3)]
    units = [_MockUnit(index=i, _h={"stt": h}) for i, h in enumerate(hs)]
    env["pool"].__iter__ = MagicMock(return_value=iter(units))

    resp = await fn(_FakeRequest({"stage": "stt", "patch": {"hot_a": "multi"}}))
    assert len(resp.body["results"]) == 3
    for h in hs: assert h.hot_a == "multi"


@pytest.mark.asyncio
async def test_unit_index_filter(exec_router_fn):
    fn, env = exec_router_fn
    hs = [_MockHandler("stt") for _ in range(3)]
    units = [_MockUnit(index=i, _h={"stt": h}) for i, h in enumerate(hs)]
    env["pool"].__iter__ = MagicMock(return_value=iter(units))

    resp = await fn(_FakeRequest({"stage": "stt", "unit_index": 1, "patch": {"hot_a": "only_1"}}))
    assert len(resp.body["results"]) == 1
    assert resp.body["results"][0]["unit_index"] == 1
    assert hs[0].hot_a == "initial_a"
    assert hs[1].hot_a == "only_1"
    assert hs[2].hot_a == "initial_a"


@pytest.mark.asyncio
async def test_empty_patch_rejected(exec_router_fn):
    fn, env = exec_router_fn
    resp = await fn(_FakeRequest({"stage": "*", "patch": {}}))
    assert resp.status_code == 400


# ── 6b. 防御性值域校验（param_effects） ────────────────────────────────────

@pytest.mark.asyncio
async def test_type_mismatch_rejected_before_handler(exec_router_fn):
    """stt_language 是真实 string 字段：传 int 应在 handler 之前被拒绝。"""
    fn, env = exec_router_fn
    h = _MockHandler("stt")
    unit = _MockUnit(index=0, _h={"stt": h})
    env["pool"].__iter__ = MagicMock(return_value=iter([unit]))

    resp = await fn(_FakeRequest({"stage": "stt", "patch": {"stt_language": 123}}))
    r = resp.body["results"][0]
    assert r["applied"] == []
    assert any("stt_language:" in f for f in r["failed"]), r["failed"]
    assert h.hot_a == "initial_a"  # handler 未被触碰


@pytest.mark.asyncio
async def test_backend_choices_rejected_with_stage_context(exec_router_fn):
    """unit 带 stage_context（已知后端）时走 per-backend choices 校验。"""
    fn, env = exec_router_fn
    h = _MockHandler("stt")

    @dataclass
    class _Sel:
        name: str = "mock-backend"

    class _Store:
        def selections(self, key):
            return _Sel()

    unit = _MockUnit(index=0, _h={"stt": h})
    unit.stage_context = _Store()
    env["pool"].__iter__ = MagicMock(return_value=iter([unit]))

    resp = await fn(_FakeRequest({"stage": "stt", "patch": {"stt_language": "zh"}}))
    # mock-backend 无 choices/min/max 记录 → 放行到 handler
    r = resp.body["results"][0]
    assert "stt_language" in r["applied"]
    assert h.hot_a == "initial_a"


@pytest.mark.asyncio
async def test_all_rejected_returns_failed_list(exec_router_fn):
    """全部字段被校验拒绝时仍返回 200 + failed 回执（部分失败语义）。"""
    fn, env = exec_router_fn
    unit = _MockUnit(index=0, _h={"stt": _MockHandler()})
    env["pool"].__iter__ = MagicMock(return_value=iter([unit]))

    resp = await fn(_FakeRequest({"stage": "stt", "patch": {"stt_language": 123}}))
    assert resp.status_code == 200
    r = resp.body["results"][0]
    assert r["applied"] == []
    assert len(r["failed"]) == 1


# ── 7. 4 基类签名 AST 检查（不 import，免重型依赖） ─────────────────────────

def _has_methods(path, cls_name, *methods):
    tree = ast.parse(open(path, encoding="utf-8").read())
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == cls_name:
            names = {m.name for m in node.body if isinstance(m, ast.FunctionDef)}
            return all(m in names for m in methods)
    return False


def test_BaseSTTHandler_apply_config_update():
    assert _has_methods("src/speech_to_speech/STT/base_stt_handler.py",
                        "BaseSTTHandler", "apply_config_update", "_hot_reloadable_fields")


def test_BaseLanguageModelHandler_apply_config_update():
    assert _has_methods("src/speech_to_speech/LLM/language_model.py",
                        "BaseLanguageModelHandler", "apply_config_update", "_hot_reloadable_fields")


def test_BaseOpenAICompatibleHandler_apply_config_update():
    assert _has_methods("src/speech_to_speech/LLM/base_openai_compatible_language_model.py",
                        "BaseOpenAICompatibleHandler", "apply_config_update", "_hot_reloadable_fields")


def test_BaseTTSHandler_apply_config_update():
    assert _has_methods("src/speech_to_speech/TTS/base_tts_handler.py",
                        "BaseTTSHandler", "apply_config_update", "_hot_reloadable_fields")


# ── 8. 路由源码关键结构 AST 检查 ────────────────────────────────────────────

def test_router_source_has_required_pieces():
    source = ROUTER_SOURCE.read_text(encoding="utf-8")
    checks = {
        "鉴权": "_require_internal_token",
        "stage 路由": "stage_not_registered",
        "白名单过滤": "_hot_reloadable_fields",
        "handler 钩子": "apply_config_update",
        "多 unit 遍历": "for unit in target_units",
        "stage 展开": "if isinstance(payload.stage, str)",
        "空 patch 拒绝": "patch must be non-empty",
        "Payload model": "_ConfigPatchPayload",
    }
    for name, kw in checks.items():
        assert kw in source, f"路由源码缺: {name} (`{kw}`)"


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v", "--tb=short"]))
