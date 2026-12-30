"""Tests for embedding helpers, using fake models (no network)."""

import math

import pytest
from langchain_core.embeddings import Embeddings

from app.config import Settings
from app.rag.embeddings import (
    EmbeddingError,
    create_embedding_model,
    embed_question,
    embed_texts,
    normalize,
)


class FakeEmbeddings(Embeddings):
    """Returns the same non-zero vector of a chosen size for every text."""

    def __init__(self, size: int) -> None:
        self.size = size

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[2.0] * self.size for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [2.0] * self.size


class BrokenEmbeddings(Embeddings):
    """Returns a single vector, or raises, to imitate provider problems."""

    def __init__(self, fail: bool) -> None:
        self.fail = fail

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if self.fail:
            raise TimeoutError("simulated timeout")
        return [[1.0, 0.0]]

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0]


def test_normalize_gives_length_one() -> None:
    assert normalize([3.0, 4.0]) == [0.6, 0.8]


def test_zero_vector_is_rejected() -> None:
    with pytest.raises(EmbeddingError):
        normalize([0.0, 0.0])


def test_one_unit_vector_per_text() -> None:
    vectors = embed_texts(FakeEmbeddings(size=8), ["a", "b"], 8)
    assert len(vectors) == 2
    assert all(math.isclose(math.hypot(*vector), 1.0) for vector in vectors)


def test_empty_input_is_rejected() -> None:
    with pytest.raises(ValueError):
        embed_texts(FakeEmbeddings(size=8), [], 8)


def test_wrong_dimension_is_rejected() -> None:
    with pytest.raises(EmbeddingError):
        embed_texts(FakeEmbeddings(size=4), ["a"], 8)


@pytest.mark.parametrize("fail", [True, False])
def test_provider_problems_raise(fail: bool) -> None:
    with pytest.raises(EmbeddingError):
        embed_texts(BrokenEmbeddings(fail), ["a", "b"], 2)


def test_question_vector_is_normalized() -> None:
    vector = embed_question(FakeEmbeddings(size=4), "hi", 4)
    assert math.isclose(math.hypot(*vector), 1.0)


def test_blank_question_is_rejected() -> None:
    with pytest.raises(ValueError):
        embed_question(FakeEmbeddings(size=4), "  ", 4)


def test_embedding_client_has_a_timeout_and_retries() -> None:
    settings = Settings(
        _env_file=None,
        GEMINI_API_KEY="test-key",
        request_timeout_seconds=12,
        max_retries=1,
    )
    options = create_embedding_model(settings).client._api_client._http_options
    assert options.timeout == 12000
    assert options.retry_options.attempts == 2
