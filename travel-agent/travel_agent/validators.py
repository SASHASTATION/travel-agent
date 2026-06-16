from __future__ import annotations

import sqlite3
from typing import Any

from travel_agent.schemas import FinalAnswer, RequestUnderstanding
from travel_agent.tools import get_flight, get_hotel, get_tour


def validate_answer(
    answer: FinalAnswer,
    *,
    understanding: RequestUnderstanding | None = None,
    conn: sqlite3.Connection | None = None,
) -> dict[str, Any]:
    issues: list[dict[str, str]] = []

    _validate_existing_id(issues, "flight_id", answer.flight_id, get_flight, conn)
    _validate_existing_id(issues, "hotel_id", answer.hotel_id, get_hotel, conn)
    _validate_existing_id(issues, "tour_id", answer.tour_id, get_tour, conn)

    if understanding is not None:
        if _has_manual_risk(understanding) and not answer.requires_human_review:
            issues.append(
                {
                    "code": "manual_risk_not_marked",
                    "message": "Manual or visa risk must require human review.",
                }
            )

        if (
            "child_in_group" in understanding.risk_flags
            and answer.flight_id
            and not answer.requires_human_review
        ):
            flight = get_flight(answer.flight_id, conn=conn)
            if flight["ok"] and flight["data"].get("is_night_arrival"):
                issues.append(
                    {
                        "code": "child_with_night_arrival",
                        "message": "Night arrival for a child group needs explicit review.",
                    }
                )

    return {
        "ok": not issues,
        "issues": issues,
        "requires_repair": bool(issues),
    }


def _validate_existing_id(
    issues: list[dict[str, str]],
    field: str,
    value: str | None,
    getter,
    conn: sqlite3.Connection | None,
) -> None:
    if not value:
        return
    result = getter(value, conn=conn)
    if not result["ok"]:
        issues.append(
            {
                "code": f"{field}_not_found",
                "message": f"{field}={value} does not exist in SQLite.",
            }
        )


def _has_manual_risk(understanding: RequestUnderstanding) -> bool:
    hard_flags = {"visa_manual_review", "manual_review"}
    return bool(hard_flags & set(understanding.risk_flags))


__all__ = ["validate_answer"]
