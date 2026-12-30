"""Create a small fictional PDF for trying the ingestion pipeline.

Usage:
    python -m scripts.make_sample_pdf
"""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate

OUTPUT_PATH = Path(__file__).resolve().parent.parent / "data" / "sample_handbook.pdf"

SECTIONS = {
    "Leave Policy": [
        "Every full-time employee receives 18 paid leave days in a calendar year. "
        "Leave is credited at the rate of one and a half days per month.",
        "Up to 8 unused days can be carried forward to the next year. Days above "
        "this limit lapse on 31 December.",
        "A request for more than three days must be sent to the manager at least "
        "one week in advance. Emergency leave can be reported on the same day.",
    ],
    "Remote Work": [
        "Employees may work from home for up to two days in a week after their "
        "first three months. The team decides which days are office days.",
        "While working remotely, employees must be reachable between 10 am and "
        "5 pm and must use the company VPN for internal systems.",
    ],
    "Expenses": [
        "Travel expenses are reimbursed within 15 working days when a claim is "
        "submitted with receipts. Claims older than 60 days are rejected.",
        "The daily meal limit during business travel is 800 rupees per person.",
    ],
}


def main() -> None:
    """Write one page per section."""
    OUTPUT_PATH.parent.mkdir(exist_ok=True)
    styles = getSampleStyleSheet()
    elements = []
    for title, paragraphs in SECTIONS.items():
        elements.append(Paragraph(title, styles["Heading1"]))
        elements.extend(Paragraph(text, styles["BodyText"]) for text in paragraphs * 3)
        elements.append(PageBreak())
    SimpleDocTemplate(str(OUTPUT_PATH), pagesize=A4).build(elements)
    print(f"Created {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
