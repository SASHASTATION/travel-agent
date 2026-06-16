from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from travel_agent.llm import OPENROUTER_BASE_URL, get_llm_settings, has_llm_config


def test_llm_config_uses_openrouter_defaults(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("TRAVEL_AGENT_LLM_API_KEY", raising=False)
    monkeypatch.delenv("TRAVEL_AGENT_LLM_BASE_URL", raising=False)
    monkeypatch.delenv("TRAVEL_AGENT_LLM_MODEL", raising=False)
    monkeypatch.delenv("TRAVEL_AGENT_CLASSIFIER_MODEL", raising=False)
    monkeypatch.delenv("TRAVEL_AGENT_ANSWER_MODEL", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("OPENROUTER_HTTP_REFERER", "https://example.test")
    monkeypatch.setenv("OPENROUTER_APP_TITLE", "travel-agent-test")

    settings = get_llm_settings()

    assert has_llm_config() is True
    assert settings.api_key == "test-key"
    assert settings.base_url == OPENROUTER_BASE_URL
    assert settings.classifier_model == "openai/gpt-4o-mini"
    assert settings.answer_model == "openai/gpt-4o-mini"
    assert settings.default_headers["HTTP-Referer"] == "https://example.test"
    assert settings.default_headers["X-Title"] == "travel-agent-test"


def test_llm_config_uses_generic_base_url(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("TRAVEL_AGENT_CLASSIFIER_MODEL", raising=False)
    monkeypatch.delenv("TRAVEL_AGENT_ANSWER_MODEL", raising=False)
    monkeypatch.setenv("TRAVEL_AGENT_LLM_API_KEY", "provider-key")
    monkeypatch.setenv("TRAVEL_AGENT_LLM_BASE_URL", "http://localhost:8000/v1")
    monkeypatch.setenv("TRAVEL_AGENT_LLM_MODEL", "local-model")
    monkeypatch.setenv("TRAVEL_AGENT_LLM_HEADERS", '{"X-Test":"yes"}')

    settings = get_llm_settings()

    assert settings.api_key == "provider-key"
    assert settings.base_url == "http://localhost:8000/v1"
    assert settings.classifier_model == "local-model"
    assert settings.answer_model == "local-model"
    assert settings.default_headers == {"X-Test": "yes"}
