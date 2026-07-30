from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

SAFE_PROVIDER_UNAVAILABLE_DETAIL = (
    "The text provider is unavailable. Your message was saved; you can retry the reply."
)

ProviderFailureType = Literal[
    "authentication",
    "cancelled",
    "capacity_exhausted",
    "context_overflow",
    "empty_response",
    "malformed_response",
    "model_unavailable",
    "provider_unavailable",
    "quota_exhausted",
    "rate_limited",
    "refusal",
    "timeout",
]
PromptVariant = Literal["compact", "full"]
ModelTask = Literal[
    "classification",
    "conversation",
    "embedding",
    "memory",
    "planning",
    "repair",
    "summarization",
]
StructuredReliability = Literal["none", "best_effort", "strict"]
LatencyTier = Literal["fast", "standard", "slow"]
QuotaTier = Literal["local", "constrained", "standard"]
SafetyBehavior = Literal["application_only", "provider_filtered", "strict_provider"]

PUBLIC_FAILURE_DETAILS: dict[ProviderFailureType, str] = {
    "authentication": "The text provider is not configured correctly. Your message was saved.",
    "cancelled": "The response was stopped. Your message was saved.",
    "capacity_exhausted": (
        "Eidolon has reached its configured reply capacity. Your message was saved; "
        "retry after the reported wait."
    ),
    "context_overflow": (
        "This conversation has outgrown the provider context window. Your message was saved."
    ),
    "empty_response": (
        "The text provider returned no reply. Your message was saved; you can retry the reply."
    ),
    "malformed_response": (
        "The text provider returned an unreadable reply. Your message was saved; retry the reply."
    ),
    "model_unavailable": "The configured text model is unavailable. Your message was saved.",
    "provider_unavailable": SAFE_PROVIDER_UNAVAILABLE_DETAIL,
    "quota_exhausted": (
        "The text provider quota is exhausted. Your message was saved; retry after it resets."
    ),
    "rate_limited": ("The text provider is busy. Your message was saved; retry the reply shortly."),
    "refusal": (
        "The text provider could not answer that message. Your message was saved so you can "
        "revise it."
    ),
    "timeout": "The text provider timed out. Your message was saved; retry the reply.",
}


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(frozen=True)
class ProviderQuotaState:
    """Safe normalized provider allowance signals; raw headers never cross this boundary."""

    remaining_requests: int | None = None
    remaining_tokens: int | None = None
    reset_at: datetime | None = None
    retry_after_seconds: float | None = None


@dataclass(frozen=True)
class ProviderAttempt:
    provider: str
    model: str
    outcome: str
    latency_ms: int


@dataclass(frozen=True)
class GenerationTrace:
    task: ModelTask = "conversation"
    policy: str = "balanced"
    attempts: tuple[ProviderAttempt, ...] = ()
    fallback_used: bool = False
    provider_retries: int = 0


@dataclass(frozen=True)
class LLMGeneration:
    content: str
    provider: str
    model: str
    finish_reason: str | None = None
    usage: TokenUsage = TokenUsage()
    trace: GenerationTrace = GenerationTrace()
    quota: ProviderQuotaState = ProviderQuotaState()


@dataclass(frozen=True)
class LLMStreamEvent:
    content: str = ""
    provider: str = ""
    model: str = ""
    finish_reason: str | None = None
    usage: TokenUsage = TokenUsage()
    trace: GenerationTrace = GenerationTrace()
    quota: ProviderQuotaState = ProviderQuotaState()


@dataclass(frozen=True)
class ProviderCapabilities:
    """App-owned generation limits used before a provider request is made."""

    context_window_tokens: int
    prompt_variant: PromptVariant
    structured_output: bool
    streaming: bool
    quality_repair: bool
    max_output_tokens: int = 1200
    structured_reliability: StructuredReliability = "none"
    latency_tier: LatencyTier = "standard"
    quota_tier: QuotaTier = "constrained"
    safety_behavior: SafetyBehavior = "provider_filtered"
    task_strengths: frozenset[ModelTask] = frozenset({"conversation"})
    embeddings: bool = False

    def input_budget(self, configured_budget: int, output_reserve: int = 1200) -> int:
        reserve = min(self.max_output_tokens, max(256, output_reserve))
        provider_budget = max(1024, self.context_window_tokens - reserve)
        return min(configured_budget, provider_budget)


class LLMProvider(Protocol):
    name: str
    model: str

    async def generate(self, prompt: str) -> LLMGeneration: ...

    async def generate_structured(
        self,
        prompt: str,
        *,
        schema_name: str,
        schema: dict[str, object],
        max_output_tokens: int,
    ) -> LLMGeneration: ...

    async def stream(self, prompt: str) -> AsyncIterator[LLMStreamEvent]: ...

    async def health(self) -> dict[str, str]: ...


@dataclass(frozen=True)
class EmbeddingGeneration:
    vectors: tuple[tuple[float, ...], ...]
    provider: str
    model: str
    dimensions: int
    usage: TokenUsage = TokenUsage()


class EmbeddingProvider(Protocol):
    name: str
    model: str

    async def embed(self, texts: tuple[str, ...]) -> EmbeddingGeneration: ...

    async def health(self) -> dict[str, str]: ...


class LLMProviderUnavailable(RuntimeError):
    """A privacy-safe provider failure suitable for chat recovery decisions."""

    def __init__(
        self,
        detail: str = SAFE_PROVIDER_UNAVAILABLE_DETAIL,
        *,
        failure_type: ProviderFailureType = "provider_unavailable",
        retryable: bool = True,
        status_code: int | None = None,
        retry_after_seconds: float | None = None,
        trace: GenerationTrace | None = None,
        quota: ProviderQuotaState | None = None,
    ) -> None:
        super().__init__(detail)
        self.safe_detail = detail
        self.failure_type = failure_type
        self.retryable = retryable
        self.status_code = status_code
        self.retry_after_seconds = retry_after_seconds
        self.trace = trace or GenerationTrace()
        self.quota = quota or ProviderQuotaState()


def public_provider_failure_detail(exc: LLMProviderUnavailable) -> str:
    return PUBLIC_FAILURE_DETAILS.get(exc.failure_type, SAFE_PROVIDER_UNAVAILABLE_DETAIL)


def provider_capabilities(provider: LLMProvider) -> ProviderCapabilities:
    declared = getattr(provider, "capabilities", None)
    if isinstance(declared, ProviderCapabilities):
        return declared
    return ProviderCapabilities(
        context_window_tokens=8192,
        prompt_variant="full",
        structured_output=callable(getattr(provider, "generate_structured", None)),
        streaming=callable(getattr(provider, "stream", None)),
        quality_repair=True,
        max_output_tokens=1200,
        structured_reliability=(
            "best_effort" if callable(getattr(provider, "generate_structured", None)) else "none"
        ),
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


def generation_trace_metadata(trace: GenerationTrace) -> dict[str, object]:
    return {
        "task": trace.task,
        "policy": trace.policy[:40],
        "fallback_used": trace.fallback_used,
        "provider_retries": min(max(trace.provider_retries, 0), 10),
        "attempts": [
            {
                "provider": attempt.provider[:80],
                "model": attempt.model[:160],
                "outcome": attempt.outcome[:64],
                "latency_ms": min(max(attempt.latency_ms, 0), 300_000),
            }
            for attempt in trace.attempts[:6]
        ],
    }
