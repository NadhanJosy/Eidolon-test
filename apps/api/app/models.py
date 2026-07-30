from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.db.types import Vector


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    age_gate_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    characters: Mapped[list[Character]] = relationship(back_populates="owner")
    conversations: Mapped[list[Conversation]] = relationship(back_populates="user")


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
    )
    token_hash: Mapped[str] = mapped_column(String(512), index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )


class AuthThrottle(Base):
    __tablename__ = "auth_throttles"
    __table_args__ = (
        CheckConstraint("failed_attempts >= 1", name="ck_auth_throttles_failed_attempts"),
    )

    fingerprint: Mapped[str] = mapped_column(String(64), primary_key=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    blocked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )


class InferenceUsageBucket(TimestampMixin, Base):
    __tablename__ = "inference_usage_buckets"
    __table_args__ = (
        UniqueConstraint(
            "window_started_at",
            "scope_type",
            "scope_key",
            "task",
            name="uq_inference_usage_bucket_scope",
        ),
        CheckConstraint(
            "scope_type IN ('global', 'user')",
            name="ck_inference_usage_buckets_scope",
        ),
        CheckConstraint(
            "(scope_type = 'global' AND user_id IS NULL) "
            "OR (scope_type = 'user' AND user_id IS NOT NULL)",
            name="ck_inference_usage_buckets_owner_scope",
        ),
        CheckConstraint(
            "request_count >= 0 AND input_tokens >= 0 AND output_tokens >= 0 "
            "AND missing_usage_count >= 0 AND suppression_count >= 0 "
            "AND recovery_count >= 0",
            name="ck_inference_usage_buckets_counts",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    window_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    scope_key: Mapped[str] = mapped_column(String(64), nullable=False)
    task: Mapped[str] = mapped_column(String(24), nullable=False)
    request_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    input_tokens: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    output_tokens: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    missing_usage_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    suppression_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    recovery_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)


class InferenceGenerationOperation(TimestampMixin, Base):
    __tablename__ = "inference_generation_operations"
    __table_args__ = (
        CheckConstraint(
            "purpose IN ('interactive', 'memory', 'proactive')",
            name="ck_inference_generation_operations_purpose",
        ),
        CheckConstraint(
            "status IN ('active', 'completed', 'abandoned')",
            name="ck_inference_generation_operations_status",
        ),
    )

    operation_key: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    window_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    purpose: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        default="active",
        index=True,
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class InferenceReservation(TimestampMixin, Base):
    __tablename__ = "inference_reservations"
    __table_args__ = (
        UniqueConstraint("attempt_key", name="uq_inference_reservations_attempt_key"),
        CheckConstraint(
            "status IN ('reserved', 'completed', 'failed', 'abandoned')",
            name="ck_inference_reservations_status",
        ),
        CheckConstraint(
            "reserved_input_tokens >= 0 AND reserved_output_tokens >= 0 "
            "AND (actual_input_tokens IS NULL OR actual_input_tokens >= 0) "
            "AND (actual_output_tokens IS NULL OR actual_output_tokens >= 0)",
            name="ck_inference_reservations_tokens",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    attempt_key: Mapped[str] = mapped_column(String(96), nullable=False)
    operation_key: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        index=True,
        nullable=False,
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    window_started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    task: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        default="reserved",
        index=True,
        nullable=False,
    )
    reserved_input_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reserved_output_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False)
    actual_input_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    actual_output_tokens: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    usage_estimated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Character(TimestampMixin, Base):
    __tablename__ = "characters"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    personality_core: Mapped[str | None] = mapped_column(Text, nullable=True)
    speech_style: Mapped[str | None] = mapped_column(Text, nullable=True)
    soul_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    boundaries_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    explicit_age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    adult_mode_allowed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    content_intensity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    owner: Mapped[User] = relationship(back_populates="characters")
    conversations: Mapped[list[Conversation]] = relationship(back_populates="character")


class Conversation(TimestampMixin, Base):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("characters.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    last_read_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    user: Mapped[User] = relationship(back_populates="conversations")
    character: Mapped[Character] = relationship(back_populates="conversations")
    messages: Mapped[list[Message]] = relationship(back_populates="conversation")


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class MemoryItem(TimestampMixin, Base):
    __tablename__ = "memory_items"
    __table_args__ = (
        CheckConstraint(
            "scope IN ('general', 'adult')",
            name="ck_memory_items_scope",
        ),
        CheckConstraint(
            "retention_tier IN ('transient', 'normal', 'core')",
            name="ck_memory_items_retention_tier",
        ),
        CheckConstraint(
            "lifecycle_state IN ('active', 'superseded', 'forgotten')",
            name="ck_memory_items_lifecycle_state",
        ),
        CheckConstraint(
            "sensitivity IN ('standard', 'sensitive')",
            name="ck_memory_items_sensitivity",
        ),
        CheckConstraint(
            "novelty >= 0 AND novelty <= 1",
            name="ck_memory_items_novelty",
        ),
        CheckConstraint(
            "future_relevance >= 0 AND future_relevance <= 1",
            name="ck_memory_items_future_relevance",
        ),
        CheckConstraint(
            "reinforcement_count >= 1",
            name="ck_memory_items_reinforcement_count",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("characters.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    scope: Mapped[str] = mapped_column(String(16), default="general", index=True, nullable=False)
    claim_key: Mapped[str | None] = mapped_column(String(160), index=True, nullable=True)
    retention_tier: Mapped[str] = mapped_column(
        String(16), default="normal", index=True, nullable=False
    )
    lifecycle_state: Mapped[str] = mapped_column(
        String(16), default="active", index=True, nullable=False
    )
    sensitivity: Mapped[str] = mapped_column(
        String(16), default="standard", index=True, nullable=False
    )
    memory_type: Mapped[str] = mapped_column(String(80), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    importance: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    emotional_weight: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    emotional_context_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, nullable=False
    )
    novelty: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    future_relevance: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    reinforcement_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    embedding: Mapped[Any | None] = mapped_column(Vector(384), nullable=True)
    decay_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    contradiction_group: Mapped[str | None] = mapped_column(String(120), nullable=True)
    last_recalled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_reinforced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_evidence_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    superseded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("memory_items.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    forgotten_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=True,
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)


class MemoryEvidence(Base):
    """Private, owner-exportable evidence and lifecycle history for one memory."""

    __tablename__ = "memory_evidence"
    __table_args__ = (
        CheckConstraint(
            "action IN ('created', 'reinforced', 'merged', 'edited', 'corrected', "
            "'forgotten', 'restored', 'resolved')",
            name="ck_memory_evidence_action",
        ),
        CheckConstraint(
            "actor IN ('system', 'user')",
            name="ck_memory_evidence_actor",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    memory_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("memory_items.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    action: Mapped[str] = mapped_column(String(24), nullable=False)
    actor: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str] = mapped_column(String(120), nullable=False)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True, nullable=False
    )


class MemoryEntity(TimestampMixin, Base):
    __tablename__ = "memory_entities"
    __table_args__ = (
        CheckConstraint(
            "entity_type IN ('date', 'person', 'place', 'project', 'routine', 'topic')",
            name="ck_memory_entities_type",
        ),
        UniqueConstraint(
            "user_id",
            "character_id",
            "entity_type",
            "normalized_name",
            name="uq_memory_entities_owner_character_identity",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("characters.id", ondelete="CASCADE"), index=True, nullable=False
    )
    entity_type: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(160), index=True, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    mention_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class MemoryEntityLink(Base):
    __tablename__ = "memory_entity_links"

    memory_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("memory_items.id", ondelete="CASCADE"), primary_key=True
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("memory_entities.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    relation: Mapped[str] = mapped_column(String(40), default="about", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class EpisodicJournal(TimestampMixin, Base):
    __tablename__ = "episodic_journals"
    __table_args__ = (
        CheckConstraint(
            "scope IN ('general', 'adult')",
            name="ck_episodic_journals_scope",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("characters.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    scope: Mapped[str] = mapped_column(String(16), default="general", index=True, nullable=False)
    journal_type: Mapped[str] = mapped_column(String(80), default="summary", nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    emotional_tags_json: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    unresolved_threads_json: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    callbacks_json: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    importance: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)


class EpisodicJournalSource(Base):
    __tablename__ = "episodic_journal_sources"

    journal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("episodic_journals.id", ondelete="CASCADE"),
        primary_key=True,
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )


class ContinuityThread(TimestampMixin, Base):
    __tablename__ = "continuity_threads"
    __table_args__ = (
        CheckConstraint(
            "thread_kind IN ('follow_up', 'plan', 'promise', 'repair', 'ritual')",
            name="ck_continuity_threads_kind",
        ),
        CheckConstraint(
            "status IN ('open', 'resolved')",
            name="ck_continuity_threads_status",
        ),
        CheckConstraint(
            "salience >= 0 AND salience <= 1",
            name="ck_continuity_threads_salience",
        ),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_continuity_threads_confidence",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("characters.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    thread_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", index=True, nullable=False)
    salience: Mapped[float] = mapped_column(Float, default=0.6, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.8, nullable=False)
    dedupe_key: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    last_referenced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    last_proactive_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)


class RelationshipState(TimestampMixin, Base):
    __tablename__ = "relationship_states"
    __table_args__ = (
        UniqueConstraint("user_id", "character_id", name="uq_relationship_user_character"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("characters.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    trust: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    intimacy: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    warmth: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    tension: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    familiarity: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    attachment: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    emotional_safety: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    reliability: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    reciprocity: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    repair_progress: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    boundary_alignment: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    shared_history_depth: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    mood: Mapped[str] = mapped_column(String(80), default="steady", nullable=False)
    conflict_state: Mapped[str] = mapped_column(String(80), default="clear", nullable=False)
    repair_needed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    emotional_state_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
    )
    tags_json: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    last_interaction_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)


class RelationshipEvent(TimestampMixin, Base):
    """Owner-visible relationship evidence with an exact reversible state effect."""

    __tablename__ = "relationship_events"
    __table_args__ = (
        CheckConstraint(
            "scope IN ('general', 'adult')",
            name="ck_relationship_events_scope",
        ),
        CheckConstraint(
            "event_type IN ("
            "'support', 'vulnerability', 'promise', 'consistency', 'promise_broken', "
            "'conflict', 'apology', 'boundary_set', 'boundary_violation', "
            "'boundary_revoked', 'repair', 'humor', 'ritual', 'milestone', "
            "'absence', 'return', 'reset')",
            name="ck_relationship_events_type",
        ),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_relationship_events_confidence",
        ),
        CheckConstraint(
            "significance >= 0 AND significance <= 1",
            name="ck_relationship_events_significance",
        ),
        UniqueConstraint(
            "user_id",
            "character_id",
            "event_key",
            name="uq_relationship_events_owner_character_key",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("characters.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    memory_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("memory_items.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    journal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("episodic_journals.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    scope: Mapped[str] = mapped_column(String(16), default="general", index=True, nullable=False)
    event_key: Mapped[str] = mapped_column(String(96), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    evidence_quote: Mapped[str | None] = mapped_column(String(600), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    significance: Mapped[float] = mapped_column(Float, nullable=False)
    dimension_deltas_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
    )
    affects_current_state: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        index=True,
        nullable=False,
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)


class ScheduledJob(TimestampMixin, Base):
    __tablename__ = "scheduled_jobs"
    __table_args__ = (UniqueConstraint("dedupe_key", name="uq_scheduled_jobs_dedupe_key"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    character_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("characters.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    job_type: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), index=True, default="pending", nullable=False)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    dedupe_key: Mapped[str | None] = mapped_column(String(180), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=True,
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class ProactiveCandidate(TimestampMixin, Base):
    __tablename__ = "proactive_candidates"
    __table_args__ = (
        CheckConstraint(
            "candidate_type IN ('follow_up', 'check_in', 'reminder', 'callback', "
            "'milestone', 'routine', 'return', 'suggestion', 'queued_thought')",
            name="ck_proactive_candidates_type",
        ),
        CheckConstraint(
            "initiative_kind IN ('companion', 'reminder')",
            name="ck_proactive_candidates_initiative",
        ),
        CheckConstraint(
            "state IN ('candidate', 'scheduled', 'generated', 'delivered', 'opened', "
            "'dismissed', 'replied', 'cancelled', 'failed', 'expired')",
            name="ck_proactive_candidates_state",
        ),
        CheckConstraint(
            "sensitivity IN ('standard', 'sensitive', 'adult', 'private')",
            name="ck_proactive_candidates_sensitivity",
        ),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="ck_proactive_candidates_confidence",
        ),
        CheckConstraint(
            "urgency >= 0 AND urgency <= 1",
            name="ck_proactive_candidates_urgency",
        ),
        CheckConstraint(
            "relevance_score >= 0 AND relevance_score <= 1",
            name="ck_proactive_candidates_relevance",
        ),
        UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_proactive_candidates_owner_idempotency",
        ),
        UniqueConstraint("message_id", name="uq_proactive_candidates_message"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    character_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("characters.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    memory_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("memory_items.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    journal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("episodic_journals.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    continuity_thread_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("continuity_threads.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    relationship_event_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("relationship_events.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    candidate_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    initiative_kind: Mapped[str] = mapped_column(
        String(16),
        default="companion",
        nullable=False,
    )
    source: Mapped[str] = mapped_column(String(80), nullable=False)
    rationale: Mapped[str] = mapped_column(String(240), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    urgency: Mapped[float] = mapped_column(Float, nullable=False)
    relevance_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    sensitivity: Mapped[str] = mapped_column(String(16), default="standard", nullable=False)
    state: Mapped[str] = mapped_column(String(24), default="candidate", index=True, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False)
    scheduled_for: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=True,
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=False,
    )
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notification_preview: Mapped[str] = mapped_column(String(180), nullable=False)
    failure_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    dismissal_feedback: Mapped[str | None] = mapped_column(String(32), nullable=True)
    delivery_constraints_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
    )
    score_factors_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=dict,
        nullable=False,
    )


class ProactiveCandidateEvent(Base):
    __tablename__ = "proactive_candidate_events"
    __table_args__ = (
        CheckConstraint(
            "to_state IN ('candidate', 'scheduled', 'generated', 'delivered', 'opened', "
            "'dismissed', 'replied', 'cancelled', 'failed', 'expired')",
            name="ck_proactive_candidate_events_state",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("proactive_candidates.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    from_state: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_state: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    reason_code: Mapped[str] = mapped_column(String(80), nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        index=True,
        nullable=False,
    )


class DiagnosticEvent(Base):
    __tablename__ = "diagnostic_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    character_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("characters.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    operation: Mapped[str] = mapped_column(String(32), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    safe_message: Mapped[str] = mapped_column(String(240), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        index=True,
        nullable=False,
    )
