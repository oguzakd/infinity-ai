"""normalize legacy integration mode values written by the original seed

Revision ID: 8b1e2c7a9d45
Revises: c7f5406e4029
Create Date: 2026-12-02 16:45:00.000000
"""
from typing import Sequence, Union

from alembic import op


revision: str = "8b1e2c7a9d45"
down_revision: Union[str, None] = "c7f5406e4029"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Earlier demo seed runs wrote enum member names, while SQLAlchemy's
    # value-based enums now persist lowercase enum values.
    op.execute("UPDATE crm_activities SET integration_mode = lower(integration_mode)")
    op.execute("UPDATE agent_executions SET integration_mode = lower(integration_mode)")
    op.execute("UPDATE tool_executions SET integration_mode = lower(integration_mode)")
    op.execute("UPDATE agent_executions SET status = lower(status)")
    op.execute("UPDATE tool_executions SET status = lower(status)")
    op.execute("UPDATE pending_actions SET approval_status = lower(approval_status)")
    op.execute("UPDATE pending_actions SET execution_status = lower(execution_status)")


def downgrade() -> None:
    op.execute("UPDATE crm_activities SET integration_mode = upper(integration_mode)")
    op.execute("UPDATE agent_executions SET integration_mode = upper(integration_mode)")
    op.execute("UPDATE tool_executions SET integration_mode = upper(integration_mode)")
    op.execute("UPDATE agent_executions SET status = upper(status)")
    op.execute("UPDATE tool_executions SET status = upper(status)")
    op.execute("UPDATE pending_actions SET approval_status = upper(approval_status)")
    op.execute("UPDATE pending_actions SET execution_status = upper(execution_status)")
