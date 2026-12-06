from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthPrincipal
from app.db.models import AuditLog, Customer, PendingAction, Reminder, ToolExecution, utcnow
from app.services.permissions import can_access_customer, has_permission

ISTANBUL = ZoneInfo("Europe/Istanbul")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ListInput(Input):
    include_completed: bool = False
    limit: int = Field(default=20, ge=1, le=50)


class PrepareInput(Input):
    title: str = Field(min_length=2, max_length=180)
    due_at: str = Field(min_length=20, max_length=40)
    customer_id: str | None = Field(default=None, max_length=80)


class MutationInput(Input):
    reminder_id: str = Field(min_length=1, max_length=80)
    title: str | None = Field(default=None, min_length=2, max_length=180)
    due_at: str | None = Field(default=None, min_length=20, max_length=40)


@dataclass(frozen=True)
class Spec:
    name: str
    model: type[BaseModel]
    handler: Any


def parse_due(value: str) -> datetime:
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("due_at ISO 8601 biçiminde olmalı.") from exc
    if dt.tzinfo is None:
        raise ValueError("Hatırlatma saati Europe/Istanbul saat dilimi ofseti içermeli.")
    dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    if dt <= utcnow():
        raise ValueError("Hatırlatma zamanı gelecekte olmalı.")
    return dt


def _hash(value: dict) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()


def prepare(db: Session, principal: AuthPrincipal, title: str, due_at: str,
            customer_id: str | None = None, reminder_id: str | None = None,
            operation: str = "create", conversation_id: str | None = None) -> dict:
    user = principal.user
    if not has_permission(db, user, "reminder.prepare"):
        return {"error": "Hatırlatma hazırlama yetkiniz yok."}
    params: dict[str, Any]
    if operation == "create":
        due = parse_due(due_at)
        customer = None
        if customer_id:
            customer = db.scalar(select(Customer).where(Customer.organization_id == user.organization_id,
                (Customer.external_id == customer_id) | (Customer.id == customer_id)))
            if not customer or not can_access_customer(db, user, customer, "crm.read"):
                return {"error": "Müşteri bulunamadı veya bu müşteri kapsamında hatırlatma izniniz yok."}
        params = {"title": title.strip(), "due_at": due.isoformat(),
                  "customer_id": customer.id if customer else None}
        required = "reminder.approve"
        preview = {"operation": "create", "title": params["title"],
            "due_at": due.replace(tzinfo=timezone.utc).astimezone(ISTANBUL).isoformat(),
            "customer_name": customer.name if customer else None,
            "notice": "Onay verilene kadar hatırlatma oluşturulmaz."}
    else:
        if operation == "update" and not title and not due_at:
            return {"error": "Güncelleme için yeni bir başlık veya saat belirtin."}
        row = db.scalar(select(Reminder).where(Reminder.id == reminder_id,
            Reminder.organization_id == user.organization_id, Reminder.user_id == user.id,
            Reminder.status.in_(["open", "notified"])))
        if not row:
            return {"error": "Kişisel ve açık hatırlatma bulunamadı."}
        params = {"reminder_id": row.id, "title": title.strip() if title else row.title,
                  "due_at": parse_due(due_at).isoformat() if due_at else row.due_at.isoformat(),
                  "operation": operation}
        required = "reminder.approve"
        preview = {"operation": operation, "reminder_id": row.id, "title": params["title"],
            "due_at": datetime.fromisoformat(params["due_at"]).replace(tzinfo=timezone.utc).astimezone(ISTANBUL).isoformat(),
            "notice": "Onay verilene kadar hatırlatma değişmez."}
    idem = _hash({"actor": user.id, "tool": f"reminder_{operation}", "parameters": params})
    existing = db.scalar(select(PendingAction).where(PendingAction.idempotency_key == idem))
    if existing:
        return {"action_id": existing.id, "approval_status": existing.approval_status.value,
                "preview": existing.preview, "message": "Bu istek için onay daha önce hazırlandı."}
    action = PendingAction(organization_id=user.organization_id, user_id=user.id,
        conversation_id=conversation_id, tool_identifier=f"reminder_{operation}", parameters=params,
        payload_hash=_hash(params), preview=preview, required_permission=required,
        idempotency_key=idem, expires_at=utcnow()+timedelta(minutes=20))
    db.add(action); db.flush()
    db.add(AuditLog(organization_id=user.organization_id, actor_user_id=user.id,
        action=f"reminder.{operation}.prepared", entity_type="pending_action", entity_id=action.id,
        details={"integration_mode": "local"}))
    db.commit()
    return {"action_id": action.id, "approval_status": action.approval_status.value,
            "preview": action.preview, "message": "Hatırlatma işlemi hazırlandı; onay bekliyor."}


def build_reminder_registry(db: Session, principal: AuthPrincipal, execution_id: str,
                            message: str, selected_agents: set[str], conversation_id: str | None = None):
    if "reminder_agent" not in selected_agents or not has_permission(db, principal.user, "reminder.read"):
        return [], {}
    specs = [
        Spec("reminder_list", ListInput, lambda args: _list(db, principal, args)),
        Spec("reminder_prepare_create", PrepareInput, lambda args: prepare(db, principal,
            args.title, args.due_at, args.customer_id, conversation_id=conversation_id)),
        Spec("reminder_prepare_update", MutationInput, lambda args: prepare(db, principal,
            args.title or "", args.due_at or "", reminder_id=args.reminder_id,
            operation="update", conversation_id=conversation_id)),
        Spec("reminder_prepare_cancel", MutationInput, lambda args: prepare(db, principal,
            "", "", reminder_id=args.reminder_id, operation="cancel", conversation_id=conversation_id)),
    ]
    schemas, handlers = [], {}
    from app.agents.registry import select_candidate_tools
    chosen = select_candidate_tools(message, "reminder_agent")
    for spec in specs:
        if spec.name not in chosen:
            continue
        schemas.append({"type": "function", "function": {"name": spec.name,
            "description": "Kişisel hatırlatmaları listele veya onay gerektiren hatırlatma değişikliği hazırla.",
            "parameters": spec.model.model_json_schema()}})

        async def handler(_spec=spec, **args):
            event = ToolExecution(agent_execution_id=execution_id, tool_identifier=_spec.name,
                parameters=args, status="running", integration_mode="local", started_at=utcnow())
            db.add(event); db.flush()
            try:
                result = _spec.handler(_spec.model.model_validate(args))
                event.status = "succeeded"; event.result = {"success": True, "data": result}
                event.completed_at = utcnow(); db.commit()
                return event.result
            except (ValidationError, ValueError) as exc:
                db.rollback()
                raise ValueError("Hatırlatma alanları geçersiz; Europe/Istanbul saat dilimini belirtin.") from exc
        handlers[spec.name] = handler
    return schemas, handlers


def _list(db: Session, principal: AuthPrincipal, args: ListInput) -> dict:
    query = select(Reminder).where(Reminder.organization_id == principal.user.organization_id,
        Reminder.user_id == principal.user.id)
    if not args.include_completed:
        query = query.where(Reminder.status.in_(["open", "notified"]))
    rows = db.scalars(query.order_by(Reminder.due_at).limit(args.limit)).all()
    return {"reminders": [{"id": r.id, "title": r.title,
        "due_at": r.due_at.replace(tzinfo=timezone.utc).astimezone(ISTANBUL).isoformat(),
        "status": r.status, "customer_id": r.customer_id} for r in rows]}
