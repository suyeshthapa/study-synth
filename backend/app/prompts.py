"""Compatibility helpers for schema-validated Groq/Gemini generation."""

from pydantic import BaseModel

from .model.model import Model
from .schema import FlashcardDeck, GeneratedNotes


def generate_prompts(
    system_instruction: str,
    prompt: str,
    context: str | None,
    Schema: type[BaseModel],
    model: str,
    provider: str = "google-groq",
):
    return Model(mode=provider, model=model).chat(
        prompt,
        context,
        Schema,
        system_instruction=system_instruction,
    )


def generate_flashcard(model: str, prompts: str, context: str | None):
    return generate_prompts(
        model=model,
        system_instruction=(
            "Create accurate, useful study flashcards from the task and context. "
            "Focus on important concepts, facts, definitions, relationships, and "
            "processes. Avoid duplicates and unsupported claims. Follow the "
            "FlashcardDeck schema exactly."
        ),
        prompt=prompts,
        context=context,
        Schema=FlashcardDeck,
    )


def generate_note_summary(model: str, prompts: str, context: str | None):
    return generate_prompts(
        model=model,
        system_instruction=(
            "Create structured study notes that preserve important facts, "
            "definitions, explanations, relationships, and qualifications from "
            "the context. Do not add unsupported information. Follow the "
            "GeneratedNotes schema exactly."
        ),
        prompt=prompts,
        context=context,
        Schema=GeneratedNotes,
    )
