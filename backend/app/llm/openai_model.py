"""LanguageModel backed by the OpenAI Chat Completions API (JSON mode + Pydantic validation)."""

import json

from app.decision_engine.schemas import CombinedDecision, PolicyCondition, PolicySpec
from app.llm.base import ContextPassage, render_context
from app.llm.client import OpenAIChatClient
from app.llm.prompts import ANALYZE_SYSTEM, ANSWER_SYSTEM, FACTS_SYSTEM, POLICY_SYSTEM
from app.llm.schemas import FactExtraction, GeneratedAnswer, QuestionAnalysis


def _decision_brief(decision: CombinedDecision) -> str:
    """A compact, structured summary of the engine's result for the answer prompt."""
    lines = [
        f"verdict: {decision.verdict}",
        f"category: {decision.target_category or decision.subject}",
        f"summary: {decision.summary}",
        "conditions:",
    ]
    for d in decision.boolean_decisions:
        if decision.target_category and d.category and d.category.lower() != decision.target_category.lower():
            continue
        lines.append(
            f"- [{d.outcome}] {d.requirement} (user value: {d.user_value!r}; source {d.source})"
        )
    if decision.missing_information:
        lines.append(f"missing information: {', '.join(decision.missing_information)}")
    return "\n".join(lines)


class OpenAILanguageModel:
    def __init__(self, client: OpenAIChatClient):
        self._client = client
        self.name = f"openai:{client.model}"

    async def analyze_question(self, question: str) -> QuestionAnalysis:
        return await self._client.complete_json(
            task="analyze", system=ANALYZE_SYSTEM, user=f"Question: {question}", schema=QuestionAnalysis
        )

    async def extract_policy(
        self, question: str, analysis: QuestionAnalysis, passages: list[ContextPassage]
    ) -> PolicySpec:
        user = (
            f"User question: {question}\n"
            f"Category asked about: {analysis.target_category or 'not specified'}\n\n"
            f"Passages:\n{render_context(passages)}"
        )
        return await self._client.complete_json(task="extract_policy", system=POLICY_SYSTEM, user=user,
                                                schema=PolicySpec)

    async def extract_facts(self, question: str, conditions: list[PolicyCondition]) -> FactExtraction:
        attributes: dict[str, dict] = {}
        for c in conditions:
            attributes.setdefault(c.attribute, {"value_type": c.value_type.value,
                                                "meaning": c.attribute_description or c.description})
        user = f"Question: {question}\n\nAttributes to extract:\n{json.dumps(attributes, indent=1)}"
        return await self._client.complete_json(task="extract_facts", system=FACTS_SYSTEM, user=user,
                                                schema=FactExtraction)

    async def generate_answer(
        self,
        question: str,
        org_name: str,
        passages: list[ContextPassage],
        decision: CombinedDecision | None,
    ) -> GeneratedAnswer:
        parts = [f"Question: {question}", f"Context passages:\n{render_context(passages)}"]
        if decision is not None:
            parts.append(f"DECISION RESULT (computed by the decision engine):\n{_decision_brief(decision)}")
        return await self._client.complete_json(
            task="answer",
            system=ANSWER_SYSTEM.format(org_name=org_name),
            user="\n\n".join(parts),
            schema=GeneratedAnswer,
        )
