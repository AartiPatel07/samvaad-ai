"""API endpoints for documents and questions."""

import json
import logging
import tempfile
from collections.abc import Iterator
from dataclasses import asdict
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, UploadFile, status
from fastapi.responses import StreamingResponse

from app.api.dependencies import (
    ChatModelDep,
    DatabaseDep,
    EmbeddingsDep,
    SettingsDep,
    UserDep,
)
from app.api.schemas import AnswerOut, AskRequest, DocumentOut, UploadOut
from app.db.rate_limit import consume
from app.db.store import SearchResult, delete_document, list_documents
from app.rag.answer import Answer, generate_answer, stream_answer
from app.rag.ingest import ingest_document
from app.rag.llm import LLMError
from app.rag.pipeline import retrieve_chunks

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

MAX_FILENAME_CHARACTERS = 200


def answer_body(answer: Answer) -> dict:
    """Convert an `Answer` into the public JSON shape."""
    return {
        "answer": answer.text,
        "found": answer.found,
        "sources": [asdict(source) for source in answer.sources],
    }


def sse(event: str, data: dict) -> str:
    """Format one Server-Sent Event."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/health")
def health() -> dict:
    """Report that the server is running. It does not contact other services."""
    return {"status": "ok"}


@router.get("/config")
def public_config(settings: SettingsDep) -> dict:
    """Return the settings the browser needs. Never add a secret here."""
    return {
        "supabaseUrl": (settings.supabase_url or "").rstrip("/"),
        "publishableKey": settings.supabase_publishable_key,
        "maxUploadMb": settings.max_upload_mb,
    }


@router.get("/me")
def me(user: UserDep) -> dict:
    """Return the signed-in user."""
    return {"id": str(user.id), "email": user.email}


@router.post("/documents", response_model=UploadOut)
def upload_document(
    file: UploadFile,
    response: Response,
    settings: SettingsDep,
    embedding_model: EmbeddingsDep,
    database: DatabaseDep,
    user: UserDep,
) -> dict:
    """Save an uploaded PDF. Returns 201 if new and 200 if already saved."""
    # Keep only the last part of the name, whatever path the client sent.
    filename = Path((file.filename or "").replace("\\", "/")).name.strip()
    filename = filename[-MAX_FILENAME_CHARACTERS:]
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only .pdf files are supported.")

    limit = int(settings.max_upload_mb * 1024 * 1024)
    content = file.file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, f"File is larger than {settings.max_upload_mb} MB.")

    consume(database, "upload")

    with tempfile.TemporaryDirectory() as folder:
        # A fixed name on disk, so the client cannot choose a path.
        path = Path(folder) / "upload.pdf"
        path.write_bytes(content)
        result = ingest_document(
            path, filename, user.id, settings, embedding_model, database
        )
    if result.created:
        response.status_code = status.HTTP_201_CREATED
    return asdict(result)


@router.get("/documents", response_model=list[DocumentOut])
def get_documents(database: DatabaseDep, user: UserDep) -> list[dict]:
    """List saved documents."""
    return list_documents(database, user.id)


@router.delete("/documents/{document_id}", status_code=204)
def remove_document(
    document_id: UUID, database: DatabaseDep, user: UserDep
) -> None:
    """Delete a document and its chunks."""
    if not delete_document(database, user.id, str(document_id)):
        raise HTTPException(404, "Document not found.")


@router.post("/ask", response_model=AnswerOut)
def ask(
    request: AskRequest,
    settings: SettingsDep,
    chat_model: ChatModelDep,
    embedding_model: EmbeddingsDep,
    database: DatabaseDep,
    user: UserDep,
) -> dict:
    """Answer a question and return the whole answer at once."""
    consume(database, "ask")
    results = retrieve_chunks(
        request.question,
        user.id,
        settings,
        embedding_model,
        database,
        request.document_ids,
    )
    return answer_body(generate_answer(chat_model, request.question, results))


def answer_events(
    chat_model: ChatModelDep, question: str, results: list[SearchResult]
) -> Iterator[str]:
    """Turn the answer stream into `token`, `done` or `error` events."""
    try:
        for item in stream_answer(chat_model, question, results):
            if isinstance(item, Answer):
                yield sse("done", answer_body(item))
            else:
                yield sse("token", {"text": item})
    except LLMError as error:
        # The status code is already sent, so report the failure as an event.
        logger.error("Streaming failed: %s", error)
        yield sse("error", {"message": "The model could not answer. Try again."})


@router.post("/ask/stream")
def ask_stream(
    request: AskRequest,
    settings: SettingsDep,
    chat_model: ChatModelDep,
    embedding_model: EmbeddingsDep,
    database: DatabaseDep,
    user: UserDep,
) -> StreamingResponse:
    """Answer a question as a stream of Server-Sent Events."""
    consume(database, "ask")
    # Search before streaming starts, so failures still get a proper status code.
    results = retrieve_chunks(
        request.question,
        user.id,
        settings,
        embedding_model,
        database,
        request.document_ids,
    )
    return StreamingResponse(
        answer_events(chat_model, request.question, results),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
