from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase

from app.schema import (
    Assessment,
    AssessmentQuestion,
    FlashcardDeck,
    GeneratedNotes,
    GenericResponse,
    MultiStepResponse,
)


def _valid_assessment():
    questions = [
        AssessmentQuestion(
            question=f"Question {index}?",
            options={
                label: f"Option {label} has a sufficiently detailed answer choice for item {index}."
                for label in ("A", "B", "C", "D")
            },
            correct_answer="A",
            explanation="Option A is correct.",
        )
        for index in range(10)
    ]
    return Assessment(questions=questions)


class SchemaGenerationApiTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="schema-api-user",
            password="test-password",
        )
        self.client.force_authenticate(self.user)
        self.responses = {
            "GenericResponse": GenericResponse(txt="A concise answer."),
            "GeneratedNotes": GeneratedNotes(title="Study notes"),
            "FlashcardDeck": FlashcardDeck(
                title="Study cards",
                cards=[{"question": "What is photosynthesis?", "answer": "A process."}],
            ),
            "Assessment": _valid_assessment(),
            "MultiStepResponse": MultiStepResponse(
                generic_response=[{"block_type": "text", "content": "Overview"}],
                notes=[GeneratedNotes(title="Study notes")],
            ),
        }

    @patch("decks.views.RAGPipeline")
    @patch("decks.views.Model")
    def test_schema_routes_dispatch_and_serialize_every_supported_response(
        self, model_class, pipeline_class
    ):
        pipeline = pipeline_class.return_value
        for schema_name, result in self.responses.items():
            with self.subTest(schema=schema_name):
                pipeline.generate_response_for_user.return_value = result
                response = self.client.post(
                    reverse("schema-generation", kwargs={"schema_type": schema_name}),
                    {
                        "prompt": "Generate the requested study material.",
                        "provider": "google-groq",
                        "model": "openai/gpt-oss-120b",
                    },
                    format="json",
                )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["schema_type"], schema_name)
                self.assertEqual(response.data["response"], result.model_dump(mode="json"))
                self.assertEqual(
                    pipeline.generate_response_for_user.call_args.kwargs["schema_type"],
                    result.__class__,
                )

    def test_unknown_schema_route_returns_404(self):
        response = self.client.post(
            reverse("schema-generation", kwargs={"schema_type": "UnknownSchema"}),
            {
                "prompt": "Generate something.",
                "provider": "google-groq",
                "model": "openai/gpt-oss-120b",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 404)
