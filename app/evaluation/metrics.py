"""Scores for a RAG evaluation run. Pure functions, so they are easy to test."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CaseResult:
    """What happened for one question."""

    question: str
    expected_page: int | None  # None: the documents do not answer it.
    retrieved_pages: list[int]
    answer: str | None = None  # None: the model was not asked or failed.
    found: bool = False
    cited_pages: tuple[int, ...] = ()
    expected_words: tuple[str, ...] = ()
    error: str | None = None


def reciprocal_rank(expected_page: int, retrieved: list[int]) -> float:
    """1 if the right page is first, 1/2 if second, ... and 0 if missing."""
    for rank, page in enumerate(retrieved, start=1):
        if page == expected_page:
            return 1 / rank
    return 0.0


def is_correct(result: CaseResult) -> bool:
    """A simple check: does the answer contain one of the expected words?"""
    text = (result.answer or "").lower()
    return result.found and any(w.lower() in text for w in result.expected_words)


def _share(values: list[bool]) -> tuple[int, int]:
    return sum(values), len(values)


def summarize(results: list[CaseResult]) -> dict:
    """Return each metric as (successes, total); MRR is a number from 0 to 1."""
    answerable = [r for r in results if r.expected_page is not None]
    answered = [r for r in answerable if r.answer is not None]
    unanswerable = [
        r for r in results if r.expected_page is None and r.answer is not None
    ]
    ranks = [reciprocal_rank(r.expected_page, r.retrieved_pages) for r in answerable]
    return {
        "hit_at_1": _share([rank == 1 for rank in ranks]),
        "hit_at_k": _share([rank > 0 for rank in ranks]),
        "mrr": sum(ranks) / len(ranks) if ranks else 0.0,
        "correct_answers": _share([is_correct(r) for r in answered]),
        "correct_citations": _share(
            [r.expected_page in r.cited_pages for r in answered]
        ),
        "correct_refusals": _share([not r.found for r in unanswerable]),
        "errors": sum(r.error is not None for r in results),
    }
