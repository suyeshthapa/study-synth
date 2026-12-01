from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI
from pydantic import BaseModel
from ..schema import SchemaRouter, GeneratedNotes, FlashcardDeck, GenericResponse, Assessment, MultiStepResponse
from .generate_and_throw_if_malformed import generate_and_throw_if_malformed
from dotenv import load_dotenv
from pathlib import Path
import os
import re
import ollama

TASK_ROUTER = {
    "GeneratedNotes": GeneratedNotes,
    "FlashcardDeck": FlashcardDeck,
    "Generic_Response": GenericResponse,
    "Assessment": Assessment,
    "MultiStepResponse": MultiStepResponse,
}

DELIVERABLE_PATTERNS = {
    "notes": re.compile(r"\b(?:study\s+)?notes?\b|\bstudy\s+guides?\b", re.IGNORECASE),
    "flashcards": re.compile(r"\bflash\s*cards?\b", re.IGNORECASE),
    "quiz": re.compile(
        r"\bquiz(?:zes)?\b|\btests?\b|\bassessments?\b|"
        r"\bquestion\s+banks?\b|\bpractice\s+exams?\b",
        re.IGNORECASE,
    ),
    "explanation": re.compile(
        r"\bexplanations?\b|\bexplain\b|\bsummaries\b|\bsummary\b",
        re.IGNORECASE,
    ),
}
REQUEST_VERB = re.compile(
    r"\b(?:create|generate|make|write|prepare|build|produce|draft|develop|"
    r"give\s+me|provide|need|want|would\s+like)\b",
    re.IGNORECASE,
)
NEGATED_REQUEST = re.compile(
    r"\b(?:no|not|don['’]?t|do\s+not|without|skip|avoid|exclude)"
    r"(?:\s+\w+){0,3}\s*$",
    re.IGNORECASE,
)


def is_explicit_multistep_request(prompt: str) -> bool:
    """Recognize clear multi-deliverable prompts without relying on LLM choice."""
    if not isinstance(prompt, str) or not REQUEST_VERB.search(prompt):
        return False

    requested = set()
    for deliverable, pattern in DELIVERABLE_PATTERNS.items():
        for match in pattern.finditer(prompt):
            preceding_words = prompt[:match.start()].split()[-4:]
            preceding = " ".join(preceding_words)
            # "not only notes, but also flashcards" is affirmative.
            if re.search(r"\bnot\s+only\b", preceding, re.IGNORECASE):
                requested.add(deliverable)
            elif not NEGATED_REQUEST.search(preceding):
                requested.add(deliverable)
    return len(requested) >= 2


class _OllamaTaskRouter:
    """Adapter consumed by generate_and_throw_if_malformed for Ollama routing."""

    mode = "ollama"

    def __init__(self, model: str):
        self.llm = model

ENV_PATH  = Path(__file__).resolve().parents[2]



class TaskRouter:

    def __init__(self, provider: str = "google-groq", model: str | None = None, **kwargs):
        load_dotenv(ENV_PATH / "api_key.env")

        selected_model = model or (
            os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
            if provider == "google-groq"
            else os.getenv("OPENAI_MODEL", "gpt-4o-mini")
            if provider == "openai"
            else os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
        )
        if provider == "google-groq":
            self.router = ChatGroq(model=selected_model, temperature=0, **kwargs)
            self.router = self.router.with_structured_output(
                schema=SchemaRouter, method="json_schema", strict=True
            )
        elif provider == "openai":
            openai_api_key = os.getenv("OPENAI_API_KEY")
            if openai_api_key:
                kwargs.setdefault("api_key", openai_api_key)
            self.router = ChatOpenAI(model=selected_model, temperature=0, **kwargs)
            self.router = self.router.with_structured_output(
                schema=SchemaRouter, method="json_schema", strict=True
            )
        elif provider == "google-genai":
            api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
            if api_key:
                kwargs.setdefault("google_api_key", api_key)
            self.router = ChatGoogleGenerativeAI(
                model=selected_model, temperature=0, **kwargs
            ).with_structured_output(SchemaRouter)
        elif provider == "ollama":
            self.router = _OllamaTaskRouter(selected_model)
        else:
            raise ValueError("provider must be 'google-groq', 'google-genai', 'openai', or 'ollama'")


    def classify_and_rewrite_query(self, prompt: str):

        if is_explicit_multistep_request(prompt):
            return MultiStepResponse, SchemaRouter(
                schema_type="MultiStepResponse",
                rewritten_prompt=prompt.strip(),
            )

        system_message = """ 
            You are a task classification assistant for an educational
            content generation application.

            Your job is to identify which output schema best matches
            the user's requested task.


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
            12. Recognize aligned/repeated requests such as "generate two sets of
                notes covering different topics, then make a corresponding set of
                flashcards and a quiz for each note." Route this to
                MultiStepResponse. Preserve the requested set count and topic
                order in the rewritten prompt. Tell the generation stage to create
                one study_sets entry per topic, with that topic's notes, flashcards,
                and quiz together. Do not combine topics, swap their materials,
                or flatten the paired results into unrelated arrays.
            13. Treat words such as "each", "corresponding", "respectively",
                "for every topic", and "one set per topic" as alignment constraints.
                Keep those constraints in rewritten_prompt verbatim or in a clear
                equivalent; never simplify them away.

            Additionally, you must rewrite the user prompt in the following manner.

            Prompt Rewrite rules:
            1. Clarify User intent while preserving the prompt's meaning
            2. Strip the text of unecessary expletives that detract from the prompt's purpose
            3. Strip the text of unecessary spacing, and correct grammatical errors.
            4. Preserve requested counts, difficulty, question types, topic coverage,
               programming languages, and output-format requirements.

"""
        output: BaseModel = generate_and_throw_if_malformed(
            prompt,
            self.router,
            3,
            SchemaRouter,
            system_message=system_message,
        )

        return TASK_ROUTER[output.schema_type], output


def main(prompt: str = "Create flashcards about photosynthesis."):

    load_dotenv(ENV_PATH / "api_key.env")

    api_key = os.getenv("GOOGLE_API_KEY")
    
    print("GOOGLE_API_KEY loaded:", bool(api_key))

    selected_schema, _ = TaskRouter().classify_and_rewrite_query(prompt)

    print(f"Selected schema: {selected_schema.__name__}")
    
    return selected_schema


