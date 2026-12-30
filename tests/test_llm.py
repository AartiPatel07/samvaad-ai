"""Tests for the model helper. A fake model is used, so no network is needed."""

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from app.config import Settings
from app.rag.llm import LLMError, ask_model, create_chat_model


class FailingChatModel(FakeListChatModel):
    """A fake model that always fails, to simulate a provider error."""

    def invoke(self, *args, **kwargs):
        raise TimeoutError("simulated timeout")


def test_returns_trimmed_answer() -> None:
    model = FakeListChatModel(responses=["  Hello!  "])
    assert ask_model(model, "Hi") == "Hello!"


def test_blank_question_is_rejected() -> None:
    model = FakeListChatModel(responses=["unused"])
    with pytest.raises(ValueError):
        ask_model(model, "   ")


def test_empty_answer_raises() -> None:
    model = FakeListChatModel(responses=[""])
    with pytest.raises(LLMError):
        ask_model(model, "Hi")


def test_provider_error_is_wrapped() -> None:
    model = FailingChatModel(responses=["unused"])
    with pytest.raises(LLMError, match="simulated timeout"):
        ask_model(model, "Hi")


def test_chat_model_uses_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    model = create_chat_model(Settings(_env_file=None, gemini_model="gemini-test"))
    assert model.model.endswith("gemini-test")
    assert model.max_retries == 2
