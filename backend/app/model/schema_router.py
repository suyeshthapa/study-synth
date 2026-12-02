from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_cohere import ChatCohere
from langchain_mistralai import ChatMistralAI
from langchain_openrouter import ChatOpenRouter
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

    def __init__(self, provider: str = "google-groq", model: str | None = None, **kwargs):
        load_dotenv(ENV_PATH / "api_key.env")

        provider_defaults = {
            "google-groq": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
            "google-genai": os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite"),
            "cohere": os.getenv("COHERE_MODEL", "command-a-plus-05-2026"),
            "mistral": os.getenv("MISTRAL_MODEL", "mistral-large-latest"),
            "openrouter": os.getenv("OPENROUTER_MODEL", ""),
        }
        if provider not in provider_defaults:
            raise ValueError("Unsupported model provider")
        selected_model = model or provider_defaults[provider]
        if provider == "google-groq":
            self.router = ChatGroq(model=selected_model, temperature=0, **kwargs)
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
        elif provider == "cohere":
            kwargs.setdefault("cohere_api_key", os.getenv("COHERE_API_KEY"))
            self.router = ChatCohere(
                model=selected_model, temperature=0, **kwargs
            ).with_structured_output(SchemaRouter, method="json_schema")
        elif provider == "mistral":
            kwargs.setdefault("api_key", os.getenv("MISTRAL_API_KEY"))
            self.router = ChatMistralAI(
                model=selected_model, temperature=0, **kwargs
            ).with_structured_output(SchemaRouter, method="json_schema")
        elif provider == "openrouter":
            kwargs.setdefault(
                "api_key", os.getenv("OPENROUTER_API_KEY") or os.getenv("OPEN_ROUTER_API_KEY")
            )
            self.router = ChatOpenRouter(
                model=selected_model, temperature=0, **kwargs
            ).with_structured_output(
                SchemaRouter, method="json_schema", strict=True
            )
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
            3,
            SchemaRouter,
        )

        return TASK_ROUTER[output.schema_type], output


def main(prompt: str = "Create flashcards about photosynthesis."):

    load_dotenv(ENV_PATH / "api_key.env")

    api_key = os.getenv("GOOGLE_API_KEY")
    
    print("GOOGLE_API_KEY loaded:", bool(api_key))

    selected_schema, _ = TaskRouter().classify_and_rewrite_query(prompt)

    print(f"Selected schema: {selected_schema.__name__}")
    
    return selected_schema


