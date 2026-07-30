from __future__ import annotations

import json
from collections.abc import AsyncIterator
from dataclasses import replace

import httpx

from app.llm.base import (
    LLMGeneration,
    LLMProviderUnavailable,
    LLMStreamEvent,
    ProviderCapabilities,
    TokenUsage,
)

OLLAMA_UNAVAILABLE = "Ollama provider is unavailable or returned an invalid response."
OLLAMA_TIMEOUT = "The local text provider timed out. Your message was saved; retry the reply."


class OllamaProvider:
    name = "ollama"
    capabilities = ProviderCapabilities(
        context_window_tokens=8192,
        prompt_variant="compact",
        structured_output=False,
        streaming=True,
        quality_repair=True,
        max_output_tokens=1200,
        structured_reliability="none",
        latency_tier="slow",
        quota_tier="local",
        safety_behavior="application_only",
        task_strengths=frozenset({"conversation", "repair", "summarization"}),
    )

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_seconds: float,
        max_output_tokens: int = 1200,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_output_tokens = max_output_tokens
        self._client = client
        self.capabilities = replace(
            type(self).capabilities,
            max_output_tokens=max_output_tokens,
        )

    async def generate(self, prompt: str) -> LLMGeneration:
        try:
            async with self._managed_client() as client:
                response = await client.post(
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {"num_predict": self.max_output_tokens},
                    },
                    timeout=self.timeout_seconds,
                )
                if response.status_code >= 400:
                    raise _ollama_http_failure(response)
                payload = response.json()
                text = payload.get("response")
                if not isinstance(text, str) or not text.strip():
                    raise LLMProviderUnavailable(
                        failure_type="empty_response",
                        retryable=False,
                    )
                return LLMGeneration(
                    content=text,
                    provider=self.name,
                    model=str(payload.get("model") or self.model),
                    finish_reason=str(payload.get("done_reason") or "stop"),
                    usage=_ollama_usage(payload),
                )
        except httpx.TimeoutException as exc:
            raise LLMProviderUnavailable(
                OLLAMA_TIMEOUT,
                failure_type="timeout",
            ) from exc
        except LLMProviderUnavailable:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMProviderUnavailable(OLLAMA_UNAVAILABLE) from exc

    async def generate_structured(
        self,
        prompt: str,
        *,
        schema_name: str,
        schema: dict[str, object],
        max_output_tokens: int,
    ) -> LLMGeneration:
        del prompt, schema_name, schema, max_output_tokens
        raise LLMProviderUnavailable(
            "The configured provider does not support strict structured cognition.",
            failure_type="model_unavailable",
            retryable=False,
        )

    async def stream(self, prompt: str) -> AsyncIterator[LLMStreamEvent]:
        try:
            async with self._managed_client() as client:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/api/generate",
                    json={
                        "model": self.model,
                        "prompt": prompt,
                        "stream": True,
                        "options": {"num_predict": self.max_output_tokens},
                    },
                    timeout=self.timeout_seconds,
                ) as response:
                    if response.status_code >= 400:
                        await response.aread()
                        raise _ollama_http_failure(response)
                    saw_content = False
                    saw_done = False
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        payload = json.loads(line)
                        if not isinstance(payload, dict):
                            raise ValueError("Ollama stream item is not an object.")
                        chunk = payload.get("response")
                        done = payload.get("done") is True
                        if isinstance(chunk, str) and (chunk or done):
                            saw_content = saw_content or bool(chunk)
                            yield LLMStreamEvent(
                                content=chunk,
                                provider=self.name,
                                model=str(payload.get("model") or self.model),
                                finish_reason=(
                                    str(payload.get("done_reason") or "stop") if done else None
                                ),
                                usage=_ollama_usage(payload) if done else TokenUsage(),
                            )
                        if done:
                            saw_done = True
                            break
                    if not saw_done:
                        raise LLMProviderUnavailable(
                            failure_type="malformed_response",
                            retryable=False,
                        )
                    if not saw_content:
                        raise LLMProviderUnavailable(
                            failure_type="empty_response",
                            retryable=False,
                        )
        except httpx.TimeoutException as exc:
            raise LLMProviderUnavailable(
                OLLAMA_TIMEOUT,
                failure_type="timeout",
            ) from exc
        except LLMProviderUnavailable:
            raise
        except (httpx.HTTPError, json.JSONDecodeError, ValueError) as exc:
            raise LLMProviderUnavailable(OLLAMA_UNAVAILABLE) from exc

    async def health(self) -> dict[str, str]:
        try:
            async with self._managed_client() as client:
                response = await client.get(f"{self.base_url}/api/tags", timeout=5)
                if response.status_code >= 400:
                    return self._degraded_health()
                payload = response.json()
                models = payload.get("models") if isinstance(payload, dict) else None
                if not isinstance(models, list):
                    return self._degraded_health()
                model_names = {
                    str(item.get("name") or item.get("model"))
                    for item in models
                    if isinstance(item, dict) and (item.get("name") or item.get("model"))
                }
                if self.model not in model_names:
                    return self._degraded_health()
                return {
                    "status": "ok",
                    "provider": self.name,
                    "model": self.model,
                    "configuration": "configured",
                    "readiness": "reachable",
                }
        except (httpx.HTTPError, ValueError, json.JSONDecodeError):
            return self._degraded_health()

    def _managed_client(self) -> httpx.AsyncClient:
        if self._client is not None:
            return _BorrowedClient(self._client)
        return httpx.AsyncClient()

    def _degraded_health(self) -> dict[str, str]:
        return {
            "status": "degraded",
            "provider": self.name,
            "model": self.model,
            "configuration": "configured",
            "readiness": "degraded",
        }


class _BorrowedClient:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def __aenter__(self) -> httpx.AsyncClient:
        return self.client

    async def __aexit__(self, *_: object) -> None:
        return None


def _ollama_usage(payload: dict) -> TokenUsage:
    return TokenUsage(
        input_tokens=_non_negative_int(payload.get("prompt_eval_count")),
        output_tokens=_non_negative_int(payload.get("eval_count")),
        total_tokens=_sum_optional_tokens(
            payload.get("prompt_eval_count"), payload.get("eval_count")
        ),
    )


def _non_negative_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _sum_optional_tokens(left: object, right: object) -> int | None:
    left_value = _non_negative_int(left)
    right_value = _non_negative_int(right)
    if left_value is None and right_value is None:
        return None
    return (left_value or 0) + (right_value or 0)


def _ollama_http_failure(response: httpx.Response) -> LLMProviderUnavailable:
    status = response.status_code
    if status in {401, 403}:
        return LLMProviderUnavailable(
            failure_type="authentication",
            retryable=False,
            status_code=status,
        )
    if status == 404:
        return LLMProviderUnavailable(
            failure_type="model_unavailable",
            retryable=False,
            status_code=status,
        )
    if status == 429:
        return LLMProviderUnavailable(
            failure_type="rate_limited",
            retryable=True,
            status_code=status,
            retry_after_seconds=_retry_after_seconds(response),
        )
    if status in {400, 413} and any(
        marker in response.text[:2000].casefold()
        for marker in ("context", "too large", "too many tokens")
    ):
        return LLMProviderUnavailable(
            failure_type="context_overflow",
            retryable=False,
            status_code=status,
        )
    return LLMProviderUnavailable(
        OLLAMA_UNAVAILABLE,
        failure_type="provider_unavailable",
        retryable=status >= 500,
        status_code=status,
    )


def _retry_after_seconds(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None
