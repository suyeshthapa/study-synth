"""Expand the hand-labeled evaluation questions into 200 prompt formulations."""

import json
from pathlib import Path

DATASET = Path(__file__).resolve().parents[2] / "results" / "dataset.json"
FRAMES = [
    "Using only the supplied study sources, answer: {question}",
    "Please answer this from the uploaded material: {question}",
    "I am reviewing for class. Based on the source documents, {question}",
    "Give a concise, source-grounded answer to this: {question}",
    "According to the provided readings, {question}",
    "For my study guide, answer from the retrieved passages: {question}",
    "Do not use outside information; answer from the documents: {question}",
    "What do the supplied course materials say? {question}",
    "In one clear response, use the source text to answer: {question}",
    "Help me check my understanding using the readings: {question}",
    "Answer the following using evidence from the provided files: {question}",
    "Based on the study corpus, respond to this question: {question}",
    "Use the relevant passages to answer this study question: {question}",
    "Please keep your answer faithful to the supplied sources: {question}",
]


def main():
    original = json.loads(DATASET.read_text(encoding="utf-8"))
    expanded = []
    for base_index, case in enumerate(original):
        variants = 14 if base_index < 5 else 13
        for variant_index in range(variants):
            row = dict(case)
            row["id"] = case["id"] if variant_index == 0 else f"{case['id']}_prompt_{variant_index:02d}"
            row["parent_case"] = case["id"]
            row["question"] = (
                case["question"] if variant_index == 0
                else FRAMES[(variant_index - 1) % len(FRAMES)].format(question=case["question"])
            )
            expanded.append(row)
    if len(expanded) != 200:
        raise RuntimeError(f"Expected 200 cases, built {len(expanded)}")
    DATASET.write_text(json.dumps(expanded, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(expanded)} cases based on {len(original)} labeled source questions to {DATASET}")


if __name__ == "__main__":
    main()
