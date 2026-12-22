"""The agent switches are read in exactly one place, and only 'serve' hosts them."""

from __future__ import annotations

import pytest

from speech_to_speech.agent_integration import (
    AUTOSTART_ENV,
    AgentIntegrationError,
    AgentOptions,
    build_embedded_agent,
    parse_agent_arguments,
    read_switch,
    validate_agent_options,
)
from speech_to_speech.unified_settings import override_settings

_AGENT_ENABLED = "runtime.agent.enabled"


def test_switch_defaults_to_off():
    with override_settings({_AGENT_ENABLED: ""}):
        options, remaining = parse_agent_arguments(["serve", "--port", "9999"])
    assert options.autostart is False
    assert options.explicit is False
    assert remaining == ["serve", "--port", "9999"]


def test_env_turns_it_on_and_the_flag_wins():
    with override_settings({_AGENT_ENABLED: "yes"}):
        options, remaining = parse_agent_arguments(["serve", "--with-agent"])
    assert options.autostart is True
    assert options.explicit is True
    assert remaining == ["serve"]


def test_no_with_agent_overrides_the_environment():
    with override_settings({_AGENT_ENABLED: "true"}):
        options, _ = parse_agent_arguments(["serve", "--no-with-agent"])
    assert options.autostart is False


def test_both_flags_together_are_rejected():
    with override_settings({_AGENT_ENABLED: ""}):
        with pytest.raises(AgentIntegrationError, match="conflicts"):
            parse_agent_arguments(["serve", "--with-agent", "--no-with-agent"])


@pytest.mark.parametrize("value", ["maybe", "2", "enabled"])
def test_illegal_boolean_names_the_variable(value):
    with override_settings({_AGENT_ENABLED: value}):
        with pytest.raises(AgentIntegrationError, match=AUTOSTART_ENV):
            read_switch(AUTOSTART_ENV)


@pytest.mark.parametrize(("value", "expected"), [("1", True), ("ON", True), ("off", False), ("", False)])
def test_boolean_spellings(value, expected):
    with override_settings({_AGENT_ENABLED: value}):
        assert read_switch(AUTOSTART_ENV) is expected


def test_the_switch_is_stripped_before_the_file_mode_sees_it():
    """`-f` mode rejects unknown options outright, so the flag must be gone by then."""
    with override_settings({_AGENT_ENABLED: ""}):
        _, remaining = parse_agent_arguments(["serve", "-f", "prod.yaml", "--with-agent"])
    assert "--with-agent" not in remaining
    assert remaining == ["serve", "-f", "prod.yaml"]


def test_validation_is_a_no_op_when_the_switch_is_off():
    with override_settings({"runtime.agent.console_url": "", "runtime.agent.machine_id": ""}):
        validate_agent_options(AgentOptions(autostart=False))
        validate_agent_options(None)


def test_validation_names_the_missing_variables():
    with override_settings({
        _AGENT_ENABLED: "true",
        "runtime.agent.console_url": "",
        "runtime.agent.machine_id": "node-a",
    }):
        with pytest.raises(AgentIntegrationError, match="S2S_AGENT_CONSOLE_URL"):
            validate_agent_options(AgentOptions(autostart=True))
    with override_settings({"runtime.agent.console_url": "http://console:8080"}):
        validate_agent_options(AgentOptions(autostart=True))


def test_building_an_agent_requires_the_switch():
    with override_settings({_AGENT_ENABLED: ""}):
        with pytest.raises(AgentIntegrationError):
            build_embedded_agent(AgentOptions(autostart=False))


def test_building_an_agent_shares_the_given_stop_event(tmp_path):
    import threading

    with override_settings({
        _AGENT_ENABLED: "true",
        "runtime.agent.console_url": "http://console:8080",
        "runtime.agent.machine_id": "node-a",
        "runtime.agent.token_file": str(tmp_path / "token"),
    }):
        event = threading.Event()
        agent = build_embedded_agent(AgentOptions(autostart=True), stop_event=event)
    assert agent.stop_event is event
    assert agent.embedded is True
