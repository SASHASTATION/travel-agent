from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

from travel_agent.config import (
    DEFAULT_OPENAI_MODEL,
    DEFAULT_OPENROUTER_MODEL,
)
from travel_agent.prompts import ANSWER_SYSTEM_PROMPT, build_answer_prompt
from travel_agent.schemas import FinalAnswer, validate_model


OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


@dataclass(frozen=True)
class LLMSettings:
    api_key: str | None
    base_url: str | None
    classifier_model: str
    answer_model: str
    default_headers: dict[str, str]


def get_llm_settings() -> LLMSettings:
    api_key = (
        os.getenv("TRAVEL_AGENT_LLM_API_KEY")
        or os.getenv("OPENROUTER_API_KEY")
        or os.getenv("OPENAI_API_KEY")
    )
    base_url = (
        os.getenv("TRAVEL_AGENT_LLM_BASE_URL")
        or os.getenv("OPENAI_BASE_URL")
        or os.getenv("OPENAI_API_BASE")
    )
    uses_openrouter = bool(os.getenv("OPENROUTER_API_KEY")) or (
        bool(base_url) and "openrouter.ai" in base_url.lower()
    )
    if uses_openrouter and not base_url:
        base_url = OPENROUTER_BASE_URL

    default_model = DEFAULT_OPENROUTER_MODEL if uses_openrouter else DEFAULT_OPENAI_MODEL
    classifier_model = (
        os.getenv("TRAVEL_AGENT_CLASSIFIER_MODEL")
        or os.getenv("TRAVEL_AGENT_LLM_MODEL")
        or default_model
    )
    answer_model = (
        os.getenv("TRAVEL_AGENT_ANSWER_MODEL")
        or os.getenv("TRAVEL_AGENT_LLM_MODEL")
        or default_model
    )

    headers = _headers_from_env()
    if uses_openrouter:
        referer = os.getenv("OPENROUTER_HTTP_REFERER") or os.getenv("OPENROUTER_SITE_URL")
        title = os.getenv("OPENROUTER_APP_TITLE") or os.getenv("OPENROUTER_APP_NAME")
        if referer:
            headers.setdefault("HTTP-Referer", referer)
        if title:
            headers.setdefault("X-Title", title)

    return LLMSettings(
        api_key=api_key,
        base_url=base_url,
        classifier_model=classifier_model,
        answer_model=answer_model,
        default_headers=headers,
    )


def has_llm_config() -> bool:
    return bool(get_llm_settings().api_key)


def get_classifier_llm() -> Any | None:
    settings = get_llm_settings()
    if not settings.api_key:
        return None
    try:
        from langchain_openai import ChatOpenAI
    except ImportError:
        return None
    return _make_chat_openai(ChatOpenAI, settings, settings.classifier_model)


def get_answer_llm() -> Any | None:
    settings = get_llm_settings()
    if not settings.api_key:
        return None
    try:
        from langchain_openai import ChatOpenAI
    except ImportError:
        return None
    return _make_chat_openai(ChatOpenAI, settings, settings.answer_model)


def generate_final_answer_with_llm(
    *,
    llm: Any,
    user_request: str,
    understanding: dict[str, Any],
    context_plan: dict[str, Any],
    policy_chunks: list[dict[str, Any]],
    db_context: dict[str, Any],
    candidate_answer: FinalAnswer,
) -> FinalAnswer:
    prompt = build_answer_prompt(
        user_request=user_request,
        understanding=understanding,
        context_plan=context_plan,
        policy_chunks=policy_chunks,
        db_context=db_context,
        candidate_answer=_model_dump(candidate_answer),
    )
    messages = [
        {"role": "system", "content": ANSWER_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

    if hasattr(llm, "with_structured_output"):
        structured = llm.with_structured_output(FinalAnswer)
        return _coerce_final_answer(structured.invoke(messages))

    if hasattr(llm, "invoke"):
        return _coerce_final_answer(llm.invoke(messages))

    if callable(llm):
        return _coerce_final_answer(llm(messages))

    raise TypeError("answer llm must be callable or expose invoke/with_structured_output")


def _coerce_final_answer(value: Any) -> FinalAnswer:
    if isinstance(value, FinalAnswer):
        return value
    if hasattr(value, "content"):
        value = value.content
    if isinstance(value, str):
        value = json.loads(value)
    if isinstance(value, dict):
        return validate_model(FinalAnswer, value)
    raise TypeError(f"Cannot parse answer LLM output of type {type(value)!r}")


def _model_dump(model: FinalAnswer) -> dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


def _make_chat_openai(chat_cls: Any, settings: LLMSettings, model: str) -> Any:
    kwargs: dict[str, Any] = {
        "model": model,
        "temperature": 0,
        "api_key": settings.api_key,
    }
    if settings.base_url:
        kwargs["base_url"] = settings.base_url
    if settings.default_headers:
        kwargs["default_headers"] = settings.default_headers
    return chat_cls(**kwargs)


def _headers_from_env() -> dict[str, str]:
    raw = os.getenv("TRAVEL_AGENT_LLM_HEADERS")
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(key): str(value) for key, value in data.items()}


__all__ = [
    "generate_final_answer_with_llm",
    "get_answer_llm",
    "get_classifier_llm",
    "get_llm_settings",
    "has_llm_config",
]
