from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.agents.business_tools import (LimitInput, OrdersInput, ReceivableInput,
    _erp_critical_stock, _erp_orders, _erp_receivables, _erp_sales_summary)
from app.core.auth import AuthPrincipal, get_current_principal
from app.db.database import get_db

router = APIRouter(prefix="/api/v1/erp", tags=["simulated-erp"])


@router.get("/summary")
def sales_summary(principal: AuthPrincipal = Depends(get_current_principal),
                  db: Session = Depends(get_db)) -> dict:
    return _erp_sales_summary(db, principal.user, LimitInput())


@router.get("/orders")
def orders(limit: int = Query(default=30, ge=1, le=100),
           status: str | None = Query(default=None, max_length=30),
           principal: AuthPrincipal = Depends(get_current_principal),
           db: Session = Depends(get_db)) -> dict:
    return _erp_orders(db, principal.user, OrdersInput(limit=min(limit, 20), status=status))


@router.get("/critical-stock")
def critical_stock(limit: int = Query(default=30, ge=1, le=100),
                   principal: AuthPrincipal = Depends(get_current_principal),
                   db: Session = Depends(get_db)) -> dict:
    return _erp_critical_stock(db, principal.user, LimitInput(limit=min(limit, 20)))


@router.get("/receivables")
def receivables(overdue_only: bool = True, limit: int = Query(default=30, ge=1, le=100),
                principal: AuthPrincipal = Depends(get_current_principal),
                db: Session = Depends(get_db)) -> dict:
    return _erp_receivables(db, principal.user,
        ReceivableInput(limit=min(limit, 20), overdue_only=overdue_only))
