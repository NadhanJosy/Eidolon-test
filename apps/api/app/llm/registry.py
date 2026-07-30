from __future__ import annotations

from dataclasses import dataclass

from app.config import Settings
from app.llm.base import ModelTask, ProviderCapabilities

MOCK_MODEL = "deterministic-companion-mock"


@dataclass(frozen=True)
class ModelProfile:
    alias: str
    provider: str
    model: str
    capabilities: ProviderCapabilities


@dataclass(frozen=True)
class EmbeddingProfile:
    alias: str
    provider: str
    model: str
    dimensions: int
    latency_tier: str
    quota_tier: str


class CapabilityRegistry:
    """Validated app-owned model profiles and deterministic task routes."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._profiles: dict[str, ModelProfile] = {}
        for target in self._configured_targets():
            self._register(target)

    def profile(self, alias: str) -> ModelProfile:
        return self._profiles[alias]

    def profiles(self) -> tuple[ModelProfile, ...]:
        return tuple(self._profiles.values())

    def embedding_profile(self) -> EmbeddingProfile:
        return EmbeddingProfile(
            alias=f"{self.settings.embedding_provider}:{self.settings.embedding_model}",
            provider=self.settings.embedding_provider,
            model=self.settings.embedding_model,
            dimensions=384,
            latency_tier="fast",
            quota_tier="local",
        )

    def route(self, task: ModelTask) -> tuple[ModelProfile, ...]:
        if task == "embedding":
            raise ValueError("Use the embedding profile and embedding adapter for embedding tasks.")
        primary = self._task_target(task) or self._default_target()
        aliases = _deduplicated((primary, *self._fallback_targets()))
        profiles = [self._profiles[alias] for alias in aliases]
        if self.settings.llm_routing_policy == "economy":
            profiles.sort(
                key=lambda profile: (
                    profile.capabilities.context_window_tokens,
                    _latency_rank(profile.capabilities.latency_tier),
                )
            )
        elif self.settings.llm_routing_policy == "quality":
            profiles.sort(
                key=lambda profile: (
                    task not in profile.capabilities.task_strengths,
                    -profile.capabilities.context_window_tokens,
                    -_structured_rank(profile.capabilities.structured_reliability),
                )
            )
        return tuple(profiles)

    def _configured_targets(self) -> tuple[str, ...]:
        task_targets = tuple(
            target
            for target in (
                self.settings.llm_conversation_target,
                self.settings.llm_planning_target,
                self.settings.llm_memory_target,
                self.settings.llm_summarization_target,
                self.settings.llm_classification_target,
                self.settings.llm_repair_target,
            )
            if target
        )
        return _deduplicated(
            (
                self._default_target(),
                *task_targets,
                *self._fallback_targets(),
            )
        )

    def _default_target(self) -> str:
        provider = self.settings.llm_provider
        if provider == "groq":
            model = self.settings.groq_model
        elif provider == "ollama":
            model = self.settings.ollama_model
        else:
            model = MOCK_MODEL
        return f"{provider}:{model}"

    def _task_target(self, task: ModelTask) -> str | None:
        return {
            "classification": self.settings.llm_classification_target,
            "conversation": self.settings.llm_conversation_target,
            "embedding": None,
            "memory": self.settings.llm_memory_target,
            "planning": self.settings.llm_planning_target,
            "repair": self.settings.llm_repair_target,
            "summarization": self.settings.llm_summarization_target,
        }[task]

    def _fallback_targets(self) -> tuple[str, ...]:
        if self.settings.llm_fallback_chain:
            return tuple(
                target.strip()
                for target in self.settings.llm_fallback_chain.split(",")
                if target.strip()
            )
        fallback_provider = self.settings.llm_fallback_provider
        fallback_model = _normalized_optional(self.settings.llm_fallback_model)
        if fallback_provider is None and fallback_model is not None:
            fallback_provider = self.settings.llm_provider
        if fallback_provider is None:
            return ()
        if fallback_model is None:
            if fallback_provider == "groq":
                fallback_model = self.settings.groq_model
            elif fallback_provider == "ollama":
                fallback_model = self.settings.ollama_model
            else:
                fallback_model = MOCK_MODEL
        return (f"{fallback_provider}:{fallback_model}",)

    def _register(self, alias: str) -> None:
        provider, model = alias.split(":", 1)
        self._profiles[alias] = ModelProfile(
            alias=alias,
            provider=provider,
            model=model,
            capabilities=_provider_capabilities(provider, self.settings),
        )


def _provider_capabilities(provider: str, settings: Settings) -> ProviderCapabilities:
    common_tasks: frozenset[ModelTask] = frozenset(
        {
            "classification",
            "conversation",
            "memory",
            "planning",
            "repair",
            "summarization",
        }
    )
    if provider == "groq":
        return ProviderCapabilities(
            context_window_tokens=settings.groq_context_window_tokens,
            prompt_variant="full",
            structured_output=True,
            streaming=True,
            quality_repair=True,
            max_output_tokens=settings.llm_max_output_tokens,
            structured_reliability="strict",
            latency_tier="fast",
            quota_tier="constrained",
            safety_behavior="provider_filtered",
            task_strengths=common_tasks,
        )
    if provider == "ollama":
        return ProviderCapabilities(
            context_window_tokens=settings.ollama_context_window_tokens,
            prompt_variant="compact",
            structured_output=False,
            streaming=True,
            quality_repair=True,
            max_output_tokens=settings.llm_max_output_tokens,
            structured_reliability="none",
            latency_tier="slow",
            quota_tier="local",
            safety_behavior="application_only",
            task_strengths=frozenset({"conversation", "repair", "summarization"}),
        )
    return ProviderCapabilities(
        context_window_tokens=32768,
        prompt_variant="full",
        structured_output=True,
        streaming=True,
        quality_repair=True,
        max_output_tokens=settings.llm_max_output_tokens,
        structured_reliability="strict",
        latency_tier="fast",
        quota_tier="local",
        safety_behavior="application_only",
        task_strengths=common_tasks,
    )


def _deduplicated(values: tuple[str, ...]) -> tuple[str, ...]:
    selected: list[str] = []
    for value in values:
        if value not in selected:
            selected.append(value)
    return tuple(selected)


def _normalized_optional(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = value.strip()
    return normalized or None


def _latency_rank(value: str) -> int:
    return {"fast": 0, "standard": 1, "slow": 2}.get(value, 1)


def _structured_rank(value: str) -> int:
    return {"none": 0, "best_effort": 1, "strict": 2}.get(value, 0)
