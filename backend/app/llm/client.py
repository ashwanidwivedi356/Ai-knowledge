"""LLM client abstraction.

All LLM calls go through `complete_json`, which asks the model for JSON matching a
Pydantic schema and validates the response. Invalid output is retried once with
the validation error fed back; after that an AIServiceError is raised, so the
rest of the system only ever sees well-typed objects.
"""

import json
import logging
from typing import Protocol, TypeVar

from openai import AsyncOpenAI, OpenAIError
from pydantic import BaseModel, ValidationError

from app.core.errors import AIServiceError

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class LLMClient(Protocol):
    async def complete_json(self, *, task: str, system: str, user: str, schema: type[T]) -> T: ...


def schema_instructions(schema: type[BaseModel]) -> str:
    return (
        "Respond with a single JSON object only (no markdown), conforming to this JSON Schema:\n"
        + json.dumps(schema.model_json_schema(), separators=(",", ":"))
    )


class OpenAIChatClient:
    def __init__(self, api_key: str, model: str, timeout: float):
        if not api_key:
            raise AIServiceError("The AI service is not configured (missing OPENAI_API_KEY).")
        self.model = model
        self._client = AsyncOpenAI(api_key=api_key, timeout=timeout, max_retries=2)

    async def complete_json(self, *, task: str, system: str, user: str, schema: type[T]) -> T:
        messages = [
            {"role": "system", "content": f"{system}\n\n{schema_instructions(schema)}"},
            {"role": "user", "content": user},
        ]
        last_error = ""
        for attempt in range(2):
            try:
                response = await self._client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=0,
                    response_format={"type": "json_object"},
                )
            except OpenAIError as exc:
                logger.error("LLM task %s failed: %s", task, type(exc).__name__)
                raise AIServiceError(
                    "The AI service is temporarily unavailable. Please try again shortly."
                ) from exc
            content = response.choices[0].message.content or ""
            try:
                return schema.model_validate_json(content)
            except ValidationError as exc:
                last_error = str(exc)[:800]
                logger.warning("LLM task %s returned invalid JSON (attempt %d)", task, attempt + 1)
                messages += [
                    {"role": "assistant", "content": content},
                    {"role": "user", "content": f"That JSON was invalid: {last_error}\nReturn corrected JSON only."},
                ]
        raise AIServiceError("The AI service returned an unusable response. Please try again.")
