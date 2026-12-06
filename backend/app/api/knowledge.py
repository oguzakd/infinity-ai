from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.auth import AuthPrincipal, get_current_principal
from app.db.database import get_db
from app.services.knowledge import get_knowledge_document, search_knowledge, visible_documents
from app.services.permissions import has_permission

router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge"])


def _authorize(db: Session, principal: AuthPrincipal) -> None:
    if not has_permission(db, principal.user, "knowledge.read"):
        raise HTTPException(status_code=403, detail="Bilgi tabanına erişim yetkiniz yok.")


@router.get("")
def list_documents(q: str | None = Query(default=None, max_length=200),
                   limit: int = Query(default=50, ge=1, le=100),
                   principal: AuthPrincipal = Depends(get_current_principal),
                   db: Session = Depends(get_db)) -> dict:
    _authorize(db, principal)
    docs = visible_documents(db, principal.user, limit=500)
    if q:
        needle = q.casefold()
        docs = [doc for doc in docs if needle in doc.title.casefold() or needle in doc.content.casefold()]
    return {"documents": [{"document_id": doc.id, "title": doc.title,
        "access_scope": doc.access_scope, "department_id": doc.department_id,
        "source": "fictional demo knowledge base"} for doc in docs[:limit]]}


@router.get("/search")
def search(q: str = Query(min_length=2, max_length=400),
           limit: int = Query(default=5, ge=1, le=10),
           principal: AuthPrincipal = Depends(get_current_principal),
           db: Session = Depends(get_db)) -> dict:
    _authorize(db, principal)
    return search_knowledge(db, principal.user, q, limit)


@router.get("/{document_id}")
def get_document(document_id: str, principal: AuthPrincipal = Depends(get_current_principal),
                 db: Session = Depends(get_db)) -> dict:
    _authorize(db, principal)
    document = get_knowledge_document(db, principal.user, document_id)
    if not document:
        raise HTTPException(status_code=404, detail="Belge bulunamadı veya erişim kapsamınız dışında.")
    return {"document": document}
