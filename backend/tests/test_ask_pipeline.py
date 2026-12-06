"""End-to-end question tests over the sample knowledge bases (sample_data/test_questions.json)."""

import json

import pytest

from app.services.ask_service import NO_ANSWER_MESSAGE
from tests.conftest import SAMPLE_DIR, ask

QUESTIONS = json.loads((SAMPLE_DIR / "test_questions.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", QUESTIONS, ids=[q["id"] for q in QUESTIONS])
def test_sample_question(client, demo_orgs, case):
    resp = ask(client, demo_orgs[case["organization"]]["token"], case["question"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == case["expected_status"], body["answer"]

    if case["expected_status"] == "no_answer":
        assert body["answer"] == NO_ANSWER_MESSAGE
        assert body["references"] == []
        return

    citations = [r["citation"] for r in body["references"]]
    assert citations, "answers must carry document references"
    assert any(c.startswith(case["expected_source"]) and " — Page " in c for c in citations), citations
    if "expected_text" in case:
        assert case["expected_text"].lower() in body["answer"].lower(), body["answer"]
    if "expected_verdict" in case:
        assert body["decision"] is not None, "decision questions must go through the decision engine"
        assert body["decision"]["verdict"] == case["expected_verdict"], body["decision"]


def test_multi_decision_question_pipeline_shape(client, demo_orgs):
    """The flagship example: LLM decomposes, System 1 decides in parallel, app combines, LLM answers."""
    body = ask(client, demo_orgs["organization_a"]["token"],
               "Am I eligible for the Merit Scholarship if I am in my second year, my CGPA is 8.5, "
               "and I already receive a sports scholarship?").json()
    decision = body["decision"]
    merit = {c["requirement"]: c for c in decision["conditions"] if c["category"] == "Merit Scholarship"}
    outcomes = sorted(c["outcome"] for c in merit.values())
    assert outcomes == ["FALSE", "TRUE", "TRUE", "UNKNOWN"]  # other scholarship, year, CGPA, attendance
    assert decision["choice"]["selected"] == "Merit Scholarship"
    assert {s["category"] for s in decision["scores"]} >= {"Merit Scholarship"}
    assert decision["parallel_tasks"] >= len(decision["conditions"]) + 1
    # every condition is traceable to a page of the organization's document
    assert all(c["source"] and c["source"].startswith("Scholarship_Rules.pdf — Page") for c in merit.values())

    components = [(s["step"], s["component"]) for s in body["pipeline"]]
    assert ("Question understanding", "llm") in components
    assert ("Knowledge retrieval", "retrieval") in components
    assert ("Policy extraction", "llm") in components
    assert ("Decision engine", "system1") in components
    assert ("Result combination", "application") in components
    assert ("Answer generation", "llm") in components


def test_empty_question_rejected(client, demo_orgs):
    resp = ask(client, demo_orgs["organization_a"]["token"], "   ")
    assert resp.status_code == 422
    assert "question" in resp.json()["error"]["message"].lower()


def test_overlong_question_rejected(client, demo_orgs):
    resp = ask(client, demo_orgs["organization_a"]["token"], "why " * 400)
    assert resp.status_code == 422


def test_invalid_token_rejected(client):
    resp = ask(client, "ast_this-token-does-not-exist", "What are the library hours?")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "invalid_assistant_token"


def test_empty_knowledge_base_gives_no_answer(client, org):
    token = client.get("/api/assistant", headers=org["headers"]).json()["token"]
    body = ask(client, token, "What is the leave policy?").json()
    assert body["status"] == "no_answer"


def test_questions_are_logged_for_analytics(client, demo_orgs):
    account = demo_orgs["organization_b"]
    before = client.get("/api/analytics/overview", headers=account["headers"]).json()
    ask(client, account["token"], "What is the per diem for domestic travel?")
    ask(client, account["token"], "What is the company's stock option vesting schedule?")
    after = client.get("/api/analytics/overview", headers=account["headers"]).json()
    assert after["total_questions"] == before["total_questions"] + 2
    assert after["answered"] == before["answered"] + 1
    assert after["no_answer"] == before["no_answer"] + 1
    assert after["recent_questions"][0]["question"].startswith("What is the company")


def test_llm_failure_falls_back_gracefully(client, demo_orgs, monkeypatch):
    """If every LLM call fails, the resilient wrapper answers with the local model and flags it."""
    from app.api import routes
    from app.core.errors import AIServiceError
    from app.llm.local_model import LocalLanguageModel
    from app.llm.provider import ResilientLanguageModel
    from app.main import app

    class BrokenLLM:
        name = "broken"

        def __getattr__(self, _):
            async def fail(*args, **kwargs):
                raise AIServiceError("simulated outage")
            return fail

    app.dependency_overrides[routes.build_language_model] = lambda: ResilientLanguageModel(BrokenLLM(),
                                                                                         LocalLanguageModel())
    try:
        body = ask(client, demo_orgs["organization_b"]["token"], "What is the per diem for domestic travel?").json()
    finally:
        app.dependency_overrides.clear()
    assert body["status"] == "answered"
    assert body["degraded"] is True
    assert "3,000" in body["answer"]


@pytest.mark.parametrize("org_key,question,sides", [
    ("organization_a", "Compare the Merit Scholarship and the Need-Based Scholarship.",
     {"Merit Scholarship": "50% waiver", "Need-Based Scholarship": "600,000"}),
    ("organization_b", "What is the difference between annual leave and sick leave?",
     {"Annual Leave": "24 days", "Sick Leave": "12 days"}),
])
def test_comparison_covers_every_compared_option(client, demo_orgs, org_key, question, sides):
    """A comparison must describe each side, not just whichever one ranks highest."""
    body = ask(client, demo_orgs[org_key]["token"], question).json()
    assert body["status"] == "answered" and body["question_type"] == "comparison"
    for option, fact in sides.items():
        assert option in body["answer"], body["answer"]
        assert fact.lower() in body["answer"].lower(), body["answer"]


def test_answer_contains_the_specific_fact_asked_for(client, demo_orgs):
    """Topic words ('Merit Scholarship') must not outrank the asked-for detail ('award')."""
    body = ask(client, demo_orgs["organization_a"]["token"],
               "What is the award amount of the Merit Scholarship?").json()
    assert body["status"] == "answered"
    assert "50% waiver" in body["answer"], body["answer"]
    assert "Scholarship_Rules.pdf — Page 2" in [r["citation"] for r in body["references"]]


def test_eligibility_for_undefined_category_is_not_answered_with_other_rules(client, demo_orgs):
    body = ask(client, demo_orgs["organization_a"]["token"],
               "Am I eligible for the Gold Scholarship? I am in second year with CGPA 9.").json()
    assert body["status"] == "no_answer"
    assert "does not describe a Gold Scholarship" in body["answer"]
    assert "Merit Scholarship" in body["answer"]  # tells the visitor which options do exist
    assert body["decision"] is None
    assert all(r["citation"].startswith("Scholarship_Rules.pdf — Page") for r in body["references"])


def test_greeting_gets_a_helpful_reply_not_an_error(client, demo_orgs):
    body = ask(client, demo_orgs["organization_a"]["token"], "Hello").json()
    assert body["status"] == "no_answer" and body["question_type"] == "out_of_scope"
    assert "Greenfield" in body["answer"] and body["references"] == []
