import unittest

from app.schema import Flashcard, GeneratedNotes, MultiStepResponse


class MultiStepResponseTests(unittest.TestCase):
    def test_accepts_multiple_requested_note_documents(self):
        response = MultiStepResponse(
            generic_response=[{"block_type": "text", "content": "Overview"}],
            notes=[
                GeneratedNotes(title="Part one"),
                GeneratedNotes(title="Part two"),
            ],
        )

        self.assertEqual(len(response.notes), 2)

    def test_accepts_partial_and_empty_deliverables(self):
        response = MultiStepResponse(notes=[], flashcards=None, unexpected="ignored")
        self.assertEqual(response.notes, [])
        self.assertIsNone(response.flashcards)

    def test_accepts_large_nested_outputs_and_long_flashcards(self):
        response = MultiStepResponse(
            notes=[GeneratedNotes(title=f"Part {index}") for index in range(12)],
            flashcards=[{"cards": [
                Flashcard(question="Q" * 240, answer="A" * 240),
            ]}],
        )
        self.assertEqual(len(response.notes), 12)
        self.assertEqual(len(response.flashcards[0].cards[0].question), 240)

    def test_ignores_extra_fields_in_nested_structured_output(self):
        response = MultiStepResponse(notes=[{"title": "Notes", "provider_metadata": "ok"}])
        self.assertEqual(response.notes[0].title, "Notes")


if __name__ == "__main__":
    unittest.main()
