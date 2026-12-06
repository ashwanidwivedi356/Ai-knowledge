"""The language-model interface used by the question pipeline.

Two implementations exist:
  * OpenAILanguageModel (app/llm/openai_model.py) - the real LLM, used in normal operation.
  * LocalLanguageModel  (app/llm/local_model.py)  - deterministic heuristics (keyword rules and
    regular expressions). It lets the full pipeline run offline (automated tests, demos without
    an API key) and is the fallback when the LLM API fails. Its coverage is intentionally narrow.
"""

from dataclasses import dataclass
from typing import Protocol

from app.decision_engine.schemas import CombinedDecision, PolicyCondition, PolicySpec
from app.llm.schemas import FactExtraction, GeneratedAnswer, QuestionAnalysis
from app.rag.retriever import RetrievedChunk


@dataclass(frozen=True)
class ContextPassage:
    """A retrieved chunk as shown to a language model, labelled S1, S2, ..."""

    label: str
    chunk: RetrievedChunk

    def render(self) -> str:
        return f"[{self.label}] ({self.chunk.citation_label})\n{self.chunk.text}"


def render_context(passages: list[ContextPassage]) -> str:
    return "\n\n".join(p.render() for p in passages)


class LanguageModel(Protocol):
    name: str

    async def analyze_question(self, question: str) -> QuestionAnalysis: ...

    async def extract_policy(
        self, question: str, analysis: QuestionAnalysis, passages: list[ContextPassage]
    ) -> PolicySpec: ...

    async def extract_facts(self, question: str, conditions: list[PolicyCondition]) -> FactExtraction: ...

    async def generate_answer(
        self,
        question: str,
        org_name: str,
        passages: list[ContextPassage],
        decision: CombinedDecision | None,
    ) -> GeneratedAnswer: ...
