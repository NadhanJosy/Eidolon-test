"""Add persistent free-tier inference accounting.

Revision ID: 0015_free_tier_governor
Revises: 0014_proactive_presence
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0015_free_tier_governor"
down_revision = "0014_proactive_presence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inference_usage_buckets",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("scope_type", sa.String(16), nullable=False),
        sa.Column("scope_key", sa.String(64), nullable=False),
        sa.Column("task", sa.String(24), nullable=False),
        sa.Column("request_count", sa.BigInteger(), nullable=False),
        sa.Column("input_tokens", sa.BigInteger(), nullable=False),
        sa.Column("output_tokens", sa.BigInteger(), nullable=False),
        sa.Column("missing_usage_count", sa.BigInteger(), nullable=False),
        sa.Column("suppression_count", sa.BigInteger(), nullable=False),
        sa.Column("recovery_count", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "request_count >= 0 AND input_tokens >= 0 AND output_tokens >= 0 "
            "AND missing_usage_count >= 0 AND suppression_count >= 0 "
            "AND recovery_count >= 0",
            name="ck_inference_usage_buckets_counts",
        ),
        sa.CheckConstraint(
            "scope_type IN ('global', 'user')",
            name="ck_inference_usage_buckets_scope",
        ),
        sa.CheckConstraint(
            "(scope_type = 'global' AND user_id IS NULL) "
            "OR (scope_type = 'user' AND user_id IS NOT NULL)",
            name="ck_inference_usage_buckets_owner_scope",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.UniqueConstraint(
            "window_started_at",
            "scope_type",
            "scope_key",
            "task",
            name="uq_inference_usage_bucket_scope",
        ),
    )
    op.create_index(
        "ix_inference_usage_buckets_window_started_at",
        "inference_usage_buckets",
        ["window_started_at"],
        unique=False,
    )
    op.create_index(
        "ix_inference_usage_buckets_user_id",
        "inference_usage_buckets",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "inference_generation_operations",
        sa.Column("operation_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("purpose", sa.String(24), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "purpose IN ('interactive', 'memory', 'proactive')",
            name="ck_inference_generation_operations_purpose",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'completed', 'abandoned')",
            name="ck_inference_generation_operations_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("operation_key"),
    )
    for column in ("expires_at", "purpose", "status", "user_id", "window_started_at"):
        op.create_index(
            f"ix_inference_generation_operations_{column}",
            "inference_generation_operations",
            [column],
            unique=False,
        )

    op.create_table(
        "inference_reservations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("attempt_key", sa.String(96), nullable=False),
        sa.Column("operation_key", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("task", sa.String(24), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("model", sa.String(200), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("reserved_input_tokens", sa.BigInteger(), nullable=False),
        sa.Column("reserved_output_tokens", sa.BigInteger(), nullable=False),
        sa.Column("actual_input_tokens", sa.BigInteger(), nullable=True),
        sa.Column("actual_output_tokens", sa.BigInteger(), nullable=True),
        sa.Column("usage_estimated", sa.Boolean(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('reserved', 'completed', 'failed', 'abandoned')",
            name="ck_inference_reservations_status",
        ),
        sa.CheckConstraint(
            "reserved_input_tokens >= 0 AND reserved_output_tokens >= 0 "
            "AND (actual_input_tokens IS NULL OR actual_input_tokens >= 0) "
            "AND (actual_output_tokens IS NULL OR actual_output_tokens >= 0)",
            name="ck_inference_reservations_tokens",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "attempt_key",
            name="uq_inference_reservations_attempt_key",
        ),
    )
    for column in (
        "expires_at",
        "operation_key",
        "status",
        "task",
        "user_id",
        "window_started_at",
    ):
        op.create_index(
            f"ix_inference_reservations_{column}",
            "inference_reservations",
            [column],
            unique=False,
        )


def downgrade() -> None:
    for column in (
        "window_started_at",
        "user_id",
        "task",
        "status",
        "operation_key",
        "expires_at",
    ):
        op.drop_index(
            f"ix_inference_reservations_{column}",
            table_name="inference_reservations",
        )
    op.drop_table("inference_reservations")
    for column in ("window_started_at", "user_id", "status", "purpose", "expires_at"):
        op.drop_index(
            f"ix_inference_generation_operations_{column}",
            table_name="inference_generation_operations",
        )
    op.drop_table("inference_generation_operations")
    op.drop_index(
        "ix_inference_usage_buckets_user_id",
        table_name="inference_usage_buckets",
    )
    op.drop_index(
        "ix_inference_usage_buckets_window_started_at",
        table_name="inference_usage_buckets",
    )
    op.drop_table("inference_usage_buckets")
