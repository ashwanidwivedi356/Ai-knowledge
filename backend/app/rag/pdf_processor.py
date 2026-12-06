"""PDF validation and page-level text extraction (pypdf, pure Python)."""

import io
import logging
from dataclasses import dataclass

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.core.config import Settings
from app.core.errors import DocumentValidationError
from app.rag.text import clean_text

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PageText:
    page_number: int  # 1-based, as a human would cite it
    text: str


@dataclass(frozen=True)
class ExtractedPdf:
    page_count: int
    pages: list[PageText]


def validate_upload_metadata(filename: str | None, size_bytes: int, settings: Settings) -> None:
    """Checks that do not require parsing the file."""
    if not filename or not filename.lower().endswith(".pdf"):
        raise DocumentValidationError("Only PDF files are supported. Please upload a file ending in .pdf.",
                                      code="invalid_file_type")
    if size_bytes == 0:
        raise DocumentValidationError("The uploaded file is empty.", code="empty_file")
    if size_bytes > settings.max_pdf_size_bytes:
        raise DocumentValidationError(
            f"'{filename}' is {size_bytes / (1024 * 1024):.1f} MB. "
            f"The maximum size is {settings.max_pdf_size_mb} MB per PDF.",
            code="file_too_large",
        )


def extract_pdf(data: bytes, filename: str, settings: Settings) -> ExtractedPdf:
    """Parse a PDF, enforce the page limit and return cleaned text per page."""
    if b"%PDF-" not in data[:1024]:
        raise DocumentValidationError(f"'{filename}' is not a valid PDF file.", code="invalid_pdf")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentValidationError(
                f"'{filename}' is password protected. Please upload an unprotected PDF.", code="encrypted_pdf")
        page_count = len(reader.pages)
    except DocumentValidationError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError, OSError) as exc:
        logger.info("Could not open %s: %s", filename, exc)
        raise DocumentValidationError(
            f"'{filename}' appears to be corrupted and could not be read.", code="corrupted_pdf") from exc

    if page_count == 0:
        raise DocumentValidationError(f"'{filename}' has no pages.", code="empty_pdf")
    if page_count > settings.max_pages_per_pdf:
        raise DocumentValidationError(
            f"'{filename}' has {page_count} pages. The maximum is {settings.max_pages_per_pdf} pages per PDF.",
            code="too_many_pages",
        )

    pages: list[PageText] = []
    try:
        for index, page in enumerate(reader.pages):
            text = clean_text(page.extract_text() or "")
            if text:
                pages.append(PageText(page_number=index + 1, text=text))
    except Exception as exc:  # pypdf can raise many types on malformed content streams
        logger.info("Text extraction failed for %s: %s", filename, exc)
        raise DocumentValidationError(f"Text could not be extracted from '{filename}'.",
                                      code="corrupted_pdf") from exc

    if not pages:
        raise DocumentValidationError(
            f"'{filename}' contains no extractable text. Scanned/image-only PDFs are not supported.",
            code="no_text",
        )
    return ExtractedPdf(page_count=page_count, pages=pages)
