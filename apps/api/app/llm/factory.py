from __future__ import annotations

from functools import lru_cache

from app.config import Settings, get_settings
from app.llm.base import EmbeddingProvider, LLMProvider, ModelTask
from app.llm.fallback import FallbackLLMProvider
from app.llm.groq import GroqProvider
from app.llm.mock import MockLLMProvider
from app.llm.ollama import OllamaProvider
from app.llm.registry import CapabilityRegistry, ModelProfile
from app.llm.runtime import ManagedLLMProvider
from app.services.embedding import LocalFeatureEmbeddingProvider


def get_llm_provider(
    settings: Settings | None = None,
    *,
    task: ModelTask = "conversation",
) -> LLMProvider:
    if settings is None:
        return _cached_provider(task)
    return _build_provider(settings, task=task)


def clear_llm_provider_cache() -> None:
    _cached_provider.cache_clear()


def get_embedding_provider(settings: Settings | None = None) -> EmbeddingProvider:
    settings = settings or get_settings()
    profile = CapabilityRegistry(settings).embedding_profile()
    if profile.provider == "local" and profile.model == "local-feature-v1":
        return LocalFeatureEmbeddingProvider()
    raise ValueError("No enabled embedding adapter matches EMBEDDING_PROVIDER.")


@lru_cache(maxsize=8)
def _cached_provider(task: ModelTask) -> LLMProvider:
    return _build_provider(get_settings(), task=task)


def _build_provider(settings: Settings, *, task: ModelTask) -> LLMProvider:
    registry = CapabilityRegistry(settings)
    route_profiles = registry.route(task)
    route = tuple(
        _managed_provider(profile, settings=settings, task=task) for profile in route_profiles
    )
    repair_profiles = registry.route("repair")
    if settings.llm_repair_target is None and len(route_profiles) > 1:
        primary_alias = route_profiles[0].alias
        repair_profiles = tuple(
            profile for profile in repair_profiles if profile.alias != primary_alias
        ) + tuple(profile for profile in repair_profiles if profile.alias == primary_alias)
    repair_route = tuple(
        _managed_provider(profile, settings=settings, task="repair") for profile in repair_profiles
    )
    return FallbackLLMProvider(
        route[0],
        route[1] if len(route) > 1 else None,
        additional=route[2:],
        task=task,
        policy=settings.llm_routing_policy,
        repair_route=repair_route,
    )


def _managed_provider(
    profile: ModelProfile,
    *,
    settings: Settings,
    task: ModelTask,
) -> ManagedLLMProvider:
    provider = _create_provider(profile, settings=settings)
    return ManagedLLMProvider(
        provider,
        alias=profile.alias,
        capabilities=profile.capabilities,
        task=task,
        policy=settings.llm_routing_policy,
        max_concurrency=settings.llm_max_concurrency,
        queue_timeout_seconds=settings.llm_queue_timeout_seconds,
        circuit_failure_threshold=settings.llm_circuit_failure_threshold,
        circuit_cooldown_seconds=settings.llm_circuit_cooldown_seconds,
        max_retries=settings.llm_max_retries,
        retry_base_seconds=settings.llm_retry_base_seconds,
        settings=settings,
    )


def _create_provider(
    profile: ModelProfile,
    *,
    settings: Settings,
) -> LLMProvider:
    if profile.provider == "groq":
        return GroqProvider(
            api_key=settings.groq_signing_key,
            base_url=settings.groq_base_url,
            model=profile.model,
            temperature=settings.llm_temperature,
            max_output_tokens=min(
                settings.llm_max_output_tokens,
                profile.capabilities.max_output_tokens,
            ),
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=0,
            retry_base_seconds=settings.llm_retry_base_seconds,
        )
    if profile.provider == "ollama":
        return OllamaProvider(
            base_url=settings.ollama_base_url,
            model=profile.model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_output_tokens=min(
                settings.llm_max_output_tokens,
                profile.capabilities.max_output_tokens,
            ),
        )
    return MockLLMProvider()
