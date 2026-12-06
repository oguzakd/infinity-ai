"""persist sanitized provider usage and tracker event metadata

Revision ID: 2b809d31f0aa
Revises: 8b1e2c7a9d45
Create Date: 2026-12-02 17:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision: str = "2b809d31f0aa"
down_revision: Union[str, None] = "8b1e2c7a9d45"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if not inspector.has_table("provider_usage_events"):
        op.create_table(
        "provider_usage_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("organization_id", sa.String(length=36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agent_execution_id", sa.String(length=36), sa.ForeignKey("agent_executions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("correlation_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("model", sa.String(length=120)),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("category", sa.String(length=60)),
        sa.Column("error_code", sa.String(length=100)),
        sa.Column("http_status", sa.Integer()),
        sa.Column("duration_ms", sa.Integer()),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tool_iterations", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retry_after_seconds", sa.Numeric(10, 3)),
        sa.Column("rate_limit", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("failure_stage", sa.String(length=60)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        )
    for column in ("organization_id", "user_id", "agent_execution_id", "correlation_id", "created_at"):
        name = f"ix_provider_usage_events_{column}"
        if not any(index["name"] == name for index in inspect(bind).get_indexes("provider_usage_events")):
            op.create_index(name, "provider_usage_events", [column])

    existing_columns = {column["name"] for column in inspect(bind).get_columns("notifications")}
    for name, type_, default in (
        ("source_agent", sa.String(80), None),
        ("event_type", sa.String(80), None),
        ("related_record_type", sa.String(80), None),
        ("related_record_id", sa.String(36), None),
        ("severity", sa.String(16), "info"),
        ("dedupe_fingerprint", sa.String(128), None),
        ("resolution_status", sa.String(24), "open"),
        ("integration_mode", sa.String(24), "simulated"),
        ("event_metadata", sa.JSON(), "{}"),
    ):
        if name in existing_columns:
            continue
        opts = {"nullable": default is None}
        if default is not None:
            opts["server_default"] = default
        op.add_column("notifications", sa.Column(name, type_, **opts))
    if not any(index["name"] == "uq_notification_event_fingerprint"
               for index in inspect(bind).get_indexes("notifications")):
        op.create_index("uq_notification_event_fingerprint", "notifications",
                        ["organization_id", "user_id", "dedupe_fingerprint"], unique=True)


def downgrade() -> None:
    op.drop_index("uq_notification_event_fingerprint", table_name="notifications")
    for name in ("source_agent", "event_type", "related_record_type", "related_record_id", "severity",
                 "dedupe_fingerprint", "resolution_status", "integration_mode", "event_metadata"):
        op.drop_column("notifications", name)
    for column in ("organization_id", "user_id", "agent_execution_id", "correlation_id", "created_at"):
        op.drop_index(f"ix_provider_usage_events_{column}", table_name="provider_usage_events")
    op.drop_table("provider_usage_events")
