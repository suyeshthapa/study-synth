"""Rebuild the catalog probe summary from its resumable JSONL progress file."""

import json
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[2] / "results"
PROGRESS = RESULTS / "model_compatibility.jsonl"
OUTPUT = RESULTS / "model_compatibility.json"


def main():
    rows_by_key = {}
    for line in PROGRESS.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        rows_by_key[(row["provider"], row["model"])] = row
    rows = list(rows_by_key.values())
    compatible = [
        row for row in rows
        if row.get("ordinary_generation")
        and row.get("structured_output")
        and row.get("expected_response_match", True)
        and row.get("expected_schema_match", row.get("schema_type", "GenericResponse") == "GenericResponse")
        and row.get("schema_type", "GenericResponse") == "GenericResponse"
    ]
    OUTPUT.write_text(json.dumps({
        "prompt": "Testing. Respond to this message with Testing",
        "models_tested": len(rows),
        "models_compatible": len(compatible),
        "compatible_models": [
            {"provider": row["provider"], "model": row["model"]} for row in compatible
        ],
        "results": rows,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(rows)} catalog rows; {len(compatible)} compatible. Report: {OUTPUT}")


if __name__ == "__main__":
    main()
