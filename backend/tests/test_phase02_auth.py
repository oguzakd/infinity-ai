from datetime import timedelta

import jwt
from sqlalchemy import select

from app.db.models import AuthSession, User, utcnow


def login(client, email="rep.001@infinity.demo", password="TestDemoPassword!"):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_demo_seed_counts_and_idempotency(db, test_settings):
    from app.db.seed import seed_demo_data
    from app.db.models import Customer, CRMActivity, User, KnowledgeDocument

    assert db.query(User).count() == 28
    assert db.query(Customer).count() == 150
    assert db.query(CRMActivity).count() == 320
    assert db.query(KnowledgeDocument).count() == 27
    summary = seed_demo_data(db, test_settings)
    assert summary["customers"] == 150
    assert summary["crm_activities"] == 320


def test_sqlite_foreign_keys_enabled(db):
    assert db.connection().exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1


def test_login_success_failure_and_me(client):
    success = login(client)
    assert success.status_code == 200
    payload = success.json()
    assert payload["user"]["role"] == "SALES_REPRESENTATIVE"
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {payload['access_token']}"}).json()["email"] == "rep.001@infinity.demo"
    assert login(client, password="incorrect password").status_code == 401
    assert login(client, email="missing@infinity.demo").status_code == 401


def test_unauthenticated_business_routes_are_rejected(client):
    assert client.get("/api/v1/crm/customers").status_code == 401
    assert client.post("/api/v1/chat", json={"message": "Merhaba"}).status_code == 401
    assert client.get("/api/v1/conversations").status_code == 401


def test_refresh_rotates_and_logout_revokes(client):
    initial = login(client).json()
    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": initial["refresh_token"]})
    assert refreshed.status_code == 200
    replacement = refreshed.json()
    assert replacement["refresh_token"] != initial["refresh_token"]
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": initial["refresh_token"]}).status_code == 401
    headers = {"Authorization": f"Bearer {replacement['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": replacement["refresh_token"]}).status_code == 401


def test_expired_access_token_rejected(client, db, test_settings):
    login(client)
    user = db.scalar(select(User).where(User.email == "rep.001@infinity.demo"))
    session = db.scalar(select(AuthSession).where(AuthSession.user_id == user.id))
    expired = jwt.encode({"sub": user.id, "sid": session.id, "typ": "access",
                          "iat": utcnow() - timedelta(hours=2), "exp": utcnow() - timedelta(hours=1)},
                         test_settings.jwt_secret_key, algorithm="HS256")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401
