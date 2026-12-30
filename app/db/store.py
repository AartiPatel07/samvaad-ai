"""Save document chunks in Supabase and search them by vector similarity."""

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from langchain_core.documents import Document
from postgrest.exceptions import APIError
from supabase import Client, ClientOptions, create_client

from app.config import Settings

logger = logging.getLogger(__name__)

SETUP_HINTS = {
    "PGRST202": "A database function is missing. Run the files in sql/ in order.",
    "PGRST205": "Run sql/001_schema.sql in the Supabase SQL Editor.",
    "PGRST203": "Old and new SQL functions both exist. Run sql/003 again.",
    "42501": "Permission denied. Check that both SQL files were run.",
    "23503": "The owner is not a real user. Set LOCAL_OWNER_ID to your user id.",
}


class StoreError(RuntimeError):
    """Raised when the database is not configured or a request fails."""


@dataclass(frozen=True)
class SearchResult:
    """One chunk returned by a similarity search."""

    document_id: str
    filename: str
    page: int
    chunk_index: int
    content: str
    similarity: float


def create_supabase_client(settings: Settings) -> Client:
    """Build a server-side Supabase client. No network request is made here.

    Raises:
        StoreError: If the URL or secret key is missing or not accepted.
    """
    key = settings.supabase_secret_key
    if not settings.supabase_url or not key or not key.get_secret_value():
        raise StoreError("Set SUPABASE_URL and SUPABASE_SECRET_KEY in your .env file.")
    options = ClientOptions(postgrest_client_timeout=settings.request_timeout_seconds)
    try:
        return create_client(
            settings.supabase_url, key.get_secret_value(), options=options
        )
    except Exception as error:
        raise StoreError(f"Invalid Supabase settings: {error}") from error


def file_hash(path: str | Path) -> str:
    """Return the SHA-256 fingerprint of a file, used to detect duplicates."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _execute(request, action: str):
    """Run a prepared Supabase request and return its rows."""
    try:
        response = request.execute()
    except APIError as error:
        hint = SETUP_HINTS.get(error.code or "", error.message)
        logger.error("Database %s failed with code %s", action, error.code)
        raise StoreError(f"Could not {action}: {hint}") from error
    except Exception as error:  # Network and timeout errors.
        logger.error("Database %s failed: %s", action, type(error).__name__)
        raise StoreError(f"Could not {action}: {error}") from error
    return [] if response.data is None else response.data


def find_document(client: Client, owner_id: UUID, content_hash: str) -> str | None:
    """Return the id of an already saved document, or None."""
    request = (
        client.table("documents")
        .select("id")
        .eq("owner_id", str(owner_id))
        .eq("content_hash", content_hash)
        .limit(1)
    )
    rows = _execute(request, "look up the document")
    return rows[0]["id"] if rows else None


def save_document(
    client: Client,
    owner_id: UUID,
    filename: str,
    content_hash: str,
    chunks: list[Document],
    vectors: list[list[float]],
) -> tuple[str, bool]:
    """Save a document and its chunks atomically.

    Args:
        client: Supabase client.
        owner_id: User who owns the document.
        filename: Name shown in citations.
        content_hash: Fingerprint of the file.
        chunks: Chunks with "page" and "chunk_index" metadata.
        vectors: One embedding per chunk, in the same order.

    Returns:
        The document id, and True if it was new or False if already saved.

    Raises:
        ValueError: If there are no chunks or the counts differ.
        StoreError: If the database request fails.
    """
    if not chunks or len(chunks) != len(vectors):
        raise ValueError("Chunks and vectors must be non-empty and equal in number.")
    rows = [
        {
            "chunk_index": chunk.metadata["chunk_index"],
            "page": chunk.metadata["page"],
            # Postgres text cannot store the NUL character.
            "content": chunk.page_content.replace("\x00", ""),
            "embedding": vector,
        }
        for chunk, vector in zip(chunks, vectors, strict=True)
    ]
    request = client.rpc(
        "save_document",
        {
            "p_owner_id": str(owner_id),
            "p_filename": filename,
            "p_content_hash": content_hash,
            "p_chunks": rows,
        },
    )
    result = _execute(request, "save the document")
    if not result:
        raise StoreError("Could not save the document: empty response.")
    return result[0]["document_id"], result[0]["created"]


def search_chunks(
    client: Client,
    owner_id: UUID,
    query_vector: list[float],
    top_k: int,
    document_ids: list[UUID] | None = None,
) -> list[SearchResult]:
    """Return the owner's chunks that are most similar to the query vector.

    With `document_ids`, only those documents are searched.
    """
    parameters = {
        "query_embedding": query_vector,
        "match_owner_id": str(owner_id),
        "match_count": top_k,
    }
    if document_ids:
        parameters["filter_document_ids"] = [str(item) for item in document_ids]
    request = client.rpc("match_chunks", parameters)
    return [SearchResult(**row) for row in _execute(request, "search")]


def list_documents(client: Client, owner_id: UUID) -> list[dict]:
    """Return the owner's documents, newest first."""
    request = (
        client.table("documents")
        .select("id, filename, created_at")
        .eq("owner_id", str(owner_id))
        .order("created_at", desc=True)
    )
    return _execute(request, "list the documents")


def delete_document(client: Client, owner_id: UUID, document_id: str) -> bool:
    """Delete one of the owner's documents. Its chunks are removed with it."""
    request = (
        client.table("documents")
        .delete()
        .eq("id", document_id)
        .eq("owner_id", str(owner_id))
    )
    return bool(_execute(request, "delete the document"))
