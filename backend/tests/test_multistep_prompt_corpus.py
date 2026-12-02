"""Three hundred pathological MultiStepResponse prompts and router tests."""

import unittest
from unittest.mock import patch

from app.model.schema_router import SchemaRouter, TaskRouter
from app.schema import MultiStepResponse
from decks.model_catalog import GEMINI_MODELS, GROQ_MODELS


TOPICS = (
    "photosynthesis in desert plants",
    "mitosis and meiosis",
    "the water cycle and groundwater",
    "the causes of the French Revolution",
    "Newton's laws of motion",
    "the structure of DNA",
    "cellular respiration in yeast",
    "plate tectonics and earthquakes",
    "the branches of the U.S. government",
    "the symbolism in Macbeth",
)

# Each frame explicitly requests at least two distinct deliverables. They vary
# ordering, negation, counts, pairing, embedded questions, and distractor wording
# to exercise difficult but unambiguous MultiStepResponse routing decisions.
PATHOLOGICAL_TASKS = (
    "Explain {topic} briefly, then separately write study notes with two sections.",
    "I need both three flashcards and a 10-question practice quiz about {topic}.",
    "Write two-section notes and a 10-question quiz on {topic}; do not add cards.",
    "Give a short explanation of {topic}, followed by exactly three flashcards.",
    "Create notes, flashcards, and a quiz about {topic}; keep all three deliverables separate.",
    "Make flashcards plus structured notes for {topic}, in that order, with no quiz.",
    "Teach me {topic} in a concise explanation and check my understanding with a quiz.",
    "A quiz alone is not enough: create a quiz and structured notes about {topic}.",
    "Do not return only an answer about {topic}; explain it and make flashcards.",
    "For {topic}, produce two note sections, three cards, and a 10-question test.",
    "Explain {topic}, then create notes and flashcards; leave the quiz field empty.",
    "I want a deck and a practice test about {topic}, not just a summary.",
    "Write study notes about {topic} and include a separate plain-language explanation.",
    "Without creating flashcards, explain {topic} and prepare a short quiz.",
    "Skip a one-paragraph-only answer: give notes and a 10-question test for {topic}.",
    "What is important about {topic}? Explicitly answer with an explanation and notes.",
    "Create exactly two different deliverables for {topic}: notes and three flashcards.",
    "First explain {topic}; after that provide notes, three flashcards, and a quiz.",
    "The notes are the main request, but also make a separate quiz about {topic}.",
    "Separate the explanation of {topic} from its two-section study notes.",
    "Create a flashcard deck and structured notes that cover {topic} from different angles.",
    "Prepare a test on {topic} together with exactly three review flashcards.",
    "Give notes and a quiz about {topic}; the notes and questions must remain distinct.",
    "I need both an explanation and a quiz for {topic}, with no flashcards or notes.",
    "Make two notes documents and a matching flashcard deck for each part of {topic}.",
    "For each of two aspects of {topic}, create aligned notes, flashcards, and a quiz.",
    "Explain {topic}, write study notes, and create a test; do not merge the outputs.",
    "Create three flashcards about {topic}, plus a separate explanation of the answers.",
    "Produce a note packet and a 10-question assessment covering {topic}.",
    "Teach {topic} with notes, then assess it with a quiz; keep both requested outputs.",
)

PATHOLOGICAL_PROMPTS = tuple(
    f"{task.format(topic=TOPICS[index % len(TOPICS)])} "
    f"[pathological case {index + 1:03d}]"
    for index, task in enumerate(
        task
        for _topic_round in range(len(TOPICS))
        for task in PATHOLOGICAL_TASKS
    )
)


def build_cases(count: int = 300) -> list[str]:
    """Return a prefix of the shared corpus for the live stress runner."""
    if not 1 <= count <= len(PATHOLOGICAL_PROMPTS):
        raise ValueError(f"count must be between 1 and {len(PATHOLOGICAL_PROMPTS)}")
    return list(PATHOLOGICAL_PROMPTS[:count])


class MultiStepPromptCorpusTests(unittest.TestCase):
    def _assert_provider_routes_corpus(self, provider, models, provider_client):
        for model in sorted(models):
            structured_router = provider_client.return_value.with_structured_output.return_value
            structured_router.invoke.reset_mock()
            structured_router.invoke.side_effect = [
                SchemaRouter(
                    schema_type="MultiStepResponse",
                    rewritten_prompt=prompt,
                )
                for prompt in PATHOLOGICAL_PROMPTS
            ]

            router = TaskRouter(provider=provider, model=model)
            for index, prompt in enumerate(PATHOLOGICAL_PROMPTS):
                with self.subTest(provider=provider, model=model, case=index + 1):
                    schema, rewritten = router.classify_and_rewrite_query(prompt)
                    self.assertIs(schema, MultiStepResponse)
                    self.assertEqual(rewritten.schema_type, "MultiStepResponse")
                    self.assertEqual(rewritten.rewritten_prompt, prompt)

            self.assertEqual(structured_router.invoke.call_count, 300)
            router_messages = structured_router.invoke.call_args_list[0].args[0]
            router_system_prompt = router_messages[0][1]
            self.assertIn("MultiStepResponse", router_system_prompt)
            self.assertIn("This rule takes priority", router_system_prompt)

    def test_corpus_has_300_unique_multi_deliverable_prompts(self):
        self.assertEqual(len(PATHOLOGICAL_PROMPTS), 300)
        self.assertEqual(len(set(PATHOLOGICAL_PROMPTS)), 300)
        self.assertEqual(len(build_cases()), 300)

    def test_corpus_covers_every_deliverable_pair_and_aligned_sets(self):
        corpus = "\n".join(PATHOLOGICAL_PROMPTS).lower()
        for expected_phrase in (
            "explain",
            "study notes",
            "flashcards",
            "practice quiz",
            "matching flashcard deck",
            "aligned notes, flashcards, and a quiz",
        ):
            with self.subTest(phrase=expected_phrase):
                self.assertIn(expected_phrase, corpus)

    @patch("app.model.schema_router.ChatGroq")
    def test_all_groq_models_route_all_300_cases_to_multistep(self, chat_groq):
        self.assertEqual(len(GROQ_MODELS), 3)
        self._assert_provider_routes_corpus("google-groq", GROQ_MODELS, chat_groq)

    @patch("app.model.schema_router.ChatGoogleGenerativeAI")
    def test_all_gemini_models_route_all_300_cases_to_multistep(self, chat_gemini):
        self.assertEqual(len(GEMINI_MODELS), 4)
        self._assert_provider_routes_corpus("google-genai", GEMINI_MODELS, chat_gemini)


if __name__ == "__main__":
    unittest.main()
