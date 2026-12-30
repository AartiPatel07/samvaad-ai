"""Tests for serving the web page and the public settings."""

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app


@pytest.fixture
def client():
    settings = Settings(
        _env_file=None,
        GEMINI_API_KEY="gemini-secret",
        supabase_url="https://example.supabase.co/",
        supabase_secret_key="sb_secret_hidden",
        supabase_publishable_key="sb_publishable_shown",
    )
    app.dependency_overrides = {get_settings: lambda: settings}
    yield TestClient(app)
    app.dependency_overrides = {}


def test_config_exposes_only_public_values(client) -> None:
    response = client.get("/api/config")
    assert response.json() == {
        "supabaseUrl": "https://example.supabase.co",
        "publishableKey": "sb_publishable_shown",
        "maxUploadMb": 4.0,
    }
    assert "secret" not in response.text


@pytest.mark.parametrize(
    ("path", "content_type"),
    [
        ("/", "text/html"),
        ("/app.js", "text/javascript"),
        ("/auth.js", "text/javascript"),
        ("/api.js", "text/javascript"),
        ("/chat.js", "text/javascript"),
        ("/library.js", "text/javascript"),
        ("/markdown.js", "text/javascript"),
        ("/ui.js", "text/javascript"),
        ("/scope.js", "text/javascript"),
        ("/theme.js", "text/javascript"),
        ("/favicon.svg", "image/svg+xml"),
        ("/styles.css", "text/css"),
    ],
)
def test_page_files_are_served(client, path, content_type) -> None:
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(content_type)


def test_scripts_never_write_html() -> None:
    from pathlib import Path

    public = Path(__file__).resolve().parent.parent / "public"
    for script in public.glob("*.js"):
        code = script.read_text(encoding="utf-8")
        assert ".innerHTML" not in code
        assert "insertAdjacentHTML" not in code


def test_interface_is_english_and_follows_the_security_policy() -> None:
    from pathlib import Path

    public = Path(__file__).resolve().parent.parent / "public"
    page = (public / "index.html").read_text(encoding="utf-8")
    # The policy blocks inline styles and scripts, so there must be none.
    assert " style=" not in page
    assert "<script>" not in page
    for file in public.iterdir():
        text = file.read_text(encoding="utf-8")
        assert not any("\u0900" <= char <= "\u097f" for char in text), file.name
