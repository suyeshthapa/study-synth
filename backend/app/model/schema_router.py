from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_cohere import ChatCohere
from langchain_openrouter import ChatOpenRouter
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI
from langchain_nvidia_ai_endpoints import ChatNVIDIA
from pydantic import BaseModel
from ..schema import SchemaRouter, GeneratedNotes, FlashcardDeck, GenericResponse, Assessment, MultiStepResponse
from .generate_and_throw_if_malformed import generate_and_throw_if_malformed
from dotenv import load_dotenv
from pathlib import Path
import os

TASK_ROUTER = {
    "GeneratedNotes": GeneratedNotes,
    "FlashcardDeck": FlashcardDeck,
    "Generic_Response": GenericResponse,
    "Assessment": Assessment,
    "MultiStepResponse": MultiStepResponse,
}

ENV_PATH  = Path(__file__).resolve().parents[2]



class TaskRouter:

    def __init__(self, provider: str = "google-genai", model: str | None = None, **kwargs):
        load_dotenv(ENV_PATH / "api_key.env")
        kwargs.setdefault("temperature", 0)

        if provider == "google-groq":
            selected_model = model or "openai/gpt-oss-20b"
            self.router = ChatGroq(model=selected_model, **kwargs)
            self.router = self.router.with_structured_output(
                schema=SchemaRouter, method="json_schema", strict=True
            )
        elif provider == "google-genai":
            selected_model = model or "gemini-3.1-flash-lite"
            api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
            if api_key:
                kwargs.setdefault("google_api_key", api_key)
            self.router = ChatGoogleGenerativeAI(
                model=selected_model, **kwargs
            ).with_structured_output(SchemaRouter)
        elif provider == "cohere":
            selected_model = model or os.getenv("COHERE_MODEL", "command-a-plus-05-2026")
            kwargs.setdefault("cohere_api_key", os.getenv("COHERE_API_KEY"))
            self.router = ChatCohere(model=selected_model, **kwargs).with_structured_output(SchemaRouter)
        elif provider == "openrouter":
            selected_model = model or os.getenv("OPENROUTER_MODEL", "")
            kwargs.setdefault("api_key", os.getenv("OPENROUTER_API_KEY") or os.getenv("OPEN_ROUTER_API_KEY"))
            # Routing only needs a short schema response. Avoid provider defaults
            # that reserve tens of thousands of tokens and reject low-credit calls.
            kwargs.setdefault("max_tokens", 256)
            if os.getenv("MODEL_PROBE_TIMEOUT"):
                kwargs.setdefault("timeout", float(os.getenv("MODEL_PROBE_TIMEOUT", "30")))
            self.router = ChatOpenRouter(model=selected_model, **kwargs).with_structured_output(
                schema=SchemaRouter, method="json_schema"
            )
        elif provider == "nvidia":
            selected_model = model or os.getenv("NVIDIA_MODEL", "")
            kwargs.setdefault("max_tokens", 256)
            self.router = ChatNVIDIA(model=selected_model, **kwargs).with_structured_output(
                schema=SchemaRouter, method="function_calling"
            )
        elif provider == "modelscope":
            selected_model = model or os.getenv("MODEL_SCOPE_MODEL", "")
            kwargs.setdefault("api_key", os.getenv("MODEL_SCOPE_API_KEY"))
            kwargs.setdefault("max_tokens", 256)
            kwargs.setdefault(
                "base_url",
                os.getenv("MODEL_SCOPE_BASE_URL", "https://api-inference.modelscope.cn/v1"),
            )
            self.router = ChatOpenAI(model=selected_model, **kwargs).with_structured_output(
                schema=SchemaRouter, method="json_schema"
            )
        elif provider == "ollama":
            selected_model = model or os.getenv("OLLAMA_MODEL", "qwen3:4b")
            kwargs.setdefault(
                "base_url",
                os.getenv("OLLAMA_BASE_URL", os.getenv("OLLAMA_HOST", "http://localhost:11434")),
            )
            kwargs.setdefault("reasoning", False)
            kwargs.setdefault("sync_client_kwargs", {"timeout": 45})
            self.router = ChatOllama(model=selected_model, **kwargs).with_structured_output(
                schema=SchemaRouter, method="json_schema"
            )
        else:
            raise ValueError(f"TaskRouter does not support provider {provider!r}")
    def classify_and_rewrite_query(self, prompt: str):
        system_message = """
            You are a task classification assistant for an educational
            content generation application.

            Your job is to identify which output schema best matches
            the user's requested task.

            All five listed schemas are supported by the downstream model
            generation pipeline. Never claim that only Generic_Response is
            supported. Select the schema from the user's requested deliverable:
            GeneratedNotes for structured notes, FlashcardDeck for flashcards,
            Assessment for a quiz or test, Generic_Response for an answer or
            explanation, and MultiStepResponse for two or more distinct
            explicitly requested deliverable types.

            Classification examples:
            - "Write study notes about photosynthesis" -> GeneratedNotes
            - "Make flashcards about cell division" -> FlashcardDeck
            - "Create a quiz about ecosystems" -> Assessment
            - "What is photosynthesis?" -> Generic_Response
            - "Explain photosynthesis and make flashcards" -> MultiStepResponse
            - "Create notes and a quiz about cellular respiration" -> MultiStepResponse

            Classification rules:
            1. Choose the schema that most closely matches the user's
               primary intent.
            3. Use GeneratedNotes for requests to create structured study notes.
            4. Use FlashcardDeck for requests to create flashcards.
            5. Use Assessment for quizzes, tests, practice exams, question banks,
               or requests to be evaluated on a topic.
            6. Use Generic_Response for questions, explanations, and summaries
               that do not request notes, flashcards, or an assessment.
            7. Use MultiStepResponse only when the user explicitly requests at
               least TWO distinct deliverable types from this list: an explanation,
               structured notes, flashcards, and a quiz or test. Examples include
               "explain photosynthesis and make flashcards" or "create notes and
               a quiz about cellular respiration".
               This rule takes priority whenever two or more deliverable types
               are explicitly requested, even when one is the primary intent.
               Repeated deliverables do not by themselves make a multi-step
               request: also require at least two distinct types, or a requested
               per-topic bundle that explicitly contains multiple types.
            8. Treat an ordinary question's implied answer as part of the question,
               not as an extra explicitly requested explanation. For example,
               "What is mitosis? Make notes" requests notes only; "Explain mitosis
               and make notes" explicitly requests both an explanation and notes.
            9. Vague requests such as "teach me", "help me learn", "study this",
               "give me an overview", or "give me everything" do not by themselves
               request multiple deliverable types. Choose the single closest schema.
            10. When MultiStepResponse is selected, populate only the components
                explicitly requested. Leave unrequested notes, flashcards, and
                quiz fields null. Leave generic_response empty unless a separate
                explanation was explicitly requested.
            11. Recognize combinations expressed in one prompt, including "make
                notes and flashcards", "create flashcards plus notes", "give me
                notes along with a quiz", and "explain the topic, then make notes
                and flashcards". Never collapse these into a single schema.
            12. For requests covering multiple topics, preserve their order and
                include each explicitly requested deliverable in the corresponding
                top-level MultiStepResponse field. Keep topic names clear in titles
                and content; do not invent another response schema.


            CRUCIAL PROMPT REWRITE RULES PREFACE (READ AND FOLLOW THIS EXTENSIVELY)
            **You will take a user's query and
            turns it into a short statement or paragraph so that it can
            be used in a semantic similarity search on a vector database
            to return the most similar chunks of content based on the
            rewritten query. Please make no comments, just return the
            rewritten query..**



            Prompt Rewrite rules:
            1. Clarify User intent while preserving the prompt's meaning
            2. Strip the text of unecessary expletives that detract from the prompt's purpose
            3. Strip the text of unecessary spacing, and correct grammatical errors.
            4. Preserve requested counts, difficulty, question types, topic coverage,
               programming languages, and output-format requirements.

"""
        user_dict = {
            "role": "user",
            "content": f"TASK:\n{prompt}\n\n",
        }
        messages = [
            {"role": "system", "content": system_message},
            user_dict,
        ]
        output: BaseModel = generate_and_throw_if_malformed(
            messages,
            self.router,
            int(os.getenv("MODEL_PROBE_ATTEMPTS", "3")),
            SchemaRouter,
        )

        return TASK_ROUTER[output.schema_type], output.rewritten_prompt


def main(prompt: str = "Create flashcards about photosynthesis."):

    load_dotenv(ENV_PATH / "api_key.env")

    api_key = os.getenv("GOOGLE_API_KEY")

    print("GOOGLE_API_KEY loaded:", bool(api_key))

    selected_schema, _ = TaskRouter().classify_and_rewrite_query(prompt)

    print(f"Selected schema: {selected_schema.__name__}")

    return selected_schema


