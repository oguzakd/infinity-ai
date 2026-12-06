from __future__ import annotations

import hashlib
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.auth import AuthPrincipal, get_current_principal
from app.config import get_settings
from app.db.database import get_db
from app.db.models import (
    ApprovalStatus, AuditLog, CRMActivity, Customer, EmailAttachment, ExecutionStatus, IntegrationMode, Reminder, ReportArtifact, Role, WhatsAppOutbox,
    EmailAccount, EmailMessage, EmailThread, PendingAction, SalesTask, utcnow,
)
from app.services.permissions import can_access_customer, can_access_email_account, has_permission
from app.services.reporting import resolve_report_file

router = APIRouter(prefix="/api/v1/crm/actions", tags=["crm-approvals"])


def _view(action: PendingAction) -> dict:
    return {"id": action.id, "tool_identifier": action.tool_identifier,
            "preview": action.preview, "approval_status": action.approval_status.value,
            "execution_status": action.execution_status.value,
            "expires_at": action.expires_at.isoformat(), "created_at": action.created_at.isoformat()}


@router.get("")
def list_actions(principal: AuthPrincipal = Depends(get_current_principal),
                 db: Session = Depends(get_db), include_completed: bool = False) -> dict:
    statement = select(PendingAction).where(
        PendingAction.organization_id == principal.user.organization_id,
        PendingAction.user_id == principal.user.id,
    )
    if not include_completed:
        statement = statement.where(PendingAction.approval_status == ApprovalStatus.PENDING)
    rows = db.scalars(statement.order_by(PendingAction.created_at.desc()).limit(50)).all()
    now = utcnow()
    changed = False
    for action in rows:
        if action.approval_status == ApprovalStatus.PENDING and action.expires_at <= now:
            action.approval_status = ApprovalStatus.EXPIRED
            changed = True
    if changed:
        db.commit()
    return {"actions": [_view(action) for action in rows]}


def _owned_action(db: Session, principal: AuthPrincipal, action_id: str) -> PendingAction:
    action = db.scalar(select(PendingAction).where(
        PendingAction.id == action_id,
        PendingAction.organization_id == principal.user.organization_id,
        PendingAction.user_id == principal.user.id,
    ))
    if not action:
        raise HTTPException(status_code=404, detail="Onay isteği bulunamadı.")
    return action


@router.post("/{action_id}/approve")
def approve_action(action_id: str, principal: AuthPrincipal = Depends(get_current_principal),
                   db: Session = Depends(get_db)) -> dict:
    action = _owned_action(db, principal, action_id)
    now = utcnow()
    if action.approval_status == ApprovalStatus.PENDING and action.expires_at <= now:
        action.approval_status = ApprovalStatus.EXPIRED
        db.add(AuditLog(organization_id=principal.user.organization_id, actor_user_id=principal.user.id,
                        action="crm.activity.approval.expired", entity_type="pending_action",
                        entity_id=action.id, details={}))
        db.commit()
        raise HTTPException(status_code=409, detail="Onay isteğinin süresi dolmuş.")
    if action.approval_status != ApprovalStatus.PENDING or action.execution_status != ExecutionStatus.PENDING:
        raise HTTPException(status_code=409, detail="Bu işlem artık onay beklemiyor.")
    if not has_permission(db, principal.user, action.required_permission):
        raise HTTPException(status_code=403, detail="Bu işlemi onaylama yetkiniz yok.")
    calculated_hash = hashlib.sha256(json.dumps(action.parameters, ensure_ascii=False,
                                                sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    if calculated_hash != action.payload_hash:
        raise HTTPException(status_code=409, detail="Onay bekleyen işlem içeriği doğrulanamadı.")
    if action.tool_identifier == "mail_simulated_send":
        return _approve_simulated_mail(db, principal, action, now, calculated_hash)
    if action.tool_identifier.startswith("reminder_"):
        return _approve_reminder(db, principal, action, now, calculated_hash)
    if action.tool_identifier == "whatsapp_simulated_send":
        return _approve_whatsapp(db, principal, action, now, calculated_hash)
    if action.tool_identifier == "crm_create_task":
        return _approve_crm_task(db, principal, action, now, calculated_hash)
    if action.tool_identifier != "crm_create_activity":
        raise HTTPException(status_code=409, detail="Bu işlem türü henüz desteklenmiyor.")
    customer = db.scalar(select(Customer).where(
        Customer.id == action.parameters.get("customer_id"),
        Customer.organization_id == principal.user.organization_id,
    ))
    if not customer or not can_access_customer(db, principal.user, customer, "crm.activity.prepare"):
        raise HTTPException(status_code=403, detail="Müşteri kaydı için güncel işlem yetkiniz yok.")

    claimed = db.execute(update(PendingAction).where(
        PendingAction.id == action.id,
        PendingAction.user_id == principal.user.id,
        PendingAction.approval_status == ApprovalStatus.PENDING,
        PendingAction.execution_status == ExecutionStatus.PENDING,
        PendingAction.expires_at > now,
        PendingAction.payload_hash == calculated_hash,
    ).values(approval_status=ApprovalStatus.APPROVED,
             execution_status=ExecutionStatus.RUNNING,
             approved_at=now).execution_options(synchronize_session=False)).rowcount
    if claimed != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Bu işlem başka bir istek tarafından işlendi.")

    due_value = action.parameters.get("due_at")
    due_at = datetime.fromisoformat(due_value) if due_value else None
    activity = CRMActivity(
        organization_id=principal.user.organization_id,
        customer_id=customer.id,
        owner_id=principal.user.id,
        activity_type=action.parameters["activity_type"],
        subject=action.parameters["subject"],
        description=action.parameters.get("description", ""),
        occurred_at=now,
        due_at=due_at,
        status="scheduled" if due_at and due_at > now else "completed",
        integration_mode=IntegrationMode.SIMULATED,
    )
    db.add(activity)
    db.flush()
    db.execute(update(PendingAction).where(PendingAction.id == action.id).values(
        approval_status=ApprovalStatus.EXECUTED,
        execution_status=ExecutionStatus.SUCCEEDED,
        executed_at=utcnow(), result_reference=activity.id,
    ).execution_options(synchronize_session=False))
    db.add(AuditLog(organization_id=principal.user.organization_id, actor_user_id=principal.user.id,
                    action="crm.activity.approved_and_created", entity_type="crm_activity",
                    entity_id=activity.id,
                    details={"action_id": action.id, "customer_id": customer.external_id,
                             "integration_mode": "simulated"}))
    db.commit()
    return {"message": "Simüle CRM aktivitesi onaylandı ve kaydedildi.",
            "integration_mode": "SIMULATED CRM — DATABASE BACKED",
            "action_id": action.id, "activity_id": activity.id}


def _approve_crm_task(db: Session, principal: AuthPrincipal, action: PendingAction,
                      now: datetime, calculated_hash: str) -> dict:
    if not has_permission(db, principal.user, "crm.task.create.approve"):
        raise HTTPException(status_code=403, detail="CRM görev onay yetkiniz yok.")
    customer_id = action.parameters.get("customer_id")
    customer = None
    if customer_id:
        customer = db.scalar(select(Customer).where(Customer.id == customer_id,
            Customer.organization_id == principal.user.organization_id))
        if not customer or not can_access_customer(db, principal.user, customer, "crm.task.read"):
            raise HTTPException(status_code=403, detail="Müşteri kapsamı için güncel görev yetkiniz yok.")
    try:
        due_at = datetime.fromisoformat(action.parameters["due_at"])
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=409, detail="Görev vadesi doğrulanamadı.") from exc
    claimed = db.execute(update(PendingAction).where(
        PendingAction.id == action.id, PendingAction.user_id == principal.user.id,
        PendingAction.approval_status == ApprovalStatus.PENDING,
        PendingAction.execution_status == ExecutionStatus.PENDING,
        PendingAction.expires_at > now, PendingAction.payload_hash == calculated_hash,
    ).values(approval_status=ApprovalStatus.APPROVED,
             execution_status=ExecutionStatus.RUNNING, approved_at=now)
      .execution_options(synchronize_session=False)).rowcount
    if claimed != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Bu işlem başka bir istek tarafından işlendi.")
    task = SalesTask(organization_id=principal.user.organization_id,
        customer_id=customer.id if customer else None, assigned_to_id=principal.user.id,
        created_by_id=principal.user.id, title=action.parameters["title"], due_at=due_at, status="open")
    db.add(task); db.flush()
    db.execute(update(PendingAction).where(PendingAction.id == action.id).values(
        approval_status=ApprovalStatus.EXECUTED, execution_status=ExecutionStatus.SUCCEEDED,
        executed_at=utcnow(), result_reference=task.id).execution_options(synchronize_session=False))
    db.add(AuditLog(organization_id=principal.user.organization_id, actor_user_id=principal.user.id,
        action="crm.task.approved_and_created", entity_type="sales_task", entity_id=task.id,
        details={"action_id": action.id, "customer_id": customer.external_id if customer else None,
                 "integration_mode": "simulated"}))
    db.commit()
    return {"message": "Simüle CRM görevi onaylandı ve kaydedildi.",
            "integration_mode": "SIMULATED CRM — DATABASE BACKED",
            "action_id": action.id, "task_id": task.id}


def _approve_simulated_mail(db: Session, principal: AuthPrincipal, action: PendingAction,
                            now: datetime, calculated_hash: str) -> dict:
    if not has_permission(db, principal.user, "mail.send.approve"):
        raise HTTPException(status_code=403, detail="Simüle e-posta onay yetkiniz yok.")
    thread = db.scalar(select(EmailThread).where(
        EmailThread.id == action.parameters.get("thread_id"),
        EmailThread.organization_id == principal.user.organization_id,
    ))
    account = db.scalar(select(EmailAccount).where(
        EmailAccount.id == action.parameters.get("account_id"),
        EmailAccount.organization_id == principal.user.organization_id,
    ))
    inbound = db.scalar(select(EmailMessage).where(
        EmailMessage.thread_id == action.parameters.get("thread_id"), EmailMessage.direction == "inbound"
    ).order_by(EmailMessage.sent_at.desc()).limit(1))
    recipient = action.parameters.get("recipient", "")
    if not thread or not account or not can_access_email_account(db, principal.user, account) or \
            account.id != thread.account_id or not inbound or \
            recipient != inbound.sender or not recipient.lower().endswith(".invalid"):
        raise HTTPException(status_code=403, detail="Onaylanan kurgusal e-posta alıcısı doğrulanamadı.")
    claimed = db.execute(update(PendingAction).where(
        PendingAction.id == action.id,
        PendingAction.user_id == principal.user.id,
        PendingAction.approval_status == ApprovalStatus.PENDING,
        PendingAction.execution_status == ExecutionStatus.PENDING,
        PendingAction.expires_at > now,
        PendingAction.payload_hash == calculated_hash,
    ).values(approval_status=ApprovalStatus.APPROVED,
             execution_status=ExecutionStatus.RUNNING, approved_at=now)
      .execution_options(synchronize_session=False)).rowcount
    if claimed != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Bu işlem başka bir istek tarafından işlendi.")
    outgoing = EmailMessage(thread_id=thread.id, sender=account.email_address,
        recipient=recipient, body=action.parameters["body"], sent_at=now,
        direction="outbound", status="simulated_sent")
    db.add(outgoing)
    thread.status = "simulated_sent"
    db.flush()
    report_id = action.parameters.get("report_id")
    if report_id:
        report = db.scalar(select(ReportArtifact).where(ReportArtifact.id == report_id,
            ReportArtifact.organization_id == principal.user.organization_id,
            ReportArtifact.owner_id == principal.user.id))
        if not report or report.file_size > 10_000_000:
            db.rollback()
            raise HTTPException(status_code=403, detail="Rapor eki paylaşım kapsamı dışında veya boyutu fazla.")
        try:
            resolve_report_file(report, get_settings())
        except (ValueError, FileNotFoundError) as exc:
            db.rollback()
            raise HTTPException(status_code=409, detail="Rapor eki artık kullanılamıyor.") from exc
        db.add(EmailAttachment(email_message_id=outgoing.id, report_artifact_id=report.id,
            filename=report.storage_reference, file_size=report.file_size))
    db.execute(update(PendingAction).where(PendingAction.id == action.id).values(
        approval_status=ApprovalStatus.EXECUTED, execution_status=ExecutionStatus.SUCCEEDED,
        executed_at=utcnow(), result_reference=outgoing.id).execution_options(synchronize_session=False))
    db.add(AuditLog(organization_id=principal.user.organization_id, actor_user_id=principal.user.id,
        action="mail.simulated_send.approved", entity_type="email_message", entity_id=outgoing.id,
        details={"action_id": action.id, "integration_mode": "simulated",
                 "recipient_domain": "invalid-demo-only"}))
    db.commit()
    return {"message": "Simüle e-posta kaydı onaylandı; dışarıya ileti gönderilmedi.",
            "integration_mode": "SIMULATED MAIL — DATABASE BACKED",
            "action_id": action.id, "message_id": outgoing.id}


def _approve_reminder(db: Session, principal: AuthPrincipal, action: PendingAction,
                      now: datetime, calculated_hash: str) -> dict:
    if not has_permission(db, principal.user, "reminder.approve"):
        raise HTTPException(status_code=403, detail="Hatırlatma onaylama yetkiniz yok.")
    operation = action.tool_identifier.removeprefix("reminder_")
    reminder = None
    if operation in {"update", "cancel"}:
        reminder = db.scalar(select(Reminder).where(Reminder.id == action.parameters.get("reminder_id"),
            Reminder.organization_id == principal.user.organization_id,
            Reminder.user_id == principal.user.id, Reminder.status.in_(["open", "notified"])))
        if not reminder:
            raise HTTPException(status_code=409, detail="Hatırlatma artık değiştirilebilir durumda değil.")
    elif operation == "create" and action.parameters.get("customer_id"):
        customer = db.scalar(select(Customer).where(
            Customer.id == action.parameters["customer_id"],
            Customer.organization_id == principal.user.organization_id))
        if not customer or not can_access_customer(db, principal.user, customer, "crm.read"):
            raise HTTPException(status_code=403,
                detail="Hatırlatma müşterisi artık erişim kapsamınızda değil.")
    claimed = db.execute(update(PendingAction).where(
        PendingAction.id == action.id, PendingAction.user_id == principal.user.id,
        PendingAction.approval_status == ApprovalStatus.PENDING,
        PendingAction.execution_status == ExecutionStatus.PENDING,
        PendingAction.expires_at > now, PendingAction.payload_hash == calculated_hash,
    ).values(approval_status=ApprovalStatus.APPROVED, execution_status=ExecutionStatus.RUNNING,
             approved_at=now).execution_options(synchronize_session=False)).rowcount
    if claimed != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Bu hatırlatma işlemi başka bir istek tarafından işlendi.")
    if operation == "create":
        due_at = datetime.fromisoformat(action.parameters["due_at"])
        reminder = Reminder(organization_id=principal.user.organization_id,
            user_id=principal.user.id, customer_id=action.parameters.get("customer_id"),
            title=action.parameters["title"], due_at=due_at, status="open")
        db.add(reminder); db.flush()
    elif operation == "update":
        reminder.title = action.parameters["title"]
        reminder.due_at = datetime.fromisoformat(action.parameters["due_at"])
        reminder.status = "open"
    elif operation == "cancel":
        reminder.status = "cancelled"
    else:
        db.rollback()
        raise HTTPException(status_code=409, detail="Hatırlatma işlemi desteklenmiyor.")
    db.execute(update(PendingAction).where(PendingAction.id == action.id).values(
        approval_status=ApprovalStatus.EXECUTED, execution_status=ExecutionStatus.SUCCEEDED,
        executed_at=utcnow(), result_reference=reminder.id).execution_options(synchronize_session=False))
    db.add(AuditLog(organization_id=principal.user.organization_id, actor_user_id=principal.user.id,
        action=f"reminder.{operation}.approved", entity_type="reminder", entity_id=reminder.id,
        details={"action_id": action.id, "integration_mode": "local"}))
    db.commit()
    return {"message": "Hatırlatma işlemi onaylandı.", "action_id": action.id,
            "reminder_id": reminder.id, "status": reminder.status, "integration_mode": "LOCAL"}


def _approve_whatsapp(db: Session, principal: AuthPrincipal, action: PendingAction,
                      now: datetime, calculated_hash: str) -> dict:
    from app.agents.whatsapp_tools import RECIPIENTS
    if principal.user.role != Role.EXECUTIVE or not has_permission(db, principal.user, "whatsapp.approve"):
        raise HTTPException(status_code=403, detail="Simüle WhatsApp işlemini onaylama yetkiniz yok.")
    recipient = RECIPIENTS.get(action.parameters.get("recipient_key"))
    if not recipient or recipient["label"] != action.parameters.get("recipient_label") or \
            recipient["phone"] != action.parameters.get("demo_phone"):
        raise HTTPException(status_code=403, detail="Kurgusal WhatsApp alıcısı doğrulanamadı.")
    report = None
    if action.parameters.get("report_id"):
        report = db.scalar(select(ReportArtifact).where(ReportArtifact.id == action.parameters["report_id"],
            ReportArtifact.organization_id == principal.user.organization_id,
            ReportArtifact.owner_id == principal.user.id))
        if not report or report.file_size > 10_000_000:
            raise HTTPException(status_code=403, detail="WhatsApp rapor eki paylaşım kapsamı dışında veya boyutu fazla.")
        try:
            resolve_report_file(report, get_settings())
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=409, detail="WhatsApp rapor eki artık kullanılamıyor.") from exc
    claimed = db.execute(update(PendingAction).where(
        PendingAction.id == action.id, PendingAction.user_id == principal.user.id,
        PendingAction.approval_status == ApprovalStatus.PENDING,
        PendingAction.execution_status == ExecutionStatus.PENDING,
        PendingAction.expires_at > now, PendingAction.payload_hash == calculated_hash,
    ).values(approval_status=ApprovalStatus.APPROVED, execution_status=ExecutionStatus.RUNNING,
             approved_at=now).execution_options(synchronize_session=False)).rowcount
    if claimed != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Bu simüle gönderim başka bir istek tarafından işlendi.")
    outbox = WhatsAppOutbox(organization_id=principal.user.organization_id, owner_id=principal.user.id,
        recipient_key=action.parameters["recipient_key"], recipient_label=recipient["label"],
        demo_phone=recipient["phone"], body=action.parameters["body"],
        report_artifact_id=report.id if report else None, status="simulated_sent",
        integration_mode="SIMULATED WHATSAPP")
    db.add(outbox); db.flush()
    db.execute(update(PendingAction).where(PendingAction.id == action.id).values(
        approval_status=ApprovalStatus.EXECUTED, execution_status=ExecutionStatus.SUCCEEDED,
        executed_at=utcnow(), result_reference=outbox.id).execution_options(synchronize_session=False))
    db.add(AuditLog(organization_id=principal.user.organization_id, actor_user_id=principal.user.id,
        action="whatsapp.simulated_send.approved", entity_type="whatsapp_outbox", entity_id=outbox.id,
        details={"action_id": action.id, "report_id": report.id if report else None,
                 "integration_mode": "simulated", "external_delivery": False}))
    db.commit()
    return {"message": "Yerel simüle WhatsApp outbox kaydı oluşturuldu; dışarıya ileti gönderilmedi.",
        "integration_mode": "SIMULATED WHATSAPP — NO EXTERNAL DELIVERY", "outbox_id": outbox.id,
        "action_id": action.id}


@router.post("/{action_id}/reject")
def reject_action(action_id: str, principal: AuthPrincipal = Depends(get_current_principal),
                  db: Session = Depends(get_db)) -> dict:
    action = _owned_action(db, principal, action_id)
    if action.approval_status != ApprovalStatus.PENDING or action.execution_status != ExecutionStatus.PENDING:
        raise HTTPException(status_code=409, detail="Bu işlem artık reddedilebilir durumda değil.")
    action.approval_status = ApprovalStatus.REJECTED
    action.execution_status = ExecutionStatus.CANCELLED
    db.add(AuditLog(organization_id=principal.user.organization_id, actor_user_id=principal.user.id,
                    action="crm.activity.rejected", entity_type="pending_action", entity_id=action.id, details={}))
    db.commit()
    return {"message": "İşlem reddedildi; CRM kaydı oluşturulmadı.", "action_id": action.id}
