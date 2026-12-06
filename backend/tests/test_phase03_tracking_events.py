from sqlalchemy import select, func

from app.db.models import Customer, EmailAccount, EmailMessage, EmailThread, Notification, Organization, utcnow
from app.services.events import EventConnections, ticket_store
from app.services.tracker import scan_notifications


def _headers(client, email="rep.001@infinity.demo"):
    response = client.post("/api/v1/auth/login", json={"email":email,"password":"TestDemoPassword!"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_tracker_creates_persistent_deduplicated_events(db):
    organization = db.scalar(select(Organization).where(Organization.code == "INFINITY-DEMO"))
    account = db.scalar(select(EmailAccount).where(EmailAccount.organization_id == organization.id).order_by(EmailAccount.email_address))
    customer = db.scalar(select(Customer).order_by(Customer.external_id).limit(1))
    extra_thread = EmailThread(organization_id=organization.id, customer_id=customer.id,
        account_id=account.id, subject="Tracker test unanswered thread", status="unanswered")
    db.add(extra_thread); db.flush()
    db.add(EmailMessage(thread_id=extra_thread.id, sender="tracker-test@fiction.invalid",
        recipient=account.email_address, body="Fictional tracker test", sent_at=utcnow(),
        direction="inbound", status="unanswered")); db.commit()
    before = db.scalar(select(func.count()).select_from(Notification))
    first = scan_notifications(db, organization.id)
    assert first
    event_types = {event["event_type"] for event in first}
    assert {"crm_task_overdue", "critical_stock", "shipment_delayed", "managed_device_offline",
            "customer_email_unanswered"}.issubset(event_types)
    persisted = db.scalar(select(func.count()).select_from(Notification))
    assert persisted == before + len(first)
    assert scan_notifications(db, organization.id) == []
    assert db.scalar(select(func.count()).select_from(Notification)) == persisted


def test_notifications_are_private_and_mark_read(client, db):
    organization = db.scalar(select(Organization).where(Organization.code == "INFINITY-DEMO"))
    scan_notifications(db, organization.id)
    own_headers = _headers(client)
    response = client.get("/api/v1/notifications", headers=own_headers)
    assert response.status_code == 200
    assert response.json()["notifications"]
    notification_id = response.json()["notifications"][0]["id"]
    other_headers = _headers(client, "rep.002@infinity.demo")
    assert all(item["id"] != notification_id for item in
               client.get("/api/v1/notifications", headers=other_headers).json()["notifications"])
    marked = client.patch(f"/api/v1/notifications/{notification_id}/read", headers=own_headers)
    assert marked.status_code == 200 and marked.json()["is_read"] is True
    assert client.patch(f"/api/v1/notifications/{notification_id}/read", headers=other_headers).status_code == 404


def test_demo_control_requires_executive_and_updates_seeded_record(client, db):
    rep_headers = _headers(client)
    assert client.post("/api/v1/demo/events/critical_stock", headers=rep_headers, json={}).status_code == 403
    exec_headers = _headers(client, "ceo@infinity.demo")
    response = client.post("/api/v1/demo/events/critical_stock", headers=exec_headers, json={})
    assert response.status_code == 200
    assert response.json()["integration_mode"] == "SIMULATED"
    assert db.scalar(select(func.count()).select_from(Notification).where(
        Notification.event_type == "critical_stock")) >= 1


async def test_ticket_is_single_use_and_events_are_user_scoped():
    token, _ = await ticket_store.issue("user-1", "org-1")
    ticket = await ticket_store.consume(token)
    assert ticket and ticket.user_id == "user-1"
    assert await ticket_store.consume(token) is None

    class FakeSocket:
        def __init__(self): self.accepted = False; self.events = []
        async def accept(self): self.accepted = True
        async def send_json(self, event): self.events.append(event)

    manager = EventConnections()
    first, second = FakeSocket(), FakeSocket()
    await manager.connect(first, "user-1", "org-1")
    await manager.connect(second, "user-2", "org-1")
    assert await manager.publish_user("user-1", "org-1", {"type":"new_notification"}) == 1
    assert first.events == [{"type":"new_notification"}]
    assert second.events == []
