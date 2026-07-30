from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from math import ceil
from typing import Literal

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db.session import AsyncSessionLocal
from app.llm.base import LLMProviderUnavailable, ProviderQuotaState, TokenUsage
from app.models import (
    InferenceGenerationOperation,
    InferenceReservation,
    InferenceUsageBucket,
    utc_now,
)

logger = logging.getLogger(__name__)

GovernorPurpose = Literal["interactive", "memory", "proactive"]
GovernorTask = Literal["conversation", "repair", "memory", "proactive"]
GOVERNOR_ADVISORY_LOCK_KEY = 0x4549444F4C4F5645
GLOBAL_SCOPE_KEY = "all"
ALL_TASKS = "all"


@dataclass
class GovernorContext:
    operation_key: uuid.UUID
    user_id: uuid.UUID | None
    purpose: GovernorPurpose
    attempt_number: int = 0

    def next_attempt_key(self) -> str:
        self.attempt_number += 1
        return f"{self.operation_key}:{self.attempt_number}"


@dataclass(frozen=True)
class GovernorReservation:
    id: uuid.UUID
    task: GovernorTask


@dataclass(frozen=True)
class CapacityDecision:
    allowed: bool
    retry_after_seconds: int


_governor_context: ContextVar[GovernorContext | None] = ContextVar(
    "eidolon_inference_governor_context",
    default=None,
)


@asynccontextmanager
async def governor_operation(
    *,
    user_id: uuid.UUID,
    purpose: GovernorPurpose,
    settings: Settings | None = None,
    bind_context: bool = True,
) -> AsyncIterator[GovernorContext]:
    runtime_settings = settings or get_settings()
    context = GovernorContext(
        operation_key=uuid.uuid4(),
        user_id=user_id,
        purpose=purpose,
    )
    context_token: Token[GovernorContext | None] | None = None
    operation_started = False
    try:
        if purpose == "interactive" and runtime_settings.free_tier_governor_mode != "disabled":
            operation_started = await _begin_interactive_operation(
                context,
                settings=runtime_settings,
            )
        if bind_context:
            context_token = _governor_context.set(context)
        yield context
    finally:
        if context_token is not None:
            _governor_context.reset(context_token)
        if operation_started:
            await _complete_interactive_operation(
                context.operation_key,
                settings=runtime_settings,
            )


@contextmanager
def bound_governor_context(context: GovernorContext) -> Iterator[None]:
    """Bind an operation only for one await in a streaming response task."""
    context_token = _governor_context.set(context)
    try:
        yield
    finally:
        _governor_context.reset(context_token)


async def reserve_provider_attempt(
    *,
    provider: str,
    model: str,
    provider_task: str,
    prompt: str,
    max_output_tokens: int,
    additional_input_bytes: int = 0,
    quota: ProviderQuotaState | None = None,
    settings: Settings | None = None,
) -> GovernorReservation | None:
    runtime_settings = settings or get_settings()
    if runtime_settings.free_tier_governor_mode == "disabled":
        return None
    context = _governor_context.get()
    if context is None:
        context = GovernorContext(
            operation_key=uuid.uuid4(),
            user_id=None,
            purpose=_default_purpose(provider_task),
        )
    task = _governor_task(context, provider_task)
    attempt_key = context.next_attempt_key()
    reserved_input = _estimated_input_tokens(
        prompt,
        additional_input_bytes=additional_input_bytes,
    )
    reserved_output = max(1, min(max_output_tokens, 1_000_000))
    now = utc_now()
    try:
        async with AsyncSessionLocal() as session:
            await _lock_governor(session)
            await _recover_and_compact(session, settings=runtime_settings, now=now)
            operation = await session.get(
                InferenceGenerationOperation,
                context.operation_key,
            )
            if operation is not None and operation.status == "active":
                operation.expires_at = now + timedelta(
                    seconds=runtime_settings.free_tier_reservation_ttl_seconds
                )
            buckets = await _usage_buckets(
                session,
                window_started_at=utc_window_start(now),
                user_id=context.user_id,
                task=task,
            )
            decision = _capacity_decision(
                settings=runtime_settings,
                task=task,
                global_bucket=buckets[("global", GLOBAL_SCOPE_KEY, ALL_TASKS)],
                add_requests=1,
                add_input_tokens=reserved_input,
                add_output_tokens=reserved_output,
                quota=quota or ProviderQuotaState(),
                now=now,
            )
            if not decision.allowed:
                _increment_suppressions(buckets)
                await session.commit()
                if runtime_settings.free_tier_governor_mode == "enforced":
                    raise _capacity_error(decision.retry_after_seconds)

            reservation = InferenceReservation(
                attempt_key=attempt_key,
                operation_key=context.operation_key,
                user_id=context.user_id,
                window_started_at=utc_window_start(now),
                task=task,
                provider=_safe_label(provider, 32),
                model=_safe_label(model, 200),
                status="reserved",
                reserved_input_tokens=reserved_input,
                reserved_output_tokens=reserved_output,
                actual_input_tokens=None,
                actual_output_tokens=None,
                usage_estimated=True,
                expires_at=now
                + timedelta(seconds=runtime_settings.free_tier_reservation_ttl_seconds),
            )
            session.add(reservation)
            _apply_usage_delta(
                buckets,
                requests=1,
                input_tokens=reserved_input,
                output_tokens=reserved_output,
            )
            await session.commit()
            return GovernorReservation(id=reservation.id, task=task)
    except LLMProviderUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001 - enforcement must fail closed without details
        logger.warning("Inference governor reservation failed.")
        if runtime_settings.free_tier_governor_mode == "enforced":
            raise _capacity_error(seconds_until_utc_reset(now)) from exc
        return None


async def reconcile_provider_attempt(
    reservation: GovernorReservation | None,
    *,
    usage: TokenUsage,
    succeeded: bool,
    settings: Settings | None = None,
) -> None:
    if reservation is None:
        return
    del settings
    now = utc_now()
    try:
        async with AsyncSessionLocal() as session:
            await _lock_governor(session)
            stored = await session.get(InferenceReservation, reservation.id)
            if stored is None or stored.status != "reserved":
                return
            buckets = await _usage_buckets(
                session,
                window_started_at=stored.window_started_at,
                user_id=stored.user_id,
                task=_validated_task(stored.task),
            )
            actual_input = _normalized_usage(usage.input_tokens)
            actual_output = _normalized_usage(usage.output_tokens)
            accounted_input = (
                actual_input if actual_input is not None else stored.reserved_input_tokens
            )
            accounted_output = (
                actual_output if actual_output is not None else stored.reserved_output_tokens
            )
            _apply_usage_delta(
                buckets,
                input_tokens=accounted_input - stored.reserved_input_tokens,
                output_tokens=accounted_output - stored.reserved_output_tokens,
                missing_usage=1 if actual_input is None or actual_output is None else 0,
            )
            stored.actual_input_tokens = actual_input
            stored.actual_output_tokens = actual_output
            stored.usage_estimated = actual_input is None or actual_output is None
            stored.status = "completed" if succeeded else "failed"
            stored.completed_at = now
            await session.commit()
    except Exception:  # noqa: BLE001 - a reserved estimate remains a conservative charge
        logger.warning("Inference governor reconciliation failed; reservation retained.")


async def optional_task_allowed(
    task: Literal["repair", "memory", "proactive"],
    *,
    settings: Settings | None = None,
) -> bool:
    runtime_settings = settings or get_settings()
    if runtime_settings.free_tier_governor_mode == "disabled":
        return True
    context = _governor_context.get()
    now = utc_now()
    user_id = context.user_id if context is not None else None
    try:
        async with AsyncSessionLocal() as session:
            await _lock_governor(session)
            await _recover_and_compact(session, settings=runtime_settings, now=now)
            buckets = await _usage_buckets(
                session,
                window_started_at=utc_window_start(now),
                user_id=user_id,
                task=task,
            )
            decision = _capacity_decision(
                settings=runtime_settings,
                task=task,
                global_bucket=buckets[("global", GLOBAL_SCOPE_KEY, ALL_TASKS)],
                add_requests=1,
                add_input_tokens=1,
                add_output_tokens=1,
                quota=ProviderQuotaState(),
                now=now,
            )
            if decision.allowed:
                await session.commit()
                return True
            _increment_suppressions(buckets)
            await session.commit()
            return runtime_settings.free_tier_governor_mode != "enforced"
    except Exception:  # noqa: BLE001 - optional work fails closed only under enforcement
        logger.warning("Inference governor optional-task check failed.")
        return runtime_settings.free_tier_governor_mode != "enforced"


async def governor_snapshot(
    *,
    user_id: uuid.UUID,
    settings: Settings | None = None,
) -> dict[str, object]:
    runtime_settings = settings or get_settings()
    now = utc_now()
    window_started_at = utc_window_start(now)
    if runtime_settings.free_tier_governor_mode == "disabled":
        return _empty_snapshot(runtime_settings, now=now)
    async with AsyncSessionLocal() as session:
        await _lock_governor(session)
        await _recover_and_compact(session, settings=runtime_settings, now=now)
        rows = (
            await session.scalars(
                select(InferenceUsageBucket).where(
                    InferenceUsageBucket.window_started_at == window_started_at,
                    (
                        (InferenceUsageBucket.scope_type == "global")
                        | (
                            (InferenceUsageBucket.scope_type == "user")
                            & (InferenceUsageBucket.user_id == user_id)
                            & (InferenceUsageBucket.scope_key == str(user_id))
                        )
                    ),
                )
            )
        ).all()
        await session.commit()
    indexed = {(row.scope_type, row.scope_key, row.task): row for row in rows}
    global_all = indexed.get(("global", GLOBAL_SCOPE_KEY, ALL_TASKS))
    user_all = indexed.get(("user", str(user_id), ALL_TASKS))
    global_counts = _bucket_counts(global_all)
    return {
        "mode": runtime_settings.free_tier_governor_mode,
        "posture": _capacity_posture(runtime_settings, global_counts),
        "window_started_at": window_started_at.isoformat(),
        "resets_at": utc_reset_at(now).isoformat(),
        "global": global_counts,
        "user": _bucket_counts(user_all),
        "tasks": {
            task: _bucket_counts(indexed.get(("global", GLOBAL_SCOPE_KEY, task)))
            for task in ("conversation", "repair", "memory", "proactive")
        },
    }


def current_governor_context() -> GovernorContext | None:
    return _governor_context.get()


def utc_window_start(now: datetime) -> datetime:
    normalized = now.astimezone(UTC)
    return datetime.combine(normalized.date(), time.min, tzinfo=UTC)


def utc_reset_at(now: datetime) -> datetime:
    return utc_window_start(now) + timedelta(days=1)


def seconds_until_utc_reset(now: datetime) -> int:
    return max(1, ceil((utc_reset_at(now) - now.astimezone(UTC)).total_seconds()))


async def _begin_interactive_operation(
    context: GovernorContext,
    *,
    settings: Settings,
) -> bool:
    now = utc_now()
    try:
        async with AsyncSessionLocal() as session:
            await _lock_governor(session)
            await _recover_and_compact(session, settings=settings, now=now)
            window_started_at = utc_window_start(now)
            active_count = await session.scalar(
                select(func.count())
                .select_from(InferenceGenerationOperation)
                .where(
                    InferenceGenerationOperation.user_id == context.user_id,
                    InferenceGenerationOperation.status == "active",
                    InferenceGenerationOperation.expires_at > now,
                )
            )
            turn_count = await session.scalar(
                select(func.count())
                .select_from(InferenceGenerationOperation)
                .where(
                    InferenceGenerationOperation.user_id == context.user_id,
                    InferenceGenerationOperation.window_started_at == window_started_at,
                    InferenceGenerationOperation.purpose == "interactive",
                )
            )
            concurrent_exhausted = (
                int(active_count or 0) >= settings.free_tier_user_concurrent_generations
            )
            daily_exhausted = (
                settings.free_tier_user_daily_interactive_turns > 0
                and int(turn_count or 0) >= settings.free_tier_user_daily_interactive_turns
            )
            if concurrent_exhausted or daily_exhausted:
                buckets = await _usage_buckets(
                    session,
                    window_started_at=window_started_at,
                    user_id=context.user_id,
                    task="conversation",
                )
                _increment_suppressions(buckets)
                await session.commit()
                if settings.free_tier_governor_mode == "enforced":
                    retry_after = (
                        await _operation_retry_after(session, context.user_id, now)
                        if concurrent_exhausted and not daily_exhausted
                        else seconds_until_utc_reset(now)
                    )
                    raise _capacity_error(retry_after)
            session.add(
                InferenceGenerationOperation(
                    operation_key=context.operation_key,
                    user_id=context.user_id,
                    window_started_at=window_started_at,
                    purpose="interactive",
                    status="active",
                    expires_at=now + timedelta(seconds=settings.free_tier_reservation_ttl_seconds),
                )
            )
            await session.commit()
            return True
    except LLMProviderUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001 - enforcement must fail closed
        logger.warning("Inference governor operation admission failed.")
        if settings.free_tier_governor_mode == "enforced":
            raise _capacity_error(seconds_until_utc_reset(now)) from exc
        return False


async def _complete_interactive_operation(
    operation_key: uuid.UUID,
    *,
    settings: Settings,
) -> None:
    try:
        async with AsyncSessionLocal() as session:
            await _lock_governor(session)
            operation = await session.get(InferenceGenerationOperation, operation_key)
            if operation is not None and operation.status == "active":
                operation.status = "completed"
                operation.completed_at = utc_now()
            await session.commit()
    except Exception:  # noqa: BLE001 - expiry recovery safely releases a crashed lease
        logger.warning("Inference governor operation release failed; lease will expire.")


async def _operation_retry_after(
    session: AsyncSession,
    user_id: uuid.UUID | None,
    now: datetime,
) -> int:
    if user_id is None:
        return 1
    earliest = await session.scalar(
        select(func.min(InferenceGenerationOperation.expires_at)).where(
            InferenceGenerationOperation.user_id == user_id,
            InferenceGenerationOperation.status == "active",
            InferenceGenerationOperation.expires_at > now,
        )
    )
    if earliest is None:
        return 1
    return max(1, min(3600, ceil((earliest - now).total_seconds())))


async def _recover_and_compact(
    session: AsyncSession,
    *,
    settings: Settings,
    now: datetime,
) -> None:
    window_started_at = utc_window_start(now)
    expired_operations = (
        await session.scalars(
            select(InferenceGenerationOperation).where(
                InferenceGenerationOperation.status == "active",
                InferenceGenerationOperation.expires_at <= now,
            )
        )
    ).all()
    expired_reservations = (
        await session.scalars(
            select(InferenceReservation).where(
                InferenceReservation.status == "reserved",
                InferenceReservation.expires_at <= now,
            )
        )
    ).all()
    recovery_by_user: dict[uuid.UUID | None, int] = {}
    for operation in expired_operations:
        operation.status = "abandoned"
        operation.completed_at = now
        recovery_by_user[operation.user_id] = recovery_by_user.get(operation.user_id, 0) + 1
    for reservation in expired_reservations:
        reservation.status = "abandoned"
        reservation.completed_at = now
        recovery_by_user[reservation.user_id] = recovery_by_user.get(reservation.user_id, 0) + 1
    for user_id, count in recovery_by_user.items():
        buckets = await _usage_buckets(
            session,
            window_started_at=window_started_at,
            user_id=user_id,
            task="conversation",
        )
        buckets[("global", GLOBAL_SCOPE_KEY, ALL_TASKS)].recovery_count += count
        if user_id is not None:
            buckets[("user", str(user_id), ALL_TASKS)].recovery_count += count

    cutoff = window_started_at - timedelta(days=settings.free_tier_usage_retention_days)
    await session.execute(
        delete(InferenceReservation).where(InferenceReservation.window_started_at < cutoff)
    )
    await session.execute(
        delete(InferenceGenerationOperation).where(
            InferenceGenerationOperation.window_started_at < cutoff
        )
    )
    await session.execute(
        delete(InferenceUsageBucket).where(InferenceUsageBucket.window_started_at < cutoff)
    )


async def _usage_buckets(
    session: AsyncSession,
    *,
    window_started_at: datetime,
    user_id: uuid.UUID | None,
    task: GovernorTask,
) -> dict[tuple[str, str, str], InferenceUsageBucket]:
    keys = [
        ("global", GLOBAL_SCOPE_KEY, ALL_TASKS),
        ("global", GLOBAL_SCOPE_KEY, task),
    ]
    if user_id is not None:
        keys.extend(
            (
                ("user", str(user_id), ALL_TASKS),
                ("user", str(user_id), task),
            )
        )
    buckets: dict[tuple[str, str, str], InferenceUsageBucket] = {}
    for scope_type, scope_key, bucket_task in keys:
        bucket = (
            await session.execute(
                select(InferenceUsageBucket).where(
                    InferenceUsageBucket.window_started_at == window_started_at,
                    InferenceUsageBucket.scope_type == scope_type,
                    InferenceUsageBucket.scope_key == scope_key,
                    InferenceUsageBucket.task == bucket_task,
                )
            )
        ).scalar_one_or_none()
        if bucket is None:
            bucket = InferenceUsageBucket(
                window_started_at=window_started_at,
                user_id=user_id if scope_type == "user" else None,
                scope_type=scope_type,
                scope_key=scope_key,
                task=bucket_task,
                request_count=0,
                input_tokens=0,
                output_tokens=0,
                missing_usage_count=0,
                suppression_count=0,
                recovery_count=0,
            )
            session.add(bucket)
            await session.flush()
        buckets[(scope_type, scope_key, bucket_task)] = bucket
    return buckets


def _capacity_decision(
    *,
    settings: Settings,
    task: GovernorTask,
    global_bucket: InferenceUsageBucket,
    add_requests: int,
    add_input_tokens: int,
    add_output_tokens: int,
    quota: ProviderQuotaState,
    now: datetime,
) -> CapacityDecision:
    protected_requests, protected_input, protected_output = _protected_capacity(settings, task)
    request_limit = settings.free_tier_daily_provider_requests
    input_limit = settings.free_tier_daily_input_tokens
    output_limit = settings.free_tier_daily_output_tokens
    exhausted = (
        _would_exceed(
            global_bucket.request_count,
            add_requests,
            request_limit,
            protected_requests,
        )
        or _would_exceed(
            global_bucket.input_tokens,
            add_input_tokens,
            input_limit,
            protected_input,
        )
        or _would_exceed(
            global_bucket.output_tokens,
            add_output_tokens,
            output_limit,
            protected_output,
        )
    )
    provider_window_active = quota.reset_at is None or quota.reset_at > now
    provider_constrained = provider_window_active and (
        (quota.remaining_requests is not None and quota.remaining_requests < add_requests)
        or (
            quota.remaining_tokens is not None
            and quota.remaining_tokens < add_input_tokens + add_output_tokens
        )
    )
    retry_after = seconds_until_utc_reset(now)
    if provider_constrained:
        if quota.retry_after_seconds is not None:
            retry_after = max(1, min(retry_after, ceil(quota.retry_after_seconds)))
        elif quota.reset_at is not None:
            retry_after = max(
                1,
                min(retry_after, ceil((quota.reset_at - now).total_seconds())),
            )
    return CapacityDecision(
        allowed=not exhausted and not provider_constrained,
        retry_after_seconds=retry_after,
    )


def _protected_capacity(settings: Settings, task: GovernorTask) -> tuple[int, int, int]:
    levels = {
        "conversation": 0,
        "repair": 1,
        "memory": 2,
        "proactive": 3,
    }[task]
    request_reserves = (
        settings.free_tier_interactive_request_reserve,
        settings.free_tier_repair_request_reserve,
        settings.free_tier_memory_request_reserve,
    )
    input_reserves = (
        settings.free_tier_interactive_input_token_reserve,
        settings.free_tier_repair_input_token_reserve,
        settings.free_tier_memory_input_token_reserve,
    )
    output_reserves = (
        settings.free_tier_interactive_output_token_reserve,
        settings.free_tier_repair_output_token_reserve,
        settings.free_tier_memory_output_token_reserve,
    )
    return (
        sum(request_reserves[:levels]),
        sum(input_reserves[:levels]),
        sum(output_reserves[:levels]),
    )


def _would_exceed(current: int, addition: int, limit: int, protected: int) -> bool:
    if limit <= 0:
        return False
    return current + addition > max(0, limit - protected)


def _apply_usage_delta(
    buckets: dict[tuple[str, str, str], InferenceUsageBucket],
    *,
    requests: int = 0,
    input_tokens: int = 0,
    output_tokens: int = 0,
    missing_usage: int = 0,
) -> None:
    for bucket in buckets.values():
        bucket.request_count = max(0, bucket.request_count + requests)
        bucket.input_tokens = max(0, bucket.input_tokens + input_tokens)
        bucket.output_tokens = max(0, bucket.output_tokens + output_tokens)
        bucket.missing_usage_count = max(0, bucket.missing_usage_count + missing_usage)


def _increment_suppressions(
    buckets: dict[tuple[str, str, str], InferenceUsageBucket],
) -> None:
    for bucket in buckets.values():
        bucket.suppression_count += 1


def _capacity_error(retry_after_seconds: int) -> LLMProviderUnavailable:
    return LLMProviderUnavailable(
        failure_type="capacity_exhausted",
        retryable=True,
        status_code=429,
        retry_after_seconds=float(max(1, min(retry_after_seconds, 86_400))),
    )


def _default_purpose(provider_task: str) -> GovernorPurpose:
    return "memory" if provider_task == "memory" else "interactive"


def _governor_task(context: GovernorContext, provider_task: str) -> GovernorTask:
    if context.purpose == "proactive":
        return "proactive"
    if context.purpose == "memory":
        return "memory"
    if provider_task == "repair":
        return "repair"
    return "conversation"


def _validated_task(value: str) -> GovernorTask:
    if value in {"conversation", "repair", "memory", "proactive"}:
        return value  # type: ignore[return-value]
    return "conversation"


def _estimated_input_tokens(
    prompt: str,
    *,
    additional_input_bytes: int = 0,
) -> int:
    # A UTF-8 byte is a deliberately conservative upper bound for provider
    # tokenization, with a small allowance for request framing that is not
    # represented in the assembled prompt string.
    return max(
        1,
        min(
            2_000_000_000,
            len(prompt.encode("utf-8")) + max(0, additional_input_bytes) + 64,
        ),
    )


def _normalized_usage(value: int | None) -> int | None:
    if value is None:
        return None
    return max(0, min(value, 2_000_000_000))


def _safe_label(value: str, limit: int) -> str:
    normalized = " ".join(value.strip().split())
    return (normalized or "unknown")[:limit]


async def _lock_governor(session: AsyncSession) -> None:
    await session.execute(
        text("SELECT pg_advisory_xact_lock(:lock_key)"),
        {"lock_key": GOVERNOR_ADVISORY_LOCK_KEY},
    )


def _bucket_counts(bucket: InferenceUsageBucket | None) -> dict[str, int]:
    if bucket is None:
        return {
            "requests": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "missing_usage": 0,
            "suppressions": 0,
            "recoveries": 0,
        }
    return {
        "requests": int(bucket.request_count),
        "input_tokens": int(bucket.input_tokens),
        "output_tokens": int(bucket.output_tokens),
        "missing_usage": int(bucket.missing_usage_count),
        "suppressions": int(bucket.suppression_count),
        "recoveries": int(bucket.recovery_count),
    }


def _capacity_posture(settings: Settings, counts: dict[str, int]) -> str:
    remaining = (
        _remaining_fraction(
            counts["requests"],
            settings.free_tier_daily_provider_requests,
        ),
        _remaining_fraction(
            counts["input_tokens"],
            settings.free_tier_daily_input_tokens,
        ),
        _remaining_fraction(
            counts["output_tokens"],
            settings.free_tier_daily_output_tokens,
        ),
    )
    finite = [value for value in remaining if value is not None]
    if finite and min(finite) <= 0:
        return "exhausted"
    if finite and min(finite) <= 0.2:
        return "constrained"
    return "healthy"


def _remaining_fraction(used: int, limit: int) -> float | None:
    if limit <= 0:
        return None
    return (limit - used) / limit


def _empty_snapshot(settings: Settings, *, now: datetime) -> dict[str, object]:
    empty = _bucket_counts(None)
    return {
        "mode": settings.free_tier_governor_mode,
        "posture": "healthy",
        "window_started_at": utc_window_start(now).isoformat(),
        "resets_at": utc_reset_at(now).isoformat(),
        "global": empty,
        "user": dict(empty),
        "tasks": {task: dict(empty) for task in ("conversation", "repair", "memory", "proactive")},
    }
