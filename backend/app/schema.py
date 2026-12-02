import pydantic
import json

from pydantic import BaseModel, ConfigDict, Field, model_validator

from typing import Literal, Annotated

class SchemaRouter(BaseModel):

    schema_type: (Literal["GeneratedNotes", 
                        "FlashcardDeck",
                        "Generic_Response", "Assessment", "MultiStepResponse"] ) = Field(description = "Choose the dedicated schema when the user requests one deliverable: GeneratedNotes for structured notes, FlashcardDeck for flashcards, Generic_Response for an explanation or answer, or Assessment for a quiz or practice test. Choose MultiStepResponse only when the user explicitly requests at least two distinct deliverable types among an explanation, notes, flashcards, and a quiz. A question's ordinary implied answer does not count as an explicitly requested explanation.")

    rewritten_prompt: str = Field(max_length = 5000, description = "A clear version of the user's request that preserves the requested subject, scope, difficulty, counts, output format, and other constraints.")



class RichContentBlock(BaseModel):
    """A typed text, mathematical expression, or source-code block for rich UI rendering."""

    model_config = ConfigDict(strict=True, extra="forbid")

    block_type: Literal["text", "math", "code"] = Field(
        default="text",
        description="Select text for Markdown prose, math for a LaTeX expression, or code for a source-code snippet."
    )
    content: str = Field(
        default="",
        description="The block body. Use Markdown for text, raw LaTeX without dollar delimiters for math, and raw source code without Markdown fences for code."
    )
    language: str | None = Field(
        default=None,
        description="Programming-language identifier for code syntax highlighting, such as python, cpp, javascript, or bash. Use null for text and math blocks."
    )
    display_mode: bool = Field(
        default=True,
        description="For math blocks, true renders a centered display equation and false renders inline math. Ignored for text and code blocks."
    )


class NoteSection(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    headings: str = Field(default="Key ideas", max_length = 80, description="Short section heading, ideally a topic name or concise phrase.")
    content: str = Field(default="", max_length = 5000, description="Markdown fallback for the section. It may include Markdown emphasis, lists, inline LaTeX using $...$, display LaTeX using $$...$$, and fenced code blocks.")
    key_terms: list[str] = Field(default_factory=list, max_length = 100, description="Important vocabulary or concepts introduced in this section.")
    context: str = Field(default="", description="Brief explanation of how this section fits into the larger topic or source material.")
    content_blocks: list[RichContentBlock] | None = Field(
        default=None,
        description="Optional ordered rich content representation. Use text, math, and code blocks to separate prose, LaTeX equations, and source code. When provided, the frontend renders these blocks instead of the content fallback."
    )


class GeneratedNotes(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    title: str = Field(default="Study Notes", max_length=100, description="A concise, descriptive title for the study notes.")
    sections: list[NoteSection] = Field(default_factory=list, max_length=10, description="Ordered sections that explain the requested topic in a useful study sequence.")

class GenericResponse(BaseModel):

    txt: str = Field(default="", max_length=5000, description="Markdown response text. Use $...$ for inline LaTeX, $$...$$ for display equations, and fenced code blocks with a language label for source code.")
    content_blocks: list[RichContentBlock] | None = Field(
        default=None,
        description="Optional ordered rich content representation. Use text, math, and code blocks to separate prose, LaTeX equations, and source code. When provided, the frontend renders these blocks instead of txt."
    )


class Flashcard(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    question: str = Field(default="", max_length=200, description="A focused question testing one distinct concept. Markdown and inline LaTeX are supported.")
    answer: str = Field(default="", max_length=200, description="A concise, accurate answer to the question. Markdown and inline LaTeX are supported.")
    source_excerpt: str | None = Field(default=None, max_length=300, description="A short exact excerpt from the supplied source that supports the card, or null when no source excerpt is useful.")

    @model_validator(mode="after")
    def limit_total_length(self):
        total = len(self.question) + len(self.answer)
        total += len(self.source_excerpt or "")
        if total > 500:
            raise ValueError("A flashcard's combined text must be at most 500 characters")
        return self



class MultipleChoiceQuestion(BaseModel):

    A: str = Field(default="", max_length=200, description="First answer option. Use a plausible, distinct answer.")
    B: str = Field(default="", max_length=200, description="Second answer option. Use a plausible, distinct answer.")
    C: str = Field(default="", max_length=200, description="Third answer option. Use a plausible, distinct answer.")
    D: str = Field(default="", max_length=200, description="Fourth answer option. Use a plausible, distinct answer.")



OptionText = Annotated[str, Field(min_length=50, max_length=200, description="A complete, distinct answer option between 50 and 200 characters.")]

class AssessmentQuestion(BaseModel):
    """One quiz item with a provider-friendly, non-union answer shape."""
    model_config = ConfigDict(strict=True, extra="forbid")

    question: str = Field(default="", max_length=200, description="A clear question. For multiple answer items, say select all that apply.")
    options: MultipleChoiceQuestion = Field(default_factory=MultipleChoiceQuestion, description="Exactly four distinct answer choices keyed A, B, C, and D.")
    correct_answer: Literal["A", "B", "C", "D"] = Field(default="A", description="The one correct option label.")
    multiple_correct_answers: list[Literal["A", "B", "C", "D"]] = Field(default_factory=list, max_length=3, description="For select-all-that-apply questions, include additional correct labels here. For single-answer questions, leave empty.")
    explanation: str = Field(default="", max_length=2000, description="Explain why the correct answer is right and clarify important misconceptions in distractors.")

    @model_validator(mode="after")
    def validate_answers(self):
        if set(self.options.model_dump()) != {"A", "B", "C", "D"}:
            raise ValueError("Options must contain exactly A, B, C, and D")
        if self.correct_answer in self.multiple_correct_answers or len(self.multiple_correct_answers) != len(set(self.multiple_correct_answers)):
            raise ValueError("Correct answer labels must be unique")
        option_labels = set(self.options.model_dump())
        if any(label not in option_labels for label in [self.correct_answer, *self.multiple_correct_answers]):
            raise ValueError("Every correct answer label must exist in options")
        return self
    



class FlashcardDeck(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    title: str = Field(default="Flashcards", max_length=100, description="A concise title describing the flashcard topic.")
    cards: list[Flashcard] = Field(..., min_length=1, max_length=20, description="One to twenty distinct cards covering the requested concepts.")


class Assessment(BaseModel):

    model_config = ConfigDict(strict = True, extra = 'forbid' )
    questions: list[AssessmentQuestion] = Field(min_length=1, max_length=50, description="One to fifty questions. Use one correct_answer label for single choice and multiple labels for select all that apply.")


class StudySet(BaseModel):
    """A topic-scoped group of deliverables that must remain associated."""
    model_config = ConfigDict(strict=True, extra="forbid")

    topic: str = Field(min_length=1, max_length=160, description="The topic covered by this complete study set.")
    notes: GeneratedNotes = Field(description="Notes for this topic only.")
    flashcards: FlashcardDeck = Field(description="Flashcards for this topic only; do not mix cards from another study set.")
    quiz: Assessment = Field(description="A quiz for this topic only; do not mix questions from another study set.")


class MultiStepResponse(BaseModel):
    """Explicitly requested deliverables, including topic-aligned study bundles."""
    model_config = ConfigDict(extra="forbid")

    generic_response: list[RichContentBlock] = Field(
        default_factory=list,
        description="Ordered rich content blocks for an explanation only when the user explicitly requested one. Leave empty when no separate explanation was requested."
    )
    notes: list[GeneratedNotes] | None = Field(
        default=None,
        min_length=1,
        max_length=10,
        description="One to ten structured study note documents. Populate only when the user explicitly requested notes; otherwise null."
    )
    flashcards: list[FlashcardDeck] | None = Field(
        default=None,
        min_length=1,
        max_length=10,
        description="One to ten flashcard decks. Populate only when the user explicitly requested flashcards; otherwise null."
    )
    quiz: list[Assessment] | None = Field(
        default=None,
        min_length=1,
        max_length=10,
        description="One to ten practice assessments. Populate only when the user explicitly requested quizzes, tests, or practice assessments; otherwise null."
    )
    study_sets: list[StudySet] = Field(
        default_factory=list,
        max_length=10,
        description="Use for repeated per-topic requests such as 'for each topic generate notes, flashcards, and a quiz'. Create one item per requested topic (up to ten), keeping that topic's notes, flashcards, and quiz together and in the requested order. Leave empty unless the user asks for paired or corresponding deliverables."
    )

    @model_validator(mode="after")
    def require_multiple_deliverables(self):
        populated = sum(
            (
                bool(self.generic_response),
                bool(self.notes),
                bool(self.flashcards),
                bool(self.quiz),
            )
        ) + (3 if self.study_sets else 0)
        if populated < 2:
            raise ValueError("MultiStepResponse requires at least two requested deliverables")
        return self



def requires_context(Schema):

    return Schema == FlashcardDeck or Schema == GeneratedNotes or Schema == Assessment or Schema == MultiStepResponse
