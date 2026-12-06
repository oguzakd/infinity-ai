from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.registry import describe_agents
from app.core.auth import AuthPrincipal, get_current_principal
from app.db.database import get_db
from app.db.models import AgentExecution, ToolExecution


router = APIRouter(prefix="/api/v1/agents", tags=["agents"])


@router.get("")
def list_agents(principal: AuthPrincipal = Depends(get_current_principal),
                db: Session = Depends(get_db)) -> dict:
    return {"agents": describe_agents(db, principal.user)}


@router.get("/executions")
def list_executions(limit: int = Query(default=30, ge=1, le=100),
                    principal: AuthPrincipal = Depends(get_current_principal),
                    db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(AgentExecution).where(
        AgentExecution.organization_id == principal.user.organization_id,
        AgentExecution.user_id == principal.user.id,
    ).order_by(AgentExecution.started_at.desc()).limit(limit)).all()
    results = []
    for row in rows:
        tools = db.scalars(select(ToolExecution).where(ToolExecution.agent_execution_id == row.id)
                           .order_by(ToolExecution.started_at)).all()
        results.append({"id": row.id, "agent_identifier": row.agent_identifier,
            "correlation_id": row.correlation_id, "status": row.status.value,
            "provider": row.provider, "model": row.model,
            "integration_mode": row.integration_mode.value,
            "started_at": row.started_at.isoformat(),
            "completed_at": row.completed_at.isoformat() if row.completed_at else None,
            "result": row.result, "error": row.error,
            "tools": [{"tool": tool.tool_identifier, "status": tool.status.value,
                       "integration_mode": tool.integration_mode.value,
                       "result": tool.result, "error": tool.error,
                       "started_at": tool.started_at.isoformat()} for tool in tools]})
    return {"executions": results}
