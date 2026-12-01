"""One chat call to an OpenAI-compatible endpoint, for the coach gateway.

The request matches the coach eval's call (`premove_ml.coach_llm`): temperature 0, one user
message, and the same extra fields per model. No retry: the request path waits for one call at
most, and the gateway answers with the template on any failure.

The key never reaches a log or an error message.
"""

import logging
from dataclasses import dataclass
from typing import Any

import httpx

from premove.settings import Settings

logger = logging.getLogger(__name__)

USER_AGENT = "premove-coach/1"
"""Groq answers HTTP 403 to default client user agents."""
TEMPERATURE = 0.0
MAX_ANSWER_TOKENS = 400
"""Caps the answer. The prompt asks for 2 to 4 short sentences."""
MODEL_PARAMS: dict[str, dict[str, Any]] = {
    "qwen/": {"reasoning_effort": "none"},
    "openai/gpt-oss": {"reasoning_effort": "low", "include_reasoning": False},
}
"""Extra request fields by model id prefix. A copy of `premove_ml.coach_llm.MODEL_PARAMS`: the
API cannot import `premove_ml`. Qwen runs without thinking, as the eval scored it."""
LOW_LIMIT_SHARE = 0.1
"""A warning is logged when a rate limit has less than this share left (issue 170)."""


class ProviderError(Exception):
    """The call failed. The message names the HTTP status or the error type, never the key."""


@dataclass(frozen=True)
class Reply:
    """The answer text and the tokens the endpoint reports for the call."""

    text: str
    tokens: int


def _model_params(model: str) -> dict[str, Any]:
    for prefix, params in MODEL_PARAMS.items():
        if model.startswith(prefix):
            return dict(params)
    return {}


def _warn_on_low_limits(headers: httpx.Headers) -> None:
    for unit in ("requests", "tokens"):
        try:
            limit = float(headers[f"x-ratelimit-limit-{unit}"])
            left = float(headers[f"x-ratelimit-remaining-{unit}"])
        except (KeyError, ValueError):
            continue
        if limit > 0 and left / limit < LOW_LIMIT_SHARE:
            logger.warning("Coach LLM rate limit low: %.0f of %.0f %s left.", left, limit, unit)


async def chat(client: httpx.AsyncClient, settings: Settings, prompt: str) -> Reply:
    """One chat answer to one prompt.

    Raises:
        ProviderError: A network error, a timeout, a non-200 status or an unreadable body.
    """
    model = settings.coach_llm_model
    body = {
        "model": model,
        "temperature": TEMPERATURE,
        "max_tokens": MAX_ANSWER_TOKENS,
        "messages": [{"role": "user", "content": prompt}],
        **_model_params(model),
    }
    headers = {
        "Authorization": f"Bearer {settings.coach_llm_api_key}",
        "User-Agent": USER_AGENT,
    }
    url = settings.coach_llm_base_url.rstrip("/") + "/chat/completions"
    try:
        response = await client.post(
            url, json=body, headers=headers, timeout=settings.coach_llm_timeout_s
        )
    except httpx.HTTPError as err:
        raise ProviderError(f"Coach LLM call failed: {type(err).__name__}.") from None
    if response.status_code != 200:
        raise ProviderError(f"Coach LLM call failed with HTTP {response.status_code}.")
    _warn_on_low_limits(response.headers)
    try:
        data = response.json()
        text = data["choices"][0]["message"]["content"]
        tokens = int((data.get("usage") or {}).get("total_tokens") or 0)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise ProviderError("Coach LLM call returned no answer.") from None
    if not isinstance(text, str):
        raise ProviderError("Coach LLM call returned no answer.")
    return Reply(text, tokens)
