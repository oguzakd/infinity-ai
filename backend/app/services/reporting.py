from __future__ import annotations

import re
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import (
    Customer, Invoice, OrderItem, Organization, PaymentStatus, ReportArtifact,
    Role, SalesOpportunity, SalesOrder, SalesTask, User, utcnow,
)
from app.services.permissions import has_permission

ISTANBUL = ZoneInfo("Europe/Istanbul")
CENT = Decimal("0.01")
FONT_NAME = "InfinityRoboto"


def _register_font() -> None:
    if FONT_NAME not in pdfmetrics.getRegisteredFontNames():
        font = Path(__file__).resolve().parents[1] / "assets" / "Roboto-Regular.ttf"
        pdfmetrics.registerFont(TTFont(FONT_NAME, str(font)))


def _decimal(value: Decimal | int | float | None) -> Decimal:
    return Decimal(value or 0).quantize(CENT)


def _money(value: Decimal | int | float | None) -> str:
    return f"{_decimal(value):,.2f} USD"


def _local_range(date_from: date, date_to: date) -> tuple[datetime, datetime]:
    start = datetime.combine(date_from, time.min, tzinfo=ISTANBUL).astimezone(timezone.utc).replace(tzinfo=None)
    stop = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=ISTANBUL).astimezone(timezone.utc).replace(tzinfo=None)
    return start, stop


def _scope_orders(statement, user: User):
    if user.role == Role.SALES_REPRESENTATIVE:
        return statement.where(SalesOrder.owner_id == user.id)
    if user.role == Role.SALES_DIRECTOR:
        return statement.where(User.organization_id == user.organization_id,
                               User.department_id == user.department_id)
    return statement


def _range(date_from: date | None, date_to: date | None, settings: Settings) -> tuple[date, date, datetime, datetime]:
    local_today = utcnow().replace(tzinfo=timezone.utc).astimezone(ISTANBUL).date()
    end = date_to or local_today
    start = date_from or (end - timedelta(days=29))
    if start > end:
        raise ValueError("Başlangıç tarihi bitiş tarihinden sonra olamaz.")
    if (end - start).days + 1 > settings.max_report_range_days:
        raise ValueError(f"Rapor aralığı en fazla {settings.max_report_range_days} gün olabilir.")
    start_utc, stop_utc = _local_range(start, end)
    return start, end, start_utc, stop_utc


def sales_data(db: Session, user: User, date_from: date | None = None,
               date_to: date | None = None, *, settings: Settings | None = None) -> dict:
    settings = settings or get_settings()
    if not has_permission(db, user, "reports.read"):
        raise PermissionError("Rapor verisine erişim yetkiniz yok.")
    start, end, start_utc, stop_utc = _range(date_from, date_to, settings)
    organization = db.get(Organization, user.organization_id)
    order_stmt = select(SalesOrder, Customer, User).join(Customer, Customer.id == SalesOrder.customer_id).join(
        User, User.id == SalesOrder.owner_id).where(
            SalesOrder.organization_id == user.organization_id,
            SalesOrder.ordered_at >= start_utc, SalesOrder.ordered_at < stop_utc)
    order_rows = db.execute(_scope_orders(order_stmt, user).order_by(SalesOrder.ordered_at)).all()
    orders = []
    by_rep: dict[str, dict] = {}
    by_customer: dict[str, dict] = {}
    by_month: dict[str, Decimal] = {}
    for order, customer, owner in order_rows:
        total = db.scalar(select(func.sum(OrderItem.quantity * OrderItem.unit_price))
                          .where(OrderItem.order_id == order.id)) or Decimal("0")
        amount = _decimal(total)
        item = {"order_number": order.order_number, "date": order.ordered_at,
                "customer_id": customer.external_id, "customer_name": customer.name,
                "representative_id": owner.id, "representative": owner.full_name,
                "status": order.status, "total": amount}
        orders.append(item)
        rep = by_rep.setdefault(owner.id, {"representative_id": owner.id,
            "representative": owner.full_name, "department_id": owner.department_id,
            "order_count": 0, "order_total": Decimal("0.00")})
        rep["order_count"] += 1
        rep["order_total"] += amount
        cust = by_customer.setdefault(customer.id, {"customer_id": customer.external_id,
            "customer_name": customer.name, "city": customer.city,
            "order_count": 0, "order_total": Decimal("0.00")})
        cust["order_count"] += 1
        cust["order_total"] += amount
        month = order.ordered_at.strftime("%Y-%m")
        by_month[month] = by_month.get(month, Decimal("0.00")) + amount

    invoice_stmt = select(Invoice, SalesOrder, Customer).join(SalesOrder, SalesOrder.id == Invoice.order_id).join(
        Customer, Customer.id == Invoice.customer_id).where(
            Invoice.organization_id == user.organization_id,
            Invoice.created_at >= start_utc, Invoice.created_at < stop_utc)
    invoice_rows = db.execute(_scope_orders(invoice_stmt, user).order_by(Invoice.created_at)).all()
    invoice_total = sum((_decimal(invoice.amount) for invoice, _, _ in invoice_rows), Decimal("0.00"))
    paid_total = sum((_decimal(invoice.amount) for invoice, _, _ in invoice_rows
                      if invoice.payment_status == PaymentStatus.PAID), Decimal("0.00"))
    overdue_records = [invoice for invoice, _, _ in invoice_rows
                       if invoice.due_at < stop_utc and invoice.payment_status in
                       {PaymentStatus.UNPAID, PaymentStatus.PARTIAL, PaymentStatus.OVERDUE}]
    opp_stmt = select(SalesOpportunity, Customer, User).join(Customer, Customer.id == SalesOpportunity.customer_id).join(
        User, User.id == SalesOpportunity.owner_id).where(
            SalesOpportunity.organization_id == user.organization_id,
            SalesOpportunity.expected_close_date >= start,
            SalesOpportunity.expected_close_date <= end,
            SalesOpportunity.stage.not_in(["closed_won", "closed_lost"]))
    opp_rows = db.execute(_scope_opportunities(opp_stmt, user).order_by(SalesOpportunity.expected_close_date)).all()
    for opportunity, _, owner in opp_rows:
        rep = by_rep.setdefault(owner.id, {"representative_id": owner.id,
            "representative": owner.full_name, "department_id": owner.department_id,
            "order_count": 0, "order_total": Decimal("0.00")})
        rep["opportunity_count"] = rep.get("opportunity_count", 0) + 1
        rep["opportunity_value"] = rep.get("opportunity_value", Decimal("0.00")) + _decimal(opportunity.amount)

    return {"organization": organization.name if organization else "Infinity AI Demo",
        "date_from": start, "date_to": end,
        "scope": {"role": user.role.value, "user_id": user.id,
                  "department_id": user.department_id, "organization_id": user.organization_id},
        "orders": orders, "invoices": invoice_rows, "opportunities": opp_rows,
        "representatives": sorted(by_rep.values(), key=lambda row: row["order_total"], reverse=True),
        "customers": sorted(by_customer.values(), key=lambda row: row["order_total"], reverse=True),
        "monthly_orders": [(month, amount) for month, amount in sorted(by_month.items())],
        "order_count": len(orders), "order_total": sum((row["total"] for row in orders), Decimal("0.00")),
        "invoice_count": len(invoice_rows), "invoice_total": invoice_total,
        "paid_invoice_count": sum(invoice.payment_status == PaymentStatus.PAID for invoice, _, _ in invoice_rows),
        "paid_invoice_total": paid_total, "overdue_invoice_count": len(overdue_records),
        "overdue_invoice_recorded_total": sum((_decimal(row.amount) for row in overdue_records), Decimal("0.00")),
        "opportunity_count": len(opp_rows),
        "opportunity_total": sum((_decimal(opp.amount) for opp, _, _ in opp_rows), Decimal("0.00")),
    }


def _scope_opportunities(statement, user: User):
    if user.role == Role.SALES_REPRESENTATIVE:
        return statement.where(SalesOpportunity.owner_id == user.id)
    if user.role == Role.SALES_DIRECTOR:
        return statement.where(User.organization_id == user.organization_id,
                              User.department_id == user.department_id)
    return statement


def representative_data(db: Session, user: User, date_from: date | None = None,
                        date_to: date | None = None) -> list[dict]:
    data = sales_data(db, user, date_from, date_to)
    return data["representatives"]


def customer_summary(db: Session, user: User, date_from: date | None = None,
                     date_to: date | None = None, limit: int = 30) -> list[dict]:
    return sales_data(db, user, date_from, date_to)["customers"][:max(1, min(limit, 100))]


def daily_briefing(db: Session, user: User) -> dict:
    today = utcnow().replace(tzinfo=timezone.utc).astimezone(ISTANBUL).date()
    data = sales_data(db, user, today - timedelta(days=6), today)
    task_query = select(SalesTask).where(SalesTask.organization_id == user.organization_id,
        SalesTask.status == "open", SalesTask.due_at < utcnow())
    if user.role == Role.SALES_REPRESENTATIVE:
        task_query = task_query.where(SalesTask.assigned_to_id == user.id)
    elif user.role == Role.SALES_DIRECTOR:
        task_query = task_query.join(User, User.id == SalesTask.assigned_to_id).where(
            User.department_id == user.department_id)
    overdue_tasks = db.scalars(task_query.limit(100)).all()
    return {"date": today, "last_seven_days": data,
            "overdue_task_count": len(overdue_tasks),
            "overdue_tasks": [task.title for task in overdue_tasks[:10]]}


def _report_rows(report_type: str, data: dict) -> list[tuple[str, str, Decimal | int | str]]:
    if report_type == "customer":
        return [("Müşteri", row["customer_name"], row["order_total"]) for row in data["customers"]]
    if report_type == "representative":
        return [("Temsilci", row["representative"], row["order_total"]) for row in data["representatives"]]
    return [("Ay", month, amount) for month, amount in data["monthly_orders"]]


def _title(report_type: str) -> str:
    return {"sales": "Satış Özeti", "customer": "Müşteri Özeti",
            "representative": "Satış Temsilcisi Performansı", "daily_briefing": "Günlük Yönetim Özeti"}.get(report_type, "Satış Özeti")


def _build_pdf(data: dict, report_type: str, output: Path) -> None:
    _register_font()
    title = _title(report_type)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="InfinityTitle", parent=styles["Title"], fontName=FONT_NAME,
        fontSize=20, leading=25, textColor=colors.HexColor("#29245F"), alignment=TA_LEFT, spaceAfter=6))
    styles.add(ParagraphStyle(name="InfinityBody", parent=styles["BodyText"], fontName=FONT_NAME,
        fontSize=9, leading=13, textColor=colors.HexColor("#20213A")))
    styles.add(ParagraphStyle(name="InfinityHeading", parent=styles["Heading2"], fontName=FONT_NAME,
        fontSize=13, leading=17, textColor=colors.HexColor("#29245F"), spaceBefore=4, spaceAfter=4))
    styles.add(ParagraphStyle(name="InfinitySmall", parent=styles["BodyText"], fontName=FONT_NAME,
        fontSize=7.5, leading=10, textColor=colors.HexColor("#55566B")))
    date_label = f"{data['date_from'].strftime('%d.%m.%Y')} – {data['date_to'].strftime('%d.%m.%Y')} (Europe/Istanbul)"
    story = [Paragraph("INFINITY AI", styles["InfinitySmall"]), Paragraph(title, styles["InfinityTitle"]),
             Paragraph(f"Dönem: {date_label}", styles["InfinityBody"]),
             Paragraph(f"Kapsam: {data['organization']} · {data['scope']['role']}", styles["InfinitySmall"]),
             Spacer(1, 6*mm)]
    if report_type in {"sales", "daily_briefing"}:
        summary = [["Gösterge", "Değer"], ["Sipariş sayısı", str(data["order_count"])],
            ["Sipariş kalemleri toplamı", _money(data["order_total"])],
            ["Fatura kaydı", f"{data['invoice_count']} · {_money(data['invoice_total'])}"],
            ["Ödenmiş olarak işaretli faturalar", f"{data['paid_invoice_count']} · {_money(data['paid_invoice_total'])}"],
            ["Vadesi geçmiş fatura kayıtları", f"{data['overdue_invoice_count']} · {_money(data['overdue_invoice_recorded_total'])}"],
            ["Açık fırsatlar (beklenen kapanışı dönem içinde)", f"{data['opportunity_count']} · {_money(data['opportunity_total'])}"]]
        story.extend([Paragraph("Yönetici Özeti", styles["InfinityHeading"]), _pdf_table(summary), Spacer(1, 5*mm)])
        story.append(Paragraph("Dönemsel Sipariş Tutarı", styles["InfinityHeading"]))
        story.append(_monthly_chart(data["monthly_orders"]))
        story.append(Spacer(1, 4*mm))
        story.append(Paragraph("Satış Temsilcileri", styles["InfinityHeading"]))
        reps = [["Temsilci", "Sipariş", "Sipariş tutarı", "Açık fırsat", "Beklenen fırsat tutarı"]]
        for row in data["representatives"][:20]:
            reps.append([row["representative"], str(row["order_count"]), _money(row["order_total"]),
                         str(row.get("opportunity_count", 0)), _money(row.get("opportunity_value", 0))])
        story.append(_pdf_table(reps, widths=[45*mm, 20*mm, 35*mm, 25*mm, 43*mm], repeat_rows=1))
        story.append(Spacer(1, 5*mm))
        if report_type == "daily_briefing":
            story.append(Paragraph(f"Geciken açık görev: {data['overdue_task_count']}", styles["InfinityBody"]))
    else:
        rows = _report_rows(report_type, data)
        story.extend([Paragraph("Özet", styles["InfinityHeading"]),
            Paragraph(f"Kayıt sayısı: {len(rows)} · Sipariş toplamı: {_money(data['order_total'])}", styles["InfinityBody"]),
            Spacer(1, 4*mm)])
        if report_type == "customer":
            table = [["Müşteri", "Şehir", "Sipariş", "Sipariş tutarı"]]
            table.extend([[r["customer_name"], r["city"], str(r["order_count"]), _money(r["order_total"])] for r in data["customers"][:50]])
        else:
            table = [["Temsilci", "Sipariş", "Sipariş tutarı", "Açık fırsat", "Beklenen fırsat tutarı"]]
            table.extend([[r["representative"], str(r["order_count"]), _money(r["order_total"]),
                           str(r.get("opportunity_count", 0)), _money(r.get("opportunity_value", 0))]
                          for r in data["representatives"][:50]])
        story.append(_pdf_table(table, repeat_rows=1))
    story.extend([Spacer(1, 6*mm), Paragraph(
        "Kaynak: Infinity AI kurgusal demo veritabanı. SIMULATED — dış sistem doğrulaması değildir. "
        "Tahsilat bakiyesi için ayrı ödeme defteri bulunmadığından, kısmi faturaların kalan tutarı hesaplanmamıştır.",
        styles["InfinitySmall"])])
    doc = SimpleDocTemplate(str(output), pagesize=landscape(A4), rightMargin=15*mm,
        leftMargin=15*mm, topMargin=15*mm, bottomMargin=18*mm, title=title, author="Infinity AI")
    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont(FONT_NAME, 8)
        canvas.setFillColor(colors.HexColor("#66667A"))
        canvas.drawString(15*mm, 9*mm, "Infinity AI · SIMULATED DATA")
        canvas.drawRightString(landscape(A4)[0]-15*mm, 9*mm, f"Sayfa {document.page}")
        canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def _pdf_table(rows: list[list[str]], widths=None, repeat_rows=0) -> Table:
    table = Table(rows, colWidths=widths, repeatRows=repeat_rows, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FONT_NAME), ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#302B6A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), .35, colors.HexColor("#D9D9E5")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F3FA")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6), ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return table


def _monthly_chart(items: list[tuple[str, Decimal]]) -> Drawing:
    drawing = Drawing(245*mm, 62*mm)
    chart = VerticalBarChart()
    chart.x = 25; chart.y = 10; chart.width = 210*mm; chart.height = 50*mm
    last = items[-8:]
    values = [float(value) for _, value in last] or [0]
    chart.data = [values]
    chart.categoryAxis.categoryNames = [month for month, _ in last] or ["—"]
    chart.categoryAxis.labels.fontName = FONT_NAME
    chart.categoryAxis.labels.fontSize = 7
    chart.valueAxis.labels.fontName = FONT_NAME
    chart.valueAxis.labels.fontSize = 7
    chart.bars[0].fillColor = colors.HexColor("#7667D8")
    chart.valueAxis.valueMin = 0
    chart.valueAxis.valueMax = max(values or [1]) * 1.15 or 1
    drawing.add(chart)
    return drawing


def _build_xlsx(data: dict, report_type: str, output: Path) -> None:
    book = Workbook()
    summary = book.active
    summary.title = "Özet"
    summary.append(["INFINITY AI · SIMULATED DEMO"])
    summary.append([_title(report_type)])
    summary.append(["Dönem", data["date_from"].isoformat(), data["date_to"].isoformat(), "Europe/Istanbul"])
    summary.append(["Kapsam", data["organization"], data["scope"]["role"]])
    summary.append([])
    summary.append(["Gösterge", "Değer", "Açıklama"])
    for label, value, note in [
        ("Sipariş sayısı", data["order_count"], "Seçilen yerel tarih aralığındaki siparişler"),
        ("Sipariş kalemleri toplamı", float(data["order_total"]), "Adet × birim fiyat; tahsilat anlamına gelmez"),
        ("Fatura sayısı", data["invoice_count"], "Oluşturulma tarihi seçilen aralıkta"),
        ("Fatura kayıt toplamı", float(data["invoice_total"]), "Fatura kayıt tutarı"),
        ("Ödenmiş fatura sayısı", data["paid_invoice_count"], "Durumu paid olarak işaretlenenler"),
        ("Ödenmiş fatura kayıt toplamı", float(data["paid_invoice_total"]), "Ödenmiş işaretli faturaların tam kayıt tutarı"),
        ("Geciken fatura sayısı", data["overdue_invoice_count"], "Kısmi ödeme bakiyesi bilinmediği için bakiye değildir"),
        ("Geciken fatura kayıt tutarı", float(data["overdue_invoice_recorded_total"]), "Orijinal fatura kayıt tutarı; kalan tahsilat değildir"),
        ("Açık fırsat sayısı", data["opportunity_count"], "Beklenen kapanış tarihi seçilen aralıkta"),
        ("Açık fırsat beklenen tutarı", float(data["opportunity_total"]), "Gerçekleşmiş satış değildir"),
    ]:
        summary.append([label, value, note])
    details = book.create_sheet("Sipariş Detayı")
    details.append(["Sipariş", "Tarih", "Müşteri ID", "Müşteri", "Temsilci", "Durum", "Sipariş tutarı (USD)"])
    for row in data["orders"]:
        local_order_date = row["date"].replace(tzinfo=timezone.utc).astimezone(ISTANBUL).replace(tzinfo=None)
        details.append([row["order_number"], local_order_date,
            row["customer_id"], row["customer_name"], row["representative"], row["status"], float(row["total"])])
    if details.max_row > 1:
        details.append(["TOPLAM", None, None, None, None, None, f"=SUM(G2:G{details.max_row})"])
    invoices = book.create_sheet("Fatura Detayı")
    invoices.append(["Fatura", "Müşteri ID", "Müşteri", "Durum", "Vade", "Kayıt tutarı (USD)"])
    for invoice, _, customer in data["invoices"]:
        local_due_date = invoice.due_at.replace(tzinfo=timezone.utc).astimezone(ISTANBUL).replace(tzinfo=None)
        invoices.append([invoice.invoice_number, customer.external_id, customer.name,
            invoice.payment_status.value, local_due_date, float(invoice.amount)])
    if invoices.max_row > 1:
        invoices.append(["TOPLAM", None, None, None, None, f"=SUM(F2:F{invoices.max_row})"])
    opportunity_sheet = book.create_sheet("Açık Fırsatlar")
    opportunity_sheet.append(["Fırsat", "Aşama", "Müşteri ID", "Müşteri", "Temsilci", "Beklenen kapanış", "Beklenen tutar (USD)"])
    for opportunity, customer, owner in data["opportunities"]:
        opportunity_sheet.append([opportunity.title, opportunity.stage, customer.external_id, customer.name,
                                  owner.full_name, opportunity.expected_close_date, float(opportunity.amount)])
    for sheet in book.worksheets:
        sheet.freeze_panes = "A6" if sheet.title == "Özet" else "A2"
        if sheet.title != "Özet": sheet.auto_filter.ref = sheet.dimensions
        header_row = 6 if sheet.title == "Özet" else 1
        for cell in sheet[header_row]:
            cell.font = Font(name="Roboto", bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="302B6A")
        for col in range(1, sheet.max_column + 1):
            values = [len(str(sheet.cell(row, col).value or "")) for row in range(1, min(sheet.max_row, 100)+1)]
            sheet.column_dimensions[get_column_letter(col)].width = min(44, max(14, (max(values) if values else 12) + 2))
        for row in sheet.iter_rows():
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if isinstance(cell.value, (float, int)) and cell.column > 1:
                    cell.number_format = '#,##0.00;[Red]-#,##0.00'
    for cell in summary[1]:
        cell.font = Font(name="Roboto", bold=True, size=15, color="FFFFFF")
    summary.merge_cells(start_row=1, start_column=1, end_row=1, end_column=3)
    summary.auto_filter.ref = f"A6:C{summary.max_row}"
    book.save(output)


def generate_report(db: Session, user: User, report_type: str, file_format: str,
                    date_from: date | None = None, date_to: date | None = None,
                    *, settings: Settings | None = None) -> ReportArtifact:
    settings = settings or get_settings()
    if report_type not in {"sales", "customer", "representative", "daily_briefing"}:
        raise ValueError("Desteklenmeyen rapor türü.")
    if file_format not in {"pdf", "xlsx"}:
        raise ValueError("Rapor biçimi pdf veya xlsx olmalıdır.")
    if report_type == "daily_briefing":
        briefing = daily_briefing(db, user)
        data = briefing["last_seven_days"]
        data["overdue_task_count"] = briefing["overdue_task_count"]
        data["overdue_tasks"] = briefing["overdue_tasks"]
    else:
        data = sales_data(db, user, date_from, date_to, settings=settings)
    identifier = str(uuid.uuid4())
    storage = settings.report_path.resolve()
    storage.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = (storage / f"{identifier}.{file_format}").resolve()
    if path.parent != storage:
        raise ValueError("Rapor depolama yolu geçersiz.")
    try:
        if file_format == "pdf":
            _build_pdf(data, report_type, path)
        else:
            _build_xlsx(data, report_type, path)
        size = path.stat().st_size
        artifact = ReportArtifact(id=identifier, organization_id=user.organization_id, owner_id=user.id,
            report_type=report_type, title=_title(report_type), date_from=data["date_from"], date_to=data["date_to"],
            file_format=file_format, file_size=size, storage_reference=path.name,
            authorized_scope=data["scope"], created_at=utcnow())
        db.add(artifact)
        db.commit()
        db.refresh(artifact)
        return artifact
    except Exception:
        path.unlink(missing_ok=True)
        raise


def report_view(row: ReportArtifact) -> dict:
    return {"id": row.id, "report_type": row.report_type, "title": row.title,
            "date_from": row.date_from.isoformat() if row.date_from else None,
            "date_to": row.date_to.isoformat() if row.date_to else None,
            "file_format": row.file_format, "file_size": row.file_size,
            "created_at": row.created_at.isoformat(), "authorized_scope": row.authorized_scope,
            "download_url": f"/api/v1/reports/{row.id}/download"}


def resolve_report_file(row: ReportArtifact, settings: Settings | None = None) -> Path:
    settings = settings or get_settings()
    if not re.fullmatch(r"[0-9a-f-]{36}", row.id) or row.file_format not in {"pdf", "xlsx"}:
        raise ValueError("Rapor dosya tanımı geçersiz.")
    expected = f"{row.id}.{row.file_format}"
    if row.storage_reference != expected:
        raise ValueError("Rapor dosya referansı geçersiz.")
    root = settings.report_path.resolve()
    candidate = (root / expected).resolve()
    if candidate.parent != root or not candidate.is_file():
        raise FileNotFoundError("Rapor dosyası bulunamadı.")
    return candidate
