from pydantic import BaseModel


def generate_and_throw_if_malformed(message, model, n_iterations, schema, **kwargs):
    """Invoke a LangChain runnable and return its validated Pydantic response."""
    last_error = None
    for _ in range(n_iterations):
        try:
            output = model.invoke(message, **kwargs)
            if not isinstance(output, BaseModel):
                raise TypeError("LangChain runnable must return a Pydantic model")
            return schema.model_validate(output)
        except Exception as error:
            last_error = error
    raise ValueError(
        f"Model failed to return valid {schema.__name__} JSON after {n_iterations} attempts"
    ) from last_error
