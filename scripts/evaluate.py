"""Measure retrieval and answer quality on the data in eval/dataset.json.

Uses the real splitter, embedding model, prompt and chat model. Search is done in
memory (exact cosine similarity, like the database), so nothing is stored.

Usage:
    python -m scripts.evaluate                    # full run, uses quota
    python -m scripts.evaluate --retrieval-only   # embeddings only
"""

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path
from statistics import median

from langchain_core.documents import Document

from app.config import get_settings
from app.db.store import SearchResult
from app.evaluation.metrics import CaseResult, is_correct, summarize
from app.rag.answer import generate_answer
from app.rag.embeddings import create_embedding_model, embed_question, embed_texts
from app.rag.llm import LLMError, create_chat_model
from app.rag.splitter import split_pages

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "eval" / "dataset.json"
REPORT = ROOT / "docs" / "evaluation_report.md"


def top_chunks(
    question_vector: list[float],
    chunks: list[Document],
    vectors: list[list[float]],
    top_k: int,
) -> list[SearchResult]:
    """Return the closest chunks. Vectors have length 1, so dot = cosine."""
    scored = sorted(
        (
            (sum(a * b for a, b in zip(question_vector, vector)), index)
            for index, vector in enumerate(vectors)
        ),
        reverse=True,
    )[:top_k]
    return [
        SearchResult(
            "eval",
            "policies.pdf",
            chunks[index].metadata["page"],
            index,
            chunks[index].page_content,
            score,
        )
        for score, index in scored
    ]


def report_text(summary: dict, results: list[CaseResult], facts: list[str]) -> str:
    """Build the Markdown report."""

    def share(name: str) -> str:
        good, total = summary[name]
        return f"{good}/{total} ({100 * good / total:.0f}%)" if total else "not run"

    lines = [
        "# Evaluation report",
        "",
        *[f"- {fact}" for fact in facts],
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| Right page ranked first (hit@1) | {share('hit_at_1')} |",
        f"| Right page retrieved (hit@k) | {share('hit_at_k')} |",
        f"| Mean reciprocal rank | {summary['mrr']:.3f} |",
        f"| Correct answers (keyword check) | {share('correct_answers')} |",
        f"| Right page cited | {share('correct_citations')} |",
        f"| Unanswerable questions refused | {share('correct_refusals')} |",
        f"| Failed requests | {summary['errors']} |",
        "",
        "| Question | Expected page | Retrieved | Outcome |",
        "|---|---|---|---|",
    ]
    for r in results:
        if r.error:
            outcome = "request failed"
        elif r.answer is None:
            outcome = "not asked"
        elif r.expected_page is None:
            outcome = "refused" if not r.found else "ANSWERED (should refuse)"
        else:
            outcome = "correct" if is_correct(r) else "WRONG"
        lines.append(
            f"| {r.question} | {r.expected_page or 'none'} | "
            f"{r.retrieved_pages} | {outcome} |"
        )
    lines += [
        "",
        "Limits of this evaluation: a small set of short fictional pages, written by "
        "the project itself, and a keyword check instead of a human judge.",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    """Run the evaluation and write the report."""
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Evaluate the RAG pipeline.")
    parser.add_argument("--retrieval-only", action="store_true")
    parser.add_argument(
        "--pause", type=float, default=5.0, help="Seconds between model calls"
    )
    arguments = parser.parse_args()

    settings = get_settings()
    data = json.loads(DATASET.read_text(encoding="utf-8"))
    pages = [
        Document(page_content=p["text"], metadata={"page": p["page"]})
        for p in data["pages"]
    ]
    chunks = split_pages(pages, settings.chunk_size, settings.chunk_overlap)
    embeddings = create_embedding_model(settings)
    vectors = embed_texts(
        embeddings, [c.page_content for c in chunks], settings.embedding_dimensions
    )
    chat_model = None if arguments.retrieval_only else create_chat_model(settings)

    results, seconds = [], []
    for case in data["cases"]:
        question = case["question"]
        query = embed_question(embeddings, question, settings.embedding_dimensions)
        found_chunks = top_chunks(query, chunks, vectors, settings.top_k)
        record = {
            "question": question,
            "expected_page": case["page"],
            "retrieved_pages": [c.page for c in found_chunks],
            "expected_words": tuple(case["expect"]),
        }
        if chat_model:
            time.sleep(arguments.pause)  # Stay under free-tier rate limits.
            started_at = time.perf_counter()
            try:
                answer = generate_answer(chat_model, question, found_chunks)
                seconds.append(time.perf_counter() - started_at)
                record.update(
                    answer=answer.text,
                    found=answer.found,
                    cited_pages=tuple(s.page for s in answer.sources),
                )
            except LLMError as error:
                record["error"] = str(error)
        results.append(CaseResult(**record))
        print(f"  {len(results):>2}/{len(data['cases'])} {question}")

    facts = [
        f"Date: {date.today().isoformat()}",
        f"Embedding model: {settings.embedding_model} "
        f"({settings.embedding_dimensions} dimensions)",
        f"Chat model: {'not used' if not chat_model else settings.gemini_model}",
        f"{len(chunks)} chunks, top_k = {settings.top_k}, "
        f"{len(data['cases'])} questions",
    ]
    if seconds:
        facts.append(
            f"Model time: median {median(seconds):.1f} s, slowest {max(seconds):.1f} s"
        )
    text = report_text(summarize(results), results, facts)
    REPORT.write_text(text, encoding="utf-8")
    print("\n" + text.split("| Question")[0])
    print(f"Full report: {REPORT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
