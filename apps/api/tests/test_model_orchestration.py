from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest
from helpers import auth_headers
from httpx import AsyncClient
from pytest import MonkeyPatch

from app.api import chat as chat_api
from app.config import Settings
from app.llm.base import (
    LLMGeneration,
    LLMProviderUnavailable,
    LLMStreamEvent,
    ProviderCapabilities,
)
from app.llm.factory import get_embedding_provider, get_llm_provider
from app.llm.fallback import FallbackLLMProvider
from app.llm.registry import CapabilityRegistry
from app.llm.runtime import ManagedLLMProvider


class StubProvider:
    capabilities = ProviderCapabilities(
        context_window_tokens=8192,
        prompt_variant="compact",
        structured_output=True,
        streaming=True,
        quality_repair=True,
    )

    def __init__(
        self,
        name: str,
        model: str,
        *,
        failure_type: str | None = None,
    ) -> None:
        self.name = name
        self.model = model
        self.failure_type = failure_type
        self.calls = 0

    async def generate(self, _: str) -> LLMGeneration:
        self.calls += 1
        if self.failure_type is not None:
            raise LLMProviderUnavailable(
                failure_type=self.failure_type,  # type: ignore[arg-type]
            )
        return LLMGeneration("A bounded reply.", self.name, self.model, "stop")

    async def generate_structured(
        self,
        prompt: str,
        *,
        schema_name: str,
        schema: dict[str, object],
        max_output_tokens: int,
    ) -> LLMGeneration:
        del schema_name, schema, max_output_tokens
        return await self.generate(prompt)

    async def stream(self, prompt: str) -> AsyncIterator[LLMStreamEvent]:
        generation = await self.generate(prompt)
        yield LLMStreamEvent(
            generation.content,
            generation.provider,
            generation.model,
            generation.finish_reason,
        )

    async def health(self) -> dict[str, str]:
        return {
            "status": "ok",
            "provider": self.name,
            "model": self.model,
            "configuration": "configured",
            "readiness": "reachable",
        }


async def test_ordered_route_recovers_across_multiple_failure_classes() -> None:
    malformed = StubProvider("groq", "malformed", failure_type="malformed_response")
    refused = StubProvider("groq", "refused", failure_type="refusal")
    healthy = StubProvider("ollama", "healthy")
    route = FallbackLLMProvider(
        malformed,
        refused,
        additional=(healthy,),
        task="conversation",
        policy="availability",
    )

    generation = await route.generate("private prompt")

    assert generation.provider == "ollama"
    assert generation.trace.fallback_used is True
    assert generation.trace.task == "conversation"
    assert [attempt.outcome for attempt in generation.trace.attempts] == [
        "malformed_response",
        "refusal",
        "success",
    ]
    assert malformed.calls == refused.calls == healthy.calls == 1


async def test_exhausted_route_keeps_safe_failure_trace() -> None:
    primary = StubProvider("groq", "primary", failure_type="timeout")
    fallback = StubProvider("ollama", "fallback", failure_type="refusal")
    route = FallbackLLMProvider(primary, fallback, task="conversation")

    with pytest.raises(LLMProviderUnavailable) as failure:
        await route.generate("private prompt")

    assert failure.value.failure_type == "refusal"
    assert failure.value.trace.fallback_used is True
    assert [attempt.outcome for attempt in failure.value.trace.attempts] == [
        "timeout",
        "refusal",
    ]
    assert "private prompt" not in failure.value.safe_detail


async def test_route_health_reports_available_fallback_without_private_errors() -> None:
    class DegradedProvider(StubProvider):
        async def health(self) -> dict[str, str]:
            return {
                "status": "degraded",
                "provider": self.name,
                "model": self.model,
                "configuration": "configured",
                "readiness": "degraded",
            }

    route = FallbackLLMProvider(
        DegradedProvider("groq", "primary"),
        StubProvider("ollama", "fallback"),
    )

    health = await route.health()

    assert health["status"] == "ok"
    assert health["readiness"] == "fallback_available"
    assert health["route_health"] == "groq:primary=degraded,ollama:fallback=ok"


async def test_managed_provider_bounds_concurrency_without_leaking_prompt() -> None:
    entered = asyncio.Event()
    release = asyncio.Event()

    class BlockingProvider(StubProvider):
        async def generate(self, _: str) -> LLMGeneration:
            self.calls += 1
            entered.set()
            await release.wait()
            return LLMGeneration("Done.", self.name, self.model, "stop")

    raw = BlockingProvider("groq", "bounded")
    managed = ManagedLLMProvider(
        raw,
        alias="groq:bounded",
        capabilities=raw.capabilities,
        task="conversation",
        policy="balanced",
        max_concurrency=1,
        queue_timeout_seconds=0.01,
        circuit_failure_threshold=3,
        circuit_cooldown_seconds=30,
    )
    first = asyncio.create_task(managed.generate("first private prompt"))
    await entered.wait()

    with pytest.raises(LLMProviderUnavailable) as failure:
        await managed.generate("second private prompt")

    assert failure.value.failure_type == "rate_limited"
    assert "private prompt" not in failure.value.safe_detail
    release.set()
    assert (await first).content == "Done."


async def test_managed_provider_opens_circuit_after_bounded_failures() -> None:
    raw = StubProvider("groq", "unstable", failure_type="timeout")
    managed = ManagedLLMProvider(
        raw,
        alias="groq:unstable",
        capabilities=raw.capabilities,
        task="conversation",
        policy="balanced",
        max_concurrency=2,
        queue_timeout_seconds=1,
        circuit_failure_threshold=2,
        circuit_cooldown_seconds=30,
    )

    for _ in range(2):
        with pytest.raises(LLMProviderUnavailable):
            await managed.generate("private prompt")
    with pytest.raises(LLMProviderUnavailable) as circuit_failure:
        await managed.generate("private prompt")

    assert circuit_failure.value.failure_type == "provider_unavailable"
    assert raw.calls == 2
    health = await managed.health()
    assert health["circuit"] == "open"
    assert health["failures"] == "2"


async def test_quota_exhaustion_opens_circuit_immediately() -> None:
    raw = StubProvider("groq", "quota-limited", failure_type="quota_exhausted")
    managed = ManagedLLMProvider(
        raw,
        alias="groq:quota-limited",
        capabilities=raw.capabilities,
        task="conversation",
        policy="balanced",
        max_concurrency=2,
        queue_timeout_seconds=1,
        circuit_failure_threshold=5,
        circuit_cooldown_seconds=30,
    )

    with pytest.raises(LLMProviderUnavailable):
        await managed.generate("private prompt")
    with pytest.raises(LLMProviderUnavailable) as circuit_failure:
        await managed.generate("private prompt")

    assert circuit_failure.value.failure_type == "provider_unavailable"
    assert raw.calls == 1


async def test_managed_provider_retries_transient_failures_with_trace() -> None:
    class FlakyProvider(StubProvider):
        async def generate(self, _: str) -> LLMGeneration:
            self.calls += 1
            if self.calls == 1:
                raise LLMProviderUnavailable(failure_type="provider_unavailable")
            return LLMGeneration("Recovered.", self.name, self.model, "stop")

    raw = FlakyProvider("ollama", "recovering")
    managed = ManagedLLMProvider(
        raw,
        alias="ollama:recovering",
        capabilities=raw.capabilities,
        task="conversation",
        policy="balanced",
        max_concurrency=2,
        queue_timeout_seconds=1,
        circuit_failure_threshold=3,
        circuit_cooldown_seconds=30,
        max_retries=1,
        retry_base_seconds=0,
    )

    generation = await managed.generate("private prompt")

    assert generation.content == "Recovered."
    assert generation.trace.provider_retries == 1
    assert raw.calls == 2
    assert managed.state.retries == 1


def test_capability_registry_applies_task_overrides_and_policy() -> None:
    settings = Settings(
        app_env="testing",
        llm_provider="ollama",
        ollama_model="local-default",
        llm_memory_target="groq:memory-small",
        llm_fallback_chain="groq:general-large",
        groq_api_key="gsk_private_test_value",
        llm_routing_policy="quality",
    )
    registry = CapabilityRegistry(settings)

    memory_route = registry.route("memory")
    conversation_route = registry.route("conversation")

    assert memory_route[0].alias == "groq:memory-small"
    assert conversation_route[0].alias == "groq:general-large"
    assert conversation_route[-1].alias == "ollama:local-default"
    assert memory_route[0].capabilities.structured_reliability == "strict"
    assert registry.embedding_profile().alias == "local:local-feature-v1"


def test_factory_uses_task_specific_model_without_scattered_call_site_names() -> None:
    provider = get_llm_provider(
        Settings(
            app_env="testing",
            llm_provider="groq",
            groq_model="conversation-model",
            llm_memory_target="groq:memory-model",
            groq_api_key="gsk_private_test_value",
        ),
        task="memory",
    )

    assert provider.task == "memory"  # type: ignore[attr-defined]
    assert provider.primary.model == "memory-model"  # type: ignore[attr-defined]
    assert provider.capabilities.structured_output is True  # type: ignore[attr-defined]


def test_repair_target_is_included_in_the_safe_prompt_profile() -> None:
    provider = get_llm_provider(
        Settings(
            app_env="testing",
            llm_provider="groq",
            groq_model="conversation-model",
            llm_repair_target="ollama:repair-model",
            groq_api_key="gsk_private_test_value",
        )
    )

    assert provider.capabilities.prompt_variant == "compact"  # type: ignore[attr-defined]
    assert provider.capabilities.context_window_tokens == 8192  # type: ignore[attr-defined]


async def test_local_embedding_adapter_is_normalized_and_private() -> None:
    provider = get_embedding_provider(Settings(app_env="testing", llm_provider="mock"))

    generation = await provider.embed(("A calm conversation", "A different detail"))

    assert generation.provider == "local"
    assert generation.model == "local-feature-v1"
    assert generation.dimensions == 384
    assert len(generation.vectors) == 2
    assert all(len(vector) == 384 for vector in generation.vectors)
    assert generation.usage.input_tokens is not None
    assert generation.usage.total_tokens == generation.usage.input_tokens

    with pytest.raises(ValueError, match="limited to 32"):
        await provider.embed(tuple("text" for _ in range(33)))


async def test_chat_persists_safe_route_usage_and_quality_observability(
    client: AsyncClient,
) -> None:
    headers = await auth_headers(client)
    conversation = await client.post("/conversations", json={}, headers=headers)

    response = await client.post(
        "/chat/messages",
        json={
            "conversation_id": conversation.json()["id"],
            "content": "Help me choose the clearest next step.",
        },
        headers=headers,
    )

    assert response.status_code == 200
    metadata = response.json()["assistant_message"]["metadata_json"]
    generation = metadata["generation"]
    assert generation["provider"] == "mock"
    assert generation["route"]["task"] == "conversation"
    assert generation["route"]["policy"] == "balanced"
    assert generation["route"]["fallback_used"] is False
    assert generation["route"]["attempts"][0]["outcome"] == "success"
    assert isinstance(generation["latency_ms"], int)
    assert "response_quality" in metadata


async def test_failed_chat_keeps_bounded_route_history_for_retry(
    client: AsyncClient,
    monkeypatch: MonkeyPatch,
) -> None:
    headers = await auth_headers(client)
    conversation = await client.post("/conversations", json={}, headers=headers)
    route = FallbackLLMProvider(
        StubProvider("groq", "primary", failure_type="timeout"),
        StubProvider("ollama", "fallback", failure_type="refusal"),
    )
    monkeypatch.setattr(chat_api, "get_llm_provider", lambda: route)

    response = await client.post(
        "/chat/messages",
        json={
            "conversation_id": conversation.json()["id"],
            "content": "Keep this turn available for retry.",
        },
        headers=headers,
    )

    assert response.status_code == 422
    history = await client.get(
        f"/conversations/{conversation.json()['id']}/messages",
        headers=headers,
    )
    user_metadata = history.json()[0]["metadata_json"]
    assert user_metadata["generation_state"] == "retryable"
    assert user_metadata["generation_failure_type"] == "refusal"
    failure_route = user_metadata["generation_failure_route"]
    assert failure_route["fallback_used"] is True
    assert [attempt["outcome"] for attempt in failure_route["attempts"]] == [
        "timeout",
        "refusal",
    ]
    assert "Keep this turn" not in str(failure_route)
