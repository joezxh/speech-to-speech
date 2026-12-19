"""GPUSTACK_* 参数移入 LLM 分组后的 env 绑定判定（2026-12-17）。

catalog 的 stage 是文档分组：`llm.GPUSTACK_*` 与 `llm.model_name` 同组展示在
LLM 下，但落点是 `.env`。`layout.is_env_bound` 与 `renderer.split_patches` /
`layout.locate` 必须一致，否则值会被写进 YAML 成为字面量。
"""

from types import SimpleNamespace

from app.services import layout_service, renderer_service


def _entry(**kw):
    base = dict(
        stage="llm",
        backend=None,
        name="GPUSTACK_API_KEY",
        type="string",
        source_ref=".env.gpustack.example:API_KEY",
    )
    base.update(kw)
    return SimpleNamespace(**base)


# ---- is_env_bound ----

def test_env_stage_is_env_bound():
    assert layout_service.is_env_bound(_entry(stage="env")) is True


def test_llm_stage_with_env_source_ref_is_env_bound():
    entry = _entry(stage="llm", source_ref=".env.gpustack.example:GPUSTACK_BASE_URL")
    assert layout_service.is_env_bound(entry) is True


def test_normal_llm_entry_is_not_env_bound():
    entry = _entry(name="model_name", source_ref="config/prod.yaml:blocks.llm.model_name")
    assert layout_service.is_env_bound(entry) is False


# ---- locate ----

def test_locate_refuses_env_bound_entry_even_in_llm_stage():
    path, reason = layout_service.locate({}, "prod", _entry())
    assert path is None
    assert reason == layout_service.UNREACHABLE["env"]


def test_locate_still_refuses_deploy_stage():
    entry = _entry(stage="deploy", source_ref="docker-compose.gpustack.yml:ports")
    path, reason = layout_service.locate({}, "prod", entry)
    assert path is None
    assert reason == layout_service.UNREACHABLE["deploy"]


# ---- env_var_name ----

def test_env_var_name_prefers_source_ref_anchor_over_param_name():
    """env 变量名取 source_ref 锚点段（.env*:NAME），与容器/compose 消费名一致。"""
    entry = _entry(name="API_KEY", source_ref=".env.gpustack.example:GPUSTACK_API_KEY")
    assert layout_service.env_var_name(entry) == "GPUSTACK_API_KEY"


def test_env_var_name_falls_back_to_param_name_without_env_anchor():
    entry = _entry(name="API_KEY", source_ref="docker-compose.gpustack.yml:environment")
    assert layout_service.env_var_name(entry) == "API_KEY"


# ---- split_patches ----

def test_split_routes_env_bound_llm_key_into_env_patches():
    entries = {
        "llm.API_KEY": _entry(name="API_KEY"),
        "llm.model_name": _entry(
            name="model_name",
            source_ref="config/prod.yaml:blocks.llm.model_name",
        ),
    }
    yaml_patches, env_patches = renderer_service.split_patches(
        {"llm.API_KEY": "gsk-x", "llm.model_name": "Qwen3-8B"}, entries
    )
    # .env 变量名取 source_ref 锚点段（此处锚点=API_KEY，与改名后 catalog 一致）
    assert env_patches == {"API_KEY": "gsk-x"}
    assert yaml_patches == {"llm.model_name": "Qwen3-8B"}


def test_split_keeps_plain_llm_keys_in_yaml_patches():
    entries = {"llm.model_name": _entry(name="model_name", source_ref="config/prod.yaml:x")}
    yaml_patches, env_patches = renderer_service.split_patches(
        {"llm.model_name": "Qwen3-8B"}, entries
    )
    assert yaml_patches == {"llm.model_name": "Qwen3-8B"}
    assert env_patches == {}
