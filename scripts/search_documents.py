"""Find the saved chunks closest to a question.

Usage:
    python -m scripts.search_documents "How many paid leaves do I get?"
"""

import sys

from pydantic import ValidationError

from app.config import get_settings
from app.core.logging import configure_logging
from app.db.store import StoreError, create_supabase_client, search_chunks
from app.rag.embeddings import EmbeddingError, create_embedding_model, embed_question


def main() -> int:
    """Run the search and return a process exit code (0 means success)."""
    sys.stdout.reconfigure(encoding="utf-8")
    question = " ".join(sys.argv[1:]).strip()
    if not question:
        print('Usage: python -m scripts.search_documents "your question"')
        return 2

    try:
        settings = get_settings()
    except ValidationError as error:
        for problem in error.errors():
            print(f"Configuration error: {problem['msg']}", file=sys.stderr)
        return 2
    configure_logging(settings.log_level)

    try:
        client = create_supabase_client(settings)
        vector = embed_question(
            create_embedding_model(settings), question, settings.embedding_dimensions
        )
        results = search_chunks(client, settings.local_owner_id, vector, settings.top_k)
    except (StoreError, EmbeddingError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    if not results:
        print("No saved documents found. Run ingest_pdf with --save first.")
        return 0
    for rank, result in enumerate(results, start=1):
        preview = result.content[:200].replace("\n", " ")
        print(
            f"\n{rank}. {result.filename}, page {result.page} "
            f"(similarity {result.similarity:.3f})\n   {preview}..."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
