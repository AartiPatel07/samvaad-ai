"""Load, split and embed one PDF, then show what was produced.

Add --save to store the chunks in Supabase.

Usage:
    python -m scripts.ingest_pdf data/sample_handbook.pdf
    python -m scripts.ingest_pdf data/sample_handbook.pdf --no-embed
    python -m scripts.ingest_pdf data/sample_handbook.pdf --save
"""

import argparse
import sys

from pydantic import ValidationError

from app.config import get_settings
from app.core.logging import configure_logging
from app.db.store import (
    StoreError,
    create_supabase_client,
    file_hash,
    find_document,
    save_document,
)
from app.rag.embeddings import EmbeddingError, create_embedding_model, embed_texts
from app.rag.loader import PDFLoadError, load_pdf
from app.rag.splitter import split_pages

PREVIEW_CHARACTERS = 120


def main() -> int:
    """Run ingestion and return a process exit code (0 means success)."""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Load, split and embed a PDF.")
    parser.add_argument("pdf_path", help="Path of the PDF file")
    parser.add_argument(
        "--no-embed",
        action="store_true",
        help="Stop after splitting (no API call, no quota used)",
    )
    parser.add_argument("--save", action="store_true", help="Save to Supabase")
    arguments = parser.parse_args()
    if arguments.save and arguments.no_embed:
        parser.error("--save needs embeddings, so it cannot be used with --no-embed")

    try:
        settings = get_settings()
    except ValidationError as error:
        print("Configuration error. Check your .env file:", file=sys.stderr)
        for problem in error.errors():
            field_name = ".".join(str(part) for part in problem["loc"])
            print(f"  - {field_name}: {problem['msg']}", file=sys.stderr)
        return 2
    configure_logging(settings.log_level)

    try:
        pages = load_pdf(arguments.pdf_path, settings.max_pdf_mb)
        chunks = split_pages(pages, settings.chunk_size, settings.chunk_overlap)
        print(f"\nPages with text: {len(pages)}\nChunks: {len(chunks)}")
        for chunk in chunks[:3]:
            preview = chunk.page_content[:PREVIEW_CHARACTERS].replace("\n", " ")
            print(
                f"  [{chunk.metadata['chunk_index']}] page {chunk.metadata['page']}, "
                f"{len(chunk.page_content)} chars: {preview}..."
            )
        if len(chunks) > settings.max_chunks:
            print(f"Error: more than {settings.max_chunks} chunks.", file=sys.stderr)
            return 1
        if arguments.no_embed:
            return 0

        client = None
        if arguments.save:
            # Check the database first, so a duplicate costs no embedding quota.
            client = create_supabase_client(settings)
            content_hash = file_hash(arguments.pdf_path)
            existing_id = find_document(client, settings.local_owner_id, content_hash)
            if existing_id:
                print(f"\nAlready saved as document {existing_id}. Nothing to do.")
                return 0

        vectors = embed_texts(
            create_embedding_model(settings),
            [chunk.page_content for chunk in chunks],
            settings.embedding_dimensions,
        )
        if client:
            document_id, _ = save_document(
                client,
                settings.local_owner_id,
                pages[0].metadata["source"],
                content_hash,
                chunks,
                vectors,
            )
            print(f"\nSaved document {document_id}")
    except (PDFLoadError, EmbeddingError, StoreError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    first_values = ", ".join(f"{value:.4f}" for value in vectors[0][:5])
    print(f"\nEmbedding matrix: {len(vectors)} rows x {len(vectors[0])} columns")
    print(f"First vector starts with: [{first_values}, ...]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
