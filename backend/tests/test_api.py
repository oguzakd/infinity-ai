from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_public_health_endpoint_discloses_only_generic_status():
    response = TestClient(app).get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_chat_endpoint_requires_authentication():
    response = TestClient(app).post("/api/v1/chat", json={"message": "Merhaba"})
    assert response.status_code == 401
