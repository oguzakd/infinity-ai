from __future__ import annotations

from datetime import timedelta
from hashlib import sha256

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    CustomerAssignment, CustomerVisit, EmailAccount, EmailThread, Invoice, ManagedDevice,
    Notification, PaymentStatus, Reminder, Role, SalesOpportunity, SalesTask,
    Shipment, StockRecord, User, utcnow,
)


def _fingerprint(kind: str, identifier: str) -> str:
    return sha256(f"{kind}:{identifier}".encode()).hexdigest()


def _add(db: Session, *, organization_id: str, user_id: str, agent: str, event_type: str,
         record_type: str, record_id: str, title: str, body: str, severity: str,
         fingerprint: str, metadata: dict | None = None) -> dict | None:
    duplicate = db.scalar(select(Notification.id).where(
        Notification.organization_id == organization_id, Notification.user_id == user_id,
        Notification.dedupe_fingerprint == fingerprint))
    if duplicate: return None
    event = Notification(organization_id=organization_id, user_id=user_id, title=title, body=body,
        source_agent=agent, event_type=event_type, related_record_type=record_type,
        related_record_id=record_id, severity=severity, dedupe_fingerprint=fingerprint,
        resolution_status="open", integration_mode="simulated", event_metadata=metadata or {})
    db.add(event)
    db.flush()
    return {"id": event.id, "organization_id": organization_id, "user_id": user_id,
            "title": title, "body": body, "event_type": event_type, "severity": severity,
            "integration_mode": "SIMULATED"}


def scan_notifications(db: Session, organization_id: str) -> list[dict]:
    """Deterministically detect demo conditions; never invokes an LLM."""
    now = utcnow()
    created: list[dict] = []
    tasks = db.scalars(select(SalesTask).where(SalesTask.organization_id == organization_id,
        SalesTask.status == "open", SalesTask.due_at < now).limit(100)).all()
    for row in tasks:
        item = _add(db, organization_id=organization_id, user_id=row.assigned_to_id,
            agent="crm_agent", event_type="crm_task_overdue", record_type="sales_task", record_id=row.id,
            title="CRM görevi gecikti", body=f"{row.title} görevinin vadesi geçti.", severity="high",
            fingerprint=_fingerprint("crm_task_overdue", row.id))
        if item: created.append(item)

    visits = db.scalars(select(CustomerVisit).where(CustomerVisit.organization_id == organization_id,
        CustomerVisit.status == "scheduled", CustomerVisit.scheduled_at >= now,
        CustomerVisit.scheduled_at <= now + timedelta(hours=24)).limit(100)).all()
    for row in visits:
        item = _add(db, organization_id=organization_id, user_id=row.owner_id,
            agent="crm_agent", event_type="customer_visit_upcoming", record_type="customer_visit", record_id=row.id,
            title="Yaklaşan müşteri ziyareti", body="Önümüzdeki 24 saat içinde planlı bir müşteri ziyareti var.",
            severity="medium", fingerprint=_fingerprint("customer_visit_upcoming", row.id))
        if item: created.append(item)

    stock = db.scalars(select(StockRecord).where(StockRecord.organization_id == organization_id,
        StockRecord.quantity <= StockRecord.critical_quantity).limit(100)).all()
    executives = db.scalars(select(User).where(User.organization_id == organization_id,
        User.role == Role.EXECUTIVE, User.is_active.is_(True))).all()
    for row in stock:
        for user in executives:
            item = _add(db, organization_id=organization_id, user_id=user.id,
                agent="erp_agent", event_type="critical_stock", record_type="stock_record", record_id=row.id,
                title="Kritik ürün stoğu", body=f"Stok seviyesi kritik eşikte veya altında: {row.quantity}.",
                severity="critical", fingerprint=_fingerprint("critical_stock", row.id))
            if item: created.append(item)

    receivables = db.scalars(select(Invoice).where(Invoice.organization_id == organization_id,
        Invoice.due_at < now, Invoice.payment_status.in_([PaymentStatus.UNPAID, PaymentStatus.PARTIAL,
                                                           PaymentStatus.OVERDUE])).limit(100)).all()
    for row in receivables:
        owners = db.scalars(select(CustomerAssignment.user_id).where(CustomerAssignment.customer_id == row.customer_id)).all()
        for user_id in set(owners):
            item = _add(db, organization_id=organization_id, user_id=user_id,
                agent="erp_agent", event_type="overdue_receivable", record_type="invoice", record_id=row.id,
                title="Vadesi geçen alacak", body="Müşterinizle ilişkili bir faturanın vadesi geçti.", severity="high",
                fingerprint=_fingerprint("overdue_receivable", row.id))
            if item: created.append(item)

    opportunities = db.scalars(select(SalesOpportunity).where(
        SalesOpportunity.organization_id == organization_id,
        SalesOpportunity.stage.not_in(["closed_won", "closed_lost"]),
        SalesOpportunity.expected_close_date <= (now + timedelta(days=7)).date()).limit(100)).all()
    for row in opportunities:
        item = _add(db, organization_id=organization_id, user_id=row.owner_id,
            agent="crm_agent", event_type="opportunity_followup", record_type="sales_opportunity", record_id=row.id,
            title="Satış fırsatı takip istiyor", body="Açık satış fırsatının beklenen kapanış tarihi yaklaşıyor.",
            severity="medium", fingerprint=_fingerprint("opportunity_followup", row.id))
        if item: created.append(item)

    shipments = db.scalars(select(Shipment).where(Shipment.organization_id == organization_id,
        Shipment.status == "delayed").limit(100)).all()
    for row in shipments:
        owners = db.scalars(select(CustomerAssignment.user_id).where(CustomerAssignment.customer_id == row.customer_id)).all()
        for user_id in set(owners):
            item = _add(db, organization_id=organization_id, user_id=user_id,
                agent="arvato_agent", event_type="shipment_delayed", record_type="shipment", record_id=row.id,
                title="Sevkiyat gecikti", body=f"{row.shipment_number} sevkiyatının teslimatı gecikmiş görünüyor.",
                severity="high", fingerprint=_fingerprint("shipment_delayed", row.id))
            if item: created.append(item)

    devices = db.scalars(select(ManagedDevice).where(ManagedDevice.organization_id == organization_id,
        ManagedDevice.status == "offline").limit(100)).all()
    for row in devices:
        recipients = [row.owner_id] if row.owner_id else [user.id for user in executives]
        for user_id in recipients:
            item = _add(db, organization_id=organization_id, user_id=user_id,
                agent="soti_agent", event_type="managed_device_offline", record_type="managed_device", record_id=row.id,
                title="Yönetilen cihaz çevrimdışı", body=f"{row.device_code} cihazı çevrimdışı görünüyor.",
                severity="medium", fingerprint=_fingerprint("managed_device_offline", row.id))
            if item: created.append(item)

    unanswered = db.scalars(select(EmailThread).join(EmailAccount, EmailAccount.id == EmailThread.account_id)
        .where(EmailThread.organization_id == organization_id, EmailThread.status == "unanswered").limit(100)).all()
    for row in unanswered:
        account = db.get(EmailAccount, row.account_id)
        if account:
            item = _add(db, organization_id=organization_id, user_id=account.owner_id,
                agent="mail_tracker", event_type="customer_email_unanswered", record_type="email_thread", record_id=row.id,
                title="Yanıt bekleyen müşteri e-postası", body="Bir kurgusal müşteri e-postası yanıt bekliyor.",
                severity="medium", fingerprint=_fingerprint("customer_email_unanswered", row.id))
            if item: created.append(item)

    due_reminders = db.scalars(select(Reminder).where(
        Reminder.organization_id == organization_id, Reminder.status == "open",
        Reminder.due_at <= now).limit(100)).all()
    for row in due_reminders:
        item = _add(db, organization_id=organization_id, user_id=row.user_id,
            agent="reminder_agent", event_type="personal_reminder_due", record_type="reminder", record_id=row.id,
            title="Hatırlatma zamanı geldi", body=row.title, severity="info",
            fingerprint=_fingerprint("personal_reminder_due", row.id))
        if item:
            row.status = "notified"
            created.append(item)
    db.commit()
    return created
