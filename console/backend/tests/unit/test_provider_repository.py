"""Provider 仓库层单元测试（SQLite）。"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.models.mdl_registry import MdlCard, MdlProvider
from app.repositories import mdl_provider_repository as repo
from app.repositories import mdl_registry_repository as card_repo


def test_ensure_self_provider_creates_default(db_session):
    p = repo.ensure_self_provider(db_session)
    assert p.provider_id == "self"
    assert p.type == "self"
    assert p.name == "Local Self-Hosted"


def test_ensure_self_provider_is_idempotent(db_session):
    repo.ensure_self_provider(db_session)
    repo.ensure_self_provider(db_session)
    count = db_session.scalar(select(func.count()).select_from(MdlProvider))
    assert count == 1


def test_list_providers_sorted(db_session):
    repo.ensure_self_provider(db_session)
    repo.create_provider(db_session, provider_id="openai", name="OpenAI", type="openai",
                         baseurl="https://api.openai.com")
    repo.create_provider(db_session, provider_id="bailian", name="百炼", type="bailian",
                         baseurl="https://dashscope.aliyuncs.com")
    providers = repo.list_providers(db_session)
    ids = [p.provider_id for p in providers]
    assert ids[0] == "self"
    assert "openai" in ids
    assert "bailian" in ids


def test_create_and_get_provider(db_session):
    repo.ensure_self_provider(db_session)
    created = repo.create_provider(
        db_session,
        provider_id="openai",
        name="OpenAI Inc.",
        type="openai",
        apikey="sk-test123",
        baseurl="https://api.openai.com/v1",
        timeout_sec=30.0,
        retry_policy={"max_retries": 3, "backoff": "exponential"},
        extra_config={"model_list": ["gpt-4o", "gpt-4.1"]},
        notes="Primary LLM provider",
        source="user",
    )
    assert created.id > 0
    assert created.provider_id == "openai"
    assert created.type == "openai"

    fetched = repo.get_provider(db_session, "openai")
    assert fetched is not None
    assert fetched.apikey == "sk-test123"
    assert fetched.retry_policy == {"max_retries": 3, "backoff": "exponential"}

    missing = repo.get_provider(db_session, "nonexistent")
    assert missing is None


def test_create_duplicate_provider_raises(db_session):
    repo.create_provider(db_session, provider_id="openai", name="OpenAI", type="openai")
    with pytest.raises(ValueError, match="already exists"):
        repo.create_provider(db_session, provider_id="openai", name="OpenAI 2", type="openai")


def test_upsert_creates_new(db_session):
    provider, created = repo.upsert_provider(
        db_session,
        provider_id="bailian",
        name="百炼",
        type="bailian",
        baseurl="https://dashscope.aliyuncs.com",
    )
    assert created is True
    assert provider.provider_id == "bailian"


def test_upsert_updates_existing(db_session):
    repo.create_provider(db_session, provider_id="openai", name="OpenAI", type="openai")
    provider, created = repo.upsert_provider(
        db_session,
        provider_id="openai",
        name="OpenAI Updated",
        type="openai",
        apikey="sk-new",
    )
    assert created is False
    assert provider.name == "OpenAI Updated"
    assert provider.apikey == "sk-new"


def test_update_provider(db_session):
    repo.create_provider(db_session, provider_id="openai", name="OpenAI", type="openai",
                         apikey="sk-old", timeout_sec=10.0)
    updated = repo.update_provider(db_session, "openai", name="OpenAI v2", apikey="sk-new")
    assert updated is not None
    assert updated.name == "OpenAI v2"
    assert updated.apikey == "sk-new"
    assert updated.timeout_sec == 10.0

    missing = repo.update_provider(db_session, "nonexistent", name="nope")
    assert missing is None


def test_delete_provider(db_session):
    repo.ensure_self_provider(db_session)
    repo.create_provider(db_session, provider_id="openai", name="OpenAI", type="openai")
    assert repo.delete_provider(db_session, "openai") is True
    assert repo.get_provider(db_session, "openai") is None
    assert repo.delete_provider(db_session, "openai") is False


def test_delete_self_provider_is_forbidden(db_session):
    repo.ensure_self_provider(db_session)
    with pytest.raises(ValueError, match="cannot be deleted"):
        repo.delete_provider(db_session, "self")


def test_mask_apikey():
    assert repo.mask_apikey(None) is None
    assert repo.mask_apikey("") is None
    assert repo.mask_apikey("short") == "******"
    assert repo.mask_apikey("sk-1234567890abcdefghijklmnop") == "sk-1****mnop"


def test_card_crud_with_provider_id(db_session):
    repo.ensure_self_provider(db_session)
    provider = repo.create_provider(
        db_session, provider_id="openai", name="OpenAI", type="openai"
    )
    card = card_repo.upsert_card(
        db_session,
        {"id": "gpt-4o", "name": "GPT-4o", "kind": "llm", "providerId": "openai",
         "backendName": "llm.litellm", "deployment": "cloud"},
        source="agent",
        default_provider_id="self",
    )
    assert card.provider_id == "openai"
    assert card.model_id == "gpt-4o"

    default_card = card_repo.upsert_card(
        db_session,
        {"id": "local-whisper", "name": "Local Whisper", "kind": "stt",
         "backendName": "stt.faster-whisper"},
        source="agent",
        default_provider_id="self",
    )
    assert default_card.provider_id == "self"

    listed = card_repo.list_cards(db_session, provider_id="openai")
    assert len(listed) == 1
    assert listed[0].model_id == "gpt-4o"

    listed_self = card_repo.list_cards(db_session, provider_id="self")
    assert len(listed_self) == 1
    assert listed_self[0].model_id == "local-whisper"

    from sqlalchemy.orm import Session as _S
    db_session_2: _S = db_session
    out = card_repo.cards_json([card, default_card], db_session_2)
    assert out[0]["providerId"] == "openai"
    assert out[0]["providerName"] == "OpenAI"
    assert out[0]["providerType"] == "openai"
    assert out[1]["providerId"] == "self"
    assert out[1]["providerName"] == "Local Self-Hosted"


def test_cards_json_carries_provider_baseurl_and_apikey(db_session):
    """部署页按模型联动接入配置：卡随 /models 带出 provider 明文 baseurl/apikey。"""
    repo.ensure_self_provider(db_session)
    repo.create_provider(
        db_session, provider_id="gpustack", name="GPUStack", type="custom",
        apikey="gpustack_sk_123", baseurl="http://192.168.40.30/v1-openai",
    )
    card = card_repo.upsert_card(
        db_session,
        {"id": "qwen3-8b-gs", "name": "Qwen3-8B (GPUStack)", "kind": "llm",
         "providerId": "gpustack", "backendName": "llm.chat-completions", "deployment": "cloud"},
        source="user",
        default_provider_id="self",
    )
    out = card_repo.cards_json([card], db_session)
    assert out[0]["providerBaseurl"] == "http://192.168.40.30/v1-openai"
    assert out[0]["providerApikey"] == "gpustack_sk_123"