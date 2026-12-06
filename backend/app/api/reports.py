from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.auth import AuthPrincipal, get_current_principal
from app.db.database import get_db
from app.db.models import ReportArtifact
from app.services.permissions import has_permission
from app.services.reporting import generate_report, report_view, resolve_report_file

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


class ReportInput(BaseModel):
    file_format: str = Field(pattern="^(pdf|xlsx)$")
    date_from: date | None = None
    date_to: date | None = None


def _authorize(principal: AuthPrincipal, db: Session) -> None:
    if not has_permission(db, principal.user, "reports.read"):
        raise HTTPException(status_code=403, detail="Rapor verisine erişim yetkiniz yok.")


@router.post("")
def create_report(body: ReportInput, report_type: str = Query(default="sales", max_length=80),
                  principal: AuthPrincipal = Depends(get_current_principal),
                  db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> dict:
    _authorize(principal, db)
    try:
        artifact = generate_report(db, principal.user, report_type, body.file_format,
                                   body.date_from, body.date_to, settings=settings)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"report": report_view(artifact), "integration_mode": "LOCAL GENERATED FILE"}


@router.get("")
def list_reports(limit: int = Query(default=30, ge=1, le=100),
                 principal: AuthPrincipal = Depends(get_current_principal),
                 db: Session = Depends(get_db)) -> dict:
    _authorize(principal, db)
    rows = db.scalars(select(ReportArtifact).where(
        ReportArtifact.organization_id == principal.user.organization_id,
        ReportArtifact.owner_id == principal.user.id,
    ).order_by(ReportArtifact.created_at.desc()).limit(limit)).all()
    return {"reports": [report_view(row) for row in rows]}


@router.get("/{report_id}")
def get_report(report_id: str, principal: AuthPrincipal = Depends(get_current_principal),
               db: Session = Depends(get_db)) -> dict:
    _authorize(principal, db)
    row = db.scalar(select(ReportArtifact).where(
        ReportArtifact.id == report_id,
        ReportArtifact.organization_id == principal.user.organization_id,
        ReportArtifact.owner_id == principal.user.id,
    ))
    if not row:
        raise HTTPException(status_code=404, detail="Rapor bulunamadı.")
    return {"report": report_view(row)}


@router.get("/{report_id}/download")
def download_report(report_id: str, principal: AuthPrincipal = Depends(get_current_principal),
                    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> FileResponse:
    _authorize(principal, db)
    row = db.scalar(select(ReportArtifact).where(
        ReportArtifact.id == report_id,
        ReportArtifact.organization_id == principal.user.organization_id,
        ReportArtifact.owner_id == principal.user.id,
    ))
    if not row:
        raise HTTPException(status_code=404, detail="Rapor bulunamadı.")
    try:
        path = resolve_report_file(row, settings)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail="Rapor dosyası bulunamadı.") from exc
    media_type = "application/pdf" if row.file_format == "pdf" else \
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return FileResponse(path, media_type=media_type,
                        filename=f"infinity-ai-{row.id}.{row.file_format}")
