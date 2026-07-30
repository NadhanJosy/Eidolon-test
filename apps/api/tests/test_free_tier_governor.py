from __future__ import annotations

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.config import Settings
from app.db.session import AsyncSessionLocal
from app.llm.base import (
    LLMGeneration,
    LLMProviderUnavailable,
    LLMStreamEvent,
    ProviderCapabilities,
    ProviderQuotaState,
    TokenUsage,
)
from app.llm.fallback import FallbackLLMProvider
from app.llm.runtime import ManagedLLMProvider
from app.models import (
    InferenceGenerationOperation,
    InferenceReservation,
    InferenceUsageBucket,
    User,
    utc_now,
)
from app.services.inference_governor import (
    governor_operation,
    governor_snapshot,
    reconcile_provider_attempt,
    reserve_provider_attempt,
    utc_reset_at,
    utc_window_start,
)


def governor_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "llm_provider": "mock",
        "free_tier_governor_mode": "enforced",
        "free_tier_daily_provider_requests": 20,
        "free_tier_daily_input_tokens": 100_000,
        "free_tier_daily_output_tokens": 100_000,
        "free_tier_user_daily_interactive_turns": 20,
        "free_tier_user_concurrent_generations": 1,
        "free_tier_reservation_ttl_seconds": 60,
    }
    values.update(overrides)
    return Settings(**values)


async def create_user(email: str) -> User:
    async with AsyncSessionLocal() as session:
        user = User(
            email=email,
            password_hash="not-a-real-password-hash",
            display_name="Governor Test",
            age_gate_confirmed=False,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


async def test_free_tier_configuration_requires_explicit_enforced_ceilings() -> None:
    with pytest.raises(ValidationError, match="positive hard ceilings"):
        governor_settings(free_tier_daily_provider_requests=0)
    with pytest.raises(ValidationError, match="Combined free-tier request reserves"):
        governor_settings(
            free_tier_daily_provider_requests=5,
            free_tier_interactive_request_reserve=3,
            free_tier_repair_request_reserve=2,
        )
    with pytest.raises(ValidationError, match="reserves must be between"):
        governor_settings(
            free_tier_governor_mode="observe_only",
            free_tier_interactive_request_reserve=2_000_000_001,
        )

    observed = Settings(
        llm_provider="mock",
        free_tier_governor_mode="observe-only",
    )
    assert observed.free_tier_governor_mode == "observe_only"


async def test_disabled_governor_preserves_generation_without_accounting_writes() -> None:
    user = await create_user("disabled-governor@example.com")
    settings = governor_settings(free_tier_governor_mode="disabled")
    async with governor_operation(
        user_id=user.id,
        purpose="interactive",
        settings=settings,
    ):
        reservation = await reserve_provider_attempt(
            provider="groq",
            model="disabled",
            provider_task="conversation",
            prompt="A safe prompt.",
            max_output_tokens=10,
            settings=settings,
        )
    assert reservation is None
    snapshot = await governor_snapshot(user_id=user.id, settings=settings)
    assert snapshot["mode"] == "disabled"
    assert snapshot["global"]["requests"] == 0
    async with AsyncSessionLocal() as session:
        rows = await session.scalar(select(func.count()).select_from(InferenceUsageBucket))
    assert rows == 0


async def test_observe_only_records_would_suppress_without_blocking_attempts() -> None:
    user = await create_user("observe-governor@example.com")
    settings = governor_settings(
        free_tier_governor_mode="observe_only",
        free_tier_daily_provider_requests=1,
    )
    async with governor_operation(
        user_id=user.id,
        purpose="interactive",
        settings=settings,
    ):
        first = await reserve_provider_attempt(
            provider="groq",
            model="observe",
            provider_task="conversation",
            prompt="First safe prompt.",
            max_output_tokens=10,
            settings=settings,
        )
        second = await reserve_provider_attempt(
            provider="groq",
            model="observe",
            provider_task="conversation",
            prompt="Second safe prompt.",
            max_output_tokens=10,
            settings=settings,
        )
    assert first is not None
    assert second is not None
    snapshot = await governor_snapshot(user_id=user.id, settings=settings)
    assert snapshot["global"]["requests"] == 2
    assert snapshot["global"]["suppressions"] == 1


async def test_reservation_reconciles_actual_usage_once_and_missing_usage_conservatively() -> None:
    user = await create_user("usage-governor@example.com")
    settings = governor_settings()
    prompt = "A private prompt that must never be stored. 🌙"
    async with governor_operation(
        user_id=user.id,
        purpose="interactive",
        settings=settings,
    ):
        reservation = await reserve_provider_attempt(
            provider="groq",
            model="test-model",
            provider_task="conversation",
            prompt=prompt,
            max_output_tokens=50,
            settings=settings,
        )
        assert reservation is not None
        await reconcile_provider_attempt(
            reservation,
            usage=TokenUsage(input_tokens=7, output_tokens=None),
            succeeded=True,
            settings=settings,
        )
        await reconcile_provider_attempt(
            reservation,
            usage=TokenUsage(input_tokens=999, output_tokens=999),
            succeeded=True,
            settings=settings,
        )

    snapshot = await governor_snapshot(user_id=user.id, settings=settings)
    assert snapshot["global"] == {
        "requests": 1,
        "input_tokens": 7,
        "output_tokens": 50,
        "missing_usage": 1,
        "suppressions": 0,
        "recoveries": 0,
    }
    async with AsyncSessionLocal() as session:
        stored = await session.get(InferenceReservation, reservation.id)
        assert stored is not None
        assert stored.usage_estimated is True
        assert stored.actual_input_tokens == 7
        assert stored.actual_output_tokens is None
        assert stored.reserved_input_tokens >= len(prompt.encode("utf-8"))
        assert "private prompt" not in repr(stored.__dict__).casefold()


async def test_global_limit_is_atomic_across_users_and_user_counts_remain_private() -> None:
    first = await create_user("atomic-first@example.com")
    second = await create_user("atomic-second@example.com")
    settings = governor_settings(free_tier_daily_provider_requests=1)

    async def attempt(user: User) -> bool:
        try:
            async with governor_operation(
                user_id=user.id,
                purpose="interactive",
                settings=settings,
            ):
                await reserve_provider_attempt(
                    provider="groq",
                    model="atomic",
                    provider_task="conversation",
                    prompt="bounded",
                    max_output_tokens=10,
                    settings=settings,
                )
            return True
        except LLMProviderUnavailable as exc:
            assert exc.failure_type == "capacity_exhausted"
            return False

    results = await asyncio.gather(attempt(first), attempt(second))
    assert sorted(results) == [False, True]

    first_snapshot = await governor_snapshot(user_id=first.id, settings=settings)
    second_snapshot = await governor_snapshot(user_id=second.id, settings=settings)
    assert first_snapshot["global"]["requests"] == 1
    assert second_snapshot["global"]["requests"] == 1
    assert sorted(
        (
            first_snapshot["user"]["requests"],
            second_snapshot["user"]["requests"],
        )
    ) == [0, 1]


async def test_interactive_daily_and_concurrent_admission_are_restart_safe() -> None:
    user = await create_user("parallel-owner@example.com")
    settings = governor_settings(free_tier_user_daily_interactive_turns=20)
    entered = asyncio.Event()
    release = asyncio.Event()

    async def hold_slot() -> None:
        async with governor_operation(
            user_id=user.id,
            purpose="interactive",
            settings=settings,
        ):
            entered.set()
            await release.wait()

    holder = asyncio.create_task(hold_slot())
    await entered.wait()
    with pytest.raises(LLMProviderUnavailable) as concurrent:
        async with governor_operation(
            user_id=user.id,
            purpose="interactive",
            settings=settings,
        ):
            pass
    assert concurrent.value.failure_type == "capacity_exhausted"
    assert 1 <= int(concurrent.value.retry_after_seconds or 0) <= 3600
    release.set()
    await holder

    daily_settings = governor_settings(free_tier_user_daily_interactive_turns=1)
    with pytest.raises(LLMProviderUnavailable) as daily:
        async with governor_operation(
            user_id=user.id,
            purpose="interactive",
            settings=daily_settings,
        ):
            pass
    assert daily.value.failure_type == "capacity_exhausted"


async def test_expired_operations_and_reservations_recover_without_restoring_daily_usage() -> None:
    user = await create_user("recovery-owner@example.com")
    settings = governor_settings()
    now = utc_now()
    window = utc_window_start(now)
    operation_key = uuid.uuid4()
    async with AsyncSessionLocal() as session:
        session.add_all(
            (
                InferenceUsageBucket(
                    window_started_at=window,
                    user_id=None,
                    scope_type="global",
                    scope_key="all",
                    task="all",
                    request_count=1,
                    input_tokens=10,
                    output_tokens=20,
                    missing_usage_count=0,
                    suppression_count=0,
                    recovery_count=0,
                ),
                InferenceUsageBucket(
                    window_started_at=window,
                    user_id=user.id,
                    scope_type="user",
                    scope_key=str(user.id),
                    task="all",
                    request_count=1,
                    input_tokens=10,
                    output_tokens=20,
                    missing_usage_count=0,
                    suppression_count=0,
                    recovery_count=0,
                ),
                InferenceGenerationOperation(
                    operation_key=operation_key,
                    user_id=user.id,
                    window_started_at=window,
                    purpose="interactive",
                    status="active",
                    expires_at=now - timedelta(seconds=1),
                ),
                InferenceReservation(
                    attempt_key=f"{operation_key}:1",
                    operation_key=operation_key,
                    user_id=user.id,
                    window_started_at=window,
                    task="conversation",
                    provider="groq",
                    model="recovery",
                    status="reserved",
                    reserved_input_tokens=10,
                    reserved_output_tokens=20,
                    actual_input_tokens=None,
                    actual_output_tokens=None,
                    usage_estimated=True,
                    expires_at=now - timedelta(seconds=1),
                ),
            )
        )
        await session.commit()

    snapshot = await governor_snapshot(user_id=user.id, settings=settings)
    assert snapshot["global"]["requests"] == 1
    assert snapshot["global"]["input_tokens"] == 10
    assert snapshot["global"]["output_tokens"] == 20
    assert snapshot["global"]["recoveries"] == 2
    async with AsyncSessionLocal() as session:
        operation = await session.get(InferenceGenerationOperation, operation_key)
        reservation = await session.get(
            InferenceReservation,
            (
                await session.scalar(
                    InferenceReservation.__table__.select()
                    .with_only_columns(InferenceReservation.id)
                    .where(InferenceReservation.operation_key == operation_key)
                )
            ),
        )
        assert operation is not None and operation.status == "abandoned"
        assert reservation is not None and reservation.status == "abandoned"


async def test_utc_windows_reset_deterministically() -> None:
    before = datetime(2026, 7, 30, 23, 59, 59, tzinfo=UTC)
    after = before + timedelta(seconds=2)
    assert utc_window_start(before).isoformat() == "2026-07-30T00:00:00+00:00"
    assert utc_reset_at(before).isoformat() == "2026-07-31T00:00:00+00:00"
    assert utc_window_start(after).isoformat() == "2026-07-31T00:00:00+00:00"


async def test_previous_utc_window_does_not_reduce_current_daily_capacity() -> None:
    user = await create_user("daily-reset-owner@example.com")
    settings = governor_settings(free_tier_daily_provider_requests=1)
    async with AsyncSessionLocal() as session:
        session.add(
            InferenceUsageBucket(
                window_started_at=utc_window_start(utc_now()) - timedelta(days=1),
                user_id=None,
                scope_type="global",
                scope_key="all",
                task="all",
                request_count=1,
                input_tokens=10,
                output_tokens=10,
                missing_usage_count=0,
                suppression_count=0,
                recovery_count=0,
            )
        )
        await session.commit()

    async with governor_operation(
        user_id=user.id,
        purpose="interactive",
        settings=settings,
    ):
        reservation = await reserve_provider_attempt(
            provider="groq",
            model="new-window",
            provider_task="conversation",
            prompt="Current UTC window.",
            max_output_tokens=10,
            settings=settings,
        )
    assert reservation is not None
    snapshot = await governor_snapshot(user_id=user.id, settings=settings)
    assert snapshot["global"]["requests"] == 1


async def test_task_reserves_suppress_proactive_before_memory_and_interactive() -> None:
    user = await create_user("priority-owner@example.com")
    settings = governor_settings(
        free_tier_daily_provider_requests=5,
        free_tier_interactive_request_reserve=2,
        free_tier_repair_request_reserve=1,
        free_tier_memory_request_reserve=1,
    )
    window = utc_window_start(utc_now())
    async with AsyncSessionLocal() as session:
        session.add(
            InferenceUsageBucket(
                window_started_at=window,
                user_id=None,
                scope_type="global",
                scope_key="all",
                task="all",
                request_count=1,
                input_tokens=0,
                output_tokens=0,
                missing_usage_count=0,
                suppression_count=0,
                recovery_count=0,
            )
        )
        await session.commit()

    with pytest.raises(LLMProviderUnavailable) as proactive:
        async with governor_operation(
            user_id=user.id,
            purpose="proactive",
            settings=settings,
        ):
            await reserve_provider_attempt(
                provider="groq",
                model="priority",
                provider_task="conversation",
                prompt="proactive",
                max_output_tokens=10,
                settings=settings,
            )
    assert proactive.value.failure_type == "capacity_exhausted"

    async with governor_operation(
        user_id=user.id,
        purpose="memory",
        settings=settings,
    ):
        memory = await reserve_provider_attempt(
            provider="groq",
            model="priority",
            provider_task="memory",
            prompt="memory",
            max_output_tokens=10,
            settings=settings,
        )
    assert memory is not None

    async with governor_operation(
        user_id=user.id,
        purpose="interactive",
        settings=settings,
    ):
        conversation = await reserve_provider_attempt(
            provider="groq",
            model="priority",
            provider_task="conversation",
            prompt="conversation",
            max_output_tokens=10,
            settings=settings,
        )
    assert conversation is not None


async def test_normalized_provider_state_can_tighten_but_never_raise_application_capacity() -> None:
    user = await create_user("provider-state-owner@example.com")
    settings = governor_settings()
    with pytest.raises(LLMProviderUnavailable) as exhausted:
        async with governor_operation(
            user_id=user.id,
            purpose="interactive",
            settings=settings,
        ):
            await reserve_provider_attempt(
                provider="groq",
                model="provider-state",
                provider_task="conversation",
                prompt="bounded",
                max_output_tokens=10,
                quota=ProviderQuotaState(
                    remaining_requests=0,
                    remaining_tokens=0,
                    reset_at=utc_now() + timedelta(seconds=30),
                ),
                settings=settings,
            )
    assert exhausted.value.failure_type == "capacity_exhausted"
    assert 1 <= int(exhausted.value.retry_after_seconds or 0) <= 30

    snapshot = await governor_snapshot(user_id=user.id, settings=settings)
    assert snapshot["global"]["requests"] == 0
    assert snapshot["global"]["suppressions"] == 1


async def test_managed_runtime_retains_provider_exhaustion_across_local_denials() -> None:
    user = await create_user("provider-state-runtime@example.com")
    settings = governor_settings()
    raw = RoutedProvider("retained-quota")
    provider = managed(raw, settings)
    provider.state.quota = ProviderQuotaState(
        remaining_requests=0,
        remaining_tokens=0,
        reset_at=utc_now() + timedelta(minutes=5),
    )

    for _ in range(2):
        with pytest.raises(LLMProviderUnavailable) as exhausted:
            async with governor_operation(
                user_id=user.id,
                purpose="interactive",
                settings=settings,
            ):
                await provider.generate("No external call should begin.")
        assert exhausted.value.failure_type == "capacity_exhausted"

    assert raw.calls == 0
    assert provider.state.quota.remaining_requests == 0
    snapshot = await governor_snapshot(user_id=user.id, settings=settings)
    assert snapshot["global"]["requests"] == 0
    assert snapshot["global"]["suppressions"] == 2


async def test_account_erasure_cascades_private_governor_rows_but_keeps_global_accounting() -> None:
    user = await create_user("governor-erasure@example.com")
    settings = governor_settings()
    async with governor_operation(
        user_id=user.id,
        purpose="interactive",
        settings=settings,
    ):
        await reserve_provider_attempt(
            provider="groq",
            model="erasure",
            provider_task="conversation",
            prompt="private content is never stored here",
            max_output_tokens=10,
            settings=settings,
        )

    async with AsyncSessionLocal() as session:
        stored_user = await session.get(User, user.id)
        assert stored_user is not None
        await session.delete(stored_user)
        await session.commit()
    async with AsyncSessionLocal() as session:
        private_buckets = await session.scalar(
            select(func.count())
            .select_from(InferenceUsageBucket)
            .where(InferenceUsageBucket.user_id == user.id)
        )
        private_reservations = await session.scalar(
            select(func.count())
            .select_from(InferenceReservation)
            .where(InferenceReservation.user_id == user.id)
        )
        global_requests = await session.scalar(
            select(InferenceUsageBucket.request_count).where(
                InferenceUsageBucket.scope_type == "global",
                InferenceUsageBucket.task == "all",
            )
        )
    assert private_buckets == 0
    assert private_reservations == 0
    assert global_requests == 1


class RoutedProvider:
    capabilities = ProviderCapabilities(
        context_window_tokens=8192,
        prompt_variant="full",
        structured_output=True,
        streaming=True,
        quality_repair=True,
        max_output_tokens=20,
        quota_tier="constrained",
    )

    def __init__(self, model: str, *, failures: int = 0) -> None:
        self.name = "groq"
        self.model = model
        self.failures = failures
        self.calls = 0

    async def generate(self, _: str) -> LLMGeneration:
        self.calls += 1
        if self.calls <= self.failures:
            raise LLMProviderUnavailable(failure_type="provider_unavailable")
        return LLMGeneration(
            "A safe routed reply.",
            self.name,
            self.model,
            "stop",
            TokenUsage(3, 4, 7),
        )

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
        generated = await self.generate(prompt)
        yield LLMStreamEvent(
            content=generated.content,
            provider=generated.provider,
            model=generated.model,
            finish_reason="stop",
            usage=generated.usage,
        )

    async def health(self) -> dict[str, str]:
        return {"status": "ok"}


def managed(raw: RoutedProvider, settings: Settings, *, retries: int = 0) -> ManagedLLMProvider:
    return ManagedLLMProvider(
        raw,
        alias=f"groq:{raw.model}",
        capabilities=raw.capabilities,
        task="conversation",
        policy="balanced",
        max_concurrency=1,
        queue_timeout_seconds=1,
        circuit_failure_threshold=3,
        circuit_cooldown_seconds=30,
        max_retries=retries,
        retry_base_seconds=0,
        settings=settings,
    )


async def test_provider_retries_and_fallbacks_each_consume_one_atomic_attempt() -> None:
    retry_user = await create_user("retry-count@example.com")
    settings = governor_settings()
    retried_raw = RoutedProvider("retry", failures=1)
    async with governor_operation(
        user_id=retry_user.id,
        purpose="interactive",
        settings=settings,
    ):
        generation = await managed(retried_raw, settings, retries=1).generate("retry prompt")
    assert generation.content == "A safe routed reply."
    retry_snapshot = await governor_snapshot(user_id=retry_user.id, settings=settings)
    assert retry_snapshot["global"]["requests"] == 2

    fallback_user = await create_user("fallback-count@example.com")
    primary_raw = RoutedProvider("primary", failures=1)
    fallback_raw = RoutedProvider("fallback")
    route = FallbackLLMProvider(
        managed(primary_raw, settings),
        managed(fallback_raw, settings),
    )
    async with governor_operation(
        user_id=fallback_user.id,
        purpose="interactive",
        settings=settings,
    ):
        fallback_generation = await route.generate("fallback prompt")
    assert fallback_generation.model == "fallback"
    fallback_snapshot = await governor_snapshot(user_id=fallback_user.id, settings=settings)
    assert fallback_snapshot["global"]["requests"] == 4
    assert fallback_snapshot["user"]["requests"] == 2


async def test_structured_generation_reserves_schema_input_conservatively() -> None:
    user = await create_user("structured-reserve@example.com")
    settings = governor_settings()
    schema_name = "memory_report"
    schema = {
        "type": "object",
        "properties": {
            "summary": {
                "type": "string",
                "description": "Grounded summary field. " * 30,
            }
        },
    }
    prompt = "Ground this safe structured response."
    async with governor_operation(
        user_id=user.id,
        purpose="interactive",
        settings=settings,
    ):
        await managed(RoutedProvider("structured"), settings).generate_structured(
            prompt,
            schema_name=schema_name,
            schema=schema,
            max_output_tokens=20,
        )

    serialized_schema = json.dumps(
        schema,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    async with AsyncSessionLocal() as session:
        reservation = (
            await session.scalars(
                select(InferenceReservation)
                .where(InferenceReservation.user_id == user.id)
                .order_by(InferenceReservation.created_at.desc())
            )
        ).first()
    assert reservation is not None
    assert reservation.reserved_input_tokens >= len(
        (prompt + schema_name + serialized_schema).encode("utf-8")
    )
