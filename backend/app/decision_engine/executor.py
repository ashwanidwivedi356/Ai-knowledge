"""Runs decision models, in parallel where they are independent.

Execution plan:
  Stage 1 - one Boolean decision per policy condition. Conditions are independent
            of each other, so they run concurrently (asyncio.gather over worker
            threads). A failure in one decision is isolated and becomes ERROR.
  Stage 2 - the Choice decision and one Score decision per category. They depend
            on Stage 1 but not on each other, so they also run concurrently.
  Stage 3 - application-level aggregation (see aggregator.py).

The models themselves are cheap pure functions; the concurrent design matters
when a decision model is slower (e.g. a remote ML model or rules service), and
it keeps every decision an independent, separately logged unit of work.
"""

import asyncio
import logging
import time

from app.decision_engine.aggregator import combine_decisions
from app.decision_engine.models import evaluate_condition, score_category, select_category
from app.decision_engine.schemas import (
    BooleanDecision,
    CombinedDecision,
    PolicyCondition,
    PolicySpec,
    TruthValue,
    UserFact,
)

logger = logging.getLogger(__name__)


async def _run_boolean(condition: PolicyCondition, facts: dict[str, UserFact]) -> BooleanDecision:
    started = time.perf_counter()
    try:
        decision = await asyncio.to_thread(evaluate_condition, condition, facts)
    except Exception as exc:  # isolate failures: one broken decision must not sink the others
        logger.warning("Decision %s failed: %s", condition.id, exc)
        decision = BooleanDecision(
            condition_id=condition.id,
            category=condition.category,
            question=f"Does the user satisfy: {condition.description}?",
            attribute=condition.attribute,
            user_value=None,
            requirement=condition.description,
            outcome=TruthValue.ERROR,
            explanation="This condition could not be evaluated automatically.",
            source=condition.source,
        )
    decision.duration_ms = round((time.perf_counter() - started) * 1000, 3)
    return decision


class DecisionEngine:
    async def run(
        self,
        policy: PolicySpec,
        facts: list[UserFact],
        requested_category: str | None = None,
    ) -> CombinedDecision:
        started = time.perf_counter()
        facts_by_attr = {f.attribute: f for f in facts}

        # Stage 1: independent Boolean decisions, in parallel.
        booleans = list(
            await asyncio.gather(*(_run_boolean(c, facts_by_attr) for c in policy.conditions))
        )

        # Stage 2: Choice + Score decisions, in parallel with each other.
        categories = policy.categories
        choice_task = asyncio.to_thread(select_category, categories, booleans, requested_category)
        score_tasks = [asyncio.to_thread(score_category, c.name, booleans) for c in categories]
        choice, *scores = await asyncio.gather(choice_task, *score_tasks)

        # Stage 3: application logic combines everything into one result.
        combined = combine_decisions(
            subject=policy.subject,
            booleans=booleans,
            choice=choice,
            scores=list(scores),
        )
        combined.parallel_tasks = len(booleans) + 1 + len(scores)
        combined.engine_duration_ms = round((time.perf_counter() - started) * 1000, 3)
        return combined
