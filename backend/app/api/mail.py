from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy.orm import Session

from app.agents.business_tools import (LimitInput, MailReplyInput, ThreadInput,
    _mail_thread, _mail_unanswered, _mail_prepare_reply)
from app.agents.contracts import StrictToolInput
from app.core.auth import AuthPrincipal, get_current_principal
from app.db.database import get_db
from app.services.permissions import has_permission

router = APIRouter(prefix="/api/v1/mail", tags=["simulated-mail"])


class PrepareReplyBody(StrictToolInput):
    thread_id: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=2, max_length=4000)
    report_id: str | None = Field(default=None, max_length=80)


@router.get("/unanswered")
def unanswered(principal: AuthPrincipal = Depends(get_current_principal),
               db: Session = Depends(get_db)) -> dict:
    return _mail_unanswered(db, principal.user, LimitInput(limit=20))


@router.get("/threads/{thread_id}")
def thread(thread_id: str, principal: AuthPrincipal = Depends(get_current_principal),
           db: Session = Depends(get_db)) -> dict:
    result = _mail_thread(db, principal.user, ThreadInput(thread_id=thread_id))
    if result.get("error"):
        raise HTTPException(status_code=404, detail="E-posta dizisi bulunamadı veya erişim kapsamı dışında.")
    return {"thread": result, "integration_mode": "SIMULATED MAIL"}


@router.post("/replies/prepare")
def prepare_reply(body: PrepareReplyBody, principal: AuthPrincipal = Depends(get_current_principal),
                  db: Session = Depends(get_db)) -> dict:
    if not has_permission(db, principal.user, "mail.send.prepare"):
        raise HTTPException(status_code=403, detail="E-posta taslağı hazırlama yetkiniz yok.")
    result = _mail_prepare_reply(db, principal, MailReplyInput(**body.model_dump()), None)
    if result.get("error"):
        raise HTTPException(status_code=403, detail="Taslak bu kaynak veya ek için hazırlanamadı.")
    return {**result, "integration_mode": "SIMULATED MAIL — NO EXTERNAL SEND"}
