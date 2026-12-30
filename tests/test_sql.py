"""Run sql/001_schema.sql on a temporary local Postgres with pgvector.

Skipped unless the optional `pgserver` package is installed.
"""

import json
import uuid
from pathlib import Path

import pytest

pgserver = pytest.importorskip("pgserver")

SCHEMA = Path(__file__).resolve().parent.parent / "sql" / "001_schema.sql"
OWNER = "00000000-0000-0000-0000-000000000001"
OTHER = "00000000-0000-0000-0000-000000000002"
# Supabase provides these roles; a plain Postgres server does not.
ROLES = "create role anon; create role authenticated; create role service_role bypassrls;"


def vector(position: int) -> list[float]:
    return [1.0 if index == position else 0.0 for index in range(768)]


@pytest.fixture(scope="module")
def database(tmp_path_factory):
    server = pgserver.get_server(tmp_path_factory.mktemp("pg"), cleanup_mode="stop")
    server.psql(ROLES)
    server.psql(SCHEMA.read_text(encoding="utf-8"))
    server.psql(SCHEMA.read_text(encoding="utf-8"))  # Safe to run twice.
    server.psql("grant usage on schema public, extensions to service_role;")
    yield server
    server.cleanup()


def run(database, sql: str) -> str:
    """Run SQL with psql and use the same line endings on every system."""
    return database.psql(sql).replace("\r\n", "\n")


def save(database, owner: str, content_hash: str) -> str:
    chunks = [
        {"chunk_index": i, "page": i + 1, "content": f"chunk {i}", "embedding": vector(i)}
        for i in range(3)
    ]
    return run(
        database,
        "set role service_role; select created from save_document("
        f"'{owner}', 'a.pdf', '{content_hash}', '{json.dumps(chunks)}'::jsonb);"
    )


def search(database, owner: str, position: int) -> str:
    return run(
        database,
        "set role service_role; select page, round(similarity::numeric, 3) "
        f"from match_chunks('{json.dumps(vector(position))}', '{owner}', 2);"
    )


def test_save_search_duplicate_isolation_and_permissions(database) -> None:
    content_hash = uuid.uuid4().hex
    assert " t\n" in save(database, OWNER, content_hash)
    assert " f\n" in save(database, OWNER, content_hash)

    first_row = search(database, OWNER, 1).splitlines()[3]
    assert first_row.split("|")[0].strip() == "2"
    assert first_row.split("|")[1].strip() == "1.000"

    assert "(0 rows)" in search(database, OTHER, 1)

    # psql reports errors on stderr without raising, so ask Postgres directly.
    privileges = run(
        database,
        "select has_table_privilege('anon', 'documents', 'select'), "
        "has_table_privilege('authenticated', 'document_chunks', 'select'), "
        "has_function_privilege('anon', "
        "'save_document(uuid, text, text, jsonb)', 'execute');",
    )
    assert [cell.strip() for cell in privileges.splitlines()[2].split("|")] == [
        "f",
        "f",
        "f",
    ]

    database.psql("delete from documents;")
    assert "(0 rows)" in search(database, OWNER, 1)
