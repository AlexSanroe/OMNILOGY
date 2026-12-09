"""Document upload, safe storage, text extraction and previews."""
from __future__ import annotations

import hashlib
from typing import BinaryIO

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from config.constants import PREVIEWABLE_IMAGES, TEXT_EXTRACTABLE
from config.settings import MAX_UPLOAD_BYTES
from core.logging_config import logger
from core.permissions import can_edit_repository, can_view_repository, require
from core.storage import delete_stored_file, read_file_bytes, resolve_stored_path, save_file
from core.utilities import utcnow
from core.validation import ValidationError, clean_text
from database.models import DocumentExtraction, Repository, ResearchContribution, ResearchDocument, User
from services.revision_service import record_revision, repository_metadata

MAX_EXTRACT_CHARS = 2_000_000
MAX_PDF_PAGES = 500


def extract_text(relative_path: str, extension: str) -> tuple[str, int | None, str, str | None]:
    """Return text, page count, method, error. Never executes uploaded content."""
    path = resolve_stored_path(relative_path)
    ext = extension.lower()
    try:
        if ext == "pdf":
            import fitz  # PyMuPDF, lazy import keeps startup light
            parts: list[str] = []
            total = 0
            with fitz.open(path) as pdf:
                page_count = len(pdf)
                if pdf.needs_pass:
                    return "", page_count, "pymupdf", "PDF is password protected; text was not extracted."
                for page in pdf:
                    if total >= MAX_EXTRACT_CHARS:
                        break
                    text = page.get_text("text") or ""
                    if text:
                        parts.append(text)
                        total += len(text)
            return "\n\n".join(parts)[:MAX_EXTRACT_CHARS], page_count, "pymupdf", None
        if ext == "docx":
            from docx import Document
            document = Document(str(path))
            parts = [p.text for p in document.paragraphs if p.text.strip()]
            for table in document.tables[:50]:
                for row in table.rows[:500]:
                    cells = [cell.text.strip() for cell in row.cells]
                    if any(cells):
                        parts.append(" | ".join(cells))
            text = "\n".join(parts)
            return text[:MAX_EXTRACT_CHARS], None, "python-docx", None
        if ext in {"txt", "csv", "md"}:
            raw = read_file_bytes(relative_path, max_bytes=MAX_UPLOAD_BYTES)
            for encoding in ("utf-8-sig", "utf-8", "cp1252"):
                try:
                    text = raw.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue
            else:
                text = raw.decode("utf-8", errors="replace")
            return text[:MAX_EXTRACT_CHARS], None, "python-stdlib", None
    except Exception as exc:  # keep the file, report a sanitized error
        logger.warning("Extraction failed for document (%s): %s", ext, type(exc).__name__)
        return "", None, ext, f"Text extraction failed ({type(exc).__name__}). The original file was preserved."
    return "", None, ext, "Preview and text extraction are not available for this file type. The original file was preserved safely."


def _extraction_status(extension: str, text: str, error: str | None) -> str:
    if extension not in TEXT_EXTRACTABLE:
        return "unsupported"
    if error:
        return "failed"
    return "complete"


def upload_document(
    session: Session,
    repository: Repository,
    actor: User,
    file_obj: BinaryIO | bytes,
    *,
    filename: str,
    mime_type: str = "",
    description: str = "",
    contribution_id: int | None = None,
) -> ResearchDocument:
    require(can_edit_repository(session, actor, repository),
            "Only repository editors may upload documents.")
    if contribution_id is not None:
        contribution = session.get(ResearchContribution, contribution_id)
        if contribution is None or contribution.repository_id != repository.id:
            raise ValidationError("The selected contribution does not belong to this repository.")
    before = repository_metadata(repository)
    stored = None
    try:
        stored = save_file(
            file_obj, filename=filename, mime_type=mime_type,
            repository_uuid=repository.uuid,
        )
        previous_versions = session.scalar(select(func.max(ResearchDocument.version_number)).where(
            ResearchDocument.repository_id == repository.id,
            ResearchDocument.original_filename == stored.original_name,
        )) or 0
        document = ResearchDocument(
            repository_id=repository.id,
            contribution_id=contribution_id,
            uploaded_by=actor.id,
            original_filename=stored.original_name,
            stored_filename=stored.stored_name,
            relative_path=stored.relative_path,
            extension=stored.extension,
            mime_type=stored.mime_type,
            size_bytes=stored.size_bytes,
            sha256=stored.sha256,
            description=clean_text(description, max_length=500, allow_newlines=False),
            is_current=True,
            version_number=int(previous_versions) + 1,
        )
        session.add(document)
        session.flush()
        text, page_count, method, error = extract_text(stored.relative_path, stored.extension)
        extraction = DocumentExtraction(
            document_id=document.id,
            text=text,
            char_count=len(text),
            page_count=page_count,
            method=method,
            status=_extraction_status(stored.extension, text, error),
            error_message=(error or "")[:500] or None,
            extracted_at=utcnow(),
        )
        session.add(extraction)
        session.flush()
        record_revision(
            session, repository, actor,
            change_description=f"Document uploaded: {stored.original_name}",
            previous_metadata=before,
            new_metadata=repository_metadata(repository),
            entity_type="document",
            entity_id=document.id,
            file_actions=[{
                "document_id": document.id,
                "filename": stored.original_name,
                "sha256": stored.sha256,
                "action": "uploaded",
            }],
        )
        session.flush()
        return document
    except Exception:
        if stored is not None:
            delete_stored_file(stored.relative_path)
        raise


def replace_document(
    session: Session,
    document: ResearchDocument,
    actor: User,
    file_obj: BinaryIO | bytes,
    *,
    filename: str,
    mime_type: str = "",
    change_description: str = "",
) -> ResearchDocument:
    repository = document.repository
    require(can_edit_repository(session, actor, repository),
            "Only repository editors may replace documents.")
    if not document.is_current:
        raise ValidationError("This file has already been retired and cannot be replaced.")
    before = repository_metadata(repository)
    stored = None
    try:
        stored = save_file(file_obj, filename=filename, mime_type=mime_type,
                           repository_uuid=repository.uuid)
        text, page_count, method, error = extract_text(stored.relative_path, stored.extension)
        previous_number = int(session.scalar(select(func.max(ResearchDocument.version_number)).where(
            ResearchDocument.repository_id == repository.id,
            ResearchDocument.original_filename == document.original_filename,
        )) or document.version_number)
        document.is_current = False
        new_doc = ResearchDocument(
            repository_id=repository.id,
            contribution_id=document.contribution_id,
            uploaded_by=actor.id,
            original_filename=document.original_filename,
            stored_filename=stored.stored_name,
            relative_path=stored.relative_path,
            extension=stored.extension,
            mime_type=stored.mime_type,
            size_bytes=stored.size_bytes,
            sha256=stored.sha256,
            description=document.description,
            is_current=True,
            version_number=previous_number + 1,
        )
        session.add(new_doc)
        session.flush()
        session.add(DocumentExtraction(
            document_id=new_doc.id,
            text=text,
            char_count=len(text),
            page_count=page_count,
            method=method,
            status=_extraction_status(stored.extension, text, error),
            error_message=(error or "")[:500] or None,
        ))
        session.flush()
        record_revision(
            session, repository, actor,
            change_description=change_description or f"Document replaced: {document.original_filename}",
            previous_metadata=before,
            new_metadata=repository_metadata(repository),
            entity_type="document",
            entity_id=new_doc.id,
            file_actions=[
                {"document_id": document.id, "filename": document.original_filename,
                 "sha256": document.sha256, "action": "replaced-previous"},
                {"document_id": new_doc.id, "filename": new_doc.original_filename,
                 "sha256": new_doc.sha256, "action": "replacement"},
            ],
        )
        return new_doc
    except Exception:
        if stored is not None:
            delete_stored_file(stored.relative_path)
        raise


def retire_document(session: Session, document: ResearchDocument, actor: User) -> None:
    require(can_edit_repository(session, actor, document.repository),
            "Only repository editors may retire documents.")
    before = repository_metadata(document.repository)
    document.is_current = False
    record_revision(
        session, document.repository, actor,
        change_description=f"Document retired: {document.original_filename}",
        previous_metadata=before,
        new_metadata=repository_metadata(document.repository),
        entity_type="document", entity_id=document.id,
        file_actions=[{"document_id": document.id, "filename": document.original_filename,
                       "sha256": document.sha256, "action": "retired"}],
    )
    session.flush()


def list_documents(
    session: Session,
    repository_id: int,
    *,
    include_retired: bool = False,
    include_text: bool = False,
) -> list[ResearchDocument]:
    stmt = select(ResearchDocument).where(ResearchDocument.repository_id == repository_id)
    if not include_retired:
        stmt = stmt.where(ResearchDocument.is_current.is_(True))
    if include_text:
        stmt = stmt.options(selectinload(ResearchDocument.extraction))
    return list(session.scalars(stmt.order_by(ResearchDocument.created_at.desc())).all())


def get_document(session: Session, document_id: int) -> ResearchDocument | None:
    return session.scalar(select(ResearchDocument).options(
        selectinload(ResearchDocument.repository),
        selectinload(ResearchDocument.extraction),
    ).where(ResearchDocument.id == document_id))


def can_download(session: Session, user: User | None, document: ResearchDocument) -> bool:
    return can_view_repository(session, user, document.repository)


def read_document(document: ResearchDocument) -> bytes:
    return read_file_bytes(document.relative_path, max_bytes=MAX_UPLOAD_BYTES * 2)


def render_preview(document: ResearchDocument) -> tuple[bytes | None, str]:
    """Return image bytes and a short description; PDFs render page one to PNG."""
    if document.extension in PREVIEWABLE_IMAGES:
        try:
            return read_file_bytes(document.relative_path, max_bytes=25 * 1024 * 1024), "image"
        except (FileNotFoundError, ValidationError):
            return None, "missing"
    if document.extension == "pdf":
        try:
            import fitz
            path = resolve_stored_path(document.relative_path)
            with fitz.open(path) as pdf:
                if pdf.needs_pass or len(pdf) == 0:
                    return None, "unavailable"
                page = pdf[0]
                pix = page.get_pixmap(matrix=fitz.Matrix(1.2, 1.2), alpha=False)
                return pix.tobytes("png"), "pdf_first_page"
        except Exception as exc:
            logger.warning("PDF preview failed: %s", type(exc).__name__)
            return None, "unavailable"
    return None, "unsupported"


def document_text(document: ResearchDocument) -> str:
    if document.extraction:
        return document.extraction.text or ""
    return ""


def verify_file_integrity(document: ResearchDocument) -> bool:
    try:
        path = resolve_stored_path(document.relative_path)
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            while chunk := handle.read(1024 * 1024):
                digest.update(chunk)
        return digest.hexdigest() == document.sha256
    except (FileNotFoundError, OSError):
        return False
