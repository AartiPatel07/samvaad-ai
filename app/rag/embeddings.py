"""Turn text into normalized embedding vectors."""

import logging
import math
import time

from google import genai
from google.genai import types
from langchain_core.embeddings import Embeddings
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from app.config import Settings

logger = logging.getLogger(__name__)


class EmbeddingError(RuntimeError):
    """Raised when embeddings cannot be created or are not usable."""


def create_embedding_model(settings: Settings) -> GoogleGenerativeAIEmbeddings:
    """Build the Gemini embedding model. No network request is made here."""
    model = GoogleGenerativeAIEmbeddings(
        model=settings.embedding_model,
        api_key=settings.gemini_api_key,
        output_dimensionality=settings.embedding_dimensions,
    )
    # The LangChain class offers no working timeout or retry setting, so give it
    # a Google client that has both.
    model.client = genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(
            timeout=int(settings.request_timeout_seconds * 1000),
            retry_options=types.HttpRetryOptions(attempts=settings.max_retries + 1),
        ),
    )
    return model


def normalize(vector: list[float]) -> list[float]:
    """Scale a vector to length 1 (L2 normalization)."""
    length = math.sqrt(sum(value * value for value in vector))
    if length == 0:
        raise EmbeddingError("Cannot normalize a zero vector.")
    return [value / length for value in vector]


def embed_texts(
    model: Embeddings, texts: list[str], dimensions: int
) -> list[list[float]]:
    """Embed document texts and check the result.

    Args:
        model: Any LangChain embedding model.
        texts: Chunk texts, in order.
        dimensions: Expected length of every vector.

    Returns:
        One normalized vector per text, in the same order.

    Raises:
        ValueError: If there are no texts.
        EmbeddingError: If the request fails or the result has a wrong shape.
    """
    if not texts:
        raise ValueError("There is no text to embed.")

    started_at = time.perf_counter()
    try:
        vectors = model.embed_documents(texts)
    except Exception as error:  # Providers raise many different error types.
        logger.error("Embedding request failed: %s", type(error).__name__)
        raise EmbeddingError(f"Embedding request failed: {error}") from error

    if len(vectors) != len(texts):
        raise EmbeddingError(f"Expected {len(texts)} vectors, got {len(vectors)}.")
    if any(len(vector) != dimensions for vector in vectors):
        raise EmbeddingError(f"Every vector must have {dimensions} numbers.")

    logger.info(
        "Embedded %d texts in %.2fs", len(texts), time.perf_counter() - started_at
    )
    return [normalize(vector) for vector in vectors]


def embed_question(model: Embeddings, question: str, dimensions: int) -> list[float]:
    """Embed a search question and return a normalized vector.

    Raises:
        ValueError: If the question is blank.
        EmbeddingError: If the request fails or the vector has a wrong size.
    """
    if not question.strip():
        raise ValueError("Question must not be empty.")
    try:
        vector = model.embed_query(question.strip())
    except Exception as error:  # Providers raise many different error types.
        logger.error("Embedding request failed: %s", type(error).__name__)
        raise EmbeddingError(f"Embedding request failed: {error}") from error
    if len(vector) != dimensions:
        raise EmbeddingError(f"The vector must have {dimensions} numbers.")
    return normalize(vector)
