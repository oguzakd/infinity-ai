from __future__ import annotations

from sqlalchemy.orm import Session

from app.agents.business_tools import build_business_registry
from app.agents.registry import select_candidate_agents, select_candidate_tools
from app.core.auth import AuthPrincipal
from app.services.crm import ARG_MODELS, TOOL_SCHEMAS, tool_registry as build_crm_registry
from app.services.permissions import has_permission
from app.agents.reporting_tools import build_reporting_registry
from app.agents.knowledge_tools import build_knowledge_registry
from app.agents.reminder_tools import build_reminder_registry
from app.agents.fleet_tools import build_fleet_registry
from app.agents.whatsapp_tools import build_whatsapp_registry


CRM_AGENT_TOOLS = set(ARG_MODELS)
CRM_SCHEMAS = {schema["function"]["name"]: schema for schema in TOOL_SCHEMAS}


def build_request_tools(db: Session, principal: AuthPrincipal, agent_execution_id: str,
                        conversation_id: str | None, message: str):
    selected = set(select_candidate_agents(message))
    schemas: list[dict] = []
    handlers: dict[str, object] = {}
    if "crm_agent" in selected and has_permission(db, principal.user, "crm.read"):
        crm_names = CRM_AGENT_TOOLS & select_candidate_tools(message, "crm_agent")
        crm_handlers = build_crm_registry(db, principal, agent_execution_id, conversation_id, crm_names)
        handlers.update(crm_handlers)
        schemas.extend(CRM_SCHEMAS[name] for name in sorted(crm_names))
    business_schemas, business_handlers = build_business_registry(
        db, principal, agent_execution_id, conversation_id, selected, message)
    schemas.extend(business_schemas)
    handlers.update(business_handlers)
    report_schemas, report_handlers = build_reporting_registry(
        db, principal, agent_execution_id, message, selected)
    schemas.extend(report_schemas)
    handlers.update(report_handlers)
    knowledge_requested = "infinity_orchestrator" in selected and any(term in message.casefold() for term in (
        "bilgi tabanı", "şirket politikası", "politika", "iade", "iskonto", "indirim kuralı",
        "çalışma prensibi", "müşteri ziyareti prosedürü", "ürün bilgisi", "knowledge"))
    knowledge_schemas, knowledge_handlers = build_knowledge_registry(
        db, principal, agent_execution_id, knowledge_requested)
    schemas.extend(knowledge_schemas)
    handlers.update(knowledge_handlers)
    reminder_schemas, reminder_handlers = build_reminder_registry(
        db, principal, agent_execution_id, message, selected, conversation_id)
    schemas.extend(reminder_schemas)
    handlers.update(reminder_handlers)
    fleet_schemas, fleet_handlers = build_fleet_registry(db, principal, agent_execution_id, message, selected)
    schemas.extend(fleet_schemas)
    handlers.update(fleet_handlers)
    whatsapp_schemas, whatsapp_handlers = build_whatsapp_registry(
        db, principal, agent_execution_id, message, selected, conversation_id)
    schemas.extend(whatsapp_schemas)
    handlers.update(whatsapp_handlers)
    return schemas, handlers, tuple(sorted(selected))
