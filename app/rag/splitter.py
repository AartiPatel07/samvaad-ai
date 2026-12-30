"""Split page text into smaller overlapping chunks."""

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


def split_pages(
    pages: list[Document], chunk_size: int, chunk_overlap: int
) -> list[Document]:
    """Split each page into chunks of at most `chunk_size` characters.

    Args:
        pages: Page documents from the loader.
        chunk_size: Maximum characters in one chunk.
        chunk_overlap: Maximum characters repeated between neighbouring chunks.

    Returns:
        Chunks that keep the page metadata and gain a "chunk_index".
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size, chunk_overlap=chunk_overlap
    )
    chunks = splitter.split_documents(pages)
    for index, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = index
    return chunks
