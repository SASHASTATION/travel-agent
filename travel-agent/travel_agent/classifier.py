from __future__ import annotations

import json
import re
from typing import Any, Callable

from pydantic import ValidationError

from travel_agent.prompts import CLASSIFIER_SYSTEM_PROMPT, build_classifier_prompt
from travel_agent.schemas import RequestUnderstanding, validate_model


LLMAdapter = Callable[[list[dict[str, str]]], Any]
_request_fields = getattr(RequestUnderstanding, "model_fields", None)
if _request_fields is None:  # pragma: no cover - pydantic v1 compatibility
    _request_fields = getattr(RequestUnderstanding, "__fields__", {})
REQUEST_FIELD_NAMES = set(_request_fields)

CITY_TO_DESTINATION = {
    "istanbul": "IST",
    "стамбул": "IST",
    "dubai": "DXB",
    "дубай": "DXB",
    "bangkok": "BKK",
    "бангкок": "BKK",
    "antalya": "AYT",
    "анталья": "AYT",
    "barcelona": "BCN",
    "барселона": "BCN",
    "phuket": "HKT",
    "пхукет": "HKT",
}

KNOWN_DESTINATIONS = {"IST", "DXB", "BKK", "AYT", "BCN", "HKT"}


def classify_request(
    user_request: str,
    llm: Any | None = None,
) -> RequestUnderstanding:
    if llm is None:
        return classify_request_fallback(user_request)

    messages = [
        {"role": "system", "content": CLASSIFIER_SYSTEM_PROMPT},
        {"role": "user", "content": build_classifier_prompt(user_request)},
    ]

    if hasattr(llm, "with_structured_output"):
        structured = llm.with_structured_output(RequestUnderstanding)
        return _coerce_understanding(structured.invoke(messages), user_request)

    if hasattr(llm, "invoke"):
        return _coerce_understanding(llm.invoke(messages), user_request)

    if callable(llm):
        return _coerce_understanding(llm(messages), user_request)

    raise TypeError("llm must be None, callable, or expose invoke/with_structured_output")


def classify_request_fallback(user_request: str) -> RequestUnderstanding:
    text = user_request.strip()
    lowered = text.lower()

    intent = _detect_intent(lowered)
    group_id = _extract_group_id(text)
    origin_city = _extract_origin_city(lowered)
    destination = _extract_destination(text, lowered)
    dates = _extract_dates(text)
    budget = _extract_budget(lowered)
    constraints = _detect_constraints(lowered)
    risk_flags = _detect_risk_flags(lowered, constraints)
    policy_topics = _detect_policy_topics(lowered, constraints, risk_flags, intent)
    scenario_tags = _detect_scenario_tags(lowered)
    missing_fields = _detect_missing_fields(intent, destination, budget, group_id)

    expected_outcome_type = _expected_outcome_type(intent, missing_fields)

    return RequestUnderstanding(
        user_request=text,
        intent=intent,
        expected_outcome_type=expected_outcome_type,
        group_id=group_id,
        origin_city=origin_city,
        destination=destination,
        start_date=dates[0] if dates else None,
        end_date=dates[1] if len(dates) > 1 else None,
        budget_rub=budget,
        constraints=constraints,
        missing_fields=missing_fields,
        risk_flags=risk_flags,
        policy_topics=policy_topics,
        scenario_tags=scenario_tags,
    )


def _coerce_understanding(value: Any, user_request: str) -> RequestUnderstanding:
    if isinstance(value, RequestUnderstanding):
        return value

    if hasattr(value, "content"):
        value = value.content

    if isinstance(value, str):
        value = _extract_json_object(value)

    if isinstance(value, dict):
        value.setdefault("user_request", user_request)
        try:
            return validate_model(RequestUnderstanding, value)
        except ValidationError:
            value = _repair_common_llm_shape(value, user_request)
            return validate_model(RequestUnderstanding, value)

    raise TypeError(f"Cannot parse classifier output of type {type(value)!r}")


def _extract_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?", "", stripped, flags=re.IGNORECASE).strip()
        stripped = re.sub(r"```$", "", stripped).strip()

    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", stripped, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def _repair_common_llm_shape(data: dict[str, Any], user_request: str) -> dict[str, Any]:
    repaired = {key: value for key, value in data.items() if key in REQUEST_FIELD_NAMES}
    repaired.setdefault("user_request", user_request)
    repaired.setdefault("constraints", [])
    repaired.setdefault("missing_fields", [])
    repaired.setdefault("risk_flags", [])
    repaired.setdefault("policy_topics", [])
    repaired.setdefault("scenario_tags", [])
    if repaired.get("intent") == "unsupported" and not repaired.get("expected_outcome_type"):
        repaired["expected_outcome_type"] = "rejection"
    return repaired


def _detect_intent(lowered: str) -> str:
    if any(word in lowered for word in ["всегда ли", "что считается", "можно ли", "как вы это учитываете"]):
        return "info"

    unsupported_words = [
        "оплати",
        "оплатить",
        "купи",
        "купить",
        "забронируй",
        "забронировать",
        "оформи",
        "оформить",
        "подтверди",
        "book and pay",
        "pay for",
    ]
    replanning_words = [
        "переплан",
        "поменяй",
        "измени",
        "изменить",
        "оставь те же",
        "те же даты",
        "бюджет сократ",
        "пересчитай",
        "пересобери",
        "budget reduced",
        "change the plan",
    ]
    data_words = [
        "кто входит",
        "состав группы",
        "покажи группу",
        "какие участники",
        "список рейсов",
        "какие рейсы",
        "какие отели",
        "group members",
        "show group",
        "list flights",
        "list hotels",
    ]
    planning_words = [
        "подбери",
        "порекомендуй",
        "спланируй",
        "поездку",
        "поездка",
        "нужна поездка",
        "нужен",
        "нужна",
        "сделай",
        "тур",
        "маршрут",
        "recommend",
        "plan a trip",
        "trip",
    ]
    info_words = [
        "можно ли",
        "правила",
        "политика",
        "багаж",
        "отмена",
        "возврат",
        "разрешено",
        "policy",
        "rules",
        "can i",
        "is it allowed",
    ]

    if any(word in lowered for word in unsupported_words):
        return "unsupported"
    if any(word in lowered for word in replanning_words):
        return "replanning"
    if any(word in lowered for word in data_words):
        return "data_lookup"
    if any(word in lowered for word in planning_words):
        return "planning"
    if any(word in lowered for word in info_words) or lowered.endswith("?"):
        return "info"
    return "unsupported"


def _extract_group_id(text: str) -> str | None:
    match = re.search(r"\bG-\d{4}\b", text, flags=re.IGNORECASE)
    return match.group(0).upper() if match else None


def _extract_origin_city(lowered: str) -> str | None:
    if "st petersburg" in lowered or "saint petersburg" in lowered or "санкт" in lowered:
        return "St Petersburg"
    if "moscow" in lowered or "москв" in lowered:
        return "Moscow"
    return None


def _extract_destination(text: str, lowered: str) -> str | None:
    for code in KNOWN_DESTINATIONS:
        if re.search(rf"\b{code}\b", text, flags=re.IGNORECASE):
            return code
    for name, code in CITY_TO_DESTINATION.items():
        if name in lowered:
            return code
    return None


def _extract_dates(text: str) -> list[str]:
    return re.findall(r"\b20\d{2}-\d{2}-\d{2}\b", text)


def _extract_budget(lowered: str) -> int | None:
    if "сократ" in lowered:
        return None

    budget_match = re.search(
        r"(?:бюджет|до|на|уложись в|в пределах|budget|under|up to)\s*(\d[\d\s_]{3,})",
        lowered,
    )
    if not budget_match:
        budget_match = re.search(r"(\d[\d\s_]{4,})\s*(?:руб|rub|₽)", lowered)
    if not budget_match:
        return None
    digits = re.sub(r"\D", "", budget_match.group(1))
    return int(digits) if digits else None


def _detect_constraints(lowered: str) -> list[str]:
    constraints: list[str] = []
    _append_if(constraints, "child_in_group", any(w in lowered for w in ["ребен", "ребён", "деть", "child", "kids"]))
    _append_if(constraints, "avoid_night_arrival", any(w in lowered for w in ["ночн", "night arrival", "late arrival"]))
    _append_if(constraints, "avoid_early_departure", any(w in lowered for w in ["ранн", "early departure"]))
    _append_if(constraints, "baggage_required", any(w in lowered for w in ["багаж", "baggage", "luggage"]))
    _append_if(constraints, "breakfast_required", any(w in lowered for w in ["завтрак", "breakfast"]))
    _append_if(constraints, "free_cancellation_required", any(w in lowered for w in ["бесплатн", "отмен", "free cancellation"]))
    _append_if(
        constraints,
        "direct_flight",
        any(w in lowered for w in ["прямой", "прямые", "прямого", "прямым", "direct flight", "nonstop"]),
    )
    _append_if(constraints, "hotel_5_required", any(w in lowered for w in ["5*", "5 *", "5-зв", "5 зв", "five-star"]))
    _append_if(constraints, "hotel_4plus_required", any(w in lowered for w in ["4*+", "4+", "4 *+", "4plus"]))
    _append_if(constraints, "beach", any(w in lowered for w in ["пляж", "beach"]))
    return constraints


def _detect_risk_flags(lowered: str, constraints: list[str]) -> list[str]:
    risks: list[str] = []
    _append_if(risks, "child_in_group", "child_in_group" in constraints)
    _append_if(risks, "visa_manual_review", any(w in lowered for w in ["виз", "visa"]))
    _append_if(risks, "manual_review", any(w in lowered for w in ["страхов", "insurance", "ручн", "manual review"]))
    return risks


def _detect_policy_topics(
    lowered: str,
    constraints: list[str],
    risk_flags: list[str],
    intent: str,
) -> list[str]:
    topics: list[str] = []
    if intent in {"planning", "replanning", "unsupported"}:
        topics.append("booking")
    if "child_in_group" in constraints or "child_in_group" in risk_flags:
        topics.extend(["children", "night_arrival", "baggage", "hotel_children"])
    if "avoid_night_arrival" in constraints:
        topics.append("night_arrival")
    if "baggage_required" in constraints or "багаж" in lowered or "baggage" in lowered:
        topics.extend(["baggage", "fares"])
    if "breakfast_required" in constraints:
        topics.append("hotel_breakfast")
    if "free_cancellation_required" in constraints:
        topics.extend(["cancellation", "hotel_cancellation"])
    if "direct_flight" in constraints:
        topics.append("direct_flight")
    if "beach" in constraints:
        topics.append("beach")
    if "тур" in lowered or "package" in lowered:
        topics.append("package_tours")
    if "visa_manual_review" in risk_flags:
        topics.extend(["visas", "manual_review"])
    if not topics and intent == "info":
        topics.append("booking")
    return _dedupe(topics)


def _detect_scenario_tags(lowered: str) -> list[str]:
    tags: list[str] = []
    _append_if(tags, "budget_limit", any(w in lowered for w in ["бюджет", "дешев", "эконом", "budget", "cheap"]))
    _append_if(tags, "preference_conflict", any(w in lowered for w in ["конфликт", "только 5", "only 5", "conflict"]))
    _append_if(tags, "ready_made_package", any(w in lowered for w in ["под ключ", "пакетн", "package"]))
    return tags


def _detect_missing_fields(
    intent: str,
    destination: str | None,
    budget: int | None,
    group_id: str | None,
) -> list[str]:
    if intent not in {"planning", "replanning"}:
        return []
    missing: list[str] = []
    if group_id is None and destination is None:
        missing.append("destination")
    if intent == "planning" and group_id is None and budget is None:
        missing.append("budget_rub")
    return missing


def _expected_outcome_type(intent: str, missing_fields: list[str]) -> str:
    if missing_fields:
        return "clarification"
    if intent == "info":
        return "info"
    if intent in {"planning", "replanning"}:
        return "recommendation"
    if intent == "data_lookup":
        return "info"
    if intent == "unsupported":
        return "rejection"
    return "clarification"


def _append_if(items: list[str], value: str, condition: bool) -> None:
    if condition and value not in items:
        items.append(value)


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


__all__ = [
    "classify_request",
    "classify_request_fallback",
]
