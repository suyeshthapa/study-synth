"""Compare direct Ollama embedding latency with cold and warm cached runs.

Run from the backend container with:
    python tests/benchmark_cached_embedder.py --count 10
"""

import argparse
import hashlib
import json
import sys
import tempfile
import time
import uuid
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.rag.Chunk import Chunk
from app.rag.Embedder import CachedEmbedder, Embedder
from langchain_classic.embeddings import CacheBackedEmbeddings
from langchain_classic.storage import LocalFileStore


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=10, help="number of unique texts to embed")
    parser.add_argument("--model", default=None, help="Ollama embedding model (defaults to RAG_EMBEDDING_MODEL)")
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be at least 1")

    model_name = args.model
    if model_name is None:
        import os

        model_name = os.getenv(
            "RAG_EMBEDDING_MODEL",
            "hf.co/CompendiumLabs/bge-base-en-v1.5-gguf:Q4_K_M",
        )

    run_id = uuid.uuid4().hex
    texts = [
        f"Benchmark {run_id}, sample {index}: explain a distinct concept in biology, physics, or history."
        for index in range(args.count)
    ]
    chunks = [
        Chunk(
            text=text,
            index=index,
            chunk_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            document_offset=(index, index + len(text)),
            document_metadata={"doc_id": f"benchmark-{run_id}"},
        )
        for index, text in enumerate(texts)
    ]

    embedder = Embedder(model_name)
    started = time.perf_counter()
    baseline = embedder.embed_documents(texts)
    baseline_seconds = time.perf_counter() - started

    import chromadb
    import importlib

    embedder_module = importlib.import_module("app.rag.Embedder")
    persistent_client = chromadb.PersistentClient
    with tempfile.TemporaryDirectory(prefix="embedding-cache-benchmark-") as temp_dir:
        chroma_path = str(Path(temp_dir) / "chroma")
        with patch.object(
            embedder_module.chromadb,
            "PersistentClient",
            side_effect=lambda *args, **kwargs: persistent_client(path=chroma_path),
        ):
            standard = CachedEmbedder(embedder, cache_mode="default")
            # Preserve CachedEmbedder.py as requested; its current implementation
            # reads `mode` although its constructor stores `cache_mode`.
            standard.mode = standard.cache_mode

            standard_times = {}
            standard_outputs = {}
            for run_name in ("cold", "warm"):
                started = time.perf_counter()
                standard_outputs[run_name] = standard.embed_documents(texts, chunks)
                standard_times[run_name] = time.perf_counter() - started

        langchain_cache = CacheBackedEmbeddings.from_bytes_store(
            underlying_embeddings=embedder,
            document_embedding_cache=LocalFileStore(str(Path(temp_dir) / "langchain")),
            namespace=hashlib.sha256(model_name.encode("utf-8")).hexdigest(),
            key_encoder="sha256",
        )
        langchain_times = {}
        langchain_outputs = {}
        for run_name in ("cold", "warm"):
            started = time.perf_counter()
            langchain_outputs[run_name] = langchain_cache.embed_documents(texts)
            langchain_times[run_name] = time.perf_counter() - started

    results = {
        "model": model_name,
        "items": args.count,
        "embedding_dimensions": len(baseline[0]),
        "baseline_seconds": round(baseline_seconds, 4),
        "standard_chroma": {
            "cold_seconds": round(standard_times["cold"], 4),
            "warm_seconds": round(standard_times["warm"], 4),
            "warm_speedup_vs_baseline": round(baseline_seconds / standard_times["warm"], 2) if standard_times["warm"] else None,
        },
        "langchain_cache_backed": {
            "cold_seconds": round(langchain_times["cold"], 4),
            "warm_seconds": round(langchain_times["warm"], 4),
            "warm_speedup_vs_baseline": round(baseline_seconds / langchain_times["warm"], 2) if langchain_times["warm"] else None,
        },
    }

    for label, output in (
        ("standard Chroma", standard_outputs["cold"]),
        ("LangChain", langchain_outputs["cold"]),
    ):
        vectors = [row["embedding"] for row in output] if output and isinstance(output[0], dict) else output
        if len(vectors) != len(baseline) or any(
            len(vector) != len(baseline_vector)
            for vector, baseline_vector in zip(vectors, baseline)
        ):
            raise RuntimeError(f"{label} result count or dimensions differ from baseline")

    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
