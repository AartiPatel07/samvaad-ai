"""The full question-answering path: embed, search, answer."""

from uuid import UUID

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from supabase import Client

from app.config import Settings
from app.db.store import SearchResult, search_chunks
from app.rag.answer import Answer, generate_answer
from app.rag.embeddings import embed_question

MAX_QUESTION_CHARACTERS = 1000


def retrieve_chunks(
    question: str,
    owner_id: UUID,
    settings: Settings,
    embedding_model: Embeddings,
    database: Client,
    document_ids: list[UUID] | None = None,
) -> list[SearchResult]:
    """Return the owner's saved chunks that are closest to the question.

    Raises:
        ValueError: If the question is blank or too long.
        EmbeddingError, StoreError: If a service request fails.
    """
    if len(question) > MAX_QUESTION_CHARACTERS:
        raise ValueError(
            f"Question is longer than {MAX_QUESTION_CHARACTERS} characters."
        )
    query_vector = embed_question(
        embedding_model, question, settings.embedding_dimensions
    )
    return search_chunks(
        database, owner_id, query_vector, settings.top_k, document_ids
    )


def answer_from_documents(
    question: str,
    owner_id: UUID,
    settings: Settings,
    chat_model: BaseChatModel,
    embedding_model: Embeddings,
    database: Client,
) -> Answer:
    """Answer a question from one owner's saved documents.

    Raises:
        ValueError: If the question is blank or too long.
        EmbeddingError, StoreError, LLMError: If a service request fails.
    """
    results = retrieve_chunks(
        question, owner_id, settings, embedding_model, database
    )
    return generate_answer(chat_model, question, results)
