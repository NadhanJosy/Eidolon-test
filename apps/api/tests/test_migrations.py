from __future__ import annotations

import asyncio
from pathlib import Path

from alembic.config import Config
from sqlalchemy import text

from alembic import command
from app.db.session import engine


async def test_database_is_at_head_with_level2_columns() -> None:
    async with engine.connect() as connection:
        revision = (
            await connection.execute(text("select version_num from alembic_version"))
        ).scalar_one()
        memory_columns = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "select column_name from information_schema.columns "
                        "where table_name = 'memory_items'"
                    )
                )
            )
        }
        relationship_columns = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "select column_name from information_schema.columns "
                        "where table_name = 'relationship_states'"
                    )
                )
            )
        }
        character_columns = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "select column_name from information_schema.columns "
                        "where table_name = 'characters'"
                    )
                )
            )
        }
        conversation_columns = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "select column_name from information_schema.columns "
                        "where table_name = 'conversations'"
                    )
                )
            )
        }
        journal_table_exists = (
            await connection.execute(
                text("select to_regclass('public.episodic_journals') is not null")
            )
        ).scalar_one()
        auth_throttle_columns = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "select column_name from information_schema.columns "
                        "where table_name = 'auth_throttles'"
                    )
                )
            )
        }
        diagnostic_columns = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "select column_name from information_schema.columns "
                        "where table_name = 'diagnostic_events'"
                    )
                )
            )
        }
        continuity_thread_columns = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "select column_name from information_schema.columns "
                        "where table_name = 'continuity_threads'"
                    )
                )
            )
        }
        memory_evidence_exists = (
            await connection.execute(
                text("select to_regclass('public.memory_evidence') is not null")
            )
        ).scalar_one()
        memory_entities_exists = (
            await connection.execute(
                text("select to_regclass('public.memory_entities') is not null")
            )
        ).scalar_one()
        memory_entity_links_exists = (
            await connection.execute(
                text("select to_regclass('public.memory_entity_links') is not null")
            )
        ).scalar_one()
        relationship_event_columns = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "select column_name from information_schema.columns "
                        "where table_name = 'relationship_events'"
                    )
                )
            )
        }

        proactive_candidate_columns = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "select column_name from information_schema.columns "
                        "where table_name = 'proactive_candidates'"
                    )
                )
            )
        }
        proactive_candidate_events_exists = (
            await connection.execute(
                text("select to_regclass('public.proactive_candidate_events') is not null")
            )
        ).scalar_one()
        scheduled_job_columns = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "select column_name from information_schema.columns "
                        "where table_name = 'scheduled_jobs'"
                    )
                )
            )
        }
        legacy_login_throttle_exists = (
            await connection.execute(
                text("select to_regclass('public.login_throttles') is not null")
            )
        ).scalar_one()
        governor_tables = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "select table_name from information_schema.tables "
                        "where table_schema = 'public' "
                        "and table_name like 'inference_%'"
                    )
                )
            )
        }
        governor_bucket_columns = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "select column_name from information_schema.columns "
                        "where table_name = 'inference_usage_buckets'"
                    )
                )
            )
        }

    assert revision == "0015_free_tier_governor"
    assert governor_tables == {
        "inference_generation_operations",
        "inference_reservations",
        "inference_usage_buckets",
    }
    assert {
        "user_id",
        "window_started_at",
        "scope_type",
        "scope_key",
        "task",
        "request_count",
        "input_tokens",
        "output_tokens",
        "suppression_count",
        "recovery_count",
    }.issubset(governor_bucket_columns)
    assert {
        "importance",
        "pinned",
        "contradiction_group",
        "forgotten_at",
        "scope",
        "claim_key",
        "retention_tier",
        "lifecycle_state",
        "sensitivity",
        "emotional_context_json",
        "novelty",
        "future_relevance",
        "reinforcement_count",
        "last_reinforced_at",
        "last_evidence_at",
        "superseded_by_id",
    }.issubset(memory_columns)
    assert memory_evidence_exists is True
    assert memory_entities_exists is True
    assert memory_entity_links_exists is True
    assert {
        "user_id",
        "character_id",
        "source_message_id",
        "memory_id",
        "journal_id",
        "scope",
        "event_key",
        "event_type",
        "summary",
        "confidence",
        "significance",
        "dimension_deltas_json",
        "affects_current_state",
        "occurred_at",
    }.issubset(relationship_event_columns)
    assert {
        "candidate_type",
        "confidence",
        "delivery_constraints_json",
        "expires_at",
        "idempotency_key",
        "message_id",
        "notification_preview",
        "relevance_score",
        "score_factors_json",
        "state",
        "urgency",
    }.issubset(proactive_candidate_columns)
    assert proactive_candidate_events_exists is True
    assert {"cancelled_at", "dedupe_key", "expires_at"}.issubset(scheduled_job_columns)
    assert {
        "mood",
        "conflict_state",
        "repair_needed",
        "tags_json",
        "emotional_state_json",
        "emotional_safety",
        "reliability",
        "reciprocity",
        "repair_progress",
        "boundary_alignment",
        "shared_history_depth",
    }.issubset(relationship_columns)
    assert "soul_json" in character_columns
    assert {"metadata_json", "last_read_at"}.issubset(conversation_columns)
    assert journal_table_exists is True
    assert auth_throttle_columns == {
        "fingerprint",
        "failed_attempts",
        "window_started_at",
        "blocked_until",
        "last_attempt_at",
    }
    assert diagnostic_columns == {
        "id",
        "user_id",
        "character_id",
        "conversation_id",
        "source",
        "operation",
        "code",
        "provider",
        "safe_message",
        "created_at",
    }
    assert {
        "id",
        "user_id",
        "character_id",
        "conversation_id",
        "source_message_id",
        "thread_kind",
        "content",
        "status",
        "salience",
        "confidence",
        "dedupe_key",
        "last_referenced_at",
        "last_proactive_at",
        "resolved_at",
        "metadata_json",
        "created_at",
        "updated_at",
    } == continuity_thread_columns
    assert legacy_login_throttle_exists is False


async def test_free_tier_governor_migration_downgrades_and_reupgrades() -> None:
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    await engine.dispose()
    try:
        await asyncio.to_thread(command.downgrade, config, "0014_proactive_presence")
        async with engine.connect() as connection:
            revision = (
                await connection.execute(text("select version_num from alembic_version"))
            ).scalar_one()
            reservations_exist = (
                await connection.execute(
                    text("select to_regclass('public.inference_reservations') is not null")
                )
            ).scalar_one()
        assert revision == "0014_proactive_presence"
        assert reservations_exist is False
    finally:
        await engine.dispose()
        await asyncio.to_thread(command.upgrade, config, "head")

    async with engine.connect() as connection:
        revision = (
            await connection.execute(text("select version_num from alembic_version"))
        ).scalar_one()
        reservations_exist = (
            await connection.execute(
                text("select to_regclass('public.inference_reservations') is not null")
            )
        ).scalar_one()
    assert revision == "0015_free_tier_governor"
    assert reservations_exist is True
