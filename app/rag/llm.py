"""Create the Gemini chat model and send questions to it."""

import logging
import time
from collections.abc import Iterator

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.config import Settings

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """Raised when the language model cannot produce a usable answer."""


def create_chat_model(settings: Settings) -> ChatGoogleGenerativeAI:
    """Build a Gemini chat model from the application settings.

    Temperature is left unset on purpose: LangChain then uses 1.0 for
    Gemini 3 and later, which is the recommended value for these models.

    Args:
        settings: Validated application settings.

    Returns:
        A configured chat model. No network request is made here.
    """
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        api_key=settings.gemini_api_key,
        timeout=settings.request_timeout_seconds,
        max_retries=settings.max_retries,
    )


def ask_model(model: BaseChatModel, prompt: str | list[BaseMessage]) -> str:
    """Send a question or a list of messages and return the answer as text.

    Args:
        model: Any LangChain chat model.
        prompt: Plain text, or chat messages such as system and human.

    Returns:
        The answer text.

    Raises:
        ValueError: If the prompt is blank.
        LLMError: If the request fails or the answer is empty.
    """
    if isinstance(prompt, str):
        prompt = prompt.strip()
    if not prompt:
        raise ValueError("Question must not be empty.")

    started_at = time.perf_counter()
    try:
        response = model.invoke(prompt)
    except Exception as error:  # Providers raise many different error types.
        logger.error("Model request failed: %s", type(error).__name__)
        raise LLMError(f"Model request failed: {error}") from error
    elapsed_seconds = time.perf_counter() - started_at

    # .text joins the text blocks; .content can be a list for Gemini 3 models.
    answer = str(response.text).strip()
    if not answer:
        raise LLMError("The model returned an empty answer.")

    usage = getattr(response, "usage_metadata", None) or {}
    logger.info(
        "Model replied in %.2fs (input tokens: %s, output tokens: %s)",
        elapsed_seconds,
        usage.get("input_tokens", "unknown"),
        usage.get("output_tokens", "unknown"),
    )
    return answer


def stream_model(model: BaseChatModel, prompt: list[BaseMessage]) -> Iterator[str]:
    """Send messages and yield the answer in pieces as the model writes it.

    Raises:
        LLMError: If the request fails, possibly after some pieces were sent.
    """
    started_at = time.perf_counter()
    try:
        for chunk in model.stream(prompt):
            text = str(chunk.text)
            if text:
                yield text
    except Exception as error:  # Providers raise many different error types.
        logger.error("Model stream failed: %s", type(error).__name__)
        raise LLMError(f"Model request failed: {error}") from error
    logger.info("Model stream finished in %.2fs", time.perf_counter() - started_at)
