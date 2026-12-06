from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthPrincipal, get_current_principal
from app.db.database import get_db
from app.db.models import Conversation, Message, utcnow

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


class ConversationCreate(BaseModel):
    title: str = Field(default="Yeni konuşma", min_length=1, max_length=180)


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=180)
    archived: bool | None = None


def owned_conversation(db: Session, principal: AuthPrincipal, conversation_id: str) -> Conversation:
    conversation = db.scalar(select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.user_id == principal.user.id,
        Conversation.organization_id == principal.user.organization_id,
    ))
    if not conversation:
        raise HTTPException(status_code=404, detail="Konuşma bulunamadı.")
    return conversation


def conversation_view(conversation: Conversation, include_messages: bool = False) -> dict:
    result = {"id": conversation.id, "title": conversation.title,
              "archived": conversation.archived_at is not None,
              "created_at": conversation.created_at.isoformat(),
              "updated_at": conversation.updated_at.isoformat()}
    if include_messages:
        result["messages"] = [{"id": message.id, "role": message.role, "content": message.content,
                               "provider": message.provider, "model": message.model,
                               "usage": message.usage, "created_at": message.created_at.isoformat()}
                              for message in conversation.messages]
    return result


@router.post("")
def create_conversation(body: ConversationCreate, principal: AuthPrincipal = Depends(get_current_principal),
                        db: Session = Depends(get_db)) -> dict:
    conversation = Conversation(organization_id=principal.user.organization_id,
                                user_id=principal.user.id, title=body.title.strip())
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation_view(conversation)


@router.get("")
def list_conversations(principal: AuthPrincipal = Depends(get_current_principal),
                       db: Session = Depends(get_db), include_archived: bool = False) -> dict:
    statement = select(Conversation).where(
        Conversation.organization_id == principal.user.organization_id,
        Conversation.user_id == principal.user.id,
    )
    if not include_archived:
        statement = statement.where(Conversation.archived_at.is_(None))
    rows = db.scalars(statement.order_by(Conversation.updated_at.desc()).limit(100)).all()
    return {"conversations": [conversation_view(row) for row in rows]}


@router.get("/{conversation_id}")
def get_conversation(conversation_id: str, principal: AuthPrincipal = Depends(get_current_principal),
                     db: Session = Depends(get_db)) -> dict:
    conversation = owned_conversation(db, principal, conversation_id)
    return conversation_view(conversation, include_messages=True)


@router.patch("/{conversation_id}")
def update_conversation(conversation_id: str, body: ConversationUpdate,
                        principal: AuthPrincipal = Depends(get_current_principal),
                        db: Session = Depends(get_db)) -> dict:
    conversation = owned_conversation(db, principal, conversation_id)
    if body.title is not None:
        conversation.title = body.title.strip()
    if body.archived is True:
        conversation.archived_at = utcnow()
    elif body.archived is False:
        conversation.archived_at = None
    db.commit()
    db.refresh(conversation)
    return conversation_view(conversation)
