"""Eighty prompt variants that must deterministically select MultiStepResponse."""

import unittest
from unittest.mock import patch

from app.model.schema_router import GeneratedNotes, MultiStepResponse, TaskRouter
from app.model.schema_router import SchemaRouter


PROMPT_FRAMES = (
    "Create {deliverables} about {topic}.",
    "Generate {deliverables} covering {topic}.",
    "Prepare {deliverables} for studying {topic}.",
    "Write {deliverables} that teach {topic}.",
    "Produce {deliverables} focused on {topic}.",
    "Build {deliverables} from material about {topic}.",
    "I need {deliverables} for {topic}.",
    "I want {deliverables} about {topic}.",
    "Please make {deliverables} covering {topic}.",
    "Can you create {deliverables} to help me learn {topic}?",
)

DELIVERABLE_COMBINATIONS = (
    "study notes and flashcards",
    "notes plus a quiz",
    "flashcards together with a practice test",
    "an explanation and structured notes",
    "an explanation and flashcards",
    "an explanation and a quiz",
    "notes, flashcards, and a quiz",
    "a quiz, notes, and flashcards",
)

TOPICS = (
    "photosynthesis",
    "cell division",
    "the water cycle",
    "linear algebra",
    "the causes of World War I",
    "the structure of DNA",
    "Newton's laws",
    "the French Revolution",
    "ecosystem energy flow",
    "the parts of a neuron",
)

PATHOLOGICAL_PROMPTS = tuple(
    PROMPT_FRAMES[frame_index].format(
        deliverables=DELIVERABLE_COMBINATIONS[combo_index],
        topic=TOPICS[(frame_index * 3 + combo_index) % len(TOPICS)],
    )
    for frame_index in range(10)
    for combo_index in range(8)
)


class MultiStepPromptCorpusTests(unittest.TestCase):
    @patch("app.model.schema_router.ChatGroq")
    def test_all_eighty_explicit_multi_output_prompts_route_without_llm_guessing(
        self, chat_groq
    ):
        router = TaskRouter(provider="google-groq", model="openai/gpt-oss-120b")
        llm = chat_groq.return_value.with_structured_output.return_value

        self.assertEqual(len(PATHOLOGICAL_PROMPTS), 80)
        for index, prompt in enumerate(PATHOLOGICAL_PROMPTS):
            with self.subTest(index=index, prompt=prompt):
                schema, rewritten = router.classify_and_rewrite_query(prompt)
                self.assertIs(schema, MultiStepResponse)
                self.assertEqual(rewritten.schema_type, "MultiStepResponse")
                self.assertEqual(rewritten.rewritten_prompt, prompt)

        llm.invoke.assert_not_called()

    @patch("app.model.schema_router.ChatGroq")
    def test_single_deliverable_and_negated_outputs_still_use_llm_classification(
        self, chat_groq
    ):
        llm = chat_groq.return_value.with_structured_output.return_value
        llm.invoke.side_effect = [
            SchemaRouter(
                schema_type="GeneratedNotes",
                rewritten_prompt="Create notes about the water cycle.",
            ),
            SchemaRouter(
                schema_type="GeneratedNotes",
                rewritten_prompt="Create notes but skip flashcards.",
            ),
        ]
        router = TaskRouter(provider="google-groq", model="openai/gpt-oss-120b")

        for prompt in (
            "Create notes about the water cycle.",
            "Create notes but skip flashcards.",
        ):
            schema, _ = router.classify_and_rewrite_query(prompt)
            self.assertIs(schema, GeneratedNotes)
        self.assertEqual(llm.invoke.call_count, 2)

    def test_corpus_covers_each_deliverable_pair_and_three_way_combo(self):
        lowered = [prompt.lower() for prompt in PATHOLOGICAL_PROMPTS]
        self.assertTrue(any("notes and flashcards" in prompt for prompt in lowered))
        self.assertTrue(any("notes plus a quiz" in prompt for prompt in lowered))
        self.assertTrue(any("flashcards together" in prompt for prompt in lowered))
        self.assertTrue(any("explanation and structured notes" in prompt for prompt in lowered))
        self.assertTrue(any("notes, flashcards, and a quiz" in prompt for prompt in lowered))


if __name__ == "__main__":
    unittest.main()
