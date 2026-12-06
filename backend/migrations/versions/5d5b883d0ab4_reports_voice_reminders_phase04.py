"""add private report metadata, speech usage, and reminder customer context

Revision ID: 5d5b883d0ab4
Revises: 2b809d31f0aa
Create Date: 2026-12-02
"""

from alembic import op
import sqlalchemy as sa


revision = "5d5b883d0ab4"
down_revision = "2b809d31f0aa"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("reminders", recreate="auto") as batch:
        batch.add_column(sa.Column("customer_id", sa.String(length=36), nullable=True))
        batch.create_index("ix_reminders_customer_id", ["customer_id"])
        batch.create_foreign_key("fk_reminders_customer_id_customers", "customers",
                                 ["customer_id"], ["id"], ondelete="SET NULL")
    op.create_table(
        "report_artifacts",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("report_type", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=220), nullable=False),
        sa.Column("date_from", sa.Date(), nullable=True),
        sa.Column("date_to", sa.Date(), nullable=True),
        sa.Column("file_format", sa.String(length=12), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("storage_reference", sa.String(length=240), nullable=False, unique=True),
        sa.Column("authorized_scope", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_report_artifacts_organization_id", "report_artifacts", ["organization_id"])
    op.create_index("ix_report_artifacts_owner_id", "report_artifacts", ["owner_id"])
    op.create_index("ix_report_artifacts_report_type", "report_artifacts", ["report_type"])
    op.create_index("ix_report_artifacts_created_at", "report_artifacts", ["created_at"])
    op.create_table(
        "voice_usage_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=True),
        sa.Column("audio_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("file_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_voice_usage_events_organization_id", "voice_usage_events", ["organization_id"])
    op.create_index("ix_voice_usage_events_user_id", "voice_usage_events", ["user_id"])
    op.create_index("ix_voice_usage_events_created_at", "voice_usage_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_voice_usage_events_created_at", table_name="voice_usage_events")
    op.drop_index("ix_voice_usage_events_user_id", table_name="voice_usage_events")
    op.drop_index("ix_voice_usage_events_organization_id", table_name="voice_usage_events")
    op.drop_table("voice_usage_events")
    op.drop_index("ix_report_artifacts_created_at", table_name="report_artifacts")
    op.drop_index("ix_report_artifacts_report_type", table_name="report_artifacts")
    op.drop_index("ix_report_artifacts_owner_id", table_name="report_artifacts")
    op.drop_index("ix_report_artifacts_organization_id", table_name="report_artifacts")
    op.drop_table("report_artifacts")
    with op.batch_alter_table("reminders", recreate="auto") as batch:
        batch.drop_constraint("fk_reminders_customer_id_customers", type_="foreignkey")
        batch.drop_index("ix_reminders_customer_id")
        batch.drop_column("customer_id")
