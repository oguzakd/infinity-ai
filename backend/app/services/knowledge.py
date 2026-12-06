from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import KnowledgeDocument, KnowledgeDocumentMetadata, Role, User
from app.services.permissions import has_permission

TOKEN = re.compile(r"[\wğüşöçıİĞÜŞÖÇ]+", re.IGNORECASE)
STOPWORDS = {"ve", "ile", "bir", "bu", "için", "olan", "olarak", "nasıl", "nedir", "mi", "mı", "mu", "mü"}


@dataclass(frozen=True)
class Chunk:
    document: KnowledgeDocument
    index: int
    text: str
    terms: tuple[str, ...]


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold().replace("i\u0307", "i")


def _terms(text: str) -> tuple[str, ...]:
    return tuple(token for token in TOKEN.findall(_normalize(text)) if token not in STOPWORDS and len(token) > 1)


def _authorized(db: Session, user: User, document: KnowledgeDocument) -> bool:
    if document.organization_id != user.organization_id:
        return False
    if document.access_scope == "private":
        return document.owner_id == user.id and has_permission(db, user, "knowledge.read")
    if document.access_scope == "department":
        if not document.department_id or not has_permission(db, user, "knowledge.read"):
            return False
        return user.role == Role.EXECUTIVE or user.department_id == document.department_id or (
            user.role == Role.EXECUTIVE_ASSISTANT and has_permission(db, user, "knowledge.read",
                scope_type="department", scope_id=document.department_id))
    return document.access_scope == "organization" and has_permission(db, user, "knowledge.read")


def visible_documents(db: Session, user: User, query: str | None = None, limit: int = 50) -> list[KnowledgeDocument]:
    if not has_permission(db, user, "knowledge.read"):
        return []
    statement = select(KnowledgeDocument).where(
        KnowledgeDocument.organization_id == user.organization_id).order_by(KnowledgeDocument.title).limit(500)
    if query:
        # SQL prefilter reduces candidates; final scoring stays deterministic and Unicode-aware.
        statement = statement.where(KnowledgeDocument.title.contains(query, autoescape=True) |
                                    KnowledgeDocument.content.contains(query, autoescape=True))
    rows = db.scalars(statement).all()
    return [row for row in rows if _authorized(db, user, row)][:max(1, min(limit, 100))]


def _chunks(document: KnowledgeDocument, size: int = 520, overlap: int = 80) -> list[Chunk]:
    text = document.content.strip()
    chunks = []
    start = 0
    while start < len(text):
        stop = min(len(text), start + size)
        if stop < len(text):
            boundary = text.rfind("\n", start + size // 2, stop)
            if boundary < 0:
                boundary = text.rfind(". ", start + size // 2, stop)
            if boundary > start:
                stop = boundary + (2 if text[boundary:boundary+2] == ". " else 1)
        content = text[start:stop].strip()
        if content:
            chunks.append(Chunk(document, len(chunks), content, _terms(content)))
        if stop >= len(text):
            break
        start = max(start + 1, stop - overlap)
    return chunks


def search_knowledge(db: Session, user: User, query: str, limit: int = 5) -> dict:
    if not has_permission(db, user, "knowledge.read"):
        raise PermissionError("Şirket bilgi tabanına erişim yetkiniz yok.")
    query_terms = set(_terms(query[:400]))
    if not query_terms:
        return {"results": [], "message": "Bilgi tabanında yeterli bilgi bulunamadı."}
    documents = visible_documents(db, user, limit=500)
    placeholder = "bu metin yalnızca infinity ai kurgusal demo ortamı için hazırlanmıştır"
    chunks = [chunk for document in documents
              if placeholder not in _normalize(document.content)
              for chunk in _chunks(document)]
    if not chunks:
        return {"results": [], "message": "Bilgi tabanında yeterli bilgi bulunamadı."}
    document_frequency: dict[str, int] = {}
    for chunk in chunks:
        for term in query_terms.intersection(chunk.terms):
            document_frequency[term] = document_frequency.get(term, 0) + 1
    avg_length = sum(len(chunk.terms) for chunk in chunks) / max(1, len(chunks))
    scored = []
    for chunk in chunks:
        frequencies = {term: chunk.terms.count(term) for term in query_terms if term in chunk.terms}
        if not frequencies:
            continue
        score = 0.0
        for term, freq in frequencies.items():
            idf = math.log(1 + (len(chunks) - document_frequency.get(term, 0) + .5) /
                           (document_frequency.get(term, 0) + .5))
            score += idf * freq * 2.2 / (freq + 1.2 * (.25 + .75 * len(chunk.terms) / max(1.0, avg_length)))
        scored.append((score, chunk))
    scored.sort(key=lambda pair: (-pair[0], pair[1].document.title, pair[1].index))
    results = [{"document_id": chunk.document.id, "title": chunk.document.title,
                "chunk": chunk.index, "snippet": chunk.text[:650], "relevance": round(score, 4),
                "source_reference": f"{chunk.document.title} · bölüm {chunk.index + 1}"}
               for score, chunk in scored[:max(1, min(limit, 10))]]
    return {"results": results,
            "message": "Kaynaklardan alıntılanan bilgi." if results else "Bilgi tabanında yeterli bilgi bulunamadı."}


def get_knowledge_document(db: Session, user: User, document_id: str) -> dict | None:
    row = db.scalar(select(KnowledgeDocument).where(
        KnowledgeDocument.id == document_id, KnowledgeDocument.organization_id == user.organization_id))
    if not row or not _authorized(db, user, row):
        return None
    metadata = db.scalars(select(KnowledgeDocumentMetadata).where(
        KnowledgeDocumentMetadata.document_id == row.id)).all()
    return {"document_id": row.id, "title": row.title, "content": row.content,
            "access_scope": row.access_scope,
            "metadata": {item.key: item.value for item in metadata}}
