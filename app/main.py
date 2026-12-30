"""FastAPI entry point.

Run locally:
    uvicorn app.main:app --host 127.0.0.1 --port 8000

Open http://127.0.0.1:8000 for the web page. API endpoints need a Supabase login
token, except /api/health and /api/config.
"""

import logging
import mimetypes
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.config import get_settings
from app.core.logging import configure_logging
from app.core.middleware import RequestMiddleware
from app.db.auth import create_public_client
from app.db.rate_limit import RateLimitError
from app.db.store import StoreError
from app.rag.embeddings import EmbeddingError
from app.rag.llm import LLMError
from app.rag.loader import PDFLoadError

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Fail at startup, not on the first request, if configuration is wrong."""
    settings = get_settings()
    configure_logging(settings.log_level)
    create_public_client(settings)  # Raises if the Supabase settings are missing.
    yield


app = FastAPI(title="Samvaad AI", version="1.0.0", lifespan=lifespan)
app.include_router(router)
app.add_middleware(RequestMiddleware)


@app.exception_handler(RateLimitError)
def handle_rate_limit(_: Request, error: RateLimitError) -> JSONResponse:
    return JSONResponse(
        status_code=429,
        content={"detail": str(error)},
        headers={"Retry-After": str(error.retry_after)},
    )


@app.exception_handler(PDFLoadError)
def handle_bad_pdf(_: Request, error: PDFLoadError) -> JSONResponse:
    """The user's file is the problem, and the message is safe to show."""
    return JSONResponse(status_code=400, content={"detail": str(error)})


@app.exception_handler(LLMError)
@app.exception_handler(EmbeddingError)
@app.exception_handler(StoreError)
def handle_service_error(_: Request, error: Exception) -> JSONResponse:
    """Log the details, but do not send provider messages to the client."""
    logger.error("Service error: %s", error)
    return JSONResponse(
        status_code=502,
        content={"detail": "A required service failed. Try again later."},
    )


# Some Windows machines report .js as plain text, which browsers refuse to run.
mimetypes.add_type("text/javascript", ".js")

# Vercel serves public/ from its CDN. Elsewhere the app serves it itself.
# Mounted last, so that /api and /docs are matched first.
if not os.getenv("VERCEL"):
    app.mount(
        "/",
        StaticFiles(
            directory=Path(__file__).resolve().parent.parent / "public", html=True
        ),
        name="frontend",
    )
