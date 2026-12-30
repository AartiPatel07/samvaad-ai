"""Verify Supabase login tokens and build per-user database clients."""

import logging
from dataclasses import dataclass
from uuid import UUID

from supabase import Client, ClientOptions, create_client
from supabase_auth.errors import AuthApiError

from app.config import Settings
from app.db.store import StoreError

logger = logging.getLogger(__name__)


class AuthError(RuntimeError):
    """Raised when a token is missing, wrong or expired."""


@dataclass(frozen=True)
class CurrentUser:
    """The signed-in user of one request."""

    id: UUID
    email: str
    access_token: str


def create_public_client(settings: Settings) -> Client:
    """Build a client with the publishable key, which obeys Row Level Security.

    Raises:
        StoreError: If the URL or publishable key is missing or not accepted.
    """
    if not settings.supabase_url or not settings.supabase_publishable_key:
        raise StoreError(
            "Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in your .env file."
        )
    options = ClientOptions(
        postgrest_client_timeout=settings.request_timeout_seconds,
        auto_refresh_token=False,
        persist_session=False,
    )
    try:
        return create_client(
            settings.supabase_url, settings.supabase_publishable_key, options=options
        )
    except Exception as error:
        raise StoreError(f"Invalid Supabase settings: {error}") from error


def verify_token(client: Client, access_token: str) -> CurrentUser:
    """Ask Supabase Auth who a token belongs to.

    Raises:
        AuthError: If Supabase rejects the token.
        StoreError: If Supabase Auth cannot be reached.
    """
    try:
        response = client.auth.get_user(access_token)
    except AuthApiError as error:
        if error.status in (400, 401, 403, 404):
            raise AuthError("Invalid or expired token.") from error
        raise StoreError(f"Could not check the login: {error.message}") from error
    except Exception as error:
        logger.error("Token check failed: %s", type(error).__name__)
        raise StoreError("Could not check the login.") from error
    if response is None or response.user is None:
        raise AuthError("Invalid or expired token.")
    return CurrentUser(
        UUID(response.user.id), response.user.email or "", access_token
    )


def create_user_client(settings: Settings, access_token: str) -> Client:
    """Build a database client that acts as the signed-in user."""
    client = create_public_client(settings)
    client.postgrest.auth(access_token)
    return client
