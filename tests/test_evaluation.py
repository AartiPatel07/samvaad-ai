"""Tests for the evaluation metrics and dataset."""

import json
from pathlib import Path

from app.evaluation.metrics import CaseResult, reciprocal_rank, summarize


def test_reciprocal_rank() -> None:
    assert reciprocal_rank(2, [2, 1]) == 1
    assert reciprocal_rank(2, [1, 2]) == 0.5
    assert reciprocal_rank(2, [1, 3]) == 0


def test_summary_counts_each_kind_of_outcome() -> None:
    results = [
        CaseResult("a", 1, [1, 2], "It is 18.", True, (1,), ("18",)),
        CaseResult("b", 2, [1, 2], "It is 5.", True, (1,), ("10",)),
        CaseResult("c", None, [1], "I don't know.", False),
        CaseResult("d", None, [1], "Paris.", True),
        CaseResult("e", 3, [1], error="timeout"),
    ]
    summary = summarize(results)
    assert summary["hit_at_1"] == (1, 3)
    assert summary["hit_at_k"] == (2, 3)
    assert summary["mrr"] == 0.5
    assert summary["correct_answers"] == (1, 2)
    assert summary["correct_citations"] == (1, 2)
    assert summary["correct_refusals"] == (1, 2)
    assert summary["errors"] == 1


def test_dataset_is_consistent() -> None:
    path = Path(__file__).resolve().parent.parent / "eval" / "dataset.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    pages = {page["page"] for page in data["pages"]}
    for case in data["cases"]:
        assert case["page"] is None or case["page"] in pages
        assert bool(case["expect"]) == (case["page"] is not None)
