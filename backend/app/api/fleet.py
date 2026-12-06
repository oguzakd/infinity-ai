from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.fleet_tools import (DeviceQuery, ShipmentQuery, VehicleQuery,
    _devices, _shipments, _vehicle_location)
from app.core.auth import AuthPrincipal, get_current_principal
from app.db.database import get_db
from app.db.models import Customer, Vehicle, VehicleLocation
from app.services.permissions import has_permission, visible_customers
from app.agents.fleet_tools import _point

router = APIRouter(prefix="/api/v1/fleet", tags=["simulated-fleet"])


@router.get("/customers")
def customer_locations(principal: AuthPrincipal = Depends(get_current_principal),
                       db: Session = Depends(get_db)) -> dict:
    user = principal.user
    if not has_permission(db, user, "location.read"):
        return {"available": False, "customers": [], "integration_mode": "NOT_CONFIGURED"}
    rows = db.scalars(visible_customers(db, user, "crm.read").order_by(Customer.name).limit(500)).all()
    return {"available": True, "customers": [{
        "customer_id": row.external_id, "name": row.name, "city": row.city,
        "coordinates": ({"latitude": _point(row.city)[0], "longitude": _point(row.city)[1]}
            if _point(row.city) else None),
        "location_type": "fictional city-center anchor", "integration_mode": "SIMULATED"}
        for row in rows], "integration_mode": "SIMULATED LOCATION DATA"}


@router.get("/vehicles")
def vehicles(principal: AuthPrincipal = Depends(get_current_principal),
             db: Session = Depends(get_db)) -> dict:
    user = principal.user
    if not has_permission(db, user, "vehicle.read"):
        return {"available": False, "vehicles": [], "integration_mode": "NOT_CONFIGURED"}
    base = select(Vehicle).where(Vehicle.organization_id == user.organization_id)
    if user.role.value == "SALES_REPRESENTATIVE":
        return {"available": False, "vehicles": [], "integration_mode": "NOT_AUTHORIZED"}
    rows = db.scalars(base.order_by(Vehicle.vehicle_code)).all()
    values = []
    for row in rows:
        point = db.scalar(select(VehicleLocation).where(
            VehicleLocation.vehicle_id == row.id).order_by(VehicleLocation.captured_at.desc()).limit(1))
        values.append({"vehicle_code": row.vehicle_code, "plate": row.fictional_plate,
            "status": row.status, "city": point.city if point else None,
            "latitude": float(point.latitude) if point else None,
            "longitude": float(point.longitude) if point else None,
            "last_updated_at": point.captured_at.isoformat() if point else None,
            "integration_mode": "SIMULATED"})
    return {"available": True, "vehicles": values,
        "integration_mode": "SIMULATED VEHICLE RECORDS"}


@router.get("/shipments")
def shipments(delayed_only: bool = False, limit: int = Query(default=30, ge=1, le=100),
              principal: AuthPrincipal = Depends(get_current_principal),
              db: Session = Depends(get_db)) -> dict:
    return _shipments(db, principal.user, ShipmentQuery(limit=min(limit, 20)),
        "delayed" if delayed_only else "customer")


@router.get("/devices/offline")
def offline_devices(principal: AuthPrincipal = Depends(get_current_principal),
                    db: Session = Depends(get_db)) -> dict:
    user = principal.user
    if not has_permission(db, user, "mdm.read"):
        return {"available": False, "devices": [], "integration_mode": "NOT_CONFIGURED"}
    return _devices(db, user, DeviceQuery(limit=20), "offline")
