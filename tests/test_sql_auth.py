"""Check the Row Level Security policies on a temporary local Postgres."""

import json
from pathlib import Path

import pytest

pgserver = pytest.importorskip("pgserver")

SQL_FOLDER = Path(__file__).resolve().parent.parent / "sql"
ALICE = "00000000-0000-0000-0000-00000000000a"
BOB = "00000000-0000-0000-0000-00000000000b"
VECTOR = json.dumps([1.0] + [0.0] * 767)

# Small stand-ins for what Supabase already provides.
SUPABASE_STUB = f"""
create role anon; create role authenticated; create role service_role bypassrls;
create schema auth;
create table auth.users (id uuid primary key);
insert into auth.users values ('{ALICE}'), ('{BOB}');
create function auth.uid() returns uuid language sql stable
    as $$ select nullif(current_setting('test.user_id', true), '')::uuid $$;
grant usage on schema auth to authenticated, anon;
"""


@pytest.fixture(scope="module")
def database(tmp_path_factory):
    server = pgserver.get_server(tmp_path_factory.mktemp("pg_auth"), cleanup_mode="stop")
    server.psql(SUPABASE_STUB)
    server.psql((SQL_FOLDER / "001_schema.sql").read_text(encoding="utf-8"))
    server.psql("grant usage on schema public, extensions to authenticated, anon;")
    auth_sql = (SQL_FOLDER / "002_auth.sql").read_text(encoding="utf-8")
    server.psql(auth_sql)
    server.psql(auth_sql)  # Safe to run twice.
    yield server
    server.cleanup()


def value(database, user: str, query: str) -> str:
    """Run a one-value query as a signed-in user and return the value."""
    output = database.psql(
        f"set role authenticated; set test.user_id = '{user}'; {query}"
    )
    lines = output.replace("\r\n", "\n").split("\n")
    ruler = next(i for i, line in enumerate(lines) if line.startswith("---"))
    return lines[ruler + 1].strip()


def save(owner: str, content_hash: str) -> str:
    chunks = json.dumps(
        [{"chunk_index": 0, "page": 1, "content": "secret", "embedding": json.loads(VECTOR)}]
    )
    return (
        f"select count(*) from save_document('{owner}', 'a.pdf', "
        f"'{content_hash}', '{chunks}'::jsonb);"
    )


def search(owner: str) -> str:
    return f"select count(*) from match_chunks('{VECTOR}', '{owner}', 5);"


def test_each_user_reaches_only_their_own_rows(database) -> None:
    assert value(database, ALICE, save(ALICE, "h1")) == "1"
    assert value(database, ALICE, search(ALICE)) == "1"

    assert value(database, BOB, "select count(*) from documents;") == "0"
    assert value(database, BOB, "select count(*) from document_chunks;") == "0"
    assert value(database, BOB, search(ALICE)) == "0"

    database.psql(
        f"set role authenticated; set test.user_id = '{BOB}'; delete from documents;"
    )
    database.psql(
        f"set role authenticated; set test.user_id = '{BOB}'; {save(ALICE, 'h2')}"
    )
    assert value(database, ALICE, "select count(*) from documents;") == "1"


def test_anonymous_users_have_no_access(database) -> None:
    result = database.psql(
        "select has_table_privilege('anon', 'documents', 'select'), "
        "has_function_privilege('anon', 'save_document(uuid,text,text,jsonb)', "
        "'execute');"
    )
    cells = result.replace("\r\n", "\n").split("\n")[2].split("|")
    assert [cell.strip() for cell in cells] == ["f", "f"]


def test_search_can_be_limited_to_chosen_documents(database) -> None:
    filter_sql = (SQL_FOLDER / "003_document_filter.sql").read_text(encoding="utf-8")
    database.psql(filter_sql)
    database.psql(filter_sql)  # Safe to run twice.
    value(database, ALICE, save(ALICE, "first"))
    value(database, ALICE, save(ALICE, "second"))
    chosen = value(
        database, ALICE, "select id from documents where content_hash = 'second';"
    )

    def count(user: str, ids: str) -> str:
        return value(
            database,
            user,
            f"select count(distinct document_id) from match_chunks("
            f"'{VECTOR}', '{ALICE}', 20, {ids});",
        )

    assert int(count(ALICE, "null")) >= 2
    assert count(ALICE, f"array['{chosen}']::uuid[]") == "1"
    # Knowing the id does not help another user.
    assert count(BOB, f"array['{chosen}']::uuid[]") == "0"


def consume(database, user: str, action: str = "ask") -> int:
    return int(value(database, user, f"select consume_rate_limit('{action}');"))


def test_rate_limits_per_user_and_for_everyone(database) -> None:
    limits = (SQL_FOLDER / "004_rate_limits.sql").read_text(encoding="utf-8")
    database.psql(limits)
    database.psql(limits)  # Safe to run twice.
    database.psql("delete from rate_limit_rules;")
    database.psql(
        "insert into rate_limit_rules values ('ask','user',3600,2), "
        "('ask','everyone',3600,3);"
    )

    assert [consume(database, ALICE) for _ in range(2)] == [0, 0]
    assert 0 < consume(database, ALICE) <= 3600
    assert consume(database, BOB) == 0  # Bob has his own count ...
    assert consume(database, BOB) > 0  # ... until everyone's total is used up.

    # A finished window starts again.
    database.psql(
        "update rate_limit_counters set window_start = now() - interval '2 hours';"
    )
    assert consume(database, ALICE) == 0


def test_users_cannot_change_the_limits(database) -> None:
    result = database.psql(
        "select has_table_privilege('authenticated', 'rate_limit_rules', 'update'), "
        "has_table_privilege('authenticated', 'rate_limit_counters', 'delete'), "
        "has_function_privilege('anon', 'consume_rate_limit(text)', 'execute');"
    )
    cells = result.replace("\r\n", "\n").split("\n")[2].split("|")
    assert [cell.strip() for cell in cells] == ["f", "f", "f"]
