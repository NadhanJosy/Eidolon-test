from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
from time import monotonic, perf_counter
from typing import TYPE_CHECKING

from app.llm.base import (
    GenerationTrace,
    LLMGeneration,
    LLMProvider,
    LLMProviderUnavailable,
    LLMStreamEvent,
    ModelTask,
    ProviderAttempt,
    ProviderCapabilities,
    ProviderQuotaState,
    TokenUsage,
)
from app.services.inference_governor import (
    GovernorReservation,
    reconcile_provider_attempt,
    reserve_provider_attempt,
)

if TYPE_CHECKING:
    from app.config import Settings

CIRCUIT_FAILURE_TYPES = {
    "authentication",
    "model_unavailable",
    "provider_unavailable",
    "quota_exhausted",
    "rate_limited",
    "timeout",
}
RUNTIME_RETRY_FAILURE_TYPES = {
    "provider_unavailable",
    "rate_limited",
    "timeout",
}


@dataclass
class ProviderRuntimeState:
    successes: int = 0
    failures: int = 0
    retries: int = 0
    consecutive_failures: int = 0
    circuit_open_until: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ewma_ms: float | None = None
    last_failure_type: str | None = None
    quota: ProviderQuotaState = ProviderQuotaState()

    def health_score(self) -> int:
        total = self.successes + self.failures
        reliability = self.successes / total if total else 1.0
        consecutive_penalty = min(self.consecutive_failures * 8, 32)
        return max(0, min(100, round(reliability * 100) - consecutive_penalty))


class ManagedLLMProvider:
    """Shared provider runtime with bounded concurrency and a small circuit breaker."""

    def __init__(
        self,
        provider: LLMProvider,
        *,
        alias: str,
        capabilities: ProviderCapabilities,
        task: ModelTask,
        policy: str,
        max_concurrency: int,
        queue_timeout_seconds: float,
        circuit_failure_threshold: int,
        circuit_cooldown_seconds: int,
        max_retries: int = 0,
        retry_base_seconds: float = 0.5,
        settings: Settings | None = None,
    ) -> None:
        self.provider = provider
        self.alias = alias
        self.name = provider.name
        self.model = provider.model
        self.capabilities = capabilities
        self.task = task
        self.policy = policy
        self.queue_timeout_seconds = queue_timeout_seconds
        self.circuit_failure_threshold = circuit_failure_threshold
        self.circuit_cooldown_seconds = circuit_cooldown_seconds
        self.max_retries = max_retries
        self.retry_base_seconds = retry_base_seconds
        self.settings = settings
        self.state = ProviderRuntimeState()
        self._semaphore = asyncio.Semaphore(max_concurrency)

    async def generate(self, prompt: str) -> LLMGeneration:
        started = perf_counter()
        for attempt in range(self.max_retries + 1):
            self._ensure_circuit_available()
            reservation: GovernorReservation | None = None
            try:
                async with self._permit():
                    reservation = await self._reserve_attempt(prompt)
                    generation = await self.provider.generate(prompt)
            except asyncio.CancelledError:
                await reconcile_provider_attempt(
                    reservation,
                    usage=TokenUsage(),
                    succeeded=False,
                    settings=self.settings,
                )
                raise
            except LLMProviderUnavailable as exc:
                if exc.quota != ProviderQuotaState():
                    self.state.quota = exc.quota
                await reconcile_provider_attempt(
                    reservation,
                    usage=TokenUsage(),
                    succeeded=False,
                    settings=self.settings,
                )
                self._record_failure(exc, started)
                self._attach_failure_trace(exc, started=started, retries=attempt)
                if not self._should_retry(exc, attempt):
                    raise
                await self._retry_wait(exc, attempt)
                continue
            if generation.quota != ProviderQuotaState():
                self.state.quota = generation.quota
            await reconcile_provider_attempt(
                reservation,
                usage=generation.usage,
                succeeded=True,
                settings=self.settings,
            )
            self._record_success(generation.usage, started)
            return replace(
                generation,
                trace=replace(
                    self._trace(
                        ProviderAttempt(
                            provider=self.name,
                            model=generation.model,
                            outcome="success",
                            latency_ms=_elapsed_ms(started),
                        )
                    ),
                    provider_retries=generation.trace.provider_retries + attempt,
                ),
            )
        raise LLMProviderUnavailable()

    async def generate_structured(
        self,
        prompt: str,
        *,
        schema_name: str,
        schema: dict[str, object],
        max_output_tokens: int,
    ) -> LLMGeneration:
        if not self.capabilities.structured_output:
            raise LLMProviderUnavailable(
                "The configured model does not support structured output.",
                failure_type="model_unavailable",
                retryable=False,
            )
        started = perf_counter()
        for attempt in range(self.max_retries + 1):
            self._ensure_circuit_available()
            reservation = None
            try:
                async with self._permit():
                    reservation = await self._reserve_attempt(
                        prompt,
                        max_output_tokens=max_output_tokens,
                        additional_input_bytes=len(schema_name.encode("utf-8"))
                        + len(
                            json.dumps(
                                schema,
                                ensure_ascii=False,
                                separators=(",", ":"),
                                sort_keys=True,
                            ).encode("utf-8")
                        ),
                    )
                    generation = await self.provider.generate_structured(
                        prompt,
                        schema_name=schema_name,
                        schema=schema,
                        max_output_tokens=min(
                            max_output_tokens,
                            self.capabilities.max_output_tokens,
                        ),
                    )
            except asyncio.CancelledError:
                await reconcile_provider_attempt(
                    reservation,
                    usage=TokenUsage(),
                    succeeded=False,
                    settings=self.settings,
                )
                raise
            except LLMProviderUnavailable as exc:
                if exc.quota != ProviderQuotaState():
                    self.state.quota = exc.quota
                await reconcile_provider_attempt(
                    reservation,
                    usage=TokenUsage(),
                    succeeded=False,
                    settings=self.settings,
                )
                self._record_failure(exc, started)
                self._attach_failure_trace(exc, started=started, retries=attempt)
                if not self._should_retry(exc, attempt):
                    raise
                await self._retry_wait(exc, attempt)
                continue
            if generation.quota != ProviderQuotaState():
                self.state.quota = generation.quota
            await reconcile_provider_attempt(
                reservation,
                usage=generation.usage,
                succeeded=True,
                settings=self.settings,
            )
            self._record_success(generation.usage, started)
            return replace(
                generation,
                trace=replace(
                    self._trace(
                        ProviderAttempt(
                            provider=self.name,
                            model=generation.model,
                            outcome="success",
                            latency_ms=_elapsed_ms(started),
                        )
                    ),
                    provider_retries=generation.trace.provider_retries + attempt,
                ),
            )
        raise LLMProviderUnavailable()

    async def stream(self, prompt: str) -> AsyncIterator[LLMStreamEvent]:
        if not self.capabilities.streaming:
            raise LLMProviderUnavailable(
                "The configured model does not support streaming.",
                failure_type="model_unavailable",
                retryable=False,
            )
        started = perf_counter()
        usage = TokenUsage()
        for attempt in range(self.max_retries + 1):
            self._ensure_circuit_available()
            emitted = False
            reservation = None
            try:
                async with self._permit():
                    reservation = await self._reserve_attempt(prompt)
                    async for event in self.provider.stream(prompt):
                        emitted = emitted or bool(event.content)
                        if event.usage != TokenUsage():
                            usage = event.usage
                        if event.quota != ProviderQuotaState():
                            self.state.quota = event.quota
                        outcome = "success" if event.finish_reason is not None else "streaming"
                        yield replace(
                            event,
                            trace=replace(
                                self._trace(
                                    ProviderAttempt(
                                        provider=self.name,
                                        model=event.model or self.model,
                                        outcome=outcome,
                                        latency_ms=_elapsed_ms(started),
                                    )
                                ),
                                provider_retries=event.trace.provider_retries + attempt,
                            ),
                        )
            except asyncio.CancelledError:
                await reconcile_provider_attempt(
                    reservation,
                    usage=usage,
                    succeeded=False,
                    settings=self.settings,
                )
                raise
            except LLMProviderUnavailable as exc:
                if exc.quota != ProviderQuotaState():
                    self.state.quota = exc.quota
                await reconcile_provider_attempt(
                    reservation,
                    usage=usage,
                    succeeded=False,
                    settings=self.settings,
                )
                self._record_failure(exc, started)
                self._attach_failure_trace(exc, started=started, retries=attempt)
                if emitted or not self._should_retry(exc, attempt):
                    raise
                await self._retry_wait(exc, attempt)
                continue
            if not emitted:
                failure = LLMProviderUnavailable(
                    failure_type="empty_response",
                    retryable=False,
                )
                self._record_failure(failure, started)
                await reconcile_provider_attempt(
                    reservation,
                    usage=usage,
                    succeeded=False,
                    settings=self.settings,
                )
                raise failure
            await reconcile_provider_attempt(
                reservation,
                usage=usage,
                succeeded=True,
                settings=self.settings,
            )
            self._record_success(usage, started)
            return

    async def health(self) -> dict[str, str]:
        provider_health = await self.provider.health()
        circuit_open = monotonic() < self.state.circuit_open_until
        readiness = provider_health.get("readiness", "unknown")
        status = provider_health.get("status", "degraded")
        if circuit_open:
            status = "degraded"
            readiness = "circuit_open"
        return {
            **provider_health,
            "status": status,
            "readiness": readiness,
            "alias": self.alias[:160],
            "task": self.task,
            "policy": self.policy,
            "circuit": "open" if circuit_open else "closed",
            "health_score": str(self.state.health_score()),
            "successes": str(self.state.successes),
            "failures": str(self.state.failures),
            "retries": str(self.state.retries),
            "input_tokens": str(self.state.input_tokens),
            "output_tokens": str(self.state.output_tokens),
            "latency_ewma_ms": (
                str(round(self.state.latency_ewma_ms))
                if self.state.latency_ewma_ms is not None
                else "unknown"
            ),
            "last_failure_type": self.state.last_failure_type or "none",
        }

    def _ensure_circuit_available(self) -> None:
        if monotonic() >= self.state.circuit_open_until:
            return
        raise LLMProviderUnavailable(
            "The text provider is temporarily unavailable. Your message was saved.",
            failure_type="provider_unavailable",
            retryable=True,
        )

    @asynccontextmanager
    async def _permit(self) -> AsyncIterator[None]:
        try:
            async with asyncio.timeout(self.queue_timeout_seconds):
                await self._semaphore.acquire()
        except TimeoutError as exc:
            raise LLMProviderUnavailable(
                "The text provider is busy. Your message was saved; retry the reply shortly.",
                failure_type="rate_limited",
                retryable=True,
            ) from exc
        try:
            yield
        finally:
            self._semaphore.release()

    def _record_success(self, usage: TokenUsage, started: float) -> None:
        self.state.successes += 1
        self.state.consecutive_failures = 0
        self.state.circuit_open_until = 0.0
        self.state.last_failure_type = None
        self.state.input_tokens += usage.input_tokens or 0
        self.state.output_tokens += usage.output_tokens or 0
        latency = float(_elapsed_ms(started))
        previous = self.state.latency_ewma_ms
        self.state.latency_ewma_ms = (
            latency if previous is None else (previous * 0.8 + latency * 0.2)
        )

    def _record_failure(self, exc: LLMProviderUnavailable, started: float) -> None:
        self.state.failures += 1
        self.state.last_failure_type = exc.failure_type
        latency = float(_elapsed_ms(started))
        previous = self.state.latency_ewma_ms
        self.state.latency_ewma_ms = (
            latency if previous is None else (previous * 0.8 + latency * 0.2)
        )
        if exc.failure_type not in CIRCUIT_FAILURE_TYPES:
            return
        self.state.consecutive_failures += 1
        if exc.failure_type in {"authentication", "model_unavailable", "quota_exhausted"} or (
            self.state.consecutive_failures >= self.circuit_failure_threshold
        ):
            self.state.circuit_open_until = monotonic() + self.circuit_cooldown_seconds

    def _should_retry(self, exc: LLMProviderUnavailable, attempt: int) -> bool:
        return (
            attempt < self.max_retries
            and exc.retryable
            and exc.failure_type in RUNTIME_RETRY_FAILURE_TYPES
        )

    async def _retry_wait(self, exc: LLMProviderUnavailable, attempt: int) -> None:
        self.state.retries += 1
        delay = (
            exc.retry_after_seconds
            if exc.retry_after_seconds is not None
            else self.retry_base_seconds * (2**attempt)
        )
        await asyncio.sleep(min(max(delay, 0.0), 30.0))

    def _trace(self, attempt: ProviderAttempt) -> GenerationTrace:
        return GenerationTrace(
            task=self.task,
            policy=self.policy,
            attempts=(attempt,),
            fallback_used=False,
        )

    async def _reserve_attempt(
        self,
        prompt: str,
        *,
        max_output_tokens: int | None = None,
        additional_input_bytes: int = 0,
    ) -> GovernorReservation | None:
        if self.capabilities.quota_tier == "local":
            return None
        configured_max_output = (
            self.capabilities.max_output_tokens
            if self.settings is None
            else min(
                self.settings.llm_max_output_tokens,
                self.capabilities.max_output_tokens,
            )
        )
        return await reserve_provider_attempt(
            provider=self.name,
            model=self.model,
            provider_task=self.task,
            prompt=prompt,
            max_output_tokens=(
                configured_max_output
                if max_output_tokens is None
                else min(max_output_tokens, configured_max_output)
            ),
            additional_input_bytes=additional_input_bytes,
            quota=self.state.quota,
            settings=self.settings,
        )

    def _attach_failure_trace(
        self,
        exc: LLMProviderUnavailable,
        *,
        started: float,
        retries: int,
    ) -> None:
        exc.trace = GenerationTrace(
            task=self.task,
            policy=self.policy,
            attempts=(
                ProviderAttempt(
                    provider=self.name,
                    model=self.model,
                    outcome=exc.failure_type,
                    latency_ms=_elapsed_ms(started),
                ),
            ),
            provider_retries=retries,
        )


def _elapsed_ms(started: float) -> int:
    return max(0, round((perf_counter() - started) * 1000))
