from datetime import date
from datetime import datetime, timedelta
import io
import wave
from pathlib import Path

from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy import select

from app.agents.runtime import build_request_tools
from app.config import Settings, get_settings
from app.core.auth import AuthPrincipal
from app.db.models import AgentExecution, AuthSession, KnowledgeDocument, ReportArtifact, User, utcnow
from app.services.knowledge import get_knowledge_document, search_knowledge
from app.services.reporting import generate_report, resolve_report_file


def _principal(db, email="rep.001@infinity.demo"):
    user = db.scalar(select(User).where(User.email == email))
    session = db.scalar(select(AuthSession).where(AuthSession.user_id == user.id)
                        .order_by(AuthSession.created_at.desc()))
    return AuthPrincipal(user=user, session=session)


def test_reporting_generates_readable_turkish_pdf_and_valid_xlsx(db, tmp_path):
    principal = _principal(db)
    settings = Settings(_env_file=None, app_env="test", demo_mode=True,
        jwt_secret_key="phase04-test-signing-secret-0123456789",
        report_storage_path=str(tmp_path), max_report_range_days=366)
    pdf = generate_report(db, principal.user, "sales", "pdf", date(2026, 1, 1), date(2026, 12, 31), settings=settings)
    xlsx = generate_report(db, principal.user, "sales", "xlsx", date(2026, 1, 1), date(2026, 12, 31), settings=settings)
    pdf_path = resolve_report_file(pdf, settings)
    xlsx_path = resolve_report_file(xlsx, settings)
    assert pdf.file_size > 3000 and pdf_path.read_bytes().startswith(b"%PDF-")
    extracted = " ".join(page.extract_text() or "" for page in PdfReader(str(pdf_path)).pages)
    assert "INFINITY AI" in extracted
    assert "Yönetici Özeti" in extracted
    assert "SIMULATED" in extracted
    workbook = load_workbook(xlsx_path, data_only=False)
    assert {"Özet", "Sipariş Detayı", "Fatura Detayı", "Açık Fırsatlar"}.issubset(workbook.sheetnames)
    assert workbook["Sipariş Detayı"]["G2"].data_type == "n"
    assert any(cell.data_type == "f" for row in workbook["Sipariş Detayı"].iter_rows() for cell in row)
    assert db.scalar(select(ReportArtifact).where(ReportArtifact.id == pdf.id)).owner_id == principal.user.id


def test_report_file_reference_rejects_traversal(db, tmp_path):
    principal = _principal(db)
    settings = Settings(_env_file=None, app_env="test", demo_mode=True,
        jwt_secret_key="phase04-test-signing-secret-0123456789", report_storage_path=str(tmp_path))
    report = generate_report(db, principal.user, "customer", "xlsx", date(2026, 1, 1), date(2026, 12, 31), settings=settings)
    report.storage_reference = "../../outside.xlsx"
    db.commit()
    try:
        resolve_report_file(report, settings)
    except ValueError:
        pass
    else:
        raise AssertionError("Path traversal report reference was accepted")


def test_knowledge_retrieval_respects_owner_and_returns_source_citations(db):
    principal = _principal(db)
    executive = db.scalar(select(User).where(User.email == "ceo@infinity.demo"))
    private = KnowledgeDocument(organization_id=executive.organization_id, owner_id=executive.id,
        title="Gizli Kişisel Belge", content="Gizli yatırım şifresi kurgusal deneme metni.", access_scope="private")
    db.add(private); db.commit(); db.refresh(private)
    results = search_knowledge(db, principal.user, "iade politikası")
    assert results["results"]
    detailed_policy = next(row for row in results["results"] if row["title"] == "Kurgusal İade Politikası")
    assert detailed_policy["source_reference"].startswith("Kurgusal İade Politikası")
    assert all(row["title"] != private.title for row in search_knowledge(db, principal.user, "gizli yatırım")["results"])
    assert get_knowledge_document(db, principal.user, private.id) is None


async def test_chat_runtime_includes_permission_filtered_knowledge_tools(db):
    principal = _principal(db)
    execution = AgentExecution(organization_id=principal.user.organization_id, user_id=principal.user.id,
        agent_identifier="infinity_orchestrator", correlation_id="phase04-knowledge-execution",
        status="running", integration_mode="local", parameters={}, started_at=utcnow())
    db.add(execution); db.commit(); db.refresh(execution)
    schemas, handlers, selected = build_request_tools(db, principal, execution.id, None,
        "Kurgusal iade politikasını bilgi tabanında ara.")
    names = {row["function"]["name"] for row in schemas}
    assert {"knowledge_search", "knowledge_get_document"}.issubset(names)
    assert "infinity_orchestrator" in selected
    result = await handlers["knowledge_search"](query="iade politikası")
    assert result["success"] is True
    assert result["data"]["results"][0]["title"] == "Kurgusal İade Politikası"


def test_reports_api_requires_owner_scope(client, db, tmp_path):
    from app.config import get_settings
    from app.main import app

    settings = Settings(_env_file=None, app_env="test", demo_mode=True,
        jwt_secret_key="phase04-test-signing-secret-0123456789", report_storage_path=str(tmp_path))
    app.dependency_overrides[get_settings] = lambda: settings
    login = client.post("/api/v1/auth/login", json={"email": "rep.001@infinity.demo", "password": "TestDemoPassword!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    response = client.post("/api/v1/reports?report_type=sales", headers=headers,
        json={"file_format": "pdf", "date_from": "2026-01-01", "date_to": "2026-12-31"})
    assert response.status_code == 200
    report = response.json()["report"]
    download = client.get(report["download_url"], headers=headers)
    assert download.status_code == 200 and download.content.startswith(b"%PDF-")
    other = client.post("/api/v1/auth/login", json={"email": "rep.002@infinity.demo", "password": "TestDemoPassword!"})
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get(report["download_url"], headers=other_headers).status_code == 404


def test_reminder_create_requires_approval_and_is_idempotent(client, db):
    login = client.post("/api/v1/auth/login", json={"email": "rep.001@infinity.demo", "password": "TestDemoPassword!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    due = (datetime.now().astimezone() + timedelta(days=1)).isoformat()
    prepared = client.post("/api/v1/reminders/prepare", headers=headers,
        json={"title": "Faz04 müşteri araması", "due_at": due})
    assert prepared.status_code == 200
    action_id = prepared.json()["action_id"]
    from app.db.models import PendingAction, Reminder
    action = db.get(PendingAction, action_id)
    assert action.approval_status.value == "pending"
    assert db.scalar(select(Reminder).where(Reminder.title == "Faz04 müşteri araması")) is None
    approved = client.post(f"/api/v1/crm/actions/{action_id}/approve", headers=headers)
    assert approved.status_code == 200
    reminder_id = approved.json()["reminder_id"]
    assert client.post(f"/api/v1/crm/actions/{action_id}/approve", headers=headers).status_code == 409
    assert db.scalar(select(Reminder).where(Reminder.id == reminder_id)).status == "open"
    assert client.get("/api/v1/reminders", headers=headers).status_code == 200
    assert client.post(f"/api/v1/reminders/{reminder_id}/complete", headers=headers).json()["status"] == "completed"


def test_reminder_customer_scope_is_rechecked_at_approval(client, db):
    from app.db.models import Customer, CustomerAssignment, PendingAction, Reminder

    login = client.post("/api/v1/auth/login", json={"email": "rep.001@infinity.demo", "password": "TestDemoPassword!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assignment = db.scalar(select(CustomerAssignment).where(CustomerAssignment.user_id == login.json()["user"]["id"]))
    customer = db.get(Customer, assignment.customer_id)
    due = (datetime.now().astimezone() + timedelta(days=1)).isoformat()
    prepared = client.post("/api/v1/reminders/prepare", headers=headers,
        json={"title": "Erişim değişikliği testi", "due_at": due, "customer_id": customer.external_id})
    assert prepared.status_code == 200
    action_id = prepared.json()["action_id"]
    db.delete(assignment)
    db.commit()

    approved = client.post(f"/api/v1/crm/actions/{action_id}/approve", headers=headers)
    assert approved.status_code == 403
    assert db.get(PendingAction, action_id).approval_status.value == "pending"
    assert db.scalar(select(Reminder).where(Reminder.title == "Erişim değişikliği testi")) is None
    db.add(CustomerAssignment(id=f"restore-{customer.id}-{login.json()['user']['id']}",
        customer_id=customer.id, user_id=login.json()["user"]["id"]))
    db.commit()


def test_reminder_runtime_has_typed_approval_tools(db):
    principal = _principal(db)
    execution = AgentExecution(organization_id=principal.user.organization_id, user_id=principal.user.id,
        agent_identifier="reminder_agent", correlation_id="phase04-reminder-execution",
        status="running", integration_mode="local", parameters={}, started_at=utcnow())
    db.add(execution); db.commit(); db.refresh(execution)
    schemas, handlers, selected = build_request_tools(db, principal, execution.id, None,
        "Yarın saat 15:00 için hatırlatma oluştur")
    names = {row["function"]["name"] for row in schemas}
    assert "reminder_prepare_create" in names and "reminder_agent" in selected


def test_turkish_inflected_activity_prepare_routes_to_write_preview(db):
    principal = _principal(db)
    execution = AgentExecution(organization_id=principal.user.organization_id, user_id=principal.user.id,
        agent_identifier="crm_agent", correlation_id="phase04-crm-inflection",
        status="running", integration_mode="local", parameters={}, started_at=utcnow())
    db.add(execution); db.commit(); db.refresh(execution)
    schemas, _, _ = build_request_tools(db, principal, execution.id, None,
        "CRM'de müşteri için arama aktivitesi hazırla")
    assert "crm_prepare_create_activity" in {row["function"]["name"] for row in schemas}


def test_reporting_request_for_both_formats_exposes_both_file_tools():
    from app.agents.registry import select_candidate_tools
    assert select_candidate_tools("Kasım 2026 satış raporunu PDF ve Excel hazırla", "reporting_agent") == {
        "reporting_generate_sales_pdf", "reporting_generate_sales_excel"}


def test_due_reminder_notification_is_persistent_and_deduplicated(db):
    from app.db.models import Notification, Reminder
    from app.services.tracker import scan_notifications
    principal = _principal(db)
    reminder = Reminder(organization_id=principal.user.organization_id, user_id=principal.user.id,
        title="Faz04 tekrar etmeyen bildirim", due_at=utcnow()-timedelta(minutes=1), status="open")
    db.add(reminder); db.commit(); db.refresh(reminder)
    first = scan_notifications(db, principal.user.organization_id)
    second = scan_notifications(db, principal.user.organization_id)
    rows = db.scalars(select(Notification).where(Notification.related_record_id == reminder.id)).all()
    assert len(first) >= 1 and second == []
    assert len(rows) == 1 and rows[0].event_type == "personal_reminder_due"
    assert db.get(Reminder, reminder.id).status == "notified"


async def test_fleet_tools_are_registered_scoped_and_marked_simulated(db):
    from app.agents.fleet_tools import _haversine
    principal = _principal(db, "ceo@infinity.demo")
    execution = AgentExecution(organization_id=principal.user.organization_id, user_id=principal.user.id,
        agent_identifier="vehicle_agent", correlation_id="phase04-fleet-tools",
        status="running", integration_mode="local", parameters={}, started_at=utcnow())
    db.add(execution); db.commit(); db.refresh(execution)
    schemas, handlers, selected = build_request_tools(db, principal, execution.id, None,
        "Araç filosu listesi ve kayıtlı araç konum geçmişi")
    names = {row["function"]["name"] for row in schemas}
    assert {"vehicle_list", "vehicle_get_location_history"}.issubset(names)
    assert "vehicle_agent" in selected
    result = await handlers["vehicle_list"](limit=2)
    assert result["success"] and result["data"]["integration_mode"] == "SIMULATED VEHICLE RECORDS"
    assert len(result["data"]["vehicles"]) == 2
    assert 300 < _haversine((41.0082, 28.9784), (39.9334, 32.8597)) < 400


async def test_location_customer_access_filtering_and_distance_tools(db):
    principal = _principal(db)
    execution = AgentExecution(organization_id=principal.user.organization_id, user_id=principal.user.id,
        agent_identifier="location_agent", correlation_id="phase04-location-tools",
        status="running", integration_mode="local", parameters={}, started_at=utcnow())
    db.add(execution); db.commit(); db.refresh(execution)
    schemas, handlers, selected = build_request_tools(db, principal, execution.id, None,
        "İstanbul ile Ankara arasındaki kuş uçuşu mesafeyi hesapla")
    assert "location_agent" in selected
    assert "location_calculate_distance" in {row["function"]["name"] for row in schemas}
    result = await handlers["location_calculate_distance"](from_city="İstanbul", to_city="Ankara")
    assert result["success"] and 300 < result["data"]["straight_line_km"] < 400
    assert result["data"]["travel_time"] is None


def test_voice_mock_transcription_tts_and_invalid_upload(client):
    from app.config import get_settings
    from app.main import app
    settings = Settings(_env_file=None, app_env="test", demo_mode=True,
        jwt_secret_key="phase04-test-signing-secret-0123456789", voice_stt_provider="mock",
        voice_tts_provider="mock")
    app.dependency_overrides[get_settings] = lambda: settings
    login = client.post("/api/v1/auth/login", json={"email": "rep.001@infinity.demo", "password": "TestDemoPassword!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\x00\x00" * 3200)
    wav_bytes = buffer.getvalue()
    transcript = client.post("/api/v1/voice/transcribe", headers=headers,
        files={"file": ("spoken.wav", wav_bytes, "audio/wav")})
    assert transcript.status_code == 200
    assert transcript.json()["text"].startswith("[MOCK]")
    assert transcript.json()["integration_mode"] == "LOCAL MOCK"
    invalid = client.post("/api/v1/voice/transcribe", headers=headers,
        files={"file": ("spoken.mp3", b"fake", "audio/mpeg")})
    assert invalid.status_code == 415
    speech = client.post("/api/v1/voice/synthesize", headers=headers, json={"text": "Merhaba"})
    assert speech.status_code == 200 and speech.content.startswith(b"RIFF")


async def test_report_mail_and_whatsapp_attachments_are_approval_gated(client, db, tmp_path, monkeypatch):
    from app.db.models import EmailAccount, EmailAttachment, EmailThread, PendingAction, WhatsAppOutbox
    from app.services.reporting import generate_report
    principal = _principal(db, "ceo@infinity.demo")
    settings = Settings(_env_file=None, app_env="test", demo_mode=True,
        jwt_secret_key="phase04-test-signing-secret-0123456789", report_storage_path=str(tmp_path))
    monkeypatch.setattr("app.agents.business_tools.get_settings", lambda: settings)
    monkeypatch.setattr("app.api.actions.get_settings", lambda: settings)
    monkeypatch.setattr("app.agents.whatsapp_tools.get_settings", lambda: settings)
    report = generate_report(db, principal.user, "sales", "pdf", date(2026, 11, 1), date(2026, 11, 30), settings=settings)
    thread = db.scalar(select(EmailThread).join(EmailAccount).where(
        EmailAccount.organization_id == principal.user.organization_id).limit(1))
    assert thread is not None

    execution = AgentExecution(organization_id=principal.user.organization_id, user_id=principal.user.id,
        agent_identifier="mail_builder", correlation_id="phase04-mail-attachment",
        status="running", integration_mode="simulated", parameters={}, started_at=utcnow())
    db.add(execution); db.commit(); db.refresh(execution)
    _, handlers, _ = build_request_tools(db, principal, execution.id, None, "E-posta taslağı hazırla")
    draft = await handlers["mail_prepare_reply"](thread_id=thread.id, body="Raporu inceleyin.", report_id=report.id)
    assert draft["success"] and draft["data"]["approval_status"] == "pending"
    mail_action_id = draft["data"]["action_id"]

    whats_execution = AgentExecution(organization_id=principal.user.organization_id, user_id=principal.user.id,
        agent_identifier="whatsapp_agent", correlation_id="phase04-wa-attachment",
        status="running", integration_mode="simulated", parameters={}, started_at=utcnow())
    db.add(whats_execution); db.commit(); db.refresh(whats_execution)
    _, whats_handlers, _ = build_request_tools(db, principal, whats_execution.id, None,
        "WhatsApp ile rapor belgesini demo yönetimine ilet")
    prepared = await whats_handlers["whatsapp_prepare_document"](
        recipient_key="management_demo", body="Kasım satış raporu", report_id=report.id)
    assert prepared["success"] and prepared["data"]["approval_status"] == "pending"
    whats_action_id = prepared["data"]["action_id"]

    login = client.post("/api/v1/auth/login", json={"email": "ceo@infinity.demo", "password": "TestDemoPassword!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.post(f"/api/v1/crm/actions/{mail_action_id}/approve", headers=headers).status_code == 200
    assert client.post(f"/api/v1/crm/actions/{whats_action_id}/approve", headers=headers).status_code == 200
    assert db.scalar(select(EmailAttachment).where(EmailAttachment.report_artifact_id == report.id)) is not None
    assert db.scalar(select(WhatsAppOutbox).where(WhatsAppOutbox.report_artifact_id == report.id,
        WhatsAppOutbox.integration_mode == "SIMULATED WHATSAPP")) is not None
    assert db.get(PendingAction, whats_action_id).approval_status.value == "executed"
