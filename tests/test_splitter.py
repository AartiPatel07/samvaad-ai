"""Tests for chunking."""

from langchain_core.documents import Document

from app.rag.splitter import split_pages


def test_chunks_respect_size_and_keep_metadata() -> None:
    page = Document(page_content="word " * 200, metadata={"page": 4})
    chunks = split_pages([page], chunk_size=100, chunk_overlap=20)
    assert len(chunks) > 1
    assert all(len(chunk.page_content) <= 100 for chunk in chunks)
    assert all(chunk.metadata["page"] == 4 for chunk in chunks)
    assert [chunk.metadata["chunk_index"] for chunk in chunks] == list(
        range(len(chunks))
    )


def test_neighbouring_chunks_overlap() -> None:
    text = " ".join(f"w{number}" for number in range(100))
    chunks = split_pages(
        [Document(page_content=text)], chunk_size=60, chunk_overlap=20
    )
    first_words = chunks[0].page_content.split()
    second_words = chunks[1].page_content.split()
    assert set(first_words) & set(second_words)


def test_short_page_stays_whole() -> None:
    chunks = split_pages([Document(page_content="short")], 100, 20)
    assert [chunk.page_content for chunk in chunks] == ["short"]
