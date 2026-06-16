from __future__ import annotations

from typing import Any

from travel_agent.schemas import ContextPlan, RequestUnderstanding, validate_model


RISK_TOPIC_EXPANSION = {
    "child_in_group": ["children", "night_arrival", "baggage", "hotel_children"],
    "visa_manual_review": ["visas", "manual_review", "booking"],
    "manual_review": ["manual_review", "booking"],
}


def plan_context(understanding: RequestUnderstanding | dict[str, Any]) -> ContextPlan:
    request = _coerce_understanding(understanding)

    if request.missing_fields:
        return ContextPlan(
            route="clarification",
            needs_policy=False,
            needs_database=False,
            policy_topics=[],
            db_needs=[],
        )

    policy_topics = _plan_policy_topics(request)

    if request.intent == "info":
        return ContextPlan(
            route="info",
            needs_policy=True,
            needs_database=False,
            policy_topics=policy_topics,
            db_needs=[],
        )

    if request.intent == "data_lookup":
        return ContextPlan(
            route="data_lookup",
            needs_policy=False,
            needs_database=True,
            policy_topics=[],
            db_needs=_plan_data_lookup_needs(request),
        )

    if request.intent == "unsupported":
        return ContextPlan(
            route="risk",
            needs_policy=bool(policy_topics),
            needs_database=False,
            policy_topics=policy_topics,
            db_needs=[],
        )

    if request.intent in {"planning", "replanning"}:
        hard_risk = any(
            flag in {"visa_manual_review", "manual_review"} for flag in request.risk_flags
        )
        return ContextPlan(
            route="risk" if hard_risk else request.intent,
            needs_policy=True,
            needs_database=True,
            policy_topics=policy_topics,
            db_needs=_plan_planning_needs(request),
        )

    return ContextPlan(
        route="risk",
        needs_policy=bool(policy_topics),
        needs_database=False,
        policy_topics=policy_topics,
        db_needs=[],
    )


def _coerce_understanding(value: RequestUnderstanding | dict[str, Any]) -> RequestUnderstanding:
    if isinstance(value, RequestUnderstanding):
        return value
    return validate_model(RequestUnderstanding, value)


def _plan_policy_topics(request: RequestUnderstanding) -> list[str]:
    topics = list(request.policy_topics)
    for flag in request.risk_flags:
        topics.extend(RISK_TOPIC_EXPANSION.get(flag, []))

    for constraint in request.constraints:
        if constraint == "baggage_required":
            topics.extend(["baggage", "fares"])
        elif constraint == "avoid_night_arrival":
            topics.append("night_arrival")
        elif constraint == "breakfast_required":
            topics.append("hotel_breakfast")
        elif constraint == "free_cancellation_required":
            topics.extend(["cancellation", "hotel_cancellation"])
        elif constraint == "direct_flight":
            topics.append("direct_flight")
        elif constraint == "beach":
            topics.append("beach")
        elif constraint in {"hotel_5_required", "hotel_4plus_required"}:
            topics.append("hotel_breakfast")

    if request.intent in {"planning", "replanning"}:
        topics.append("booking")

    return _dedupe(topics)


def _plan_data_lookup_needs(request: RequestUnderstanding) -> list[str]:
    text = request.user_request.lower()
    needs: list[str] = []
    if request.group_id:
        needs.append("get_group")
    if request.group_id and any(word in text for word in ["участ", "состав", "members", "кто входит"]):
        needs.append("get_group_members")
    if "traveler" in text or "путешествен" in text:
        needs.append("get_traveler_preferences")
    if request.origin_city or request.destination or "рейс" in text or "flight" in text:
        needs.append("search_flights")
    if request.destination or "отел" in text or "hotel" in text:
        needs.append("search_hotels")
    if request.destination or "тур" in text or "tour" in text:
        needs.append("search_tours")
    return _dedupe(needs or ["build_trip_context" if request.group_id else "search_flights"])


def _plan_planning_needs(request: RequestUnderstanding) -> list[str]:
    if request.group_id:
        return ["build_trip_context"]

    needs: list[str] = []
    if request.origin_city or request.destination:
        needs.append("search_flights")
    if request.destination:
        needs.extend(["search_hotels", "search_tours"])
    if not needs:
        needs.extend(["search_flights", "search_hotels", "search_tours"])
    return _dedupe(needs)


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


__all__ = ["plan_context"]
