"""Phase 1 smoke test: send one question to Gemini.

Usage:
    python -m scripts.check_gemini
    python -m scripts.check_gemini "What is RAG?"
"""

import sys

from pydantic import ValidationError

from app.config import get_settings
from app.core.logging import configure_logging
from app.rag.llm import LLMError, ask_model, create_chat_model

DEFAULT_QUESTION = "In one sentence, what is Retrieval-Augmented Generation?"


def main() -> int:
    """Run the check and return a process exit code (0 means success)."""
    # Windows consoles may not use UTF-8, which breaks Hindi output.
    sys.stdout.reconfigure(encoding="utf-8")

    try:
        settings = get_settings()
    except ValidationError as error:
        print("Configuration error. Check your .env file:", file=sys.stderr)
        for problem in error.errors():
            field_name = ".".join(str(part) for part in problem["loc"])
            print(f"  - {field_name}: {problem['msg']}", file=sys.stderr)
        return 2

    configure_logging(settings.log_level)
    question = " ".join(sys.argv[1:]) or DEFAULT_QUESTION

    try:
        answer = ask_model(create_chat_model(settings), question)
    except (LLMError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(f"\nQuestion: {question}\nAnswer: {answer}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
