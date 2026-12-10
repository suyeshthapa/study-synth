"""Smoke test ordinary and JSON-schema output for configured Ollama models."""

from __future__ import annotations

import json
import argparse
import sys
import time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

BACKEND_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_DIR))

from decks.ollama_benchmark_models import OLLAMA_BENCHMARK_MODELS  # noqa: E402
from langchain_ollama import ChatOllama  # noqa: E402

PROMPT = "Testing. Respond to this message with Testing"


class TestingResponse(BaseModel):
    response: Literal["Testing"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="append", help="Test only this tag; repeat to test several.")
    args = parser.parse_args()
    configured = [item["name"] for item in OLLAMA_BENCHMARK_MODELS]
    installed = set(configured)
    from ollama import list as ollama_list

    available = {item.model or item.name for item in ollama_list().models}
    report = BACKEND_DIR / "results" / "ollama_compatibility.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    previous = {}
    if report.is_file():
        try:
            previous = {item["model"]: item for item in json.loads(report.read_text(encoding="utf-8")).get("models", [])}
        except (OSError, ValueError, KeyError, TypeError):
            previous = {}
    rows_by_model = previous
    selected = args.model or configured
    unknown = set(selected) - set(configured)
    if unknown:
        parser.error("Unknown configured model tag(s): " + ", ".join(sorted(unknown)))
    for index, model_name in enumerate(selected, start=1):
        row = {"model": model_name, "available": model_name in available,
               "ordinary_generation": False, "structured_output": False,
               "ordinary_error": None, "structured_error": None, "elapsed_seconds": None}
        if row["available"]:
            started = time.monotonic()
            chat = ChatOllama(
                model=model_name,
                temperature=0,
                num_predict=64,
                reasoning=False,
                sync_client_kwargs={"timeout": 45},
            )
            try:
                raw = chat.invoke(PROMPT)
                raw_text = getattr(raw, "content", "")
                row["ordinary_generation"] = "testing" in str(raw_text).casefold()
                row["ordinary_response_text"] = str(raw_text)
            except Exception as exc:
                row["ordinary_error"] = f"{type(exc).__name__}: {str(exc)[:400]}"
            try:
                structured = chat.with_structured_output(
                    TestingResponse, method="json_schema"
                ).invoke(PROMPT)
                row["structured_output"] = (
                    isinstance(structured, TestingResponse)
                    and structured.response == "Testing"
                )
                if not row["structured_output"]:
                    row["structured_error"] = f"Unexpected structured result: {structured!r}"
            except Exception as exc:
                row["structured_error"] = f"{type(exc).__name__}: {str(exc)[:400]}"
            row["elapsed_seconds"] = round(time.monotonic() - started, 2)
        rows_by_model[model_name] = row
        ordered_rows = [rows_by_model[name] for name in configured if name in rows_by_model]
        report.write_text(json.dumps({"prompt": PROMPT, "models": ordered_rows}, indent=2), encoding="utf-8")
        print(f"[{index}/{len(selected)}] {model_name}: "
              f"text={'PASS' if row['ordinary_generation'] else 'FAIL'}; "
              f"structured={'PASS' if row['structured_output'] else 'FAIL'}", flush=True)

    rows = [rows_by_model[name] for name in configured if name in rows_by_model]
    report.write_text(json.dumps({"prompt": PROMPT, "models": rows}, indent=2), encoding="utf-8")
    print(f"Report: {report}")
    return 0 if all(row["available"] and row["ordinary_generation"] and row["structured_output"] for row in rows if row["model"] in selected) else 1


if __name__ == "__main__":
    raise SystemExit(main())
