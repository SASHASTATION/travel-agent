from __future__ import annotations

import json
from typing import Type

from pydantic import BaseModel

from travel_agent.schemas import FinalAnswer, RequestUnderstanding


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


ANSWER_SYSTEM_PROMPT = """You are the final answer LLM in a travel planning workflow.

Use only the provided request understanding, context plan, policy chunks, SQLite tool
data, and deterministic candidate answer. Do not use QA or reference files as answer
sources. Do not invent IDs. If you include flight_id, hotel_id, or tour_id, it must
already exist in the candidate answer or SQLite context.

Return only JSON matching FinalAnswer. You may improve the human-readable `answer`,
but keep the candidate IDs and outcome_type unless the context clearly proves they
are unsafe.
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


def build_answer_prompt(
    *,
    user_request: str,
    understanding: dict,
    context_plan: dict,
    policy_chunks: list[dict],
    db_context: dict,
    candidate_answer: dict,
) -> str:
    schema = json.dumps(_model_schema(FinalAnswer), ensure_ascii=False, indent=2)
    payload = {
        "user_request": user_request,
        "understanding": understanding,
        "context_plan": context_plan,
        "policy_chunks": policy_chunks,
        "db_context": db_context,
        "candidate_answer": candidate_answer,
    }
    return (
        "Produce the final answer as FinalAnswer JSON.\n\n"
        f"Schema:\n{schema}\n\n"
        f"Context:\n{json.dumps(payload, ensure_ascii=False, indent=2)}"
    )


__all__ = [
    "CLASSIFIER_SYSTEM_PROMPT",
    "ANSWER_CONTEXT_PROMPT",
    "ANSWER_SYSTEM_PROMPT",
    "build_answer_prompt",
    "build_classifier_prompt",
]
