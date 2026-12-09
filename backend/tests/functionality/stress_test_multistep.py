"""Run real LLM routing and MultiStepResponse generation over the shared corpus.

Run from the backend directory, or with Docker:
    python tests/stress_test_multistep.py --provider google-groq
    python tests/stress_test_multistep.py --all-models --count 1

The default run performs both routing and generation for every case and writes
one JSON object per case to ``stress_test_multistep.jsonl``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_DIR))
load_dotenv(BACKEND_DIR / "api_key.env")

from app.model.model import Model  # noqa: E402
from app.model.schema_router import TaskRouter  # noqa: E402
from app.schema import MultiStepResponse  # noqa: E402
from decks.model_catalog import get_model_catalog  # noqa: E402
from tests.functionality.test_multistep_prompt_corpus import build_cases  # noqa: E402


def resolve_model(provider: str, requested_model: str | None) -> str:
    if requested_model:
        return requested_model
    defaults = {
        "google-groq": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
        "google-genai": os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite"),
        "cohere": os.getenv("COHERE_MODEL", "command-a-plus-05-2026"),
        "mistral": os.getenv("MISTRAL_MODEL", "mistral-large-latest"),
        "openrouter": os.getenv("OPENROUTER_MODEL", ""),
        "ollama": os.getenv("OLLAMA_MODEL", "qwen3:4b"),
    }
    return defaults[provider]


def run_case(
    *,
    index: int,
    prompt: str,
    provider: str,
    model_name: str,
    generate: bool,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "case": index,
        "provider": provider,
        "model": model_name,
        "prompt": prompt,
        "expected_schema": "MultiStepResponse",
        "routed_schema": None,
        "rewritten_prompt": None,
        "routing_pass": False,
        "generation_pass": None if not generate else False,
        "response": None,
        "error": None,
        "elapsed_seconds": 0.0,
    }
    started = time.monotonic()

    generation_prompt = prompt
    try:
        selected_schema, rewrite = TaskRouter(
            provider=provider,
            model=model_name,
        ).classify_and_rewrite_query(prompt)
        row["routed_schema"] = selected_schema.__name__
        row["rewritten_prompt"] = getattr(rewrite, "rewritten_prompt", rewrite)
        row["routing_pass"] = selected_schema is MultiStepResponse
        generation_prompt = row["rewritten_prompt"]
    except Exception as exc:  # Keep going so one failure does not hide the rest.
        row["error"] = f"routing: {type(exc).__name__}: {exc}"

    if generate:
        try:
            # A fresh instance prevents one sample's stored conversation history
            # from changing the next sample's output.
            response = Model(mode=provider, model=model_name).chat(
                generation_prompt,
                None,
                MultiStepResponse,
            )
            row["generation_pass"] = True
            row["response"] = response.model_dump(mode="json")
        except Exception as exc:  # Capture provider errors and continue the run.
            message = f"generation: {type(exc).__name__}: {exc}"
            row["error"] = f"{row['error']} | {message}" if row["error"] else message

    row["elapsed_seconds"] = round(time.monotonic() - started, 2)
    return row


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--provider",
        choices=("google-groq", "google-genai", "cohere", "mistral", "openrouter", "ollama"),
        default=os.getenv("SCHEMA_STRESS_PROVIDER", "google-groq"),
    )
    parser.add_argument("--model", help="Provider model name; defaults to the configured model.")
    parser.add_argument("--all-models", action="store_true", help="Run selected cases against every configured structured-output model in the live provider catalog.")
    parser.add_argument("--count", type=int, default=300, help="Number of prompts per model (default: 300).")
    parser.add_argument(
        "--output",
        type=Path,
        default=BACKEND_DIR / "stress_test_multistep.jsonl",
        help="JSONL output path (default: backend/stress_test_multistep.jsonl).",
    )
    parser.add_argument(
        "--route-only",
        action="store_true",
        help="Only classify prompts. By default the selected model also generates every response.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.count < 1:
        print("--count must be at least 1", file=sys.stderr)
        return 2

    prompts = build_cases(args.count)
    if args.all_models:
        catalog = get_model_catalog(force_refresh=True)
        models = [
            (provider["provider"], model["id"])
            for provider in catalog["providers"]
            if provider.get("configured")
            for model in provider.get("models", [])
        ]
        if not models:
            print("No configured structured-output models are available in the live catalog.", file=sys.stderr)
            return 2
    else:
        models = [(args.provider, resolve_model(args.provider, args.model))]
    args.output.parent.mkdir(parents=True, exist_ok=True)

    totals = {"routing_pass": 0, "generation_pass": 0, "generation_fail": 0}
    print(
        f"Running {len(prompts)} prompts against {len(models)} model(s); "
        f"generation={'off' if args.route_only else 'on'}; output={args.output}",
        flush=True,
    )

    with args.output.open("w", encoding="utf-8") as output_file:
        for provider, model_name in models:
            model_totals = {"routing_pass": 0, "generation_pass": 0, "generation_fail": 0}
            print(f"\nModel {provider}/{model_name}", flush=True)
            for index, prompt in enumerate(prompts, start=1):
                row = run_case(
                    index=index,
                    prompt=prompt,
                    provider=provider,
                    model_name=model_name,
                    generate=not args.route_only,
                )
                totals["routing_pass"] += int(row["routing_pass"])
                model_totals["routing_pass"] += int(row["routing_pass"])
                if row["generation_pass"] is not None:
                    generation_pass = int(row["generation_pass"])
                    totals["generation_pass"] += generation_pass
                    totals["generation_fail"] += int(not generation_pass)
                    model_totals["generation_pass"] += generation_pass
                    model_totals["generation_fail"] += int(not generation_pass)

                output_file.write(json.dumps(row, ensure_ascii=False) + "\n")
                output_file.flush()
                status = "PASS" if row["routing_pass"] else "ROUTE_FAIL"
                if row["generation_pass"] is True:
                    status += "+GENERATED"
                elif row["generation_pass"] is False:
                    status += "+GENERATION_FAIL"
                print(
                    f"[{index:03d}/{len(prompts):03d}] {status} "
                    f"route={row['routed_schema']} time={row['elapsed_seconds']}s"
                    + (f" error={row['error']}" if row["error"] else ""),
                    flush=True,
                )
            print(f"Model summary: {model_totals}", flush=True)

    print(
        "Summary: "
        f"routed MultiStepResponse {totals['routing_pass']}/{len(prompts) * len(models)}; "
        + (
            f"generated {totals['generation_pass']}/{len(prompts) * len(models)}; "
            f"generation failures {totals['generation_fail']}/{len(prompts) * len(models)}; "
            if not args.route_only
            else "generation skipped; "
        )
        + f"full outputs saved to {args.output}",
        flush=True,
    )
    total_cases = len(prompts) * len(models)
    return 0 if totals["routing_pass"] == total_cases and (
        args.route_only or totals["generation_pass"] == total_cases
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
