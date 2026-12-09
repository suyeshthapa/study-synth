from __future__ import annotations


def answer_content_coverage(answer: str, expected_items: list[str]) -> float:
    """Simple diagnostic: fraction of required phrases present in a response."""
    if not expected_items:
        return 1.0
    normalized = answer.casefold()
    return sum(item.casefold() in normalized for item in expected_items) / len(expected_items)
