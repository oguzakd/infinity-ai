from __future__ import annotations

import math
import unicodedata
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.contracts import StrictToolInput
from app.core.auth import AuthPrincipal
from app.db.models import (Customer, ManagedDevice, Shipment, ToolExecution, User,
                           Vehicle, VehicleLocation, utcnow)
from app.services.permissions import has_permission, visible_customers

# City-center anchors are illustrative points and aren't customer premises or live GPS.
CITY_POINTS = {
    "istanbul": (41.0082, 28.9784), "ankara": (39.9334, 32.8597),
    "izmir": (38.4237, 27.1428), "bursa": (40.1885, 29.0610),
    "antalya": (36.8969, 30.7133), "adana": (37.0000, 35.3213),
    "konya": (37.8746, 32.4932), "gaziantep": (37.0662, 37.3833),
    "kayseri": (38.7312, 35.4787), "samsun": (41.2867, 36.3300),
    "trabzon": (41.0027, 39.7168), "eskisehir": (39.7667, 30.5256),
    "eskişehir": (39.7667, 30.5256), "mersin": (36.8121, 34.6415),
    "diyarbakır": (37.9144, 40.2306), "diyarbakir": (37.9144, 40.2306),
}
DEMO_OFFICE = (41.0082, 28.9784)


class Query(StrictToolInput):
    limit: int = Field(default=10, ge=1, le=30)


class CustomerQuery(Query):
    customer_id: str = Field(min_length=1, max_length=80)


class NearbyQuery(Query):
    city: str = Field(min_length=2, max_length=80)
    radius_km: float = Field(default=25, gt=0, le=500)


class DistanceQuery(StrictToolInput):
    from_city: str = Field(min_length=2, max_length=80)
    to_city: str = Field(min_length=2, max_length=80)


class VehicleQuery(Query):
    vehicle_code: str | None = Field(default=None, max_length=40)


class ShipmentQuery(Query):
    customer_id: str | None = Field(default=None, max_length=80)
    shipment_number: str | None = Field(default=None, max_length=50)


class DeviceQuery(Query):
    device_code: str | None = Field(default=None, max_length=50)


@dataclass(frozen=True)
class Spec:
    name: str
    agent: str
    model: type[StrictToolInput]
    permission: str
    fn: Any


def _key(city: str) -> str:
    value = unicodedata.normalize("NFKD", city.strip().casefold())
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return value.replace("ı", "i")


def _point(city: str) -> tuple[float, float] | None:
    return CITY_POINTS.get(_key(city))


def _haversine(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    dlat, dlon = lat2 - lat1, lon2 - lon1
    value = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371.0088 * 2 * math.asin(math.sqrt(value))


def _customer(db: Session, user: User, external_id: str) -> Customer | None:
    return db.scalar(visible_customers(db, user, "crm.read").where(
        (Customer.external_id == external_id) | (Customer.id == external_id)))


def _customer_location(db: Session, user: User, args: CustomerQuery) -> dict:
    row = _customer(db, user, args.customer_id)
    if not row:
        return {"error": "Müşteri yok veya erişim kapsamı dışında."}
    point = _point(row.city)
    return {"customer_id": row.external_id, "city": row.city,
        "coordinates": {"latitude": point[0], "longitude": point[1]} if point else None,
        "location_type": "fictional city-center estimate", "road_distance_or_travel_time": None}


def _nearby(db: Session, user: User, args: NearbyQuery) -> dict:
    center = _point(args.city)
    if not center:
        return {"error": "Bu şehir için kurgusal merkez noktası tanımlı değil."}
    rows = db.scalars(visible_customers(db, user, "crm.read").order_by(Customer.name).limit(500)).all()
    result = []
    for row in rows:
        point = _point(row.city)
        if point:
            distance = _haversine(center, point)
            if distance <= args.radius_km:
                result.append({"customer_id": row.external_id, "name": row.name,
                    "city": row.city, "straight_line_km": round(distance, 1)})
    result.sort(key=lambda item: item["straight_line_km"])
    return {"center_city": args.city, "customers": result[:args.limit],
        "distance_type": "straight-line Haversine from fictional city-center anchors",
        "traffic_or_road_routes": False}


def _distance(_db: Session, _user: User, args: DistanceQuery) -> dict:
    first, second = _point(args.from_city), _point(args.to_city)
    if not first or not second:
        return {"error": "Şehirlerden biri için kurgusal merkez noktası tanımlı değil."}
    return {"from_city": args.from_city, "to_city": args.to_city,
        "straight_line_km": round(_haversine(first, second), 1),
        "distance_type": "straight-line Haversine; not a road route", "travel_time": None}


def _suggest(db: Session, user: User, args: Query) -> dict:
    rows = db.scalars(visible_customers(db, user, "crm.read").order_by(Customer.name).limit(500)).all()
    picks = []
    for row in rows:
        point = _point(row.city)
        if point:
            picks.append((row, _haversine(DEMO_OFFICE, point)))
    picks.sort(key=lambda item: item[1])
    return {"anchor": "kurgusal İstanbul ofis noktası", "suggestions": [
        {"customer_id": row.external_id, "name": row.name, "city": row.city,
         "straight_line_km": round(distance, 1)} for row, distance in picks[:args.limit]],
        "travel_time_or_road_route": None}


def _vehicle(db: Session, user: User, args: VehicleQuery) -> dict:
    query = select(Vehicle).where(Vehicle.organization_id == user.organization_id)
    if args.vehicle_code:
        query = query.where((Vehicle.vehicle_code == args.vehicle_code) | (Vehicle.fictional_plate == args.vehicle_code))
    rows = db.scalars(query.order_by(Vehicle.vehicle_code).limit(args.limit)).all()
    return {"integration_mode": "SIMULATED VEHICLE RECORDS", "vehicles": [
        {"vehicle_code": row.vehicle_code, "plate": row.fictional_plate, "status": row.status}
        for row in rows], "count": len(rows)}


def _vehicle_location(db: Session, user: User, args: VehicleQuery, history: bool = False) -> dict:
    query = select(Vehicle).where(Vehicle.organization_id == user.organization_id)
    if args.vehicle_code:
        query = query.where((Vehicle.vehicle_code == args.vehicle_code) | (Vehicle.fictional_plate == args.vehicle_code))
    vehicles = db.scalars(query.limit(args.limit)).all()
    result = []
    for vehicle in vehicles:
        locations = db.scalars(select(VehicleLocation).where(VehicleLocation.vehicle_id == vehicle.id)
            .order_by(VehicleLocation.captured_at.desc()).limit(args.limit if history else 1)).all()
        result.append({"vehicle_code": vehicle.vehicle_code, "status": vehicle.status,
            "locations": [{"city": loc.city, "latitude": float(loc.latitude), "longitude": float(loc.longitude),
                           "captured_at": loc.captured_at.isoformat(), "simulated": True} for loc in locations]})
    return {"integration_mode": "SIMULATED VEHICLE LOCATIONS", "vehicles": result}


def _vehicle_alerts(db: Session, user: User, args: VehicleQuery) -> dict:
    data = _vehicle(db, user, args)
    return {"integration_mode": data["integration_mode"], "alerts": [
        {"vehicle_code": row["vehicle_code"], "alert": f"Recorded status: {row['status']}"}
        for row in data["vehicles"] if row["status"].casefold() not in {"active", "online", "available"}]}


def _shipments(db: Session, user: User, args: ShipmentQuery, mode: str) -> dict:
    allowed = visible_customers(db, user, "shipment.read").with_only_columns(Customer.id).subquery()
    query = select(Shipment, Customer).join(Customer, Customer.id == Shipment.customer_id).where(
        Shipment.organization_id == user.organization_id, Customer.id.in_(select(allowed.c.id)))
    if args.customer_id:
        query = query.where((Customer.external_id == args.customer_id) | (Customer.id == args.customer_id))
    if args.shipment_number:
        query = query.where(Shipment.shipment_number == args.shipment_number)
    now = utcnow()
    rows = db.execute(query.order_by(Shipment.expected_at).limit(args.limit)).all()
    out = []
    for row, customer in rows:
        delayed = row.status.casefold() not in {"delivered", "cancelled"} and row.expected_at < now
        if mode == "delayed" and not delayed:
            continue
        out.append({"shipment_number": row.shipment_number, "customer_id": customer.external_id,
            "customer_name": customer.name, "status": row.status, "expected_at": row.expected_at.isoformat(),
            "delivered_at": row.delivered_at.isoformat() if row.delivered_at else None,
            "delayed_by_recorded_eta": delayed, "integration_mode": "SIMULATED ARVATO DATA"})
    return {"shipments": out, "count": len(out), "integration_mode": "SIMULATED ARVATO DATA"}


def _devices(db: Session, user: User, args: DeviceQuery, mode: str) -> dict:
    query = select(ManagedDevice).where(ManagedDevice.organization_id == user.organization_id)
    if args.device_code:
        query = query.where(ManagedDevice.device_code == args.device_code)
    if user.role.value == "SALES_REPRESENTATIVE":
        query = query.where(ManagedDevice.owner_id == user.id)
    elif user.role.value == "SALES_DIRECTOR":
        query = query.join(User, User.id == ManagedDevice.owner_id).where(User.department_id == user.department_id)
    rows = db.scalars(query.order_by(ManagedDevice.device_code).limit(args.limit)).all()
    now = utcnow()
    result = [{"device_code": row.device_code, "platform": row.platform, "status": row.status,
        "last_contact_at": row.last_seen_at.isoformat(),
        "stale_contact": row.last_seen_at < now - timedelta(days=1),
        "alert": row.status.casefold() != "online" or row.last_seen_at < now - timedelta(days=1),
        "integration_mode": "SIMULATED MDM DATA"} for row in rows]
    if mode == "offline":
        result = [row for row in result if row["status"].casefold() != "online" or row["stale_contact"]]
    elif mode == "alerts":
        result = [row for row in result if row["alert"]]
    return {"devices": result, "count": len(result), "integration_mode": "SIMULATED MDM DATA"}


def build_fleet_registry(db: Session, principal: AuthPrincipal, execution_id: str,
                         message: str, agent_ids: set[str]):
    specs = [
        Spec("location_get_current_demo_location", "location_agent", Query, "location.read",
            lambda _args: {"city": "İstanbul", "latitude": DEMO_OFFICE[0], "longitude": DEMO_OFFICE[1], "fictional": True}),
        Spec("location_get_customer_location", "location_agent", CustomerQuery, "location.read", lambda a: _customer_location(db, principal.user, a)),
        Spec("location_find_nearby_customers", "location_agent", NearbyQuery, "location.read", lambda a: _nearby(db, principal.user, a)),
        Spec("location_calculate_distance", "location_agent", DistanceQuery, "location.read", lambda a: _distance(db, principal.user, a)),
        Spec("location_suggest_customer_visit", "location_agent", Query, "location.read", lambda a: _suggest(db, principal.user, a)),
        Spec("vehicle_list", "vehicle_agent", VehicleQuery, "vehicle.read", lambda a: _vehicle(db, principal.user, a)),
        Spec("vehicle_get_status", "vehicle_agent", VehicleQuery, "vehicle.read", lambda a: _vehicle(db, principal.user, a)),
        Spec("vehicle_get_location", "vehicle_agent", VehicleQuery, "vehicle.read", lambda a: _vehicle_location(db, principal.user, a)),
        Spec("vehicle_get_location_history", "vehicle_agent", VehicleQuery, "vehicle.read", lambda a: _vehicle_location(db, principal.user, a, True)),
        Spec("vehicle_get_alerts", "vehicle_agent", VehicleQuery, "vehicle.read", lambda a: _vehicle_alerts(db, principal.user, a)),
        Spec("arvato_get_shipment", "arvato_agent", ShipmentQuery, "shipment.read", lambda a: _shipments(db, principal.user, a, "one")),
        Spec("arvato_get_customer_shipments", "arvato_agent", ShipmentQuery, "shipment.read", lambda a: _shipments(db, principal.user, a, "customer")),
        Spec("arvato_get_delayed_shipments", "arvato_agent", ShipmentQuery, "shipment.read", lambda a: _shipments(db, principal.user, a, "delayed")),
        Spec("arvato_get_delivery_status", "arvato_agent", ShipmentQuery, "shipment.read", lambda a: _shipments(db, principal.user, a, "one")),
        Spec("soti_list_devices", "soti_agent", DeviceQuery, "mdm.read", lambda a: _devices(db, principal.user, a, "all")),
        Spec("soti_get_device_status", "soti_agent", DeviceQuery, "mdm.read", lambda a: _devices(db, principal.user, a, "all")),
        Spec("soti_get_offline_devices", "soti_agent", DeviceQuery, "mdm.read", lambda a: _devices(db, principal.user, a, "offline")),
        Spec("soti_get_device_alerts", "soti_agent", DeviceQuery, "mdm.read", lambda a: _devices(db, principal.user, a, "alerts")),
    ]
    from app.agents.registry import select_candidate_tools
    schemas, handlers = [], {}
    for spec in specs:
        if spec.agent not in agent_ids or not has_permission(db, principal.user, spec.permission):
            continue
        if spec.name not in select_candidate_tools(message, spec.agent):
            continue
        schemas.append({"type": "function", "function": {"name": spec.name,
            "description": "Yalnızca yetki kapsamındaki kurgusal demo kayıtlarını oku; dış sistem çağrısı veya canlı GPS yok.",
            "parameters": spec.model.model_json_schema()}})

        async def handler(_spec=spec, **raw):
            try:
                args = _spec.model.model_validate(raw)
                result = _spec.fn(args)
                event = ToolExecution(agent_execution_id=execution_id, tool_identifier=_spec.name,
                    parameters=args.model_dump(mode="json"), status="succeeded", integration_mode="simulated",
                    result={"success": True, "data": result}, started_at=utcnow(), completed_at=utcnow())
                db.add(event); db.commit()
                return event.result
            except Exception as exc:
                db.rollback()
                raise ValueError("Demo kayıt sorgusu başarısız veya parametreler geçersiz.") from exc
        handlers[spec.name] = handler
    return schemas, handlers
