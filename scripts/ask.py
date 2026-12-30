"""Ask a question about the saved documents.

Usage:
    python -m scripts.ask "How many paid leaves do I get?"
"""

import sys

from pydantic import ValidationError

from app.config import get_settings
from app.core.logging import configure_logging
from app.db.store import StoreError, create_supabase_client
from app.rag.embeddings import EmbeddingError, create_embedding_model
from app.rag.llm import LLMError, create_chat_model
from app.rag.pipeline import answer_from_documents


def main() -> int:
    """Run one question and return a process exit code (0 means success)."""
    sys.stdout.reconfigure(encoding="utf-8")
    question = " ".join(sys.argv[1:]).strip()
    if not question:
        print('Usage: python -m scripts.ask "your question"')
        return 2

    try:
        settings = get_settings()
    except ValidationError as error:
        for problem in error.errors():
            print(f"Configuration error: {problem['msg']}", file=sys.stderr)
        return 2
    configure_logging(settings.log_level)

    try:
        answer = answer_from_documents(
            question,
            settings.local_owner_id,
            settings,
            create_chat_model(settings),
            create_embedding_model(settings),
            create_supabase_client(settings),
        )
    except (ValueError, EmbeddingError, StoreError, LLMError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    print(f"\n{answer.text}")
    if answer.sources:
        print("\nSources:")
        for source in answer.sources:
            print(f"  [{source.number}] {source.filename}, page {source.page}")
    elif answer.found:
        print("\nWarning: the answer cites no source. Do not rely on it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
