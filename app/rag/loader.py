"""Read a PDF file and return the text of each page."""

import logging
from pathlib import Path

from langchain_core.documents import Document
from pypdf import PdfReader

logger = logging.getLogger(__name__)

BYTES_PER_MB = 1024 * 1024


class PDFLoadError(RuntimeError):
    """Raised when a file cannot be turned into usable text."""


def load_pdf(path: str | Path, max_size_mb: float) -> list[Document]:
    """Load a text-based PDF, one Document per page that contains text.

    Args:
        path: Location of the PDF file.
        max_size_mb: Largest file size that is accepted.

    Returns:
        Documents whose metadata holds the file name ("source") and the
        page number ("page", starting at 1).

    Raises:
        PDFLoadError: If the file is missing, too large, not a readable PDF,
            password protected, or has no extractable text.
    """
    pdf_path = Path(path)
    if not pdf_path.is_file():
        raise PDFLoadError(f"File not found: {pdf_path}")
    if pdf_path.suffix.lower() != ".pdf":
        raise PDFLoadError("Only .pdf files are supported.")
    if pdf_path.stat().st_size > max_size_mb * BYTES_PER_MB:
        raise PDFLoadError(f"File is larger than {max_size_mb} MB.")

    try:
        reader = PdfReader(pdf_path)
        if reader.is_encrypted:
            raise PDFLoadError("Password-protected PDFs are not supported.")
        page_texts = [page.extract_text() or "" for page in reader.pages]
    except PDFLoadError:
        raise
    except Exception as error:  # Damaged files raise many error types.
        raise PDFLoadError(f"Could not read the PDF: {type(error).__name__}") from error

    pages = [
        Document(
            page_content=text.strip(),
            metadata={"source": pdf_path.name, "page": number},
        )
        for number, text in enumerate(page_texts, start=1)
        if text.strip()
    ]
    if not pages:
        raise PDFLoadError(
            "No text found. The PDF may be a scan, which needs OCR (not supported)."
        )
    logger.info("Loaded %d of %d pages with text", len(pages), len(page_texts))
    return pages
