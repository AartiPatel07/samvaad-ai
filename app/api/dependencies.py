"""Objects that routes receive through FastAPI's dependency injection."""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from supabase import Client

from app.config import Settings, get_settings
from app.db.auth import (
    AuthError,
    CurrentUser,
    create_public_client,
    create_user_client,
    verify_token,
)
from app.rag.embeddings import create_embedding_model
from app.rag.llm import create_chat_model

bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache
def _chat_model() -> BaseChatModel:
    return create_chat_model(get_settings())


@lru_cache
def _embedding_model() -> Embeddings:
    return create_embedding_model(get_settings())


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer_scheme)
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CurrentUser:
    """Require a valid "Authorization: Bearer <token>" header."""
    if credentials is None:
        raise _unauthorized("Log in first.")
    try:
        return verify_token(create_public_client(settings), credentials.credentials)
    except AuthError as error:
        raise _unauthorized(str(error)) from error


def get_database(
    user: Annotated[CurrentUser, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Client:
    """A new client for each request, so users never share a token."""
    return create_user_client(settings, user.access_token)


SettingsDep = Annotated[Settings, Depends(get_settings)]
ChatModelDep = Annotated[BaseChatModel, Depends(_chat_model)]
EmbeddingsDep = Annotated[Embeddings, Depends(_embedding_model)]
UserDep = Annotated[CurrentUser, Depends(get_current_user)]
DatabaseDep = Annotated[Client, Depends(get_database)]
