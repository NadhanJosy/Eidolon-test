from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterable
from dataclasses import replace
from time import perf_counter

from app.llm.base import (
    GenerationTrace,
    LLMGeneration,
    LLMProvider,
    LLMProviderUnavailable,
    LLMStreamEvent,
    ModelTask,
    ProviderAttempt,
    ProviderCapabilities,
    provider_capabilities,
)

FALLBACK_FAILURE_TYPES = {
    "authentication",
    "context_overflow",
    "empty_response",
    "malformed_response",
    "model_unavailable",
    "provider_unavailable",
    "quota_exhausted",
    "rate_limited",
    "refusal",
    "timeout",
}


class FallbackLLMProvider:
    """A bounded ordered route that never retries after streamed text is exposed."""

    def __init__(
        self,
        primary: LLMProvider,
        fallback: LLMProvider | None = None,
        *,
        additional: Iterable[LLMProvider] = (),
        task: ModelTask = "conversation",
        policy: str = "balanced",
        repair_route: Iterable[LLMProvider] = (),
    ) -> None:
        providers = (primary, *((fallback,) if fallback is not None else ()), *tuple(additional))
        self.providers = _deduplicated_providers(providers)
        self.primary = self.providers[0]
        self.fallback = self.providers[1] if len(self.providers) > 1 else self.providers[0]
        configured_repair_route = tuple(repair_route)
        self.repair_route = (
            _deduplicated_providers(configured_repair_route)
            if configured_repair_route
            else (self.providers[1:] or self.providers)
        )
        self.name = self.primary.name
        self.model = self.primary.model
        self.task = task
        self.policy = policy
        capability_route = _deduplicated_providers((*self.providers, *self.repair_route))
        self.capabilities = _route_capabilities(capability_route)

    async def generate(self, prompt: str) -> LLMGeneration:
        return await self._generate_chain(self.providers, prompt=prompt, task=self.task)

    async def generate_quality_repair(self, prompt: str) -> LLMGeneration:
        return await self._generate_chain(self.repair_route, prompt=prompt, task="repair")

    async def generate_structured(
        self,
        prompt: str,
        *,
        schema_name: str,
        schema: dict[str, object],
        max_output_tokens: int,
    ) -> LLMGeneration:
        attempts: list[ProviderAttempt] = []
        provider_retries = 0
        eligible = tuple(
            provider
            for provider in self.providers
            if provider_capabilities(provider).structured_output
        )
        if not eligible:
            raise LLMProviderUnavailable(
                "No configured model supports strict structured output.",
                failure_type="model_unavailable",
                retryable=False,
            )
        for index, provider in enumerate(eligible):
            started = perf_counter()
            try:
                generation = await provider.generate_structured(
                    prompt,
                    schema_name=schema_name,
                    schema=schema,
                    max_output_tokens=min(
                        max_output_tokens,
                        provider_capabilities(provider).max_output_tokens,
                    ),
                )
            except LLMProviderUnavailable as exc:
                attempts.append(_failed_attempt(provider, exc, started))
                provider_retries += exc.trace.provider_retries
                if not _can_fallback(exc, index, eligible):
                    _attach_route_failure(
                        exc,
                        task=self.task,
                        policy=self.policy,
                        attempts=attempts,
                        provider_retries=provider_retries,
                    )
                    raise
                continue
            return _with_route_trace(
                generation,
                task=self.task,
                policy=self.policy,
                prior_attempts=attempts,
                fallback_used=index > 0,
                prior_provider_retries=provider_retries,
            )
        raise LLMProviderUnavailable()

    async def stream(self, prompt: str) -> AsyncIterator[LLMStreamEvent]:
        attempts: list[ProviderAttempt] = []
        provider_retries = 0
        eligible = tuple(
            provider for provider in self.providers if provider_capabilities(provider).streaming
        )
        if not eligible:
            raise LLMProviderUnavailable(
                "No configured model supports streaming.",
                failure_type="model_unavailable",
                retryable=False,
            )
        for index, provider in enumerate(eligible):
            emitted_content = False
            started = perf_counter()
            try:
                async for event in provider.stream(prompt):
                    emitted_content = emitted_content or bool(event.content)
                    yield _with_stream_trace(
                        event,
                        task=self.task,
                        policy=self.policy,
                        prior_attempts=attempts,
                        fallback_used=index > 0,
                        prior_provider_retries=provider_retries,
                    )
                return
            except LLMProviderUnavailable as exc:
                attempts.append(_failed_attempt(provider, exc, started))
                provider_retries += exc.trace.provider_retries
                if emitted_content or not _can_fallback(exc, index, eligible):
                    _attach_route_failure(
                        exc,
                        task=self.task,
                        policy=self.policy,
                        attempts=attempts,
                        provider_retries=provider_retries,
                    )
                    raise

    async def health(self) -> dict[str, str]:
        statuses: list[str] = []
        primary_health: dict[str, str] | None = None
        route_available = False
        health_results = await asyncio.gather(
            *(_safe_provider_health(provider) for provider in self.providers)
        )
        for provider, health in zip(self.providers, health_results, strict=True):
            if primary_health is None:
                primary_health = health
            route_available = route_available or health.get("status") == "ok"
            statuses.append(f"{provider.name}:{provider.model}={health.get('status', 'unknown')}")
        primary_health = primary_health or {"status": "degraded"}
        return {
            **primary_health,
            "status": "ok" if route_available else "degraded",
            "readiness": (
                primary_health.get("readiness", "unknown")
                if primary_health.get("status") == "ok"
                else "fallback_available"
                if route_available
                else "degraded"
            ),
            "task": self.task,
            "policy": self.policy,
            "route_length": str(len(self.providers)),
            "route_health": ",".join(statuses)[:1000],
        }

    async def _generate_chain(
        self,
        providers: tuple[LLMProvider, ...],
        *,
        prompt: str,
        task: ModelTask,
    ) -> LLMGeneration:
        attempts: list[ProviderAttempt] = []
        provider_retries = 0
        for index, provider in enumerate(providers):
            started = perf_counter()
            try:
                generation = await provider.generate(prompt)
            except LLMProviderUnavailable as exc:
                attempts.append(_failed_attempt(provider, exc, started))
                provider_retries += exc.trace.provider_retries
                if not _can_fallback(exc, index, providers):
                    _attach_route_failure(
                        exc,
                        task=task,
                        policy=self.policy,
                        attempts=attempts,
                        provider_retries=provider_retries,
                    )
                    raise
                continue
            return _with_route_trace(
                generation,
                task=task,
                policy=self.policy,
                prior_attempts=attempts,
                fallback_used=index > 0,
                prior_provider_retries=provider_retries,
            )
        raise LLMProviderUnavailable()


def _route_capabilities(providers: tuple[LLMProvider, ...]) -> ProviderCapabilities:
    profiles = tuple(provider_capabilities(provider) for provider in providers)
    supported_structured = tuple(profile for profile in profiles if profile.structured_output)
    return ProviderCapabilities(
        context_window_tokens=min(profile.context_window_tokens for profile in profiles),
        prompt_variant=(
            "compact"
            if any(profile.prompt_variant == "compact" for profile in profiles)
            else "full"
        ),
        structured_output=bool(supported_structured),
        streaming=any(profile.streaming for profile in profiles),
        quality_repair=any(profile.quality_repair for profile in profiles),
        max_output_tokens=min(profile.max_output_tokens for profile in profiles),
        structured_reliability=(
            min(
                (profile.structured_reliability for profile in supported_structured),
                key=_structured_rank,
            )
            if supported_structured
            else "none"
        ),
        latency_tier=min((profile.latency_tier for profile in profiles), key=_latency_rank),
        quota_tier=min((profile.quota_tier for profile in profiles), key=_quota_rank),
        safety_behavior=min(
            (profile.safety_behavior for profile in profiles),
            key=_safety_rank,
        ),
        task_strengths=frozenset().union(*(profile.task_strengths for profile in profiles)),
        embeddings=any(profile.embeddings for profile in profiles),
    )


async def _safe_provider_health(provider: LLMProvider) -> dict[str, str]:
    try:
        return await provider.health()
    except Exception:  # noqa: BLE001 - health must remain private and bounded
        return {
            "status": "degraded",
            "provider": provider.name,
            "model": provider.model,
            "configuration": "configured",
            "readiness": "degraded",
        }


def _can_fallback(
    exc: LLMProviderUnavailable,
    index: int,
    providers: tuple[LLMProvider, ...],
) -> bool:
    return index + 1 < len(providers) and exc.failure_type in FALLBACK_FAILURE_TYPES


def _failed_attempt(
    provider: LLMProvider,
    exc: LLMProviderUnavailable,
    started: float,
) -> ProviderAttempt:
    return ProviderAttempt(
        provider=provider.name,
        model=provider.model,
        outcome=exc.failure_type,
        latency_ms=_elapsed_ms(started),
    )


def _attach_route_failure(
    exc: LLMProviderUnavailable,
    *,
    task: ModelTask,
    policy: str,
    attempts: list[ProviderAttempt],
    provider_retries: int,
) -> None:
    exc.trace = GenerationTrace(
        task=task,
        policy=policy,
        attempts=tuple(attempts[:6]),
        fallback_used=len(attempts) > 1,
        provider_retries=provider_retries,
    )


def _with_route_trace(
    generation: LLMGeneration,
    *,
    task: ModelTask,
    policy: str,
    prior_attempts: list[ProviderAttempt],
    fallback_used: bool,
    prior_provider_retries: int,
) -> LLMGeneration:
    successful_attempts = generation.trace.attempts or (
        ProviderAttempt(
            provider=generation.provider,
            model=generation.model,
            outcome="success",
            latency_ms=0,
        ),
    )
    return replace(
        generation,
        trace=GenerationTrace(
            task=task,
            policy=policy,
            attempts=(*prior_attempts, *successful_attempts),
            fallback_used=fallback_used or bool(prior_attempts),
            provider_retries=prior_provider_retries + generation.trace.provider_retries,
        ),
    )


def _with_stream_trace(
    event: LLMStreamEvent,
    *,
    task: ModelTask,
    policy: str,
    prior_attempts: list[ProviderAttempt],
    fallback_used: bool,
    prior_provider_retries: int,
) -> LLMStreamEvent:
    current_attempts = event.trace.attempts or (
        ProviderAttempt(
            provider=event.provider,
            model=event.model,
            outcome="success" if event.finish_reason is not None else "streaming",
            latency_ms=0,
        ),
    )
    return replace(
        event,
        trace=GenerationTrace(
            task=task,
            policy=policy,
            attempts=(*prior_attempts, *current_attempts),
            fallback_used=fallback_used or bool(prior_attempts),
            provider_retries=prior_provider_retries + event.trace.provider_retries,
        ),
    )


def _deduplicated_providers(
    providers: tuple[LLMProvider, ...],
) -> tuple[LLMProvider, ...]:
    selected: list[LLMProvider] = []
    seen: set[tuple[str, str]] = set()
    for provider in providers:
        key = (provider.name, provider.model)
        if key in seen:
            continue
        selected.append(provider)
        seen.add(key)
    if not selected:
        raise ValueError("A provider route must contain at least one provider.")
    return tuple(selected)


def _elapsed_ms(started: float) -> int:
    return max(0, round((perf_counter() - started) * 1000))


def _structured_rank(value: str) -> int:
    return {"none": 0, "best_effort": 1, "strict": 2}.get(value, 0)


def _latency_rank(value: str) -> int:
    return {"fast": 0, "standard": 1, "slow": 2}.get(value, 1)


def _quota_rank(value: str) -> int:
    return {"local": 0, "constrained": 1, "standard": 2}.get(value, 1)


def _safety_rank(value: str) -> int:
    return {
        "application_only": 0,
        "provider_filtered": 1,
        "strict_provider": 2,
    }.get(value, 0)
