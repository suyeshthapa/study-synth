import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.model.model import Model, PROMPT_INSTRUCTION
from app.rag.rag_pipeline import RAGPipeline
from app.schema import (
    Assessment,
    FlashcardDeck,
    GeneratedNotes,
    GenericResponse,
    MultiStepResponse,
)


class ModelTests(unittest.TestCase):
    def test_prompt_instructions_cover_each_supported_schema(self):
        self.assertEqual(
            set(PROMPT_INSTRUCTION),
            {FlashcardDeck, GeneratedNotes, GenericResponse, Assessment, MultiStepResponse},
        )
        self.assertTrue(all(PROMPT_INSTRUCTION.values()))

    @patch("app.model.model.generate_and_throw_if_malformed")
    def test_groq_chat_uses_selected_schema_and_context(self, generate):
        expected = FlashcardDeck(
            title="Origins",
            cards=[{"question": "When was it built?", "answer": "In 1800."}],
        )
        generate.return_value = expected
        model = Model(mode="google-groq", model="test-model")

        result = model.chat(
            "Create flashcards about its origins.",
            "Built in 1800.",
            FlashcardDeck,
        )

        self.assertIs(result, expected)
        args, kwargs = generate.call_args
        self.assertIn("Built in 1800.", args[0])
        self.assertEqual(args[2], 5)
        self.assertIs(args[3], FlashcardDeck)
        self.assertIn(PROMPT_INSTRUCTION[FlashcardDeck], kwargs["system_message"])


class RAGPipelineTests(unittest.TestCase):
    @patch("app.rag.rag_pipeline.TaskRouter")
    @patch("app.rag.rag_pipeline.Model")
    def test_generate_response_routes_schema_and_passes_source_context(
        self, model_class, task_router
    ):
        rewritten_prompt = "Create three flashcards about the retrieved fact."
        task_router.return_value.classify_and_rewrite_query.return_value = (
            FlashcardDeck,
            SimpleNamespace(rewritten_prompt=rewritten_prompt),
        )
        expected = FlashcardDeck(
            title="Facts",
            cards=[
                {
                    "question": "What fact was retrieved?",
                    "answer": "Retrieved fact.",
                }
            ],
        )
        model_class.return_value.chat.return_value = expected
        pipeline = RAGPipeline(chunk_size=100, chunk_overlap=10, top_k=2)

        result = pipeline.generate_response_for_user(
            prompt="About the topic",
            model="test-model",
            user_id=1,
            source_context="Retrieved fact.",
        )

        self.assertIs(result, expected)
        task_router.assert_called_once_with(provider="google-groq", model="test-model")
        model_class.assert_called_once_with(mode="google-groq", model="test-model")
        model_class.return_value.chat.assert_called_once_with(
            rewritten_prompt, "Retrieved fact.", FlashcardDeck
        )


if __name__ == "__main__":
    unittest.main()
