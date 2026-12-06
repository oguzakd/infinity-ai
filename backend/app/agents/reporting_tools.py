from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.core.auth import AuthPrincipal
from app.db.models import ToolExecution, utcnow
from app.services.permissions import has_permission
from app.services.reporting import (
    customer_summary, daily_briefing, generate_report, representative_data, report_view, sales_data,
)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DateRange(Input):
    date_from: date | None = None
    date_to: date | None = None


class CustomerRange(DateRange):
    limit: int = Field(default=20, ge=1, le=50)


class Comparison(Input):
    period_a_from: date
    period_a_to: date
    period_b_from: date
    period_b_to: date


class FileReport(DateRange):
    file_format: Literal["pdf", "xlsx"] = "pdf"


@dataclass(frozen=True)
class Spec:
    name: str
    input_model: type[BaseModel]
    handler: Any


def _summary(db: Session, user, args: DateRange) -> dict:
    row = sales_data(db, user, args.date_from, args.date_to)
    return {"date_from": row["date_from"].isoformat(), "date_to": row["date_to"].isoformat(),
        "order_count": row["order_count"], "order_total_usd": str(row["order_total"]),
        "invoice_count": row["invoice_count"], "invoice_recorded_total_usd": str(row["invoice_total"]),
        "paid_invoice_count": row["paid_invoice_count"], "paid_invoice_recorded_total_usd": str(row["paid_invoice_total"]),
        "overdue_invoice_count": row["overdue_invoice_count"],
        "overdue_invoice_recorded_total_usd": str(row["overdue_invoice_recorded_total"]),
        "open_opportunity_count": row["opportunity_count"],
        "open_opportunity_expected_usd": str(row["opportunity_total"]),
        "disclosure": "Sipariş tutarı tahsilat değildir. Kısmi faturaların kalan tutarı için ödeme defteri bulunmuyor."}


def _compare(db: Session, user, args: Comparison) -> dict:
    a = sales_data(db, user, args.period_a_from, args.period_a_to)
    b = sales_data(db, user, args.period_b_from, args.period_b_to)
    return {"period_a": {"from": a["date_from"].isoformat(), "to": a["date_to"].isoformat(),
                          "order_count": a["order_count"], "order_total_usd": str(a["order_total"])},
            "period_b": {"from": b["date_from"].isoformat(), "to": b["date_to"].isoformat(),
                          "order_count": b["order_count"], "order_total_usd": str(b["order_total"])},
            "order_count_change": b["order_count"] - a["order_count"],
            "order_total_change_usd": str(b["order_total"] - a["order_total"])}


def build_reporting_registry(db: Session, principal: AuthPrincipal, agent_execution_id: str,
                             message: str, selected_agents: set[str]):
    if "reporting_agent" not in selected_agents or not has_permission(db, principal.user, "reports.read"):
        return [], {}
    specs = [
        Spec("reporting_get_sales_summary", DateRange, _summary),
        Spec("reporting_get_sales_comparison", Comparison, _compare),
        Spec("reporting_get_representative_performance", DateRange,
             lambda session, user, args: [{"representative": row["representative"],
                 "order_count": row["order_count"], "order_total_usd": str(row["order_total"]),
                 "open_opportunities": row.get("opportunity_count", 0),
                 "opportunity_value_usd": str(row.get("opportunity_value", 0))}
                 for row in representative_data(session, user, args.date_from, args.date_to)]),
        Spec("reporting_get_customer_summary", CustomerRange,
             lambda session, user, args: [{"customer_id": row["customer_id"], "customer": row["customer_name"],
                 "city": row["city"], "orders": row["order_count"], "order_total_usd": str(row["order_total"])}
                 for row in customer_summary(session, user, args.date_from, args.date_to, args.limit)]),
        Spec("reporting_get_daily_briefing", Input, lambda session, user, _args: daily_briefing(session, user)),
        Spec("reporting_generate_sales_pdf", DateRange,
             lambda session, user, args: generate_report(session, user, "sales", "pdf", args.date_from, args.date_to)),
        Spec("reporting_generate_sales_excel", DateRange,
             lambda session, user, args: generate_report(session, user, "sales", "xlsx", args.date_from, args.date_to)),
        Spec("reporting_generate_customer_report", FileReport,
             lambda session, user, args: generate_report(session, user, "customer", args.file_format, args.date_from, args.date_to)),
        Spec("reporting_generate_daily_briefing_report", FileReport,
             lambda session, user, args: generate_report(session, user, "daily_briefing", args.file_format, args.date_from, args.date_to)),
    ]
    from app.agents.registry import select_candidate_tools
    chosen = select_candidate_tools(message, "reporting_agent")
    schemas: list[dict] = []
    handlers: dict[str, Any] = {}
    for spec in specs:
        if spec.name not in chosen:
            continue
        schemas.append({"type": "function", "function": {"name": spec.name,
            "description": "İzin kapsamındaki kurgusal şirket kayıtları üzerinden deterministik rapor veya gerçek indirilebilir dosya üret.",
            "parameters": spec.input_model.model_json_schema()}})

        async def handler(_spec=spec, **raw_args):
            started = utcnow()
            record = ToolExecution(agent_execution_id=agent_execution_id,
                tool_identifier=_spec.name, parameters={}, status="running",
                integration_mode="local", started_at=started)
            db.add(record); db.flush()
            try:
                parsed = _spec.input_model.model_validate(raw_args)
                record.parameters = parsed.model_dump(mode="json", exclude_none=True)
                result = _spec.handler(db, principal.user, parsed)
                if hasattr(result, "file_format") and hasattr(result, "storage_reference"):
                    result = report_view(result)
                elif not isinstance(result, dict):
                    result = {"items": result}
                envelope = {"success": True, "source": "reporting_agent", "integration_mode": "LOCAL",
                            "data": result}
                record.status = "succeeded"; record.result = envelope; record.completed_at = utcnow()
                db.commit()
                return envelope
            except (ValidationError, ValueError, PermissionError) as exc:
                db.rollback()
                raise ValueError("Rapor girdisi veya erişim kapsamı geçersiz.") from exc
            except Exception as exc:
                db.rollback()
                raise ValueError("Rapor oluşturulamadı.") from exc
        handlers[spec.name] = handler
    return schemas, handlers
