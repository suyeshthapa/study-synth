from __future__ import annotations

from collections.abc import Sequence


def retrieval_metrics(
    retrieved_chunks: Sequence[str],
    evidence_terms: Sequence[str],
    k: int = 5,
    relevant_chunk_terms: Sequence[Sequence[str]] = (),
) -> dict[str, float | None]:
    """Score term recall and ranked chunks against hand-labeled multi-term evidence."""
    if not evidence_terms:
        return {"recall_at_k": None, "precision_at_k": None, "mrr": None}

    chunks = [chunk.casefold() for chunk in retrieved_chunks[:k]]
    terms = [term.casefold() for term in evidence_terms]
    covered = {term for term in terms if any(term in chunk for chunk in chunks)}
    evidence_groups = [
        [term.casefold() for term in group]
        for group in relevant_chunk_terms
        if group
    ]
    relevant = [
        any(all(term in chunk for term in group) for group in evidence_groups)
        for chunk in chunks
    ]
    first_rank = next((rank for rank, is_relevant in enumerate(relevant, 1) if is_relevant), None)

    return {
        "recall_at_k": len(covered) / len(terms),
        "precision_at_k": sum(relevant) / k if evidence_groups else None,
        "mrr": 1 / first_rank if first_rank else 0.0,
    }
