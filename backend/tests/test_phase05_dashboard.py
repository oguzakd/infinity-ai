def test_dashboard_returns_scoped_real_values_and_simulation_labels(client):
    login = client.post("/api/v1/auth/login", json={
        "email": "rep.001@infinity.demo", "password": "TestDemoPassword!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    response = client.get("/api/v1/dashboard/summary", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["order_summary"]["available"] is True
    assert "ödenmiş tutar veya muhasebeleşmiş gelir değildir" in body["metric_note"]
    assert body["open_opportunities"]["available"] is True
    assert body["offline_devices"] == {"available": False, "data": None}
    assert body["simulations"]["erp"] == "SIMULATED"


def test_dashboard_requires_authentication(client):
    assert client.get("/api/v1/dashboard/summary").status_code == 401


def test_auto_tts_selects_native_provider_for_supported_host(monkeypatch):
    from app.config import Settings
    from app.providers import speech

    settings = Settings(_env_file=None, voice_tts_provider="auto")
    monkeypatch.setattr(speech.sys, "platform", "win32")
    assert isinstance(speech.build_tts_provider(settings), speech.WindowsSapiTTSProvider)
    monkeypatch.setattr(speech.sys, "platform", "darwin")
    assert isinstance(speech.build_tts_provider(settings), speech.MacOSSayTTSProvider)
