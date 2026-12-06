from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.auth import AuthPrincipal, get_current_principal
from app.db.database import get_db
from app.db.models import (
    Customer, CustomerAssignment, EmailAccount, EmailMessage, EmailThread, ManagedDevice,
    Notification, Role, SalesTask, Shipment, StockRecord, utcnow,
)
from app.services.events import event_connections, ticket_store
from app.services.tracker import scan_notifications

router = APIRouter(tags=["notifications-and-events"])


class DemoEventInput(BaseModel):
    note: str = Field(default="Fictional demo control trigger", max_length=120)


def _notification_view(row: Notification) -> dict:
    return {"id": row.id, "title": row.title, "body": row.body, "is_read": row.is_read,
            "source_agent": row.source_agent, "event_type": row.event_type,
            "related_record_type": row.related_record_type, "related_record_id": row.related_record_id,
            "severity": row.severity, "resolution_status": row.resolution_status,
            "integration_mode": row.integration_mode.upper(), "metadata": row.event_metadata,
            "created_at": row.created_at.isoformat()}


@router.get("/api/v1/notifications")
def list_notifications(unread_only: bool = False, limit: int = Query(default=50, ge=1, le=100),
                       principal: AuthPrincipal = Depends(get_current_principal),
                       db: Session = Depends(get_db)) -> dict:
    query = select(Notification).where(Notification.organization_id == principal.user.organization_id,
                                       Notification.user_id == principal.user.id)
    if unread_only: query = query.where(Notification.is_read.is_(False))
    rows = db.scalars(query.order_by(Notification.created_at.desc()).limit(limit)).all()
    return {"notifications": [_notification_view(row) for row in rows],
            "unread_count": sum(not row.is_read for row in rows)}


@router.patch("/api/v1/notifications/{notification_id}/read")
def mark_read(notification_id: str, principal: AuthPrincipal = Depends(get_current_principal),
              db: Session = Depends(get_db)) -> dict:
    row = db.scalar(select(Notification).where(Notification.id == notification_id,
        Notification.organization_id == principal.user.organization_id,
        Notification.user_id == principal.user.id))
    if not row: raise HTTPException(status_code=404, detail="Bildirim bulunamadı.")
    row.is_read = True
    row.resolution_status = "read"
    db.commit(); db.refresh(row)
    return _notification_view(row)


@router.post("/api/v1/events/ticket")
async def create_event_ticket(principal: AuthPrincipal = Depends(get_current_principal)) -> dict:
    token, ttl = await ticket_store.issue(principal.user.id, principal.user.organization_id)
    return {"ticket": token, "expires_in_seconds": ttl, "single_use": True}


@router.websocket("/api/v1/events")
async def websocket_events(socket: WebSocket, ticket: str | None = None):
    identity = await ticket_store.consume(ticket)
    if not identity:
        await socket.close(code=4401, reason="Oturum bileti geçersiz veya süresi dolmuş.")
        return
    await event_connections.connect(socket, identity.user_id, identity.organization_id)
    try:
        while True:
            await socket.receive_text()
    except WebSocketDisconnect:
        await event_connections.disconnect(socket)


@router.post("/api/v1/demo/events/{event_type}")
async def trigger_demo_event(event_type: str, body: DemoEventInput,
                             principal: AuthPrincipal = Depends(get_current_principal),
                             db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> dict:
    if (not settings.demo_mode or settings.app_env not in {"development", "test", "production"}
            or (settings.app_env == "production" and not settings.demo_event_triggers_enabled)):
        raise HTTPException(status_code=404, detail="Demo olay denetleyicisi bu ortamda kullanılamaz.")
    if principal.user.role != Role.EXECUTIVE:
        raise HTTPException(status_code=403, detail="Demo olayını tetikleme yetkiniz yok.")
    org = principal.user.organization_id
    now = utcnow()
    changed = None
    if event_type == "overdue_task":
        changed = db.scalar(select(SalesTask).where(SalesTask.organization_id == org,
            SalesTask.status == "open").order_by(SalesTask.created_at).limit(1))
        if changed: changed.due_at = now - timedelta(minutes=5)
    elif event_type == "critical_stock":
        changed = db.scalar(select(StockRecord).where(StockRecord.organization_id == org)
                            .order_by(StockRecord.product_id).limit(1))
        if changed: changed.quantity = 0
    elif event_type == "delayed_shipment":
        changed = db.scalar(select(Shipment).where(Shipment.organization_id == org)
                            .order_by(Shipment.shipment_number).limit(1))
        if changed: changed.status, changed.expected_at = "delayed", now - timedelta(hours=1)
    elif event_type == "offline_device":
        changed = db.scalar(select(ManagedDevice).where(ManagedDevice.organization_id == org)
                            .order_by(ManagedDevice.device_code).limit(1))
        if changed: changed.status, changed.last_seen_at = "offline", now - timedelta(days=2)
    elif event_type == "customer_email":
        pair = db.execute(select(EmailAccount, Customer).join(CustomerAssignment,
            CustomerAssignment.user_id == EmailAccount.owner_id).join(Customer,
            Customer.id == CustomerAssignment.customer_id).where(
                EmailAccount.organization_id == org, Customer.organization_id == org
            ).order_by(EmailAccount.email_address).limit(1)).first()
        if pair:
            account, customer = pair
            thread = EmailThread(organization_id=org, customer_id=customer.id, account_id=account.id,
                subject="Simülasyon: müşteri dönüşü bekleniyor", status="unanswered")
            db.add(thread); db.flush()
            db.add(EmailMessage(thread_id=thread.id, sender="demo.musteri@ornek.invalid",
                recipient=account.email_address, body="Kurgusal kontrol merkezi olayı; dış sistemden gelmedi.",
                sent_at=now, direction="inbound", status="unanswered"))
            changed = thread
    else:
        raise HTTPException(status_code=422, detail="Desteklenen demo olay türü: overdue_task, critical_stock, delayed_shipment, offline_device, customer_email.")
    if not changed: raise HTTPException(status_code=404, detail="Tetiklenecek demo kaydı bulunamadı.")
    db.commit()
    notifications = scan_notifications(db, org)
    sent = 0
    for event in notifications:
        sent += await event_connections.publish_user(event["user_id"], event["organization_id"],
            {"type": "new_notification", "notification": {key: value for key, value in event.items()
             if key not in {"organization_id", "user_id"}}})
    return {"integration_mode": "SIMULATED", "event_type": event_type,
            "record_type": type(changed).__name__, "record_id": changed.id,
            "notifications_created": len(notifications), "websocket_deliveries": sent}
