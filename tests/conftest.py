"""Shared test helpers."""

from collections.abc import Callable
from pathlib import Path

import pytest
from reportlab.pdfgen import canvas


@pytest.fixture
def make_pdf(tmp_path: Path) -> Callable[..., Path]:
    """Return a function that writes a PDF with one string per page."""

    def build(*page_texts: str, name: str = "sample.pdf") -> Path:
        path = tmp_path / name
        document = canvas.Canvas(str(path))
        for text in page_texts:
            if text:
                document.drawString(72, 720, text)
            document.showPage()
        document.save()
        return path

    return build
