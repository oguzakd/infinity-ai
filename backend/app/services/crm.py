from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.auth import AuthPrincipal
from app.agents.contracts import ToolResult
from app.db.models import (
    AuditLog, CRMActivity, Customer, PendingAction,
    CustomerVisit, Role, SalesOpportunity, SalesTask, ToolExecution, User, utcnow,
)
from app.services.permissions import can_access_customer, has_permission, visible_activity_query, visible_customers

CRM_INTEGRATION_LABEL = "SIMULATED CRM — DATABASE BACKED"


class StrictArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchCustomersArgs(StrictArgs):
    query: str | None = Field(default=None, max_length=100)
    limit: int = Field(default=10, ge=1, le=20)


class CustomerIdArgs(StrictArgs):
    customer_id: str = Field(min_length=1, max_length=80)


class ActivitiesArgs(CustomerIdArgs):
    limit: int = Field(default=10, ge=1, le=30)


class TasksArgs(StrictArgs):
    overdue_only: bool = True
    limit: int = Field(default=10, ge=1, le=30)


class OpportunitiesArgs(StrictArgs):
    limit: int = Field(default=10, ge=1, le=30)


class PrepareActivityArgs(CustomerIdArgs):
    activity_type: Literal["call", "meeting", "visit", "email", "note"]
    subject: str = Field(min_length=3, max_length=180)
    description: str = Field(default="", max_length=1000)
    due_at: str | None = Field(default=None, max_length=40)


class PrepareTaskArgs(StrictArgs):
    title: str = Field(min_length=3, max_length=220)
    due_at: str = Field(min_length=10, max_length=40)
    customer_id: str | None = Field(default=None, max_length=80)


class VisitsArgs(StrictArgs):
    limit: int = Field(default=10, ge=1, le=30)


class PipelineArgs(StrictArgs):
    pass


TOOL_SCHEMAS = [
    {"type": "function", "function": {"name": "crm_search_customers",
     "description": "Kullanıcının erişebildiği kurgusal CRM müşterilerini ada göre ara veya listele.",
     "parameters": {"type": "object", "properties": {"query": {"type": ["string", "null"]}, "limit": {"type": "integer", "minimum": 1, "maximum": 20}}}}},
    {"type": "function", "function": {"name": "crm_get_customer",
     "description": "Erişim kapsamındaki tek bir müşteriyi getir. external_id biçimi CUS-001 olabilir.",
     "parameters": {"type": "object", "properties": {"customer_id": {"type": "string"}}, "required": ["customer_id"]}}},
    {"type": "function", "function": {"name": "crm_get_customer_activities",
     "description": "Erişim kapsamındaki müşteri için son CRM görüşme kayıtlarını getir.",
     "parameters": {"type": "object", "properties": {"customer_id": {"type": "string"}, "limit": {"type": "integer", "minimum": 1, "maximum": 30}}, "required": ["customer_id"]}}},
    {"type": "function", "function": {"name": "crm_get_open_opportunities",
     "description": "Kullanıcının erişebildiği açık satış fırsatlarını getir.",
     "parameters": {"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 30}}}}},
    {"type": "function", "function": {"name": "crm_get_my_tasks",
     "description": "Oturum açmış kullanıcıya atanmış açık veya geciken CRM görevlerini getir.",
     "parameters": {"type": "object", "properties": {"overdue_only": {"type": "boolean"}, "limit": {"type": "integer", "minimum": 1, "maximum": 30}}}}},
    {"type": "function", "function": {"name": "crm_prepare_create_activity",
     "description": "CRM aktivitesi yazmaz. Yalnızca onay bekleyen, önizlemeli bir simüle CRM eylemi hazırlar.",
     "parameters": {"type": "object", "properties": {
         "customer_id": {"type": "string"}, "activity_type": {"type": "string", "enum": ["call", "meeting", "visit", "email", "note"]},
         "subject": {"type": "string", "minLength": 3, "maxLength": 180}, "description": {"type": "string", "maxLength": 1000}, "due_at": {"type": ["string", "null"]}},
         "required": ["customer_id", "activity_type", "subject"]}}},
    {"type": "function", "function": {"name": "crm_get_overdue_tasks",
     "description": "Giriş yapan satış kullanıcısının geciken CRM görevlerini getir.",
     "parameters": {"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 30}}}}},
    {"type": "function", "function": {"name": "crm_get_upcoming_visits",
     "description": "Yetki kapsamındaki yaklaşan müşteri ziyaretlerini getir.",
     "parameters": {"type": "object", "properties": {"limit": {"type": "integer", "minimum": 1, "maximum": 30}}}}},
    {"type": "function", "function": {"name": "crm_get_sales_pipeline",
     "description": "Yetki kapsamındaki açık satış hattını aşama bazında hesapla.",
     "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "crm_prepare_create_task",
     "description": "Müşteri kapsamını denetleyip, timezone ofseti içeren bir vadeyle onay bekleyen CRM görev taslağı oluştur.",
     "parameters": {"type": "object", "properties": {"title": {"type": "string", "minLength": 3, "maxLength": 220},
         "due_at": {"type": "string", "description": "ISO-8601, açık UTC offset içermeli."},
         "customer_id": {"type": ["string", "null"]}}, "required": ["title", "due_at"]}}},
]

ARG_MODELS = {
    "crm_search_customers": SearchCustomersArgs,
    "crm_get_customer": CustomerIdArgs,
    "crm_get_customer_activities": ActivitiesArgs,
    "crm_get_open_opportunities": OpportunitiesArgs,
    "crm_get_my_tasks": TasksArgs,
    "crm_prepare_create_activity": PrepareActivityArgs,
    "crm_get_overdue_tasks": VisitsArgs,
    "crm_get_upcoming_visits": VisitsArgs,
    "crm_get_sales_pipeline": PipelineArgs,
    "crm_prepare_create_task": PrepareTaskArgs,
}


def _customer(db: Session, user: User, external_or_id: str, permission: str = "crm.read") -> Customer | None:
    customer = db.scalar(select(Customer).where(
        Customer.organization_id == user.organization_id,
        (Customer.external_id == external_or_id) | (Customer.id == external_or_id),
    ))
    if not customer or not can_access_customer(db, user, customer, permission):
        return None
    return customer


def _customer_card(customer: Customer) -> dict:
    return {"id": customer.id, "customer_id": customer.external_id, "name": customer.name,
            "sector": customer.sector, "city": customer.city, "status": customer.status}


def crm_search_customers(db: Session, user: User, args: SearchCustomersArgs) -> dict:
    query = visible_customers(db, user).order_by(Customer.name).limit(args.limit)
    if args.query:
        query = query.where(Customer.name.contains(args.query.strip(), autoescape=True))
    rows = db.scalars(query).all()
    return {"integration_mode": CRM_INTEGRATION_LABEL, "count": len(rows),
            "customers": [_customer_card(row) for row in rows]}


def crm_get_customer(db: Session, user: User, args: CustomerIdArgs) -> dict:
    customer = _customer(db, user, args.customer_id)
    if not customer:
        return {"error": "Müşteri bulunamadı veya erişim yetkiniz yok."}
    return {"integration_mode": CRM_INTEGRATION_LABEL, **_customer_card(customer)}


def crm_get_customer_activities(db: Session, user: User, args: ActivitiesArgs) -> dict:
    customer = _customer(db, user, args.customer_id, "crm.activity.read")
    if not customer:
        return {"error": "Müşteri bulunamadı veya görüşme kayıtlarına erişim yetkiniz yok."}
    rows = db.scalars(visible_activity_query(db, user, customer.id)
                      .order_by(CRMActivity.occurred_at.desc()).limit(args.limit)).all()
    return {"integration_mode": CRM_INTEGRATION_LABEL, "customer": customer.external_id,
            "activities": [{"activity_type": row.activity_type, "subject": row.subject,
                            "description": row.description, "occurred_at": row.occurred_at.isoformat(),
                            "owner_id": row.owner_id} for row in rows]}


def crm_get_open_opportunities(db: Session, user: User, args: OpportunitiesArgs) -> dict:
    if not has_permission(db, user, "crm.opportunity.read"):
        return {"error": "Satış fırsatlarına erişim yetkiniz yok."}
    statement = select(SalesOpportunity, Customer).join(Customer, Customer.id == SalesOpportunity.customer_id).where(
        SalesOpportunity.organization_id == user.organization_id,
        SalesOpportunity.stage.not_in(["closed_won", "closed_lost"]),
    )
    if user.role == Role.SALES_REPRESENTATIVE:
        statement = statement.where(SalesOpportunity.owner_id == user.id)
    elif user.role == Role.SALES_DIRECTOR:
        statement = statement.join(User, User.id == SalesOpportunity.owner_id).where(
            User.organization_id == user.organization_id,
            User.department_id == user.department_id,
        )
    rows = db.execute(statement.order_by(SalesOpportunity.expected_close_date).limit(args.limit)).all()
    return {"integration_mode": CRM_INTEGRATION_LABEL, "count": len(rows),
            "opportunities": [{"id": opportunity.id, "title": opportunity.title,
                               "customer_id": customer.external_id, "customer_name": customer.name,
                               "stage": opportunity.stage, "amount": float(opportunity.amount),
                               "expected_close_date": opportunity.expected_close_date.isoformat()}
                              for opportunity, customer in rows]}


def crm_get_my_tasks(db: Session, user: User, args: TasksArgs) -> dict:
    if not has_permission(db, user, "crm.task.read"):
        return {"error": "Görevlerinize erişim yetkiniz yok."}
    statement = select(SalesTask, Customer).outerjoin(Customer, Customer.id == SalesTask.customer_id).where(
        SalesTask.organization_id == user.organization_id,
        SalesTask.assigned_to_id == user.id,
        SalesTask.status == "open",
    )
    if args.overdue_only:
        statement = statement.where(SalesTask.due_at < utcnow())
    rows = db.execute(statement.order_by(SalesTask.due_at).limit(args.limit)).all()
    return {"integration_mode": CRM_INTEGRATION_LABEL, "count": len(rows),
            "tasks": [{"id": task.id, "title": task.title,
                       "customer_id": customer.external_id if customer else None,
                       "due_at": task.due_at.isoformat(), "overdue": task.due_at < utcnow()}
                      for task, customer in rows]}


def crm_get_upcoming_visits(db: Session, user: User, args: VisitsArgs) -> dict:
    if not has_permission(db, user, "crm.read"):
        return {"error": "Müşteri ziyaretlerine erişim yetkiniz yok."}
    now = utcnow()
    visible_ids = select(visible_customers(db, user).with_only_columns(Customer.id).subquery().c.id)
    statement = select(CustomerVisit, Customer).join(Customer, Customer.id == CustomerVisit.customer_id).where(
        CustomerVisit.organization_id == user.organization_id,
        CustomerVisit.customer_id.in_(visible_ids), CustomerVisit.status == "scheduled",
        CustomerVisit.scheduled_at >= now, CustomerVisit.scheduled_at <= now+timedelta(days=30))
    if user.role == Role.SALES_REPRESENTATIVE:
        statement = statement.where(CustomerVisit.owner_id == user.id)
    rows = db.execute(statement.order_by(CustomerVisit.scheduled_at).limit(args.limit)).all()
    return {"integration_mode": CRM_INTEGRATION_LABEL, "count": len(rows), "visits": [
        {"customer_id": customer.external_id, "customer_name": customer.name,
         "scheduled_at": visit.scheduled_at.isoformat(), "status": visit.status}
        for visit, customer in rows]}


def crm_get_sales_pipeline(db: Session, user: User, _args: PipelineArgs) -> dict:
    if not has_permission(db, user, "crm.opportunity.read"):
        return {"error": "Satış hattına erişim yetkiniz yok."}
    statement = select(SalesOpportunity.stage, func.count(SalesOpportunity.id), func.sum(SalesOpportunity.amount)).where(
        SalesOpportunity.organization_id == user.organization_id,
        SalesOpportunity.stage.not_in(["closed_won", "closed_lost"]))
    if user.role == Role.SALES_REPRESENTATIVE:
        statement = statement.where(SalesOpportunity.owner_id == user.id)
    elif user.role == Role.SALES_DIRECTOR:
        statement = statement.join(User, User.id == SalesOpportunity.owner_id).where(
            User.organization_id == user.organization_id, User.department_id == user.department_id)
    rows = db.execute(statement.group_by(SalesOpportunity.stage)).all()
    pipeline = [{"stage": stage, "opportunity_count": int(count), "amount_total": str(amount or 0), "currency": "USD"}
                for stage, count, amount in rows]
    return {"integration_mode": CRM_INTEGRATION_LABEL, "stages": pipeline,
            "amount_total": str(sum((Decimal(row["amount_total"]) for row in pipeline), Decimal("0"))),
            "currency": "USD"}


def crm_prepare_create_task(db: Session, principal: AuthPrincipal, args: PrepareTaskArgs,
                            conversation_id: str | None) -> dict:
    user = principal.user
    if not has_permission(db, user, "crm.task.prepare"):
        return {"error": "CRM görevi hazırlama yetkiniz yok."}
    due_at = _parse_due_at(args.due_at)
    if not args.due_at or not datetime.fromisoformat(args.due_at.replace("Z", "+00:00")).tzinfo:
        return {"error": "Görev vadesi saat dilimi ofseti içermeli."}
    customer = _customer(db, user, args.customer_id, "crm.task.read") if args.customer_id else None
    if args.customer_id and not customer:
        return {"error": "Müşteri bulunamadı veya görev oluşturma kapsamınız dışında."}
    params = {"customer_id": customer.id if customer else None,
              "customer_external_id": customer.external_id if customer else None,
              "title": args.title.strip(), "due_at": due_at.isoformat()}
    key = _canonical_hash({"actor": user.id, "tool": "crm_create_task", "parameters": params})
    existing = db.scalar(select(PendingAction).where(PendingAction.idempotency_key == key))
    if existing:
        return {"action_id": existing.id, "approval_status": existing.approval_status.value,
                "preview": existing.preview, "message": "Bu görev için onay isteği daha önce hazırlandı."}
    action = PendingAction(organization_id=user.organization_id, user_id=user.id,
        conversation_id=conversation_id, tool_identifier="crm_create_task", parameters=params,
        payload_hash=_canonical_hash(params), preview={"integration_mode": CRM_INTEGRATION_LABEL,
        "customer_id": params["customer_external_id"], "title": params["title"],
        "due_at": params["due_at"], "notice": "Onay verilene kadar CRM görevi oluşturulmaz."},
        required_permission="crm.task.create.approve", idempotency_key=key,
        expires_at=utcnow()+timedelta(minutes=20))
    db.add(action); db.flush()
    db.add(AuditLog(organization_id=user.organization_id, actor_user_id=user.id,
        action="crm.task.prepared", entity_type="pending_action", entity_id=action.id,
        details={"customer_id": params["customer_external_id"], "integration_mode": "simulated"}))
    db.commit()
    return {"integration_mode": CRM_INTEGRATION_LABEL, "action_id": action.id,
            "approval_status": action.approval_status.value, "preview": action.preview,
            "message": "CRM görevi hazırlandı; onay bekliyor."}


def _parse_due_at(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _canonical_hash(value: dict) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def crm_prepare_create_activity(db: Session, principal: AuthPrincipal, args: PrepareActivityArgs,
                                conversation_id: str | None) -> dict:
    user = principal.user
    customer = _customer(db, user, args.customer_id, "crm.activity.prepare")
    if not customer:
        return {"error": "Müşteri bulunamadı veya etkinlik hazırlama yetkiniz yok."}
    due_at = _parse_due_at(args.due_at)
    params = {"customer_id": customer.id, "customer_external_id": customer.external_id,
              "activity_type": args.activity_type, "subject": args.subject.strip(),
              "description": args.description.strip(), "due_at": due_at.isoformat() if due_at else None}
    idempotency = _canonical_hash({"actor": user.id, "tool": "crm_prepare_create_activity", "parameters": params})
    existing = db.scalar(select(PendingAction).where(PendingAction.idempotency_key == idempotency))
    if existing:
        return {"integration_mode": CRM_INTEGRATION_LABEL, "action_id": existing.id,
                "approval_status": existing.approval_status.value, "preview": existing.preview,
                "message": "Bu istek için daha önce bir işlem hazırlanmış; aynı işlem tekrar oluşturulmadı."}
    payload_hash = _canonical_hash(params)
    action = PendingAction(
        organization_id=user.organization_id, user_id=user.id, conversation_id=conversation_id,
        tool_identifier="crm_create_activity", parameters=params, payload_hash=payload_hash,
        preview={"integration_mode": CRM_INTEGRATION_LABEL, "customer_id": customer.external_id,
                 "customer_name": customer.name, "activity_type": args.activity_type,
                 "subject": args.subject.strip(), "description": args.description.strip(),
                 "due_at": due_at.isoformat() if due_at else None,
                 "notice": "Onay verilene kadar CRM kaydı oluşturulmaz."},
        required_permission="crm.activity.approve", idempotency_key=idempotency,
        expires_at=utcnow() + timedelta(minutes=20),
    )
    db.add(action)
    db.flush()
    db.add(AuditLog(organization_id=user.organization_id, actor_user_id=user.id,
                    action="crm.activity.prepared", entity_type="pending_action", entity_id=action.id,
                    details={"customer_id": customer.external_id, "integration_mode": "simulated"}))
    db.commit()
    return {"integration_mode": CRM_INTEGRATION_LABEL, "action_id": action.id,
            "approval_status": action.approval_status.value, "preview": action.preview,
            "message": "Etkinlik yalnızca hazırlandı; CRM kaydı için onay bekliyor."}


def tool_registry(db: Session, principal: AuthPrincipal, agent_execution_id: str,
                  conversation_id: str | None, tool_names: set[str] | None = None) -> dict[str, object]:
    handlers = {}
    for tool_name, args_model in ARG_MODELS.items():
        if tool_names is not None and tool_name not in tool_names:
            continue
        async def run(_tool_name=tool_name, _args_model=args_model, **raw_args):
            started = utcnow()
            execution = ToolExecution(agent_execution_id=agent_execution_id, tool_identifier=_tool_name,
                                      parameters={}, status="running", integration_mode="simulated",
                                      started_at=started)
            db.add(execution)
            db.flush()
            try:
                parsed = _args_model.model_validate(raw_args)
                params = parsed.model_dump(mode="json", exclude_none=True)
                execution.parameters = params
                if _tool_name == "crm_search_customers":
                    raw_result = crm_search_customers(db, principal.user, parsed)
                elif _tool_name == "crm_get_customer":
                    raw_result = crm_get_customer(db, principal.user, parsed)
                elif _tool_name == "crm_get_customer_activities":
                    raw_result = crm_get_customer_activities(db, principal.user, parsed)
                elif _tool_name == "crm_get_open_opportunities":
                    raw_result = crm_get_open_opportunities(db, principal.user, parsed)
                elif _tool_name == "crm_get_my_tasks":
                    raw_result = crm_get_my_tasks(db, principal.user, parsed)
                elif _tool_name == "crm_get_overdue_tasks":
                    raw_result = crm_get_my_tasks(db, principal.user,
                        TasksArgs(overdue_only=True, limit=parsed.limit))
                elif _tool_name == "crm_get_upcoming_visits":
                    raw_result = crm_get_upcoming_visits(db, principal.user, parsed)
                elif _tool_name == "crm_get_sales_pipeline":
                    raw_result = crm_get_sales_pipeline(db, principal.user, parsed)
                elif _tool_name == "crm_prepare_create_task":
                    raw_result = crm_prepare_create_task(db, principal, parsed, conversation_id)
                    if raw_result.get("action_id"):
                        execution.approval_action_id = raw_result["action_id"]
                else:
                    raw_result = crm_prepare_create_activity(db, principal, parsed, conversation_id)
                    if raw_result.get("action_id"):
                        execution.approval_action_id = raw_result["action_id"]
                success = "error" not in raw_result
                result = ToolResult(success=success, data=raw_result, source="crm_agent",
                    integration_mode="SIMULATED",
                    error=None if success else {"code": "resource_unavailable", "message": raw_result["error"]}).model_dump()
                execution.status = "succeeded" if success else "failed"
                execution.error = None if success else "resource_unavailable"
                execution.result = result
                execution.completed_at = utcnow()
                db.commit()
                return result
            except (ValidationError, ValueError) as exc:
                execution.status = "failed"
                execution.error = "Invalid tool parameters"
                execution.completed_at = utcnow()
                db.commit()
                raise ValueError("Invalid tool parameters") from exc
            except Exception as exc:
                db.rollback()
                failed = ToolExecution(agent_execution_id=agent_execution_id, tool_identifier=_tool_name,
                                       parameters={}, status="failed", integration_mode="simulated",
                                       error="CRM tool execution failed", started_at=started, completed_at=utcnow())
                db.add(failed)
                db.commit()
                raise ValueError("CRM tool execution failed") from exc
        handlers[tool_name] = run
    return handlers
