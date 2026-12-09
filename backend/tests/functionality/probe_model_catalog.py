"""Probe every configured Chat catalog entry through the RAG pipeline.

Run from backend/: python -m tests.functionality.probe_model_catalog
Results are written to results/model_compatibility.json. Each successful call
demonstrates both ordinary generation and the structured schema path used by RAG.
"""

from __future__ import annotations

import json
import os
import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(BACKEND_DIR))

from app.model.model import Model  # noqa: E402
from app.rag.rag_pipeline import RAGPipeline  # noqa: E402
from decks.model_catalog import get_model_catalog  # noqa: E402

PROMPT = "Testing. Respond to this message with Testing"
SENSITIVE_TOKEN_PATTERN = re.compile(r"(?<![A-Za-z0-9._-])[A-Za-z0-9][A-Za-z0-9._-]{31,}(?![A-Za-z0-9._-])")


def probe_one(provider: str, model_id: str) -> dict:
    row = {"provider": provider, "model": model_id, "prompt": PROMPT,
           "ordinary_generation": False, "structured_output": False,
           "langchain_support": True, "error": None, "elapsed_seconds": None}
    started = time.monotonic()
    try:
        pipeline = RAGPipeline(
            chunk_size=900, chunk_overlap=120, model_mode=provider, top_k=1
        )
        result = pipeline.generate_response_for_user(
            prompt=PROMPT, model=Model(mode=provider, model=model_id), user_id=0
        )
        response_data = result.model_dump(mode="json")
        response_text = getattr(result, "txt", "") or json.dumps(response_data, ensure_ascii=False)
        row["ordinary_generation"] = bool(response_data)
        row["expected_response_match"] = "testing" in response_text.casefold()
        row["structured_output"] = isinstance(response_data, dict)
        row["schema_type"] = type(result).__name__
        row["expected_schema_match"] = row["schema_type"] == "GenericResponse"
        row["ordinary_response_text"] = response_text
        row["response"] = result.model_dump(mode="json")
        if not row["expected_response_match"] or not row["expected_schema_match"]:
            row["generation_error"] = "The model did not return the requested Testing response using the expected GenericResponse schema."
    except Exception as exc:
        cause = exc.__cause__ or exc.__context__
        cause_status = getattr(cause, "status_code", None) if cause else None
        if cause and cause_status is None:
            response = getattr(cause, "response", None)
            cause_status = getattr(response, "status_code", None)
        if cause and cause_status is None:
            match = re.search(r"\[(\d{3})\]", str(cause))
            cause_status = match.group(1) if match else None
        detail = (
            f"; cause={type(cause).__name__}"
            + (f" status={cause_status}" if cause_status else "")
            if cause else ""
        )
        row["error"] = SENSITIVE_TOKEN_PATTERN.sub(
            "[redacted]", f"{type(exc).__name__}: {str(exc)[:300]}{detail}"
        )
        row["pipeline_error"] = row["error"]
    row["elapsed_seconds"] = round(time.monotonic() - started, 2)
    return row


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--provider", help=argparse.SUPPRESS)
    parser.add_argument("--model", help=argparse.SUPPRESS)
    parser.add_argument("--provider-filter", action="append", default=[], help="Limit catalog checks to these provider IDs.")
    parser.add_argument("--openrouter-only-deepseek-auto", action="store_true", help="For OpenRouter, check only DeepSeek and Auto routes.")
    parser.add_argument("--retry", action="append", default=[], help="Re-run a provider:model result from the progress log.")
    parser.add_argument("--retry-all", action="store_true", help="Re-run every model in the configured catalog.")
    parser.add_argument("--retry-openrouter-deepseek", action="store_true", help="Re-run only OpenRouter DeepSeek models.")
    parser.add_argument("--retry-skipped-openrouter", action="store_true", help="Retry every OpenRouter timeout/skipped row.")
    parser.add_argument("--timeout", type=int, default=120, help="Maximum seconds per model probe.")
    args = parser.parse_args()
    if args.worker:
        if not args.provider or not args.model:
            parser.error("--worker requires --provider and --model")
        os.environ.setdefault("MODEL_PROBE_TIMEOUT", "120")
        os.environ.setdefault("MODEL_PROBE_ATTEMPTS", "1")
        os.environ.setdefault("MODEL_PROBE_MAX_OUTPUT_TOKENS", "256")
        print(json.dumps(probe_one(args.provider, args.model), ensure_ascii=False))
        return 0
    os.environ.setdefault("MODEL_PROBE_TIMEOUT", "120")
    os.environ.setdefault("MODEL_PROBE_ATTEMPTS", "1")
    rows_by_key = {}
    output_dir = BACKEND_DIR / "results"
    output_dir.mkdir(parents=True, exist_ok=True)
    progress_path = output_dir / "model_compatibility.jsonl"
    if progress_path.is_file():
        for line in progress_path.read_text(encoding="utf-8").splitlines():
            try:
                previous = json.loads(line)
                rows_by_key[(previous["provider"], previous["model"])] = previous
            except (ValueError, KeyError):
                continue
    catalog = get_model_catalog(force_refresh=True, include_unverified=True)
    local_report = BACKEND_DIR / "results" / "ollama_compatibility.json"
    verified_local = set()
    if local_report.is_file():
        payload = json.loads(local_report.read_text(encoding="utf-8"))
        verified_local = {
            row["model"] for row in payload.get("models", [])
            if row.get("ordinary_generation") and row.get("structured_output")
        }
    models = [
        (provider["provider"], item["id"])
        for provider in catalog["providers"]
        if provider.get("configured")
        for item in provider.get("models", [])
        if provider["provider"] != "ollama" or item["id"] in verified_local
    ]
    if args.provider_filter:
        selected_providers = set(args.provider_filter)
        models = [item for item in models if item[0] in selected_providers]
    if args.openrouter_only_deepseek_auto:
        models = [
            item for item in models
            if item[0] != "openrouter"
            or item[1].casefold().startswith("deepseek/")
            or item[1].casefold().startswith("openrouter/auto")
        ]
    provider_order = {"nvidia": 0, "modelscope": 1, "openrouter": 2}
    models.sort(key=lambda item: (provider_order.get(item[0], 99), item[1].casefold()))
    if args.retry_all:
        for key in models:
            rows_by_key.pop(key, None)
    if args.retry_openrouter_deepseek:
        for key in list(rows_by_key):
            if key[0] == "openrouter" and key[1].casefold().startswith("deepseek/"):
                rows_by_key.pop(key, None)
    retry_keys = set()
    for entry in args.retry:
        retry_provider, separator, retry_model = entry.partition(":")
        if not separator:
            parser.error(f"Invalid --retry value {entry!r}; expected provider:model")
        retry_keys.add((retry_provider, retry_model))
        rows_by_key.pop((retry_provider, retry_model), None)
    if args.retry_skipped_openrouter:
        for key, row in list(rows_by_key.items()):
            if key[0] == "openrouter" and (
                row.get("probe_status") == "skipped_provider_timeout"
                or "Probe exceeded" in str(row.get("error", ""))
            ):
                retry_keys.add(key)
                rows_by_key.pop(key, None)
    pending_models = [item for item in models if item not in rows_by_key]
    with progress_path.open("a", encoding="utf-8") as progress:
        for index, (provider, model_id) in enumerate(pending_models, start=1):
            try:
                completed = subprocess.run(
                    [sys.executable, str(Path(__file__).resolve()), "--worker",
                     "--provider", provider, "--model", model_id],
                    capture_output=True, text=True, timeout=args.timeout, check=False,
                )
                worker_lines = [line for line in completed.stdout.splitlines() if line.startswith("{")]
                if worker_lines:
                    row = json.loads(worker_lines[-1])
                else:
                    details = f"Worker process failed with exit code {completed.returncode}"
                    row = {"provider": provider, "model": model_id, "prompt": PROMPT,
                           "ordinary_generation": False, "structured_output": False,
                           "langchain_support": True, "error": details,
                           "pipeline_error": details,
                           "elapsed_seconds": None}
            except subprocess.TimeoutExpired:
                row = {"provider": provider, "model": model_id, "prompt": PROMPT,
                       "ordinary_generation": False, "structured_output": False,
                       "langchain_support": True, "error": f"Probe exceeded {args.timeout}s timeout",
                       "pipeline_error": f"Probe exceeded {args.timeout}s timeout",
                       "elapsed_seconds": float(args.timeout)}
            rows_by_key[(provider, model_id)] = row
            progress.write(json.dumps(row, ensure_ascii=False) + "\n")
            progress.flush()
            print(f"[{index}/{len(models)}] {provider}/{model_id}: "
                  f"{'PASS' if row['ordinary_generation'] and row['structured_output'] else 'FAIL'} "
                  f"({row['elapsed_seconds']}s)", flush=True)

    rows = [rows_by_key[item] for item in models if item in rows_by_key]
    output = output_dir / "model_compatibility.json"
    compatible = [
        row for row in rows
        if row.get("ordinary_generation")
        and row.get("structured_output")
        and row.get("expected_response_match", True)
        and row.get("expected_schema_match", row.get("schema_type", "GenericResponse") == "GenericResponse")
        and row.get("schema_type", "GenericResponse") == "GenericResponse"
    ]
    output.write_text(json.dumps({"prompt": PROMPT, "models_tested": len(rows),
                                  "models_compatible": len(compatible),
                                  "compatible_models": [
                                      {"provider": row["provider"], "model": row["model"]}
                                      for row in compatible
                                  ], "results": rows},
                                 indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Tested {len(rows)} models; {len(compatible)} passed the RAG, response, and schema checks. Report: {output}")
    return 0 if rows and len(compatible) == len(rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
