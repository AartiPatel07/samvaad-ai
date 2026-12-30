"""Tests for login checks (no network)."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from supabase_auth.errors import AuthApiError

from app.config import Settings, get_settings
from app.db.auth import AuthError, create_public_client, verify_token
from app.db.store import StoreError
from app.main import app

USER_ID = "22222222-2222-2222-2222-222222222222"


def client_that(behaviour):
    """A fake Supabase client whose get_user runs the given function."""
    return SimpleNamespace(auth=SimpleNamespace(get_user=behaviour))


def test_valid_token_gives_the_user() -> None:
    user = SimpleNamespace(id=USER_ID, email="a@example.test")
    result = verify_token(client_that(lambda _: SimpleNamespace(user=user)), "t")
    assert str(result.id) == USER_ID
    assert result.access_token == "t"


def test_rejected_token_raises_auth_error() -> None:
    def reject(_):
        raise AuthApiError("bad jwt", 403, "bad_jwt")

    with pytest.raises(AuthError):
        verify_token(client_that(reject), "t")


def test_outage_is_not_reported_as_bad_login() -> None:
    def fail(_):
        raise TimeoutError

    with pytest.raises(StoreError):
        verify_token(client_that(fail), "t")


def test_publishable_key_is_required() -> None:
    settings = Settings(_env_file=None, GEMINI_API_KEY="test-key")
    with pytest.raises(StoreError, match="PUBLISHABLE"):
        create_public_client(settings)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/me"),
        ("get", "/api/documents"),
        ("post", "/api/documents"),
        ("delete", f"/api/documents/{USER_ID}"),
        ("post", "/api/ask"),
        ("post", "/api/ask/stream"),
    ],
)
def test_every_private_endpoint_needs_login(method: str, path: str) -> None:
    app.dependency_overrides = {
        get_settings: lambda: Settings(_env_file=None, GEMINI_API_KEY="test-key")
    }
    try:
        response = TestClient(app).request(method, path)
    finally:
        app.dependency_overrides = {}
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
