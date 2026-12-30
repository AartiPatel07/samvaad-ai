"""Tests for PDF loading, using small PDFs created on the fly."""

import pytest
from pypdf import PdfWriter

from app.rag.loader import PDFLoadError, load_pdf


def test_keeps_real_page_numbers_and_skips_blank_pages(make_pdf) -> None:
    pages = load_pdf(make_pdf("first page", "", "third page"), max_size_mb=1)
    assert [page.metadata["page"] for page in pages] == [1, 3]
    assert pages[0].page_content == "first page"
    assert pages[0].metadata["source"] == "sample.pdf"


@pytest.mark.parametrize("name", ["missing.pdf", "notes.txt"])
def test_rejects_missing_or_wrong_type(tmp_path, name) -> None:
    (tmp_path / "notes.txt").write_text("hello")
    with pytest.raises(PDFLoadError):
        load_pdf(tmp_path / name, max_size_mb=1)


def test_rejects_damaged_file(tmp_path) -> None:
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"this is not a pdf")
    with pytest.raises(PDFLoadError):
        load_pdf(path, max_size_mb=1)


def test_rejects_large_file(make_pdf) -> None:
    with pytest.raises(PDFLoadError, match="larger"):
        load_pdf(make_pdf("text"), max_size_mb=0.0001)


def test_rejects_pdf_without_text(make_pdf) -> None:
    with pytest.raises(PDFLoadError, match="No text"):
        load_pdf(make_pdf("", ""), max_size_mb=1)


def test_rejects_password_protected_pdf(tmp_path) -> None:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt("secret")
    path = tmp_path / "locked.pdf"
    writer.write(path)
    with pytest.raises(PDFLoadError, match="Password"):
        load_pdf(path, max_size_mb=1)
