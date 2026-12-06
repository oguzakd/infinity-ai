from datetime import timedelta

from sqlalchemy import select, func

from app.core.auth import AuthPrincipal
from app.core.security import hash_password
from app.db.models import (
    ApprovalStatus, AuditLog, CRMActivity, Customer, CustomerAssignment, Department,
    ExecutionStatus, Organization, PendingAction, Role, User, utcnow,
)
from app.services.crm import (
    ActivitiesArgs, CustomerIdArgs, PrepareActivityArgs, SearchCustomersArgs,
    crm_get_customer, crm_get_customer_activities, crm_search_customers,
    crm_prepare_create_activity,
)


def bearer(client, email="rep.001@infinity.demo"):
    response = client.post("/api/v1/auth/login", json={"email": email, "password": "TestDemoPassword!"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_representative_customer_ownership_and_director_department(client):
    rep_headers = bearer(client)
    assert client.get("/api/v1/crm/customers/CUS-001", headers=rep_headers).status_code == 200
    assert client.get("/api/v1/crm/customers/CUS-002", headers=rep_headers).status_code == 404
    own = client.get("/api/v1/crm/customers", headers=rep_headers).json()["customers"]
    assert own and all(customer["customer_id"] in {f"CUS-{number:03d}" for number in range(1, 151)
                                                     if (number - 1) % 24 == 0} for customer in own)
    director_headers = bearer(client, "director.marmara@infinity.demo")
    assert client.get("/api/v1/crm/customers/CUS-001", headers=director_headers).status_code == 200
    assert client.get("/api/v1/crm/customers/CUS-013", headers=director_headers).status_code == 404
    executive_headers = bearer(client, "ceo@infinity.demo")
    assert client.get("/api/v1/crm/customers/CUS-150", headers=executive_headers).status_code == 200
    assistant_headers = bearer(client, "assistant@infinity.demo")
    assert client.get("/api/v1/crm/customers/CUS-150", headers=assistant_headers).status_code == 200


def test_customer_activity_endpoint_reads_seeded_records(client):
    headers = bearer(client)
    response = client.get("/api/v1/crm/customers/CUS-001/activities", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["integration_mode"] == "SIMULATED CRM — DATABASE BACKED"
    assert body["activities"]


def test_cross_organization_customer_is_hidden(client, db):
    other = Organization(id="org-outsider-phase2", code="OUTSIDE-PHASE2", name="Başka Demo AŞ", is_demo=True)
    db.add(other)
    db.flush()
    outsider = User(id="user-outsider-phase2", organization_id=other.id, email="outsider@outside.demo",
                    full_name="Dış Organizasyon Kullanıcısı", password_hash=hash_password("TestDemoPassword!"),
                    role=Role.EXECUTIVE)
    db.add(outsider)
    db.commit()
    headers = bearer(client, outsider.email)
    assert client.get("/api/v1/crm/customers/CUS-001", headers=headers).status_code == 404


def test_conversation_persistence_and_owner_isolation(client, monkeypatch):
    from app.api import chat as chat_module
    from app.providers.base import ChatResponse

    class MockRouter:
        async def run_tools(self, request, registry, max_iterations):
            prompt = next(message.content for message in reversed(request.messages) if message.role == "user")
            return ChatResponse(provider="mock", model="mock-turkish-v1", content=f"Kalıcı demo yanıtı: {prompt}")

    monkeypatch.setattr(chat_module, "get_provider_router", lambda: MockRouter())
    headers = bearer(client)
    first = client.post("/api/v1/chat", headers=headers, json={"message": "İlk kayıtlı mesaj"})
    assert first.status_code == 200
    conversation_id = first.json()["conversation_id"]
    second = client.post("/api/v1/chat", headers=headers,
                         json={"conversation_id": conversation_id, "message": "İkinci kayıtlı mesaj"})
    assert second.status_code == 200
    stored = client.get(f"/api/v1/conversations/{conversation_id}", headers=headers).json()
    assert [message["role"] for message in stored["messages"]] == ["user", "assistant", "user", "assistant"]
    assert stored["messages"][-1]["provider"] == "mock"
    other_headers = bearer(client, "rep.002@infinity.demo")
    assert client.get(f"/api/v1/conversations/{conversation_id}", headers=other_headers).status_code == 404
    assert all(row["id"] != conversation_id for row in client.get("/api/v1/conversations", headers=other_headers).json()["conversations"])


def test_crm_tool_parameter_validation_and_scope(db):
    rep = db.scalar(select(User).where(User.email == "rep.001@infinity.demo"))
    own = crm_search_customers(db, rep, SearchCustomersArgs(limit=20))
    assert own["count"] == 7
    assert all(row["customer_id"] in {"CUS-001", "CUS-025", "CUS-049", "CUS-073", "CUS-097", "CUS-121", "CUS-145"}
               for row in own["customers"])
    assert crm_get_customer(db, rep, CustomerIdArgs(customer_id="CUS-002"))["error"]
    activities = crm_get_customer_activities(db, rep, ActivitiesArgs(customer_id="CUS-001", limit=5))
    assert len(activities["activities"]) <= 5


def test_pending_action_waits_for_approval_then_writes_once(client, db):
    headers = bearer(client)
    user = db.scalar(select(User).where(User.email == "rep.001@infinity.demo"))
    session = db.scalar(select(__import__("app.db.models", fromlist=["AuthSession"]).AuthSession)
                        .where(__import__("app.db.models", fromlist=["AuthSession"]).AuthSession.user_id == user.id))
    principal = AuthPrincipal(user=user, session=session)
    customer = db.scalar(select(Customer).where(Customer.external_id == "CUS-001"))
    before = db.scalar(select(func.count()).select_from(CRMActivity).where(CRMActivity.customer_id == customer.id))
    action_result = crm_prepare_create_activity(db, principal,
        PrepareActivityArgs(customer_id="CUS-001", activity_type="visit", subject="Örnek ziyaret planı",
                            description="Yalnızca onaydan sonra kaydedilecek."), None)
    action_id = action_result["action_id"]
    action = db.get(PendingAction, action_id)
    assert action.approval_status == ApprovalStatus.PENDING
    assert action_result["preview"]["integration_mode"] == "SIMULATED CRM — DATABASE BACKED"
    assert db.scalar(select(func.count()).select_from(CRMActivity).where(CRMActivity.customer_id == customer.id)) == before

    approved = client.post(f"/api/v1/crm/actions/{action_id}/approve", headers=headers)
    assert approved.status_code == 200
    assert approved.json()["integration_mode"] == "SIMULATED CRM — DATABASE BACKED"
    assert db.scalar(select(func.count()).select_from(CRMActivity).where(CRMActivity.customer_id == customer.id)) == before + 1
    assert client.post(f"/api/v1/crm/actions/{action_id}/approve", headers=headers).status_code == 409
    db.refresh(action)
    assert action.approval_status == ApprovalStatus.EXECUTED
    assert action.execution_status == ExecutionStatus.SUCCEEDED
    assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.entity_id == approved.json()["activity_id"])) == 1


def test_action_owner_cannot_be_replaced_and_expiry_is_enforced(client, db):
    rep = db.scalar(select(User).where(User.email == "rep.001@infinity.demo"))
    auth_session_cls = __import__("app.db.models", fromlist=["AuthSession"]).AuthSession
    session = db.scalar(select(auth_session_cls).where(auth_session_cls.user_id == rep.id))
    principal = AuthPrincipal(user=rep, session=session)
    action_result = crm_prepare_create_activity(db, principal,
        PrepareActivityArgs(customer_id="CUS-001", activity_type="call", subject="Süresi dolacak takip"), None)
    action = db.get(PendingAction, action_result["action_id"])
    other_headers = bearer(client, "rep.002@infinity.demo")
    assert client.post(f"/api/v1/crm/actions/{action.id}/approve", headers=other_headers).status_code == 404
    action.expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    headers = bearer(client)
    assert client.post(f"/api/v1/crm/actions/{action.id}/approve", headers=headers).status_code == 409
    db.refresh(action)
    assert action.approval_status == ApprovalStatus.EXPIRED
