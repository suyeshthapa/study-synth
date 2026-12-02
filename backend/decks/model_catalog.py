"""Provider model catalogs for models supported by our structured RAG pipeline."""

from __future__ import annotations

import json
import os
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from pathlib import Path
from dotenv import load_dotenv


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
MISTRAL_MODELS = {"mistral-large-latest", "mistral-small-latest", "ministral-8b-latest"}
OPENROUTER_MODELS: set[str] = {"deepseek/deepseek-r1:free", "qwen/qwen3-235b-a22b:free"}

_CACHE_SECONDS = 300
_catalog_cache: dict | None = None
_cache_expires_at = 0.0
_cache_lock = threading.Lock()


def is_supported_model(provider: str, model: str) -> bool:
    if provider == "google-genai":
        return model in GEMINI_MODELS
    if provider == "google-groq":
        return model in GROQ_MODELS
    if provider == "cohere":
        return model in COHERE_MODELS
    if provider == "mistral":
        return model in MISTRAL_MODELS
    if provider == "openrouter":
        return model in OPENROUTER_MODELS
    return False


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


def _mistral_catalog(api_key: str) -> dict:
    response = _fetch_json(
        "https://api.mistral.ai/v1/models",
        {"Authorization": f"Bearer {api_key}"},
    )
    available = {
        item.get("id") for item in response.get("data", [])
        if item.get("capabilities", {}).get("completion_chat") and not item.get("archived", False)
    }
    MISTRAL_MODELS.update(available)
    models = sorted(available)
    preferred = os.getenv("MISTRAL_MODEL", "mistral-large-latest").strip()
    if preferred in models:
        models.remove(preferred)
        models.insert(0, preferred)
    return {
        "provider": "mistral", "label": "Mistral", "configured": True,
        "models": [{"id": model, "name": model} for model in models],
        "error": None if models else "No chat models are available for this Mistral API key.",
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
    preferred = os.getenv("OPENROUTER_MODEL", "").strip()
    models.sort(key=lambda item: (item["id"] != preferred, item.get("name", item["id"])))
    return {
        "provider": "openrouter", "label": "OpenRouter", "configured": True,
        "models": [{"id": item["id"], "name": item.get("name", item["id"])} for item in models],
        "error": None if models else "No OpenRouter models with structured-output support are available.",
    }


def get_model_catalog(*, force_refresh: bool = False) -> dict:
    """Return live, credential-scoped models without exposing provider keys."""
    global _catalog_cache, _cache_expires_at

    with _cache_lock:
        now = time.monotonic()
        if not force_refresh and _catalog_cache is not None and now < _cache_expires_at:
            return _catalog_cache

        providers = []
        for key_name, provider_id, label, loader in (
            ("GROQ_API_KEY", "google-groq", "Groq", _groq_catalog),
            ("GOOGLE_API_KEY", "google-genai", "Google Gemini", _gemini_catalog),
            ("COHERE_API_KEY", "cohere", "Cohere", _cohere_catalog),
            ("MISTRAL_API_KEY", "mistral", "Mistral", _mistral_catalog),
            ("OPENROUTER_API_KEY", "openrouter", "OpenRouter", _openrouter_catalog),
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
                elif provider_id == "cohere":
                    providers.append({"provider": "cohere", "label": label, "configured": True,
                        "models": [{"id": model, "name": model} for model in sorted(COHERE_MODELS)],
                        "error": "The live Cohere model list could not be loaded; showing supported Command A models."})
                elif provider_id == "mistral":
                    providers.append({"provider": "mistral", "label": label, "configured": True,
                        "models": [{"id": model, "name": model} for model in sorted(MISTRAL_MODELS)],
                        "error": "The live Mistral model list could not be loaded; showing supported chat models."})
                else:
                    providers.append({
                        "provider": provider_id,
                        "label": label,
                        "configured": True,
                        "models": [],
                        "error": "The provider model list could not be loaded. Check the API key and backend network connection.",
                    })

        _catalog_cache = {"providers": providers}
        _cache_expires_at = time.monotonic() + _CACHE_SECONDS
        return _catalog_cache
