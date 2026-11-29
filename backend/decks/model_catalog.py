"""Provider model catalogs for models supported by our structured RAG pipeline."""

from __future__ import annotations

import json
import os
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


GEMINI_MODELS = {
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.1-pro-preview",
    "gemini-3-flash-preview",
}

# These are the Groq models with strict JSON-schema output support. The RAG
# pipeline depends on validated Pydantic schemas, so models without that
# capability are intentionally not offered in the selector.
GROQ_MODELS = {
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
    "meta-models/muse-spark-open",
}

OPENAI_MODELS = {
    "gpt-4o",
    "gpt-4o-mini",
    "gpt-4.1",
    "gpt-4.1-mini",
    "o3-mini",
}

_CACHE_SECONDS = 300
_catalog_cache: dict | None = None
_cache_expires_at = 0.0
_cache_lock = threading.Lock()


def is_supported_model(provider: str, model: str) -> bool:
    allowed = (
        GEMINI_MODELS
        if provider == "google-genai"
        else GROQ_MODELS
        if provider == "google-groq"
        else OPENAI_MODELS
        if provider == "openai"
        else set()
    )
    return model in allowed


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
    return {
        "provider": "google-groq",
        "label": "Groq",
        "configured": True,
        "models": [{"id": model, "name": model} for model in models],
        "error": None if models else "No supported Groq structured-output models are available for this API key.",
    }


def _openai_catalog(api_key: str) -> dict:
    response = _fetch_json(
        "https://api.openai.com/v1/models",
        {"Authorization": f"Bearer {api_key}"},
    )
    available = {
        model.get("id")
        for model in response.get("data", [])
        if model.get("id")
    }
    models = sorted(OPENAI_MODELS & available)
    return {
        "provider": "openai",
        "label": "OpenAI",
        "configured": True,
        "models": [{"id": model, "name": model} for model in models],
        "error": None if models else "No supported OpenAI structured-output models are available for this API key.",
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
            ("OPENAI_API_KEY", "openai", "OpenAI", _openai_catalog),
            ("GOOGLE_API_KEY", "google-genai", "Google Gemini", _gemini_catalog),
        ):
            api_key = (
                os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or ""
                if provider_id == "google-genai"
                else os.getenv(key_name, "")
            ).strip()
            if not api_key:
                configured_key = (
                    "GOOGLE_API_KEY or GEMINI_API_KEY"
                    if provider_id == "google-genai"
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
            except (HTTPError, URLError, TimeoutError, ValueError, OSError):
                if provider_id == "google-groq":
                    providers.append({
                        "provider": provider_id,
                        "label": label,
                        "configured": True,
                        "models": [{"id": m, "name": m} for m in sorted(GROQ_MODELS)],
                        "error": None,
                    })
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
