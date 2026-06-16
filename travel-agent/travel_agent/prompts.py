from __future__ import annotations

import json
from typing import Type

from pydantic import BaseModel

from travel_agent.schemas import RequestUnderstanding


CLASSIFIER_SYSTEM_PROMPT = """You are the classifier for a travel planning workflow.

Return only JSON that matches the RequestUnderstanding schema. Do not call tools,
do not choose flights, hotels, or tours, and do not write the final answer.

Intent values:
- info: user asks about service rules or policies.
- planning: user wants a new trip recommendation.
- replanning: user changes constraints for an existing or previously discussed plan.
- data_lookup: user asks for concrete structured data, such as group members or options.
- unsupported: user asks for actions outside this agent, such as payment or booking.

Expected outcome values:
- info, recommendation, clarification, rejection, escalation.

Use stable topic names such as children, night_arrival, baggage, fares,
hotel_breakfast, hotel_cancellation, package_tours, dates, budget, visas,
manual_review, direct_flight, beach, city_break.
"""


ANSWER_CONTEXT_PROMPT = """Use the classified request, context plan, retrieved policy
chunks, and SQLite tool data to answer. Do not invent flight_id, hotel_id, or tour_id.
Do not use data/reference or data/qa as answer sources.
"""


def _model_schema(model: Type[BaseModel]) -> dict:
    if hasattr(model, "model_json_schema"):
        return model.model_json_schema()
    return model.schema()


def build_classifier_prompt(user_request: str) -> str:
    schema = json.dumps(_model_schema(RequestUnderstanding), ensure_ascii=False, indent=2)
    return (
        "Classify this user request into RequestUnderstanding JSON.\n\n"
        f"Schema:\n{schema}\n\n"
        f"User request:\n{user_request}"
    )


__all__ = [
    "CLASSIFIER_SYSTEM_PROMPT",
    "ANSWER_CONTEXT_PROMPT",
    "build_classifier_prompt",
]
