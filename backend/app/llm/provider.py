"""Chooses the language model and adds graceful degradation.

ResilientLanguageModel calls the primary model (OpenAI) and, if a step fails with an
AIServiceError (timeout, outage, invalid output after retry), runs the same step on the
local heuristic model instead. Each degraded step is recorded so the API response and the
question log can say the answer was produced in degraded mode.
"""

import logging

from app.core.config import get_settings
from app.core.errors import AIServiceError
from app.llm.base import LanguageModel
from app.llm.client import OpenAIChatClient
from app.llm.local_model import LocalLanguageModel
from app.llm.openai_model import OpenAILanguageModel

logger = logging.getLogger(__name__)


class ResilientLanguageModel:
    def __init__(self, primary: LanguageModel, fallback: LanguageModel):
        self.primary = primary
        self.fallback = fallback
        self.name = primary.name
        self.degraded_steps: list[str] = []

    async def _call(self, step: str, *args):
        try:
            return await getattr(self.primary, step)(*args)
        except AIServiceError as exc:
            logger.warning("LLM step '%s' failed (%s); using local fallback", step, exc.message)
            self.degraded_steps.append(step)
            return await getattr(self.fallback, step)(*args)

    async def analyze_question(self, *args):
        return await self._call("analyze_question", *args)

    async def extract_policy(self, *args):
        return await self._call("extract_policy", *args)

    async def extract_facts(self, *args):
        return await self._call("extract_facts", *args)

    async def generate_answer(self, *args):
        return await self._call("generate_answer", *args)


def build_language_model() -> LanguageModel:
    """A fresh model per request (the resilient wrapper tracks per-request degradation)."""
    settings = get_settings()
    local = LocalLanguageModel()
    if settings.llm_provider == "local":
        return local
    try:
        client = OpenAIChatClient(
            api_key=settings.openai_api_key,
            model=settings.openai_chat_model,
            timeout=settings.llm_timeout_seconds,
        )
    except AIServiceError:
        logger.warning("OPENAI_API_KEY is not set; using the local heuristic language model")
        return local
    return ResilientLanguageModel(OpenAILanguageModel(client), local)
