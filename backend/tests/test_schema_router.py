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
    @patch("app.model.schema_router.ChatGroq")
    def test_routes_variety_of_prompts(self, chat_groq):
        structured_router = (
            chat_groq.return_value.with_structured_output.return_value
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
            if schema_type != "MultiStepResponse"
        ]

        router = TaskRouter()
        for prompt, _, expected_schema in prompts_and_schemas:
            with self.subTest(prompt=prompt):
                selected_schema, rewritten = router.classify_and_rewrite_query(prompt)
                self.assertIs(selected_schema, expected_schema)
                self.assertEqual(rewritten.rewritten_prompt, prompt)

        llm_prompts = [
            (prompt, expected)
            for prompt, schema_type, expected in prompts_and_schemas
            if schema_type != "MultiStepResponse"
        ]
        self.assertEqual(structured_router.invoke.call_count, len(llm_prompts))
        for call, (prompt, _, _) in zip(
            structured_router.invoke.call_args_list,
            [(prompt, schema_type, expected) for prompt, schema_type, expected in prompts_and_schemas if schema_type != "MultiStepResponse"],
        ):
            self.assertEqual(call.args[0][1], ("human", prompt))

    @patch("app.model.schema_router.ChatGroq")
    def test_main_runs_and_returns_selected_schema(self, chat_groq):
        structured_router = (
            chat_groq.return_value.with_structured_output.return_value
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
