"""Turn one PDF file into saved, searchable chunks."""

from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from langchain_core.embeddings import Embeddings
from supabase import Client

from app.config import Settings
from app.db.store import file_hash, find_document, save_document
from app.rag.embeddings import embed_texts
from app.rag.loader import PDFLoadError, load_pdf
from app.rag.splitter import split_pages


@dataclass(frozen=True)
class IngestResult:
    """Outcome of ingesting a file."""

    document_id: str
    filename: str
    created: bool
    chunk_count: int


def ingest_document(
    path: Path,
    filename: str,
    owner_id: UUID,
    settings: Settings,
    embedding_model: Embeddings,
    database: Client,
) -> IngestResult:
    """Load, split, embed and save a PDF, skipping files already saved.

    Args:
        path: The PDF on disk.
        filename: Name to show in citations.
        owner_id: User who owns the document.

    Raises:
        PDFLoadError: If the file cannot be used or is too large to process.
        EmbeddingError, StoreError: If a service request fails.
    """
    content_hash = file_hash(path)
    existing_id = find_document(database, owner_id, content_hash)
    if existing_id:
        return IngestResult(existing_id, filename, created=False, chunk_count=0)

    pages = load_pdf(path, settings.max_pdf_mb)
    for page in pages:
        page.metadata["source"] = filename
    chunks = split_pages(pages, settings.chunk_size, settings.chunk_overlap)
    if len(chunks) > settings.max_chunks:
        raise PDFLoadError(
            f"The document needs more than {settings.max_chunks} chunks."
        )
    vectors = embed_texts(
        embedding_model,
        [chunk.page_content for chunk in chunks],
        settings.embedding_dimensions,
    )
    document_id, created = save_document(
        database, owner_id, filename, content_hash, chunks, vectors
    )
    return IngestResult(document_id, filename, created, len(chunks))
