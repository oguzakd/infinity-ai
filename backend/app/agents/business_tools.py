from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pydantic import Field, ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.agents.contracts import StrictToolInput, ToolResult
from app.agents.registry import select_candidate_tools
from app.core.auth import AuthPrincipal
from app.db.models import (
    AuditLog, Customer, EmailAccount, EmailAttachment, EmailMessage, EmailThread,
    Invoice, OrderItem, PaymentStatus, PendingAction, Product, Role, SalesOrder, StockRecord,
    ReportArtifact, ToolExecution, User, utcnow,
)
from app.config import get_settings
from app.services.reporting import resolve_report_file
from app.services.permissions import can_access_customer, has_permission, visible_customers


class LimitInput(StrictToolInput):
    limit: int = Field(default=10, ge=1, le=20)


class OrdersInput(LimitInput):
    customer_id: str | None = Field(default=None, max_length=80)
    status: str | None = Field(default=None, max_length=30)


class ReceivableInput(LimitInput):
    overdue_only: bool = True


class MailSearchInput(LimitInput):
    query: str = Field(min_length=2, max_length=100)


class ThreadInput(StrictToolInput):
    thread_id: str = Field(min_length=1, max_length=80)


class MailReplyInput(ThreadInput):
    body: str = Field(min_length=2, max_length=4000)
    report_id: str | None = Field(default=None, max_length=80)


@dataclass(frozen=True)
class BusinessTool:
    name: str
    agent: str
    description: str
    input_model: type[StrictToolInput]
    permission: str
    read_only: bool
    requires_approval: bool
    handler: Any


def _customer_scope(db: Session, user: User):
    return visible_customers(db, user, "erp.read").with_only_columns(Customer.id).subquery()


def _erp_critical_stock(db: Session, user: User, _args: LimitInput) -> dict:
    if not has_permission(db, user, "erp.read"):
        return {"error": "ERP kayıtlarına erişim yetkiniz yok."}
    rows = db.execute(select(StockRecord, Product).join(Product, Product.id == StockRecord.product_id)
                      .where(StockRecord.organization_id == user.organization_id,
                             StockRecord.quantity <= StockRecord.critical_quantity)
                      .order_by(StockRecord.quantity).limit(_args.limit)).all()
    return {"items": [{"sku": product.sku, "product": product.name, "warehouse": stock.warehouse,
                       "quantity": stock.quantity, "critical_quantity": stock.critical_quantity}
                      for stock, product in rows], "count": len(rows)}


def _erp_orders(db: Session, user: User, args: OrdersInput) -> dict:
    if not has_permission(db, user, "erp.read"):
        return {"error": "ERP kayıtlarına erişim yetkiniz yok."}
    customer_ids = select(_customer_scope(db, user).c.id)
    statement = select(SalesOrder, Customer).join(Customer, Customer.id == SalesOrder.customer_id).where(
        SalesOrder.organization_id == user.organization_id, Customer.id.in_(customer_ids))
    if args.customer_id:
        customer = db.scalar(select(Customer).where(Customer.organization_id == user.organization_id,
            or_(Customer.external_id == args.customer_id, Customer.id == args.customer_id)))
        if not customer or not can_access_customer(db, user, customer, "erp.read"):
            return {"error": "Müşteri bulunamadı veya siparişlerine erişim yetkiniz yok."}
        statement = statement.where(SalesOrder.customer_id == customer.id)
    if args.status:
        statement = statement.where(SalesOrder.status == args.status)
    rows = db.execute(statement.order_by(SalesOrder.ordered_at.desc()).limit(args.limit)).all()
    result = []
    for order, customer in rows:
        total = db.scalar(select(func.sum(OrderItem.quantity * OrderItem.unit_price))
                          .where(OrderItem.order_id == order.id)) or Decimal("0")
        result.append({"order_number": order.order_number, "customer_id": customer.external_id,
                       "customer_name": customer.name, "status": order.status,
                       "ordered_at": order.ordered_at.isoformat(), "order_total": str(total)})
    return {"orders": result, "count": len(result)}


def _erp_receivables(db: Session, user: User, args: ReceivableInput) -> dict:
    if not has_permission(db, user, "erp.read"):
        return {"error": "ERP alacaklarına erişim yetkiniz yok."}
    customer_ids = select(_customer_scope(db, user).c.id)
    statement = select(Invoice, Customer).join(Customer, Customer.id == Invoice.customer_id).where(
        Invoice.organization_id == user.organization_id, Customer.id.in_(customer_ids),
        Invoice.payment_status.in_([PaymentStatus.UNPAID, PaymentStatus.PARTIAL, PaymentStatus.OVERDUE]))
    if args.overdue_only:
        statement = statement.where(Invoice.due_at < utcnow())
    rows = db.execute(statement.order_by(Invoice.due_at).limit(args.limit)).all()
    items = [{"invoice_number": invoice.invoice_number, "customer_id": customer.external_id,
              "customer_name": customer.name, "amount": str(invoice.amount),
              "payment_status": invoice.payment_status.value, "due_at": invoice.due_at.isoformat()}
             for invoice, customer in rows]
    total = sum((Decimal(item["amount"]) for item in items), Decimal("0"))
    return {"invoices": items, "count": len(items), "listed_amount_total": str(total), "currency": "USD"}


def _erp_sales_summary(db: Session, user: User, _args: LimitInput) -> dict:
    if not has_permission(db, user, "erp.read"):
        return {"error": "ERP kayıtlarına erişim yetkiniz yok."}
    customer_ids = select(_customer_scope(db, user).c.id)
    orders = db.scalars(select(SalesOrder).where(SalesOrder.organization_id == user.organization_id,
                                                  SalesOrder.customer_id.in_(customer_ids))).all()
    order_ids = [order.id for order in orders]
    total = db.scalar(select(func.sum(OrderItem.quantity * OrderItem.unit_price))
                      .where(OrderItem.order_id.in_(order_ids))) or Decimal("0")
    return {"order_count": len(orders), "order_value_total": str(total), "currency": "USD",
            "definition": "Sipariş kalemlerinin adet × birim fiyat toplamı; ödeme veya gelir değildir."}


def _visible_mail_account_ids(db: Session, user: User) -> list[str]:
    if not has_permission(db, user, "mail.read"):
        return []
    statement = select(EmailAccount.id).where(EmailAccount.organization_id == user.organization_id)
    if user.role == Role.SALES_REPRESENTATIVE:
        statement = statement.where(EmailAccount.owner_id == user.id)
    elif user.role == Role.SALES_DIRECTOR:
        statement = statement.join(User, User.id == EmailAccount.owner_id).where(
            User.organization_id == user.organization_id, User.department_id == user.department_id)
    return list(db.scalars(statement).all())


def _mail_thread_view(db: Session, user: User, thread: EmailThread, snippet_length: int = 360) -> dict | None:
    account = db.get(EmailAccount, thread.account_id)
    if not account or account.id not in _visible_mail_account_ids(db, user):
        return None
    customer = db.get(Customer, thread.customer_id) if thread.customer_id else None
    if customer and not can_access_customer(db, user, customer, "crm.read"):
        return None
    latest = db.scalar(select(EmailMessage).where(EmailMessage.thread_id == thread.id)
                       .order_by(EmailMessage.sent_at.desc()).limit(1))
    return {"thread_id": thread.id, "subject": thread.subject,
            "customer_id": customer.external_id if customer else None,
            "customer_name": customer.name if customer else None,
            "status": thread.status, "latest_message_at": latest.sent_at.isoformat() if latest else None,
            "snippet": (latest.body[:snippet_length] if latest else "")}


def _mail_unanswered(db: Session, user: User, args: LimitInput) -> dict:
    account_ids = _visible_mail_account_ids(db, user)
    if not account_ids: return {"error": "E-posta kayıtlarına erişim yetkiniz yok."}
    rows = db.scalars(select(EmailThread).where(EmailThread.organization_id == user.organization_id,
        EmailThread.account_id.in_(account_ids), EmailThread.status == "unanswered")
        .order_by(EmailThread.updated_at.desc()).limit(args.limit)).all()
    result = [view for row in rows if (view := _mail_thread_view(db, user, row)) is not None]
    return {"threads": result, "count": len(result), "source": "fictional local email records"}


def _mail_search(db: Session, user: User, args: MailSearchInput) -> dict:
    account_ids = _visible_mail_account_ids(db, user)
    if not account_ids: return {"error": "E-posta kayıtlarına erişim yetkiniz yok."}
    rows = db.scalars(select(EmailThread).join(EmailMessage, EmailMessage.thread_id == EmailThread.id)
        .where(EmailThread.organization_id == user.organization_id, EmailThread.account_id.in_(account_ids),
               or_(EmailThread.subject.contains(args.query, autoescape=True),
                   EmailMessage.body.contains(args.query, autoescape=True)))
        .order_by(EmailThread.updated_at.desc()).limit(args.limit)).unique().all()
    result = [view for row in rows if (view := _mail_thread_view(db, user, row)) is not None]
    return {"threads": result, "count": len(result), "source": "fictional local email records"}


def _mail_thread(db: Session, user: User, args: ThreadInput) -> dict:
    thread = db.get(EmailThread, args.thread_id)
    if not thread or thread.organization_id != user.organization_id:
        return {"error": "E-posta dizisi bulunamadı veya erişim yetkiniz yok."}
    view = _mail_thread_view(db, user, thread, 1000)
    if not view: return {"error": "E-posta dizisi bulunamadı veya erişim yetkiniz yok."}
    messages = db.scalars(select(EmailMessage).where(EmailMessage.thread_id == thread.id)
                          .order_by(EmailMessage.sent_at).limit(30)).all()
    view["messages"] = [{"direction": message.direction, "body": message.body[:1000],
                          "sent_at": message.sent_at.isoformat(), "status": message.status}
                         for message in messages]
    return view


def _mail_list_drafts(db: Session, user: User, args: LimitInput) -> dict:
    rows = db.scalars(select(PendingAction).where(
        PendingAction.organization_id == user.organization_id,
        PendingAction.user_id == user.id,
        PendingAction.tool_identifier == "mail_simulated_send",
        PendingAction.approval_status == "pending",
    ).order_by(PendingAction.created_at.desc()).limit(args.limit)).all()
    return {"drafts": [{"action_id": row.id, "preview": row.preview,
                        "expires_at": row.expires_at.isoformat()} for row in rows], "count": len(rows)}


def _payload_hash(value: dict) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def _mail_prepare_reply(db: Session, principal: AuthPrincipal, args: MailReplyInput,
                        conversation_id: str | None) -> dict:
    user = principal.user
    if not has_permission(db, user, "mail.send.prepare"):
        return {"error": "E-posta taslağı hazırlama yetkiniz yok."}
    thread = db.get(EmailThread, args.thread_id)
    if not thread or thread.organization_id != user.organization_id or not _mail_thread_view(db, user, thread):
        return {"error": "E-posta dizisi bulunamadı veya erişim yetkiniz yok."}
    account = db.get(EmailAccount, thread.account_id)
    last_inbound = db.scalar(select(EmailMessage).where(EmailMessage.thread_id == thread.id,
        EmailMessage.direction == "inbound").order_by(EmailMessage.sent_at.desc()).limit(1))
    if not account or not last_inbound or not last_inbound.sender.lower().endswith(".invalid"):
        return {"error": "Yalnızca doğrulanmış kurgusal alıcıya taslak hazırlanabilir."}
    params = {"thread_id": thread.id, "account_id": account.id, "recipient": last_inbound.sender,
              "sender": account.email_address, "subject": f"Re: {thread.subject}", "body": args.body.strip()}
    attachment = None
    if args.report_id:
        attachment = db.scalar(select(ReportArtifact).where(ReportArtifact.id == args.report_id,
            ReportArtifact.organization_id == user.organization_id, ReportArtifact.owner_id == user.id))
        if not attachment:
            return {"error": "Eklenmek istenen rapor bulunamadı veya paylaşma izniniz yok."}
        try:
            resolve_report_file(attachment, get_settings())
        except (ValueError, FileNotFoundError):
            return {"error": "Rapor dosyası bulunamadı; ek dosya hazırlanamadı."}
        if attachment.file_size > 10_000_000:
            return {"error": "E-posta eki en fazla 10 MB olabilir."}
        params["report_id"] = attachment.id
    key = _payload_hash({"user_id": user.id, "tool": "mail_simulated_send", "parameters": params})
    old = db.scalar(select(__import__("app.db.models", fromlist=["PendingAction"]).PendingAction)
                    .where(__import__("app.db.models", fromlist=["PendingAction"]).PendingAction.idempotency_key == key))
    if old:
        return {"action_id": old.id, "approval_status": old.approval_status.value,
                "preview": old.preview, "message": "Bu taslak için daha önce onay isteği oluşturulmuş."}
    from app.db.models import PendingAction, ApprovalStatus, ExecutionStatus
    from datetime import timedelta
    action = PendingAction(organization_id=user.organization_id, user_id=user.id,
        conversation_id=conversation_id, tool_identifier="mail_simulated_send", parameters=params,
        payload_hash=_payload_hash(params), preview={"integration_mode": "SIMULATED MAIL — DATABASE BACKED",
        "recipient": params["recipient"], "sender": params["sender"], "subject": params["subject"],
        "body": params["body"],
        "attachment": {"report_id": attachment.id, "filename": attachment.storage_reference,
                       "file_size": attachment.file_size} if attachment else None,
        "notice": "Onay verilene kadar e-posta kaydı oluşturulmaz."},
        required_permission="mail.send.approve", approval_status=ApprovalStatus.PENDING,
        execution_status=ExecutionStatus.PENDING, idempotency_key=key,
        expires_at=utcnow()+timedelta(minutes=20))
    db.add(action); db.flush()
    db.add(AuditLog(organization_id=user.organization_id, actor_user_id=user.id,
        action="mail.simulated_send.prepared", entity_type="pending_action", entity_id=action.id,
        details={"thread_id": thread.id, "integration_mode": "simulated"}))
    db.commit()
    return {"action_id": action.id, "approval_status": action.approval_status.value,
            "preview": action.preview, "message": "Simüle e-posta taslağı onay bekliyor; hiçbir ileti gönderilmedi."}


BUSINESS_TOOLS: tuple[BusinessTool, ...] = (
    BusinessTool("erp_get_critical_stock", "erp_agent", "Kritik seviyedeki kurgusal stokları getir.", LimitInput, "erp.read", True, False, _erp_critical_stock),
    BusinessTool("erp_get_orders", "erp_agent", "Yetki kapsamındaki müşteri siparişlerini getir.", OrdersInput, "erp.read", True, False, _erp_orders),
    BusinessTool("erp_get_overdue_receivables", "erp_agent", "Yetki kapsamındaki vadesi geçmiş veya açık faturaları getir.", ReceivableInput, "erp.read", True, False, _erp_receivables),
    BusinessTool("erp_get_sales_summary", "erp_agent", "Sipariş kalemlerinden deterministik toplam hesapla; gelir veya ödeme değildir.", LimitInput, "erp.read", True, False, _erp_sales_summary),
    BusinessTool("mail_get_unanswered", "mail_tracker", "Kullanıcının erişebildiği yanıtsız kurgusal müşteri e-postalarını getir.", LimitInput, "mail.read", True, False, _mail_unanswered),
    BusinessTool("mail_search", "mail_tracker", "Yetkili kurgusal e-posta dizilerinde kısa arama yap.", MailSearchInput, "mail.read", True, False, _mail_search),
    BusinessTool("mail_get_thread", "mail_tracker", "Yetki kapsamındaki kurgusal e-posta dizisini getir.", ThreadInput, "mail.read", True, False, _mail_thread),
    BusinessTool("mail_prepare_reply", "mail_builder", "Yalnızca .invalid kurgusal alıcıya onay bekleyen simüle cevap taslağı hazırla.", MailReplyInput, "mail.send.prepare", False, True, _mail_prepare_reply),
    BusinessTool("mail_list_drafts", "mail_builder", "Giriş yapan kullanıcının onay bekleyen simüle e-posta taslaklarını listele.", LimitInput, "mail.send.prepare", True, False, _mail_list_drafts),
)


def build_business_registry(db: Session, principal: AuthPrincipal, agent_execution_id: str,
                            conversation_id: str | None, agent_ids: set[str], message: str):
    schemas: list[dict] = []
    handlers: dict[str, Any] = {}
    for spec in BUSINESS_TOOLS:
        if (spec.agent not in agent_ids or spec.name not in select_candidate_tools(message, spec.agent)
                or not has_permission(db, principal.user, spec.permission)):
            continue
        schemas.append({"type": "function", "function": {"name": spec.name,
            "description": spec.description, "parameters": spec.input_model.model_json_schema()}})

        async def handler(_spec=spec, **raw_args):
            started = utcnow()
            record = ToolExecution(agent_execution_id=agent_execution_id, tool_identifier=_spec.name,
                parameters={}, status="running", integration_mode="simulated", started_at=started)
            db.add(record); db.flush()
            try:
                parsed = _spec.input_model.model_validate(raw_args)
                params = parsed.model_dump(mode="json", exclude_none=True)
                record.parameters = params
                if not has_permission(db, principal.user, _spec.permission):
                    raise PermissionError("permission denied")
                if _spec.name == "mail_prepare_reply":
                    result = _spec.handler(db, principal, parsed, conversation_id)
                    if result.get("action_id"): record.approval_action_id = result["action_id"]
                else:
                    result = _spec.handler(db, principal.user, parsed)
                success = "error" not in result
                envelope = ToolResult(success=success, data=result, source=_spec.agent,
                    integration_mode="SIMULATED", error=None if success else {"code": "resource_unavailable", "message": result["error"]}).model_dump()
                record.status = "succeeded" if success else "failed"
                record.result = envelope
                record.error = None if success else "resource_unavailable"
                record.completed_at = utcnow(); db.commit()
                return envelope
            except (ValidationError, ValueError, PermissionError) as exc:
                record.status = "failed"; record.error = "tool_validation_or_authorization_failed"
                record.completed_at = utcnow(); db.commit()
                raise ValueError("Tool input was rejected") from exc
            except Exception as exc:
                db.rollback()
                failed = ToolExecution(agent_execution_id=agent_execution_id, tool_identifier=_spec.name,
                    parameters={}, status="failed", integration_mode="simulated",
                    error="business_tool_execution_failed", started_at=started, completed_at=utcnow())
                db.add(failed); db.commit()
                raise ValueError("Business tool execution failed") from exc
        handlers[spec.name] = handler
    return schemas, handlers
