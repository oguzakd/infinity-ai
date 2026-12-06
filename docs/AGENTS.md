# Agent catalog

The registry contains 12 logical agents. `GET /api/v1/agents` reports tools available to the authenticated role; local tools do not imply an external integration.

| Agent | User-facing tools | Mode and limit |
| --- | --- | --- |
| Infinity Orchestrator | Selects relevant permission-filtered tools; includes `knowledge_search`, `knowledge_get_document` | Bounded sequential LLM tool loop; local knowledge is untrusted source material. |
| Mail Tracker | `mail_get_unanswered`, `mail_search`, `mail_get_thread` | Fictional scoped mail records. |
| Mail Builder | `mail_prepare_reply`, `mail_list_drafts` | Approval-gated simulated outbox; may attach an owned generated report. No SMTP. |
| CRM Tracker and Action | Customer, activity, opportunity, task, visit, pipeline reads; prepare activity/task | Scoped local records; approval rechecks permission, expiry, payload integrity and idempotency. |
| ERP Tracker | `erp_get_critical_stock`, `erp_get_orders`, `erp_get_overdue_receivables`, `erp_get_sales_summary` | Fictional local order, invoice and stock data. |
| Location and Distance | `location_get_current_demo_location`, `location_get_customer_location`, `location_find_nearby_customers`, `location_calculate_distance`, `location_suggest_customer_visit` | Haversine straight-line distances from fictional city-center anchors; never road time or real GPS. |
| Vehicle Tracker | `vehicle_list`, `vehicle_get_status`, `vehicle_get_location`, `vehicle_get_location_history`, `vehicle_get_alerts` | Existing simulated vehicle/location rows; no GPS connector. |
| Arvato | `arvato_get_shipment`, `arvato_get_customer_shipments`, `arvato_get_delayed_shipments`, `arvato_get_delivery_status` | Authorized local shipment rows; integration labeled simulated. |
| SOTI MDM | `soti_list_devices`, `soti_get_device_status`, `soti_get_offline_devices`, `soti_get_device_alerts` | Existing simulated managed-device rows; no lock/wipe or SOTI connection. |
| WhatsApp | `whatsapp_prepare_message`, `whatsapp_prepare_document`, `whatsapp_list_outbox` | Executive-only fictional recipients; approval writes a local outbox row with `SIMULATED WHATSAPP — NO EXTERNAL DELIVERY`. |
| Reporting | Nine `reporting_*` tools for deterministic summaries and PDF/XLSX generation | Real local files and permission-protected metadata/downloads. |
| Proactive Reminder | `reminder_list`, `reminder_prepare_create`, `reminder_prepare_update`, `reminder_prepare_cancel` | Personal rows, Istanbul time display, approval-gated mutations, deterministic due notifications. |

Tool schemas are selected from deterministic intent and permissions before provider calls. Handlers recheck user/resource scope. Tools never execute arbitrary SQL, shell, or Python. External SMTP, Meta WhatsApp, CRM, ERP, Arvato, and SOTI connections are not configured. Phase 05 adds UI routes for reports, knowledge, ERP, simulated mail, fleet, and dashboard reads; UI presence does not mean a corresponding external integration is connected.
