"""The question-processing pipeline behind POST /api/ask.

  Visitor question
    -> tenant identification          (application: token -> assistant -> organization, done by the route)
    -> question understanding         (LLM: classify + decompose -> QuestionAnalysis)
    -> knowledge retrieval            (hybrid search, filtered by organization_id, one search per sub-query)
    -> evidence classification        (System 1: is there enough evidence to answer at all?)
    -> [if a decision is required]
         policy extraction            (LLM: passages -> PolicySpec, i.e. rules as data)
         grounding check              (application: drop rules not traceable to a passage)
         fact extraction              (LLM: question -> typed facts; missing -> null)
         decision engine              (System 1: Boolean x N in parallel, then Choice + Score in parallel)
         aggregation                  (application: three-valued combination -> verdict)
    -> answer generation              (LLM: grounded answer from passages + decision result)
    -> references                     (application: passage labels -> "File.pdf — Page N")
    -> logging                        (question log + one row per executed decision)
"""

import logging
import re
import time
from collections import OrderedDict

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.decision_engine.executor import DecisionEngine
from app.decision_engine.models import classify_evidence
from app.decision_engine.schemas import (
    CombinedDecision,
    EvidenceClassification,
    EvidenceLabel,
    PolicySpec,
)
from app.llm.base import ContextPassage, LanguageModel
from app.llm.schemas import QuestionAnalysis, QuestionType
from app.models.assistant import Assistant
from app.models.logs import DecisionExecutionLog, QuestionLog, QuestionStatus
from app.rag.embeddings import Embedder, LocalHashEmbedder
from app.rag.retriever import HybridRetriever, RetrievedChunk
from app.rag.text import tokenize
from app.schemas.ask import (
    AskResponse,
    CategoryScore,
    ChoiceResult,
    ConditionResult,
    DecisionResult,
    PipelineStep,
    Reference,
)

logger = logging.getLogger(__name__)

NO_ANSWER_MESSAGE = (
    "I could not find sufficient information in this organization's knowledge base to answer your question."
)
MAX_CONTEXT_PASSAGES = 8

# Policy extraction is the most expensive LLM call; cache it per (org, passages, target).
# Chunk ids change whenever documents change, so stale entries are never hit.
_POLICY_CACHE: "OrderedDict[tuple, PolicySpec]" = OrderedDict()
_POLICY_CACHE_SIZE = 128


class _Timer:
    def __init__(self, steps: list[PipelineStep]):
        self.steps = steps

    def record(self, step: str, component: str, started: float, detail: str = "") -> None:
        self.steps.append(PipelineStep(step=step, component=component,
                                       duration_ms=round((time.perf_counter() - started) * 1000, 2), detail=detail))


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def ground_policy(policy: PolicySpec, passages: list[ContextPassage]) -> tuple[PolicySpec, int]:
    """Keep only conditions whose cited passage really contains the quoted text.

    This is the guard against hallucinated rules: a condition the LLM cannot trace back
    to a retrieved passage of this organization is dropped before any decision is made.
    """
    by_label = {p.label: _normalise(p.chunk.text) for p in passages}
    kept = []
    for condition in policy.conditions:
        text = by_label.get(condition.source)
        if text is None:
            continue
        quote = _normalise(condition.source_quote)
        if quote and quote in text:
            kept.append(condition)
            continue
        quote_tokens = set(tokenize(quote))
        if quote_tokens and len(quote_tokens & set(tokenize(text))) / len(quote_tokens) >= 0.8:
            kept.append(condition)
    used_categories = {c.category for c in kept if c.category}
    categories = [c for c in policy.categories if c.name in used_categories]
    dropped = len(policy.conditions) - len(kept)
    return PolicySpec(subject=policy.subject, categories=categories, conditions=kept), dropped


class AskPipeline:
    def __init__(self, db: Session, embedder: Embedder, language_model: LanguageModel,
                 engine: DecisionEngine | None = None):
        self.db = db
        self.embedder = embedder
        self.lm = language_model
        self.engine = engine or DecisionEngine()
        self.settings = get_settings()

    # ------------------------------------------------------------------ entry point
    async def ask(self, assistant: Assistant, question: str) -> AskResponse:
        started_total = time.perf_counter()
        org = assistant.organization
        steps: list[PipelineStep] = [PipelineStep(step="Tenant identified", component="application", duration_ms=0.0,
                                                  detail=f"assistant token -> organization '{org.name}'")]
        timer = _Timer(steps)
        log = QuestionLog(organization_id=org.id, assistant_id=assistant.id, question=question,
                          status=QuestionStatus.ERROR)
        self.db.add(log)
        self.db.flush()  # assigns log.id
        decisions_to_log: list[DecisionExecutionLog] = []

        try:
            response = await self._run(org.id, org.name, question, timer, log, decisions_to_log)
        except AppError:
            self._finish_log(log, decisions_to_log, started_total, status=QuestionStatus.ERROR)
            raise
        except Exception as exc:  # never leak internals to a public visitor
            logger.exception("Pipeline failed for question %s", log.id, exc_info=exc)
            self._finish_log(log, decisions_to_log, started_total, status=QuestionStatus.ERROR)
            raise AppError("The assistant could not process your question right now. Please try again.",
                           code="pipeline_failed", status_code=500) from exc

        log.answer = response.answer
        log.question_type = response.question_type
        log.verdict = response.decision.verdict if response.decision else None
        log.citations = [r.citation for r in response.references]
        self._finish_log(log, decisions_to_log, started_total, status=response.status)
        return response

    def _finish_log(self, log: QuestionLog, decisions: list[DecisionExecutionLog], started: float,
                    status: str) -> None:
        log.status = status
        log.latency_ms = int((time.perf_counter() - started) * 1000)
        for d in decisions:
            d.question_log_id = log.id
            self.db.add(d)
        self.db.commit()

    # ------------------------------------------------------------------ the pipeline
    async def _run(self, org_id: str, org_name: str, question: str, timer: _Timer, log: QuestionLog,
                   decision_logs: list[DecisionExecutionLog]) -> AskResponse:
        # 1. Question understanding (LLM)
        t = time.perf_counter()
        analysis: QuestionAnalysis = await self.lm.analyze_question(question)
        timer.record("Question understanding", "llm", t,
                     f"type={analysis.question_type}, requires_decision={analysis.requires_decision}, "
                     f"target={analysis.target_category or '-'}, sub_questions={len(analysis.sub_questions)}")

        # 2. Retrieval (tenant-scoped hybrid search over the original question + decomposed queries)
        t = time.perf_counter()
        queries = [question, *analysis.search_queries]
        if analysis.question_type == QuestionType.COMPARISON:
            queries += analysis.sub_questions
        retriever = HybridRetriever(self.db, self.embedder)
        chunks = await retriever.search_many(org_id, queries[:6], self.settings.retrieval_top_k)
        timer.record("Knowledge retrieval", "retrieval", t,
                     f"{len(queries[:6])} queries, {len(chunks)} candidate chunks (organization-scoped)")

        # 3. Evidence classification (System 1)
        t = time.perf_counter()
        min_vec = (self.settings.min_vector_score_local if isinstance(self.embedder, LocalHashEmbedder)
                   else self.settings.min_vector_score)
        evidence = classify_evidence(chunks, min_vector_score=min_vec,
                                     min_keyword_coverage=self.settings.min_keyword_coverage)
        timer.record("Evidence classification", "system1", t,
                     f"{evidence.label} (top vector {evidence.top_vector_score:.2f}, "
                     f"top keyword coverage {evidence.top_keyword_coverage:.2f})")
        decision_logs.append(DecisionExecutionLog(
            organization_id=org_id, decision_type="classification", decision_name="evidence_sufficiency",
            inputs={"chunks": len(chunks)}, output=evidence.model_dump(mode="json"), outcome=evidence.label))

        if evidence.label == EvidenceLabel.NONE or (
            analysis.question_type == QuestionType.OUT_OF_SCOPE and evidence.label != EvidenceLabel.SUFFICIENT
        ):
            return self._no_answer(log, analysis, timer, org_name)

        passages = self._select_passages(chunks, evidence)

        # 4. Structured decisions (LLM extracts rules + facts; System 1 decides; app combines)
        combined: CombinedDecision | None = None
        if analysis.requires_decision:
            combined = await self._decide(org_id, question, analysis, passages, timer, decision_logs)
            if combined is not None and combined.choice and combined.choice.requested_category_not_defined:
                # The visitor asked about an option the documents never define (e.g. a "Gold Scholarship").
                # Answering with another option's rules would be ungrounded, so say so and list what exists.
                return self._undefined_category(log, analysis, combined, passages, timer)

        # 5. Answer generation (LLM)
        t = time.perf_counter()
        generated = await self.lm.generate_answer(question, org_name, passages, combined)
        timer.record("Answer generation", "llm", t, f"answerable={generated.answerable}")

        if not generated.answerable and (combined is None or not combined.boolean_decisions):
            return self._no_answer(log, analysis, timer)

        # 6. References (application)
        references = self._references(passages, generated.used_sources, evidence)
        status = QuestionStatus.ANSWERED
        if combined is not None and combined.requires_human_review:
            status = QuestionStatus.NEEDS_REVIEW
        degraded = bool(getattr(self.lm, "degraded_steps", None))
        answer = generated.answer.strip()
        if degraded:
            answer += "\n\n(Note: the AI service was unavailable, so this answer was produced in a simplified mode.)"
        return AskResponse(
            question_id=log.id,
            status=status,
            answer=answer,
            question_type=analysis.question_type,
            references=references,
            decision=self._decision_result(combined, passages) if combined else None,
            pipeline=timer.steps,
            degraded=degraded,
        )

    async def _decide(self, org_id: str, question: str, analysis: QuestionAnalysis,
                      passages: list[ContextPassage], timer: _Timer,
                      decision_logs: list[DecisionExecutionLog]) -> CombinedDecision | None:
        # 4a. Policy extraction (LLM) - cached
        t = time.perf_counter()
        cache_key = (org_id, self.lm.name, analysis.target_category,
                     tuple(p.chunk.chunk_id for p in passages))
        policy = _POLICY_CACHE.get(cache_key)
        cached = policy is not None
        if policy is None:
            policy = await self.lm.extract_policy(question, analysis, passages)
        timer.record("Policy extraction", "llm", t,
                     f"{len(policy.conditions)} conditions, {len(policy.categories)} categories"
                     + (" (cached)" if cached else ""))

        # 4b. Grounding check (application)
        t = time.perf_counter()
        policy, dropped = ground_policy(policy, passages)
        if not cached and not getattr(self.lm, "degraded_steps", None):
            _POLICY_CACHE[cache_key] = policy
            if len(_POLICY_CACHE) > _POLICY_CACHE_SIZE:
                _POLICY_CACHE.popitem(last=False)
        timer.record("Rule grounding check", "application", t,
                     f"{len(policy.conditions)} conditions traceable to sources, {dropped} dropped")
        if not policy.conditions:
            return None

        # 4c. Fact extraction (LLM)
        t = time.perf_counter()
        facts = (await self.lm.extract_facts(question, policy.conditions)).facts
        known = sum(f.value is not None for f in facts)
        timer.record("Fact extraction", "llm", t, f"{known} of {len(facts)} attributes stated in the question")

        # 4d. Decision engine (System 1, parallel) + aggregation (application)
        t = time.perf_counter()
        try:
            combined = await self.engine.run(policy, facts, analysis.target_category)
        except Exception as exc:
            logger.exception("Decision engine failed", exc_info=exc)
            timer.record("Decision engine", "system1", t, "failed - answering without a structured decision")
            decision_logs.append(DecisionExecutionLog(
                organization_id=org_id, decision_type="engine", decision_name="decision_engine",
                inputs={}, output={}, outcome="ERROR", error=type(exc).__name__))
            return None
        timer.record("Decision engine", "system1", t,
                     f"{combined.parallel_tasks} decisions ({len(combined.boolean_decisions)} boolean in parallel, "
                     f"1 choice, {len(combined.scores)} score)")
        timer.steps.append(PipelineStep(step="Result combination", component="application", duration_ms=0.0,
                                        detail=f"verdict={combined.verdict}"))
        facts_by_attr = {f.attribute: f.model_dump(mode="json") for f in facts}
        for d in combined.boolean_decisions:
            decision_logs.append(DecisionExecutionLog(
                organization_id=org_id, decision_type="boolean", decision_name=d.requirement[:200],
                inputs={"condition_id": d.condition_id, "fact": facts_by_attr.get(d.attribute)},
                output=d.model_dump(mode="json"), outcome=d.outcome, duration_ms=d.duration_ms))
        if combined.choice:
            decision_logs.append(DecisionExecutionLog(
                organization_id=org_id, decision_type="choice", decision_name="policy_category",
                inputs={"requested": analysis.target_category, "options": combined.choice.options},
                output=combined.choice.model_dump(mode="json"), outcome=combined.choice.selected or "NONE"))
        for s in combined.scores:
            decision_logs.append(DecisionExecutionLog(
                organization_id=org_id, decision_type="score", decision_name=f"support:{s.category}"[:200],
                inputs={}, output=s.model_dump(mode="json"), outcome=s.band))
        decision_logs.append(DecisionExecutionLog(
            organization_id=org_id, decision_type="aggregate", decision_name="combined_verdict",
            inputs={}, output={"summary": combined.summary}, outcome=combined.verdict))
        return combined

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _select_passages(chunks: list[RetrievedChunk], evidence: EvidenceClassification) -> list[ContextPassage]:
        relevant = set(evidence.relevant_chunk_ids)
        ordered = [c for c in chunks if c.chunk_id in relevant] + [c for c in chunks if c.chunk_id not in relevant]
        return [ContextPassage(label=f"S{i + 1}", chunk=c) for i, c in enumerate(ordered[:MAX_CONTEXT_PASSAGES])]

    @staticmethod
    def _references(passages: list[ContextPassage], used: list[str],
                    evidence: EvidenceClassification) -> list[Reference]:
        by_label = {p.label: p for p in passages}
        chosen = [by_label[label] for label in dict.fromkeys(used) if label in by_label]
        if not chosen:  # the model gave no usable labels: cite the strongest evidence
            chosen = [p for p in passages if p.chunk.chunk_id in evidence.relevant_chunk_ids][:2]
        refs: dict[tuple[str, int], Reference] = {}
        for p in chosen:
            key = (p.chunk.document_name, p.chunk.page_number)
            if key not in refs:
                snippet = p.chunk.text[:240] + ("…" if len(p.chunk.text) > 240 else "")
                refs[key] = Reference(document_name=p.chunk.document_name, page_number=p.chunk.page_number,
                                      citation=p.chunk.citation_label, snippet=snippet)
        return list(refs.values())

    @staticmethod
    def _decision_result(combined: CombinedDecision, passages: list[ContextPassage]) -> DecisionResult:
        citation = {p.label: p.chunk.citation_label for p in passages}
        return DecisionResult(
            verdict=combined.verdict,
            target_category=combined.target_category,
            summary=combined.summary,
            conditions=[ConditionResult(id=d.condition_id, category=d.category, requirement=d.requirement,
                                        user_value=d.user_value, outcome=d.outcome, explanation=d.explanation,
                                        source=citation.get(d.source)) for d in combined.boolean_decisions],
            choice=ChoiceResult(options=combined.choice.options, selected=combined.choice.selected,
                                rationale=combined.choice.rationale) if combined.choice else None,
            scores=[CategoryScore(category=s.category, support_score=s.support_score, confidence=s.confidence,
                                  band=s.band) for s in combined.scores],
            missing_information=combined.missing_information,
            requires_human_review=combined.requires_human_review,
            parallel_tasks=combined.parallel_tasks,
        )

    def _undefined_category(self, log: QuestionLog, analysis: QuestionAnalysis, combined: CombinedDecision,
                            passages: list[ContextPassage], timer: _Timer) -> AskResponse:
        options = combined.choice.options if combined.choice else []
        requested = analysis.target_category or "the option you asked about"
        answer = f"The knowledge base does not describe a {requested}, so I cannot check your eligibility for it."
        if options:
            answer += " The documents define: " + ", ".join(options) + ". Ask about one of these instead."
        timer.steps.append(PipelineStep(step="No-answer decision", component="application", duration_ms=0.0,
                                        detail=f"requested category '{requested}' is not defined in the documents"))
        # Cite where the defined options come from, so the visitor can verify the list.
        sources = {d.source for d in combined.boolean_decisions}
        cited = [p for p in passages if p.label in sources]
        refs: dict[tuple[str, int], Reference] = {}
        for p in cited:
            refs.setdefault((p.chunk.document_name, p.chunk.page_number), Reference(
                document_name=p.chunk.document_name, page_number=p.chunk.page_number,
                citation=p.chunk.citation_label,
                snippet=p.chunk.text[:240] + ("…" if len(p.chunk.text) > 240 else "")))
        return AskResponse(question_id=log.id, status=QuestionStatus.NO_ANSWER, answer=answer,
                           question_type=analysis.question_type, references=list(refs.values()),
                           pipeline=timer.steps)

    def _no_answer(self, log: QuestionLog, analysis: QuestionAnalysis, timer: _Timer,
                   org_name: str = "") -> AskResponse:
        timer.steps.append(PipelineStep(step="No-answer decision", component="application", duration_ms=0.0,
                                        detail="knowledge base lacks the required information; LLM answer skipped"))
        answer = NO_ANSWER_MESSAGE
        if analysis.question_type == QuestionType.OUT_OF_SCOPE and org_name:
            answer = (f"Hi! I can answer questions about {org_name}'s documents, for example its policies, "
                      "procedures and eligibility rules. What would you like to know?")
        return AskResponse(question_id=log.id, status=QuestionStatus.NO_ANSWER, answer=answer,
                           question_type=analysis.question_type, references=[], pipeline=timer.steps)

