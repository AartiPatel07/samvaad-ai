"""Tests for the storage layer, using a fake client (no network)."""

from types import SimpleNamespace
from uuid import UUID

import pytest
from langchain_core.documents import Document
from postgrest.exceptions import APIError

from app.config import Settings
from app.db.store import (
    StoreError,
    create_supabase_client,
    file_hash,
    save_document,
    search_chunks,
)

OWNER = UUID("00000000-0000-0000-0000-000000000001")


class FakeClient:
    """Records the RPC call and returns prepared rows or raises an error."""

    def __init__(self, rows=None, error=None) -> None:
        self.rows, self.error, self.calls = rows, error, []

    def rpc(self, name, parameters):
        self.calls.append((name, parameters))
        return self

    def execute(self):
        if self.error:
            raise self.error
        return SimpleNamespace(data=self.rows)


def chunk(text: str) -> Document:
    return Document(page_content=text, metadata={"page": 2, "chunk_index": 0})


def test_save_sends_rows_and_returns_id() -> None:
    client = FakeClient(rows=[{"document_id": "abc", "created": True}])
    result = save_document(client, OWNER, "a.pdf", "hash", [chunk("x\x00y")], [[1.0]])
    assert result == ("abc", True)
    name, parameters = client.calls[0]
    assert name == "save_document"
    assert parameters["p_chunks"] == [
        {"chunk_index": 0, "page": 2, "content": "xy", "embedding": [1.0]}
    ]


def test_save_rejects_count_mismatch() -> None:
    with pytest.raises(ValueError):
        save_document(FakeClient(), OWNER, "a.pdf", "hash", [chunk("x")], [])


def test_search_passes_owner_and_builds_results() -> None:
    row = {
        "document_id": "abc",
        "filename": "a.pdf",
        "page": 1,
        "chunk_index": 0,
        "content": "text",
        "similarity": 0.8,
    }
    client = FakeClient(rows=[row])
    results = search_chunks(client, OWNER, [1.0], top_k=3)
    assert results[0].similarity == 0.8
    assert client.calls[0][1]["match_owner_id"] == str(OWNER)
    assert client.calls[0][1]["match_count"] == 3


def test_missing_function_gives_setup_hint() -> None:
    error = APIError({"code": "PGRST202", "message": "not found"})
    with pytest.raises(StoreError, match="Run the files in sql/"):
        search_chunks(FakeClient(error=error), OWNER, [1.0], top_k=1)


def test_missing_credentials_are_reported() -> None:
    settings = Settings(_env_file=None, GEMINI_API_KEY="test-key")
    with pytest.raises(StoreError, match="SUPABASE_URL"):
        create_supabase_client(settings)


def test_client_accepts_new_style_secret_key() -> None:
    settings = Settings(
        _env_file=None,
        GEMINI_API_KEY="test-key",
        supabase_url="https://example.supabase.co",
        supabase_secret_key="sb_secret_test",
    )
    assert create_supabase_client(settings) is not None


def test_file_hash_depends_on_content(tmp_path) -> None:
    first, second = tmp_path / "a", tmp_path / "b"
    first.write_bytes(b"one")
    second.write_bytes(b"two")
    assert file_hash(first) != file_hash(second)
    assert len(file_hash(first)) == 64
