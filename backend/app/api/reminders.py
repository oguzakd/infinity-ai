from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.reminder_tools import PrepareInput, _list, prepare
from app.core.auth import AuthPrincipal, get_current_principal
from app.db.database import get_db
from app.db.models import utcnow
from app.services.permissions import has_permission

router = APIRouter(prefix="/api/v1/reminders", tags=["reminders"])


@router.get("")
def list_reminders(include_completed: bool = False, principal: AuthPrincipal = Depends(get_current_principal),
                   db: Session = Depends(get_db)) -> dict:
    if not has_permission(db, principal.user, "reminder.read"):
        raise HTTPException(status_code=403, detail="Hatırlatmaları görme yetkiniz yok.")
    from app.agents.reminder_tools import ListInput
    return _list(db, principal, ListInput(include_completed=include_completed, limit=50))


@router.post("/prepare")
def prepare_reminder(body: PrepareInput, principal: AuthPrincipal = Depends(get_current_principal),
                     db: Session = Depends(get_db)) -> dict:
    result = prepare(db, principal, body.title, body.due_at, body.customer_id)
    if "error" in result:
        raise HTTPException(status_code=403, detail=result["error"])
    return result


@router.post("/{reminder_id}/complete")
def complete_reminder(reminder_id: str, principal: AuthPrincipal = Depends(get_current_principal),
                      db: Session = Depends(get_db)) -> dict:
    from app.db.models import AuditLog, Reminder
    if not has_permission(db, principal.user, "reminder.read"):
        raise HTTPException(status_code=403, detail="Hatırlatmaları yönetme yetkiniz yok.")
    row = db.scalar(select(Reminder).where(Reminder.id == reminder_id,
        Reminder.organization_id == principal.user.organization_id,
        Reminder.user_id == principal.user.id, Reminder.status.in_(["open", "notified"])))
    if not row:
        raise HTTPException(status_code=404, detail="Açık kişisel hatırlatma bulunamadı.")
    row.status = "completed"
    db.add(AuditLog(organization_id=principal.user.organization_id, actor_user_id=principal.user.id,
        action="reminder.completed", entity_type="reminder", entity_id=row.id, details={}))
    db.commit()
    return {"id": row.id, "status": row.status}
