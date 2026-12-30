"""API tests with fake models and a fake database (no network)."""

import json
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from app.api import dependencies
from app.config import Settings, get_settings
from app.db.auth import CurrentUser
from app.main import app

DOC_ID = "11111111-1111-1111-1111-111111111111"
CHUNK = {
    "document_id": DOC_ID,
    "filename": "a.pdf",
    "page": 2,
    "chunk_index": 0,
    "content": "18 leaves",
    "similarity": 0.8,
}


USER = CurrentUser(UUID(int=1), "a@example.test", "token")


class FakeEmbeddings(Embeddings):
    def embed_documents(self, texts):
        return [[1.0] * 768 for _ in texts]

    def embed_query(self, text):
        return [1.0] * 768


class FakeDatabase:
    """Answers every query or RPC with the rows prepared for it."""

    def __init__(self) -> None:
        self.rows = {
            "match_chunks": [CHUNK],
            "save_document": [{"document_id": DOC_ID, "created": True}],
            "documents": [],
            "consume_rate_limit": 0,
        }
        self.current = "documents"

    def rpc(self, name, parameters):
        self.current, self.parameters = name, parameters
        return self

    def table(self, name):
        self.current = name
        return self

    def __getattr__(self, name):  # select, eq, order, limit, delete
        return lambda *args, **kwargs: self

    def execute(self):
        return SimpleNamespace(data=self.rows[self.current])


@pytest.fixture
def database() -> FakeDatabase:
    return FakeDatabase()


@pytest.fixture
def client(database):
    settings = Settings(_env_file=None, GEMINI_API_KEY="test-key", max_upload_mb=0.01)
    app.dependency_overrides = {
        get_settings: lambda: settings,
        dependencies._chat_model: lambda: FakeListChatModel(responses=["18 [1]."]),
        dependencies._embedding_model: FakeEmbeddings,
        dependencies.get_database: lambda: database,
        dependencies.get_current_user: lambda: USER,
    }
    # No "with" block, so the startup code does not read the real .env.
    yield TestClient(app)
    app.dependency_overrides = {}


def upload(client, content: bytes, name: str = "a.pdf"):
    return client.post("/api/documents", files={"file": (name, content)})


def events(body: str) -> list[tuple[str, dict]]:
    parsed = []
    for block in body.strip().split("\n\n"):
        event, data = block.split("\n")
        parsed.append((event.removeprefix("event: "), json.loads(data[6:])))
    return parsed


def test_health(client) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}


def test_upload_saves_and_cleans_the_name(client, make_pdf) -> None:
    response = upload(client, make_pdf("hello").read_bytes(), "../../evil/a.pdf")
    assert response.status_code == 201
    assert response.json()["filename"] == "a.pdf"
    assert response.json()["chunk_count"] == 1


def test_duplicate_upload_returns_200(client, database, make_pdf) -> None:
    database.rows["documents"] = [{"id": DOC_ID}]
    response = upload(client, make_pdf("hello").read_bytes())
    assert (response.status_code, response.json()["created"]) == (200, False)


@pytest.mark.parametrize(
    ("content", "name", "expected"),
    [
        (b"text", "a.txt", 400),
        (b"not a pdf", "a.pdf", 400),
        (b"x" * 20000, "a.pdf", 413),
    ],
)
def test_bad_uploads(client, content, name, expected) -> None:
    assert upload(client, content, name).status_code == expected


def test_delete_unknown_document_is_404(client) -> None:
    assert client.delete(f"/api/documents/{DOC_ID}").status_code == 404
    assert client.delete("/api/documents/not-an-id").status_code == 422


def test_ask_returns_answer_and_sources(client) -> None:
    body = client.post("/api/ask", json={"question": "Leaves?"}).json()
    assert body == {
        "answer": "18 [1].",
        "found": True,
        "sources": [{"number": 1, "filename": "a.pdf", "page": 2}],
    }


@pytest.mark.parametrize("question", ["", "   ", "x" * 1001])
def test_invalid_question_is_422(client, question) -> None:
    assert client.post("/api/ask", json={"question": question}).status_code == 422


def test_stream_sends_tokens_then_done(client) -> None:
    response = client.post("/api/ask/stream", json={"question": "Leaves?"})
    assert response.headers["content-type"].startswith("text/event-stream")
    received = events(response.text)
    assert [name for name, _ in received[:-1]] == ["token"] * (len(received) - 1)
    assert "".join(data["text"] for _, data in received[:-1]) == "18 [1]."
    assert received[-1][0] == "done"
    assert received[-1][1]["sources"][0]["page"] == 2


def test_stream_failure_becomes_error_event(client) -> None:
    app.dependency_overrides[dependencies._chat_model] = lambda: FakeListChatModel(
        responses=["abc"], error_on_chunk_number=1
    )
    response = client.post("/api/ask/stream", json={"question": "Leaves?"})
    assert events(response.text)[-1][0] == "error"


def test_database_failure_is_502_without_details(client, database) -> None:
    del database.rows["match_chunks"]
    response = client.post("/api/ask", json={"question": "Leaves?"})
    assert response.status_code == 502
    assert "match_chunks" not in response.text


def test_selected_documents_are_passed_to_the_search(client, database) -> None:
    body = {"question": "Leaves?", "document_ids": [DOC_ID]}
    assert client.post("/api/ask", json=body).status_code == 200
    assert database.parameters["filter_document_ids"] == [DOC_ID]

    client.post("/api/ask/stream", json={"question": "Leaves?"})
    assert "filter_document_ids" not in database.parameters


@pytest.mark.parametrize("ids", [[], ["not-an-id"], [DOC_ID] * 21])
def test_bad_document_selection_is_422(client, ids) -> None:
    body = {"question": "Leaves?", "document_ids": ids}
    assert client.post("/api/ask", json=body).status_code == 422


@pytest.mark.parametrize("path", ["/api/ask", "/api/ask/stream"])
def test_limit_reached_is_429_with_retry_after(client, database, path) -> None:
    database.rows["consume_rate_limit"] = 42
    response = client.post(path, json={"question": "Leaves?"})
    assert response.status_code == 429
    assert response.headers["retry-after"] == "42"
    assert "42 seconds" in response.json()["detail"]


def test_upload_limit_is_429(client, database, make_pdf) -> None:
    database.rows["consume_rate_limit"] = 7200
    response = upload(client, make_pdf("hello").read_bytes())
    assert response.status_code == 429
    assert "2 hours" in response.json()["detail"]


def test_requests_are_refused_if_the_limit_cannot_be_checked(client, database) -> None:
    del database.rows["consume_rate_limit"]
    response = client.post("/api/ask", json={"question": "Leaves?"})
    assert response.status_code == 502
