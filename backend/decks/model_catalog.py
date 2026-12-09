"""Provider model catalogs for models supported by our structured RAG pipeline."""

from __future__ import annotations

import json
import os
import threading
import time
import ollama
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from pathlib import Path
from dotenv import load_dotenv
from .ollama_benchmark_models import OLLAMA_BENCHMARK_MODELS


load_dotenv(Path(__file__).resolve().parents[1] / "api_key.env")


GEMINI_MODELS = {
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
}
# These are the Groq models with strict JSON-schema output support. The RAG
# pipeline depends on validated Pydantic schemas, so models without that
# capability are intentionally not offered in the selector.
GROQ_MODELS = {
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
}
COHERE_MODELS = {"command-a-03-2025", "command-a-plus-05-2026"}
OPENROUTER_MODELS: set[str] = {"deepseek/deepseek-r1", "qwen/qwen3-235b-a22b"}
OPENROUTER_AUTO_MODELS = {"openrouter/auto", "openrouter/auto-code"}
NVIDIA_MODELS = {
    "google/gemma-3-4b-it",
    "google/gemma-3-12b-it",
    "minimaxai/minimax-m3.1-flash",
    "moonshotai/kimi-k3.1-pro",
    "nvidia/nemotron-3.5-lightning-30b-a3b",
    "z-ai/glm-5.3-flash",
}
MODELSCOPE_MODELS = {
    "deepseek-ai/DeepSeek-V4.1-Flash",
    "MiniMax/MiniMax-M3",
    "Qwen/Qwen3.5-27B",
    "Qwen/Qwen3.8-Flash-Next",
    "ZhipuAI/GLM-5.2",
}
OLLAMA_MODELS: set[str] = {item["name"] for item in OLLAMA_BENCHMARK_MODELS}

_CACHE_SECONDS = 300
_catalog_cache: dict | None = None
_cache_expires_at = 0.0
_cache_lock = threading.Lock()


def is_supported_model(provider: str, model: str) -> bool:
    compatibility = _compatibility_models()
    if compatibility is not None and provider in compatibility:
        return model in compatibility[provider]
    if provider == "google-genai":
        return model in GEMINI_MODELS
    if provider == "google-groq":
        return model in GROQ_MODELS
    if provider == "cohere":
        return model in COHERE_MODELS
    if provider == "openrouter":
        return model in OPENROUTER_MODELS or model in OPENROUTER_AUTO_MODELS
    if provider == "nvidia":
        return model in NVIDIA_MODELS
    if provider == "modelscope":
        return model in MODELSCOPE_MODELS
    if provider == "ollama":
        try:
            return model in OLLAMA_MODELS and model in _ollama_model_ids()
        except Exception:
            return model in OLLAMA_MODELS
    return False


def _compatibility_models() -> dict[str, set[str]] | None:
    """Use the latest live probe as an allowlist once a report exists."""
    results_dir = Path(__file__).resolve().parents[1] / "results"
    report = results_dir / "model_compatibility.json"
    ollama_report = results_dir / "ollama_compatibility.json"
    if not report.is_file() and not ollama_report.is_file():
        return None
    try:
        compatible: dict[str, set[str]] = {}
        if report.is_file():
            payload = json.loads(report.read_text(encoding="utf-8"))
            for row in payload.get("results", []):
                compatible.setdefault(row["provider"], set())
                if (
                    row.get("ordinary_generation")
                    and row.get("structured_output")
                    and row.get("expected_response_match", True)
                    and row.get("schema_type", "GenericResponse") == "GenericResponse"
                ):
                    compatible.setdefault(row["provider"], set()).add(row["model"])
        if ollama_report.is_file() and "ollama" not in compatible:
            payload = json.loads(ollama_report.read_text(encoding="utf-8"))
            compatible["ollama"] = {
                row["model"] for row in payload.get("models", [])
                if row.get("ordinary_generation") and row.get("structured_output")
            }
        return compatible
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _fetch_json(url: str, headers: dict[str, str]) -> dict:
    request = Request(url, headers=headers, method="GET")
    with urlopen(request, timeout=8) as response:
        return json.loads(response.read().decode("utf-8"))


def _gemini_catalog(api_key: str) -> dict:
    response = _fetch_json(
        "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000",
        {"x-goog-api-key": api_key},
    )
    available = {
        model.get("name", "").removeprefix("models/")
        for model in response.get("models", [])
        if "generateContent" in model.get("supportedGenerationMethods", [])
    }
    models = sorted(GEMINI_MODELS & available)
    return {
        "provider": "google-genai",
        "label": "Google Gemini",
        "configured": True,
        "models": [{"id": model, "name": model.replace("-", " ").title()} for model in models],
        "error": None if models else "No supported Gemini text models are available for this API key.",
    }


def _groq_catalog(api_key: str) -> dict:
    response = _fetch_json(
        "https://api.groq.com/openai/v1/models",
        {"Authorization": f"Bearer {api_key}"},
    )
    available = {
        model.get("id")
        for model in response.get("data", [])
        if model.get("active", True)
    }
    models = sorted(GROQ_MODELS & available)
    configured_model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
    if configured_model in models:
        models.remove(configured_model)
        models.insert(0, configured_model)
    if not models:
        return _groq_fallback_catalog(
            "The live Groq catalog returned no supported models."
        )
    return {
        "provider": "google-groq",
        "label": "Groq",
        "configured": True,
        "models": [{"id": model, "name": model} for model in models],
        "error": None if models else "No supported Groq structured-output models are available for this API key.",
    }


def _groq_fallback_catalog(error: str) -> dict:
    """Keep the configured Groq choice first and expose supported alternatives."""
    configured_model = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
    fallback_model = (
        configured_model
        if configured_model in GROQ_MODELS
        else "openai/gpt-oss-120b"
    )
    fallback_models = [fallback_model, *sorted(GROQ_MODELS - {fallback_model})]
    return {
        "provider": "google-groq",
        "label": "Groq",
        "configured": True,
        "models": [{"id": model, "name": model} for model in fallback_models],
        "error": error,
    }


def _cohere_catalog(api_key: str) -> dict:
    response = _fetch_json(
        "https://api.cohere.com/v1/models?endpoint=chat&page_size=1000",
        {"Authorization": f"Bearer {api_key}"},
    )
    available = {
        item.get("name") for item in response.get("models", [])
        if item.get("endpoints") is None or "chat" in item.get("endpoints", [])
    }
    models = sorted(COHERE_MODELS & available)
    preferred = os.getenv("COHERE_MODEL", "command-a-plus-05-2026").strip()
    if preferred in models:
        models.remove(preferred)
        models.insert(0, preferred)
    return {
        "provider": "cohere", "label": "Cohere", "configured": True,
        "models": [{"id": model, "name": model} for model in models],
        "error": None if models else "No supported Cohere structured-output models are available for this API key.",
    }


def _nvidia_catalog(api_key: str) -> dict:
    response = _fetch_json(
        "https://integrate.api.nvidia.com/v1/models",
        {"Authorization": f"Bearer {api_key}"},
    )
    available = {item.get("id") for item in response.get("data", [])}
    models = sorted(NVIDIA_MODELS & available)
    preferred = os.getenv("NVIDIA_MODEL", "").strip()
    if preferred in models:
        models.remove(preferred)
        models.insert(0, preferred)
    return {
        "provider": "nvidia", "label": "NVIDIA NIM", "configured": True,
        "models": [{"id": model, "name": model} for model in models],
        "error": None if models else "No configured NVIDIA chat models are available for this API key.",
    }


def _modelscope_catalog(api_key: str) -> dict:
    base_url = os.getenv("MODEL_SCOPE_BASE_URL", "https://api-inference.modelscope.cn/v1").rstrip("/")
    response = _fetch_json(f"{base_url}/models", {"Authorization": f"Bearer {api_key}"})
    available = {item.get("id") for item in response.get("data", [])}
    models = sorted(MODELSCOPE_MODELS & available)
    preferred = os.getenv("MODEL_SCOPE_MODEL", "").strip()
    if preferred in models:
        models.remove(preferred)
        models.insert(0, preferred)
    return {
        "provider": "modelscope", "label": "ModelScope", "configured": True,
        "models": [{"id": model, "name": model} for model in models],
        "error": None if models else "No configured ModelScope chat models are available for this API key.",
    }


def _openrouter_catalog(api_key: str) -> dict:
    response = _fetch_json(
        "https://openrouter.ai/api/v1/models",
        {"Authorization": f"Bearer {api_key}"},
    )
    models = [
        item for item in response.get("data", [])
        if "structured_outputs" in item.get("supported_parameters", [])
    ]
    OPENROUTER_MODELS.clear()
    OPENROUTER_MODELS.update(item["id"] for item in models)
    for model in OPENROUTER_AUTO_MODELS:
        if model not in OPENROUTER_MODELS:
            models.append({"id": model, "name": model})
            OPENROUTER_MODELS.add(model)
    preferred = os.getenv("OPENROUTER_MODEL", "").strip()
    models.sort(key=lambda item: (item["id"] != preferred, item.get("name", item["id"])))
    return {
        "provider": "openrouter", "label": "OpenRouter", "configured": True,
        "models": [{"id": item["id"], "name": item.get("name", item["id"])} for item in models],
        "error": None if models else "No OpenRouter models with structured-output support are available.",
    }


def _ollama_model_ids() -> set[str]:
    client = ollama.Client(
        host=os.getenv("OLLAMA_BASE_URL", os.getenv("OLLAMA_HOST", "http://localhost:11434"))
    )
    return {
        item.model or item.name
        for item in client.list().models
        if item.model or item.name
    }


def _ollama_catalog() -> dict:
    try:
        models = sorted(_ollama_model_ids() & OLLAMA_MODELS)
        return {
            "provider": "ollama", "label": "Ollama (local)", "configured": True,
            "models": [{"id": model, "name": model} for model in models],
            "error": None if models else "No local Ollama models are installed.",
        }
    except Exception:
        return {
            "provider": "ollama", "label": "Ollama (local)", "configured": True,
            "models": [{"id": model, "name": model} for model in sorted(OLLAMA_MODELS)],
            "error": "Ollama is not responding. Start Ollama and install a model to use local generation.",
        }


def get_model_catalog(*, force_refresh: bool = False, include_unverified: bool = False) -> dict:
    """Return live, credential-scoped models without exposing provider keys."""
    global _catalog_cache, _cache_expires_at

    with _cache_lock:
        now = time.monotonic()
        if not force_refresh and not include_unverified and _catalog_cache is not None and now < _cache_expires_at:
            return _catalog_cache

        providers = []
        for key_name, provider_id, label, loader in (
            ("GROQ_API_KEY", "google-groq", "Groq", _groq_catalog),
            ("GOOGLE_API_KEY", "google-genai", "Google Gemini", _gemini_catalog),
            ("COHERE_API_KEY", "cohere", "Cohere", _cohere_catalog),
            ("OPENROUTER_API_KEY", "openrouter", "OpenRouter", _openrouter_catalog),
            ("NVIDIA_API_KEY", "nvidia", "NVIDIA NIM", _nvidia_catalog),
            ("MODEL_SCOPE_API_KEY", "modelscope", "ModelScope", _modelscope_catalog),
        ):
            api_key = (
                os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or ""
                if provider_id == "google-genai"
                else (os.getenv("OPENROUTER_API_KEY") or os.getenv("OPEN_ROUTER_API_KEY", ""))
                if provider_id == "openrouter"
                else os.getenv(key_name, "")
            ).strip()
            if not api_key:
                configured_key = (
                    "GOOGLE_API_KEY or GEMINI_API_KEY" if provider_id == "google-genai"
                    else "OPENROUTER_API_KEY or OPEN_ROUTER_API_KEY" if provider_id == "openrouter"
                    else key_name
                )
                providers.append({
                    "provider": provider_id,
                    "label": label,
                    "configured": False,
                    "models": [],
                    "error": f"{configured_key} is not configured on the backend.",
                })
                continue

            try:
                providers.append(loader(api_key))
            except Exception:
                if provider_id == "google-groq":
                    providers.append(_groq_fallback_catalog(
                        "The live Groq model list could not be loaded; showing the configured supported Groq model."
                    ))
                elif provider_id == "google-genai":
                    providers.append({"provider": provider_id, "label": label, "configured": True,
                        "models": [{"id": model, "name": model} for model in sorted(GEMINI_MODELS)],
                        "error": "The live Gemini model list could not be loaded; probing configured text models."})
                elif provider_id == "cohere":
                    providers.append({"provider": "cohere", "label": label, "configured": True,
                        "models": [{"id": model, "name": model} for model in sorted(COHERE_MODELS)],
                        "error": "The live Cohere model list could not be loaded; showing supported Command A models."})
                elif provider_id == "openrouter":
                    providers.append({"provider": provider_id, "label": label, "configured": True,
                        "models": [{"id": model, "name": model} for model in sorted(OPENROUTER_MODELS | OPENROUTER_AUTO_MODELS)],
                        "error": "The live OpenRouter model list could not be loaded; probing configured structured-output models."})
                elif provider_id == "nvidia":
                    providers.append({"provider": provider_id, "label": label, "configured": True,
                        "models": [{"id": model, "name": model} for model in sorted(NVIDIA_MODELS)],
                        "error": "The live NVIDIA model list could not be loaded; showing configured NVIDIA chat models."})
                elif provider_id == "modelscope":
                    providers.append({"provider": provider_id, "label": label, "configured": True,
                        "models": [{"id": model, "name": model} for model in sorted(MODELSCOPE_MODELS)],
                        "error": "The live ModelScope model list could not be loaded; showing configured ModelScope chat models."})
                else:
                    providers.append({
                        "provider": provider_id,
                        "label": label,
                        "configured": True,
                        "models": [],
                        "error": "The provider model list could not be loaded. Check the API key and backend network connection.",
                    })

        providers.append(_ollama_catalog())

        compatible = _compatibility_models()
        if compatible is not None and not include_unverified:
            for provider in providers:
                provider_id = provider.get("provider")
                if provider_id not in compatible:
                    continue
                provider["models"] = [
                    item for item in provider.get("models", [])
                    if item.get("id") in compatible[provider_id]
                ]
                if not provider["models"]:
                    provider["error"] = "No models passed both live generation and structured-output checks."

        _catalog_cache = {"providers": providers}
        _cache_expires_at = time.monotonic() + _CACHE_SECONDS
        return _catalog_cache
