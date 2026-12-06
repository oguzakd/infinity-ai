from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.business_tools import (LimitInput, _erp_critical_stock,
    _erp_sales_summary, _mail_unanswered)
from app.agents.fleet_tools import DeviceQuery, ShipmentQuery, _devices, _shipments
from app.core.auth import AuthPrincipal, get_current_principal
from app.db.database import get_db
from app.db.models import ApprovalStatus, PendingAction
from app.services.crm import OpportunitiesArgs, TasksArgs, crm_get_my_tasks, crm_get_open_opportunities
from app.services.permissions import has_permission

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


def _card(allowed: bool, value):
    return {"available": allowed, "data": value if allowed else None}


@router.get("/summary")
def summary(principal: AuthPrincipal = Depends(get_current_principal),
            db: Session = Depends(get_db)) -> dict:
    """Small authorized dashboard aggregation that reuses existing read services."""
    user = principal.user
    erp = has_permission(db, user, "erp.read")
    crm = has_permission(db, user, "crm.read")
    mail = has_permission(db, user, "mail.read")
    shipment = has_permission(db, user, "shipment.read")
    mdm = has_permission(db, user, "mdm.read")
    pending = db.scalar(select(func.count(PendingAction.id)).where(
        PendingAction.organization_id == user.organization_id,
        PendingAction.user_id == user.id,
        PendingAction.approval_status == ApprovalStatus.PENDING)) or 0
    return {
        "integration_mode": "LOCAL DEMO DATA",
        "order_summary": _card(erp, _erp_sales_summary(db, user, LimitInput())),
        "open_opportunities": _card(crm, crm_get_open_opportunities(db, user, OpportunitiesArgs(limit=8))),
        "overdue_tasks": _card(crm, crm_get_my_tasks(db, user, TasksArgs(overdue_only=True, limit=8))),
        "unanswered_emails": _card(mail, _mail_unanswered(db, user, LimitInput(limit=8))),
        "critical_stock": _card(erp, _erp_critical_stock(db, user, LimitInput(limit=8))),
        "delayed_shipments": _card(shipment, _shipments(db, user, ShipmentQuery(limit=8), "delayed")),
        "offline_devices": _card(mdm, _devices(db, user, DeviceQuery(limit=8), "offline")),
        "pending_approvals": {"available": True, "count": pending,
            "scope": "giriş yapan kullanıcının kendi onay istekleri"},
        "metric_note": "Sipariş toplamı ödenmiş tutar veya muhasebeleşmiş gelir değildir.",
        "simulations": {"crm": "SIMULATED", "erp": "SIMULATED", "mail": "SIMULATED",
            "shipments": "SIMULATED", "devices": "SIMULATED"},
    }
