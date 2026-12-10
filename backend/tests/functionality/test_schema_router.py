import unittest
from unittest.mock import patch

from app.model.schema_router import (
    Assessment,
    FlashcardDeck,
    GeneratedNotes,
    GenericResponse,
    MultiStepResponse,
    main,
)
from app.model.schema_router import SchemaRouter, TaskRouter


class TaskRouterTests(unittest.TestCase):
    @patch("app.model.schema_router.ChatOllama")
    def test_ollama_router_uses_json_schema_structured_output(self, chat_ollama):
        TaskRouter(provider="ollama", model="qwen3:4b")
        chat_ollama.assert_called_once()
        self.assertEqual(chat_ollama.call_args.kwargs["model"], "qwen3:4b")
        self.assertFalse(chat_ollama.call_args.kwargs["reasoning"])
        chat_ollama.return_value.with_structured_output.assert_called_once_with(
            schema=SchemaRouter, method="json_schema"
        )

    @patch("app.model.schema_router.ChatGoogleGenerativeAI")
    def test_routes_variety_of_prompts(self, chat_google):
        structured_router = (
            chat_google.return_value.with_structured_output.return_value
        )
        prompts_and_schemas = [
            ("Write study notes about photosynthesis.", "GeneratedNotes", GeneratedNotes),
            ("Make flashcards about cell division.", "FlashcardDeck", FlashcardDeck),
            ("What is the difference between mitosis and meiosis?", "Generic_Response", GenericResponse),
            ("Summarize why seasons change.", "Generic_Response", GenericResponse),
            ("Create structured notes and a quiz about photosynthesis.", "MultiStepResponse", MultiStepResponse),
            ("Explain cell division and make flashcards.", "MultiStepResponse", MultiStepResponse),
            ("Create a quiz about ecosystems.", "Assessment", Assessment),
        ]
        structured_router.invoke.side_effect = [
            SchemaRouter(schema_type=schema_type, rewritten_prompt=prompt)
            for prompt, schema_type, _ in prompts_and_schemas
        ]

        router = TaskRouter()
        for prompt, _, expected_schema in prompts_and_schemas:
            with self.subTest(prompt=prompt):
                selected_schema, rewritten = router.classify_and_rewrite_query(prompt)
                self.assertIs(selected_schema, expected_schema)
                self.assertEqual(rewritten, prompt)

        self.assertEqual(structured_router.invoke.call_count, len(prompts_and_schemas))
        for call, (prompt, _, _) in zip(
            structured_router.invoke.call_args_list, prompts_and_schemas
        ):
            self.assertEqual(call.args[0][1]["role"], "user")
            self.assertEqual(call.args[0][1]["content"], f"TASK:\n{prompt}\n\n")

    @patch("app.model.schema_router.ChatGoogleGenerativeAI")
    def test_main_runs_and_returns_selected_schema(self, chat_google):
        structured_router = (
            chat_google.return_value.with_structured_output.return_value
        )
        structured_router.invoke.return_value = SchemaRouter(
            schema_type="Generic_Response",
            rewritten_prompt="What is photosynthesis?",
        )

        with patch("builtins.print") as print_mock:
            selected_schema = main("What is photosynthesis?")

        self.assertIs(selected_schema, GenericResponse)
        print_mock.assert_any_call("Selected schema: GenericResponse")


if __name__ == "__main__":
    unittest.main()
