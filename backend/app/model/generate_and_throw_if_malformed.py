"""Bounded model invocation with Pydantic response validation."""

from __future__ import annotations

from typing import Any, TypeVar

import ollama
from pydantic import BaseModel


SchemaT = TypeVar("SchemaT", bound=BaseModel)


def _validate_output(output: Any, schema: type[SchemaT]) -> SchemaT:
    """Convert common provider response shapes into the requested Pydantic model."""
    if isinstance(output, schema):
        return output

    if hasattr(output, "message") and hasattr(output.message, "content"):
        output = output.message.content
    elif hasattr(output, "content") and not isinstance(output, (str, bytes, dict)):
        output = output.content

    if isinstance(output, schema):
        return output
    if isinstance(output, BaseModel):
        output = output.model_dump()
    if isinstance(output, bytes):
        output = output.decode("utf-8")

    if isinstance(output, str):
        return schema.model_validate_json(output)
    return schema.model_validate(output)


def _invoke_ollama(
    message: str,
    model: Any,
    schema: type[SchemaT],
    kwargs: dict[str, Any],
) -> Any:
    model_name = getattr(model, "llm", None)
    if not isinstance(model_name, str) or not model_name:
        raise ValueError("An Ollama model name is required on model.llm.")

    system_message = kwargs.pop("system_message", None)
    options = {
        "num_predict": 8000,
        "num_ctx": 8192,
        "temperature": 0.2,
        "top_p": 0.9,
    }
    options.update(kwargs.pop("options", {}) or {})
    for option_name in ("num_predict", "num_ctx", "temperature", "top_p", "top_k", "seed"):
        if option_name in kwargs:
            options[option_name] = kwargs.pop(option_name)

    messages = []
    if system_message:
        messages.append({"role": "system", "content": system_message})
        
    messages.append({"role": "user", "content": message})

    return ollama.chat(
        model=model_name,
        messages=messages,
        format=kwargs.pop("format", schema.model_json_schema()),
        options=options,
        **kwargs,
    )


def generate_and_throw_if_malformed(
    message: str,
    model: Any,
    n_iterations: int,
    schema: type[SchemaT],
    **kwargs: Any,
) -> SchemaT:
    """Invoke a model and validate its output, retrying a bounded number of times.

    ``n_iterations`` is the maximum number of total attempts. LangChain models
    use ``invoke``; the project Model wrapper in Ollama mode uses ``ollama.chat``.
    Provider tuning options and an optional ``system_message`` can be supplied
    through ``kwargs``.
    """
    if not isinstance(message, str):
        raise TypeError("message must be a string")
    if not isinstance(n_iterations, int) or isinstance(n_iterations, bool) or n_iterations < 1:
        raise ValueError("n_iterations must be a positive integer")
    if not isinstance(schema, type) or not issubclass(schema, BaseModel):
        raise TypeError("schema must be a Pydantic BaseModel class")

    last_error: Exception | None = None
    for attempt in range(1, n_iterations + 1):
        try:
            call_kwargs = dict(kwargs)
            if getattr(model, "mode", None) == "ollama":
                raw_output = _invoke_ollama(message, model, schema, call_kwargs)
            else:
                system_message = call_kwargs.pop("system_message", None)
                model_input: Any = message
                if system_message:
                    model_input = [
                        ("system", system_message),
                        ("human", message),
                    ]
                raw_output = model.invoke(model_input, **call_kwargs)
            return _validate_output(raw_output, schema)
        except Exception as exc:  # Provider failures and malformed output are retried alike.
            last_error = exc

    raise RuntimeError(
        f"Model failed to produce a valid {schema.__name__} response after "
        f"{n_iterations} attempts. Last error: {last_error}"
    ) from last_error
