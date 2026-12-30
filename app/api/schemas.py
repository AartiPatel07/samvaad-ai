"""Shapes of the JSON that the API receives and returns."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.rag.pipeline import MAX_QUESTION_CHARACTERS


MAX_SELECTED_DOCUMENTS = 20


class AskRequest(BaseModel):
    """A question from the user."""

    question: str = Field(
        min_length=1, max_length=MAX_QUESTION_CHARACTERS, pattern=r"\S"
    )
    # Leave out to search every document.
    document_ids: list[UUID] | None = Field(
        default=None, min_length=1, max_length=MAX_SELECTED_DOCUMENTS
    )


class SourceOut(BaseModel):
    number: int
    filename: str
    page: int


class AnswerOut(BaseModel):
    answer: str
    found: bool
    sources: list[SourceOut]


class DocumentOut(BaseModel):
    id: str
    filename: str
    created_at: datetime


class UploadOut(BaseModel):
    document_id: str
    filename: str
    created: bool
    chunk_count: int
