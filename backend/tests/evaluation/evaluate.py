"""Run a small, source-grounded Ragas evaluation over test_documents."""

from __future__ import annotations

import asyncio
import gc
import json
import math
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from dotenv import load_dotenv

from .generation_metrics import answer_content_coverage
from .retrieval_metrics import retrieval_metrics

BACKEND_DIR = Path(__file__).resolve().parents[2]
EVALUATION_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BACKEND_DIR / "results" / "results_50"
DATASET_PATH = BACKEND_DIR / "results" / "dataset.json"
DOCUMENT_DIR = Path(
    os.getenv("RAG_EVAL_DOCUMENT_DIR", BACKEND_DIR / "app" / "rag" / "test_documents")
)


def _configured_model():
    from app.model.model import Model

    provider = os.getenv("RAG_EVAL_PROVIDER", "google-groq")
    model_name = os.getenv("RAG_EVAL_MODEL", "openai/gpt-oss-120b")
    return provider, Model(mode=provider, model=model_name)


def _configured_model_pool():
    """Build an optional comma-separated provider:model pool for quota sharing."""
    configured = os.getenv("RAG_EVAL_MODELS", "").strip()
    if not configured:
        provider = os.getenv("RAG_EVAL_PROVIDER", "google-groq")
        model_name = os.getenv("RAG_EVAL_MODEL", "openai/gpt-oss-120b")
        return [(provider, model_name)]
    pool = []
    for entry in configured.split(","):
        provider, separator, model_name = entry.strip().partition(":")
        if not separator or not provider or not model_name:
            raise ValueError(f"Invalid RAG_EVAL_MODELS entry: {entry!r}; expected provider:model")
        pool.append((provider, model_name))
    return pool


def _ragas_score(rows: list[dict]) -> tuple[dict[str, float | None], list[dict]]:
    if not rows:
        return {"faithfulness": None, "context_recall": None}, []

    from openai import OpenAI
    import instructor
    from ragas.llms import llm_factory
    from ragas.metrics.collections import ContextRecall, Faithfulness

    provider = os.getenv("RAG_EVAL_JUDGE_PROVIDER", os.getenv("RAG_EVAL_PROVIDER", "google-groq"))
    model_name = os.getenv("RAG_EVAL_JUDGE_MODEL", os.getenv("RAG_EVAL_MODEL", "openai/gpt-oss-120b"))
    ollama_host = os.getenv(
        "OLLAMA_BASE_URL", os.getenv("OLLAMA_HOST", "http://localhost:11434")
    ).rstrip("/")
    ollama_base_url = os.getenv("RAG_EVAL_JUDGE_BASE_URL") or (
        ollama_host if ollama_host.endswith("/v1") else f"{ollama_host}/v1"
    )
    provider_settings = {
        "google-groq": (os.getenv("GROQ_API_KEY"), "https://api.groq.com/openai/v1"),
        "google-genai": (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"), "https://generativelanguage.googleapis.com/v1beta/openai/"),
        "openrouter": (os.getenv("OPENROUTER_API_KEY") or os.getenv("OPEN_ROUTER_API_KEY"), "https://openrouter.ai/api/v1"),
        "mistral": (os.getenv("MISTRAL_API_KEY"), "https://api.mistral.ai/v1"),
        "cohere": (os.getenv("COHERE_API_KEY"), "https://api.cohere.ai/compatibility/v1"),
        "ollama": ("ollama", ollama_base_url),
    }
    if provider not in provider_settings:
        raise ValueError(f"Ragas judging is not configured for provider '{provider}'")
    api_key, base_url = provider_settings[provider]
    if provider != "ollama" and not api_key:
        raise ValueError(f"Missing API key for Ragas judge provider '{provider}'")
    factory_settings = (
        {
            "max_tokens": 8192,
            "temperature": 0.0,
            "extra_body": {"think": False, "options": {"num_ctx": 16384}},
            "mode": instructor.Mode.JSON,
        }
        if provider == "ollama"
        else {}
    )
    ragas_llm = llm_factory(
        model=model_name,
        provider="openai",
        client=OpenAI(api_key=api_key, base_url=base_url),
        **factory_settings,
    )
    metric_objects = {
        "faithfulness": Faithfulness(llm=ragas_llm),
        "context_recall": ContextRecall(llm=ragas_llm),
    }
    metric_inputs = {
        "faithfulness": ("user_input", "response", "retrieved_contexts"),
        "context_recall": ("user_input", "retrieved_contexts", "reference"),
    }
    per_case = []
    for row_index, row in enumerate(rows, start=1):
        scores = {"id": row["id"]}
        for metric_name, metric in metric_objects.items():
            payload = {key: row[key] for key in metric_inputs[metric_name]}
            value = None
            metric_error = None
            metric_error_message = None
            print(f"Ragas {metric_name}: {row['id']}", flush=True)
            for attempt in range(3):
                try:
                    raw_value = float(asyncio.run(metric.ascore(**payload)).value)
                    if not _is_valid_score(raw_value):
                        raise ValueError(f"Non-finite Ragas score: {raw_value}")
                    value = raw_value
                    metric_error = None
                    metric_error_message = None
                    break
                except Exception as exc:
                    metric_error = type(exc).__name__
                    metric_error_message = str(exc)[:300]
                    retryable = any(
                        marker in f"{metric_error} {metric_error_message}".casefold()
                        for marker in ("ratelimit", "429", "timeout", "temporarily unavailable")
                    )
                    if retryable and attempt < 2:
                        time.sleep(20 * (attempt + 1))
                    else:
                        break
            scores[metric_name] = value
            if metric_error:
                scores[f"{metric_name}_error"] = metric_error
                scores[f"{metric_name}_error_message"] = metric_error_message
            default_delay = "0" if provider == "ollama" else "20"
            time.sleep(float(os.getenv("RAG_EVAL_REQUEST_DELAY", default_delay)))
        per_case.append(scores)
        print(f"Ragas scored case {row_index}/{len(rows)}: {row['id']}", flush=True)

    summary = {
        metric_name: (
            sum(value for value in (item[metric_name] for item in per_case) if value is not None)
            / sum(value is not None for value in (item[metric_name] for item in per_case))
            if any(item[metric_name] is not None for item in per_case)
            else None
        )
        for metric_name in metric_objects
    }
    return summary, per_case


def _select_ragas_cases(rows: list[dict]) -> list[dict]:
    """Limit judge calls to representative answerable cases for provider quotas."""
    preferred_ids = [
        "direct_algorithm",
        "multi_chunk_time_memory_tradeoff",
        "nist_four_functions",
    ]
    by_id = {row["id"]: row for row in rows}
    sample_size = max(0, int(os.getenv("RAG_EVAL_RAGAS_SAMPLE_SIZE", "3")))
    selected = [by_id[item] for item in preferred_ids if item in by_id][:sample_size]
    selected_ids = {row["id"] for row in selected}
    selected.extend(
        row for row in rows
        if row["id"] not in selected_ids and len(selected) < sample_size
    )
    return selected


def _is_valid_score(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _counts_in_benchmark(case: dict) -> bool:
    return case.get("counted_in_benchmark", not bool(case.get("generation_error")))


def _plot(results: dict) -> list[Path]:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    metric_specs = [
        ("recall_at_5", "Recall@5"),
        ("precision_at_5", "Precision@5"),
        ("mrr", "Mean Reciprocal Rank"),
        ("faithfulness", "Ragas Faithfulness"),
        ("context_recall", "Ragas Context Recall"),
        ("answer_content_coverage", "Answer Content Coverage"),
    ]
    comparison = results["summary"].get("comparison")
    overview = RESULTS_DIR / "result.png"
    series = [
        ("without_reranker", "Without reranker", "#A5B8D8", -0.18),
        ("with_reranker", "With reranker", "#4472C4", 0.18),
    ]
    if comparison:
        active_specs = [
            (metric, label)
            for metric, label in metric_specs
            if any(_is_valid_score(comparison.get(key, {}).get(metric)) for key, _, _, _ in series)
        ]
    else:
        active_specs = [
            (metric, label)
            for metric, label in metric_specs
            if _is_valid_score(results["summary"].get(metric))
        ]

    if not active_specs:
        overview.unlink(missing_ok=True)
        for path in RESULTS_DIR.glob("*.png"):
            path.unlink(missing_ok=True)
        return []

    fig, ax = plt.subplots(figsize=(10, max(3.5, 0.9 * len(active_specs) + 1.2)))
    y = list(range(len(active_specs)))
    bar_height = 0.36
    if comparison:
        for key, label, color, offset in series:
            raw_values = [comparison.get(key, {}).get(metric) for metric, _ in active_specs]
            plotted = [
                (index + offset, float(value))
                for index, value in enumerate(raw_values)
                if _is_valid_score(value)
            ]
            if not plotted:
                continue
            ax.barh(
                [pos for pos, _ in plotted],
                [val for _, val in plotted],
                height=bar_height,
                color=color,
                label=label,
            )
            for pos, val in plotted:
                ax.text(min(val + 0.015, 0.96), pos, f"{val:.2f}", va="center")
        sample_count = results["summary"]["total_cases"]
        ax.legend(loc="lower right")
    else:
        plotted = [
            (index, float(results["summary"].get(metric)))
            for index, (metric, _) in enumerate(active_specs)
        ]
        ax.barh([pos for pos, _ in plotted], [val for _, val in plotted], color="#4472C4")
        for pos, val in plotted:
            ax.text(min(val + 0.015, 0.96), pos, f"{val:.2f}", va="center")
        sample_count = results["summary"].get("successful_cases", results["summary"]["total_cases"])
    ax.set_yticks(y, [label for _, label in active_specs])
    ax.set_xlim(0, 1)
    ax.invert_yaxis()
    ax.set_xlabel("Mean score (0-1)")
    ax.set_title(f"Study Synth RAG metric means (n={sample_count} cases)")
    fig.tight_layout()
    fig.savefig(overview, dpi=160)
    plt.close(fig)
    for path in RESULTS_DIR.glob("*.png"):
        if path != overview:
            path.unlink(missing_ok=True)
    return [overview]


def run_evaluation() -> dict:
    load_dotenv(BACKEND_DIR / "api_key.env")
    cases = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    case_limit = int(os.getenv("RAG_EVAL_LIMIT", "0"))
    if case_limit < 0:
        raise ValueError("RAG_EVAL_LIMIT must be zero (no limit) or a positive case count")
    if case_limit:
        cases = cases[:case_limit]
    if not DOCUMENT_DIR.is_dir():
        raise FileNotFoundError(f"Evaluation document directory not found: {DOCUMENT_DIR}")

    from app.model.model import GenericResponse, Model
    from app.rag.VectorDB import VectorDB
    from app.rag.rag_pipeline import RAGPipeline

    model_pool = _configured_model_pool()
    provider = model_pool[0][0]
    pipeline = RAGPipeline(
        chunk_size=900, chunk_overlap=120, top_k=20,
        model_mode=provider, use_reranker=False,
    )
    # Keep this evaluation's Chroma collection isolated from normal user data.
    with tempfile.TemporaryDirectory(prefix="study-synth-rag-eval-") as temp_db:
        pipeline.database = VectorDB(db_path=temp_db)
        document_ids = {}
        for path in sorted(DOCUMENT_DIR.iterdir()):
            if path.is_file() and path.suffix.lower() in {".pdf", ".txt", ".docx", ".md"}:
                document_ids[path.name] = pipeline.context(str(path), user_id=0)

        ragas_rows = {"without_reranker": [], "with_reranker": []}
        case_results = []
        metric_rows = {"without_reranker": [], "with_reranker": []}
        reuse_responses = os.getenv("RAG_EVAL_REUSE_RESPONSES", "false").lower() in {"1", "true", "yes"}
        previous_results_path = RESULTS_DIR / "results.json"
        previous_answers = {}
        if reuse_responses and previous_results_path.is_file():
            previous = json.loads(previous_results_path.read_text(encoding="utf-8"))
            previous_answers = {item["id"]: item.get("variants", {}) for item in previous.get("cases", [])}
        from app.rag.Reranker import Reranker
        reranker = Reranker(top_n=8)
        for case_index, case in enumerate(cases, start=1):
            pool_index = min((case_index - 1) * len(model_pool) // len(cases), len(model_pool) - 1)
            case_provider, case_model_name = model_pool[pool_index]
            case_model = Model(mode=case_provider, model=case_model_name)
            pipeline._ensure_retrieval()
            query_embedding = pipeline.embedder.embed_query(case["question"])
            retrieved = []
            for name, doc_id in document_ids.items():
                retrieved.extend(
                    pipeline.database.sim_search(query_embedding, pipeline.top_k, doc_id, user_id=0)
                )
            candidates = sorted(retrieved, key=lambda chunk: chunk.score)[:20]
            reranked = [chunk for chunk, _ in reranker.rerank(candidates, case["question"])[:8]]
            variant_chunks = {
                "without_reranker": candidates[:8],
                "with_reranker": reranked,
            }
            case_result = {
                "id": case["id"],
                "category": case["category"],
                "generation_provider": case_provider,
                "generation_model": case_model_name,
                "source_answerable": case["source_answerable"],
                "candidate_chunks": len(candidates),
                "variants": {},
            }
            for variant, selected_chunks in variant_chunks.items():
                contexts = [chunk.text for chunk in selected_chunks]
                generation_error = None
                previous = previous_answers.get(case["id"], {}).get(variant)
                if previous and previous.get("answer"):
                    answer = previous["answer"]
                else:
                    for gen_attempt in range(3):
                        try:
                            answer_obj = pipeline._response_impl(
                                "\n\n".join(contexts), case_model, case["question"], GenericResponse
                            )
                            answer = answer_obj.txt
                            generation_error = None
                            break
                        except Exception as exc:
                            answer = ""
                            generation_error = type(exc).__name__
                            err_text = f"{exc} {getattr(exc, '__cause__', '')}".casefold()
                            if (
                                ("429" in err_text or "rate_limit" in err_text or "ratelimit" in err_text)
                                and gen_attempt < 2
                            ):
                                time.sleep(25 * (gen_attempt + 1))
                            else:
                                break
                coverage = answer_content_coverage(answer, case["answer_should_contain"]) if not generation_error else None
                retrieval_metrics_for_case = retrieval_metrics(
                    contexts, case["evidence_terms"], k=8,
                    relevant_chunk_terms=case.get("relevant_chunk_terms", []),
                )
                if not generation_error and retrieval_metrics_for_case["recall_at_k"] is not None:
                    metric_rows[variant].append((retrieval_metrics_for_case, coverage))
                variant_result = {
                    "counted_in_benchmark": generation_error is None,
                    "answer": answer,
                    "answer_content_coverage": coverage,
                    "retrieval": retrieval_metrics_for_case,
                    "retrieved_documents": list(dict.fromkeys(chunk.file_name for chunk in selected_chunks)),
                }
                if generation_error:
                    variant_result["generation_error"] = generation_error
                case_result["variants"][variant] = variant_result
                if case["source_answerable"] and not generation_error:
                    ragas_rows[variant].append({
                        "id": case["id"],
                        "user_input": case["question"],
                        "response": answer,
                        "retrieved_contexts": contexts[:2],
                        "reference": case["reference"],
                    })
            case_result["counted_in_benchmark"] = all(
                result["counted_in_benchmark"] for result in case_result["variants"].values()
            )
            case_results.append(case_result)
            print(f"Evaluated comparison {case_index}/{len(cases)}: {case['id']}", flush=True)

        if pipeline.database is not None:
            pipeline.database._VectorDB__ch_client.close()
        pipeline.database = None
        del pipeline
        gc.collect()

    variant_summaries = {}
    ragas_errors = {}
    for variant in ("without_reranker", "with_reranker"):
        sample = _select_ragas_cases(ragas_rows[variant])
        try:
            scores, per_case = _ragas_score(sample)
        except Exception as exc:
            scores, per_case = {"faithfulness": None, "context_recall": None}, []
            ragas_errors[variant] = type(exc).__name__
        ragas_by_id = {item["id"]: item for item in per_case}
        for case_result in case_results:
            case_result["variants"][variant]["ragas"] = {
                key: value for key, value in ragas_by_id.get(case_result["id"], {}).items() if key != "id"
            }
        valid_rows = metric_rows[variant]
        valid_cases = [case_result["variants"][variant] for case_result in case_results
                       if case_result["variants"][variant]["counted_in_benchmark"]]
        variant_summaries[variant] = {
            "successful_cases": len(valid_cases),
            "failed_cases": len(cases) - len(valid_cases),
            "ragas_answerable_cases": len(ragas_rows[variant]),
            "ragas_scored_cases": len(sample),
            "ragas_case_ids": [row["id"] for row in sample],
            "recall_at_5": sum(row[0]["recall_at_k"] for row in valid_rows) / len(valid_rows) if valid_rows else None,
            "precision_at_5": sum(row[0]["precision_at_k"] for row in valid_rows) / len(valid_rows) if valid_rows else None,
            "mrr": sum(row[0]["mrr"] for row in valid_rows) / len(valid_rows) if valid_rows else None,
            "faithfulness": scores["faithfulness"],
            "context_recall": scores["context_recall"],
            "answer_content_coverage": (
                sum(row[1] for row in valid_rows if row[1] is not None)
                / sum(row[1] is not None for row in valid_rows)
                if any(row[1] is not None for row in valid_rows) else None
            ),
        }
    summary = {
        "total_cases": len(cases),
        "generation_provider": provider,
        "generation_model": os.getenv("RAG_EVAL_MODEL", "openai/gpt-oss-120b"),
        "generation_model_pool": [
            {"provider": provider_name, "model": model_name}
            for provider_name, model_name in model_pool
        ],
        "retrieved_candidate_chunks": 20,
        "context_chunks": 8,
        "comparison": variant_summaries,
    }
    if ragas_errors:
        summary["ragas_errors"] = ragas_errors
    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "document_dir": str(DOCUMENT_DIR),
        "method_note": "Cases with generation failures are recorded but excluded from all aggregate benchmark metrics. Retrieval relevance uses labeled evidence terms and multi-term relevance groups. Ragas faithfulness and context recall use the two highest-ranked retrieved chunks for sampled answerable cases; unsupported-source cases are included only when generation succeeds.",
        "summary": summary,
        "cases": case_results,
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "results.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    plot_paths = _plot(output)
    print(json.dumps({"summary": summary, "graphs": [str(path) for path in plot_paths], "results": str(RESULTS_DIR / 'results.json')}, indent=2))
    return output


if __name__ == "__main__":
    run_evaluation()
