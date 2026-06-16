from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from travel_agent.classifier import classify_request
from travel_agent.context_planner import plan_context
from travel_agent.retriever import load_policy_chunks, retrieve_policy
from travel_agent.schemas import ContextPlan, FinalAnswer, RequestUnderstanding


class FakeLLM:
    def invoke(self, messages):
        return {
            "user_request": "ignored",
            "intent": "info",
            "expected_outcome_type": "info",
            "policy_topics": ["baggage"],
            "extra_from_model": "must be ignored",
        }


def test_request_understanding_contract():
    request = RequestUnderstanding(
        user_request="Plan a trip to Istanbul for 180000 RUB",
        intent="planning",
        expected_outcome_type="recommendation",
        destination="IST",
        budget_rub=180000,
    )

    assert request.constraints == []
    assert request.destination == "IST"


def test_final_answer_contract_allows_known_ids():
    answer = FinalAnswer(
        outcome_type="recommendation",
        answer="Use FL-102 and HT-045.",
        flight_id="FL-102",
        hotel_id="HT-045",
        estimated_total_price=130500,
    )

    assert answer.requires_human_review is False


def test_fallback_classifier_planning_with_child_policy_topics():
    understanding = classify_request(
        "Подбери поездку в Стамбул для семьи с ребенком, бюджет 180000."
    )

    assert understanding.intent == "planning"
    assert understanding.destination == "IST"
    assert understanding.budget_rub == 180000
    assert "child_in_group" in understanding.constraints
    assert "night_arrival" in understanding.policy_topics


def test_fallback_classifier_data_lookup_group_members():
    understanding = classify_request("Кто входит в группу G-0001?")

    assert understanding.intent == "data_lookup"
    assert understanding.group_id == "G-0001"
    assert understanding.expected_outcome_type == "info"


def test_classifier_accepts_llm_adapter_json():
    understanding = classify_request("Какие правила по багажу?", llm=FakeLLM())

    assert understanding.intent == "info"
    assert understanding.policy_topics == ["baggage"]


def test_context_planner_info_uses_only_policy():
    understanding = RequestUnderstanding(
        user_request="Можно ли семье с ребенком рекомендовать ночной прилет?",
        intent="info",
        expected_outcome_type="info",
        risk_flags=["child_in_group"],
        policy_topics=["night_arrival"],
    )

    plan = plan_context(understanding)

    assert plan == ContextPlan(
        route="info",
        needs_policy=True,
        needs_database=False,
        policy_topics=["night_arrival", "children", "baggage", "hotel_children"],
        db_needs=[],
    )


def test_context_planner_group_planning_uses_trip_context():
    understanding = RequestUnderstanding(
        user_request="Подбери поездку для G-0001",
        intent="planning",
        expected_outcome_type="recommendation",
        group_id="G-0001",
        policy_topics=["baggage"],
    )

    plan = plan_context(understanding)

    assert plan.route == "planning"
    assert plan.needs_policy is True
    assert plan.needs_database is True
    assert plan.db_needs == ["build_trip_context"]
    assert "booking" in plan.policy_topics


def test_context_planner_missing_fields_routes_to_clarification():
    understanding = RequestUnderstanding(
        user_request="Подбери поездку",
        intent="planning",
        expected_outcome_type="clarification",
        missing_fields=["destination", "budget_rub"],
    )

    plan = plan_context(understanding)

    assert plan.route == "clarification"
    assert plan.needs_policy is False
    assert plan.needs_database is False


def test_retriever_loads_only_policy_documents():
    chunks = load_policy_chunks()

    assert chunks
    assert {chunk.source for chunk in chunks} == {
        "01_booking_rules.md",
        "02_baggage_and_fares.md",
        "03_hotel_policy.md",
        "04_package_tours.md",
    }


def test_retriever_rejects_qa_sources():
    qa_dir = ROOT / "data" / "qa"

    try:
        load_policy_chunks(documents_dir=qa_dir)
    except ValueError as exc:
        assert "data/qa" in str(exc)
    else:
        raise AssertionError("qa sources must not be used for policy retrieval")


def test_retriever_scores_requested_topics():
    chunks = retrieve_policy(
        "Можно ли семье с ребенком рекомендовать ночной прилет?",
        policy_topics=["children", "night_arrival"],
        top_k=2,
    )

    assert len(chunks) == 2
    assert chunks[0].score >= chunks[1].score
    assert any(topic in chunks[0].topics for topic in ["children", "night_arrival"])
