from __future__ import annotations

import asyncio
import json
import re
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime

import httpx

from app.llm.base import (
    GenerationTrace,
    LLMGeneration,
    LLMProviderUnavailable,
    LLMStreamEvent,
    ProviderCapabilities,
    ProviderQuotaState,
    TokenUsage,
)

GROQ_CHAT_PATH = "/chat/completions"
GROQ_MODELS_PATH = "/models"
TRANSIENT_STATUS_CODES = {429, 498, 500, 502, 503, 504}
SAFE_RATE_LIMIT_DETAIL = (
    "The text provider is busy. Your message was saved; retry the reply shortly."
)
SAFE_QUOTA_DETAIL = (
    "The text provider quota is exhausted. Your message was saved; retry after it resets."
)
SAFE_CONTEXT_DETAIL = (
    "This conversation has outgrown the provider context window. Your message was saved."
)
SAFE_AUTH_DETAIL = "The text provider is not configured correctly. Your message was saved."
SAFE_MODEL_DETAIL = "The configured text model is unavailable. Your message was saved."
SAFE_MALFORMED_DETAIL = (
    "The text provider returned an unreadable reply. Your message was saved; retry the reply."
)
SAFE_EMPTY_DETAIL = (
    "The text provider returned no reply. Your message was saved; you can retry the reply."
)
SAFE_REFUSAL_DETAIL = (
    "The text provider could not answer that message. Your message was saved so you can revise it."
)
SAFE_TIMEOUT_DETAIL = "The text provider timed out. Your message was saved; retry the reply."
SAFE_UNAVAILABLE_DETAIL = (
    "The text provider is unavailable. Your message was saved; you can retry the reply."
)


class GroqProvider:
    name = "groq"
    capabilities = ProviderCapabilities(
        context_window_tokens=32768,
        prompt_variant="full",
        structured_output=True,
        streaming=True,
        quality_repair=True,
        max_output_tokens=1200,
        structured_reliability="strict",
        latency_tier="fast",
        quota_tier="constrained",
        safety_behavior="provider_filtered",
        task_strengths=frozenset(
            {
                "classification",
                "conversation",
                "memory",
                "planning",
                "repair",
                "summarization",
            }
        ),
    )

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        temperature: float,
        max_output_tokens: int,
        timeout_seconds: float,
        max_retries: int,
        retry_base_seconds: float,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.max_output_tokens = max_output_tokens
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.retry_base_seconds = retry_base_seconds
        self._client = client
        self.capabilities = replace(
            type(self).capabilities,
            max_output_tokens=max_output_tokens,
        )

    async def generate(self, prompt: str) -> LLMGeneration:
        payload = self._payload(prompt, stream=False)
        return await self._generate_payload(payload)

    async def generate_structured(
        self,
        prompt: str,
        *,
        schema_name: str,
        schema: dict[str, object],
        max_output_tokens: int,
    ) -> LLMGeneration:
        payload = self._payload(prompt, stream=False)
        payload.update(
            {
                "temperature": 0.1,
                "max_completion_tokens": max_output_tokens,
                "reasoning_effort": "low",
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema_name,
                        "strict": True,
                        "schema": schema,
                    },
                },
            }
        )
        return await self._generate_payload(payload)

    async def _generate_payload(self, payload: dict[str, object]) -> LLMGeneration:
        for attempt in range(self.max_retries + 1):
            observed_quota = ProviderQuotaState()
            try:
                async with self._managed_client() as client:
                    response = await client.post(
                        f"{self.base_url}{GROQ_CHAT_PATH}",
                        headers=self._headers(),
                        json=payload,
                        timeout=self.timeout_seconds,
                    )
                if response.status_code >= 400:
                    failure = _http_failure(response)
                    if failure.retryable and attempt < self.max_retries:
                        await self._retry_wait(attempt, response)
                        continue
                    raise failure
                observed_quota = _quota_state(response)
                return replace(
                    _parse_generation(response),
                    trace=GenerationTrace(provider_retries=attempt),
                    quota=observed_quota,
                )
            except LLMProviderUnavailable as exc:
                if exc.quota == ProviderQuotaState():
                    exc.quota = observed_quota
                raise
            except httpx.TimeoutException as exc:
                if attempt < self.max_retries:
                    await self._retry_wait(attempt)
                    continue
                raise LLMProviderUnavailable(
                    SAFE_TIMEOUT_DETAIL,
                    failure_type="timeout",
                    retryable=True,
                ) from exc
            except httpx.TransportError as exc:
                if attempt < self.max_retries:
                    await self._retry_wait(attempt)
                    continue
                raise LLMProviderUnavailable(SAFE_UNAVAILABLE_DETAIL) from exc
        raise LLMProviderUnavailable(SAFE_UNAVAILABLE_DETAIL)

    async def stream(self, prompt: str) -> AsyncIterator[LLMStreamEvent]:
        payload = self._payload(prompt, stream=True)
        for attempt in range(self.max_retries + 1):
            emitted_content = False
            observed_quota = ProviderQuotaState()
            try:
                async with self._managed_client() as client:
                    async with client.stream(
                        "POST",
                        f"{self.base_url}{GROQ_CHAT_PATH}",
                        headers=self._headers(),
                        json=payload,
                        timeout=self.timeout_seconds,
                    ) as response:
                        if response.status_code >= 400:
                            await response.aread()
                            failure = _http_failure(response)
                            if failure.retryable and attempt < self.max_retries:
                                await self._retry_wait(attempt, response)
                                continue
                            raise failure

                        saw_done = False
                        saw_finish = False
                        refused = False
                        usage = TokenUsage()
                        quota = _quota_state(response)
                        observed_quota = quota
                        async for line in response.aiter_lines():
                            stripped = line.strip()
                            if not stripped or stripped.startswith(":"):
                                continue
                            if not stripped.startswith("data:"):
                                raise _malformed_failure()
                            data = stripped.removeprefix("data:").strip()
                            if data == "[DONE]":
                                saw_done = True
                                break
                            event = _parse_stream_event(data, model=self.model)
                            if event.usage != TokenUsage():
                                usage = event.usage
                            if event.content:
                                emitted_content = True
                            if event.finish_reason is not None:
                                saw_finish = True
                                refused = refused or event.finish_reason in {
                                    "content_filter",
                                    "refusal",
                                    "safety",
                                }
                            if (
                                event.content
                                or event.finish_reason is not None
                                or event.usage != TokenUsage()
                            ):
                                yield replace(
                                    event,
                                    trace=GenerationTrace(provider_retries=attempt),
                                    quota=quota,
                                )

                        if not saw_done:
                            raise _malformed_failure()
                        if not emitted_content:
                            failure_type = "refusal" if refused else "empty_response"
                            detail = SAFE_REFUSAL_DETAIL if refused else SAFE_EMPTY_DETAIL
                            raise LLMProviderUnavailable(
                                detail,
                                failure_type=failure_type,
                                retryable=False,
                            )
                        if not saw_finish and usage != TokenUsage():
                            yield LLMStreamEvent(
                                provider=self.name,
                                model=self.model,
                                finish_reason="stop",
                                usage=usage,
                                trace=GenerationTrace(provider_retries=attempt),
                                quota=quota,
                            )
                        return
            except LLMProviderUnavailable as exc:
                if exc.quota == ProviderQuotaState():
                    exc.quota = observed_quota
                raise
            except httpx.TimeoutException as exc:
                if not emitted_content and attempt < self.max_retries:
                    await self._retry_wait(attempt)
                    continue
                raise LLMProviderUnavailable(
                    SAFE_TIMEOUT_DETAIL,
                    failure_type="timeout",
                    retryable=not emitted_content,
                ) from exc
            except httpx.TransportError as exc:
                if not emitted_content and attempt < self.max_retries:
                    await self._retry_wait(attempt)
                    continue
                raise LLMProviderUnavailable(
                    SAFE_UNAVAILABLE_DETAIL,
                    retryable=not emitted_content,
                ) from exc
        raise LLMProviderUnavailable(SAFE_UNAVAILABLE_DETAIL)

    async def health(self) -> dict[str, str]:
        try:
            async with self._managed_client() as client:
                response = await client.get(
                    f"{self.base_url}{GROQ_MODELS_PATH}",
                    headers=self._headers(),
                    timeout=min(self.timeout_seconds, 8),
                )
            if response.status_code >= 400:
                return self._degraded_health()
            payload = response.json()
            models = payload.get("data") if isinstance(payload, dict) else None
            if not isinstance(models, list):
                return self._degraded_health()
            model_ids = {
                item.get("id") for item in models if isinstance(item, dict) and item.get("id")
            }
            if self.model not in model_ids:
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

    def _payload(self, prompt: str, *, stream: bool) -> dict[str, object]:
        payload: dict[str, object] = {
            "model": self.model,
            "messages": [{"role": "system", "content": prompt}],
            "temperature": self.temperature,
            "max_completion_tokens": self.max_output_tokens,
            "stream": stream,
        }
        if stream:
            payload["stream_options"] = {"include_usage": True}
        return payload

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def _retry_wait(
        self,
        attempt: int,
        response: httpx.Response | None = None,
    ) -> None:
        retry_after = _retry_after_seconds(response)
        delay = retry_after if retry_after is not None else self.retry_base_seconds * (2**attempt)
        await asyncio.sleep(min(max(delay, 0.0), 30.0))

    def _managed_client(self) -> AbstractAsyncContextManager[httpx.AsyncClient]:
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


def _parse_generation(response: httpx.Response) -> LLMGeneration:
    try:
        payload = response.json()
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise ValueError("missing choices")
        choice = choices[0]
        message = choice.get("message")
        if not isinstance(message, dict):
            raise ValueError("missing message")
        content = message.get("content")
        finish_reason = choice.get("finish_reason")
        if not isinstance(content, str) or not content.strip():
            if finish_reason == "content_filter" or message.get("refusal"):
                raise LLMProviderUnavailable(
                    SAFE_REFUSAL_DETAIL,
                    failure_type="refusal",
                    retryable=False,
                )
            raise LLMProviderUnavailable(
                SAFE_EMPTY_DETAIL,
                failure_type="empty_response",
                retryable=False,
            )
        return LLMGeneration(
            content=content,
            provider="groq",
            model=str(payload.get("model") or "unknown"),
            finish_reason=str(finish_reason) if finish_reason is not None else None,
            usage=_parse_usage(payload.get("usage")),
        )
    except LLMProviderUnavailable:
        raise
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise _malformed_failure() from exc


def _parse_stream_event(data: str, *, model: str) -> LLMStreamEvent:
    try:
        payload = json.loads(data)
        if not isinstance(payload, dict):
            raise ValueError("chunk is not an object")
        choices = payload.get("choices")
        usage = _parse_usage(payload.get("usage"))
        if choices == [] and usage != TokenUsage():
            return LLMStreamEvent(provider="groq", model=model, usage=usage)
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise ValueError("missing stream choice")
        choice = choices[0]
        delta = choice.get("delta")
        if not isinstance(delta, dict):
            raise ValueError("missing stream delta")
        content = delta.get("content")
        refusal = delta.get("refusal")
        if content is not None and not isinstance(content, str):
            raise ValueError("invalid stream content")
        finish_reason = choice.get("finish_reason")
        if refusal and not content:
            finish_reason = "content_filter"
        return LLMStreamEvent(
            content=content or "",
            provider="groq",
            model=str(payload.get("model") or model),
            finish_reason=str(finish_reason) if finish_reason is not None else None,
            usage=usage,
        )
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise _malformed_failure() from exc


def _parse_usage(value: object) -> TokenUsage:
    if not isinstance(value, dict):
        return TokenUsage()
    return TokenUsage(
        input_tokens=_token_count(value.get("prompt_tokens")),
        output_tokens=_token_count(value.get("completion_tokens")),
        total_tokens=_token_count(value.get("total_tokens")),
    )


def _token_count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _http_failure(response: httpx.Response) -> LLMProviderUnavailable:
    status = response.status_code
    quota_state = _quota_state(response)
    error_message, error_code = _safe_error_classifiers(response)
    normalized = f"{error_code} {error_message}".lower()
    if status in {401, 403}:
        return LLMProviderUnavailable(
            SAFE_AUTH_DETAIL,
            failure_type="authentication",
            retryable=False,
            status_code=status,
            quota=quota_state,
        )
    if status == 404:
        return LLMProviderUnavailable(
            SAFE_MODEL_DETAIL,
            failure_type="model_unavailable",
            retryable=False,
            status_code=status,
            quota=quota_state,
        )
    if status in {400, 413} and any(
        marker in normalized for marker in ("context", "too large", "too many tokens")
    ):
        return LLMProviderUnavailable(
            SAFE_CONTEXT_DETAIL,
            failure_type="context_overflow",
            retryable=False,
            status_code=status,
            quota=quota_state,
        )
    if status == 429:
        quota = any(marker in normalized for marker in ("quota", "billing", "daily limit"))
        return LLMProviderUnavailable(
            SAFE_QUOTA_DETAIL if quota else SAFE_RATE_LIMIT_DETAIL,
            failure_type="quota_exhausted" if quota else "rate_limited",
            retryable=not quota,
            status_code=status,
            retry_after_seconds=_retry_after_seconds(response),
            quota=quota_state,
        )
    return LLMProviderUnavailable(
        SAFE_UNAVAILABLE_DETAIL,
        failure_type="provider_unavailable",
        retryable=status in TRANSIENT_STATUS_CODES,
        status_code=status,
        quota=quota_state,
    )


def _safe_error_classifiers(response: httpx.Response) -> tuple[str, str]:
    try:
        payload = response.json()
    except (ValueError, json.JSONDecodeError):
        return "", ""
    error = payload.get("error") if isinstance(payload, dict) else None
    if not isinstance(error, dict):
        return "", ""
    message = error.get("message")
    code = error.get("code") or error.get("type")
    return (
        message[:2000] if isinstance(message, str) else "",
        code[:200] if isinstance(code, str) else "",
    )


def _retry_after_seconds(response: httpx.Response | None) -> float | None:
    if response is None:
        return None
    value = response.headers.get("retry-after")
    if value is None:
        return None
    try:
        parsed = float(value)
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=UTC)
        return max(0.0, (retry_at.astimezone(UTC) - datetime.now(UTC)).total_seconds())
    if parsed < 0 or parsed > 86_400:
        return None
    return parsed


def _quota_state(response: httpx.Response) -> ProviderQuotaState:
    remaining_requests = _nonnegative_header_int(
        response.headers.get("x-ratelimit-remaining-requests")
    )
    remaining_tokens = _nonnegative_header_int(response.headers.get("x-ratelimit-remaining-tokens"))
    now = datetime.now(UTC)
    reset_candidates = [
        parsed
        for value in (
            response.headers.get("x-ratelimit-reset-requests"),
            response.headers.get("x-ratelimit-reset-tokens"),
        )
        if (parsed := _reset_at(value, now=now)) is not None
    ]
    return ProviderQuotaState(
        remaining_requests=remaining_requests,
        remaining_tokens=remaining_tokens,
        # One normalized reset must conservatively cover both independently
        # reported request and token windows.
        reset_at=max(reset_candidates, default=None),
        retry_after_seconds=_retry_after_seconds(response),
    )


def _nonnegative_header_int(value: str | None) -> int | None:
    if value is None or len(value) > 40:
        return None
    try:
        parsed = int(value)
    except ValueError:
        return None
    if parsed < 0 or parsed > 2_000_000_000:
        return None
    return parsed


def _reset_at(value: str | None, *, now: datetime) -> datetime | None:
    if value is None:
        return None
    if len(value) > 80:
        return None
    compact = value.strip().lower()
    try:
        numeric = float(compact)
    except ValueError:
        numeric = -1
    if 0 <= numeric <= 86_400:
        return now + timedelta(seconds=numeric)
    if numeric > 1_000_000_000:
        try:
            parsed = datetime.fromtimestamp(numeric, tz=UTC)
        except (OverflowError, OSError, ValueError):
            return None
        return parsed if parsed >= now - timedelta(minutes=1) else None
    duration = _duration_seconds(compact)
    if duration is not None:
        return now + timedelta(seconds=duration)
    try:
        parsed_date = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if parsed_date.tzinfo is None:
        parsed_date = parsed_date.replace(tzinfo=UTC)
    return parsed_date.astimezone(UTC)


def _duration_seconds(value: str) -> float | None:
    matches = tuple(re.finditer(r"(\d+(?:\.\d+)?)\s*(ms|s|m|h)", value, flags=re.IGNORECASE))
    matched_text = "".join(match.group(0) for match in matches).replace(" ", "")
    if not matches or matched_text != value.replace(" ", ""):
        return None
    multipliers = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0}
    total = sum(float(match.group(1)) * multipliers[match.group(2).lower()] for match in matches)
    if total < 0 or total > 86_400:
        return None
    return total


def _malformed_failure() -> LLMProviderUnavailable:
    return LLMProviderUnavailable(
        SAFE_MALFORMED_DETAIL,
        failure_type="malformed_response",
        retryable=False,
    )
