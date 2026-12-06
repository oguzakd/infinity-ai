from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Literal

from pydantic import Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.contracts import StrictToolInput
from app.core.auth import AuthPrincipal
from app.db.models import (AuditLog, PendingAction, ReportArtifact, Role, ToolExecution,
                           User, WhatsAppOutbox, utcnow)
from app.services.permissions import has_permission
from app.config import get_settings
from app.services.reporting import resolve_report_file

RECIPIENTS = {
    "management_demo": {"label": "Kurgusal Demo Yönetimi", "phone": "+90 555 000 0101"},
    "field_demo": {"label": "Kurgusal Demo Saha Ekibi", "phone": "+90 555 000 0102"},
}


class PrepareInput(StrictToolInput):
    recipient_key: Literal["management_demo", "field_demo"]
    body: str = Field(min_length=2, max_length=2000)


class DocumentInput(PrepareInput):
    report_id: str = Field(min_length=1, max_length=80)


class ListInput(StrictToolInput):
    limit: int = Field(default=20, ge=1, le=50)


@dataclass(frozen=True)
class Spec:
    name: str
    model: type[StrictToolInput]
    handler: Any


def _hash(data: dict) -> str:
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True,
        separators=(",", ":")).encode()).hexdigest()


def _prepare(db: Session, principal: AuthPrincipal, values: dict, conversation_id: str | None,
             document: bool = False) -> dict:
    user = principal.user
    if user.role != Role.EXECUTIVE or not has_permission(db, user, "whatsapp.prepare"):
        return {"error": "Simüle WhatsApp hazırlama yalnızca yetkili yönetici hesabına açık."}
    recipient = RECIPIENTS[values["recipient_key"]]
    report = None
    if document:
        report = db.scalar(select(ReportArtifact).where(ReportArtifact.id == values["report_id"],
            ReportArtifact.organization_id == user.organization_id, ReportArtifact.owner_id == user.id))
        if not report:
            return {"error": "Rapor eki bulunamadı veya paylaşma yetkiniz yok."}
        try:
            resolve_report_file(report, get_settings())
        except (ValueError, FileNotFoundError):
            return {"error": "Rapor dosyası kullanılamıyor."}
        if report.file_size > 10_000_000:
            return {"error": "Belge en fazla 10 MB olabilir."}
    params = {"recipient_key": values["recipient_key"], "recipient_label": recipient["label"],
        "demo_phone": recipient["phone"], "body": values["body"].strip(),
        "report_id": report.id if report else None}
    key = _hash({"actor": user.id, "tool": "whatsapp_simulated_send", "parameters": params})
    existing = db.scalar(select(PendingAction).where(PendingAction.idempotency_key == key))
    if existing:
        return {"action_id": existing.id, "approval_status": existing.approval_status.value,
            "preview": existing.preview, "message": "Bu simüle gönderim için onay isteği zaten var."}
    action = PendingAction(organization_id=user.organization_id, user_id=user.id,
        conversation_id=conversation_id, tool_identifier="whatsapp_simulated_send", parameters=params,
        payload_hash=_hash(params), preview={"integration_mode": "SIMULATED WHATSAPP — NO EXTERNAL DELIVERY",
            "recipient": recipient["label"], "demo_phone": recipient["phone"], "body": params["body"],
            "attachment": {"report_id": report.id, "filename": report.storage_reference,
                           "file_size": report.file_size} if report else None,
            "notice": "Onay sonrası yalnızca yerel simüle outbox kaydı oluşur; WhatsApp gönderilmez."},
        required_permission="whatsapp.approve", idempotency_key=key,
        expires_at=utcnow()+timedelta(minutes=20))
    db.add(action); db.flush()
    db.add(AuditLog(organization_id=user.organization_id, actor_user_id=user.id,
        action="whatsapp.simulated_send.prepared", entity_type="pending_action", entity_id=action.id,
        details={"recipient_key": values["recipient_key"], "integration_mode": "simulated"}))
    db.commit()
    return {"action_id": action.id, "approval_status": action.approval_status.value,
        "preview": action.preview, "message": "Simüle WhatsApp işlemi onay bekliyor; harici gönderim yapılmadı."}


def build_whatsapp_registry(db: Session, principal: AuthPrincipal, execution_id: str,
                            message: str, agent_ids: set[str], conversation_id: str | None):
    if "whatsapp_agent" not in agent_ids or principal.user.role != Role.EXECUTIVE:
        return [], {}
    specs = [
        Spec("whatsapp_prepare_message", PrepareInput, lambda a: _prepare(db, principal, a.model_dump(), conversation_id)),
        Spec("whatsapp_prepare_document", DocumentInput, lambda a: _prepare(db, principal, a.model_dump(), conversation_id, True)),
        Spec("whatsapp_list_outbox", ListInput, lambda a: _list(db, principal.user, a)),
    ]
    from app.agents.registry import select_candidate_tools
    chosen = select_candidate_tools(message, "whatsapp_agent")
    schemas, handlers = [], {}
    for spec in specs:
        if spec.name not in chosen:
            continue
        schemas.append({"type": "function", "function": {"name": spec.name,
            "description": "Sadece kurgusal seçili alıcıya, dış gönderim yapmadan onay bekleyen WhatsApp simülasyonu hazırla.",
            "parameters": spec.model.model_json_schema()}})

        async def handler(_spec=spec, **raw):
            event = ToolExecution(agent_execution_id=execution_id, tool_identifier=_spec.name,
                parameters=raw, status="running", integration_mode="simulated", started_at=utcnow())
            db.add(event); db.flush()
            try:
                data = _spec.handler(_spec.model.model_validate(raw))
                event.status = "succeeded"; event.result = {"success": True, "data": data}
                event.completed_at = utcnow(); db.commit()
                return event.result
            except (ValidationError, ValueError) as exc:
                db.rollback()
                raise ValueError("Simüle WhatsApp alanları veya ek erişimi geçersiz.") from exc
        handlers[spec.name] = handler
    return schemas, handlers


def _list(db: Session, user: User, args: ListInput) -> dict:
    rows = db.scalars(select(WhatsAppOutbox).where(
        WhatsAppOutbox.organization_id == user.organization_id,
        WhatsAppOutbox.owner_id == user.id).order_by(WhatsAppOutbox.created_at.desc()).limit(args.limit)).all()
    return {"integration_mode": "SIMULATED WHATSAPP — NO EXTERNAL DELIVERY", "messages": [
        {"id": row.id, "recipient": row.recipient_label, "body": row.body,
         "report_id": row.report_artifact_id, "status": row.status,
         "created_at": row.created_at.isoformat()} for row in rows]}
