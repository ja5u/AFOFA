"""Configured hosted chat model and safe request metadata logging."""

import logging
from functools import lru_cache

from django.conf import settings
from langchain_openai import ChatOpenAI

logger = logging.getLogger("afofa.ai")


@lru_cache(maxsize=2)
def chat_model(model: str = "") -> ChatOpenAI:
    provider = settings.LLM_PROVIDER
    if provider != "openrouter":
        raise RuntimeError(f"Unsupported LLM_PROVIDER {provider!r}; configure openrouter.")
    if not settings.OPENROUTER_API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY is not configured for the backend.")
    return ChatOpenAI(
        model=model or settings.LLM_MODEL,
        api_key=settings.OPENROUTER_API_KEY,
        base_url=settings.OPENROUTER_BASE_URL,
        temperature=0,
        max_tokens=settings.AI_MAX_OUTPUT_TOKENS,
        extra_body={"reasoning": {"max_tokens": settings.AI_REASONING_MAX_TOKENS, "exclude": True}},
        use_responses_api=False,
        timeout=45,
        max_retries=1,
    )


def log_ai_request(*, flow: str, started_at: float, outcome: str, error: str = "", model: str = "") -> None:
    """Log operational metadata only; never include prompts, answers, or credentials."""
    import time

    logger.info(
        "ai_request",
        extra={
            "ai_flow": flow,
            "ai_provider": settings.LLM_PROVIDER,
            "ai_model": model or settings.LLM_MODEL,
            "ai_prompt_version": settings.AI_PROMPT_VERSION,
            "ai_credential_id": settings.AI_CREDENTIAL_ID,
            "ai_duration_ms": max(0, round((time.monotonic() - started_at) * 1000)),
            "ai_outcome": outcome,
            "ai_error_type": error,
        },
    )
