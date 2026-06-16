from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, validator


Intent = Literal["info", "planning", "replanning", "data_lookup", "unsupported"]
OutcomeType = Literal[
    "info",
    "recommendation",
    "clarification",
    "rejection",
    "escalation",
]
ContextRoute = Literal[
    "clarification",
    "info",
    "data_lookup",
    "planning",
    "replanning",
    "risk",
]


class StrictBaseModel(BaseModel):
    class Config:
        extra = "forbid"
        anystr_strip_whitespace = True


class RequestUnderstanding(StrictBaseModel):
    user_request: str
    intent: Intent
    expected_outcome_type: OutcomeType
    group_id: str | None = None
    origin_city: str | None = None
    destination: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    budget_rub: int | None = None
    constraints: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    risk_flags: list[str] = Field(default_factory=list)
    policy_topics: list[str] = Field(default_factory=list)
    scenario_tags: list[str] = Field(default_factory=list)

    @validator(
        "constraints",
        "missing_fields",
        "risk_flags",
        "policy_topics",
        "scenario_tags",
        pre=True,
    )
    def _coerce_string_lists(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [value] if value else []
        return [str(item).strip() for item in value if str(item).strip()]


class ContextPlan(StrictBaseModel):
    route: ContextRoute
    needs_policy: bool
    needs_database: bool
    policy_topics: list[str] = Field(default_factory=list)
    db_needs: list[str] = Field(default_factory=list)

    @validator("policy_topics", "db_needs", pre=True)
    def _coerce_lists(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            return [value] if value else []
        return [str(item).strip() for item in value if str(item).strip()]


class PolicyChunk(StrictBaseModel):
    chunk_id: str
    source: str
    heading: str
    text: str
    topics: list[str] = Field(default_factory=list)
    score: float = 0.0


class TripContext(StrictBaseModel):
    group: dict[str, Any] | None = None
    members: list[dict[str, Any]] = Field(default_factory=list)
    flights: list[dict[str, Any]] = Field(default_factory=list)
    hotels: list[dict[str, Any]] = Field(default_factory=list)
    tours: list[dict[str, Any]] = Field(default_factory=list)


class FinalAnswer(StrictBaseModel):
    outcome_type: OutcomeType
    answer: str
    flight_id: str | None = None
    hotel_id: str | None = None
    tour_id: str | None = None
    estimated_total_price: int | None = None
    requires_human_review: bool = False


def model_to_dict(model: BaseModel) -> dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()
