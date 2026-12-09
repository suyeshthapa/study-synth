import pydantic
import json

from pydantic import BaseModel, ConfigDict, Field, model_validator

from typing import Literal, Annotated

class SchemaRouter(BaseModel):

    schema_type: (Literal["GeneratedNotes",
                        "FlashcardDeck",
                        "Generic_Response", "Assessment", "MultiStepResponse"]) = Field(description="Choose the matching single-deliverable schema for notes, flashcards, an explanation, or an assessment. Choose MultiStepResponse only when the user explicitly requests at least two distinct deliverable types; an ordinary question does not count as a separate explanation. Preserve the user's actual intent and do not infer unrequested deliverables.")

    rewritten_prompt: str = Field(min_length=1, max_length=5000, description="Rewrite the request clearly and concisely for retrieval, preserving its meaning, requested deliverables, counts, output format, and constraints. Correct wording without adding assumptions or inventing facts.")




class RichContentBlock(BaseModel):
    
    """A typed text, mathematical expression, source-code, or diagram block for rich UI rendering."""

    model_config = ConfigDict(strict=False, extra="ignore")

    block_type: Literal["text", "math", "code", "diagram"] = Field(
        default="text",
        description="Choose text for factual Markdown prose, math for a LaTeX expression, code for a source-code snippet, or diagram for a Mermaid diagram. Select the type that matches the content; do not label prose as code or math."
    )

    content: str = Field(
        default="",
        min_length=10,
        max_length=20000,
        description="Provide accurate, relevant content with enough detail to explain the point without unsupported claims. Use Markdown for text, raw LaTeX without dollar delimiters for math, raw source code without Markdown fences for code, and valid Mermaid syntax for diagrams."
    )

    language: str | None = Field(
        default=None,
        min_length=1,
        max_length=50,
        description="For code blocks, provide the language identifier used for syntax highlighting, such as python, cpp, javascript, or bash. Use null for text, math, and diagram blocks; do not guess a language."
    )


class NoteSection(BaseModel):
    model_config = ConfigDict(strict=False, extra='ignore')
    headings: str = Field(default="Key ideas", min_length=1, max_length=120, description="Write a concise, informative heading naming the section's main concept. Keep it faithful to the material and avoid vague labels when a specific topic is available.")
    content: str = Field(default="", min_length=0, max_length=20000, description="Explain the section's key ideas in accurate, useful detail. Preserve important definitions, steps, evidence, relationships, and qualifications; distinguish established facts from uncertainty and do not add unsupported claims. Markdown, inline/display LaTeX, and fenced code are allowed.")
    key_terms: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(default_factory=list, min_length=0, max_length=100, description="List important terms actually used or explained in this section. Keep each term concise, accurate, and distinct; do not invent terminology.")
    context: str = Field(default="", min_length=0, max_length=2000, description="Explain how this section relates to the topic, other sections, or supplied source. Be factual and include only relationships supported by the material.")
    content_blocks: list[RichContentBlock] | None = Field(
        default=None,
        min_length=0,
        max_length=100,
        description="Optional ordered rich representation of the same section content. Use text, math, code, or diagram blocks in reading order and preserve factual accuracy. When provided, the frontend renders these blocks instead of the Markdown content fallback."
    )


class GeneratedNotes(BaseModel):
    model_config = ConfigDict(strict=False, extra='ignore')
    title: str = Field(default="Study Notes", min_length=1, max_length=120, description="Give the notes a concise, specific title that accurately names the requested topic or source. Do not promise coverage that the notes do not provide.")
    sections: list[NoteSection] = Field(default_factory=list, min_length=0, max_length=100, description="Organize accurate, detailed notes into ordered sections that follow a useful learning sequence. Cover the requested scope, preserve source-supported facts and qualifications, and do not add unsupported information.")

class GenericResponse(BaseModel):

    txt: str = Field(default="", min_length=0, max_length=20000, description="Answer the request clearly, factually, and with as much relevant detail as the task needs. Explain important reasoning and qualifications, distinguish uncertainty from established facts, and avoid unsupported claims. Use Markdown, $...$ for inline LaTeX, $$...$$ for display equations, and fenced code blocks with language labels.")
    content_blocks: list[RichContentBlock] | None = Field(
        default=None,
        min_length=0,
        max_length=100,
        description="Optional ordered rich representation of the answer. Separate prose, equations, source code, and diagrams into correctly typed blocks; keep the information accurate and consistent with txt. When provided, the frontend renders these blocks instead of txt."
    )


class Flashcard(BaseModel):
    model_config = ConfigDict(strict=False, extra='ignore')
    question: str = Field(min_length=1, max_length=500, description="Write a clear, self-contained question that tests one distinct important concept. Include enough context to avoid ambiguity, use accurate terminology, and do not combine unrelated facts. Markdown and inline LaTeX are supported.")
    answer: str = Field(min_length=1, max_length=500, description="Give a factual, correct answer with enough detail to resolve the question, while avoiding unrelated material or unsupported claims. Preserve important conditions or uncertainty. Markdown and inline LaTeX are supported.")
    source_excerpt: str | None = Field(default=None, min_length=1, max_length=1000, description="When a supplied source supports the card, include a short exact quotation that directly supports its answer. Do not fabricate or paraphrase an excerpt; use null when no useful source excerpt is available.")

    @model_validator(mode="after")
    def limit_total_length(self):
        total = len(self.question) + len(self.answer)
        total += len(self.source_excerpt or "")
        return self



class MultipleChoiceQuestion(BaseModel):

    model_config = ConfigDict(strict=False, extra="ignore")

    A: str = Field(default="", min_length=0, max_length=200, description="First answer choice. When generating a question, provide a complete, factual, plausible option that is distinct from the other choices.")
    B: str = Field(default="", min_length=0, max_length=200, description="Second answer choice. When generating a question, provide a complete, factual, plausible option that is distinct from the other choices.")
    C: str = Field(default="", min_length=0, max_length=200, description="Third answer choice. When generating a question, provide a complete, factual, plausible option that is distinct from the other choices.")
    D: str = Field(default="", min_length=0, max_length=200, description="Fourth answer choice. When generating a question, provide a complete, factual, plausible option that is distinct from the other choices.")



OptionText = Annotated[str, Field(min_length=50, max_length=200, description="A complete, factual, distinct answer option between 50 and 200 characters. It should be plausible, clearly express one choice, and avoid misleading or unsupported statements.")]

class AssessmentQuestion(BaseModel):
    """One quiz item with a provider-friendly, non-union answer shape."""
    model_config = ConfigDict(strict=False, extra="ignore")

    question: str = Field(default="", min_length=0, max_length=200, description="Ask a clear, answerable question about the requested material. For multiple-answer items, explicitly say 'select all that apply'; do not make the wording ambiguous or rely on facts not provided or established.")
    options: MultipleChoiceQuestion = Field(default_factory=MultipleChoiceQuestion, description="Provide exactly four distinct choices keyed A, B, C, and D. When populated, make them factually coherent and mutually distinguishable, with one clearly correct choice unless the question explicitly allows multiple answers.")
    correct_answer: Literal["A", "B", "C", "D"] = Field(default="A", description="Select the label of a correct option. The selected choice must be fully supported by the material and answer the question as written.")
    multiple_correct_answers: list[Literal["A", "B", "C", "D"]] = Field(default_factory=list, min_length=0, max_length=3, description="For select-all-that-apply questions, list each additional correct option label once. For single-answer questions, leave this list empty; every listed choice must be correct and supported.")
    explanation: str = Field(default="", min_length=0, max_length=2000, description="Explain factually why the correct answer is right, show the key reasoning, and address relevant misconceptions in tempting distractors. Do not introduce unsupported information.")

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
    model_config = ConfigDict(strict=False, extra='ignore')
    title: str = Field(default="Flashcards", min_length=1, max_length=120, description="Give the deck a concise, accurate title identifying its topic or source.")
    cards: list[Flashcard] = Field(default_factory=list, min_length=0, max_length=100, description="Create distinct, factually accurate cards covering the requested concepts and scope. Give each card enough context to stand alone, avoid duplicates, and do not include unsupported facts.")


class Assessment(BaseModel):

    model_config = ConfigDict(strict=False, extra='ignore')
    questions: list[AssessmentQuestion] = Field(default_factory=list, min_length=0, max_length=100, description="Create ordered practice questions that accurately test the requested material and difficulty. Cover important concepts without repetition or unsupported facts; use one correct_answer label for single choice and additional labels only for select-all-that-apply questions.")


class MultiStepResponse(BaseModel):
    """Combined response containing only the explicitly requested deliverables."""
    model_config = ConfigDict(extra="ignore", strict=False)

    generic_response: list[RichContentBlock] = Field(
        default_factory=list,
        min_length=0,
        max_length=100,
        description="Provide ordered, factually accurate rich-content blocks only when the user explicitly requested a separate explanation. Include the relevant reasoning and qualifications; leave empty when no separate explanation was requested."
    )
    notes: list[GeneratedNotes] | None = Field(
        default=None,
        min_length=0,
        max_length=100,
        description="Provide detailed, factual note documents only when notes were explicitly requested. Preserve topic order, distinguish facts from uncertainty, and do not invent source support; otherwise use null."
    )
    flashcards: list[FlashcardDeck] | None = Field(
        default=None,
        min_length=0,
        max_length=100,
        description="Provide accurate, sufficiently detailed flashcard decks only when flashcards were explicitly requested. Preserve requested counts and topic order, ensure each card is clear and supported, and do not add unrelated cards; otherwise use null."
    )
    quiz: list[Assessment] | None = Field(
        default=None,
        min_length=0,
        max_length=100,
        description="Provide a factual assessment only when a quiz, test, or practice assessment was explicitly requested. Cover the requested scope and difficulty, ensure answers and explanations are correct, and do not add unsupported facts; otherwise use null."
    )



def requires_context(Schema):

    return Schema == FlashcardDeck or Schema == GeneratedNotes or Schema == Assessment or Schema == MultiStepResponse
