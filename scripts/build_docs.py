"""Build docs/Project_Documentation.pdf from docs/Project_Documentation.md.

Supports the small Markdown subset used by that file: headings, paragraphs,
bullet lists, fenced code blocks, tables, **bold** and `code`.

Usage:
    python -m scripts.build_docs
"""

import re
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import (
    Flowable,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"
SOURCE_PATH = DOCS_DIR / "Project_Documentation.md"
OUTPUT_PATH = DOCS_DIR / "Project_Documentation.pdf"
STYLES = getSampleStyleSheet()


def format_inline(text: str) -> str:
    """Convert inline Markdown to ReportLab's markup, escaping other symbols."""
    parts = re.split(r"(`[^`]+`)", text)
    formatted = []
    for part in parts:
        if part.startswith("`") and part.endswith("`") and len(part) > 1:
            formatted.append(f'<font face="Courier">{escape(part[1:-1])}</font>')
        else:
            formatted.append(escape(part))
    # Bold is applied last so that it can surround `code` spans.
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", "".join(formatted))


def build_table(rows: list[str], width: float) -> Table:
    """Turn Markdown table lines into a ReportLab table."""
    cells = [
        [cell.strip() for cell in row.strip().strip("|").split("|")]
        for row in rows
        if not re.fullmatch(r"[|\-: ]+", row.strip())
    ]
    data = [
        [Paragraph(format_inline(cell), STYLES["BodyText"]) for cell in row]
        for row in cells
    ]
    column_count = len(cells[0])
    table = Table(data, colWidths=[width / column_count] * column_count, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


def parse_markdown(markdown: str, width: float) -> list[Flowable]:
    """Convert the Markdown text into a list of PDF elements."""
    lines = markdown.splitlines()
    elements: list[Flowable] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("```"):
            code_lines = []
            index += 1
            while index < len(lines) and not lines[index].startswith("```"):
                code_lines.append(lines[index])
                index += 1
            elements.append(
                Preformatted("\n".join(code_lines), STYLES["Code"], maxLineLength=80)
            )
            index += 1
        elif line.startswith("|"):
            rows = []
            while index < len(lines) and lines[index].startswith("|"):
                rows.append(lines[index])
                index += 1
            elements.append(build_table(rows, width))
        elif line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            title = format_inline(line.lstrip("# "))
            elements.append(Paragraph(title, STYLES[f"Heading{min(level, 3)}"]))
            index += 1
        elif line.startswith("- "):
            elements.append(
                Paragraph(format_inline(line[2:]), STYLES["BodyText"], bulletText="-")
            )
            index += 1
        elif line.strip():
            elements.append(Paragraph(format_inline(line), STYLES["BodyText"]))
            index += 1
        else:
            elements.append(Spacer(1, 6))
            index += 1
    return elements


def main() -> None:
    """Read the Markdown source and write the PDF."""
    document = SimpleDocTemplate(
        str(OUTPUT_PATH), pagesize=A4, title="Samvaad AI - Project Documentation"
    )
    markdown = SOURCE_PATH.read_text(encoding="utf-8")
    document.build(parse_markdown(markdown, document.width))
    print(f"Created {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
