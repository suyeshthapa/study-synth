"""Pathological schema and RAG routing cases for MultiStepResponse."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import ValidationError

from app.model.schema_router import MultiStepResponse as RoutedMultiStepResponse
from app.model.schema_router import SchemaRouter, TaskRouter
from app.rag.rag_pipeline import RAGPipeline
from app.schema import (
    Assessment,
    AssessmentQuestion,
    FlashcardDeck,
    GeneratedNotes,
    MultiStepResponse,
    StudySet,
)


def valid_question(index=0, **overrides):
    item = {
        "question": f"Question {index}",
        "options": {
            "A": "A plausible first answer.",
            "B": "A plausible second answer.",
            "C": "A plausible third answer.",
            "D": "A plausible fourth answer.",
        },
        "correct_answer": "A",
        "multiple_correct_answers": [],
        "explanation": "The first option is supported by the prompt.",
    }
    item.update(overrides)
    return item


def valid_assessment(count=10):
    return Assessment(
        questions=[valid_question(index) for index in range(count)]
    )


def valid_notes(title="Notes"):
    return GeneratedNotes(
        title=title,
        sections=[{
            "headings": "Core idea",
            "content": "A concise explanation.",
            "key_terms": ["idea"],
            "context": "This section introduces the topic.",
        }],
    )


def valid_deck(title="Cards", count=1):
    return FlashcardDeck(
        title=title,
        cards=[
            {"question": f"Question {index}", "answer": f"Answer {index}"}
            for index in range(count)
        ],
    )


def valid_study_set(topic):
    return StudySet(
        topic=topic,
        notes=valid_notes(f"{topic} notes"),
        flashcards=valid_deck(f"{topic} cards"),
        quiz=valid_assessment(),
    )


class MultiStepResponsePathologicalTests(unittest.TestCase):
    def test_rejects_single_deliverable_in_every_permutation(self):
        single_fields = (
            {"generic_response": [{"block_type": "text", "content": "Only prose"}]},
            {"notes": [valid_notes()]},
            {"flashcards": [valid_deck()]},
            {"quiz": [valid_assessment()]},
        )
        for field in single_fields:
            with self.subTest(field=tuple(field)):
                with self.assertRaises(ValidationError):
                    MultiStepResponse(**field)

    def test_accepts_each_pair_of_distinct_deliverable_types(self):
        types = {
            "generic_response": [{"block_type": "text", "content": "Explain"}],
            "notes": [valid_notes()],
            "flashcards": [valid_deck()],
            "quiz": [valid_assessment()],
        }
        keys = tuple(types)
        for left_index, left in enumerate(keys):
            for right in keys[left_index + 1:]:
                with self.subTest(pair=(left, right)):
                    parsed = MultiStepResponse(**{left: types[left], right: types[right]})
                    self.assertIsInstance(parsed, MultiStepResponse)

    def test_accepts_all_deliverable_types_together(self):
        parsed = MultiStepResponse(
            generic_response=[{"block_type": "text", "content": "Overview"}],
            notes=[valid_notes()],
            flashcards=[valid_deck()],
            quiz=[valid_assessment()],
        )
        self.assertEqual(
            (len(parsed.generic_response), len(parsed.notes),
             len(parsed.flashcards), len(parsed.quiz)),
            (1, 1, 1, 1),
        )

    def test_accepts_omitted_nested_fields_with_schema_defaults(self):
        parsed = MultiStepResponse(
            generic_response=[{}],
            notes=[{}],
        )
        self.assertEqual(parsed.generic_response[0].block_type, "text")
        self.assertEqual(parsed.generic_response[0].content, "")
        self.assertEqual(parsed.notes[0].title, "Study Notes")
        self.assertEqual(parsed.notes[0].sections, [])

        question = AssessmentQuestion()
        self.assertEqual(question.correct_answer, "A")
        self.assertEqual(question.options.A, "")

    def test_multistep_top_level_uses_lax_validation(self):
        parsed = MultiStepResponse(
            generic_response=({"content": "Overview"},),
            notes=({},),
        )
        self.assertIsInstance(parsed.generic_response, list)
        self.assertIsInstance(parsed.notes, list)

    def test_accepts_three_items_in_each_optional_deliverable(self):
        parsed = MultiStepResponse(
            generic_response=[{"block_type": "text", "content": "Overview"}],
            notes=[valid_notes(f"Notes {i}") for i in range(3)],
            flashcards=[valid_deck(f"Deck {i}") for i in range(3)],
            quiz=[valid_assessment() for _ in range(3)],
        )
        self.assertEqual(len(parsed.notes), 3)
        self.assertEqual(len(parsed.flashcards), 3)
        self.assertEqual(len(parsed.quiz), 3)

    def test_accepts_five_topic_aligned_complete_study_sets(self):
        topics = ["Cell biology", "Ecology", "Genetics", "Geology", "Physics"]
        parsed = MultiStepResponse(study_sets=[valid_study_set(topic) for topic in topics])
        self.assertEqual([item.topic for item in parsed.study_sets], topics)
        self.assertEqual(parsed.study_sets[1].notes.title, "Ecology notes")
        self.assertEqual(parsed.study_sets[1].flashcards.title, "Ecology cards")

    def test_rejects_empty_study_sets(self):
        with self.assertRaises(ValidationError):
            MultiStepResponse(study_sets=[])

    def test_accepts_maximum_ten_study_sets(self):
        parsed = MultiStepResponse(
            study_sets=[valid_study_set(f"Topic {i}") for i in range(10)]
        )
        self.assertEqual(len(parsed.study_sets), 10)

    def test_rejects_more_than_ten_study_sets(self):
        with self.assertRaises(ValidationError):
            MultiStepResponse(study_sets=[valid_study_set(str(i)) for i in range(11)])

    def test_study_set_requires_all_corresponding_components(self):
        for missing in ("notes", "flashcards", "quiz"):
            fields = {
                "topic": "Ecology",
                "notes": valid_notes(),
                "flashcards": valid_deck(),
                "quiz": valid_assessment(),
            }
            fields.pop(missing)
            with self.subTest(missing=missing):
                with self.assertRaises(ValidationError):
                    StudySet(**fields)

    def test_study_set_rejects_empty_topic_and_unknown_keys(self):
        base = {
            "notes": valid_notes(),
            "flashcards": valid_deck(),
            "quiz": valid_assessment(),
        }
        with self.assertRaises(ValidationError):
            StudySet(topic="", **base)
        with self.assertRaises(ValidationError):
            StudySet(topic="Topic", extra="unexpected", **base)

    def test_rejects_four_hundred_character_study_set_topic(self):
        with self.assertRaises(ValidationError):
            StudySet(
                topic="x" * 161,
                notes=valid_notes(),
                flashcards=valid_deck(),
                quiz=valid_assessment(),
            )

    def test_rejects_empty_optional_lists(self):
        for field in ("notes", "flashcards", "quiz"):
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    MultiStepResponse(
                        generic_response=[{"block_type": "text", "content": "Overview"}],
                        **{field: []},
                    )

    def test_rejects_eleven_optional_items_per_field(self):
        over_limit = {
            "notes": [valid_notes(f"N{i}") for i in range(11)],
            "flashcards": [valid_deck(f"D{i}") for i in range(11)],
            "quiz": [valid_assessment() for _ in range(11)],
        }
        for field, values in over_limit.items():
            with self.subTest(field=field):
                with self.assertRaises(ValidationError):
                    MultiStepResponse(
                        generic_response=[{"block_type": "text", "content": "Overview"}],
                        **{field: values},
                    )

    def test_null_and_omitted_unrequested_fields_are_equivalent(self):
        explicit_null = MultiStepResponse(
            generic_response=[{"block_type": "text", "content": "Overview"}],
            notes=[valid_notes()],
            flashcards=None,
            quiz=None,
        )
        omitted = MultiStepResponse(
            generic_response=[{"block_type": "text", "content": "Overview"}],
            notes=[valid_notes()],
        )
        self.assertIsNone(explicit_null.flashcards)
        self.assertIsNone(omitted.flashcards)
        self.assertIsNone(explicit_null.quiz)

    def test_rejects_null_for_required_generic_response_list(self):
        with self.assertRaises(ValidationError):
            MultiStepResponse(generic_response=None, notes=[valid_notes()])

    def test_rejects_invalid_top_level_shapes(self):
        malformed = (
            "notes",
            3,
            [{"title": "not a notes list", "sections": "invalid"}],
            {"title": "not a notes list"},
        )
        for value in malformed:
            with self.subTest(value=value):
                with self.assertRaises(ValidationError):
                    MultiStepResponse(
                        generic_response=[{"block_type": "text", "content": "Overview"}],
                        notes=value,
                    )

    def test_rejects_unknown_top_level_keys(self):
        with self.assertRaises(ValidationError):
            MultiStepResponse(
                generic_response=[{"block_type": "text", "content": "Overview"}],
                notes=[valid_notes()],
                surprise="must not be silently accepted",
            )

    def test_rejects_malformed_nested_notes_and_decks(self):
        malformed_cases = (
            {"notes": [{"title": "Bad sections", "sections": "not-a-list"}]},
            {"flashcards": [{"title": "Missing cards"}]},
            {"quiz": [{"questions": []}]},
        )
        for fields in malformed_cases:
            with self.subTest(fields=fields):
                with self.assertRaises(ValidationError):
                    MultiStepResponse(
                        generic_response=[{"block_type": "text", "content": "Overview"}],
                        **fields,
                    )

    def test_rejects_duplicate_or_invalid_multiple_choice_labels(self):
        cases = (
            {"correct_answer": "E"},
            {"multiple_correct_answers": ["A"]},
            {"multiple_correct_answers": ["B", "B"]},
            {"multiple_correct_answers": ["Z"]},
        )
        for overrides in cases:
            with self.subTest(overrides=overrides):
                with self.assertRaises(ValidationError):
                    AssessmentQuestion(**valid_question(**overrides))

    def test_accepts_multi_answer_question_with_distinct_labels(self):
        parsed = AssessmentQuestion(**valid_question(
            correct_answer="A",
            multiple_correct_answers=["B", "C"],
        ))
        self.assertEqual(parsed.multiple_correct_answers, ["B", "C"])

    def test_accepts_assessment_with_one_question(self):
        parsed = MultiStepResponse(
            generic_response=[{"block_type": "text", "content": "Overview"}],
            quiz=[valid_assessment(1)],
        )
        self.assertEqual(len(parsed.quiz[0].questions), 1)

    def test_rejects_assessment_with_no_questions(self):
        with self.assertRaises(ValidationError):
            MultiStepResponse(
                generic_response=[{"block_type": "text", "content": "Overview"}],
                quiz=[valid_assessment(0)],
            )

    def test_rejects_assessment_above_maximum_question_count(self):
        with self.assertRaises(ValidationError):
            MultiStepResponse(
                generic_response=[{"block_type": "text", "content": "Overview"}],
                quiz=[valid_assessment(51)],
            )

    def test_json_round_trip_preserves_repeated_deliverables(self):
        original = MultiStepResponse(
            generic_response=[{"block_type": "text", "content": "Overview"}],
            notes=[valid_notes("A"), valid_notes("B")],
            flashcards=[valid_deck("One"), valid_deck("Two")],
            quiz=[valid_assessment(), valid_assessment()],
        )
        encoded = original.model_dump_json()
        parsed = MultiStepResponse.model_validate_json(encoded)
        self.assertEqual(parsed.model_dump(mode="json"), original.model_dump(mode="json"))
        self.assertEqual(len(json.loads(encoded)["quiz"]), 2)

    def test_json_round_trip_preserves_topic_pairings_and_order(self):
        topics = ["Volcanoes", "Earthquakes"]
        parsed = MultiStepResponse.model_validate_json(
            MultiStepResponse(
                study_sets=[valid_study_set(topic) for topic in topics]
            ).model_dump_json()
        )
        self.assertEqual([item.topic for item in parsed.study_sets], topics)
        for item in parsed.study_sets:
            self.assertTrue(item.notes.title.startswith(item.topic))
            self.assertTrue(item.flashcards.title.startswith(item.topic))

    def test_schema_is_nullable_list_with_provider_visible_bounds(self):
        schema = MultiStepResponse.model_json_schema()
        for field in ("notes", "flashcards", "quiz"):
            with self.subTest(field=field):
                field_schema = schema["properties"][field]
                list_schema = next(
                    item for item in field_schema["anyOf"]
                    if item.get("type") == "array"
                )
                self.assertEqual(list_schema["minItems"], 1)
                self.assertEqual(list_schema["maxItems"], 10)


class MultiStepRouterAndRagTests(unittest.TestCase):
    def test_router_schema_literal_maps_to_multistep_model(self):
        self.assertIs(RoutedMultiStepResponse, MultiStepResponse)
        from app.model.schema_router import TASK_ROUTER
        self.assertIs(TASK_ROUTER["MultiStepResponse"], MultiStepResponse)

    @patch("app.model.schema_router.ChatGroq")
    def test_router_keeps_explicit_multi_output_prompt_and_schema(self, chat_groq):
        output = SchemaRouter(
            schema_type="MultiStepResponse",
            rewritten_prompt="Create notes, two quizzes, and flashcards about cells.",
        )
        llm = chat_groq.return_value.with_structured_output.return_value
        llm.invoke.return_value = output
        schema, rewrite = TaskRouter().classify_and_rewrite_query(
            "Create notes, two quizzes, and flashcards about cells."
        )
        self.assertIs(schema, MultiStepResponse)
        self.assertIn("two quizzes", rewrite.rewritten_prompt)

    @patch("app.model.schema_router.ChatGroq")
    def test_pathological_corresponding_topic_prompt_routes_to_multistep(self, chat_groq):
        prompt = (
            "Generate 2 sets of notes covering different topics, then generate "
            "a corresponding set of flashcards and a quiz for each note."
        )
        llm = chat_groq.return_value.with_structured_output.return_value
        llm.invoke.return_value = SchemaRouter(
            schema_type="MultiStepResponse",
            rewritten_prompt=prompt,
        )
        schema, rewritten = TaskRouter().classify_and_rewrite_query(prompt)
        self.assertIs(schema, MultiStepResponse)
        self.assertIn("for each", rewritten.rewritten_prompt)

    @patch("app.rag.rag_pipeline.TaskRouter")
    @patch("app.rag.rag_pipeline.Model")
    @patch("app.rag.rag_pipeline.Embedder")
    @patch("app.rag.rag_pipeline.VectorDB")
    def test_rag_binds_multi_schema_and_source_context(
        self, vector_db, embedder, model_class, task_router
    ):
        rewrite = SimpleNamespace(rewritten_prompt="Notes and quiz about the source")
        task_router.return_value.classify_and_rewrite_query.return_value = (
            MultiStepResponse,
            rewrite,
        )
        response = MultiStepResponse(
            generic_response=[{"block_type": "text", "content": "Summary"}],
            notes=[valid_notes()],
        )
        model_class.return_value.chat.return_value = response
        pipeline = RAGPipeline(chunk_size=100, chunk_overlap=10, top_k=2)
        result = pipeline.generate_response_for_user(
            prompt="Make notes and a quiz",
            model="openai/gpt-oss-120b",
            user_id=7,
            source_context="Source fact",
        )
        self.assertIs(result, response)
        model_class.return_value.chat.assert_called_once()
        args, kwargs = model_class.return_value.chat.call_args
        self.assertEqual(args[0], "Notes and quiz about the source")
        self.assertEqual(args[1], "Source fact")
        self.assertIs(args[2], MultiStepResponse)

    @patch("app.rag.rag_pipeline.TaskRouter")
    @patch("app.rag.rag_pipeline.Model")
    @patch("app.rag.rag_pipeline.Embedder")
    @patch("app.rag.rag_pipeline.VectorDB")
    def test_rag_uses_rewritten_prompt_without_history_parameter(self, vector_db, embedder, model_class, task_router):
        task_router.return_value.classify_and_rewrite_query.return_value = (
            MultiStepResponse,
            SimpleNamespace(rewritten_prompt="Rewrite"),
        )
        expected = MultiStepResponse(
            generic_response=[{"block_type": "text", "content": "Intro"}],
            notes=[valid_notes()],
        )
        model_class.return_value.chat.return_value = expected
        pipeline = RAGPipeline(chunk_size=64, chunk_overlap=8, top_k=1)
        result = pipeline.generate_response_for_user(
            "Original", "test-model", user_id=1,
            source_context="",
        )
        self.assertIs(result, expected)
        model_class.return_value.chat.assert_called_once_with(
            "Rewrite", "", MultiStepResponse
        )

    @patch("app.rag.rag_pipeline.TaskRouter")
    @patch("app.rag.rag_pipeline.Model")
    @patch("app.rag.rag_pipeline.Embedder")
    @patch("app.rag.rag_pipeline.VectorDB")
    def test_rag_returns_ordered_topic_matched_sets_unchanged(
        self, vector_db, embedder, model_class, task_router
    ):
        prompt = "Generate two paired topic bundles."
        task_router.return_value.classify_and_rewrite_query.return_value = (
            MultiStepResponse,
            SimpleNamespace(rewritten_prompt=prompt),
        )
        expected = MultiStepResponse(
            study_sets=[valid_study_set("Topic A"), valid_study_set("Topic B")]
        )
        model_class.return_value.chat.return_value = expected
        pipeline = RAGPipeline(chunk_size=64, chunk_overlap=8, top_k=1)
        result = pipeline.generate_response_for_user(
            prompt, "test-model", user_id=4, source_context="reference"
        )
        self.assertIs(result, expected)
        self.assertEqual([item.topic for item in result.study_sets], ["Topic A", "Topic B"])


if __name__ == "__main__":
    unittest.main()
