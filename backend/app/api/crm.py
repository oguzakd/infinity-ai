from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthPrincipal, get_current_principal
from app.db.database import get_db
from app.db.models import Customer, CRMActivity
from app.services.crm import OpportunitiesArgs, TasksArgs, crm_get_my_tasks, crm_get_open_opportunities
from app.services.permissions import can_access_customer, visible_activity_query, visible_customers

router = APIRouter(prefix="/api/v1/crm", tags=["simulated-crm"])


@router.get("/customers")
def list_customers(q: str | None = Query(default=None, max_length=100),
                   limit: int = Query(default=20, ge=1, le=50), offset: int = Query(default=0, ge=0),
                   principal: AuthPrincipal = Depends(get_current_principal),
                   db: Session = Depends(get_db)) -> dict:
    query = visible_customers(db, principal.user).order_by(Customer.name)
    if q:
        query = query.where(Customer.name.contains(q.strip(), autoescape=True))
    rows = db.scalars(query.offset(offset).limit(limit)).all()
    return {"integration_mode": "SIMULATED CRM — DATABASE BACKED", "customers": [
        {"id": row.id, "customer_id": row.external_id, "name": row.name,
         "sector": row.sector, "city": row.city, "status": row.status} for row in rows]}


@router.get("/customers/{customer_id}")
def get_customer(customer_id: str, principal: AuthPrincipal = Depends(get_current_principal),
                 db: Session = Depends(get_db)) -> dict:
    customer = db.scalar(select(Customer).where(
        Customer.organization_id == principal.user.organization_id,
        (Customer.external_id == customer_id) | (Customer.id == customer_id),
    ))
    if not customer or not can_access_customer(db, principal.user, customer):
        raise HTTPException(status_code=404, detail="Müşteri bulunamadı.")
    contact = customer.contacts[0] if customer.contacts else None
    return {"integration_mode": "SIMULATED CRM — DATABASE BACKED", "id": customer.id,
            "customer_id": customer.external_id, "name": customer.name,
            "sector": customer.sector, "city": customer.city, "status": customer.status,
            "contact": ({"name": contact.full_name, "title": contact.title,
                         "email": contact.email, "phone": contact.phone} if contact else None)}


@router.get("/customers/{customer_id}/activities")
def get_customer_activities(customer_id: str, limit: int = Query(default=10, ge=1, le=30),
                            principal: AuthPrincipal = Depends(get_current_principal),
                            db: Session = Depends(get_db)) -> dict:
    customer = db.scalar(select(Customer).where(
        Customer.organization_id == principal.user.organization_id,
        (Customer.external_id == customer_id) | (Customer.id == customer_id),
    ))
    if not customer or not can_access_customer(db, principal.user, customer, "crm.activity.read"):
        raise HTTPException(status_code=404, detail="Müşteri bulunamadı.")
    rows = db.scalars(visible_activity_query(db, principal.user, customer.id)
                      .order_by(CRMActivity.occurred_at.desc()).limit(limit)).all()
    return {"integration_mode": "SIMULATED CRM — DATABASE BACKED", "activities": [
        {"id": row.id, "activity_type": row.activity_type, "subject": row.subject,
         "description": row.description, "occurred_at": row.occurred_at.isoformat(),
         "owner_id": row.owner_id, "status": row.status} for row in rows]}


@router.get("/opportunities/open")
def open_opportunities(limit: int = Query(default=20, ge=1, le=30),
                       principal: AuthPrincipal = Depends(get_current_principal),
                       db: Session = Depends(get_db)) -> dict:
    return crm_get_open_opportunities(db, principal.user, OpportunitiesArgs(limit=limit))


@router.get("/tasks/my")
def my_tasks(overdue_only: bool = False, limit: int = Query(default=20, ge=1, le=30),
             principal: AuthPrincipal = Depends(get_current_principal),
             db: Session = Depends(get_db)) -> dict:
    return crm_get_my_tasks(db, principal.user, TasksArgs(overdue_only=overdue_only, limit=limit))
