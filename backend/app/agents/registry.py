from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AgentExecution, ToolExecution, User
from app.services.permissions import has_permission


TOOL_AGENT = {
    "knowledge_search": "infinity_orchestrator", "knowledge_get_document": "infinity_orchestrator",
    "crm_search_customers": "crm_agent", "crm_get_customer": "crm_agent",
    "crm_get_customer_activities": "crm_agent", "crm_get_open_opportunities": "crm_agent",
    "crm_get_my_tasks": "crm_agent", "crm_prepare_create_activity": "crm_agent",
    "crm_get_overdue_tasks": "crm_agent", "crm_get_upcoming_visits": "crm_agent",
    "crm_get_sales_pipeline": "crm_agent", "crm_prepare_create_task": "crm_agent",
    "erp_get_critical_stock": "erp_agent", "erp_get_orders": "erp_agent",
    "erp_get_overdue_receivables": "erp_agent", "erp_get_sales_summary": "erp_agent",
    "mail_get_unanswered": "mail_tracker", "mail_search": "mail_tracker",
    "mail_get_thread": "mail_tracker", "mail_prepare_reply": "mail_builder",
    "mail_list_drafts": "mail_builder",
}


@dataclass(frozen=True)
class AgentDefinition:
    identifier: str
    display_name: str
    description: str
    tool_names: tuple[str, ...]
    required_permissions: tuple[str, ...]
    integration_mode: str
    capability_status: str


AGENTS: tuple[AgentDefinition, ...] = (
    AgentDefinition("infinity_orchestrator", "Infinity Orchestrator", "Talebi analiz eder, yetkili araçları ve şirket bilgi kaynaklarını seçer.",
        ("knowledge_search", "knowledge_get_document"), ("knowledge.read",), "LOCAL", "ready"),
    AgentDefinition("mail_tracker", "Mail Takip", "Kurgusal e-posta kayıtlarında takip gerektiren mesajları bulur.", ("mail_get_unanswered", "mail_search", "mail_get_thread"), ("mail.read",), "SIMULATED", "partial"),
    AgentDefinition("mail_builder", "Mail Taslak ve Gönderim", "Kurgusal e-posta taslağı hazırlar; gönderim simülasyonu onay gerektirir.", ("mail_prepare_reply", "mail_list_drafts"), ("mail.send.prepare", "mail.read"), "SIMULATED", "partial"),
    AgentDefinition("crm_agent", "CRM", "Yetki kapsamındaki müşteri ve satış kayıtlarını okur, CRM işlemi hazırlar.", ("crm_search_customers", "crm_get_customer", "crm_get_customer_activities", "crm_get_open_opportunities", "crm_get_my_tasks", "crm_get_overdue_tasks", "crm_get_upcoming_visits", "crm_get_sales_pipeline", "crm_prepare_create_activity", "crm_prepare_create_task"), ("crm.read",), "SIMULATED", "partial"),
    AgentDefinition("erp_agent", "ERP", "Kurgusal stok, sipariş ve alacak kayıtlarını hesaplar.", ("erp_get_critical_stock", "erp_get_orders", "erp_get_overdue_receivables", "erp_get_sales_summary"), ("erp.read",), "SIMULATED", "partial"),
    AgentDefinition("location_agent", "Konum ve Mesafe", "Kurgusal şehir merkezlerinden Haversine mesafeleri; gerçek GPS yok.", ("location_get_current_demo_location", "location_get_customer_location", "location_find_nearby_customers", "location_calculate_distance", "location_suggest_customer_visit"), ("location.read",), "SIMULATED", "partial"),
    AgentDefinition("vehicle_agent", "Araç Takip", "Kurgusal araç durumu ve örneklenmiş konum geçmişi.", ("vehicle_list", "vehicle_get_status", "vehicle_get_location", "vehicle_get_location_history", "vehicle_get_alerts"), ("vehicle.read",), "SIMULATED", "partial"),
    AgentDefinition("arvato_agent", "Sevkiyat Takip", "Yetki kapsamındaki simüle sevkiyat durumu ve gecikmeleri.", ("arvato_get_shipment", "arvato_get_customer_shipments", "arvato_get_delayed_shipments", "arvato_get_delivery_status"), ("shipment.read",), "SIMULATED", "partial"),
    AgentDefinition("soti_agent", "Cihaz Yönetimi", "Kurgusal yönetilen cihaz durum ve temas zamanı.", ("soti_list_devices", "soti_get_device_status", "soti_get_offline_devices", "soti_get_device_alerts"), ("mdm.read",), "SIMULATED", "partial"),
    AgentDefinition("whatsapp_agent", "WhatsApp", "Kurgusal yönetici alıcılarına onaylı yerel simüle mesaj ve rapor eki.", ("whatsapp_prepare_message", "whatsapp_prepare_document", "whatsapp_list_outbox"), ("whatsapp.prepare", "whatsapp.approve"), "SIMULATED", "partial"),
    AgentDefinition("reporting_agent", "Raporlama", "Yetkili veriden gerçek PDF ve Excel raporları üretir.",
        ("reporting_get_sales_summary", "reporting_get_sales_comparison",
         "reporting_get_representative_performance", "reporting_get_customer_summary",
         "reporting_get_daily_briefing", "reporting_generate_sales_pdf",
         "reporting_generate_sales_excel", "reporting_generate_customer_report",
         "reporting_generate_daily_briefing_report"), ("reports.read",), "LOCAL", "ready"),
    AgentDefinition("reminder_agent", "Hatırlatmalar", "Kişisel hatırlatma ve zamanlanmış bildirimler.", ("reminder_list", "reminder_prepare_create", "reminder_prepare_update", "reminder_prepare_cancel"), ("reminder.read", "reminder.prepare"), "LOCAL", "ready"),
)
BY_ID = {agent.identifier: agent for agent in AGENTS}


def select_candidate_agents(message: str) -> tuple[str, ...]:
    """Deterministic keyword routing; only relevant capability schemas are sent to the model."""
    text = message.casefold()
    selected: set[str] = set()
    crm_terms = ("crm", "fırsat", "satış", "görev", "ziyaret", "aktivite", "müşterileri listele", "müşteri ara")
    erp_terms = ("erp", "sipariş", "stok", "ürün", "fatura", "alacak", "tahsilat", "bekleyen sipariş", "kritik stok")
    mail_terms = ("mail", "e-posta", "eposta", "e posta", "mailler", "maili", "yanıtla", "cevap", "ileti", "yazışma")
    wants_mail = any(term in text for term in mail_terms)
    if any(term in text for term in crm_terms) or (not wants_mail and "müşteri" in text):
        selected.add("crm_agent")
    if any(term in text for term in erp_terms): selected.add("erp_agent")
    if any(term in text for term in mail_terms): selected.add("mail_tracker")
    if any(term in text for term in ("hatırlatma", "hatirlatma", "reminder", "beni uyar", "alarm kur")):
        selected.add("reminder_agent")
    if any(term in text for term in ("konum", "mesafe", "yakın müşteri", "ziyaret rotası")):
        selected.add("location_agent")
    if any(term in text for term in ("araç", "arac", "plaka", "araç filosu")):
        selected.add("vehicle_agent")
    if any(term in text for term in ("sevkiyat", "kargo", "teslimat", "arvato")):
        selected.add("arvato_agent")
    if any(term in text for term in ("cihaz", "mdm", "soti", "çevrimdışı cihaz")):
        selected.add("soti_agent")
    if any(term in text for term in ("whatsapp", "whats app", "wa mesajı")):
        selected.add("whatsapp_agent")
    if any(term in text for term in ("taslak", "tasla", "mail hazırla", "cevap taslağı", "yanıt taslağı")):
        selected.add("mail_builder")
    if any(term in text for term in ("rapor", "raporu", "raporla", "günlük özet", "yönetici özeti")):
        selected.add("reporting_agent")
    if any(term in text for term in ("bilgi tabanı", "şirket politikası", "politika", "iade", "iskonto",
                                     "indirim kuralı", "çalışma prensibi", "müşteri ziyareti prosedürü",
                                     "ürün bilgisi", "knowledge")):
        selected.add("infinity_orchestrator")
    return tuple(agent.identifier for agent in AGENTS if agent.identifier in selected)


def select_candidate_tools(message: str, agent_id: str) -> set[str]:
    text = message.casefold()
    if agent_id == "crm_agent":
        chosen: set[str] = set()
        if any(term in text for term in ("müşteri", "crm", "liste", "ara", "bul")):
            chosen.add("crm_search_customers")
        if any(term in text for term in ("son görüşme", "aktivite", "görüşme kaydı")):
            chosen.add("crm_get_customer_activities")
        if any(term in text for term in ("fırsat", "pipeline", "satış hattı")):
            chosen.update({"crm_get_open_opportunities", "crm_get_sales_pipeline"})
        if any(term in text for term in ("görev", "geciken", "takip etmem")):
            chosen.update({"crm_get_my_tasks", "crm_get_overdue_tasks"})
        if "görev" in text and any(term in text for term in ("hazırla", "oluştur", "yeni")):
            chosen.add("crm_prepare_create_task")
        if "ziyaret" in text:
            chosen.update({"crm_get_upcoming_visits", "crm_prepare_create_activity"})
        if any(term in text for term in ("aktivite hazırla", "kayıt hazırla", "gerçekleştirdim")) or (
            any(term in text for term in ("aktivite", "kayıt")) and
            any(term in text for term in ("hazırla", "oluştur", "kaydet", "planla"))
        ):
            chosen.add("crm_prepare_create_activity")
        if not chosen and "crm_agent" in select_candidate_agents(message):
            chosen.add("crm_search_customers")
        return chosen
    if agent_id == "erp_agent":
        chosen = set()
        if any(term in text for term in ("stok", "ürün", "kritik")): chosen.add("erp_get_critical_stock")
        if any(term in text for term in ("sipariş", "siparis", "bekleyen sipariş")): chosen.add("erp_get_orders")
        if any(term in text for term in ("alacak", "fatura", "gecikmiş", "vadesi")): chosen.add("erp_get_overdue_receivables")
        if any(term in text for term in ("özet", "durum", "satış")) or not chosen:
            chosen.add("erp_get_sales_summary")
        return chosen
    if agent_id == "mail_tracker":
        chosen = set()
        if any(term in text for term in ("yanıtsız", "cevaplamadığım", "cevap bekleyen", "takip")):
            chosen.add("mail_get_unanswered")
        if any(term in text for term in ("ara", "araştır", "bul", "önemli")):
            chosen.add("mail_search")
        if not chosen: chosen.add("mail_get_unanswered")
        return chosen
    if agent_id == "mail_builder":
        chosen = set()
        if any(term in text for term in ("taslak", "tasla", "hazırla", "yanıtla", "cevap")):
            chosen.add("mail_prepare_reply")
        if any(term in text for term in ("listele", "taslaklarım")):
            chosen.add("mail_list_drafts")
        return chosen
    if agent_id == "reminder_agent":
        chosen = set()
        if any(term in text for term in ("oluştur", "kur", "hatırlat", "hatirlat", "ekle")):
            chosen.add("reminder_prepare_create")
        if any(term in text for term in ("iptal", "sil", "vazgeç")):
            chosen.add("reminder_prepare_cancel")
        if any(term in text for term in ("değiştir", "güncelle", "ertele")):
            chosen.add("reminder_prepare_update")
        if "liste" in text or "hatırlatmalarım" in text or not chosen:
            chosen.add("reminder_list")
        return chosen
    if agent_id == "location_agent":
        chosen = set()
        if any(term in text for term in ("yakın", "çevre", "radius")): chosen.add("location_find_nearby_customers")
        if any(term in text for term in ("mesafe", "kaç km", "uzaklık")): chosen.add("location_calculate_distance")
        if any(term in text for term in ("ziyaret", "öner", "yakın müşteri")): chosen.add("location_suggest_customer_visit")
        if "müşteri" in text and not chosen: chosen.add("location_get_customer_location")
        if any(term in text for term in ("konumum", "mevcut konum", "demo konum")) or not chosen:
            chosen.add("location_get_current_demo_location")
        return chosen
    if agent_id == "vehicle_agent":
        chosen = set()
        if any(term in text for term in ("geçmiş", "geçmişi")): chosen.add("vehicle_get_location_history")
        if any(term in text for term in ("konum", "nerede")): chosen.add("vehicle_get_location")
        if any(term in text for term in ("uyarı", "alarm")): chosen.add("vehicle_get_alerts")
        if any(term in text for term in ("liste", "araçlar", "filo")): chosen.add("vehicle_list")
        return chosen or {"vehicle_get_status"}
    if agent_id == "arvato_agent":
        if any(term in text for term in ("gecik", "gecikmiş")): return {"arvato_get_delayed_shipments"}
        if "müşteri" in text: return {"arvato_get_customer_shipments"}
        if "durum" in text or "teslimat" in text: return {"arvato_get_delivery_status"}
        return {"arvato_get_shipment"}
    if agent_id == "soti_agent":
        if any(term in text for term in ("çevrimdışı", "offline")): return {"soti_get_offline_devices"}
        if "alarm" in text or "uyarı" in text: return {"soti_get_device_alerts"}
        if any(term in text for term in ("durum", "status")): return {"soti_get_device_status"}
        return {"soti_list_devices"}
    if agent_id == "whatsapp_agent":
        if any(term in text for term in ("outbox", "giden", "geçmiş mesaj")):
            return {"whatsapp_list_outbox"}
        if any(term in text for term in ("rapor", "belge", "doküman", "ekle")):
            return {"whatsapp_prepare_document"}
        return {"whatsapp_prepare_message"}
    if agent_id == "reporting_agent":
        chosen = set()
        if "karşılaştır" in text or "kıyasla" in text:
            chosen.add("reporting_get_sales_comparison")
        elif "temsilci" in text or "performans" in text:
            chosen.add("reporting_get_representative_performance")
        elif "müşteri" in text:
            chosen.add("reporting_generate_customer_report" if "pdf" in text or "excel" in text or "xlsx" in text
                       else "reporting_get_customer_summary")
        elif "günlük" in text or "briefing" in text:
            chosen.add("reporting_generate_daily_briefing_report" if "pdf" in text or "excel" in text or "xlsx" in text
                       else "reporting_get_daily_briefing")
        elif ("pdf" in text or "excel" in text or "xlsx" in text) and "customer" not in text and "müşteri" not in text:
            wants_pdf = "pdf" in text
            wants_excel = "excel" in text or "xlsx" in text
            if wants_pdf:
                chosen.add("reporting_generate_sales_pdf")
            if wants_excel:
                chosen.add("reporting_generate_sales_excel")
        else:
            chosen.add("reporting_get_sales_summary")
        return chosen
    return set()


def describe_agents(db: Session, user: User) -> list[dict]:
    executions = db.execute(select(AgentExecution.agent_identifier, func.count(AgentExecution.id),
                                   func.max(AgentExecution.started_at))
                            .where(AgentExecution.organization_id == user.organization_id,
                                   AgentExecution.user_id == user.id)
                            .group_by(AgentExecution.agent_identifier)).all()
    tool_rows = db.execute(select(ToolExecution.tool_identifier, func.count(ToolExecution.id),
                                  func.max(ToolExecution.started_at))
                           .join(AgentExecution, AgentExecution.id == ToolExecution.agent_execution_id)
                           .where(AgentExecution.organization_id == user.organization_id,
                                  AgentExecution.user_id == user.id)
                           .group_by(ToolExecution.tool_identifier)).all()
    stats = {name: (count, last) for name, count, last in executions if name != "infinity_orchestrator"}
    for tool, count, last in tool_rows:
        agent = TOOL_AGENT.get(tool)
        if agent:
            previous_count, previous_last = stats.get(agent, (0, None))
            stats[agent] = (previous_count + count, max(last, previous_last) if previous_last and last else last or previous_last)
    orchestrator = next((row for row in executions if row[0] == "infinity_orchestrator"), None)
    if orchestrator: stats["infinity_orchestrator"] = (orchestrator[1], orchestrator[2])
    result = []
    for agent in AGENTS:
        count, last = stats.get(agent.identifier, (0, None))
        authorized_tools = list(agent.tool_names) if all(has_permission(db, user, permission)
                            for permission in agent.required_permissions) else []
        result.append({"identifier": agent.identifier, "display_name": agent.display_name,
                       "description": agent.description, "tools": authorized_tools,
                       "required_permissions": list(agent.required_permissions),
                       "integration_mode": agent.integration_mode,
                       "capability_status": agent.capability_status,
                       "health_status": "ready" if agent.capability_status == "ready" else
                                       "partial" if agent.capability_status == "partial" else "disabled",
                       "execution_count": count, "last_execution_at": last.isoformat() if last else None})
    return result
