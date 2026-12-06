"""persist simulated message report attachments and WhatsApp outbox

Revision ID: 7c2f4b1a9d30
Revises: 5d5b883d0ab4
Create Date: 2026-12-02
"""
from alembic import op
import sqlalchemy as sa

revision = "7c2f4b1a9d30"
down_revision = "5d5b883d0ab4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("email_attachments",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email_message_id", sa.String(36), sa.ForeignKey("email_messages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("report_artifact_id", sa.String(36), sa.ForeignKey("report_artifacts.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("filename", sa.String(240), nullable=False), sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("email_message_id", "report_artifact_id"))
    op.create_index("ix_email_attachments_email_message_id", "email_attachments", ["email_message_id"])
    op.create_index("ix_email_attachments_report_artifact_id", "email_attachments", ["report_artifact_id"])
    op.create_table("whatsapp_outbox",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recipient_key", sa.String(80), nullable=False),
        sa.Column("recipient_label", sa.String(120), nullable=False),
        sa.Column("demo_phone", sa.String(32), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("report_artifact_id", sa.String(36), sa.ForeignKey("report_artifacts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="simulated_sent"),
        sa.Column("integration_mode", sa.String(40), nullable=False, server_default="SIMULATED WHATSAPP"),
        sa.Column("created_at", sa.DateTime(), nullable=False))
    op.create_index("ix_whatsapp_outbox_organization_id", "whatsapp_outbox", ["organization_id"])
    op.create_index("ix_whatsapp_outbox_owner_id", "whatsapp_outbox", ["owner_id"])
    op.create_index("ix_whatsapp_outbox_report_artifact_id", "whatsapp_outbox", ["report_artifact_id"])


def downgrade() -> None:
    op.drop_index("ix_whatsapp_outbox_report_artifact_id", table_name="whatsapp_outbox")
    op.drop_index("ix_whatsapp_outbox_owner_id", table_name="whatsapp_outbox")
    op.drop_index("ix_whatsapp_outbox_organization_id", table_name="whatsapp_outbox")
    op.drop_table("whatsapp_outbox")
    op.drop_index("ix_email_attachments_report_artifact_id", table_name="email_attachments")
    op.drop_index("ix_email_attachments_email_message_id", table_name="email_attachments")
    op.drop_table("email_attachments")
