"""Knowledge-base management: upload -> validate -> extract -> chunk -> embed -> index.

Processing is synchronous inside the request: with the assignment's limits (20 pages,
10 MB) a document is indexed in seconds. All writes for one upload happen in one
transaction, and the stored file is removed again if anything fails, so a failed upload
never leaves half-indexed data behind.
"""

import logging
import uuid
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    AIServiceError,
    ConflictError,
    DocumentProcessingError,
    DocumentValidationError,
    NotFoundError,
)
from app.models.document import Document, DocumentChunk, DocumentStatus
from app.rag.chunker import chunk_pages
from app.rag.embeddings import Embedder, embedding_input
from app.rag.pdf_processor import extract_pdf, validate_upload_metadata

logger = logging.getLogger(__name__)


def safe_display_name(filename: str) -> str:
    """Strip any path components a client may send; keep a readable name for citations."""
    name = Path(filename.replace("\\", "/")).name.strip()
    return name[:255] or "document.pdf"


class DocumentService:
    def __init__(self, db: Session, settings: Settings, embedder: Embedder):
        self.db = db
        self.settings = settings
        self.embedder = embedder

    # ------------------------------------------------------------ queries (always tenant-scoped)
    def list(self, organization_id: str) -> list[Document]:
        stmt = (select(Document).where(Document.organization_id == organization_id)
                .order_by(Document.created_at.desc()))
        return list(self.db.scalars(stmt))

    def count(self, organization_id: str) -> int:
        return self.db.scalar(select(func.count(Document.id)).where(Document.organization_id == organization_id)) or 0

    def get(self, organization_id: str, document_id: str) -> Document:
        # Filtering by organization_id means another tenant's id behaves exactly like a missing one.
        doc = self.db.scalar(select(Document).where(Document.id == document_id,
                                                    Document.organization_id == organization_id))
        if doc is None:
            raise NotFoundError("Document not found.", code="document_not_found")
        return doc

    # ------------------------------------------------------------ commands
    async def upload(self, organization_id: str, filename: str | None, data: bytes,
                     replace_document_id: str | None = None) -> Document:
        validate_upload_metadata(filename, len(data), self.settings)
        display_name = safe_display_name(filename or "")

        replacing = self.get(organization_id, replace_document_id) if replace_document_id else None
        if replacing is None:
            if self.count(organization_id) >= self.settings.max_documents_per_org:
                raise DocumentValidationError(
                    f"Your knowledge base already has the maximum of {self.settings.max_documents_per_org} "
                    "documents. Delete or replace a document to upload a new one.",
                    code="document_limit_reached",
                )
            duplicate = self.db.scalar(select(Document.id).where(Document.organization_id == organization_id,
                                                                 Document.filename == display_name))
            if duplicate:
                raise ConflictError(f"A document named '{display_name}' already exists. "
                                    "Use 'Replace' to upload a new version.", code="duplicate_document")

        extracted = extract_pdf(data, display_name, self.settings)
        chunks = chunk_pages(extracted.pages, self.settings.chunk_size_chars, self.settings.chunk_overlap_chars)
        if not chunks:
            raise DocumentValidationError(f"'{display_name}' contains no usable text.", code="no_text")

        try:
            vectors = await self.embedder.embed([embedding_input(display_name, c.text) for c in chunks])
        except AIServiceError as exc:
            raise AIServiceError(f"'{display_name}' could not be indexed because the embedding service is "
                                 "unavailable. Please try again shortly.") from exc

        org_dir = self.settings.storage_dir / organization_id
        org_dir.mkdir(parents=True, exist_ok=True)
        stored_filename = f"{uuid.uuid4().hex}.pdf"
        stored_path = org_dir / stored_filename
        stored_path.write_bytes(data)

        old_stored: Path | None = None
        try:
            if replacing is not None:
                old_stored = org_dir / replacing.stored_filename
                self.db.delete(replacing)
                self.db.flush()
            doc = Document(organization_id=organization_id, filename=display_name, stored_filename=stored_filename,
                           size_bytes=len(data), page_count=extracted.page_count, chunk_count=len(chunks),
                           status=DocumentStatus.READY, embedding_model=self.embedder.model_name)
            self.db.add(doc)
            self.db.flush()
            self.db.add_all(
                DocumentChunk(organization_id=organization_id, document_id=doc.id, document_name=display_name,
                              page_number=c.page_number, chunk_index=c.chunk_index, text=c.text,
                              embedding=vector, embedding_model=self.embedder.model_name)
                for c, vector in zip(chunks, vectors, strict=True)
            )
            self.db.commit()
        except Exception as exc:
            self.db.rollback()
            stored_path.unlink(missing_ok=True)
            logger.exception("Failed to store document %s", display_name, exc_info=exc)
            raise DocumentProcessingError(f"'{display_name}' could not be saved. Please try again.") from exc

        if old_stored is not None:
            old_stored.unlink(missing_ok=True)
        logger.info("Indexed %s for org %s: %d pages, %d chunks", display_name, organization_id,
                    extracted.page_count, len(chunks))
        return doc

    def delete(self, organization_id: str, document_id: str) -> None:
        doc = self.get(organization_id, document_id)
        stored = self.settings.storage_dir / organization_id / doc.stored_filename
        self.db.delete(doc)  # chunks go with it (ORM cascade + ON DELETE CASCADE)
        self.db.commit()
        stored.unlink(missing_ok=True)

    async def reindex(self, organization_id: str) -> int:
        """Re-embed chunks created with a different embedding model (e.g. after adding an API key)."""
        stale = list(self.db.scalars(select(DocumentChunk).where(
            DocumentChunk.organization_id == organization_id,
            DocumentChunk.embedding_model != self.embedder.model_name)))
        if not stale:
            return 0
        vectors = await self.embedder.embed([embedding_input(c.document_name, c.text) for c in stale])
        for chunk, vector in zip(stale, vectors, strict=True):
            chunk.embedding = vector
            chunk.embedding_model = self.embedder.model_name
        for doc in self.list(organization_id):
            doc.embedding_model = self.embedder.model_name
        self.db.commit()
        return len({c.document_id for c in stale})

    def stale_count(self, organization_id: str) -> int:
        return self.db.scalar(select(func.count(Document.id)).where(
            Document.organization_id == organization_id,
            Document.embedding_model != self.embedder.model_name)) or 0
